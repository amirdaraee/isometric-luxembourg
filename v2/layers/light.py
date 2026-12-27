"""Layer 9, light: the shadow height map the viewer marches for cast shadows, and the Python reference of the
viewer's light (spec: v2/docs/specs/layer-09-light.md; constants: v2/config/light.json).

**Height map.** A plan grid (row 0 south, like the terrain) over the area and a margin, holding per cell the top of
everything that can cast a shadow, by source so a layer switched off in the viewer casts nothing:
  A (RGBA8): terrain (uint16 cm above zbase), building top above the terrain (/0.3 m), tree crown top (/0.25 m)
  B (RGBA8): tree crown bottom (/0.25 m), structure top, structure bottom (/0.25 m; bridge decks, viaducts, lift)
Bottoms let light pass under crowns, decks and through arches.

**Shadow test.** From a surface point, march towards the sun in steps that grow geometrically (t0, x growth, n
steps); the point is in shadow when a sample's ray height is inside any source's [bottom, top]. The viewer's shader
(v2/web/src/gl/shaders.ts) does exactly this; `shadow_ref` is the same in numpy for the checks.
"""
from __future__ import annotations

import datetime as dt
import json
import math

import numpy as np

from v2.config import CONFIG
from v2.config.sun import position
from v2.layers import geometry as G
from v2.layers.raster import raster_tris

LIGHT = json.loads((CONFIG / "light.json").read_text())


UNITS = ("building_unit_m", "tree_unit_m", "structure_unit_m")
CEILING = 254          # the most units a height is stored as: a cell at 255 is one the map could not hold
COVER = int(LIGHT["heightmap"]["cover_steps"])   # a cell's cover by a building or a structure is stored in this many steps
SUB = 4                # ... and counted on this many points a side in each cell
RING_CELLS = 1.5       # a crown's rim is stored this far past the crown (build_heightmap, trees)
REFINE = int(LIGHT["march"]["refine"])           # an interval of the march that may hold an edge is read at this many points
UNIT_STEP_M = 0.05     # a unit made coarser for a tall thing is a multiple of this


class HeightMap:
    def __init__(self, e0, n0, step, shape, zbase, units=None):
        self.e0, self.n0, self.step, self.shape, self.zbase = float(e0), float(n0), float(step), shape, float(zbase)
        # metres per stored unit of a building's, a tree's and a structure's height (light.json "heightmap"; coarser
        # where the area holds something taller than CEILING of them: fit_units)
        self.units = {k: float((units or LIGHT["heightmap"])[k]) for k in UNITS}
        h, w = shape
        self.terrain = np.zeros(shape)
        self.b_top = np.zeros(shape)                 # building top above terrain (m), 0 = none
        self.t_top = np.zeros(shape)
        self.t_bot = np.zeros(shape)
        self.s_top = np.zeros(shape)
        self.s_bot = np.zeros(shape)
        # the share of each cell a building or a structure covers, in COVER steps (0: none of it): an edge that
        # crosses a cell is read where it is, not at the cell's border (hm_at)
        self.b_cov = np.zeros(shape)
        self.s_cov = np.zeros(shape)
        self.b_id = np.full(shape, -1, np.int64)     # which building (for the shadow direction check)

    def whole_cells(self):
        """A map filled in by hand: every cell with a building or a structure is wholly covered by it."""
        self.b_cov = (self.b_top > 0).astype(float)
        self.s_cov = (self.s_top > 0).astype(float)
        return self

    def grid_en(self):
        h, w = self.shape
        return (self.e0 + (np.arange(w) + 0.5) * self.step, self.n0 + (np.arange(h) + 0.5) * self.step)

    def fit_units(self):
        """Each height's unit is light.json's, or as much coarser as the tallest thing of its kind in the map needs to
        be stored whole. (29 Nov 2026: the Red Bridge's deck is 75.2 m over the Alzette and a structure's height was
        held to 255 units of 0.25 m, 63.75 m: its top and its underside were both stored there, a deck with no
        thickness, and 449 of 10,400 points of the valley floor around it had lost its shadow at 13:00.)"""
        H = LIGHT["heightmap"]
        for key, a in zip(UNITS, (self.b_top, self.t_top, self.s_top)):
            need = math.ceil(float(a.max()) / CEILING / UNIT_STEP_M - 1e-9) * UNIT_STEP_M
            self.units[key] = round(max(float(H[key]), need), 4)
        return self

    def encoding(self):
        """light.json's "encoding": what the viewer and the checks read the stored map by."""
        return {**LIGHT["heightmap"], **self.units}

    def encode(self):
        H = self.units
        A = np.zeros(self.shape + (4,), np.uint8)
        B = np.zeros(self.shape + (4,), np.uint8)
        t = np.clip(np.round((self.terrain - self.zbase) * 100), 0, 65535).astype(np.uint16)
        A[..., 0] = t & 255
        A[..., 1] = t >> 8
        A[..., 2] = np.clip(np.ceil(self.b_top / H["building_unit_m"]), 0, 255)
        A[..., 3] = np.clip(np.ceil(self.t_top / H["tree_unit_m"]), 0, 255)
        B[..., 0] = np.clip(np.floor(self.t_bot / H["tree_unit_m"]), 0, 255)
        B[..., 1] = np.clip(np.ceil(self.s_top / H["structure_unit_m"]), 0, 255)
        B[..., 2] = np.clip(np.floor(self.s_bot / H["structure_unit_m"]), 0, 255)
        # a crown's rim (build_heightmap): stored upside down, the bottom over the top, both rounded outwards
        rim = (self.t_top > 0) & (self.t_bot > self.t_top)
        A[..., 3] = np.where(rim, np.clip(np.floor(self.t_top / H["tree_unit_m"]), 1, 255), A[..., 3])
        B[..., 0] = np.where(rim, np.clip(np.ceil(self.t_bot / H["tree_unit_m"]), 0, 255), B[..., 0])
        B[..., 0] = np.where(A[..., 3] > 0, B[..., 0], 0)
        B[..., 2] = np.where(B[..., 1] > 0, B[..., 2], 0)
        # cover: buildings in the low four bits, structures in the high; a cell with a height has some, and one
        # without has none
        cb = np.where(A[..., 2] > 0, np.clip(np.round(self.b_cov * COVER), 1, COVER), 0).astype(np.uint8)
        cs = np.where(B[..., 1] > 0, np.clip(np.round(self.s_cov * COVER), 1, COVER), 0).astype(np.uint8)
        B[..., 3] = cb | (cs << 4)
        return A, B

    @classmethod
    def decode(cls, A, B, e0, n0, step, zbase, units=None):
        """units: the stored map's own (its light.json "encoding")."""
        hm = cls(e0, n0, step, A.shape[:2], zbase, units)
        H = hm.units
        hm.terrain = zbase + (A[..., 0].astype(float) + A[..., 1].astype(float) * 256) / 100
        hm.b_top = A[..., 2] * H["building_unit_m"]
        hm.t_top = A[..., 3] * H["tree_unit_m"]
        hm.t_bot = B[..., 0] * H["tree_unit_m"]
        hm.s_top = B[..., 1] * H["structure_unit_m"]
        hm.s_bot = B[..., 2] * H["structure_unit_m"]
        hm.b_cov = (B[..., 3] & 15) / COVER
        hm.s_cov = (B[..., 3] >> 4) / COVER
        return hm


def _plan_cover(hm, V, T, bottom=False, block=256):
    """A mesh in plan, on SUB x SUB points in each cell of the map: the share of each cell's points under the mesh
    (in COVER steps), the mean height of the mesh's top over them (NaN: none), the triangle at the highest of
    them (-1), and with bottom=True the mean height of its underside. Done in blocks of cells, so the fine grid is
    never held whole."""
    h, w = hm.shape
    cov = np.zeros((h, w)); ztop = np.full((h, w), np.nan); zbot = np.full((h, w), np.nan)
    tri = np.full((h, w), -1, np.int64)
    if not len(T):
        return cov, ztop, tri, zbot
    P = np.column_stack([(V[:, 0] - hm.e0) / hm.step * SUB, (V[:, 1] - hm.n0) / hm.step * SUB])
    x, y = P[T, 0], P[T, 1]
    bx0, bx1, by0, by1 = x.min(1), x.max(1), y.min(1), y.max(1)
    for i0 in range(0, h, block):
        i1 = min(i0 + block, h)
        rows = np.flatnonzero((by1 >= i0 * SUB - 1) & (by0 <= i1 * SUB + 1))
        if not len(rows):
            continue
        for j0 in range(0, w, block):
            j1 = min(j0 + block, w)
            sel = rows[(bx1[rows] >= j0 * SUB - 1) & (bx0[rows] <= j1 * SUB + 1)]
            if not len(sel):
                continue
            bh, bw = (i1 - i0) * SUB, (j1 - j0) * SUB
            # Shift only vertices referenced in this block.
            verts, local = np.unique(T[sel].ravel(), return_inverse=True)
            local = local.reshape(-1, 3)
            Q = P[verts] - np.array([j0 * SUB, i0 * SUB])
            zb = np.full((bh, bw), np.inf); tb = np.full((bh, bw), -1, np.int64)
            raster_tris(Q, -V[verts, 2], local, bw, bh, zb, tb)
            ok = np.isfinite(zb)
            if not ok.any():
                continue
            cells = lambda a: a.reshape(i1 - i0, SUB, j1 - j0, SUB).transpose(0, 2, 1, 3).reshape(i1 - i0, j1 - j0, SUB * SUB)  # noqa: E731
            okc = cells(ok)
            n = okc.sum(-1)
            cov[i0:i1, j0:j1] = np.round(n / (SUB * SUB) * COVER) / COVER
            zc = cells(np.where(ok, -zb, 0.0))
            ztop[i0:i1, j0:j1] = np.where(n > 0, zc.sum(-1) / np.maximum(n, 1), np.nan)
            best = np.argmax(np.where(okc, cells(-zb), -np.inf), -1)
            tri[i0:i1, j0:j1] = np.where(n > 0, sel[np.take_along_axis(cells(np.maximum(tb, 0)), best[..., None], -1)[..., 0]], -1)
            if bottom:
                zu = np.full((bh, bw), np.inf); tu = np.full((bh, bw), -1, np.int64)
                raster_tris(Q, V[verts, 2], local, bw, bh, zu, tu)
                oku = cells(np.isfinite(zu))
                nu = oku.sum(-1)
                zbot[i0:i1, j0:j1] = np.where(nu > 0, cells(np.where(np.isfinite(zu), zu, 0.0)).sum(-1) / np.maximum(nu, 1), np.nan)
    # a cell whose cover rounds to nothing has nothing
    none = cov <= 0
    ztop[none] = np.nan; zbot[none] = np.nan; tri[none] = -1
    return cov, ztop, tri, zbot


def level_at_walls(terrain, top):
    """The height map's ground under the buildings (top: a building's top per cell, NaN where there is none). A
    building's top is stored above its own cell's ground, and the march reads the ground between the cells'
    centres. Where the ground steps up at a wall (higher outside than under the building), the ground read near
    the wall is part of the way up the step, and the top added to it stands over the roof: false shadows along the
    eaves (seen along the roofs of a first build whose ground had pits under the buildings; in the survey's own
    ground it is 9 m at the worst wall). Nobody sees the ground under a building, so in the cells that touch a
    cell without a building it is stored as high as the highest ground among those, never over the building's top."""
    from scipy import ndimage
    ok = np.isfinite(top)
    outside = ndimage.maximum_filter(np.where(ok, -np.inf, terrain), size=3, mode="nearest")
    return np.where(ok, np.maximum(terrain, np.minimum(outside, np.where(ok, top, np.inf))), terrain)


def cast_tris(mesh):
    """A structure's triangles that go into the height map: all but its parapets and railings. A parapet is half a
    metre thick and a railing thinner, under a cell of the map (heightmap.step_m): held in it, the parapet stood in
    the cells its line happened to cross and threw a toothed shadow along the deck under a low sun (the owner,
    4 Dec 2026: "some shadows are weird"). The deck, the arches and the piers cast the structure's shadow."""
    T = mesh["T"]
    if "cls" not in mesh or len(mesh["cls"]) != len(T):
        return T
    return T[np.asarray(mesh["cls"]) != G.CLASS["parapet"]]


def grid_spec(R):
    """The shadow height map of a scene, from the renderer's geometry (R: render.Renderer)."""
    sc = R.scene
    Hc = LIGHT["heightmap"]
    step = Hc["step_m"]
    x0, y0, x1, y1 = sc.polygon.buffer(Hc["margin_m"]).bounds
    x0, y0 = math.floor(x0 / step) * step, math.floor(y0 / step) * step
    w = int(math.ceil((x1 - x0) / step))
    h = int(math.ceil((y1 - y0) / step))
    zmin, _ = sc.z_range
    return x0, y0, step, (h, w), math.floor(zmin) - 5


def build_heightmap(R, sources=("terrain", "buildings", "trees", "structures"), grid=None) -> HeightMap:
    hm = HeightMap(*(grid or grid_spec(R)))
    step = hm.step
    h, w = hm.shape
    ee, nn = hm.grid_en()
    E, N = np.meshgrid(ee, nn)
    hm.terrain = R.hf.sample(E, N)
    if "buildings" in sources and R.building_shell is not None:
        B = R.building_shell
        cov, z, tb, _ = _plan_cover(hm, B["V"], B["T"])
        ok = np.isfinite(z)
        hm.terrain = level_at_walls(hm.terrain, z)
        hm.b_top = np.where(ok, np.maximum(z - hm.terrain, 0), 0)
        hm.b_cov = np.where(hm.b_top > 0, cov, 0)
        hm.b_id = np.where(ok, B["obj"][np.maximum(tb, 0)], -1)
    if "trees" in sources and R.tree_geo is not None:
        g = R.tree_geo
        C, r, b = g["C"], g["r"], g["b"]
        top = np.full(hm.shape, -np.inf)
        bot = np.full(hm.shape, np.inf)
        # a crown's rim: the cells just past it hold its top and bottom carried on outwards, where the bottom is
        # over the top. Read between a cell of the crown and one of its rim, the crown's thickness goes through
        # nothing where the crown ends, not at a cell's border; nothing is ever met in a cell of the rim itself
        rim = np.full(hm.shape, np.inf)                 # the least "thickness below nothing" of the rims over a cell
        rim_top = np.zeros(hm.shape); rim_bot = np.zeros(hm.shape)
        pad = RING_CELLS * step
        selected = (C[:, 1]+r+pad >= hm.n0) & (C[:, 1]-r-pad <= hm.n0+h*step)
        for i in np.flatnonzero(selected):
            j0 = int((C[i, 0] - r[i] - pad - hm.e0) / step); j1 = int((C[i, 0] + r[i] + pad - hm.e0) / step) + 1
            i0 = int((C[i, 1] - r[i] - pad - hm.n0) / step); i1 = int((C[i, 1] + r[i] + pad - hm.n0) / step) + 1
            j0, i0 = max(j0, 0), max(i0, 0)
            j1, i1 = min(j1, w), min(i1, h)
            if j1 <= j0 or i1 <= i0:
                continue
            de = ee[j0:j1][None, :] - C[i, 0]
            dn = nn[i0:i1][:, None] - C[i, 1]
            d2 = de ** 2 + dn ** 2
            q = 1 - d2 / r[i] ** 2
            m = q > 0
            # past the crown, its half thickness as far inside the rim as the cell is outside it (never more than
            # the crown's own): the two sides of the rim then meet at the rim. (Carried on by the crown's own
            # formula it grew without end, and a crown one cell wide lost its middle: 30 Nov 2026, a hole in a
            # young tree's shadow.)
            back = np.clip(2 * r[i] - np.sqrt(d2), 0, r[i])
            dz = b[i] * np.sqrt(np.where(m, q, np.clip(1 - back ** 2 / r[i] ** 2, 0, 1)))
            tt = np.where(m, C[i, 2] + dz, -np.inf)
            bb = np.where(m, C[i, 2] - dz, np.inf)
            top[i0:i1, j0:j1] = np.maximum(top[i0:i1, j0:j1], tt)
            bot[i0:i1, j0:j1] = np.minimum(bot[i0:i1, j0:j1], bb)
            out = ~m & (d2 <= (r[i] + pad) ** 2) & (dz < rim[i0:i1, j0:j1])
            rim[i0:i1, j0:j1] = np.where(out, dz, rim[i0:i1, j0:j1])
            rim_top[i0:i1, j0:j1] = np.where(out, C[i, 2] - dz, rim_top[i0:i1, j0:j1])
            rim_bot[i0:i1, j0:j1] = np.where(out, C[i, 2] + dz, rim_bot[i0:i1, j0:j1])
        ok = np.isfinite(top)
        edge = ~ok & np.isfinite(rim) & (rim_top - hm.terrain > LIGHT["heightmap"]["tree_unit_m"])
        hm.t_top = np.where(ok, np.maximum(top - hm.terrain, 0.25), np.where(edge, rim_top - hm.terrain, 0))
        hm.t_bot = np.where(ok, np.clip(bot - hm.terrain, 0, None), np.where(edge, rim_bot - hm.terrain, 0))
    if "structures" in sources:
        meshes = [m for m in (R.structure_meshes or []) + [R.decks] if len(m["T"])]
        if meshes:
            V = np.concatenate([m["V"] for m in meshes])
            off = np.cumsum([0] + [len(m["V"]) for m in meshes])[:-1]
            T = np.concatenate([cast_tris(m) + o for m, o in zip(meshes, off)])
            cov, zt, _, zbm = _plan_cover(hm, V, T, bottom=True)
            ok = np.isfinite(zt)
            hm.s_top = np.where(ok, np.maximum(zt - hm.terrain, 0.25), 0)
            hm.s_bot = np.where(ok, np.clip(np.where(np.isfinite(zbm), zbm, zt) - hm.terrain, 0, None), 0)
            hm.s_cov = np.where(ok, cov, 0)
    return hm.fit_units()


# ------------------------------------------------------------------------------------------------ reference march
def sun_vector(when: dt.datetime):
    az, el = position(when)
    a, e = math.radians(az), math.radians(el)
    return az, el, np.array([math.sin(a) * math.cos(e), math.cos(a) * math.cos(e), math.sin(e)])


def march_steps():
    M = LIGHT["march"]
    t, out = M["t0_m"], []
    for _ in range(M["steps"]):
        out.append(t)
        t *= M["growth"]
    return np.array(out)


def hm_at(hm: HeightMap, e, n):
    """The height map at (e, n), read between its cells' centres (as the viewer's shader, hmAt): the terrain
    bilinear; a building or a structure where the four cells around the point are more than half covered by one
    (their covers by their weights), at the covered parts' mean height; a tree where more than half of the four
    cells have one, at their mean heights (a crown's rim holds its bottom over its top, so the crown ends where the
    two meet). So the edge of what casts a shadow is a line where the thing's own edge is, not steps of a cell.
    Returns terrain, building top, tree top, tree bottom, structure top, structure bottom, and the building index
    of the heaviest cell that has one (-1: none)."""
    h, w = hm.shape
    gx, gy = (np.asarray(e, float) - hm.e0) / hm.step - 0.5, (np.asarray(n, float) - hm.n0) / hm.step - 0.5
    j0, i0 = np.floor(gx).astype(np.int64), np.floor(gy).astype(np.int64)
    fx, fy = gx - j0, gy - i0
    T = np.zeros(gx.shape)
    acc = {k: np.zeros(gx.shape) for k in ("pb", "hb", "pt", "ht", "hbt", "ps", "hs", "hbs")}
    by, best = np.full(gx.shape, -1, np.int64), np.zeros(gx.shape)
    for oi in (0, 1):
        for oj in (0, 1):
            ii, jj = np.clip(i0 + oi, 0, h - 1), np.clip(j0 + oj, 0, w - 1)
            wt = (fx if oj else 1 - fx) * (fy if oi else 1 - fy)
            T += wt * hm.terrain[ii, jj]
            b = hm.b_top[ii, jj]
            wb = wt * np.where(b > 0, hm.b_cov[ii, jj], 0)
            acc["pb"] += wb; acc["hb"] += wb * b
            more = wb > best
            by, best = np.where(more, hm.b_id[ii, jj], by), np.where(more, wb, best)
            t = hm.t_top[ii, jj]
            acc["pt"] += wt * (t > 0); acc["ht"] += wt * t; acc["hbt"] += wt * np.where(t > 0, hm.t_bot[ii, jj], 0)
            st = hm.s_top[ii, jj]
            ws = wt * np.where(st > 0, hm.s_cov[ii, jj], 0)
            acc["ps"] += ws; acc["hs"] += ws * st; acc["hbs"] += ws * hm.s_bot[ii, jj]
    on = lambda p, v: np.where(acc[p] > 0.5, acc[v] / np.maximum(acc[p], 1e-9), 0.0)
    return T, on("pb", "hb"), on("pt", "ht"), on("pt", "hbt"), on("ps", "hs"), on("ps", "hbs"), np.where(acc["pb"] > 0.5, by, -1)


def _met(col, zr, sources):
    """What the ray meets at height zr in the columns `col` (hm_at's returns): (anything, a building)."""
    T, bt, tt, tb, st, sb, _ = col
    hitb = (bt > 0) & (T + bt > zr) if "buildings" in sources else np.zeros(T.shape, bool)
    occ = hitb.copy()
    if "terrain" in sources:
        occ |= T > zr
    if "trees" in sources:
        occ |= (tt > 0) & (T + tb < zr) & (T + tt > zr)
    if "structures" in sources:
        occ |= (st > 0) & (T + sb < zr) & (T + st > zr)
    return occ, hitb


def _near(col, zlo, zhi, sources):
    """Whether the columns `col` hold something between the heights zlo and zhi: a ray that rises from zlo to zhi
    on its way to or from such a column may meet it between two steps of the march."""
    T, bt, tt, tb, st, sb, _ = col
    near = np.zeros(T.shape, bool)
    if "terrain" in sources:
        near |= T > zlo
    if "buildings" in sources:
        near |= (bt > 0) & (T + bt > zlo)
    if "trees" in sources:
        near |= (tt > 0) & (T + tb < zhi) & (T + tt > zlo)
    if "structures" in sources:
        near |= (st > 0) & (T + sb < zhi) & (T + st > zlo)
    return near


def shadow_ref(hm: HeightMap, e, n, z, az_deg, el_deg, sources=("terrain", "buildings", "trees", "structures"),
               who=False, normal=None):
    """1 where (e, n, z) is in a cast shadow for the sun at (az, el), else 0 (as the viewer's shader).
    With who=True also returns the building index that cast it (-1: something else or nothing). `normal` (the
    surfaces' unit normals, as the viewer has them): the march starts march.normal_m off the surface along the
    normal's level part, so a wall is not shadowed by its own cells.

    The march's steps grow with the distance, and a ray can pass through the top of a wall or the edge of a crown
    between two of them: the shadow's far edge then came and went with the distance to what cast it, a comb along
    every edge not square to the light (the owner, 30 Nov 2026: "shadows are not smooth"). So an interval between
    two steps is read at REFINE points when the column at either end holds something between the ray's two
    heights there. The first interval, from the surface itself, is not: the surface's own cells are in it."""
    e, n, z = (np.asarray(a, float) for a in (e, n, z))
    if el_deg <= 0:
        return (np.ones(e.shape), np.full(e.shape, -1)) if who else np.ones(e.shape)
    el_deg = max(el_deg, LIGHT["march"].get("min_cast_el_deg", 0.0))    # a shadow falls as from a sun this high at least
    a = math.radians(az_deg)
    dx, dy, tz = math.sin(a), math.cos(a), math.tan(math.radians(el_deg))
    bias = LIGHT["march"]["bias_m"]
    if normal is not None:
        off = LIGHT["march"].get("normal_m", 0.0)
        e, n = e + np.asarray(normal)[..., 0] * off, n + np.asarray(normal)[..., 1] * off
    shape = e.shape
    e, n, z = e.ravel(), n.ravel(), z.ravel()
    sh = np.zeros(e.shape, bool)
    by = np.full(e.shape, -1, np.int64)
    h, w = hm.shape
    e1, n1 = hm.e0 + w * hm.step, hm.n0 + h * hm.step
    inside_at = lambda ee, nn: (ee >= hm.e0) & (nn >= hm.n0) & (ee < e1) & (nn < n1)  # noqa: E731
    tp, colp, insp = None, None, None
    for t in march_steps():
        ee, nn, zr = e + dx * t, n + dy * t, z + tz * t + bias
        inside = inside_at(ee, nn)
        col = hm_at(hm, ee, nn)
        occ, hitb = _met(col, zr, sources)
        new = occ & inside & ~sh
        if who:
            by = np.where(new & hitb, col[6], by)
        sh |= new
        if tp is not None:
            zlo = z + tz * tp + bias
            edge = ~sh & ((_near(col, zlo, zr, sources) & inside) | (_near(colp, zlo, zr, sources) & insp))
            idx = np.flatnonzero(edge)
            for j in range(1, REFINE):
                if not len(idx):
                    break
                tj = tp + (t - tp) * j / REFINE
                ej, nj, zj = e[idx] + dx * tj, n[idx] + dy * tj, z[idx] + tz * tj + bias
                cj = hm_at(hm, ej, nj)
                oj, hj = _met(cj, zj, sources)
                oj &= inside_at(ej, nj)
                if who:
                    by[idx[oj & hj]] = cj[6][oj & hj]
                sh[idx[oj]] = True
                idx = idx[~oj]
        tp, colp, insp = t, col, inside
        if zr.min() > hm.terrain.max() + 80:
            break
    sh, by = sh.reshape(shape), by.reshape(shape)
    return (sh.astype(float), by) if who else sh.astype(float)


def lambert(normal, sunv):
    w = LIGHT["sun"]["wrap"]
    return np.clip((normal @ sunv + w) / (1 + w), 0, 1)


def encode_bands(R, folder, rows=512):
    """Two passes over temporary strips so every page uses the same units (layer-09-light.md)."""
    import tempfile
    from pathlib import Path
    from types import SimpleNamespace
    x, y, step, (h, w), base = grid_spec(R)
    if h <= rows:
        hm = build_heightmap(R)
        return hm, *hm.encode()
    fields = ("terrain", "b_top", "b_cov", "s_top", "s_bot", "s_cov", "t_top", "t_bot")
    units = {key: 0. for key in UNITS}
    ids = np.empty((h, w), dtype=np.int32)
    with tempfile.TemporaryDirectory(dir=folder) as temp:
        for i in range(0, h, rows):
            end = min(i + rows, h)
            low, high = max(i - 1, 0), min(h, end + 1)
            hm = build_heightmap(R, grid=(x, y + step * low, step, (high - low, w), base))
            keep = slice(i - low, end - low)
            for key in UNITS:
                units[key] = max(units[key], hm.units[key])
            ids[i:end] = hm.b_id[keep]
            np.savez(Path(temp) / f"{i}.npz", **{k: getattr(hm, k)[keep] for k in fields})
            del hm
        A = np.empty((h, w, 4), dtype=np.uint8)
        B = np.empty_like(A)
        for i in range(0, h, rows):
            end = min(i + rows, h)
            hm = HeightMap(x, y + step * i, step, (end - i, w), base, units)
            with np.load(Path(temp) / f"{i}.npz") as f:
                for k in fields:
                    setattr(hm, k, f[k])
            A[i:end], B[i:end] = hm.encode()
    meta = SimpleNamespace(e0=x, n0=y, step=step, shape=(h, w), zbase=base,
                           b_id=ids, encoding=lambda: {**LIGHT["heightmap"], **units})
    return meta, A, B
