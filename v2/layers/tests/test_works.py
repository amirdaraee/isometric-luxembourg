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
