"""Layer 13, construction sites: what stands on a site the map knows (specs/layer-13-events.md, Construction sites).

The owner, 1 Dec 2026: "construction sites and work, can we add that?". OSM maps a site as an area
(landuse=construction) and says what is being built (construction=*). Nothing says what stands on it, so every site
is drawn by one rule (params works):

  a fence          panels of site fence along its outline, one every panel_m;
  a cabin          one site cabin, on sites of cabin_min_m2 or more;
  an excavator     one, on sites of machine_min_m2 or more;
  a heap of earth  and a stack of pallets, one each on sites of machine_min_m2 or more;
  a tower crane    one, on sites of crane_min_m2 or more where a building is being built (construction is one of
                   crane_for, or not given).

What stands inside is put on the points of a grid of grid_m inside the outline (inset_m from it), tried in an order
that is a hash of the site's id, where it can stand by the rules an event's objects stand by (events.refusal): off
the buildings, the trunks and the water, on level ground, clear of one another. A piece with no place is left out
and counted. The objects are models (v2/layers/models.py), always on the map; they are no part of the tiles.
"""
from __future__ import annotations

import math

import numpy as np
import shapely

from v2.data.geo import lonlat_to_en
from v2.layers import detail
from v2.layers.events import outline, refusal


# what a piece stands on, where that is less than its model's whole box (a crane's jib hangs over what is round it)
FOOT = {"tower_crane": [[-2.0, -2.0, 0.0], [2.0, 2.0, 0.0]]}


def foot(kind, boxes):
    return FOOT.get(kind, boxes[kind])


def sites(elements, area):
    """The construction sites of the area: OSM's closed ways with landuse=construction whose middle lies in it."""
    out = []
    for el in elements:
        tg = el.get("tags", {})
        g = el.get("geometry") or []
        if el.get("type") != "way" or tg.get("landuse") != "construction" or len(g) < 4:
            continue
        e, n = lonlat_to_en(np.array([q["lon"] for q in g]), np.array([q["lat"] for q in g]))
        poly = shapely.Polygon(np.column_stack([e, n]))
        if not poly.is_valid:
            poly = poly.buffer(0)
        if poly.is_empty or poly.geom_type != "Polygon" or not area.contains(poly.representative_point()):
            continue
        out.append({"id": f"way/{el['id']}", "osm": int(el["id"]), "name": tg.get("name", ""), "what": tg.get("construction", ""), "poly": poly})
    return sorted(out, key=lambda s: s["osm"])


def fence(poly, p):
    """Where the fence's panels stand: (e, n, face in degrees), one every panel_m along the outline, each along its
    stretch of it."""
    ring = poly.exterior
    n = max(int(round(ring.length / p["panel_m"])), 3)
    step = ring.length / n
    out = []
    for i in range(n):
        a, b = ring.interpolate(i * step), ring.interpolate((i + 1) * step)
        out.append(stored((a.x + b.x) / 2, (a.y + b.y) / 2, math.degrees(math.atan2(b.y - a.y, b.x - a.x)) - 90.0))
    return out


def stored(e, n, face):
    """A place and a facing as the release keeps them (centimetres, a ten-thousandth of a radian): a piece is tested
    where it will be drawn, so the check, which reads the release, finds what the build found."""
    return round(float(e), 2), round(float(n), 2), math.degrees(round(math.radians(face), 4))


def inside(site, p):
    """The pieces a site of its size and kind has, largest first."""
    a = site["poly"].area
    kinds = []
    if a >= p["crane_min_m2"] and (site["what"] in p["crane_for"] or not site["what"]):
        kinds.append("tower_crane")
    if a >= p["cabin_min_m2"]:
        kinds.append("site_cabin")
    if a >= p["machine_min_m2"]:
        kinds += ["excavator", "earth_heap", "pallets"]
    return kinds


def place(site, boxes, blockers, trunks, water, area, ground, stands, p):
    """A site's objects that can stand: rows [kind, e, n, z, face (degrees), scale], and the pieces left out by
    reason."""
    poly, kept, why, taken = site["poly"], [], {}, []
    for e, n, face in fence(poly, p):
        g = outline(boxes["site_fence"], e, n, face, 1.0)
        r, z = refusal(g, blockers, trunks, water, area, [], [], ground, stands)
        if r is None:
            kept.append(["site_fence", e, n, float(z.max()), face, 1.0])
        else:
            why[f"fence: {r}"] = why.get(f"fence: {r}", 0) + 1
    room = poly.buffer(-p["inset_m"])
    if not room.is_empty:
        x0, y0, x1, y1 = room.bounds
        xs, ys = np.meshgrid(np.arange(x0, x1 + 0.01, p["grid_m"]), np.arange(y0, y1 + 0.01, p["grid_m"]))
        xs, ys = xs.ravel(), ys.ravel()
        ok = shapely.contains_xy(room, xs, ys)
        xs, ys = xs[ok], ys[ok]
        order = np.argsort(detail.ihash(np.full(len(xs), site["osm"] % 2 ** 31, np.int64), np.arange(len(xs))))
        for k, kind in enumerate(inside(site, p)):
            first = None
            face = 90.0 * int(detail.ihash(np.array([site["osm"] % 2 ** 31]), np.array([k]))[0] * 4)
            for i in order:
                xs[i], ys[i], face = stored(xs[i], ys[i], face)
                g = outline(foot(kind, boxes), float(xs[i]), float(ys[i]), face, 1.0)
                if not room.contains(g):
                    first = first or "no room inside the fence"
                    continue
                r, z = refusal(g, blockers, trunks, water, area, [], taken, ground, stands)
                if r is None:
                    kept.append([kind, float(xs[i]), float(ys[i]), float(z.max()), face, 1.0])
                    taken.append(g)
                    break
                first = first or r
            else:
                why[f"{kind}: {first or 'no room inside the fence'}"] = why.get(f"{kind}: {first or 'no room inside the fence'}", 0) + 1
    return kept, why


def build(elements, area, boxes, index, blockers, trunks, water, ground, stands, p):
    """Every site's objects as the release's rows [model, e, n, z, heading (radians), colour (-1), scale], the
    sites' list, and what was left out."""
    rows, listed, left = [], [], {}
    for s in sites(elements, area):
        kept, why = place(s, boxes, blockers, trunks, water, area, ground, stands, p)
        for k, v in why.items():
            left[k] = left.get(k, 0) + v
        c = s["poly"].representative_point()
        by = {}
        for kind, *_ in kept:
            by[kind] = by.get(kind, 0) + 1
        listed.append({"id": s["id"], "name": s["name"], "what": s["what"], "e": round(c.x, 1), "n": round(c.y, 1),
                       "area_m2": round(s["poly"].area), "outline": [[round(x, 2), round(y, 2)] for x, y in s["poly"].exterior.coords],
                       "objects": by})
        rows += [[index[kind], round(e, 2), round(n, 2), round(z, 2), round(math.radians(face), 4), -1, scale]
                 for kind, e, n, z, face, scale in kept]
    return rows, listed, left
