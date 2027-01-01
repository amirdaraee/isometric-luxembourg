"""The airport's paint (v2/docs/specs/extras.md rule 13)."""
import numpy as np
from shapely.geometry import box

from v2.three.extras.airport import end_paint, laid, number


def test_a_runways_number_reads_from_before_it():
    two = number("24")
    x0, y0, x1, y1 = two.bounds
    assert abs(x0 + x1) < 1e-9 and y0 == 0 and y1 == 9
    assert number("1").bounds[0] > 0                       # a one is its right-hand stroke
    assert not number("06").equals(number("24"))


def test_the_end_of_a_wide_runway_has_sixteen_bars_within_it():
    g = end_paint(60, "06")
    bars = g.intersection(box(-30, 6, 30, 36))
    assert len(bars.geoms) == 16
    assert g.bounds[0] > -30 and g.bounds[2] < 30


def test_paint_is_laid_ahead_of_its_place():
    g = laid(box(-1, 0, 1, 10), (100, 200), (1, 0))        # ahead is east
    assert np.allclose(g.bounds, (100, 199, 110, 201))
    left = laid(box(-2, 0, -1, 1), (0, 0), (0, 1))         # north: left stays left
    assert np.allclose(left.bounds, (-2, 0, -1, 1))
