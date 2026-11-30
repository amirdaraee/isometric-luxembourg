"""Layer 13: the events' objects and where they stand (spec: v2/docs/specs/layer-13-events.md).

An event is a set of objects (models.py: chalets, tents, a fir, a stage) placed on the ground of a square for the
days of its rule. They are objects keyed to the ground, never a patch of the map's pixels: the tiles under them are
the same on any day, and the viewer draws the day's objects into the same buffers, so they are lit, shadowed and
hidden behind a house like anything else. Where they stand is written down by hand (v2/data/events/events.json,
laid out from the squares' plans and from photographs of each event); this stage only refuses what cannot stand:
an object in a building, on anything else the map draws standing, on a tree's trunk, in water, on a slope, in a
keep-out circle or in another object is left out, and counted.

events.json (the release's): per event its id, name, rule, season and hour, its places, and its objects as rows of
[model, e, n, z, heading (radians from east), colour (an index into the model's colours, -1: its own), scale].
"""
from __future__ import annotations

import json
import math

import numpy as np
import shapely
from shapely import STRtree
from shapely.ops import unary_union

from v2.config import REPO
from v2.data.geo import area_polygon
from v2.data.scene.buildings import footprints, load
from v2.data.scene.water import load_polygons
from v2.layers import models

SOURCE = REPO / "v2/data/events/events.json"
RULES = {"wall_m": 0.4,           # an object keeps this far from a building's wall
         "trunk_m": 0.9,          # ... and this far from a tree's trunk
         "apart_m": 0.25,         # ... and from another object
         "level_m": 0.7}          # the ground under an object does not differ by more than this


def wanted(layout):
    """A layout's pieces as single objects: (kind, e, n, face in degrees, scale), and for one object that may be
    put on the nearest ground that can hold it, how far from its place that may be (m)."""
    out = []
    for p in layout:
        s = float(p.get("scale", 1.0))
        if "one" in p:
            out.append((p["one"], float(p["at"][0]), float(p["at"][1]), float(p.get("face", 0.0)), s, float(p.get("within", 0.0))))
        elif "row" in p:
            a, b = np.array(p["from"], float), np.array(p["to"], float)
            n = max(int(np.hypot(*(b - a)) // p["every"]), 0) + 1
            span = (n - 1) * p["every"]
            d = (b - a) / max(np.hypot(*(b - a)), 1e-9)
            start = a + d * (np.hypot(*(b - a)) - span) / 2            # the row is centred on its line
            for i in range(n):
                q = start + d * i * p["every"]
                out.append((p["row"], float(q[0]), float(q[1]), float(p.get("face", 0.0)), s))
        elif "ring" in p:
            c = np.array(p["at"], float)
            for i in range(int(p["count"])):
                a = 2 * math.pi * i / p["count"]
                face = math.degrees(a) + (0.0 if p.get("face", "out") == "out" else 180.0)
                out.append((p["ring"], float(c[0] + p["radius"] * math.cos(a)), float(c[1] + p["radius"] * math.sin(a)), face, s))
    return out


def outline(box, e, n, face_deg, scale):
    """An object's outline on the ground: its model's box, turned and put in its place."""
    (x0, y0, _), (x1, y1, _) = box
    a = math.radians(face_deg)
    c, s = math.cos(a), math.sin(a)
    pts = [(x * scale, y * scale) for x, y in ((x0, y0), (x1, y0), (x1, y1), (x0, y1))]
    return shapely.Polygon([(e + x * c - y * s, n + x * s + y * c) for x, y in pts])


def refusal(g, tree, trunks, water, area, keep_out, taken, ground, stands=None):
    """Why an object with outline g cannot stand (None: it can), and the ground's heights under it."""
    if not area.contains(g):
        return "outside the area", None
    if stands is not None and stands(g):
        return "on something the map draws standing", None
    if tree is not None and len(tree.query(g.buffer(RULES["wall_m"]), predicate="intersects")):
        return "in or against a building", None
    if len(trunks) and shapely.contains_xy(g.buffer(RULES["trunk_m"]), trunks[:, 0], trunks[:, 1]).any():
        return "on a tree's trunk", None
    if water is not None and g.intersects(water):
        return "in water", None
    if any(g.intersects(shapely.Point(x, y).buffer(r)) for x, y, r in keep_out):
        return "in a keep-out circle", None
    if any(g.buffer(RULES["apart_m"]).intersects(t) for t in taken):
        return "in another object", None
    xs, ys = np.array(g.exterior.coords)[:4].T
    c = g.centroid
    z = ground(np.r_[xs, c.x, (xs + c.x) / 2], np.r_[ys, c.y, (ys + c.y) / 2])
    if not np.isfinite(z).all() or float(z.max() - z.min()) > RULES["level_m"]:
        return "on a slope", None
    return None, z


def standing(hm):
    """Whether an outline lies on something the map draws standing: a cell of the shadow height map (hm) with a
    building or a structure whose centre is in it. The buildings' outlines do not hold everything that stands (a
    car park's lift on Place Guillaume II stood in a row of chalets, 30 Nov 2026); the height map does, since it
    is drawn from the same meshes as the map."""
    solid = (hm.b_top > 0) | (hm.s_top > 0)

    def f(g):
        x0, y0, x1, y1 = g.bounds
        j0, j1 = max(int((x0 - hm.e0) / hm.step), 0), min(int((x1 - hm.e0) / hm.step) + 1, hm.shape[1])
        i0, i1 = max(int((y0 - hm.n0) / hm.step), 0), min(int((y1 - hm.n0) / hm.step) + 1, hm.shape[0])
        ii, jj = np.nonzero(solid[i0:i1, j0:j1])
        if not len(ii):
            return False
        return bool(shapely.contains_xy(g, hm.e0 + (j0 + jj + 0.5) * hm.step, hm.n0 + (i0 + ii + 0.5) * hm.step).any())
    return f


def place(objs, boxes, blockers, trunks, water, area, keep_out, ground, stands=None):
    """The objects that can stand, with their heights, and why the others cannot. objs: wanted()'s rows; boxes: a
    model's box by kind; blockers: the buildings' outlines; trunks: (m, 2) trees; ground(e, n): the terrain's
    height; stands(outline): standing()'s test. An object with a reach (its row's sixth number) is put on the nearest place within it that can hold
    it, tried every 2 m outwards. Returns (kept rows [kind, e, n, z, face, scale], {reason: count})."""
    tree = STRtree(blockers) if len(blockers) else None
    kept, why, taken = [], {}, []
    for kind, e, n, face, scale, *more in objs:
        within = more[0] if more else 0.0
        tries = [(0.0, 0.0)]
        if within > 0:
            k = int(within // 2)
            ring = [(i * 2.0, j * 2.0) for i in range(-k, k + 1) for j in range(-k, k + 1) if 0 < math.hypot(i, j) * 2.0 <= within]
            tries += sorted(ring, key=lambda d: math.hypot(*d))
        first = None
        for de, dn in tries:
            g = outline(boxes[kind], e + de, n + dn, face, scale)
            r, z = refusal(g, tree, trunks, water, area, keep_out, taken, ground, stands)
            if r is None:
                kept.append([kind, e + de, n + dn, float(z.max()), face, scale])
                taken.append(g)
                break
            first = first or r
        else:
            why[first] = why.get(first, 0) + 1
    return kept, why


def height_map(folder):
    """The released shadow height map of a layer_light folder."""
    from v2.layers.common import unpack_bin
    from v2.layers.light import HeightMap
    li = json.loads((folder / "light.json").read_text())
    shape = (li["height"], li["width"], 4)
    A = unpack_bin((folder / "shadow_a.bin").read_bytes(), shape, np.uint8)
    B = unpack_bin((folder / "shadow_b.bin").read_bytes(), shape, np.uint8)
    return HeightMap.decode(A, B, li["e0"], li["n0"], li["step"], li["zbase"], li["encoding"])


def build(ctx):
    from v2.data.scene.grid import Grid
    spec = json.loads(SOURCE.read_text())
    area = area_polygon(ctx.area)
    fps = list(footprints(load(ctx.dep("scene_buildings"))))
    T = np.load(ctx.dep("scene_trees") / "trees.npz")
    trunks = np.column_stack([T["e"], T["n"]])
    water = load_polygons(ctx.dep("scene_water") / "water.json")
    water = unary_union(water) if water else None
    terrain = Grid.load(ctx.dep("scene_terrain") / "terrain.npz", "mnt")
    stands = standing(height_map(ctx.dep("layer_light")))
    _, info = models.build_all()
    index = {m["kind"]: i for i, m in enumerate(info)}
    boxes = {m["kind"]: m["box"] for m in info}
    colours = {m["kind"]: len(m["colours"]) for m in info}
    out, left = [], {}
    for ev in spec["events"]:
        rows, places = [], []
        for pl in ev["places"]:
            kept, why = place(wanted(pl["layout"]), boxes, fps, trunks, water, area, pl.get("keep_out", []), terrain.sample, stands)
            for k, v in why.items():
                left[f"{ev['id']}: {k}"] = left.get(f"{ev['id']}: {k}", 0) + v
            if kept:
                places.append({"name": pl["name"], "e": pl["at"][0], "n": pl["at"][1], "objects": len(kept)})
            for i, (kind, e, n, z, face, scale) in enumerate(kept):
                col = (len(rows) * 2 + len(rows) // 3) % colours[kind] if colours[kind] else -1     # no two neighbours alike
                rows.append([index[kind], round(e, 2), round(n, 2), round(z, 2), round(math.radians(face), 4), col, scale])
        if rows:
            out.append({"id": ev["id"], "name": ev["name"], "rule": ev["rule"], "season": ev.get("season"), "hour": ev.get("hour"),
                        "note": ev.get("note", ""), "places": places, "objects": rows})
    (ctx.out / "events.json").write_text(json.dumps({"events": out}, ensure_ascii=False))
    return {"events": {e["id"]: len(e["objects"]) for e in out}, "left_out": left}
