"""The surveyed fronts as lessons for the reader, and its report card (spec: v2/docs/specs/front-reader.md).

    python -m v2.data.scene.front_reader_data lessons <area> <data.npz>     photos, openings, what is seen, folds
    python -m v2.data.scene.front_reader_data card <data.npz> <folder>      scores the held-out readings; writes the
                                                                            network's weights and card to the repo
"""
from __future__ import annotations

import hashlib
import json
import sys

import numpy as np

from v2.config import params, raw_dir, v2_data
from v2.data.scene import drawn
from v2.data.scene import front_reader as fr
from v2.data.scene.wallphotos import BATI, per_building

OPEN = ("window", "arch", "segment", "band")


def lessons(area, out):
    from v2.layers.common import Scene
    base = v2_data() / area / "scene"
    sc = Scene(base / json.loads((base / "current.json").read_text())["folder"])
    known, pieces = drawn.survey(), {}
    for k in known:
        pieces.setdefault(k.split("#")[0], []).append(k)
    walls = [(k, w) for w in sc.facades["walls"] for k in pieces.get(w["wall"], [])[:] if drawn.fits(known[k], w)]
    p = dict(params()["wall_photos"], min_open=0, min_height_m=2.5, min_len_m=1.4)
    want, got = {w["building"] for _, w in walls}, {}
    for b, items, _, _ in per_building([b for b in sc.buildings if b["id"] in want], raw_dir() / BATI, p, lambda *a: 0, ppm=fr.PPM):
        for n, img, mask, L, _ in items:
            got.setdefault((b["walls"][n]["id"], round(L, 1)), []).append((img, mask, np.array(b["walls"][n]["ring"], float)[:, :2].mean(0)))
    fold = {b: i % 3 for i, b in enumerate(np.random.default_rng(0).permutation(sorted(want)))}
    data, meta = {}, []
    for k, w in walls:
        c = got.get((w["wall"], round(w["length"], 1)))
        if not c:
            continue
        mid = (np.array(w["base"][0]) + np.array(w["base"][1]))[:2] / 2
        img, mask, _ = min(c, key=lambda c: np.hypot(*(c[2] - mid)))
        H = img.shape[0]
        y, ok, truth = np.zeros(mask.shape, np.int16), mask.astype(np.uint8), []

        def px(r):
            return (slice(max(int(round(H - r[3] * fr.PPM)), 0), max(int(round(H - r[1] * fr.PPM)), 0)),
                    slice(max(int(round(r[0] * fr.PPM)), 0), max(int(round(r[2] * fr.PPM)), 0)))
        rows = drawn.rows_of(known[k], w["length"])
        for x in rows:                                   # not seen: what a field covers, shops and doors, trees
            if x["kind"] not in OPEN and (x["kind"] != "field" or x["colour"] == "wall"):
                ok[px(x["r"])] = 0
        ok[fr.leaves(img)] = 0
        for x in rows:
            if x["kind"] in OPEN:
                y[px(x["r"])] = len(truth) + 1
                seen = float(ok[px(x["r"])].mean()) if ok[px(x["r"])].size else 0.0
                truth.append([*x["r"], int(x["kind"] == "band"), round(seen, 2)])
        n = len(meta)
        data.update({f"x{n}": fr.normal(img, mask), f"y{n}": y, f"o{n}": ok, f"m{n}": mask, f"fold{n}": fold[w["building"]]})
        meta.append({"wall": k, "building": w["building"], "name": known[k]["name"], "truth": truth})
    np.savez_compressed(out, meta=json.dumps(meta), **data)
    print(len(meta), "fronts of", len(want), "buildings,", sum(len(m["truth"]) for m in meta), "openings")


def rates(rows):
    ok, true, wrong = (sum(r[i] for r in rows) for i in range(3))
    return {"fronts": len(rows), "openings": true, "found": round(ok / max(true, 1), 3), "right": round(ok / max(ok + wrong, 1), 3)}


def judge(data, folder):
    """Each held-out front: (sureness, visible score, strict score)."""
    D = np.load(data)
    meta, out = json.loads(str(D["meta"])), []
    held = {k: z[k] for z in (np.load(f"{folder}/held{f}.npz") for f in range(3)) for k in z.files}
    for i, m in enumerate(meta):
        p = held[str(i)].astype(np.float32) * (D[f"m{i}"] > 0)
        b, ok = fr.boxes(p), D[f"o{i}"]
        H = ok.shape[0]

        def seen(r):
            q = ok[max(int(H - r[3] * fr.PPM), 0):max(int(H - r[1] * fr.PPM), 0), max(int(r[0] * fr.PPM), 0):max(int(r[2] * fr.PPM), 0)]
            return q.size and q.mean() > 0.6
        out.append((fr.sureness(p, b), fr.score([(t[:4], t[4]) for t in m["truth"] if t[5] > 0.6], [x for x in b if seen(x)]),
                    fr.score([(t[:4], t[4]) for t in m["truth"]], b)))
    return meta, out


def card(data, folder, right=0.9):
    meta, J = judge(data, folder)
    order = sorted(J, key=lambda j: -j[0])
    table = []
    for n in range(10, len(order) + 1):
        table.append((order[n - 1][0], rates([j[1] for j in order[:n]])))
    good = [t for t in table if t[1]["right"] >= right]
    least = good[-1][0] if good else 1.0
    c = {"about": "The front reader's report card: read on buildings the network was not taught (three-fold). 'visible' leaves out what "
                  "trees, shops and later work hide; 'strict' counts all. least_sure: a reading less sure than this is not used; chosen "
                  f"on these same fronts as the lowest that keeps 'right' at {right} (specs/front-reader.md).",
         "fronts": len(meta), "least_sure": round(float(least), 3), "visible": rates([j[1] for j in J]), "strict": rates([j[2] for j in J]),
         "accepted": rates([j[1] for j in J if j[0] >= least]), "accepted_strict": rates([j[2] for j in J if j[0] >= least])}
    W = {f"{f}/{k}": z[k].astype(np.float16) for f in range(3) for z in (np.load(f"{folder}/net{f}.npz"),) for k in z.files}
    z = np.load(f"{folder}/feats.npz")
    W |= {k: z[k].astype(np.float32) for k in ("mu", "V", "sd")}
    np.savez_compressed(fr.WEIGHTS, **W)
    c["sha256"] = hashlib.sha256(fr.WEIGHTS.read_bytes()).hexdigest()
    fr.CARD.write_text(json.dumps(c, indent=1) + "\n")
    print(json.dumps(c, indent=1))
    for n in (20, 40, 60, 80, 100, 120):
        if n <= len(table) + 9:
            print(n, "surest: least %.3f" % table[n - 10][0], table[n - 10][1])


if __name__ == "__main__":
    {"lessons": lessons, "card": card}[sys.argv[1]](*sys.argv[2:])
