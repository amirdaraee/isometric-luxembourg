"""The guard rails on what is read off the photos (spec: v2/docs/specs/front-reader.md, "Guard rails")."""
from __future__ import annotations

import hashlib
import json

from shapely.geometry import Polygon, box

from v2.checks.framework import Report
from v2.data.scene import drawn
from v2.data.scene import front_reader as fr

OPEN = ("window", "arch", "segment", "band")


def clashes(w):
    """The wall's drawn openings that leave its outline (a gable's rises over the eave) or lie on one another. A row with
    an "out" is on a part that stands before or behind the wall, a dormer's front: its own height counts, not the wall's."""
    rows = [x for x in w.get("drawn", []) if x["kind"] in OPEN]
    d = [x["r"] for x in rows]
    wall = Polygon(w["outline"]).convex_hull.buffer(0.1)    # the hull: a lower part built against the wall notches its foot
    out = [r for r in d if r[0] < 0 or r[2] > w["length"] or r[1] < 0 or r[2] <= r[0] or r[3] <= r[1]]
    out += [x["r"] for x in rows if "out" not in x and not wall.contains(box(*x["r"]))]
    return out + [a for i, a in enumerate(d) for b in d[:i] if fr.iou(a, b) > 0.05]


def check_openings(ctx):
    r = Report("openings")
    if ctx.area not in ctx.params["photo_paint"]["areas"]:
        r.info("O0", "the area is not painted from its photos", ctx.area)
        return r.result()
    lim, card = ctx.params["openings"]["check"], fr.card()
    recs = json.loads((ctx.dep("scene_openings") / "openings.json").read_text())
    walls = json.loads((ctx.dep("scene_facades") / "facades.json").read_text())["walls"]
    r.add("O1", "the reader's card is of these weights", card.get("sha256") == hashlib.sha256(fr.WEIGHTS.read_bytes()).hexdigest())
    r.at_least("O2", "of the openings it draws, the share that are there (buildings it was not taught)", card["accepted"]["right"], lim["right"])
    r.at_least("O3", "of the openings there, the share it finds on the fronts it draws (same)", card["accepted"]["found"], lim["found"])

    at = {}
    for x in recs:
        at.setdefault((x["building"], x["wall"], round(x["L"], 1)), []).append(x)
    known, pieces = drawn.survey(), {}
    for k in known:
        pieces.setdefault(k.split("#")[0], []).append(k)
    p, lost, seen, bad, agree, apart = ctx.params["openings"], [], 0, [], [0, 0, 0], []
    count = {"survey": 0, "read": 0, "unsure": 0, "blank": 0, "hidden": 0}
    for w in walls:
        if w.get("dormer") or w.get("worship") or w.get("landmark") or w.get("merged") or "drawn" not in w:
            continue
        if clashes(w):
            bad.append([w["wall"], w["building"]])
        if w["length"] < p["least_len_m"] + 0.1 or w["height"] < p["least_height_m"] + 0.1 or w.get("party"):
            continue
        seen += 1
        key = next((k for k in pieces.get(w["wall"], []) if drawn.fits(known[k], w)), None)
        x = at.get((w["building"], w["wall"], round(w["length"], 1)))
        if key:
            count["survey"] += 1
            if x and len(x) == 1 and x[0]["state"] == "read":
                truth = [(o["r"], o["kind"] == "band") for o in w["drawn"] if o["kind"] in OPEN]
                s = fr.score(truth, x[0]["boxes"])
                agree = [a + b for a, b in zip(agree, s)]
                if s[0] < 0.6 * s[1]:
                    apart.append([known[key]["name"], s])
        elif x:
            count[x[0]["state"]] += 1
        else:
            lost.append([w["wall"], round(w["length"], 1), round(w["height"], 1)])
    r.at_least("O4", "where the reader is sure of a surveyed wall, the share of the survey's openings it finds", round(agree[0] / max(agree[1], 1), 3),
               lim["survey_agrees"], apart)
    r.at_most("O5", "walls with an opening off the wall or on another", len(bad), 0, bad)
    r.info("O6", "walls by how their openings are known", count)
    r.info("O7", "walls without a usable photo", [len(lost), seen, lost[:5]])
    r.info("O8", "of the walls looked at and not surveyed, the share read; the share where nothing was found (blank, or a photo of something else)",
           [round(count[k] / max(sum(count[j] for j in ("read", "blank", "unsure")), 1), 3) for k in ("read", "blank")])
    kinds, mixed = {}, []
    for w in walls:
        if w.get("landmark") or w.get("worship"):
            continue
        d = [x for x in w.get("drawn", []) if x["kind"] in OPEN]
        for x in d:
            kinds[x.get("guess", "known")] = kinds.get(x.get("guess", "known"), 0) + 1
        if len({"guess" in x for x in d}) > 1:
            mixed.append([w["wall"], w["building"]])
    r.at_most("O9", "walls with guessed windows among known ones", len(mixed), 0, mixed)
    r.info("O10", "windows by what they go by: known (surveyed or read), or a guess from the reader, the house, the rule", kinds)
    return r.result()
