"""The events' objects and the models (layers 12 and 13; gate G1, check_events).

The layouts are written by hand and the build leaves out what cannot stand (events.place). This check asks the
released list again, from the scene: every object it holds stands where an object may (L13.2), every event of the
source list is there with something to show, and the models are sound meshes whose vehicles have the simulation's
sizes.
"""
from __future__ import annotations

import json
import math

import numpy as np
import shapely
from shapely.ops import unary_union

from v2.checks.framework import Report
from v2.data.geo import area_polygon
from v2.data.scene.buildings import footprints, load
from v2.data.scene.grid import Grid
from v2.data.scene.water import load_polygons
from v2.layers import events, models, works


def check_events(ctx):
    rep = Report("events")
    J = json.loads((ctx.dep("layer_events") / "events.json").read_text())
    info = json.loads((ctx.dep("layer_models") / "models.json").read_text())["models"]
    M = np.fromfile(ctx.dep("layer_models") / "models.bin", "<f4").reshape(-1, 10)
    # the models: whole numbers, unit normals, classes the viewer knows; a vehicle as long as the simulation moves it
    rep.at_most("M1", "model vertices that are not numbers, or whose normal is not a unit vector",
                int((~np.isfinite(M).all(1)).sum() + (np.abs(np.linalg.norm(M[:, 3:6], axis=1) - 1) > 1e-3).sum()), 0)
    cls = np.mod(M[:, 9], 16)
    rep.at_most("M2", "model vertices of a class the viewer does not know, or with a colour outside 0 to 1",
                int((~np.isin(cls, list(models.CLASSES.values()))).sum() + ((M[:, 6:9] < 0) | (M[:, 6:9] > 1)).any(1).sum()), 0)
    off = []
    for m in info:
        v = M[m["first"]:m["first"] + m["count"]]
        if m["kind"] in models.SIZES and abs(float(v[:, 0].max() - v[:, 0].min()) - models.SIZES[m["kind"]][0]) > 1e-3:
            off.append(m["kind"])
        if float(v[:, 2].min()) < -1e-6:
            off.append(m["kind"] + " (under the ground)")
    rep.at_most("M3", "vehicle models not as long as the simulation moves them, models reaching under the ground", len(off), 0, off)
    rep.info("M4", "models, vertices", [len(info), int(len(M))])
    # the events
    spec = json.loads(events.SOURCE.read_text())
    have = {e["id"]: e for e in J["events"]}
    lights = ("sparks", "torches", "fireworks")
    missing = [e["id"] for e in spec["events"] if not have.get(e["id"], {}).get("objects") and not any(k in have.get(e["id"], {}) for k in lights)]
    rep.at_most("L13.2a", "events of the list with no object standing and nothing that flares or moves", len(missing), 0, missing)
    # what flares and moves: lights in trees hang in the area and over the ground; a procession has a way to go
    area0 = area_polygon(ctx.area)
    off = []
    for e in J["events"]:
        if "sparks" in e:
            P = np.array(e["sparks"]["at"], float)
            if not len(P) or not shapely.contains_xy(area0, P[:, 0], P[:, 1]).all():
                off.append([e["id"], "lights in trees outside the area, or none"])
        if "torches" in e and len(e["torches"]["route"]) * 2.0 < 100.0:
            off.append([e["id"], "the procession's way is under 100 m"])
    rep.at_most("L13.4", "events whose lights in trees are not in the area, or whose procession has no way to go", len(off), 0, off)
    rep.info("L13.4b", "lights in trees, the procession's way (m), fireworks, by event",
             {e["id"]: {"tree lights": len(e.get("sparks", {}).get("at", [])), "way_m": len(e.get("torches", {}).get("route", [])) * 2,
                        "fireworks": "fireworks" in e} for e in J["events"] if any(k in e for k in lights)})
    area = area_polygon(ctx.area)
    fps = list(footprints(load(ctx.dep("scene_buildings"))))
    T = np.load(ctx.dep("scene_trees") / "trees.npz")
    trunks = np.column_stack([T["e"], T["n"]])
    water = load_polygons(ctx.dep("scene_water") / "water.json")
    water = unary_union(water) if water else None
    terrain = Grid.load(ctx.dep("scene_terrain") / "terrain.npz", "mnt")
    boxes = {m["kind"]: m["box"] for m in info}
    stands = events.standing(events.height_map(ctx.dep("layer_light")))
    bad, floating = [], []
    for e in J["events"]:
        objs = [(info[int(o[0])]["kind"], o[1], o[2], math.degrees(o[4]), o[6]) for o in e["objects"]]
        kept, why = events.place(objs, boxes, fps, trunks, water, area, [], terrain.sample, stands)
        if why:
            bad.append({e["id"]: why})
        for o in e["objects"]:
            g = float(terrain.sample(np.array([o[1]]), np.array([o[2]]))[0])
            if not abs(o[3] - g) <= events.RULES["level_m"]:
                floating.append([e["id"], o[1], o[2]])
    rep.at_most("L13.2", "events with an object in a building, on something that stands, on a trunk, in water, on a slope, outside the area or in another object",
                len(bad), 0, bad)
    rep.at_most("L13.2b", "objects standing over or under the ground by more than the ground under one may differ", len(floating), 0, floating[:5])
    rep.info("L13.2c", "objects standing, by event", {e["id"]: len(e["objects"]) for e in J["events"]})
    # the construction sites: every object stands (the same test, the fence's panels each on their own), on or in
    # its site; a site of the area has its fence
    W = J.get("works", {"sites": [], "objects": []})
    R = ctx.params["works"]["road"]
    tree = shapely.STRtree(fps) if fps else None
    sites_ = [shapely.Polygon(s["outline"]) for s in W["sites"]]
    # a road work's objects stand on its closed stretches (a barrier across one, a machine along it), a dig's pen
    # within its reach of its address
    edges = json.loads((ctx.dep("scene_transport") / "graph.json").read_text())["edges"]
    by_id = {e["id"]: e for e in edges}
    shut = set(W.get("closed", []))
    streets = [shapely.LineString(by_id[i]["en"]).buffer(float(by_id[i]["width"]) / 2 + R["verge_m"]) for i in sorted(shut)]
    digs = [shapely.Point(d["at"]).buffer(0.01) for d in W.get("digs", []) if d["at"]]
    reach = shapely.union_all([g.buffer(1.5) for g in sites_] + streets + digs) if sites_ or streets or digs else None
    open_ = [(shapely.LineString(e["en"]), float(e["width"]) / 2) for e in edges if (e["mode"] == "road" and e["id"] not in shut) or e["mode"] in works.RAIL]
    off_site, taken, on_open = [], [], []
    for o in W["objects"]:
        kind = info[int(o[0])]["kind"]
        g = events.outline(works.foot(kind, boxes), o[1], o[2], math.degrees(o[4]), o[6])
        row = kind in ("site_fence", "road_barrier")                    # each on its own: a row's pieces touch
        r, _ = events.refusal(g, tree, trunks, water, area, [], [] if row else taken, terrain.sample, stands)
        if not row:
            taken.append(g)
        if r is not None or reach is None or not reach.contains(g.centroid):
            off_site.append([kind, o[1], o[2], r or "off its site"])
        if kind in ("road_barrier", "dig_pen") or (kind in R["set"] and any(st.contains(g.centroid) for st in streets) and not any(q.contains(g.centroid) for q in sites_)):
            if any(g.distance(ln) < half + R["clear_m"] - 0.02 for ln, half in open_):
                on_open.append([kind, o[1], o[2]])
    rep.at_most("L13.5", "objects of a construction site, a road work or a dig that cannot stand where they are, or stand off their site", len(off_site), 0, off_site[:5])
    rep.at_most("L13.6", "objects of a road work or a dig on a way that stays open, or nearer one than they may stand", len(on_open), 0, on_open[:5])
    # a closed stretch is one no vehicle may drive, and is seen to be closed: a barrier stands near each of its ends
    # that meets a street still open (one at the area's edge is let off: nothing stands outside the area)
    V = json.loads((ctx.dep("layer_vehicles") / "vehicles.json").read_text())
    driven = [by_id[edges[r["id"]]["id"]]["name"] or edges[r["id"]]["id"] for r in V["roads"] if edges[r["id"]]["id"] in shut and r.get("a", 1) != 0]
    rep.at_most("L13.6a", "stretches closed for road works that a vehicle may drive", len(driven) + (sorted(V.get("closed", [])) != sorted(shut)), 0, driven[:5])
    at_node = {}
    for e in edges:
        if e["mode"] == "road":
            for nd, end in ((e["a"], e["en"][0]), (e["b"], e["en"][-1])):
                at_node.setdefault(nd, []).append((e["id"], end))
    bars = np.array([[o[1], o[2]] for o in W["objects"] if info[int(o[0])]["kind"] == "road_barrier"]).reshape(-1, 2)
    bare = []
    for i in sorted(shut):
        e = by_id[i]
        for nd, end in ((e["a"], e["en"][0]), (e["b"], e["en"][-1])):
            others = [j for j, _ in at_node[nd] if j != i and j not in shut]
            if not others or not area.buffer(-2.0).contains(shapely.Point(end)):
                continue
            far = max(float(by_id[j]["width"]) / 2 for j in others) + R["clear_m"] + R["barrier_in_m"] + R["barrier_try_m"] + float(e["width"])
            if not len(bars) or float(np.hypot(*(bars - np.array(end)).T).min()) > far:
                bare.append([e["name"] or i, [round(v, 1) for v in end]])
    listed = {i for w in W.get("roads", []) for i in w["closed"]}
    rep.at_most("L13.6b", "ends of a closed stretch that meet a street still open and have no barrier near them; closed stretches no work lists",
                len(bare) + len(shut ^ listed), 0, bare[:5])
    rep.info("L13.6c", "the city's list of its day: works touching the area, of them drawn (a street closed), metres of street closed; digs in the area, of them drawn; objects by kind",
             [W.get("snapshot"), len(W.get("roads", [])), sum(1 for w in W.get("roads", []) if w["closed"]), sum(w["closed_m"] for w in W.get("roads", [])),
              len(W.get("digs", [])), sum(1 for d in W.get("digs", []) if d["at"]),
              {k: sum(w["objects"].get(k, 0) for w in W.get("roads", [])) for k in sorted({k for w in W.get("roads", []) for k in w["objects"]})}])
    bare = [s["id"] for s in W["sites"] if not s["objects"].get("site_fence")]
    rep.at_most("L13.5a", "construction sites of the area with no fence", len(bare), 0, bare)
    rep.info("L13.5b", "construction sites: their number, their objects by kind, the pieces left out by reason",
             [len(W["sites"]), {k: sum(s["objects"].get(k, 0) for s in W["sites"]) for k in sorted({k for s in W["sites"] for k in s["objects"]})}])
    # the terraces: every table stands where one may, in the area and off what is there (streetlife.build)
    bad_t = []
    for o in J.get("street", {}).get("terraces", []):
        r, _ = events.refusal(events.outline(boxes[info[int(o[0])]["kind"]], o[1], o[2], math.degrees(o[4]), o[6]), tree, trunks, water, area, [], [], terrain.sample, stands)
        if r is not None:
            bad_t.append([o[1], o[2], r])
    rep.at_most("L13.8", "tables of a terrace that cannot stand where they are", len(bad_t), 0, bad_t[:5])
    rep.info("L13.8a", "terraces OSM knows, with their tables", {p["name"] or p["id"]: p["tables"] for p in J.get("street", {}).get("places", [])})
    # the monuments: every one drawn stands in the area, off the buildings and the water, on its ground; the two that
    # have a model of their own are there; nothing of an event stands on one
    from v2.layers import monuments
    Mn = J.get("monuments", {"list": [], "objects": []})
    own = json.loads(monuments.OWN.read_text())
    bad_m, shapes = [], []
    for o in Mn["objects"]:
        kind = info[int(o[0])]["kind"]
        g = events.outline(boxes[kind], o[1], o[2], math.degrees(o[4]), o[6])
        shapes.append(g)
        z0 = float(terrain.sample(np.array([o[1]]), np.array([o[2]]))[0])
        why = ("outside the area" if not area.contains(g) else "in a building" if tree is not None and len(tree.query(g, predicate="intersects"))
               else "in water" if water is not None and water.contains(g.centroid) else "off its ground" if not abs(o[3] - z0) <= 1.5 else None)
        if why:
            bad_m.append([kind, o[1], o[2], why])
    rep.at_most("L13.7", "monuments that stand outside the area, in a building, in water or off their ground", len(bad_m), 0, bad_m[:5])
    drawn = [m for m in Mn["list"] if m.get("stands")]
    named = {m["model"] for m in drawn}
    special = {v["model"] for v in list(own["by_wikidata"].values()) + list(own["by_name"].values())} - {"statue", "obelisk", "sculpture", "stele"}
    missing = [m["name"] or m["id"] for m in Mn["list"] if m["model"] in special and not m.get("stands")]
    rep.at_most("L13.7a", "monuments with a model of their own (the Gëlle Fra, the horseman) that the area holds and the map does not", len(missing), 0, missing)
    # which way each faces: as the list says for a named one, else its back to the nearest wall (monuments.facing)
    turned = []
    for m in drawn:
        want = (own["by_wikidata"].get(m.get("wikidata", "")) or own["by_name"].get(m["name"]) or {}).get("face")
        want = monuments.facing(m["e"], m["n"], tree) if want is None else float(want)
        if abs((m["face"] - want + 180.0) % 360.0 - 180.0) > 0.5:
            turned.append([m["name"] or m["id"], m["face"], want])
    rep.at_most("L13.7d", "monuments that do not face as the list says, or (the others) with their back not to the nearest wall", len(turned), 0, turned[:5])
    on_m = []
    for e in J["events"]:
        for o in e["objects"]:
            g = events.outline(boxes[info[int(o[0])]["kind"]], o[1], o[2], math.degrees(o[4]), o[6])
            if any(g.intersects(m) for m in shapes):
                on_m.append([e["id"], info[int(o[0])]["kind"], o[1], o[2]])
    rep.at_most("L13.7b", "objects of an event that stand on a monument", len(on_m), 0, on_m[:5])
    rep.info("L13.7c", "monuments: listed for drawing in the area, drawn, by model",
             [len(Mn["list"]), len(drawn), {k: sum(1 for m in drawn if m["model"] == k) for k in sorted(named)}])
    man = ctx.dep("layer_events") / "manifest.json"
    if man.exists():
        left = json.loads(man.read_text()).get("summary", {}).get("left_out")
        rep.info("L13.2d", "objects of the layouts left out because they could not stand, by reason", left)
    return rep.result()
