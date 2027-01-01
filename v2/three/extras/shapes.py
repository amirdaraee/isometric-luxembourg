"""Solid shapes in one colour a face, gathered into a world's blocks."""
from __future__ import annotations

import numpy as np
import shapely
from shapely.geometry import Polygon

from v2.layers.common import CLASS
from v2.three.bake import MAT
from v2.three.world import BLOCK_M, L

FIELD = 7                          # what it is made of: a field (v2/web/src/three/shaders.ts; the world's own are bake.py MAT)
FIRST = 40_000                     # the numbers of what is added: over any building's


def polygons(g):
    """The polygons of any shape, holes and all."""
    return [p for p in shapely.get_parts(g if isinstance(g, np.ndarray) else np.array([g])).ravel() if p.geom_type == "Polygon" and p.area > 1e-4]


class Shapes:
    """Triangles as they are made: V (n, 3, 3), a colour, a number and a class each."""

    def __init__(self, first=FIRST):
        self.V, self.col, self.obj, self.cls, self.by, self.lay, self.how, self.near = [], [], [], [], [], [], [], []
        self.crops = []                       # fields: faces that rise with what grows on them (farms.py)
        self.bias = 0.0                       # how much nearer to the camera it is drawn (m): paint on a road
        self.glow = self.guests = self.outside = False       # what follows shines at night; is there only while places are open; only from April to October
        self.n, self.place, self.layer = first, None, "structures"

    def thing(self, place=None, layer="structures"):
        """What follows is one thing: one number, one layer (what lies on the ground is "transport": a structure's level faces are painted
        as roofs), and (place: e, n) in one block; without a place it is gathered by squares three blocks wide (fewer files to
        ask for)."""
        self.n += 1
        if self.n > 65_000:
            self.n = FIRST + 1
        self.place, self.layer = place, layer
        return self

    def tri(self, P, col, cls="structure"):
        P = np.asarray(P, float).reshape(-1, 3, 3)
        n = len(P)
        self.V.append(P)
        self.col.append(np.broadcast_to(np.asarray(col, float), (n, 3)))
        self.obj.append(np.full(n, self.n))
        self.cls.append(np.full(n, CLASS[cls]))
        self.lay.append(np.full(n, L[self.layer]))
        self.near.append(np.full(n, self.bias))
        self.how.append(np.broadcast_to([3 if self.glow else 2, 4 * self.guests + 8 * self.outside], (n, 2)))
        self.by.append((np.floor(P.mean(1)[:, :2] / (3 * BLOCK_M)) + 0.5) * 3 * BLOCK_M if self.place is None else np.broadcast_to(np.asarray(self.place, float)[:2], (n, 2)))

    def quad(self, a, b, c, d, col, cls="structure"):
        self.tri([[a, b, c], [a, c, d]], col, cls)

    def flat(self, g, z, col, up=True, cls="structure"):
        """A level (or, z a function of places, a sloping) face over a polygon."""
        for p in polygons(g):
            t = shapely.get_parts(shapely.constrained_delaunay_triangles(p))
            if not len(t):
                continue
            q = shapely.get_coordinates(t).reshape(-1, 4, 2)[:, :3]
            d, e = q[:, 1] - q[:, 0], q[:, 2] - q[:, 0]
            a = d[:, 0] * e[:, 1] - d[:, 1] * e[:, 0]
            q[(a > 0) != up] = q[(a > 0) != up][:, ::-1]
            zz = z(q.reshape(-1, 2)).reshape(-1, 3) if callable(z) else np.full(q.shape[:2], float(z))
            self.tri(np.dstack([q, zz]), col, cls)

    def sides(self, g, z0, z1, col, cls="structure"):
        """The upright faces of a polygon between two heights (numbers or functions of places)."""
        h = lambda z, q: z(q) if callable(z) else np.full(len(q), float(z))                                            # noqa: E731
        for p in polygons(g):
            for r, out in [(p.exterior, True), *((i, False) for i in p.interiors)]:
                q = np.asarray(r.coords)[:, :2]
                if r.is_ccw != out:
                    q = q[::-1]
                a, b = np.column_stack([q, h(z0, q)]), np.column_stack([q, h(z1, q)])
                self.tri(np.concatenate([np.stack([a[:-1], a[1:], b[1:]], 1), np.stack([a[:-1], b[1:], b[:-1]], 1)]), col, cls)

    def prism(self, g, z0, z1, col, top=None, bottom=False, cls="structure"):
        self.sides(g, z0, z1, col, cls)
        self.flat(g, z1, col if top is None else top, cls=cls)
        if bottom:
            self.flat(g, z0, col, up=False, cls=cls)

    def box(self, at, u, size, z0, z1, col, top=None, bottom=False, cls="structure"):
        """A box about `at`, its length along the direction u: size (length, width)."""
        self.prism(rect(at, u, *size), z0, z1, col, top, bottom, cls)

    def round(self, at, rings, col, sides=12, turn=0.0, cls="structure", cap=True):
        """A body turned about an upright axis: rings (z, radius) from the bottom up; col: one, or one a band."""
        t = np.arange(sides) * 2 * np.pi / sides + turn
        c = np.column_stack([np.cos(t), np.sin(t)])
        R = [np.column_stack([np.asarray(at[:2]) + r * c, np.full(sides, z)]) for z, r in rings]
        many = np.ndim(col[0]) > 0
        for i, (a, b) in enumerate(zip(R[:-1], R[1:])):
            a2, b2 = np.roll(a, -1, 0), np.roll(b, -1, 0)
            self.tri(np.concatenate([np.stack([a, a2, b2], 1), np.stack([a, b2, b], 1)]), col[i] if many else col, cls)
        if cap and rings[-1][1] > 1e-3:
            top = R[-1]
            self.tri(np.stack([np.broadcast_to(top.mean(0), top.shape), top, np.roll(top, -1, 0)], 1), col[-1] if many else col, cls)

    def beam(self, a, b, width, thick, col, cls="structure", ends=True):
        """A bar from a to b (its middle line), width across it on the level, thick up and down; ends: closed."""
        a, b = np.asarray(a, float), np.asarray(b, float)
        d = (b - a) / max(np.linalg.norm(b - a), 1e-9)
        s = np.cross(d, [0, 0, 1.0])
        s = np.array([1.0, 0, 0]) if np.linalg.norm(s) < 1e-6 else s / np.linalg.norm(s)
        w = np.cross(s, d)
        k = [(-1, -1), (1, -1), (1, 1), (-1, 1)]
        p, q = ([e + s * x * width / 2 + w * y * thick / 2 for x, y in k] for e in (a, b))
        for i in range(4):
            j = (i + 1) % 4
            self.quad(p[i], q[i], q[j], p[j], col, cls)
        if not ends:
            return
        self.quad(*p, col, cls)
        self.quad(*q[::-1], col, cls)

    def into(self, pieces):
        """All of it into a world's blocks. k 2: its level faces keep their own colour (the style makes a structure's roofs slate); 3: it shines at
        night as well. The flag 4: only while places are open; 8: only from April to October (shaders.ts uOpen)."""
        for V, up, who, obj, near in self.crops:                                    # colour: the crop, the way of its rows, its own number
            n = len(V)
            by = (np.floor(V.mean(1)[:, :2] / (3 * BLOCK_M)) + 0.5) * 3 * BLOCK_M
            pieces.put(V.reshape(-1, 3), np.arange(3 * n).reshape(-1, 3), who, FIELD, (1, 2, CLASS["structure"], 0), ext=(obj, 0), by=by, bias=near,
                       uv=np.dstack([np.zeros((n, 3)), up]))
        if not self.V:
            return
        V = np.concatenate(self.V)
        ok = np.linalg.norm(np.cross(V[:, 1] - V[:, 0], V[:, 2] - V[:, 0]), axis=1) > 1e-7
        V, col, obj, cls, by, lay, how, near = V[ok], *(np.concatenate(a)[ok] for a in (self.col, self.obj, self.cls, self.by, self.lay, self.how, self.near))
        n = len(V)
        pieces.put(V.reshape(-1, 3), np.arange(3 * n).reshape(-1, 3), col, MAT["flat"], np.column_stack([lay, how[:, 0], cls, how[:, 1]]),
                   ext=np.column_stack([obj, np.zeros(n)]), by=by, bias=near)


def rect(at, u, length, width):
    u = np.asarray(u, float)[:2] / max(np.hypot(*u[:2]), 1e-9)
    v, at = np.array([-u[1], u[0]]), np.asarray(at, float)[:2]
    return Polygon([at + u * x * length / 2 + v * y * width / 2 for x, y in ((-1, -1), (1, -1), (1, 1), (-1, 1))])
