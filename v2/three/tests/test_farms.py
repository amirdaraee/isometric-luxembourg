"""The fields (v2/docs/specs/extras.md rule 18)."""
import re
from pathlib import Path

import numpy as np
import shapely
from shapely.geometry import Polygon, box

from v2.three.extras import farm_models, farms as F


def test_shares_are_the_countrys():
    areas = np.random.default_rng(3).lognormal(9.8, 0.8, 400)
    got = F.shared(areas, F.ARABLE)
    want = sum(F.ARABLE.values())
    for k, v in F.ARABLE.items():
        have = sum(a for a, c in zip(areas, got) if c == k) / areas.sum()
        assert abs(have - v / want) < 0.03, k


def test_a_large_area_is_cut_and_nothing_is_lost():
    g = box(0, 0, 900, 400)
    parts = F.halves(g, np.random.default_rng(1))
    assert len(parts) >= 6 and max(p.area for p in parts) <= F.MOST_M2
    assert abs(sum(p.area for p in parts) - g.area) < 1 and abs(shapely.union_all(parts).area - g.area) < 1


def test_it_lies_on_the_ground():
    hill = lambda p: 300 + 12 * np.sin(p[:, 0] / 60) + 0.03 * p[:, 1]                       # noqa: E731
    g = Polygon([(0, 0), (210, 20), (190, 160), (10, 140)])
    T = F.draped(g, hill)
    a, b = T[:, 1, :2] - T[:, 0, :2], T[:, 2, :2] - T[:, 0, :2]
    area = (a[:, 0] * b[:, 1] - a[:, 1] * b[:, 0]) / 2
    assert (area >= 0).all() and g.area <= area.sum() < g.area * 1.06                      # (pieces overlap by a hand or two)
    assert abs(shapely.union_all([Polygon(t) for t in T[:, :, :2]]).area - g.area) < 0.5
    m = T.mean(1)
    assert np.abs(hill(m[:, :2]) - m[:, 2]).max() < 0.6 and len(T) < 1200


def test_ways_stay_in_the_field():
    g = Polygon([(0, 0), (210, 20), (190, 160), (10, 140)])
    ways = F.passes(g, F.along(g))
    assert len(ways) >= 5 and all(g.contains(shapely.LineString(w)) for w in ways)


def test_the_page_knows_the_same_crops():
    src = (Path(__file__).parents[2] / "web/src/crops.ts").read_text()
    assert re.findall(r'"(\w+)"', re.search(r"CROPS = \[(.*?)\]", src)[1]) == F.CROPS


def test_models_stand_on_the_ground():
    for k, make in farm_models.KINDS.items():
        H, L, W = make()
        M = np.array(H.rows)
        assert -0.05 < M[:, 2].min() < 0.2, k
        assert len(M) // 3 < 900 and np.ptp(M[:, 0]) < L * 1.6, k
