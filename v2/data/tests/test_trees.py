"""Layer 7 rule 1: the drawn crown follows the tree's shape by species and age (by its measured height); the tree is
drawn at one stated share of its measured height."""
import numpy as np

from v2.config import params
from v2.data.scene.trees import drawn_height, off_walls, shape_radius, thin

P = params()["trees"]
NAMES = P["types"]


def _r(h, r_survey, typ, e=None, n=None):
    h = np.asarray(h, float)
    e = np.arange(len(h)) * 100.0 if e is None else np.asarray(e, float)      # far apart: no neighbour cap
    n = np.zeros(len(h)) if n is None else np.asarray(n, float)
    return shape_radius(h, np.asarray(r_survey, float), np.asarray(typ), e, n, P, NAMES)[0]


def test_a_tall_broadleaf_with_a_narrow_survey_crown_is_no_longer_a_poplar():
    r = _r([20.0], [1.4], [0])                       # the survey: 2.8 m wide on a 20 m tree
    assert 2 * r[0] == 20.0 * P["crown_shape"]["by_type"]["deciduous_green"]["mature"]
    assert 20.0 / (2 * r[0]) < 2.5


def test_width_grows_with_age_and_conifers_stay_slimmer():
    young, mature = _r([6.0, 20.0], [0.5, 0.5], [0, 0])
    assert young / 6.0 < mature / 20.0               # the ratio grows with height (age)
    assert _r([20.0], [0.5], [2])[0] < mature        # a conifer of the same height is narrower


def test_never_narrower_than_surveyed_and_never_wider_than_the_cap():
    assert _r([10.0], [4.0], [0])[0] == 4.0          # the survey's own width is kept when it is wider
    c = P["crown_shape"]["by_type"]["deciduous_green"]
    assert _r([45.0], [1.0], [0])[0] == c["max_width_m"] / 2


def test_a_crown_has_no_more_room_than_its_neighbours_leave():
    r = _r([20.0, 20.0], [1.0, 1.0], [0, 0], e=[0.0, 3.0], n=[0.0, 0.0])      # two trees 3 m apart
    assert np.allclose(r, 3.0 * P["crown_shape"]["neighbour_factor"])


def test_every_tree_is_drawn_at_the_same_share_of_its_measured_height():
    h = np.array([2.0, 10.0, 16.8, 44.5])
    d = drawn_height(h, P)
    assert np.allclose(d, h * P["drawn_height_scale"]) and 0.5 <= P["drawn_height_scale"] <= 1.0
    assert (d <= h).all() and (np.diff(d) > 0).all()             # never taller than measured, order kept
    # the crown's width follows the measured height (the tree's age), not the drawn one
    assert _r([20.0], [1.4], [0])[0] > _r(drawn_height([20.0], P), [1.4], [0])[0]


def test_a_trunk_on_a_face_is_put_on_the_ground_above_it_or_left_out():
    from v2.data.scene.trees import off_faces
    # a terrace 10 m above a lawn, with a face 2 m wide between them (cells of 0.5 m; east is up the columns)
    mnt = np.zeros((40, 40)); face = np.zeros((40, 40), bool)
    mnt[:, 20:24] = np.linspace(2.0, 8.0, 4)[None, :]; mnt[:, 24:] = 10.0
    face[:, 20:24] = True
    e = np.array([5.0, 10.6, 11.4, 10.1]); n = np.full(4, 10.0)
    h = np.array([12.0, 14.0, 9.0, 3.0]); r = np.array([2.0, 2.0, 2.0, 0.2])
    keep, e2, n2, h2, moved = off_faces(e, n, h, r, mnt, face, 0.0, 0.0, 0.5, P)
    assert keep.tolist() == [True, True, True, False] and moved.tolist() == [False, True, True, False]
    assert e2[0] == 5.0 and h2[0] == 12.0                                   # a tree on the lawn is left alone
    # a tree over the face goes up to the terrace when it stays a tree there: its top keeps its height above the sea
    assert e2[1] >= 12.0 and np.isclose(h2[1], 14.0 + mnt[20, 21] - 10.0)
    assert e2[2] >= 12.0 and np.isclose(h2[2], 9.0 + mnt[20, 22] - 10.0)
    # one too low to stand on the terrace is left out: at the foot its trunk would stand up the face (keep[3])
    # no ground in reach: the tree is left out
    face[:] = True
    assert not off_faces(e, n, h, r, mnt, face, 0.0, 0.0, 0.5, P)[0].any()


def test_the_zone_no_trunk_stands_in_is_the_drawn_rock_and_the_cells_that_touch_it():
    from v2.data.scene.trees import face_zone
    from v2.layers import cliffs
    cls = np.zeros((40, 40), np.uint8); slope = np.zeros((40, 40))
    cls[:, 20:24] = 2; slope[:, 18:26] = 40.0                               # cliff cells with steep ground beside
    cls[:, 18:20] = 1; cls[:, 24:26] = 1
    zone = face_zone(cls, slope, 0.5, 35.0)
    rock = cliffs.rock_zone(cls, slope, 0.5, 35.0)
    assert rock[:, 18:26].all() and not rock[:, :18].any()                  # the steep cells beside a cliff are rock
    assert zone[rock].all() and zone[:, 17].all() and zone[:, 26].all() and not zone[:, :17].any()


def test_a_crown_over_a_building_is_thinned_but_never_to_a_pole():
    from shapely.geometry import box
    house = [box(0, 0, 20, 20)]
    #        far from the house   1 m from its wall (34% of the crown over it)   0.2 m from its wall (47%)
    e, n, r = np.array([60.0, 21.0, 20.2]), np.array([10.0, 10.0, 10.0]), np.array([4.0, 4.0, 4.0])
    out, thinned, held = thin(e, n, r, house, P)
    assert out[0] == 4.0 and not thinned[0]
    assert thinned[1] and not held[1] and P["min_thin_share"] * 4.0 < out[1] < 4.0     # narrowed to fit
    assert thinned[2] and held[2] and out[2] == P["min_thin_share"] * 4.0             # held: a crown, not a pole
    assert (out >= P["min_thin_share"] * r - 1e-9).all()


def test_no_blockers_no_thinning():
    out, thinned, held = thin(np.array([0.0]), np.array([0.0]), np.array([3.0]), [], P)
    assert out[0] == 3.0 and not thinned.any() and not held.any()


def test_a_trunk_against_a_wall_is_put_clear_of_it_or_left_out():
    from shapely.geometry import box
    houses = [box(0, 0, 10, 10), box(12, 0, 22, 10)]                      # a 2 m gap between them
    #          against the south wall   far away    in the gap     1.5 m off already
    e = np.array([5.0, 5.0, 11.0, 5.0])
    n = np.array([-0.4, -30.0, 5.0, -1.5])
    E, N, moved, keep = off_walls(e, n, houses, 1.5)
    assert list(moved) == [True, False, False, False]
    assert list(keep) == [True, True, False, True]                        # no room in the gap: left out
    assert np.allclose([E[0], N[0]], [5.0, -1.5])                         # straight out from the wall
    assert np.allclose([E[1], N[1], E[3], N[3]], [5.0, -30.0, 5.0, -1.5])
    assert off_walls(e, n, [], 1.5)[3].all()


def test_no_trunk_on_a_way():
    """A trunk on a carriageway is put beside it; one that would land on another way is left out; a tree under a
    high bridge stays where it is, one reaching the deck is put beside it."""
    from v2.config import params
    from v2.data.scene.trees import off_ways, on_ways
    p = params()["trees"]["way_clear"]
    road = {"structure": "ground", "mode": "road", "width": 6.0, "en": [[0, 0], [100, 0]], "s": [0, 100], "z": [300, 300]}
    path = {"structure": "ground", "mode": "path", "width": 2.0, "en": [[0, 4.2], [50, 4.2]], "s": [0, 50], "z": [300, 300]}
    deck = {"structure": "bridge", "mode": "road", "width": 6.0, "en": [[0, 50], [100, 50]], "s": [0, 100], "z": [330, 330]}
    tun = {"structure": "tunnel", "mode": "road", "width": 6.0, "en": [[0, 80], [100, 80]], "s": [0, 100], "z": [280, 280]}
    e = np.array([10.0, 20.0, 30.0, 40.0, 50.0, 60.0, 70.0])
    n = np.array([-1.0, 9.0, 2.5, 50.5, 49.0, 80.0, 0.0])
    top = np.array([310.0, 310.0, 310.0, 315.0, 335.0, 310.0, 310.0])
    E, N, moved, keep = off_ways(e, n, top, [road, path, deck, tun], p)
    assert moved[0] and abs(N[0] - (-3.0 - p["clear_m"])) < 1e-6 and E[0] == 10.0        # straight out, to its side
    assert not moved[1] and keep[1]                                                      # off every way: untouched
    assert not keep[2]                                                                   # between road and path: no room
    assert not moved[3] and keep[3] and N[3] == 50.5                                     # under the bridge
    assert moved[4] and abs(N[4] - (47.0 - p["clear_m"])) < 1e-6                         # through the deck: beside it
    assert not moved[5] and keep[5]                                                      # over a tunnel
    assert moved[6] and abs(abs(N[6]) - (3.0 + p["clear_m"])) < 1e-6                     # on the line itself
    assert not on_ways(E[keep], N[keep], top[keep], [road, path, deck, tun], 0.0)[0].any()
