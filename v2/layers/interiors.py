"""Furnished interiors for the landmark cutaways (spec: v2/docs/specs/landmark-cutaways.md, "Furnished rooms").

The owner, 3 Dec 2026: "the cutaways are not that good"; asked how far to go, "Furnished rooms". The palace and the
abbey opened onto empty beige floors and blank walls: a cut that looked like a broken building. Cutaways that work
(isometric pixel-art rooms, Stephen Biesty's cross-sections, looked at that day) have every room full and of its own
colours: wallpaper, a wooden or tiled floor, furniture, windows, warm light, and a thick cut wall round it.

What is not known is made up, by one rule, from what the building is (cutaways.json "interior": a theme). A theme
gives each storey a role (the last role holds for the storeys above):
  palace   the ground floor a hall of marble; the first floor the state rooms (red damask, blue and green salons,
           a gilt hall), each with a chandelier, a carpet, a table with gilt chairs or two settees, a portrait; the
           storeys above plain rooms in white plaster with a desk and a bookcase
  abbey    the ground floor stone flags; the storeys above exhibition rooms with panels, a case and benches; the
           church (the landmark's open_to_roof) pews in two blocks either side of its aisle, and an altar
  rooms      a storey is cut into rooms ROOM_M long along the slice's first plane, by partition walls with a
             doorway in their middle, cut down to STUB_M as a game shows a house (whole, they hid the rooms)
  surfaces   a room's walls: a wooden dado to DADO_M, a gilt rail, its wallpaper (faint stripes along the wall); on
             the outside walls a window every BAY_M; its floor: parquet, marble squares, carpet, stone or boards
Nothing of it is the building's real plan: it is the map's furnishing of a cut, as the painted cathedral is.
"""
from __future__ import annotations

import math

import numpy as np
import shapely
from shapely.geometry import Polygon

from v2.layers import geometry as G
from v2.layers.common import VIEW

ROOM_M = 9.0            # a room's length along the slice
DOOR_M = 1.6            # a doorway's width
SEEN_M = 7.0            # the kept rooms behind a cut face are furnished this deep
STUB_M = 1.1            # a partition is cut down to this (it would hide the room behind it)
DADO_M = 0.95           # the panelling's height
RAIL_M = 0.08
BAY_M = 3.4             # a window every this along an outside wall
WIN_W, WIN_Z = 1.3, (1.0, 2.6)    # a window's width, and its sill and head over the floor
TO_CAMERA = -VIEW

# a storey's role: its rooms in turn (wallpaper, floor, stripes) and what stands in them
ROLES = {
    "hall": {"rooms": [("hall_gold", "marble", False)], "furnish": "hall"},
    "state": {"rooms": [("damask_red", "parquet", True), ("salon_blue", "parquet", True), ("hall_gold", "marble", False),
                        ("salon_green", "carpet", True)], "furnish": "state"},
    "plain": {"rooms": [("plaster", "parquet", False), ("plaster", "boards", False)], "furnish": "plain"},
    "stone": {"rooms": [("stone", "stone", False)], "furnish": "none"},
    "exhibition": {"rooms": [("plaster", "boards", False), ("stone", "stone", False)], "furnish": "exhibition"},
}
THEMES = {"palace": ["state", "state", "plain"], "abbey": ["exhibition", "exhibition"]}


def _box(cx, cy, z0, lx, ly, lz, ang):
    """A box's faces but its underside, as (quad (4, 3), outward normal): centred on (cx, cy), turned by ang."""
    c, s = math.cos(ang), math.sin(ang)
    P = lambda a, b, z: (cx + a * c - b * s, cy + a * s + b * c, z)      # noqa: E731
    x, y, z1 = lx / 2, ly / 2, z0 + lz
    n = lambda a, b, z: np.array([a * c - b * s, a * s + b * c, z])      # noqa: E731
    return [([P(-x, -y, z1), P(x, -y, z1), P(x, y, z1), P(-x, y, z1)], n(0, 0, 1)),
            ([P(x, -y, z0), P(x, y, z0), P(x, y, z1), P(x, -y, z1)], n(1, 0, 0)),
            ([P(-x, y, z0), P(-x, -y, z0), P(-x, -y, z1), P(-x, y, z1)], n(-1, 0, 0)),
            ([P(x, y, z0), P(-x, y, z0), P(-x, y, z1), P(x, y, z1)], n(0, 1, 0)),
            ([P(-x, -y, z0), P(x, -y, z0), P(x, -y, z1), P(-x, -y, z1)], n(0, -1, 0))]


class Furniture:
    """Collects furniture as boxes, each face one-sided towards the camera, each with its palette key."""

    def __init__(self, obj, cls):
        self.M = G.Mesh()
        self.obj, self.cls = obj, cls
        self.count = 0
        self.ceiling = None                 # at (e, n) -> the ceiling's height there (the room's storey), or None

    def box(self, cx, cy, z0, lx, ly, lz, ang, col, cls=None):
        if lx <= 0 or ly <= 0 or lz <= 0:
            return
        if self.ceiling is not None:        # under the ceiling at each corner: none rises through a sloping roof
            c, s = math.cos(ang), math.sin(ang)
            top = min(self.ceiling((cx + a * c - b * s, cy + a * s + b * c))
                      for a in (-lx / 2, 0.0, lx / 2) for b in (-ly / 2, 0.0, ly / 2))
            lz = min(lz, top - z0)
            if not np.isfinite(lz) or lz < 0.05:
                return
        g = self.M.new_group()
        for q, nrm in _box(cx, cy, z0, lx, ly, lz, ang):
            if float(nrm @ TO_CAMERA) > 1e-9:
                self.M.quad(*q, self.cls if cls is None else cls, self.obj, f"cutaway.{col}", g)
                self.count += 1

    def done(self):
        return self.M.done()


class Rooms:
    """A slice's rooms: its storeys (each with its role) and, along its first plane, ROOM_M lengths."""

    def __init__(self, region, levels, floor_z, theme, church=None):
        p = region.planes[0]
        n = np.array(p["normal"], float)
        n /= np.linalg.norm(n)
        self.t = np.array([-n[1], n[0]])                    # along the slice
        self.o = np.array(p["origin"], float)
        self.floors = [float(floor_z)] + [float(h) for h in levels]
        self.roles = [THEMES[theme][min(i, len(THEMES[theme]) - 1)] for i in range(len(self.floors))]
        self.church = church                                # the open area (a church): no storeys, no partitions
        self.inside = None                                  # the building's inner footprint: floors are drawn in it only

    def storey(self, z):
        k = np.searchsorted(np.array(self.floors) + 0.05, np.asarray(z, float), side="right") - 1
        return np.clip(k, 0, len(self.floors) - 1)

    def along(self, e, n):
        return (np.column_stack([np.asarray(e, float), np.asarray(n, float)]) - self.o) @ self.t

    def across(self, e, n):
        nrm = np.array([self.t[1], -self.t[0]])
        return (np.column_stack([np.asarray(e, float), np.asarray(n, float)]) - self.o) @ nrm

    def cell(self, e, n):
        """Each point's room in plan: (along, across) numbers of the ROOM_M grid."""
        return np.floor(self.along(e, n) / ROOM_M).astype(np.int64), np.floor(self.across(e, n) / ROOM_M).astype(np.int64)

    def pick(self, k, i, j):
        rooms = ROLES[self.roles[k]]["rooms"]
        return rooms[(i * 3 + j * 5 + k) % len(rooms)]

    def look(self, e, n, z):
        """Each point's (wallpaper, floor, stripes) by its storey's role and its room."""
        k = self.storey(z)
        i, j = self.cell(e, n)
        return [self.pick(ki, ii, jj) for ki, ii, jj in zip(k, i, j)]


def shade_inside(P, nrm, base, cls, rooms: Rooms, pal, CUT, windows=True):
    """Colours of the inside faces by room: walls in wallpaper over a dado, with windows on the outside walls,
    floors in their material, the cut in its own deep red with a hatching. P (m, 3) world points, nrm (m, 3),
    base (m, 3), cls (m,); returns rgb (m, 3)."""
    rgb = np.asarray(base, float).copy()
    if not len(P):
        return rgb
    e, n, z = P[:, 0], P[:, 1], P[:, 2]
    cls = np.asarray(cls)
    looks = rooms.look(e, n, z)
    paper = np.array([x[0] for x in looks]); floor = np.array([x[1] for x in looks]); stripes = np.array([x[2] for x in looks])
    zf = np.array(rooms.floors)[rooms.storey(z)]
    church = shapely.contains_xy(rooms.church, e, n) if rooms.church is not None else np.zeros(len(e), bool)
    zf = np.where(church, rooms.floors[0], zf)
    up = (nrm[:, 2] > 0.7) & np.isin(cls, [CUT["floor"], CUT["slab"]])
    if rooms.inside is not None:                         # a court open to the sky keeps its paving
        up &= shapely.contains_xy(rooms.inside, e, n) | church
    wall = (np.abs(nrm[:, 2]) < 0.3) & np.isin(cls, [CUT["inside_wall"], CUT["slab"], CUT["floor"]])
    # along each wall its own way (stripes and windows run with the wall, not across it)
    tan = np.column_stack([-nrm[:, 1], nrm[:, 0]])
    tl = np.linalg.norm(tan, axis=1, keepdims=True)
    u = np.sum(P[:, :2] * (tan / np.where(tl > 1e-6, tl, 1.0)), axis=1)
    two = lambda name, dark: np.where(dark[:, None], pal(name + "_dark"), pal(name))      # noqa: E731
    pattern = {
        "parquet": lambda: two("floor_parquet", (np.floor(e * 2.5) + np.floor(n * 0.8)) % 2 == 1),
        "marble": lambda: two("floor_marble", (np.floor(e / 0.9) + np.floor(n / 0.9)) % 2 == 1),
        "carpet": lambda: np.broadcast_to(pal("carpet_red"), (len(e), 3)),
        "stone": lambda: two("floor_stone", (np.floor(e / 1.2) + np.floor(n / 0.6)) % 2 == 1),
        "boards": lambda: two("floor_boards", np.floor(rooms.along(e, n) * 3.0) % 2 == 1),
    }
    for f, fn in pattern.items():
        m = up & (floor == f) & ~church
        if m.any():
            rgb[m] = fn()[m]
    m = up & church
    if m.any():
        rgb[m] = pattern["stone"]()[m]
    h = z - zf
    for pp in np.unique(paper):
        m = wall & (paper == pp)
        if not m.any():
            continue
        c = np.broadcast_to(pal(f"paper_{pp}"), (int(m.sum()), 3)).copy()
        st = stripes[m] & (np.floor(u[m] / 0.35) % 2 == 1)
        c[st] *= 0.93
        c = np.where((h[m] < DADO_M + RAIL_M)[:, None], pal("rail_gilt"), c)
        c = np.where((h[m] < DADO_M)[:, None], pal("wainscot"), c)
        if windows:
            win = (np.abs(((u[m] / BAY_M) % 1.0) - 0.5) * BAY_M < WIN_W / 2) & (h[m] > WIN_Z[0]) & (h[m] < WIN_Z[1]) & ~church[m]
            frame = win & ((np.abs(((u[m] / BAY_M) % 1.0) - 0.5) * BAY_M > WIN_W / 2 - 0.08) | (h[m] < WIN_Z[0] + 0.08) | (h[m] > WIN_Z[1] - 0.08)
                           | (np.abs(h[m] - (WIN_Z[0] + WIN_Z[1]) / 2) < 0.04))
            c = np.where(win[:, None], pal("window_inside"), c)
            c = np.where(frame[:, None], pal("window_frame"), c)
            # the church's tall windows: coloured glass
            cw = church[m] & (np.abs(((u[m] / BAY_M) % 1.0) - 0.5) * BAY_M < 0.6) & (h[m] > 2.5) & (h[m] < 9.0)
            c = np.where(cw[:, None], np.where((np.floor(h[m] / 0.6) % 2 == 1)[:, None], pal("glass_red"), pal("glass_blue")), c)
        rgb[m] = c
    m = cls == CUT["cut"]
    if m.any():
        s = rooms.along(e[m], n[m])
        rgb[m] = np.where((np.floor((s + z[m]) / 0.45) % 4 == 0)[:, None], pal("section_hatch"), pal("section_deep"))
    return rgb


def _middle(room):
    c = np.array(room.centroid.coords[0])
    return c if shapely.contains_xy(room, *c) else np.array(room.representative_point().coords[0])


def furnish(Fin, region, rooms: Rooms, obj: int, cls: int, ceiling, wall_cls: int):
    """The furniture of a slice's rooms (a geometry.Mesh dict) and its face count. Fin: the building's inner
    footprint (the church left out); ceiling(z, at): the ceiling's height over a storey's floor z at a point."""
    F = Furniture(obj, cls)
    x0, y0, x1, y1 = (Fin.union(rooms.church) if rooms.church is not None else Fin).bounds
    rp, _ = region.polygon((x0 - 5, y0 - 5, x1 + 5, y1 + 5))
    if rp is None:
        return F.done(), 0
    Rall = Polygon(rp)
    # the rooms seen: the kept rooms behind the cut faces (within SEEN_M of the slice); the slice itself is removed
    # but for its ground floor, which keeps its floor
    near = Fin.intersection(Rall.buffer(SEEN_M, join_style="mitre"))
    R = near
    upper = near.difference(Rall)
    t = rooms.t
    nrm = np.array([t[1], -t[0]])
    ang = math.atan2(t[1], t[0])
    if not R.is_empty:
        env = np.array(R.envelope.exterior.coords).T
        s, w = rooms.along(*env), rooms.across(*env)
        I0, I1 = int(math.floor(s.min() / ROOM_M)), int(math.floor(s.max() / ROOM_M))
        J0, J1 = int(math.floor(w.min() / ROOM_M)), int(math.floor(w.max() / ROOM_M))
        for k, zf in enumerate(rooms.floors):
            role = ROLES[rooms.roles[k]]["furnish"]
            area = R if k == 0 else upper
            for i in range(I0, I1 + 1):
                for j in range(J0, J1 + 1):
                    room = area.intersection(_cell(rooms, i, j))
                    if room.is_empty or room.area < 6.0:
                        continue
                    inner = room.buffer(-0.5)
                    if inner.is_empty:
                        continue
                    c = _middle(inner)
                    top = ceiling(zf, c)                   # the room's own ceiling: none above its roof
                    if not np.isfinite(top) or top - zf < 1.9:
                        continue
                    F.ceiling = lambda at, zf=zf: ceiling(zf, at)
                    _walls(F, room, area, rooms, i, j, zf, ang, wall_cls)
                    _furnish_room(F, role, inner, c, zf, top, ang, t, nrm, i + j)
    F.ceiling = None                                     # the church is open to its roof
    if rooms.church is not None:
        _pews(F, Rall.intersection(rooms.church), rooms, ang, t, nrm)
    return F.done(), F.count


def _cell(rooms, i, j):
    t, nrm = rooms.t, np.array([rooms.t[1], -rooms.t[0]])
    a, b = i * ROOM_M, j * ROOM_M
    P = lambda u, v: rooms.o + t * u + nrm * v      # noqa: E731
    return Polygon([P(a, b), P(a + ROOM_M, b), P(a + ROOM_M, b + ROOM_M), P(a, b + ROOM_M)])


def _walls(F, room, area, rooms, i, j, zf, ang, wall_cls):
    """A room's low walls on its two grid sides at its start (its neighbours draw the others), each with a
    doorway in its middle, where the room meets another of the storey (not at the building's own wall)."""
    t, nrm = rooms.t, np.array([rooms.t[1], -rooms.t[0]])
    a, b = i * ROOM_M, j * ROOM_M
    for p0, d, other in ((rooms.o + t * a + nrm * b, nrm, _cell(rooms, i - 1, j)), (rooms.o + t * a + nrm * b, t, _cell(rooms, i, j - 1))):
        line = shapely.LineString([p0, p0 + d * ROOM_M]).intersection(room.boundary)
        if line.is_empty or area.intersection(other).area < 6.0:
            continue
        for seg in getattr(line, "geoms", [line]):
            if seg.length < 0.5:
                continue
            cc = np.array(seg.coords)
            u = (cc - p0) @ d
            lo_, hi_ = u.min(), u.max()
            mid = (lo_ + hi_) / 2
            wang = ang if d is nrm else ang + math.pi / 2
            for lo, hi in ((lo_, mid - DOOR_M / 2), (mid + DOOR_M / 2, hi_)):
                if hi - lo > 0.3:
                    q = p0 + d * (lo + hi) / 2
                    F.box(q[0], q[1], zf, 0.22, hi - lo, STUB_M, wang, "partition", wall_cls)


def _back(room, c, nrm):
    """The point of the room's back wall behind c (the side away from the camera)."""
    for d in np.arange(0.3, 30, 0.2):
        p = c - nrm * d
        if not shapely.contains_xy(room, *p):
            return p + nrm * 0.15
    return None


def _furnish_room(F, role, room, c, zf, top, ang, t, nrm, r):
    span = 5.5
    if role == "state":
        F.box(c[0], c[1], zf, span, 1.6, 0.02, ang, "carpet_gold")                                   # the carpet
        F.box(c[0], c[1], zf + 0.02, span - 0.4, 1.2, 0.02, ang, "carpet_red")
        if r % 2 == 0:
            F.box(c[0], c[1], zf, 3.0, 1.0, 0.76, ang, "table_wood")                                 # the table
            for k in (-1.5, -0.5, 0.5, 1.5):
                for sd in (-1, 1):
                    p = c + t * (k * 0.7) + nrm * sd * 0.8
                    F.box(p[0], p[1], zf, 0.45, 0.45, 0.46, ang, "upholstery_red")
                    q = c + t * (k * 0.7) + nrm * sd * 1.0
                    F.box(q[0], q[1], zf + 0.46, 0.45, 0.07, 0.6, ang, "chair_gilt")
        else:
            for sd in (-1, 1):                                                                        # two settees
                p = c + nrm * sd * 1.5
                F.box(p[0], p[1], zf, 2.0, 0.8, 0.44, ang, "upholstery_blue")
                q = c + nrm * sd * 1.85
                F.box(q[0], q[1], zf + 0.44, 2.0, 0.12, 0.5, ang, "chair_gilt")
            F.box(c[0], c[1], zf, 0.9, 0.6, 0.45, ang, "table_wood")
        hz = top - 1.2                                                                                # the chandelier
        F.box(c[0], c[1], hz + 0.6, 0.06, 0.06, top - hz - 0.6, ang, "chair_gilt")
        F.box(c[0], c[1], hz, 1.3, 1.3, 0.16, ang + 0.785, "chandelier")
        F.box(c[0], c[1], hz + 0.16, 0.55, 0.55, 0.42, ang + 0.785, "chandelier_glow")
        b = _back(room, c, nrm)
        if b is not None and top - zf > 3.2:                                                          # a portrait
            F.box(b[0], b[1], zf + 1.3, 1.3, 0.06, 1.7, ang, "chair_gilt")
            q = b + nrm * 0.04
            F.box(q[0], q[1], zf + 1.42, 1.06, 0.04, 1.46, ang, "portrait")
    elif role == "hall":
        for k in (-1, 1):                                                                             # two columns
            p = c + t * k * 2.2
            F.box(p[0], p[1], zf, 0.55, 0.55, top - zf, ang, "column_marble")
        for k in (-1, 1):                                                                             # plants in tubs
            p = c + t * k * 3.4 + nrm * 1.2
            F.box(p[0], p[1], zf, 0.5, 0.5, 0.5, ang, "tub")
            F.box(p[0], p[1], zf + 0.5, 0.8, 0.8, 0.9, ang + 0.785, "plant")
        F.box(c[0], c[1], zf, 4.0, 1.6, 0.02, ang, "carpet_red")
    elif role == "plain":
        b = _back(room, c, nrm)
        F.box(c[0], c[1], zf, 1.5, 0.8, 0.75, ang, "table_wood")                                      # a desk
        p = c + nrm * 0.75
        F.box(p[0], p[1], zf, 0.5, 0.5, 0.48, ang, "upholstery_green")
        if b is not None:
            for k in (-1, 1):                                                                         # bookcases
                q = b + t * k * 1.6 + nrm * 0.2
                F.box(q[0], q[1], zf, 1.2, 0.35, 2.0, ang, "bookcase")
                for j in range(4):
                    F.box(q[0] + nrm[0] * 0.18, q[1] + nrm[1] * 0.18, zf + 0.25 + j * 0.45, 1.05, 0.02, 0.3, ang, ("books_a", "books_b")[j % 2])
    elif role == "exhibition":
        for k in (-1, 1):                                                                             # panels
            p = c + t * k * 1.8
            F.box(p[0], p[1], zf, 0.12, 2.2, 2.0, ang, "panel_white")
            q = p - t * 0.07 * k
            F.box(q[0], q[1], zf + 0.6, 0.03, 1.6, 1.1, ang, "portrait")
        F.box(c[0], c[1], zf, 1.2, 0.7, 0.9, ang, "table_wood")                                       # a case
        F.box(c[0], c[1], zf + 0.9, 1.1, 0.6, 0.45, ang, "glass_case")
        for sd in (-1, 1):
            p = c + nrm * sd * 1.6
            F.box(p[0], p[1], zf, 1.6, 0.45, 0.45, ang, "table_wood")                                 # benches


def _pews(F, church, rooms, ang, t, nrm):
    """The church: pews in two blocks either side of an aisle down its middle, across the slice's first plane,
    and an altar at its east end."""
    if church.is_empty or church.area < 10:
        return
    zf = rooms.floors[0]
    c = _middle(church)
    s = rooms.along(*np.array(church.envelope.exterior.coords).T)
    s0, s1 = s.min() + 2.0, s.max() - 4.0
    cw = (np.array(church.envelope.exterior.coords)[:, :2] - c) @ nrm
    half = max(1.5, min(abs(cw.min()), abs(cw.max())) - 1.0)
    for sp in np.arange(s0, s1, 1.05):
        for sd in (-1, 1):
            p = rooms.o + t * sp + nrm * ((c - rooms.o) @ nrm + sd * (0.9 + half / 2))
            if shapely.contains_xy(church, *p):
                F.box(p[0], p[1], zf, 0.42, half - 0.4, 0.45, ang, "pew")
                q = p - t * 0.2
                F.box(q[0], q[1], zf + 0.45, 0.06, half - 0.4, 0.5, ang, "pew")
    a = rooms.o + t * (s1 + 2.0) + nrm * ((c - rooms.o) @ nrm)
    if shapely.contains_xy(church, *a):
        F.box(a[0], a[1], zf, 1.6, 3.0, 0.4, ang, "floor_marble")
        F.box(a[0], a[1], zf + 0.4, 1.0, 2.2, 1.0, ang, "altar")
        F.box(a[0], a[1], zf + 1.4, 0.08, 0.6, 1.2, ang, "chair_gilt")
