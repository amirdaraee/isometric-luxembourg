"""The water's flow (v2/layers/flow.py): downstream as the line is drawn, slower by the banks, still far from any
line, white under a weir."""
import numpy as np

from v2.layers.flow import field

P = {"still_m": 40.0, "smooth_m": 3.0, "bank_m": 3.0, "bank_speed": 0.3, "weir_m": 1.5, "foam_m": 12.0}


def test_a_straight_river_flows_the_way_its_line_is_drawn():
    # 100 m by 12 m of water, its line drawn westwards down the middle; a pond 80 m to the north
    mask = np.zeros((120, 100), bool)
    mask[4:16, :] = True
    mask[100:110, 40:50] = True
    A = field(mask, 0.0, 0.0, 1.0, [np.array([[100.0, 10.0], [0.0, 10.0]])], [1.0], [], P)
    mid = A[10, 50]
    assert mid[0] <= 2 and abs(int(mid[1]) - 128) <= 1, "it flows west"
    assert mid[2] == 255 and A[4, 50][2] < 128, "fastest in the middle, slower by the bank"
    assert A[0, 50][3] == 0 and mid[3] == 1, "no water outside the mask; water without white is 1"
    pond = A[105, 45]
    assert pond[3] == 1 and pond[2] == 0, "the pond is water, and still"


def test_white_water_on_a_weir_and_downstream_of_it():
    mask = np.zeros((20, 100), bool)
    mask[4:16, :] = True
    line = np.array([[0.0, 10.0], [100.0, 10.0]])                       # eastwards
    weir = np.array([[50.0, 4.0], [50.0, 16.0]])
    A = field(mask, 0.0, 0.0, 1.0, [line], [1.0], [weir], P)
    foam = (A[10].astype(int)[:, 3] - 1) / 254
    assert foam[50] > 0.9, "white on the weir"
    assert foam[55] > 0.4 and foam[55] > foam[60] > 0, "fading downstream"
    assert foam[70] == 0 and foam[40] == 0, "none far below it, none above it"
