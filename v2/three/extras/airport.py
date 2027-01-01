"""The airport (spec: v2/docs/specs/extras.md rule 13): runway, taxiways, aprons and stands with their paint and lights. Where each is, and every
lamp, is OpenStreetMap's; the paint's sizes are those of ICAO Annex 14 for a runway this wide. No aircraft stands here that is not really there."""
from __future__ import annotations

from collections import Counter

import numpy as np
import shapely
import shapely.affinity
import shapely.ops
from shapely.geometry import LineString, Point, Polygon, box

from v2.three.extras.shapes import polygons, rect

ASPHALT, TAXI, APRON, STOP = (84, 92, 110), (112, 121, 140), (166, 175, 192), (98, 106, 124)        # (cooler than they look: the day's light is warm)
WHITE, YELLOW, GREY = (244, 243, 236), (250, 198, 48), (206, 210, 214)
LAMPS = {"rwe": (255, 244, 214), "rwc": (255, 250, 232), "tdz": (255, 250, 232), "als": (255, 246, 220), "txc": (84, 226, 128), "papi": (255, 90, 70)}
LAP = 0.15
GAP, ROAD_M = 11.0, 7.0          # aprons nearer than twice this are one; a road over an apron is this wide
CELL, FINEST, OFF = 12.0, 1.5, 0.08          # a surface follows the ground in squares of this (m), and in smaller ones where the ground is this far off a square's plane
# the strokes of the runway's numbers, in a field 3 wide and 9 high (m): upright bars and level bars
DIGITS = {"0": "abcdef", "6": "acdefg", "2": "abdeg", "4": "bcfg", "1": "bc", "3": "abcdg", "5": "acdfg", "7": "abc", "8": "abcdefg", "9": "abcdfg"}
BARS = {"a": (0, 8.2, 3, 9), "b": (2.2, 4.5, 3, 9), "c": (2.2, 0, 3, 4.5), "d": (0, 0, 3, 0.8), "e": (0, 0, 0.8, 4.5), "f": (0, 4.5, 0.8, 9), "g": (0, 4.1, 3, 4.9)}


def number(text):
    """The digits of a runway's end, side by side, read from before it: about 0, from y = 0 up."""
    w = len(text) * 3 + (len(text) - 1) * 2.0
    return shapely.union_all([shapely.affinity.translate(box(*BARS[k]), i * 5.0 - w / 2, 0) for i, c in enumerate(text) for k in DIGITS[c]])


def laid(shape, at, ahead):
    """A figure drawn about 0 with y ahead, put at a place on the ground."""
    u = np.asarray(ahead, float) / np.hypot(*ahead)
    return shapely.affinity.affine_transform(shape, [u[1], u[0], -u[0], u[1], at[0], at[1]])


def end_paint(wide, name):
    """What is painted at a runway's end, y ahead from its threshold: bars, its number, the aiming points, the touchdown zone."""
    n = {60: 16, 45: 12, 30: 8}.get(int(wide), 12) // 2
    bars = [box(s * (1.8 + 3.6 * i) - 0.9, 6, s * (1.8 + 3.6 * i) + 0.9, 36) for s in (-1, 1) for i in range(n)]
    aim = [box(s * 15 - 5, 400, s * 15 + 5, 460) for s in (-1, 1)]
    zone = [box(s * (10.5 + 3.3 * i) - 0.9, y, s * (10.5 + 3.3 * i) + 0.9, y + 22.5) for y, k in ((150, 3), (300, 3), (600, 2), (750, 2), (900, 1)) for s in (-1, 1) for i in range(k)]
    return shapely.union_all([*bars, *aim, *zone, shapely.affinity.scale(shapely.affinity.translate(number(name), 0, 48), 1.6, 1.6, origin=(0, 48))])


def squares(X, Y, ground, on=None):
    """Squares of CELL as x0, y0, x1, y1, each in four again while the ground in it lies off the plane of its corners; only those that touch `on`."""
    out, side = [], CELL
    while len(X):
        if on is not None:
            there = shapely.intersects(on, shapely.box(X - LAP, Y - LAP, X + side + LAP, Y + side + LAP))
            X, Y = X[there], Y[there]
            if not len(X):
                break
        k = np.linspace(0, 1, 7)
        U, V = (a.ravel() for a in np.meshgrid(k, k))
        z = ground(np.column_stack([(X[:, None] + U * side).ravel(), (Y[:, None] + V * side).ravel()])).reshape(len(X), -1)
        a, b, c, d = z[:, 0], z[:, 6], z[:, 42], z[:, 48]
        flat = (a[:, None] * (1 - U) + b[:, None] * U) * (1 - V) + (c[:, None] * (1 - U) + d[:, None] * U) * V
        fine = (np.abs(z - flat).max(1) < OFF) | (side <= FINEST)
        out.append(np.column_stack([X[fine], Y[fine], X[fine] + side, Y[fine] + side]))
        X, Y, side = X[~fine], Y[~fine], side / 2
        X, Y = np.concatenate([X, X + side, X, X + side]), np.concatenate([Y, Y, Y + side, Y + side])
    return np.concatenate(out).T if out else np.zeros((4, 0))


def sheet(S, g, J, col, bias):
    """A surface over the ground, in squares that follow it."""
    S.bias = bias
    for p in polygons(g):
        x0, y0, x1, y1 = p.bounds
        xs, ys = np.arange(np.floor(x0 / CELL), np.ceil(x1 / CELL)) * CELL, np.arange(np.floor(y0 / CELL), np.ceil(y1 / CELL)) * CELL
        X, Y = (a.ravel() for a in np.meshgrid(xs, ys))
        shapely.prepare(p)
        a, b, c, d = squares(X, Y, J.ground.at, p)
        q = shapely.box(a - LAP, b - LAP, c + LAP, d + LAP)          # (a large square's edge and the small ones' at it are not of one height)
        q = q[shapely.intersects(p, q)]
        whole = shapely.contains_properly(p, q)
        parts = np.concatenate([q[whole], shapely.intersection(q[~whole], p)])
        t = shapely.get_coordinates(shapely.get_parts(shapely.constrained_delaunay_triangles(parts))).reshape(-1, 4, 2)[:, :3]
        if not len(t):
            continue
        d, e = t[:, 1] - t[:, 0], t[:, 2] - t[:, 0]
        back = d[:, 0] * e[:, 1] - d[:, 1] * e[:, 0] < 0
        t[back] = t[back][:, ::-1]
        S.tri(np.dstack([t, J.ground.at(t.reshape(-1, 2)).reshape(-1, 3) + 0.12]), col, "road")   # (all at once: the ground is asked for 25,000 times otherwise)
    S.bias = 0.0


def airport(J):
    S, said = J.shapes, Counter()
    of = lambda k: J.osm.where(lambda t: t.get("aeroway") == k)                            # noqa: E731
    keep = J.outline.buffer(-0.5)
    runways = [(t, g) for _, t, g in of("runway") if g.geom_type == "LineString"]
    if not runways and not of("apron"):
        J.said["airport"] = {}
        return
    wide = lambda t, d: float(str(t.get("width", d)).split()[0])                           # noqa: E731
    run = shapely.union_all([g.buffer(wide(t, 45) / 2, cap_style="flat") for t, g in runways]) if runways else Polygon()
    more = shapely.union_all([g.buffer(30, cap_style="flat") for _, t, g in of("stopway") if g.geom_type == "LineString"]) if of("stopway") else Polygon()
    taxi_lines = [(t, g) for _, t, g in of("taxiway") if g.geom_type == "LineString"]
    taxi = shapely.union_all([g.buffer(wide(t, 23) / 2, join_style="round") for t, g in taxi_lines]) if taxi_lines else Polygon()
    apron = shapely.union_all([g for _, _, g in of("apron") if g.area > 1])
    apron = apron.buffer(GAP, join_style="mitre").buffer(-GAP, join_style="mitre").union(apron)          # (mapped in pieces, with its roads between them)
    solid = shapely.union_all([f for j, f in enumerate(J.footprints()) if f is not None and f.intersects(apron.buffer(5))] or [Polygon()])
    taxi, apron = taxi.difference(run).difference(solid), apron.difference(shapely.union_all([taxi, run])).difference(solid)
    for g, col, kind in ((apron, APRON, "apron"), (taxi, TAXI, "taxiways"), (more.difference(run), STOP, "stopways"), (run, ASPHALT, "runway")):
        g = g.intersection(keep)
        if g.area > 1:
            for X in (S, J.far):
                X.thing(layer="transport")
                sheet(X, g, J, col, 0.25)
            said[f"{kind} m2"] = int(g.area)
    paint, yellow = [], []
    roads = [g for _, t, g in J.osm.where(lambda t: t.get("highway") in ("service", "unclassified", "track")) if g.geom_type == "LineString" and g.intersects(apron)]
    if roads:
        r = shapely.union_all([g.buffer(ROAD_M / 2) for g in roads])
        paint.append(r.boundary.buffer(0.12).intersection(apron.buffer(-1)))
        said["roads over aprons"] = len(roads)
    for t, g in runways:
        w, L = wide(t, 45), g.length
        ends = t.get("ref", "").split("/")
        for k, line in enumerate((g, g.reverse())):
            c = np.asarray(line.coords)[:, :2]
            ahead = c[min(len(c) - 1, 3)] - c[0]
            # a runway's number is the way it is flown, in tens of degrees: the end it belongs to is told by that
            way = np.degrees(np.arctan2(*ahead)) % 360 / 10
            name = min(ends, key=lambda r: abs((int(r[:2]) - way + 18) % 36 - 18)) if all(r[:2].isdigit() for r in ends) else ""
            paint.append(laid(end_paint(w, name[:2]), c[0], ahead))
        d = 110.0
        while d + 30 < L - 110:
            paint.append(shapely.ops.substring(g, d, d + 30).buffer(0.45, cap_style="flat"))
            d += 50
        paint += [g.buffer(w / 2 - 1).difference(g.buffer(w / 2 - 1.9)).intersection(run)]
    for t, g in taxi_lines:
        yellow.append(g.difference(run.buffer(-w / 2 + 3) if runways else Polygon()).buffer(0.22))
    for _, t, g in of("parking_position"):
        if g.geom_type == "LineString":
            yellow.append(g.buffer(0.2))
            p = np.asarray(g.coords)[:, :2]
            yellow.append(rect(p[-1], [-(p[-1] - p[-2])[1], (p[-1] - p[-2])[0]], 5.0, 0.4))
            said["stands"] += 1
    for _, t, g in of("holding_position"):
        near = min(taxi_lines, key=lambda q: q[1].distance(g), default=None)
        if near and near[1].distance(g) < 5:
            s = near[1].project(g)
            a, b = (np.asarray(near[1].interpolate(v).coords)[0] for v in (max(s - 2, 0), min(s + 2, near[1].length)))
            u, m = (b - a) / max(np.hypot(*(b - a)), 1e-6), np.asarray(g.coords)[0][:2]
            yellow += [rect(m + u * k, [-u[1], u[0]], wide(near[0], 23) - 2, 0.35) for k in (0, 0.8, 1.6)]
            said["lines to hold at"] += 1
    for g, col in ((paint, WHITE), (yellow, YELLOW)):
        if g:
            S.thing(layer="transport")
            sheet(S, shapely.union_all(g).intersection(keep).difference(solid), J, col, 0.4)
    for _, t, g in of("navigationaid"):
        kind, p = t.get("navigationaid"), np.asarray(g.centroid.coords)[0]
        if kind in LAMPS and keep.contains(Point(p)):
            z = float(J.ground.at(p)[0])
            S.thing(p, layer="structures")
            S.glow = True
            col = LAMPS["papi"] if t.get("light:colour") == "red" else LAMPS[kind]
            high = 1.2 if kind in ("als", "papi") and not run.buffer(2).contains(Point(p)) else 0.28
            S.box(p, (1, 0), (0.55, 0.55), z, z + high, col)
            S.glow = False
            said["lamps"] += 1
    for _, t, g in of("jet_bridge"):
        if g.geom_type != "LineString":
            g = LineString(np.asarray(g.minimum_rotated_rectangle.exterior.coords)[[0, 2]])
        if keep.contains(g):
            p = np.asarray(g.coords)[:, :2]
            z = float(J.ground.at(p[-1:])[0])
            S.thing(p[0])
            for a, b in zip(p[:-1], p[1:]):
                S.beam([*a, z + 5.2], [*b, z + 5.2], 3.0, 2.8, GREY)
                S.beam([*a, z + 5.5], [*b, z + 5.5], 3.1, 1.0, (70, 104, 142))
            S.box(p[-1], p[-1] - p[-2], (5.0, 4.4), z + 3.4, z + 7.0, GREY, top=(228, 230, 232), bottom=True)
            S.box(p[-1] - (p[-1] - p[-2]) / np.hypot(*(p[-1] - p[-2])) * 4, p[-1] - p[-2], (0.9, 2.6), z, z + 3.9, (88, 94, 104))
            said["jet bridges"] += 1
    for _, t, g in of("windsock"):
        p = np.asarray(g.centroid.coords)[0]
        if keep.contains(Point(p)):
            z = float(J.ground.at(p)[0])
            S.thing(p)
            S.round(p, [(z, 0.12), (z + 6, 0.08)], GREY, 6)
            for k in range(5):
                S.beam([p[0] + k * 0.7, p[1] + k * 0.2, z + 5.8 - k * 0.12], [p[0] + (k + 1) * 0.7, p[1] + (k + 1) * 0.2, z + 5.68 - k * 0.12], 0.9 - 0.12 * k, 0.9 - 0.12 * k, (238, 96, 40) if k % 2 == 0 else WHITE)
            said["windsocks"] += 1
    for _, t, g in of("terminal"):
        if t.get("name") and keep.contains(g.centroid):
            J.at.append(["public", t["name"], *(round(float(v), 1) for v in np.asarray(g.centroid.coords)[0]), 0.0, -1.0])
    J.said["airport"] = dict(said)
