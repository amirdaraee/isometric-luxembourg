"""A reader on the laptop: what the two readings of the test area's wall photos said, learned from them, and asked
of walls nobody read (spec: v2/docs/specs/fronts.md rule 13).

The owner, 7 Dec 2026, of reading the centre's fronts as the test area's were read (by a vision model, a million
tokens and more for 1,241 buildings): "this is not efficient". What the readings cost is spent; what they said is
in v2/data/structures (fronts_read.json, fronts_style.json), and the detector that finds the windows
(wall_detect.py) already holds, for every wall photo, what its vision tower sees of it (768 numbers, `vectors`).
A small model from the one to the other costs nothing to ask.

Four questions, each a ridge classifier (one class against the rest, on standardised numbers). Three are asked of
the vectors:

- own, of a wall: does its photo show the wall itself, or what stood in front of it (fronts_style.json `shown`
  and `not_own`);
- kind, of a building: house, modern, historic, glazed or blank (the reading of the dressings where there is a sure
  one, else the first reading; the vector of the walls the reading was of);
- frames, of a building: has it a trim round its windows (fronts_style.json `frames`).

The fourth is asked of a building's measured colour (fronts.py rules 1 to 4; `colour_features`), not of its vectors:

- front, of a building: the palette facade a reading would have given it (fronts_style.json `wall` where that
  reading is sure, else fronts_read.json `front`; a colour read
  on fewer than `min_sure` buildings counts as the commoner colour nearest to it). Until 7 Dec 2026 a building
  nobody read got the plain render nearest to its measured colour, which called a wall in shade concrete: on the
  test area's 869 read buildings that was right for 0.21 (plain white for every building: 0.36) and far off (more
  than 60 in the palette) for 0.35. The reader is right for 0.50 and far off for 0.13. The vectors add nothing to
  the measured colour here.

How far to believe an answer is measured, not assumed: every read building is asked once by a model that never saw
it (five folds, a building's walls together), and for each answer the *margin* (how far ahead of the next answer it
was) above which it was right `sure_at` of the time is kept with the model (`sure`; none where no margin reaches
it on at least `min_sure` cases: that answer is then never given as sure). `ask` returns the answer and whether it
is sure.

What was tried and left out (7 Dec 2026, the test area's 374 sure readings): the trim's colour (right 0.5 to 0.6
whatever the vectors, and the colours round the windows measured in the photo do not tell sandstone from grey or
white either), the wall's colour from the vectors of its seen walls (0.4), bands between the storeys
(a "yes" was right half the time and never sure), balconies and the ground storey (too few cases, or no better than
the commonest answer).

    python -m v2.data.scene.reader train <area>     learn from the area's scene_wall_photos, its buildings' measured
                                                    colours and the two readings;
                                                    writes v2/data/structures/fronts_reader.npz and prints the test
"""
from __future__ import annotations

import json
import sys
from collections import Counter
from pathlib import Path

import numpy as np

from v2.config import REPO

FILE = REPO / "v2/data/structures/fronts_reader.npz"
FIELDS = ("own", "kind", "frames", "front")


def fit(X, y, lam):
    """A ridge classifier on standardised vectors: {"classes", "mu", "sd", "W"}. In its dual form (the cases are
    fewer than the numbers of a vector)."""
    cls = sorted(set(y), key=str)
    Y = np.array([[1.0 if v == c else -1.0 for c in cls] for v in y])
    mu, sd = X.mean(0), X.std(0) + 1e-6
    A = np.hstack([(X - mu) / sd, np.ones((len(X), 1))])
    W = A.T @ np.linalg.solve(A @ A.T + lam * np.eye(len(A)), Y)
    return {"classes": cls, "mu": mu.astype(np.float32), "sd": sd.astype(np.float32), "W": W.astype(np.float32)}


def scores(m, X):
    X = np.atleast_2d(np.asarray(X, np.float32))
    return np.hstack([(X - m["mu"]) / m["sd"], np.ones((len(X), 1), np.float32)]) @ m["W"]


def answers(m, X):
    """Each vector's answer and its margin over the next answer."""
    S = scores(m, X)
    o = np.argsort(-S, 1)
    r = np.arange(len(S))
    return [m["classes"][i] for i in o[:, 0]], S[r, o[:, 0]] - S[r, o[:, 1]]


def crossed(X, y, groups, lam, folds=5, seed=0):
    """Each case's answer and margin from a model that did not see its group."""
    g = sorted(set(groups))
    np.random.default_rng(seed).shuffle(g)
    fold = {v: i % folds for i, v in enumerate(g)}
    f = np.array([fold[v] for v in groups])
    pred, marg = np.empty(len(y), object), np.zeros(len(y))
    ya = np.array(y, object)
    for k in range(folds):
        te = f == k
        if te.any() and len(set(ya[~te])) > 1:
            p, mg = answers(fit(X[~te], list(ya[~te]), lam), X[te])
            pred[te], marg[te] = p, mg
    return pred, marg


def sure_margins(pred, marg, y, sure_at, min_sure):
    """Per answer: how often it was given and how often rightly; the least margin from which it was right sure_at
    of the time on min_sure cases or more (None: never), and how many of the cases that takes in."""
    out = {}
    ok = np.array([p == v for p, v in zip(pred, y)])
    for c in sorted(set(pred) - {None}, key=str):
        i = np.nonzero(pred == c)[0]
        i = i[np.argsort(-marg[i])]
        right = np.cumsum(ok[i]) / np.arange(1, len(i) + 1)
        good = np.nonzero((right >= sure_at) & (np.arange(1, len(i) + 1) >= min_sure))[0]
        out[str(c)] = {"said": int(len(i)), "rightly": round(float(right[-1]), 3),
                       **({"margin": round(float(marg[i[good[-1]]]), 4), "cases": int(good[-1] + 1), "right": round(float(right[good[-1]]), 3)}
                          if len(good) else {"margin": None, "cases": 0})}
    return out


def colour_features(m):
    """A building's measured colour (fronts.survey: rgb, true, dark) as the numbers its front is asked of: the
    photo's colour and the same without its haze, its chromaticity, how warm it is, its share of dark."""
    rgb, true = np.asarray(m["rgb"], float), np.asarray(m["true"], float)
    return np.r_[rgb / 255, true / 255, rgb / (rgb.sum() + 1e-6), m["dark"], (rgb[0] - rgb[2]) / 255,
                 (rgb / 255) ** 2].astype(np.float32)


def folded(names, palette, least):
    """Each name, or, of a colour with fewer than `least` cases, the commoner colour nearest to it in the palette."""
    n = Counter(names)
    big = [c for c in n if n[c] >= least] or [n.most_common(1)[0][0]]
    rgb = lambda c: np.asarray(palette[c]["rgb"], float)
    near = {c: c if c in big else min(big, key=lambda b: float(np.linalg.norm(rgb(b) - rgb(c)))) for c in n}
    return [near[c] for c in names]


def cases(meta, V, style, read, measures=None, fronts=None, palette=None, least=15):
    """The read buildings as cases: {field: (X, y, groups)}. meta: walls.json; V: {image name: vector}. For the
    front: measures ({id: fronts.survey's measure}), fronts ({id: the palette facade read for sure}), the palette."""
    by_wall = {(m["building"], m["wall"]): n for n, m in meta.items() if n in V}
    by_k = {(m["building"], m["k"]): n for n, m in meta.items() if n in V}
    C = {f: ([], [], []) for f in FIELDS}

    def add(f, x, y, g):
        C[f][0].append(x), C[f][1].append(y), C[f][2].append(g)

    kinds = {}
    for bid, st in style.items():
        for w in st.get("shown", []):
            if (bid, w) in by_wall:
                add("own", V[by_wall[(bid, w)]], w not in st.get("not_own", []), bid)
        if not st.get("sure"):
            continue
        ws = [by_wall[(bid, w)] for w in st.get("shown", []) if w not in st.get("not_own", []) and (bid, w) in by_wall]
        if ws:
            x = np.mean([V[w] for w in ws], axis=0)
            add("frames", x, bool(st["frames"]), bid)
            kinds[bid] = (x, st["kind"])
    for bid, r in read.items():
        if bid not in kinds and r.get("sure") and (bid, r.get("wall_k")) in by_k:
            kinds[bid] = (V[by_k[(bid, r["wall_k"])]], r["kind"])
    for bid, (x, k) in kinds.items():
        add("kind", x, k, bid)
    if measures and fronts and palette:
        ids = [b for b in fronts if b in measures]
        for bid, name in zip(ids, folded([fronts[b] for b in ids], palette, least)):
            add("front", colour_features(measures[bid]), name, bid)
    return {f: (np.array(X, np.float32), y, g) for f, (X, y, g) in C.items()}


def train(meta, V, style, read, p, log=print, measures=None, fronts=None, palette=None):
    """The models with their sure margins and the test's figures: ({field: model}, {field: figures})."""
    models, about = {}, {}
    for f, (X, y, g) in cases(meta, V, style, read, measures, fronts, palette, p["min_sure"]).items():
        if len(X) < 2 * p["min_sure"] or len(set(y)) < 2:
            log(f"{f}: too few cases ({len(X)})")
            continue
        lam = p.get("lam_" + f, p["lam"])
        pred, marg = crossed(X, y, g, lam)
        ok = np.array([a == b for a, b in zip(pred, y)])
        sure = sure_margins(pred, marg, y, p["sure_at"], p["min_sure"])
        m = fit(X, y, lam)
        m["sure"] = {c: s["margin"] for c, s in sure.items()}
        models[f] = m
        about[f] = {"cases": len(y), "right": round(float(ok.mean()), 3),
                    "commonest": round(Counter(map(str, y)).most_common(1)[0][1] / len(y), 3), "answers": sure}
        log(f"{f:7s} {len(y):4d} cases  right {ok.mean():.2f}  (the commonest answer {about[f]['commonest']:.2f})")
        for c, s in sure.items():
            log(f"        {c:9s} said {s['said']:4d}, rightly {s['rightly']:.2f}; sure on {s['cases']:4d}" + (f", right {s['right']:.2f} there" if s["cases"] else ""))
    return models, about


def save(models, about, path=FILE):
    flat = {"about": np.array(json.dumps(about))}
    for f, m in models.items():
        flat[f + ".mu"], flat[f + ".sd"], flat[f + ".W"] = m["mu"], m["sd"], m["W"]
        flat[f + ".meta"] = np.array(json.dumps({"classes": m["classes"], "sure": m["sure"]}))
    np.savez_compressed(path, **flat)


def load(path=FILE):
    """{field: model}, or {} where nothing was learned yet."""
    if not Path(path).exists():
        return {}
    z = np.load(path)
    out = {}
    for f in FIELDS:
        if f + ".W" in z:
            meta = json.loads(str(z[f + ".meta"]))
            out[f] = {"mu": z[f + ".mu"], "sd": z[f + ".sd"], "W": z[f + ".W"], **meta}
    return out


def ask(models, field, x):
    """(the answer, whether it is sure); (None, False) without a model or a vector."""
    m = models.get(field)
    if m is None or x is None:
        return None, False
    (a,), (mg,) = answers(m, x)
    t = m["sure"].get(str(a))
    return a, bool(t is not None and mg >= t)


def main(argv):
    if len(argv) != 2 or argv[0] != "train":
        print(__doc__)
        return 2
    from v2.config import palette, params, raw_dir, v2_data
    from v2.data.scene.buildings import load
    from v2.data.scene.fronts import BATI, read_front, readings, styles, survey
    from v2.data.scene.wallphotos import load_vectors

    def current(stage):
        d = v2_data() / argv[1] / stage
        return d / json.loads((d / "current.json").read_text())["folder"]

    d = current("scene_wall_photos")
    V = load_vectors(d)
    if not V:
        print(f"no vectors in {d}: build scene_wall_photos first")
        return 1
    pf, pal, R = params()["fronts"], palette()["buildings"], readings()
    M, _ = survey(load(current("scene_buildings")), raw_dir() / BATI, pf, pal, lambda *a: None)
    ST = styles()
    # a building's read colour: the reading of its dressings, of the sharper photos, where it is sure; else the first
    fronts = {b: read_front(r, pf) for b, r in R.items() if r.get("sure") and read_front(r, pf)}
    fronts.update({b: read_front({"front": st.get("wall")}, pf) for b, st in ST.items()
                   if st.get("sure") and read_front({"front": st.get("wall")}, pf)})
    models, about = train(json.loads((d / "walls.json").read_text()), V, ST, R, pf["reader"], measures=M, fronts=fronts, palette=pal)
    save(models, {"area": argv[1], "walls": len(V), "fields": about})
    print(f"wrote {FILE}")
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
