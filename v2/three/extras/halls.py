"""An airport's big halls, its tower and its walkway (spec: v2/docs/specs/extras.md rule 15). The walls and roofs are the official model's; what is on them
is told by what they look on: doors for planes towards an apron, docks for lorries towards a yard. Colours are those of the state's wall photos."""
from __future__ import annotations

from collections import Counter

import numpy as np
import shapely
from shapely.geometry import LineString, Point, Polygon, box

from v2.three.extras.kit import board, text_width
from v2.three.extras.shapes import polygons, rect

LEAST_M2, LOW = 1400.0, 31.0
WALL, ROOF, RIB, DOOR, DOOR2, SLIT, DOCK, RUBBER, LEVEL = (222, 226, 230), (204, 210, 212), (184, 190, 194), (140, 166, 190), (164, 186, 206), (74, 112, 148), (222, 224, 222), (52, 56, 64), (232, 190, 60)
CARGO, TEAL, CONCRETE, LIGHTS, BASE, WHITE = (206, 212, 216), (66, 140, 172), (176, 176, 170), (150, 200, 214), (44, 96, 172), (244, 245, 242)
CAB, DARK, STEEL, TUBE = (40, 92, 100), (58, 74, 92), (186, 194, 198), (204, 210, 210)
PLANE_M, YARD_M = 32.0, 26.0
SIGNS = (("luxair hangar", "LUXAIR", (0, 150, 190)), ("kühne", "KUEHNE+NAGEL", (0, 62, 120)), ("luxcargo", "LUXCARGO", (0, 84, 150)), ("rescue", "AIR RESCUE", (206, 46, 44)),
         ("catering", "LUXAIR CATERING", (0, 150, 190)), ("freeport", "FREEPORT", (60, 64, 70)))


def upright(S, ring, col, cls="structure"):
    """An upright wall of any outline, seen from outside (the side its ring runs round to the left from)."""
    P = np.asarray(ring, float)
    P = P[:-1] if np.allclose(P[0], P[-1]) else P
    n = np.cross(P - P[0], np.roll(P, -1, 0) - P[0]).sum(0)
    if np.hypot(*n[:2]) < 1e-6:
        return None
    n = n[:2] / np.hypot(*n[:2])
    u = np.array([-n[1], n[0]])
    s = P[:, :2] @ u
    at = P[0, :2] @ n
    for p in polygons(Polygon(np.column_stack([s, P[:, 2]])).buffer(0)):
        t = shapely.get_parts(shapely.constrained_delaunay_triangles(p))
        q = shapely.get_coordinates(t).reshape(-1, 4, 2)[:, :3]
        d, e = q[:, 1] - q[:, 0], q[:, 2] - q[:, 0]
        q[d[:, 0] * e[:, 1] - d[:, 1] * e[:, 0] < 0] = q[d[:, 0] * e[:, 1] - d[:, 1] * e[:, 0] < 0][:, ::-1]
        S.tri(np.dstack([q[..., :1] * u[0] + at * n[0], q[..., :1] * u[1] + at * n[1], q[..., 1:]]), col, cls)
    return u, n, s.min(), s.max(), at, P[:, 2].min(), P[:, 2].max()


def planes_doors(S, a, u, n, L, z, high):
    """Sliding doors nearly as wide as the wall, in leaves of 6 m, with a strip of light in each."""
    W = L * 0.9 if L < 90 else L * 0.94
    H = min(high * 0.82, 15.0)
    k = max(int(W // 6.5), 2)
    for i in range(k):
        m = a + u * ((L - W) / 2 + W * (i + 0.5) / k)
        S.box(m + n * (0.18 + 0.14 * (i % 2)), u, (W / k - 0.1, 0.3), z, z + H, DOOR if i % 2 else DOOR2)
        S.glow = True
        S.box(m + n * (0.36 + 0.14 * (i % 2)), u, (W / k - 1.5, 0.06), z + H * 0.62, z + H * 0.78, SLIT)
        S.glow = False
    S.box(a + u * L / 2 + n * 0.5, u, (W + 1.5, 1.0), z + H, z + H + 0.7, RIB, bottom=True)
    return k


def lorry_docks(S, a, u, n, L, z, high):
    """A row of docks: a door, its rubber frame, a yellow-edged leveller; a roof over them all."""
    k = max(int((L - 3) // 5.2), 1)
    for i in range(k):
        m = a + u * (L * (i + 0.5) / k)
        S.box(m + n * 0.25, u, (3.5, 0.5), z + 1.0, z + 4.9, RUBBER, bottom=True)
        S.box(m + n * 0.53, u, (2.7, 0.06), z + 1.25, z + 4.3, DOCK if i % 4 else (120, 130, 140))
        S.box(m + n * 0.45, u, (2.8, 0.9), z + 0.6, z + 1.2, LEVEL)
    if high > 7:
        S.box(a + u * L / 2 + n * 1.5, u, (L, 3.0), z + 5.6, z + 5.95, TEAL, bottom=True)
    return k


def lights_in(S, a, u, n, L, z, high, step=6.0):
    """A band of windows under the eaves."""
    if L < 5 or high < 4:
        return
    S.glow = True
    for i in range(max(int(L // step), 1)):
        m = a + u * (L * (i + 0.5) / max(int(L // step), 1))
        S.box(m + n * 0.06, u, (min(step * 0.72, L * 0.8), 0.12), z + high * 0.66, z + high * 0.66 + min(1.5, high * 0.2), SLIT)
    S.glow = False


def hall(J, j, own, apron, yard, cargo, name, said):
    S, b = J.shapes, J.buildings[j]
    S.thing(b["centre"][:2])
    J.far.thing(b["centre"][:2])
    base = float(b["ground_z"])
    N = np.cross(own[:, 1] - own[:, 0], own[:, 2] - own[:, 0])
    flat = np.abs(N[:, 2]) > 0.25 * np.maximum(np.linalg.norm(N, axis=1), 1e-9)
    for X in (S, J.far):
        X.tri(own[flat], ROOF)
        X.tri(own[~flat], RIB)
    best, signs = None, next(((w, c) for k, w, c in SIGNS if k in name.lower()), None)
    for w in b["walls"]:
        col = CARGO if cargo else WALL
        got = upright(S, w["ring"], col)
        upright(J.far, w["ring"], col)
        if not got:
            continue
        u, n, s0, s1, at, z0, z1 = got
        L, a, high = s1 - s0, u * s0 + n * at, z1 - z0
        if z0 > base + 2.5:                                                                     # (it stands on a roof)
            lights_in(S, a, u, n, L, z0, high, 9.0)
            continue
        m = a + u * L / 2
        front = LineString([m + n * 1.0, m + n * PLANE_M])
        z = float(np.median(J.ground.at(np.array([a + u * L * f + n * 1.5 for f in (0.2, 0.5, 0.8)]))))
        high = z1 - z
        S.box(m + n * 0.05, u, (L, 0.1), z - 0.5, z + 0.9, CONCRETE)
        to_apron, to_yard = front.intersects(apron), LineString([m + n, m + n * YARD_M]).intersects(yard)
        if to_apron and L > 24 and high > 6 and not cargo:
            said["hangar doors"] += planes_doors(S, a, u, n, L, z, high)
        elif (to_yard or to_apron) and L > 14 and high > 5:
            k = lorry_docks(S, a, u, n, L, z, high)
            said["docks"] += k
            J.docks += [(a + u * (L * (i + 0.5) / k), u, n, z, bool(to_apron), cargo) for i in range(k)]
            lights_in(S, a, u, n, L, z, high, 10.4)
        else:
            lights_in(S, a, u, n, L, z, high)
        if L > 20 and high > 8 and (best is None or (to_apron, L) > best[0]):
            best = (to_apron, L), m, u, n, z + high
    if signs and best:
        _, m, u, n, top = best
        h = min(2.6, 0.5 * best[0][1] * 7 / (text_width(signs[0], 7.0) + 8))
        board(S, signs[0], m + n * 0.4, u, top - h * 1.9, h, signs[1], WHITE, n)
        said["signs"] += 1
    said["halls"] += 1


def control_tower(J, j):
    """A white shaft, wider at its head, where the controllers sit behind slanting glass; offices at its foot."""
    S, b = J.shapes, J.buildings[j]
    f = polygons(shapely.union_all([Polygon(p[0]) for p in b["footprint"]]))
    top = max(z for r in b["walls"] for *_, z in r["ring"])
    high = [r["ring"] for r in b["walls"] if max(p[2] for p in r["ring"]) > top - 3]
    at = np.mean([np.mean(np.asarray(r)[:-1, :2], 0) for r in high], 0)
    R = float(np.median([np.hypot(*(np.asarray(r)[:-1, :2].mean(0) - at)) for r in high]))
    z = float(b["ground_z"])
    head = rect(at, (1, 0), 2.1 * R, 2.1 * R)
    for X in (S, J.far):
        X.thing(at)
        X.round(at, [(z, R * 0.62), (top - 12.5, R * 0.56), (top - 10.5, R * 1.02), (top - 6.2, R * 1.02)], WHITE, 16)
        X.round(at, [(top - 6.2, R * 1.12), (top - 5.4, R * 1.12)], TUBE, 8, np.pi / 8)
        X.glow = True
        X.round(at, [(top - 5.4, R * 0.84), (top - 1.7, R * 1.06)], CAB, 8, np.pi / 8)
        X.glow = False
        X.round(at, [(top - 1.7, R * 1.16), (top - 0.8, R * 1.16)], WHITE, 8, np.pi / 8)
        X.round(at, [(top - 0.8, 0.16), (top + 7, 0.07)], (210, 60, 50), 6)
        for p in f:
            low = p.difference(Point(at).buffer(R * 0.7))
            for q in polygons(low):
                if q.area > 20:
                    far = not q.buffer(0.1).intersects(head)
                    X.prism(q, z - 0.5, z + (7.5 if far else 11.0), WHITE if far else BASE, (190, 194, 196))
    for k in range(8):
        t = np.pi / 8 + k * np.pi / 4
        d = np.array([np.cos(t), np.sin(t)])
        S.beam([*(at + d * R * 0.85), top - 5.4], [*(at + d * R * 1.07), top - 1.7], 0.3, 0.3, WHITE)
        S.glow = True
        m, v = at + np.array([np.cos(t + np.pi / 8), np.sin(t + np.pi / 8)]) * R * 0.95, np.array([-np.sin(t + np.pi / 8), np.cos(t + np.pi / 8)])
        for s in (-1, 1):
            S.box(m + v * s * R * 0.2, v, (1.3, 0.35 * R), top - 9.3, top - 7.9, SLIT)
        S.glow = False
    J.at.append(["public", "control tower", *(round(float(v), 1) for v in at), 0.0, -1.0])


def walkway(J, j, own):
    """A tube on stilts: metal above and below, a band of glass between."""
    S, b = J.shapes, J.buildings[j]
    foot = [Polygon(p[0], p[1:]) for p in b["footprint"]]
    top = float(np.median(own[..., 2]))
    S.thing(b["centre"][:2])
    k = 0
    for X in (S, J.far):
        X.thing(b["centre"][:2])
        X.tri(own, TUBE)
    for p in [p for f in foot for p in polygons(f)]:
        r = shapely.geometry.polygon.orient(p.simplify(0.3))
        c = np.asarray(r.exterior.coords)[:, :2]
        z = float(np.median(J.ground.at(c)))
        under = max(top - 4.6, z + 0.3)
        for X in (S, J.far):
            X.flat(r, under, DARK, up=False)
            X.sides(r, under, under + 1.0, TUBE)
            X.glow = True
            X.sides(r.buffer(-0.12, join_style="mitre"), under + 1.0, top - 1.2, LIGHTS if X is S else SLIT)
            X.glow = False
            X.sides(r, top - 1.2, top + 0.05, TUBE)
        for a, d in zip(c[:-1], c[1:]):
            L = np.hypot(*(d - a))
            for s in np.arange(1.5, L - 1, 3.0):
                q = a + (d - a) * s / L
                S.box(q, d - a, (0.14, 0.2), under + 1.0, top - 1.2, STEEL)
            for s in np.arange(4, L - 2, 12.0):
                q = a + (d - a) * s / L + np.array([-(d - a)[1], (d - a)[0]]) / L * 1.0
                g = float(J.ground.at(q)[0])
                if under - g > 1.5:
                    S.round(q, [(g - 0.3, 0.32), (under, 0.28)], WHITE, 8)
                    k += 1
    return k


def airport_halls(J):
    """Which of them: what stands by an apron, is large, and is not an office."""
    J.docks = []                                                                                # (place, along, outward, height, on the apron, a cargo centre's)
    of = lambda f: J.osm.where(f)                                                              # noqa: E731
    aprons = [g for _, t, g in of(lambda t: t.get("aeroway") == "apron") if g.area > 1]
    if not aprons:
        J.said["airport_halls"] = {}
        return
    apron, near = shapely.union_all(aprons), shapely.union_all(aprons).buffer(140)
    shapely.prepare(near)
    yard = shapely.union_all([g.buffer(4) for _, t, g in of(lambda t: t.get("highway") in ("service", "unclassified", "residential")) if g.geom_type == "LineString" and near.intersects(g)])
    mapped = [(t, g) for _, t, g in of(lambda t: "building" in t or t.get("aeroway") in ("hangar", "terminal")) if g.area > 100 and near.intersects(g)]
    tree = shapely.STRtree([g for _, g in mapped])
    foot, said, chosen = J.footprints(), Counter(), {}
    for j, f in enumerate(foot):
        if f is None or j in J.gone or not f.is_valid or f.area < 400 or not near.intersects(f):
            continue
        k = max(tree.query(f, "intersects"), key=lambda i: mapped[i][1].intersection(f).area, default=None)
        t = mapped[k][0] if k is not None and mapped[k][1].intersection(f).area > 0.3 * f.area else {}
        what, name = t.get("building", ""), t.get("name", "")
        if t.get("aeroway") == "terminal":
            chosen[j] = ("walkway", name)
        elif f.area > LEAST_M2 and J.buildings[j]["height"] < LOW and what in ("hangar", "warehouse", "industrial", "yes", "commercial") and what != "office" and "energy" not in name.lower():
            chosen[j] = ("cargo" if "cargo" in name.lower() or what == "warehouse" else "hall", name)
    masts = [g.centroid for _, t, g in of(lambda t: t.get("aeroway") == "tower" or t.get("man_made") == "tower" and t.get("tower:type") in ("radar", "airport_control")) if near.intersects(g)]
    for j, f in enumerate(foot):
        if f is not None and any(f.intersects(p) for p in masts) and J.buildings[j]["height"] > 20:
            chosen[j] = ("tower", "")
    if not chosen:
        J.said["airport_halls"] = {}
        return
    zone = box(*shapely.union_all([foot[j] for j in chosen]).bounds).buffer(5)
    own = J.roofs_of([b for b in J.W["blocks"] if b["f"].startswith("b_") and zone.intersects(box(b["o"][0] + b["lo"][0], b["o"][1] + b["lo"][1], b["o"][0] + b["hi"][0], b["o"][1] + b["hi"][1]))])
    for j, (kind, name) in chosen.items():
        if kind != "tower" and j not in own:
            continue
        J.gone.add(j)
        if kind == "tower":
            control_tower(J, j)
            said["tower"] += 1
        elif kind == "walkway":
            said["stilts"] += walkway(J, j, own[j])
            said["walkways"] += 1
        else:
            hall(J, j, own[j], apron, yard, kind == "cargo", name, said)
    J.said["airport_halls"] = dict(said)
