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


def settled(cols, sizes, wall=False):
    body = {k: (np.array(c, float), np.ones(3)) for k, c in enumerate(cols)}
    gl.settle(body, np.array(sizes), {(0, wall): list(range(len(cols)))}, (np.ones(3), np.ones(3)), P["settle"])
    return [body[k][0] for k in range(len(cols))]


ZINC, SLATE, TILE, COPPER = (0.62, 0.68, 0.72), (0.36, 0.39, 0.46), (0.8, 0.45, 0.3), (0.42, 0.68, 0.58)


def test_a_stained_or_shaded_part_of_a_roof_takes_the_roofs_one_colour():
    c = settled([ZINC, (0.7, 0.6, 0.52), (0.42, 0.44, 0.47), (0.55, 0.62, 0.66)], [9000, 1500, 1500, 6000])
    assert all(np.array_equal(x, c[0]) for x in c)


def test_another_roof_material_stays_its_own():
    c = settled([SLATE, TILE, COPPER, ZINC], [9000, 700, 300, 8000])
    assert c[1][0] - c[1][2] > 0.3 and c[2][1] > c[2][0] + 0.1 and c[3].mean() > c[0].mean() + 0.15


def test_a_grey_roof_is_never_purple_or_brown():
    for c0 in ((0.5, 0.45, 0.5), (0.62, 0.58, 0.54), (0.42, 0.41, 0.45), (0.7, 0.72, 0.69)):
        c, = settled([c0], [9000])
        assert c[2] > c[0] and c[1] > c[0] - 0.02 and np.mean(c0) - 0.25 < c.mean() < np.mean(c0) - 0.08   # the art's slate is darker


def test_greenish_glass_is_no_copper_and_a_sandy_terrace_no_tile():
    glass, sand, tile = (settled([c], [9000])[0] for c in ((0.69, 0.74, 0.72), (0.76, 0.65, 0.54), (0.66, 0.49, 0.42)))
    assert glass[2] > glass[0] and glass[1] - glass[0] < 0.08
    assert sand[0] - sand[1] < 0.12 < tile[0] - tile[1]


def test_a_glass_roof_beside_a_slate_one_stays_pale():
    c = settled([SLATE, (0.86, 0.9, 0.86), (0.2, 0.2, 0.22)], [60000, 4000, 4000])
    assert c[1].mean() > c[0].mean() + 0.3 and np.array_equal(c[2], c[0])


def test_stone_stays_stone():
    c, = settled([(0.83, 0.79, 0.68)], [9000], wall=True)
    assert np.ptp(c) < 0.25 and np.abs(c - (0.83, 0.79, 0.68)).max() < 0.1


def test_white_render_under_the_haze_is_white_and_grey_stone_stays_grey():
    """Most of the old town's white houses are light grey on the photos: (203, 199, 197) of 255."""
    white, cream, grey, hazy, blue = (settled([c], [9000], wall=True)[0] for c in
                                ((0.796, 0.78, 0.773), (0.79, 0.74, 0.69), (0.6, 0.59, 0.58), (0.84, 0.87, 0.9), (0.62, 0.72, 0.8)))
    assert white.mean() > 0.9 and np.ptp(white) < 0.12
    assert white.mean() > cream.mean() > 0.85 and np.ptp(cream) > np.ptp(white)
    assert grey.mean() < 0.75 and blue[2] > blue[0] + 0.08
    assert hazy.mean() > 0.9 and np.ptp(hazy) < 0.12         # white houses read up to 0.12 bluer than red (25 Dec 2026)


def test_a_yellow_house_is_not_lime_and_a_green_one_stays_green():
    y, g = (settled([c], [9000], wall=True)[0] for c in ((0.86, 0.86, 0.66), (0.68, 0.76, 0.6)))
    assert y[0] > y[1] + 0.02 and g[1] > g[0]


def test_a_dark_grey_and_a_blue_wall_keep_their_kind():
    dark, blue = (settled([c], [9000], wall=True)[0] for c in ((0.3, 0.3, 0.33), (0.66, 0.73, 0.8)))
    assert dark[2] >= dark[0] and dark.mean() < 0.42 and blue[2] > blue[0] + 0.08


def test_the_arts_colours_are_fuller_than_the_photos_and_keep_their_kind():
    yellow, pink = (0.87, 0.78, 0.6), (0.84, 0.66, 0.62)
    for c0 in (yellow, pink):
        c, = settled([c0], [9000], wall=True)
        assert np.ptp(c) > np.ptp(c0) and c.argmax() == 0 and abs(c.mean() - np.mean(c0)) < 0.12
    a, b = (settled([c], [9000], wall=True)[0] for c in (yellow, pink))
    assert a[1] - a[2] > b[1] - b[2] + 0.1                    # the yellow house is yellow beside the pink one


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


def test_the_sunny_and_the_shaded_slope_of_a_roof_are_one_colour():
    """A house by the Montee de Clausen had a white slope between two dark ones (24 Dec 2026)."""
    def two(nrm):
        body = {0: (np.array([0.8, 0.82, 0.78]), np.ones(3)), 1: (np.array([0.45, 0.48, 0.5]), np.ones(3))}
        gl.settle(body, np.array([9000, 8000]), {(0, False): [0, 1]}, (np.ones(3), np.ones(3)), P["settle"], np.array(nrm, float))
        return body[0][0], body[1][0]
    a, b = two([(-0.45, -0.2, 0.87), (0.45, 0.2, 0.87)])
    assert np.array_equal(a, b) and 0.38 < a.mean() < 0.55
    a, b = two([(-0.45, -0.2, 0.87), (-0.45, -0.2, 0.87)])            # the same way: two roofs
    assert a.mean() > b.mean() + 0.2
    a, b = two([(0, 0, 1), (0.45, 0.2, 0.87)])                        # a flat roof beside a pitched one
    assert a.mean() > b.mean() + 0.2


def test_a_wall_behind_a_sunlit_tree_is_not_yellow_and_a_yellow_front_is():
    cream, yellow = np.array([0.93, 0.91, 0.83]), np.array([0.98, 0.86, 0.19])

    def wall(leaves):
        body = {0: (cream, np.ones(3)), 1: (cream, np.ones(3)), 2: (yellow, np.ones(3))}
        gl.settle(body, np.array([2900, 2500, 2500]), {(0, True): [0, 1, 2]}, (np.ones(3), np.ones(3)), P["settle"], None, leaves)
        return body
    b = wall({2: 0.6})
    assert np.array_equal(b[2][0], b[0][0])
    assert np.ptp(wall({2: 0.4})[2][0]) > 0.4


def test_neighbours_are_looked_at_together_and_every_triangle_once():
    at = np.array([[10., 10.], [390., 10.], [410., 10.], [20., 30.], [900., 900.]])
    g = gl.groups_of(at, np.array([7, 7, 8, 9, 3]), 400.0)
    assert sorted(np.concatenate(g).tolist()) == [0, 1, 2, 3, 4]
    assert sorted(sorted(x.tolist()) for x in g) == [[0, 1, 3], [2], [4]]          # a building is never parted


def test_the_paint_is_read_from_its_squares(tmp_path):
    import json
    (tmp_path / "tiles").mkdir()
    (tmp_path / "paint.json").write_text(json.dumps({"on": True, "art_px": [100, 200, 116, 208], "block": 8}))
    body, depth = np.zeros((8, 8, 3), np.uint8), np.full((8, 8), np.inf, np.float32)
    body[2, 3], depth[2, 3] = (10, 20, 30), 50.0
    np.savez_compressed(tmp_path / "tiles" / "1_0.npz", body=body, depth=depth)
    paint = photopaint.Paint(tmp_path)
    # its pixel; the same one at another depth; a pixel with no building; a square with none; outside the picture
    rgb, own, ok = paint.at(np.array([111.5, 111.5, 112.5, 101.0, 500.0]), np.array([202.2, 202.2, 202.2, 202.2, 202.2]),
                            np.array([50.1, 60.0, 50.0, 50.0, 50.0]), 0.5)
    assert ok.tolist() == [True, False, False, False, False]
    assert rgb[0].tolist() == own[0].tolist() == [10, 20, 30]
    rgb[0] *= 2                                              # shading the paint leaves the plain colour alone
    assert own[0].tolist() == [10, 20, 30]


def test_shade_without_any_blue_does_not_spoil_the_citys_colours():
    # what the shade took is a median over all buildings: a shaded wall with no blue on its photo is no division by nothing
    n = 12                                                   # six houses, each a sunny and a shaded wall
    planes = np.repeat(np.arange(1, n + 1), 5000)
    cols = [c for _ in range(6) for c in ((0.8, 0.75, 0.6), (0.4, 0.3, 0.0))]
    nrm = np.array([S, N] * 6, float)
    b = gl.body_colours(np.array(cols)[planes - 1] * 255, planes, np.ones(len(planes), bool), np.arange(n), np.repeat(np.arange(6), 2), np.ones(n, bool), nrm, P)
    assert all(np.isfinite(c).all() for c, _ in b.values())


def test_a_colour_that_is_no_number_stops_the_build():
    own = {0: np.array([np.nan, 0.5, 0.5])}
    with pytest.raises(RuntimeError, match="1 buildings.*7"):
        gl.bodies(own, np.array([5000]), np.array([0]), np.array([7]), np.ones(1, bool), np.array([S], float), P)


def test_a_grey_or_white_wall_is_not_painted_blue_and_a_blue_one_is():
    art, tone = P["settle"]["art"], (np.array(P["wall_tone"]), np.array(P["roof_tone"]))
    def wall(c):
        body = {0: (np.array(c, float), np.ones(3))}
        gl.settle(body, np.array([5000]), {(1, True): [0]}, tone, P["settle"])
        return body[0][0] * tone[0]
    for c in ((0.55, 0.55, 0.55), (0.7, 0.69, 0.7), (0.85, 0.84, 0.84), (0.6, 0.6, 0.62), (0.47, 0.51, 0.57)):
        v = wall(c)
        assert v[2] - v[0] < 0.03 and v.mean() > 0.5, (c, v)
    v = wall((0.48, 0.58, 0.68))
    assert v[2] - v[0] > 0.08
    v = wall((0.8, 0.7, 0.45))                               # a yellow house is as it was
    assert np.allclose(v, gl.art_colour(np.array((0.8, 0.7, 0.45)) * tone[0], art["walls"], art))
