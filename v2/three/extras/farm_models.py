"""The machines, bales and cattle of the fields as models (spec: v2/docs/specs/extras.md rule 18), made as the planes are (planes.py Hull): x forward, y left, z up, metres, the
ground at 0. The length and width returned are its body's, for its shadow: what is thin and wide on it casts none. No maker's name or mark on any."""
from __future__ import annotations

import numpy as np

from v2.three.extras.planes import Hull

TYRE, RIM, GREEN, DARK, RED, YELLOW, STEEL, GLASS = (40, 42, 46), (238, 190, 44), (52, 132, 58), (36, 76, 42), (204, 52, 40), (244, 190, 40), (160, 168, 176), (64, 92, 112)
STRAW, STRAW2, WRAP, WHITE, BLACK, BROWN, BLUE = (232, 192, 96), (196, 152, 66), (196, 226, 204), (244, 242, 236), (46, 42, 42), (122, 88, 68), (42, 98, 176)


def drum(H, at, r, half, col, cap, sides=10, axis="y", z=None):
    """A wheel or a bale: round about y (or x), its middle at `at`."""
    a = 2 * np.pi * np.arange(sides + 1) / sides + np.pi / sides
    c = np.asarray(at, float)
    p = lambda t, s: c + (np.array([np.cos(t) * r, s * half, np.sin(t) * r]) if axis == "y" else np.array([s * half, np.cos(t) * r, np.sin(t) * r]))         # noqa: E731
    for i in range(sides):
        H.face([p(a[i], -1), p(a[i + 1], -1), p(a[i + 1], 1), p(a[i], 1)], col, c)
        for s in (-1, 1):
            H.face([c + (np.array([0, s * half, 0]) if axis == "y" else np.array([s * half, 0, 0])), p(a[i], s), p(a[i + 1], s)], cap, c)


def wheel(H, x, y, r, w, rim=RIM):
    drum(H, (x, y, r), r, w / 2, TYRE, TYRE)
    s = np.sign(y) or 1
    drum(H, (x, y + s * (w / 2 + 0.02), r), r * 0.55, 0.03, rim, rim, 8)


def tractor(H, col=GREEN, rim=RIM, x=0.0):
    for s in (1, -1):
        wheel(H, x - 1.0, s * 0.95, 0.95, 0.6, rim)
        wheel(H, x + 1.75, s * 0.9, 0.68, 0.5, rim)
    H.box(x - 0.6, x + 2.5, -0.42, 0.42, 0.85, 1.75, col)
    H.box(x + 2.5, x + 2.6, -0.36, 0.36, 0.95, 1.6, DARK)
    H.box(x - 1.7, x - 0.3, -0.62, 0.62, 0.95, 1.5, col)
    H.solid([(x - 1.5, -0.75, 1.5), (x + 0.35, -0.75, 1.5), (x + 0.35, 0.75, 1.5), (x - 1.5, 0.75, 1.5)], [(x - 1.35, -0.68, 2.75), (x + 0.1, -0.68, 2.75), (x + 0.1, 0.68, 2.75), (x - 1.35, 0.68, 2.75)], GLASS, "glass")
    H.box(x - 1.5, x + 0.2, -0.8, 0.8, 2.75, 2.92, col)
    H.box(x + 0.9, x + 1.02, 0.3, 0.42, 1.75, 2.7, TYRE)
    H.box(x - 2.0, x - 1.5, -0.3, 0.3, 0.6, 0.85, TYRE)


def combine():
    H = Hull()
    for s in (1, -1):
        wheel(H, 1.7, s * 1.35, 0.95, 0.75)
        wheel(H, -2.5, s * 1.15, 0.6, 0.45)
    H.box(-3.6, 2.2, -1.45, 1.45, 1.1, 3.0, GREEN)
    H.solid([(-2.6, -1.35, 3.0), (1.2, -1.35, 3.0), (1.2, 1.35, 3.0), (-2.6, 1.35, 3.0)], [(-2.3, -1.6, 3.75), (0.9, -1.6, 3.75), (0.9, 1.6, 3.75), (-2.3, 1.6, 3.75)], GREEN)
    H.box(-2.2, 0.8, -1.45, 1.45, 3.7, 3.78, STRAW)
    H.solid([(2.2, -0.9, 1.9), (3.5, -0.9, 1.9), (3.5, 0.9, 1.9), (2.2, 0.9, 1.9)], [(2.0, -0.85, 3.6), (3.3, -0.85, 3.6), (3.3, 0.85, 3.6), (2.0, 0.85, 3.6)], GLASS, "glass")
    H.box(1.9, 3.5, -1.0, 1.0, 3.6, 3.78, GREEN)
    H.box(-4.3, -3.6, -1.2, 1.2, 1.3, 2.5, DARK)
    H.solid([(2.6, -0.6, 0.9), (4.5, -0.6, 0.3), (4.5, 0.6, 0.3), (2.6, 0.6, 0.9)], [(2.6, -0.6, 1.7), (4.5, -0.6, 1.0), (4.5, 0.6, 1.0), (2.6, 0.6, 1.7)], DARK)
    H.box(4.4, 5.3, -3.6, 3.6, 0.12, 0.95, YELLOW)                                               # the table in front, and its reel
    drum(H, (5.6, 0, 1.15), 0.55, 3.45, RED, RED, 6)
    for s in (-3.6, 3.6):
        H.box(5.0, 6.5, s - 0.05, s + 0.05, 0.12, 0.7, YELLOW)
    H.solid([(-2.4, 1.5, 3.0), (-2.0, 1.5, 3.0), (-2.0, 1.9, 3.0), (-2.4, 1.9, 3.0)], [(-2.9, 1.7, 3.5), (-2.5, 1.7, 3.5), (-2.5, 2.1, 3.5), (-2.9, 2.1, 3.5)], YELLOW)
    return H, 9.0, 3.2


def forage():
    """A harvester for maize, its spout throwing into the trailer it draws."""
    H = Hull()
    for s in (1, -1):
        wheel(H, 1.6, s * 1.25, 0.9, 0.7)
        wheel(H, -1.5, s * 1.1, 0.62, 0.5)
    H.box(-2.4, 1.4, -1.25, 1.25, 1.0, 2.5, RED)
    H.solid([(1.4, -0.85, 1.6), (2.7, -0.85, 1.6), (2.7, 0.85, 1.6), (1.4, 0.85, 1.6)], [(1.3, -0.8, 3.2), (2.5, -0.8, 3.2), (2.5, 0.8, 3.2), (1.3, 0.8, 3.2)], GLASS, "glass")
    H.box(1.2, 2.7, -0.9, 0.9, 3.2, 3.36, RED)
    H.box(2.9, 4.4, -3.0, 3.0, 0.2, 1.0, STEEL)
    for y in np.linspace(-2.7, 2.7, 5):
        H.solid([(4.4, y - 0.25, 0.15), (5.3, y - 0.05, 0.1), (5.3, y + 0.05, 0.1), (4.4, y + 0.25, 0.15)], [(4.4, y - 0.2, 0.9), (5.3, y - 0.03, 0.2), (5.3, y + 0.03, 0.2), (4.4, y + 0.2, 0.9)], RED)
    H.box(-0.9, -0.5, -0.2, 0.2, 2.5, 3.9, RED)
    H.solid([(-4.2, -0.2, 3.8), (-0.5, -0.2, 3.9), (-0.5, 0.2, 3.9), (-4.2, 0.2, 3.8)], [(-4.2, -0.2, 4.0), (-0.5, -0.2, 4.2), (-0.5, 0.2, 4.2), (-4.2, 0.2, 4.0)], RED)
    trailer(H, -7.2)
    return H, 14.0, 2.6


def trailer(H, x):
    for a in (-0.9, 0.5):
        for s in (1, -1):
            wheel(H, x + a, s * 1.05, 0.6, 0.45, STEEL)
    H.solid([(x - 3.0, -1.1, 1.2), (x + 3.0, -1.1, 1.2), (x + 3.0, 1.1, 1.2), (x - 3.0, 1.1, 1.2)], [(x - 3.1, -1.25, 2.9), (x + 3.1, -1.25, 2.9), (x + 3.1, 1.25, 2.9), (x - 3.1, 1.25, 2.9)], DARK)
    H.box(x - 2.9, x + 2.9, -1.1, 1.1, 2.86, 2.98, (150, 176, 84))
    H.box(x + 3.0, x + 4.6, -0.1, 0.1, 0.8, 1.0, TYRE)


def baler():
    H = Hull()
    tractor(H, BLUE, WHITE, 2.6)
    for s in (1, -1):
        wheel(H, -1.9, s * 1.15, 0.6, 0.45, WHITE)
    H.box(-0.9, 0.9, -0.1, 0.1, 0.6, 0.8, TYRE)
    drum(H, (-1.9, 0, 1.55), 1.15, 0.9, RED, RED, 8)
    H.box(-0.9, -0.3, -1.1, 1.1, 0.15, 0.6, YELLOW)
    return H, 8.2, 2.9


def plough():
    H = Hull()
    tractor(H, x=2.2)
    H.solid([(-4.4, 1.0, 0.95), (0.2, -0.5, 0.95), (0.2, -0.2, 0.95), (-4.4, 1.3, 0.95)], [(-4.4, 1.0, 1.15), (0.2, -0.5, 1.15), (0.2, -0.2, 1.15), (-4.4, 1.3, 1.15)], RED)
    for k in range(5):
        x, y = -0.5 - k * 0.85, -0.1 + k * 0.28
        H.solid([(x - 0.5, y - 0.35, 0), (x + 0.3, y - 0.1, 0), (x + 0.3, y, 0), (x - 0.5, y - 0.2, 0)], [(x - 0.5, y - 0.1, 0.7), (x + 0.3, y, 1.0), (x + 0.3, y + 0.1, 1.0), (x - 0.5, y + 0.05, 0.7)], STEEL)
    return H, 9.3, 2.8


def drill():
    H = Hull()
    tractor(H, x=2.2)
    H.box(-2.2, -0.9, -1.9, 1.9, 0.9, 1.9, RED)
    H.box(-2.1, -1.0, -1.85, 1.85, 1.9, 2.0, WHITE)
    H.box(-0.9, 0.3, -0.15, 0.15, 0.8, 1.0, TYRE)
    drum(H, (-2.7, 0, 0.45), 0.45, 1.9, TYRE, STEEL)
    return H, 8.0, 3.9


def mower():
    H = Hull()
    tractor(H, x=1.0)
    for y in (-3.4, 0.1):
        H.box(-2.6, -1.4, y - 0.05, y + 3.2, 0.25, 0.85, YELLOW if y < 0 else RED)
    H.box(3.9, 5.0, -1.5, 1.5, 0.25, 0.85, RED)
    return H, 6.0, 2.2


def sprayer():
    H = Hull()
    tractor(H, x=2.4)
    for s in (1, -1):
        wheel(H, -2.2, s * 0.95, 0.85, 0.4)
    H.box(-3.3, -0.9, -0.9, 0.9, 1.2, 2.5, WHITE)
    H.box(-0.9, 0.5, -0.1, 0.1, 0.7, 0.9, TYRE)
    H.box(-3.75, -3.55, -9.0, 9.0, 0.95, 1.12, YELLOW)
    return H, 8.5, 2.2


def bale(col=STRAW, cap=STRAW2, r=0.75):
    H = Hull()
    drum(H, (0, 0, r), r, 0.62, col, cap, 10)
    return H, 2 * r, 1.25


def cow(body, patch):
    H = Hull()
    H.solid([(-0.85, -0.3, 0.65), (0.75, -0.3, 0.65), (0.75, 0.3, 0.65), (-0.85, 0.3, 0.65)], [(-0.9, -0.24, 1.4), (0.7, -0.24, 1.36), (0.7, 0.24, 1.36), (-0.9, 0.24, 1.4)], body)
    if patch:
        H.box(-0.45, 0.15, -0.32, 0.32, 0.85, 1.41, patch)
        H.box(0.5, 0.78, -0.31, 0.31, 0.75, 1.39, patch)
    H.solid([(0.7, -0.15, 0.85), (1.15, -0.12, 0.75), (1.15, 0.12, 0.75), (0.7, 0.15, 0.85)], [(0.65, -0.14, 1.35), (1.1, -0.12, 1.25), (1.1, 0.12, 1.25), (0.65, 0.14, 1.35)], patch or body)
    H.box(1.0, 1.45, -0.13, 0.13, 0.7, 1.1, WHITE if patch else body)
    for x in (-0.72, 0.6):
        for y in (-0.2, 0.2):
            H.box(x - 0.08, x + 0.08, y - 0.07, y + 0.07, 0, 0.68, body)
    return H, 2.4, 0.6


KINDS = {"farm_combine": combine, "farm_forage": forage, "farm_baler": baler, "farm_plough": plough, "farm_drill": drill, "farm_mower": mower, "farm_sprayer": sprayer,
         "farm_bale": bale, "farm_bale_wrapped": lambda: bale(WRAP, WRAP, 0.65), "farm_cow": lambda: cow(WHITE, BLACK), "farm_cow_brown": lambda: cow(BROWN, None)}
