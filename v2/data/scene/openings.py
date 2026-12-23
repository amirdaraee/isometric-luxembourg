"""Scene: every wall's openings read off its photo, and how sure each reading is (spec: v2/docs/specs/front-reader.md).

One record for every wall that is worth a look (a photo, least_len_m by least_height_m), so that none is passed over
in silence:
  read     the reader is as sure as its card asks: its openings are drawn
  unsure   it is not: nothing it says is drawn; the wall is on the list (review.json), the largest first
  blank    it is sure there is a wall and sees no opening on it
  hidden   another building stands close before it: its photo shows that one, not the wall
openings.json: [{"building", "wall", "L", "H", "mid", "state", "sure", "tree", "boxes"}], boxes in metres in the wall's
frame. A wall surveyed by hand is read too: the survey is what is drawn, and the check compares the two.
"""
from __future__ import annotations

import multiprocessing as mp
from itertools import islice

import numpy as np

from v2.config import raw_dir
from v2.data.scene import front_reader as fr
from v2.data.scene.buildings import BATI, load
from v2.data.scene.wallphotos import per_building

_NETS = None


def _start():
    global _NETS
    _NETS = fr.load()


def _one(job):
    rec, img, mask = job
    if img is None:                                      # hidden: not looked at
        return {**rec, "sure": 0.0, "tree": 0.0, "boxes": [], "most": 0.0}
    p = fr.chances(img, mask, _NETS)
    b = fr.boxes(p)
    rec["sure"] = round(fr.sureness(p, b), 3)
    rec["tree"] = round(float(fr.leaves(img)[mask > 0].mean()), 2) if mask.any() else 0.0
    rec["boxes"] = [[round(x, 3) for x in q] for q in b]
    rec["most"] = round(float(p[1].max()), 3)
    return rec


def state(rec, p, card):
    if rec["open"] < p["min_open"]:
        return "hidden"
    if not rec["boxes"]:
        return "blank" if rec["most"] < p["blank_most"] and rec["tree"] < p["tree_most"] else "unsure"
    return "read" if rec["sure"] >= card["least_sure"] else "unsure"


def jobs(blds, p, log):
    q = {"min_open": 0.0, "min_len_m": p["least_len_m"], "min_height_m": p["least_height_m"], "fit_px": p["fit_px"], "open_at_m": p["open_at_m"]}
    for b, items, n, n_photo in per_building(blds, raw_dir() / BATI, q, log, ppm=fr.PPM):
        for k, img, mask, L, op in items:
            w = b["walls"][k]
            yield ({"building": b["id"], "wall": w["id"], "L": round(float(L), 3), "H": round(img.shape[0] / fr.PPM, 2), "open": round(float(op), 2),
                    "mid": [round(float(x), 2) for x in np.array(w["ring"], float)[:, :2].mean(0)]},
                   *((img, mask) if op >= p["min_open"] else (None, None)))


def build(ctx):
    if ctx.area not in ctx.params["photo_paint"]["areas"]:
        ctx.write_json("openings.json", [])
        ctx.write_json("review.json", [])
        return {"on": False}
    p, card = ctx.params["openings"], fr.card()
    blds = load(ctx.dep("scene_buildings"))
    with mp.get_context("spawn").Pool(max(1, ctx.workers), initializer=_start) as pool:
        out, todo = [], jobs(blds, p, ctx.log)
        while batch := list(islice(todo, 128)):          # a batch at a time: the photos of a city do not fit in memory
            out += pool.map(_one, batch, chunksize=4)
    for r in out:
        r["state"] = state(r, p, card)
        del r["most"]
    out.sort(key=lambda r: (r["building"], r["wall"], r["mid"], r["L"]))
    ctx.write_json("openings.json", out)
    review = sorted((r for r in out if r["state"] == "unsure"), key=lambda r: -r["L"] * r["H"])
    ctx.write_json("review.json", [{k: r[k] for k in ("building", "wall", "L", "H", "mid", "sure", "tree")} for r in review])
    n = {s: sum(r["state"] == s for r in out) for s in ("read", "unsure", "blank", "hidden")}
    ctx.log(", ".join(f"{v} {k}" for k, v in n.items()))
    return {"on": True, "walls": len(out), **n, "openings": sum(len(r["boxes"]) for r in out if r["state"] == "read")}
