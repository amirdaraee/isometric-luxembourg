"""The terraces and the awnings (v2/layers/streetlife.py): where they stand is known, and nothing stands in the way."""
import math

import numpy as np
import pytest
import shapely

from v2.config import params
from v2.data.geo import lonlat_to_en
from v2.layers import events, models, streetlife

P = params()["streetlife"]
LON, LAT = 6.1305, 49.6105


def _poi(i, de, dn, **tags):
    """A place de, dn metres from the test's origin."""
    return {"type": "node", "id": i, "lat": LAT + dn / 111200.0, "lon": LON + de / 72150.0, "tags": tags}


def _town(front=("survey",)):
    (x,), (y,) = lonlat_to_en(np.array([LON]), np.array([LAT]))
    house = shapely.box(x - 15, y, x + 15, y + 12)
    # the house's south front, looking south
    wall = {"wall": "w1", "base": [[x - 15, y, 300.0], [x + 15, y, 300.0]], "normal": [0.0, -1.0], "doors": [],
            "shopfronts": [[2.0, 0.3, 6.0, 3.3, *front], [12.0, 0.3, 16.0, 3.3, *front]]}
    return x, y, house, wall


def _build(els, walls, house, edges=(), keep=(), p=P):
    x, y = house.centroid.x, house.centroid.y
    _, info = models.build_all()
    index = {m["kind"]: i for i, m in enumerate(info)}
    got = streetlife.build(els, walls, list(edges), shapely.box(x - 100, y - 100, x + 100, y + 100), {m["kind"]: m["box"] for m in info}, index,
                           {m["kind"]: len(m["colours"]) for m in info}, shapely.STRtree([house]), np.zeros((0, 2)), None,
                           lambda e, n: np.full(np.shape(e), 300.0), None, list(keep), p)
    return got, {m["kind"]: m["box"] for m in info}


def _outlines(rows, box):
    return [events.outline(box, r[1], r[2], math.degrees(r[4]), 1.0) for r in rows]


def test_a_terrace_stands_before_its_house_and_only_where_osm_has_seats_outside():
    x, y, house, wall = _town()
    els = [_poi(1, 0, 3, amenity="cafe", name="A", outdoor_seating="yes"), _poi(2, 9, 3, amenity="cafe", name="B"),
           _poi(3, 5, 3, amenity="bar", name="C", outdoor_seating="no"), _poi(4, 0, 3, amenity="cafe", name="A", outdoor_seating="yes")]
    got, box = _build(els, [wall], house)
    assert [p["name"] for p in got["places"]] == ["A"]
    assert P["enough"] <= len(got["terraces"]) <= P["most"]
    G = _outlines(got["terraces"], box["terrace_table"])
    assert all(g.distance(house) > 0 and g.centroid.y < y for g in G)
    assert all(a.intersection(b).area < 0.5 for i, a in enumerate(G) for b in G[:i])
    assert len({r[5] for r in got["terraces"]}) == 1                     # one house, one colour of parasol


def test_a_terrace_keeps_off_the_carriageway_and_what_stands_there():
    x, y, house, wall = _town()
    els = [_poi(1, 0, 3, amenity="cafe", name="A", outdoor_seating="yes")]
    road = {"mode": "road", "cls": "residential", "width": 6.0, "en": [[x - 80, y - 6], [x + 80, y - 6]]}
    stone = shapely.box(x - 3, y - 14, x + 3, y - 11)
    got, box = _build(els, [wall], house, [road], [stone])
    lane = shapely.LineString(road["en"]).buffer(3.0)
    assert got["terraces"]
    assert not any(g.intersects(lane) or g.intersects(stone) for g in _outlines(got["terraces"], box["terrace_table"]))
    walked, _ = _build(els, [wall], house, [{**road, "cls": "pedestrian"}])
    assert min(y - r[2] for r in walked["terraces"]) < min(y - r[2] for r in got["terraces"])


def test_an_awning_hangs_over_a_surveyed_shop_front_with_a_shop_behind_it():
    x, y, house, wall = _town()
    every = {**P, "share": 1.0}
    shop = [_poi(1, -11, 2, shop="clothes", name="S")]                   # behind the first front only
    got, _ = _build(shop, [wall], house, p=every)
    assert len(got["awnings"]) == 4 and not got["terraces"]             # four metres of front, a piece a metre
    assert sorted(round(r[1] - x, 1) for r in got["awnings"]) == [-12.5, -11.5, -10.5, -9.5]
    assert all(r[3] == pytest.approx(300 + 3.3 - P["drop_m"], abs=0.01) and r[2] < y for r in got["awnings"])
    assert len({r[5] for r in got["awnings"]}) == 1
    assert not _build([], [wall], house, p=every)[0]["awnings"]          # no shop known: none
    x, y, house, guess = _town(front=())
    assert not _build(shop, [guess], house, p=every)[0]["awnings"]       # a front made by rule: none
