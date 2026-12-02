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

The city's road works and digs (the owner, 2 Dec 2026; v2/data/fetch/city_works.py; params works.road). The city's
list gives a work's outline over its streets and a dig's address. It does not say where on a street the work is, nor
which lanes stay open, so again one rule:

  a closed stretch  a stretch of street (an edge of the graph) is closed for a work when most of it lies in the
                    work's outline, it lies on the ground, it is no main road, no line of the timetable runs on it
                    and no rail lies along it. No vehicle drives it (its access flags are 0: closed());
  barriers          a row across each end of a closed stretch that meets a street still open;
  machines          along the closed stretches, one excavator, heap of earth and pallets for every set_every_m of
                    them, each piece along its street, clear of every way that stays open;
  a dig             one pen of barriers at its address, on the nearest place where it can stand.

A work none of whose streets is closed (a main road's) is listed and not drawn: the list does not say where on the
road it is. Only what is in progress on the list's day is taken; it stands on every date, as the sites do.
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


def release_rows(kept, index):
    """Rows [kind, e, n, z, face (degrees), scale] as the release keeps them: [model, e, n, z, heading (radians),
    colour (-1), scale]."""
    return [[index[kind], round(e, 2), round(n, 2), round(z, 2), round(math.radians(face), 4), -1, scale] for kind, e, n, z, face, scale in kept]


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


# ---- the city's road works and digs ---------------------------------------------------------------------------------

RAIL = ("rail", "tram", "funicular")


def city(doc, area):
    """The city's works and digs in progress on its list's day that touch the area: (works, digs), a work with its
    outline as `poly`."""
    day = doc["snapshot"]
    now = lambda x: (x.get("from") or "0000") <= day <= (x.get("to") or "9999")  # noqa: E731
    W = []
    for w in doc["works"]:
        if not now(w):
            continue
        rings = [shapely.LinearRing(r) for r in w["rings"]]
        solid = shapely.union_all([shapely.Polygon(r).buffer(0) for r in rings if not r.is_ccw])       # the service's holes turn the other way
        holes = [shapely.Polygon(r).buffer(0) for r in rings if r.is_ccw]
        poly = solid.difference(shapely.union_all(holes)) if holes and not solid.is_empty else (solid if not solid.is_empty else shapely.union_all(holes))
        if not poly.is_empty and poly.intersects(area):
            W.append({**{k: v for k, v in w.items() if k != "rings"}, "poly": poly})
    D = [d for d in doc["digs"] if now(d) and area.contains(shapely.Point(d["e"], d["n"]))]
    return W, D


def closed(edges, W, lines, p):
    """The stretches closed for works: {edge id: work id} (the module's note says which). lines: the ids of the
    edges a line of the timetable runs on."""
    rails = [shapely.LineString(e["en"]) for e in edges if e["mode"] in RAIL]
    rtree = shapely.STRtree(rails) if rails else None
    out = {}
    for e in edges:
        if e["mode"] != "road" or e["structure"] != "ground" or e.get("cls") in p["open_classes"] or e["id"] in lines:
            continue
        ln = shapely.LineString(e["en"])
        for w in W:
            if ln.intersection(w["poly"]).length < p["inside_share"] * ln.length:
                continue
            if rtree is not None and len(rtree.query(ln, predicate="dwithin", distance=p["rail_m"])):
                continue
            out[e["id"]] = w["id"]
            break
    return out


def _at(en, s):
    """The point at distance s along a line, and the way the line runs there (degrees)."""
    en = np.asarray(en, float)
    d = np.hypot(*np.diff(en, axis=0).T)
    cum = np.r_[0.0, np.cumsum(d)]
    s = float(min(max(s, 0.0), cum[-1]))
    i = int(min(np.searchsorted(cum, s, side="right") - 1, len(d) - 1))
    t = (s - cum[i]) / d[i] if d[i] > 0 else 0.0
    q = en[i] + (en[i + 1] - en[i]) * t
    return float(q[0]), float(q[1]), math.degrees(math.atan2(en[i + 1][1] - en[i][1], en[i + 1][0] - en[i][0]))


def roads(edges, W, D, lines, boxes, blockers, trunks, water, area, ground, stands, p):
    """What stands for the city's works and digs: rows [kind, e, n, z, face (degrees), scale], the works' and the
    digs' lists, the pieces left out by reason, and the stretches closed {edge id: work id}. A street is closed
    only where it can be seen to be: a stretch with an end that meets an open street inside the area and can hold
    no barrier there is opened again, and the rest is laid out anew."""
    shut = closed(edges, W, lines, p["road"])
    while True:
        rows, works_, digs_, left = _roads(edges, W, D, shut, boxes, blockers, trunks, water, area, ground, stands, p)
        bare = {b[0] for w in works_ for b in w["ends_bare"] if b[2] != "outside the area"}
        if not bare:
            return rows, works_, digs_, left, shut
        for i in bare:
            del shut[i]


def _roads(edges, W, D, shut, boxes, blockers, trunks, water, area, ground, stands, p):
    """roads() for a given set of closed stretches."""
    R = p["road"]
    road = [e for e in edges if e["mode"] == "road"]
    by_id = {e["id"]: e for e in road}
    at_node = {}
    for e in road:
        for nd in (e["a"], e["b"]):
            at_node.setdefault(nd, []).append(e["id"])
    # every way that stays open, with half its width: nothing of a work stands on it or within clear_m of it
    open_ = [(shapely.LineString(e["en"]), float(e["width"]) / 2) for e in edges if (e["mode"] == "road" and e["id"] not in shut) or e["mode"] in RAIL]
    otree = shapely.STRtree([g for g, _ in open_]) if open_ else None
    reach = max([h for _, h in open_], default=0.0) + R["clear_m"]

    def on_open(g):
        if otree is None:
            return False
        return any(g.distance(open_[i][0]) < open_[i][1] + R["clear_m"] for i in otree.query(g, predicate="dwithin", distance=reach))

    def stand(kind, e, n, face, scale, taken, apart=True):
        e, n, face = stored(e, n, face)
        g = outline(foot(kind, boxes), e, n, face, scale)
        if on_open(g):
            return "on a way that stays open", None, None
        r, z = refusal(g, blockers, trunks, water, area, [], taken if apart else [], ground, stands)
        return r, (None if r else [kind, e, n, float(z.max()), face, scale]), g

    rows, left, works_, digs_ = [], {}, [], []
    miss = lambda k: left.__setitem__(k, left.get(k, 0) + 1)  # noqa: E731
    for w in W:
        mine = [e for e in road if shut.get(e["id"]) == w["id"]]
        covered = sum(shapely.LineString(e["en"]).intersection(w["poly"]).length for e in road)
        kept, taken, ends, bare = [], [], 0, []
        # a row of barriers across each end that meets a street still open
        for e in mine:
            for nd, back in ((e["a"], False), (e["b"], True)):
                if not any(i not in shut for i in at_node[nd] if i != e["id"]):
                    continue
                ends += 1
                # in from the junction: clear of the widest street still open there and barrier_in_m more; where the
                # streets meet at a sharp angle further in, as far as the first place the whole row stands (failing
                # that, the first where any of it does), within barrier_try_m
                half = max(float(by_id[i]["width"]) / 2 for i in at_node[nd] if i != e["id"] and i not in shut)
                s0 = half + R["clear_m"] + R["barrier_in_m"]
                wide = boxes["road_barrier"][1][1] - boxes["road_barrier"][0][1]
                n = max(int(round(float(e["width"]) / wide)), 1)
                best, why = None, None
                for s in np.arange(min(s0, e["length"] / 2), min(s0 + R["barrier_try_m"], e["length"] - 0.5) + 0.01, 1.0):
                    x, y, way = _at(e["en"], e["length"] - s if back else s)
                    a = math.radians(way + 90.0)
                    row_, why_ = [], []
                    for k in range(n):
                        off = (k - (n - 1) / 2) * wide
                        r, row, g = stand("road_barrier", x + off * math.cos(a), y + off * math.sin(a), way, 1.0, [], apart=False)
                        if r is None:
                            row_.append((row, g))
                        else:
                            why_.append(r)
                    if best is None or len(row_) > len(best):
                        best, why = row_, why_
                    if len(best) == n:
                        break
                for row, g in best or []:
                    kept.append(row)
                    taken.append(g)
                for r in (why if best is not None else ["no room"]):
                    miss(f"barrier: {r}")
                if not best:
                    bare.append([e["id"], nd, (why or ["no room"])[0]])
        # along the closed stretches: a set of pieces for every set_every_m of them
        if mine:
            cand = [(e, s) for e in mine for s in np.arange(1.0, e["length"], p["grid_m"])]
            seed = int.from_bytes(w["id"].encode()[:8].ljust(8, b"0"), "little") % 2 ** 31
            order = np.argsort(detail.ihash(np.full(len(cand), seed, np.int64), np.arange(len(cand)))) if cand else []
            length = sum(e["length"] for e in mine)
            for i in range(max(int(round(length / R["set_every_m"])), 1)):
                for k, kind in enumerate(R["set"]):
                    first = None
                    turn = 180.0 * int(detail.ihash(np.array([seed]), np.array([i * 16 + k]))[0] * 2)
                    for j in order:
                        e, s = cand[j]
                        x, y, way = _at(e["en"], s)
                        r, row, g = stand(kind, x, y, way + turn, R["heap_scale"] if kind == "earth_heap" else 1.0, taken)
                        if r is None:
                            kept.append(row)
                            taken.append(g)
                            break
                        first = first or r
                    else:
                        miss(f"{kind}: {first or 'no closed street to stand on'}")
        rows += kept
        by = {}
        for kind, *_ in kept:
            by[kind] = by.get(kind, 0) + 1
        c = w["poly"].intersection(area).representative_point()
        works_.append({"id": w["id"], "what": w["what"], "by": w["by"], "streets": w["streets"], "from": w["from"], "to": w["to"],
                       "e": round(c.x, 1), "n": round(c.y, 1), "streets_m": round(covered), "closed_m": round(sum(e["length"] for e in mine)),
                       "closed": sorted(e["id"] for e in mine), "ends": ends, "ends_bare": bare, "objects": by})
    # a dig: one pen at its address, along the nearest street, on the nearest place where it can stand
    lines_ = [shapely.LineString(e["en"]) for e in edges if e["mode"] in ("road", "path")]
    ltree = shapely.STRtree(lines_) if lines_ else None
    taken = [outline(foot(r[0], boxes), r[1], r[2], r[4], r[5]) for r in rows]
    k = int(R["dig_reach_m"] // 2)
    ring = sorted([(i * 2.0, j * 2.0) for i in range(-k, k + 1) for j in range(-k, k + 1) if math.hypot(i, j) * 2.0 <= R["dig_reach_m"]],
                  key=lambda d: (math.hypot(*d), d))
    for d in D:
        way = 0.0
        if ltree is not None:
            pt = shapely.Point(d["e"], d["n"])
            ln = lines_[int(ltree.nearest(pt))]
            way = _at(np.array(ln.coords), ln.project(pt))[2]
        first, row = None, None
        for de, dn in ring:
            r, row, g = stand("dig_pen", d["e"] + de, d["n"] + dn, way - 90.0, 1.0, taken)
            if r is None:
                rows.append(row)
                taken.append(g)
                break
            first = first or r
        else:
            row = None
            miss(f"dig: {first}")
        digs_.append({"id": d["id"], "what": d["what"], "address": d["address"], "from": d["from"], "to": d["to"],
                      "e": d["e"], "n": d["n"], "at": [row[1], row[2]] if row else None})
    return rows, works_, digs_, left
