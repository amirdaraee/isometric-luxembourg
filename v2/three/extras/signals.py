"""Traffic lights (spec: v2/docs/specs/extras.md rule 11): where OpenStreetMap has them, a mast beside the line to wait at. What they show is the viewer's (v2/web/src/signals.ts):
the cars' own lights. Here: the masts' places, and the mast as three models, one for each light that can be on."""
from __future__ import annotations

import json

import numpy as np
import shapely
from shapely.geometry import Point

from v2.three.extras.planes import Hull

HOUSE, POLE, EDGE = (40, 44, 50), (96, 100, 106), (58, 62, 70)
ON, OFF = {"red": (255, 62, 48), "amber": (255, 184, 48), "green": (66, 232, 120)}, {"red": (84, 30, 30), "amber": (84, 62, 26), "green": (24, 66, 42)}


def mast(on):
    """Seen by those who drive along +x: its lights look back at them (-x). The walkers' light, lower on the other side, shows green while the cars have red."""
    H = Hull()
    H.box(-0.08, 0.08, -0.08, 0.08, 0.0, 4.0, POLE)
    H.box(-0.34, 0.1, -0.3, 0.3, 2.75, 4.15, HOUSE)
    H.box(0.1, 0.14, -0.4, 0.4, 2.65, 4.25, EDGE)
    for k, c in enumerate(("green", "amber", "red")):                                     # (each lens stands out a little: seen from the side too)
        z, lit = 2.84 + k * 0.44, c == on
        H.box(-0.46, 0.0, -0.36 if lit else -0.2, 0.36 if lit else 0.2, z, z + 0.36, (ON if lit else OFF)[c], "glow" if lit else "paint")
    H.box(-0.15, 0.15, 0.1, 0.38, 1.9, 2.6, HOUSE)
    for k, c in enumerate(("green", "red")):
        lit = (c == "green") == (on == "red")
        z = 1.96 + k * 0.32
        H.box(-0.19, 0.19, 0.2, 0.46 if lit else 0.4, z, z + 0.26, (ON if lit else OFF)[c], "glow" if lit else "paint")
    return H, 0.6, 0.8


KINDS = {f"signal_{c}": lambda c=c: mast(c) for c in ON}


def places(J):
    """A mast for each line to wait at before a light: on the right of those who drive (on the left where the right is another street), on no street."""
    roads = [e for e in J.graph["edges"] if e["mode"] == "road" and len(e["en"]) > 1 and e["structure"] == "ground"]
    lines = [shapely.LineString(np.asarray(e["en"], float)[:, :2]) for e in roads]
    tree, out = shapely.STRtree(lines), []
    for kind, i, x, y, ux, uy, w, _ in J.waits:
        if kind != "traffic_signals":
            continue
        best = None
        for side in (1, -1):
            for off in (0.55, 0.9):
                m = np.array([x, y]) + np.array([uy, -ux]) * side * (w / 2 + off)
                free = min((lines[k].distance(Point(m)) - roads[k]["width"] / 2 for k in tree.query(Point(m).buffer(14))), default=9.0)
                if best is None or free > best[0] + 0.3:
                    best = free, m
        m = best[1]
        z, e = float(J.ground.at([m])[0]), J.streets[i]
        own = float(np.interp(shapely.LineString(np.asarray(e["en"], float)[:, :2]).project(Point(x, y)), e["s"], e["z"]))
        if abs(own - z) > 0.6:                                                            # a bridge's end, a wall: on the road's own edge
            z, m = own, np.array([x, y]) + np.array([uy, -ux]) * (w / 2 - 0.15)
        out.append([round(x, 2), round(y, 2), ux, uy, round(float(m[0]), 2), round(float(m[1]), 2), round(z, 2)])
        J.at.append(["signal", "lights", *np.round(m, 1).tolist(), 0.7, -0.7])
    return out


def write(J, folder):
    rows = places(J)
    (folder / "lights.json").write_text(json.dumps({"lights": rows}))
    return {"masts": len(rows)}
