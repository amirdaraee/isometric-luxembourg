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
from v2.layers import events, models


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
    rep.at_most("L13.3", "events whose lights in trees are not in the area, or whose procession has no way to go", len(off), 0, off)
    rep.info("L13.3b", "lights in trees, the procession's way (m), fireworks, by event",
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
    man = ctx.dep("layer_events") / "manifest.json"
    if man.exists():
        left = json.loads(man.read_text()).get("summary", {}).get("left_out")
        rep.info("L13.2d", "objects of the layouts left out because they could not stand, by reason", left)
    return rep.result()
