"""The fields (spec: v2/docs/specs/extras.md rule 18): one crop a field, in the shares the country grows them in, with rows along its long side. What a crop looks like, and how
high it stands, goes by the day of the year: the viewer knows that (v2/web/src/crops.ts), as it does the machines, bales and cattle on them (v2/web/src/farm.ts)."""
from __future__ import annotations

from collections import Counter

import numpy as np
import shapely
from shapely.geometry import LineString, Polygon, box

from v2.three.extras.shapes import polygons

CROPS = ["wheat", "barley", "oats", "maize", "rape", "clover", "potatoes", "beans", "hay", "pasture"]
# Luxembourg's fields by what grows on them (the ministry of agriculture, November 2025, hectares): cereals 27,023, maize 15,434, fodder grown on fields 12,396, rape 2,717,
# potatoes and vegetables 1,032, legumes 390. How the cereals divide, and meadows into mown and grazed, is not in it: an estimate.
ARABLE = {"wheat": 0.24, "barley": 0.14, "oats": 0.078, "maize": 0.262, "rape": 0.046, "clover": 0.21, "potatoes": 0.0175, "beans": 0.0065}
GRASS = {"hay": 0.55, "pasture": 0.45}
MARGIN_M, LEAST_M2, MOST_M2 = 0.9, 900.0, 65_000.0
CELL_M, SAG_M = 40.0, 0.2
PHASES = 8


def halves(g, rng, most=MOST_M2):
    """A large area as the fields it is farmed in: cut across its long side."""
    if g.area <= most:
        return [g]
    r = np.asarray(g.minimum_rotated_rectangle.exterior.coords)
    a, b = r[1] - r[0], r[2] - r[1]
    if np.hypot(*a) < np.hypot(*b):
        r, a, b = np.roll(r[:-1], -1, 0), b, -a
    t = rng.uniform(0.4, 0.6)
    one = Polygon([r[0] - a - b, r[0] + a * t - b, r[0] + a * t + 2 * b, r[0] - a + 2 * b])
    return [q for part in (g.intersection(one), g.difference(one)) for p in polygons(part) for q in halves(p, rng, most)]


def shared(areas, shares):
    """Who gets what: the largest first, each to the crop that is furthest behind its share."""
    names, want = list(shares), np.array(list(shares.values())) / sum(shares.values())
    have, out = np.zeros(len(want)), [None] * len(areas)
    for i in np.argsort(-np.asarray(areas), kind="stable"):
        k = int(np.argmax(want * (have.sum() + areas[i]) - have))
        have[k] += areas[i]
        out[i] = names[k]
    return out


def along(g):
    """The way of its rows: its long side's."""
    r = np.asarray(g.minimum_rotated_rectangle.exterior.coords)
    a, b = r[1] - r[0], r[2] - r[1]
    u = a if np.hypot(*a) >= np.hypot(*b) else b
    return u / np.hypot(*u)


def draped(g, at, cell=CELL_M, least=5.0):
    """Triangles over a polygon that lie on the ground: small where it bends, large where it is even. (n, 3, 3)"""
    out, x0, y0, x1, y1 = [], *g.bounds
    o = 0.25                                                                     # (each piece runs a little under its neighbour: no crack where a small one meets a large one)
    todo = [(x, y, cell, g.intersection(box(x - o, y - o, x + cell + o, y + cell + o))) for x in np.arange(np.floor(x0 / cell), np.ceil(x1 / cell)) * cell for y in np.arange(np.floor(y0 / cell), np.ceil(y1 / cell)) * cell]
    while todo:
        q = np.array([(x, y, s) for x, y, s, _ in todo])
        k = np.linspace(0, 1, 5)
        u, v = (a.ravel() for a in np.meshgrid(k, k))
        z = at(np.column_stack([(q[:, :1] + u * q[:, 2:]).ravel(), (q[:, 1:2] + v * q[:, 2:]).ravel()])).reshape(len(q), 5, 5)
        flat = (z[:, :1, :1] * (1 - v) * (1 - u))[:, 0] + z[:, 0, 4, None] * (1 - v) * u + z[:, 4, 0, None] * v * (1 - u) + z[:, 4, 4, None] * v * u
        bent = np.abs(flat - z.reshape(len(q), -1)).max(1)
        more = []
        for (x, y, s, p), b in zip(todo, bent):
            if p.is_empty:
                continue
            if b > SAG_M and s > least:
                h = s / 2
                more += [(x + i * h, y + j * h, h, p.intersection(box(x + i * h - o, y + j * h - o, x + i * h + h + o, y + j * h + h + o))) for i in (0, 1) for j in (0, 1)]
                continue
            for w in polygons(p):
                t = shapely.get_parts(shapely.constrained_delaunay_triangles(w))
                if len(t):
                    out.append(shapely.get_coordinates(t).reshape(-1, 4, 2)[:, :3])
        todo = more
    if not out:
        return np.zeros((0, 3, 3))
    T = np.concatenate(out)
    a = T[:, 1] - T[:, 0]
    b = T[:, 2] - T[:, 0]
    down = a[:, 0] * b[:, 1] - a[:, 1] * b[:, 0] < 0
    T[down] = T[down][:, ::-1]
    return np.dstack([T, at(T.reshape(-1, 2)).reshape(-1, 3)])


def passes(g, u, most=7, step=45.0):
    """Ways along the rows a machine may take, from side to side: lists of places."""
    v, c = np.array([-u[1], u[0]]), np.asarray(g.centroid.coords)[0]
    p = shapely.get_coordinates(g) - c
    a0, a1, b0, b1 = (p @ u).min(), (p @ u).max(), (p @ v).min(), (p @ v).max()
    n = int(np.clip((b1 - b0) // 12, 1, most))
    out = []
    for k in range(n):
        o = c + v * (b0 + (b1 - b0) * (k + 0.5) / n)
        parts = [q for q in shapely.get_parts(g.buffer(-5).intersection(LineString([o + u * a0, o + u * a1]))) if q.geom_type == "LineString"]
        if parts and (best := max(parts, key=lambda q: q.length)).length > 25:
            m = int(np.ceil(best.length / step)) + 1
            q = shapely.get_coordinates(shapely.line_interpolate_point(best, np.linspace(0, best.length, m)))
            out.append(q if (q[-1] - q[0]) @ u > 0 else q[::-1])
    return out


def outlines(J, rng):
    """(polygon, is it grass) of every field, as the map has them."""
    out = []
    for _, t, g in J.land.where(lambda t: t.get("landuse") in ("farmland", "meadow")):
        if g.area < LEAST_M2 or not g.intersects(J.outline):
            continue
        for p in polygons(g.intersection(J.outline.buffer(-1.5))):
            out += [(q, t["landuse"] == "meadow") for q in halves(p, rng)]
    return out


def farms(J):
    rng = np.random.default_rng(1848)
    J.farms = {"crops": CROPS, "fields": []}
    found = outlines(J, rng)
    if not found:
        J.said["farms"] = {}
        return
    no = [LineString(np.asarray(e["en"], float)[:, :2]).buffer(e["width"] / 2 + 0.8) for e in J.graph["edges"] if len(e["en"]) > 1 and e.get("structure", "ground") == "ground" and e.get("width")]
    no += [g.buffer(1.5) for _, t, g in J.land.where(lambda t: "highway" in t) if g.geom_type == "LineString" and t.get("tunnel", "no") == "no"]
    no += [f.buffer(1.2) for f in J.footprints() if f is not None and f.area > 4]
    no += [p.buffer(1.5) for p in polygons(J.water)]
    no += [g for _, t, g in J.land.where(lambda t: t.get("natural") in ("wood", "scrub") or t.get("amenity") == "parking" or t.get("landuse") in ("orchard", "vineyard", "farmyard")) if g.area > 1]
    no += [g for _, t, g in J.osm.where(lambda t: t.get("aeroway") in ("apron", "runway", "taxiway", "helipad") or t.get("leisure") in ("pitch", "playground", "garden", "track")) if g.area > 1]
    tree = shapely.STRtree(no)
    fields, before = [], shapely.STRtree([g for g, _ in found])
    for i, (g, grass) in enumerate(found):
        g = g.buffer(-MARGIN_M)
        near = tree.query(g, "intersects")
        twice = [found[j][0] for j in before.query(g, "intersects") if j < i]                         # (drawn over one another: the first has it)
        if len(near) or twice:
            g = g.difference(shapely.union_all([*(no[k] for k in near), *twice]))
        fields += [(p.simplify(0.15), grass) for p in polygons(g.buffer(-0.8).buffer(0.8)) if p.area > LEAST_M2]
    for grass, shares in ((False, ARABLE), (True, GRASS)):
        mine = [i for i, f in enumerate(fields) if f[1] == grass]
        for i, name in zip(mine, shared([fields[i][0].area for i in mine], shares)):
            fields[i] = (*fields[i], name)
    had = Counter()
    for g, _, name in fields:
        u = along(g)
        if u[1] < 0 or (u[1] == 0 and u[0] < 0):
            u = -u
        phase, seed, way = int(rng.integers(PHASES)), int(rng.integers(256)), int(round(np.arctan2(u[1], u[0]) / np.pi * 255))
        who = np.array([CROPS.index(name), way, phase * 32 + seed % 32], float)
        had[name] += g.area
        for S in (J.shapes, J.far):
            far = S is J.far
            p = g.simplify(1.5) if far else g
            T = draped(p, J.ground.at, 80.0 if far else CELL_M, 20.0 if far else 5.0)
            if not len(T):
                continue
            S.thing()
            S.crops.append((T, np.ones((len(T), 3)), who, S.n, 1.0 if far else 0.3))
            if not far:                                                                            # its edge, as high as what grows
                for r, out in [(p.exterior, True), *((i, False) for i in p.interiors)]:
                    q = np.asarray(r.segmentize(12).coords)[:, :2]
                    q = q if r.is_ccw == out else q[::-1]
                    a = np.column_stack([q, J.ground.at(q)])
                    k = np.concatenate([np.stack([a[:-1], a[1:], a[1:]], 1), np.stack([a[:-1], a[1:], a[:-1]], 1)])
                    up = np.concatenate([np.tile([0.0, 0, 1], (len(a) - 1, 1)), np.tile([0.0, 1, 1], (len(a) - 1, 1))])
                    S.crops.append((k, up, who, S.n, 0.3))
        o = np.floor(g.bounds[:2])
        ways = [np.round(np.column_stack([q - o, J.ground.at(q)]) * 10).astype(int).ravel().tolist() for q in (passes(g, u) if g.area > 4000 else [])]
        J.farms["fields"].append([int(o[0]), int(o[1]), CROPS.index(name), phase, seed, ways])
    ha = {k: round(v / 1e4, 1) for k, v in had.items()}
    J.said["farms"] = {"fields": len(fields), "ha": ha, "triangles": sum(len(c[0]) for c in J.shapes.crops), "far": sum(len(c[0]) for c in J.far.crops)}
