"""Terminal A and the Skypark (v2/docs/specs/extras.md rule 14)."""
import numpy as np
import shapely
from shapely.geometry import Polygon

from v2.three.extras import findel as F
from v2.three.extras.shapes import Shapes


def flat(p):
    return np.full(len(np.atleast_2d(p)), 384.0)


def made():
    S, far = Shapes(), Shapes()
    return S, far, F.terminal(S, far, flat), F.skypark(S, far, flat, np.random.default_rng(1))


def test_the_measures():
    S, far, t, s = made()
    assert abs(t["wide"] - 103) < 1 and abs(t["long"] - 113) < 1
    assert abs(F.ROOF_Z + 0.25 - 399.6) < 1
    assert abs(s["long"] / 372 - 1) < 0.03 and abs(s["high"] / 30.5 - 1) < 0.03
    V = np.concatenate(S.V)
    assert np.isfinite(V).all() and V[..., 2].max() < 384 + 0.3 + 33.5


def test_one_bar_crosses_over_where_the_other_does_but_to_the_other_side():
    a, b = F.zigzag(False, 7, F.LONG), F.zigzag(True, 6)
    assert a.is_valid and b.is_valid and a.geom_type == b.geom_type == "Polygon"
    turns = shapely.union_all([shapely.box(F.TURN * k - 7, 0, F.TURN * k + F.WIDE + 7, F.DEEP) for k in range(8)])       # (7: the corners' rounding)
    assert a.intersection(b).difference(turns).area < 1                                 # they meet at the turns only
    assert abs(a.bounds[3] - a.bounds[1] - F.DEEP) < 0.1


def test_the_skypark_keeps_off_the_terminal():
    _, _, _, s = made()
    assert s["plot"].intersection(Polygon(F.ROOF_AT)).area < 1


def test_the_hall_stands_back_under_its_roof():
    S, *_ = made()
    V = np.concatenate(S.V)
    u = (F.ROOF_AT[3] - F.ROOF_AT[0]) / np.hypot(*(F.ROOF_AT[3] - F.ROOF_AT[0]))
    y = (V[..., :2] - F.ROOF_AT[0]) @ u
    x = (V[..., :2] - F.ROOF_AT[0]) @ np.array([-u[1], u[0]]) * -1
    wall = (V[..., 2].min(1) < 390) & (V[..., 2].max(1) > 391.5) & (np.ptp(V[..., 2], axis=1) > 2) & (np.abs(y).max(1) < 13) & (np.abs(x).max(1) < 104)
    assert (y[wall].min(1) >= F.FRONT - 0.5).mean() > 0.3                               # the rest are the columns before it
