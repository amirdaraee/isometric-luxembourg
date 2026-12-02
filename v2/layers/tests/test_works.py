"""Construction sites: the fence follows the outline, the pieces stand inside it, by the site's size and kind."""
import numpy as np
import shapely

from v2.config import params
from v2.data.geo import en_to_lonlat
from v2.layers import models, works

P = params()["works"]


def _way(wid, ring, **tags):
    lon, lat = en_to_lonlat(np.array([p[0] for p in ring]), np.array([p[1] for p in ring]))
    return {"type": "way", "id": wid, "tags": tags, "geometry": [{"lon": float(a), "lat": float(b)} for a, b in zip(lon, lat)]}


def _sq(x, y, a, b):
    return [(x, y), (x + a, y), (x + a, y + b), (x, y + b), (x, y)]


def test_a_site_has_its_fence_and_what_its_size_and_kind_call_for():
    area = shapely.geometry.box(77000, 75000, 77400, 75400)
    els = [_way(1, _sq(77050, 75050, 40, 30), landuse="construction", construction="residential"),     # 1,200 m2, a house
           _way(2, _sq(77200, 75050, 20, 10), landuse="construction", construction="footway"),         # 200 m2
           _way(3, _sq(77300, 75050, 40, 30), landuse="construction", construction="miniature_golf"),  # no crane
           _way(4, _sq(77900, 75050, 40, 30), landuse="construction"),                                 # outside the area
           _way(5, _sq(77050, 75200, 40, 30), landuse="grass")]
    _, info = models.build_all()
    boxes = {m["kind"]: m["box"] for m in info}
    index = {m["kind"]: i for i, m in enumerate(info)}
    flat = lambda e, n: np.full(np.shape(e), 300.0)  # noqa: E731
    rows, sites, left = works.build(els, area, boxes, index, None, np.zeros((0, 2)), None, flat, None, P)
    assert [s["id"] for s in sites] == ["way/1", "way/2", "way/3"] and not left
    a, b, c = sites
    assert a["objects"] == {"site_fence": 56, "tower_crane": 1, "site_cabin": 1, "excavator": 1, "earth_heap": 1, "pallets": 1}
    assert b["objects"] == {"site_fence": 24, "site_cabin": 1}
    assert "tower_crane" not in c["objects"] and c["objects"]["excavator"] == 1
    # the panels stand on the outline, each along it; the pieces inside it, clear of one another
    kinds = [info[r[0]]["kind"] for r in rows]
    poly = shapely.Polygon(_sq(77050, 75050, 40, 30))
    first = [r for r, k in zip(rows, kinds) if k == "site_fence"][:56]
    assert all(poly.exterior.distance(shapely.Point(r[1], r[2])) < 0.3 for r in first)
    inner = [works.outline(works.foot(k, boxes), r[1], r[2], np.degrees(r[4]), 1.0) for r, k in zip(rows, kinds) if k != "site_fence"][:5]
    assert all(poly.contains(g) for g in inner)
    assert not any(inner[i].intersects(inner[j]) for i in range(5) for j in range(i))
    # the same site gives the same layout
    assert works.build(els, area, boxes, index, None, np.zeros((0, 2)), None, flat, None, P)[0] == rows


# ---- the city's road works and digs ---------------------------------------------------------------------------------

def _edge(i, a, b, pts, cls="residential", mode="road", width=5.0, structure="ground"):
    pts = [list(map(float, q)) for q in pts]
    return {"id": i, "a": a, "b": b, "mode": mode, "cls": cls, "name": i, "width": width, "structure": structure,
            "length": float(shapely.LineString(pts).length), "en": pts}


def _town():
    """A main road west to east (y 100), a second street parallel to it (y 220), and three side streets between the
    two: one plain, one a bus runs on, one with a tram's rail along it. A work's outline lies over all three and
    over the main road between them."""
    E = [_edge("main_a", 1, 2, [(0, 100), (100, 100)], cls="primary", width=9.0),
         _edge("main_b", 2, 3, [(100, 100), (200, 100)], cls="primary", width=9.0),
         _edge("main_c", 3, 4, [(200, 100), (300, 100)], cls="primary", width=9.0),
         _edge("main_d", 4, 5, [(300, 100), (400, 100)], cls="primary", width=9.0),
         _edge("back_a", 6, 7, [(100, 220), (200, 220)]), _edge("back_b", 7, 8, [(200, 220), (300, 220)]),
         _edge("plain", 2, 6, [(100, 100), (100, 220)]), _edge("bus", 3, 7, [(200, 100), (200, 220)]),
         _edge("railed", 4, 8, [(300, 100), (300, 220)]),
         _edge("rail", 9, 10, [(302, 90), (302, 230)], cls="tram", mode="tram", width=3.0),
         _edge("far", 5, 11, [(400, 100), (400, 220)])]
    work = {"id": "work-1", "what": "infrastructure", "by": "a firm", "streets": "plain; bus; railed", "from": "2026-03-01", "to": "2027-03-01",
            "rings": [[[80, 90], [80, 215], [320, 215], [320, 90], [80, 90]]]}
    return E, work


def _stand(E, doc, area):
    _, info = models.build_all()
    boxes = {m["kind"]: m["box"] for m in info}
    flat = lambda e, n: np.full(np.shape(e), 300.0)  # noqa: E731
    W, D = works.city(doc, area)
    return works.roads(E, W, D, {"bus"}, boxes, None, np.zeros((0, 2)), None, area, flat, None, P), boxes


def test_a_street_is_closed_for_a_work_unless_it_is_a_main_road_a_bus_runs_on_it_or_a_rail_lies_along_it():
    E, work = _town()
    area = shapely.geometry.box(-50, 0, 450, 300)
    over = {**work, "id": "work-0", "from": "2025-01-01", "to": "2026-11-30"}             # ended before the list's day
    (rows, listed, digs, left, shut), boxes = _stand(E, {"snapshot": "2026-12-02", "works": [work, over], "digs": []}, area)
    assert shut == {"plain": "work-1"} and [w["id"] for w in listed] == ["work-1"]
    w = listed[0]
    assert w["closed"] == ["plain"] and w["closed_m"] == 120 and w["ends"] == 2 and not w["ends_bare"] and not left
    assert w["objects"] == {"road_barrier": 4, "excavator": 1, "earth_heap": 1, "pallets": 1}
    # the barriers stand across the closed street, clear of the streets it meets; the machines on it, along it
    R = P["road"]
    for kind, e, n, z, face, scale in rows:
        g = works.outline(works.foot(kind, boxes), e, n, face, scale)
        assert shapely.LineString([(100, 100), (100, 220)]).buffer(2.5 + R["verge_m"]).contains(g.centroid)
        assert g.distance(shapely.LineString([(0, 100), (400, 100)])) >= 4.5 + R["clear_m"] - 0.02
        assert g.distance(shapely.LineString([(100, 220), (300, 220)])) >= 2.5 + R["clear_m"] - 0.02
        if kind == "road_barrier":
            assert abs(e - 100) <= 1.01 and (n < 110 or n > 210) and abs(face % 180 - 90) < 0.01
        else:
            assert abs(e - 100) < 0.01 and abs(face % 180 - 90) < 0.01
    # the same list gives the same layout
    assert _stand(E, {"snapshot": "2026-12-02", "works": [work], "digs": []}, area)[0][0] == rows


def test_a_stretch_whose_end_can_hold_no_barrier_is_not_closed():
    E, work = _town()
    E.append(_edge("stub", 12, 13, [(40, 180), (42, 180)]))                               # 2 m of street, in a work of its own
    E += [_edge("stub_w", 14, 12, [(0, 180), (40, 180)], cls="primary", width=9.0), _edge("stub_e", 13, 15, [(42, 180), (70, 180)], cls="primary", width=9.0)]
    small = {**work, "id": "work-2", "rings": [[[38, 170], [38, 190], [44, 190], [44, 170], [38, 170]]]}
    area = shapely.geometry.box(-50, 0, 450, 300)
    (rows, listed, digs, left, shut), _ = _stand(E, {"snapshot": "2026-12-02", "works": [work, small], "digs": []}, area)
    assert shut == {"plain": "work-1"}
    assert [(w["id"], w["closed"], w["objects"]) for w in listed if w["id"] == "work-2"] == [("work-2", [], {})]


def test_a_dig_is_a_pen_at_its_address_off_the_ways_that_stay_open():
    E, work = _town()
    area = shapely.geometry.box(-50, 0, 450, 300)
    digs = [{"id": "d1", "what": "a gas pipe", "address": "1, back", "from": "2026-11-20", "to": "2026-12-10", "e": 150.0, "n": 226.0},
            {"id": "d2", "what": "over", "address": "2, back", "from": "2026-10-01", "to": "2026-11-01", "e": 250.0, "n": 226.0},
            {"id": "d3", "what": "on the road", "address": "3, main", "from": "2026-11-20", "to": "2026-12-10", "e": 350.0, "n": 100.0}]
    (rows, listed, got, left, shut), boxes = _stand(E, {"snapshot": "2026-12-02", "works": [], "digs": digs}, area)
    assert [d["id"] for d in got] == ["d1", "d3"] and all(d["at"] for d in got) and not left
    pens = [r for r in rows if r[0] == "dig_pen"]
    assert len(pens) == 2
    R = P["road"]
    for (kind, e, n, z, face, scale), d in zip(pens, got):
        g = works.outline(works.foot(kind, boxes), e, n, face, scale)
        assert np.hypot(e - d["e"], n - d["n"]) <= R["dig_reach_m"]
        for ed in E:
            assert g.distance(shapely.LineString(ed["en"])) >= ed["width"] / 2 + R["clear_m"] - 0.02
    # the pen's long side (the model's y) lies along its street, which runs west to east
    assert abs(pens[0][4] % 180 - 90) < 0.01
