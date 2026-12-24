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


def test_one_dark_or_blue_wall_of_a_light_house_takes_its_colour():
    lit = (0.85, 0.8, 0.72)
    for odd in ((0.36, 0.32, 0.21), (0.42, 0.52, 0.62), (0.28, 0.33, 0.35)):
        c = colours([(S, lit), (W, lit), (N, lit), (S, odd)])
        assert np.abs(c[3] - lit).max() < 0.12, odd


def test_a_shape_is_kept_on_a_roof_and_never_on_a_wall():
    body = np.tile(np.array([130, 130, 140], np.float32), (200, 200, 1))
    col = body.copy()
    col[40:70, 40:60] = (60, 90, 110)
    on = np.ones((200, 200), np.int32)
    for wall, n in ((False, 1), (True, 0)):
        clean, kept = gl.shapes(col, body, on, np.full(on.shape, wall), [np.array([[16.0, 0], [0, -16.0]])], P)
        assert kept == n and np.allclose(clean[55, 50], body[0, 0]) == wall


def test_a_spires_side_is_not_one_surface_with_the_tower_wall_under_it():
    wall = [[(0, 0, 0), (4, 0, 0), (4, 0, 20)], [(0, 0, 0), (4, 0, 20), (0, 0, 20)]]
    P = np.array(wall + [[(0, 0, 20), (4, 0, 20), (2, 0.2, 24)]], float)
    n = np.cross(P[:, 1] - P[:, 0], P[:, 2] - P[:, 0])
    area = np.linalg.norm(n, axis=1) / 2
    n /= 2 * area[:, None]
    assert n[0] @ n[2] > 0.985
    a = gl.planes_of(P, n, area, np.zeros(3, int), np.array([True, True, False]))
    assert a[0] == a[1] != a[2]


def test_a_spire_takes_the_roofs_colour_unless_it_is_dark_or_green():
    slate = np.array([0.4, 0.42, 0.46])
    nrm = np.array([(0, -0.7, 0.7), (0, -0.99, 0.1), (0, -0.99, 0.1)])
    out = {0: (slate, np.ones(3)), 1: (np.array([0.75, 0.7, 0.6]), np.ones(3)), 2: (np.array([0.25, 0.42, 0.4]), np.ones(3))}
    gl.spires(out, [0, 1, 2], np.array([9000, 300, 300]), nrm)
    assert np.abs(out[1][0] - slate).max() < 0.06 and out[2][0][1] == 0.42
