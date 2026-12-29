"""G0 data checks on the scene and the transport graph (spec: v2/docs/specs/checks.md).

Each function is a check stage: it measures, adds numbered entries to a Report and returns the result; a failing
"gate" entry fails the build. Thresholds come from params.json "checks" (and the section of the part checked).
"""
from __future__ import annotations

import json
import math
from collections import defaultdict

import numpy as np
import shapely
from shapely import STRtree
from shapely.geometry import Point, Polygon, box

from v2.checks.framework import Report
from v2.config import REPO, params
from v2.config.camera import camera
from v2.data.geo import area_polygon
from v2.data.scene.buildings import footprints, load as load_buildings
from v2.data.scene.grid import Grid
from v2.data.scene.scene import part
from v2.data.scene.transport import clearance, deck_key, grade_key, load as load_graph
from v2.data.scene.water import load_polygons

VEHICLE = {"road", "rail", "tram", "funicular"}
EXCEPTIONS = __import__("v2.config", fromlist=["V2"]).V2 / "data" / "exceptions.json"


def excepted(check):
    """The OSM ways listed in v2/data/exceptions.json for a check, with their reason."""
    out = {}
    for x in json.loads(EXCEPTIONS.read_text())["exceptions"]:
        if check in x["checks"]:
            for f in x["features"]:
                out[int(f.split("/")[1])] = x["reason"]
    return out


def _arr(a):
    return np.array([np.nan if v is None else v for v in a], float)


# ------------------------------------------------------------------------------------------------ scope
def check_scope(ctx):
    r = Report("scope")
    c = ctx.params["checks"]
    poly = area_polygon(ctx.area)
    margin = params()["areas"][ctx.area]["margin_m"]
    sc = ctx.dep("scene")
    blds = load_buildings(part(sc, "buildings"))
    pts = [Polygon(b["footprint"][0][0]).representative_point() for b in blds]
    out = [b["id"] for b, p in zip(blds, pts) if not poly.buffer(c["scene_outside_tol_m"]).contains(p)]
    r.at_most("S1", "buildings whose footprint lies outside the area", len(out), 0, out)
    t = np.load(part(sc, "trees") / "trees.npz")
    ins = shapely.contains_xy(poly.buffer(c["scene_outside_tol_m"]), t["e"], t["n"])
    # a tree of the area moved off a road, a wall or a rock face at the border may end up beyond it, as far as one is moved
    moved = t["moved_off_a_face"] | t["moved_off_a_way"]
    ins |= moved & shapely.contains_xy(poly.buffer(params()["trees"]["off_faces"]["max_reach_m"]), t["e"], t["n"])
    r.at_most("S2", "trees outside the area", int((~ins).sum()), 0)
    pl = json.loads((part(sc, "places") / "places.json").read_text())["places"]
    bad = [p["name"] for p in pl if not poly.buffer(c["scene_outside_tol_m"]).contains(Point(p["e"], p["n"]))]
    r.at_most("S3", "places outside the area", len(bad), 0, bad)
    g = load_graph(part(sc, "transport"))
    reach = poly.buffer(margin)
    far = [e["id"] for e in g["edges"] if not shapely.intersects(reach, shapely.linestrings(e["en"]))]
    r.at_most("S4", f"transport edges not touching the area + {margin} m", len(far), 0, far)
    T = np.load(part(sc, "terrain") / "terrain.npz")
    gb = Grid(T["mnt"], T["e0"], T["n0"], T["step"]).bounds()
    covered = box(*gb).contains(poly.buffer(margin * 0.9))
    r.add("S5", "terrain grid covers the area and its margin", covered, gb)
    fr = camera()["frame"]
    from v2.config.camera import en_to_px
    ring = np.array(poly.buffer(margin).exterior.coords)
    px, py = en_to_px(ring[:, 0], ring[:, 1], np.full(len(ring), 450.0))
    px2, py2 = en_to_px(ring[:, 0], ring[:, 1], np.full(len(ring), 180.0))
    ok = min(px.min(), px2.min()) >= 0 and min(py.min(), py2.min()) >= 0 and max(px.max(), px2.max()) < fr["width_px"] \
        and max(py.max(), py2.max()) < fr["height_px"]
    r.add("S6", "the area (z 180-450 m) lies inside the v2 pixel frame", ok, [round(float(px.min())), round(float(py.min()))])
    r.info("S7", "area km2", round(poly.area / 1e6, 3))
    return r.result()


# ------------------------------------------------------------------------------------------------ terrain
def check_terrain(ctx):
    r = Report("terrain")
    T = np.load(ctx.dep("scene_terrain") / "terrain.npz")
    m = json.loads((ctx.dep("scene_terrain") / "manifest.json").read_text())["summary"]
    cells = T["mnt"].size
    r.at_most("TR1", "share of terrain cells that had no data (filled)", m["holes_filled"]["mnt"] / cells, 0.001)
    r.at_most("TR2", "non-finite terrain cells after filling", int((~np.isfinite(T["mnt"])).sum()), 0)
    below = float(np.mean(T["mns"] < T["mnt"] - 0.5))
    r.at_most("TR3", "share of cells where the surface is > 0.5 m below the ground", below, 0.001)
    blds = load_buildings(ctx.dep("scene_buildings"))
    d = np.array([b["ground_z"] - b["terrain_z"] for b in blds if b["terrain_z"] is not None])
    tol = params()["buildings"]["terrain_tolerance_m"]
    med = float(np.median(np.abs(d))) if len(d) else 0.0
    r.at_most("TR4", "median |building ground - LiDAR terrain| (m)", round(med, 3), tol)
    r.info("TR5", "90th percentile |building ground - terrain| (m)", round(float(np.percentile(np.abs(d), 90)), 2) if len(d) else 0)
    r.info("TR6", "steep / cliff area (m2)", [m["steep_m2"], m["cliff_m2"]])
    r.info("TR7", "OSM walls and cliffs measured", [m["walls"], m["walls_km"]])
    # TR8: no small deep pit is left in a paved square (terrain.square_pits): filling again fills nothing
    from v2.data.scene.terrain import fill_pits, squares
    sq = squares(json.loads((ctx.dep("fetch_osm_transport") / "transport.json").read_text()))
    _, left, _ = fill_pits(T["mnt"], float(T["e0"]), float(T["n0"]), float(T["step"]), sq, params()["terrain"]["square_pits"])
    r.at_most("TR8", "small deep pits left in paved squares", left, 0)
    r.info("TR8b", "paved squares; pits filled in them; cells filled", [m.get("squares"), m.get("square_pits_filled"), m.get("square_pit_cells")])
    # TR9: the ground gives way to the buildings (terrain.free_buildings): no ground stands through a roof (over the
    # lowest point of the roof surface over it less roof_gap_m; the roofs read again from the ACT file), but for what
    # keeps its ground by the rule; TR10: no road's or rail's ground under the sky was lowered
    from scipy import ndimage
    from v2.data.scene.terrain import CASEMATES, cells_in, galleries, near_lines, roof_caps, way_lines
    from v2.data.scene.buildings import bases as _bases
    fp_ = params()["terrain"]["free_buildings"]
    e0, n0, step = float(T["e0"]), float(T["n0"]), float(T["step"])
    mnt, shape = T["mnt"], T["mnt"].shape
    tr_osm = json.loads((ctx.dep("fetch_osm_transport") / "transport.json").read_text())
    keep = np.zeros(shape, bool)
    for g in sq + galleries(json.loads(CASEMATES.read_text())):
        ii, jj = cells_in(g, e0, n0, step, shape)
        keep[ii, jj] = True
    inside, base, cap = roof_caps(_bases(ctx.area, params()["buildings"], lambda *a, **k: None), e0, n0, step, shape,
                                  fp_["roof_gap_m"])
    over = inside & ~keep & (mnt > cap + 0.02)          # heights are stored at 1 cm
    ii, jj = np.nonzero(over)
    on_way = near_lines(way_lines(tr_osm, "carriageway") + way_lines(tr_osm, "through"), e0, n0, step, shape, ii, jj,
                        fp_["way_half_m"])
    on_path = near_lines(way_lines(tr_osm), e0, n0, step, shape, ii, jj, fp_["way_half_m"]) \
        & (mnt[ii, jj] <= T["mns"][ii, jj] - fp_["covered_m"])
    lab, k_ = ndimage.label(inside & (mnt > T["mns"] - fp_["covered_m"]) & (mnt - base > fp_["min_m"]))
    big = np.r_[False, ndimage.sum(lab > 0, lab, np.arange(1, k_ + 1)) * step * step >= fp_["open_top_m2"]] if k_ else np.zeros(1, bool)
    open_top = big[lab[ii, jj]]
    left = ~(on_way | on_path | open_top)
    r.at_most("TR9", "terrain cells inside a building's outline that stand through its roof (over the lowest point of the roof surface over them less "
              f"{fp_['roof_gap_m']} m), not counting paved squares, the casemates' galleries, the ground of roads, rails, tunnels "
              f"and passages, a path's ground under cover, and ground that is itself the top over {fp_['open_top_m2']:.0f} m2 or more",
              int(left.sum()), 0)
    fb = m.get("free_buildings", {})
    r.info("TR9b", "buildings with ground lowered in them by more than 0.5 m; such cells; the most (m); crust cells taken down "
           "beside buildings; the tallest crust (m); cells beside a wall taken down to the roof's lowest point; the most (m)",
           [fb.get("buildings"), fb.get("cells"), fb.get("largest_m"), fb.get("crust_cells"), fb.get("crust_largest_m"),
            fb.get("margin_cells"), fb.get("margin_largest_m")])
    r.info("TR9c", "ground kept inside outlines: cells of ways' ground; wide open tops (earthworks, decks) and their area (m2); "
           "cells standing through a roof for a way, a path under cover, an open top",
           [fb.get("way_cells_kept"), fb.get("open_top_kept"), fb.get("open_top_kept_m2"),
            int(on_way.sum()), int((on_path & ~on_way).sum()), int((open_top & ~on_way & ~on_path).sum())])
    r.at_most("TR10", "cells under the lines of roads and rails under the sky that the buildings' rule lowered by more than 0.1 m",
              fb.get("carriageway_cells_lowered", -1) if fb.get("carriageway_cells_lowered") is not None else -1, 0)
    return r.result()


# ------------------------------------------------------------------------------------------------ buildings
def check_buildings(ctx):
    r = Report("buildings")
    c = ctx.params["checks"]
    blds = load_buildings(ctx.dep("scene_buildings"))
    fps = footprints(blds)
    closed = all(r_[0] == r_[-1] for b in blds for g in b["footprint"] for r_ in g)
    r.add("B1", "every footprint ring is closed", closed)
    invalid = [b["id"] for b, f in zip(blds, fps) if not f.is_valid or f.is_empty]
    r.at_most("B2", "invalid or empty footprints", len(invalid), 0, invalid)
    shell = [b["id"] for b in blds if not b["roofs"] or len(b["walls"]) < 3]
    r.at_most("B3", "share of buildings without a roof or with fewer than 3 walls", len(shell) / max(len(blds), 1), 0.01, shell)
    tree = STRtree(fps)
    over = []
    for i, f in enumerate(fps):
        for j in tree.query(f):
            if j <= i:
                continue
            a = f.intersection(fps[j]).area
            if a > c["building_max_overlap_m2"] and a > c["building_max_overlap_share"] * min(f.area, fps[j].area):
                over.append([blds[i]["id"], blds[j]["id"], round(a, 1)])
    r.at_most("B4", "pairs of buildings overlapping (> 1 m2 and > 2% of the smaller)", len(over), 0, over)
    bad_h = [b["id"] for b in blds if not (0 < b["height"] <= 150) or b["ridge_z"] < b["eave_z"] - 0.01
             or b["eave_z"] < b["ground_z"] - 0.5]
    r.at_most("B5", "buildings with impossible heights (0 < h <= 150, ground <= eave <= ridge)", len(bad_h), 0, bad_h)
    ids = [b["id"] for b in blds]
    r.add("B6", "building ids unique", len(ids) == len(set(ids)), len(ids))
    shapes = defaultdict(int)
    for b in blds:
        shapes[b["roof_shape"]] += 1
    r.info("B7", "roof shapes", dict(shapes))
    rep = json.loads((ctx.dep("scene_buildings") / "buildings.json").read_text()).get("repairs", [])
    r.info("B8", "ACT footprints repaired (recorded with their reason in buildings.json)", [[x["id"], x["reason"]] for x in rep])
    return r.result()


# ------------------------------------------------------------------------------------------------ facades
def windows_across_mouths(walls, edges, near_m=2.0):
    """F37c: the walls with a window or a shop front across the arch of a tunnel's mouth that stands within near_m of
    them. The mouths are worked out here from the ways, of whatever kind, not taken from the facade rule's marks: a
    kind of way the rule left out (the funicular, 24 Dec 2026) would pass by its own marks."""
    open_ends = {n for e in edges if e["structure"] != "tunnel" for n in (e["a"], e["b"])}
    ends = []
    for e in edges:
        if e["structure"] != "tunnel" or (e["mode"] in ("path", "steps") and e["width"] < 1.5) or len(e["en"]) < 2:
            continue
        for node, i, j in ((e["a"], 0, 1), (e["b"], -1, -2)):
            if node in open_ends:
                p, q = np.array(e["en"][i], float), np.array(e["en"][j], float)
                ends.append((p, (p - q) / (np.hypot(*(p - q)) or 1.0), e["z"][i], e["width"] / 2, e.get("clearance_m", 4.5)))
    bad = []
    for w in walls:
        if "base" not in w or any(w.get(k) for k in ("dormer", "party", "worship", "landmark")) or not (w.get("windows") or w.get("shopfronts")):
            continue
        a, b = np.array(w["base"][0], float), np.array(w["base"][1], float)
        t = (b - a)[:2] / (np.hypot(*(b - a)[:2]) or 1.0)
        for p, out, z, half, high in ends:
            d = p - a[:2]
            u = float(d @ t)
            if not 0 < u < w["length"] or abs(d[0] * t[1] - d[1] * t[0]) > near_m or out @ np.array(w["normal"][:2]) <= 0.5:
                continue
            v = z - a[2]
            if any(q[2] > u - half and q[0] < u + half and q[3] > v and q[1] < v + high for k in ("windows", "shopfronts") for q in w.get(k, [])):
                bad.append(w["wall"])
                break
    return bad


def check_facades(ctx):
    r = Report("facades")
    f = json.loads((ctx.dep("scene_facades") / "facades.json").read_text())
    p, walls = f["rule"], f["walls"]
    # F30: openings stand on ground (facades.on_ground): the rule, run again on the built walls, leaves none out
    import copy
    from v2.data.scene.facades import on_ground
    from v2.data.scene.grid import Grid
    ground = (Grid.load(ctx.dep("scene_terrain") / "terrain.npz", "mnt"), p["on_ground"])
    left = on_ground(copy.deepcopy([w for w in walls if not w.get("dormer") and not w.get("surveyed")]), *ground)
    # a front read by eye has its doors where they are seen: over steps, which the ground model does not have
    r.info("F30c", "openings of surveyed fronts over ground that lies lower (a dip in the ground model), but for those at the head of steps",
           on_ground([dict(w, doors=[d for d in w["doors"] if not any(
               abs(d[1] - s["top"]) < 0.1 and s["u"] - s["w"] / 2 <= d[0] and d[2] <= s["u"] + s["w"] / 2 for s in w.get("steps", []))])
               for w in copy.deepcopy([w for w in walls if w.get("surveyed")])], *ground))
    r.at_most("F30", "windows the ground mostly covers, doors and shop fronts hanging or opening onto a drop", sum(left.values()), 0, [left])
    fm = json.loads((ctx.dep("scene_facades") / "manifest.json").read_text())["summary"]
    r.info("F30b", "openings left out for the ground (windows, doors, shop fronts)", fm.get("left_out_for_the_ground"))
    outside, overlap, misrow, party_win, bad_floors = [], [], [], [], []
    lines = lambda n: [0.0] + [p["ground_floor_m"] + (k - 1) * p["floor_m"] for k in range(1, n)]  # noqa: E731
    ruled = [w for w in walls if "drawn" not in w]              # openings read off the photos: check_openings is theirs
    for w in ruled:
        if not w["windows"]:
            continue
        if w["party"]:
            party_win.append(w["wall"])
        poly = Polygon(w["outline"]) if len(w["outline"]) >= 4 else None
        if poly is not None and not poly.is_valid:
            poly = poly.buffer(0)
        rects = [box(*x[:4]) for x in w["windows"]]
        if poly is None or any(not poly.contains(b) for b in rects):
            outside.append(w["wall"])
        # a described landmark wall (rule 31) has the openings its sources show: paired lights stand closer than
        # the rule's gap and its rows are its own; F28 checks them
        ws = [] if w.get("landmark") else sorted(w["windows"], key=lambda x: (x[1], x[0]))
        for a, b in zip(ws, ws[1:]):
            if abs(a[1] - b[1]) < 1e-6 and b[0] - a[2] < ctx.params["checks"]["facade_window_min_gap_m"] - 1e-6:
                overlap.append(w["wall"]); break
        rows = {round(x[1] - p["sill_m"], 3) for x in w["windows"]}
        allowed = {round(v, 3) for v in lines(w["floors"])}
        if w.get("worship"):
            # a place of worship: its windows of one kind (the row, the belfry openings, the rose) have their
            # sills on one line and their tops on one
            kinds = {x[4] for x in w["windows"]}
            rows = {(x[4], round(x[1], 3), round(x[3], 3)) for x in w["windows"]}
            allowed = rows if len(rows) == len(kinds) or w.get("landmark") else set()
        if w.get("dormer"):                                    # a dormer: one window, its sill its own (rule 13)
            allowed = rows if len(w["windows"]) == 1 else set()
        if not rows <= allowed:
            misrow.append(w["wall"])
        # the floor count must fit the wall: the top floor's line is below the eave
        if w["floors"] < 1 or lines(w["floors"])[-1] > w["height"] + 1e-6:
            bad_floors.append(w["wall"])
    r.at_most("F1", "walls with a window outside the wall outline", len(outside), 0, outside)
    r.at_most("F2", "walls with windows closer than the minimum gap", len(overlap), 0, overlap)
    r.at_most("F3", "walls whose window rows are not on their floor lines (straight rows)", len(misrow), 0, misrow)
    r.at_most("F4", "party walls with windows", len(party_win), 0, party_win)
    r.at_most("F5", "walls with more floors than their eave height allows", len(bad_floors), 0, bad_floors)
    blds = load_buildings(ctx.dep("scene_buildings"))
    # dormers (rule 13): a front is on its building's roof, and as wide and as high as the rule asks
    eave = {b["id"]: b["eave_z"] for b in blds}
    dorm = [w for w in walls if w.get("dormer")]
    bad_d = [w["wall"] for w in dorm
             if w["building"] not in eave or w["base"][0][2] < eave[w["building"]] - p["dormer_under_eave_m"] - 1e-3
             or not (p["dormer_min_w_m"] - 1e-3 <= w["length"] <= p["dormer_max_w_m"] + 1e-3) or w["height"] < p["dormer_min_h_m"] - 1e-3
             or len(w["windows"]) != 1 or w["doors"] or w["shopfronts"]]
    r.at_most("F26", "dormer fronts that are not on their building's roof, are outside the rule's sizes, or do not "
              "have exactly one window and nothing else", len(bad_d), 0, bad_d)
    r.info("F27", "dormer windows, and the buildings that have them", [len(dorm), len({w["building"] for w in dorm})])
    with_win = {w["building"] for w in walls if w["windows"]}
    tall = [b for b in blds if b["height"] >= 5 and b["footprint_m2"] >= 40]
    share = sum(1 for b in tall if b["id"] in with_win) / max(len(tall), 1)
    r.at_least("F6", "share of buildings >= 5 m tall and >= 40 m2 with at least one window", round(share, 4), 0.9)
    # doors and shop fronts (G0 review, 9 Nov)
    from v2.data.scene.entrances import bottom_at
    f_all = json.loads((ctx.dep("scene_facades") / "facades.json").read_text())
    by_b = {}
    for w in walls:
        by_b.setdefault(w["building"], []).append(w)
    bmap = {b["id"]: b for b in blds}
    missing, forts, by_eye = [], [], []
    for bid, ws in by_b.items():
        b = bmap.get(bid)
        if b is None or b["height"] < p["min_wall_height_m"] or b["footprint_m2"] < p["door_min_footprint_m2"]:
            continue
        sw = [w for w in ws if w.get("street")]
        # a door left out because it had no ground before it (facades.on_ground) is not a missing door
        # nor is one in whose place a gateway stands (facades.gateway): the way in is the gate
        # nor has a fortification the house rule's door (facades.fortify, rule 36): a tower of a gate has none to the street
        if sw and all(w.get("no_windows") == "fortification" for w in sw):
            forts.append(bid)
        # nor a house whose street front was read by eye (drawn.py rule 1): it has what was seen, a shop's glass door or
        # a foot no photo shows; F8c lists them
        elif sw and not any(w["doors"] for w in sw) and any(w.get("surveyed") for w in sw):
            by_eye.append(bid)
        elif sw and not any(w["doors"] or w.get("gates") or w.get("left_out_for_the_ground", {}).get("doors") for w in sw):
            missing.append(bid)
    r.at_most("F8", "buildings with a street-facing wall but no door on one (a door left out for the ground counts: F30b; a gateway is a way in)", len(missing), 0, missing)
    r.info("F8b", "fortifications on a street, drawn without the house rule's door (rule 36)", forts)
    r.info("F8c", "houses whose street front was surveyed by eye and shows no door of its own", by_eye)
    # F37: a gateway (facades.gateway) lies within its wall, and no opening of the wall touches it
    gw = p["gateway"]
    bad_gate, n_gate = [], 0
    for w in walls:
        for g in w.get("gates", []):
            n_gate += 1
            lo, hi, top = g["u"] - g["width"] / 2, g["u"] + g["width"] / 2, g["foot"] + g["height"]
            inside = lo >= gw["margin_m"] - 1e-3 and hi <= w["length"] - gw["margin_m"] + 1e-3 and top <= w["height"] - gw["under_eave_m"] + 1e-3
            touch = any(float(o[2]) > lo and float(o[0]) < hi and float(o[1]) < top
                        for kind in ("windows", "doors", "shopfronts") for o in w.get(kind, []))
            if not inside or touch:
                bad_gate.append([w["building"], w["wall"], g["edge"]])
    r.at_most("F37", "gateways that reach out of their wall, or that an opening of the wall touches", len(bad_gate), 0, bad_gate[:5])
    over = windows_across_mouths(walls, json.loads((ctx.dep("scene_transport") / "graph.json").read_text())["edges"])
    r.at_most("F37c", "walls with a window or a shop front across a tunnel's mouth", len(over), 0, over[:5])
    r.info("F37b", "gateways; buildings with one", [n_gate, len({w["building"] for w in walls if w.get("gates")})])
    on_party = [w["wall"] for w in walls if w["party"] and (w.get("doors") or w.get("shopfronts"))]
    r.at_most("F9", "doors or shop fronts on a party (shared) wall", len(on_party), 0, on_party)
    high, outside, floating, clash = [], [], [], []
    for w in ruled:
        if not (w.get("doors") or w.get("shopfronts")):
            continue
        poly = Polygon(w["outline"]) if len(w["outline"]) >= 4 else None
        if poly is not None and not poly.is_valid:
            poly = poly.buffer(0)
        for kind, rects in (("door", w["doors"]), ("shopfront", w["shopfronts"])):
            for x in rects:
                u0, v0, u1, v1 = x[:4]
                bot = bottom_at(poly, u0, u1) if poly is not None else None
                if poly is None or not poly.buffer(0.03).contains(box(u0, v0, u1, v1)):
                    outside.append([w["wall"], kind])
                if bot is None or abs(v0 - bot) > 0.05:
                    floating.append([w["wall"], kind])
                if kind == "shopfront" and (v1 - v0 > p["ground_floor_m"] - 0.4 + 1e-6):
                    high.append(w["wall"])
                for win in w["windows"]:
                    if box(*win[:4]).intersects(box(u0 - p["door_window_gap_m"] + 1e-6, v0, u1 + p["door_window_gap_m"] - 1e-6, v1 + p["door_window_gap_m"] - 1e-6)):
                        clash.append(w["wall"])
    r.at_most("F10", "shop fronts reaching above the ground floor", len(high), 0, high)
    r.at_most("F11", "doors or shop fronts outside their wall outline", len(outside), 0, outside)
    r.at_most("F12", "doors or shop fronts not standing on the bottom of their wall (the ground)", len(floating), 0, floating)
    r.at_most("F13", "windows overlapping a door or a shop front", len(set(clash)), 0, sorted(set(clash)))
    un = f_all.get("unplaced_entrances", [])
    placed = sum(1 for w in walls for d in w.get("doors", []) if str(d[4]).startswith("osm:"))
    share = placed / max(placed + len(un), 1)
    r.at_least("F14", "share of OSM entrances at a building placed as doors", round(share, 4), 0.9,
               [[x["osm"], x["reason"]] for x in un])
    src = {}
    for w in walls:
        for d in w.get("doors", []):
            k = "door " + str(d[4]).split(":")[0] + (" garage" if d[5] == "garage" else "")
            src[k] = src.get(k, 0) + 1
        for sf in w.get("shopfronts", []):
            k = "shopfront " + str(sf[4]).split(":")[0]
            src[k] = src.get(k, 0) + 1
    r.info("F15", "doors and shop fronts by source", src)
    # places of worship (the owner's decision of 13 Nov 2026)
    wor = f_all.get("worship", {})
    cw = [w for w in walls if w.get("worship")]
    house_win, shop, low, strays = [], [], [], []
    from v2.data.scene import church
    for w in cw:
        for x in ([] if w.get("landmark") else w["windows"]):      # a described wall's are its sources', not the rule's
            wd, ht, kind = x[2] - x[0], x[3] - x[1], x[4]
            if kind in church.TALL:
                ok = abs(wd - church.window_width(ht, w["length"], p)) <= 1.1e-2         # the layout rounds a width to the centimetre
                fits = ht >= p["church_window_min_h_m"] - 1e-6 and x[3] <= w["height"] - p["church_top_m"] + 1e-3
            elif kind == "oculus":
                ok = abs(wd - p["church_oculus_d_m"]) <= 2e-3 and abs(ht - wd) <= 2e-3
                fits = x[3] <= w["height"] - 0.5 + 1e-3
            elif kind == "rose":
                ok = abs(ht - wd) <= 2e-3 and p["church_rose_min_d_m"] - 2e-3 <= wd <= min(p["church_rose_max_d_m"], p["church_rose_wall_share"] * w["length"]) + 2e-3
                fits = True                                                              # inside the outline: F1
            elif kind == "belfry":
                ok = abs(wd - float(np.clip(p["church_belfry_w_share"] * w["length"], p["church_belfry_min_w_m"], p["church_belfry_max_w_m"]))) <= 1.1e-2
                fits = ht >= p["church_belfry_min_h_m"] - 1e-6 and x[3] <= w["height"] - p["church_belfry_top_m"] + 1e-3
            else:
                ok = fits = False
            if not ok:
                house_win.append(w["wall"])
            if not fits:
                low.append(w["wall"])
        if w["shopfronts"]:
            shop.append(w["wall"])
        if w["building"] not in wor:
            strays.append(w["wall"])
    r.at_most("F16", "church walls with a window that is not the church rule's (its kind's width for its height and wall)",
              len(set(house_win)), 0, sorted(set(house_win)))
    r.at_most("F17", "church walls with a window lower than its kind's least height, or reaching into the eave",
              len(set(low)), 0, sorted(set(low)))
    r.at_most("F18", "church walls with a shop front", len(shop), 0, shop)
    r.at_most("F19", "church walls of a building that is not a listed place of worship; listed places of worship "
              "without a church wall", len(strays) + sum(1 for v in wor.values() if not v["walls"]), 0,
              strays + [b for b, v in wor.items() if not v["walls"]])
    r.info("F20", "places of worship: by source; church walls; church windows; house windows they replaced",
           [{b: [v["source"], v["name"], v["walls"]] for b, v in wor.items()}, len(cw), sum(len(w["windows"]) for w in cw),
            sum(len(w["house_rule"]["windows"]) for w in cw)])
    # the church as a whole (the owner's decision of 13 Nov 2026, "One more round")
    by_church = {}
    for w in cw:
        by_church.setdefault(w["building"], []).append(w)
    fronts, bell, butt, inward, enclosed = [], [], [], [], []
    fp = {b["id"]: g for b, g in zip(blds, footprints(blds))}
    for bid, ws in by_church.items():
        v = wor.get(bid)
        if v is None:
            continue
        portals = [w for w in ws for d in w["doors"] if len(d) > 5 and d[5] == "portal"]
        # exactly one front with a portal on a building that is a church all over; never more than one
        # a chapel other houses stand against on every side has no wall an entrance could be seen on
        shut = all(w.get("party") for w in ws)
        if shut:
            enclosed.append(bid)
        if len(portals) > 1 or (v["whole_building"] and len(portals) != 1 and not shut) or len({w["wall"] for w in ws if w.get("front")}) != len(portals):
            fronts.append(bid)
        for w in ws:
            roses = [x for x in w["windows"] if x[4] == "rose"]
            pr = [d for d in w["doors"] if len(d) > 5 and d[5] == "portal"]
            # a rose stands over the portal of the front, on its axis
            if roses and (len(roses) > 1 or not pr or abs((roses[0][0] + roses[0][2]) - (pr[0][0] + pr[0][2])) > 4e-3 or roses[0][1] < pr[0][3]):
                fronts.append(w["wall"])
            # belfry openings: on a tower wall only, and above the church's main eave
            bl = [x for x in w["windows"] if x[4] == "belfry"]
            if bl and (not w.get("tower") or v["main_eave"] is None
                       or w["base"][0][2] + w["height"] < v["main_eave"] + p["church_tower_rise_m"] - 1e-3
                       or min(x[1] for x in bl) + w["base"][0][2] < v["main_eave"] + p["church_belfry_over_eave_m"] - 1e-3):
                bell.append(w["wall"])
            # buttresses: upright strips of one width with one top line, inside the outline, clear of every opening,
            # never on a tower
            bs = w.get("buttresses") or []
            if bs:
                poly = Polygon(w["outline"]).buffer(0.03)
                clear = all(b[2] + p["church_buttress_gap_m"] <= x[0] + 1e-3 or b[0] - p["church_buttress_gap_m"] >= x[2] - 1e-3
                            for b in bs for x in list(w["windows"]) + list(w["doors"]))
                if (w.get("tower") or not clear or len({round(b[3], 3) for b in bs}) != 1
                        or any(abs(b[2] - b[0] - p["church_buttress_w_m"]) > 2e-3 for b in bs)
                        or any(not poly.contains(box(b[0], b[1] + 0.05, b[2], b[3])) for b in bs)):
                    butt.append(w["wall"])
            # the outward side: where the footprint tells it (one side in it, the other outside), the normal points out
            if w.get("merged") is None and w["length"] >= p["min_wall_len_m"] and bid in fp:
                (e0, n0, _), (e1, n1, _) = w["base"]
                votes = 0
                for t in (0.25, 0.5, 0.75):
                    mx, my = e0 + (e1 - e0) * t, n0 + (n1 - n0) * t
                    a = fp[bid].contains(Point(mx + w["normal"][0] * 0.4, my + w["normal"][1] * 0.4))
                    b = fp[bid].contains(Point(mx - w["normal"][0] * 0.4, my - w["normal"][1] * 0.4))
                    votes += (a != b) * (-1 if a else 1)
                if votes < 0:
                    inward.append(w["wall"])
    r.at_most("F21", "places of worship without exactly one entrance front (one wall with a portal on a building that is "
              "a church all over, unless other houses enclose it; at most one on a church part), or with a rose that is not over the portal",
              len(fronts), 0, fronts)
    r.info("F21b", "places of worship other houses stand against on every side: no wall for an entrance", enclosed)
    r.at_most("F22", "church walls with a belfry opening that are not a tower's (their top under the tower rise over the "
              "main eave) or whose opening starts under the main eave", len(bell), 0, bell)
    r.at_most("F23", "church walls whose buttresses are not upright strips of the rule's width with one top line, inside "
              "the outline and clear of every opening, or stand on a tower", len(butt), 0, butt)
    r.at_most("F24", "church walls whose normal points into the building's footprint", len(inward), 0, inward)
    r.info("F25", "places of worship: how the entrance front was told, portal, rose; windows by kind; tower walls; "
           "buttresses; exceptions (tagged as a place of worship, not drawn as one)",
           [{str(v["name"] or v["source"]): [v["front"]["how"], v["front"]["portal"], v["front"]["rose"], v["windows"], v["towers"],
                                             v["buttresses"]] for v in wor.values()},
            [[x["osm"], x["owner"]] for x in f_all.get("worship_exceptions", [])]])
    # landmarks as they are (the owner's decision of 23 Nov 2026): every description is on one wall, every opening
    # in its wall and clear of the others, and a described wall carries nothing else
    from v2.data.scene import landmarks
    lm = f_all.get("landmarks", {})
    described = landmarks.load().get("buildings", {})
    here = {b["id"] for b in blds}
    bad_lm = [[bid, "described, and in this area, but not in the layout"] for bid in described if bid in here and bid not in lm]
    for bid, v in lm.items():
        bad_lm += [[bid, k, x] for k in ("unmatched", "outside", "overlapping") for x in v[k]]
        if v["walls"] != v["described"]:
            bad_lm.append([bid, f"{v['described']} walls described, {v['walls']} set"])
    for w in walls:
        if not w.get("landmark"):
            continue
        if not w.get("merged") or not w.get("worship") or w.get("buttresses"):
            bad_lm.append([w["wall"], "a described wall that is not a church's joined wall, or still has the rule's buttresses"])
        for x in w["windows"]:
            if len(x) < 5 or x[4] not in landmarks.KINDS or (x[4] not in landmarks.ROUND and (len(x) < 6 or x[5] not in landmarks.HEADS)):
                bad_lm.append([w["wall"], "an opening without a kind or a head", x])
    r.at_most("F28", "landmark descriptions that are on no wall or on two, openings outside their wall or over another, "
              "described walls that still carry the rule's", len(bad_lm), 0, bad_lm)
    r.info("F29", "landmarks as they are: per building its walls set, openings by kind, how they were measured, blank "
           "walls, walls turned round",
           {bid: [v["name"], v["walls"], v["openings"], v["measured"], v["blank"], v["turned"]] for bid, v in lm.items()})
    r.info("F7", "walls, with windows, party walls, windows",
           [len(walls), sum(1 for w in walls if w["windows"]), sum(1 for w in walls if w["party"]), sum(len(w["windows"]) for w in walls)])
    return r.result()


# ------------------------------------------------------------------------------------------------ roofs
def check_roofs(ctx):
    """The roofs' coverings read from the orthophoto (scene/roofs.py): the photo reads most roofs, and every roof it
    reads gets a covering of its own kind (a flat roof a flat roof's, a pitched roof slate or tile)."""
    import json

    from v2.data.scene.buildings import load
    from v2.data.scene.roofs import FLATS, SLATES, TILES, is_flat
    from v2.layers.common import pal
    r = Report("roofs")
    P = ctx.params["checks"]
    d = json.loads((ctx.dep("scene_roofs") / "roofs.json").read_text())
    B = load(ctx.dep("scene_buildings"))
    R = d["roofs"]
    r.at_most("RF0", "buildings without a roof record", len([b["id"] for b in B if b["id"] not in R]), 0)
    read = [b for b in B if R.get(b["id"], {}).get("roof")]
    r.at_least("RF1", f"share of the {len(B)} buildings whose roof the orthophoto reads", round(len(read) / max(len(B), 1), 4),
               P["roofs_min_read"])
    wrong = [b["id"] for b in read if R[b["id"]]["roof"] not in (FLATS if is_flat(b) else SLATES + TILES)]
    r.at_most("RF2", "roofs with a covering of the other kind (a flat roof in slate or tile, a pitched one a flat roof's)",
              len(wrong), 0, wrong[:10])
    for n in SLATES + TILES + FLATS:
        pal("buildings", n)                                              # every covering is a palette colour
    other = sorted({v["roof"] for v in R.values() if v.get("roof")} - set(SLATES + TILES + FLATS))
    r.at_most("RF3", "coverings that are not one of the palette's roofs", len(other), 0, other)
    pitched = [R[b["id"]]["roof"] for b in read if not is_flat(b)]
    r.info("RF4", "roofs by covering", d["counts"])
    r.info("RF5", "tile's share of the pitched roofs read",
           round(sum(n in TILES for n in pitched) / max(len(pitched), 1), 4))
    return r.result()


# ------------------------------------------------------------------------------------------------ trees
def check_groundcover(ctx):
    """The photo's vegetated ground (scene/groundcover.py) against the land OSM does class: its paved classes must
    stay paved and its gardens come out vegetated, cell by cell, outside the buildings. What is measured is the
    classing itself, on land it is not used for: the layer uses it only where OSM is silent."""
    import json

    import shapely
    from v2.data.geo import area_polygon, osm_area_en
    from v2.data.scene.groundcover import _raster
    from v2.layers.render import GROUND_CLASSES, ground_class
    r = Report("groundcover")
    P = ctx.params["checks"]
    d = np.load(ctx.dep("scene_groundcover") / "groundcover.npz")
    veg, have = d["veg"] > 0, d["photo"] > 0
    e0, n0, step = float(d["e0"]), float(d["n0"]), float(d["step"])
    H, W = veg.shape
    area = _raster((H, W), e0, n0, step, polys=[area_polygon(ctx.area)])
    r.at_least("GC1", "share of the area's cells the orthophoto covers", round(float(have[area].mean()), 4), P["groundcover_min_photo"])
    cls = np.zeros((H, W), np.uint8)
    by = {}
    clip = area_polygon(ctx.area).buffer(50)
    for el in json.loads((ctx.dep("fetch_osm_ground") / "ground.json").read_text())["elements"]:
        if el["type"] not in ("way", "relation"):
            continue
        c = ground_class(el.get("tags", {}))
        if c is None:
            continue
        g = osm_area_en(el)
        if g is not None and g.intersects(clip):
            by.setdefault(c, []).append(g)
    for c in sorted(by, key=GROUND_CLASSES.index):          # the layer's own order: the later class lies on top
        cls[_raster((H, W), e0, n0, step, polys=by[c])] = GROUND_CLASSES.index(c)
    open_ = area & have & ~_raster((H, W), e0, n0, step, polys=footprints(load_buildings(ctx.dep("scene_buildings"))))

    def share(names):
        m = np.isin(cls, [GROUND_CLASSES.index(c) for c in names]) & open_
        return (round(float(veg[m].mean()), 4), int(m.sum())) if m.any() else (None, 0)
    paved, n_p = share(("square", "parking", "railground"))
    garden, n_g = share(("garden",))
    if n_p:
        r.at_most("GC2", f"share of OSM's squares, car parks and rail ground (outside buildings, {n_p} cells) the photo calls vegetated",
                  paved, P["groundcover_paved_max"])
    if n_g:
        r.at_least("GC3", f"share of OSM's gardens ({n_g} cells) the photo calls vegetated", garden, P["groundcover_garden_min"])
    r.info("GC4", "share vegetated by OSM class (cells)", {c: share((c,)) for c in GROUND_CLASSES[1:] if share((c,))[1]})
    un = (cls == 0) & open_
    r.info("GC5", "land OSM does not class, outside buildings: cells, and the share the photo calls vegetated",
           [int(un.sum()), round(float(veg[un].mean()), 4) if un.any() else None])
    return r.result()


def check_trees(ctx):
    r = Report("trees")
    p = params()["trees"]
    t = np.load(ctx.dep("scene_trees") / "trees.npz")
    fps = footprints(load_buildings(ctx.dep("scene_buildings")))
    water = load_polygons(ctx.dep("scene_water") / "water.json")
    ub = shapely.union_all(fps) if fps else None
    uw = shapely.union_all(water) if water else None
    in_b = int(shapely.contains_xy(ub, t["e"], t["n"]).sum()) if ub is not None else 0
    in_w = int(shapely.contains_xy(uw, t["e"], t["n"]).sum()) if uw is not None else 0
    r.at_most("TE1", "trees standing inside a building", in_b, ctx.params["checks"]["trees_max_inside"])
    r.at_most("TE2", "trees standing in water", in_w, ctx.params["checks"]["trees_max_inside"])
    # TE3: a crown lies over buildings by at most the share, unless it is held at its least width (a crown is never
    # thinned to a pole: scene.md, Trees); water does not thin a crown. TE3b, TE3c: the held ones, and no pole
    from v2.data.scene.trees import overlap_share
    worst, ex, n_held, poles = 0.0, [], 0, 0
    cr0 = t["crown_r"].astype(float)
    shape0 = t["crown_r_shape"].astype(float) if "crown_r_shape" in t.files else cr0
    if len(t["e"]):
        at_least = cr0 <= p["min_thin_share"] * shape0 + 1e-3
        poles = int((cr0 < p["min_thin_share"] * shape0 - 1e-3).sum())
        if fps:
            share = overlap_share(t["e"], t["n"], cr0, list(fps))
            free = ~at_least
            worst = float(share[free].max()) if free.any() else 0.0
            ex = [str(u) for u in t["uuid"][free & (share > p["max_overlap_share"] + 0.02)][:5]]
            n_held = int((at_least & (share > p["max_overlap_share"] + 0.02)).sum())
    r.at_most("TE3", "largest share of a crown over buildings (crowns held at their least width apart: TE3b)", round(worst, 3),
              p["max_overlap_share"] + 0.02, ex)
    r.info("TE3b", f"crowns held at {p['min_thin_share']} of their shaped radius that lie over a building by more than the share", n_held)
    r.at_most("TE3c", f"crowns narrower than {p['min_thin_share']} of their shaped radius (a pole)", poles, 0,
              [str(u) for u in t["uuid"][cr0 < p["min_thin_share"] * shape0 - 1e-3][:5]] if len(t["e"]) else [])
    # TE3d: no trunk against a building's wall (trees.wall_clear): the nearest stands clear_m from an outline
    clear = p["wall_clear"]["clear_m"]
    close = 0
    if fps and len(t["e"]):
        (ti, _), dist = shapely.STRtree(list(fps)).query_nearest(shapely.points(t["e"], t["n"]), max_distance=clear,
                                                                 return_distance=True, all_matches=False)
        close = int((dist < clear - 0.01).sum())
    r.at_most("TE3d", f"trunks nearer than {clear} m to a building's outline", close, 0)
    h = t["height"]                                             # as drawn
    hm = t["height_measured"] if "height_measured" in t.files else h
    r.add("TE4", f"measured heights within {p['min_height_m']}-{p['max_height_m']} m",
          bool(((hm >= p["min_height_m"]) & (hm <= p["max_height_m"])).all()), [float(hm.min()), float(hm.max())] if len(hm) else None)
    # TE9: every tree is drawn at the same stated share of its measured height (layer-07 rule 1), none taller
    off = np.abs(h.astype(float) - hm.astype(float) * p["drawn_height_scale"])
    r.at_most("TE9", f"trees not drawn at {p['drawn_height_scale']} of their measured height (within 1 cm)",
              int((off > 0.01).sum()), 0, [str(u) for u in t["uuid"][off > 0.01][:5]])
    T = np.load(ctx.dep("scene_terrain") / "terrain.npz") if "scene_terrain" in ctx.deps else None
    r.info("TE5", "trees", int(len(h)))
    # TE13: no trunk on the face of a wall or a cliff (scene.md, Trees: the survey's point is the crown's top)
    if T is not None and len(h):
        cj = np.clip(np.floor((t["e"] - float(T["e0"])) / float(T["step"])).astype(int), 0, T["cls"].shape[1] - 1)
        ci = np.clip(np.floor((t["n"] - float(T["n0"])) / float(T["step"])).astype(int), 0, T["cls"].shape[0] - 1)
        from v2.data.scene.trees import face_zone
        on_face = face_zone(T["cls"], T["slope"], float(T["step"]), params()["terrain"]["steep_deg"])[ci, cj]
        r.at_most("TE13", "trees whose trunk stands on what is drawn as a rock face, or on a cell that touches it", int(on_face.sum()), 0,
                  [str(u) for u in t["uuid"][on_face][:5]])
        r.info("TE13b", "trees whose trunk was put on the nearest ground off a face",
               int(t["moved_off_a_face"].sum()) if "moved_off_a_face" in t.files else 0)
    # TE14: no trunk on a way (trees.way_clear)
    if "scene_transport" in ctx.deps and T is not None and len(h):
        from v2.data.scene.grid import Grid
        from v2.data.scene.trees import on_ways
        ways = json.loads((ctx.dep("scene_transport") / "graph.json").read_text())["edges"]
        top = Grid.load(ctx.dep("scene_terrain") / "terrain.npz", "mnt").sample(t["e"], t["n"]) + hm
        on = on_ways(t["e"], t["n"], np.where(np.isfinite(top), top, np.inf), ways, 0.0, p["way_clear"]["under_deck_m"])[0]
        r.at_most("TE14", "trees whose trunk stands on a carriageway, a track, a path or a stair", int(on.sum()), 0,
                  [str(u) for u in t["uuid"][on][:5]])
        r.info("TE14b", "trees whose trunk was put beside the way it stood on",
               int(t["moved_off_a_way"].sum()) if "moved_off_a_way" in t.files else 0)
    # TE6-TE8: the drawn crown follows the tree's shape by species and age (layer-07 rule 1): never wider than that
    # shape allows, never narrower than surveyed unless thinned for a building; heights are the survey's
    from v2.data.scene.trees import shape_radius
    names = [str(s) for s in t["type_names"]]
    cr = t["crown_r"].astype(float)
    if len(h):
        from v2.data.scene import tree_species
        S = tree_species.config()
        sp_names = [str(k) for k in t["species_names"]]
        sp = t["species"].astype(int)
        widths = np.array([{**S["defaults"], **S["list"][k]}["width"] for k in sp_names], float)[sp]
        _, allo = shape_radius(hm, np.zeros(len(h)), t["type"], t["e"], t["n"], p, names, width=widths)
        cap = np.maximum(allo, t["crown_r_measured"].astype(float) * p["crown_scale"])
        over = cr - cap
        r.at_most("TE6", "crowns wider than their species' and age's shape (or the survey's width, if that is wider), m",
                  round(float(over.max()), 3), 0.01, [str(u) for u in t["uuid"][over > 0.01][:5]])
        shape = t["crown_r_shape"].astype(float) if "crown_r_shape" in t.files else cr
        r.add("TE7", "no crown wider than before thinning (thinning only narrows)", bool((cr <= shape + 1e-4).all()))
        # TE10-TE12: every tree has one of the drawn species, of its type's kind and for its height (scene.md,
        # "Tree species"); how each got it is reported, never hidden: most are set by rule, not known
        A = S["assign"]
        kind = np.where(np.isin(sp_names, A["conifers"]), names.index("conifer"),
                        np.where(np.isin(sp_names, A["red"]), names.index("deciduous_red"), names.index("deciduous_green")))
        typ = np.where(t["type"] == names.index("other"), names.index("deciduous_green"), t["type"])
        bad = (kind[sp] != typ) | (sp < 0) | (sp >= len(sp_names)) | ~np.isin(sp_names, list(S["list"]))[sp]
        r.at_most("TE10", "trees whose species is not of their type's kind (a conifer drawn as a broadleaf, a red-leaved tree as a green one, or the other way)",
                  int(bad.sum()), 0, [str(u) for u in t["uuid"][bad][:5]])
        rules = [str(k) for k in t["species_rules"]]
        by_rule = {k: int((t["species_rule"] == i).sum()) for i, k in enumerate(rules)}
        known = sum(by_rule.get(k, 0) for k in ("register", "osm", "named"))
        r.info("TE11", "trees by what set their species (register, osm, named: known; the others: by rule), and the share known",
               {**by_rule, "known_share": round(known / len(h), 4)})
        r.info("TE12", "trees by species", {k: int((sp == i).sum()) for i, k in enumerate(sp_names)})
        tall = h >= 8
        r.info("TE8", "drawn height over crown width, median (all trees; trees drawn 8 m or more)",
               [round(float(np.median(h / np.maximum(2 * cr, 1e-3))), 2),
                round(float(np.median(h[tall] / np.maximum(2 * cr[tall], 1e-3))), 2) if tall.any() else None])
    return r.result()


# ------------------------------------------------------------------------------------------------ transport
def check_transport_profiles(ctx):
    r = Report("transport_profiles")
    c = ctx.params["checks"]
    tp = params()["transport"]
    g = load_graph(ctx.dep("scene_transport"))
    poly = area_polygon(ctx.area)
    ex56 = {w for w in excepted("P5")} | {w for w in excepted("P6")}
    skipped56 = []
    N = {n["id"]: n for n in g["nodes"]}
    nonfinite, discont, jumps, jumps_path, grades, below_ground, deck_off, deep, above, relaxed = ([] for _ in range(10))
    deck_med = []
    for e in g["edges"]:
        z, s = _arr(e["z"]), _arr(e["s"])
        if not np.isfinite(z).all():
            nonfinite.append(e["id"]); continue
        for end, zz in ((e["a"], z[0]), (e["b"], z[-1])):
            if abs(zz - N[end]["z"]) > c["node_height_tol_m"]:
                discont.append([e["id"], end, round(zz - N[end]["z"], 2)])
        if len(z) < 2:
            continue
        ds = np.diff(s); dz = np.abs(np.diff(z))
        veh = e["mode"] in VEHICLE
        if e["structure"] == "elevator":
            continue
        cap = tp["deck_max_grade"][deck_key(e["mode"])] if e["structure"] == "bridge" else tp["max_grade"][grade_key(e["mode"])]
        limit = np.maximum(c["profile_max_step_m"], cap * ds + c["profile_max_step_extra_m"])
        if (dz > limit).any():
            (jumps if veh else jumps_path).append([e["id"], e["mode"], round(float(dz.max()), 2)])
        if "+grade" in e["solved"] or "+linear" in e["solved"]:
            relaxed.append([e["id"], e["mode"], e["structure"], e["name"], e["solved"]])
        if e["structure"] == "bridge" and veh and e["way"] in ex56:
            skipped56.append(e["id"])
        elif e["structure"] == "bridge" and veh:
            gr = _arr(e["ground"])
            if (z < gr - 0.5).any():
                below_ground.append(e["id"])
            obs = _arr(e.get("deck_obs", []))
            k = np.isfinite(obs)
            if k.sum() >= 3 and e["length"] >= 10:
                med = float(np.median(np.abs(z[k] - obs[k])))
                deck_med.append(med)
                if med > 0.5:
                    deck_off.append([e["id"], e["name"], round(med, 2)])
        if e["structure"] == "tunnel" and veh:
            cov, d = _arr(e["cover"]), _arr(e["tunnel_d"])
            need = e.get("clearance_m", clearance(e["mode"], tp)) + c["tunnel_min_cover_m"]
            en = np.array(e["en"])
            in_area = shapely.contains_xy(poly, en[:, 0], en[:, 1])   # the cover (buildings) is known inside the area
            interior = (d >= c["portal_max_from_end_m"]) & in_area
            z = np.where(in_area, z, np.nan); cov = np.where(in_area, cov, np.nan)
            if (interior & (cov - z < need)).any():
                deep.append([e["id"], e["name"] or e["tunnel_name"], round(float(np.nanmin((cov - z)[interior])), 2)])
            # past the portal mouth (where the ground model shows the portal's cutting, not the cover)
            mouth = d < tp["abutment_ignore_m"]
            if (np.nan_to_num(np.where(mouth, np.nan, z - cov), nan=-1e9) > 1.0).any():
                above.append([e["id"], e["name"] or e["tunnel_name"], round(float(np.nanmax(z - cov)), 2)])
    lift_faults = point_lift_faults(g["edges"])
    r.at_most("P16", "point lifts with missing or mismatched landings", len(lift_faults), 0, lift_faults)
    r.at_most("P1", "edges with a missing height", len(nonfinite), 0, nonfinite)
    r.at_most("P2", f"edge ends off their node height (> {c['node_height_tol_m']} m)", len(discont), 0, discont)
    r.at_most("P3", "vehicle edges with a height jump between samples (beyond the grade cap)", len(jumps), 0, jumps)
    r.at_most("P4", "vehicle edges whose grade cap had to be relaxed", len([x for x in relaxed if x[1] in VEHICLE]), 0,
              [x for x in relaxed if x[1] in VEHICLE])
    r.at_most("P5", "vehicle bridge edges with the deck below the ground", len(below_ground), 0, below_ground)
    r.at_most("P6", "vehicle bridge edges whose deck is off the LiDAR surface (median > 0.5 m)", len(deck_off), 0, deck_off)
    r.at_most("P7", "vehicle tunnels (inside the area) not a clearance + cover below their cover beyond the portal zone", len(deep), 0, deep)
    r.at_most("P8", "vehicle tunnels (inside the area, past the portal mouth) rising more than 1 m above their cover", len(above), 0, above)
    zone = c["portal_max_from_end_m"]
    miss = [p for p in g["portals"] if p["mode"] in VEHICLE and p["chain_length"] >= 2 * zone
            and (not p["found"] or p["dist_m"] > zone) and poly.contains(Point(N[p["node"]]["e"], N[p["node"]]["n"]))]
    r.at_most("P9", f"portals of vehicle tunnels (>= {2 * zone:g} m, ends inside the area) not found within {zone:g} m of the tunnel end",
              len(miss), 0, [[m["edge"], m.get("dist_m")] for m in miss])
    r.info("P10", "paths/steps with a jump or relaxed grade (not gated: stairs and lifts are often mapped as paths)",
           [len(jumps_path), len([x for x in relaxed if x[1] not in VEHICLE])])
    r.info("P11", "median |deck - LiDAR surface| over bridge edges (m)", round(float(np.median(deck_med)), 3) if deck_med else None)
    r.info("P12", "portals found / total", [sum(p["found"] for p in g["portals"]), len(g["portals"])])
    r.info("P13", "bridge edges excepted from P5/P6 (v2/data/exceptions.json)", skipped56)
    on = [e for e in g["edges"] if e.get("on_structure_m")]
    r.info("P14", "approach edges found on a structure past the OSM bridge tag (edges, m)",
           [len(on), round(sum(e["on_structure_m"] for e in on), 1)])
    bl = [e["deck_blocked_share"] for e in g["edges"] if "deck_blocked_share" in e]
    r.info("P15", "share of deck samples not observed (under buildings, crowns or higher bridges)",
           round(float(np.mean(bl)), 3) if bl else 0)
    return r.result()


def point_lift_faults(edges):
    ground = {e[k] for e in edges if e["structure"] in ("ground", "passage") for k in ("a", "b")}
    upper = {e[k] for e in edges if e.get("solved") == "lift_landing" and len(set(e["z"])) == 1
             for k in ("a", "b") if e[k] < 0}
    links = {e["b"] for e in edges if e.get("solved") == "vertical"}
    faults = sorted(upper - links)
    for e in edges:
        if e.get("solved") == "vertical" and (e["a"] not in ground or e["b"] not in upper
                or e["en"][0] != e["en"][-1] or e["z"][-1] - e["z"][0] < 1):
            faults.append(e["id"])
    return faults


def check_transport_graph(ctx):
    r = Report("transport_graph")
    c = ctx.params["checks"]
    g = load_graph(ctx.dep("scene_transport"))
    N = {n["id"]: n for n in g["nodes"]}
    missing = [e["id"] for e in g["edges"] if e["a"] not in N or e["b"] not in N]
    r.at_most("G1", "edges whose end nodes are missing", len(missing), 0, missing)
    # near misses: two vehicle edge ends within 0.5 m that are different nodes (should have been one junction)
    ends = [(e["a"], e["en"][0], e["mode"]) for e in g["edges"]] + [(e["b"], e["en"][-1], e["mode"]) for e in g["edges"]]
    pts = shapely.points([q[1] for q in ends])
    tree = STRtree(pts)
    near = set()
    for i, (nid, xy, mode) in enumerate(ends):
        if mode not in VEHICLE or N[nid]["deg"] != 1 or N[nid]["boundary"]:
            continue
        for j in tree.query(pts[i].buffer(0.5)):
            if ends[j][0] != nid and ends[j][2] in VEHICLE:
                near.add(tuple(sorted((nid, ends[j][0]))))
    r.at_most("G2", "vehicle dead ends within 0.5 m of another edge end (unjoined junctions)", len(near), 0, sorted(near))
    for gid, modes, title in (("G3", {"road"}, "roads"), ("G4", {"rail", "tram"}, "rail and tram")):
        eds = [e for e in g["edges"] if e["mode"] in modes]
        parent = {}

        def find(x):
            while parent.setdefault(x, x) != x:
                parent[x] = parent[parent[x]]; x = parent[x]
            return x
        for e in eds:
            parent[find(e["a"])] = find(e["b"])
        comp_len, comp_bound = defaultdict(float), defaultdict(bool)
        for e in eds:
            k = find(e["a"])
            comp_len[k] += e["length"]
            comp_bound[k] |= N[e["a"]]["boundary"] or N[e["b"]]["boundary"]
        tot = sum(comp_len.values()) or 1.0
        big = max(comp_len, key=comp_len.get) if comp_len else None
        ok_len = sum(v for k, v in comp_len.items() if k == big or comp_bound[k])
        r.at_least(gid, f"share of {title} length connected (to the main network or out of the area)",
                   round(ok_len / tot, 4), c["graph_min_component_share"],
                   [[k, round(v, 1)] for k, v in comp_len.items() if k != big and not comp_bound[k]][:8])
    # bridges and tunnels joined at both ends to the network
    dead = lambda e: any(N[x]["deg"] == 1 and not N[x]["boundary"] for x in (e["a"], e["b"]))  # noqa: E731
    ex5 = excepted("G5")
    dangling = [e["id"] for e in g["edges"] if e["mode"] in VEHICLE and e["structure"] in ("bridge", "tunnel")
                and e["cls"] != "service" and dead(e) and e["way"] not in ex5]
    r.info("G5c", "dead ends excepted (v2/data/exceptions.json)",
           [e["id"] for e in g["edges"] if e["way"] in ex5 and dead(e)])
    r.at_most("G5", "vehicle bridges or tunnels with a dead end (driveways into garages excepted)", len(dangling), 0, dangling)
    r.info("G5b", "service roads (garage driveways) ending in a tunnel or on a bridge",
           [e["id"] for e in g["edges"] if e["cls"] == "service" and e["structure"] in ("bridge", "tunnel") and dead(e)])
    km = defaultdict(float)
    for e in g["edges"]:
        km[e["mode"]] += e["length"] / 1000
    r.info("G6", "km by mode", {k: round(v, 2) for k, v in sorted(km.items())})
    return r.result()


# ------------------------------------------------------------------------------------------------ structures
def check_structures(ctx):
    r = Report("structures")
    s = json.loads((ctx.dep("scene_structures") / "structures.json").read_text())
    g = load_graph(ctx.dep("scene_transport"))
    T = np.load(ctx.dep("scene_terrain") / "terrain.npz")
    mnt = Grid(T["mnt"], T["e0"], T["n0"], T["step"])
    vs = [v for v in s["viaducts"] if v["status"] != "outside area"]
    notok = [[v["id"], v["status"]] for v in vs if v["status"] != "ok"]
    r.at_most("V1", "viaducts in the area not modelled", len(notok), 0, notok)
    off, feet, piers_bad, arch_bad, length_bad = [], [], [], [], []
    E = {e["id"]: e for e in g["edges"]}
    for v in vs:
        if v["status"] != "ok":
            continue
        deck = np.array(v["deck"])
        # deck vs graph: nearest graph sample of the deck edges
        pts = np.concatenate([np.array(E[i]["en"]) for i in v["deck_edges"]])
        zs = np.concatenate([_arr(E[i]["z"]) for i in v["deck_edges"]])
        d = np.hypot(pts[:, None, 0] - deck[None, :, 0], pts[:, None, 1] - deck[None, :, 1])
        j = d.argmin(axis=0); close = d.min(axis=0) < v["width_m"] / 2 + 1
        if close.any():
            err = float(np.median(np.abs(deck[close, 2] - zs[j[close]])))
            if err > 0.3:
                off.append([v["id"], round(err, 2)])
        for p in v["piers"]:
            gz = mnt.sample(np.array([p["e"]]), np.array([p["n"]]))[0]
            if p["foot_z"] > gz + 0.5:
                feet.append([v["id"], p["i"], round(p["foot_z"] - gz, 2)])
            if not (p["foot_z"] + 1.0 <= p["top_z"] < p["deck_z"]):
                piers_bad.append([v["id"], p["i"]])
        for a in v["arches"]:
            if a.get("abutment"):
                continue
            if not (a["spring_z"] <= a["crown_z"] < max(q[2] for q in v["deck"])):
                arch_bad.append([v["id"], a["i"]])
        rel = abs(v["length_model_m"] - v["length_documented_m"]) / v["length_documented_m"]
        if rel > 0.15:
            length_bad.append([v["id"], v["length_model_m"], v["length_documented_m"]])
    r.at_most("V2", "viaduct decks off the transport graph (median > 0.3 m)", len(off), 0, off)
    r.at_most("V3", "piers whose foot is above the ground (> 0.5 m)", len(feet), 0, feet)
    r.at_most("V4", "piers not between ground + 1 m and the deck", len(piers_bad), 0, piers_bad)
    r.at_most("V5", "arches with the crown above the deck or the springing above the crown", len(arch_bad), 0, arch_bad)
    r.at_most("V6", "viaducts whose modelled length is off the documented length by > 15%", len(length_bad), 0, length_bad)
    r.info("V7", "modelled vs documented height (m)", [[v["id"], v.get("height_model_m"), v.get("height_documented_m")] for v in vs])
    # the other bridges' supports (v2/data/structures/bridges.json; owner, 27 Nov 2026: "bridge is floating")
    spec = json.loads((REPO / "v2/data/structures/bridges.json").read_text())
    rule = {k: v["value"] for k, v in spec["supports"].items() if isinstance(v, dict)}
    bare, bad, covered = [], [], set()
    for b in s.get("supports", []):
        covered |= set(b["edges"])
        ln = np.array(b["line"], float)
        ts = np.linspace(0, b["length_m"], len(ln))
        clear = ln[:, 2] - ln[:, 3]
        op = clear > rule["min_clear_m"]
        step = float(ts[1] - ts[0]) if len(ts) > 1 else 0.0          # the line's heights are rounded: a point more or less at an end
        ed = np.flatnonzero(np.diff(np.r_[False, op, False].astype(int)))
        for i0, i1 in zip(ed[::2], ed[1::2] - 1):
            if ts[i1] - ts[i0] >= rule["min_open_m"] and not any(ts[i0] - step - 0.01 <= a["t"][0] and a["t"][1] <= ts[i1] + step + 0.01
                                                                 for a in b["arches"]):
                bare.append([b["spine"], round(float(ts[i0]), 1), round(float(ts[i1]), 1)])
        for a in b["arches"]:
            if not (0.5 <= a["rise_m"] <= (a["t"][1] - a["t"][0]) / 2 + 0.01):
                bad.append([b["spine"], "arch", a["t"]])
        for p in b["piers"]:
            gz = float(mnt.sample(*[np.array([np.interp(sum(p["t"]) / 2, ts, ln[:, k])]) for k in (0, 1)])[0])
            if p["foot_z"] > gz + 0.5 or p["foot_z"] >= float(np.interp(sum(p["t"]) / 2, ts, ln[:, 2])):
                bad.append([b["spine"], "pier", p["t"]])
    area = area_polygon(ctx.area)
    via_edges = {i for v in vs for i in v.get("deck_edges", [])}
    framed = {i for f in s.get("frames", []) for i in f["edges"]}
    missing = [e["id"] for e in g["edges"] if e["structure"] == "bridge" and e["mode"] != "elevator"
               and e["id"] not in via_edges | framed | covered and any(q is not None for q in e["z"]) and len(e["en"]) > 1
               and area.contains(shapely.Point(e["en"][len(e["en"]) // 2]))]
    r.at_most("V8", "bridge ways in the area that are in no viaduct, frame or row of arches", len(missing), 0, missing[:5])
    r.at_most("V9", f"stretches of a bridge standing more than {rule['min_clear_m']} m clear of the ground for "
              f"{rule['min_open_m']} m or more with no arch under them", len(bare), 0, bare[:5])
    r.at_most("V10", "arches that rise less than 0.5 m or more than half their span, and piers whose foot is over the "
              "ground (> 0.5 m) or over the deck's underside", len(bad), 0, bad[:5])
    legs_bad = []
    for f in s.get("frames", []):
        if len(f["legs"]) != 4:
            legs_bad.append([f["id"], "legs", len(f["legs"])])
        for k, leg in enumerate(f["legs"]):
            gz = float(mnt.sample(np.array([leg["foot"][0]]), np.array([leg["foot"][1]]))[0])
            lean = np.hypot(leg["top"][0] - leg["foot"][0], leg["top"][1] - leg["foot"][1])
            if abs(leg["foot"][2] - gz) > 0.5 or leg["top"][2] < leg["foot"][2] + 5 or lean < 1:
                legs_bad.append([f["id"], k])
        if abs(f["length_model_m"] - f["length_documented_m"]) / f["length_documented_m"] > 0.15:
            legs_bad.append([f["id"], "length", f["length_model_m"]])
    want = [f["id"] for f in spec["frames"]
            if any(e["structure"] == "bridge" and any(n in ((e.get("bridge_name") or "") + " " + (e.get("name") or "")) for n in f["names"])
                   and area.contains(shapely.Point(e["en"][len(e["en"]) // 2])) for e in g["edges"])]
    legs_bad += [[i, "not modelled"] for i in want if i not in {f["id"] for f in s.get("frames", [])}]
    r.at_most("V11", "frames (the Red Bridge) in the area not modelled, without four slanted legs standing on the "
              "ground, or off the documented length by > 15%", len(legs_bad), 0, legs_bad[:5])
    r.info("V12", "bridges with a row of arches; arches; piers; piers standing on a road, track or path under their bridge",
           [len(s.get("supports", [])), sum(len(b["arches"]) for b in s.get("supports", [])),
            sum(len(b["piers"]) for b in s.get("supports", [])), sum(b["piers_on_a_way"] for b in s.get("supports", []))])
    r.info("V13", "frames: length, feet apart, leg tops apart, height (m; documented length and height)",
           [[f["id"], f["length_model_m"], f["feet_apart_m"], f["tops_apart_m"], f["height_model_m"],
             f["length_documented_m"], f["height_documented_m"]] for f in s.get("frames", [])])
    return r.result()


# ------------------------------------------------------------------------------------------------ transit
def check_transit(ctx):
    r = Report("transit")
    c = ctx.params["checks"]
    t = json.loads((ctx.dep("scene_transit") / "transit.json").read_text())
    rail = [s for s in t["shapes"] if s["kind"] != "bus"]
    bus = [s for s in t["shapes"] if s["kind"] == "bus"]
    n_in = sum(s["samples_in_area"] for s in rail); n_cov = sum(s["covered"] for s in rail)
    share = n_cov / n_in if n_in else 1.0
    r.at_least("TT1", "share of GTFS tram and train track in the area matched onto the rail graph", round(share, 4),
               c["transit_min_match_share"], [[s["shape"], s["lines"], s["share"]] for s in rail if (s["share"] or 0) < 0.99])
    near = sum(s["near_share"] * s["samples_in_area"] for s in rail if s["near_share"] is not None) / n_in if n_in else 1.0
    r.at_least("TT2", "share of GTFS samples within 17 m of their matched rail path", round(near, 4), 0.9)
    no_run = [s["shape"] for s in rail if not s["runs"]]
    r.at_most("TT3", "shapes in the area with no matched run", len(no_run), 0, no_run)
    r.info("TT4", "shapes by kind", {k: sum(1 for s in t["shapes"] if s["kind"] == k) for k in ("tram", "train", "bus", "funicular")})
    # each direction on its own track: no stretch of track is driven both ways by trams, or by trains
    # (a single track would be: there is none in the test area; an area that has one names it in exceptions.json)
    g = json.loads((ctx.dep("scene_transport") / "graph.json").read_text())
    E = {e["id"]: e for e in g["edges"]}
    area = area_polygon(ctx.area)

    def at(eid, m):
        e = E[eid]
        en = np.array(e["en"], float)
        return float(np.interp(m, e["s"], en[:, 0])), float(np.interp(m, e["s"], en[:, 1]))
    use = {}
    for s in rail:
        for run in s["runs"]:
            for eid, a, b in run:
                if abs(b - a) > c["transit_both_ways_min_m"]:
                    use.setdefault((s["kind"], eid), {}).setdefault(b >= a, []).append((min(a, b), max(a, b)))
    single = excepted("TT5")                       # a single track, driven both ways: named with its reason
    both, points = [], []
    for (k, eid), d in sorted(use.items()):
        if len(d) < 2 or E[eid]["way"] in single or eid in t.get("both_ways", []):
            continue
        if k == "train" and eid in t.get("between_points", []):
            points.append(eid)
            continue
        # where the two directions share it, inside the area (beyond it the graph may have one track of two)
        lo = max(min(a for a, _ in d[True]), min(a for a, _ in d[False]))
        hi = min(max(b for _, b in d[True]), max(b for _, b in d[False]))
        if hi - lo > c["transit_both_ways_min_m"] and any(shapely.contains_xy(area, *at(eid, m)) for m in np.linspace(lo, hi, 9)):
            both.append([k, eid, round(lo), round(hi)])
    r.at_most("TT5", "stretches of track in the area matched in both directions (trams and trains through each other)", len(both), 0, both[:20])
    r.info("TT5a", "tracks tagged for both directions (OSM railway:preferred_direction=both), driven both ways",
           [eid for (k, eid), d in sorted(use.items()) if len(d) == 2 and eid in t.get("both_ways", [])])
    r.info("TT5b", "crossovers and short rails between two sets of points, used by both directions", points)
    # a trip's matched run is whole where it is seen: no jump from one piece to the next inside the area
    cuts = []
    for s in rail:
        for p, q in zip(s["runs"][:-1], s["runs"][1:]):
            a, b = at(p[-1][0], p[-1][2]), at(q[0][0], q[0][1])
            if shapely.contains_xy(area, *a) or shapely.contains_xy(area, *b):
                cuts.append([s["shape"], s["lines"], [round(v) for v in a], [round(v) for v in b]])
    r.at_most("TT6", "tram and train runs cut inside the area (a train would jump)", len(cuts), 0, cuts[:20])
    b_in = sum(s["samples_in_area"] for s in bus); b_cov = sum(s["covered"] for s in bus)
    if bus:
        r.at_least("TT7", "share of the GTFS bus lines' way in the area matched onto roads a bus may drive",
                   round(b_cov / b_in, 4) if b_in else 1.0, c["transit_min_bus_share"],
                   [[s["shape"], s["lines"], s["share"]] for s in bus if (s["share"] or 0) < 0.95][:20])
        r.info("TT8", "bus ways in one piece, in more", [sum(1 for s in bus if len(s["runs"]) == 1), sum(1 for s in bus if len(s["runs"]) > 1)])
    return r.result()


# ------------------------------------------------------------------------------------------------ places
def check_places(ctx):
    r = Report("places")
    from v2.config.camera import to_screen
    pl = json.loads((ctx.dep("scene_places") / "places.json").read_text())["places"]
    v = camera()["v1"]
    errs, ex = [], []
    for p in pl:
        sx, sy = to_screen(p["e"], p["n"], p["z_v1"])
        x, y = (sx - v["sx0"]) / v["mpp"], (v["sy1"] - sy) / v["mpp"]
        d = math.hypot(x - p["v1_px"][0], y - p["v1_px"][1])
        errs.append(d)
        if d > 0.75:
            ex.append([p["name"], round(d, 2)])
    errs = np.array(errs) if errs else np.zeros(1)
    # v1 stored whole pixels: half a pixel of rounding can move a ray off a cliff edge cell, hence the max allowance
    r.at_most("PL1", "95th percentile round-trip error back to v1 pixels (px)", round(float(np.percentile(errs, 95)), 3), 0.75, ex)
    r.at_most("PL2a", "largest round-trip error back to v1 pixels (px; cliff edges)", round(float(errs.max()), 3), 4.0, ex)
    dz = [abs(p["z"] - p["z_v1"]) for p in pl if p["z"] is not None]
    r.info("PL2", "median |v2 terrain - v1 terrain| at the places (m)", round(float(np.median(dz)), 2) if dz else None)
    r.info("PL3", "places, landmarks", [len(pl), sum(1 for p in pl if p["source"] == "landmark")])
    return r.result()
