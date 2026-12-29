"""Phase 1 unit tests: the rendering primitives, the tile codings, the shadow march and the checks' detectors, on
small synthetic inputs (no downloads, under a few seconds)."""
import math

import numpy as np

from v2.layers.common import (C30, R2, S30, depth_decode, depth_encode, depth_ref, oct_decode, oct_encode, pack_bin,
                              project, unpack_bin, unproject)
from v2.layers.light import HeightMap, shadow_ref
from v2.layers.raster import HeightField, raster_ellipsoids, raster_tris, terrain_scan


class SmallTile:
    """A tile-like window of n x n pixels at zoom-0 pixel (px0, py0)."""

    def __init__(self, px0, py0, n=48):
        self.px0, self.py0, self.size, self.apron = px0, py0, n, 0
        self.centres = (px0 + np.arange(n) + 0.5, py0 + np.arange(n) + 0.5)


def test_codings_round_trip():
    rng = np.random.default_rng(0)
    a = rng.integers(0, 255, (16, 16, 4), dtype=np.uint8)
    assert np.array_equal(unpack_bin(pack_bin(a), a.shape, np.uint8), a)
    b = rng.integers(0, 2**32 - 1, (16, 16), dtype=np.uint32)
    assert np.array_equal(unpack_bin(pack_bin(b), b.shape, np.uint32), b)
    n = rng.normal(size=(500, 3))
    n /= np.linalg.norm(n, axis=1, keepdims=True)
    assert np.degrees(np.arccos(np.clip((oct_decode(oct_encode(n)) * n).sum(1), -1, 1))).max() < 1.0
    ref = depth_ref("120_64", 3, 512)
    d = ref[:, None] - 2 * 300 + rng.uniform(-150, 150, (512, 512))     # any height, any zoom
    d[5, 5] = np.inf
    code, dmin = depth_encode(d, ref)
    back = depth_decode(code, dmin, ref)
    ok = np.isfinite(d)
    assert np.abs(back[ok] - d[ok]).max() <= 0.005 + 1e-9 and np.isinf(back[5, 5])


def test_project_unproject():
    e, n, z = 77500.0, 75000.0, 290.0
    px, py, d = project(e, n, z)
    assert np.allclose(unproject(px, py, d), (e, n, z))


def _hill(e0=77400.0, n0=74900.0, step=0.5, size=400):
    ee = e0 + (np.arange(size) + 0.5) * step
    nn = n0 + (np.arange(size) + 0.5) * step
    E, N = np.meshgrid(ee, nn)
    z = 280 + 25 * np.exp(-((E - ee.mean()) ** 2 + (N - nn.mean()) ** 2) / (2 * 25 ** 2))
    z += 6 * (np.abs(E - ee.mean() + 30) < 0.6)                  # a thin wall-like ridge, half a metre wide
    return HeightField(z, e0, n0, step), ee.mean(), nn.mean()


def test_terrain_scan_is_the_first_hit_of_each_view_ray():
    hf, ce, cn = _hill()
    px, py, _ = project(ce - 30, cn, 300)
    tile = SmallTile(int(px) - 24, int(py) - 24)
    r = terrain_scan(hf, tile, 270, 320)
    assert r["hit"].mean() > 0.9
    rng = np.random.default_rng(1)
    for i, j in np.argwhere(r["hit"])[rng.choice(int(r["hit"].sum()), 60, replace=False)]:
        cx, cy = tile.centres[0][j], tile.centres[1][i]
        ds = np.arange(r["depth"][i, j] - 120, r["depth"][i, j] + 2, 0.005)
        e, n, z = unproject(np.full(len(ds), cx), np.full(len(ds), cy), ds)
        k = int(np.argmax(z - hf.sample(e, n) <= 0))
        assert abs(ds[k] - r["depth"][i, j]) < 0.15, (i, j, ds[k], r["depth"][i, j])


def test_triangles_depth_buffer_keeps_the_nearest():
    P = np.array([[2, 2], [30, 2], [2, 30], [5, 5], [40, 5], [5, 40]], float)
    D = np.array([10, 10, 10, 5, 5, 5], float)
    zb = np.full((48, 48), np.inf)
    tb = np.full((48, 48), -1, np.int64)
    raster_tris(P, D, np.array([[0, 1, 2], [3, 4, 5]]), 48, 48, zb, tb)
    assert tb[6, 6] == 1 and zb[6, 6] == 5 and tb[3, 3] == 0
    assert abs((tb == 0).sum() + (tb == 1).sum() - np.isfinite(zb).sum()) == 0
    assert abs((tb >= 0).sum() - (0.5 * 28 * 28 + 0.5 * 35 * 35 - 0.5 * 25 * 25 * 0)) < 400


def test_faces_meeting_along_an_edge_leave_no_pinhole():
    """Two faces whose common edge is not the same numbers in both (a hairline apart, through pixel centres): every
    pixel centre along it is on one of them; a centre a tenth of a pixel outside a face is not on it."""
    a = np.array([[2.5, 2.5], [40.5, 40.5], [2.5, 40.5]])                  # its long edge runs through pixel centres
    b = np.array([[2.5 + 3e-4, 2.5 - 3e-4], [40.5 + 3e-4, 40.5 - 3e-4], [40.5, 2.5]])      # the same edge, 0.0004 px off
    zb = np.full((48, 48), np.inf)
    tb = np.full((48, 48), -1, np.int64)
    raster_tris(np.concatenate([a, b]), np.full(6, 10.0), np.array([[0, 1, 2], [3, 4, 5]]), 48, 48, zb, tb)
    assert (tb[np.arange(3, 40), np.arange(3, 40)] >= 0).all()
    zb = np.full((48, 48), np.inf)
    tb = np.full((48, 48), -1, np.int64)
    raster_tris(np.array([[10.6, 2.0], [10.6, 30.0], [30.0, 16.0]]), np.full(3, 10.0), np.array([[0, 1, 2]]), 48, 48, zb, tb)
    assert (tb[:, 10] == -1).all() and tb[16, 11] == 0                      # column 10's centres are 0.1 px outside


def test_a_pinhole_is_closed_in_front_of_what_stands_behind():
    a = np.array([[2.5, 2.5], [40.5, 40.5], [2.5, 40.5]])
    b = np.array([[2.5 + 3e-4, 2.5 - 3e-4], [40.5 + 3e-4, 40.5 - 3e-4], [40.5, 2.5]])
    far = np.array([[0.0, 0.0], [48.0, 0.0], [0.0, 96.0]])               # another building, 40 m behind, over all of it
    zb = np.full((48, 48), np.inf)
    tb = np.full((48, 48), -1, np.int64)
    raster_tris(np.concatenate([a, b, far]), np.r_[np.full(6, 10.0), np.full(3, 50.0)], np.arange(9).reshape(3, 3), 48, 48, zb, tb)
    k = np.arange(3, 40)
    assert (tb[k, k] <= 1).all() and (tb[k, k] >= 0).all() and np.allclose(zb[k, k], 10.0)


def _ridge(beyond=None):
    """A roof's near slope and, behind it, its far slope: both end at the ridge, 0.004 px left of a column of pixel
    centres. beyond: where another roof, level with the ridge, starts to the right of it (px), if there is one."""
    x = 20.496
    near = [[x, 2.0], [x, 40.0], [2.0, 20.0]]
    hidden = [[x, 2.0], [x, 40.0], [5.0, 20.0]]
    other = [] if beyond is None else [[beyond, 2.0], [beyond, 40.0], [40.0, 20.0]]
    P = np.array(near + hidden + other)
    D = np.array([10.0, 10.0, 8.0, 10.0, 10.0, 14.0] + [10.0] * len(other))   # past the ridge the far slope's plane is in front
    zb = np.full((48, 48), np.inf)
    tb = np.full((48, 48), -1, np.int64)
    raster_tris(P, D, np.arange(len(P)).reshape(-1, 3), 48, 48, zb, tb)
    return zb, tb


def test_a_hidden_face_does_not_come_through_past_its_edge():
    """Past the ridge the far slope's plane carries on in front of the roof beyond: the pixels there stay that roof's."""
    zb, tb = _ridge(beyond=20.496)
    assert (tb[4:38, 20] == 2).all() and np.allclose(zb[4:38, 20], 10.0)
    assert (tb[18:22, 12] == 0).all()                                      # and the near slope is in front of the far one


def test_an_outline_is_not_grown():
    """Nothing beyond the ridge: the centres 0.004 px past it are on no face, as without a margin."""
    zb, tb = _ridge()
    assert (tb[:, 20] == -1).all() and (tb[18:22, 19] == 0).all()


def test_a_gap_goes_to_a_face_that_is_seen():
    """The roof beyond starts 0.0004 px past the centres: they are in a gap, and go to the near slope or to that
    roof, never to the far slope behind the ridge."""
    zb, tb = _ridge(beyond=20.5004)
    assert np.isin(tb[4:38, 20], [0, 2]).all() and np.allclose(zb[4:38, 20], 10.0, atol=0.01)


def test_a_gap_beside_a_hair_thin_face_is_closed_by_the_other():
    """A strip 0.03 px wide lies 0.0006 px past the centres, a roof ends 0.0002 px before them: the strip is the
    gap's other side, and the roof takes the pixels (the strip's own plane is not to be trusted outside it)."""
    roof = [[20.4998, 2.0], [20.4998, 40.0], [2.0, 20.0]]
    strip = [[20.5006, 2.0], [20.5006, 40.0], [20.5306, 40.0]]
    P = np.array(roof + strip)
    D = np.array([10.0, 10.0, 8.0, 10.0, 10.0, 30.0])                    # the strip is seen nearly edge-on: 20 m deep
    zb = np.full((48, 48), np.inf)
    tb = np.full((48, 48), -1, np.int64)
    raster_tris(P, D, np.arange(6).reshape(2, 3), 48, 48, zb, tb)
    assert (tb[4:38, 20] == 0).all() and np.allclose(zb[4:38, 20], 10.0, atol=0.01)


def test_a_face_seen_edge_on_writes_no_depth_outside_its_own():
    """A wall in plan: a line as tall as the building, a hair off straight, running through cell centres beside a
    roof. No cell gets a depth outside the faces' own (as the shadow height map draws tops: depth = -z)."""
    roof = np.array([[2.5, 2.0], [2.5, 40.0], [30.0, 20.0]])
    wall = np.array([[2.5 - 2e-7, 2.0], [2.5 + 2e-7, 40.0], [2.5 - 2e-7, 40.0]])           # 4e-7 px wide, 38 px long
    P = np.concatenate([roof, wall])
    D = -np.array([20.0, 20.0, 24.0, 0.0, 20.0, 20.0])                    # the roof at 20 to 24 m, the wall 0 to 20 m
    zb = np.full((48, 48), np.inf)
    tb = np.full((48, 48), -1, np.int64)
    raster_tris(P, D, np.array([[0, 1, 2], [3, 4, 5]]), 48, 48, zb, tb)
    on = tb >= 0
    assert on[20, 2] and on[20, 10]                                        # column 2's centres are on the roof's edge
    assert (zb[on] >= -24.0 - 0.1).all() and (zb[on] <= 0.1).all()
    rng = np.random.default_rng(3)
    for _ in range(200):                                                   # any thin face, any place
        a = rng.uniform(4, 44, 2)
        b = a + rng.uniform(-30, 30, 2)
        c = a + (b - a) * rng.uniform(0, 1) + rng.normal(0, 10 ** rng.uniform(-8, -1), 2)
        d = rng.uniform(-50, 50, 3)
        zb = np.full((48, 48), np.inf)
        tb = np.full((48, 48), -1, np.int64)
        raster_tris(np.array([a, b, c]), d, np.array([[0, 1, 2]]), 48, 48, zb, tb)
        span = d.max() - d.min()
        assert (zb[tb >= 0] >= d.min() - 0.03 * span - 1e-6).all() and (zb[tb >= 0] <= d.max() + 0.03 * span + 1e-6).all()


def test_ellipsoid_front_is_nearer_by_its_radius():
    C = np.array([[77500.0, 75000.0, 300.0]])
    px, py, d = project(*C[0])
    tile = SmallTile(int(px) - 24, int(py) - 24)
    zb = np.full((48, 48), np.inf)
    ib = np.full((48, 48), -1, np.int64)
    nb = np.zeros((48, 48, 3))
    raster_ellipsoids(C, np.array([2.0]), np.array([2.0]), tile, zb, ib, nb)
    r, c = int(py) - tile.py0, int(px) - tile.px0
    assert abs(zb[r, c] - (d - 2.0)) < 0.05
    assert np.allclose(np.linalg.norm(nb[ib >= 0], axis=1), 1)


def test_the_height_map_holds_a_deck_taller_than_its_usual_units():
    """A deck 74 to 75.2 m over the ground (the Red Bridge): the structure unit grows so that both are stored whole,
    under the ceiling; a map of low things keeps light.json's units."""
    from v2.layers.light import CEILING, LIGHT
    hm = HeightMap(0, 0, 0.5, (20, 20), 240)
    hm.terrain[:] = 245
    hm.b_top[2:6, 2:6] = 12.0
    hm.s_top[10:14, :] = 75.2
    hm.s_bot[10:14, :] = 74.2
    hm.whole_cells()
    assert hm.units == {k: LIGHT["heightmap"][k] for k in hm.units}
    hm.fit_units()
    assert hm.units["building_unit_m"] == LIGHT["heightmap"]["building_unit_m"] and hm.units["structure_unit_m"] == 0.3
    A, B = hm.encode()
    assert B[..., 1].max() <= CEILING and B[..., 2].max() < B[..., 1].max()
    back = HeightMap.decode(A, B, 0, 0, 0.5, 240, hm.encoding())
    assert 75.2 <= back.s_top[12, 5] <= 75.5 and 73.9 <= back.s_bot[12, 5] <= 74.2 and back.b_top[3, 3] == 12.0
    assert hm.encoding()["step_m"] == LIGHT["heightmap"]["step_m"]


def test_shadow_of_a_tower_points_away_from_the_sun():
    hm = HeightMap(0, 0, 0.5, (200, 200), 200)
    hm.terrain[:] = 250
    hm.b_top[90:110, 90:110] = 20                      # a 10 x 10 m tower, 20 m tall, centre (50, 50)
    hm.whole_cells()
    pts = {"north": (50, 70), "south": (50, 30), "east": (70, 50), "west": (30, 50)}
    for az, shaded in ((180, "north"), (90, "west"), (270, "east"), (0, "south")):
        for k, (e, n) in pts.items():
            s = shadow_ref(hm, np.array([e]), np.array([n]), np.array([250.0]), az, 40)[0]
            assert s == (1.0 if k == shaded else 0.0), (az, k, s)
    assert shadow_ref(hm, np.array([5.0]), np.array([5.0]), np.array([250.0]), 180, -3)[0] == 1.0   # night


def test_look_grade_is_a_projection():
    from v2.checks.g1_checks import look_grade
    c = np.random.default_rng(2).uniform(0, 1, (5000, 3))
    once = look_grade(c)
    assert np.abs(look_grade(once) - once).max() < 1e-9


def test_seam_check_finds_a_seam_and_nothing_else():
    from v2.checks.g1_checks import seams_of
    P = {"seam_de_max": 3.0, "seam_run": 3}
    rng = np.random.default_rng(3)
    base = (rng.normal(150, 4, (512, 512, 3))).clip(0, 255)
    tiles = {"0_0": base, "1_0": base.copy()}
    ok = np.ones((512, 512), bool)
    bad, _, _ = seams_of(lambda n: (tiles[n], ok), set(tiles), P)
    assert bad == 0
    tiles["1_0"] = (base + 12).clip(0, 255)
    bad, _, _ = seams_of(lambda n: (tiles[n], ok), set(tiles), P)
    assert bad >= 3
    ctrl, _, _ = seams_of(lambda n: (tiles[n], ok), set(tiles), P, at=256)
    assert ctrl == 0


def road_scene(crossing="zebra", cls="secondary"):
    """A two-lane street running east through a tile's plan canvas, a footway crossing it: (renderer, canvas, the
    street's centre point)."""
    from shapely import STRtree
    from shapely.geometry import LineString

    from v2.layers.common import Tile
    from v2.layers.render import DU, Canvas, Renderer
    cv = Canvas(Tile(0, 0, apron=0), 0.0, 40.0)
    u, f = cv.u0 + 256 * DU, cv.f0 + 160 * DU
    c = np.array([cv.oe + (u - f) * R2, cv.on + (u + f) * R2])
    street = LineString([c + (-25, 0), c + (25, 0)])
    walk = LineString([c + (5, -6), c + (5, 6)])
    R = Renderer.__new__(Renderer)
    R.__dict__["edges"] = [
        {"mode": "road", "cls": cls, "width": 6.5, "lanes": 2, "oneway": False},
        {"mode": "path", "cls": "footway", "width": 2.0, "lanes": 0, "oneway": False, "crossing": crossing}]
    R.__dict__["surfaces"] = [(0, "road", street.buffer(3.25, cap_style="flat"), street, False),
                             (1, "path", walk.buffer(1.0, cap_style="flat"), walk, False)]
    R.__dict__["surface_tree"] = STRtree([s[2] for s in R.surfaces])
    return R, cv, c


def test_a_marked_crossing_is_striped_on_the_carriageway_only():
    from v2.layers.common import CLASS, pal
    white = np.round(pal("transport", "lane_dash")).astype(int)
    R, cv, c = road_scene()
    rgb, ids, _ = R._draw_transport(cv, bridge=False)
    is_white = (np.abs(rgb.astype(int) - white).max(-1) == 0)
    px = lambda p: tuple(int(v) for v in np.floor(cv.xy(p[0], p[1]))[::-1])        # noqa: E731
    along = [is_white[px(c + (5, d))] for d in np.arange(-2.9, 2.9, 0.125)]        # across the street, on the walk
    runs = np.flatnonzero(np.diff(np.r_[0, np.array(along, int), 0]) == 1)
    assert 5 <= len(runs) <= 7                                                    # bars of 0.5 m every metre
    assert 0.35 < np.mean(along) < 0.65
    assert is_white[(ids & 255) != CLASS["road"]].sum() == 0                      # nothing striped off the asphalt
    assert not any(is_white[px(c + (5, d))] for d in (-5.0, 5.0))                 # the footway beyond the kerbs
    assert not is_white[px(c + (-10, 1.5))]                                       # the street away from the crossing
    R2_, cv2, c2 = road_scene(crossing="")
    rgb2, _, _ = R2_._draw_transport(cv2, bridge=False)
    w2 = (np.abs(rgb2.astype(int) - white).max(-1) == 0)
    assert not any(w2[px(c2 + (5, d))] for d in np.arange(-2.9, 2.9, 0.125) if abs(d) > 0.3)   # unmarked: no stripes


def test_streets_have_a_kerb_and_driveways_do_not():
    from v2.layers.common import pal
    from v2.layers.render import KERB_M
    kerb = np.round(pal("transport", "kerb")).astype(int)
    px = lambda cv, p: tuple(int(v) for v in np.floor(cv.xy(p[0], p[1]))[::-1])   # noqa: E731
    for cls, want in (("secondary", True), ("residential", True), ("service", False), ("track", False)):
        R, cv, c = road_scene(crossing="", cls=cls)
        if cls != "secondary":
            R.surfaces[0] = (0, "road_minor") + R.surfaces[0][2:]
        rgb, _, _ = R._draw_transport(cv, bridge=False)
        at = rgb[px(cv, c + (-10, 3.25 + KERB_M / 2))].astype(int)
        assert (np.abs(at - kerb).max() == 0) == want, cls
        assert np.abs(rgb[px(cv, c + (-10, 2.5))].astype(int) - kerb).max() > 20    # the carriageway keeps its width


def test_asphalt_is_a_soft_wash_without_grain():
    from v2.layers import detail
    e, n = np.meshgrid(np.arange(0, 60, 0.125), np.arange(0, 60, 0.125))
    f = detail.asphalt(e, n)
    assert abs(f.mean() - 1) < 0.01 and 0.01 < f.std() < 0.04
    assert np.abs(np.diff(f, axis=1)).max() < 0.004 and np.abs(np.diff(f, axis=0)).max() < 0.004   # pixel to pixel


def test_the_shadow_height_map_is_read_between_its_cells():
    from v2.layers.light import hm_at
    hm = HeightMap(0.0, 0.0, 0.5, (40, 40), 240.0)
    hm.terrain[:] = 250.0
    hm.terrain[:, 20:] = 252.0
    for i in range(40):                                   # a building whose edge runs askew to the grid
        hm.b_top[i, : 8 + i // 3] = 9.0
    hm.whole_cells()
    T, bt, *_ = hm_at(hm, np.array([9.75, 10.0, 10.25]), np.array([5.25, 5.25, 5.25]))
    assert np.allclose(T, [250.0, 251.0, 252.0])          # the ground between two cells, not a step
    # along a row, the building's edge moves evenly with the row and not in steps of a cell
    n = np.linspace(2.0, 18.0, 65)
    e = np.linspace(0.0, 12.0, 961)
    edge = np.array([e[np.flatnonzero(hm_at(hm, e, np.full(len(e), v))[1] > 0)[-1]] for v in n])
    assert (np.diff(edge) >= -1e-9).all() and np.diff(edge).max() < 0.26
    assert np.unique(np.round(edge, 2)).size > 20


def test_an_edge_askew_to_the_grid_is_read_where_it_is():
    """A building whose wall runs askew: with each cell's cover stored, the edge read from the map is the wall's own
    line to within 7 cm; with whole cells it wanders by more than 10 (the owner, 30 Nov 2026: "shadows
    are not smooth")."""
    from v2.layers.light import COVER, hm_at
    hm = HeightMap(0.0, 0.0, 0.5, (60, 60), 240.0)
    hm.terrain[:] = 250.0
    slope, at = 0.37, 9.3                                  # the building lies west of the line e = at + slope * n
    sub = (np.arange(8) + 0.5) / 8
    ee = (np.arange(60)[None, :, None, None] + sub[None, None, None, :]) * 0.5
    nn = (np.arange(60)[:, None, None, None] + sub[None, None, :, None]) * 0.5
    cov = (ee < at + slope * nn).mean((2, 3))
    hm.b_cov = np.round(cov * COVER) / COVER
    hm.b_top = np.where(hm.b_cov > 0, 9.0, 0.0)
    n = np.linspace(4.0, 26.0, 89)
    e = np.linspace(8.0, 22.0, 2801)
    edge = np.array([e[np.flatnonzero(hm_at(hm, e, np.full(len(e), v))[1] > 0)[-1]] for v in n])
    assert np.abs(edge - (at + slope * n)).max() < 0.07
    whole = HeightMap(0.0, 0.0, 0.5, (60, 60), 240.0)
    whole.terrain[:] = 250.0
    whole.b_top = np.where(cov > 0.5, 9.0, 0.0)
    whole.whole_cells()
    was = np.array([e[np.flatnonzero(hm_at(whole, e, np.full(len(e), v))[1] > 0)[-1]] for v in n])
    assert np.abs(was - (at + slope * n)).max() > 0.1


def test_cover_and_a_crowns_rim_are_stored_and_read_back():
    from v2.layers.light import COVER
    hm = HeightMap(0, 0, 0.5, (8, 8), 240)
    hm.terrain[:] = 245
    hm.b_top[1, 1:4] = 6.0; hm.b_cov[1, 1:4] = [1.0, 7 / COVER, 0.01]
    hm.s_top[3, 1:3] = 5.0; hm.s_bot[3, 1:3] = 4.0; hm.s_cov[3, 1:3] = [1.0, 4 / COVER]
    hm.t_top[5, 1] = 6.0; hm.t_bot[5, 1] = 3.0                  # a crown's cell
    hm.t_top[5, 2] = 4.3; hm.t_bot[5, 2] = 4.6                  # its rim: the bottom over the top
    A, B = hm.encode()
    back = HeightMap.decode(A, B, 0, 0, 0.5, 240, hm.encoding())
    assert np.allclose(back.b_cov[1, 1:4], [1.0, 7 / COVER, 1 / COVER])     # a cell with a height has some cover
    assert np.allclose(back.s_cov[3, 1:3], [1.0, 4 / COVER]) and back.b_cov[0, 0] == 0 and back.s_cov[1, 1] == 0
    assert back.t_top[5, 1] >= 6.0 and back.t_bot[5, 1] <= 3.0              # a crown is rounded outwards
    assert back.t_top[5, 2] <= 4.3 and back.t_bot[5, 2] >= 4.6 and back.t_top[5, 2] > 0   # and so is its rim


def test_a_crown_ends_at_its_rim_and_a_small_one_keeps_its_middle():
    """A crown in the height map, read between the cells: it is as wide as the crown (not as its cells), and a
    crown hardly wider than a cell is still there."""
    import types
    import shapely
    from v2.layers.light import build_heightmap, hm_at
    C = np.array([[30.3, 30.1, 258.0], [50.2, 30.4, 255.0]])
    R = types.SimpleNamespace(scene=types.SimpleNamespace(polygon=shapely.box(20, 20, 60, 40), z_range=(250.0, 260.0)),
                              hf=types.SimpleNamespace(sample=lambda E, N: np.full(np.shape(E), 250.0)),
                              tree_geo={"C": C, "r": np.array([3.3, 0.6]), "b": np.array([2.5, 0.8])}, building_meshes=None)
    hm = build_heightmap(R, sources=("terrain", "trees"))
    back = type(hm).decode(*hm.encode(), hm.e0, hm.n0, hm.step, hm.zbase, hm.encoding())
    for m in (hm, back):
        for a in np.linspace(0, 2 * np.pi, 16, endpoint=False):
            d = np.linspace(0.0, 6.0, 601)
            _, _, tt, tb, *_ = hm_at(m, C[0, 0] + d * np.cos(a), C[0, 1] + d * np.sin(a))
            end = d[np.flatnonzero(tt - tb > 0)[-1]]
            assert abs(end - 3.3) < 0.3, (a, end)               # with whole cells: up to half a cell and more either way
        _, _, tt, tb, *_ = hm_at(m, C[1:, 0], C[1:, 1])
        assert (tt - tb)[0] > 0.5                                # the small crown's middle


def test_a_shadows_far_edge_is_where_the_roofs_edge_throws_it():
    """A tower 20 m tall with the sun 40 degrees up in the south: its shadow ends 20 / tan(40) = 23.8 m north of
    its north wall. The march's steps are 1.2 m apart there; an interval that may hold the roof's edge is read at
    more points, so the end is found to a fifth of that and does not come and go with the distance."""
    import math
    hm = HeightMap(0, 0, 0.5, (240, 200), 200)
    hm.terrain[:] = 250
    hm.b_top[60:80, 90:110] = 20
    hm.whole_cells()
    far = 40.0 + 20.0 / math.tan(math.radians(40))             # the north wall is at n = 40
    n = np.linspace(far - 3.0, far + 3.0, 241)
    for e in (47.0, 50.0, 53.0):
        s = shadow_ref(hm, np.full(n.shape, e), n, np.full(n.shape, 250.0), 180, 40)
        end = n[np.flatnonzero(s > 0)[-1]]
        # the ray's height carries the march's bias (0.3 m), which shortens the shadow by 0.3 / tan(40) = 0.36 m
        assert abs(end - (far - 0.36)) < 0.3, (e, end, far)
        assert (np.diff(s) <= 0).all()                           # one edge: shadow, then light


def test_a_wall_is_not_shadowed_by_its_own_cells():
    hm = HeightMap(0.0, 0.0, 0.5, (60, 60), 240.0)
    hm.terrain[:] = 250.0
    hm.b_top[20:40, 20:40] = 10.0                          # a block from 10 to 20 m east and north
    hm.b_id[20:40, 20:40] = 0
    hm.whole_cells()
    n = np.linspace(11.0, 19.0, 33)
    wall = np.column_stack([np.full(33, 20.0), n])         # its east wall, lit by a sun in the south-east
    out = np.tile([1.0, 0.0, 0.0], (33, 1))
    for z in (252.0, 256.0, 259.0):
        s = shadow_ref(hm, wall[:, 0], wall[:, 1], np.full(33, z), 120, 35, normal=out)
        assert s.sum() == 0


def test_a_polygon_is_filled_the_same_wherever_the_canvas_begins():
    """A tile and its neighbour must draw the same border (S-ground): the fill is the exact test of each pixel's
    centre, whatever lies off the canvas and whatever whole-pixel shift the canvas has."""
    import shapely
    from PIL import Image
    from shapely.geometry import Polygon
    from v2.layers.render import fill_geom
    rng = np.random.default_rng(1)
    X, Y = np.meshgrid(np.arange(64) + 0.5, np.arange(64) + 0.5)
    n = 0
    for it in range(300):
        pts = rng.uniform(-300, 400, (int(rng.integers(3, 9)), 2)) if it % 2 else rng.uniform(-20, 90, (5, 2))
        c = pts.mean(0)
        pts = pts[np.argsort(np.arctan2(*(pts - c).T[::-1]))]
        P = Polygon(pts, [Polygon((pts - c) * 0.4 + c).exterior.coords]) if it % 3 == 0 else Polygon(pts)
        if not P.is_valid:
            continue
        sx, sy = int(rng.integers(0, 200)), int(rng.integers(0, 200))
        A = Image.new("L", (64, 64), 0)
        fill_geom(A, P, 1)
        B = Image.new("L", (104 + sx, 104 + sy), 0)
        fill_geom(B, shapely.transform(P, lambda a: a + [sx, sy]), 1)
        assert (np.asarray(A) == np.asarray(B)[sy:sy + 64, sx:sx + 64]).all()
        assert (shapely.contains_xy(P, X, Y) == (np.asarray(A) > 0)).all()
        n += 1
    assert n > 250


def test_walls_are_continued_down_where_the_ground_lies_under_the_base():
    from v2.layers.geometry import tri_normals, wall_skirts
    p = {"min_gap_m": 0.1, "sample_m": 0.5, "outside_m": 0.5, "below_m": 0.5}
    sq = [[0, 0], [10, 0], [10, 10], [0, 10], [0, 0]]
    yard = [[4, 4], [4, 6], [6, 6], [6, 4], [4, 4]]
    blds = [{"ground_z": 100.0, "footprint": [[sq, yard]]},                    # on a slope falling to the east
            {"ground_z": 100.0, "footprint": [[[[x + 50, y] for x, y in sq]]]}]  # on flat ground at its base
    ground = lambda e, n: np.where(np.asarray(e) < 40, 100.0 - 0.3 * np.asarray(e), 100.0)   # noqa: E731
    V, T, tb, gaps = wall_skirts(blds, ground, p)
    assert np.allclose(gaps, [3.15, 0.0])                                      # 10.5 m east of the top: 0.5 m outside
    assert set(tb) == {0}                                                      # the flat one gets no face
    assert np.allclose(V[:, 2].max(), 100.0)                                   # every face hangs from the base
    # the east wall reaches under its lowest ground; the west wall, on ground at the base, has no face
    east = np.isclose(V[:, 0], 10).reshape(-1, 4).all(1)
    assert east.sum() == 1 and np.isclose(V.reshape(-1, 4, 3)[east][0][:, 2].min(), 100 - 3.15 - 0.5)
    assert not np.isclose(V[:, 0], 0).reshape(-1, 4).all(1).any()
    # the faces look out: away from the middle of the building, and into the yard on the yard's ring
    n, _ = tri_normals(V, T)
    cen = V[T].mean(1)
    yard_face = (np.abs(cen[:, 0] - 5) <= 1.01) & (np.abs(cen[:, 1] - 5) <= 1.01)
    out = ((cen[:, :2] - 5.0) * n[:, :2]).sum(1)
    assert yard_face.any() and (out[~yard_face] > 0).all() and (out[yard_face] < 0).all()
    assert np.allclose(n[:, 2], 0)


def test_supports_mesh_draws_arches_piers_and_the_red_bridges_legs():
    """The supports of scene structures as surfaces: each arch its two faces and its barrel, each pier a box down
    to its foot, a low deck's sides to the ground; a frame its girder and four legs from foot to girder."""
    from v2.layers import geometry as G
    from v2.layers.common import CLASS
    line = [[float(x), 0.0, 300.0, 300.0 - 10.0 * (10 < x < 40)] for x in np.arange(0, 50.5, 0.5)]
    st = {"supports": [{"edges": [7], "spine": 7, "length_m": 50.0, "width_m": 4.0, "crown_m": 0.3, "line": line,
                        "arches": [{"t": [10.0, 24.0], "rise_m": 7.0}, {"t": [26.0, 40.0], "rise_m": 7.0}],
                        "piers": [{"t": [24.0, 26.0], "foot_z": 290.0}], "walls": [[0, 4]]}],
          "frames": [{"edges": [8], "axis": [1.0, 0.0], "colour": "structures.red_bridge",
                      "girder": {"width_m": 10.0, "line": [[0.0, 20.0, 339.0, 335.0], [100.0, 20.0, 339.0, 335.0]]},
                      "legs": [{"top": [40.0, 20.0, 335.0], "foot": [20.0, 20.0, 300.0], "top_m": [6.0, 4.0], "foot_m": [3.0, 3.0]}],
                      "footings": [{"e": 20.0, "n": 20.0, "ground_z": 300.0, "size_m": [6.0, 4.0, 2.5]}]}]}
    by_id = {7: (0, {"id": 7}), 8: (1, {"id": 8})}
    M = G.Mesh()
    G.supports_mesh(M, st, by_id)
    m = M.done()
    V, T, cls, obj = m["V"], m["T"], m["cls"], m["obj"]
    arch = V[T[(cls == CLASS["arch"]) & (obj == 0)]]
    assert len(arch) == 2 * 3 * 32 * 2                                   # two arches: two faces and a barrel, 32 quads each
    assert abs(arch[:, :, 2].max() - 300.0) < 1e-6 and abs(arch[:, :, 2].min() - (300.0 - 0.3 - 7.0)) < 1e-6
    pier = V[T[(cls == CLASS["pier"]) & (obj == 0)]]
    assert abs(pier[:, :, 2].min() - 289.6) < 1e-6 and abs(pier[:, :, 2].max() - 300.0) < 1e-6
    assert pier[:, :, 0].min() == 24.0 and pier[:, :, 0].max() == 26.0
    leg = V[T[(cls == CLASS["pier"]) & (obj == 1)]]
    assert leg[:, :, 2].min() <= 299.5 and abs(leg[:, :, 2].max() - 335.5) < 1e-6
    red = {k for k in m["col_keys"] if k.startswith("structures.red_bridge")}
    assert red and "structures.stone" in m["col_keys"]
    M2 = G.Mesh()
    G.supports_mesh(M2, st, by_id, edge_ok=lambda e: e["id"] != 7)       # a way that is not drawn has no arches
    assert not (M2.done()["obj"] == 0).any()


def _flat_art(name="roof_flat_gravel", size=(20.0, 10.0), step=None):
    """Method A's roof painter on one building with a level roof `size` m at 310 m (and, with `step`, a second level
    part beside it, `step` m higher)."""
    from types import SimpleNamespace
    from v2.layers.art_a import ArtA
    w, d = size
    V = [[0, 0, 310], [w, 0, 310], [w, d, 310], [0, d, 310]]
    T = [[0, 1, 2], [0, 2, 3]]
    if step:
        V += [[w, 0, 310 + step], [w + 6, 0, 310 + step], [w + 6, d, 310 + step], [w, d, 310 + step]]
        T += [[4, 5, 6], [4, 6, 7]]
    A = object.__new__(ArtA)
    A.bmesh = {"V": np.array(V, float), "T": np.array(T), "obj": np.zeros(len(T), int), "kind": np.ones(len(T), int)}
    A._levels = {}
    A.styles = [SimpleNamespace(roof_name=name)]
    return A


def test_a_flat_roof_has_a_pale_rim_round_each_level_and_a_surface_inside():
    from v2.layers.art_a import B, FLAT_ROOF as F
    A = _flat_art(step=3.0)
    lines, ax, wide = A.roof_levels(0)
    assert wide and abs(lines.length - (2 * 30 + 2 * 16)) < 1e-6         # both levels' own outlines, the step twice
    assert abs(abs(ax[0]) - 1) < 1e-9
    x, y = np.meshgrid(np.arange(0.05, 20, 0.1), np.arange(0.05, 10, 0.1))
    P = np.column_stack([x.ravel(), y.ravel(), np.full(x.size, 310.0)])
    base = np.tile(B("roof_flat_gravel"), (len(P), 1))
    rgb = base.copy()
    on_rim = A.flat_roofs(rgb, np.zeros(len(P), int), P, np.ones(len(P), bool))
    d = np.minimum.reduce([P[:, 0], 20 - P[:, 0], P[:, 1], 10 - P[:, 1]])
    rim, line, inside = d < F["rim_m"] - 0.01, (d > F["rim_m"] + 0.01) & (d < F["rim_m"] + F["line_m"] - 0.01), d > 1.0
    assert np.allclose(rgb[rim], B("roof_rim"))
    assert on_rim[rim].all() and not on_rim[d > F["rim_m"] + 0.01].any()    # the rim's pixels: a material of their own
    plain = base.copy()                                                  # a part's top: the surface, no rim
    assert not A.flat_roofs(plain, np.zeros(len(P), int), P, np.ones(len(P), bool), rim=False).any()
    assert not np.isclose(plain, B("roof_rim")).all(1).any()
    assert (rgb[line].sum(1) < 0.8 * base[line].sum(1)).all()
    tone = rgb[inside].sum(1) / base[inside].sum(1)                      # gravel: flecked about the roof's own colour
    assert abs(np.median(tone) - 1) < 0.03 and tone.std() > 0.02 and np.abs(tone - 1).max() <= F["gravel_tone"] / 2 + 1e-9
    out = base.copy()                                                    # pixels that are not level roof are left
    A.flat_roofs(out, np.zeros(len(P), int), P, np.zeros(len(P), bool))
    assert (out == base).all()


def test_a_narrow_flat_roof_has_no_rim_and_a_membrane_roof_has_seams():
    from v2.layers.art_a import B, FLAT_ROOF as F
    A = _flat_art(name="roof_flat", size=(12.0, 2.0))                    # 2 m wide: the rim would be most of it
    assert not A.roof_levels(0)[2]
    x, y = np.meshgrid(np.arange(0.05, 12, 0.1), np.arange(0.05, 2, 0.1))
    P = np.column_stack([x.ravel(), y.ravel(), np.full(x.size, 310.0)])
    base = np.tile(B("roof_flat"), (len(P), 1))
    rgb = base.copy()
    A.flat_roofs(rgb, np.zeros(len(P), int), P, np.ones(len(P), bool))
    assert not np.isclose(rgb, B("roof_rim")).all(1).any()
    seam = np.isclose(rgb, base * F["seam"]).all(1)
    assert 0 < seam.mean() < 0.2 and (np.isclose(rgb, base).all(1) | seam).all()


def test_a_flat_roofs_own_colour_is_the_larger_part_of_every_patch_of_it():
    """Stones and tufts are dots on the roof's colour: the middle tone of a small roof, or of the part of one in a
    shadow, is the roof's own (L5.1; with whole cells toned a planted roof of 150 pixels read 16% apart)."""
    from v2.layers.art_a import B, FLAT_ROOF as F
    for name, cell in (("roof_flat_gravel", F["gravel_m"]), ("roof_flat_green", F["tuft_m"])):
        A = _flat_art(name=name, size=(12.0, 2.0))                       # narrow: the surface alone, no rim
        x, y = np.meshgrid(np.arange(0.03, 12, 0.06), np.arange(0.03, 2, 0.06))
        P = np.column_stack([x.ravel(), y.ravel(), np.full(x.size, 310.0)])
        base = np.tile(B(name), (len(P), 1))
        rgb = base.copy()
        A.flat_roofs(rgb, np.zeros(len(P), int), P, np.ones(len(P), bool))
        tone = (rgb.sum(1) / base.sum(1)).reshape(x.shape)
        on = ~np.isclose(tone, 1)
        assert abs(on.mean() - F["dot_share"]) < 0.06 and (tone < 1).any() and (tone > 1).any()
        w = int(round(3 * cell / 0.06))                                  # every patch three cells long, 2 m wide
        for j in range(0, x.shape[1] - w, 5):
            patch = tone[:, j:j + w]
            assert np.median(patch) == 1.0 and (~np.isclose(patch, 1)).mean() < 0.5


def test_a_roof_by_higher_ground_casts_no_shadow_over_itself():
    """The shadow height map by a wall: a building whose ground lies 20 m under the ground outside its wall (a house
    against a cliff, its roof over the cliff's top). Read between the cells, the building's top must not stand over
    its roof."""
    from v2.layers.light import HeightMap, hm_at, level_at_walls
    hm = HeightMap(0.0, 0.0, 0.5, (40, 40), 0.0)
    terrain = np.full((40, 40), 20.0)
    top = np.full((40, 40), np.nan)
    terrain[10:30, 10:30] = 0.0                              # the ground under the house
    top[10:30, 10:30] = 25.0                                 # its roof: 5 m over the ground outside
    e = np.linspace(4.0, 16.0, 241)
    n = np.full(e.shape, 10.0)
    hm.terrain, hm.b_top = terrain, np.where(np.isfinite(top), top - terrain, 0)
    hm.whole_cells()
    T, b = hm_at(hm, e, n)[:2]
    assert (T + b).max() > 30.0                              # stored on its own ground: 10 m over the roof by the wall
    hm.terrain = level_at_walls(terrain, top)
    hm.b_top = np.where(np.isfinite(top), top - hm.terrain, 0)
    T, b = hm_at(hm, e, n)[:2]
    assert (T + b).max() <= 25.0 + 1e-6
    assert (hm.terrain[12:28, 12:28] == 0.0).all() and (hm.terrain[np.isnan(top)] == 20.0).all()
    low = level_at_walls(np.full((40, 40), 20.0), np.where(np.isfinite(top), 12.0, np.nan))   # a roof under the ground
    assert (low == 20.0).all()


def test_parapets_and_railings_are_left_out_of_the_shadow_height_map():
    """light.py cast_tris (the owner, 4 Dec 2026: "some shadows are weird"; a viaduct's parapet, thinner than a cell
    of the map, threw a toothed shadow along its deck): a structure's parapets and railings do not go into the
    height map; its deck, arches and piers do. A mesh without classes goes in whole."""
    import numpy as np
    from v2.layers.common import CLASS
    from v2.layers.light import cast_tris
    T = np.arange(12).reshape(4, 3)
    mesh = {"T": T, "cls": np.array([CLASS["deck"], CLASS["parapet"], CLASS["pier"], CLASS["parapet"]], np.int16)}
    assert cast_tris(mesh).tolist() == T[[0, 2]].tolist()
    assert cast_tris({"T": T}).tolist() == T.tolist()


def test_mesh_index_gives_what_the_whole_mesh_gave():
    """MeshIndex (6 Dec 2026): a tile's triangles, their order, their pixel coordinates and their depths are those
    of projecting the whole mesh and testing every triangle's box, as each tile did before."""
    from types import SimpleNamespace

    from v2.layers.common import cam, project
    from v2.layers.render import MeshIndex
    rng = np.random.default_rng(5)
    oe, on = cam()["origin_en"]
    k = 4000
    centre = np.column_stack([oe + rng.uniform(-300, 300, k), on + rng.uniform(-300, 300, k), rng.uniform(230, 330, k)])
    size = np.where(rng.random(k) < 0.02, 120.0, 2.0)[:, None, None]      # a few triangles cross several tiles
    V = (centre[:, None, :] + rng.uniform(-1, 1, (k, 3, 3)) * size).reshape(-1, 3)
    T = np.arange(3 * k).reshape(-1, 3)
    T[::7, 0] = T[1::7, 1][:len(T[::7])]                                  # corners shared between triangles
    V[T[11]] = np.nan                                                     # a triangle with no place
    M = {"V": V, "T": T}
    px, py, dd = project(V[:, 0], V[:, 1], V[:, 2])
    x0, x1, y0, y1 = np.nanmin(px), np.nanmax(px), np.nanmin(py), np.nanmax(py)
    index, seen = MeshIndex(M), 0
    tiles = [(512 * i, 512 * j, 512) for i in range(int(x0 // 512) - 1, int(x1 // 512) + 2)
             for j in range(int(y0 // 512) - 1, int(y1 // 512) + 2)]
    tiles += [(int(rng.uniform(x0, x1)), int(rng.uniform(y0, y1)), s) for s in (64, 300, 640, 1024) for _ in range(6)]
    for a, b, s in tiles:
        P = np.column_stack([px - a, py - b])
        x, y = P[T, 0], P[T, 1]
        with np.errstate(invalid="ignore"):
            sel = np.flatnonzero((x.max(1) >= 0) & (x.min(1) < s) & (y.max(1) >= 0) & (y.min(1) < s))
        got, P1, d1, T1 = index.on(SimpleNamespace(px0=a, py0=b, size=s))
        assert np.array_equal(got, sel)
        assert np.array_equal(P1[T1], P[T[sel]]) and np.array_equal(d1[T1], dd[T[sel]])
        seen += len(sel)
    assert seen > k                                                       # the tiles do hold the mesh
    empty = MeshIndex({"V": np.zeros((0, 3)), "T": np.zeros((0, 3), np.int64)}).on(SimpleNamespace(px0=0, py0=0, size=512))
    assert [len(a) for a in empty] == [0, 0, 0, 0]


def test_a_big_bare_slope_under_a_face_is_the_face():
    """cliffs.bare_slopes (6 Dec 2026): bare steep ground joined to a rock face is the face where the patch is big
    (a clad embankment), with its small gaps; a small patch, a green slope and a bare slope off the face stay."""
    from v2.layers import cliffs
    step = 0.5
    zone = np.zeros((400, 400), bool)
    zone[300:310, 20:380] = True                                          # a face along the top
    bare = np.zeros_like(zone)
    bare[200:300, 40:200] = True                                          # 50 m x 80 m of bare slope under it
    bare[240:246, 100:106] = False                                        # ... with a 3 m gap in it
    bare[290:300, 300:320] = True                                         # a small bare patch under the face
    bare[20:120, 40:200] = True                                           # as big, but not joined to a face
    add = cliffs.bare_slopes(zone, bare, step)
    assert add[200:300, 40:200].all() and not add[zone].any()
    assert not add[290:300, 300:320].any() and not add[20:120, 40:200].any()
    assert not cliffs.bare_slopes(zone, np.zeros_like(zone), step).any()


def test_steps_mesh_climbs_from_the_ground_to_the_doors():
    from v2.layers import geometry as G
    M = G.Mesh()
    wall = {"base": [[10.0, 0.0, 300.0], [0.0, 0.0, 300.0]], "normal": [0.0, 1.0],
            "steps": [{"u": 5.0, "w": 4.0, "top": 2.0, "n": 4, "tread": 0.3}]}
    G.steps_mesh(M, [wall, {"base": wall["base"], "normal": wall["normal"]}], lambda e, n: np.full(len(e), 301.2), 0)
    V = np.asarray(M.done()["V"])
    assert np.isclose(V[:, 2].max(), 302.0) and np.isclose(V[:, 1].max(), 1.2) and V[:, 1].min() > -1e-6
    assert np.isclose(V[:, 0].min(), 3.0) and np.isclose(V[:, 0].max(), 7.0)
    assert np.allclose(sorted({round(z, 3) for z in V[:, 2] if z > 301}), [301.4, 301.6, 301.8, 302.0])      # the lowest step is one rise up


def test_shadow_bands_match_one_grid_at_roofs_trees_and_structures(tmp_path):
    import shapely
    from types import SimpleNamespace
    from v2.layers.light import build_heightmap, encode_bands
    mesh = dict(V=np.array([[5., 3., 260.], [22., 3., 260.], [5., 27., 362.]]),
                T=np.array([[0, 1, 2]]), obj=np.array([9]))
    trees = dict(C=np.array([[7., 13., 262.]]), r=np.array([4.3]), b=np.array([3.5]))
    R = SimpleNamespace(scene=SimpleNamespace(polygon=shapely.box(0, 0, 40, 40), z_range=(250., 360.)),
                        hf=SimpleNamespace(sample=lambda E, N: 250. + E * .06 + N * .07),
                        tree_geo=trees, building_shell=mesh, structure_meshes=[], decks=mesh)
    full = build_heightmap(R)
    part, A, B = encode_bands(R, tmp_path, rows=61)
    assert full.encoding() == part.encoding()
    assert np.array_equal(full.b_id, part.b_id)
    for got, want in zip((A, B), full.encode()):
        np.testing.assert_array_equal(got, want)


def test_banded_ground_gradient_at_last_single_row():
    from v2.layers.raster import HeightField
    z = np.random.default_rng(42).normal(size=(1025, 23)).astype("f4")
    hf = HeightField(z, 0, 0, 0.5)
    y, x = np.gradient(z.astype(float), 0.5)
    np.testing.assert_array_equal(hf.gx, x.astype("f4"))
    np.testing.assert_array_equal(hf.gy, y.astype("f4"))


def test_crossing_on_a_raised_approach_requires_a_shared_node():
    from v2.layers.common import CLASS, pal
    r, cv, _ = road_scene()
    r.edges[0].update(a=1, b=2)
    r.edges[1].update(a=3, b=4)
    r.surfaces[0] = (*r.surfaces[0][:-1], True)
    separate, ids, _ = r._draw_transport(cv, bridge=True)
    r.edges[1]["a"] = 2
    joined, joined_ids, _ = r._draw_transport(cv, bridge=True)
    changed = (separate != joined).any(axis=-1)
    assert changed.any()
    np.testing.assert_array_equal(ids, joined_ids)
    assert ((ids[changed] & 255) == CLASS["road"]).all()
    assert (joined[changed] == np.round(pal("transport", "lane_dash"))).all()
