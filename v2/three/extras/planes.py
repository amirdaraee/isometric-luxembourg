"""The aircraft of Findel as models (spec: v2/docs/specs/extras.md rule 10): version 1's shapes (pipeline/build_plane_sprites.py) as the viewer's meshes (v2/layers/models.py
mesh(): x forward, y left, z up, metres; the middle of the body at 0). Cargolux's and Luxair's in their colours, without letters or signs; the same shapes plain for all others."""
from __future__ import annotations

import json
import math

import numpy as np

from v2.layers.models import CLASSES

WHITE, BELLY, WING, METAL, WINDOW = (240, 240, 236), (206, 210, 216), (192, 197, 204), (170, 175, 182), (40, 48, 64)
ENGINE, INTAKE, PROP = (214, 216, 220), (52, 56, 64), (70, 72, 80)
CV_BLUE, CV_RED, LG_BLUE, PLAIN = (28, 62, 142), (204, 34, 42), (104, 184, 228), (126, 138, 156)


class Hull:
    def __init__(self):
        self.rows = []

    def face(self, q, col, mid, cls="paint"):
        q = [np.asarray(v, float) for v in q]
        n = np.cross(q[1] - q[0], q[2] - q[0])
        if np.linalg.norm(n) < 1e-9 and len(q) > 3:
            n = np.cross(q[2] - q[0], q[3] - q[0])
        if np.linalg.norm(n) < 1e-9:
            return
        n /= np.linalg.norm(n)
        n = n if n @ (np.mean(q, 0) - mid) >= 0 else -n
        for i in (0, 1, 2, 0, 2, 3)[:6 if len(q) == 4 else 3]:
            self.rows.append([*q[i], *n, *(np.array(col) / 255), CLASSES[cls]])

    def solid(self, low, top, col, cls="paint"):
        v = [np.asarray(p, float) for p in [*low, *top]]
        for f in ((0, 3, 2, 1), (4, 5, 6, 7), (0, 1, 5, 4), (1, 2, 6, 5), (2, 3, 7, 6), (3, 0, 4, 7)):
            self.face([v[i] for i in f], col, np.mean(v, 0), cls)

    def box(self, x0, x1, y0, y1, z0, z1, col, cls="paint"):
        r = [(x0, y0), (x1, y0), (x1, y1), (x0, y1)]
        self.solid([(*p, z0) for p in r], [(*p, z1) for p in r], col, cls)

    def loft(self, sections, colour, sides=12, y=0.0):
        """A round body along x: sections (x, half width, up, down, middle z), nose first; colour(x, angle) -> (colour, class), angle 0 to the left, pi/2 up."""
        a = 2 * np.pi * np.arange(sides + 1) / sides
        rings = [np.column_stack([np.full(sides + 1, x), y + ry * np.cos(a), zc + np.where(np.sin(a) >= -1e-9, rt, rb) * np.sin(a)]) for x, ry, rt, rb, zc in sections]
        for (s0, r0), (s1, r1) in zip(zip(sections, rings), zip(sections[1:], rings[1:])):
            for k in range(sides):
                col, cls = colour((s0[0] + s1[0]) / 2, (a[k] + a[k + 1]) / 2)
                self.face([r0[k], r0[k + 1], r1[k + 1], r1[k]], col, np.array([(s0[0] + s1[0]) / 2, y, (s0[4] + s1[4]) / 2]), cls)
        for s, r, g in ((sections[0], rings[0], 1), (sections[-1], rings[-1], -1)):
            for k in range(sides):
                self.face([r[k], r[k + 1], (s[0] + 0.3 * g, y, s[4])], colour(s[0], (a[k] + a[k + 1]) / 2)[0], np.array([s[0] - 2 * g, y, s[4]]))

    def wing(self, x, y0, z0, root, tip, span, sweep, rise, thick, col, up=False):
        t, d = math.tan(math.radians(sweep)), math.tan(math.radians(rise))
        for s in ((1,) if up else (1, -1)):
            end = (x - span * t, y0, z0 + span) if up else (x - span * t, s * (y0 + span), z0 + span * d)
            ring = np.array([(x, s * y0, z0), end, (end[0] - tip, *end[1:]), (x - root, s * y0, z0)], float)
            off = np.array([0, thick / 2, 0] if up else [0, 0, thick / 2])
            self.solid(ring - off, ring + off, col)

    def engine(self, x, y, z, L, r, lip):
        self.loft([(x + L / 2, *[r * 0.92] * 3, z), (x + L / 2 - 0.6, r, r, r, z), (x + L * 0.1, r, r, r, z), (x - L / 2, *[r * 0.6] * 3, z)],
                  lambda q, a: (lip if q > x + L / 2 - 0.7 else ENGINE, "paint"), sides=8, y=y)
        a = 2 * np.pi * np.arange(9) / 8
        ring = np.column_stack([np.full(9, x + L / 2 + 0.32), y + r * 0.8 * np.cos(a), z + r * 0.8 * np.sin(a)])
        for k in range(8):
            self.face([ring[k], ring[k + 1], (x + L / 2 + 0.33, y, z)], INTAKE, np.array([x, y, z]))

    def lamps(self, L, tip, top):
        """Red at the left wing's tip, white at the right one's (the viewer has no green lamp) and at the tail, red on the back."""
        for s, cls in ((1, "tail"), (-1, "head")):
            self.box(tip[0] - 1.0, tip[0] - 0.4, s * tip[1] - 0.2, s * tip[1] + 0.2, tip[2] - 0.15, tip[2] + 0.25, (240, 60, 50) if s > 0 else WHITE, cls)
        self.box(-L / 2 - 0.5, -L / 2 - 0.1, -0.2, 0.2, top * 0.5, top * 0.5 + 0.35, WHITE, "head")
        self.box(-0.3, 0.3, -0.2, 0.2, top, top + 0.35, (240, 60, 50), "tail")


def skin(L, cockpit, cabin=None):
    """White above, a paler belly; the cockpit's glass; cabin (from x, to x): a row of windows, lit at night."""
    def f(x, a):
        if x > L / 2 - cockpit and 0.25 < a < 1.25 * np.pi - 1.0 and x < L / 2 - 0.4:
            return WINDOW, "glass"
        return (WHITE if math.sin(a) > -0.35 else BELLY), "paint"
    return f


def cabin(H, x0, x1, r):
    """The windows as one band on each side, just proud of the round body."""
    for s in (1, -1):
        for x in np.arange(x0, x1, 1.6):
            H.box(x, x + 0.8, s * r - 0.05, s * r + 0.05, 0.12, 0.55, WINDOW, "lit_glass")


def jumbo(fin, band):
    H, L = Hull(), 76.3
    h = L / 2
    H.loft([(h, 0.25, 0.3, 0.25, -0.6), (h - 1.5, 1.7, 1.9, 1.7, -0.5), (h - 4, 2.7, 3.0, 2.9, -0.25), (h - 7, 3.15, 3.9, 3.4, 0), (h - 13, 3.25, 4.5, 3.6, 0), (h - 20, 3.25, 4.35, 3.6, 0),
            (h - 25, 3.25, 3.65, 3.6, 0), (h - 54, 3.25, 3.6, 3.6, 0), (h - 63, 2.8, 3.2, 2.5, 0.6), (h - 71, 1.7, 2.1, 1.3, 1.4), (-h, 0.4, 0.5, 0.3, 2.0)], skin(L, 3.2), sides=14)
    H.wing(8.5, 3.0, -1.6, 14.5, 3.8, 31.2, 37.5, 5, 0.9, WING)
    for s in (1, -1):
        for y, x in ((11.5, 3.0), (21.0, -4.2)):
            z = -1.6 + y * math.tan(math.radians(5)) - 1.9
            H.engine(x + 2.5, s * y, z, 7.4, 1.65, METAL)
            H.box(x - 1.5, x + 3.5, s * y - 0.3, s * y + 0.3, z + 1.2, z + 2.2, WING)
    H.wing(-28.5, 1.5, 1.6, 9.0, 2.6, 10.0, 37, 7, 0.6, WING)
    chord = lambda q: 12.0 - q * 7.4 / 13.0                                                       # noqa: E731
    for a, b, col, t in ((0, 7.2, fin, 0.6), (7.2, 9.6, band, 0.62), (9.6, 13.0, fin, 0.6)):
        H.wing(-25.0 - a, 0.0, 3.4 + a, chord(a), chord(b), b - a, 45, 0, t, col, up=True)
    H.lamps(L, (8.5 - 31.2 * math.tan(math.radians(37.5)), 34.2, -1.6 + 31.2 * math.tan(math.radians(5))), 3.7)
    return H, L, 68.4


def twin(L, span, sweep, d, root, tip, x, col, er, el, ey, fh, fr):
    H, h, r = Hull(), L / 2, d / 2
    H.loft([(h, 0.2, 0.25, 0.2, -0.35), (h - 1.2, r * 0.6, r * 0.65, r * 0.6, -0.3), (h - 3.2, r * 0.92, r * 0.95, r * 0.92, -0.1), (h - 5.5, r, r, r, 0), (h - L * 0.72, r, r, r, 0),
            (h - L * 0.86, r * 0.75, r * 0.85, r * 0.6, r * 0.25), (-h, 0.25, 0.3, 0.2, r * 0.6)], skin(L, 2.4))
    cabin(H, h - L * 0.72, h - 6, r * 0.98)
    semi, t, d6 = span / 2 - r, math.tan(math.radians(sweep)), math.tan(math.radians(6))
    H.wing(x, r * 0.8, -r * 0.6, root, tip, semi, sweep, 6, 0.55, WING)
    tx, tz = x - semi * t, -r * 0.6 + semi * d6
    for s in (1, -1):
        y = s * (r * 0.8 + semi)
        ring = lambda a, w, z: [(a, y - w, z), (tx - tip, y - w, z), (tx - tip, y + w, z), (a, y + w, z)]      # noqa: E731, B023
        H.solid(ring(tx, 0.12, tz), ring(tx - min(1.6, tip - 0.2), 0.1, tz + 2.2), col)
        H.engine(x - ey * t + el * 0.45, s * ey, -r * 0.6 + ey * d6 - er - 0.2, el, er, col)
    H.wing(-h + 6.2, r * 0.4, r * 0.3, 4.2, 1.6, span * 0.2, 32, 6, 0.4, WING)
    H.wing(-h + 8.4, 0.0, r * 0.8, fr, 2.0, fh, 40, 0, 0.45, col, up=True)
    H.lamps(L, (tx, r * 0.8 + semi, tz), r)
    return H, L, span


def dash(col):
    H, L, r = Hull(), 32.8, 1.35
    h, semi = L / 2, 13.8
    H.loft([(h, 0.2, 0.2, 0.2, -0.3), (h - 1.2, r * 0.6, r * 0.6, r * 0.55, -0.25), (h - 3.2, r * 0.95, r * 0.98, r * 0.92, -0.05), (h - 5, r, r, r, 0), (h - 22.5, r, r, r, 0),
            (h - 28.5, r * 0.65, r * 0.75, r * 0.5, r * 0.35), (-h, 0.2, 0.25, 0.2, r * 0.7)], skin(L, 2.2))
    cabin(H, h - 22, h - 6, r * 0.98)
    H.wing(1.8, 0.4, r + 0.15, 3.0, 1.5, semi, 2, 2, 0.5, WING)
    for s in (1, -1):
        x, z = 7.1, r - 0.35
        H.engine(3.4, s * 4.1, z, 7.2, 0.62, col)
        for k in range(6):
            a = math.pi / 6 + k * math.pi / 3
            u, v = np.array([math.cos(a), math.sin(a)]), np.array([-math.sin(a), math.cos(a)])
            ring = [0.25 * u + 0.14 * v, 2.0 * u + 0.09 * v, 2.0 * u - 0.09 * v, 0.25 * u - 0.14 * v]
            H.solid([(x - 0.06, s * 4.1 + p[0], z + p[1]) for p in ring], [(x + 0.06, s * 4.1 + p[0], z + p[1]) for p in ring], PROP)
    H.wing(-h + 6.8, 0.0, r * 0.7, 5.2, 3.3, 5.6, 32, 0, 0.4, col, up=True)
    H.wing(-h + 6.8 - 5.6 * math.tan(math.radians(32)) + 0.3, 0.0, r * 0.7 + 5.5, 2.6, 1.4, 4.0, 10, 0, 0.35, WING)
    H.lamps(L, (1.8 - semi * math.tan(math.radians(2)), 14.2, r + 0.15 + semi * math.tan(math.radians(2))), r + 0.4)
    return H, L, 28.4


KINDS = {"plane_b748_cargolux": lambda: jumbo(CV_BLUE, CV_RED), "plane_b748": lambda: jumbo(PLAIN, PLAIN)}
for _k, _col in (("_luxair", LG_BLUE), ("", PLAIN)):
    KINDS |= {f"plane_b738{_k}": lambda c=_col: twin(39.5, 35.8, 25, 3.76, 7.0, 1.4, 4.0, c, 1.0, 4.6, 4.9, 7.4, 6.2),
              f"plane_e295{_k}": lambda c=_col: twin(41.5, 35.1, 23, 3.35, 6.4, 1.5, 4.6, c, 1.15, 4.8, 5.0, 7.0, 5.6),
              f"plane_dh8d{_k}": lambda c=_col: dash(c)}
KINDS["plane_wide"] = lambda: twin(63.7, 60.3, 30, 5.7, 11.0, 2.4, 8.0, PLAIN, 1.6, 6.6, 9.6, 10.0, 9.0)


def write(folder, more=None):
    """planes.bin and planes.json: the aircraft, and whatever else moves or changes (more: signals.py)."""
    out, info, first = [], [], 0
    for kind, make in {**KINDS, **(more or {})}.items():
        H, L, span = make()
        M = np.array(H.rows, np.float32)
        info.append({"kind": kind, "first": first, "count": len(M), "size": [L, span, round(float(np.ptp(M[:, 2])), 2)], "colours": [], "box": np.round([M[:, :3].min(0), M[:, :3].max(0)], 3).tolist()})
        out.append(M)
        first += len(M)
    np.concatenate(out).astype("<f4").tofile(folder / "planes.bin")
    (folder / "planes.json").write_text(json.dumps({"models": info}))
    return {"models": len(info), "triangles": first // 3}
