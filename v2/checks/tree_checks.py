"""Checks of the leafless trees' tiles (layer 7 from mid November to the end of March; v2/layers/bare.py). Spec:
v2/docs/specs/layer-07-trees.md, "Bare trees"."""
from __future__ import annotations

import json

import numpy as np

from v2.checks.framework import Report
from v2.layers.common import read_tile


def check_bare(ctx):
    rep = Report("bare_trees")
    out = {}
    for name in ("trees", "trees_bare"):
        folder = ctx.dep(f"layer_{name}") / "tiles"
        idx = json.loads((folder / "index.json").read_text())["tiles"]["0"]
        crowns = np.zeros(8, np.int64)
        wood, tiles = 0, 0
        for tile, dm in sorted(idx.items()):
            t = read_tile(folder / "0", tile, dm, z=0)
            k = t["k"][np.isfinite(t["depth"])]
            for c in range(1, 5):
                crowns[c] += int((k == c).sum())
            wood += int((k == 8).sum())
            tiles += 1
        out[name] = {"tiles": tiles, "crown_px": crowns[1:5].tolist(), "wood_px": wood}
    full, bare = out["trees"], out["trees_bare"]
    # a crown's class is 1 + the survey's type: 1 and 2 broadleaved (green, red), 3 a conifer, 4 other
    rep.at_most("TB1", "pixels of a broadleaved tree's crown in the leafless tiles", bare["crown_px"][0] + bare["crown_px"][1] + bare["crown_px"][3], 0)
    rep.at_least("TB2", "pixels of trunk and bough in the leafless tiles, against the trunks' in the tiles in leaf (boughs show)",
                 round(bare["wood_px"] / max(full["wood_px"], 1), 2), 1.5)
    rep.at_least("TB3", "conifers keep their needles: their crown pixels in the leafless tiles against those in leaf",
                 round(bare["crown_px"][2] / max(full["crown_px"][2], 1), 3), 0.9)
    rep.info("TB0", "tiles; crown pixels by class (green, red, conifer, other); trunk and bough pixels", out)
    return rep.result()
