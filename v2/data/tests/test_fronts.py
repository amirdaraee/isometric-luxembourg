"""Fronts: a wall's photo straightened and measured, a building's front decided, the layout that follows it."""
import numpy as np
from shapely.geometry import Polygon

from v2.config import palette, params
from v2.data.scene import fronts as F
from v2.data.scene.facades import layout, wall_frame

P = params()["fronts"]
PF = params()["facades"]


def wall(L=8.0, H=6.0):
    """A wall facing south along the E axis, its ring and its frame."""
    ring = np.array([[0, 0, 100], [L, 0, 100], [L, 0, 100 + H], [0, 0, 100 + H], [0, 0, 100]], float)
    return ring, wall_frame(ring, np.array([L / 2, 5.0]))


def test_a_wall_photo_is_straightened_by_the_corners_fit():
    ring, fr = wall()
    o, u, *_ = fr
    us, vs = (ring[:, :2] - o) @ u, ring[:, 2] - 100
    # the sheet: the wall's patch at 10 px a metre, its left half red and its right half blue, v up
    sheet = np.zeros((200, 200, 3), np.uint8)
    sheet[100:160, 20:60] = (200, 0, 0)
    sheet[100:160, 60:100] = (0, 0, 200)
    uv = np.column_stack(((20 + 10 * us) / 200, 1 - (160 - 10 * vs) / 200))
    img, mask, err = F.straighten(ring, uv, fr, sheet, 8)
    assert err < 0.01 and img.shape == (48, 64, 3) and mask.all()
    assert tuple(img[24, 8]) == (200, 0, 0) and tuple(img[24, 56]) == (0, 0, 200)


def test_a_wall_is_measured_in_its_upper_part_and_greenery_is_left_out():
    img = np.full((80, 120, 3), (200, 196, 186), np.uint8)
    img[10:30, 20:40] = (60, 70, 90)                           # a window
    img[60:] = (40, 120, 30)                                   # the tree before its foot: under the measured part
    m = F.measure(img, np.ones((80, 120), bool), P)
    assert np.allclose(m["rgb"], (200, 196, 186)) and 0.05 < m["dark"] < 0.12 and m["green"] == 0
    img[:] = (40, 120, 30)
    assert F.measure(img, np.ones((80, 120), bool), P) is None


def test_the_photos_haze_is_taken_off_and_the_nearest_facade_named():
    pal = palette()["buildings"]
    assert F.nearest(F.true_colour(P["white"], P), P["classes"], pal) == "facade_white"
    assert F.nearest(F.true_colour((120, 60, 50), P), P["classes"], pal) == "facade_brick"
    assert F.nearest(F.true_colour((80, 86, 96), P), P["classes"], pal) == "facade_dark"


def test_a_sure_reading_decides_the_front_and_an_unsure_one_only_its_colour():
    pal = palette()["buildings"]
    ring, _ = wall(12.0, 12.6)
    b = {"eave_z": 104.0, "ground_z": 100.0, "walls": [{"id": "w", "ring": ring.tolist()}]}     # a low annex's eave
    m = {"front": "facade_blue", "rgb": [150, 160, 180], "true": [190, 205, 235], "dark": 0.1, "walls": 2}
    r = {"front": "white", "kind": "house", "storeys": 4, "wall_k": 0, "wall_m": 12.0, "windows": 5, "form": "tall", "shutters": None, "sure": True}
    d = F.decide(b, m, r, P, pal, np.array([6.0, 5.0]))
    assert d["source"] == "read" and d["front"] == "facade_white" and d["floors"] == 4
    # the storeys stand in the wall they were counted on (12.6 m to its eave), not in the building's lowest eave
    assert d["ground_m"] == 3.6 and d["floor_m"] == 3.0 and d["bay_m"] == 2.4 and d["window"] == P["forms"]["tall"]
    d = F.decide(b, m, dict(r, sure=False, front="cream"), P, pal)
    assert d["source"] == "read, not sure" and d["front"] == "facade_ivory" and d["kind"] is None and d["floor_m"] is None
    # never read: a plain render by how light the walls are; the measure's blue (shade) is not believed
    d = F.decide(b, m, None, P, pal)
    assert d["source"] == "measured" and d["front"] in P["measure_classes"]
    assert F.decide(b, None, None, P, pal) is None
    # storeys the height cannot hold are not believed; the front still is
    d = F.decide(b, m, dict(r, storeys=12), P, pal, np.array([6.0, 5.0]))
    assert d["floors"] is None and d["front"] == "facade_white"


def test_the_layout_follows_a_buildings_seen_storeys_and_windows():
    poly = Polygon([(0, 0), (12, 0), (12, 12.6), (0, 12.6)])
    floors, bays, wins = layout(poly, 12.0, 12.6, PF, {"ground_m": 3.6, "floor_m": 4.5, "bay_m": 2.4, "window": [1.1, 1.8]})
    assert (floors, bays) == (3, 5) and len(wins) == 15
    assert sorted({w[1] for w in wins}) == [0.9, 4.5, 9.0]
    # the rule, where nothing was seen: as before
    assert layout(poly, 12.0, 12.6, PF)[:2] == (4, 4)
    # a glazed front: glass from post to post
    _, bays, wins = layout(poly, 12.0, 12.6, PF, {"kind": "glazed", "ground_m": 3.6, "floor_m": 3.0, "bay_m": 2.0})
    assert bays == 6 and all(w[2] - w[0] > 1.5 for w in wins)
