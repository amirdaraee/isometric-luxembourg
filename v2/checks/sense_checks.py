"""Does the scene make sense? Things a person sees at once and no check of a single part does (spec: v2/docs/specs/sense.md).

The owner, 24 Dec 2026: "in the pipeline do we have a step for anomaly detector? and some rules?", with tracks in the air,
a road over a hole, a viaduct through houses, patches on a roof. Every rule here holds two parts of the scene against
each other. What breaks a rule that has no excuse stops the build; what only looks odd goes, worst first, to
review.json, each with its place in the viewer, for a person to look at (`python -m v2.review_sense <area>` makes the page).
"""
from __future__ import annotations

import json

import numpy as np
import shapely
from shapely.geometry import box

from v2.checks.framework import Report
from v2.config import params
from v2.data.scene.frames import outward
from v2.data.scene.grid import Grid
from v2.data.scene.structures import _line, resample


def spot(e, n, z):
    """A place's x and y in the viewer's address."""
    from v2.layers.common import LINE, project
    x, y, _ = project(e, n, z)
    return [round(float(x) / LINE), round(float(y) / LINE)]


def plan(b):
    """A building's outline (its footprint is a multipolygon: polygons, each its rings)."""
    return shapely.unary_union([shapely.Polygon(q[0], q[1:]).buffer(0) for q in b["footprint"]])


def stretches(mask, s, least):
    """(first, last) of each run of True at least `least` m long."""
    i = np.flatnonzero(np.diff(np.r_[False, np.asarray(mask, bool), False].astype(int)))
    return [(a, b) for a, b in zip(i[::2], i[1::2] - 1) if s[b] - s[a] >= least]


def carried(P, z, decks):
    """Which points of a way have a modelled deck right under them: (line (n, 3), width) each."""
    out = np.zeros(len(P), bool)
    pts = shapely.points(P)
    for line, w in decks:
        L = shapely.LineString(line[:, :2])
        near = shapely.intersects(L.buffer(w / 2, cap_style="flat"), pts)          # beside it, not past its end
        if near.any():
            k = np.hypot(line[None, :, 0] - P[near][:, None, 0], line[None, :, 1] - P[near][:, None, 1]).argmin(1)
            out[np.flatnonzero(near)[np.abs(line[k, 2] - z[near]) < 1.5]] = True
    return out


def in_the_air(g, st, ground_at, area, p):
    """Stretches of a road, track or path that stand clear of the ground on nothing."""
    decks = [(np.array(v["deck"], float), v["width_m"]) for v in st["viaducts"] + st.get("joins", []) if v.get("deck")]
    held = {i for b in st["supports"] for i in b["edges"]} | {i for f in st["frames"] for i in f["edges"]}
    via = {i for v in st["viaducts"] for i in v.get("deck_edges", [])}
    ends = {n for e in g["edges"] if e["structure"] == "bridge" for n in (e["a"], e["b"])}
    out = []
    for e in g["edges"]:
        if e["structure"] not in ("ground", "bridge") or e["mode"] in ("elevator", "steps") or _line(e) is None or e["id"] in held:
            continue
        s, P, z = resample(*_line(e))
        clear = z - ground_at(P[:, 0], P[:, 1])
        bad = (clear > p["air_clear_m"]) & shapely.contains_xy(area, P[:, 0], P[:, 1])
        if e["id"] in via:
            bad &= ~carried(P, z, decks)
        elif {e["a"], e["b"]} & ends:
            continue                                     # a bridge's own approach: its sides go down (structures_mesh)
        for a, b in stretches(bad, s, p["air_least_m"]):
            m = (a + b) // 2
            out.append({"what": "a way in the air", "id": e["id"], "name": e["name"], "size": round(float(s[b] - s[a]), 1),
                        "clear_m": round(float(clear[a:b + 1].max()), 1), "at": spot(*P[m], z[m])})
    return out


def through_houses(st, B, p):
    """Buildings that a viaduct's deck runs through."""
    F = [plan(b) for b in B]
    tree = shapely.STRtree(F)
    out = []
    for v in st["viaducts"] + st.get("joins", []):
        if not v.get("deck"):
            continue
        d = np.array(v["deck"], float)
        band = shapely.LineString(d[:, :2]).buffer(v["width_m"] / 2, cap_style="flat")
        for i in tree.query(band, predicate="intersects"):
            c = F[i].centroid
            z = float(d[np.hypot(d[:, 0] - c.x, d[:, 1] - c.y).argmin(), 2])
            a = F[i].intersection(band).area
            if a > p["through_m2"] and B[i]["ridge_z"] > z - v["deck_thickness_m"] - 1:
                out.append({"what": "a viaduct through a house", "id": B[i]["id"], "name": v["id"], "size": round(a, 1), "at": spot(c.x, c.y, z)})
    return out


def buried(B, ground_at, p):
    """Buildings whose surroundings stand over their eaves on most sides: sunk in the ground or in a rock."""
    out = []
    for b in B:
        r = shapely.convex_hull(plan(b)).buffer(1.5).exterior
        q = shapely.get_coordinates(shapely.line_interpolate_point(r, np.linspace(0, r.length, 25)[:-1]))
        over = ground_at(q[:, 0], q[:, 1]) > b["eave_z"] + 0.3
        if over.mean() > p["buried_share"] and b["footprint_m2"] > p["buried_least_m2"]:
            out.append({"what": "a house sunk in the ground", "id": b["id"], "name": "", "size": round(float(over.mean()), 2),
                        "at": spot(*q.mean(0), b["eave_z"])})
    return out


def under_the_ground(g, ground_at, area, p):
    """Stretches of a ground way that run below the terrain drawn over them."""
    out = []
    for e in g["edges"]:
        if e["structure"] != "ground" or e["mode"] in ("elevator", "steps") or _line(e) is None:
            continue
        s, P, z = resample(*_line(e))
        deep = ground_at(P[:, 0], P[:, 1]) - z
        for a, b in stretches((deep > p["deep_m"]) & shapely.contains_xy(area, P[:, 0], P[:, 1]), s, p["air_least_m"]):
            m = (a + b) // 2
            out.append({"what": "a way under the ground", "id": e["id"], "name": e["name"], "size": round(float(s[b] - s[a]), 1),
                        "deep_m": round(float(deep[a:b + 1].max()), 1), "at": spot(*P[m], z[m])})
    return out


BARE = ("blank in the photos", "fortification")


def blank_fronts(walls, p, shown=None):
    """Large walls on a street with no opening at all, though nothing says they are bare. Not one of them: a wall bare
    for a reason (its photos, a fortification), a church's (the church rule lays those out, on
    joined walls), one with a tunnel's mouth in it, one the ground covers but for less than blank_m2, and one that mostly stands behind a lower building (what shows over its roof is a strip or a gable). `shown(w)`: how high over its foot the ground covers it."""
    from v2.data.scene.facades import wall_poly
    out = []
    for w in walls:
        if not w.get("street") or w.get("party") or w.get("no_windows") in BARE or w.get("worship") or w.get("landmark") \
                or w["windows"] or w["doors"] or w["shopfronts"] or w.get("gates") or w.get("mouths") or w["length"] <= 5 or w["length"] * w["height"] <= p["blank_m2"]:
            continue
        up = shown(w) if shown else 0.0
        q = wall_poly(w).intersection(box(-1, up, w["length"] + 1, w["height"] + 50))
        if q.area > p["blank_m2"] and q.area > 0.5 * w["length"] * (q.bounds[3] - up):
            (e0, n0, z0), (e1, n1, _) = w["base"]
            out.append({"what": "a blank front on a street", "id": w["wall"], "name": w["building"], "size": round(q.area),
                        "at": spot((e0 + e1) / 2, (n0 + n1) / 2, z0 + w["height"] / 2)})
    return out


def bare_over_a_neighbour(walls, f, terrain):
    """Long party walls that show a large bare part over the lower house beside them, for no reason (rule 39)."""
    from v2.data.scene.facades import over_the_neighbour
    out = []
    for i, free in over_the_neighbour(walls, f, terrain).items():
        w = walls[i]
        if w["windows"] or w.get("no_windows") in BARE or w.get("surveyed") or w.get("worship") or w.get("landmark"):
            continue
        (e0, n0, z0), (e1, n1, _) = w["base"]
        out.append({"what": "a bare wall over a lower house", "id": w["wall"], "name": w["building"], "size": round(free.area),
                    "at": spot((e0 + e1) / 2, (n0 + n1) / 2, z0 + free.centroid.y)})
    return out


def inside_out(walls, B, p):
    """Walls that face into their own building: their windows are drawn inside it, and the street sees a blank wall."""
    F = {b["id"]: plan(b) for b in B}
    out = []
    for w in walls:
        if w["length"] < 1.5 or w.get("dormer"):
            continue
        (e0, n0, z0), (e1, n1, _) = w["base"]
        a, b = np.array([e0, n0]), np.array([e1, n1])
        d = (b - a) / max(np.linalg.norm(b - a), 1e-9)
        if outward((a + b) / 2, np.array(w["normal"], float), d, w["length"] / 2, F[w["building"]]) < 0:
            out.append({"what": "a wall facing into its house", "id": w["wall"], "name": w["building"], "size": round(w["length"] * w["height"]),
                        "at": spot(*(a + b) / 2, z0 + w["height"] / 2)})
    return out


def check_sense(ctx):
    from v2.data.geo import area_polygon
    from v2.data.scene.transport import load
    p, r = params()["sense"], Report("sense")
    g = load(ctx.dep("scene_transport"))
    st = json.loads((ctx.dep("scene_structures") / "structures.json").read_text())
    B = json.loads((ctx.dep("scene_buildings") / "buildings.json").read_text())["buildings"]
    W = json.loads((ctx.dep("scene_facades") / "facades.json").read_text())["walls"]
    T = np.load(ctx.dep("scene_terrain") / "terrain.npz")
    terrain = Grid(T["mnt"], T["e0"], T["n0"], T["step"])
    ground = terrain.sample
    area = area_polygon(ctx.area)
    turned = inside_out(W, B, p)
    from v2.data.scene.facades import shown_from
    near = params()["facades"]["on_ground"]

    def covered(w):
        at = shown_from(w, terrain, near)
        return at[1] if at else 0.0
    air, through, sunk, under, blank = (in_the_air(g, st, ground, area, p), through_houses(st, B, p), buried(B, ground, p),
                                        under_the_ground(g, ground, area, p), blank_fronts(W, p, covered))
    r.at_most("Z1", f"roads, tracks and paths {p['air_clear_m']} m or more clear of the ground on nothing, for {p['air_least_m']} m or more", len(air), 0, air)
    r.at_most("Z2", "houses a viaduct's deck runs through", len(through), 0, through)
    r.at_most("Z3", "walls that face into their own house", len(turned), 0, turned)
    r.info("Z4", "houses sunk in the ground or a rock on most sides", len(sunk))
    r.info("Z5", "ground ways under the terrain", len(under))
    r.at_most("Z6", "large street fronts with no opening and no reason for it", len(blank), 0, blank)
    over = bare_over_a_neighbour(W, params()["facades"], terrain)
    r.at_most("Z7", "long shared walls bare over a lower house, with no reason for it", len(over), 0, over)
    review = [x for k in (air, through, turned, sunk, under, blank, over) for x in sorted(k, key=lambda x: -x["size"])]
    ctx.write_json("review.json", review)
    return r.result()
