"""Roofs that stand on columns (spec: v2/docs/specs/extras.md rule 2). The official model gives every roof walls to the ground; a wall whose inner side is
a mapped platform, or lies under a roof the map says is only a roof, is none. It is taken away, the roof gets a rim and an underside, and columns."""
from __future__ import annotations

import numpy as np
import shapely
from shapely.geometry import LineString, Polygon
from shapely.ops import unary_union

from v2.layers.common import CLASS
from v2.three.extras.shapes import polygons, rect

LOW_M = 9.5                        # a platform's roof is under this; what stands higher over it (a footbridge) keeps its walls
IN_M = (0.6, 1.6)                  # inside a wall, this far
RIM_M = 0.55                       # a roof's thickness at its edge
WALLS = [CLASS[k] for k in ("building", "window", "door", "shopfront", "shutter", "trim", "parapet")]
RIM, UNDER, COLUMN, FOOT = (214, 212, 206), (196, 192, 184), (112, 122, 132), (150, 146, 138)
PAVING, COPING, LINE, SIDE = (203, 192, 172), (226, 219, 203), (250, 246, 232), (150, 142, 128)
BLUE, WHITE, WOOD, GLASS, STEEL = (28, 62, 140), (248, 246, 240), (150, 98, 58), (150, 190, 214), (120, 126, 134)


def footprint(b):
    return unary_union([Polygon(p[0], p[1:]) for p in b["footprint"]]).buffer(0)


class OpenRoofs:
    """Which walls are none, building by building."""

    def __init__(self, buildings, ground, platforms, roofs):
        self.B, self.ground = buildings, ground
        self.foot = [footprint(b) for b in buildings]
        tree = shapely.STRtree(self.foot)
        self.under = {}                                                     # building -> what lies under its open roof
        for g, low in [*((p, True) for p in platforms), *((r, False) for r in roofs)]:
            for j in tree.query(g, "intersects"):
                part = self.foot[j].intersection(g)
                if part.area > (12 if low else 0.45 * min(self.foot[j].area, g.area)):
                    self.under.setdefault(int(j), []).append(g)
        self.walls = {}
        for j, gs in self.under.items():
            area = shapely.buffer(unary_union(gs), 0.3)
            got = [w for w in map(self.wall, buildings[j]["walls"]) if w and self.is_open(w, area)]
            if got:
                self.walls[j] = got

    def wall(self, w):
        """A wall's line on the ground, its outward side, and its top along the line."""
        P = np.asarray(w["ring"], float)[:-1]
        k = P[:, :2] - P[:, :2].mean(0)
        u = np.linalg.svd(k, full_matrices=False)[2][0]
        s = k @ u
        if np.ptp(s) < 0.05:
            return None
        n = np.cross(P - P[0], np.roll(P, -1, 0) - P[0]).sum(0)[:2]
        n = np.array([-u[1], u[0]]) * (1 if np.array([-u[1], u[0]]) @ n > 0 else -1)
        mid = np.interp(np.linspace(s.min(), s.max(), 2), [s.min(), s.max()], [s.min(), s.max()])
        a, b = (P[:, :2].mean(0) + u * v for v in mid)
        # its upper outline: of the ring's two ways between its ends, the higher
        o = np.argsort(s, kind="stable")
        ends = [i for i in range(len(P)) if s[i] - s.min() < 0.02], [i for i in range(len(P)) if s.max() - s[i] < 0.02]
        i0, i1 = (max(e, key=lambda i: P[i, 2]) for e in ends)
        ways = []
        for d in (1, -1):
            way, i = [i0], i0
            while i != i1 and len(way) <= len(P):
                i = (i + d) % len(P)
                way.append(i)
            ways.append(way)
        top = max(ways, key=lambda q: P[q, 2].mean())
        return {"a": a, "b": b, "n": n, "top": P[top], "lo": P[:, 2].min(), "hi": P[:, 2].max(), "o": o}

    def is_open(self, w, area):
        t = np.array([0.15, 0.5, 0.85])[:, None]
        p = w["a"] * (1 - t) + w["b"] * t
        inner = [shapely.contains_xy(area, *(p - w["n"] * d).T) for d in IN_M]
        return (inner[0] | inner[1]).sum() >= 2 and w["hi"] - float(np.median(self.ground.at(p))) < LOW_M

    def drop(self, t, origin):
        """Of a block's triangles (VERTEX, three a row): which are of a wall that is none."""
        out, obj = np.zeros(len(t), bool), t["ext"][:, 0, 0].astype(int)
        up = np.abs(t["nrm"][:, 0, 2] / 32767.0) < 0.35
        for j in np.intersect1d(np.unique(obj), list(self.walls)):
            r = np.flatnonzero((obj == j) & up & np.isin(t["meta"][:, 0, 2], WALLS))
            if not len(r):
                continue
            c, n = t["pos"][r].astype(float).mean(1) + origin, t["nrm"][r, 0, :2] / 32767.0
            for w in self.walls[j]:
                d = w["b"] - w["a"]
                length = max(np.hypot(*d), 1e-6)
                s, away = (c[:, :2] - w["a"]) @ d / length, (c[:, :2] - w["a"]) @ w["n"]
                out[r[(s > -0.1) & (s < length + 0.1) & (np.abs(away) < 0.45) & (np.abs(n @ w["n"]) > 0.9) & (c[:, 2] < w["hi"] + 0.2)]] = True
        return out


class Heights:
    """How high a roof is over a place: its lowest surface there (what a column carries)."""

    def __init__(self, tris):
        self.t = tris
        self.tree = shapely.STRtree(shapely.polygons(np.concatenate([tris[..., :2], tris[:, :1, :2]], 1)))
        a, b = tris[:, 1] - tris[:, 0], tris[:, 2] - tris[:, 0]
        self.n = np.cross(a, b)

    def at(self, p):
        p = np.asarray(p, float).reshape(-1, 2)
        z = np.full(len(p), np.nan)
        i, k = self.tree.query(shapely.points(p), "intersects")
        q = self.t[k, 0, 2] - ((p[i] - self.t[k, 0, :2]) * self.n[k, :2]).sum(1) / self.n[k, 2]
        np.fmin.at(z, i, q)
        return z


def rows_across(g, step):
    """Places along a long shape every `step` m: the pieces of the lines across it, with the way along."""
    q = np.asarray(g.minimum_rotated_rectangle.exterior.coords)
    e = np.diff(q[:3], axis=0)
    L = np.hypot(*e.T)
    k = int(L.argmax())
    u, w = e[k] / L[k], L[1 - k]
    mid, v = q[:4].mean(0), np.array([-u[1], u[0]])
    n = max(1, round((L[k] - 3) / step))
    for i in range(n + 1):
        s = -L[k] / 2 + 1.5 + (L[k] - 3) * (i / n)
        a = mid + u * s
        for part in shapely.get_parts(g.intersection(LineString([a - v * w, a + v * w]))):
            if part.length > 0.6:
                yield np.asarray(part.interpolate(0.5, normalized=True).coords[0]), v, u, part.length, i


def rim(tris, w):
    """The upright edge of a roof along a wall that is none: under the roof's own outer edges there (a wall's outline would not do: the model
    has walls in triangles, whose upper sides run down to the ground)."""
    e = np.concatenate([tris[:, [0, 1]], tris[:, [1, 2]], tris[:, [2, 0]]])
    q = np.round(e * 50).astype(np.int64)
    swap = (q[:, 0] > q[:, 1])[np.arange(len(q)), (q[:, 0] != q[:, 1]).argmax(1)]
    q[swap] = q[swap][:, ::-1]
    _, at, n = np.unique(q.reshape(-1, 6), axis=0, return_index=True, return_counts=True)
    e = e[at[n == 1]]
    d = w["b"] - w["a"]
    size = max(np.hypot(*d), 1e-6)
    s, away = (e[..., :2] - w["a"]) @ d / size, np.abs((e[..., :2] - w["a"]) @ w["n"])
    e = e[(away < 0.5).all(1) & (s.mean(1) > -0.2) & (s.mean(1) < size + 0.2) & (np.ptp(s, axis=1) > 0.1)]
    a, b, down = e[:, 0], e[:, 1], np.array([0, 0, RIM_M])
    P = np.concatenate([np.stack([a - down, b - down, b], 1), np.stack([a - down, b, a], 1)])
    flip = np.cross(P[:, 1] - P[:, 0], P[:, 2] - P[:, 0])[:, :2] @ w["n"] < 0
    P[flip] = P[flip][:, ::-1]
    return P


def roof(S, O, j, tris):
    """An open roof's rim, underside and columns. tris: the roof's own triangles (n, 3, 3), in the world."""
    under = unary_union(O.under[j])
    c = tris.mean(1)
    on = shapely.contains_xy(shapely.buffer(under, 1.5), c[:, 0], c[:, 1]) & (c[:, 2] - O.ground.at(c[:, :2]) < LOW_M + 1)
    tris = tris[on]
    if not len(tris):
        return None
    S.thing(np.asarray(O.foot[j].centroid.coords[0]) if O.foot[j].area < 3000 else None)
    down = tris[:, ::-1].copy()
    n = np.cross(down[:, 1] - down[:, 0], down[:, 2] - down[:, 0])
    down[n[:, 2] > 0] = down[n[:, 2] > 0][:, ::-1]
    S.tri(down - [0, 0, RIM_M * 0.8], UNDER)
    for w in O.walls[j]:
        P = rim(tris, w)
        if len(P):
            S.tri(P, RIM)
    return Heights(tris)


def columns(S, g, high, base, step=9.0):
    """Columns in rows under a roof over the area g: one in the middle of a narrow roof, two under a wide one, with a beam across."""
    made = 0
    for part in polygons(g):
        if part.area < 6:
            continue
        for p, v, u, wide, _ in rows_across(part, step):
            many = 1 if wide < 7.5 else 2 if wide < 22 else 3
            off = [0.0] if many == 1 else np.linspace(-0.3, 0.3, many) * wide
            at = [p + v * o for o in off]
            z = high.at(at)
            if not np.isfinite(z).all():
                continue
            z, b = z - RIM_M * 0.8, base(np.array(at))
            if (z - b < 1.8).any() or (z - b > LOW_M).any():
                continue
            S.thing(p)
            for q, top, foot in zip(at, z, b):
                S.round(q, [(foot - 0.3, 0.32), (foot + 0.35, 0.32)], FOOT, 8)
                S.round(q, [(foot + 0.35, 0.15), (top, 0.15)], COLUMN, 8, cap=False)
            half = v * (wide / 2 - 0.35)
            ends = high.at([p - half, p + half]) - RIM_M * 0.8 - 0.16
            if np.isfinite(ends).all():
                S.beam([*(p - half), ends[0]], [*(p + half), ends[1]], 0.2, 0.3, COLUMN)
            made += many
    return made


def level(g, ground, up, step=8.0):
    """A platform's height at places: `up` over what lies beside it, and never under the ground it covers (the measured ground has the
    platform in it, more or less), smooth along its length."""
    q = np.asarray(g.minimum_rotated_rectangle.exterior.coords)
    e = np.diff(q[:3], axis=0)
    k = int(np.hypot(*e.T).argmax())
    u = e[k] / np.hypot(*e[k])
    x0, y0, x1, y1 = g.bounds
    X, Y = np.meshgrid(np.arange(x0 - 2.5, x1 + 2.5, 1.0), np.arange(y0 - 2.5, y1 + 2.5, 1.0))
    p = np.column_stack([X.ravel(), Y.ravel()])
    near = shapely.contains_xy(g.buffer(2.4), *p.T)
    p = p[near]
    on, z, s = shapely.contains_xy(g.buffer(0.4), *p.T), ground.at(p), p @ u
    rim = on & ~shapely.contains_xy(g.buffer(-0.6), *p.T)                     # (one of its two edges is half of these)
    at = np.arange(s.min(), s.max() + step, step)
    h = np.full(len(at), np.nan)
    for i, c in enumerate(at):
        m = np.abs(s - c) < step * 1.5
        if (m & on).sum() > 4:
            h[i] = max(np.percentile(z[m & on], 98) + 0.06, np.percentile(z[m & rim], 92) + 0.08 if (m & rim).any() else -1e9, (np.percentile(z[m & ~on], 30) + up) if (m & ~on).any() else -1e9)
    ok = np.isfinite(h)
    h = np.interp(at, at[ok], h[ok])
    h = np.maximum(h, np.convolve(np.pad(h, 2, "edge"), np.ones(5) / 5, "valid"))
    return lambda p: np.interp(np.asarray(p, float).reshape(-1, 2) @ u, at, h)


def platform(S, g, ground, tram=False, keep=None):
    """A platform: its top, a pale edge, the line to stand behind, its sides; benches, name boards and lamps. Gives its height."""
    g = g.buffer(0)
    top = level(g, ground, 0.3 if tram else 0.55)
    S.thing(layer="transport")
    g = shapely.segmentize(g, 6.0)
    inner, line, rest = g.buffer(-0.4), g.buffer(-0.85), g.buffer(-1.05)
    S.sides(g, lambda p: np.minimum(ground.at(p), top(p)) - 0.4, top, SIDE)
    S.flat(g.difference(inner), top, COPING)
    S.flat(inner.difference(line), top, PAVING)
    S.flat(line.difference(rest), top, LINE)
    S.flat(rest, top, PAVING)
    for part in polygons(g):
        for p, v, u, wide, i in rows_across(part, 9.0):
            if wide < 2.2:
                continue
            at = p + u * 4.5
            if not shapely.contains_xy(part.buffer(-0.9), *at) or (keep is not None and keep.intersects(shapely.Point(at).buffer(1.8))):
                continue
            h = float(top([at])[0])
            S.thing(at)
            if i % 3 == 0:                                                   # a bench, back to back where there is room
                S.box(at, u, (1.8, 0.5), h + 0.38, h + 0.46, WOOD)
                S.box(at, u, (1.5, 0.12), h, h + 0.38, STEEL)
                S.box(at, u, (1.8, 0.07), h + 0.5, h + 0.9, WOOD)
            elif i % 3 == 1:                                                 # the station's name, white on blue
                for s in (-0.9, 0.9):
                    S.round(at + u * s, [(h, 0.05), (h + 2.5, 0.05)], STEEL, 6)
                S.box(at, u, (2.2, 0.1), h + 1.75, h + 2.45, BLUE)
                for s in (-0.056, 0.056):
                    S.box(at + v * s, u, (1.7, 0.02), h + 1.98, h + 2.2, WHITE)
            elif not tram:                                                   # a glazed shelter
                for s in (-1.5, 1.5):
                    S.box(at + u * s, v, (1.2, 0.06), h, h + 2.1, GLASS)
                S.box(at, u, (3.0, 0.06), h, h + 2.1, GLASS)
                S.box(at, u, (3.2, 1.5), h + 2.1, h + 2.2, STEEL)
    return top


def floor(S, g, ground):
    """The paving under a roof that is no platform's, where the ground there has a pit or a bank (what the model took for a building's inside):
    one plane through the ground at its rim. Gives its heights, or nothing where the ground will do."""
    edge = np.concatenate([shapely.get_coordinates(shapely.line_interpolate_point(p.exterior, np.arange(0, p.exterior.length, 2.0))) for p in polygons(g)])
    z, mid = ground.at(edge), edge.mean(0)
    A, keep = np.column_stack([edge - mid, np.ones(len(edge))]), np.ones(len(edge), bool)
    for _ in range(5):
        k = np.linalg.lstsq(A[keep], z[keep], rcond=None)[0]
        off = np.abs(z - A @ k)
        keep = off <= max(np.median(off) * 2, 0.15)
    top = lambda p: np.column_stack([np.asarray(p, float).reshape(-1, 2) - mid, np.ones(np.size(p) // 2)]) @ k + 0.08                      # noqa: E731
    x0, y0, x1, y1 = g.bounds
    p = np.array([(x, y) for x in np.arange(x0, x1, 1.5) for y in np.arange(y0, y1, 1.5)])
    p = p[shapely.contains_xy(g, *p.T)]
    if not len(p) or np.hypot(*k[:2]) > 0.12 or np.mean(np.abs(ground.at(p) - top(p)) > 0.7) < 0.04:
        return None
    S.thing(layer="transport")
    S.sides(shapely.segmentize(g, 3.0), lambda q: np.minimum(ground.at(q), top(q)) - 0.3, top, SIDE)
    S.flat(g, top, PAVING)
    return top


def stairs(S, line, g, top, width=2.4):
    """A way down from a platform: its steps, darker the deeper, and a railing round it, open where one goes in."""
    q = np.asarray(line.coords)[:, :2]
    a, b = q[0], q[-1]
    size = np.hypot(*(b - a))
    if size < 2:
        return
    u = (b - a) / size
    v, n = np.array([-u[1], u[0]]), max(4, round(size / 0.6))
    h = top(np.array([a + u * size * (i + 0.5) / n for i in range(n)])) + 0.03
    S.thing((a + b) / 2, layer="transport")
    for i in range(n):
        dark = 1 - 0.8 * (i + 1) / n
        for k, tone in ((0.0, 1.0), (0.62, 0.72)):                                    # a tread, and the shade of the one before
            c = a + u * size * (i + k + (0.31 if k == 0 else 0.19)) / n
            S.flat(rect(c, u, size / n * (0.62 if k == 0 else 0.38), width), h[i], np.array(PAVING) * dark * tone)
    S.thing((a + b) / 2)
    for s, e in ((a + v * width / 2, b + v * width / 2), (b + v * width / 2, b - v * width / 2), (b - v * width / 2, a - v * width / 2)):
        m = max(1, round(np.hypot(*(e - s)) / 1.6))
        z = top(np.array([s, e]))
        S.beam([*s, z[0] + 1.05], [*e, z[1] + 1.05], 0.08, 0.08, STEEL)
        S.beam([*s, z[0] + 0.55], [*e, z[1] + 0.55], 0.05, 0.05, STEEL)
        for i in range(m + 1):
            c = s + (e - s) * i / m
            S.beam([*c, float(top([c])[0])], [*c, float(top([c])[0]) + 1.05], 0.07, 0.07, STEEL)


__all__ = ["floor", "stairs", "OpenRoofs", "Heights", "columns", "platform", "roof", "rect"]
