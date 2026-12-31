"""Small things places are told by: letters, flags, signs, standing vehicles, and which side of a building is its front."""
from __future__ import annotations

import unicodedata

import numpy as np
import shapely

from v2.three.extras.shapes import rect

WHITE, BLACK, STEEL, GLASS, RED, BLUE = (250, 248, 242), (40, 42, 48), (150, 154, 162), (72, 118, 160), (206, 46, 44), (26, 72, 160)
YELLOW, GREEN, ORANGE, SKY = (252, 206, 40), (40, 140, 80), (240, 132, 36), (0, 163, 224)

# 5 x 7 letters, a row a number (its highest bit to the left)
FONT = {k: [int(c, 32) for c in v] for k, v in {
    "A": "EHHVHHH", "B": "UHHUHHU", "C": "EHGGGHE", "D": "UHHHHHU", "E": "VGGUGGV", "F": "VGGUGGG", "G": "EHGNHHE", "H": "HHHVHHH", "I": "E44444E", "J": "7222"
    "2IC", "K": "HIKOKIH", "L": "GGGGGGV", "M": "HRLLHHH", "N": "HPLJHHH", "O": "EHHHHHE", "P": "UHHUGGG", "Q": "EHHHLID", "R": "UHHUKIH", "S": "FGGE11U", "T": "V444444",
    "U": "HHHHHHE", "V": "HHHHHA4", "W": "HHHLLRH", "X": "HHA4AHH", "Y": "HHA4444", "Z": "V1248GV", "0": "EHJLPHE", "1": "4C4444E", "2": "EH1248V", "3": "V2421HE", "4": "26AIV22",
    "5": "VGU11HE", "6": "68GUHHE", "7": "V124888", "8": "EHHEHHE", "9": "EHHF12C", "'": "4480000", "-": "000V000", ".": "00000CC", "&": "CIK8LID", " ": "0000000"}.items()}

# bands from the top (h) or from the pole (v)
FLAGS = {"LU": ("h", RED, WHITE, SKY), "FR": ("v", (0, 60, 150), WHITE, RED), "DE": ("h", BLACK, RED, YELLOW), "BE": ("v", BLACK, YELLOW, RED), "NL": ("h", (180, 40, 50), WHITE, (30, 70, 140)),
         "IT": ("v", GREEN, WHITE, RED), "IE": ("v", GREEN, WHITE, ORANGE), "AT": ("h", RED, WHITE, RED), "RO": ("v", (0, 60, 150), YELLOW, RED), "EE": ("h", (50, 120, 200), BLACK, WHITE),
         "PL": ("h", WHITE, RED), "MC": ("h", RED, WHITE), "RU": ("h", WHITE, (30, 70, 160), RED), "ES": ("h", RED, YELLOW, YELLOW, RED), "CI": ("v", ORANGE, WHITE, GREEN),
         "PT": ("v", GREEN, GREEN, RED, RED, RED), "EU": ("eu", (0, 60, 160), YELLOW), "VDL": ("h", WHITE, SKY, WHITE, SKY)}


def plain(text):
    return "".join(c for c in unicodedata.normalize("NFKD", text.replace("’", "'")).upper() if c in FONT)


def text_width(text, high):
    return max(len(plain(text)) * 6 - 1, 1) * high / 7


def letters(S, text, at, along, z, high, col, out, thick=0.06):
    """Letters standing on a wall: their middle at `at` (on the ground plan), reading along `along`, their feet at z, `out` away from the wall."""
    text, p = plain(text), high / 7
    u, n = np.asarray(along, float), np.asarray(out, float)
    a = np.asarray(at, float)[:2] - u * text_width(text, high) / 2 + n * thick
    for i, c in enumerate(text):
        rows, seen = FONT[c], set()
        for r in range(7):
            k = 0
            while k < 5:
                if not rows[r] >> (4 - k) & 1 or (r, k) in seen:
                    k += 1
                    continue
                w = 1
                while k + w < 5 and rows[r] >> (4 - k - w) & 1 and (r, k + w) not in seen:
                    w += 1
                h = 1
                if w == 1:                                                                # (an upright stroke is one piece)
                    while r + h < 7 and rows[r + h] >> (4 - k) & 1:
                        seen.add((r + h, k))
                        h += 1
                x0, x1, z1, z0 = (i * 6 + k) * p, (i * 6 + k + w) * p, z + (7 - r) * p, z + (7 - r - h) * p
                S.quad([*(a + u * x0), z0], [*(a + u * x1), z0], [*(a + u * x1), z1], [*(a + u * x0), z1], col)
                k += w


def board(S, text, at, along, z, high, col, ink, out, wide=0.0, thick=0.16):
    """A sign on a wall: a board with letters on it."""
    u, n = np.asarray(along, float), np.asarray(out, float)
    w = max(wide, text_width(text, high) + high * 1.1)
    S.glow = True                                                                         # (a sign is lit at night)
    S.box(np.asarray(at)[:2] + n * thick / 2, u, (w, thick), z, z + high * 1.7, col, bottom=True)
    letters(S, text, np.asarray(at)[:2] + n * thick, u, z + high * 0.35, high, ink, n, 0.03)
    S.glow = False
    return w


def flag(S, at, z, kind="LU", high=8.0, turn=0.6, size=(1.9, 1.2)):
    """A pole and its flag, blown a little."""
    at = np.asarray(at, float)[:2]
    S.round(at, [(z - 0.3, 0.07), (z + high, 0.045), (z + high + 0.12, 0.09)], (226, 228, 230), 6)
    way, *cols = FLAGS.get(kind, FLAGS["LU"])
    L, H = size
    u = np.array([np.cos(turn), np.sin(turn)])
    v = np.array([-u[1], u[0]])
    s = np.linspace(0, 1, 7)
    c = at + u * 0.06 + np.outer(s * L, u) + np.outer(np.sin(s * 5.5) * 0.16 * s, v)
    drop, top = -0.25 * s ** 2, z + high - 0.12

    def cloth(i, a, b, col):
        S.quad([*c[i], top + drop[i] - b * H], [*c[i + 1], top + drop[i + 1] - b * H], [*c[i + 1], top + drop[i + 1] - a * H], [*c[i], top + drop[i] - a * H], col)
    for i in range(6):
        if way == "v":
            cloth(i, 0, 1, cols[min(int(i * len(cols) / 6), len(cols) - 1)])
        elif way == "h":
            for k, col in enumerate(cols):
                cloth(i, k / len(cols), (k + 1) / len(cols), col)
        else:
            cloth(i, 0, 1, cols[0])
    if way == "eu":                                                                       # twelve stars
        for t in np.arange(12) * np.pi / 6:
            x, y = 0.5 + 0.34 * H / L * np.cos(t), 0.5 + 0.34 * np.sin(t)
            q, d = np.array([np.interp(x, s, c[:, 0]), np.interp(x, s, c[:, 1])]), np.interp(x, s, drop)
            for e in (-0.03, 0.03):
                p = q + v * e
                S.quad(*[[*(p + u * a), top + d - y * H + b] for a, b in ((-0.07, -0.07), (0.07, -0.07), (0.07, 0.07), (-0.07, 0.07))], cols[1])


def wall_flag(S, m, n, z, kind, long=2.2):
    """A flag on a slanting pole over a door."""
    m, n = np.asarray(m, float), np.asarray(n, float)
    u = np.array([-n[1], n[0]])
    a, b = np.array([*m, z]), np.array([*(m + n * long * 0.75), z + long * 0.7])
    S.beam(a, b, 0.07, 0.07, (226, 228, 230))
    way, *cols = FLAGS.get(kind, FLAGS["LU"])
    if way == "eu":
        cols = cols[:1]
    p, q, H = a + (b - a) * 0.3, b, 1.7
    for k, col in enumerate(cols):                                                        # it hangs: its bands run down the pole
        s0, s1 = k / len(cols), (k + 1) / len(cols)
        if way == "v":
            S.quad(p - [0, 0, H * s1], q - [0, 0, H * s1], q - [0, 0, H * s0], p - [0, 0, H * s0], col)
        else:
            c, d = p + (q - p) * (1 - s1), p + (q - p) * (1 - s0)
            S.quad(c - [0, 0, H], d - [0, 0, H], d, c, col)
    if way == "eu":
        stars(S, (p + q) / 2 - [0, 0, H / 2], n, [0, 0, 1], 0.42, u * 0.03, 0.09)


def stars(S, c, x, y, r, off, size):
    """Twelve in a ring, on both sides of what they stand on."""
    c, x, y, off = (np.append(v, 0.0) if len(v) == 2 else np.asarray(v, float) for v in (c, x, y, off))
    for e in (-1, 1):
        for t in np.arange(12) * np.pi / 6:
            p = c + x * r * np.cos(t) + y * r * np.sin(t) + off * e
            S.quad(p - x * size, p - y * size, p + x * size, p + y * size, YELLOW)


def emblem(S, m, u, n, z, side=3.4):
    """The twelve stars on blue, on a wall."""
    m, u, n = (np.asarray(v, float) for v in (m, u, n))
    S.glow = True
    S.box(m + n * 0.18, u, (side * 1.5, 0.36), z, z + side, (0, 60, 160), bottom=True)
    stars(S, [*(m + n * 0.18), z + side / 2], u, [0, 0, 1], side * 0.34, n * 0.2, side * 0.06)
    S.glow = False


def vehicle(S, at, along, z, size, body, stripe=None, lamp=None, cab=None):
    """A vehicle at rest: size (length, width, height). cab: the share of its length that is the windscreen's (a van or a lorry), or a car."""
    u = np.asarray(along, float)
    v, (L, W, H), at = np.array([-u[1], u[0]]), size, np.asarray(at, float)[:2]
    for a in (-0.31, 0.31):
        for b in (-1, 1):
            S.box(at + u * a * L + v * b * (W / 2 - 0.08), u, (0.62, 0.2), z, z + 0.62, BLACK)
    if cab is None:
        S.box(at, u, (L, W), z + 0.28, z + H * 0.58, body, bottom=True)
        S.box(at - u * L * 0.04, u, (L * 0.5, W * 0.88), z + H * 0.58, z + H * 0.93, GLASS, body)
    else:
        S.box(at, u, (L, W), z + 0.35, z + H, body, bottom=True)
        f = at + u * L / 2
        S.quad(*[[*(f + u * 0.02 + v * b * W * 0.44), z + H * h] for b, h in ((-1, 0.48), (1, 0.48), (1, 0.86), (-1, 0.86))], GLASS)
        for b in (-1, 1):
            S.box(at + u * L * (0.5 - cab / 2) + v * b * (W / 2 + 0.01), u, (L * cab * 0.7, 0.02), z + H * 0.5, z + H * 0.84, GLASS)
    if stripe:
        for i, col in enumerate(stripe):
            S.box(at, u, (L * 1.004, W * 1.012), z + H * (0.34 + 0.07 * i), z + H * (0.41 + 0.07 * i), col)
    if lamp:
        S.glow = True
        S.box(at + u * L * (0.0 if cab is None else 0.5 - cab / 2), v, (W * 0.6, 0.22), z + H * (0.93 if cab is None else 1.0), z + H * (0.93 if cab is None else 1.0) + 0.16, lamp)
        S.glow = False


class Fronts:
    """Which side of a building looks on the street, and what is free in front of it."""

    def __init__(self, J, foot):
        self.J, self.foot = J, foot
        self.tree = shapely.STRtree(foot)
        self.ways = [e for e in J.graph["edges"] if e["mode"] in ("road", "path") and e["structure"] == "ground" and len(e["en"]) > 1]
        self.lines = [shapely.LineString([p[:2] for p in e["en"]]) for e in self.ways]
        self.roads = shapely.STRtree(self.lines)
        self.rails = shapely.STRtree([shapely.LineString([p[:2] for p in e["en"]]) for e in J.graph["edges"] if e["mode"] in ("tram", "rail") and e["structure"] == "ground" and len(e["en"]) > 1])

    def building(self, g, reach=8.0):
        """The building a place belongs to: that it lies in, covers most of, or stands beside."""
        j = self.tree.query(g, "intersects")
        if len(j):
            return int(max(j, key=lambda i: self.foot[i].intersection(g).area if g.area > 1 else -self.foot[i].area))
        j = self.tree.query_nearest(g, max_distance=reach)
        return int(j[0]) if len(j) else None

    def sides(self, j, least=4.0):
        """A building's straight sides: ends, outward side, length."""
        out = []
        for p in shapely.get_parts(self.foot[j].simplify(0.35)):
            q = np.asarray(shapely.geometry.polygon.orient(p).exterior.coords)[:, :2]
            for a, b in zip(q[:-1], q[1:]):
                n = np.hypot(*(b - a))
                if n >= least:
                    u = (b - a) / n
                    out.append((a, b, np.array([u[1], -u[0]]), n))
        return out

    def front(self, j, near=None, least=4.0):
        """(middle, along as one reads it, outward, length) of the side that looks on the nearest street; near: where its door is mapped."""
        best = None
        for a, b, n, size in self.sides(j, least) or self.sides(j, 2.0):
            m = (a + b) / 2
            p = shapely.Point(m + n * 5)
            if any(i != j and self.foot[i].area > 15 for i in self.tree.query(shapely.LineString([m + n * 0.8, m + n * 7]), "intersects")):
                continue
            k = self.roads.query_nearest(p, max_distance=120)
            far = min((self.lines[i].distance(p) + (0 if self.ways[i]["mode"] == "road" else 8) for i in k), default=130)
            if near is not None:
                far += 1.5 * shapely.LineString([a, b]).distance(shapely.Point(near))
            open_ = shapely.LineString([m + n * 7, m + n * 26])
            shut = any(i != j and self.foot[i].area > 40 for i in self.tree.query(open_, "intersects"))
            score = far - min(size, 40) * 0.5 + 9 * shut
            if best is None or score < best[0]:
                best = score, m, (b - a) / size, n, size
        return best[1:] if best else None

    def free(self, g, roads=1.0):
        """Nothing built, no carriageway and no track in this place."""
        if len(self.rails.query(g, "dwithin", 1.7)):
            return False
        if any(self.foot[i].distance(g) < 0.3 for i in self.tree.query(g.buffer(0.3), "intersects")):
            return False
        return all(self.lines[i].distance(g) > self.ways[i]["width"] / 2 + roads for i in self.roads.query(g.buffer(14), "intersects") if self.ways[i]["mode"] == "road")


__all__ = ["Fronts", "board", "emblem", "wall_flag", "flag", "letters", "plain", "rect", "text_width", "vehicle"]
