"""Cars in the car parks (spec: v2/docs/specs/extras.md rule 17): in bays along the lanes the map has, in every open car park. How full one is goes by what it is
for, and by the hour: the viewer does that (v2/web/src/parked.ts); here each car gets its place, its colour and its turn to come."""
from __future__ import annotations

from collections import Counter

import numpy as np
import shapely
from shapely.geometry import Polygon

from v2.three.extras.shapes import rect

BAY_W, BAY_L, LANE, CAR = 2.6, 5.0, 2.85, (4.4, 1.85)
SHUT = ("underground", "multi-storey", "rooftop", "garage", "garage_boxes", "carport", "sheds")
HOME, DAY, MIXED, ALWAYS = range(4)
OF = {"residential": HOME, "commercial": DAY, "retail": DAY, "industrial": DAY, "education": DAY, "institutional": DAY, "religious": MIXED, "cemetery": MIXED}
LEAST_M2 = 24.0
# share of colours as on the road here: white, black, greys, blue, red and a few others
PAINT = np.array([(238, 238, 234), (44, 46, 52), (122, 128, 136), (178, 184, 190), (52, 84, 140), (178, 48, 44), (96, 112, 84), (206, 158, 74), (88, 60, 52)])
SHARE = np.array([0.22, 0.22, 0.19, 0.14, 0.11, 0.06, 0.02, 0.02, 0.02])


def rows(line, reach=LANE + BAY_L / 2):
    """Bays on both sides of a lane: middle, and the way a car stands (towards the lane)."""
    c = shapely.get_coordinates(line.simplify(0.6))
    for a, b in zip(c[:-1], c[1:]):
        L = np.hypot(*(b - a))
        if L < BAY_W * 2:
            continue
        u = (b - a) / L
        v = np.array([-u[1], u[0]])
        for s in (-1, 1):
            for k in range(int(L // BAY_W)):
                yield a + u * BAY_W * (k + 0.5) + v * s * reach, v * -s


def without_lanes(g):
    """A car park whose lanes are not mapped: rows with lanes between; a strip beside a street: one row."""
    r = np.asarray(g.minimum_rotated_rectangle.exterior.coords)
    a, b = r[1] - r[0], r[2] - r[1]
    if np.hypot(*a) < np.hypot(*b):
        a, b, r = b, -a, np.roll(r[:-1], -1, 0)
    L, W = np.hypot(*a), np.hypot(*b)
    u, v, o = a / L, b / W, r[0]
    if W < 3.6:                                                         # along the kerb
        for k in range(int(L // 5.9)):
            yield o + u * 5.9 * (k + 0.5) + v * W / 2, u
        return
    at = [W / 2] if W < 9 else []
    y = BAY_L / 2
    while W >= 9 and y < W - 1.5:
        at += [y, y + BAY_L + 2 * LANE]
        y += 2 * BAY_L + 2 * LANE
    for i, y in enumerate(at):
        for k in range(int(L // BAY_W)):
            yield o + u * BAY_W * (k + 0.5) + v * y, v * (1 if i % 2 == 0 else -1)


def beside(g, kerb):
    """Cars along a car park's own edge, however it bends: in line with it (kerb), or with their noses to it."""
    depth, pitch = (1.05, 5.9) if kerb else (BAY_L / 2 + 0.2, BAY_W)
    c = shapely.get_coordinates(shapely.geometry.polygon.orient(g).exterior.simplify(0.25))
    for a, b in zip(c[:-1], c[1:]):
        L = np.hypot(*(b - a))
        u = (b - a) / max(L, 1e-9)
        v = np.array([-u[1], u[0]])                                          # (inwards)
        for k in range(int(L // pitch)):
            yield a + u * (pitch * (k + 0.5) + (L % pitch) / 2) + v * depth, u if kerb else -v


def places(lots, lanes, roads, built, trunks):
    """Every car's place: (e, n, way x, way y, lot). lots: polygons; lanes: lines; roads: (line, half width); built: shapes; trunks: (n, 2).
    Of the ways to fill a car park the one that takes most cars is used; along its mapped lanes, unless that leaves it all but empty."""
    tree, out = shapely.STRtree(lanes), []
    rt, bt = shapely.STRtree([r for r, _ in roads]), shapely.STRtree(built)
    half = np.array([w for _, w in roads])
    tt = shapely.STRtree(shapely.points(trunks)) if len(trunks) else None

    def fitting(found, g, kerb=False):
        if not found:
            return np.zeros((0, 4)), np.zeros(0, object)
        p, w = np.array([q[0] for q in found]), np.array([q[1] for q in found])
        R = np.array([rect(a, b, *((4.7, 1.9) if kerb else (BAY_L - 0.5, BAY_W - 0.35))) for a, b in zip(p, w)])
        ok = shapely.contains_properly(g.buffer(0.25 if kerb else 0.45 if g.area > 200 else 0.9), R)
        ok[rt.query(R, "intersects")[0]] = False
        near, r = rt.query(R, "dwithin", 8.0)
        if len(near):
            ok[near[shapely.distance(R[near], np.array([x for x, _ in roads], object)[r]) < half[r] - (0.9 if kerb else 0)]] = False
        ok[bt.query(R, "dwithin", 0.25)[0]] = False
        if tt is not None:
            ok[tt.query(R, "dwithin", 0.3)[0]] = False
        k = np.flatnonzero(ok)
        if not len(k):
            return np.zeros((0, 4)), np.zeros(0, object)
        meets = {}
        for x, y in zip(*shapely.STRtree(R[k]).query(R[k], "intersects")):                        # of two bays in one place the earlier stays
            meets.setdefault(max(x, y), []).append(min(x, y))
        taken = np.ones(len(k), bool)
        for y in range(len(k)):
            taken[y] = not any(taken[x] for x in meets.get(y, ()) if x != y)
        k = k[taken]
        return np.column_stack([p[k], w[k]]), R[k]
    done = []
    for i, g in enumerate(lots):
        mine = [x for k in tree.query(g, "intersects") for x in shapely.get_parts(lanes[k].intersection(g)) if x.geom_type == "LineString" and x.length > 5]
        best = fitting([q for x in mine for q in rows(x)], g) if sum(x.length for x in mine) > 8 else (np.zeros((0, 4)), None)
        if len(best[0]) < g.area / 120:
            best = max([best, fitting(list(without_lanes(g)), g), fitting(list(beside(g, False)), g), fitting(list(beside(g, True)), g, True)], key=lambda q: len(q[0]))
        if len(best[0]):
            out.append(np.column_stack([best[0], np.full(len(best[0]), i)]))
            done.append(best[1])
    if not out:
        return np.zeros((0, 5))
    P, R = np.concatenate(out), np.concatenate(done)
    a, b = shapely.STRtree(R).query(R, "intersects")                                             # car parks drawn one over another
    drop = np.zeros(len(P), bool)
    drop[np.maximum(a, b)[(a != b) & (P[a, 4] != P[b, 4])]] = True
    return P[~drop]


def car_parks(J):
    of = J.land.where
    lots, tags = [], []
    for _, t, g in of(lambda t: t.get("amenity") == "parking" and t.get("parking", "surface") not in SHUT and t.get("location") != "underground" and "building" not in t):
        if g.area >= LEAST_M2 and not t.get("layer", "0").startswith("-") and J.outline.buffer(-1).contains(g):
            lots += [p for p in shapely.get_parts(g) if p.geom_type == "Polygon"]
            tags += [t] * (len(lots) - len(tags))
    if not lots:
        J.said["car_parks"], J.parked = {}, np.zeros((0, 7))
        return
    ways = [(t, g) for _, t, g in of(lambda t: "highway" in t and t["highway"] not in ("steps", "proposed", "construction", "corridor", "elevator", "platform") and t.get("area") != "yes" and t.get("tunnel", "no") == "no") if g.geom_type == "LineString"]
    lanes = [g for t, g in ways if t["highway"] == "service"]
    wide = lambda t: 0.9 if t["highway"] in ("footway", "path", "cycleway", "pedestrian", "track") else LANE - 0.15 if t["highway"] == "service" else 3.4                  # noqa: E731
    built = [f for j, f in enumerate(J.footprints()) if f is not None and f.area > 2 and j not in J.gone] + [g for g in getattr(J, "full", [])] + [g for g in getattr(J, "solid", [])]
    trees = J.trees()
    P = places(lots, lanes, [(g, wide(t)) for t, g in ways], built, trees[:, :2] if len(trees) else np.zeros((0, 2)))
    uses = [(OF[t["landuse"]], g) for _, t, g in of(lambda t: t.get("landuse") in OF) if g.area > 1]
    ut = shapely.STRtree([g for _, g in uses])
    field = shapely.union_all([g for _, _, g in of(lambda t: t.get("aeroway") == "terminal")] or [Polygon()])
    kind = []
    for t, g in zip(tags, lots):
        near = ut.query(g.representative_point(), "within")
        k = uses[min(near, key=lambda i: uses[i][1].area)][0] if len(near) else MIXED
        if not field.is_empty and field.distance(g) < 900 and (g.area > 1500 or t.get("fee") == "yes"):
            k = ALWAYS
        kind.append(k)
    rng = np.random.default_rng(1700)
    n = len(P)
    lot = P[:, 4].astype(int)
    back = rng.random(n) < 0.3                                                                        # some drove in backwards
    way = np.where(back[:, None], -1, 1) * P[:, 2:4]
    at = P[:, :2] + way * rng.uniform(-0.25, 0.25, (n, 1))
    z = J.ground.at(at)
    J.parked = np.column_stack([at, z, np.arctan2(way[:, 1], way[:, 0]) + rng.normal(0, 0.02, n), np.array(kind)[lot], rng.choice(len(PAINT), n, p=SHARE), rng.random(n)])
    J.parked = J.parked[np.lexsort((J.parked[:, 1] // 128, J.parked[:, 0] // 128))]
    big = {i for i, g in enumerate(lots) if g.area > 300}
    J.said["car_parks"] = {"car parks": len(lots), "bays": n, "over 300 m2": len(big), "of them with cars": len(big & set(lot.tolist())), "by use": dict(Counter(["home", "day", "mixed", "always"][int(k)] for k in np.array(kind)[lot]))}


def write(J, out):
    """parked.bin: a car in 12 bytes: e, n (decimetres from the first corner, unsigned 24 bit each), z (cm from the lowest, 16 bit), way (256ths of a turn),
    use and paint, when it comes (256ths), a spare byte; parked.json: where each file's corner is, and the colours."""
    P = getattr(J, "parked", np.zeros((0, 7)))
    from v2.three.bake import write_json
    if not len(P):
        write_json(out / "parked.json", {"sets": [], "paint": []})
        return {}
    o = np.floor([P[:, 0].min(), P[:, 1].min(), P[:, 2].min()])
    q = np.zeros(len(P), np.dtype([("e", "<u4"), ("n", "<u4"), ("z", "<u2"), ("way", "u1"), ("kind", "u1")]))
    q["e"] = np.round((P[:, 0] - o[0]) * 10).astype(np.uint32) | (np.minimum(P[:, 6] * 256, 255).astype(np.uint32) << 24)
    q["n"] = np.round((P[:, 1] - o[1]) * 10)
    q["z"] = np.clip(np.round((P[:, 2] - o[2]) * 50), 0, 65535)
    q["way"] = np.round(P[:, 3] / (2 * np.pi) * 256).astype(int) % 256
    q["kind"] = P[:, 4].astype(int) * 16 + P[:, 5].astype(int)
    q.tofile(out / "parked.bin")
    write_json(out / "parked.json", {"sets": [{"at": o.tolist(), "n": len(q), "file": "parked.bin"}], "paint": (PAINT / 255).round(3).tolist()})
    return {"cars": len(q)}


def car():
    """A car of few faces, for where there are thousands: paint that takes its colour, glass, wheels."""
    from v2.three.extras.planes import Hull
    H, (L, W) = Hull(), CAR
    a, b = L / 2, W / 2
    H.solid([(-a, -b, 0.28), (a, -b, 0.28), (a, b, 0.28), (-a, b, 0.28)], [(-a, -b, 0.84), (a - 0.1, -b, 0.78), (a - 0.1, b, 0.78), (-a, b, 0.84)], (255, 255, 255))
    H.solid([(-a + 0.25, -b + 0.08, 0.82), (a - 1.25, -b + 0.08, 0.8), (a - 1.25, b - 0.08, 0.8), (-a + 0.25, b - 0.08, 0.82)],
            [(-a + 0.75, -b + 0.24, 1.38), (a - 2.05, -b + 0.24, 1.4), (a - 2.05, b - 0.24, 1.4), (-a + 0.75, b - 0.24, 1.38)], (58, 78, 98), "glass")
    H.solid([(-a + 0.78, -b + 0.25, 1.38), (a - 2.07, -b + 0.25, 1.4), (a - 2.07, b - 0.25, 1.4), (-a + 0.78, b - 0.25, 1.38)],
            [(-a + 0.8, -b + 0.27, 1.43), (a - 2.1, -b + 0.27, 1.45), (a - 2.1, b - 0.27, 1.45), (-a + 0.8, b - 0.27, 1.43)], (255, 255, 255))
    for x in (-1.35, 1.35):
        H.box(x - 0.31, x + 0.31, -b - 0.01, b + 0.01, 0.0, 0.6, (38, 40, 46))
    for r in H.rows:
        if r[6] == r[7] == r[8] == 1.0:
            r[9] += 16                                                                  # its paint takes the instance's colour
    return H, L, W


KINDS = {"parked_car": car}
