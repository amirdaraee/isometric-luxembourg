"""The renderer of the code layers: one function per layer, each drawing a tile from the scene alone.

Every layer function returns a LayerTile (rgb, depth, normal, k, ids) for the tile with its apron. Layers never read
each other's pixels; they share only the scene (terrain with the water levels, the area). The independence check
(brief 4) re-renders each layer with every other layer's own inputs removed and requires identical pixels.

Draped layers (ground, relief, water and the transport on the ground) are drawn on the terrain as seen through the
camera (raster.terrain_scan): each visible terrain pixel looks its colour up in a plan canvas of the tile drawn in
the (u, f) frame (common.py), one canvas column per screen column. 3D objects (bridge decks, portals, walls,
buildings, structures, crowns) are rasterised with their own depth.
"""
from __future__ import annotations

import json
import math
from dataclasses import dataclass, field
from functools import cached_property

import numpy as np
import shapely
from PIL import Image, ImageDraw
from scipy import ndimage
from shapely.geometry import LineString, Point, Polygon, box
from shapely.strtree import STRtree

from v2.layers import detail
from v2.layers import geometry as G
from v2.layers import tree_forms
from v2.config import params
from v2.config.camera import from_uf, to_uf
from v2.layers.common import (C30, CLASS, LINE, R2, S30, VIEW, cam, grain, ink_mask, pal, project)
from v2.layers.raster import HeightField, bary, raster_ellipsoids, raster_tris, terrain_scan

# ground classes, lowest priority first (layer-01-ground.md rule 1); k byte = index
# "rock" and "drystone" are not OSM classes: they are a rock face (cliffs.rock_zone, from the scene's cliff cells) and
# a low face on it (a terrace's wall), whatever the land use says of them. "quay" is a river's stone edge: the outer
# strip of its area (EDGE_M; layer-03-water.md rule 4)
GROUND_CLASSES = ["none", "paved", "buildsite", "railground", "parking", "square", "grass", "cemetery", "garden",
                  "meadow", "scrub", "wood", "pitch", "water", "rock", "drystone", "quay"]
EDGE_M = 0.7                           # a river's stone edge: the outer strip of the river's area, this wide (m)
SHALLOW_M = 0.8                        # the paler band of shallows inside the drawn water's edge (m)
GREEN = {"grass", "cemetery", "garden", "meadow", "scrub", "wood", "pitch"}
URBAN = {"residential", "commercial", "retail", "industrial", "construction", "railway", "education", "religious",
         "civic", "institutional", "garages", "military"}
TREE_TYPES = ["deciduous_green", "deciduous_red", "conifer", "other"]
DU = cam()["mpp"]      # plan canvas: metres per column (= one screen column) and per row


def ground_class(tg: dict):
    lu, le, na, am = tg.get("landuse"), tg.get("leisure"), tg.get("natural"), tg.get("amenity")
    if na == "water" or tg.get("waterway") == "riverbank" or lu in ("reservoir", "basin") or tg.get("water"):
        return "water"
    if le in ("pitch", "track", "sports_centre", "stadium") and tg.get("surface") not in ("asphalt", "concrete", "paving_stones"):
        return "pitch"
    if lu == "forest" or na == "wood":
        return "wood"
    if na in ("scrub", "heath"):
        return "scrub"
    if lu in ("meadow", "farmland", "orchard", "vineyard", "greenfield") or na == "grassland":
        return "meadow"
    if le == "garden" or lu in ("allotments", "plant_nursery"):
        return "garden"
    if lu == "cemetery" or am == "grave_yard":
        return "cemetery"
    if lu in ("grass", "village_green", "recreation_ground", "flowerbed") or le in ("park", "playground", "dog_park"):
        return "grass"
    if tg.get("place") == "square" or tg.get("area:highway") or am == "marketplace":
        return "square"
    if am == "parking" and tg.get("parking", "surface") in ("surface", "lane", "street_side"):
        return "parking"
    if lu == "railway":
        return "railground"
    if lu in ("construction", "brownfield"):
        return "buildsite"
    return None


def colour_of(key: str) -> np.ndarray:
    """A palette colour 'group.name', or a blend 'a.b|c.d|t' (t of the second)."""
    if "|" in key:
        a, b, t = key.split("|")
        t = float(t)
        return pal(*a.split(".")) * (1 - t) + pal(*b.split(".")) * t
    return pal(*key.split("."))


@dataclass
class LayerTile:
    rgb: np.ndarray                      # (H, W, 3) uint8
    depth: np.ndarray                    # (H, W) float, inf = empty
    normal: np.ndarray                   # (H, W, 3)
    k: np.ndarray | None = None          # (H, W) uint8
    ids: np.ndarray | None = None        # (H, W) uint32: id << 8 | class
    extra: dict = field(default_factory=dict)


def empty(tile):
    H = W = tile.size
    return LayerTile(np.zeros((H, W, 3), np.uint8), np.full((H, W), np.inf), np.zeros((H, W, 3)),
                     np.zeros((H, W), np.uint8), np.zeros((H, W), np.uint32))


# ------------------------------------------------------------------------------------------------ plan canvas
class Canvas:
    """A plan raster of one tile in the (u, f) frame: column j = screen column j, rows every DU metres of f."""

    def __init__(self, tile, f0, f1):
        c = cam()
        self.u0 = c["frame"]["sx0"] + tile.px0 * c["mpp"]
        self.f0 = math.floor(f0 / DU) * DU - 2.0
        self.W = tile.size
        self.H = int(math.ceil((f1 - self.f0) / DU)) + 16
        oe, on = c["origin_en"]
        self.oe, self.on = oe, on

    def bounds_en(self):
        """The canvas's plan footprint as a polygon in (E, N)."""
        u = [self.u0, self.u0 + self.W * DU]
        f = [self.f0, self.f0 + self.H * DU]
        pts = [(uu, ff) for uu, ff in ((u[0], f[0]), (u[1], f[0]), (u[1], f[1]), (u[0], f[1]))]
        return Polygon([(self.oe + float(a), self.on + float(b)) for a, b in (from_uf(uu, ff) for uu, ff in pts)])

    def xy(self, e, n):
        le, ln = np.asarray(e) - self.oe, np.asarray(n) - self.on
        u, f = to_uf(le, ln)
        return (u - self.u0) / DU, (f - self.f0) / DU

    def geom(self, g):
        return shapely.transform(g, lambda a: np.column_stack(self.xy(a[:, 0], a[:, 1])))

    def sample(self, img: np.ndarray, u, f):
        j = np.clip(((u - self.u0) / DU).astype(np.int64), 0, self.W - 1)
        i = np.clip(((f - self.f0) / DU).astype(np.int64), 0, self.H - 1)
        return img[i, j]


def fill_mask(p, W: int, H: int):
    """The pixels of a W x H canvas whose centre lies in polygon `p` (canvas coordinates; holes left out), as
    (x0, y0, mask) for the part of the canvas the polygon's box covers, or None.

    An even-odd scanline fill on the pixels' centres, every crossing worked out from the polygon's own edges: the
    same pixels come out wherever the canvas begins, so a tile and its neighbour agree at their border. The image
    library's polygon fill does not: it rounds a vertex to a whole pixel, and a negative one (a vertex left of or
    above the canvas) towards zero, so an edge that leaves the canvas moved by up to a pixel with the tile, and
    with it a class's border on a steep bank by several screen pixels (S-ground, 26 Nov 2026)."""
    bx0, by0, bx1, by1 = p.bounds
    x0, y0 = max(int(math.floor(bx0)), 0), max(int(math.floor(by0)), 0)
    x1, y1 = min(int(math.ceil(bx1)) + 1, W), min(int(math.ceil(by1)) + 1, H)
    if x1 <= x0 or y1 <= y0:
        return None
    rows, xs = [], []
    for ring in [p.exterior, *p.interiors]:
        a = np.asarray(ring.coords, float)
        ax, ay, bx, by = a[:-1, 0], a[:-1, 1], a[1:, 0], a[1:, 1]
        lo, hi = np.minimum(ay, by), np.maximum(ay, by)
        r0 = np.maximum(np.ceil(lo - 0.5), y0).astype(np.int64)        # the rows whose centre lies in [lo, hi)
        r1 = np.minimum(np.ceil(hi - 0.5), y1).astype(np.int64)
        n = np.maximum(r1 - r0, 0)
        if not n.any():
            continue
        e = np.repeat(np.arange(len(n)), n)
        r = np.arange(n.sum()) - np.repeat(np.cumsum(n) - n, n) + r0[e]
        rows.append(r)
        xs.append(ax[e] + (r + 0.5 - ay[e]) / (by[e] - ay[e]) * (bx[e] - ax[e]))
    if not rows:
        return None
    r, x = np.concatenate(rows), np.concatenate(xs)
    j = np.clip(np.ceil(x - 0.5), x0, x1).astype(np.int64) - x0        # the first pixel whose centre is right of a crossing
    o = np.lexsort((x, r))                                              # along each row the crossings pair up: in, out
    r, j = r[o] - y0, j[o]
    start = np.r_[0, np.flatnonzero(np.diff(r)) + 1]
    nth = np.arange(len(r)) - np.repeat(start, np.diff(np.r_[start, len(r)]))
    d = np.zeros((y1 - y0, x1 - x0 + 1), np.int32)
    np.add.at(d, (r, j), np.where(nth % 2 == 0, 1, -1))
    return x0, y0, np.cumsum(d, axis=1)[:, :-1] > 0


def fill_geom(img: Image.Image, g, value):
    """Fill a (canvas-space) polygon or multipolygon, holes left as they were (fill_mask: the same wherever the
    canvas begins)."""
    for p in getattr(g, "geoms", [g]):
        if p.geom_type != "Polygon" or p.is_empty:
            continue
        m = fill_mask(p, img.width, img.height)
        if m is None:
            continue
        x0, y0, mask = m
        img.paste(value, (x0, y0, x0 + mask.shape[1], y0 + mask.shape[0]), Image.fromarray(mask))


# ------------------------------------------------------------------------------------------------ renderer
def hold_water(mnt, e0, n0, step, polys):
    """The terrain grid with every water area held at a flat level: the lowest terrain round it locally (a 25 m
    minimum filter of the bank heights, so a reach is flat between weirs), never above the bank. Returns (heights,
    the cells whose centre is in water).

    The water's level is held on every cell whose centre is in the water or within a cell's diagonal of it (those
    take the level of the water cell nearest to them), so the terrain read between the cells is as flat as the
    water at every point of the water area, up to its edge: the water's edge
    is the area's own line, and the bank rises outside it. (Held on the cells in the water only, the bank's
    rise began inside the area, and the water drawn on it showed the grid's steps as teeth up the far bank:
    the owner, 25 Nov 2026, "the rivers are not good".)"""
    z = np.asarray(mnt).astype(np.float64).copy()
    h, w = z.shape
    mask = np.zeros(z.shape, bool)
    held = np.zeros(z.shape, bool)
    if polys:
        ee = e0 + (np.arange(w) + 0.5) * step
        nn = n0 + (np.arange(h) + 0.5) * step
        E, N = np.meshgrid(ee, nn)
        for p, into in [(q, mask) for q in polys] + [(q.buffer(step * 2 ** 0.5), held) for q in polys]:
            x0, y0, x1, y1 = p.bounds
            j0, j1 = np.searchsorted(ee, [x0, x1])
            i0, i1 = np.searchsorted(nn, [y0, y1])
            if j1 <= j0 or i1 <= i0:
                continue
            into[i0:i1, j0:j1] |= shapely.contains_xy(p, E[i0:i1, j0:j1], N[i0:i1, j0:j1])
        if mask.any():
            bank = ndimage.binary_dilation(mask, iterations=3) & ~mask
            zb = np.where(bank, z, np.inf)
            k = max(3, int(round(25 / step)) | 1)
            lvl = ndimage.minimum_filter(zb, size=k)
            # spread the bank levels into the water (nearest bank cell), then hold the water at that level
            idx = ndimage.distance_transform_edt(~np.isfinite(lvl), return_distances=False, return_indices=True)
            lvl = lvl[tuple(idx)]
            z = np.where(mask, np.minimum(z, lvl), z)
            # ... and the cells round it at the level of the water next to them (never raised)
            idx = ndimage.distance_transform_edt(~mask, return_distances=False, return_indices=True)
            z = np.where(held & ~mask, np.minimum(z, z[tuple(idx)]), z)
    return z, mask


class Renderer:
    """Draws any code layer's tile from a scene. `omit` names layers whose own inputs are left out (to prove the
    others never use them); `ground_osm` and `transport_osm` are the shared OSM fetches (paths)."""

    PRIVATE = {"ground": "ground_osm", "relief": "walls", "water": "water_draw", "transport": "transport_draw",
               "buildings": "buildings", "structures": "structures", "trees": "trees", "trees_bare": "trees"}

    def __init__(self, scene, ground_osm=None, transport_osm=None, omit=frozenset(), art=None):
        from v2.config.art import art_method
        self.scene = scene
        from v2.layers import common
        common.PAINTED = params()["photo_paint"]["palette"] if getattr(scene, "paint", None) is not None else {}
        self.art = art or art_method()
        self.ground_osm_path = ground_osm
        self.transport_osm_path = transport_osm
        self.omit = set(omit)
        self._tcache = {}

    def _guard(self, layer):
        if layer in self.omit:
            raise RuntimeError(f"layer {layer} is switched off in this renderer; another layer asked for its inputs")

    # ---------------------------------------------------------------- shared: terrain with the water levels
    @cached_property
    def water_polys(self):
        from shapely.geometry import Polygon as P
        out = []
        for a in self.scene.water["areas"]:
            for rings in a["rings"]:
                p = P(rings[0], rings[1:])
                out.append(p if p.is_valid else p.buffer(0))
        return out

    @cached_property
    def water_kinds(self):
        """The kind (river, pond, ...) of each polygon of water_polys."""
        return [a.get("kind") for a in self.scene.water["areas"] for _ in a["rings"]]

    @cached_property
    def water_rivers(self):
        """The water areas that are rivers: they have a stone edge."""
        return [p for kind, p in zip(self.water_kinds, self.water_polys) if kind == "river"]

    @cached_property
    def water_drawn(self):
        """The areas drawn as water: a river's area drawn in by EDGE_M (the strip left along its banks is its stone
        edge, drawn by the ground layer as "quay": the owner, 26 Nov 2026, of two samples chose the stone edge, as
        v1's river has); every other water area to its own line."""
        out = [p.buffer(-EDGE_M) if kind == "river" else p for kind, p in zip(self.water_kinds, self.water_polys)]
        return [p for p in out if not p.is_empty]

    @cached_property
    def water_inner(self):
        """The drawn water drawn in by SHALLOW_M: outside it and inside the water lie the shallows along the banks."""
        out = [p.buffer(-SHALLOW_M) for p in self.water_drawn]
        return [p for p in out if not p.is_empty]

    @cached_property
    def casemate_openings(self):
        """The gun branches of the casemates' hand model (cliffs.gun_branches): where each comes out of a rock face
        an opening is drawn on the face."""
        from v2.layers import cliffs
        from v2.layers.tunnels import CASEMATES
        return cliffs.gun_branches(json.loads(CASEMATES.read_text())) if CASEMATES.exists() else []

    def rock_rgb(self, e, n, z):
        """A rock face's colours at world points: the rock (cliffs.rock) with the casemates' openings in it."""
        from v2.layers import cliffs
        c = cliffs.rock(e, n, z)
        if self.casemate_openings:
            c[cliffs.openings(e, n, z, self.casemate_openings)] = pal("relief", "casemate_opening")
        return c

    @cached_property
    def hf(self) -> HeightField:
        """The LiDAR terrain, with every water area held at a flat level (hold_water)."""
        T = self.scene.terrain
        e0, n0, step = float(T["e0"]), float(T["n0"]), float(T["step"])
        z, self.water_grid = hold_water(T["mnt"], e0, n0, step, self.water_polys)
        return HeightField(z, e0, n0, step)

    @cached_property
    def hf_smooth(self) -> HeightField:
        """The terrain smoothed over about 1.5 m: the land's form for the relief drawing."""
        hf = self.hf
        return HeightField(ndimage.gaussian_filter(hf.z, 1.5 / hf.step), hf.e0, hf.n0, hf.step)

    def terrain(self, tile):
        key = (tile.tx, tile.ty, tile.apron)
        if key not in self._tcache:
            if len(self._tcache) > 2:
                self._tcache.clear()
            zmin, zmax = self.scene.z_range
            r = terrain_scan(self.hf, tile, zmin - 1, zmax + 1)
            r["inarea"] = r["hit"].copy()
            if r["hit"].any():
                r["inarea"][r["hit"]] = shapely.contains_xy(self.scene.polygon, r["e"][r["hit"]], r["n"][r["hit"]])
            nrm = np.zeros(r["e"].shape + (3,))
            nv = self.hf.normal(r["e"][r["hit"]], r["n"][r["hit"]])
            # a seen surface faces the camera; the gradient (over a grid cell) can lean past the view ray on a
            # crest: bend it back to grazing (the light is then that of a surface seen edge-on)
            w = -VIEW
            dot = nv @ w
            back = dot < 0.02
            if back.any():
                nv[back] = nv[back] + (0.02 - dot[back])[:, None] * w
                nv[back] /= np.linalg.norm(nv[back], axis=1, keepdims=True)
            nrm[r["hit"]] = nv
            r["normal"] = nrm
            self._tcache[key] = r
        return self._tcache[key]

    @cached_property
    def rock_grids(self):
        """On the terrain's grid: where a rock face is (cliffs.rock_zone), and where the face is a low one."""
        from v2.config import params
        from v2.layers import cliffs
        T = self.scene.terrain
        step = float(T["step"])
        face = cliffs.rock_zone(T["cls"], T["slope"], step, params()["terrain"]["steep_deg"])
        # a narrow strip of bare ground inside a face is rock too (cliffs.ledges); a lawn or a garden on a ledge
        # stays (the photo's reading, scene/groundcover.py)
        strip = cliffs.ledges(face, step)
        gc = self.scene.groundcover
        if gc is not None and strip.any():
            from v2.data.scene.groundcover import vegetated
            ii, jj = np.nonzero(strip)
            green = vegetated(gc, float(T["e0"]) + (jj + 0.5) * step, float(T["n0"]) + (ii + 0.5) * step)
            strip[ii[green], jj[green]] = False
        zone = face | strip
        # a big bare steep slope that runs on from a face is the face (cliffs.bare_slopes): the photo's reading again
        if gc is not None:
            from v2.data.scene.groundcover import vegetated
            ii, jj = np.nonzero((np.asarray(T["slope"], float) >= params()["terrain"]["steep_deg"]) & ~zone)
            ee, nn = float(T["e0"]) + (jj + 0.5) * step, float(T["n0"]) + (ii + 0.5) * step
            seen = np.load(self.scene.part("groundcover") / "groundcover.npz")["photo"] > 0      # where the photo is
            gi, gj = (np.round(a).astype(int) for a in gc.ij(ee, nn))
            ok = (gi >= 0) & (gi < seen.shape[0]) & (gj >= 0) & (gj < seen.shape[1])
            ok[ok] = seen[gi[ok], gj[ok]]
            bare = np.zeros(zone.shape, bool)
            bare[ii, jj] = ok & ~vegetated(gc, ee, nn)
            more = cliffs.bare_slopes(zone, bare, step)
            zone, face = zone | more, face | more
        low = cliffs.tall_faces(zone, face & (cliffs.face_height(T["mnt"], step) < cliffs.LOW_FACE_M), step)
        r = max(int(round(cliffs.ZONE["wall_reach_m"] / step)), 1)
        yy, xx = np.ogrid[-r:r + 1, -r:r + 1]
        near = ndimage.binary_dilation(zone, structure=xx * xx + yy * yy <= r * r)
        return zone, low, near, face

    @cached_property
    def town_soft(self):
        """The faces that are built walls (cliffs.town_faces), as a smooth field on the terrain's grid."""
        from v2.data.scene.grid import soft_mask
        from v2.layers import cliffs
        T = self.scene.terrain
        step, zone = float(T["step"]), self.rock_grids[0]
        town = np.zeros(zone.shape, bool)
        ii, jj = np.nonzero(zone)
        urban = self.ground_polys[1]
        if len(ii) and not urban.is_empty:
            shapely.prepare(urban)
            town[ii, jj] = shapely.contains_xy(urban, float(T["e0"]) + (jj + 0.5) * step, float(T["n0"]) + (ii + 0.5) * step)
        built = cliffs.town_faces(zone, cliffs.face_height(T["mnt"], step), town, step)
        r = 2                                               # the soft border of the face itself lies inside it
        return soft_mask(ndimage.binary_dilation(built, iterations=r), cliffs.ZONE["edge_m"] / step)

    def town_at(self, e, n):
        """True at world points on (or just beside) a built face."""
        from v2.data.scene.grid import read_soft
        gi, gj = self.hf.ij(np.asarray(e, float), np.asarray(n, float))
        return read_soft(self.town_soft, gi, gj)

    def near_rock(self, e, n):
        """True at world points within cliffs.ZONE["wall_reach_m"] of a rock face (in plan): a wall there is part of
        the face and is not drawn as a wall."""
        near = self.rock_grids[2]
        gi, gj = self.hf.ij(np.asarray(e, float), np.asarray(n, float))
        ci = np.clip(np.round(np.nan_to_num(gi)).astype(int), 0, near.shape[0] - 1)
        cj = np.clip(np.round(np.nan_to_num(gj)).astype(int), 0, near.shape[1] - 1)
        return near[ci, cj]

    @cached_property
    def rock_soft(self):
        """The rock face and the low faces as smooth fields on the terrain's grid (grid.soft_mask, over
        cliffs.ZONE["edge_m"]): a face's border is a smooth line and not the grid's staircase (the owner, 26 Nov
        2026, of a cliff's saw-toothed top: "what about the rough edges")."""
        from v2.data.scene.grid import soft_mask
        from v2.layers import cliffs
        T = self.scene.terrain
        step = float(T["step"])
        s = cliffs.ZONE["edge_m"] / step
        zone, low, _, face = self.rock_grids
        # low: the low faces as built above, and off the face any low ground (so a face's low border stays smooth)
        return (soft_mask(zone, s),
                soft_mask(low | (~zone & (cliffs.face_height(T["mnt"], step) < cliffs.LOW_FACE_M)), s),
                soft_mask(face, s))

    def rock_face_en(self, e, n, ledges=True):
        """(rock face, low face) at world points, in plan. `ledges` False: the faces proper, without the narrow
        strips of ground inside them (cliffs.ledges)."""
        from v2.data.scene.grid import read_soft
        zf, lf, ff = self.rock_soft
        gi, gj = self.hf.ij(np.asarray(e, float), np.asarray(n, float))
        rock = read_soft(zf if ledges else ff, gi, gj)
        return rock, rock & read_soft(lf, gi, gj)

    def rock_at(self, t):
        """(rock face, low face) at each pixel of a terrain scan; False off the area."""
        rock, low = self.rock_face_en(t["e"], t["n"])
        return rock & t["inarea"], low & t["inarea"]

    def terrain_class(self, t):
        """The scene's terrain class (0 ground, 1 steep, 2 cliff) at each pixel of a terrain scan; 0 off the area."""
        T = self.scene.terrain
        gi, gj = self.hf.ij(t["e"], t["n"])
        ci = np.clip(np.round(np.nan_to_num(gi)).astype(int), 0, T["cls"].shape[0] - 1)
        cj = np.clip(np.round(np.nan_to_num(gj)).astype(int), 0, T["cls"].shape[1] - 1)
        return np.where(t["inarea"], T["cls"][ci, cj], 0)

    def _canvas(self, tile, t, extra_f=()):
        ff = np.r_[t["f"][t["inarea"]], np.asarray(extra_f, float)]
        if not len(ff):
            return None
        return Canvas(tile, float(ff.min()), float(ff.max()))

    # ---------------------------------------------------------------- layer 1: ground
    @cached_property
    def ground_polys(self):
        """(class, polygon) for every OSM land-use area near the area, and the built-up land (urban land uses)."""
        if "ground" in self.omit:
            return [], Polygon()
        from v2.data.geo import osm_area_en
        g = json.loads(self.ground_osm_path.read_text())
        clip = self.scene.polygon.buffer(200)
        out, urban = [], []
        for el in g["elements"]:
            if el["type"] not in ("way", "relation"):
                continue
            tg = el.get("tags", {})
            cl = ground_class(tg)
            isurb = tg.get("landuse") in URBAN
            if cl is None and not isurb:
                continue
            p = osm_area_en(el)
            if p is None or not p.intersects(clip):
                continue
            p = p.intersection(clip)
            if cl:
                out.append((cl, p))
            if isurb:
                urban.append(p)
        if self.transport_osm_path is not None:
            t = json.loads(self.transport_osm_path.read_text())
            for el in t["elements"]:
                tg = el.get("tags", {})
                if el["type"] == "way" and tg.get("area") == "yes" and tg.get("highway") in ("pedestrian", "footway", "service"):
                    p = osm_area_en(el)
                    if p is not None and p.intersects(clip):
                        out.append(("parking" if tg["highway"] == "service" else "square", p.intersection(clip)))
        from shapely.ops import unary_union
        return out, unary_union(urban) if urban else Polygon()

    @cached_property
    def ground_tree(self):
        polys, _ = self.ground_polys
        return STRtree([p for _, p in polys]) if polys else None

    def ground(self, tile) -> LayerTile:
        self._guard("ground")
        t = self.terrain(tile)
        out = empty(tile)
        m = t["inarea"]
        if not m.any():
            return out
        cv = self._canvas(tile, t)
        polys, urban = self.ground_polys
        footprint = cv.bounds_en()
        cls = Image.new("L", (cv.W, cv.H), GROUND_CLASSES.index("meadow"))
        if not urban.is_empty and urban.intersects(footprint):
            fill_geom(cls, cv.geom(urban), GROUND_CLASSES.index("paved"))   # whole polygons: a cut would differ per tile
        if self.ground_tree is not None:
            hits = sorted(self.ground_tree.query(footprint), key=lambda i: GROUND_CLASSES.index(polys[i][0]))
            for i in hits:
                c, p = polys[i]
                fill_geom(cls, cv.geom(p), GROUND_CLASSES.index(c))
        cls = np.asarray(cls)
        k = np.zeros(m.shape, np.uint8)
        k[m] = cv.sample(cls, t["u"][m], t["f"][m])
        # land OSM does not class, inside the built-up area: a lawn where the orthophoto shows vegetated ground
        # (scene/groundcover.py: the photo classes, it never colours), paving elsewhere
        un = m & (k == GROUND_CLASSES.index("paved"))
        gc = self.scene.groundcover
        if gc is not None and un.any():
            from v2.data.scene.groundcover import vegetated
            sub = k[un]
            sub[vegetated(gc, t["e"][un], t["n"][un])] = GROUND_CLASSES.index("grass")
            k[un] = sub
        # bare rock: a rock face from its top to its foot (cliffs.rock_zone: the scene's cliff cells, the steep cells
        # beside them and the small gaps between them), except under water
        # a river's stone edge: the outer strip of the river's area (whole polygons, the same in every tile)
        if self.water_rivers:
            ring = Image.new("L", (cv.W, cv.H), 0)
            for p in self.water_rivers:
                if p.intersects(footprint):
                    fill_geom(ring, cv.geom(p), 1)
            for p in self.water_drawn:
                if p.intersects(footprint):
                    fill_geom(ring, cv.geom(p), 0)
            quay = np.zeros(m.shape, bool)
            quay[m] = cv.sample(np.asarray(ring), t["u"][m], t["f"][m]) > 0
            k[quay] = GROUND_CLASSES.index("quay")
        rockface, lowface = self.rock_at(t)
        rockface &= m & (k != GROUND_CLASSES.index("water")) & (k != GROUND_CLASSES.index("quay"))
        k[rockface] = GROUND_CLASSES.index("rock")
        k[rockface & lowface] = GROUND_CLASSES.index("drystone")
        lut = np.zeros((len(GROUND_CLASSES), 3))
        for i, c in enumerate(GROUND_CLASSES[1:], 1):
            lut[i] = pal("water", "river") if c == "water" else pal("ground", c)
        px, py = tile.centres
        rgb = lut[k] * grain(px, py, 0.03, seed=1)[..., None]
        # the classes' drawn detail (paving, lawns, rock), from each pixel's place on the terrain: never from light
        PX, PY = np.meshgrid(px, py)
        rgb[m] = detail.ground_detail(rgb[m], k[m], GROUND_CLASSES, t["e"][m], t["n"][m], t["z"][m], PX[m], PY[m])
        # rock: one pale face with a few big clefts, and the casemates' openings; a low face (a terrace's wall) is
        # dry stone (cliffs.py)
        from v2.layers import cliffs
        hi_, lo_ = rockface & ~lowface, rockface & lowface
        if hi_.any():
            rgb[hi_] = self.rock_rgb(t["e"][hi_], t["n"][hi_], t["z"][hi_])
        if lo_.any():
            rgb[lo_] = cliffs.dry_stone(t["e"][lo_], t["n"][lo_], t["z"][lo_])
        if rockface.any():
            wall_ = rockface.copy()
            wall_[rockface] = self.town_at(t["e"][rockface], t["n"][rockface])
            rgb[wall_] = cliffs.town_wall(t["e"][wall_], t["n"][wall_], t["z"][wall_])
        # class borders: soft ink (40%), one map pixel wide, where the class changes to the right or below
        eh, ev = np.zeros(m.shape, bool), np.zeros(m.shape, bool)
        eh[:, :-1] = (k[:, :-1] != k[:, 1:]) & m[:, :-1] & m[:, 1:]
        ev[:-1, :] = (k[:-1, :] != k[1:, :]) & m[:-1, :] & m[1:, :]
        edge = ink_mask(eh, ev, False, False) & m
        ink = pal("ink", "line_soft")
        rgb[edge] = rgb[edge] * 0.6 + ink * 0.4
        out.rgb = np.clip(np.round(rgb), 0, 255).astype(np.uint8) * m[..., None]
        out.depth = np.where(m, t["depth"], np.inf)
        out.normal = t["normal"] * m[..., None]
        out.k = k
        out.ids = np.where(m, CLASS["ground"], 0).astype(np.uint32)
        return out

    # ---------------------------------------------------------------- layer 2: relief
    @cached_property
    def walls_geo(self):
        if "relief" in self.omit:
            return G.Mesh().done()
        return G.wall_mesh(self.scene, poly=self.scene.polygon, ground=self.hf.sample, on_face=self.wall_on_face)

    def wall_on_face(self, e, n, step_m):
        """Along one wall sampled every step_m: the samples that are part of a rock face and not drawn as a wall
        (cliffs.wall_on_face)."""
        from v2.layers import cliffs
        return cliffs.wall_on_face(self.near_rock(e, n), step_m)

    def relief(self, tile) -> LayerTile:
        """A multiply layer: form shading from a fixed north-west light (never the sun), capped so flat ground is
        untouched, fall-line hatching on steep ground and cliffs, and the measured walls as stone faces."""
        self._guard("relief")
        t = self.terrain(tile)
        out = empty(tile)
        m = t["inarea"]
        H = W = tile.size
        fac = np.ones((H, W, 3))
        k = np.zeros((H, W), np.uint8)
        if m.any():
            n = np.zeros(m.shape + (3,))
            n[m] = self.hf_smooth.normal(t["e"][m], t["n"][m])     # the form, not the LiDAR's grain
            light = np.array([-0.5, 0.5, math.sqrt(0.5)])
            light /= np.linalg.norm(light)
            shade = n @ light
            raw = np.degrees(np.arccos(np.clip(t["normal"][..., 2], -1, 1)))      # the surface's own slope
            slope = np.minimum(np.degrees(np.arccos(np.clip(n[..., 2], -1, 1))), raw)
            ramp = np.clip((slope - 3.5) / 9.0, 0, 1)        # flat (< 3 deg, with room for the normal's coding): 1
            f1 = np.clip(1 + 0.9 * (shade - light[2]) * ramp, 0.62, 1.0)
            # a rock face carries its own form (its pillars' flanks, cliffs.py): no form shading on it
            rockface = self.rock_at(t)[0]
            f1 = np.where(rockface, 1.0, f1)
            fac *= f1[..., None]
            # steep and cliff classes of the scene (scene_terrain: slope >= 35 deg; cliff >= 60 deg with a drop)
            tcls = self.terrain_class(t)
            k[m] = 1
            steep = m & (tcls >= 1) & (raw >= 3.5)
            if steep.any():
                gx, gy = -n[..., 0], -n[..., 1]
                gl = np.maximum(np.hypot(gx, gy), 1e-9)
                tx, ty = -gy / gl, gx / gl                              # along the contour
                # steep ground: fall-line hatching and a rock tint. Cliffs are layer 1's bare rock (its beds and
                # joints are drawn there), so here they get the form shading only
                phase = (t["e"] * tx + t["n"] * ty) / 1.1
                line = np.abs(phase - np.round(phase)) < 0.13
                hatch = pal("relief", "hatch") / 255
                rock = pal("relief", "rock") / 255
                slope1 = steep & (tcls == 1) & ~rockface         # ... and no hatching: a face is rock to its edge
                fac = np.where(slope1[..., None], fac * (0.15 * rock + 0.85), fac)
                h = slope1 & line
                fac[h] = fac[h] * (0.45 + 0.55 * hatch)
                k[steep] = 2
        depth = np.where(m, t["depth"], np.inf)
        normal = t["normal"] * m[..., None]
        rgb = np.clip(np.round(fac * 255), 0, 255)
        ids = np.where(m, CLASS["ground"], 0).astype(np.uint32)
        # the walls, with their own depth (stone faces and an ink top), drawn where nearer than the terrain
        W3 = self.walls_geo
        if len(W3["T"]):
            zb = np.full((H, W), np.inf)
            tb = np.full((H, W), -1, np.int64)
            sel, P, dd, Tl = self._mesh_in_tile(W3, tile)
            raster_tris(P, dd - 0.15, Tl, W, H, zb, tb)             # 15 cm towards the camera: on the terrain step
            got = tb >= 0
            tsel = sel[tb[got]]
            near = zb[got] < depth[got] + 1.0          # a wall stands on a step the 0.5 m terrain rounds off
            # a wall on or beside a rock face is not drawn: the face is drawn, as rock, and is one thing (the owner,
            # 26 Nov 2026: a wall's stonework, top and foot lines over the Bock's rock "does not make sense")
            near &= ~self.rock_at(t)[0][got]
            gi = np.flatnonzero(got.ravel())[near]
            tt = tsel[near]
            nrm, _ = G.tri_normals(W3["V"], W3["T"][sel])
            nrm = nrm[tb[got][near]]
            cols = np.array([colour_of(c) for c in W3["col_keys"]])
            nn = nrm * np.sign(-(nrm @ VIEW))[:, None]
            # the faces' stone: coursed masonry on built walls, bedded rock on cliffs and embankments (from each
            # pixel's place on the face); the top band stays ink
            from v2.layers.common import unproject
            pxc, pyc = tile.centres
            rr_, cc_ = np.unravel_index(gi, (H, W))
            wx, wy, wz = unproject(pxc[cc_], pyc[rr_], zb.reshape(-1)[gi] + 0.15)
            natural = np.array([w["kind"] in ("natural=cliff", "man_made=embankment") for w in self.scene.walls], bool)
            face = np.abs(nn[:, 2]) < 0.3
            nat = natural[W3["obj"][tt]] & face
            wcol = cols[W3["col"][tt]].astype(float)
            from v2.layers import cliffs
            if nat.any():
                wcol[nat] = self.rock_rgb(wx[nat], wy[nat], wz[nat])
            built = face & ~nat
            if built.any():
                wcol[built] = cliffs.masonry(np.column_stack([wx, wy, wz])[built], nn[built])
            rgb.reshape(-1, 3)[gi] = np.clip(np.round(wcol), 0, 255)
            depth.reshape(-1)[gi] = zb.reshape(-1)[gi]
            normal.reshape(-1, 3)[gi] = nn
            k.reshape(-1)[gi] = 3
            ids.reshape(-1)[gi] = (W3["obj"][tt].astype(np.uint32) << 8) | CLASS["wall"]
        out.rgb = rgb.astype(np.uint8)
        out.depth, out.normal, out.k, out.ids = depth, normal, k, ids
        return out

    # ---------------------------------------------------------------- layer 3: water
    def water(self, tile) -> LayerTile:
        self._guard("water")
        t = self.terrain(tile)
        out = empty(tile)
        m = t["inarea"]
        if not m.any() or not self.water_drawn:
            return out
        cv = self._canvas(tile, t)
        img = Image.new("L", (cv.W, cv.H), 0)
        fp = cv.bounds_en()
        for p in self.water_drawn:
            if p.intersects(fp):
                fill_geom(img, cv.geom(p), 1)
        wm = np.zeros(m.shape, bool)
        wm[m] = cv.sample(np.asarray(img), t["u"][m], t["f"][m]) > 0
        if not wm.any():
            return out
        rgb = np.zeros(m.shape + (3,))
        rgb[wm] = pal("water", "river")
        # the shallows: a paler band along the bank, SHALLOW_M wide (the drawn water drawn in by that much: whole
        # polygons, so the band is the same in every tile)
        deep = Image.new("L", (cv.W, cv.H), 0)
        for p in self.water_inner:
            if p.intersects(fp):
                fill_geom(deep, cv.geom(p), 1)
        sh = wm.copy()
        sh[m] &= cv.sample(np.asarray(deep), t["u"][m], t["f"][m]) == 0
        rgb[sh] = pal("water", "shallow")
        edge = np.zeros(m.shape, bool)
        nb = np.zeros(m.shape, bool)
        nb[:, :-1] |= ~wm[:, 1:]; nb[:, 1:] |= ~wm[:, :-1]; nb[:-1, :] |= ~wm[1:, :]; nb[1:, :] |= ~wm[:-1, :]
        edge = wm & nb
        rgb[edge] = pal("water", "bank")
        out.rgb = np.round(rgb).astype(np.uint8)
        out.depth = np.where(wm, t["depth"], np.inf)
        nrm = np.zeros(m.shape + (3,))
        nrm[wm] = (0, 0, 1)
        out.normal = nrm
        out.k = wm.astype(np.uint8)
        out.ids = np.where(wm, CLASS["water"], 0).astype(np.uint32)
        return out

    # ---------------------------------------------------------------- layer 4: transport
    @cached_property
    def edges(self):
        return self.scene.graph["edges"]

    @cached_property
    def deck_masks(self):
        """Per edge, per sample: drawn at its profile as a deck, or on the terrain (geometry.deck_mask). Shared by
        layer 4 (the deck surfaces), layer 6 (the abutments under raised approaches), layer 9 and the checks."""
        bridge_nodes = {int(e[k]) for e in self.edges if e["structure"] == "bridge" for k in ("a", "b")}
        return [G.deck_mask(e, self.hf.sample, (int(e["a"]) in bridge_nodes, int(e["b"]) in bridge_nodes))
                for e in self.dense_edges]

    @cached_property
    def dense_edges(self):
        """The graph's edges resampled every 0.5 m (geometry.densify): the pieces of layer 4 and 6 are cut on them."""
        return [G.densify(e) for e in self.edges]

    @cached_property
    def face_ways(self):
        """The ids of the paths and steps that lie on a rock face (not a low one) along cliffs.ZONE["way_share"] or
        more of their length. Such a way runs on a wall or a ledge the ground model does not hold; drawn on the model
        it falls down the face or hangs before it. It is not drawn, in any layer (the owner, 26 Nov 2026, of the
        lines and the footbridge across the Bock's rock: "what is this?"). From the terrain and the graph, which
        every layer shares."""
        from v2.layers.cliffs import ZONE
        out = set()
        for e, d in zip(self.edges, self.dense_edges):
            if e["mode"] not in ("path", "steps") or e["structure"] in ("tunnel", "indoor", "elevator"):
                continue
            en = np.asarray(d["en"], float)
            if len(en) < 2:
                continue
            rock, low = self.rock_face_en(en[:, 0], en[:, 1], ledges=False)     # a ledge holds a way: _held
            if (rock & ~low).mean() >= ZONE["way_share"]:
                out.add(e["id"])
        return out

    @cached_property
    def surfaces(self):
        """Per drawn piece of an edge: (index, style, polygon of its surface, centre line, on a deck). Tunnels and
        indoor ways are not drawn. An edge is cut where it leaves the terrain for a deck (geometry.pieces)."""
        if "transport" in self.omit:
            return []
        out = []
        for i, e in enumerate(self.edges):
            if e["structure"] in ("tunnel", "indoor", "elevator") or e["mode"] == "elevator" or e["id"] in self.face_ways:
                continue
            en = np.array(self.dense_edges[i]["en"], float)
            if len(en) < 2:
                continue
            style = surface_style(e)
            w = float(e["width"])
            parts = G.pieces(self.deck_masks[i])
            for deck, i0, i1 in parts:
                line = LineString(en[i0:i1 + 1])
                # a piece on the terrain runs 0.5 m on under the deck next to it (hidden there by the deck, which is
                # nearer at the joint), so no rounding at the joint leaves a sliver of ground between them
                drape = line if deck else extend_line(en, i0, i1, 0.5)
                # round ends where a way ends (junctions), flat where it continues as the other kind of piece
                cap = "flat" if e["mode"] in ("rail", "tram", "funicular") or len(parts) > 1 else "round"
                poly = drape.buffer(w / 2, cap_style=cap, join_style="round", quad_segs=6)
                if cap == "flat" and e["mode"] not in ("rail", "tram", "funicular"):
                    ends = [Point(en[k]).buffer(w / 2, quad_segs=6) for k, last in ((0, i0 == 0), (-1, i1 == len(en) - 1)) if last]
                    if ends:
                        poly = shapely.union_all([poly] + ends)
                out.append((i, style, poly, line, deck))
        return out

    @cached_property
    def surface_tree(self):
        return STRtree([s[2] for s in self.surfaces]) if self.surfaces else None

    @cached_property
    def decks(self):
        if "transport" in self.omit:
            return G.Mesh().done()
        return G.deck_mesh(self.scene, masks=self.deck_masks, edges=self.dense_edges,
                           edge_ok=lambda e: e["id"] not in self.face_ways)

    @cached_property
    def portals(self):
        if "transport" in self.omit:
            return G.Mesh().done()
        return G.portal_mesh(self.scene, ceiling=self.deck_ceiling)

    def deck_ceiling(self, e, n, z, r, thickness=1.0):
        """The lowest underside (deck top - thickness, as layer 6 builds it) of a deck within r m (plan) of (e, n)
        and above z + 0.5 m; inf if none."""
        D = self.decks
        if not len(D["V"]):
            return np.inf
        V, T = D["V"], D["T"]
        cand = np.flatnonzero((np.hypot(V[T, 0] - e, V[T, 1] - n).min(1) <= r + 15) & (V[T, 2].min(1) > z + 0.5))
        disc = Point(e, n).buffer(r)
        zs = [V[T[t], 2].min() for t in cand if disc.intersects(Polygon(V[T[t], :2]))]
        return float(min(zs)) - thickness if zs else np.inf

    def _draw_transport(self, cv, bridge: bool):
        """The transport canvas (colour, ids) for ground-level ways or for bridge decks."""
        fp = cv.bounds_en()
        rgb = Image.new("RGB", (cv.W, cv.H), (0, 0, 0))
        ids = Image.new("I", (cv.W, cv.H), 0)
        has = Image.new("L", (cv.W, cv.H), 0)
        if self.surface_tree is None:
            return np.asarray(rgb), np.asarray(ids), np.asarray(has)
        hits = [self.surfaces[i] for i in self.surface_tree.query(fp)]
        other = [(i, line) for i, _, _, line, deck in hits
                 if deck != bridge and self.edges[i].get("crossing") == "zebra"]
        hits = [h for h in hits if h[4] == bridge]
        hits.sort(key=lambda h: STYLE_ORDER.index(h[1]))
        ink = tuple(int(x) for x in np.round(pal("ink", "line_soft") * 0.45 + pal("ground", "paved") * 0.55))
        d_rgb, d_ids, d_has = ImageDraw.Draw(rgb), ImageDraw.Draw(ids), ImageDraw.Draw(has)
        px1 = 1 / DU
        # pass 1: casings (outline) and kerbs, pass 2: surfaces, pass 3: markings
        kerbed = {i for i, style, *_ in hits if has_kerb(self.edges[i], style)}
        for i, style, poly, line, _ in hits:
            g = cv.geom(poly.buffer(0.18 + (KERB_M if i in kerbed else 0), quad_segs=4))
            fill_geom(rgb, g, ink)
            fill_geom(ids, g, (i + 1) << 8 | STYLE_CLASS[style])
            fill_geom(has, g, 1)
        for i, style, poly, line, _ in hits:                     # kerbstones: a pale edge outside the carriageway
            if i in kerbed:
                fill_geom(rgb, cv.geom(poly.buffer(KERB_M, quad_segs=4)), _c("transport.kerb"))
        for i, style, poly, line, _ in hits:
            e = self.edges[i]
            g = cv.geom(poly)
            fill_geom(rgb, g, tuple(int(x) for x in np.round(STYLE_COLOUR[style]())))
            fill_geom(ids, g, (i + 1) << 8 | STYLE_CLASS[style])
            fill_geom(has, g, 1)
        for i, style, poly, line, _ in hits:
            e = self.edges[i]
            en = np.array(line.coords)
            if style in ("rail", "funicular", "tram"):
                gauge = 1.435 if style != "funicular" else 1.0
                if style == "rail":
                    for s, t0 in sleepers(en, 0.65):
                        a = s - t0 * 1.3
                        b = s + t0 * 1.3
                        d_rgb.line([tuple(cv_xy(cv, a)), tuple(cv_xy(cv, b))], fill=_c("transport.sleeper"), width=2 * LINE)
                col = _c("transport.rail") if style != "tram" else _c("transport.tram")
                for off in (gauge / 2, -gauge / 2):
                    o = offset_line(en, off)
                    d_rgb.line([tuple(cv_xy(cv, p)) for p in o], fill=col, width=LINE)
            elif style == "steps":
                for s, t0 in sleepers(en, 0.32):
                    w = float(e["width"]) / 2
                    d_rgb.line([tuple(cv_xy(cv, s - t0 * w)), tuple(cv_xy(cv, s + t0 * w))],
                               fill=_c("transport.steps|ink.line|0.35"), width=LINE)
            elif style == "road":
                lanes = int(float(e.get("lanes") or 1))
                oneway = str(e.get("oneway")) == "True"
                w = float(e["width"])
                if lanes >= 2 and w >= 5.5:
                    if oneway:
                        offs = [w / 2 - k * w / lanes for k in range(1, lanes)]
                    else:
                        offs = [0.0]
                    for off in offs:
                        o = offset_line(en, off) if off else en
                        for a, b in dashes(o, 3.0, 6.0):
                            d_rgb.line([tuple(cv_xy(cv, a)), tuple(cv_xy(cv, b))], fill=_c("transport.lane_dash"),
                                       width=max(1, int(round(LANE_LINE_M * px1))))
        # pass 4: marked crossings (the scene's `crossing`), striped where the crossing way lies on a carriageway
        zebra = [(i, line) for i, style, poly, line, _ in hits if self.edges[i].get("crossing") == "zebra"]
        out = np.asarray(rgb)
        def bars(crossings):
            zb = Image.new("L", (cv.W, cv.H), 0)
            d_zb = ImageDraw.Draw(zb)
            for i, line in crossings:
                half = max(float(self.edges[i]["width"]), ZEBRA_WIDTH_M) / 2
                en = np.array(line.coords)
                tng = lambda nrm: np.array([nrm[1], -nrm[0]])                          # noqa: E731
                for s, nrm in sleepers(en, 2 * ZEBRA_BAR_M):
                    hb = (ZEBRA_BAR_M - DU) / 2             # the fill takes its edge pixels: half a pixel in, each side
                    a, b = s - tng(nrm) * hb, s + tng(nrm) * hb
                    d_zb.polygon([cv_xy(cv, q) for q in (a - nrm * half, a + nrm * half, b + nrm * half, b - nrm * half)],
                                 fill=1)
            return np.asarray(zb) > 0

        if zebra or other:
            encoded = np.asarray(ids)
            road = (encoded & 255) == CLASS["road"]
            on = (bars(zebra) & road) if zebra else np.zeros(road.shape, bool)
            # A raised approach and a draped walk can meet at the same graph node.
            # Only carry the marking onto the incident road, never an overpass.
            for i, line in other:
                walk = self.edges[i]
                nodes = {walk.get("a"), walk.get("b")} - {None}
                shared = [j+1 for j, _, _, _, _ in hits if
                          nodes.intersection((self.edges[j].get("a"), self.edges[j].get("b")))]
                if shared:
                    on |= road & np.isin(encoded >> 8, shared) & bars([(i, line)])
            out = np.where(on[..., None], np.array(_c("transport.lane_dash"), np.uint8), out)
        return out, np.asarray(ids), np.asarray(has)

    @cached_property
    def _centre_lines(self):
        """Every way's centre line as points every 0.25 m (a tree to ask how far the nearest one is)."""
        from scipy.spatial import cKDTree
        pts = []
        for e in self.edges:
            en, s0 = np.asarray(e["en"], float), np.asarray(e["s"], float)
            if len(en) < 2 or s0[-1] <= 0:
                continue
            s = np.arange(0.0, s0[-1] + 0.25, 0.25).clip(max=s0[-1])
            pts.append(np.column_stack([np.interp(s, s0, en[:, 0]), np.interp(s, s0, en[:, 1])]))
        return cKDTree(np.concatenate(pts) if pts else np.zeros((1, 2)))

    def _off_the_way(self, edge, e, n, z):
        """For points (e, n, z) on the surface of ways `edge` (indices into self.edges): True where the ground is
        more than WAY_FACE_M above or below the way's own height next to it: the ground under the nearest point of
        its centre line, as a ground way is drawn on the terrain. Never on a centre line itself (within
        WAY_CENTRE_M of any way's): a way that climbs a face is drawn along its line (L4.1)."""
        out = np.zeros(len(edge), bool)
        for k in np.unique(edge):
            if k < 0 or k >= len(self.edges):
                continue
            m = edge == k
            en = np.asarray(self.edges[k]["en"], float)
            a, b = en[:-1], en[1:]
            ab = b - a
            L2 = np.maximum((ab ** 2).sum(1), 1e-9)
            P = np.column_stack([e[m], n[m]])
            u = np.clip(((P[:, None, :] - a[None]) * ab[None]).sum(2) / L2[None], 0, 1)
            d = np.linalg.norm(P[:, None, :] - (a[None] + u[..., None] * ab[None]), axis=2)
            j = d.argmin(1)
            near = a[j] + u[np.arange(len(j)), j][:, None] * ab[j]
            out[m] = np.abs(z[m] - self.hf.sample(near[:, 0], near[:, 1])) > WAY_FACE_M
        if out.any():
            d, _ = self._centre_lines.query(np.column_stack([e[out], n[out]]))
            out[np.flatnonzero(out)[d <= WAY_CENTRE_M]] = False
        return out

    @cached_property
    def _foot_ways(self):
        """The drawn paths, steps and pedestrian streets on the ground as points every 0.5 m: (tree, the way's own
        height at each point (the graph's profile), its half width)."""
        from scipy.spatial import cKDTree
        pts, zz, hw = [], [], []
        for i, e in enumerate(self.edges):
            if e["structure"] != "ground" or e["id"] in self.face_ways or surface_style(e) not in ("path", "steps", "pedestrian"):
                continue
            d = self.dense_edges[i]
            en, z = np.asarray(d["en"], float), np.asarray(d["z"], float)
            if len(en) < 2 or not np.isfinite(z).all():
                continue
            pts.append(en); zz.append(z); hw.append(np.full(len(en), float(e["width"]) / 2))
        if not pts:
            return None
        return cKDTree(np.concatenate(pts)), np.concatenate(zz), np.concatenate(hw)

    def _held(self, t, on):
        """The pixels of `on` (a terrain scan's) that the ground holds a foot way at: within the way's half width
        (and cliffs.ZONE["held_beyond_m"]) of its line, the ground within held_dz_m of the way's own height there.
        A path or steps on a ledge in a rock face is drawn there, at its own width (the owner, 28 Nov 2026, of three
        samples: the steps as a clean band)."""
        from v2.layers.cliffs import ZONE
        out = np.zeros(on.shape, bool)
        if self._foot_ways is None or not on.any():
            return out
        tree, wz, hw = self._foot_ways
        d, j = tree.query(np.column_stack([t["e"][on], t["n"][on]]), distance_upper_bound=6.0)
        ok = np.isfinite(d)
        j = np.where(ok, j, 0)
        out[on] = ok & (d <= hw[j] + ZONE["held_beyond_m"]) & (np.abs(t["z"][on] - wz[j]) <= ZONE["held_dz_m"])
        return out

    def transport(self, tile) -> LayerTile:
        self._guard("transport")
        t = self.terrain(tile)
        out = empty(tile)
        H = W = tile.size
        m = t["inarea"]
        rgb = np.zeros((H, W, 3), np.uint8)
        depth = np.full((H, W), np.inf)
        normal = np.zeros((H, W, 3))
        k = np.zeros((H, W), np.uint8)
        ids = np.zeros((H, W), np.uint32)
        if m.any() and self.surfaces:
            cv = self._canvas(tile, t)
            crgb, cids, chas = self._draw_transport(cv, bridge=False)
            on = np.zeros(m.shape, bool)
            on[m] = cv.sample(chas, t["u"][m], t["f"][m]) > 0
            # a way's surface is at the way's own height: where its width in plan reaches over the face of a cliff
            # or a wall (a rock face, top to foot: rock_at) the ground there is metres above or below the way, and
            # the face stays rock (a metre of plan is many metres of face). Steps and paths cut into a face are at
            # their own height and stay.
            rockface, lowface = self.rock_at(t)
            held = self._held(t, on & rockface)
            face = on & rockface & ~held
            if face.any():
                fid = cv.sample(cids, t["u"][face], t["f"][face]).astype(np.uint32)
                off = self._off_the_way((fid >> 8).astype(np.int64) - 1, t["e"][face], t["n"][face], t["z"][face])
                # nor does a kerbstone run up a face: 0.3 m of plan is a smear metres high there
                edge = (cv.sample(crgb, t["u"][face], t["f"][face]) == np.array(_c("transport.kerb"))).all(-1)
                on.reshape(-1)[np.flatnonzero(face.ravel())[off | edge]] = False
            # a path or steps on a rock face (not a low one) are not drawn: such a way runs on a wall or a ledge the
            # ground model does not hold, and on the model it falls down the face (the Bock's top paths, 26 Nov 2026).
            # Where the ground does hold it (a ledge at the way's own height: _held) it is drawn
            foot = on & rockface & ~lowface & ~held
            if foot.any():
                fc = cv.sample(cids, t["u"][foot], t["f"][foot]).astype(np.uint32) & 255
                on.reshape(-1)[np.flatnonzero(foot.ravel())[np.isin(fc, [CLASS["path"], CLASS["steps"]])]] = False
            rgb[on] = cv.sample(crgb, t["u"][on], t["f"][on])
            ids[on] = cv.sample(cids, t["u"][on], t["f"][on]).astype(np.uint32)
            depth[on] = t["depth"][on]
            normal[on] = t["normal"][on]
            k[on] = 1
            # the surfaces' drawn detail: setts on pedestrian streets, paths and steps, a soft wash on asphalt
            cl = ids[on] & 255
            fct = np.ones(int(on.sum()))
            sett = np.isin(cl, [CLASS["path"], CLASS["steps"]])
            tn, j = detail.slabs(t["e"][on][sett], t["n"][on][sett], 0.75, 0.75, 0.2, joint=0.07, tone=0.04, seed=4)
            fct[sett] = tn * (1 - 0.12 * j)
            road = cl == CLASS["road"]
            fct[road] = detail.asphalt(t["e"][on][road], t["n"][on][road])
            rgb[on] = np.clip(np.round(rgb[on] * fct[:, None]), 0, 255).astype(np.uint8)
        # bridge decks, with their own depth; their surface from the deck canvas at the deck point's (u, f)
        D = self.decks
        if len(D["T"]):
            sel, P, dd, Tl = self._mesh_in_tile(D, tile)
            if len(sel):
                zb = np.full((H, W), np.inf)
                tb = np.full((H, W), -1, np.int64)
                raster_tris(P, dd, Tl, W, H, zb, tb)
                got = tb >= 0
                if got.any():
                    tt = sel[tb[got]]
                    rr, cc = np.nonzero(got)
                    cx, cy = cc + 0.5, rr + 0.5
                    wts = bary(P, Tl, tb[got], cx, cy)
                    Vt = D["V"][D["T"][tt]]
                    wp = (wts[..., None] * Vt).sum(1)
                    c = cam()
                    le, ln = wp[:, 0] - c["origin_en"][0], wp[:, 1] - c["origin_en"][1]
                    u, f = to_uf(le, ln)
                    inarea = shapely.contains_xy(self.scene.polygon, wp[:, 0], wp[:, 1])
                    cv2 = Canvas(tile, float(f.min()), float(f.max()))
                    drgb, dids, dhas = self._draw_transport(cv2, bridge=True)
                    has = cv2.sample(dhas, u, f) > 0
                    near = zb[got] < depth[got]
                    use = inarea & near                        # the deck is the ribbon; the canvas only colours it
                    gi = np.flatnonzero(got.ravel())[use]
                    obj = D["obj"][tt[use]]
                    base = np.array([STYLE_COLOUR[surface_style(self.edges[o])]() for o in obj]).reshape(-1, 3)
                    hu = has[use]
                    col = np.round(base).astype(np.uint8)
                    col[hu] = cv2.sample(drgb, u[use][hu], f[use][hu])
                    asph = hu & ((cv2.sample(dids, u[use], f[use]) & 255) == CLASS["road"])
                    if asph.any():
                        wash = detail.asphalt(wp[use][asph, 0], wp[use][asph, 1])
                        col[asph] = np.clip(np.round(col[asph] * wash[:, None]), 0, 255).astype(np.uint8)
                    rgb.reshape(-1, 3)[gi] = col
                    idv = ((obj.astype(np.uint32) + 1) << 8) | CLASS["deck"]
                    cid = cv2.sample(dids, u[use], f[use]).astype(np.uint32)
                    idv[hu & (cid > 0)] = cid[hu & (cid > 0)]
                    ids.reshape(-1)[gi] = idv
                    depth.reshape(-1)[gi] = zb.reshape(-1)[gi]
                    nrm, _ = G.tri_normals(D["V"], D["T"][sel])
                    nrm = nrm[tb[got][use]]
                    nn = nrm * np.sign(-(nrm @ VIEW) + 1e-12)[:, None]                     # the side seen
                    normal.reshape(-1, 3)[gi] = nn
                    k.reshape(-1)[gi] = 2
        # tunnel portals: dark arch faces where they face the camera
        Pm = self.portals
        if len(Pm["T"]):
            sel, P, dd, Tl = self._mesh_in_tile(Pm, tile)
            if len(sel):
                nrm, _ = G.tri_normals(Pm["V"], Pm["T"][sel])
                zb = np.full((H, W), np.inf)
                tb = np.full((H, W), -1, np.int64)
                raster_tris(P, dd, Tl, W, H, zb, tb)
                got = tb >= 0
                tt = sel[tb[got]]
                near = zb[got] < depth[got]
                gi = np.flatnonzero(got.ravel())[near]
                rgb.reshape(-1, 3)[gi] = np.round(pal("ink", "line")).astype(np.uint8)
                depth.reshape(-1)[gi] = zb.reshape(-1)[gi]
                nrm = nrm[tb[got][near]]
                nn = nrm * np.sign(-(nrm @ VIEW))[:, None]
                normal.reshape(-1, 3)[gi] = nn
                k.reshape(-1)[gi] = 3
                ids.reshape(-1)[gi] = (Pm["obj"][tt[near]].astype(np.uint32) + 1) << 8 | CLASS["portal"]
        out.rgb, out.depth, out.normal, out.k, out.ids = rgb, depth, normal, k, ids
        return out

    # ---------------------------------------------------------------- meshes (layers 5 and 6 placeholders)
    def _mesh_in_tile(self, M, tile):
        """The part of mesh M a tile sees: (sel, P, dd, T). sel: the rows of M["T"] whose pixel box is on the tile,
        in rising order; P, dd: the tile-frame pixel coordinates and the view depths of the corners they use; T:
        those triangles as rows of P (T[i] is M["T"][sel[i]]). See MeshIndex."""
        idx = self.__dict__.setdefault("_mesh_index", {})
        got = idx.get(id(M))
        if got is None or got[0] is not M:
            got = idx[id(M)] = (M, MeshIndex(M))
        return got[1].on(tile)

    def _mesh_layer(self, tile, meshes, outline=True, shader=None) -> LayerTile:
        """Rasterise meshes (dicts from geometry) with flat palette colours (albedo, no light) and ink outlines
        where the surface changes. `shader(mesh_index, tri_index, world, normal, base_rgb, px, py, cls, obj)`, if
        given, returns each covered pixel's albedo from its place on its surface (bake-off method A's detail)."""
        H = W = tile.size
        out = empty(tile)
        zb = np.full((H, W), np.inf)
        tb = np.full((H, W), -1, np.int64)
        off = 0
        allP, allT, groups, cols, cls, obj, nrms, src, biases = [], [], [], [], [], [], [], [], []
        for mi, M in enumerate(meshes):
            if not len(M["T"]):
                continue
            sel, P, dd, Tl = self._mesh_in_tile(M, tile)
            nrm, _ = G.tri_normals(M["V"], M["T"][sel])
            if len(sel):
                bias = M.get("bias")
                raster_tris(P, dd, Tl, W, H, zb, tb, tri_offset=off,
                            bias=None if bias is None else bias[sel])
            colours = np.array([colour_of(c) for c in M["col_keys"]])
            biases.append(np.zeros(len(sel)) if M.get("bias") is None else M["bias"][sel])
            allT.append(sel)
            groups.append(M["group"][sel] + (0 if not groups else 0))
            cols.append(colours[M["col"][sel]])
            cls.append(M["cls"][sel])
            obj.append(M["obj"][sel])
            nrms.append(nrm)
            src.append(np.column_stack([np.full(len(sel), mi), sel]))
            off += len(sel)
        if off == 0:
            return out
        groups = [g + 10_000_000 * i for i, g in enumerate(groups)]
        group = np.concatenate(groups)
        col = np.concatenate(cols)
        cl = np.concatenate(cls)
        ob = np.concatenate(obj)
        nr = np.concatenate(nrms)
        got = tb >= 0
        t = tb[got]
        zb[got] -= np.concatenate(biases)[t]          # a decal's bias decides what is seen, never the depth stored
        rgb = np.zeros((H, W, 3))
        rgb[got] = col[t]
        pix_cls = None
        if shader is not None and len(t):
            from v2.layers.common import unproject
            sm = np.concatenate(src)
            pxc, pyc = tile.centres
            rr, cc = np.nonzero(got)
            X, Y = pxc[cc], pyc[rr]
            wx, wy, wz = unproject(X, Y, zb[got])
            nn0 = nr[t] * np.sign(-(nr[t] @ VIEW) + 1e-12)[:, None]
            res = shader(sm[t, 0], sm[t, 1], np.column_stack([wx, wy, wz]), nn0, col[t], X, Y, cl[t], ob[t])
            if isinstance(res, tuple):                    # (albedo, the pixels' classes: a shader's own materials)
                res, pix_cls = res
            rgb[got] = res
        gid = np.full((H, W), -1, np.int64)
        gid[got] = group[t]
        if outline:
            ink = pal("ink", "line_soft")
            # a crease is where one object's surface turns by 20 degrees or more: facets of a round tower (ACT models
            # them as planes a few degrees apart) are one smooth wall, and a line between each pair would darken the
            # tower's side towards its outline like shading (a baked light); nor is there a line between surfaces in
            # one plane (ACT repeats some walls), where their rasters interleave
            npx = np.zeros((H, W, 3)); npx[got] = nr[t]
            obp = np.full((H, W), -1, np.int64); obp[got] = ob[t]
            clp = np.full((H, W), -1, np.int64); clp[got] = cl[t]

            def same_surface(a, b, ga, gb, za, zb_):
                """One surface: the same group, or one object's surface of one class (a wall, a roof; a window is
                never the wall's) turning by less than 20 degrees with no gap in depth (a surface seen at a grazing
                angle steps in depth from pixel to pixel without a break)."""
                smooth = (np.abs((npx[a] * npx[b]).sum(-1)) > 0.94) & (np.abs(za - zb_) < 1.0) & \
                    (obp[a] == obp[b]) & (clp[a] == clp[b])
                return (ga == gb) | smooth
            zf = np.where(got, zb, 1e9)
            sh = same_surface((slice(None), slice(None, -1)), (slice(None), slice(1, None)), gid[:, :-1], gid[:, 1:],
                              zf[:, :-1], zf[:, 1:]) & got[:, :-1] & got[:, 1:]
            sv = same_surface((slice(None, -1), slice(None)), (slice(1, None), slice(None)), gid[:-1, :], gid[1:, :],
                              zf[:-1, :], zf[1:, :]) & got[:-1, :] & got[1:, :]
            gdh = (gid[:, :-1] != gid[:, 1:]) & ~sh
            gdv = (gid[:-1, :] != gid[1:, :]) & ~sv
            e = np.zeros((H, W), bool)
            dz = (np.abs(np.diff(zf, axis=1)) > 0.6) & ~sh
            e[:, :-1] |= (gdh | dz) & (got[:, :-1] | got[:, 1:])
            dzy = (np.abs(np.diff(zf, axis=0)) > 0.6) & ~sv
            e[:-1, :] |= (gdv | dzy) & (got[:-1, :] | got[1:, :])
            # the line goes on the nearer side of a change (so outlines hug the object, not what is behind it)
            zz = np.where(got, zb, np.inf)
            right_nearer = np.zeros((H, W), bool); right_nearer[:, :-1] = zz[:, 1:] < zz[:, :-1]
            down_nearer = np.zeros((H, W), bool); down_nearer[:-1, :] = zz[1:, :] < zz[:-1, :]
            eh = np.zeros((H, W), bool); eh[:, :-1] = (gdh | dz) & (got[:, :-1] | got[:, 1:])
            ev = np.zeros((H, W), bool); ev[:-1, :] = (gdv | dzy) & (got[:-1, :] | got[1:, :])
            e2 = ink_mask(eh, ev, right_nearer, down_nearer) & got
            soft = params()["photo_paint"]["ink"] if self._paint is not None and meshes is self.building_meshes else 0.65
            rgb[e2] = rgb[e2] * (1 - soft) + ink * soft
        n = np.zeros((H, W, 3))
        nn = nr[t]
        nn = nn * np.sign(-(nn @ VIEW) + 1e-12)[:, None]          # the side seen by the camera
        n[got] = nn
        out.rgb = np.clip(np.round(rgb), 0, 255).astype(np.uint8)
        out.depth = zb
        out.normal = n
        out.k = np.where(got, 1, 0).astype(np.uint8)
        idv = np.zeros((H, W), np.uint32)
        pcls = pix_cls if pix_cls is not None else cl[t]
        idv[got] = (ob[t].astype(np.uint32) << 8) | pcls.astype(np.uint32)
        out.ids = idv
        return out

    @cached_property
    def building_shell(self):
        return None if "buildings" in self.omit else G.buildings_mesh(self.scene)

    @cached_property
    def building_meshes(self):
        if "buildings" in self.omit:
            return []
        b = self.building_shell
        if self.art == "a":
            o = self.art_a.openings_mesh()
        else:
            o = G.openings_mesh(self.scene)
        o["group"] = o["group"] + int(b["group"].max()) + 1 if len(b["group"]) else o["group"]
        return [b, o]

    @cached_property
    def art_a(self):
        from v2.layers.art_a import ArtA
        return ArtA(self.scene, self.building_shell)

    def _shade_buildings_a(self, mi, ti, P, nrm, base, px, py, cls, obj):
        A = self.art_a
        b, o = self.building_meshes
        rgb = base.copy()
        pcls = cls.copy()
        on_b = mi == 0
        if on_b.any():
            tb_, P_, n_, x_, y_ = ti[on_b], P[on_b], nrm[on_b], px[on_b], py[on_b]
            kind = b["kind"][tb_]
            bi = obj[on_b]
            sub = np.zeros((len(tb_), 3))
            wall = kind == 2
            wc = pcls[on_b][wall]
            sub[wall] = A.walls_rgb(bi[wall], A.tri_wall[tb_[wall]], P_[wall], x_[wall], y_[wall], cls_out=wc)
            sc_ = pcls[on_b]
            sc_[wall] = wc
            pcls[on_b] = sc_
            roof = kind == 1
            rc = pcls[on_b][roof]
            sub[roof] = A.roofs_rgb(bi[roof], P_[roof], n_[roof], x_[roof], y_[roof], cls_out=rc)
            sc_ = pcls[on_b]
            sc_[roof] = rc
            pcls[on_b] = sc_
            part = kind == 3
            if part.any():
                vert = np.abs(n_[part][:, 2]) < 0.3
                pw = np.array([A.styles[x].wall for x in bi[part]]).reshape(-1, 3)
                pr = A.roofs_rgb(bi[part], P_[part], n_[part], x_[part], y_[part], rim=False)
                sub[part] = np.where(vert[:, None], pw, pr)
                # a dormer's or chimney's sloped faces are roof (the building's roof material), its sides are part
                sc_ = pcls[on_b]
                pc = sc_[part]
                pc[~vert] = CLASS["roof"]
                sc_[part] = pc
                pcls[on_b] = sc_
            metal = np.zeros(len(P_), bool)
            if A.clad_parts:
                # a part in sheet metal: its walls and roofs one colour, a material of its own (class trim: the
                # shadow detector and a painting's colours take a building's walls and roofs apart from it)
                cm, crgb = A.clad(bi, P_, x_, y_)
                if cm.any():
                    sub[cm] = crgb
                    sc_ = pcls[on_b]
                    sc_[cm] = CLASS["trim"]
                    pcls[on_b] = sc_
                metal = cm
            if self._paint is not None:
                own = sub[metal]                          # sheet metal mirrors: its photo is not its colour
                sub = self._painted(P_, x_, y_, sub, kind, bi, A.tri_wall[tb_], n_)
                sub[metal] = own
            rgb[on_b] = sub
        on_o = mi == 1
        if on_o.any():
            body = None
            if self._paint is not None:                  # the wall's own colour round each opening, as painted
                ob = o["open_bld"][ti[on_o]]
                _, _, d = project(P[on_o][:, 0], P[on_o][:, 1], P[on_o][:, 2])
                _, body, ok = self._paint.at(px[on_o], py[on_o], d, params()["photo_paint"]["same_m"])
                body = np.where(ok[:, None], body, np.array([A.styles[i].wall for i in ob]).reshape(-1, 3))
            rgb[on_o], pcls[on_o] = A.openings_rgb(o, ti[on_o], P[on_o], o["open_bld"][ti[on_o]], body)
        return rgb, pcls

    @property
    def _paint(self):
        """The area's photo paint; None for an area without one, and for a renderer made without a scene."""
        return getattr(getattr(self, "scene", None), "paint", None)

    def _painted(self, P, px, py, drawn, kind, bi, wi, nrm):
        """The buildings' own photos in place of the drawn materials (scene/photopaint.py), where the photo's
        surface is this one. A wall carried down to the ground past the model's foot has no photo: it takes the
        colour of its own building's paint."""
        _, _, d = project(P[:, 0], P[:, 1], P[:, 2])
        p = params()["photo_paint"]
        rgb, body, ok = self._paint.at(px, py, d, p["same_m"])
        roof = (kind == 1) & (np.abs(rgb - body).max(-1) < 3)     # the slates' courses, drawn on the plain roof
        if roof.any():
            own = np.array([self.art_a.styles[i].roof for i in bi[roof]]).reshape(-1, 3).mean(-1)
            rgb[roof] *= np.clip(1 + p["slates"] * (drawn[roof].mean(-1) / np.maximum(own, 1) - 1), 0.8, 1.15)[:, None]
        # a roof behind something that is not drawn here (a spire of the next area): its own surface's colour beside it
        hid = ~ok & (kind == 1)
        if hid.any():
            key = np.column_stack([bi, np.round(nrm * 6)]).astype(np.int64)
            for q in np.unique(key[hid], axis=0):
                same = (key == q).all(1)
                if (same & ok).sum() >= 24:
                    rgb[same & hid] = np.median(body[same & ok], axis=0)
                    ok = ok | (same & hid)
        left = ~ok & (kind == 2)
        for b in np.unique(bi[left]):
            c = self._paint_of(int(b))
            if c is not None:
                drawn[left & (bi == b)] = c
        return np.where(ok[:, None], rgb, drawn)

    def _paint_of(self, b):
        """A building's wall colour as painted: the median of its painted walls' own colours (None: none is seen)."""
        got = self.__dict__.setdefault("_paint_walls", {})
        if b not in got:
            by = self.__dict__.setdefault("_walls_by_b", {})
            if not by:
                for w in self.scene.facades["walls"]:
                    if not w.get("dormer"):
                        by.setdefault(w["building"], []).append(w)
            cols = []
            for w in by.get(self.scene.buildings[b]["id"], []):
                (e0, n0, z0), (e1, n1, _) = w["base"]
                u, v = (a.ravel() for a in np.meshgrid(np.linspace(0.1, 0.9, 7), np.linspace(0.1, 0.9, 7)))
                px, py, d = project(e0 + (e1 - e0) * u, n0 + (n1 - n0) * u, z0 + w["height"] * v)
                _, body, ok = self._paint.at(px, py, d, params()["photo_paint"]["same_m"])
                cols.append(body[ok])
            cols = np.concatenate(cols) if cols else np.zeros((0, 3))
            got[b] = np.median(cols, axis=0) if len(cols) >= 8 else None
        return got[b]

    def buildings(self, tile) -> LayerTile:
        """Layer 5 by the art method (config art_method): "a" the inked code render with generated detail
        (art_a.py); "plain" Phase 1's flat placeholder. Both evenly lit (albedo), with straight outlines and the facade
        layout's windows, doors and shop fronts. No light, no shadow. "b" and "c" draw from their painted inputs
        (bakeoff.py)."""
        self._guard("buildings")
        if not self.building_meshes:
            return empty(tile)
        if self.art in ("b", "c"):
            from v2.layers import bakeoff
            return bakeoff.painted_layer(self, "buildings", tile)
        return self._mesh_layer(tile, self.building_meshes,
                                shader=self._shade_buildings_a if self.art == "a" else None)

    @cached_property
    def structure_meshes(self):
        if "structures" in self.omit:
            return []
        return [G.structures_mesh(self.scene, masks=self.deck_masks, terrain=self.hf.sample, dense=self.dense_edges,
                                  edge_ok=lambda e: e["id"] not in self.face_ways,
                                  on_face=self.near_rock)]          # from the terrain, which every layer shares

    def structures(self, tile) -> LayerTile:
        """Placeholder for layer 6: bridge sides, parapets, the viaducts' slab, arches and piers, the lift."""
        self._guard("structures")
        if not self.structure_meshes:
            return empty(tile)
        if self.art in ("b", "c"):
            from v2.layers import bakeoff
            return bakeoff.painted_layer(self, "structures", tile)
        if self.art == "a":
            from v2.layers.art_a import ArtA

            def shade(mi, ti, P, nrm, base, px, py, cls, obj):
                return ArtA.stone_rgb(base, P, nrm, px, py, cls)
            return self._mesh_layer(tile, self.structure_meshes, shader=shade)
        return self._mesh_layer(tile, self.structure_meshes)

    # ---------------------------------------------------------------- layer 7 placeholder: trees
    @cached_property
    def tree_geo(self):
        return self._tree_geo(False)

    @cached_property
    def tree_geo_bare(self):
        """The trees from mid November to the end of March (bare.py): a broadleaved tree as its trunk and boughs, a
        conifer as ever."""
        return self._tree_geo(True)

    def _tree_geo(self, bare):
        if "trees" in self.omit:
            return None
        T = self.scene.trees
        e, n = T["e"].astype(float), T["n"].astype(float)
        base, h = T["base_z"].astype(float), T["height"].astype(float)
        r = T["crown_r"].astype(float)
        typ = T["type"].astype(int)
        sp = tree_forms.species_index(T)
        F = tree_forms.table()
        if self.art == "plain":
            b = np.where(typ == 2, np.clip(h * 0.42, 1.0, None), np.clip(np.minimum(h * 0.36, r * 1.7), 0.8, None))
        else:
            # the crown fills the tree's height (the scene's: as drawn) down to its species' bare trunk (a street
            # tree's is 2 m at least, or nearly half of a small tree; a spruce, a yew or a willow reaches the
            # ground); its width is the scene's (the survey's, widened to the species' shape: layer-07 rule 1, L7.1)
            foot = F["foot"][sp]
            trunk = np.maximum(foot * h, np.where(foot >= 0.2, np.minimum(2.0, 0.45 * h), 0.3))
            b = np.maximum((h - trunk) / 2, 0.5)
        b = np.minimum(b, np.maximum(h / 2 - 0.2, 0.5))
        cz = base + h - b
        C = np.column_stack([e, n, cz])
        owner, kind = np.arange(len(e)), np.zeros(len(e), np.int64)
        group, sky = owner * 1024, np.ones(len(e))
        r0, b0 = r.copy(), b.copy()
        keys = tree_keys(T)
        leafless = (typ != 2) & bool(bare) & (self.art != "plain")
        if self.art != "plain":
            live = np.flatnonzero(~leafless)
            C, r, b, owner, kind, group, sky = crown_lobes(
                C[live], r[live], b[live], typ[live], tree_forms.form_of(sp[live]), keys[live])
            owner = live[owner]
            group = owner * 1024 + group % 1024
        # A conservative screen box includes the crown, branch tips, flared roots and a sloping foot.
        x, y, _ = project(e, n, base + h / 2)
        dx = ((2 if bare else 1) * r0 + 0.06 * h + 2) / cam()["mpp"]
        dy = dx + (h * 0.5 + 3) / cam()["mpp"]
        index = STRtree(shapely.box(x - dx, y - dy, x + dx, y + dy))
        order = np.argsort(owner, kind="stable").astype(np.int32)
        starts = np.searchsorted(owner, np.arange(len(e) + 1), sorter=order)
        return {"C": C, "r": r, "b": b, "type": typ, "species": sp, "tree": owner, "kind": kind, "group": group,
                "sky": sky, "key": keys, "index": index, "order": order, "starts": starts,
                "wood": (e, n, base, cz, leafless, h, r0, b0, sp, keys)}

    def _trunks(self, wood, indices):
        from v2.layers import bare as bare_
        e, n, base, cz, leafless, h, r0, b0, sp, keys = wood
        F = tree_forms.table()
        M = G.Mesh()
        for i in indices:
            if cz[i] - base[i] < 0.5:
                continue
            w = F["trunk_w"][sp[i]] if self.art != "plain" else 0.35
            bark = "trees." + (F["trunk"][sp[i]] if self.art != "plain" else "trunk")
            if leafless[i]:
                tall = b0[i] / max(r0[i], 0.1)                   # a column's crown is three or four times as tall as wide
                V, Tr = bare_.limbs(e[i], n[i], base[i], h[i], max(h[i] - 2 * b0[i], 0.3 * h[i]), r0[i], w, keys[i],
                                    steep=float(np.clip((tall - 1.2) / 1.8, 0, 1)), droop=float(F["hang"][sp[i]] > 0) * 0.6)
                M.add(V, Tr, CLASS["trunk"], i, bark)
            else:
                G.box(M, np.array([e[i], n[i]]), np.array([1.0, 0.0]), w, w, base[i], cz[i], CLASS["trunk"], i, bark)
            if self.art != "plain":
                # the foot: the trunk spreads to its roots and stands in a patch of earth
                (fv, ft), (ev, et) = bare_.foot(e[i], n[i], base[i], w * (bare_.TRUNK if leafless[i] else 1.0), self.hf.sample)
                M.add(fv, ft, CLASS["trunk"], i, bark)
                M.add(ev, et, CLASS["trunk"], i, "trees.earth")
        return M.done()

    def trees_bare(self, tile) -> LayerTile:
        """Layer 7 from mid November to the end of March (layer-07-trees.md, "Bare trees")."""
        return self.trees(tile, bare=True)

    def trees(self, tile, bare=False) -> LayerTile:
        """Layer 7 (code crowns for methods A and B, both with A's leaf clumps: owner, 10 Nov 2026): every surveyed tree at its measured place and size, a flat crown colour by type
        (albedo; layer 9 lights and shades it), a trunk under it."""
        self._guard("trees")
        if self.art == "c":
            from v2.layers import bakeoff
            return bakeoff.painted_layer(self, "trees", tile)
        out = empty(tile)
        g = self.tree_geo_bare if bare else self.tree_geo
        if g is None:
            return out
        H = W = tile.size
        bounds = box(tile.px0, tile.py0, tile.px0 + tile.size, tile.py0 + tile.size)
        indices = np.sort(g["index"].query(bounds))
        if not len(indices):
            return out
        trunks = self._trunks(g["wood"], indices)
        tr = self._mesh_layer(tile, [trunks], outline=False)
        self.__dict__.get("_mesh_index", {}).pop(id(trunks), None)
        zb = tr.depth.copy()
        ib = np.full((H, W), -1, np.int64)
        nb = tr.normal.copy()
        # Restore global order for ties and global tuft IDs for colour across tile boundaries.
        ptr = g["starts"]
        subset = np.sort(np.concatenate([g["order"][ptr[i]:ptr[i + 1]] for i in indices]))
        raster_ellipsoids(g["C"][subset], g["r"][subset], g["b"][subset], tile, zb, ib, nb)
        crown = ib >= 0
        ib[crown] = subset[ib[crown]]
        if not len(g["tree"]):
            tr.k = np.where(np.isfinite(zb), 8, 0).astype(np.uint8)
            return tr
        lobe = ib.copy()                               # the crown shape (a lobe of a tree) seen at each pixel
        ib = np.where(crown, g["tree"][np.maximum(ib, 0)], -1)      # ... and its tree
        rgb = tr.rgb.astype(float)
        if crown.any():
            typ = g["type"][ib[crown]]
            light = np.array([pal("trees", "summer_light"), pal("trees", "red_light"), pal("trees", "conifer_light"),
                              pal("trees", "summer_light")])
            dark = np.array([pal("trees", "summer_dark"), pal("trees", "red_dark"), pal("trees", "conifer_dark"),
                             pal("trees", "summer_dark")])
            # albedo: a per-tree mix of the type's light and dark ends, and a leaf texture (no light in it)
            mix = 0.5 + 0.12 * (np.sin(ib[crown] * 12.9898) * 0.5)
            if self.art != "plain":
                # the species' own greens (tree_forms), and tree to tree variety within a species: each tree's own
                # depth of green and a lean to a warmer or a cooler green (one colour per tree: nothing of it
                # follows the sun)
                F = tree_forms.table()
                sp = g["species"][ib[crown]]
                mix = 0.36 + 0.3 * detail.ihash(g["key"][ib[crown]], 31)
                lean = detail.ihash(g["key"][ib[crown]], 32)[:, None]
                broad = np.isin(typ, (0, 3))[:, None]
                ref = pal("trees", "summer_light")
                warm, cool = pal("trees", "summer_light_warm") / ref, pal("trees", "summer_light_cool") / ref
                turn = np.where(lean < 0.5, 1 + (warm - 1) * (1 - 2 * lean), 1 + (cool - 1) * (2 * lean - 1))
                light = F["light"][sp] * np.where(broad, 1 + (turn - 1) * SPECIES_LEAN, 1.0)
                dark = F["dark"][sp]
                typ = np.arange(len(typ))              # light and dark are per pixel from here on
            px, py = tile.centres
            leaf = grain(px, py, 0.08, seed=7)[crown]
            col = (dark[typ] * (1 - mix[:, None]) + light[typ] * mix[:, None]) * leaf[:, None]
            if self.art in ("a", "b"):
                # methods A and B: the crown's colours by clump (art_a.crown_rgb), from the pixel's world point
                from v2.layers.art_a import ArtA
                from v2.layers.common import unproject
                rr, cc = np.nonzero(crown)
                X, Y = px[cc], py[rr]
                wx, wy, wz = unproject(X, Y, zb[crown])
                col = ArtA.crown_rgb(light[typ], dark[typ], np.column_stack([wx, wy, wz]), nb[crown][:, 2], ib[crown],
                                     g["group"][lobe[crown]], g["kind"][lobe[crown]], X, Y, g["r"][lobe[crown]],
                                     tuft_id=lobe[crown], sky=g["sky"][lobe[crown]],
                                     tall=g["b"][lobe[crown]] / g["r"][lobe[crown]])
            rgb[crown] = col
            # outlines (the nearer shape's edge): heavy ink where foliage meets anything else, nearly as heavy
            # where two clumps meet, of one tree or of two (so a wood is one mass of clumps, not a row of crowns),
            # and a faint one between the tufts of a clump
            ink = pal("trees", "summer_dark") * CROWN_INK if self.art in ("a", "b") else pal("trees", "summer_dark")
            w_tuft, w_lobe, w_out = CROWN_LINES if self.art in ("a", "b") else (0.32, 0.32, 0.5)
            grp = np.where(crown, g["group"][np.maximum(lobe, 0)], -1)
            edge = np.where(crown, 1, 0) if self.art in ("a", "b") else np.where(crown, ib, -1)
            rn = np.zeros((H, W), bool); rn[:, :-1] = zb[:, 1:] < zb[:, :-1]
            dn = np.zeros((H, W), bool); dn[:-1, :] = zb[1:, :] < zb[:-1, :]
            for idg, wgt, two_sided in ((np.where(crown, lobe, -1), w_tuft, False), (grp, w_lobe, False), (edge, w_out, True)):
                eh = np.zeros((H, W), bool); eh[:, :-1] = idg[:, :-1] != idg[:, 1:]
                ev = np.zeros((H, W), bool); ev[:-1, :] = idg[:-1, :] != idg[1:, :]
                e = ink_mask(eh, ev, rn, dn, both=two_sided) & crown
                rgb[e] = rgb[e] * (1 - wgt) + ink * wgt
        got = np.isfinite(zb)
        k = np.where(crown, 1 + g["type"][np.maximum(ib, 0)], np.where(got, 8, 0)).astype(np.uint8)
        ids = tr.ids.copy()
        ids[crown] = (ib[crown].astype(np.uint32) << 8) | CLASS["tree"]
        out.rgb = np.clip(np.round(rgb), 0, 255).astype(np.uint8)
        out.depth, out.normal, out.k, out.ids = zb, nb, k, ids
        return out

    # ---------------------------------------------------------------- dispatch
    def layer(self, name, tile) -> LayerTile:
        return getattr(self, name)(tile)


# ------------------------------------------------------------------------------------------------ meshes
class MeshIndex:
    """Which triangles of a mesh a tile sees, without going over the whole mesh for each tile.

    A mesh holds a whole area's geometry (every tree's limbs, every building's walls) and a tile sees a few
    thousandths of it. Until 6 Dec 2026 each tile projected every corner of the mesh, took every triangle's normal
    and tested every triangle's box: three quarters of a tile's time in the test area (1.6 km2), and a time that
    grew with the area (the centre, 4.5 km2: 1.1 s a tile of bare trees for the test area's 0.4 s).

    The index is made once per mesh: each triangle's pixel box (in whole pixels, a pixel wider than it is: float32
    holds that exactly), and for each cell of a 512 px grid the triangles whose box is in it. A tile takes the
    triangles of its cells, drops those whose box misses it, projects the corners of the rest and tests them as
    before. The values are the ones the whole mesh's projection gave: the same triangles in the same order, the
    same coordinates."""
    CELL = 512

    def __init__(self, M):
        self.M = M
        V, T = M["V"], M["T"]
        px, py, _ = project(V[:, 0], V[:, 1], V[:, 2])
        x, y = px[T], py[T]
        box = np.column_stack([np.floor(x.min(1)) - 1, np.ceil(x.max(1)) + 1,
                               np.floor(y.min(1)) - 1, np.ceil(y.max(1)) + 1])
        box[~np.isfinite(box).all(1)] = (0, -1, 0, -1)             # a triangle with no place is in no cell
        self.box = box.astype(np.float32)
        c = np.floor(box / self.CELL).astype(np.int64)             # its cells: columns c[0]..c[1], rows c[2]..c[3]
        nx, ny = np.maximum(c[:, 1] - c[:, 0] + 1, 0), np.maximum(c[:, 3] - c[:, 2] + 1, 0)
        reps = nx * ny
        self.c0 = int(c[:, 0].min()) if len(c) else 0
        self.r0 = int(c[:, 2].min()) if len(c) else 0
        self.nc = int(c[:, 1].max()) - self.c0 + 1 if len(c) else 0
        self.nr = int(c[:, 3].max()) - self.r0 + 1 if len(c) else 0
        tri = np.repeat(np.arange(len(T)), reps)
        j = np.arange(len(tri)) - np.repeat(np.cumsum(reps) - reps, reps)
        nxr = np.maximum(np.repeat(nx, reps), 1)
        key = (np.repeat(c[:, 2], reps) + j // nxr - self.r0) * self.nc + np.repeat(c[:, 0], reps) + j % nxr - self.c0
        order = np.argsort(key, kind="stable")
        self.tri = tri[order].astype(np.int32)
        self.ptr = np.searchsorted(key[order], np.arange(self.nr * self.nc + 1))

    def on(self, tile):
        s, C = tile.size, self.CELL
        a0 = max(int(np.floor((tile.px0 - 2) / C)) - self.c0, 0)
        a1 = min(int(np.floor((tile.px0 + s + 2) / C)) - self.c0, self.nc - 1)
        b0 = max(int(np.floor((tile.py0 - 2) / C)) - self.r0, 0)
        b1 = min(int(np.floor((tile.py0 + s + 2) / C)) - self.r0, self.nr - 1)
        none = np.zeros(0, np.int64), np.zeros((0, 2)), np.zeros(0), np.zeros((0, 3), np.int64)
        if a0 > a1 or b0 > b1:
            return none
        cand = np.unique(np.concatenate([self.tri[self.ptr[r * self.nc + a0]:self.ptr[r * self.nc + a1 + 1]]
                                         for r in range(b0, b1 + 1)])).astype(np.int64)
        b = self.box[cand]
        cand = cand[(b[:, 1] >= tile.px0) & (b[:, 0] <= tile.px0 + s) & (b[:, 3] >= tile.py0) & (b[:, 2] <= tile.py0 + s)]
        if not len(cand):
            return none
        vs, inv = np.unique(self.M["T"][cand], return_inverse=True)
        V = self.M["V"][vs]
        px, py, dd = project(V[:, 0], V[:, 1], V[:, 2])
        P = np.column_stack([px - tile.px0, py - tile.py0])
        T = inv.reshape(-1, 3)
        x, y = P[T, 0], P[T, 1]
        ok = (x.max(1) >= 0) & (x.min(1) < s) & (y.max(1) >= 0) & (y.min(1) < s)
        return cand[ok], P, dd, T[ok]


# ------------------------------------------------------------------------------------------------ crowns
CROWN_INK = 0.55                      # the crown outlines' ink: the foliage's dark at this strength
CROWN_LINES = (0.15, 0.75, 0.9)        # line weights: between the tufts of a clump, between clumps (of one tree or of two), around the foliage
CLUMP_R_MIN = 0.6                    # a leaf clump's least radius (m); its share of the crown's and its most are the species'
CLUMP_COVER = 1.5                    # the crown's surface over (clumps x a clump's footprint): fewer clumps when larger
CLUMP_SPREAD = 0.6                   # clump to clump, the size varies by this share
CROWN_CORE = 0.8                     # the crown's dark inside, as a share of its radius and half-height
CLUMP_PETALS = 5                     # a clump is this many leaf tufts: one facing out, the others around it
PETAL_R = 0.55                       # a tuft's radius over its clump's; tufts lie inside the clump
TUFT_SKY = (0.3, 0.7)                # how much sky a tuft sees: by its clump's height on the crown, by its own place on the clump
SPECIES_LEAN = 0.45                  # tree to tree, within a species: this share of the warm and cool leans
CROWN_WHOLE, CROWN_CORE_KIND, CROWN_CLUMP = 0, 1, 2


def tree_keys(T):
    """A number per tree that is the tree's own from build to build: a hash of its id in the survey. What is random
    about a tree's look (the place and size of its clumps, its depth of green) is a hash of this number. It was a
    hash of the tree's place in the list, so one tree more or fewer in the scene gave every tree after it another
    look."""
    import zlib
    if "uuid" not in T:
        return np.arange(len(T["e"]))
    return np.array([zlib.crc32(str(u).encode()) for u in T["uuid"]], np.int64)


def crown_lobes(C, r, b, typ, form=None, key=None):
    """A tree's crown as rounded shapes inside its size (centres C, radius r, half-height b) and its species'
    outline (`form`: tree_forms.form_of; None: each type's species): a dark core with leaf clumps all over the
    outline's surface, one of them on top (v1's trees: the owner, 23 Nov 2026), each clump a cluster of leaf tufts
    (closer to v1: 24 Nov 2026). The species sets the outline (round, egg, column, cone, dome, vase, weeping), how
    uneven it is, the clumps' size, how many are left out (a see-through crown) and whether the lower ones hang
    (species: the owner, 24 Nov 2026). A small crown is one shape. No shape reaches beyond the tree's crown radius,
    above its top or below its crown's foot, so the scene's size holds, and the top clump's outward tuft ends at
    the tree's top. Each clump's and tuft's place and size is a hash of its tree's `key` (tree_keys; its index if
    none is given). Returns, per shape: C, r,
    b, its tree, its kind (CROWN_WHOLE a whole small crown, CROWN_CORE_KIND, CROWN_CLUMP a tuft), its group (tree x
    1024 + the clump: the tufts of one clump share it), and how much sky it sees (0 to 1; 1 for all but tufts)."""
    n = len(r)
    idx = np.arange(n)
    key = idx if key is None else np.asarray(key)
    if form is None:
        form = tree_forms.form_of(tree_forms.by_type(typ))
    W, PT, PB = form["widest"], form["top"], form["bottom"]
    prof = lambda zz: tree_forms.profile(zz, W, PT, PB)
    small = r < 1.2
    oC, orr, ob, own, kind, group, sky = [], [], [], [], [], [], []

    def add(m, c, rr, bb, k, grp=0, up=None):
        oC.append(c[m]); orr.append(rr[m]); ob.append(bb[m]); own.append(idx[m]); kind.append(np.full(int(m.sum()), k))
        group.append(idx[m] * 1024 + grp)
        sky.append(np.ones(int(m.sum())) if up is None else np.clip(0.5 + 0.5 * up[m], 0, 1))
    add(small, C, r, b, CROWN_WHOLE)
    lob = ~small
    # the dark inside: five shapes up the crown, together the outline at CROWN_CORE of its size (smaller in a
    # see-through crown and in an uneven one, whose clumps sit further in)
    core = CROWN_CORE * (1 - 0.5 * form["open"]) * (1 - 0.6 * form["lobes"])
    for zc in (-0.7, -0.35, 0.0, 0.35, 0.7):
        f = prof(zc)
        add(lob & (f > 0.08), np.column_stack([C[:, 0], C[:, 1], C[:, 2] + b * core * zc]), r * core * f, b * core * 0.3,
            CROWN_CORE_KIND)
    # leaf clumps spread evenly over the outline's surface (golden angle), the first on top
    cr = np.minimum(np.clip(form["clump"] * r, CLUMP_R_MIN, form["clump_max"]), r * 0.6)
    cb = np.minimum(cr * form["squash"], b * 0.6)
    area = 4 * np.pi * ((2 * (r * b) ** 1.6 + r ** 3.2) / 3) ** (1 / 1.6)            # a spheroid's surface (Thomsen)
    area = area * tree_forms.surface_share(W, PT, PB)
    count = np.clip(np.round(area / (np.pi * cr * cb * CLUMP_COVER)), 8, 120).astype(int)
    golden = np.pi * (3 - 5 ** 0.5)
    a0 = 2 * np.pi * detail.ihash(key, 43)
    waves, phase = 2 + (detail.ihash(key, 44) > 0.5), 2 * np.pi * detail.ihash(key, 45)
    for j in range(int(count[lob].max()) if lob.any() else 0):
        m = lob & (j < count)
        if j == 0:
            zz, lr, lb = np.ones(n), cr, cb                                           # the top clump
        else:
            m = m & (detail.ihash(key, 120 + j) >= form["open"])
            zz = tree_forms.spread((j + 0.5) / count - (detail.ihash(key, 70 + j) - 0.5) / (2 * count), W, PT, PB)
            size = 1 - CLUMP_SPREAD / 2 + CLUMP_SPREAD * detail.ihash(key, 50 + j)
            lr, lb = np.minimum(cr * size, r * 0.6), np.minimum(cb * size, b * 0.6)
        ang = a0 + golden * j + 0.5 * (detail.ihash(key, 60 + j) - 0.5)
        # an uneven outline: the crown reaches less far on some sides
        reach = 1 - form["lobes"] * (0.5 + 0.5 * np.sin(waves * ang + phase))
        # a clump is no wider than the crown where it sits (a cone's tip, a vase's foot)
        fit = np.maximum(r * prof(zz * (1 - lb / b)) * reach, (0.5 if j == 0 else 0.3) * cr)
        lb = lb * np.minimum(1, fit / lr)
        lr = np.minimum(lr, fit)
        lb = np.minimum(lb * np.where(zz < 0.1, form["hang"], 1.0), b * 0.6)         # the lower clumps of a weeping tree hang
        rho = prof(zz) * reach
        cc = np.column_stack([C[:, 0] + (r - lr) * rho * np.cos(ang), C[:, 1] + (r - lr) * rho * np.sin(ang),
                              C[:, 2] + (b - lb) * zz])
        if CLUMP_PETALS < 2:
            add(m, cc, lr, lb, CROWN_CLUMP, 1 + j, zz)
            continue
        # the clump as leaf tufts, all inside it: one facing out of the crown (so the crown keeps its measured
        # reach and top), the others around that one, each its own size. "Out" is the outline's normal there.
        f0 = prof(zz)
        slope = (prof(np.minimum(zz + 0.02, 1)) ** 2 - prof(np.maximum(zz - 0.02, -1)) ** 2) / 0.08
        out = np.column_stack([f0 * np.cos(ang), f0 * np.sin(ang), -slope])
        out = out / np.maximum(np.linalg.norm(out, axis=1, keepdims=True), 1e-9)
        if j == 0:
            out = np.tile([0.0, 0.0, 1.0], (n, 1))
        t1 = np.column_stack([-np.sin(ang), np.cos(ang), np.zeros(n)])
        t2 = np.cross(out, t1)
        turn = 2 * np.pi * detail.ihash(key, 90 + j)
        for q in range(CLUMP_PETALS):
            if q == 0:
                d, pr = out, np.full(n, PETAL_R)
            else:
                psi = turn + 2 * np.pi * q / (CLUMP_PETALS - 1)
                d = 0.3 * out + np.cos(psi)[:, None] * t1 + np.sin(psi)[:, None] * t2
                d = d / np.linalg.norm(d, axis=1, keepdims=True)
                pr = PETAL_R * (0.75 + 0.25 * detail.ihash(key, 100 + j * 8 + q))
            off = d * (1 - pr)[:, None]
            add(m, cc + off * np.column_stack([lr, lr, lb]), lr * pr, lb * pr, CROWN_CLUMP, 1 + j,
                TUFT_SKY[0] * zz + TUFT_SKY[1] * d[:, 2])
    return (np.concatenate(oC), np.concatenate(orr), np.concatenate(ob), np.concatenate(own), np.concatenate(kind),
            np.concatenate(group), np.concatenate(sky))


# ------------------------------------------------------------------------------------------------ transport style
WAY_FACE_M = 1.0                     # on a cliff cell, a way's surface is drawn only within this of the way's own height (m)
WAY_CENTRE_M = 0.5                   # and always within this of a way's centre line (m): the line itself is never cut
LANE_LINE_M = 0.25                   # a lane line as drawn (wider than the paint: it must read at 0.125 m a pixel)
KERB_M = 0.3                         # a kerbstone as drawn
ZEBRA_BAR_M, ZEBRA_WIDTH_M = 0.5, 3.0   # a crossing's bars and gaps along the walking line; its least width
STYLE_ORDER = ["path", "steps", "pedestrian", "road_minor", "road", "railbed", "tram", "funicular", "rail"]
STYLE_CLASS = {"path": CLASS["path"], "steps": CLASS["steps"], "pedestrian": CLASS["path"], "road_minor": CLASS["road"],
               "road": CLASS["road"], "railbed": CLASS["rail"], "tram": CLASS["tram"], "funicular": CLASS["rail"],
               "rail": CLASS["rail"]}
STYLE_COLOUR = {
    "path": lambda: pal("transport", "path"),
    "steps": lambda: pal("transport", "steps"),
    "pedestrian": lambda: pal("transport", "pedestrian"),
    "road_minor": lambda: pal("transport", "road") * 0.8 + pal("transport", "pedestrian") * 0.2,
    "road": lambda: pal("transport", "road"),
    "railbed": lambda: pal("ground", "railground"),
    "tram": lambda: pal("transport", "road") * 0.6 + pal("transport", "pedestrian") * 0.4,
    "funicular": lambda: pal("ground", "railground"),
    "rail": lambda: pal("ground", "railground"),
}


def has_kerb(e, style) -> bool:
    """Streets have kerbstones; driveways, car park aisles and tracks do not."""
    return style in ("road", "road_minor") and e.get("cls") not in ("service", "track")


def surface_style(e) -> str:
    m, c = e["mode"], e.get("cls", "")
    if m == "rail":
        return "rail"
    if m == "tram":
        return "tram"
    if m == "funicular":
        return "funicular"
    if m == "steps":
        return "steps"
    if m == "path":
        return "path"
    if c in ("pedestrian", "living_street"):
        return "pedestrian"
    if c in ("service", "track", "unclassified", "residential"):
        return "road_minor"
    return "road"


def extend_line(en, i0, i1, by):
    """The polyline en[i0..i1], run on by `by` metres along en at either end where en continues."""
    pts = [np.asarray(p, float) for p in en[i0:i1 + 1]]
    if i0 > 0:
        d = en[i0 - 1] - en[i0]
        L = float(np.linalg.norm(d))
        if L > 1e-9:
            pts.insert(0, en[i0] + d / L * min(by, L))
    if i1 < len(en) - 1:
        d = en[i1 + 1] - en[i1]
        L = float(np.linalg.norm(d))
        if L > 1e-9:
            pts.append(en[i1] + d / L * min(by, L))
    return LineString(pts)


def _c(key):
    return tuple(int(x) for x in np.round(colour_of(key)))


def cv_xy(cv, p):
    x, y = cv.xy(p[0], p[1])
    return float(x), float(y)


def offset_line(en, off):
    _, left = G.edge_frame(en)
    return en + left * off


def sleepers(en, every):
    """Points every `every` metres along a polyline, with the unit normal there."""
    seg = np.linalg.norm(np.diff(en, axis=0), axis=1)
    cum = np.r_[0, np.cumsum(seg)]
    if cum[-1] < every:
        return []
    s = np.arange(every / 2, cum[-1], every)
    x = np.interp(s, cum, en[:, 0]); y = np.interp(s, cum, en[:, 1])
    i = np.clip(np.searchsorted(cum, s) - 1, 0, len(seg) - 1)
    d = (en[i + 1] - en[i]) / np.maximum(seg[i], 1e-9)[:, None]
    nrm = np.column_stack([-d[:, 1], d[:, 0]])
    return [(np.array([x[k], y[k]]), nrm[k]) for k in range(len(s))]


def dashes(en, on, off):
    seg = np.linalg.norm(np.diff(en, axis=0), axis=1)
    cum = np.r_[0, np.cumsum(seg)]
    out = []
    s = off / 2
    while s + on <= cum[-1]:
        a = np.array([np.interp(s, cum, en[:, 0]), np.interp(s, cum, en[:, 1])])
        b = np.array([np.interp(s + on, cum, en[:, 0]), np.interp(s + on, cum, en[:, 1])])
        out.append((a, b))
        s += on + off
    return out
