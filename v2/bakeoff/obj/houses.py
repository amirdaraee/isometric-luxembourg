"""Fit simple roof planes and illustrated fronts to the stitched OBJ surface (specs/obj.md)."""

import json
import sys
from pathlib import Path

import numpy as np
import shapely as sh

from v2.bakeoff.obj.footprints import lots, polygon, terrain
from v2.bakeoff.obj.scene import canopy, current
from v2.config import palette, params
from v2.data.scene.facades import layout


def roof_faces(poly, eave, ridge):
    """Equal eaves, hip slopes and a narrow level ridge. Never follow small mesh ripples."""
    inner = sh.Polygon()
    if ridge > eave:
        reach = sh.maximum_inscribed_circle(poly, tolerance=0.25).length
        inner = poly.buffer(-min(reach * 0.84, ridge - eave), join_style=2)
    for part in (poly.difference(inner), inner):
        if part.is_empty:
            continue
        tris = sh.get_parts(sh.constrained_delaunay_triangles(part))
        xy = sh.get_coordinates(sh.orient_polygons(tris)).reshape(-1, 4, 2)[:, :3].reshape(-1, 2)
        h = np.where(sh.distance(poly.boundary, sh.points(xy)) < 0.001, eave, ridge)
        yield np.c_[xy, h]


def cells(poly, offset, z):
    a, b, c, d = poly.bounds
    x, y = np.maximum(0, (np.array([a, b]) - offset) * 2).astype(int)
    X, Y = ((np.array([c, d]) - offset) * 2 + 1).astype(int)
    j, i = np.mgrid[y : min(Y, len(z)), x : min(X, z.shape[1])]
    keep = sh.contains_xy(poly, offset[0] + (i + 0.5) / 2, offset[1] + (j + 0.5) / 2)
    return j[keep], i[keep]


def wall_color(a, b, normal, base, eave, z, rgb, offset):
    """Sample the rolled edge between ground and eaves, rejecting roof and street pixels."""
    n = max(2, round(np.linalg.norm(b - a) * 2))
    stations = np.linspace(0.08, 0.92, n)[:, None] * (b - a) + a
    xy = stations[:, None, :] + np.arange(-2, 2.25, 0.5)[None, :, None] * normal
    x, y = ((xy.reshape(-1, 2) - offset) * 2).astype(int).T
    valid = (x >= 0) & (y >= 0) & (x < z.shape[1]) & (y < z.shape[0])
    x, y = x[valid], y[valid]
    h = (z[y, x] - base) / (eave - base)
    good = (h > 0.27) & (h < 0.8)
    if good.sum() < max(5, n // 3):
        return None
    samples = rgb[y[good], x[good]].astype(float)
    r, g, b = samples.T
    samples = samples[(g <= 1.05 * r) | (g <= 1.1 * b)]
    if len(samples) < 5:
        return None
    from v2.bakeoff.obj.preview import paint

    return paint(samples)


def landscape(area):
    """Existing non-building layers identify woods and elevated transport decks."""
    from v2.data.geo import osm_area_en
    from v2.layers.render import ground_class

    ground = json.loads((current("_shared", "fetch_osm_ground") / "ground.json").read_text())
    woods = sh.union_all(
        [
            osm_area_en(el)
            for el in ground["elements"]
            if el["type"] in ("way", "relation") and ground_class(el.get("tags", {})) == "wood"
        ]
    )
    sh.prepare(woods)
    graph = json.loads((current(area, "scene_transport") / "graph.json").read_text())
    decks = sh.union_all(
        [
            sh.LineString(e["en"]).buffer(max(2, e["width"] / 2 + 1.5), cap_style="flat")
            for e in graph["edges"]
            if e["structure"] == "bridge" and len(e["en"]) > 1
        ]
    )
    sh.prepare(decks)
    return woods, decks


def build(root, area, out):
    d = root / ("assembled-" + area)
    state = json.loads((d / "joined.json").read_text())
    offset = np.array(state["origin"])
    ground, origin = terrain(root)
    z, rgb = [np.load(d / f"{key}.npy", mmap_mode="r") for key in ("height", "rgb")]
    # The existing tree layer corroborates vegetation, never supplies a footprint or height.
    with np.load(current(area, "scene_trees") / "trees.npz") as trees:
        trunks = sh.STRtree(sh.points(trees["e"], trees["n"]))
    woods, decks = landscape(area)
    scope = polygon(area)
    sh.prepare(scope)
    buildings, walls, roofs = [], [], {}
    verts, tris, kinds, owners = [], [], [], []
    nv = 0
    roof_keys = [
        "roof_tile",
        "roof_tile_old",
        "roof_tile_brown",
        "roof_slate_dark",
        "roof_slate_blue",
        "roof_slate_warm",
        "roof_slate",
    ]
    colors = np.array([palette()["buildings"][k]["rgb"] for k in roof_keys])
    p = params()["facades"]
    for ix, block in enumerate(sh.from_wkb(state["wkb"])):
        if ix % 250 == 0:
            print(ix, len(state["wkb"]), len(buildings), len(walls), flush=True)
        for lot in lots(block, z, offset):
            if not scope.intersects(lot):
                continue
            poly = sh.orient_polygons(lot.buffer(0).simplify(1.15))
            if poly.geom_type != "Polygon" or poly.area < 26 or poly.area / poly.length < 0.88:
                continue
            j, i = cells(poly, offset, z)
            if not len(i):
                continue
            gx, gy = (2 * (offset - origin)).astype(int)
            inside = (j + gy >= 0) & (i + gx >= 0) & (j + gy < ground.shape[0]) & (i + gx < ground.shape[1])
            land = np.full(j.shape, np.nan, dtype=ground.dtype)
            land[inside] = ground[j[inside] + gy, i[inside] + gx]
            heights = z[j, i]
            valid = np.isfinite(land) & (heights > land + 3)
            if valid.mean() < 0.65:
                continue
            base = float(np.percentile(land[valid], 10))
            low, mid, high = np.percentile(heights[valid], [22, 55, 93])
            flat = high - mid < 1.4
            ridge = float(max(base + 4, mid if flat else high))
            eave = float(max(base + 4, ridge if flat else max(low, ridge - 7)))
            if ridge - base > 160:
                raise ValueError(f"Unreasonable height {ridge - base} at {poly.centroid}")
            color = np.median(rgb[j[valid], i[valid]], axis=0)
            stems = len(trunks.query(poly, predicate="contains"))
            if decks.intersects(poly) and decks.intersection(poly).area > 0.35 * poly.area:
                continue
            if woods.contains(poly.representative_point()) and (stems or color[0] < 125):
                continue
            # At the coarse edges of the source even a whole hillside can be a smooth plane.
            if poly.area > 2000 and high - low > 6 and (stems >= 10 or color[0] < 95):
                continue
            if canopy(z, j, i, color, stems):
                continue
            roof = "roof_flat" if flat else roof_keys[np.linalg.norm(colors - color, axis=1).argmin()]
            bi = len(buildings)
            bid = f"obj-{bi}"
            roofs[bid] = {"roof": roof}
            rings = [list(r.coords) for r in [poly.exterior, *poly.interiors]]
            buildings.append(
                dict(
                    id=bid,
                    ground_z=base,
                    footprint=[rings],
                    footprint_m2=poly.area,
                    centre=list(poly.centroid.coords[0]),
                    height=ridge - base,
                    ridge_z=ridge,
                    roof_shape="flat" if flat else "hipped",
                    walls=[],
                    parts=[],
                )
            )

            def add(v, t, kind):
                nonlocal nv
                verts.append(v)
                tris.append(t + nv)
                nv += len(v)
                owners.extend([bi] * len(t))
                kinds.extend([kind] * len(t))

            for v in roof_faces(poly, eave, ridge):
                add(v, np.arange(len(v)).reshape(-1, 3), 1)
            H = eave - base
            paints = []
            first_wall = len(walls)
            for ring in rings:
                for a, b in zip(ring, ring[1:]):
                    a, b = np.array(a), np.array(b)
                    L = float(np.linalg.norm(b - a))
                    if L < 0.001:
                        continue
                    ux, uy = (b - a) / L
                    add(
                        np.array([(*a, base), (*b, base), (*b, eave), (*a, eave)]),
                        np.array([[0, 1, 2], [0, 2, 3]]),
                        2,
                    )
                    outline = [[0, 0], [L, 0], [L, H], [0, H], [0, 0]]
                    exterior = not block.contains(sh.Point((a + b) / 2 + np.array([uy, -ux]) * 1.15))
                    fl, bays, wins = layout(sh.box(0, 0, L, H), L, H, p) if exterior and L >= 2.2 else (0, 0, [])
                    if exterior and L >= 3:
                        color = wall_color(a, b, np.array([uy, -ux]), base, eave, z, rgb, offset)
                        if color:
                            paints.append((L, color))
                    doors = []
                    if bays >= 2 and L >= 6 and wins:
                        x0, y0, x1, y1 = wins[0]
                        if y0 < 2:
                            doors = [[x0, 0, x1, min(2.6, y1)]]
                            wins = wins[1:]
                    walls.append(
                        dict(
                            building=bid,
                            wall=f"{bid}-{len(walls)}",
                            base=[[*a, base], [*b, base]],
                            normal=[uy, -ux],
                            length=L,
                            height=H,
                            outline=outline,
                            floors=fl,
                            bays=bays,
                            windows=wins,
                            doors=doors,
                            shopfronts=[],
                            party=not exterior,
                            source="guess",
                        )
                    )
            if paints:
                coat = max(paints, key=lambda pair: pair[0])[1]
                for wall in walls[first_wall:]:
                    wall["paint_rgb"] = coat
    if not buildings:
        raise ValueError("No roofs")
    print(len(buildings), "houses", len(walls), "walls", len(kinds), "triangles", flush=True)
    out.mkdir(exist_ok=True, parents=True)

    def write(name, obj):
        with (out / f"{name}.json").open("w") as f:
            json.dump(obj, f, allow_nan=False, separators=(",", ":"))

    write("facades", dict(walls=walls))
    write("buildings", dict(buildings=buildings))
    write("roofs", dict(roofs=roofs))
    np.savez(
        out / "mesh.npz",
        verts=np.concatenate(verts) - [70000, 65000, 0],
        tris=np.concatenate(tris).astype("i4"),
        tri_kind=np.array(kinds, "u1"),
        tri_bld=np.array(owners, "i4"),
        origin_en=[70000, 65000],
    )
    scene = json.loads((current(area, "scene") / "scene.json").read_text())
    for k in ("fronts", "photo_paint"):
        scene["parts"].pop(k, None)
    for k in ("buildings", "facades", "roofs"):
        scene["parts"][k] = {"folder": str(out.resolve())}
    scene["obj_preview"] = True
    write("scene", scene)


if __name__ == "__main__":
    build(Path(sys.argv[1]), sys.argv[2], Path(sys.argv[3]))
