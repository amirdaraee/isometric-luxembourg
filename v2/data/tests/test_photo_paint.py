"""The buildings' colours from the photos: shade, trees and dark houses (spec: v2/docs/specs/photo-paint.md)."""
import numpy as np
import pytest

from v2.config import params
from v2.data.scene import photopaint

gl = pytest.importorskip("v2.data.scene.photo_paint_gl", reason="needs OpenCV and moderngl")
P = params()["photo_paint"]
N, E, S, W = (0, 1, 0), (1, 0, 0), (0, -1, 0), (-1, 0, 0)


def colours(walls):
    """One house, its walls [(the way it faces, its colour on the photo)]: the colour each is painted."""
    n = len(walls)
    planes = np.repeat(np.arange(1, n + 1), 5000)
    col = np.array([c for _, c in walls])[planes - 1] * 255
    nrm = np.array([w for w, _ in walls], float)
    b = gl.body_colours(col, planes, np.ones(len(planes), bool), np.arange(n), np.zeros(n, int), np.ones(n, bool), nrm, P)
    return [np.asarray(b[k][0]) for k in range(n)]


def test_the_sun_of_the_photos_stood_south():
    assert np.degrees(np.arctan2(*P["photo_sun"][:2])) % 360 == pytest.approx(165, abs=10)


def test_a_wall_in_shade_takes_its_sunny_sides_colour():
    lit = (0.85, 0.8, 0.72)
    c = colours([(S, lit), (W, lit), (N, (0.42, 0.4, 0.37)), (E, (0.4, 0.38, 0.35))])
    assert all(np.abs(x - lit).max() < 0.05 for x in c)


def test_a_house_dark_towards_two_sides_of_the_sun_is_dark():
    dark = (0.32, 0.32, 0.34)
    assert all(x.mean() < 0.4 for x in colours([(S, dark), (W, dark), (N, (0.25, 0.25, 0.27))]))


def test_a_wall_behind_a_tree_is_not_green():
    c = colours([(S, (0.85, 0.8, 0.72)), (W, (0.25, 0.45, 0.15)), (E, (0.27, 0.26, 0.17))])
    assert all(x[1] <= x[0] for x in c) and all(x.mean() > 0.7 for x in c)


def test_another_material_keeps_its_colour():
    c = colours([(S, (0.85, 0.82, 0.78)), (W, (0.7, 0.38, 0.26))])
    assert c[1][0] - c[1][2] > 0.3


def test_paint_that_holds_the_photos_light_stops_the_build():
    photopaint.even([[200, 0.8], [200, 0.77], [5, 0.3], [200, 0.82]], P)
    with pytest.raises(RuntimeError, match="light"):
        photopaint.even([[200, 0.8], [200, 0.55]], P)


def test_a_window_like_shape_has_its_walls_hue_and_none_is_lighter():
    wall = np.array([230, 215, 190], np.float32)
    body = np.tile(wall, (200, 200, 1))
    col = body.copy()
    col[40:70, 40:60] = (60, 120, 130)                   # a teal reflection
    col[40:70, 120:140] = (255, 255, 250)                # a sunlit patch
    on = np.ones((200, 200), np.int32)
    clean, _, kept = gl.shapes(col, body, on, on > 0, [np.array([[16.0, 0], [0, -16.0]])], P)
    seen = clean[55, 50]
    assert kept == 1 and np.allclose(clean[55, 130], wall)
    assert seen.mean() < wall.mean() - 20 and np.allclose(seen / seen.mean(), wall / wall.mean(), atol=0.02)
