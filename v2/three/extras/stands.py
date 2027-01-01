"""Life on the aprons (spec: v2/docs/specs/extras.md rule 16): planes parked on mapped stands, what serves them, containers, and lorries at the docks.
They are scenery: which stand is taken, and by what, is not known. The planes' shapes are the live ones' (planes.py)."""
from __future__ import annotations


from collections import Counter

import numpy as np
import shapely
import shapely.affinity
from shapely.geometry import Polygon

from v2.three.extras import planes
from v2.three.extras.kit import vehicle
from v2.three.extras.shapes import rect

YELLOW, WHITE, TYRE, STEEL, BLUE, ORANGE = (246, 196, 44), (242, 242, 238), (44, 46, 52), (168, 176, 184), (40, 92, 170), (238, 128, 40)
BOXES = ((198, 204, 210), (182, 190, 198), (214, 216, 214), (60, 104, 166), (222, 226, 228), (206, 170, 92))
TRAILERS = ((240, 240, 236), (236, 238, 240), (30, 84, 156), (214, 60, 50), (246, 196, 44), (70, 130, 90), (232, 234, 236))
CABS = ((236, 238, 240), (30, 84, 156), (206, 46, 44), (52, 58, 70), (40, 120, 90))
TAKEN = {"cargo": 0.72, "gate": 0.62, "other": 0.5}
CLEAR_M, REACH_M2 = 3.0, 14.0
BIZ = ((236, 238, 240), (52, 74, 116))


def business(col=BIZ[1]):
    """A small jet: its engines at the tail, its tailplane on top of the fin."""
    H, L, r = planes.Hull(), 19.0, 1.05
    h = L / 2
    H.loft([(h, 0.1, 0.12, 0.1, -0.25), (h - 1.4, r * 0.62, r * 0.6, r * 0.62, -0.15), (h - 3.2, r, r, r, 0), (h - 12, r, r, r, 0), (-h, 0.2, 0.25, 0.15, 0.55)], planes.skin(L, 2.6))
    planes.cabin(H, h - 10.5, h - 4.4, r * 0.98)
    H.wing(1.2, r * 0.7, -0.55, 4.6, 1.3, 8.4, 27, 4, 0.3, planes.WING)
    for s in (1, -1):
        H.engine(-4.6, s * 1.75, 0.45, 3.4, 0.52, col)
    H.wing(-h + 4.6, 0.0, 0.5, 3.6, 2.2, 2.9, 45, 0, 0.25, col, up=True)
    H.wing(-h + 2.0, 0.0, 3.35, 1.9, 1.0, 3.2, 28, 0, 0.18, planes.WING)
    return H, L, 18.2


# kind: how high its middle stands, and its gear: (x, y) of each leg
GEAR = {"b748": (5.35, [(27, 0), (-1, 5.5), (-1, -5.5), (-5, 2), (-5, -2)]), "b738": (3.5, [(15, 0), (-1.5, 2.9), (-1.5, -2.9)]), "e295": (3.6, [(16, 0), (-1.5, 2.9), (-1.5, -2.9)]),
        "dh8d": (2.55, [(13, 0), (0.5, 4.1), (0.5, -4.1)]), "wide": (5.2, [(25, 0), (-3, 5.3), (-3, -5.3)]), "biz": (1.95, [(7.5, 0), (-1.4, 1.7), (-1.4, -1.7)])}
MIX = {"cargo": [("plane_b748_cargolux", 0.86), ("plane_b748", 0.14)],
       "gate": [("plane_b738_luxair", 0.34), ("plane_e295_luxair", 0.16), ("plane_dh8d_luxair", 0.2), ("plane_b738", 0.2), ("plane_e295", 0.1)],
       "other": [("biz", 0.72), ("plane_dh8d_luxair", 0.16), ("plane_b738_luxair", 0.12)]}
SMALLER = ("plane_b738", "plane_dh8d_luxair", "biz")
_made = {}


def model(kind):
    """Its faces (n, 3, 3), their colours, and its outline on the ground, about its middle with x ahead."""
    if kind not in _made:
        H, L, span = business() if kind == "biz" else planes.KINDS[kind]()
        R = np.array(H.rows, float).reshape(-1, 3, 10)
        R = R[~np.isin(R[:, 0, 9].astype(int), [planes.CLASSES["head"], planes.CLASSES["tail"]])]                                      # (its lamps are off)
        V, N = R[..., :3], R[:, 0, 3:6]
        turned = (np.cross(V[:, 1] - V[:, 0], V[:, 2] - V[:, 0]) * N).sum(1) < 0
        V[turned] = V[turned][:, ::-1]
        flat = V[..., :2]
        a, b = flat[:, 1] - flat[:, 0], flat[:, 2] - flat[:, 0]
        area = np.abs(a[:, 0] * b[:, 1] - a[:, 1] * b[:, 0])
        _made[kind] = V, R[:, 0, 6:9] * 255, shapely.union_all(shapely.polygons(flat[area > 1e-3]).tolist()).buffer(0.1), L
    return _made[kind]


def laid(g, at, u):
    return shapely.affinity.affine_transform(g, [u[0], -u[1], u[1], u[0], at[0], at[1]])


def parked(S, kind, at, u, z):
    V, col, _, _ = model(kind)
    v = np.array([-u[1], u[0]])
    high, gear = GEAR[kind.split("_")[1] if "_" in kind else kind]
    P = np.dstack([at[0] + V[..., 0] * u[0] + V[..., 1] * v[0], at[1] + V[..., 0] * u[1] + V[..., 1] * v[1], z + high + V[..., 2]])
    for c in np.unique(col, axis=0):
        S.tri(P[(col == c).all(1)], c)
    for x, y in gear:
        p = at + u * x + v * y
        r = 0.55 if high > 4 else 0.38
        S.box(p, u, (0.3, 0.3), z + r, z + high - 0.6, STEEL)
        for s in (-1, 1):
            S.box(p + v * s * 0.34, u, (2 * r, 0.3), z, z + 2 * r, TYRE)


def container(S, at, u, z, k, high=1.65):
    """An aeroplane's container (or a pallet under its net), on the ground or on a dolly."""
    S.box(at, u, (3.1, 2.3), z, z + 0.14, STEEL)
    S.box(at, u, (2.95, 2.15), z + 0.14, z + high, BOXES[k % len(BOXES)])


def service(S, kind, at, u, z, rng, free, cargo):
    """What stands round a plane: a tug at its nose, a loader and dollies at its side, a tanker under its wing, stairs at its door."""
    _, _, _, L = model(kind)
    v, n = np.array([-u[1], u[0]]), 0

    def put(p, way, size, draw):
        nonlocal n
        g = rect(p, way, size[0] + 0.6, size[1] + 0.6)
        if free(g):
            draw(p, way)
            n += 1
    small = kind == "biz"
    put(at + u * (L / 2 + 5.5), -u, (5.2, 2.4), lambda p, w: vehicle(S, p, w, z, (5.0, 2.3, 1.5), YELLOW))
    if small:
        return n
    side = 1 if rng.random() < 0.5 else -1
    r = {"plane_b748_cargolux": 3.3, "plane_b748": 3.3}.get(kind, 1.9)

    def loader(p, w):
        S.box(p, w, (8.0, 3.2), z + 0.4, z + 1.1, YELLOW, bottom=True)
        S.box(p + w * 2.0, w, (4.0, 3.0), z + (3.2 if cargo else 2.0), z + (3.6 if cargo else 2.3), STEEL, bottom=True)
        for a, b in ((0.3, 3.7), (3.7, 0.3)):
            S.beam([*(p + w * a), z + 1.1], [*(p + w * b), z + (3.2 if cargo else 2.0)], 2.6, 0.2, ORANGE)
        for a in (-3, 3):
            S.box(p + w * a, w, (1.0, 3.3), z, z + 0.8, TYRE)
    put(at + u * L * 0.24 + v * side * (r + 5.0), -v * side, (8.2, 3.4), loader)
    for k in range(4 if cargo else 3):                                                                    # dollies, one behind another
        q = at + u * (L * 0.24 - 5.0 - 4.2 * k) + v * side * (r + 13.5)
        put(q, u, (3.9, 2.6), lambda p, w, k=k: (S.box(p, w, (3.6, 2.4), z + 0.25, z + 0.55, STEEL, bottom=True), container(S, p, w, z + 0.55, int(rng.integers(6)))))
    put(at + u * (L * 0.24 + 0.2) + v * side * (r + 13.5), u, (3.6, 1.8), lambda p, w: vehicle(S, p, w, z, (3.2, 1.6, 1.7), WHITE))
    put(at - u * L * 0.1 - v * side * (L * 0.17 + 3), u, (11.5, 2.9), lambda p, w: tanker(S, p, w, z))
    if not cargo:
        def stairs(p, w):
            top = z + GEAR[kind.split("_")[1]][0] - 0.3
            S.beam([*(p - w * 3.2), z + 0.5], [*(p + w * 2.6), top], 1.7, 0.35, WHITE)
            S.box(p + w * 1.2, w, (3.4, 1.9), z + 0.3, z + 0.9, BLUE, bottom=True)
        put(at + u * (L / 2 - 6.5) - v * side * (r + 3.6), v * side, (6.6, 2.0), stairs)
    return n


def tanker(S, p, w, z):
    vehicle(S, p + w * 4.2, w, z, (2.6, 2.5, 2.6), WHITE, cab=0.9)
    S.box(p - w * 1.4, w, (8.0, 2.4), z + 0.7, z + 1.0, TYRE, bottom=True)
    S.beam([*(p - w * 5.2), z + 1.9], [*(p + w * 2.5), z + 1.9], 2.3, 1.7, (226, 230, 232))
    for a in (-4, -2.8, 1.4):
        S.box(p + w * a, w, (1.0, 2.5), z, z + 1.0, TYRE)


def lorry(S, m, n, z, k, cab=True, gap=0.9):
    """A trailer with its doors at a dock, and mostly its tractor."""
    u = np.asarray(n, float)
    c = m + u * (gap + 6.8)
    S.box(c, u, (13.6, 2.5), z + 1.15, z + 4.0, TRAILERS[k % len(TRAILERS)], bottom=True)
    S.box(c, u, (13.0, 1.0), z + 0.85, z + 1.15, TYRE, bottom=True)
    for a in (-4.6, -3.4, -2.2):
        S.box(c + u * a, u, (1.0, 2.5), z, z + 1.0, TYRE)
    if cab:
        vehicle(S, c + u * 8.4, u, z, (2.6, 2.5, 3.5), CABS[k % len(CABS)], cab=0.8)
        S.box(c + u * 5.6, u, (5.0, 1.1), z + 0.6, z + 1.0, TYRE, bottom=True)
        S.box(c + u * 4.6, u, (1.1, 2.5), z, z + 1.0, TYRE)
    else:
        S.box(c + u * 4.4, u, (0.3, 2.0), z, z + 1.15, STEEL)
    return rect(c + u * (1.6 if cab else 0), u, 17.4 if cab else 13.8, 2.6)


def apron_life(J):
    of = lambda k: J.osm.where(lambda t: t.get("aeroway") == k)                                # noqa: E731
    S, said, rng = J.shapes, Counter(), np.random.default_rng(1607)
    stands = [(t, g) for _, t, g in of("parking_position") if g.geom_type == "LineString" and J.outline.buffer(-35).contains(g)]
    docks = getattr(J, "docks", [])
    if not stands and not docks:
        J.said["apron_life"] = {}
        return
    foot = [f for j, f in enumerate(J.footprints()) if f is not None and f.area > 4]
    built = shapely.STRtree(foot)
    bridges = [g.buffer(2.4) for *_, g in of("jet_bridge")]
    cargo = shapely.union_all([shapely.Point(d[0]) for d in docks if d[5]] or [Polygon()])
    gates = shapely.union_all([g for *_, g in of("terminal")] or [Polygon()])
    ways = shapely.union_all([g.buffer(13) for _, t, g in of("taxiway") if g.geom_type == "LineString"] or [Polygon()])
    full, kinds = [], Counter()

    def free(g, clear=0.4, docked=False):
        """docked: a bridge may just reach it."""
        return (not any(g.distance(f) < clear for f in full) and not len(built.query(g, "dwithin", 0.5))
                and not any(g.intersects(b) and not (docked and g.intersection(b).area < REACH_M2) for b in bridges))
    todo = []
    for t, g in stands:
        p = np.asarray(g.coords)[:, :2]
        u = (p[-1] - p[-2]) / max(np.hypot(*(p[-1] - p[-2])), 1e-6)
        zone = "cargo" if not cargo.is_empty and cargo.distance(g) < 330 else "gate" if not gates.is_empty and gates.distance(g) < 260 else "other"
        todo.append((zone, t.get("ref", ""), p[-1], u, any(b.distance(shapely.Point(p[-1])) < 14 for b in bridges)))
    for zone, ref, nose, u, bridge in sorted(todo, key=lambda q: (q[0] != "cargo", not q[4], q[1])):
        if rng.random() > (0.85 if bridge else TAKEN[zone]):
            continue
        names, share = zip(*MIX[zone])
        first = names[int(rng.choice(len(names), p=share))]
        for kind in (first, *(k for k in SMALLER if zone != "cargo" and model(k)[3] < model(first)[3])):
            L = model(kind)[3]
            for back in (0, 2, 4, 6, 9, 12):
                at = nose - u * (L / 2 - min(0.16 * L, 5.0) + back)                               # (its nose wheel on the mark, or before it where a bridge is)
                g = laid(model(kind)[2], at, u)
                if fine := free(g, CLEAR_M, True) and g.intersection(ways).area < 0.02 * g.area:
                    break
            if fine:
                z = float(np.median(J.ground.at(np.array([at, at + u * L * 0.3, at - u * L * 0.2])))) + 0.05
                S.thing(at)
                parked(S, kind, at, u, z)
                J.far.thing(at)
                V, col, _, _ = model(kind)
                parked(J.far, kind, at, u, z)
                full.append(g)
                kinds[kind.replace("plane_", "")] += 1
                said["serving"] += service(S, kind, at, u, z, rng, lambda q: free(q, 0.3) and not full.append(q), zone == "cargo")
                break
    said["planes"] = sum(kinds.values())
    roads = shapely.union_all([g.buffer(5) for _, t, g in J.osm.where(lambda t: t.get("highway") in ("service", "unclassified", "tertiary", "secondary", "residential")) if g.geom_type == "LineString" and cargo.distance(g) < 120] or [Polygon()])
    for i, (m, u, n, z, airside, of_cargo) in enumerate(docks):
        if airside:                                                                               # stacks of containers, two rows, room between every sixth
            if of_cargo and i % 7 < 5:
                for row in (9.0, 12.6):
                    p = m + n * row
                    g = rect(p, u, 3.2, 2.4)
                    if rng.random() < 0.8 and J.outline.contains(g) and free(g, 0.2) and not g.intersects(roads):
                        S.thing(p)
                        g0 = float(J.ground.at(p)[0])
                        for k in range(1 + int(rng.random() < 0.35)):
                            container(S, p, u, g0 + 1.7 * k, int(rng.integers(6)))
                        full.append(g)
                        said["containers"] += 1
        elif rng.random() < 0.6:
            g = rect(m + n * 9.5, n, 18.0, 2.7)
            if J.outline.contains(g) and free(g, 0.2):
                S.thing(m)
                full.append(lorry(S, m, n, float(J.ground.at(m + n * 8)[0]), int(rng.integers(40)), rng.random() < 0.6))
                said["lorries"] += 1
    J.full = full
    J.said["apron_life"] = {**said, "kinds": dict(kinds)}



