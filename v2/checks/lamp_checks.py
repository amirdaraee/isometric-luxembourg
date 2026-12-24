"""Checks of the street lamps (layer 10, v2/layers/lamps.py): each stands where a lamp can, and the lit streets
have them. Spec: v2/docs/specs/layer-10-night.md."""
from __future__ import annotations

import json

import numpy as np
import shapely
from shapely import STRtree
from shapely.geometry import LineString, Point

from v2.checks.framework import Report
from v2.config.camera import camera
from v2.data.scene.access import way_tags
from v2.data.scene.buildings import footprints
from v2.layers.common import Scene
from v2.layers.lamps import WALL, is_lit


def check_lamps(ctx):
    rep = Report("lamps")
    P = ctx.params["lamps"]
    sc = Scene(ctx.dep("scene"))
    J = json.loads((ctx.dep("layer_night") / "night.json").read_text())
    L = np.fromfile(ctx.dep("layer_night") / "lamps.bin", "<f4").reshape(-1, J["lamp_floats"]).astype(float)
    oe, on = camera()["origin_en"]
    E, N, kind = L[:, 0] + oe, L[:, 1] + on, L[:, 4].astype(int)
    rep.info("LP0", "lamps: of the map, placed by rule (of them on walls); posts, masts, wall lanterns",
             [J["lamps_by"]["mapped"], J["lamps_by"]["by_rule"], J["lamps_by"]["on_walls"]] + np.bincount(kind, minlength=3).tolist())
    out = int((~shapely.contains_xy(sc.polygon, E, N)).sum())
    rep.at_most("LP1", "lamps outside the area", out, 0)
    # a post or a mast does not stand in a house (a lantern on a wall is at one), in water or on a carriageway
    fps = footprints(sc.buildings)
    bt = STRtree(fps)
    water = []
    for a in sc.water["areas"]:
        for rings in a["rings"]:
            p = shapely.Polygon(rings[0], rings[1:])
            water.append(p if p.is_valid else p.buffer(0))
    wt = STRtree(water) if water else None
    roads = [e for e in sc.graph["edges"] if e["mode"] == "road" and e["structure"] in ("ground", "bridge")]
    rl = [LineString(e["en"]) for e in roads]
    rt = STRtree(rl)
    decks = [e for e in sc.graph["edges"] if e["structure"] == "bridge" and e["mode"] in ("road", "path", "steps")]
    dl = [LineString(e["en"]) for e in decks]
    dt = STRtree(dl) if dl else None

    def on_deck(pt):
        return dt is not None and any(dl[int(j)].distance(pt) < decks[int(j)]["width"] / 2 + 1.5 for j in dt.query(pt.buffer(12)))
    in_house, in_water, on_road = [], [], []
    by_rule = J["lamps_by"]["by_rule"] > 0
    for i, (e, n, k) in enumerate(zip(E, N, kind)):
        pt = Point(e, n)
        if k != WALL and any(fps[j].contains(pt) for j in bt.query(pt)) and not on_deck(pt):
            in_house.append([round(e, 1), round(n, 1)])
        # (a lamp on a bridge stands on its deck, over the water)
        if wt is not None and any(water[j].contains(pt) for j in wt.query(pt)) and not on_deck(pt):
            in_water.append([round(e, 1), round(n, 1)])
        # (a lamp of the map stands where the map has it; a carriageway's width is the graph's own estimate)
        for j in rt.query(pt.buffer(15)):
            ed = roads[int(j)]
            if ed["structure"] == "bridge":
                continue
            if rl[int(j)].distance(pt) < ed["width"] / 2 - 0.5:
                on_road.append([round(e, 1), round(n, 1), ed["id"]])
                break
    rep.at_most("LP2", "posts and masts standing in a building", len(in_house), 0, in_house[:10])
    rep.at_most("LP3", "lamps standing in water", len(in_water), 0, in_water[:10])
    # no lamp's top reaches the deck of a viaduct it stands under (measured on the structures, not on what placed it)
    S = json.loads((ctx.dep("scene_structures") / "structures.json").read_text())
    through = []
    for v in S["viaducts"] + S["joins"]:
        D = np.array(v["deck"], float)
        ln, cum = LineString(D[:, :2]), np.r_[0.0, np.cumsum(np.hypot(*np.diff(D[:, :2], axis=0).T))]
        for i in np.flatnonzero(shapely.distance(shapely.points(E, N), ln) < v["width_m"] / 2):
            top = float(np.interp(ln.project(Point(E[i], N[i])), cum, D[:, 2]))
            if L[i, 2] < top - 1.0 and L[i, 2] + P["height_m"][kind[i]] > top - v["deck_thickness_m"]:
                through.append([round(E[i], 1), round(N[i], 1), v["id"]])
    rep.at_most("LP6", "lamps that stand through a viaduct's deck", len(through), 0, through[:10])
    rep.info("LP4", "lamps more than half a metre inside a carriageway (the map's own lamps among them)", [len(on_road), on_road[:6]])
    # the lit streets have lamps: of their length in the area, the share with a lamp within 1.5 spacings
    tags = way_tags(json.loads((ctx.dep("fetch_osm_transport") / "transport.json").read_text())["elements"])
    pts = np.column_stack([E, N])
    tree = STRtree([Point(p) for p in pts]) if len(pts) else None
    tot = cov = 0.0
    bare = []
    for ed in sc.graph["edges"]:
        if ed["mode"] != "road" or ed["structure"] != "ground" or not is_lit(ed["mode"], ed["cls"], tags.get(ed["way"], {}).get("lit"), P):
            continue
        ln = LineString(ed["en"])
        sp = float(P["spacing_m"].get(ed["cls"], P["spacing_m"]["default"]))
        for d in np.arange(0.0, ln.length, 5.0):
            q = ln.interpolate(d)
            if not sc.polygon.contains(q):
                continue
            tot += 5.0
            if tree is not None and len(tree.query(q.buffer(1.5 * sp), predicate="intersects")):
                cov += 5.0
            elif len(bare) < 8:
                bare.append([ed["id"], round(q.x), round(q.y)])
    if by_rule:
        rep.at_least("LP5", f"share of the lit streets' length in the area with a lamp within 1.5 spacings ({round(tot)} m)",
                     round(cov / tot, 4) if tot else 1.0, 0.9, bare)
    return rep.result()
