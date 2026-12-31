"""Places told by their own things (spec: v2/docs/specs/extras.md rule 5): petrol, police, hospitals, fire stations, stadiums, shopping centres, gardens and
fountains, public and European buildings, embassies. What and where is OpenStreetMap's; walls, roofs and heights are the official model's."""
from __future__ import annotations

import numpy as np
import shapely
from shapely.geometry import LineString, Point

from v2.three.extras import kit
from v2.three.extras.kit import BLACK, BLUE, GREEN, ORANGE, RED, SKY, STEEL, WHITE, YELLOW, board, flag, letters, text_width, vehicle
from v2.three.extras.open_roofs import footprint
from v2.three.extras.shapes import polygons, rect

BRANDS = {"SHELL": (YELLOW, RED), "Q8": (BLUE, WHITE), "ARAL": ((0, 120, 200), WHITE), "TOTALENERGIES": (RED, WHITE), "TOTAL": (RED, WHITE), "ESSO": (WHITE, (200, 30, 40)), "GULF": (ORANGE, WHITE)}
STONE, HEDGE, SOIL, WATER = (214, 204, 184), (62, 128, 56), (128, 92, 62), (70, 156, 210)
BLOOMS = [(232, 70, 90), (250, 200, 60), (240, 240, 236), (170, 90, 190), (250, 130, 60), (240, 120, 170)]


class Places:
    def __init__(self, J):
        self.J, self.S, self.z = J, J.shapes, lambda p: float(J.ground.at([np.asarray(p, float)[:2]])[0])
        self.foot = [footprint(b) for b in J.buildings]
        self.F = kit.Fronts(J, self.foot)
        self.water = J.water
        self.count, self.signed, self.at = {}, set(), []

    def did(self, kind, n=1):
        self.count[kind] = self.count.get(kind, 0) + n

    def note(self, kind, name, m, n):
        """Where a place is and which way its front looks (for whoever checks the pictures)."""
        self.at.append([kind, name, round(float(m[0]), 1), round(float(m[1]), 1), round(float(n[0]), 2), round(float(n[1]), 2)])

    def top(self, j):
        """Where a building's walls end (their most usual top)."""
        b = self.J.buildings[j]
        return min(b["eave_z"], b["ridge_z"]) if b["eave_z"] - b["ground_z"] > 2.5 else b["ridge_z"]

    def wall_top(self, j, m, n):
        """The top of the wall at the front: the model's own there."""
        best = None
        for w in self.J.buildings[j]["walls"]:
            P = np.asarray(w["ring"], float)
            s = LineString(P[:, :2]) if len(P) > 1 else None
            if s is not None and s.length > 1 and s.distance(Point(m)) < 0.9:
                best = max(best or -1e9, P[:, 2].max())
        return best if best is not None else self.top(j)

    def name_on(self, j, text, near=None, col=BLUE, ink=WHITE, high=0.9, low=3.0, roof=False, thick=0.3):
        """A name on a building's front: on a board over the door, or in letters along the top of the wall."""
        if j is None or (j, text) in self.signed:
            return None
        f = self.F.front(j, near)
        if not f:
            return None
        self.signed.add((j, text))
        m, u, n, size = f
        self.note("sign", text, m, n)
        z = self.z(m + n)
        top = self.wall_top(j, m, n)
        high = min(high, (size - 1) / max(text_width(text, 1.0) + 1.1, 1), max((top - z) * 0.22, 0.35))
        self.S.thing(m + n)
        if roof:
            board(self.S, text, m, u, max(top - high * 2.0, z + 2.6), high, (250, 248, 242), ink, n, thick=0.3)
        else:
            board(self.S, text, m, u, min(z + low, top - high * 1.8), high, col, ink, n, thick=thick)
        return m, u, n, size, z, top

    def in_front(self, f, size, away=(3.5, 5.5, 8, 11), shift=(0, 4, -4, 8, -8, 13, -13), along=True):
        """A free place before a front for a thing of this size (length, width)."""
        m, u, n, *_ = f
        for d in away:
            for s in shift:
                if abs(s) > f[3] / 2 + 8:
                    continue
                p = m + n * d + u * s
                if self.F.free(rect(p, u if along else n, size[0] + 0.5, size[1] + 0.5)) and self.z(p) - self.z(m + n) < 1.2:
                    return p
        return None

    def flags(self, f, kinds, away=(3.0, 4.5, 6.5)):
        """A row of flags beside the door."""
        m, u, n, size, *_ = f
        for s in (0.28, -0.28, 0.0):
            for d in away:
                ps = [m + n * d + u * (s * size + (i - (len(kinds) - 1) / 2) * 2.3) for i in range(len(kinds))]
                if all(self.F.free(Point(p).buffer(0.3), 0.6) for p in ps):
                    for p, k in zip(ps, kinds):
                        self.S.thing(p)
                        flag(self.S, p, self.z(p), k, 8.5)
                    return self.did("flags", len(ps))
        return None

    # -------------------------------------------------------------------------------------------- petrol
    def petrol(self, t, g, canopies):
        """Pumps on islands under the canopy, its edge in the brand's colour, and the mast with the prices."""
        S, brand = self.S, kit.plain((t.get("brand") or t.get("name") or "FUEL").split(" ")[0])
        col, ink = BRANDS.get(brand, (GREEN, WHITE))
        if "service" in t.get("name", "") or "incendie" in t.get("operator", ""):
            return                                                                        # (a yard's own pumps)
        near = [c for c in canopies if c.distance(g) < 35 and c.area > 40]
        self.did("petrol")
        mid = None
        for c in sorted(near, key=lambda c: -c.area / (5 + c.distance(g)))[:2]:
            q = np.asarray(c.minimum_rotated_rectangle.exterior.coords)
            e = np.diff(q[:3], axis=0)
            L = np.hypot(*e.T)
            k = int(L.argmax())
            u, v, mid = e[k] / L[k], e[1 - k] / L[1 - k], q[:4].mean(0)
            j = self.F.building(c, 1)
            edges = [mid + s * v * L[1 - k] / 2 for s in (-1, 1)] + [mid + s * u * L[k] / 2 for s in (-1, 1)]
            roof = self.z(mid) + 5.2
            if j is not None and self.foot[j].intersection(c).area > 0.4 * c.area:
                roof = float(np.median([self.wall_top(j, e, None) for e in edges]))
            S.thing(mid)
            S.glow = True
            for p in polygons(c.buffer(0.25, join_style="mitre")):                        # the brand's band round the canopy's edge
                S.sides(p, roof - 0.75, roof + 0.2, col)
                S.sides(p.buffer(0.03, join_style="mitre"), roof - 0.5, roof - 0.38, ink)
            for s in (-1, 1):                                                             # its name on both long sides
                w = v * s * (L[1 - k] / 2 + 0.3)
                letters(S, brand, mid + w, u * -s if np.cross(np.append(u, 0), np.append(v, 0))[2] > 0 else u * s, roof - 0.68, 0.72, ink if ink != col else WHITE, v * s, 0.05)
            S.glow = False
            rows = 1 if L[1 - k] < 9 else 2
            for r in range(rows):
                for i in range(max(1, int(L[k] // 7))):
                    p = mid + v * (r - (rows - 1) / 2) * min(7.0, L[1 - k] / 2) + u * (i - (max(1, int(L[k] // 7)) - 1) / 2) * 6.5
                    self.pump(p, u, col)
        if mid is None:
            f = self.F.front(self.F.building(g, 25)) if self.F.building(g, 25) is not None else None
            p = self.in_front(f, (4, 1.6)) if f else np.asarray(g.centroid.coords[0])
            if p is None:
                return
            for s in (-1.2, 1.2):
                self.pump(p + (f[1] if f else np.array([1.0, 0])) * s, f[1] if f else np.array([1.0, 0]), col)
            mid, u = p, f[1] if f else np.array([1.0, 0])
        self.note("petrol", brand, mid, (0.7, -0.7))
        self.mast(mid, col, ink, brand)

    def pump(self, p, u, col):
        S, z = self.S, self.z(p)
        S.thing(p)
        S.box(p, u, (3.4, 1.1), z - 0.2, z + 0.16, (222, 220, 212))
        S.box(p, u, (1.1, 0.6), z + 0.16, z + 1.7, WHITE)
        S.box(p, u, (1.14, 0.64), z + 1.7, z + 2.15, col)
        v = np.array([-u[1], u[0]])
        for s in (-1, 1):
            S.box(p + v * s * 0.31, u, (0.7, 0.04), z + 1.2, z + 1.6, (54, 84, 110))
            S.box(p + v * s * 0.34 + u * 0.36, u, (0.12, 0.1), z + 0.7, z + 1.25, BLACK)

    def mast(self, mid, col, ink, brand):
        """The prices, by the street."""
        S = self.S
        for d in (9, 12, 15, 19, 24):
            for a in np.arange(12) * np.pi / 6:
                p = mid + d * np.array([np.cos(a), np.sin(a)])
                if self.F.free(Point(p).buffer(1.1), 0.6) and self.F.roads.query_nearest(Point(p), max_distance=9).size:
                    u, z = np.array([np.cos(np.pi / 4), np.sin(np.pi / 4)]), self.z(p)
                    n = np.array([u[1], -u[0]])
                    S.thing(p)
                    S.box(p, u, (1.9, 0.35), z - 0.3, z + 5.6, WHITE)
                    S.glow = True
                    S.box(p, u, (1.94, 0.39), z + 4.0, z + 5.6, col)
                    for s in (-1, 1):
                        letters(S, brand[:5], p + n * s * 0.2, u * s, z + 4.55, min(0.55, 1.7 / text_width(brand[:5], 1)), ink, n * s, 0.02)
                        for i, tone in enumerate((GREEN, BLACK, BLUE)):
                            S.box(p + n * s * 0.185, u, (1.5, 0.03), z + 1.2 + i * 0.85, z + 1.75 + i * 0.85, tone)
                    S.glow = False
                    return

    # -------------------------------------------------------------------------------------------- blue light
    def police(self, t, g):
        j = self.F.building(g)
        f = self.name_on(j, "POLICE", np.asarray(g.representative_point().coords[0]) if g.area < 1 else None, BLUE, WHITE, 0.75)
        if not f:
            return
        self.did("police")
        m, u, n, size, z, top = f
        self.S.thing(m + n)
        w = min(size * 0.45, text_width("POLICE", 0.75) / 2 + 1.0)
        c = m + u * w + n * 0.45                                                          # the blue lamp by the door
        self.S.beam([*(m + u * w), z + 3.6], [*c, z + 3.6], 0.08, 0.08, STEEL)
        self.S.round(c, [(z + 3.2, 0.16), (z + 3.3, 0.24), (z + 3.75, 0.24), (z + 3.9, 0.1)], (60, 140, 255), 8)
        for i in range(2):
            p = self.in_front(f, (4.5, 1.9), shift=(i * 5.6 - 2.8, i * 5.6 + 3, i * -5.6 - 4, 10 + 6 * i))
            if p is not None:
                self.S.thing(p)
                vehicle(self.S, p, u, self.z(p) + 0.03, (4.5, 1.85, 1.5), WHITE, (BLUE, ORANGE), (60, 140, 255))

    def fire(self, t, g, big=False):
        """Red folding doors along the front, a name over them, an engine before one."""
        j = self.F.building(g)
        if j is None:
            return
        f = self.name_on(j, "CGDIS" if big else "POMPJEEN", None, RED, WHITE, 1.3 if big else 0.7, 5.2 if big else 4.3)
        if not f:
            return
        self.did("fire")
        S, (m, u, n, size, z, top) = self.S, f
        doors = int(np.clip((size - 1.5) // 5.0, 1, 12 if big else 4))
        high = min(4.0, top - z - 0.8)
        for i in range(doors):
            p = m + u * (i - (doors - 1) / 2) * 5.0
            z0 = self.z(p + n)
            S.thing(p + n)
            S.box(p + n * 0.12, u, (4.3, 0.24), z0 - 0.2, z0 + high + 0.15, (236, 234, 228))
            S.box(p + n * 0.16, u, (3.8, 0.24), z0 - 0.1, z0 + high, RED)
            for k in range(1, 4):
                S.box(p + n * 0.18 + u * (k - 2) * 0.95, u, (0.06, 0.24), z0, z0 + high, (150, 28, 30))
            S.box(p + n * 0.18, u, (3.5, 0.24), z0 + high * 0.55, z0 + high * 0.75, (110, 164, 200))
        for i in range(3 if big else 1):
            p = self.in_front(f, (7.8, 2.6), away=(6, 8, 10, 13), shift=[(i - 1) * 5.0 if big else 0, 5 + 5 * i, -5 - 5 * i], along=False)
            if p is not None:
                S.thing(p)
                zz = self.z(p) + 0.03
                vehicle(S, p, n, zz, (7.8, 2.45, 3.0), RED, (WHITE, YELLOW), (60, 140, 255), 0.24)
                for s in (-0.45, 0.45):                                                    # the ladder on its back
                    q = np.array([-n[1], n[0]]) * s
                    S.beam([*(p - n * 3.6 + q), zz + 3.2], [*(p + n * 2.4 + q), zz + 3.45], 0.1, 0.12, STEEL)
                for k in range(9):
                    q = p - n * (3.4 - k * 0.7)
                    S.beam([*(q + np.array([-n[1], n[0]]) * 0.45), zz + 3.22 + k * 0.028], [*(q - np.array([-n[1], n[0]]) * 0.45), zz + 3.22 + k * 0.028], 0.07, 0.07, STEEL)

    def hospital(self, t, g):
        name = kit.plain(t.get("name", "")).replace("CENTRE HOSPITALIER DE LUXEMBOURG", "CHL")
        f = self.name_on(self.F.building(g), name, None, ink=(30, 110, 170), high=2.0, roof=True)
        if not f:
            return
        self.did("hospitals")
        S, (m, u, n, size, z, top) = self.S, f
        p = self.in_front(f, (1.4, 1.4), away=(5, 8, 11, 14))
        if p is not None:                                                                 # the H one follows by road
            z = self.z(p)
            S.thing(p)
            S.box(p, u, (0.3, 0.2), z - 0.2, z + 2.6, STEEL)
            S.box(p, u, (2.0, 0.24), z + 2.6, z + 4.6, BLUE, bottom=True)
            for s in (-1, 1):
                letters(S, "H", p + n * s * 0.12, u * s, z + 2.9, 1.4, WHITE, n * s, 0.02)
        for i in range(2):
            p = self.in_front(f, (5.8, 2.2), away=(4.5, 7, 10), shift=(7 * i - 3, 7 * i + 5, -7 * i - 9))
            if p is not None:
                S.thing(p)
                vehicle(S, p, u, self.z(p) + 0.03, (5.8, 2.1, 2.7), YELLOW, (RED, WHITE), (60, 140, 255), 0.26)

    def helipad(self, g, roofs):
        """A landing place, on its roof where it is on one."""
        c = np.asarray(g.centroid.coords[0])
        r = float(np.clip(np.sqrt(max(g.area, 80) / np.pi) * 0.92, 5, 11))
        z = roofs(c) + 0.35
        S = self.S
        S.thing(c)
        S.round(c, [(z - 0.35, r), (z, r)], (96, 104, 112), 28)
        for a, b, col in ((r - 0.5, r - 0.05, WHITE), (r * 0.62, r * 0.7, WHITE)):
            S.flat(Point(c).buffer(b, 16).difference(Point(c).buffer(a, 16)), z + 0.03, col)
        for x in (-1, 1):
            S.flat(rect(c + np.array([x * r * 0.22, 0]), (0, 1), r * 0.7, r * 0.12), z + 0.04, WHITE)
        S.flat(rect(c, (1, 0), r * 0.44, r * 0.12), z + 0.045, WHITE)
        for t in np.arange(12) * np.pi / 6:
            S.glow = True
            S.round(c + (r - 0.25) * np.array([np.cos(t), np.sin(t)]), [(z, 0.14), (z + 0.2, 0.1)], (120, 255, 150), 5)
        S.glow = False
        self.did("helipads")

    # -------------------------------------------------------------------------------------------- stadiums
    def national_stadium(self, j):
        """The Stade de Luxembourg: a skin of slanting aluminium diamonds, stands down to the pitch, a light roof over them, open in the middle."""
        J, b = self.J, self.J.buildings[j]
        p = max(shapely.get_parts(self.foot[j]), key=lambda q: q.area)
        hole = shapely.Polygon(max(p.interiors, key=lambda i: shapely.Polygon(i).area)).buffer(0)
        out = shapely.Polygon(p.exterior).simplify(0.8)
        g, top = b["ground_z"], b["ridge_z"]
        field = float(np.median(J.ground.at(np.asarray(hole.buffer(-12).exterior.coords)[:, :2])))
        q = np.asarray(hole.minimum_rotated_rectangle.exterior.coords)[:4]
        mid = q.mean(0)
        J.gone.add(j)
        for S in (self.S, J.far):
            S.thing(mid)
            S.sides(out.buffer(-1.6, join_style="mitre"), g - 0.5, top - 1.2, (92, 100, 112))                 # the wall behind the skin
            ring = shapely.geometry.polygon.orient(out).exterior
            n = max(24, round(ring.length / 5.2))
            at = np.linspace(0, ring.length, n + 1)
            P = np.array([ring.interpolate(s).coords[0] for s in at])
            rows = 4
            z = np.linspace(g + 2.6, top + 0.3, rows + 1)
            tones = [(236, 232, 220), (214, 212, 206), (246, 224, 170), (198, 198, 196)]
            for i in range(n):
                a, c = P[i], P[i + 1]
                m = (a + c) / 2
                for r in range(rows):
                    zm = (z[r] + z[r + 1]) / 2
                    k = (i * 7 + r * 5) % 11
                    lean = np.array([(c - a)[1], -(c - a)[0]]) / 5.2 * 0.5
                    S.tri([[[*a, zm], [*m, z[r]], [*(m + lean), zm]], [[*m, z[r]], [*c, zm], [*(m + lean), zm]], [[*c, zm], [*m, z[r + 1]], [*(m + lean), zm]],
                           [[*m, z[r + 1]], [*a, zm], [*(m + lean), zm]]], tones[0 if k < 5 else 1 if k < 8 else 2 if k < 10 else 3])
            # the stands: steps from the pitch up to under the roof, in blocks of colour
            steps, low = 16, field + 1.2
            wide = 23.0
            for s in range(steps):
                d0, d1 = -2.0 + s * wide / steps, -2.0 + (s + 1) * wide / steps
                a, c = hole.buffer(d0, join_style="mitre"), hole.buffer(d1, join_style="mitre")
                h = low + (top - 5.0 - low) * ((s + 1) / steps) ** 1.12
                h0 = low - 1.2 if s == 0 else low + (top - 5.0 - low) * (s / steps) ** 1.12
                S.sides(a.intersection(out.buffer(-2.2, join_style="mitre")), h0, h, (150, 152, 158))
                band = c.difference(a).intersection(out.buffer(-2.2, join_style="mitre"))
                for i in range(48):                                                       # (blocks of seats, with ways between them)
                    t0, t1 = np.array([i, i + 0.88]) * 2 * np.pi / 48
                    w = shapely.Polygon([mid, mid + 200 * np.array([np.cos(t0), np.sin(t0)]), mid + 200 * np.array([np.cos(t1), np.sin(t1)])])
                    S.flat(band.intersection(w), h, (RED, WHITE, SKY)[(i // 4) % 3] if (i + s) % 7 else (206, 210, 216))
                S.flat(band, h - 0.02, (176, 178, 182))
            roof = out.buffer(-0.6, join_style="mitre").difference(hole.buffer(5.5, join_style="mitre"))
            S.flat(roof, top - 0.4, (196, 204, 212))
            S.flat(roof, top - 1.2, (170, 172, 176), up=False)
            S.sides(roof, top - 1.2, top - 0.4, (206, 206, 202))
            inner = np.asarray(shapely.geometry.polygon.orient(hole.buffer(6.5, join_style="mitre")).exterior.coords)[:, :2]
            line = LineString(inner)
            for s in np.arange(4, line.length, 11.0):                                     # the lamps along its edge
                c = np.asarray(line.interpolate(s).coords[0])
                v = (mid - c) / np.hypot(*(mid - c))
                S.glow = True
                S.box(c, np.array([-v[1], v[0]]), (3.2, 0.5), top - 0.4, top + 0.7, (252, 250, 230))
                S.glow = False
        self.name_on(j, "STADE DE LUXEMBOURG", None, col=(38, 42, 54), high=1.9, low=3.0, thick=0.9)
        self.did("stadiums")

    def ground(self, t, g, pitches):
        """A smaller ground: four masts of lamps round the pitch, its name at the stand, goals."""
        S = self.S
        mine = [p for p in pitches if g.contains(p.representative_point()) and p.area > 3000]
        j = max((i for i in self.F.tree.query(g, "intersects")), key=lambda i: self.foot[i].intersection(g).area, default=None)
        if j is not None and t.get("name"):
            self.name_on(int(j), t["name"], None, col=RED, high=0.9, low=3.4)
        for p in mine[:1]:
            q = np.asarray(p.minimum_rotated_rectangle.buffer(5, join_style="mitre").exterior.coords)[:4]
            m = q.mean(0)
            for c in q:
                if not self.F.free(Point(c).buffer(0.6)):
                    continue
                z, v = self.z(c), (m - c) / np.hypot(*(m - c))
                w = np.array([-v[1], v[0]])
                S.thing(c)
                S.round(c, [(z - 0.3, 0.3), (z + 20, 0.16)], STEEL, 8)
                S.box(c + v * 0.3, w, (3.6, 0.3), z + 19, z + 21.6, (90, 94, 102), bottom=True)
                S.glow = True
                for a in range(4):
                    for b in range(3):
                        S.box(c + v * 0.5 + w * (a - 1.5) * 0.85, w, (0.6, 0.12), z + 19.2 + b * 0.8, z + 19.75 + b * 0.8, (255, 250, 220))
                S.glow = False
        self.did("stadiums")

    # -------------------------------------------------------------------------------------------- shops, gardens, water
    def mall(self, t, g):
        """A shopping centre: its name large on the street side, a glass entrance with a canopy, banners."""
        name = t["name"].replace(" Shopping Center", "")
        f = self.name_on(self.F.building(g), name, None, ink=(214, 40, 90), high=2.4, roof=True)
        if not f:
            return
        S, (m, u, n, size, z, top) = self.S, f
        w = min(12.0, size * 0.35)
        S.thing(m + n)
        S.box(m + n * 0.15, u, (w, 0.3), z - 0.2, z + min(5.2, top - z - 3), (120, 176, 208))
        for i in range(int(w // 1.6) + 1):
            S.box(m + n * 0.33 + u * (i * 1.6 - w / 2), u, (0.12, 0.12), z - 0.2, z + min(5.2, top - z - 3), STEEL)
        S.box(m + n * 1.6, u, (w + 2, 3.2), z + 3.2, z + 3.5, (214, 40, 90), WHITE, bottom=True)
        for i, c in enumerate((SKY, YELLOW, (214, 40, 90), GREEN)):
            s = w / 2 + 3.5 + 3.4 * (i // 2)
            if s + 1 < size / 2 and top - z > 6:
                S.box(m + u * s * (1 if i % 2 else -1) + n * 0.12, u, (1.5, 0.12), z + 2.4, min(z + 7.5, top - 3.6), c)
        self.did("shopping centres")

    def fountain(self, g):
        S = self.S
        c = np.asarray(g.representative_point().coords[0])
        r = float(np.clip(np.sqrt(g.area / np.pi), 0.0, 9)) or 1.7
        if not self.F.free(Point(c).buffer(r)):
            return
        z = self.z(c)
        self.note("fountain", "", c, (0.7, -0.7))
        S.thing(c)
        if self.water.intersects(Point(c)):                                               # in a pond: only its jets
            S.layer = "transport"
            S.flat(Point(c).buffer(1.5, 6).difference(Point(c).buffer(1.1, 6)), z + 0.12, (196, 226, 240))
            for t in np.arange(7) * 2 * np.pi / 7:
                v = np.array([np.cos(t), np.sin(t)]) * (0.0 if t == 0 else 1.0)
                h = 4.2 if t == 0 else 2.2
                pts = [[*(c + v * 1.3 * s), z + h * 4 * s * (1 - s) if t else z + h * s] for s in np.linspace(0, 1, 6)]
                for a, b in zip(pts[:-1], pts[1:]):
                    S.beam(a, b, 0.16, 0.16, (222, 240, 250))
            return self.did("fountains")
        S.round(c, [(z - 0.3, r + 0.35), (z + 0.55, r + 0.3), (z + 0.6, r)], STONE, 20, cap=False)
        S.round(c, [(z + 0.1, r), (z + 0.6, r)], (150, 140, 124), 20, cap=False)
        S.flat(Point(c).buffer(r, 8), z + 0.42, WATER)
        S.flat(Point(c).buffer(r * 0.75, 8).difference(Point(c).buffer(r * 0.66, 8)), z + 0.43, (170, 214, 238))
        S.round(c, [(z + 0.4, 0.35), (z + 0.9, 0.2), (z + 1.0, r * 0.4), (z + 1.12, r * 0.42)], STONE, 12)
        S.round(c, [(z + 1.1, 0.16), (z + 2.1, 0.08), (z + 2.2, 0.02)], (214, 238, 250), 6)
        for t in np.arange(8) * np.pi / 4:                                                 # the water's arcs
            v = np.array([np.cos(t), np.sin(t)])
            pts = [[*(c + v * (0.1 + r * 0.7 * s)), z + 2.0 + 0.5 * s - 2.1 * s * s] for s in np.linspace(0, 1, 5)]
            for a, b in zip(pts[:-1], pts[1:]):
                S.beam(a, b, 0.09, 0.09, (206, 234, 250))
        self.did("fountains")

    def garden(self, t, g):
        """Beds along a mapped garden's edge: a low hedge round soil, flowers in rows by colour; none on a way, by a wall or under a tree."""
        S = self.S
        rng = np.random.default_rng(int(abs(g.centroid.x * 7 + g.centroid.y)) % 2 ** 31)
        clear = g.buffer(-1.2)
        for i in self.F.roads.query(g, "intersects"):
            clear = clear.difference(self.F.lines[i].buffer(self.F.ways[i]["width"] / 2 + 0.8))
        near = [self.foot[i].buffer(1.2) for i in self.F.tree.query(g, "intersects")]
        clear = clear.difference(shapely.union_all(near)) if near else clear
        made = 0
        for part in polygons(clear):
            line = LineString(part.buffer(-0.9).exterior.coords) if part.area > 25 and not part.buffer(-0.9).is_empty and part.buffer(-0.9).geom_type == "Polygon" else None
            if line is None:
                continue
            for s in np.arange(2.5, line.length - 2.5, 8.0):
                if made >= 40:
                    break
                a, b = (np.asarray(line.interpolate(s + d).coords[0]) for d in (-2.3, 2.3))
                if np.hypot(*(b - a)) < 4.0:
                    continue
                u, c = (b - a) / np.hypot(*(b - a)), (a + b) / 2
                bed = rect(c, u, 4.8, 1.7)
                if not part.contains(bed):
                    continue
                v = np.array([-u[1], u[0]])
                zs = self.J.ground.at(np.asarray(bed.exterior.coords)[:4])
                if np.ptp(zs) > 0.9:
                    continue
                z = float(zs.max())
                S.thing(c)
                S.prism(bed.difference(bed.buffer(-0.28, join_style="mitre")), z - 0.9, z + 0.42, HEDGE, (92, 160, 72))
                S.flat(bed.buffer(-0.28, join_style="mitre"), z + 0.12, SOIL)
                tone = BLOOMS[rng.integers(len(BLOOMS))], BLOOMS[rng.integers(len(BLOOMS))]
                S.layer = "transport"                                                    # (flowers without outlines)
                for x in np.arange(-1.85, 1.9, 0.46):
                    for k, y in enumerate((-0.32, 0.32)):
                        p = c + u * (x + rng.uniform(-0.08, 0.08)) + v * (y + rng.uniform(-0.06, 0.06))
                        S.round(p, [(z + 0.1, 0.1), (z + 0.3, 0.24), (z + 0.55, 0.06)], [HEDGE, tone[k]], 5, rng.uniform(0, 1))
                made += 1
                if made == 1:
                    self.note("garden", t.get("name", ""), c, (0.7, -0.7))
        if made:
            self.did("gardens")
            self.did("flower beds", made)

    # -------------------------------------------------------------------------------------------- public buildings
    def public(self, t, g, kinds, col=(60, 72, 96), banners=False, name=None):
        """A public building: a stone with its name before the door, its flags; a house of culture has banners."""
        j = self.F.building(g)
        if j is None or (j, "public") in self.signed:
            return
        f = self.F.front(j, np.asarray(g.representative_point().coords[0]) if g.area < 1 else None)
        if not f:
            return
        self.signed.add((j, "public"))
        S, (m, u, n, size) = self.S, f
        self.note("public", name or t.get("name", ""), m, n)
        z, top = self.z(m + n), self.wall_top(j, m, n)
        if kinds:
            if len(kinds) > 1:
                self.flags(f, kinds)
            S.thing(m + n)
            kit.wall_flag(S, m, n, z + min(4.6, max(top - z - 1.5, 2.4)), kinds[0])
            if kinds[0] == "EU" and top - z > 7:
                side = float(np.clip((top - z) * 0.2, 1.8, 4.5))
                for a, b, k, w in sorted(self.F.sides(j, 8), key=lambda q: -q[3])[:3]:       # (its three longest sides, to be seen from anywhere)
                    c = (a + b) / 2
                    if shapely.LineString([c + k * 1.0, c + k * 8]).intersects(self.foot[j]):
                        continue
                    S.thing(c + k)
                    kit.emblem(S, c, (b - a) / w, k, self.wall_top(j, c, k) - side - 0.8, side)
        text = kit.plain(name or t.get("name", ""))
        if banners and top - z > 7:
            for i, c in enumerate(((214, 40, 90), (252, 180, 40), (40, 150, 170))):
                s = (i - 1) * min(4.0, size / 4)
                S.thing(m + n)
                S.box(m + u * s + n * 0.25, u, (1.1, 0.06), min(z + 3.2, top - 4.5), min(z + 7.6, top - 0.6), c)
                S.beam([*(m + u * s), min(z + 7.6, top - 0.6)], [*(m + u * s + n * 0.4), min(z + 7.6, top - 0.6)], 0.06, 0.06, STEEL)
        if text and len(text) <= 42:
            w = text_width(text, 0.42) + 0.8
            words = [text]
            if w > min(size, 9) and " " in text:
                k = min((i for i, c in enumerate(text) if c == " "), key=lambda i: abs(i - len(text) / 2))
                words = [text[:k], text[k + 1:]]
                w = max(text_width(x, 0.42) for x in words) + 0.8
            p = self.in_front(f, (w, 0.6), away=(2.6, 4, 6, 9))
            if p is not None:
                zz = self.z(p)
                S.thing(p)
                S.box(p, u, (w, 0.4), zz - 0.3, zz + 0.45 + 0.62 * len(words), (226, 222, 212))
                S.box(p, u, (w + 0.04, 0.44), zz - 0.3, zz + 0.18, col)
                for i, x in enumerate(words):
                    for s in (1, -1):
                        letters(S, x, p + n * s * 0.2, u * s, zz + 0.35 + 0.6 * (len(words) - 1 - i), 0.42, col, n * s, 0.02)
                self.did("name stones")
        self.did("houses of culture" if banners else "public buildings")


def _europe(t):
    s = (t.get("name", "") + " " + t.get("operator", "") + " " + t.get("name:en", "")).lower()
    keys = ("european commission", "commission europ", "european investment", "european parliament", "parlement europ", "court of justice of the european", "european court", "court of auditors",
            "publications office", "eurostat", "european convention", "efta", "procureur général europ", "european stability", "european union")
    return any(k in s for k in keys) and "consommateur" not in s


def public_places(J):
    """Every place of these kinds, by OpenStreetMap."""
    P, where = Places(J), lambda f: J.inside(J.osm.where(f))                              # noqa: E731
    is_ = lambda k, *v: (lambda t: t.get(k) in v)                                         # noqa: E731
    canopies = [g for *_, g in where(lambda t: t.get("building") in ("roof", "canopy") or t.get("building:part") == "roof") if g.area > 30]
    seen = []
    for _, t, g in sorted(where(is_("amenity", "fuel")), key=lambda f: -f[2].area):
        if all(g.distance(q) > 25 for q in seen):
            seen.append(g)
            P.petrol(t, g, canopies)
    done = set()
    for _, t, g in where(is_("amenity", "police")):
        j = P.F.building(g)
        if j not in done and "Inspection" not in t.get("name", ""):
            done.add(j)
            P.police(t, g)
    done = set()
    for _, t, g in sorted(where(is_("amenity", "fire_station")), key=lambda f: -f[2].area):
        j = P.F.building(g)
        if j not in done:
            done.add(j)
            P.fire(t, g, g.area > 5000)
    for _, t, g in where(is_("amenity", "hospital")):
        P.hospital(t, g)
    pads = where(lambda t: t.get("aeroway") in ("helipad", "heliport"))
    if pads:
        boxes = [shapely.box(b["o"][0] + b["lo"][0], b["o"][1] + b["lo"][1], b["o"][0] + b["hi"][0], b["o"][1] + b["hi"][1]) for b in J.W["blocks"]]
        for _, t, g in pads:
            c = g.centroid
            own = J.roofs_of([b for b, q in zip(J.W["blocks"], boxes) if b["f"].startswith("b_") and q.intersects(c)])
            from v2.three.extras.open_roofs import Heights
            z = [Heights(v).at([c.coords[0]])[0] for v in own.values()]
            z = [v for v in z if np.isfinite(v)]
            P.helipad(g, lambda p, z=z: max(z) if z else P.z(p))
    pitches = [g for *_, g in where(is_("leisure", "pitch"))]
    for _, t, g in where(is_("leisure", "stadium")):
        if t.get("name") == "Stade de Luxembourg":
            P.national_stadium(P.F.building(g))
        else:
            P.ground(t, g, pitches)
    for _, t, g in where(lambda t: t.get("shop") == "mall" and t.get("name")):
        P.mall(t, g)
    for _, t, g in where(is_("amenity", "fountain")):
        if t.get("drinking_water") != "yes" and not t.get("name"):                        # (a named one is a statue, which the world has)
            P.fountain(g)
    for _, t, g in where(is_("leisure", "garden")):
        if g.area > 60 and t.get("access") != "private" and t.get("garden:type") not in ("residential", "community"):
            P.garden(t, g)
    for _, t, g in where(lambda t: _europe(t) and ("building" in t or t.get("office") or t.get("government") or t.get("amenity"))):
        P.public(t, g, ["EU", "EU", "LU"], (0, 60, 160))
    for _, t, g in where(is_("office", "diplomatic")):
        c = (t.get("country") or t.get("target:country") or "").upper()
        P.public(t, g, [c] if c in kit.FLAGS else [], (70, 76, 90), name=t.get("name", "").split(" - ")[0])
    for _, t, g in where(lambda t: t.get("amenity") in ("theatre", "library", "arts_centre", "cinema") or t.get("tourism") == "museum"):
        P.public(t, g, [], (120, 40, 70), banners=True)
    for _, t, g in where(lambda t: (t.get("amenity") in ("townhall", "courthouse", "university") or t.get("government") in ("ministry", "parliament", "administrative")) and t.get("name")):
        P.public(t, g, ["LU", "EU"])
    for i, (_, t, g) in enumerate(where(lambda t: t.get("man_made") == "flagpole")):
        c = np.asarray(g.representative_point().coords[0])
        J.shapes.thing(c)
        flag(J.shapes, c, P.z(c), (t.get("country") or ("LU", "EU", "VDL")[i % 3]).upper())
        P.did("flags")
    J.said["public_places"] = P.count
    J.at += P.at
