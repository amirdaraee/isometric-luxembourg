"""The trees (spec: v2/docs/specs/three-viewer.md rule 7): every leaf tuft an ellipsoid with its own two tones
(ArtA.crown_rgb's, up to where the tone depends on the point), every trunk, bough and foot as triangles."""
from __future__ import annotations

import numpy as np

from v2.layers import tree_forms
from v2.layers.art_a import CROWN_SKY
from v2.layers.common import CLASS, pal
from v2.layers.detail import ihash
from v2.layers.render import SPECIES_LEAN
from v2.three.world import BLOCK_M, L, colour_of

TUFT = np.dtype([("c", "<f4", 3), ("r", "<f4"), ("b", "<f4"), ("light", "u1", 4), ("dark", "u1", 4), ("id", "<u2", 2)])


def tones(g):
    """Each tree's light and dark (Renderer.trees)."""
    F = tree_forms.table()
    typ, sp, key = g["type"], g["species"], g["key"]
    lean = ihash(key, 32)[:, None]
    broad = np.isin(typ, (0, 3))[:, None]
    ref = pal("trees", "summer_light")
    warm, cool = pal("trees", "summer_light_warm") / ref, pal("trees", "summer_light_cool") / ref
    turn = np.where(lean < 0.5, 1 + (warm - 1) * (1 - 2 * lean), 1 + (cool - 1) * (2 * lean - 1))
    return F["light"][sp] * np.where(broad, 1 + (turn - 1) * SPECIES_LEAN, 1.0), F["dark"][sp]


def tufts(g):
    """The ellipsoids of a tree geometry as TUFT rows (centres in LUREF metres)."""
    light, dark = tones(g)
    t, n = g["tree"], len(g["tree"])
    light, dark = light[t], dark[t]
    mix = (0.85 + 0.15 * ihash(t, 31))[:, None]
    c = (dark * (1 - mix) + light * mix) * (1 + (ihash(g["group"], 33) - 0.5) * 0.22)[:, None]
    c *= (1 + (ihash(np.arange(n), 34) - 0.5) * 0.1)[:, None]
    sky = g["sky"]
    k = (CROWN_SKY[0] * (1 - sky) ** CROWN_SKY[1])[:, None]
    c = c * (1 + CROWN_SKY[2] * (sky - 0.5))[:, None] * (1 - k) + dark * k * 0.5
    v = np.zeros(n, TUFT)
    v["r"], v["b"] = g["r"], g["b"]
    v["light"][:, :3], v["light"][:, 3] = np.clip(np.round(c), 0, 255), g["kind"]
    v["dark"][:, :3], v["dark"][:, 3] = np.clip(np.round(dark), 0, 255), 1 + g["type"][t]
    v["id"][:, 0], v["id"][:, 1] = np.arange(n) % 65521 + 1, g["group"] % 251 + 1
    return v


def build(R, g, pieces):
    """The tufts by block, {block: TUFT rows about the block's corner}; the wood goes into `pieces`."""
    e, n = g["wood"][0], g["wood"][1]
    M = R._trunks(g["wood"], np.arange(len(e)))
    if len(M["T"]):
        m = len(M["T"])
        col = np.array([colour_of(c) for c in M["col_keys"]])[M["col"]]
        meta = np.column_stack([np.full(m, L["trees"]), np.full(m, 8), np.full(m, CLASS["trunk"]), np.zeros(m, int)])
        pieces.put(M["V"], M["T"], col, 0, meta, ext=np.column_stack([M["obj"], np.zeros(m)]),
                   by=np.column_stack([e, n])[M["obj"]])
    v, C = tufts(g), g["C"]
    ij = np.floor(np.column_stack([e, n])[g["tree"]] / BLOCK_M).astype(int)
    out = {}
    for b in np.unique(ij, axis=0) if len(ij) else []:
        r = np.flatnonzero((ij == b).all(1))
        q = v[r]
        q["c"] = C[r] - np.array([b[0] * BLOCK_M, b[1] * BLOCK_M, 0.0])
        out[(int(b[0]), int(b[1]))] = q
    return out
