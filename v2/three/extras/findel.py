"""Findel's two buildings the official model has wrong or not at all (spec: v2/docs/specs/extras.md rule 14): Terminal A, whose far-reaching roof it
pulls down to the ground, and the Skypark, a building site when it was flown over. Measures: the official model's roofs for the terminal; for the
Skypark the architects' figures (17 m wide, 372 m long, 30.5 m high), laid on the walls the aerial photo of 2023 shows rising."""
from __future__ import annotations

import numpy as np
import shapely
import shapely.affinity
from shapely.geometry import LineString, Polygon

from v2.three.extras.shapes import polygons, rect

FASCIA, ROOF, LIGHT, COLUMN = (206, 224, 210), (194, 204, 192), (58, 176, 178), (244, 244, 240)
GLASS, PANE, BAR, PANEL, PIER_ROOF, BLUE = (62, 96, 120), (88, 128, 152), (176, 188, 192), (168, 174, 178), (176, 180, 180), (40, 84, 168)
COPPER, DARK, COPING, SOFFIT, WINDOW, CLEAR = (204, 124, 78), (172, 100, 62), (184, 108, 68), (206, 136, 90), (118, 128, 136), (156, 168, 168)
MEADOW, FLOWERS, PAVING, PODIUM, PANELS = (122, 150, 74), ((152, 168, 82), (104, 136, 66), (196, 176, 92)), (196, 188, 172), (160, 140, 116), (48, 62, 92)

# Terminal A: its roof's corners (front left, front right, and the two on the apron), its low pier's, and their heights, all as surveyed
ROOF_AT = np.array([[83419.1, 77787.7], [83508.6, 77839.0], [83564.8, 77740.8], [83475.3, 77689.6]])
PIER_AT = np.array([[83569.1, 77779.5], [83589.7, 77743.5], [83460.3, 77669.3], [83439.7, 77705.3]])
ROOF_Z, PIER_Z, THICK = 399.95, 384.7, 2.5        # (the surveyed roof is 399.6 at most: its shadow must lie under this one)
FRONT, SIDE, BACK = 12.0, 5.0, 7.0                    # how far the roof reaches over the glass (the front's is mapped)

# the Skypark: its south-western corner, its way, and the zigzag
CORNER, LONG, DEEP, WIDE, TURN, HIGH = np.array([83116.3, 77537.1]), 372.0, 50.0, 17.0, 50.7, 30.5
LOBBY, STOREY, TOOTH, OUT = 5.3, 3.95, 1.6, 0.75
TERRACE = 15.0                                         # its garden goes on to the terminal


def way(a, b):
    u = (np.asarray(b) - a) / np.hypot(*(np.asarray(b) - a))
    return u, np.array([-u[1], u[0]])


def panes(S, a, b, z0, z1, storeys, step, glass=(GLASS, PANE), bar=BAR, out=0.12):
    """A wall of glass from a to b: panes of two tones, a bar at each storey, posts."""
    u, n = way(a, b)
    L, m = np.hypot(*(np.asarray(b) - a)), -n
    k = max(int(round(L / step)), 1)
    for i in range(k):
        p, q = a + u * L * i / k, a + u * L * (i + 1) / k
        for j in range(storeys):
            lo, hi = z0 + (z1 - z0) * j / storeys, z0 + (z1 - z0) * (j + 1) / storeys
            S.quad([*p, lo], [*q, lo], [*q, hi], [*p, hi], glass[(i * 7 + j * 3) % 5 == 0])
        S.box(p + m * out / 2, u, (0.14, out), z0, z1, bar)
    for j in range(storeys + 1):
        z = z0 + (z1 - z0) * j / storeys
        S.box((np.asarray(a) + b) / 2 + m * out / 2, u, (L, out * 1.3), z - 0.14, z + 0.14, bar, bottom=True)


def terminal(S, far, ground):
    """The roof as a plate on columns, the glass hall under it, and the low pier before the apron."""
    A, B, C, D = ROOF_AT
    u, v = (B - A) / np.hypot(*(B - A)), (D - A) / np.hypot(*(D - A))
    W, L = np.hypot(*(B - A)), np.hypot(*(D - A))
    at = lambda x, y: A + u * x + v * y                                                                       # noqa: E731 (x along the front, y from it to the apron)
    wave = lambda y: ROOF_Z + 0.25 * np.cos(y / L * 4 * np.pi)                                                  # noqa: E731
    base = float(np.median(ground([at(x, 4) for x in np.linspace(8, W - 8, 9)])))
    hall = [at(SIDE, FRONT), at(W - SIDE, FRONT), at(W - SIDE, L - BACK), at(SIDE, L - BACK)]
    low = float(ground([at(W / 2, L + 30)])[0])
    for X, n in ((S, 24), (far, 6)):
        X.thing(A)
        y = np.linspace(0, L, n + 1)
        for a, b in zip(y[:-1], y[1:]):
            p, q, r, s = at(0, a), at(0, b), at(W, b), at(W, a)
            X.quad([*p, wave(a)], [*q, wave(b)], [*r, wave(b)], [*s, wave(a)], ROOF)
            X.quad([*p, wave(a) - THICK], [*s, wave(a) - THICK], [*r, wave(b) - THICK], [*q, wave(b) - THICK], FASCIA)
            X.quad([*q, wave(b) - THICK], [*q, wave(b)], [*p, wave(a)], [*p, wave(a) - THICK], FASCIA)
            X.quad([*s, wave(a) - THICK], [*s, wave(a)], [*r, wave(b)], [*r, wave(b) - THICK], FASCIA)
        X.quad([*at(0, 0), wave(0) - THICK], [*at(0, 0), wave(0)], [*at(W, 0), wave(0)], [*at(W, 0), wave(0) - THICK], FASCIA)
        X.quad([*at(W, L), wave(L) - THICK], [*at(W, L), wave(L)], [*at(0, L), wave(L)], [*at(0, L), wave(L) - THICK], FASCIA)
        for i in range(5):                                                                                      # its roof lights: five rows along, seven across, as flown over
            for d in (0.13, 0.2, 0.43, 0.49, 0.56, 0.77, 0.83):
                z = wave(d * L) + 0.35
                X.box(at(W * (0.215 + 0.1425 * i), d * L), u, (7.6, 1.5), z - 0.8, z, LIGHT)
    far.prism(Polygon(hall), low, ROOF_Z - THICK, GLASS)
    S.thing(A)
    S.glow = True
    for a, b, k in ((hall[1], hall[0], 2.6), (hall[2], hall[1], 3.2), (hall[3], hall[2], 2.6), (hall[0], hall[3], 3.2)):
        panes(S, a, b, base, ROOF_Z - THICK, 5, k)
    S.glow = False
    for i, x in enumerate(np.linspace(0.06, 0.94, 7)):
        for y, foot in ((2.2, base), (L - 2.4, PIER_Z)):
            S.round(at(W * x, y), [(foot, 0.62), (ROOF_Z - THICK, 0.5)], COLUMN, 12)
    for y in np.linspace(0.16, 0.84, 4):
        for x in (1.6, W - 1.6):
            g = at(x, y * L)
            S.round(g, [(float(ground([g])[0]) if y < 0.6 else PIER_Z, 0.62), (ROOF_Z - THICK, 0.5)], COLUMN, 12)
    for x in (0.27, 0.5, 0.73):                                                                                 # the doors
        S.box(at(W * x, FRONT - 1.4), u, (7.0, 2.8), base, base + 3.4, (210, 216, 216), (232, 234, 232))
        S.glow = True
        S.box(at(W * x, FRONT - 2.9), u, (4.4, 0.1), base + 0.1, base + 2.7, (236, 214, 160))
        S.glow = False
    # the pier
    E, F, G, H = PIER_AT
    pu, pv = (G - F) / np.hypot(*(G - F)), (F - E) / np.hypot(*(F - E))
    PL, PW = np.hypot(*(G - F)), np.hypot(*(F - E))
    body = Polygon(PIER_AT).difference(Polygon(hall))
    for X in (S, far):
        X.thing(G)
        X.prism(Polygon([E + pv * 3, F - pv * 3.5, G - pv * 3.5, H + pv * 3]), low - 0.5, low + 4.6, (120, 128, 134))
        X.sides(Polygon(PIER_AT), low + 4.6, PIER_Z, PANEL)
        X.flat(Polygon(PIER_AT), low + 4.6, (132, 138, 142), up=False)
        X.flat(body, PIER_Z, PIER_ROOF)
        for i in range(int(PL // 7.4)):
            X.box(F + pu * (5 + 7.4 * i) - pv * 7.5, pu, (4.6, 7.0), PIER_Z, PIER_Z + 0.35, BLUE)
    S.thing(G)
    S.glow = True
    panes(S, G + pv * 0.06, F + pv * 0.06, low + 6.2, low + 10.4, 1, 3.0)
    panes(S, H - pu * -0.06, G - pu * -0.06, low + 6.2, low + 10.4, 1, 3.0)
    S.glow = False
    S.sides(Polygon(PIER_AT).buffer(0.15, join_style="mitre").difference(Polygon(PIER_AT).buffer(-0.5)), PIER_Z - 0.5, PIER_Z + 0.5, FASCIA)
    for i in range(10):
        S.round(F + pu * (4 + (PL - 8) * i / 9) - pv * 0.9, [(low - 0.3, 0.35), (low + 4.6, 0.35)], COLUMN, 8)
    return {"wide": round(float(W), 1), "long": round(float(L), 1), "high": round(ROOF_Z + 0.25 - base, 1)}


def zigzag(south_first, bays, last=None):
    """A bar of the Skypark in its own measures (s along, t from the south): a band WIDE broad that crosses over at every turn, its corners round."""
    s, lo, hi = WIDE / 2, WIDE / 2, DEEP - WIDE / 2
    t = lo if south_first else hi
    p = [(s, hi if south_first else lo), (s, t)]
    for k in range(bays):
        s = WIDE / 2 + TURN * (k + 1)
        if k == bays - 1 and last is not None:
            p.append((last - WIDE / 2, t))
            p[-1] = (last, t)
            break
        p.append((s, t))
        t = hi if t == lo else lo
        p.append((s, t))
    ends = lambda a, b: a + (a - b) / np.hypot(*(a - b)) * WIDE / 2                                             # noqa: E731
    q = [np.array(x, float) for x in p]
    q[0] = ends(q[0], q[1])
    if last is None:
        q[-1] = ends(q[-1], q[-2])
    g = LineString(q).buffer(WIDE / 2, cap_style="flat", join_style="mitre", mitre_limit=10)
    return g.buffer(-6.5).buffer(6.5, quad_segs=5).buffer(5.5, quad_segs=5).buffer(-5.5)


def placed(g, u):
    v = np.array([-u[1], u[0]])
    return shapely.affinity.affine_transform(g, [u[0], v[0], u[1], v[1], *CORNER])


def pleats(S, g, z0, storeys):
    """The folded metal: at every tooth a copper fin standing out, and between two fins glass, storey by storey."""
    z1 = z0 + storeys * STOREY
    for r in [r for p in polygons(g) for r in (p.exterior, *p.interiors)]:
        L = r.length
        k = int(round(L / TOOTH))
        P = shapely.get_coordinates(shapely.line_interpolate_point(r, np.arange(k + 1) * L / k))
        out = 1 if r.is_ccw else -1                                                                            # (outside is to the right of a ring that runs to the left)
        for i in range(k):
            a, b = P[i], P[i + 1]
            d = (b - a) / max(np.hypot(*(b - a)), 1e-9)
            n = np.array([d[1], -d[0]]) * out
            tip = a + n * OUT + d * 0.25
            fin = [[*a, z0], [*tip, z0], [*tip, z1 + 0.5], [*a, z1 + 0.5]]
            S.quad(*(fin if out > 0 else fin[::-1]), COPPER if i % 2 else SOFFIT)
            S.quad(*(fin[::-1] if out > 0 else fin), DARK)
            for j in range(storeys):
                lo, mid, hi = z0 + j * STOREY, z0 + j * STOREY + 1.35, z0 + (j + 1) * STOREY
                for x, y, col, lit in ((lo, mid, COPING, False), (mid, hi, WINDOW if (i * 5 + j * 11) % 7 else CLEAR, True)):
                    S.glow = lit and (i // 4 * 7 + j * 5) % 3 == 0
                    f = [[*tip, x], [*b, x], [*b, y], [*tip, y]]
                    S.quad(*(f if out > 0 else f[::-1]), col)
                    S.glow = False


def skypark(S, far, ground, rng):
    u = (ROOF_AT[1] - ROOF_AT[0]) / np.hypot(*(ROOF_AT[1] - ROOF_AT[0]))
    lower, upper = placed(zigzag(False, 7, LONG), u), placed(zigzag(True, 6), u)
    plot = placed(shapely.box(0, 0, LONG + TERRACE, DEEP).buffer(-5).buffer(5), u)
    edge = np.asarray(plot.exterior.coords)[:, :2]
    z = float(np.percentile(ground(edge), 85)) + 0.3
    foot = float(ground(edge).min()) - 1.0
    a = z + LOBBY
    b, top = a + 3 * STOREY, z + HIGH - 0.5
    lift = top - b - 3 * STOREY                                                                                 # (what the upper bar stands over the lower one's roof)
    for X in (S, far):
        X.thing(CORNER)
        X.prism(plot, foot, z, PODIUM, PAVING)
        X.prism(lower.buffer(-2.2), z, a, CLEAR)
        X.flat(lower.buffer(OUT), a, SOFFIT, up=False)
        X.flat(upper.difference(lower.buffer(-0.5)).buffer(0), b + lift, SOFFIT, up=False)
        X.flat(lower.difference(upper), b + 0.05, MEADOW)
        X.flat(upper, top + 0.05, MEADOW)
        if lift > 0.05:
            X.sides(upper.intersection(lower), b, b + lift, DARK)
    for g, lo in ((lower, a), (upper, b + lift)):
        far.sides(g, lo, lo + 3 * STOREY, COPPER)
        for i in range(0, 3):
            far.sides(g.buffer(0.1), lo + i * STOREY + 1.2, lo + (i + 1) * STOREY - 0.3, WINDOW)
        S.thing(CORNER)
        pleats(S, g, lo, 3)
        S.flat(g.buffer(OUT).difference(g.buffer(-0.5)), lo + 3 * STOREY + 0.5, COPING)
        S.sides(g.buffer(-0.5), lo + 3 * STOREY + 0.5, lo + 3 * STOREY, COPING)
    S.thing(CORNER)
    S.glow = True
    for r in [r for p in polygons(lower.buffer(-2.15)) for r in (p.exterior, *p.interiors)]:
        for q in shapely.get_coordinates(shapely.line_interpolate_point(r, np.arange(0, r.length, 3.2))):
            S.box(q, u, (0.16, 0.16), z, a, (226, 214, 180))
    S.glow = False
    beds, beds_at = 0, Polygon()
    for g, h in ((upper, top), (lower.difference(upper), b), (plot.difference(lower.buffer(3)).buffer(-1.5), z)):                     # the meadow in patches, the panels and the gardens
        x0, y0, x1, y1 = g.bounds
        for p in rng.uniform([x0, y0], [x1, y1], (420, 2)):
            e = shapely.affinity.rotate(shapely.affinity.scale(shapely.Point(p).buffer(1, quad_segs=3), *(rng.uniform(1.2, 4.2), rng.uniform(0.8, 2.2)) if h > z else (rng.uniform(4, 9), rng.uniform(1.8, 3.2))), rng.uniform(0, 180) if h > z else np.degrees(np.arctan2(u[1], u[0])))
            e = e.intersection(g.buffer(-1.2))
            if h == z and e.area and beds_at.intersects(e.buffer(2)):
                continue
            if e.area > (1.5 if h > z else 12):
                beds_at = beds_at.union(e)
                S.flat(e, h + 0.09 + 0.0004 * beds, FLOWERS[beds % 3] if h > z else MEADOW)
                beds += 1
                if beds % 6 == 0 or h == z:                                                                             # a shrub
                    q, r = np.asarray(e.representative_point().coords)[0], rng.uniform(0.6, 1.5)
                    S.round(q, [(h, r * 0.7), (h + r * 0.8, r), (h + r * 1.5, r * 0.7), (h + r * 1.8, 0.05)], (92, 128, 62), 7)
    for k in (0.1, 0.42, 0.74):
        q = CORNER + u * LONG * k * 0.8 + np.array([-u[1], u[0]]) * 8.5
        r = rect(q, u, 15, 7).intersection(upper.buffer(-2))
        if r.area > 50:
            S.prism(r, top, top + 2.6, DARK, PANELS)
    c = np.asarray(lower.union(upper).minimum_rotated_rectangle.exterior.coords)
    return {"long": round(float(max(np.hypot(*(c[1] - c[0])), np.hypot(*(c[2] - c[1])))), 1), "wide": WIDE, "high": round(top + 0.5 - z, 1), "plot": plot}


def findel(J):
    """Terminal A and the Skypark, where the area has them."""
    if not J.outline.contains(Polygon(ROOF_AT)):
        J.said["findel"] = {}
        return
    hall = Polygon(ROOF_AT).buffer(-3)
    J.concrete = [[*(round(float(v), 1) for v in np.asarray(hall.centroid.coords)[0]), 900.0]]      # the forecourt's and the roads' steep ground is retaining walls, no rock
    foot = J.footprints()
    J.gone |= {j for j, f in enumerate(foot) if f is not None and f.intersection(hall).area > 0.5 * hall.area}
    said = {"terminal": terminal(J.shapes, J.far, J.ground.at)}
    s = skypark(J.shapes, J.far, J.ground.at, np.random.default_rng(14))
    plot = s.pop("plot")
    J.gone |= {j for j, f in enumerate(foot) if f is not None and f.area > 1 and f.intersection(plot).area > 0.5 * f.area}
    J.at.append(["public", "Skypark", *(round(float(v), 1) for v in np.asarray(plot.centroid.coords)[0]), 0.0, -1.0])
    J.said["findel"] = {**said, "skypark": s, "in their place": len(J.gone)}
