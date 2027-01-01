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
RED, RED2, VENT, STRIP, GLAZING, SLATE = (190, 38, 52), (150, 28, 42), (58, 62, 74), (214, 220, 206), (168, 190, 196), (104, 110, 118)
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


def great_doors(S, u, n, at, s0, L, z, high):
    """The heavy hangar's front as the state's wall photo has it (2023): red, two doors side by side under a red band, in
    each a diamond of six upright strips of light, and dark louvres along the foot."""
    for k in range(2):
        W = L / 2 - 3.0
        m = n * at + u * (s0 + L * (0.25 + 0.5 * k))
        S.box(m + n * (0.25 + 0.35 * k), u, (W, 0.5 + 0.1 * k), z, z + high * 0.75, RED)
        f = m + n * (0.52 + 0.4 * k)
        for q in (-1, 1):
            S.box(f + q * u * W * 0.28 + n * 0.05, u, (W * 0.4, 0.1), z + 0.3, z + 3.2, VENT)
            S.glow = True
            for off, half in ((2.4, 8.8), (5.5, 6.4), (8.6, 3.9)):
                S.box(f + q * u * off + n * 0.05, u, (1.5, 0.1), z + high * 0.465 - half, z + high * 0.465 + half, STRIP)
            S.glow = False
    S.box(n * (at + 0.6) + u * (s0 + L / 2), u, (L, 1.2), z + high * 0.75, z + high * 0.75 + 0.6, RED2, bottom=True)
    return 2


def panes(S, ring, u, n, at, lo, col, wide=2.6):
    """Upright sheets of pale glazing on a wall of any outline, from a height up to 1 m under its edge."""
    P = np.asarray(ring, float)
    face = Polygon(np.column_stack([P[:, :2] @ u, P[:, 2]])).buffer(0).buffer(-1.0, join_style="mitre")
    s0, z0, s1, z1 = face.bounds if not face.is_empty else (0, 0, 0, 0)
    S.glow = True
    for s in np.arange(s0, s1 - 0.5, wide):
        for a in range(int(max(z0, lo)), int(z1) + 1, 6):
            for p in polygons(face.intersection(box(s, max(a, lo), min(s + wide - 0.3, s1), a + 5.6))):
                if p.area > 0.5:
                    upright(S, [(*(u * x + n * (at + 0.08)), y) for x, y in shapely.geometry.polygon.orient(p).exterior.coords], col)
    S.glow = False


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


def great_front(b, base, apron):
    """The wall a heavy hangar has its doors in: over 100 m long, from the ground to over 20 m, the foremost of those that look on an apron."""
    best = None
    for w in b["walls"]:
        P = np.asarray(w["ring"], float)
        c, m = np.cross(P - P[0], np.roll(P, -1, 0) - P[0]).sum(0)[:2], P[:, :2].mean(0)
        if P[:, 2].min() > base + 5 or P[:, 2].max() < base + 20 or np.hypot(*np.ptp(P[:, :2], 0)) < 100:
            continue
        n = c / np.hypot(*c)
        if LineString([m + n, m + n * PLANE_M]).intersects(apron) and (best is None or (m - b["centre"][:2]) @ n > best[0]):
            best = (m - b["centre"][:2]) @ n, w
    return best and best[1]


def block(J, g, high):
    """A hall the official model has not yet: its mapped outline, straight walls and a flat roof. As one of the scene's buildings, and its roof's triangles."""
    g = shapely.geometry.polygon.orient(g.simplify(0.4))
    at = np.asarray(g.exterior.coords)
    z = float(np.median(J.ground.at(at)))
    low = float(np.min(J.ground.at(at))) - 0.5
    walls = [{"ring": [(*a, low), (*b, low), (*b, z + high), (*a, z + high), (*a, low)]} for a, b in zip(at[:-1], at[1:]) if np.hypot(*(b - a)) > 0.3]
    q = shapely.get_coordinates(shapely.get_parts(shapely.constrained_delaunay_triangles(g))).reshape(-1, 4, 2)[:, :3]
    d, e = q[:, 1] - q[:, 0], q[:, 2] - q[:, 0]
    back = d[:, 0] * e[:, 1] - d[:, 1] * e[:, 0] < 0
    q[back] = q[back][:, ::-1]
    return {"centre": [g.centroid.x, g.centroid.y], "ground_z": z, "height": high, "walls": walls}, np.dstack([q, np.full(q.shape[:2], z + high)])


def hall(J, b, own, apron, yard, cargo, name, said):
    S, heavy = J.shapes, b["height"] >= LOW
    S.thing(b["centre"][:2])
    J.far.thing(b["centre"][:2])
    base = float(b["ground_z"])
    N = np.cross(own[:, 1] - own[:, 0], own[:, 2] - own[:, 0])
    flat = np.abs(N[:, 2]) > 0.25 * np.maximum(np.linalg.norm(N, axis=1), 1e-9)
    for X in (S, J.far):
        X.tri(own[flat], SLATE if heavy else ROOF)
        X.tri(own[~flat], GLAZING if heavy else RIB)
    best, signs = None, next(((w, c) for k, w, c in SIGNS if k in name.lower()), None)
    front = great_front(b, base, apron) if heavy else None
    for w in b["walls"]:
        col = CARGO if cargo else WALL
        col = RED if w is front else col
        got = upright(S, w["ring"], col)
        upright(J.far, w["ring"], col)
        if not got:
            continue
        u, n, s0, s1, at, z0, z1 = got
        L, a, high = s1 - s0, u * s0 + n * at, z1 - z0
        if heavy and z1 > base + 20:
            if col == RED:
                z = float(np.median(J.ground.at(np.array([a + u * L * f + n * 1.5 for f in (0.2, 0.5, 0.8)]))))
                said["great doors"] += great_doors(S, u, n, at, s0, L, z, z1 - z)
            else:
                panes(S, w["ring"], u, n, at, max(z0, base + 11.0), GLAZING)
            continue
        if z0 > base + 2.5:                                                                     # (it stands on a roof)
            lights_in(S, a, u, n, L, z0, high, 9.0)
            continue
        m = a + u * L / 2
        ahead = LineString([m + n * 1.0, m + n * PLANE_M])
        z = float(np.median(J.ground.at(np.array([a + u * L * f + n * 1.5 for f in (0.2, 0.5, 0.8)]))))
        high = z1 - z
        S.box(m + n * 0.05, u, (L, 0.1), z - 0.5, z + 0.9, CONCRETE)
        to_apron, to_yard = ahead.intersects(apron), LineString([m + n, m + n * YARD_M]).intersects(yard)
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
        elif f.area > LEAST_M2 and (J.buildings[j]["height"] < LOW or what == "hangar") and what in ("hangar", "warehouse", "industrial", "yes", "commercial") and what != "office" and "energy" not in name.lower():
            chosen[j] = ("cargo" if "cargo" in name.lower() or what == "warehouse" else "hall", name)
    masts = [g.centroid for _, t, g in of(lambda t: t.get("aeroway") == "tower" or t.get("man_made") == "tower" and t.get("tower:type") in ("radar", "airport_control")) if near.intersects(g)]
    for j, f in enumerate(foot):
        if f is not None and any(f.intersects(p) for p in masts) and J.buildings[j]["height"] > 20:
            chosen[j] = ("tower", "")
    stands = shapely.STRtree([f for f in foot if f is not None])
    new = [(p, float(t.get("height", "18").split()[0]), t.get("name", "")) for t, g in mapped if "hangar" in (t.get("building"), t.get("aeroway")) for p in polygons(g)
           if p.area > LEAST_M2 and J.outline.contains(p.centroid) and not any(stands.geometries[i].intersection(p).area > 0.1 * p.area for i in stands.query(p, "intersects"))]
    if not chosen and not new:
        J.said["airport_halls"] = {}
        return
    zone = box(*shapely.union_all([foot[j] for j in chosen]).bounds).buffer(5) if chosen else Polygon()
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
            hall(J, J.buildings[j], own[j], apron, yard, kind == "cargo", name, said)
    for g, high, name in new:
        hall(J, *block(J, g, high), apron, yard, False, name, said)
        said["newer than the model"] += 1
    J.said["airport_halls"] = dict(said)
