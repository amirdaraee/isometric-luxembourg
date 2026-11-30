"""The shadow height map held to the faces it is drawn from (v2/checks/light_checks.py), on a made-up block."""
import numpy as np

from v2.checks.light_checks import face_bounds, over_and_under
from v2.layers.light import HeightMap


def block():
    """A 10 x 10 m block, 20 m tall with a ridge at 24 m, on ground at 250 m: its roof and one wall."""
    V = np.array([[20, 20, 270], [30, 20, 270], [30, 30, 270], [20, 30, 270], [25, 25, 274],      # the roof's corners and top
                  [20, 20, 250], [20, 30, 250]], float)                                        # the foot of the west wall
    T = np.array([[0, 1, 4], [1, 2, 4], [2, 3, 4], [3, 0, 4], [0, 3, 6], [0, 6, 5]])
    return V, T


def test_face_bounds_are_the_corners_over_each_cell():
    hm = HeightMap(0, 0, 0.5, (100, 100), 200)
    V, T = block()
    hi, lo = face_bounds(hm, V, T)
    assert hi[50, 50] == 274 and lo[50, 50] == 270                      # the middle: roof faces only
    assert hi[50, 40] == 274 and lo[50, 40] == 250                      # at the west wall: the wall's foot too
    assert hi[50, 37] == -np.inf and lo[10, 10] == np.inf               # more than a cell away from every face


def test_a_cell_over_its_faces_is_found_and_a_true_one_is_not():
    hm = HeightMap(0, 0, 0.5, (100, 100), 200)
    hm.terrain[:] = 250
    V, T = block()
    hi, lo = face_bounds(hm, V, T)
    hm.b_top[40:60, 40:60] = 20.3                                       # the roof's eaves, rounded up by the map's unit
    hm.b_top[50, 50] = 24.0
    over, _ = over_and_under(hm, hi, lo, hm.b_top)
    assert over.max() == 0
    hm.b_top[45, 40] = 76.5                                             # a wall's cell at the map's ceiling
    over, _ = over_and_under(hm, hi, lo, hm.b_top)
    assert (over > 0.31).sum() == 1 and abs(over[45, 40] - 52.5) < 1e-9
    hm.s_top[40:60, 40:60] = 24.0
    hm.s_bot[40:60, 40:60] = 20.0
    hm.s_bot[42, 42] = 1.0                                              # an underside 19 m under the deck's own
    hm.s_bot[40:60, 40] = 0.0                                           # the ground itself is never under
    _, under = over_and_under(hm, np.full(hm.shape, 274.0), np.full(hm.shape, 270.0), hm.s_top, hm.s_bot, least=0.25)
    assert (under > 0.26).sum() == 1 and abs(under[42, 42] - 19.0) < 1e-9
