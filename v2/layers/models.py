"""Models: the vehicles of layer 12 and the objects of layer 13 as small meshes the viewer draws into the same
buffers as the tiles (specs: layer-12-vehicles.md, layer-13-events.md). A model is a handful of boxes in its own
frame: x forward, y to the left, z up, metres, origin at the ground under its centre. Nothing of the light is in
it: a face has its paint, its normal and its part's class, and the viewer's light pass does the rest (no baked
shadow, no shading; the brief).

The vehicles are v1's (pipeline/build_sprites.py, where they were drawn into sprites at 32 headings with a painted
shadow): the same boxes, kept as boxes. The owner, 30 Nov 2026, of v2's plain boxes: "add the car, bus, train,
trams to the test area (the good ones)".

A vertex is ten floats: x y z, normal, r g b (0..1), code. code = class + 16 * tint + 32 * turn: class is what the
part is (CLASSES: the light pass lights lamps and lit glass at night), tint 1 where the paint is the instance's own
colour times the vertex's (a car's body: one mesh for every colour), turn the part's place in its model's list of
turning parts (0: it stands still).

**What turns** (the owner, 2 Dec 2026, of the Christmas markets: "make them better also add animations"). A model
may have turning parts (`turns`, at most MAX_TURNS): each a pivot, an axis and a speed (radians a second). A part
of the first kind turns about its axis through the pivot (a roundabout, a big wheel's rim). A part of the second
kind has an anchor too: the anchor goes round the axis and the part goes with it without turning (a big wheel's
cabin hangs level from its place on the rim). The viewer turns them (v2/web/src/gl/shaders.ts MODEL_VS; turned()
below is the same sum, for the checks); a model's box is that of its parts at rest.
"""
from __future__ import annotations

import json
import math

import numpy as np

from v2.config import palette as palette_cfg

CLASSES = {"paint": 0, "glass": 1, "head": 2, "tail": 3, "lit_glass": 4, "blue": 5, "glow": 6, "twinkle": 7}
MAX_TURNS = 16         # the turning parts a model may have (the viewer's MODEL_VS holds as many)
CONE_SHADOW = {"obelisk", "gelle_fra", "dicks_lentz", "renert", "kaddish"}       # models that taper to a point: their shadow is a cone's, not their box's
# A model's shadow is its box's (a cone's for those above). One that is several things apart casts each thing's
# shadow, not the shadow of the box round them all: rows of the thing's middle x, y, its length, width and height
# (m), and its shape: 0 a box, 1 a cone, 3 a thing of rods and air (a wheel, a mast: light.json "airy"). (The
# Monument de la Solidarité is three walls and a flame 14 m before them; the big wheel's box was a slab of shadow
# 32 m wide and 33 m high, a tower crane's 34 m; a string of bulbs cast a wall's.)
CASTS = {
    "terrace_table": [[0, 0, 2.6, 2.6, 0.7, 0, 2.0]],         # its canvas, over the table (the seventh number: how high it begins)
    "big_wheel": [[0, 0, 6.0, 31.6, 33.0, 3]],
    "tower_crane": [[0, 0, 2.2, 2.2, 36.0, 3]],
    "trampolines": [[0, 0, 3.4, 13.2, 6.0, 3]],
    "light_string": [[0, -4.1, 0.2, 0.2, 4.9, 0], [0, 4.1, 0.2, 0.2, 4.9, 0]],
    "arch": [[0.1, -4.3, 0.5, 0.5, 5.3, 0], [0.1, 4.3, 0.5, 0.5, 5.3, 0]],
    "solidarite": [[-9.6, -3.0, 4.2, 4.6, 4.1, 0], [-16.5, -4.1, 6.2, 6.4, 8.5, 0], [-13.4, 5.5, 6.6, 7.2, 6.9, 0], [0, 0, 2.5, 2.5, 0.6, 0]],
    "colombes": [[0, 0, 7.6, 4.4, 0.55, 0], [0, 0, 2.9, 2.9, 2.3, 0], [0.3, 0.2, 2.2, 1.2, 5.9, 1]],
    "saltimbanques": [[0, 0, 2.6, 1.2, 0.8, 0], [-2.3, 1.3, 0.8, 0.8, 2.4, 0], [-0.3, 2.1, 0.8, 0.8, 2.3, 0], [2.2, 1.4, 0.8, 0.8, 2.4, 0],
                      [2.5, -1.3, 0.8, 0.8, 2.3, 0], [-1.2, -1.9, 0.8, 0.8, 2.3, 0]],
}
TINT = "tint"          # a part's colour (TINT, factor): the instance's colour times factor


def _c(group, name):
    """A paint of the one palette (v2/config/palette.json, specs/palette.md) as the 0..255 triple a part carries."""
    return tuple(int(v) for v in palette_cfg()[group][name]["rgb"])


def hexa(x0, x1, y0, y1, z0, z1, colour, front=0.0, back=0.0, side=0.0, part=None):
    """A box from x0..x1, y0..y1, z0..z1, its top face pulled in by `front` at +x, `back` at -x and `side` on both
    sides (windscreens, noses, rounded roofs). Returns (8 corners, colour, part id)."""
    b = [(x0, y0, z0), (x1, y0, z0), (x1, y1, z0), (x0, y1, z0)]
    t = [(x0 + back, y0 + side, z1), (x1 - front, y0 + side, z1), (x1 - front, y1 - side, z1), (x0 + back, y1 - side, z1)]
    return np.array(b + t, float), colour, part


def box(cx, cy, cz0, lx, ly, lz, colour, **kw):
    """Box centred on (cx, cy) along the ground, from height cz0 up by lz."""
    return hexa(cx - lx / 2, cx + lx / 2, cy - ly / 2, cy + ly / 2, cz0, cz0 + lz, colour, **kw)



FACES = [(0, 3, 2, 1), (4, 5, 6, 7), (0, 1, 5, 4), (1, 2, 6, 5), (2, 3, 7, 6), (3, 0, 4, 7)]  # bottom, top, sides


def wheels(xs, half_track, d=0.62, w=0.24, colour=None):
    return [box(x, s * half_track, 0.0, d, w, d, colour or _c("vehicles", "tyre"), part=900) for x in xs for s in (-1, 1)]


# ---- models -----------------------------------------------------------------------------------------------------


# ---- vehicles (v1's, as they were) ------------------------------------------------------------------------------

GLASS = _c("vehicles", "glass")
GLASS_LIT = _c("vehicles", "glass_lit")
HEAD = _c("vehicles", "head_lamp")
TAIL = _c("vehicles", "tail_lamp")
DARK = _c("vehicles", "trim_dark")


def car(body):
    roof = (TINT, 0.95) if body[0] == TINT else tuple(int(c * 0.95) for c in body)
    return [
        *wheels((-1.38, 1.38), 0.78),
        hexa(-2.2, 2.2, -0.9, 0.9, 0.28, 0.98, body, front=0.25, back=0.08),              # lower body, sloped bonnet
        hexa(-1.45, 0.85, -0.82, 0.82, 0.98, 1.42, GLASS, front=0.55, back=0.32, side=0.08),  # glass band
        hexa(-1.13, 0.3, -0.74, 0.74, 1.42, 1.5, roof),                                     # roof
        box(2.19, 0.6, 0.7, 0.04, 0.32, 0.13, HEAD, part=901), box(2.19, -0.6, 0.7, 0.04, 0.32, 0.13, HEAD, part=901),
        box(-2.19, 0.62, 0.74, 0.04, 0.3, 0.12, TAIL, part=902), box(-2.19, -0.62, 0.74, 0.04, 0.3, 0.12, TAIL, part=902),
    ]


def van(body):
    return [
        *wheels((-1.85, 1.75), 0.86, d=0.68),
        hexa(-2.75, 2.75, -1.0, 1.0, 0.32, 1.12, body, front=0.12),                       # lower body
        hexa(-2.75, 1.25, -1.0, 1.0, 1.12, 2.3, body, side=0.04),                          # load box
        hexa(1.25, 2.55, -0.97, 0.97, 1.12, 2.12, GLASS, front=0.7, side=0.06),            # cab glass
        hexa(1.25, 1.85, -0.92, 0.92, 2.12, 2.24, body),                                   # cab roof
        box(2.74, 0.68, 0.82, 0.04, 0.34, 0.16, HEAD, part=901), box(2.74, -0.68, 0.82, 0.04, 0.34, 0.16, HEAD, part=901),
        box(-2.74, 0.82, 0.8, 0.04, 0.22, 0.4, TAIL, part=902), box(-2.74, -0.82, 0.8, 0.04, 0.22, 0.4, TAIL, part=902),
    ]


WHITE = _c("vehicles", "white")


MULTI = [_c("vehicles", n) for n in ("multi_orange", "multi_yellow", "multi_green", "multi_red", "multi_blue", "multi_pink")]
# the blocks along a side of a city bus, front to back: (length m, colour index, -1 white, tall: up to the roof)
MULTI_BLOCKS = [(1.6, 1, False), (1.4, 0, False), (1.9, -1, False), (1.5, 2, True), (1.2, -1, False), (1.6, 3, True),
                (1.3, 4, False), (1.5, 5, False)]


def bus(livery=None):
    """A 12 m city bus in AVL's Multiplicity livery (the owner, 4 Dec 2026: "more like the real ones, specially
    colour wise"; photographs of AVL's buses): white, with blocks of orange, yellow, green, red, blue and pink along
    its lower sides, two of them rising past the windows to the roof, and an orange front under the windscreen.
    `livery` is no longer used: every bus wears it."""
    p = [*wheels((-3.0, 3.6), 1.06, d=0.95, w=0.3),
         box(0, 0, 0.32, 12.0, 2.55, 0.78, WHITE),                                       # white lower body
         box(0, 0, 1.1, 12.0, 2.5, 1.5, GLASS, part=903),                                # window band, lit from inside at night
         hexa(-6.0, 6.0, -1.275, 1.275, 2.6, 3.0, WHITE, side=0.08, front=0.05),         # white roof
         box(-1.0, 0, 3.0, 3.2, 1.7, 0.18, _c("vehicles", "bus_roof_unit"))]                             # roof air-conditioning
    for x in (-4.6, -2.3, 0.0, 2.3):                                                     # window pillars
        for s in (-1, 1):
            p.append(box(x, s * 1.255, 1.1, 0.16, 0.06, 1.5, WHITE, part=916))
    x = 6.0 - 0.3
    for L, c, tall in MULTI_BLOCKS:                                                      # the blocks of colour, both sides
        if c >= 0:
            for sd in (-1, 1):
                p.append(box(x - L / 2, sd * (2.55 / 2 + 0.015), 0.34, L, 0.04, 0.74 if not tall else 2.64, MULTI[c]))
        x -= L
    p.append(box(5.995, 0, 0.34, 0.04, 2.4, 0.76, MULTI[0], part=904))                  # orange front under the windscreen
    p += [box(5.99, s * 0.95, 0.55, 0.04, 0.34, 0.14, HEAD, part=901) for s in (-1, 1)]
    p += [box(-5.99, s * 1.0, 0.55, 0.04, 0.3, 0.3, TAIL, part=902) for s in (-1, 1)]
    return p


TRAM_BODY = _c("vehicles", "tram_body")
TRAM_SILVER = _c("vehicles", "tram_silver")
TURQ = _c("vehicles", "tram_turquoise")


def tram(end):
    """One 9 m section of a Luxtram CAF Urbos (five make a tram). `end`: a cab section, nose at +x."""
    L, W = 9.0, 2.65
    x0, x1 = -L / 2, L / 2
    nose = 1.3 if end else 0.0
    p = [box(0, 0, 0.12, L - 1.0, W - 0.5, 0.25, DARK, part=905),                       # skirted bogie
         hexa(x0, x1, -W / 2, W / 2, 0.36, 1.02, TRAM_BODY, front=0.25 if end else 0.0),  # lower body
         box(0, 0, 0.36, L, W + 0.02, 0.16, TURQ, part=906),                              # charcoal skirt line
         box(-nose / 2, 0, 1.02, L - nose, W, 1.58, TRAM_BODY),                           # white upper body
         hexa(x0, x1 - nose * 0.6, -W / 2, W / 2, 2.6, 3.2, TRAM_SILVER, side=0.12, front=0.35 if end else 0.0)]
    # windows between the doors, on both sides
    doors = (-L / 4, L / 4)
    spans = [(x0 + 0.25, doors[0] - 0.8), (doors[0] + 0.8, doors[1] - 0.8), (doors[1] + 0.8, x1 - nose - 0.25)]
    for s in (-1, 1):                                                                     # Luxtram's charcoal glass band
        p.append(box(-nose / 2, s * (W / 2 + 0.005), 1.08, L - nose - 0.1, 0.03, 1.4, TURQ, part=906))
    for a, b in spans:
        for s in (-1, 1):
            p.append(box((a + b) / 2, s * (W / 2 + 0.01), 1.18, b - a, 0.04, 1.22, GLASS, part=903))
    for x in doors:                                                                       # doors, charcoal glass
        for s in (-1, 1):
            p.append(box(x, s * (W / 2 + 0.015), 0.52, 1.3, 0.05, 1.95, TURQ, part=907))
    if end:
        # tapered nose: wrap-round windscreen, charcoal mask under it
        p.append(hexa(x1 - nose, x1 - 0.25, -W / 2 + 0.02, W / 2 - 0.02, 1.02, 2.6, GLASS, front=0.55, part=913))
        p.append(hexa(x1 - 0.6, x1 - 0.05, -W / 2 + 0.05, W / 2 - 0.05, 0.62, 1.05, TURQ, front=0.12, part=908))
        p += [box(x1 - 0.02, s * 0.9, 0.62, 0.06, 0.3, 0.12, HEAD, part=901) for s in (-1, 1)]
        p += [box(x1 - 0.02, s * 0.5, 0.62, 0.06, 0.2, 0.12, TAIL, part=902) for s in (-1, 1)]
    else:
        p.append(box(0, 0, 3.2, 3.0, 1.4, 0.4, _c("vehicles", "tram_roof_unit")))                         # roof equipment
    return p


CFL_RED = _c("vehicles", "train_red")
TRAIN_WHITE = _c("vehicles", "train_white")


def coach(cab):
    """One 26 m CFL double-deck coach. `cab`: the driving car, red nose at +x."""
    L, W = 26.0, 2.8
    x0, x1 = -L / 2, L / 2
    p = [box(-8.6, 0, 0.0, 2.6, W - 0.6, 0.85, DARK, part=905), box(8.6, 0, 0.0, 2.6, W - 0.6, 0.85, DARK, part=905),
         box(0, 0, 0.55, L, W, 0.5, CFL_RED),                                             # red lower band
         hexa(x0, x1, -W / 2, W / 2, 1.05, 4.25, TRAIN_WHITE, side=0.12),                 # white body
         hexa(x0 + 0.3, x1 - 0.3, -W / 2 + 0.02, W / 2 - 0.02, 4.25, 4.6, _c("vehicles", "train_roof"), side=0.35),  # roof
         box(0, 0, 1.45, L - 4.6, W + 0.04, 0.72, GLASS, part=903),                       # lower deck windows
         box(0, 0, 2.95, L - 2.2, W - 0.18, 0.8, GLASS, part=903)]                        # upper deck windows
    for x in (-10.4, 10.4):                                                               # red doors over the bogies
        for s in (-1, 1):
            p.append(box(x, s * (W / 2 + 0.02), 0.6, 1.4, 0.04, 2.2, CFL_RED, part=911))
    if cab:
        nose = 2.4
        p[3] = hexa(x0, x1 - nose, -W / 2, W / 2, 1.05, 4.25, TRAIN_WHITE, side=0.12)
        p[4] = hexa(x0 + 0.3, x1 - nose - 0.3, -W / 2 + 0.02, W / 2 - 0.02, 4.25, 4.6, _c("vehicles", "train_roof"), side=0.35)
        p[6] = box(-0.9, 0, 2.95, L - 2.2 - 1.8, W - 0.18, 0.8, GLASS, part=903)
        p.append(hexa(x1 - nose, x1, -W / 2, W / 2, 0.55, 3.0, CFL_RED, front=1.2, side=0.15, part=912))  # red nose
        p.append(hexa(x1 - nose, x1 - 1.2, -W / 2 + 0.15, W / 2 - 0.15, 3.0, 4.0, CFL_RED, front=0.6, side=0.15, part=912))
        p.append(hexa(x1 - 1.25, x1 - 0.6, -W / 2 + 0.3, W / 2 - 0.3, 1.9, 3.0, GLASS, front=0.5, part=913))  # windscreen
        p += [box(x1 + 0.02, s * 1.0, 0.9, 0.08, 0.3, 0.16, HEAD, part=901) for s in (-1, 1)]
        for s in (-1, 1):                                                                 # the green panel at the bicycles' door
            p.append(box(-6.5, s * (W / 2 + 0.025), 1.05, 3.2, 0.04, 3.1, _c("vehicles", "train_green")))
    return p


def loco():
    """A 19 m CFL electric locomotive (pushes the double-deck set from the other end)."""
    L, W = 19.0, 2.95
    x0, x1 = -L / 2, L / 2
    p = [box(-5.6, 0, 0.0, 3.2, W - 0.6, 0.9, DARK, part=905), box(5.6, 0, 0.0, 3.2, W - 0.6, 0.9, DARK, part=905),
         hexa(x0, x1, -W / 2, W / 2, 0.75, 3.95, CFL_RED, front=0.35, back=0.35, side=0.12),  # red body
         box(0, 0, 1.6, L - 3.0, W + 0.04, 0.42, TRAIN_WHITE, part=914),                      # white side band
         hexa(x0 + 0.6, x1 - 0.6, -W / 2 + 0.25, W / 2 - 0.25, 3.95, 4.3, _c("vehicles", "loco_roof")),   # roof
         box(-3.5, 0, 4.3, 3.0, 1.2, 0.35, _c("vehicles", "loco_roof_unit")), box(3.5, 0, 4.3, 3.0, 1.2, 0.35, _c("vehicles", "loco_roof_unit"))]
    # cab windscreens, lying on the sloped ends just proud of the body
    slope = 0.35 / 3.2
    xb, xt = x1 - slope * (2.6 - 0.75) + 0.02, x1 - slope * (3.45 - 0.75) + 0.02
    p.append(hexa(x1 - 0.6, xb, -W / 2 + 0.35, W / 2 - 0.35, 2.6, 3.45, GLASS, front=xb - xt, part=913))
    p.append(hexa(-xb, -(x1 - 0.6), -W / 2 + 0.35, W / 2 - 0.35, 2.6, 3.45, GLASS, back=xb - xt, part=913))
    # Lamps at both ends. In a CFL push-pull set the locomotive is always at the back, its +x end coupled to the
    # coaches: those lamps stay dark (917), and the -x end, the end of the train, shows red tail lamps.
    p += [box(L / 2 - 0.02, s * 1.0, 1.0, 0.06, 0.3, 0.16, HEAD, part=917) for s in (-1, 1)]
    p += [box(-(L / 2 - 0.02), s * 1.0, 1.0, 0.06, 0.3, 0.16, TAIL, part=902) for s in (-1, 1)]
    return p


# Emergency vehicles. Lamp parts (901, 902, 915) are left unshaded and uninked; the flashing itself is drawn by the
# viewer over the blue lamps.
BLUE_LAMP = _c("vehicles", "blue_lamp")
POLICE_BLUE = _c("vehicles", "police_blue")
HI_VIS_YELLOW = _c("vehicles", "hi_vis_yellow")
FIRE_RED = _c("vehicles", "fire_red")
MARK_RED = _c("vehicles", "mark_red")
MARK_GREEN = _c("vehicles", "mark_green")


def checks(x0, x1, z0, rows, size, half_w, a, b, part):
    """Battenburg markings: `rows` rows of squares of `size` metres from x0 to x1 and from height z0 up, alternating
    colours a and b, just proud of both sides."""
    p = []
    n = max(1, round((x1 - x0) / size))
    sx = (x1 - x0) / n
    for s in (-1, 1):
        for r in range(rows):
            for i in range(n):
                col = a if (i + r) % 2 == 0 else b
                p.append(box(x0 + (i + 0.5) * sx, s * (half_w + 0.015), z0 + r * size, sx, 0.03, size, col, part=part))
    return p


def police():
    """Luxembourg Police patrol car: white estate, blue and yellow checks along the sides, blue light bar."""
    body = WHITE
    p = [
        *wheels((-1.4, 1.42), 0.8),
        hexa(-2.25, 2.25, -0.92, 0.92, 0.28, 1.0, body, front=0.25, back=0.06),
        hexa(-1.75, 0.85, -0.84, 0.84, 1.0, 1.44, GLASS, front=0.55, back=0.12, side=0.08),   # estate: long glass
        hexa(-1.62, 0.3, -0.76, 0.76, 1.44, 1.52, body),
        hexa(1.6, 2.25, -0.93, 0.93, 0.62, 0.86, POLICE_BLUE, front=0.2, part=931),          # blue bonnet band
        *checks(-2.2, 1.55, 0.44, 2, 0.24, 0.92, POLICE_BLUE, HI_VIS_YELLOW, 930),
        box(-0.35, 0, 1.52, 0.32, 1.25, 0.13, _c("vehicles", "light_bar"), part=932),                        # light bar base
        box(-0.35, 0.36, 1.6, 0.26, 0.44, 0.12, BLUE_LAMP, part=915),
        box(-0.35, -0.36, 1.6, 0.26, 0.44, 0.12, BLUE_LAMP, part=915),
        box(2.24, 0.6, 0.72, 0.04, 0.32, 0.13, HEAD, part=901), box(2.24, -0.6, 0.72, 0.04, 0.32, 0.13, HEAD, part=901),
        box(-2.24, 0.64, 0.76, 0.04, 0.3, 0.12, TAIL, part=902), box(-2.24, -0.64, 0.76, 0.04, 0.3, 0.12, TAIL, part=902),
    ]
    return p


def ambulance(mark):
    """CGDIS ambulance: white cab and box body, yellow and red (or green) checks, blue lamps at the corners."""
    L2, W2 = 2.9, 1.05
    p = [
        *wheels((-1.75, 1.95), 0.92, d=0.7),
        hexa(-L2, L2, -W2, W2, 0.32, 1.1, WHITE, front=0.14),                                  # lower body
        hexa(-L2, 1.2, -W2, W2, 1.1, 2.7, WHITE, side=0.04),                                    # box body
        hexa(1.2, 2.72, -1.0, 1.0, 1.1, 2.2, GLASS, front=0.72, side=0.06),                     # cab glass
        hexa(1.2, 1.95, -0.95, 0.95, 2.2, 2.32, WHITE),                                         # cab roof
        *checks(-2.85, 1.15, 0.62, 2, 0.3, W2, HI_VIS_YELLOW, mark, 930),
        box(-L2 + 0.03, 0, 1.25, 0.04, 1.6, 0.3, mark, part=931),                               # band on the back
        box(L2 - 0.04, 0, 0.92, 0.04, 1.7, 0.16, mark, part=931),                               # band on the nose
        box(1.55, 0, 2.32, 0.3, 1.5, 0.12, _c("vehicles", "light_bar"), part=932),                             # light bar on the cab
        box(1.55, 0.45, 2.4, 0.24, 0.5, 0.12, BLUE_LAMP, part=915),
        box(1.55, -0.45, 2.4, 0.24, 0.5, 0.12, BLUE_LAMP, part=915),
        box(-2.75, 0.85, 2.7, 0.22, 0.22, 0.14, BLUE_LAMP, part=915),                           # rear corner lamps
        box(-2.75, -0.85, 2.7, 0.22, 0.22, 0.14, BLUE_LAMP, part=915),
        box(L2 - 0.01, 0.7, 0.84, 0.04, 0.34, 0.16, HEAD, part=901), box(L2 - 0.01, -0.7, 0.84, 0.04, 0.34, 0.16, HEAD, part=901),
        box(-L2 + 0.01, 0.84, 0.8, 0.04, 0.22, 0.4, TAIL, part=902), box(-L2 + 0.01, -0.84, 0.8, 0.04, 0.22, 0.4, TAIL, part=902),
    ]
    return p


def fire_engine():
    """CGDIS fire engine: red, cab in front, equipment body with white stripes, ladder on the roof, blue lamps."""
    L2, W2 = 4.5, 1.25
    grey = _c("vehicles", "fire_grey")
    p = [
        *wheels((-2.6, -1.3, 2.75), 1.08, d=1.0, w=0.32),
        hexa(-L2, L2, -W2, W2, 0.42, 1.3, FIRE_RED, front=0.1),                                  # chassis level
        hexa(-L2, 2.3, -W2, W2, 1.3, 3.0, FIRE_RED, side=0.04),                                   # equipment body
        hexa(2.3, 4.4, -1.22, 1.22, 1.3, 2.75, FIRE_RED, front=0.35, side=0.05),                  # cab
        hexa(3.05, 4.42, -1.18, 1.18, 1.75, 2.62, GLASS, front=0.32, part=913),                   # windscreen
        box(2.75, 0, 1.75, 0.55, W2 * 2 + 0.03, 0.75, GLASS, part=920),                           # cab side windows
        box(-1.1, 0, 1.0, 6.7, W2 * 2 + 0.04, 0.32, WHITE, part=930),                             # white stripes
        box(-1.1, 0, 2.62, 6.7, W2 * 2 + 0.04, 0.3, WHITE, part=930),
        box(3.35, 0, 1.0, 2.2, W2 * 2 + 0.04, 0.32, WHITE, part=930),
        box(-L2 + 0.04, 0, 1.0, 0.06, W2 * 2 - 0.1, 0.32, WHITE, part=930),
        # shutters: darker panels between the stripes
        *[box(x, s * (W2 + 0.012), 1.4, 1.5, 0.03, 1.14, _c("vehicles", "fire_red_dark"), part=934) for x in (-3.4, -1.7, 0.0, 1.55)
          for s in (-1, 1)],
        # roof ladder: two rails and rungs
        box(-1.0, 0.55, 3.0, 6.4, 0.1, 0.16, grey, part=933), box(-1.0, -0.55, 3.0, 6.4, 0.1, 0.16, grey, part=933),
        *[box(x, 0, 3.02, 0.08, 1.1, 0.1, grey, part=933) for x in np.arange(-4.0, 2.2, 0.55)],
        box(3.3, 0, 2.75, 0.32, 1.9, 0.12, _c("vehicles", "light_bar"), part=932),                                # light bar on the cab
        box(3.3, 0.6, 2.83, 0.26, 0.62, 0.13, BLUE_LAMP, part=915),
        box(3.3, -0.6, 2.83, 0.26, 0.62, 0.13, BLUE_LAMP, part=915),
        box(-4.3, 1.0, 3.0, 0.22, 0.22, 0.16, BLUE_LAMP, part=915), box(-4.3, -1.0, 3.0, 0.22, 0.22, 0.16, BLUE_LAMP, part=915),
        box(L2 - 0.01, 0.85, 0.85, 0.04, 0.34, 0.18, HEAD, part=901), box(L2 - 0.01, -0.85, 0.85, 0.04, 0.34, 0.18, HEAD, part=901),
        box(-L2 + 0.01, 1.0, 0.7, 0.04, 0.24, 0.3, TAIL, part=902), box(-L2 + 0.01, -1.0, 0.7, 0.04, 0.24, 0.3, TAIL, part=902),
    ]
    return p




CAR_COLOURS = {n: _c("vehicles", "car_" + n)   # warm, slightly muted: they sit on a painted map
               for n in ("red", "blue", "white", "black", "silver", "yellow", "green", "teal")}
VAN_COLOURS = {n: _c("vehicles", "van_" + n) for n in ("white", "silver", "blue")}
BUS_LIVERIES = {n: _c("vehicles", "bus_" + n) for n in ("avl", "rgtr")}


# ---- v2's own ----------------------------------------------------------------------------------------------------

def funicular():
    """One cabin of the Pfaffenthal-Kirchberg funicular: a long glazed cabin, silver over a red skirt with CFL's
    dark grey doors (photographs of it, 4 Dec 2026), level on its
    slope (the real cabin's floor is stepped; the box is not). It fits its way: no wider than the track's 2.5 m and
    no higher than its tunnels' 3 m (the tunnel view draws the tubes by those; a cabin 2.6 m by 3.4 m stuck out)."""
    L, W, K = 14.0, 2.3, 2.9 / 3.4
    p = [box(0, 0, 0.1, L - 1.6, W - 0.5, 0.3, DARK, part=905),
         box(0, 0, 0.4, L, W, 0.7, _c("vehicles", "funicular_body")),
         hexa(-L / 2, L / 2, -W / 2, W / 2, 1.1, 3.0, _c("vehicles", "funicular_silver"), front=0.5, back=0.5),
         hexa(-L / 2 + 0.6, L / 2 - 0.6, -W / 2 + 0.1, W / 2 - 0.1, 3.0, 3.35, _c("vehicles", "funicular_roof"), side=0.2),
         box(0, 0, 1.35, L - 1.8, W + 0.04, 1.3, GLASS, part=903)]
    for x in (-4.2, 0.0, 4.2):
        for s in (-1, 1):
            p.append(box(x, s * (W / 2 + 0.03), 0.5, 1.3, 0.05, 2.2, _c("vehicles", "funicular_stripe"), part=911))
    return [(v * np.array([1.0, 1.0, K]), col, part) for v, col, part in p]


# The sizes the viewer's simulation moves them by (v2/web/src/vehicles.ts SIZES: length, width, height in metres;
# the viewer refuses a release whose models differ). A model is stretched along its length to its size.
SIZES = {"car": (4.4, 1.8, 1.45), "van": (5.4, 2.0, 2.2), "bus": (12.0, 2.55, 3.1), "police": (4.7, 1.85, 1.5),
         "ambulance": (5.9, 2.1, 2.6), "fire": (8.5, 2.5, 3.2), "tram_end": (9.5, 2.65, 3.6), "tram_mid": (8.7, 2.65, 3.6),
         "train_cab": (26.8, 2.9, 4.6), "train_coach": (26.8, 2.9, 4.6), "train_loco": (19.0, 2.9, 4.6),
         "funicular": (14.0, 2.4, 2.9)}

BODY = (TINT, 1.0)


def vehicles():
    """kind -> (parts, the colours an instance may have; [] for one livery)."""
    cols = lambda d: [list(c) for c in d.values()]  # noqa: E731
    return {
        "car": (car(BODY), cols(CAR_COLOURS)), "van": (van(BODY), cols(VAN_COLOURS)), "bus": (bus(), []),
        "police": (police(), []), "ambulance": (ambulance(MARK_RED), []), "fire": (fire_engine(), []),
        "tram_end": (tram(True), []), "tram_mid": (tram(False), []),
        "train_cab": (coach(True), []), "train_coach": (coach(False), []), "train_loco": (loco(), []),
        "funicular": (funicular(), []),
    }


# ---- the objects of events (layer 13) ----------------------------------------------------------------------------
# Drawn from photographs of each event at its place (30 Nov 2026, the owner: "look at the picture of the same day
# on that location"): the Christmas market's dark wooden chalets under fir garlands and warm lights, its tall
# fir with a star; the Octave fair's bright stalls, its white marquee and its roundabout; the white market tents
# of the Eimaischen with pottery on their tables; the black roofed stages of the music nights. No people and no
# cars are in them (the brief), and nothing of the light: a lamp is a part of class "glow", lit by the viewer once
# the sun is low. An object's front is its +x side.

GLOW = 940
TWINKLE = 941          # a festive bulb: it glows as a lamp does, and twinkles
WOOD, WOOD_DARK, WOOD_PALE = _c("events", "wood"), _c("events", "wood_dark"), _c("events", "wood_pale")
FIR = _c("events", "fir")
BULB = _c("events", "bulb")
CANVAS = _c("events", "canvas")
RED, CREAM, GOLD = _c("events", "red"), _c("events", "cream"), _c("events", "gold")
BLACK, STEEL = _c("events", "black"), _c("events", "steel")
VIOLET, ORANGE = _c("events", "violet"), _c("events", "orange")
RIDE_BLUE, RIDE_WHITE = _c("events", "ride_blue"), _c("events", "ride_white")
ADVENT_RED, ADVENT_GREEN, NET = _c("events", "advent_red"), _c("events", "advent_green"), _c("events", "net")
FAIRY = [BULB, RED, _c("events", "bulb_blue"), ADVENT_GREEN]          # a string of coloured bulbs, in turn
CHALET_COLOURS = [list(ADVENT_RED), list(ADVENT_GREEN), list(RIDE_BLUE), list(GOLD)]     # a chalet's roof and awning


def faces(Q, colour, part=None):
    """A part given as its faces: rows of four corners (a triangle repeats its last)."""
    return np.array(Q, float).reshape(-1, 4, 3), colour, part


def frustum(cx, cy, z0, z1, r0, r1, colour, n=8, turn=0.0, part=None, stripes=None):
    """A cone's slice with n flat sides, radius r0 at z0 and r1 at z1, and its top (a tent's roof, a fir's tier, a
    roundabout). stripes: colours taken in turn by the sides, each side then a part of its own."""
    a = turn + np.arange(n + 1) * 2 * np.pi / n
    lo = np.column_stack([cx + r0 * np.cos(a), cy + r0 * np.sin(a), np.full(n + 1, z0)])
    hi = np.column_stack([cx + r1 * np.cos(a), cy + r1 * np.sin(a), np.full(n + 1, z1)])
    sides = [[lo[i], lo[i + 1], hi[i + 1], hi[i]] for i in range(n)]
    top = [[hi[i], hi[i + 1], (cx, cy, z1), (cx, cy, z1)] for i in range(n)] if r1 > 1e-6 else []
    if stripes:
        return [faces([q], stripes[i % len(stripes)], part) for i, q in enumerate(sides)] + ([faces(top, stripes[0], part)] if top else [])
    return [faces(sides + top, colour, part)]


def bulbs(points, size=0.24, colour=BULB):
    """Festive bulbs: with one colour all of it, with a list of colours each in turn."""
    many = isinstance(colour, list)
    return [box(x, y, z, size, size, size, colour[i % len(colour)] if many else colour, part=TWINKLE) for i, (x, y, z) in enumerate(points)]


def turning(parts, turn):
    """The parts as parts of their model's turning part number `turn` (1 is the first of its `turns`)."""
    return [(p[0], p[1], p[2], turn) for p in parts]


def turn_about(pivot, axis, rad_s, anchor=None):
    """One of a model's turning parts (the module's head): about `axis` through `pivot`; with an anchor, carried
    round level."""
    a = np.array(axis, float)
    return {"pivot": [float(v) for v in pivot], "axis": [float(v) for v in a / np.linalg.norm(a)], "rad_s": float(rad_s),
            "anchor": None if anchor is None else [float(v) for v in anchor]}


def wave_along(pivot, axis, rad_s, length, amp, k):
    """One of a model's moving parts that waves (a flag): each point is moved along `axis` by amp times its share of
    `length` out from `pivot` (along the model's x) times sin(rad_s t - k x): a wave that runs out along it, still at
    the pole."""
    T = turn_about(pivot, axis, rad_s)
    T["wave"] = [float(length), float(amp), float(k)]
    return T


def turned(M, turns, t):
    """The mesh M (rows of ten) as it stands t seconds on: MODEL_VS's sum, for a model at the origin whose own
    start is 0. Returns the vertices' places."""
    P = M[:, :3].astype(float).copy()
    which = (M[:, 9] // 32).astype(int)
    for i, T in enumerate(turns, start=1):
        m = which == i
        if not m.any():
            continue
        k, th = np.array(T["axis"]), T["rad_s"] * t
        if T.get("wave"):
            L, A, kw = T["wave"]
            x = P[m, 0] - T["pivot"][0]
            P[m] = P[m] + np.outer(A * np.clip(x / L, 0.0, 1.0) * np.sin(th - kw * x), k)
            continue
        rot = lambda v: v * math.cos(th) + np.cross(k, v) * math.sin(th) + np.outer(v @ k, k) * (1 - math.cos(th))   # noqa: E731
        piv = np.array(T["pivot"])
        if T["anchor"] is None:
            P[m] = piv + rot(P[m] - piv)
        else:
            q = (np.array(T["anchor"]) - piv)[None, :]
            P[m] = P[m] + (rot(q) - q)
    return P


def chalet():
    """A Christmas market's chalet (the owner, 2 Dec 2026, of the first, all dark boards: "so dull"): honey boards
    on a dark plinth, a counter open to the front with its goods, a roof in the chalet's own colour with white
    boards along its eaves, a striped awning over the counter, a fir garland with red bows, coloured bulbs along
    the awning and up the gables, a lit star on a short mast."""
    D, W = 2.4, 3.2
    own = (TINT, 1.0)
    p = [box(0, 0, 0.0, D + 0.1, W + 0.1, 0.3, WOOD_DARK), box(0, 0, 0.3, D, W, 1.9, WOOD_PALE)]
    p += [box(sx * (D / 2 - 0.02), sy * (W / 2 - 0.02), 0.3, 0.16, 0.16, 1.9, WOOD) for sx in (-1, 1) for sy in (-1, 1)]
    p += [box(D / 2 + 0.01, 0, 1.0, 0.04, W - 0.7, 0.95, _c("events", "counter_chalet"), part=903),            # the open counter
          box(D / 2 + 0.2, 0, 0.92, 0.4, W - 0.3, 0.08, WOOD)]                                                # its shelf
    for y, c, h in ((-1.0, RED, 0.22), (-0.5, GOLD, 0.16), (0.0, CREAM, 0.24), (0.5, ADVENT_GREEN, 0.18), (1.0, ORANGE, 0.2)):
        p.append(box(D / 2 + 0.3, y, 1.0, 0.16, 0.28, h, c))
    p += [hexa(-D / 2 - 0.45, D / 2 + 0.45, -W / 2 - 0.3, W / 2 + 0.3, 2.2, 3.15, own, front=D / 2 + 0.45, back=D / 2 + 0.45),
          box(D / 2 + 0.47, 0, 2.16, 0.07, W + 0.66, 0.16, CREAM), box(-D / 2 - 0.47, 0, 2.16, 0.07, W + 0.66, 0.16, CREAM),
          box(0, 0, 3.13, 0.16, W + 0.66, 0.08, CREAM)]
    n = 8
    for i in range(n):                                                                    # the awning's stripes
        y0 = -W / 2 - 0.1 + i * (W + 0.2) / n
        q = [(D / 2 + 0.02, y0, 2.12), (D / 2 + 1.0, y0, 1.86), (D / 2 + 1.0, y0 + (W + 0.2) / n, 1.86), (D / 2 + 0.02, y0 + (W + 0.2) / n, 2.12)]
        p.append(faces([q], own if i % 2 == 0 else CANVAS))
    p.append(box(D / 2 + 1.0, 0, 1.74, 0.1, W + 0.3, 0.14, FIR))                         # the garland, and its bows
    p += [box(D / 2 + 1.06, y, 1.72, 0.06, 0.24, 0.2, RED) for y in (-1.2, 0.0, 1.2)]
    p += bulbs([(D / 2 + 1.08, y, 1.62) for y in np.arange(-W / 2, W / 2 + 0.01, 0.4)], size=0.2, colour=FAIRY)
    p += bulbs([(x, s * (W / 2 + 0.34), 2.24 + (D / 2 + 0.45 - abs(x)) * 0.5) for x in (-1.2, -0.6, 0.0, 0.6, 1.2) for s in (-1, 1)], size=0.2, colour=FAIRY)
    p += [box(0, 0, 3.2, 0.07, 0.07, 0.45, WOOD_DARK), box(0, 0, 3.6, 0.5, 0.12, 0.5, GOLD, part=GLOW)]
    return p


def light_string():
    """A string of coloured bulbs hung between two posts 8 m apart (along y), sagging to its middle, a lit star
    hanging there."""
    L, H = 8.0, 4.6
    p = [box(0, s * L / 2, 0.0, 0.16, 0.16, H, WOOD_DARK) for s in (-1, 1)]
    p += [box(0, s * L / 2, H, 0.3, 0.3, 0.3, GOLD, part=GLOW) for s in (-1, 1)]
    ys = np.linspace(-L / 2 + 0.25, L / 2 - 0.25, 17)
    p += bulbs([(0.0, y, H - 0.15 - 0.9 * (1 - (2 * y / L) ** 2)) for y in ys], size=0.22, colour=FAIRY)
    p.append(box(0, 0, H - 1.75, 0.1, 0.6, 0.6, GOLD, part=GLOW))
    return p


def market_tent():
    """A market's white tent (the Eimaischen's): four posts, a pointed white roof, a table of pottery."""
    p = [box(sx * 1.4, sy * 1.4, 0.0, 0.08, 0.08, 2.1, STEEL) for sx in (-1, 1) for sy in (-1, 1)]
    p.append(box(0, 0, 2.05, 3.0, 3.0, 0.22, CANVAS))
    p += frustum(0, 0, 2.27, 3.15, 2.12, 0.0, CANVAS, n=4, turn=np.pi / 4)
    p.append(box(0.5, 0, 0.72, 0.9, 2.3, 0.08, WOOD_PALE))
    for y, c in zip(np.linspace(-0.95, 0.95, 7), (ORANGE, _c("events", "pottery_blue"), RED, GOLD, _c("events", "pottery_green"), CREAM, _c("events", "pottery_violet"))):
        p.append(box(0.5, y, 0.8, 0.24, 0.2, 0.2, c))
    return p


def fair_stall():
    """A fairground stall (the Octave's Maertchen): a painted trailer open to the front under a striped awning, a
    lit sign along its roof."""
    D, W = 2.4, 5.0
    p = [box(0, 0, 0.3, D, W, 2.3, (TINT, 1.0)),
         box(D / 2 + 0.01, 0, 1.1, 0.04, W - 0.6, 1.1, _c("events", "counter_stall"), part=903),
         box(D / 2 + 0.25, 0, 1.0, 0.5, W - 0.2, 0.1, CREAM),
         box(0, 0, 2.6, D + 0.1, W + 0.1, 0.12, (TINT, 0.8)),
         box(D / 2 - 0.1, 0, 2.72, 0.12, W - 0.4, 0.5, CREAM),
         box(D / 2 - 0.02, 0, 2.82, 0.06, W - 1.0, 0.3, GOLD, part=GLOW)]
    n = 10
    for i in range(n):                                                                    # the awning's stripes
        y0 = -W / 2 + i * W / n
        q = [(D / 2, y0, 2.6), (D / 2 + 1.1, y0, 2.25), (D / 2 + 1.1, y0 + W / n, 2.25), (D / 2, y0 + W / n, 2.6)]
        p.append(faces([q], RED if i % 2 == 0 else CANVAS))
    p += bulbs([(D / 2 + 1.12, y, 2.1) for y in np.arange(-W / 2 + 0.25, W / 2, 0.6)])
    return p


def marquee():
    """The big white tent over the fair's tables: posts, a ridged roof, rows of tables under it."""
    L, W = 16.0, 9.0
    p = [box(x, s * (W / 2 - 0.1), 0.0, 0.14, 0.14, 2.9, STEEL) for x in np.linspace(-L / 2 + 0.1, L / 2 - 0.1, 5) for s in (-1, 1)]
    p.append(box(0, 0, 2.8, L, W, 0.25, CANVAS))
    p.append(hexa(-L / 2, L / 2, -W / 2, W / 2, 3.05, 4.9, CANVAS, side=W / 2, front=1.2, back=1.2))
    for x in np.linspace(-L / 2 + 2.0, L / 2 - 2.0, 5):
        for y in (-2.4, 0.0, 2.4):
            p.append(box(x, y, 0.7, 0.8, 1.8, 0.08, WOOD_PALE))
    return p


def fir(height=12.0):
    """The market's tall fir: four tiers, a star, gold garlands and coloured lights wound round it."""
    k = height / 12.0
    p = [box(0, 0, 0.0, 0.5 * k, 0.5 * k, 1.4 * k, WOOD_DARK)]
    tiers = ((1.2, 4.6, 3.3, 1.5), (3.9, 7.1, 2.6, 1.0), (6.4, 9.4, 1.9, 0.55), (8.7, 11.4, 1.2, 0.0))
    for z0, z1, r0, r1 in tiers:
        p += frustum(0, 0, z0 * k, z1 * k, r0 * k, r1 * k, FIR, n=8)
    p.append(box(0, 0, 11.2 * k, 0.9 * k, 0.9 * k, 0.9 * k, GOLD, part=GLOW))
    pts = []
    for z0, z1, r0, r1 in tiers:
        for j, t in enumerate(np.linspace(0.04, 0.92, 26)):
            a = j * 1.45 + z0
            r = (r0 + (r1 - r0) * t) * k + 0.05
            pts.append((r * np.cos(a), r * np.sin(a), (z0 + (z1 - z0) * t) * k))
    return p + bulbs(pts[0::2], size=0.3 * k, colour=GOLD) + bulbs(pts[1::2], size=0.3 * k, colour=FAIRY)


def roundabout():
    """A fair's roundabout: a step it stands on; and turning on it a round floor, a mirrored drum, horses in three
    colours on gold poles, a striped roof with a pennant, lamps round its rim."""
    t = frustum(0, 0, 0.15, 0.45, 4.0, 4.0, RED, n=12)
    t += frustum(0, 0, 0.45, 3.3, 0.9, 0.9, CREAM, n=12)
    t += frustum(0, 0, 1.2, 2.4, 0.95, 0.95, None, n=12, stripes=(GOLD, _c("events", "bulb_blue")))
    t += frustum(0, 0, 3.0, 3.35, 4.3, 4.3, GOLD, n=12)
    t += frustum(0, 0, 3.35, 5.1, 4.3, 0.3, None, n=12, stripes=(RED, CREAM))
    t += [box(0, 0, 5.1, 0.1, 0.1, 0.9, GOLD), box(0.35, 0, 5.7, 0.7, 0.06, 0.3, RED), box(0, 0, 5.1, 0.3, 0.3, 0.3, GOLD, part=GLOW)]
    for i in range(12):
        a = i * np.pi / 6
        t.append(box(3.3 * np.cos(a), 3.3 * np.sin(a), 0.45, 0.08, 0.08, 2.55, GOLD))
        if i % 2 == 0:
            up = 0.95 + 0.5 * (i % 4 == 0)
            c = (CANVAS, GOLD, _c("events", "bulb_blue"))[i // 2 % 3]
            x, y = 2.6 * np.cos(a + 0.26), 2.6 * np.sin(a + 0.26)
            t += [box(x, y, up, 0.9, 0.35, 0.6, c), box(x + 0.4 * np.cos(a + 1.83), y + 0.4 * np.sin(a + 1.83), up + 0.5, 0.3, 0.3, 0.45, c),
                  box(x, y, up + 0.6, 0.5, 0.36, 0.12, RED)]                                    # a horse, its head, its saddle
    t += bulbs([(4.4 * np.cos(a), 4.4 * np.sin(a), 3.05) for a in np.arange(0, 2 * np.pi, np.pi / 12)], colour=FAIRY)
    return frustum(0, 0, 0.0, 0.15, 4.5, 4.5, WOOD_DARK, n=12) + turning(t, 1)


def arch():
    """A market's gate: two posts in fir, a beam, the market's name in lights (as a lit band)."""
    p = [box(0, s * 4.0, 0.0, 0.5, 0.5, 4.6, FIR) for s in (-1, 1)]
    p.append(box(0, 0, 4.6, 0.5, 8.9, 0.7, FIR))
    p.append(box(0.27, 0, 4.72, 0.06, 6.6, 0.42, GOLD, part=GLOW))
    p += bulbs([(0.3, s * 4.0, z) for s in (-1, 1) for z in np.arange(0.6, 4.4, 0.6)])
    return p


def stage():
    """A concert's stage: a deck, four trussed towers, a high roof, a dark back with a lit screen, loudspeakers at
    its sides and lamps along the roof's front. Seen from 30 degrees up, a roof hides what is behind its front
    edge and under it by 0.58 m a metre: the deck is shallow and the roof high, so the screen shows under it."""
    D, W = 7.0, 14.0
    p = [box(0, 0, 0.0, D, W, 1.4, BLACK),
         box(0, 0, 1.4, D - 0.2, W - 0.2, 0.06, _c("events", "deck")),                           # the deck's floor
         box(-D / 2 + 0.15, 0, 1.4, 0.3, W, 8.0, BLACK),
         box(-D / 2 + 0.34, 0, 1.9, 0.06, W - 3.0, 4.4, VIOLET, part=GLOW),
         box(-D / 2 + 0.36, -2.6, 2.6, 0.06, 3.2, 2.4, _c("events", "screen_blue"), part=GLOW),
         box(-D / 2 + 0.36, 2.9, 3.4, 0.06, 2.6, 2.0, _c("events", "screen_pink"), part=GLOW)]
    p += [box(sx * (D / 2 - 0.3), sy * (W / 2 - 0.3), 1.4, 0.5, 0.5, 8.2, STEEL) for sx in (-1, 1) for sy in (-1, 1)]
    p.append(hexa(-D / 2 - 0.3, D / 2 + 0.5, -W / 2 - 0.3, W / 2 + 0.3, 9.6, 10.3, BLACK, front=0.8, side=0.5))
    p.append(box(D / 2 + 0.15, 0, 9.2, 0.3, W, 0.4, STEEL))
    p += [box(D / 2 - 0.6, s * (W / 2 + 0.9), 0.0, 1.2, 1.2, 4.2, BLACK) for s in (-1, 1)]
    cols = (VIOLET, _c("events", "screen_blue"), BULB, _c("events", "screen_pink"))
    p += [box(D / 2 + 0.15, y, 8.85, 0.36, 0.36, 0.36, cols[i % 4], part=GLOW) for i, y in enumerate(np.arange(-W / 2 + 0.8, W / 2, 1.2))]
    return p


def pumpkin():
    """A big pumpkin of the Halloween weekend, its face lit from inside."""
    p = frustum(0, 0, 0.0, 0.45, 0.5, 0.75, ORANGE, n=8)
    p += frustum(0, 0, 0.45, 0.95, 0.75, 0.45, ORANGE, n=8)
    p.append(box(0, 0, 0.95, 0.14, 0.14, 0.25, FIR))
    p += [box(0.72, s * 0.22, 0.55, 0.06, 0.18, 0.16, BULB, part=GLOW) for s in (-1, 1)]
    p.append(box(0.74, 0, 0.3, 0.06, 0.46, 0.1, BULB, part=GLOW))
    return p


STALL_COLOURS = [list(_c("events", "stall_" + n)) for n in ("yellow", "red", "blue", "green", "orange")]


# ---- Winterkids (the Knuedler in the Christmas season) and the other squares' big things ---------------------------
# The owner, 1 Dec 2026, of the chalets and the fir first drawn there: "this is not like the actuall christmas
# market in this place". The city's page for the season (vdl.lu, "Winterkids", 20 Nov 2026 to 3 Jan 2027) names
# what stands on Place Guillaume II: a ride of flying reindeer, a giant slide ridden on a tube, trampolines, and a
# chalet whose front is an advent calendar. How they are arranged it does not say.



def wedge(x0, x1, y0, y1, z0, za, zb, colour, part=None):
    """A box whose top slopes from height za at x0 to zb at x1."""
    b = [(x0, y0, z0), (x1, y0, z0), (x1, y1, z0), (x0, y1, z0)]
    t = [(x0, y0, za), (x1, y0, zb), (x1, y1, zb), (x0, y1, za)]
    return np.array(b + t, float), colour, part


def slide():
    """The giant slide: a wooden tower with stairs at one end, a white run of three lanes down from it between blue
    rails, lamps along the rails. It is ridden towards +x."""
    p = [box(-11.0, 0, 0.0, 3.0, 5.4, 8.2, WOOD),
         hexa(-12.8, -9.2, -3.0, 3.0, 8.2, 9.6, WOOD_DARK, front=1.8, back=1.8),
         wedge(-9.5, 10.0, -2.6, 2.6, 0.0, 7.6, 0.7, RIDE_WHITE),
         box(12.0, 0, 0.0, 4.0, 5.2, 0.7, RIDE_WHITE)]
    for y in (-2.7, 2.7):
        p.append(wedge(-9.5, 10.0, y - 0.12, y + 0.12, 0.0, 8.3, 1.4, RIDE_BLUE))
    for y in (-0.87, 0.87):
        p.append(wedge(-9.5, 10.0, y - 0.05, y + 0.05, 0.0, 7.72, 0.82, RIDE_BLUE))
    p += bulbs([(x, s * 2.7, 8.45 - (x + 9.5) * (6.9 / 19.5)) for x in np.arange(-9.0, 10.0, 1.6) for s in (-1, 1)])
    return p


def reindeer_ride():
    """The ride of flying reindeer: a round floor and a mast; and turning on the mast a striped canopy and six
    sleighs each behind its reindeer, some up and some down."""
    p = frustum(0, 0, 0.0, 0.35, 5.0, 5.0, ADVENT_RED, n=12)
    p += frustum(0, 0, 0.35, 6.2, 0.5, 0.4, CREAM, n=8)
    t = frustum(0, 0, 5.6, 7.2, 5.2, 0.3, None, n=12, stripes=(ADVENT_RED, CREAM))
    t.append(box(0, 0, 7.2, 0.4, 0.4, 0.6, GOLD, part=GLOW))
    for i in range(6):
        a, up = i * np.pi / 3, 1.0 + (1.6 if i % 2 else 0.5)
        c, s = np.cos(a), np.sin(a)
        t.append(box(3.6 * c, 3.6 * s, up, 1.3, 1.3, 0.7, (ADVENT_RED, ADVENT_GREEN, GOLD)[i % 3]))                     # the sleigh
        t.append(box(3.6 * c - 1.3 * s, 3.6 * s + 1.3 * c, up + 0.15, 0.7, 0.7, 0.85, WOOD))   # its reindeer, ahead of it
        t.append(box(3.6 * c - 1.8 * s, 3.6 * s + 1.8 * c, up + 0.9, 0.35, 0.35, 0.4, WOOD_DARK))
        t.append(box(3.6 * c - 1.95 * s, 3.6 * s + 1.95 * c, up + 1.0, 0.14, 0.14, 0.14, RED, part=GLOW))           # a red nose
        t.append(box(3.6 * c, 3.6 * s, up + 0.7, 0.07, 0.07, 5.6 - up - 0.7, GOLD))        # the arm it hangs from
    t += bulbs([(5.3 * np.cos(a), 5.3 * np.sin(a), 5.65) for a in np.arange(0, 2 * np.pi, np.pi / 12)], colour=FAIRY)
    return p + turning(t, 1)


def trampolines():
    """Four trampolines side by side, each between two masts with a beam over it (the ropes hang from it)."""
    p = []
    for i in range(4):
        y = (i - 1.5) * 3.4
        p += [box(0, y, 0.45, 2.8, 2.8, 0.12, NET), box(0, y, 0.0, 3.0, 3.0, 0.45, RIDE_BLUE),
              box(-1.6, y, 0.0, 0.12, 0.12, 6.0, RIDE_WHITE), box(1.6, y, 0.0, 0.12, 0.12, 6.0, RIDE_WHITE),
              box(0, y, 5.9, 3.3, 0.12, 0.12, RIDE_WHITE)]
    return p


def advent_house():
    """The advent-calendar house (the owner, 3 Dec 2026: "it's bigger"; the city: 12 m high): a house of three
    storeys in honey boards with dark timbers, its front 24 lit windows in four rows, red, green and gold, a counter
    at its foot, a chalet's wide roof over the front's gable with white boards and warm lights up its edges and
    along its eaves, a lit star. Its front is +x."""
    D, W, Hw, Ht = 8.0, 12.0, 8.4, 12.0
    p = [box(0, 0, 0.0, D + 0.2, W + 0.2, 0.4, WOOD_DARK), box(0, 0, 0.4, D, W, Hw - 0.4, WOOD_PALE)]
    p += [box(sx * (D / 2 - 0.02), sy * (W / 2 - 0.02), 0.4, 0.3, 0.3, Hw - 0.4, WOOD_DARK) for sx in (-1, 1) for sy in (-1, 1)]
    p += [box(D / 2 + 0.02, 0, z, 0.06, W, 0.22, WOOD_DARK) for z in (2.5, 4.45, 6.4, Hw - 0.25)]          # the timbers across the front
    p += [box(D / 2 + 0.01, 0, 0.9, 0.04, W - 3.0, 1.3, _c("events", "counter_chalet"), part=903),
          box(D / 2 + 0.3, 0, 0.82, 0.6, W - 2.4, 0.1, WOOD)]
    cols = (ADVENT_RED, ADVENT_GREEN, GOLD)
    for r in range(4):
        for c in range(6):
            p.append(box(D / 2 + 0.05, (c - 2.5) * 1.8, 2.85 + r * 1.42 - (0.2 if r == 0 else 0), 0.08, 1.25, 1.05, cols[(r * 6 + c * 5 + r) % 3], part=GLOW))
    # the roof: a chalet's, its ridge from front to back, wide over the walls; the calendar is under its front gable
    # (photographs of the house on the Knuedler, looked at on 3 Dec 2026), warm lights up the gable's edges
    E, X, ze, th = W / 2 + 0.8, D / 2 + 1.0, Hw - 0.2, 0.3
    for s in (-1, 1):
        p.append(faces([[(-X, s * E, ze), (X, s * E, ze), (X, 0, Ht), (-X, 0, Ht)], [(-X, s * E, ze - th), (X, s * E, ze - th), (X, 0, Ht - th), (-X, 0, Ht - th)],
                        [(X, s * E, ze - th), (X, s * E, ze), (X, 0, Ht), (X, 0, Ht - th)], [(-X, s * E, ze - th), (-X, s * E, ze), (-X, 0, Ht), (-X, 0, Ht - th)],
                        [(-X, s * E, ze - th), (X, s * E, ze - th), (X, s * E, ze), (-X, s * E, ze)]], ADVENT_RED))
        p += [limb((x, s * E, ze - 0.12), (x, 0, Ht - 0.12), 0.13, 0.13, CREAM, 4) for x in (X + 0.04, -X - 0.04)]
    gz = Ht - th - 0.05
    p += [faces([[(D / 2, -W / 2, Hw - 0.05), (D / 2, W / 2, Hw - 0.05), (D / 2, 0, gz), (D / 2, 0, gz)]], WOOD_PALE),
          faces([[(-D / 2, W / 2, Hw - 0.05), (-D / 2, -W / 2, Hw - 0.05), (-D / 2, 0, gz), (-D / 2, 0, gz)]], WOOD_PALE)]
    p += bulbs([(X + 0.16, y, ze - 0.3 + (1 - abs(y) / E) * (Ht - ze)) for y in np.arange(-E + 0.2, E - 0.19, 0.5)], size=0.26, colour=BULB)
    p += bulbs([(x, s * (E + 0.06), ze - 0.25) for x in np.arange(-4.5, 4.51, 0.75) for s in (-1, 1)], size=0.26, colour=BULB)
    p += bulbs([(D / 2 + 0.1, s * (W / 2 - 0.1), z) for z in np.arange(0.8, Hw - 0.3, 0.6) for s in (-1, 1)], size=0.22, colour=FAIRY)
    p += [box(0, 0, Ht + 0.1, 0.1, 0.1, 0.7, WOOD_DARK), box(0, 0, Ht + 0.8, 0.9, 0.16, 0.9, GOLD, part=GLOW)]
    return p


def beam_y(a, b, width, thick, colour, x=0.0, part=None):
    """As beam(), in the plane across the model's front: from a to b, each (y, z), `width` along x about `x`."""
    v, col, _ = beam(a, b, width, thick, colour, y=x)
    return v[..., [1, 0, 2]], col, part


WHEEL = {"R": 15.0, "cz": 17.6, "cabins": 12, "rad_s": 0.1}


def big_wheel():
    """A big wheel of 32 m (Place de la Constitution's): an A-frame before and behind it, an axle; and turning on
    the axle two rims, twelve spokes and the lamps round the rim, with twelve cabins hanging level from it. It turns
    in the plane across its front (x is its front)."""
    R, cz, nc = WHEEL["R"], WHEEL["cz"], WHEEL["cabins"]
    p = [box(0, 0, 0.0, 6.0, 15.0, 0.6, RIDE_WHITE), box(0, 0, cz - 0.5, 3.4, 1.0, 1.0, STEEL)]
    for sx in (-1.5, 1.5):
        p += [beam_y((s * 7.0, 0.6), (0.0, cz), 0.5, 0.6, RIDE_WHITE, x=sx) for s in (-1, 1)]
    rim = lambda a: (R * np.cos(a), cz + R * np.sin(a))                                   # noqa: E731
    t = [box(0, 0, cz - 0.8, 1.9, 1.6, 1.6, ADVENT_RED)]
    for i in range(24):
        a0, a1 = i * np.pi / 12, (i + 1) * np.pi / 12
        t += [beam_y(rim(a0), rim(a1), 0.22, 0.5, RIDE_WHITE, x=sx) for sx in (-0.75, 0.75)]
        if i % 2 == 0:
            t.append(beam_y((0.0, cz), rim(a0), 0.14, 0.22, RIDE_WHITE))
    t += bulbs([(sx, *rim(a)) for a in np.arange(0, 2 * np.pi, np.pi / 24) for sx in (0.9,)], size=0.42, colour=FAIRY)
    t += bulbs([(0.9, 0.5 * R * np.cos(a), cz + 0.5 * R * np.sin(a)) for a in np.arange(0, 2 * np.pi, np.pi / 6)], size=0.4, colour=GOLD)
    turns = [turn_about((0, 0, cz), (1, 0, 0), WHEEL["rad_s"])]
    out = p + turning(t, 1)
    cols = (ADVENT_RED, GOLD, RIDE_BLUE, ADVENT_GREEN)
    for j in range(nc):
        y, z = rim(j * 2 * np.pi / nc)
        cab = [box(0, y, z - 2.2, 1.5, 1.5, 1.6, cols[j % 4]), box(0, y, z - 0.6, 1.7, 1.7, 0.18, CREAM),
               box(0.76, y, z - 1.7, 0.04, 1.1, 0.7, GLASS_LIT, part=903), box(0, y, z - 0.42, 0.08, 0.08, 0.42, STEEL)]
        out += turning(cab, 2 + j)
        turns.append(turn_about((0, 0, cz), (1, 0, 0), WHEEL["rad_s"], anchor=(0, y, z)))
    return out, turns


def pyramid():
    """A Christmas pyramid: three round storeys of wood, each smaller than the one under it, lamps at their rims;
    in each storey a ring of figures that goes round, the middle one the other way; and its sails turning on top."""
    p, fig = [], {1: [], 2: []}
    for n, (z0, z1, r) in enumerate(((0.0, 3.2, 4.2), (3.2, 6.2, 3.2), (6.2, 8.8, 2.2))):
        p += frustum(0, 0, z0, z0 + 0.3, r + 0.4, r + 0.4, WOOD_DARK, n=8)
        p += frustum(0, 0, z0 + 0.3, z1, r * 0.3, r * 0.3, WOOD, n=8)
        p += [box((r + 0.1) * np.cos(a), (r + 0.1) * np.sin(a), z0 + 0.3, 0.2, 0.2, z1 - z0 - 0.3, WOOD_PALE) for a in np.arange(0, 2 * np.pi, np.pi / 4)]
        p += bulbs([((r + 0.3) * np.cos(a), (r + 0.3) * np.sin(a), z0 + 0.4) for a in np.arange(0, 2 * np.pi, np.pi / 8)], colour=FAIRY)
        for i, a in enumerate(np.arange(0.2, 2 * np.pi, np.pi / 3)):                       # the figures, on their plate
            x, y = r * 0.68 * np.cos(a), r * 0.68 * np.sin(a)
            c = (RED, CREAM, GOLD, ADVENT_GREEN)[(i + n) % 4]
            fig[1 + n % 2] += [box(x, y, z0 + 0.36, 0.5, 0.5, 1.0, c), box(x, y, z0 + 1.36, 0.34, 0.34, 0.34, CREAM)]
        fig[1 + n % 2] += frustum(0, 0, z0 + 0.3, z0 + 0.36, r * 0.85, r * 0.85, WOOD_PALE, n=12)
    sails = [box(0, 0, 8.8, 0.3, 0.3, 1.6, WOOD_DARK), box(0, 0, 10.3, 9.0, 0.9, 0.1, WOOD_PALE), box(0, 0, 10.32, 0.9, 9.0, 0.1, WOOD_PALE),
             box(0, 0, 10.4, 0.4, 0.4, 0.4, GOLD, part=GLOW)]
    return (p + turning(fig[1], 1) + turning(fig[2], 2) + turning(sails, 3),
            [turn_about((0, 0, 0), (0, 0, 1), 0.3), turn_about((0, 0, 0), (0, 0, 1), -0.3), turn_about((0, 0, 0), (0, 0, 1), 1.1)])


def objects():
    """kind -> (parts, the colours an instance may have)."""
    round_ = [turn_about((0, 0, 0), (0, 0, 1), 0.5)]
    wheel, wheel_turns = big_wheel()
    pyr, pyr_turns = pyramid()
    return {"chalet": (chalet(), CHALET_COLOURS), "market_tent": (market_tent(), []), "fair_stall": (fair_stall(), STALL_COLOURS),
            "marquee": (marquee(), []), "fir": (fir(), []), "roundabout": (roundabout(), [], round_), "arch": (arch(), []),
            "stage": (stage(), []), "pumpkin": (pumpkin(), []),
            "slide": (slide(), []), "reindeer_ride": (reindeer_ride(), [], [turn_about((0, 0, 0), (0, 0, 1), 0.42)]),
            "trampolines": (trampolines(), []),
            "advent_house": (advent_house(), []), "big_wheel": (wheel, [], wheel_turns), "pyramid": (pyr, [], pyr_turns),
            "light_string": (light_string(), [])}


# ---- construction sites (layer 13; v2/layers/works.py) ------------------------------------------------------------
# What stands on a site, as on the city's own: a fence of panels on concrete feet, a cabin, an excavator at rest,
# a heap of earth, pallets, and over a building site a tower crane.

FENCE, FENCE_FOOT = _c("works", "fence"), _c("works", "fence_foot")
CABIN, CABIN_BAND = _c("works", "cabin"), _c("works", "cabin_band")
MACHINE, MACHINE_DARK = _c("works", "machine_yellow"), _c("works", "machine_dark")
EARTH, PALLET = _c("works", "earth"), _c("works", "pallet")
BAR_RED, BAR_WHITE = _c("works", "barrier_red"), _c("works", "barrier_white")


def beam(a, b, width, thick, colour, y=0.0):
    """A straight beam from a to b, each (x, z), `width` across (along y, about `y`) and `thick` deep."""
    (xa, za), (xb, zb) = a, b
    L = math.hypot(xb - xa, zb - za) or 1.0
    nx, nz = -(zb - za) / L * thick / 2, (xb - xa) / L * thick / 2
    c = [(xa + nx, za + nz), (xb + nx, zb + nz), (xb - nx, zb - nz), (xa - nx, za - nz)]
    lo = [(x, y - width / 2, z) for x, z in c]
    hi = [(x, y + width / 2, z) for x, z in c]
    return faces([lo, hi] + [[lo[i], lo[(i + 1) % 4], hi[(i + 1) % 4], hi[i]] for i in range(4)], colour)


def site_fence():
    """One panel of site fence, 2.5 m along y: mesh in a steel frame on two concrete feet, a red and white board."""
    W, H = 2.5, 2.0
    p = [box(0, s * (W / 2 - 0.2), 0.0, 0.6, 0.24, 0.14, FENCE_FOOT) for s in (-1, 1)]
    p.append(box(0, 0, 0.14, 0.05, W, H - 0.14, FENCE))
    p += [box(0, -W / 2 + 0.25 + i * 0.5, 0.95, 0.08, 0.5, 0.26, BAR_RED if i % 2 == 0 else BAR_WHITE) for i in range(5)]
    return p


def site_cabin():
    """A site cabin: a container 6 m long (along y) on blocks, a blue band under its roof, a door and a window in
    its front (+x)."""
    D, W, H = 2.4, 6.0, 2.6
    return [box(0, 0, 0.0, D - 0.4, W - 0.4, 0.18, MACHINE_DARK),
            box(0, 0, 0.18, D, W, H, CABIN),
            box(0, 0, 0.18 + H - 0.34, D + 0.04, W + 0.04, 0.32, CABIN_BAND),          # ends 2 cm under the roof
            box(D / 2 + 0.02, -1.7, 0.18, 0.04, 0.9, 2.0, MACHINE_DARK),
            box(D / 2 + 0.02, 0.9, 1.15, 0.04, 1.7, 0.85, GLASS, part=913)]


def excavator():
    """A tracked excavator at rest: two tracks, the yellow house with its cab, the boom up and the stick down to
    the bucket on the ground. Its front is +x."""
    p = [box(0, s * 0.95, 0.0, 3.6, 0.5, 0.72, MACHINE_DARK) for s in (-1, 1)]
    p += [box(-0.2, 0, 0.72, 3.1, 2.3, 1.0, MACHINE),
          box(-1.35, 0, 1.72, 0.8, 2.1, 0.5, MACHINE_DARK),                # the engine's cover
          hexa(0.0, 1.35, -1.1, -0.1, 1.72, 2.9, MACHINE, front=0.25),      # the cab
          box(1.14, -0.6, 1.95, 0.04, 0.8, 0.7, GLASS, part=913),
          beam((0.9, 1.7), (3.5, 3.9), 0.34, 0.42, MACHINE, y=0.45),         # boom
          beam((3.5, 3.9), (4.5, 1.2), 0.3, 0.34, MACHINE, y=0.45),          # stick
          hexa(4.1, 4.95, -0.1, 1.0, 0.0, 1.2, MACHINE_DARK, back=0.35)]     # bucket
    return p


def earth_heap():
    """A heap of dug earth."""
    return frustum(0, 0, 0.0, 1.7, 2.9, 0.5, EARTH, n=7, turn=0.3) + frustum(1.6, 1.2, 0.0, 0.9, 1.6, 0.3, EARTH, n=6)


def pallets():
    """Two stacks of pallets with what came on them."""
    return [box(0, -0.75, 0.0, 1.2, 1.0, 0.15, PALLET), box(0, -0.75, 0.15, 1.1, 0.9, 0.8, CABIN),
            box(0, 0.75, 0.0, 1.2, 1.0, 0.15, PALLET), box(0, 0.75, 0.15, 1.1, 0.9, 0.5, FENCE_FOOT),
            box(0, 0.75, 0.65, 1.2, 1.0, 0.15, PALLET), box(0, 0.75, 0.8, 1.1, 0.9, 0.45, BAR_RED)]


def barrier(cx=0.0, cy=0.0, length=2.0, along="y"):
    """A road barrier: a red and white plank on two posts, each on a foot. `along`: the axis it runs along."""
    n = max(int(round(length / 0.4)), 2)
    seg = length / n

    def b(u, v, z0, lu, lv, lz, col):            # u along the barrier, v across it
        return box(cx + v, cy + u, z0, lv, lu, lz, col) if along == "y" else box(cx + u, cy + v, z0, lu, lv, lz, col)
    p = [b(s * (length / 2 - 0.15), 0, 0.0, 0.16, 0.5, 0.1, FENCE_FOOT) for s in (-1, 1)]
    p += [b(s * (length / 2 - 0.15), 0, 0.1, 0.07, 0.07, 0.9, FENCE) for s in (-1, 1)]
    p += [b(-length / 2 + seg * (i + 0.5), 0, 0.72, seg, 0.06, 0.24, BAR_RED if i % 2 == 0 else BAR_WHITE) for i in range(n)]
    return p


def road_barrier():
    """One road barrier, 2 m along y: what stands across a street closed for works."""
    return barrier()


def dig_pen():
    """A dig in a pavement: a pen of barriers 3 m (along y) by 2 m, the hole in it and the earth beside the hole."""
    W, D = 3.0, 2.0
    p = [box(0, 0.45, 0.0, D - 0.7, W - 1.6, 0.05, MACHINE_DARK)]
    p += frustum(0, -0.85, 0.0, 0.65, 0.6, 0.12, EARTH, n=6, turn=0.3)
    for s in (-1, 1):
        p += barrier(s * D / 2, 0.0, W, "y") + barrier(0.0, s * W / 2, D, "x")
    return p


def tower_crane():
    """A tower crane: a foot of ballast, a lattice mast of 30 m drawn as a slender tower, the cab, a jib of 28 m
    forward (+x) and a counter-jib of 9 m with its ballast, the tie's two rods over the tower's top."""
    H = 30.0
    p = [box(0, 0, 0.0, 4.0, 4.0, 0.8, FENCE_FOOT), box(0, 0, 0.8, 1.5, 1.5, H - 0.8, MACHINE)]
    p += [box(0, 0, z, 1.56, 1.56, 0.14, MACHINE_DARK) for z in np.arange(3.0, H - 1.0, 3.0)]      # the mast's frames
    p += [box(0.3, -1.2, H - 2.4, 1.6, 1.2, 1.9, CABIN), box(1.12, -1.2, H - 1.9, 0.04, 1.0, 1.0, GLASS, part=913),
          box(9.5, 0, H, 28.0, 1.0, 0.9, MACHINE),                                                  # jib (to x = 23.5)
          box(-6.0, 0, H, 9.0, 1.2, 0.5, MACHINE), box(-9.0, 0, H - 1.6, 2.4, 1.6, 1.6, FENCE_FOOT), # counter-jib, ballast
          box(0, 0, H + 0.9, 1.0, 1.0, 5.0, MACHINE),                                                # the tower's top
          beam((0.0, H + 5.9), (16.0, H + 0.9), 0.12, 0.12, MACHINE_DARK), beam((0.0, H + 5.9), (-9.5, H + 0.5), 0.12, 0.12, MACHINE_DARK),
          box(16.0, 0, H - 8.0, 0.08, 0.08, 8.0, MACHINE_DARK), box(16.0, 0, H - 8.5, 0.5, 0.5, 0.5, MACHINE_DARK)]   # the rope and its hook
    return p


def site_objects():
    """kind -> (parts, colours): what stands on a construction site."""
    return {"site_fence": (site_fence(), []), "site_cabin": (site_cabin(), []), "excavator": (excavator(), []),
            "earth_heap": (earth_heap(), []), "pallets": (pallets(), []), "tower_crane": (tower_crane(), []),
            "road_barrier": (road_barrier(), []), "dig_pen": (dig_pen(), [])}


# ---- monuments (layer 13: what stands in a square the year round; v2/layers/monuments.py) ---------------------------
# The owner, 3 Dec 2026: "the golden lady is missing", "the statues in luxembourg city are missing"; then, of the
# first ones, a plinth and three blocks for a figure: "make the statues more real to reality". Each named monument is
# drawn from photographs of it (looked at on 3 Dec 2026): what it is made of, how it stands, what it holds. A body
# is round limbs between points (limb(), ball()), not blocks. The others are drawn by their kind.

_m = lambda name: _c("monuments", name)      # noqa: E731
VERDIGRIS, VERDIGRIS_DARK, BRONZE = _m("verdigris"), _m("verdigris_dark"), _m("bronze")
GRANITE, GRANITE_DARK, LIMESTONE = _m("granite"), _m("granite_dark"), _m("limestone")
GILT = _m("gilt")
STONE, STONE_PALE = GRANITE, LIMESTONE


def limb(p0, p1, r0, r1, colour, n=6, part=None):
    """A round limb from p0 to p1 (points x, y, z), r0 thick at p0 and r1 at p1, with n flat sides and both ends."""
    p0, p1 = np.array(p0, float), np.array(p1, float)
    a = p1 - p0
    L = np.linalg.norm(a)
    a = a / L if L > 1e-9 else np.array([0.0, 0.0, 1.0])
    u = np.cross(a, [0.0, 0.0, 1.0])
    u = u / np.linalg.norm(u) if np.linalg.norm(u) > 1e-6 else np.array([1.0, 0.0, 0.0])
    v = np.cross(a, u)
    ang = np.arange(n + 1) * 2 * np.pi / n
    lo = [p0 + (u * np.cos(t) + v * np.sin(t)) * r0 for t in ang]
    hi = [p1 + (u * np.cos(t) + v * np.sin(t)) * r1 for t in ang]
    q = [[lo[k], lo[k + 1], hi[k + 1], hi[k]] for k in range(n)]
    q += [[lo[k + 1], lo[k], p0, p0] for k in range(n)] + [[hi[k], hi[k + 1], p1, p1] for k in range(n)]
    return faces(q, colour, part)


def ball(c, r, colour, n=6, part=None, tall=1.0):
    """A round head or body about c: three bands of n sides (tall: its height over its width)."""
    c = np.array(c, float)
    z = np.array([0.0, 0.0, r * tall])
    return [limb(c - z, c - z * 0.45, r * 0.5, r * 0.95, colour, n, part), limb(c - z * 0.45, c + z * 0.45, r * 0.95, r * 0.95, colour, n, part),
            limb(c + z * 0.45, c + z, r * 0.95, r * 0.5, colour, n, part)]


def round_step(z0, h, r, colour, n=12):
    return frustum(0, 0, z0, z0 + h, r, r, colour, n=n)


def standing(x, y, z0, h, colour, part=None, skirt=False, arm_out=None, arms_up=False):
    """A standing figure of height h on z0, its front to +x: legs or a long skirt, a body, shoulders, a head, arms
    (down; one held out forward: arm_out = -1 the right, 1 the left; or both raised over the head)."""
    k = h / 1.8
    P = lambda a, b, c: (x + a * k, y + b * k, z0 + c * k)      # noqa: E731
    p = []
    if skirt:
        p.append(limb(P(0, 0, 0), P(0, 0, 1.0), 0.34 * k, 0.17 * k, colour, 8, part))
    else:
        p += [limb(P(0, s * 0.1, 0), P(0, s * 0.09, 0.95), 0.085 * k, 0.1 * k, colour, 6, part) for s in (-1, 1)]
    p.append(limb(P(0, 0, 0.92), P(0, 0, 1.45), 0.16 * k, 0.19 * k, colour, 8, part))
    p += ball(P(0, 0, 1.66), 0.12 * k, colour, 6, part, tall=1.15)
    for s in (-1, 1):
        sh = P(0, s * 0.2, 1.42)
        if arms_up:
            p += [limb(sh, P(0.1, s * 0.2, 1.75), 0.055 * k, 0.05 * k, colour, 5, part), limb(P(0.1, s * 0.2, 1.75), P(0.16, s * 0.13, 2.05), 0.05 * k, 0.04 * k, colour, 5, part)]
        elif arm_out == s:
            p += [limb(sh, P(0.28, s * 0.24, 1.25), 0.055 * k, 0.05 * k, colour, 5, part), limb(P(0.28, s * 0.24, 1.25), P(0.6, s * 0.26, 1.3), 0.05 * k, 0.04 * k, colour, 5, part)]
        else:
            p.append(limb(sh, P(0.03, s * 0.24, 0.85), 0.055 * k, 0.045 * k, colour, 5, part))
    return p


def beast(x, y, z0, k, colour, mane=False, lifted=True, tail=1.0, neck_up=0.55):
    """A horse or a lion striding to +x, its feet on z0, k times a horse's size (2.4 m long, 1.6 m at the back): a
    body, a neck and a head, four legs (a fore leg lifted), a tail; a lion has its mane and carries its head low."""
    P = lambda a, b, c: (x + a * k, y + b * k, z0 + c * k)      # noqa: E731
    p = [limb(P(-0.95, 0, 1.3), P(0.15, 0, 1.28), 0.36 * k, 0.33 * k, colour, 8), limb(P(0.1, 0, 1.28), P(0.85, 0, 1.36), 0.33 * k, 0.37 * k, colour, 8)]
    head = P(1.5, 0, 1.36 + neck_up)
    p.append(limb(P(0.75, 0, 1.5), head, 0.27 * k, 0.17 * k, colour, 6))
    p.append(limb(head, (head[0] + 0.42 * k, head[1], head[2] - 0.24 * k), 0.17 * k, 0.1 * k, colour, 6))
    if mane:
        p += ball(P(0.95, 0, 1.55), 0.46 * k, colour, 8)
    for a, s, up in ((-0.85, -1, 0), (-0.8, 1, 0), (0.75, -1, 0), (0.8, 1, lifted)):
        if up:
            p += [limb(P(a, s * 0.2, 1.1), P(a + 0.4, s * 0.2, 0.72), 0.11 * k, 0.08 * k, colour, 5), limb(P(a + 0.4, s * 0.2, 0.72), P(a + 0.3, s * 0.2, 0.3), 0.08 * k, 0.06 * k, colour, 5)]
        else:
            p += [limb(P(a, s * 0.2, 1.1), P(a + 0.05, s * 0.2, 0.5), 0.12 * k, 0.08 * k, colour, 5), limb(P(a + 0.05, s * 0.2, 0.5), P(a, s * 0.2, 0.0), 0.08 * k, 0.07 * k, colour, 5)]
    p += [limb(P(-0.95, 0, 1.45), P(-1.3, 0, 1.2), 0.08 * k, 0.07 * k, colour, 5), limb(P(-1.3, 0, 1.2), P(-1.4, 0, 1.2 - 0.75 * tail), 0.07 * k, 0.04 * k, colour, 5)]
    return p


def statue():
    """A statue of the common kind: a stepped stone plinth and a bronze figure on it, 3.9 m in all. Its front is +x."""
    return [box(0, 0, 0.0, 1.7, 1.7, 0.25, GRANITE_DARK), box(0, 0, 0.25, 1.2, 1.2, 1.45, LIMESTONE), box(0, 0, 1.7, 1.35, 1.35, 0.12, GRANITE)] + standing(0, 0, 1.82, 2.05, BRONZE)


def sculpture():
    """A work of art of the common kind, on a low base: two forms leaning to each other and a ring through them."""
    return [box(0, 0, 0.0, 1.8, 1.8, 0.2, GRANITE), limb((-0.35, -0.15, 0.2), (-0.05, 0.0, 2.5), 0.3, 0.16, BRONZE, 5),
            limb((0.45, 0.2, 0.2), (0.05, 0.05, 1.9), 0.26, 0.14, BRONZE, 5), limb((-0.3, -0.45, 1.5), (0.35, 0.45, 1.75), 0.12, 0.12, VERDIGRIS, 5)]


def stele():
    """A memorial of the common kind: a slab of pale stone on a base, a bronze plate on its front (+x)."""
    return [box(0, 0, 0.0, 1.2, 2.0, 0.25, GRANITE), box(0, 0, 0.25, 0.45, 1.5, 1.9, LIMESTONE), box(0.24, 0, 0.9, 0.04, 0.9, 0.7, BRONZE)]


def obelisk(height=8.0):
    """An obelisk on two steps, four-sided, tapering to its point."""
    k = height / 8.0
    p = [box(0, 0, 0.0, 2.6 * k, 2.6 * k, 0.3 * k, GRANITE), box(0, 0, 0.3 * k, 1.8 * k, 1.8 * k, 0.9 * k, LIMESTONE)]
    p += frustum(0, 0, 1.2 * k, 7.3 * k, 0.78 * k, 0.42 * k, LIMESTONE, n=4, turn=np.pi / 4)
    p += frustum(0, 0, 7.3 * k, 8.0 * k, 0.42 * k, 0.0, GRANITE, n=4, turn=np.pi / 4)
    return p


FLAG_RED, FLAG_WHITE, FLAG_BLUE, FLAG_POLE = (_c("events", n) for n in ("flag_red", "flag_white", "flag_blue", "flag_pole"))


def big_flag(pole=30.0, length=7.5, height=4.5, strips=12):
    """The big flag of Luxembourg on the Place de la Constitution (the owner, 4 Dec 2026: "there is a big luxembourg
    flag somewhere, add it"; OSM's flagpole there, its shadow in the 2023 aerial photograph some 30 m long): a light
    grey pole on a stone foot, a gilded ball on top, and the flag, red, white and light blue, out along +x from near
    its top. The flag is strips that wave (turn 1, wave_along): a wave runs out along it in the wind."""
    p = [box(0, 0, 0.0, 1.4, 1.4, 0.5, GRANITE)]
    p += frustum(0, 0, 0.5, pole, 0.22, 0.12, FLAG_POLE, n=8)
    p += [box(0, 0, pole, 0.34, 0.34, 0.34, GOLD)]
    w = length / strips
    z1 = pole - 0.3
    for i in range(strips):
        x = 0.12 + i * w + w / 2
        for j, c in enumerate((FLAG_RED, FLAG_WHITE, FLAG_BLUE)):
            p += turning([box(x, 0, z1 - (j + 1) * height / 3, w, 0.06, height / 3, c)], 1)
    return p, [wave_along((0.0, 0.0, z1), (0.0, 1.0, 0.0), 3.2, length, 0.7, 2 * np.pi / 5.0)]


def gelle_fra():
    """The Monument du Souvenir, the Gëlle Fra: three granite steps and a block, an obelisk of 21 m, and on its top
    the gilded lady in her long dress, both arms raised, holding a laurel wreath over the city; at the obelisk's foot
    two bronze soldiers, one fallen and one sitting by him. Its front is +x. She is lit by night."""
    p = [box(0, 0, 0.0, 9.0, 9.0, 0.35, GRANITE_DARK), box(0, 0, 0.35, 7.4, 7.4, 0.35, GRANITE), box(0, 0, 0.7, 5.8, 5.8, 0.35, GRANITE),
         box(0, 0, 1.05, 3.6, 3.6, 2.5, LIMESTONE), box(0, 0, 3.55, 3.9, 3.9, 0.25, GRANITE)]
    p += frustum(0, 0, 3.8, 24.3, 1.25, 0.74, LIMESTONE, n=4, turn=np.pi / 4)
    p += [box(0, 0, 24.3, 1.35, 1.35, 0.25, GRANITE)]
    lady = standing(0, 0, 24.55, 2.9, GILT, skirt=True, arms_up=True)
    # the wreath she holds up over her head and a little before her: a ring, tilted to the city
    c, R = np.array([0.3, 0.0, 24.55 + 3.42]), 0.42
    ring = [c + R * np.array([np.cos(t) * 0.94, np.sin(t), -np.cos(t) * 0.34]) for t in np.arange(9) * np.pi / 4]
    lady += [limb(ring[k], ring[k + 1], 0.075, 0.075, GILT, 5) for k in range(8)]
    p += [(v, c, GLOW) for v, c, _ in lady]
    # the two at the foot, on the block's ledge before the obelisk: one lies, one sits at his head
    p += [box(2.6, 0, 1.05, 1.5, 3.4, 0.5, GRANITE)]
    p += [limb((2.6, -1.3, 1.78), (2.6, 0.5, 1.75), 0.22, 0.2, BRONZE, 6), limb((2.6, 0.5, 1.75), (2.6, 1.35, 1.72), 0.14, 0.1, BRONZE, 5)]
    p += ball((2.6, -1.55, 1.8), 0.17, BRONZE)
    p += [limb((2.45, -1.0, 1.55), (2.45, -1.0, 2.35), 0.24, 0.2, BRONZE, 6), limb((2.45, -1.0, 1.7), (3.1, -0.9, 1.6), 0.11, 0.09, BRONZE, 5)]
    p += ball((2.5, -1.0, 2.55), 0.16, BRONZE)
    return p


def horseman():
    """William II on his horse (Place Guillaume II), green with age: a tall plinth of grey granite on two steps
    with a bronze coat of arms on each long side; the horse striding, a fore leg lifted; the king upright in the
    saddle, his hat held out in his right hand. Its front is +x. 8.3 m in all."""
    p = [box(0, 0, 0.0, 5.6, 3.4, 0.3, GRANITE_DARK), box(0, 0, 0.3, 4.8, 2.7, 0.3, GRANITE), box(0, 0, 0.6, 3.8, 1.9, 3.3, GRANITE),
         box(0, 0, 3.9, 4.2, 2.3, 0.3, GRANITE_DARK)]
    p += [box(0, s * 0.97, 1.4, 1.5, 0.06, 1.7, VERDIGRIS_DARK) for s in (-1, 1)] + [box(1.92, 0, 1.6, 0.06, 1.0, 1.3, VERDIGRIS_DARK)]
    z = 4.2
    p += beast(-0.15, 0, z, 1.0, VERDIGRIS)
    P = lambda a, b, c: (a, b, z + c)      # noqa: E731
    p += [limb(P(-0.1, 0, 1.6), P(-0.05, 0, 2.45), 0.24, 0.21, VERDIGRIS, 8)] + ball(P(-0.03, 0, 2.72), 0.15, VERDIGRIS, tall=1.15)
    p += [limb(P(-0.1, s * 0.3, 1.65), P(0.25, s * 0.42, 1.0), 0.12, 0.09, VERDIGRIS, 5) for s in (-1, 1)]
    p += [limb(P(-0.05, -0.24, 2.4), P(0.35, -0.5, 2.55), 0.075, 0.065, VERDIGRIS, 5), limb(P(0.35, -0.5, 2.55), P(0.75, -0.62, 2.85), 0.065, 0.055, VERDIGRIS, 5)]
    p += frustum(0.82, -0.64, z + 2.85, z + 2.95, 0.2, 0.2, VERDIGRIS_DARK, n=6) + frustum(0.82, -0.64, z + 2.95, z + 3.08, 0.11, 0.09, VERDIGRIS_DARK, n=6)   # his hat
    p += [limb(P(-0.05, 0.24, 2.4), P(0.45, 0.2, 1.95), 0.075, 0.06, VERDIGRIS, 5)]
    return p


def charlotte():
    """Grand Duchess Charlotte (Place de Clairefontaine): on two wide round steps of pale granite, a slender figure
    in dark bronze, 2.75 m, in a long dress and a cape, her right hand held out. Its front is +x."""
    p = round_step(0.0, 0.2, 2.5, GRANITE) + round_step(0.2, 0.2, 1.7, GRANITE) + round_step(0.4, 0.12, 0.8, GRANITE_DARK)
    p += standing(0, 0, 0.52, 2.75, BRONZE, skirt=True, arm_out=-1)
    p.append(limb((-0.12, 0, 0.7), (-0.1, 0, 2.6), 0.42, 0.24, BRONZE, 8))                    # the cape down her back
    return p


def dicks_lentz():
    """The monument to Dicks and Lentz (Place d'Armes): a round basin, an eight-sided pedestal with figures of pale
    stone about it, a tall slim column, and on it a dark lion sitting with a shield before him. 10.6 m."""
    p = round_step(0.0, 0.55, 3.3, LIMESTONE) + round_step(0.5, 0.06, 2.9, _m("basin_water")) + frustum(0, 0, 0.0, 2.7, 1.5, 1.2, LIMESTONE, n=8)
    for a in (0.6, 2.2, 3.8, 5.3):
        p += standing(1.45 * np.cos(a), 1.45 * np.sin(a), 0.6, 1.9, LIMESTONE)
    p += frustum(0, 0, 2.7, 3.0, 1.3, 0.75, GRANITE, n=8) + [limb((0, 0, 3.0), (0, 0, 8.7), 0.46, 0.38, LIMESTONE, 8)]
    p += frustum(0, 0, 8.7, 9.0, 0.7, 0.7, GRANITE, n=8)
    p += [limb((-0.25, 0, 9.0), (0.1, 0, 9.85), 0.34, 0.24, BRONZE, 6), limb((0.25, -0.14, 9.0), (0.2, -0.14, 9.7), 0.09, 0.08, BRONZE, 5),
          limb((0.25, 0.14, 9.0), (0.2, 0.14, 9.7), 0.09, 0.08, BRONZE, 5), box(0.45, 0, 9.0, 0.08, 0.5, 0.65, VERDIGRIS_DARK)]
    p += ball((0.22, 0, 10.05), 0.32, BRONZE, 8) + ball((0.42, 0, 10.1), 0.19, BRONZE)
    return p


def haemmelsmarsch():
    """The Hämmelsmarsch (Roude Pëtz): a six-sided basin of red stone with its water, and on a block in it, green
    with age, the players of the fair's march, stout in their hats, one with an accordion, one with a horn, one with
    a drum, and the sheep at their feet. 3.4 m."""
    p = frustum(0, 0, 0.0, 0.6, 2.7, 2.7, _m("sandstone_red"), n=6) + frustum(0, 0, 0.55, 0.62, 2.35, 2.35, _m("basin_water"), n=6)
    p += frustum(0, 0, 0.0, 1.2, 1.25, 1.1, GRANITE_DARK, n=6)
    for i, a in enumerate((0.3, 2.4, 4.5)):
        x, y = 0.45 * np.cos(a), 0.45 * np.sin(a)
        p += [limb((x, y, 1.2), (x, y, 2.35), 0.36, 0.3, VERDIGRIS, 7)] + ball((x, y, 2.62), 0.24, VERDIGRIS, 7)
        p += frustum(x, y, 2.78, 2.86, 0.4, 0.4, VERDIGRIS_DARK, n=8) + frustum(x, y, 2.86, 3.15, 0.24, 0.2, VERDIGRIS_DARK, n=8)          # a hat
        fx, fy = x + 0.42 * np.cos(a), y + 0.42 * np.sin(a)
        if i == 0:
            p.append(box(fx, fy, 1.75, 0.34, 0.6, 0.45, VERDIGRIS_DARK))                                                                 # the accordion
        elif i == 1:
            p.append(limb((fx, fy, 2.3), (fx + 0.55 * np.cos(a), fy + 0.55 * np.sin(a), 2.7), 0.06, 0.3, VERDIGRIS_DARK, 6))             # the horn
        else:
            p.append(limb((fx, fy, 1.9), (fx + 0.3 * np.cos(a), fy + 0.3 * np.sin(a), 1.9), 0.34, 0.34, VERDIGRIS_DARK, 8))              # the drum
    for a in (1.3, 3.4, 5.5):
        x, y = 1.2 * np.cos(a), 1.2 * np.sin(a)
        t = a + 1.4
        p += [limb((x - 0.3 * np.cos(t), y - 0.3 * np.sin(t), 0.98), (x + 0.3 * np.cos(t), y + 0.3 * np.sin(t), 1.0), 0.24, 0.24, VERDIGRIS, 6)]
        p += ball((x + 0.42 * np.cos(t), y + 0.42 * np.sin(t), 1.08), 0.14, VERDIGRIS_DARK)
        p += [box(x, y, 0.62, 0.5, 0.5, 0.18, GRANITE_DARK)]
    return p


def renert():
    """The monument to Michel Rodange (Place Guillaume II): a tapering pillar of pale stone on a base, a small basin
    at its foot, the poet's bronze medallion on its front, and on its top Renert the fox, sitting. 4.6 m."""
    p = [box(0, 0, 0.0, 2.8, 2.4, 0.3, LIMESTONE)] + frustum(1.05, 0, 0.3, 0.85, 0.75, 0.75, LIMESTONE, n=8) + frustum(1.05, 0, 0.8, 0.88, 0.6, 0.6, _m("basin_water"), n=8)
    p += frustum(0, 0, 0.3, 1.2, 1.5, 1.3, LIMESTONE, n=4, turn=np.pi / 4) + frustum(0, 0, 1.2, 3.3, 1.2, 0.62, LIMESTONE, n=4, turn=np.pi / 4)
    p += [box(0, 0, 3.3, 1.0, 1.0, 0.18, LIMESTONE), box(0.78, 0, 1.75, 0.06, 0.55, 0.55, BRONZE)]
    p += [limb((-0.12, 0, 3.48), (0.05, 0, 4.1), 0.24, 0.16, LIMESTONE, 6), limb((0.14, -0.08, 3.48), (0.12, -0.08, 4.0), 0.06, 0.05, LIMESTONE, 5),
          limb((0.14, 0.08, 3.48), (0.12, 0.08, 4.0), 0.06, 0.05, LIMESTONE, 5), limb((-0.2, 0, 3.52), (-0.5, 0.15, 3.6), 0.08, 0.05, LIMESTONE, 5)]
    p += ball((0.14, 0, 4.25), 0.15, LIMESTONE) + [limb((0.14, 0, 4.25), (0.38, 0, 4.18), 0.09, 0.04, LIMESTONE, 5)]
    p += [limb((0.1, s * 0.08, 4.36), (0.1, s * 0.1, 4.55), 0.05, 0.01, LIMESTONE, 4) for s in (-1, 1)]
    return p


def melusina():
    """Melusina (on the Alzette, in the Grund): the mermaid in magenta, all flat faces, sitting on a white block, her
    tail down to the ground before her. 2.1 m."""
    M = _m("melusina")
    p = [box(0, 0, 0.0, 0.9, 1.8, 0.75, _m("block_white"))]
    p += [limb((0.0, 0, 0.75), (-0.05, 0, 1.5), 0.2, 0.17, M, 5)] + ball((-0.03, 0, 1.73), 0.15, M, 5, tall=1.1)
    p += [limb((-0.05, 0, 1.75), (-0.2, 0, 1.3), 0.12, 0.08, M, 4)]                                                # her hair down her back
    p += [limb((0.0, 0, 0.85), (0.6, 0, 0.8), 0.2, 0.15, M, 5), limb((0.6, 0, 0.8), (1.0, 0, 0.25), 0.15, 0.08, M, 5), limb((1.0, 0, 0.25), (1.5, 0, 0.06), 0.08, 0.03, M, 4)]
    p += [faces([[(1.45, -0.35, 0.02), (1.85, -0.2, 0.04), (1.5, 0, 0.1), (1.5, 0, 0.1)], [(1.45, 0.35, 0.02), (1.5, 0, 0.1), (1.85, 0.2, 0.04), (1.85, 0.2, 0.04)]], M)]
    p += [limb((-0.05, s * 0.2, 1.42), (0.05, s * 0.32, 0.8), 0.05, 0.04, M, 4) for s in (-1, 1)]
    return p


def lion():
    """One of the two lions before the town hall (Place Guillaume II): a stone plinth, and on it a bronze lion,
    green with age, standing: a deep chest under a great mane, a broad head, short strong legs, its tail with its
    tuft. Its front is +x. 2.8 m."""
    V = VERDIGRIS
    z = 1.3
    p = [box(0, 0, 0.0, 2.9, 1.2, 0.2, GRANITE_DARK), box(0, 0, 0.2, 2.6, 0.95, 1.1, GRANITE)]
    p += [limb((-0.95, 0, z + 0.72), (0.0, 0, z + 0.74), 0.27, 0.3, V, 8), limb((-0.05, 0, z + 0.74), (0.55, 0, z + 0.82), 0.3, 0.36, V, 8)]
    p += ball((0.62, 0, z + 0.95), 0.47, VERDIGRIS_DARK, 8)                                   # the mane
    p += ball((0.98, 0, z + 0.98), 0.26, V, 7) + [limb((1.0, 0, z + 0.9), (1.3, 0, z + 0.8), 0.17, 0.12, V, 6)]      # head and muzzle
    for a, s_ in ((-0.85, -1), (-0.8, 1), (0.45, -1), (0.55, 1)):
        p += [limb((a, s_ * 0.2, z + 0.62), (a + 0.04, s_ * 0.2, z + 0.28), 0.13, 0.1, V, 5), limb((a + 0.04, s_ * 0.2, z + 0.28), (a + 0.08, s_ * 0.2, z + 0.0), 0.1, 0.11, V, 5)]
    p += [limb((-0.95, 0, z + 0.8), (-1.3, 0, z + 0.5), 0.06, 0.05, V, 5), limb((-1.3, 0, z + 0.5), (-1.38, 0, z + 0.15), 0.05, 0.04, V, 5)]
    p += ball((-1.38, 0, z + 0.1), 0.09, VERDIGRIS_DARK, 5)
    return p


def shell(cx, cy, z0, h, R, a0, a1, colour, t=0.45, n=10):
    """A curved wall: the arc of radius R about (cx, cy) from the angle a0 round to a1 (radians), h high and t
    thick, as n flat lengths (each a part of its own: a face's outside is told from its own part's middle)."""
    A = np.linspace(a0, a1, n + 1)
    P = lambda r, a, z: (cx + r * np.cos(a), cy + r * np.sin(a), z)      # noqa: E731
    out = []
    for a, b in zip(A[:-1], A[1:]):
        out.append(faces([[P(R, a, z0), P(R, b, z0), P(R, b, z0 + h), P(R, a, z0 + h)], [P(R - t, b, z0), P(R - t, a, z0), P(R - t, a, z0 + h), P(R - t, b, z0 + h)],
                          [P(R, a, z0 + h), P(R, b, z0 + h), P(R - t, b, z0 + h), P(R - t, a, z0 + h)],
                          [P(R - t, a, z0), P(R, a, z0), P(R, a, z0 + h), P(R - t, a, z0 + h)], [P(R, b, z0), P(R - t, b, z0), P(R - t, b, z0 + h), P(R, b, z0 + h)]], colour))
    return out


def spun(parts, x, y, a):
    """The parts turned by a (radians) about the upright through (x, y)."""
    c, s_ = np.cos(a), np.sin(a)
    out = []
    for q in parts:
        V = np.array(q[0], float).copy()
        dx, dy = V[..., 0] - x, V[..., 1] - y
        V[..., 0], V[..., 1] = x + dx * c - dy * s_, y + dx * s_ + dy * c
        out.append((V,) + tuple(q[1:]))
    return out


def solidarite():
    """The Monument national de la Solidarité luxembourgeoise (Kanounenhiwwel): three curved walls of pale concrete
    on their mound, the tallest 8 m, three masts before them, and down three wide steps the flame that always burns,
    in its dish of bronze gone turquoise. Its middle is the flame (where the map has it); its front is +x. The walls
    stand where the aerial photograph of 2023 has them, 10 to 17 m behind the flame."""
    r = np.radians
    p = [box(-3.0 - 1.1 * i, 0.6, 0.18 * i, 1.1, 8.0, 0.18, GRANITE) for i in range(3)]
    p += frustum(0, 0, 0.0, 0.3, 0.75, 0.75, GRANITE_DARK, n=10) + frustum(0, 0, 0.3, 0.55, 0.45, 1.25, _m("patina"), n=10)
    p += [limb((0, 0, 0.5), (0.05, 0, 1.2), 0.22, 0.03, _m("flame"), 5, GLOW)]
    C = _m("concrete")
    p += shell(-9.6, -3.0, 0.5, 3.6, 2.5, r(-110), r(120), C) + shell(-16.5, -4.1, 0.5, 8.0, 3.3, r(-150), r(150), C, n=12)
    p += shell(-13.4, 5.5, 0.5, 6.4, 3.7, r(-120), r(140), C, n=12)
    p += [limb((-8.2, y, 0.5), (-8.2, y, 9.5), 0.07, 0.05, GRANITE_DARK, 5) for y in (0.6, 1.8, 3.0)]
    return p


def kaddish():
    """The Kaddish (Boulevard Roosevelt), to the victims of the Shoah: on a block of pink granite a figure of the same
    stone, 3 m, rising and turning like a flame. Its front is +x. 4.2 m."""
    G = _m("granite_pink")
    p = [box(0, 0, 0.0, 1.9, 1.9, 0.15, GRANITE), box(0, 0, 0.15, 1.25, 1.25, 1.15, G)]
    p += [limb((0, 0, 1.3), (0.08, 0.14, 2.5), 0.5, 0.44, G, 7), limb((0.08, 0.14, 2.5), (-0.06, -0.1, 3.5), 0.44, 0.36, G, 7),
          limb((-0.06, -0.1, 3.5), (0.1, 0.05, 4.2), 0.36, 0.16, G, 6)]
    p += [limb((0.2, -0.3, 2.2), (0.45, -0.42, 3.3), 0.2, 0.12, G, 5), limb((0.1, 0.35, 2.8), (-0.2, 0.5, 3.8), 0.18, 0.1, G, 5)]
    return p


def saltimbanques():
    """The Saltimbanques (Place du Théâtre): five players of a travelling troupe in dark bronze, stout and in
    motion, about a white block with a bronze cloth thrown over it. The block's long side is along x. 2.4 m."""
    p = [box(0, 0, 0.0, 2.6, 1.1, 0.75, _m("block_white")), box(0.35, 0, 0.75, 1.5, 1.2, 0.07, BRONZE), box(0.35, 0.58, 0.3, 1.5, 0.06, 0.5, BRONZE)]
    for x, y, a, kw in ((-2.3, 1.3, 0.4, dict(arms_up=True)), (-0.3, 2.1, -1.2, dict(arm_out=1)), (2.2, 1.4, 2.6, dict(arms_up=True)),
                        (2.5, -1.3, 2.2, dict(arm_out=-1)), (-1.2, -1.9, 0.9, dict(skirt=True))):
        p += frustum(x, y, 0.0, 0.08, 0.45, 0.45, BRONZE, n=8) + spun(standing(x, y, 0.08, 2.1, BRONZE, **kw), x, y, a)
    return p


def colombes():
    """The Fontaine aux colombes (Plateau du Saint-Esprit): a long basin of pale stone, a raised square bowl in it
    running over on two sides, and a flight of bronze doves rising from the bowl in an arc. Its long side is along
    x. 6 m."""
    W = _m("basin_water")
    p = [box(0, 0, 0.0, 7.6, 4.4, 0.55, LIMESTONE), box(0, 0, 0.5, 7.0, 3.8, 0.08, W), box(0, 0, 0.5, 2.3, 2.3, 1.5, LIMESTONE),
         box(0, 0, 2.0, 2.9, 2.9, 0.3, LIMESTONE), box(0, 0, 2.26, 2.5, 2.5, 0.07, W)]
    p += [box(s_ * 1.47, 0, 0.56, 0.05, 2.0, 1.46, W) for s_ in (-1, 1)]
    for i in range(6):
        t = i / 5
        c = np.array([-1.3 + 2.6 * t, 0.5 * np.sin(3 * t), 2.6 + 3.3 * t ** 0.8])
        d = np.array([0.5, 0.1, 0.42])
        p.append(limb(c - d * 0.5, c + d * 0.5, 0.11, 0.07, BRONZE, 5))
        for s_ in (-1, 1):
            tip = c + np.array([-0.15, s_ * 0.62, 0.3])
            p.append(faces([[c - d * 0.3, c + d * 0.3, tip, tip], [c + d * 0.3, c - d * 0.3, tip, tip]], BRONZE))
    return p


def monument_objects():
    """kind -> (parts, colours): the monuments that stand the year round."""
    flag, flag_turns = big_flag()
    return {"statue": (statue(), []), "sculpture": (sculpture(), []), "stele": (stele(), []), "obelisk": (obelisk(), []),
            "gelle_fra": (gelle_fra(), []), "horseman": (horseman(), []), "charlotte": (charlotte(), []), "dicks_lentz": (dicks_lentz(), []),
            "haemmelsmarsch": (haemmelsmarsch(), []), "renert": (renert(), []), "melusina": (melusina(), []), "lion": (lion(), []),
            "solidarite": (solidarite(), []), "kaddish": (kaddish(), []), "saltimbanques": (saltimbanques(), []), "colombes": (colombes(), []),
            "big_flag": (flag, [], flag_turns)}


# ---- street furniture (layer 10) ---------------------------------------------------------------------------------
# A street lamp is a thing that stands in the street, not a point of light in the air (the owner, 1 Dec 2026:
# "street lights are not good"). Three kinds, as the city has them: a lantern on a post in a street or on a path,
# a tall mast with an arm over a big street, a lantern on a bracket on a house's wall. Its +x side is its street's.
# The glass is of class "glow": the viewer lights it once the sun is low.

LAMP_POLE, LAMP_CAP, LAMP_GLASS = _c("furniture", "lamp_pole"), _c("furniture", "lamp_cap"), _c("furniture", "lamp_glass")


def lamp_post():
    return [box(0, 0, 0.0, 0.34, 0.34, 0.5, LAMP_POLE),                    # foot
            box(0, 0, 0.5, 0.16, 0.16, 3.5, LAMP_POLE),                    # post
            box(0, 0, 4.0, 0.5, 0.5, 0.1, LAMP_CAP),                       # the lantern's floor
            box(0, 0, 4.1, 0.42, 0.42, 0.5, LAMP_GLASS, part=GLOW),        # lantern
            hexa(-0.34, 0.34, -0.34, 0.34, 4.6, 4.86, LAMP_CAP, front=0.2, back=0.2, side=0.2)]    # its roof


def lamp_tall():
    return [box(0, 0, 0.0, 0.4, 0.4, 0.6, LAMP_POLE),
            box(0, 0, 0.6, 0.2, 0.2, 7.9, LAMP_POLE),                      # mast
            box(0.7, 0, 8.3, 1.6, 0.14, 0.14, LAMP_POLE),                  # arm over the street
            box(1.3, 0, 8.12, 0.9, 0.36, 0.18, LAMP_CAP),                  # head
            box(1.3, 0, 8.04, 0.7, 0.26, 0.08, LAMP_GLASS, part=GLOW)]     # its glass, underneath


def lamp_wall():
    return [box(0.25, 0, 3.55, 0.5, 0.08, 0.08, LAMP_POLE),                # bracket out of the wall
            box(0.5, 0, 3.0, 0.4, 0.4, 0.08, LAMP_CAP),
            box(0.5, 0, 3.08, 0.34, 0.34, 0.42, LAMP_GLASS, part=GLOW),
            hexa(0.5 - 0.28, 0.5 + 0.28, -0.28, 0.28, 3.5, 3.7, LAMP_CAP, front=0.16, back=0.16, side=0.16)]


def furniture():
    """kind -> (parts, colours). In the order of v2/layers/lamps.py's kinds: POST, TALL, WALL."""
    return {"lamp_post": (lamp_post(), []), "lamp_tall": (lamp_tall(), []), "lamp_wall": (lamp_wall(), [])}


# ---- street life (v2/layers/streetlife.py) -----------------------------------------------------------------------

STREET_CANVAS, TABLE_WOOD, CHAIR = _c("furniture", "street_canvas"), _c("furniture", "table_wood"), _c("furniture", "chair")
STREET_COLOURS = [_c("furniture", "canvas_" + n) for n in ("red", "ochre", "cream", "green", "blue")]


def terrace_table():
    """A café's table under its square parasol, four chairs round it."""
    p = [box(0, 0, 0.0, 0.5, 0.5, 0.08, CHAIR), box(0, 0, 0.08, 0.07, 0.07, 2.4, CHAIR),
         box(0, 0, 0.68, 0.95, 0.95, 0.06, TABLE_WOOD)]
    for x, y in ((0.85, 0), (-0.85, 0), (0, 0.85), (0, -0.85)):
        p.append(box(x, y, 0.0, 0.42, 0.42, 0.45, CHAIR))
        p.append(box(x * 1.22, y * 1.22, 0.45, 0.42 if y else 0.06, 0.42 if x else 0.06, 0.42, CHAIR))
    p.append(box(0, 0, 2.2, 2.6, 2.6, 0.16, (TINT, 0.86)))                     # the canvas's edge
    p += frustum(0, 0, 2.36, 2.86, 1.3 * 2 ** 0.5, 0.0, (TINT, 1.0), n=4, turn=np.pi / 4)
    return p


def awning():
    """A metre of a shop's awning, its back against the wall (x = 0), its front out over the pavement: half of it
    in the shop's colour and half canvas, so that pieces side by side make stripes."""
    p = []
    for y0, c, d in ((-0.5, (TINT, 1.0), (TINT, 0.86)), (0.0, STREET_CANVAS, STREET_CANVAS)):
        y1 = y0 + 0.5
        p.append(faces([[(0.0, y0, 0.75), (1.25, y0, 0.25), (1.25, y1, 0.25), (0.0, y1, 0.75)]], c))
        p.append(box(1.25, (y0 + y1) / 2, 0.0, 0.04, 0.5, 0.26, d))
    p.append(faces([[(0.0, -0.5, 0.25), (1.25, -0.5, 0.25), (0.0, -0.5, 0.75), (0.0, -0.5, 0.75)]], (TINT, 0.8)))
    p.append(faces([[(0.0, 0.5, 0.25), (0.0, 0.5, 0.75), (1.25, 0.5, 0.25), (1.25, 0.5, 0.25)]], STREET_CANVAS))
    return p


def street_objects():
    cols = [list(c) for c in STREET_COLOURS]
    return {"terrace_table": (terrace_table(), cols), "awning": (awning(), cols)}


# ---- meshes ------------------------------------------------------------------------------------------------------

PART_CLASS = {901: "head", 902: "tail", 903: "lit_glass", 913: "glass", 920: "glass", 915: "blue", 940: "glow", 941: "twinkle"}


def mesh(parts, length=None):
    """Flat faces of a list of boxes: (n, 10) float32 rows x y z, normal, r g b, code (see the module's head).
    length: the model is stretched along x to this length (its boxes' own extent is its length)."""
    rows = []
    for v, col, part, *more in parts:
        tint = col[0] == TINT
        c = np.full(3, col[1]) if tint else np.array(col, float) / 255
        cls = PART_CLASS.get(part, "glass" if (not tint and tuple(col) == GLASS) else "paint")
        code = CLASSES[cls] + (16 if tint else 0) + 32 * (more[0] if more else 0)
        centre = v.reshape(-1, 3).mean(axis=0)
        # a box's faces without its underside (never seen), or a part given as its faces (faces())
        for q in (v if v.ndim == 3 else [v[list(f)] for f in FACES[1:]]):
            n = np.cross(q[1] - q[0], q[2] - q[0])
            if np.linalg.norm(n) < 1e-9:
                n = np.cross(q[2] - q[0], q[3] - q[0])
            ln = np.linalg.norm(n)
            if ln < 1e-9:
                continue                                     # a face pulled in to nothing
            n /= ln
            if np.dot(n, q.mean(axis=0) - centre) < 0:
                n = -n
            for i in (0, 1, 2, 0, 2, 3):                 # the quad as two triangles
                rows.append([*q[i], *n, *c, code])
    M = np.array(rows, np.float32)
    if length is not None:
        x0, x1 = float(M[:, 0].min()), float(M[:, 0].max())
        k = length / (x1 - x0)
        M[:, 0] = (M[:, 0] - (x0 + x1) / 2) * k
        nrm = M[:, 3:6] * np.array([1 / k, 1, 1], np.float32)       # a stretched face's normal
        M[:, 3:6] = nrm / np.linalg.norm(nrm, axis=1, keepdims=True)
    return M


def extent(M):
    """A mesh's box: (x0, y0, z0), (x1, y1, z1)."""
    return M[:, :3].min(0), M[:, :3].max(0)


def build_all():
    """Every model: (the mesh of all, their list). A vehicle is stretched to the simulation's length; an object's
    size is its own box."""
    out, info, first = [], [], 0
    for kind, (parts, colours, *more) in {**vehicles(), **objects(), **furniture(), **site_objects(), **monument_objects(), **street_objects()}.items():
        M = mesh(parts, SIZES[kind][0] if kind in SIZES else None)
        lo, hi = extent(M)
        size = list(SIZES[kind]) if kind in SIZES else [round(float(v), 3) for v in hi - lo]
        turns = more[0] if more else []
        if len(turns) > MAX_TURNS or int((M[:, 9] // 32).max()) > len(turns):
            raise ValueError(f"{kind}: {len(turns)} turning parts, and a part of number {int((M[:, 9] // 32).max())}")
        info.append({"kind": kind, "first": first, "count": len(M), "size": size, "colours": colours,
                     "box": [[round(float(v), 3) for v in lo], [round(float(v), 3) for v in hi]], "turns": turns,
                     "cone": kind in CONE_SHADOW, "cast": CASTS.get(kind)})
        out.append(M)
        first += len(M)
    return np.concatenate(out), info


def build(ctx):
    """Stage layer_models: models.bin (float32, ten a vertex) and models.json."""
    M, info = build_all()
    M.astype("<f4").tofile(ctx.out / "models.bin")
    (ctx.out / "models.json").write_text(json.dumps({"vertex_floats": 10, "classes": CLASSES, "models": info}))
    return {"models": len(info), "vertices": int(len(M))}
