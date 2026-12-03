"""Layer 13, monuments: the statues, memorials and obelisks that stand the year round (spec layer-13-events.md,
"Monuments").

The owner, 3 Dec 2026: "the golden lady is missing", "the statues in luxembourg city are missing". OSM maps them
(fetch_osm_monuments): a place, a kind, often a name. Nothing says what one looks like, so each is drawn by its
kind, one rule:

  a statue          (memorial=statue, artwork_type=statue or bust)                  a plinth and a figure
  a sculpture       (any other work of art that stands: artwork_type=sculpture, or none)   a form on a low base
  an obelisk        (memorial=obelisk, man_made=obelisk)                             an obelisk
  a memorial        (any other memorial or monument: a war memorial, a stone)        a slab of stone on a base

and those that have a model of their own, drawn from photographs of them, are named in
v2/data/structures/monuments.json (the Gëlle Fra, William II on his horse, Grand Duchess Charlotte, Dicks and Lentz,
the Hämmelsmarsch, the Renert, Melusina, the town hall's two lions). Not drawn: what hangs on a wall or lies in the ground (a plaque, a mural, a painting, a Stolperstein),
and an installation. Two entries of one monument (the same Wikidata item, or the same model within NEAR_M) are one.

A monument stands where the map has it, facing the map's eye unless the list says otherwise; one that would stand in
a building or in water, or outside the area, is left out and counted. They are models (v2/layers/models.py), always
on the map (the viewer's ?off=monuments takes them off), no part of the tiles.
"""
from __future__ import annotations

import json
import math

import numpy as np
import shapely

from v2.config import REPO
from v2.data.geo import lonlat_to_en
from v2.layers.events import outline, refusal

OWN = REPO / "v2/data/structures/monuments.json"
FLAT = {"memorial": {"plaque", "stolperstein", "ghost_bike"}, "artwork_type": {"mural", "painting", "graffiti", "installation", "relief", "mosaic", "street_art"}}
NEAR_M = 8.0                      # two entries of one model nearer than this are one monument
FACE = -45.0                      # towards the map's eye


def kind(tags, own):
    """The model a monument is drawn as, and what the list says of it ({} for most); None: not drawn."""
    o = own["by_wikidata"].get(tags.get("wikidata", "")) or own["by_name"].get(tags.get("name", ""))
    if o:
        return o["model"], o
    if tags.get("memorial") in FLAT["memorial"] or tags.get("artwork_type") in FLAT["artwork_type"]:
        return None, {}
    if tags.get("historic") not in ("memorial", "monument", "statue") and tags.get("tourism") != "artwork" and tags.get("man_made") != "obelisk":
        return None, {}
    if tags.get("memorial") == "obelisk" or tags.get("man_made") == "obelisk":
        return "obelisk", {}
    if tags.get("memorial") in ("statue", "bust") or tags.get("artwork_type") in ("statue", "bust") or tags.get("historic") == "statue":
        return "statue", {}
    if tags.get("tourism") == "artwork":
        return "sculpture", {}
    return "stele", {}


def listed(elements, area, own):
    """The area's monuments that are drawn: [{id, name, model, e, n, face, scale}], one for each, in OSM's order of
    ids; and how many entries were not for drawing, by reason."""
    out, skipped = [], {}
    for el in sorted(elements, key=lambda e: (e["type"], e["id"])):
        tg = el.get("tags", {})
        c = el.get("center") or el
        if "lon" not in c:
            continue
        e, n = (float(v[0]) for v in lonlat_to_en(np.array([c["lon"]]), np.array([c["lat"]])))
        if not area.contains(shapely.Point(e, n)):
            continue
        model, o = kind(tg, own)
        if model is None:
            skipped["flat, or no monument"] = skipped.get("flat, or no monument", 0) + 1
            continue
        same = [m for m in out if (tg.get("wikidata") and m["wikidata"] == tg.get("wikidata"))
                or (m["model"] == model and math.hypot(m["e"] - e, m["n"] - n) < NEAR_M)]
        if same:
            if o.get("name") or (tg.get("name") and not same[0]["name"]):
                same[0]["name"] = o.get("name") or tg["name"]
            skipped["a second entry of one monument"] = skipped.get("a second entry of one monument", 0) + 1
            continue
        out.append({"id": f"{el['type']}/{el['id']}", "name": o.get("name") or tg.get("name", ""), "wikidata": tg.get("wikidata", ""), "model": model,
                    "e": round(e, 2), "n": round(n, 2), "face": float(o.get("face", FACE)), "scale": float(o.get("scale", 1.0))})
    return out, skipped


def build(elements, area, boxes, index, blockers, water, ground, own=None):
    """The monuments' rows as the release keeps them [model, e, n, z, heading (radians), colour (-1), scale], their
    list (with `stands`: whether each is drawn), their outlines, and what was left out by reason."""
    own = own or json.loads(OWN.read_text())
    L, left = listed(elements, area, own)
    rows, shapes = [], []
    for m in L:
        g = outline(boxes[m["model"]], m["e"], m["n"], m["face"], m["scale"])
        r, z = refusal(g, blockers, np.zeros((0, 2)), water, area, [], [], ground, None)
        # a monument stands where it stands: on its middle's ground where the ground slopes, and on a bank where
        # only its edge is over the water (Melusina sits by the Alzette)
        if r == "on a slope" or (r == "in water" and not water.contains(shapely.Point(m["e"], m["n"]))):
            r, z = None, np.asarray(ground(np.array([m["e"]]), np.array([m["n"]])), float)
        m["stands"] = r is None and bool(np.isfinite(z).all())
        if not m["stands"]:
            left[r or "no ground"] = left.get(r or "no ground", 0) + 1
            continue
        m["z"] = round(float(np.max(z)), 2)
        rows.append([index[m["model"]], m["e"], m["n"], m["z"], round(math.radians(m["face"]), 4), -1, m["scale"]])
        shapes.append(g)
    return rows, L, shapes, left
