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


def place(objs, boxes, blockers, trunks, water, area, keep_out, ground, stands=None, taken=None):
    """The objects that can stand, with their heights, and why the others cannot. objs: wanted()'s rows; boxes: a
    model's box by kind; blockers: the buildings' outlines; trunks: (m, 2) trees; ground(e, n): the terrain's
    height; stands(outline): standing()'s test. An object with a reach (its row's sixth number) is put on the nearest place within it that can hold
    it, tried every 2 m outwards. Returns (kept rows [kind, e, n, z, face, scale], {reason: count})."""
    tree = STRtree(blockers) if len(blockers) else None
    kept, why, taken = [], {}, list(taken or [])              # taken: what stands there already (the monuments)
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


# ---- what flares and moves (drawn by the viewer as points of light) ------------------------------------------------

def tree_lights(T, places, spec):
    """Lights in the trees within spec.within_m of an event's places: for each such tree of spec.least_height_m or
    more, points up its trunk and through its crown, as [e, n, z]. Where each hangs is a hash of the tree's place
    in the survey, so it is the same in every build."""
    from v2.layers import detail
    out = []
    e, n, base, h, r = (T[k].astype(float) for k in ("e", "n", "base_z", "height", "crown_r"))
    for pl in places:
        near = np.flatnonzero((np.hypot(e - pl["at"][0], n - pl["at"][1]) < spec["within_m"]) & (h >= spec["least_height_m"]))
        for i in near:
            k = int(np.clip(h[i] * 2.2, 10, 40))
            u = detail.ihash(np.full(k * 3, int(i), np.int64), np.arange(k * 3)).reshape(k, 3)
            for j in range(k):
                up = 0.12 + 0.8 * (j + u[j, 0]) / k                       # from the foot of the trunk to near the top
                out_r = 0.3 if up < 0.35 else r[i] * 0.75 * np.sqrt(u[j, 1]) * np.sin(np.pi * min((up - 0.3) / 0.7, 1.0)) + 0.3
                a = 2 * np.pi * (u[j, 2] if up >= 0.35 else j * 0.31)
                out.append([round(float(e[i] + out_r * np.cos(a)), 2), round(float(n[i] + out_r * np.sin(a)), 2), round(float(base[i] + up * h[i]), 2)])
    return out


def torch_route(graph, area, spec, ground):
    """A procession's way: along the named streets, from their far end to the end nearest the first of the places
    it goes on to, then to those places. [e, n, z] every two metres or so."""
    from scipy.sparse import csr_matrix
    from scipy.sparse.csgraph import dijkstra
    edges = [e for e in graph["edges"] if e.get("name") in spec["streets"] and e["mode"] in ("road", "path", "steps")
             and area.intersects(shapely.LineString(e["en"]))]
    then = [np.array(p, float) for p in spec["then"]]
    pts = []
    if edges:
        ids = sorted({n for e in edges for n in (e["a"], e["b"])})
        ix = {n: i for i, n in enumerate(ids)}
        at = {}
        for e in edges:
            at[e["a"]], at[e["b"]] = np.array(e["en"][0]), np.array(e["en"][-1])
        rows = [ix[e["a"]] for e in edges] + [ix[e["b"]] for e in edges]
        cols = [ix[e["b"]] for e in edges] + [ix[e["a"]] for e in edges]
        w = [e["length"] for e in edges] * 2
        G = csr_matrix((w, (rows, cols)), shape=(len(ids), len(ids)))
        end = min(ids, key=lambda n: float(np.hypot(*(at[n] - then[0]))))
        D, pred = dijkstra(G, indices=ix[end], return_predecessors=True)
        far = int(np.argmax(np.where(np.isfinite(D), D, -1)))
        chain = [far]
        while chain[-1] != ix[end] and pred[chain[-1]] >= 0:
            chain.append(int(pred[chain[-1]]))
        by = {(ix[e["a"]], ix[e["b"]]): e for e in edges}
        for u, v in zip(chain[:-1], chain[1:]):
            e = by.get((u, v))
            en = np.array(e["en"]) if e is not None else np.array(by[(v, u)]["en"])[::-1]
            pts += en.tolist() if not pts else en[1:].tolist()
    pts += [p.tolist() for p in then]
    P = np.array(pts, float)
    cum = np.r_[0.0, np.cumsum(np.hypot(*np.diff(P, axis=0).T))]
    s = np.arange(0.0, cum[-1], 2.0)
    x, y = np.interp(s, cum, P[:, 0]), np.interp(s, cum, P[:, 1])
    z = np.asarray(ground(x, y), float) + 1.9                        # a torch is carried at head height
    return [[round(float(a), 2), round(float(b), 2), round(float(c), 2)] for a, b, c in zip(x, y, z)]


def height_map(folder):
    """Only the two occupied-height channels needed by standing(), in encoded units."""
    from v2.layers.common import unpack_bin
    from types import SimpleNamespace
    li = json.loads((folder / "light.json").read_text())
    shape = (li["height"], li["width"], 4)
    buildings = unpack_bin((folder / "shadow_a.bin").read_bytes(), shape, np.uint8)[..., 2].copy()
    structures = unpack_bin((folder / "shadow_b.bin").read_bytes(), shape, np.uint8)[..., 1].copy()
    return SimpleNamespace(b_top=buildings, s_top=structures, shape=shape[:2], e0=li["e0"], n0=li["n0"], step=li["step"])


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
    rgb = lambda name: [int(v) for v in models._c("events", name)]      # noqa: E731
    # the monuments (v2/layers/monuments.py): always on the map, and nothing of an event stands on one
    from v2.layers import monuments
    mon_rows, mon_list, mon_shapes, mon_left = monuments.build(
        json.loads((ctx.dep("fetch_osm_monuments") / "monuments.json").read_text())["elements"], area, boxes, index,
        STRtree(fps) if fps else None, water, terrain.sample)
    for ev in spec["events"]:
        rows, places = [], []
        for pl in ev["places"]:
            kept, why = place(wanted(pl["layout"]), boxes, fps, trunks, water, area, pl.get("keep_out", []), terrain.sample, stands, mon_shapes)
            for k, v in why.items():
                left[f"{ev['id']}: {k}"] = left.get(f"{ev['id']}: {k}", 0) + v
            if kept:
                places.append({"name": pl["name"], "e": pl["at"][0], "n": pl["at"][1], "objects": len(kept)})
            for i, (kind, e, n, z, face, scale) in enumerate(kept):
                col = (len(rows) * 2 + len(rows) // 3) % colours[kind] if colours[kind] else -1     # no two neighbours alike
                rows.append([index[kind], round(e, 2), round(n, 2), round(z, 2), round(math.radians(face), 4), col, scale])
        more = {}
        if ev.get("tree_lights") and ev["places"]:
            more["sparks"] = {"at": tree_lights(T, ev["places"], ev["tree_lights"]), "rgb": rgb(ev["tree_lights"]["colour"])}
        if ev.get("torches"):
            t = ev["torches"]
            graph = json.loads((ctx.dep("scene_transport") / "graph.json").read_text())
            more["torches"] = {"route": torch_route(graph, area, t, terrain.sample), "rgb": rgb(t["colour"]),
                               **{k: t[k] for k in ("from_hour", "minutes", "every_m", "speed_m_s")}}
        if ev.get("fireworks"):
            f = ev["fireworks"]
            z = float(terrain.sample(np.array([f["at"][0]]), np.array([f["at"][1]]))[0]) if area.buffer(100).contains(shapely.Point(f["at"])) else None
            more["fireworks"] = {"e": f["at"][0], "n": f["at"][1], "z": round((z if z is not None and np.isfinite(z) else float(np.nanmedian(terrain.sample(*np.array(area.exterior.coords).T)))) + f["above_m"], 1),
                                 "rgb": [rgb(c) for c in f["colours"]], **{k: f[k] for k in ("from_hour", "minutes", "burst_m")}}
        if rows or more:
            out.append({"id": ev["id"], "name": ev["name"], "rule": ev["rule"], "season": ev.get("season"), "hour": ev.get("hour"),
                        "note": ev.get("note", ""), "places": places, "objects": rows, **more})
    # the construction sites (v2/layers/works.py): always on the map
    from v2.layers import works
    ground_osm = json.loads((ctx.dep("fetch_osm_ground") / "ground.json").read_text())
    site_rows, site_list, site_left = works.build(ground_osm["elements"] if isinstance(ground_osm, dict) else ground_osm, area, boxes, index,
                                                  STRtree(fps) if fps else None, trunks, water, terrain.sample, stands, ctx.params["works"])
    # the city's road works and digs of its list's day (works.roads): the stretches closed, and what stands for them
    city = json.loads((ctx.dep("fetch_city_works") / "city_works.json").read_text())
    graph = json.loads((ctx.dep("scene_transport") / "graph.json").read_text())
    lines = {r[0] for s in json.loads((ctx.dep("scene_transit") / "transit.json").read_text())["shapes"] for run in s["runs"] for r in run}
    Wc, Dc = works.city(city, area)
    kept, road_list, dig_list, road_left, shut = works.roads(graph["edges"], Wc, Dc, lines, boxes, STRtree(fps) if fps else None, trunks, water,
                                                              area, terrain.sample, stands, ctx.params["works"])
    site_rows += works.release_rows(kept, index)
    # the terraces and the awnings (v2/layers/streetlife.py): off the monuments, the events' ground and the works
    from v2.config import raw_dir
    from v2.layers import streetlife
    kind_of = {i: k for k, i in index.items()}
    used = [outline(boxes[kind_of[r[0]]], r[1], r[2], math.degrees(r[4]), r[6]) for ev in out for r in ev["objects"]]
    used += [outline(works.foot(kind_of[r[0]], boxes), r[1], r[2], math.degrees(r[4]), r[6]) for r in site_rows]
    walls = json.loads((ctx.dep("scene_facades") / "facades.json").read_text())
    street = streetlife.build(json.loads((raw_dir() / "osm" / "places.json").read_text())["elements"], walls["walls"] if isinstance(walls, dict) else walls,
                              graph["edges"], area, boxes, index, colours, STRtree(fps) if fps else None, trunks, water, terrain.sample, stands,
                              used + list(mon_shapes), ctx.params["streetlife"])
    (ctx.out / "events.json").write_text(json.dumps({"events": out, "works": {
        "sites": site_list, "roads": road_list, "digs": dig_list, "closed": sorted(shut), "snapshot": city["snapshot"], "objects": site_rows},
        "monuments": {"list": mon_list, "objects": mon_rows}, "street": street}, ensure_ascii=False))
    return {"events": {e["id"]: len(e["objects"]) for e in out}, "left_out": left,
            "works": {"sites": len(site_list), "objects": len(site_rows), "left_out": site_left,
                      "roads": len(road_list), "roads_drawn": sum(1 for w in road_list if w["closed"]), "closed_m": sum(w["closed_m"] for w in road_list),
                      "digs": len(dig_list), "digs_drawn": sum(1 for d in dig_list if d["at"]), "roads_left_out": road_left},
            "street": {"terraces": len(street["places"]), "tables": len(street["terraces"]), "awning_pieces": len(street["awnings"]),
                       "without_room": [p["name"] for p in street["places"] if not p["tables"]]},
            "monuments": {"drawn": len(mon_rows), "by_model": {k: sum(1 for m in mon_list if m["stands"] and m["model"] == k) for k in sorted({m["model"] for m in mon_list})},
                          "left_out": mon_left},
            "lights": {e["id"]: {k: (len(e[k]["at"]) if k == "sparks" else len(e[k].get("route", [])) or 1) for k in ("sparks", "torches", "fireworks") if k in e}
                       for e in out if any(k in e for k in ("sparks", "torches", "fireworks"))}}
