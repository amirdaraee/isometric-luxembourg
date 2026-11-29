"""Scene terrain: small deep pits inside paved squares are filled to the square's level (terrain.square_pits)."""
import numpy as np
from shapely.geometry import box

from v2.data.scene.terrain import fill_pits

P = {"min_depth_m": 1.0, "edge_m": 0.3, "max_area_m2": 150.0, "level_window_m": 20.0}
STEP = 0.5


def _ground():
    n, e = np.mgrid[0:200, 0:200] * STEP + STEP / 2                   # 100 m x 100 m, falling gently to the east
    return (300.0 - 0.01 * e).astype(np.float32), e, n


def test_a_small_deep_pit_in_a_square_is_filled_to_the_squares_level():
    z, e, n = _ground()
    flat = z.copy()
    stair = (np.abs(e - 50) < 2) & (np.abs(n - 50) < 3)               # 4 m x 6 m, 3 m deep
    z[stair] -= 3.0
    out, pits, cells = fill_pits(z, 0.0, 0.0, STEP, [box(20, 20, 80, 80)], P)
    assert pits == 1 and cells == stair.sum()
    assert np.abs(out - flat).max() < 0.05                            # the level, slope and all
    assert fill_pits(out, 0.0, 0.0, STEP, [box(20, 20, 80, 80)], P)[1:] == (0, 0)


def test_what_is_not_a_small_deep_pit_of_a_square_is_left():
    z, e, n = _ground()
    shallow = (np.abs(e - 40) < 2) & (np.abs(n - 40) < 2)             # a kerb's worth: 0.5 m
    wide = (np.abs(e - 60) < 8) & (np.abs(n - 60) < 8)                # 256 m2: a sunken court, not a stair
    outside = (np.abs(e - 10) < 2) & (np.abs(n - 10) < 2)             # deep, but not in the square
    z[shallow] -= 0.5; z[wide] -= 3.0; z[outside] -= 3.0
    out, pits, cells = fill_pits(z, 0.0, 0.0, STEP, [box(20, 20, 80, 80)], P)
    assert (pits, cells) == (0, 0) and np.array_equal(out, z)
    assert fill_pits(z, 0.0, 0.0, STEP, [], P)[1:] == (0, 0)


FREE = {"min_m": 0.5, "crust_m": 5.0, "crust_min_m": 1.0, "near_m": 5.0, "way_half_m": 2.5, "way_dz_m": 1.0,
        "way_smooth_m": 20.0, "way_grade_m": 5.0, "way_min_m2": 6.0, "covered_m": 2.0, "roof_gap_m": 0.5,
        "open_top_m2": 1000.0, "level_deg": 20.0, "ledge_m2": 8.0, "ledge_rim_m": 1.0, "terrace_m": 2.0, "margin_m": 1.5, "follow_m": 1.0}


def _cliff_house():
    """A plateau at 10 m with a drop to 0 m east of x = 12 m; the survey's ground runs over a house (x 4..10 m,
    y 6..16 m, base 2 m, its roof no lower than 8 m) that is built against the drop: a 2 m crust of the plateau
    stands between it and the drop."""
    from shapely.geometry import box
    step = 0.5
    z = np.full((48, 60), 10.0, np.float32)
    z[:, 24:] = 0.0
    return z, step, [(box(4, 6, 10, 16), 2.0, 8.0)]


def test_the_ground_gives_way_to_a_building_and_the_crust_before_it_goes():
    from v2.data.scene.terrain import free_buildings
    z, step, bases = _cliff_house()
    out, info = free_buildings(z, 0.0, 0.0, step, bases, [], FREE)
    assert (out <= z).all()                                    # never raises a cell
    assert out[14:30, 20:24].max() <= 2.0                      # the crust between the house and the drop is gone
    assert out[18:26, 18:20].max() <= 2.0                      # inside, by that wall: no ground laps over it
    assert out[12:32, 8:20].max() <= 8.0 - FREE["roof_gap_m"]  # inside: nowhere through the roof
    assert out[12:32, 8:20].min() >= 2.0                       # ... and no pit under the house
    assert (out[:, :4] == 10.0).all()                          # the wide plateau behind the house stays
    assert (out[:6, :20] == 10.0).all() and (out[40:, :20] == 10.0).all()   # ... and beside it
    assert info["buildings"] == 1 and info["cells"] == 12 * 20 and info["crust_cells"] > 0
    assert info["largest_m"] == 8.0


def test_ground_a_way_lies_on_is_not_taken_down_but_a_few_cells_are_no_ways_ground():
    from v2.data.scene.terrain import free_buildings
    z, step, bases = _cliff_house()
    way = [np.array([[11.0, 0.0], [11.0, 24.0]])]              # a path along the crust, at the plateau's height
    out, info = free_buildings(z, 0.0, 0.0, step, bases, way, FREE)
    assert (out[14:30, 20:24] == 10.0).all()                   # its ground stays
    assert out[12:32, 8:20].max() <= 8.0 - FREE["roof_gap_m"]
    spur = [np.array([[11.0, 11.0], [11.2, 11.0]])]            # a stub of a line holds only a few cells: no ground
    out2, _ = free_buildings(z, 0.0, 0.0, step, bases, spur, {**FREE, "way_half_m": 0.6})
    assert out2[14:30, 20:24].max() <= 2.0


def test_a_street_uphill_of_a_house_is_not_dug_out():
    """Ground higher than a building's base that is wide (a street on the uphill side) is no crust; and the ground
    under the house is not dug to its base: it follows the ground outside its walls."""
    from shapely.geometry import box
    from v2.data.scene.terrain import free_buildings
    step = 0.5
    z = np.tile(np.linspace(0, 6, 80, dtype=np.float32), (60, 1))           # a slope rising to the east
    out, info = free_buildings(z, 0.0, 0.0, step, [(box(10, 8, 20, 22), 1.5, 9.0)], [], FREE)
    inside = np.zeros(z.shape, bool)
    inside[16:44, 20:40] = True
    assert (out[~inside] == z[~inside]).all() and info["crust_cells"] == 0
    assert (out[inside] <= z[inside]).all() and out[inside].min() >= z[30, 19]   # no pit: not under the ground downhill
    assert z[30, 39] - out[30, 39] < 0.2                                     # by the uphill wall: the ground outside it


def test_level_ground_beside_a_house_is_a_ledge_and_rough_ground_a_crust():
    """A lane between two houses whose bases lie under it, and a level ledge 2 m wide between a house and a drop,
    are ground under the open sky (a first rule dug the lane out; a second took every narrow ledge for a crust: a
    paved terrace with its trees went, and jagged trenches ran along the walls of ordinary streets). A strip as
    narrow that slopes is a crust: teeth of rock."""
    from shapely.geometry import box
    from v2.data.scene.terrain import free_buildings
    step = 0.5
    z = np.tile(np.linspace(0, 16, 160, dtype=np.float32)[:, None] + 5.0, (1, 60))   # rising to the north, 20%
    bases = [(box(2, 20, 12, 60), 3.0, 30.0), (box(16, 20, 26, 60), 3.0, 30.0)]
    out, info = free_buildings(z, 0.0, 0.0, step, bases, [], FREE)
    assert (out[:, 24:32] == z[:, 24:32]).all() and info["crust_cells"] == 0 and info["margin_cells"] == 0
    z, step, bases = _cliff_house()
    house = [(bases[0][0], 2.0, 30.0)]                         # its roof is far above the ledge
    out, info = free_buildings(z, 0.0, 0.0, step, house, [], FREE)
    outside = np.ones(z.shape, bool)
    outside[12:32, 8:20] = False
    assert (out[outside] == z[outside]).all() and info["crust_cells"] == 0 and info["ledge_cells_kept"] > 0
    rough = z.copy()
    rough[:, 20:24] = np.array([9.0, 7.0, 6.0, 4.0], np.float32)   # the same strip as a buttress of rock up the wall
    out, info = free_buildings(rough, 0.0, 0.0, step, house, [], FREE)
    assert out[14:30, 20:24].max() <= 2.0 and info["crust_cells"] > 0


def test_ground_beside_ground_lowered_under_a_roof_rises_from_the_roofs_lowest_point():
    """A house under a plateau that stands 4 m over its eave: the ground in it goes under the roof, and the ground
    beside it rises from the roof's lowest point at the wall to the plateau over margin_m, by its distance from the
    wall (not by the cell: a face that follows the grid in stairs shows as stripes in a low sun)."""
    from shapely.geometry import box
    from v2.data.scene.terrain import free_buildings
    step = 0.5
    z = np.full((60, 60), 10.0, np.float32)
    out, info = free_buildings(z, 0.0, 0.0, step, [(box(10, 10, 20, 20), 2.0, 6.0)], [], FREE)
    assert (out[20:40, 20:40] == 5.5).all()                    # under the roof, by roof_gap_m
    for k, dist in enumerate((0.25, 0.75, 1.25)):              # the cells 1, 2, 3 out from the west wall
        assert np.allclose(out[22:38, 19 - k], 6.0 + 4.0 * dist / FREE["margin_m"], atol=0.01)
    assert (out[22:38, :17] == 10.0).all() and info["margin_cells"] > 0
    assert round(info["margin_largest_m"], 1) == round(4.0 * (1 - 0.25 / FREE["margin_m"]), 1)
    road = [np.array([[9.0, 0.0], [9.0, 30.0]])]               # a road along the west wall keeps its ground
    out, _ = free_buildings(z, 0.0, 0.0, step, [(box(10, 10, 20, 20), 2.0, 6.0)], [], FREE, roads=road)
    assert (out[20:40, 19] == 10.0).all() and out[22:38, 40].max() < 7.0
    # a wall at 30 degrees to the grid: the face runs along the wall, the same height at the same distance from it
    from shapely import affinity
    from shapely.geometry import Point
    house = affinity.rotate(box(10, 10, 20, 20), 30, origin=(15, 15))
    out, _ = free_buildings(z, 0.0, 0.0, step, [(house, 2.0, 6.0)], [], FREE)
    i, j = np.mgrid[0:60, 0:60]
    d = np.array([[house.distance(Point((b + 0.5) * step, (a + 0.5) * step)) for b in range(60)] for a in range(60)])
    face = (d > 0) & (d < FREE["margin_m"])
    assert np.allclose(out[face], 6.0 + 4.0 * d[face] / FREE["margin_m"], atol=0.02)


def test_a_roof_is_taken_surface_by_surface():
    """A house with a low annex: the ground under the main roof and the street beside it are not what stands
    through the annex's roof."""
    from shapely.geometry import box
    from v2.data.scene.terrain import free_buildings
    step = 0.5
    z = np.full((40, 80), 5.0, np.float32)
    ring = lambda x0, x1: np.array([[x0, 5.0], [x1, 5.0], [x1, 15.0], [x0, 15.0]])
    house = (box(5, 5, 30, 15), 0.0, [(ring(5, 12), 3.0), (ring(12, 30), 15.0)])
    out, info = free_buildings(z, 0.0, 0.0, step, [house], [], FREE)
    assert (out[10:30, 10:24] == 2.5).all()                    # under the annex
    assert (out[10:30, 32:60] == 5.0).all()                    # under the main roof: as surveyed
    assert (out[9, 32:60] == 5.0).all() and (out[30, 32:60] == 5.0).all()   # the ground along the main house stays
    assert out[9, 10:24].max() < 3.5 and out[10:30, 9].max() < 3.5          # beside the annex: by its roof's lowest point
    one, _ = free_buildings(z, 0.0, 0.0, step, [(house[0], 0.0, 3.0)], [], FREE)   # one height for the whole building
    assert (one[10:30, 26:60] == 2.5).all()


def test_a_road_through_a_house_and_ground_that_is_the_roof_keep_their_ground():
    from shapely.geometry import box
    from v2.data.scene.terrain import free_buildings
    step = 0.5
    z = np.full((200, 200), 10.0, np.float32)
    z[:, 150:] = 0.0                                           # a drop to the east
    roof = z + 8.0                                             # the surface model: a house over the ground ...
    roof[20:120, 20:120] = 10.0                                # ... but here the ground is the top: 50 m x 50 m
    roof[140:160, 100:120] = 10.0                              # and here too, on 10 m x 10 m
    fort = (box(10, 10, 60, 60), 2.0, 9.0)                     # its model's roof lies under the ground
    terrace = (box(50, 70, 60, 80), 2.0, 9.0)
    house = (box(64, 20, 74, 40), 2.0, 16.0)
    road = [np.array([[60.0, 30.0], [80.0, 30.0]])]            # through the house
    out, info = free_buildings(z, 0.0, 0.0, step, [fort, terrace, house], [], FREE, through=road, roof=roof)
    assert (out[20:120, 20:120] == 10.0).all() and info["open_top_kept"] == 1     # an earthwork keeps its ground
    assert out[140:160, 100:120].max() <= 9.0 - FREE["roof_gap_m"]                # a terrace: the house wins
    assert (out[56:64, 128:148] == 10.0).all()                                    # the road's ground through the house
    flat = np.full((200, 200), 10.0, np.float32)
    same, _ = free_buildings(flat, 0.0, 0.0, step, [house], [], FREE, roof=flat + 8.0)
    assert (same == flat).all()                                # level ground under a house is left alone
