"""The city's water towers, each by its own shape (spec: v2/docs/specs/extras.md rule 4). Places, outlines and heights are the official model's; what
the model has as a plain body is drawn from photographs of each (Wikimedia Commons, looked at only) and, at Kirchberg, the city's own section drawing."""
from __future__ import annotations

import numpy as np


STONE, STONE_DARK, BROWN, WHITE = (214, 196, 158), (178, 158, 122), (206, 164, 108), (246, 244, 236)
SLATE, DARK, GLASS, CONCRETE, STEEL = (74, 84, 100), (52, 54, 62), (58, 92, 128), (190, 190, 186), (128, 132, 140)


def ring(at, r, z, sides, turn=0.0):
    t = np.arange(sides) * 2 * np.pi / sides + turn
    return np.column_stack([at[0] + r * np.cos(t), at[1] + r * np.sin(t), np.full(sides, z)])


def stones(S, at, levels, col, sides, turn=0.0, course=1.1, seed=1):
    """A round or many-sided wall of stones: levels (z, radius) from below; each course its own tone, stone by stone."""
    rng = np.random.default_rng(seed)
    z, r = np.array(levels, float).T
    n = max(1, round((z[-1] - z[0]) / course))
    cut = np.unique(np.concatenate([z, np.linspace(z[0], z[-1], n + 1)]).round(3))
    per = max(1, round(2 * np.pi * r[0] / sides / 1.9))                                   # stones to a side
    for k, (a, b) in enumerate(zip(cut[:-1], cut[1:])):
        P, Q = ring(at, np.interp(a, z, r), a, sides, turn), ring(at, np.interp(b, z, r), b, sides, turn)
        for i in range(sides):
            j, s = (i + 1) % sides, np.linspace(0, 1, per + 1)
            if k % 2:
                s = np.unique(np.concatenate([[0], s[:-1] + 0.5 / per, [1]]))
            for u, v in zip(s[:-1], s[1:]):
                e = [P[i] + (P[j] - P[i]) * u, P[i] + (P[j] - P[i]) * v, Q[i] + (Q[j] - Q[i]) * v, Q[i] + (Q[j] - Q[i]) * u]
                S.quad(*e, np.array(col) * (1 + rng.uniform(-0.09, 0.05)))


def pane(S, at, r, t, z0, z1, width, col=GLASS, frame=STONE_DARK):
    """A window on a round wall: at the angle t, a frame round it."""
    u = np.array([np.cos(t), np.sin(t)])
    v = np.array([-u[1], u[0]])
    for d, m, c in ((0.05, 0.16, frame), (0.09, 0.0, col)):
        a, b = (np.asarray(at[:2]) + u * (r + d) + v * s * (width / 2 + m) for s in (-1, 1))
        S.quad([*a, z0 - m], [*b, z0 - m], [*b, z1 + m], [*a, z1 + m], c)


def mast(S, at, z0, z1, r=0.06):
    S.round(at, [(z0, r), (z1, r * 0.5)], STEEL, 5)


def slats(S, at, r, z0, z1, col, n=54, width=0.32, seed=1):
    """A drum of upright wooden slats on steel hoops, open below and to look through."""
    rng = np.random.default_rng(seed)
    for i in range(n):
        t = 2 * np.pi * (i + rng.uniform(-0.12, 0.12)) / n
        u = np.array([np.cos(t), np.sin(t)])
        v = np.array([-u[1], u[0]]) * width / 2
        c = np.asarray(at[:2]) + u * r
        a, b = z0 + rng.uniform(-0.25, 0.1), z1 + rng.uniform(-0.1, 0.35)
        S.quad([*(c - v), a], [*(c + v), a], [*(c + v), b], [*(c - v), b], np.array(col) * rng.uniform(0.84, 1.1))
    for z in np.linspace(z0 + 0.15, z1 - 0.1, max(2, round((z1 - z0) / 2.4) + 1)):
        P, Q = ring(at, r - 0.12, z - 0.09, 24), ring(at, r - 0.12, z + 0.09, 24)
        for i in range(24):
            S.quad(P[i], P[(i + 1) % 24], Q[(i + 1) % 24], Q[i], STEEL)


def belair(S, c, g):
    """Avenue Gaston Diderich: a round tower of pale stone, a ring of small windows under the crown, a flat eight-sided hat."""
    c = c + [-1.25, 0.6]
    stones(S, c, [(g - 1, 6.05), (g + 25.6, 5.75)], STONE, 24)
    S.round(c, [(g + 25.6, 5.95), (g + 26.0, 5.95)], STONE_DARK, 24)
    S.round(c, [(g + 2.8, 6.2), (g + 3.2, 6.2)], STONE_DARK, 24)
    stones(S, c, [(g + 26.0, 5.75), (g + 28.6, 5.75)], STONE, 24, seed=2)
    S.round(c, [(g + 28.6, 5.95), (g + 28.95, 5.95)], STONE_DARK, 24)
    stones(S, c, [(g + 28.95, 5.75), (g + 32.0, 5.75)], STONE, 24, seed=3)
    S.round(c, [(g + 31.6, 5.9), (g + 32.0, 6.9), (g + 32.45, 6.9), (g + 33.2, 0.4)], [WHITE, DARK, SLATE], 8, np.pi / 8)
    for t in np.arange(4) * np.pi / 2 - 0.3:
        for i in range(7):
            pane(S, c, 5.97, t, g + 4.6 + 3 * i, g + 6.0 + 3 * i, 0.75)
    for t in np.arange(12) * np.pi / 6:
        pane(S, c, 5.72, t, g + 26.6, g + 27.9, 0.75)
    for t in np.arange(8) * np.pi / 4 + 0.35:                                             # the aerials under the hat
        for d in (-0.07, 0.07):
            u = np.array([np.cos(t + d), np.sin(t + d)])
            S.box(c + u * 6.15, u, (0.22, 0.34), g + 29.3, g + 31.4, WHITE)
    for d in ((0.5, 0.4), (-0.6, 0.2), (0.1, -0.7)):
        mast(S, c + d, g + 33, g + 36.4)


def cessange(S, c, g):
    """Zéisseng: a wide stone drum, a white many-sided tank standing out over it, a low slate roof and a slim stair tower."""
    t0 = np.arctan2(-0.6, 9.4)
    stones(S, c, [(g - 1, 9.05), (g + 13.2, 8.75)], STONE, 12, t0)
    S.round(c, [(g + 0.3, 9.25), (g + 0.9, 9.25)], STONE_DARK, 12, t0)
    S.round(c, [(g + 12.6, 8.8), (g + 13.8, 9.65), (g + 20.6, 9.65), (g + 20.6, 9.95), (g + 21.1, 9.95), (g + 21.7, 9.0), (g + 24.6, 0.5)],
            [WHITE, WHITE, STEEL, SLATE, SLATE, SLATE], 12, t0)
    half = np.pi / 12
    for i in range(12):
        t = t0 + half + i * 2 * half
        pane(S, c, 9.65 * np.cos(half), t, g + 15.6, g + 18.6, 0.7, frame=(206, 206, 200))
        pane(S, c, 8.86 * np.cos(half), t, g + 7.6, g + 11.4, 0.7)
        if i % 3 == 0:
            pane(S, c, 9.0 * np.cos(half), t, g + 1.2, g + 3.4 if i else g + 3.0, 0.9 if i else 1.5, GLASS if i else (112, 78, 52))
    s = c + [7.6, 7.1]
    stones(S, s, [(g - 1, 1.75), (g + 13, 1.7)], STONE, 12, seed=4)
    S.round(s, [(g + 13, 1.8), (g + 23.6, 1.8), (g + 23.6, 2.05), (g + 24.0, 2.05), (g + 25.5, 0.1)], [WHITE, STEEL, STEEL, SLATE], 12)
    for i in range(5):
        pane(S, s, 1.78, np.pi / 4 + i * 0.25, g + 4 + 4 * i, g + 5.3 + 4 * i, 0.4)
    mast(S, c + [0.3, 0], g + 24.4, g + 29)


def limpertsberg(S, c, g):
    """A small castle: a square tower of brown stone growing slimmer, round lookouts on brackets at its corners, a stair turret with a pointed hat."""
    c, u = c + [-0.5, 0.0], np.array([0.99, 0.141])
    v, turn = np.array([-u[1], u[0]]), np.arctan2(u[1], u[0]) + np.pi / 4
    q = np.sqrt(2)
    stones(S, c, [(g - 1, 2.95 * q), (g + 1.2, 2.85 * q), (g + 19.4, 2.35 * q)], BROWN, 4, turn, 0.75)
    S.round(c, [(g + 19.4, 2.35 * q), (g + 20.3, 2.8 * q), (g + 20.7, 2.8 * q)], np.array(BROWN) * 0.86, 4, turn)
    for d, m in ((u, 2.65), (-u, 2.65), (v, 2.65), (-v, 2.65)):                             # the parapet, notched
        S.box(c + d * m, [-d[1], d[0]], (5.5, 0.35), g + 20.7, g + 21.3, BROWN)
        for k in (-1.5, 0, 1.5):
            S.box(c + d * m + np.array([-d[1], d[0]]) * k, [-d[1], d[0]], (0.8, 0.35), g + 21.3, g + 21.9, BROWN)
    for a in (-1, 1):
        for b in (-1, 1):
            p = c + u * a * 2.6 + v * b * 2.6
            S.round(p, [(g + 18.9, 0.25), (g + 20.0, 0.85), (g + 21.5, 0.85), (g + 21.5, 1.0), (g + 21.8, 1.0)], np.array(BROWN) * 0.94, 10)
    p = c + u * 2.35
    S.round(p, [(g + 12.0, 0.2), (g + 13.6, 1.25), (g + 23.4, 1.2), (g + 23.4, 1.4), (g + 23.8, 1.4), (g + 27.8, 0.05)],
            [np.array(BROWN) * 0.8, np.array(BROWN) * 1.02, BROWN, np.array(BROWN) * 0.8, SLATE], 12)
    for i, d in enumerate((u, v, -u, -v)):
        t = np.arctan2(d[1], d[0])
        for z, w in ((5.0, 0.7), (9.0, 0.7), (15.6, 0.7)):
            r = np.interp(z, [1.2, 19.4], [2.85, 2.35])
            for k in ((-0.55, 0.55) if z > 15 else (0,)):
                if i == 0 and z > 12:
                    continue
                pane(S, c + np.array([-d[1], d[0]]) * k, r, t, g + z, g + z + 1.6, w)
    pane(S, p, 1.22, np.arctan2(u[1], u[0]), g + 20.6, g + 22.0, 0.4)
    door = c - u * 3.9                                                                    # its porch, with a gable
    S.box(door, u, (2.6, 3.4), g - 1, g + 3.3, np.array(BROWN) * 0.96)
    a, b, h = door - u * 1.45, door + u * 1.3, v * 1.9
    S.tri([[[*(a - h), g + 3.2], [*(b - h), g + 3.2], [*b, g + 5.2]], [[*(a - h), g + 3.2], [*b, g + 5.2], [*a, g + 5.2]],
           [[*(b + h), g + 3.2], [*(a + h), g + 3.2], [*a, g + 5.2]], [[*(b + h), g + 3.2], [*a, g + 5.2], [*b, g + 5.2]]], SLATE)
    S.tri([[[*(a + u * 0.15 + h * 0.9), g + 3.2], [*(a + u * 0.15 - h * 0.9), g + 3.2], [*(a + u * 0.15), g + 5.1]]], BROWN)
    pane(S, door, 1.3, np.arctan2(-u[1], -u[0]), g, g + 2.3, 1.3, (44, 66, 132))
    mast(S, c + [-0.8, 0.6], g + 20.7, g + 29.5)


def kirchberg(S, c, g):
    """Two concrete stems with drums of larch, oak and fir slats round them at different heights; the lower tank stays bare concrete."""
    one, two, base = c + [3.4, 3.7], c + [-4.9, -5.0], (150, 158, 164)
    d = (one - two) / np.hypot(*(one - two))
    for p in (one, two):
        S.round(p, [(g - 1, 3.6), (g + 3.3, 3.6)], base, 20)
        for t in np.arange(44) * 2 * np.pi / 44:
            q = p + 3.7 * np.array([np.cos(t), np.sin(t)])
            S.box(q, [np.cos(t), np.sin(t)], (0.12, 0.2), g - 0.5, g + 3.4, np.array(base) * 0.72)
    S.round(one, [(g + 3.3, 2.2), (g + 24.2, 2.2)], CONCRETE, 20)
    S.round(one, [(g + 24.2, 2.2), (g + 24.25, 6.75)], np.array(CONCRETE) * 0.7, 28)
    rng = np.random.default_rng(3)                                                        # the bare tank, its concrete cast in courses
    z = np.linspace(g + 24.2, g + 40.4, 14)
    for a, b in zip(z[:-1], z[1:]):
        S.round(one, [(a, 6.75), (b, 6.75)], np.array(CONCRETE) * rng.uniform(0.9, 1.0), 28, cap=False)
    S.round(one, [(g + 40.4, 6.75), (g + 40.7, 6.75)], (132, 160, 92), 28)
    S.round(one, [(g + 40.7, 2.3), (g + 41.4, 2.3)], CONCRETE, 20)
    slats(S, one - d * 0.9, 6.3, g + 4.8, g + 13.7, (176, 94, 62), seed=1)
    S.round(two, [(g + 3.3, 1.8), (g + 24.2, 1.8)], CONCRETE, 20)
    S.round(two, [(g + 24.3, 1.8), (g + 24.35, 5.4), (g + 44.0, 5.4)], (160, 150, 134), 28)
    slats(S, two, 5.8, g + 24.2, g + 44.9, (204, 178, 136), 60, seed=2)
    slats(S, two - d * 0.4, 5.9, g + 18.0, g + 23.2, (198, 128, 66), seed=3)
    slats(S, two + d * 2.4, 5.5, g + 11.0, g + 17.7, (150, 150, 84), seed=4)


def gasperich(S, c, g):
    """Ban de Gasperich: a concrete stem and tank in a white net of crossing bars, 68 m high."""
    S.round(c, [(g - 1, 5.6), (g + 44, 5.6), (g + 47, 7.6), (g + 66.6, 7.6)], (168, 176, 188), 28)
    rng, r, top = np.random.default_rng(8), 8.35, 68.2
    for i in range(104):
        way = 1 if i % 2 else -1
        t, z, pitch = 2 * np.pi * i / 104 + rng.uniform(-0.03, 0.03), 0.4 if i % 5 else rng.uniform(0.4, 30), np.radians((62, 70, 76)[i // 2 % 3] + rng.uniform(-1.5, 1.5))
        end = top if i % 7 else min(top, z + rng.uniform(25, 50))
        w = rng.uniform(0.26, 0.42) / 2
        step = 2.4
        while z < end - 0.05:
            z2 = min(end, z + step)
            t2 = t + way * (z2 - z) / np.tan(pitch) / r
            e = w / np.sin(pitch) / r
            P = [[c[0] + r * np.cos(a), c[1] + r * np.sin(a), g + h] for a, h in ((t - e, z), (t + e, z), (t2 + e, z2), (t2 - e, z2))]
            S.quad(*P, WHITE)
            t, z = t2, z2
    for z in (0.4, top):
        P, Q = ring(c, r, g + z - 0.3, 40), ring(c, r, g + z + 0.15, 40)
        for i in range(40):
            S.quad(P[i], P[(i + 1) % 40], Q[(i + 1) % 40], Q[i], WHITE)
    for t in np.arange(0, 2 * np.pi, 0.35):
        S.beam([*c, g + top - 0.4], [c[0] + r * np.cos(t), c[1] + r * np.sin(t), g + top - 0.1], 0.14, 0.14, WHITE)


def rham(S, c, g):
    """The old reservoir on the Rham: a low many-sided house of yellow stone, a heavy cornice, its name along it."""
    stones(S, c, [(g - 1, 3.2), (g + 0.7, 3.15), (g + 0.7, 2.95), (g + 4.7, 2.95)], (222, 188, 128), 10, 0.2, 0.5)
    S.round(c, [(g + 4.7, 2.95), (g + 5.1, 3.35), (g + 5.25, 3.35), (g + 5.25, 3.2), (g + 6.0, 3.2), (g + 6.1, 3.3), (g + 6.25, 3.3)], (206, 172, 112), 10, 0.2)
    for i in range(10):
        t = 0.2 + np.pi / 10 + i * np.pi / 5
        if i % 5 == 3:                                                                    # (its name in red letters)
            u, v = np.array([np.cos(t), np.sin(t)]), np.array([-np.sin(t), np.cos(t)])
            for k in range(10):
                S.box(c + u * (3.2 * np.cos(np.pi / 10) + 0.03) + v * (k - 4.5) * 0.17, v, (0.1, 0.04), g + 5.45, g + 5.8, (150, 52, 40))
        elif i % 3 == 0:
            pane(S, c, 2.95 * np.cos(np.pi / 10), t, g + 3.2, g + 3.8, 0.22, DARK)


# what stands where: the official model's number for it is looked up by the place
TOWERS = [(belair, (75339.94, 75730.73)), (cessange, (75733.77, 72446.11)), (limpertsberg, (76722.98, 76575.09)), (kirchberg, (79871.82, 78164.2)),
          (gasperich, (76497.05, 71522.17))]


def water_towers(J):
    """The towers in the place of the model's plain bodies."""
    import shapely
    from v2.three.extras.open_roofs import footprint
    gone = []
    for draw, at in TOWERS:
        j = min(range(len(J.buildings)), key=lambda i: np.hypot(*(np.asarray(J.buildings[i]["centre"][:2]) - at)))
        f = footprint(J.buildings[j])
        if f.distance(shapely.Point(at)) > 3:
            continue                                                                      # (not in this area)
        c = np.asarray(f.centroid.coords[0])
        for S in (J.shapes, J.far):
            S.thing(c)
        g = J.buildings[j]["ground_z"]
        draw(J.shapes, c, g)
        draw(J.far, c, g)
        gone.append(j)
    for *_, p in J.inside(J.osm.where(lambda t: t.get("name") == "Puits du Rham")):        # (too small for the official model)
        c = np.asarray(p.centroid.coords[0])
        J.shapes.thing(c)
        rham(J.shapes, c, float(J.ground.at([c])[0]))
    J.gone |= set(gone)
    J.said["water_towers"] = {"towers": [d.__name__ for (d, _), _ in zip(TOWERS, gone)]}


