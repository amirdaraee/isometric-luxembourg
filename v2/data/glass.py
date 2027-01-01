"""Which buildings are glass (spec: v2/docs/specs/extras.md rule 12).

    python -m v2.data.glass commune [--sheet out.png]

The scene's own reading of fronts knows seven glazed buildings in the city; the state model's wall photos show over a
hundred. What the detector's vision tower holds of each wall (scene_wall_photos, vectors.npz) is enough to tell a
curtain wall from a wall with windows: a linear rule, learnt from the walls read by eye in structures/glass_read.json.
A building read by eye is what it was read as; one no photo shows is what a named source says ("known"); any other is glass where its rule's number is over SURE. Of a glass
building each side (SIDES of them) is glass unless the photos show that side to be something else. Its tone is the
photo's own. Written to structures/glass.json, {area: {building: [tone, sides]}}: sides, a bit a side from the east
anticlockwise. It is a tool, not a stage: nothing of the scene depends on it."""
from __future__ import annotations

import argparse
import json
from pathlib import Path

import numpy as np
from PIL import Image
from scipy.optimize import minimize

from v2.config import REPO
from v2.data.scene.wallphotos import load_photos, load_vectors
from v2.three.export import newest

HERE = Path(__file__).parent / "structures"
SIDES, SURE, DOUBT = 16, 1.0, -0.8           # (of a glass building, a side is glass over DOUBT)
LEAST = {"m2": 250, "height": 7, "L": 10, "H": 6, "open": 0.6}              # what is looked at: a large building's large open walls
TAUGHT = REPO / "data" / "v2" / "commune" / "glass-taught.npz"
TONES = ("dark", "blue", "green", "bronze", "silver")


def learn(X, y, lam=1e-3):
    """A logistic rule (weights, and what is added), both kinds weighing the same."""
    w = np.where(y == 1, 0.5 / y.sum(), 0.5 / (1 - y).sum())

    def f(t):
        p = 1 / (1 + np.exp(-(X @ t[:-1] + t[-1])))
        g = w * (p - y)
        return -(w * (y * np.log(p + 1e-9) + (1 - y) * np.log(1 - p + 1e-9))).sum() + lam * (t[:-1] ** 2).sum(), np.r_[X.T @ g + 2 * lam * t[:-1], g.sum()]
    return minimize(f, np.zeros(X.shape[1] + 1), jac=True, method="L-BFGS-B").x


def unit(V):
    return V / np.linalg.norm(V, axis=1, keepdims=True)


def large_walls(area):
    """An area's buildings, its walls' photos, and of its large buildings the walls' names with what the detector holds of each."""
    blds = {b["id"]: b for b in json.loads(newest(area, "scene_buildings", "buildings.json").read_text())["buildings"]}
    folder = newest(area, "scene_wall_photos", "walls.json").parent
    walls, _, pics = load_photos(folder)
    vec = load_vectors(folder)
    names = [n for n, w in walls.items() if n in vec and blds[w["building"]]["footprint_m2"] >= LEAST["m2"]
             and blds[w["building"]]["height"] >= LEAST["height"]]
    return blds, walls, pics, names, unit(np.stack([vec[n] for n in names]))


def taught():
    """What the rule is learnt from, kept for the areas whose data lie elsewhere (v2/data/neighbours.py): the walls read by
    eye in the city, and the middle of all its walls."""
    return dict(np.load(TAUGHT))


def checked(X, y, folds=5):
    """(precision, recall) on walls the rule has not seen."""
    r, s = np.random.default_rng(0).permutation(len(y)), np.zeros(len(y))
    for k in range(folds):
        te = r[k::folds]
        tr = np.setdiff1d(r, te)
        t = learn(X[tr], y[tr])
        s[te] = X[te] @ t[:-1] + t[-1]
    hit = s > SURE
    return float(y[hit].mean()), float(y[hit].sum() / y.sum())


def tone(pixels):
    """The glass's colour in the photo, as one of TONES. The photos are hazy: everything in them is a little blue."""
    r, g, b = np.median(pixels, 0)
    lum = 0.3 * r + 0.59 * g + 0.11 * b
    if lum < 82:
        return "bronze" if r >= b else "dark"
    if r > b + 4:
        return "bronze" if lum < 125 else "silver"
    if g >= b - 4 and g > r + 5:
        return "green"
    return "blue" if b > r + 16 else "silver"


def side(ring):
    """Which way a wall looks, in SIDES: its outline runs anticlockwise round the outside."""
    P = np.array(ring, float)
    n = np.zeros(3)
    for a, b in zip(P, np.roll(P, -1, 0)):
        n += np.cross(a - P[0], b - P[0])
    return int(round(np.arctan2(n[1], n[0]) / (2 * np.pi / SIDES))) % SIDES


def find(area):
    blds, walls, pics, names, V = large_walls(area)
    read = {(b, w): v for b, w, v in json.loads((HERE / "glass_read.json").read_text())["walls"]}
    y = np.array([read.get((walls[n]["building"], walls[n]["wall"]), -1) for n in names])
    k = y >= 0
    if area == "commune":
        TAUGHT.parent.mkdir(parents=True, exist_ok=True)
        np.savez(TAUGHT, X=V[k], y=y[k], mean=V.mean(0))
    T = taught()
    X, A, b = ((q - T["mean"]) * 8 for q in (V, T["X"], V[k]))
    A, b = (A, T["y"]) if area == "commune" else (np.concatenate([A, b]), np.concatenate([T["y"], y[k]]))
    print("on walls it has not seen: %.2f of what it calls glass is, %.2f of the glass is found" % checked(A, b.astype(float)))
    t = learn(A, b.astype(float))
    s = X @ t[:-1] + t[-1]
    of = {}
    for i, n in enumerate(names):
        of.setdefault(walls[n]["building"], []).append(i)
    out = {}
    for bid, rows in of.items():
        said = [y[i] for i in rows if y[i] >= 0]
        large = [i for i in rows if walls[names[i]]["L"] >= LEAST["L"] and walls[names[i]]["H"] >= LEAST["H"] and walls[names[i]]["open"] >= LEAST["open"]]
        if not (max(said) == 1 if said else any(s[i] > SURE for i in large)):
            continue
        rings = {w["id"]: w["ring"] for w in blds[bid]["walls"]}
        bits, seen, px = (1 << SIDES) - 1, {}, []
        for i in rows:
            w = walls[names[i]]
            yes = y[i] == 1 or (y[i] < 0 and s[i] > DOUBT)
            if w["wall"] in rings:
                seen.setdefault(side(rings[w["wall"]]), []).append(w["L"] * w["H"] * (1 if yes else -1))
            if yes:
                a = np.asarray(Image.open(pics / f"{names[i]}.png").convert("RGB")).reshape(-1, 3)
                px.append(a[a.sum(1) > 30][::7])
        for q, a in seen.items():
            if sum(a) < 0:
                bits &= ~(1 << q)
        if bits and px:
            out[bid] = [tone(np.concatenate(px)), bits]
    known = json.loads((HERE / "glass_read.json").read_text())["known"]
    return {**out, **{b: [t, (1 << SIDES) - 1] for b, (t, _) in known.items() if b in blds}}


def main(argv=None):
    ap = argparse.ArgumentParser(prog="python -m v2.data.glass", description=__doc__)
    ap.add_argument("area")
    a = ap.parse_args(argv)
    f = HERE / "glass.json"
    have = json.loads(f.read_text()) if f.exists() else {}
    have[a.area] = find(a.area)
    f.write_text(json.dumps(have, indent=0, sort_keys=True) + "\n")
    got = have[a.area].values()
    print(len(have[a.area]), "buildings of glass:", {t: sum(g[0] == t for g in got) for t in TONES}, "| whole:", sum(g[1] == (1 << SIDES) - 1 for g in got))


if __name__ == "__main__":
    main()
