"""Reconstruct an illustrated building layer from a textured mesh (specs/obj.md)."""

import json
import sys
from pathlib import Path

import numpy as np
from scipy import ndimage as nd
import shapely as sh

from v2.config import params, v2_data
from v2.data.scene.grid import Grid
from v2.data.scene.facades import layout


def current(area, stage):
    d = v2_data() / area / stage
    return d / json.loads((d / "current.json").read_text())["folder"]


def canopy(z, j, i, color, stems):
    """Dark vegetation can appear blue in shade. Test for locally planar roof surfaces."""
    if not stems or color[0] >= 125 or (stems == 1 and color[0] >= 90):
        return False
    inner = (j >= 2) & (i >= 2) & (j < z.shape[0] - 2) & (i < z.shape[1] - 2)
    if not inner.any():
        return False
    j, i = j[inner], i[inner]
    twice = 2 * z[j, i]
    dx = z[j, i - 2] + z[j, i + 2] - twice
    dy = z[j - 2, i] + z[j + 2, i] - twice
    return np.mean(np.hypot(dx, dy) < 0.25) < 0.24


def polygons(mask, origin):
    rows, starts = np.nonzero(mask & ~np.pad(mask[:, :-1], ((0, 0), (1, 0))))
    _, ends = np.nonzero(mask & ~np.pad(mask[:, 1:], ((0, 0), (0, 1))))
    e, n = origin
    cells = sh.box(e + starts / 4, n + rows / 4, e + (ends + 1) / 4, n + (rows + 1) / 4)
    for poly in sh.get_parts(sh.union_all(cells)):
        if poly.area > 35:
            yield sh.orient_polygons(poly.simplify(1.15))


def extract(folder, area):
    plan = np.load(folder / "plan.npz")
    z = plan["height"].astype(float)
    origin = plan["en"] - len(z) / 8
    ground = Grid.load(current(area, "scene_terrain") / "terrain.npz")
    y, x = np.indices(z.shape)
    land = ground.sample(origin[0] + (x + 0.5) / 4, origin[1] + (y + 0.5) / 4)
    # The lower mode of surface minus bare earth is the exposed pavement.
    delta = (land - z)[np.isfinite(land) & (z != 0)]
    hist, edges = np.histogram(delta, bins=np.arange(-25, 25, 0.1))
    dz = float(edges[hist.argmax()] + 0.05)
    z += dz
    rgb = plan["rgb"].astype(float)
    green = (rgb[:, :, 1] > rgb[:, :, 0] * 1.05) & (rgb[:, :, 1] > rgb[:, :, 2] * 1.14)
    elevated = (z - land > 4.5) & (nd.uniform_filter(green.astype(float), 9) < 0.35)
    mask = nd.binary_opening(nd.binary_closing(elevated, iterations=4), iterations=6)
    mask = ~nd.binary_opening(~mask, iterations=5)
    top = Grid(nd.median_filter(z, size=5), *origin, 0.25)
    walls = []
    buildings = []
    verts = []
    tris = []
    kinds = []
    owners = []
    roof = nd.maximum_filter(top.z, size=13)
    detail = nd.maximum_filter(top.z, size=5)
    for poly in polygons(mask, origin):
        if not poly.is_valid:
            raise ValueError("Invalid outline")
        bi = len(buildings)
        bid = f"obj-{bi}"

        def add(points, faces, kind):
            tris.extend(np.array(faces) + len(verts))
            verts.extend(points)
            kinds.extend([kind] * len(faces))
            owners.extend([bi] * len(faces))

        rings = [list(r.coords) for r in [poly.exterior, *poly.interiors]]
        pts = np.array(poly.exterior.coords)
        base = float(np.nanmedian(ground.sample(*pts.T)))
        if not np.isfinite(base):
            raise ValueError("Missing ground")

        # Sample in from the edge: the mesh rolls over the cornice.
        def height(xy):
            u, v = ((xy - origin) * 4).astype(int).T
            return roof[v.clip(0, len(z) - 1), u.clip(0, len(z) - 1)]

        levels = []
        outer = poly
        for distance in range(2, 24, 2):
            inner = poly.buffer(-distance, join_style=2).intersection(outer)
            if inner.is_empty:
                break
            inner = sh.segmentize(inner, 2.5)
            levels.append(outer.difference(inner))
            outer = inner
        levels.append(outer)
        border = poly.boundary
        sh.prepare(border)
        ridge = base
        for part in levels:
            for tri in sh.get_parts(sh.constrained_delaunay_triangles(part)):
                xy = np.asarray(sh.orient_polygons(tri).exterior.coords)[:3]
                h = np.maximum(height(xy), base + 4)
                inside = sh.distance(border, sh.points(xy)) > 1
                u, v = ((xy[inside] - origin) * 4).astype(int).T
                h[inside] = np.maximum(detail[v, u], base + 4)
                ridge = max(ridge, h.max())
                add(np.c_[xy, h], [[0, 1, 2]], 1)
        for ring in rings:
            for a, b in zip(ring, ring[1:]):
                a, b = np.array(a), np.array(b)
                L = np.linalg.norm(b - a)
                if L < 0.001:
                    continue
                ux, uy = (b - a) / L
                h = np.maximum(height(np.array([a, b])), base + 4)
                add([(*a, base), (*b, base), (*b, h[1]), (*a, h[0])], [[0, 1, 2], [0, 2, 3]], 2)
                H = float(h.min() - base)
                outline = [[0, 0], [L, 0], [L, h[1] - base], [0, h[0] - base], [0, 0]]
                floors, bays, wins = layout(sh.Polygon(outline), L, H, params()["facades"])
                walls.append(
                    dict(
                        building=bid,
                        wall=f"{bid}-{len(walls)}",
                        base=[[*a, base], [*b, base]],
                        normal=[uy, -ux],
                        length=L,
                        height=H,
                        outline=outline,
                        floors=floors,
                        bays=bays,
                        windows=wins,
                        doors=[],
                        shopfronts=[],
                        party=False,
                        source="guess",
                        dz=dz,
                    )
                )
        buildings.append(
            dict(
                id=bid,
                ground_z=base,
                footprint=[rings],
                footprint_m2=poly.area,
                centre=list(poly.centroid.coords[0]),
                height=ridge - base,
                ridge_z=ridge,
                roof_shape="complex",
                walls=[],
                parts=[],
            )
        )
    if not buildings:
        raise ValueError("No roofs")
    print(len(buildings), "blocks", len(walls), "walls", len(tris), "triangles", dz, "vertical offset")
    for name, obj in [("walls", walls), ("buildings", {"buildings": buildings})]:
        (folder / f"{name}.json").write_text(json.dumps(obj, allow_nan=False))
    np.savez_compressed(
        folder / "mesh.npz",
        verts=np.array(verts) - [70000, 65000, 0],
        tris=np.array(tris, dtype="i4"),
        tri_kind=np.array(kinds, dtype="u1"),
        tri_bld=np.array(owners, dtype="i4"),
        origin_en=[70000, 65000],
    )


if __name__ == "__main__":
    extract(Path(sys.argv[1]), sys.argv[2])
