"""Shopping streets (spec: v2/docs/specs/extras.md rule 7): every mapped shop, café and bank has a front of its own on the street its door is on, cafés with tables
outside have them, and streets with many shops have pennants and lamps hung across them, tubs of flowers and people. What, where and its name are
OpenStreetMap's; how a front looks goes by its trade and is the drawing's."""
from __future__ import annotations

import json
import zlib
from collections import defaultdict

import numpy as np
import shapely
from shapely.geometry import LineString, Point

from v2.three.extras import kit
from v2.three.extras.kit import BLACK, BLUE, GREEN, ORANGE, RED, SKY, WHITE, YELLOW, letters, text_width
from v2.three.extras.open_roofs import footprint
from v2.three.extras.shapes import rect

ROSE, WINE, TEAL, CREAM, WOOD, NAVY, MINT = (228, 92, 130), (128, 30, 54), (28, 130, 130), (250, 236, 200), (150, 100, 60), (36, 48, 90), (150, 214, 186)
# a trade: (its colour, its letters', the awning's second colour or None: no awning)
TRADES = {"bakery": (ORANGE, WHITE, CREAM), "pastry": (ROSE, WHITE, CREAM), "confectionery": (ROSE, WHITE, WHITE), "chocolate": ((96, 56, 40), CREAM, CREAM), "clothes": (NAVY, WHITE, None),
          "shoes": (BLACK, WHITE, None), "jewelry": (BLACK, YELLOW, None), "optician": (TEAL, WHITE, None), "hairdresser": ((200, 60, 80), WHITE, None), "beauty": (ROSE, WHITE, None),
          "florist": (GREEN, WHITE, WHITE), "butcher": (RED, WHITE, WHITE), "books": ((40, 90, 70), CREAM, CREAM), "supermarket": (GREEN, WHITE, None), "convenience": (ORANGE, WHITE, None),
          "pharmacy": ((30, 160, 90), WHITE, None), "bank": (BLUE, WHITE, None), "cafe": ((120, 60, 40), CREAM, CREAM), "restaurant": (WINE, CREAM, CREAM), "bar": ((60, 40, 80), YELLOW, None),
          "pub": ((30, 80, 60), YELLOW, None), "fast_food": (RED, YELLOW, YELLOW), "ice_cream": (MINT, NAVY, WHITE), "deli": ((170, 120, 40), WHITE, WHITE), "art": (WHITE, BLACK, None),
          "cosmetics": ((190, 120, 180), WHITE, None), "toys": (SKY, YELLOW, YELLOW), "electronics": (SKY, WHITE, None)}
OTHERS = [(TEAL, WHITE, None), ((120, 70, 110), WHITE, None), ((70, 90, 120), WHITE, None), (WINE, WHITE, None), ((90, 110, 60), WHITE, None)]
LIT, DRESS = (255, 226, 150), [(226, 70, 80), (60, 130, 200), (250, 196, 60), (90, 170, 110), (240, 240, 236), (150, 90, 170), (60, 66, 84), (240, 140, 90)]
SKIN, HAIR = [(244, 206, 172), (222, 172, 130), (150, 100, 70), (250, 220, 190)], [(60, 40, 30), (30, 26, 28), (190, 140, 70), (150, 80, 40), (200, 196, 190)]
FOOD = ("cafe", "restaurant", "bar", "pub", "fast_food", "ice_cream", "bank", "pharmacy")
KNOWN = ("Avenue de la Gare", "Avenue de la Liberté")        # shopping streets by name, thin as their shops are mapped (the owner, 31 Dec 2026)
TABLES = ("cafe", "restaurant", "bar", "pub", "ice_cream")


class Streets:
    def __init__(self, J, trees, own=None):
        """own: what the world has already (events.json: terraces, awnings, monuments, works)."""
        self.J, self.S = J, J.shapes
        self.foot = [footprint(b) for b in J.buildings]
        self.F = kit.Fronts(J, self.foot)
        self.trees = shapely.STRtree(shapely.points(trees[:, :2]))
        self.taken = defaultdict(list)                       # what this makes, by squares of 8 m
        self.count = defaultdict(int)
        own = own or {}
        self.awnings = np.array([o[1:3] for o in own.get("street", {}).get("awnings", [])] or [[0, 0]], float)
        for part, r in ((own.get("street", {}).get("terraces", []), 1.75), (own.get("monuments", {}).get("objects", []), 2.5), (own.get("works", {}).get("objects", []), 2.5)):
            for o in part:
                self.take(Point(o[1:3]).buffer(r * max(o[6] if len(o) > 6 else 1, 1), 4))
        self.sides, self.doors, self.door_tree = {}, [], None

    def z(self, p):
        return float(self.J.ground.at([np.asarray(p, float)[:2]])[0])

    def cells(self, g):
        x0, y0, x1, y1 = (int(v // 8) for v in g.bounds)
        return [(x, y) for x in range(x0, x1 + 1) for y in range(y0, y1 + 1)]

    def take(self, g):
        for c in self.cells(g):
            self.taken[c].append(g)

    def room(self, g, take=True, trunk=0.7):
        """Nothing stands here yet: no house, carriageway, tree or thing made before."""
        if not self.F.free(g, 0.5) or len(self.trees.query(g.buffer(trunk), "intersects")):
            return False
        if any(q.intersects(g) for c in self.cells(g) for q in self.taken[c]):
            return False
        if take:
            self.take(g)
        return True

    def open_sides(self, j):
        """A house's sides that look on a street or a square: (a, along, outward, length, the way's distance and number)."""
        if j not in self.sides:
            out = []
            for a, b, n, size in self.F.sides(j, 3.0):
                m = (a + b) / 2
                if any(i != j and self.foot[i].area > 15 for i in self.F.tree.query(LineString([m + n * 0.8, m + n * 3.5]), "intersects")):
                    continue
                k = self.F.roads.query_nearest(Point(m + n * 2), max_distance=22)
                if len(k):
                    k = int(k[0])
                    out.append((a, (b - a) / size, n, size, self.F.lines[k].distance(Point(m)), k))
            self.sides[j] = out
        return self.sides[j]

    # ------------------------------------------------------------------------------------------------ fronts
    def fronts(self, shops):
        """Each shop's piece of wall: beside its neighbours', never over them."""
        walls = defaultdict(list)
        for t, g in shops:
            p = np.asarray(g.representative_point().coords[0])
            j = self.F.building(Point(p), 6)
            S = self.open_sides(j) if j is not None else []
            if not S:
                continue
            k = min(range(len(S)), key=lambda i: LineString([S[i][0], S[i][0] + S[i][1] * S[i][3]]).distance(Point(p)) + 0.5 * S[i][4])
            walls[j, k].append((float(np.clip((p - S[k][0]) @ S[k][1], 1.5, S[k][3] - 1.5)), t))
        for (j, k), L in walls.items():
            a, u, n, size, _, way = self.sides[j][k]
            L.sort(key=lambda q: q[0])
            at = [q[0] for q in L]
            room = size - 0.6
            if len(L) * 2.6 > room:                                                       # (more shops than the wall holds: those behind it have no front)
                L = L[:max(1, int(room // 2.6))]
                at = at[:len(L)]
            edge = [0.3, *((x + y) / 2 for x, y in zip(at[:-1], at[1:])), size - 0.3]
            if min(np.diff(edge)) < 2.4:
                edge = list(np.linspace(0.3, size - 0.3, len(L) + 1))
            for i, (_, t) in enumerate(L):
                lo, hi = edge[i] + 0.12, edge[i + 1] - 0.12
                c = np.clip(at[i], lo, hi)
                w = min(hi - lo, 9.0)
                c = np.clip(c, lo + w / 2, hi - w / 2)
                self.front(j, t, a + u * c, u, n, w, way)

    def front(self, j, t, m, u, n, w, way):
        S, b = self.S, self.J.buildings[j]
        kind = t.get("amenity") if t.get("amenity") in FOOD else t.get("shop", "")
        key = zlib.crc32(t.get("name", kind).encode())
        col, ink, cloth = TRADES.get(kind, OTHERS[key % len(OTHERS)])
        z = self.z(m + n * 0.6)
        zs = [self.z(m + n * 0.6 + u * s * w / 2) for s in (-1, 1)]
        if np.ptp(zs) > 1.2 or b["ridge_z"] - z < 3.4:
            return
        z = max(zs)
        S.thing(m + n)
        o = m + n * 0.12
        S.box(o, u, (w, 0.24), min(zs) - 0.3, z + 3.45, col, top=col)                      # the front: a frame in the trade's colour
        door, glass = (0.95 if w < 3.4 else 1.15), []
        side = 1 if key % 2 else -1
        x0, x1 = -w / 2 + 0.16, w / 2 - 0.16
        d0, d1 = (x1 - door, x1) if side > 0 else (x0, x0 + door)
        g0, g1 = (x0, d0 - 0.14) if side > 0 else (d1 + 0.14, x1)
        k = max(1, round((g1 - g0) / 1.6))
        for i in range(k):
            glass.append((g0 + (g1 - g0) * i / k + 0.04, g0 + (g1 - g0) * (i + 1) / k - 0.04, 0.5))
        glass.append((d0, d1, 0.06))
        self.doors.append(m + u * (d0 + d1) / 2 + n * 0.8)
        vacant = kind == "vacant"
        S.glow = not vacant
        f = m + n * 0.255
        for p, q, h in glass:
            c = (190, 194, 200) if vacant else (112, 176, 210)
            S.quad([*(f + u * p), z + h], [*(f + u * q), z + h], [*(f + u * q), z + 2.55], [*(f + u * p), z + 2.55], c)
        S.glow = False
        if not vacant:                                                                    # what is shown in it
            for i in range(int((g1 - g0) / 0.8)):
                x = g0 + 0.5 + i * 0.8
                c = DRESS[(key + i * 3) % len(DRESS)]
                h = 1.25 if kind in ("clothes", "shoes", "cosmetics") else 0.45
                S.quad(*[[*(m + n * 0.28 + u * (x + a)), z + 0.52 + b] for a, b in ((-0.18, 0), (0.18, 0), (0.18, h), (-0.18, h))], c)
        name = kit.plain(t.get("name", ""))
        name = name if len(name) <= 16 else name[:16].rsplit(" ", 1)[0]
        if name and not vacant:
            high = min(0.5, (w - 0.4) / max(text_width(name, 1.0), 0.1))
            if high > 0.2:
                S.glow = True
                letters(S, name, m + n * 0.24, u, z + 2.98 - high / 2 + 0.05, high, ink, n, 0.02)
                S.glow = False
        self.count["fronts"] += 1
        if cloth is not None and w > 2.4 and self.free_air(m, u, n, w) and np.hypot(*(self.awnings - m).T).min() > w / 2 + 1.5:                    # the awning, striped
            k = max(2, round(w / 0.55))
            out, z0, z1 = 1.35, z + 2.35, z + 2.86
            for i in range(k):
                p, q = -w / 2 + w * i / k, -w / 2 + w * (i + 1) / k
                c = col if i % 2 else cloth
                a, e = m + n * 0.25, m + n * (0.25 + out)
                S.quad([*(e + u * p), z0], [*(e + u * q), z0], [*(a + u * q), z1], [*(a + u * p), z1], c)
                S.quad([*(e + u * p), z0 - 0.28], [*(e + u * q), z0 - 0.28], [*(e + u * q), z0], [*(e + u * p), z0], c)
            self.count["awnings"] += 1
        elif key % 3 == 0 and not vacant:                                                 # a sign standing out from the wall
            c = m + u * side * (w / 2 - 0.1) * -1 + n * 0.75
            S.box(c, n, (0.9, 0.12), z + 3.5, z + 4.4, col, bottom=True)
            S.beam([*(c - n * 0.6), z + 4.5], [*(c + n * 0.45), z + 4.5], 0.05, 0.05, BLACK)
        if kind == "pharmacy":                                                            # the green cross
            S.glow = True
            c = m + n * 0.9 + u * (w / 2 - 0.2)
            S.box(c, n, (1.1, 0.16), z + 4.0, z + 4.4, (40, 210, 110), bottom=True)
            S.box(c, n, (0.4, 0.17), z + 3.65, z + 4.75, (40, 210, 110), bottom=True)
            S.glow = False
        if kind == "florist":
            for i in range(4):
                p = m + n * (0.9 + 0.5 * (i % 2)) + u * (0.55 * i - 0.9) * -side
                if self.room(Point(p).buffer(0.25)):
                    self.tub(p, 0.22, 0.35, key + i)
        quiet = self.F.ways[way]["cls"] in ("pedestrian", "living_street", "footway")
        if t.get("outdoor_seating") == "yes" or (kind in TABLES and quiet and t.get("outdoor_seating") != "no"):
            self.terrace(t, m, u, n, w, col, cloth or WHITE, key, way, 3 if t.get("outdoor_seating") == "yes" else 1)

    def free_air(self, m, u, n, w):
        return not any(self.foot[i].area > 5 for i in self.F.tree.query(rect(m + n * 1.0, u, w * 0.9, 1.0), "intersects"))

    def tub(self, p, r, h, key):
        S, z = self.S, self.z(p)
        S.thing(p)
        S.round(p, [(z - 0.2, r * 0.8), (z + h, r)], (150, 84, 60), 8)
        for i in range(5):
            a = i * 1.257 + key
            q = np.asarray(p) + r * 0.5 * np.array([np.cos(a), np.sin(a)])
            S.round(q, [(z + h, r * 0.35), (z + h + r * 0.7, r * 0.55), (z + h + r * 1.2, 0.04)], [(62, 128, 56), DRESS[(key + i % 2) % 6]], 5)

    # ------------------------------------------------------------------------------------------------ tables and people
    def person(self, p, turn, key, seat=None):
        """Someone standing, walking or sitting (seat: its height): there while places are open."""
        S, r = self.S, np.random.default_rng(key)
        layer = S.layer
        if seat is None:
            S.thing(p)
        S.layer = "transport"                                       # (so small, an outline would be all one sees)
        z = self.z(p) if seat is None else seat
        u = np.array([np.cos(turn), np.sin(turn)])
        v, p = np.array([-u[1], u[0]]), np.asarray(p, float)[:2]
        top, low, skin, hair = DRESS[r.integers(8)], DRESS[r.integers(8)], SKIN[r.integers(4)], HAIR[r.integers(5)]
        tall = r.uniform(0.92, 1.08)
        S.guests = True
        if seat is None:
            step = r.uniform(0.05, 0.22)
            for s in (-1, 1):
                S.beam([*(p + v * s * 0.09 + u * s * step), z], [*(p + v * s * 0.08), z + 0.85 * tall], 0.15, 0.15, low, ends=False)
            hip = z + 0.8 * tall
        else:
            for s in (-1, 1):
                S.beam([*(p + v * s * 0.1), z + 0.06], [*(p + v * s * 0.1 + u * 0.42), z + 0.06], 0.15, 0.15, low, ends=False)
                S.beam([*(p + v * s * 0.1 + u * 0.42), z + 0.05], [*(p + v * s * 0.1 + u * 0.45), z - 0.42], 0.12, 0.12, low, ends=False)
            hip = z
        S.round(p, [(hip, 0.16), (hip + 0.4 * tall, 0.22), (hip + 0.58 * tall, 0.1)], top, 5, turn)
        for s in (-1, 1):
            a, b = p + v * s * 0.21, p + v * s * 0.25 + u * r.uniform(0, 0.25)
            S.quad([*(a - u * 0.05), hip + 0.5 * tall], [*(b - u * 0.05), hip + 0.05], [*(b + u * 0.05), hip + 0.05], [*(a + u * 0.05), hip + 0.5 * tall], top)
        S.round(p, [(hip + 0.57 * tall, 0.08), (hip + 0.74 * tall, 0.13), (hip + 0.88 * tall, 0.06)], [skin, hair], 5, turn)
        S.guests, S.layer = False, layer
        self.count["people"] += 1

    def terrace(self, t, m, u, n, w, col, cloth, key, way, most):
        """Tables with chairs under parasols before a café, where there is room; a way is left to walk."""
        S, line, wide = self.S, self.F.lines[way], self.F.ways[way]["width"]
        S.outside = True
        kind, made = zlib.crc32(b"%d" % (key % 7)) % 3, 0
        for row in range(3):
            for i in np.argsort(np.abs(np.arange(-4, 5))) - 4:
                if made >= most * 3:
                    break
                p = m + n * (2.7 + row * 2.7) + u * i * 2.6
                g = rect(p, u, 2.3, 2.3)
                if abs(i * 2.6) > w / 2 + (4 if most > 1 else 0) or line.distance(g) < min(1.3, wide / 2 - 1.0) or not self.room(g):
                    continue
                z = self.z(p)
                S.thing(p)
                S.round(p, [(z + 0.68, 0.42), (z + 0.74, 0.42)], WHITE, 10)
                S.round(p, [(z, 0.05), (z + 2.75, 0.04)], WOOD, 5)
                k = 8
                for a in range(k):                                                        # the parasol: panels of two colours
                    r = [np.array([np.cos(x), np.sin(x)]) * 1.35 for x in (a * 2 * np.pi / k, (a + 1) * 2 * np.pi / k)]
                    c = (col if a % 2 or kind == 0 else cloth)
                    S.tri([[*(p + r[0]), z + 2.2], [*(p + r[1]), z + 2.2], [*p, z + 2.85]], c)
                    S.quad([*(p + r[0]), z + 2.02], [*(p + r[1]), z + 2.02], [*(p + r[1]), z + 2.2], [*(p + r[0]), z + 2.2], c)
                for q in range(4):
                    a = q * np.pi / 2 + np.arctan2(u[1], u[0]) + np.pi / 4
                    v = np.array([np.cos(a), np.sin(a)])
                    c = p + v * 0.82
                    w2 = np.array([-v[1], v[0]]) * 0.21
                    S.box(c, v, (0.42, 0.42), z + 0.4, z + 0.46, WOOD)
                    b = c + v * 0.2
                    S.quad([*(b - w2), z + 0.46], [*(b + w2), z + 0.46], [*(b + w2), z + 0.9], [*(b - w2), z + 0.9], WOOD)
                    for s in (-1, 1):
                        b = c + v * 0.17 * s
                        S.quad([*(b - w2 * 0.8), z], [*(b + w2 * 0.8), z], [*(b + w2 * 0.8), z + 0.4], [*(b - w2 * 0.8), z + 0.4], WOOD)
                    if (key + made * 5 + q * 3) % 5 < 3:
                        self.person(c, a + np.pi, key + made * 17 + q, z + 0.46)
                made += 1
                self.count["tables"] += 1
        S.outside = False

    # ------------------------------------------------------------------------------------------------ the streets
    def shopping(self, shops, name, ways):
        """A street of shops: pennants and lamps across it, tubs of flowers, people."""
        S = self.S
        flags = [(214, 40, 60), WHITE, SKY] if zlib.crc32(name.encode()) % 2 else [(250, 190, 50), (226, 80, 120), (60, 160, 190), (110, 180, 90)]
        for i in ways:
            line, e = self.F.lines[i], self.F.ways[i]
            quiet = e["cls"] in ("pedestrian", "living_street", "footway")
            for s in np.arange(5.0, line.length, 6.0):
                p = np.asarray(line.interpolate(s).coords[0])
                q = np.asarray(line.interpolate(min(s + 1, line.length)).coords[0]) - np.asarray(line.interpolate(max(s - 1, 0)).coords[0])
                if np.hypot(*q) < 0.5 or not len(self.near.query(Point(p), "dwithin", 28)):
                    continue
                u = q / np.hypot(*q)
                v = np.array([-u[1], u[0]])
                ends = [self.wall(p, v * d) for d in (-1, 1)]
                step, r = round((s - 5) / 6), np.random.default_rng(int(p[0] * 13 + p[1] * 7) % 2 ** 31)
                if quiet and step % 2 == 1 and all(ends) and np.hypot(*(ends[0][0] - ends[1][0])) < 17:
                    self.garland(ends, flags)
                side = 1 if step % 2 else -1
                if quiet and step % 2 == 0 and ends[side > 0]:
                    c = ends[side > 0][0] - v * side * 1.1
                    if np.hypot(*(c - p)) > 1.2 and self.room(Point(c).buffer(0.55)) and self.clear_of_doors(c):
                        self.tub(c, 0.45, 0.6, step)
                        self.count["tubs"] += 1
                for a in range(int(r.integers(1, 4)) if quiet else int(r.integers(0, 3))):
                    d = r.uniform(-1, 1) * 2.0 if quiet else (e["width"] / 2 + r.uniform(0.9, 1.8)) * r.choice([-1, 1])
                    c = p + v * d + u * r.uniform(-3, 3)
                    g = Point(c).buffer(0.35)
                    if self.room(g):
                        self.person(c, np.arctan2(u[1], u[0]) + (np.pi if r.random() < 0.5 else 0) + r.normal(0, 0.3), int(r.integers(1 << 30)))
        self.count["shopping streets"] += 1

    def clear_of_doors(self, c):
        self.door_tree = self.door_tree or shapely.STRtree(shapely.points(np.array(self.doors)))
        return not len(self.door_tree.query(Point(c), "dwithin", 1.5))

    def wall(self, p, v, far=9.0):
        """Where a line across the street meets a house: (place, how high its wall goes there)."""
        line = LineString([p, p + v * far])
        hit = [(line.intersection(self.foot[i].boundary), i) for i in self.F.tree.query(line, "intersects") if self.foot[i].area > 25]
        hit = [(Point(p).distance(g), i) for g, i in hit if not g.is_empty]
        if not hit:
            return None
        d, i = min(hit)
        return (p + v * d, self.J.buildings[i]["eave_z"]) if d > 1.5 else None

    def garland(self, ends, flags):
        S = self.S
        a, b = ends[0][0], ends[1][0]
        z = self.z((a + b) / 2)
        h = min(ends[0][1] - 0.6, ends[1][1] - 0.6, z + 11.0)
        if h < z + 5.2:
            return
        S.thing((a + b) / 2, "transport")
        n = max(5, round(np.hypot(*(b - a)) / 0.95))
        x = np.linspace(0, 1, n + 1)
        P = np.column_stack([a + np.outer(x, b - a), h - 0.9 * 4 * x * (1 - x)])
        side = np.array([(b - a)[1], -(b - a)[0], 0]) / np.hypot(*(b - a))
        for i in range(n):
            S.beam(P[i], P[i + 1], 0.04, 0.04, BLACK)
            c, d = P[i] * 0.88 + P[i + 1] * 0.12, P[i] * 0.12 + P[i + 1] * 0.88
            S.tri([[c, (c + d) / 2 - [0, 0, 1.0], d]], flags[i % len(flags)])
            S.glow = True
            q = P[i + 1] + side * 0.02
            S.round(q[:2], [(q[2] - 0.26, 0.06), (q[2] - 0.13, 0.15), (q[2] - 0.02, 0.05)], LIT, 5)
            S.glow = False
        self.count["garlands"] += 1


def shopping_streets(J):
    """The fronts of every mapped shop, then the streets with many of them."""
    own = J.world / "events.json"
    T = Streets(J, J.trees(), json.loads(own.read_text()) if own.exists() else None)
    found = J.inside(J.osm.where(lambda t: ("shop" in t and t["shop"] not in ("mall", "car", "car_repair", "trade", "no")) or t.get("amenity") in FOOD))
    malls = [g for *_, g in J.inside(J.osm.where(lambda t: t.get("shop") == "mall" and t.get("name")))]
    level = lambda t: t.get("level", "0").split(";")[0] in ("0", "", "0.5")                # noqa: E731
    shops = [(t, g) for _, t, g in found if level(t) and t.get("indoor") not in ("yes", "room") and not any(m.contains(g.representative_point()) for m in malls)]
    T.fronts(shops)
    # a street is a shopping street when it has six shops and more than five to a hundred metres, or fourteen and more than two (an avenue is mapped a way each side)
    T.near = shapely.STRtree([g.representative_point() for _, g in shops])
    by, ways = defaultdict(int), defaultdict(list)
    for i, e in enumerate(T.F.ways):
        if e["name"]:
            ways[e["name"]].append(i)
    for t, g in shops:
        k = T.F.roads.query_nearest(g.representative_point(), max_distance=25)
        for name in {T.F.ways[i]["name"] for i in k} - {""}:
            by[name] += 1
    J.shopping = []
    for name in sorted({*by, *(k for k in KNOWN if k in ways)}):
        n = by[name]
        long = sum(T.F.lines[i].length for i in ways[name])
        if name in KNOWN or n >= 6 and (n / long > 0.05 or n >= 14 and n / long > 0.02):
            T.shopping(shops, name, ways[name])
            J.shopping.append(name)
    for name in J.shopping:
        i = max(ways[name], key=lambda i: T.F.lines[i].length)
        c = T.F.lines[i].interpolate(0.5, normalized=True)
        J.at.append(["street", name, round(c.x, 1), round(c.y, 1), 0.7, -0.7])
    J.said["shopping_streets"] = dict(T.count)
