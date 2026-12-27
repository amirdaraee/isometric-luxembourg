"""Street life: the terraces of the cafés and the awnings of the shops (specs/art-style.md, Street life).

The owner, 24 Dec 2026, on the map's art style: awnings and richer streets. What is known decides where:

  a terrace   stands at a place OSM maps as eating or drinking with seats outside (outdoor_seating other than no):
              tables under parasols in rows before the front it is nearest to, as near the front as they fit, never
              more than `most` of them. It stands from April to October (the viewer's part).
  an awning   hangs over a shop front the photo survey found (the facade's shopfronts), where OSM has a shop or a
              place to eat within `shop_m` of it; over `share` of those, by a hash of the front.

What is not known, and is drawn by rule: how many tables, the parasols' and the awnings' colours, and which of the
shops have an awning. A terrace keeps off the carriageways, the buildings, the trees, the monuments and the ground
the events' objects use (events.refusal, as everything that stands on the map). The objects are models
(v2/layers/models.py), always on the map with a switch of their own (street); they are no part of the tiles.
"""
from __future__ import annotations

import hashlib
import math

import numpy as np
import shapely

from v2.data.geo import lonlat_to_en
from v2.layers.events import outline, refusal

EATS = {"cafe", "restaurant", "bar", "pub", "ice_cream", "fast_food", "biergarten", "food_court"}
SWEET = {"pastry", "bakery", "confectionery", "chocolate", "coffee", "deli", "ice_cream", "wine"}
TABLE, AWNING = "terrace_table", "awning"


def pick(key, n):
    """A number from 0 to n - 1 that is the same in every build for the same key."""
    return int(hashlib.sha256(key.encode()).hexdigest()[:8], 16) % n


def known(elements, area, margin=15.0):
    """The shops and the places to eat of the area: [{id, name, e, n, eats, terrace}], a place mapped twice once."""
    rows = []
    for el in elements:
        t = el.get("tags", {})
        eats = t.get("amenity") in EATS or t.get("shop") in SWEET
        if not eats and t.get("shop") in (None, "no", "vacant"):
            continue
        at = el if "lat" in el else el.get("center")
        if at:
            rows.append((el, t, eats, at))
    if not rows:
        return []
    e, n = lonlat_to_en(np.array([r[3]["lon"] for r in rows]), np.array([r[3]["lat"] for r in rows]))
    near = area.buffer(margin)
    out, seen = [], set()
    for (el, t, eats, _), x, y in zip(rows, e, n):
        name = t.get("name", "")
        key = "".join(c for c in name.lower() if c.isalnum()) or str(el["id"])
        if key in seen or not near.contains(shapely.Point(x, y)):
            continue
        seen.add(key)
        out.append({"id": f"{el['type']}/{el['id']}", "name": name, "e": float(x), "n": float(y), "eats": eats,
                    "terrace": eats and t.get("outdoor_seating", "no") != "no"})
    return sorted(out, key=lambda p: p["id"])


def fronts(walls):
    """The walls with a way in or a shop window on the ground floor: (line, unit normal, wall)."""
    out = []
    for w in walls:
        if w.get("worship") or not (w["doors"] or w["shopfronts"]):
            continue
        (e0, n0, _), (e1, n1, _) = w["base"]
        out.append((shapely.LineString([(e0, n0), (e1, n1)]), w["normal"][:2], w))
    return out


def terraces(places, F, P, boxes, can):
    """The tables: ([kind, e, n, z, face, scale, colour], {place id: how many}). can(outline, taken) -> (why not or None, heights)."""
    rows, count, taken = [], {}, []
    for p in (q for q in places if q["terrace"]):
        here = shapely.Point(p["e"], p["n"])
        near = sorted(((ln.distance(here), i) for i, (ln, _, _) in enumerate(F)))[:P["fronts_tried"]]
        best = []
        for d, i in near:
            if d > P["front_m"]:
                break
            ln, (nx, ny), _ = F[i]
            q = ln.interpolate(ln.project(here))
            face = math.degrees(math.atan2(ny, nx))
            for off in P["off_m"]:
                got, mine = [], []
                for r in range(P["rows"]):
                    for c in range(-(P["cols"] // 2), P["cols"] // 2 + 1):
                        x = q.x + nx * (off + r * P["pitch_m"]) - ny * c * P["pitch_m"]
                        y = q.y + ny * (off + r * P["pitch_m"]) + nx * c * P["pitch_m"]
                        g = outline(boxes[TABLE], x, y, face, 1.0)
                        why, z = can(g, taken + mine)
                        if why is None:
                            got.append([TABLE, x, y, float(z.max()), face, 1.0, p["id"]])
                            mine.append(g.buffer(-0.3))
                if len(got) > len(best[0]) if best else got:
                    best = (got, mine)
                if best and len(best[0]) >= P["enough"]:
                    break
            if best and len(best[0]) >= P["enough"]:
                break
        if best:
            rows += best[0][:P["most"]]
            taken += best[1][:P["most"]]
        count[p["id"]] = min(len(best[0]), P["most"]) if best else 0
    return rows, count


def awnings(places, F, P):
    """The awnings: metre-wide pieces side by side over a shop front, [kind, e, n, z, face, scale, front's id]."""
    if not places:
        return []
    tree = shapely.STRtree([shapely.Point(p["e"], p["n"]) for p in places])
    rows = []
    for ln, (nx, ny), w in F:
        (e0, n0, z0), (e1, n1, _) = w["base"]
        L = max(math.hypot(e1 - e0, n1 - n0), 1e-6)
        ux, uy = (e1 - e0) / L, (n1 - n0) / L
        for k, s in enumerate(w["shopfronts"]):
            u0, v0, u1, v1 = (float(v) for v in s[:4])
            wide, key = u1 - u0, f"{w['wall']}/{k}"
            if "survey" not in s[4:] or wide < P["least_wide_m"] or not P["top_m"][0] <= v1 <= P["top_m"][1]:
                continue
            mid = shapely.Point(e0 + ux * (u0 + u1) / 2, n0 + uy * (u0 + u1) / 2)
            if not len(tree.query(mid, predicate="dwithin", distance=P["shop_m"])) or pick(key, 1000) >= P["share"] * 1000:
                continue
            n = max(int(round(wide)), 1)
            for i in range(n):
                u = (u0 + u1) / 2 + (i - (n - 1) / 2) * 1.0
                rows.append([AWNING, e0 + ux * u + nx * 0.05, n0 + uy * u + ny * 0.05, z0 + v1 - P["drop_m"], math.degrees(math.atan2(ny, nx)), 1.0, key])
    return rows


def build(elements, walls, edges, area, boxes, index, colours, tree, trunks, water, ground, stands, keep, P):
    """The street life of an area for events.json: {"terraces": rows, "awnings": rows, "places": ..., "left_out": n}.
    A row is an object's as the viewer takes it: [model, e, n, z, face (rad), colour, scale]. keep: outlines
    nothing may stand on (the monuments, the events' objects)."""
    places, F = known(elements, area), fronts(walls)
    roads = [shapely.LineString(e["en"]).buffer(float(e["width"]) / 2 + P["road_clear_m"]) for e in edges
             if e["mode"] not in ("path", "steps", "elevator") and e["cls"] not in P["walked"]]
    shut = shapely.union_all(roads + list(keep)) if roads or keep else None

    def can(g, taken):
        if shut is not None and g.intersects(shut):
            return "on a carriageway, a monument or an event's ground", None
        return refusal(g, tree, trunks, water, area, [], taken, ground, stands)

    T, count = terraces(places, F, P, boxes, can)
    A = [r for r in awnings(places, F, P) if area.contains(shapely.Point(r[1], r[2]))]

    def row(r):
        return [index[r[0]], round(r[1], 2), round(r[2], 2), round(r[3], 2), round(math.radians(r[4]), 4), pick(r[6], colours[r[0]]), r[5]]
    return {"terraces": [row(r) for r in T], "awnings": [row(r) for r in A],
            "places": [{"id": p["id"], "name": p["name"], "tables": count[p["id"]]} for p in places if p["terrace"]]}
