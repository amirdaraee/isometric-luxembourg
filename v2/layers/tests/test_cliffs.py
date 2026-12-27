"""Cliffs and walls (v2/layers/cliffs.py): the rock's drawing is one pale face with a few big clefts and a function
of the place only; where a rock face is; a low face; a face's smooth border."""
import numpy as np

from v2.layers import cliffs
from v2.layers.common import R2, pal

INK = np.array(pal("ink", "outline"), float)
CLEFT = np.array(pal("relief", "rock_cleft"), float)


def face(n_across=4000, n_up=160, step=0.125):
    """An upright face 500 m across and 20 m tall, sampled as the map does: (e, n, z) grids (up, across)."""
    a = np.arange(n_across) * step
    z = 260 + np.arange(n_up) * step
    A, Z = np.meshgrid(a, z)
    return 1000 + A * R2, 2000 + A * R2, Z                      # across the screen: e + n grows


def test_rock_is_a_function_of_the_place_only():
    e, n, z = (v.ravel() for v in face(800, 80))
    whole = cliffs.rock(e, n, z)
    assert np.array_equal(whole, cliffs.rock(e, n, z))
    h = len(e) // 3
    parts = np.vstack([cliffs.rock(e[:h], n[:h], z[:h]), cliffs.rock(e[h:], n[h:], z[h:])])
    assert np.array_equal(whole, parts)                        # a tile and its neighbour draw the same rock
    assert whole.shape == (len(e), 3) and (whole >= 0).all() and (whole <= 255).all()


def test_rock_is_one_pale_face_with_a_few_big_clefts():
    """The owner turned down a rock of stacked blocks ("no noo, what is this? find a real photo of this cliff and
    compare"). The photo shows one massive pale face, a few big clefts, no blocks, nothing black."""
    e, n, z = face()
    c = cliffs.rock(e.ravel(), n.ravel(), z.ravel()).reshape(e.shape + (3,))
    cleft = (c == CLEFT).all(-1)
    assert not (c == INK).all(-1).any()                        # no ink in the rock: a cleft is dark brown
    assert 0.02 < cleft.mean() < 0.09                          # the clefts are a small part: the face is stone
    stone = c[~cleft]
    T = np.array([pal("relief", k) for k in ("rock_1", "rock_2", "rock_3")], float)
    plain = (stone[:, None, :] == T[None]).all(-1).any(1)
    assert plain.mean() > 0.6                                  # most of the face is one of three near tones, flat
    assert stone[:, 0].min() > 110                             # nothing in the stone is dark (the darkest tone, in a
                                                               # flank, under a stroke and a stain, is 116)
    assert np.median(stone, axis=0)[0] > 200                   # pale gold
    # along a level line, the clefts are few and far apart: about one in 11 m, never a pillar every few metres
    gaps = []
    for row in cleft[::20]:
        starts = np.flatnonzero(row[1:] & ~row[:-1])
        assert len(starts) < 500 / 11.0 + 5
        gaps += list(np.diff(starts) * 0.125)
    gaps = np.array(gaps)
    assert np.median(gaps) > 8.0 and gaps.std() / gaps.mean() > 0.25      # ... and not evenly spaced
    # a cleft opens and closes up the face: no level line has all of them, and each is open on some
    assert (cleft.any(0) & ~cleft.all(0)).sum() > 0.5 * cleft.any(0).sum()
    widths = [len(r) for row in cleft[::20] for r in np.split(np.flatnonzero(row), np.flatnonzero(np.diff(np.flatnonzero(row)) > 1) + 1) if len(r)]
    assert max(widths) * 0.125 <= 1.5 + 0.126                  # the widest cleft is a metre and a half


def test_rock_does_not_change_with_the_light_or_the_side_it_faces():
    """The same face seen at another place has about the same share of clefts and the same median tone: nothing
    in the drawing knows a direction but across the screen and up."""
    e, n, z = face()
    a = cliffs.rock(e.ravel(), n.ravel(), z.ravel())
    b = cliffs.rock((e + 700).ravel(), (n - 300).ravel(), (z + 31).ravel())
    ia, ib = (a == CLEFT).all(-1), (b == CLEFT).all(-1)
    assert abs(ia.mean() - ib.mean()) < 0.03
    assert abs(np.median(a[~ia, 1]) / np.median(b[~ib, 1]) - 1) < 0.07     # a tone's step is 7%: within one


def test_dry_stone_and_masonry_are_coursed_and_a_walls_top_is_its_coping():
    e, n, z = (v.ravel() for v in face(800, 80))
    d = cliffs.dry_stone(e, n, z)
    joint = (d == np.array(pal("relief", "drystone_joint"), float)).all(-1)
    assert 0.08 < joint.mean() < 0.3 and d[~joint, 0].min() > 100
    P = np.column_stack([e, n, z])
    nrm = np.tile([R2, -R2, 0.0], (len(e), 1))                 # an upright face
    m = cliffs.masonry(P, nrm)
    mj = (m == np.array(pal("relief", "masonry_joint"), float)).all(-1)
    assert 0.08 < mj.mean() < 0.3
    stone = m[~mj]
    assert abs(stone[:, 0] - stone[:, 2]).mean() < abs(d[~joint][:, 0] - d[~joint][:, 2]).mean()   # greyer than the rock
    top = cliffs.masonry(P[:50], np.tile([0.0, 0.0, 1.0], (50, 1)))
    assert (top == np.array(pal("relief", "coping"), float)).all()


def test_a_rock_face_is_rock_from_top_to_foot_and_a_ledge_stays():
    step = 0.5
    cls = np.zeros((200, 300), np.uint8)
    slope = np.zeros(cls.shape)
    cls[60:80, 40:260] = 2                                     # two bands of cliff, 10 m each ...
    cls[86:106, 40:260] = 2
    slope[60:106, 40:260] = 70
    cls[80:86, 40:260] = 1                                     # ... with steep ground between them
    slope[80:86, 100:112] = 10                                 # and a patch of lawn in the face: 3 m by 6 m
    cls[80:86, 100:112] = 0
    cls[70:76, 180:240] = 0                                    # a real ledge: 3 m by 30 m
    slope[70:76, 180:240] = 5
    cls[150:160, 40:80] = 1                                    # steep ground far from any cliff
    slope[150:160, 40:80] = 40
    zone = cliffs.rock_zone(cls, slope, step, 35.0)
    assert zone[60:106, 40:98].all()                           # the face, the steep strip between its bands with it
    assert zone[80:86, 100:112].all()                          # the patch of lawn is rock
    assert not zone[71:75, 185:235].any()                      # the ledge stays
    assert not zone[150:160, 40:80].any()                      # steep ground that is not at a cliff is not rock
    assert not zone[:50].any() and not zone[120:148].any()     # flat ground is not rock, and the open land is no "gap"


def test_a_low_face_is_told_from_a_cliff():
    step = 0.5
    z = np.zeros((80, 200))
    z[:, 60:] += 2.0                                           # a terrace's wall: 2 m
    z[:, 140:] += 12.0                                         # a cliff: 12 m
    h = cliffs.face_height(z, step)
    assert h[40, 60] < cliffs.LOW_FACE_M < h[40, 140]
    assert h[40, 20] < 0.01


def test_a_border_read_between_the_cells_is_a_smooth_line_and_a_narrow_face_is_kept():
    from v2.data.scene.grid import read_soft, soft_mask
    ii, jj = np.mgrid[0:80, 0:80]
    mask = jj > 20 + ii / 3.0                       # a slanted border: on the grid, a step every three cells
    mask[:, 70] = True; mask[:, 66:70] = False; mask[:, 71:] = False     # and a face one cell wide
    f = soft_mask(mask, 1.0)
    i = np.linspace(10, 70, 600)
    def border(read):                               # where the border is on each row, in cells
        j = np.linspace(15, 60, 1801)
        return np.array([j[np.argmax(read(np.full_like(j, a), j))] for a in i])
    rough = border(lambda a, b: mask[np.rint(a).astype(int), np.rint(b).astype(int)]) - (20 + i / 3.0)
    smooth = border(lambda a, b: read_soft(f, a, b)) - (20 + i / 3.0)
    assert np.ptp(rough) > 0.9 and np.ptp(smooth) < 0.25         # the staircase's teeth are gone
    assert abs(smooth.mean()) < 0.6                              # and the border has not moved
    assert read_soft(f, np.array([40.0]), np.array([70.0]))[0]   # the narrow face is still there
    assert not read_soft(f, np.array([40.0, -3.0]), np.array([67.5, 5.0])).any()   # ... no wider, and nothing off the grid


def test_a_short_piece_of_wall_left_beside_a_face_is_part_of_the_face():
    near = np.zeros(200, bool)                         # a wall of 100 m, sampled every half metre
    near[20:90] = True                                 # 35 m of it along a rock face
    near[110:120] = True                               # and 5 m more, 10 m further on
    out = cliffs.wall_on_face(near, 0.5)
    assert out[:120].all()                             # the 10 m before the face and the 10 m between: left-overs
    assert not out[120:].any()                         # the 40 m after it is a wall
    assert not cliffs.wall_on_face(np.zeros(12, bool), 0.5).any()     # a short wall nowhere near a face stays


def test_a_casemates_opening_is_an_arch_on_its_branchs_line_at_its_floor():
    doc = {"galleries": [{"id": "main", "kind": "gallery", "z": 100.0, "en": [[0.0, 0.0], [50.0, 0.0]]},
                         {"id": "s1", "kind": "branch", "z": 100.0, "en": [[20.0, 0.0], [20.0, -10.0]]},
                         {"id": "n1", "kind": "branch", "z": 100.0, "en": [[30.0, 8.0], [30.0, 0.0]]}]}
    br = cliffs.gun_branches(doc)
    assert len(br) == 2
    assert np.allclose(br[0][0], (20, -10)) and np.allclose(br[0][1], (0, -1)) and br[0][2] == 100.0
    assert np.allclose(br[1][0], (30, 8)) and np.allclose(br[1][1], (0, 1))        # whichever way the line was drawn
    O = cliffs.OPENING
    # a face 2 m beyond the south branch's end: points across the branch's line (e) and up the face (z)
    e, z = np.meshgrid(np.linspace(17, 23, 121), np.linspace(99, 104, 101))
    hole = cliffs.openings(e.ravel(), np.full(e.size, -12.0), z.ravel(), br).reshape(e.shape)
    assert hole.any()
    we, wz = e[hole], z[hole]
    assert abs(we.min() - (20 - O["half_m"])) < 0.06 and abs(we.max() - (20 + O["half_m"])) < 0.06
    assert abs(wz.min() - (100 + O["sill_m"])) < 0.06
    assert abs(wz.max() - (100 + O["sill_m"] + O["side_m"] + O["arch_m"])) < 0.06
    top = np.array([z[hole[:, j], j].max() for j in np.flatnonzero(hole.any(0))])
    assert top[len(top) // 2] > top[0] + 0.5 and top[len(top) // 2] > top[-1] + 0.5      # arched: highest in the middle
    # nowhere else: not behind the branch's end, not far beyond it, not on the other branch's side
    assert not cliffs.openings(np.array([20.0, 20.0, 20.0]), np.array([-5.0, -30.0, 12.0]), np.full(3, 101.0), br).any()
    assert cliffs.gun_branches({"galleries": []}) == []


def test_water_is_flat_up_to_its_own_edge_and_the_bank_rises_outside_it():
    import shapely
    from shapely.geometry import Polygon
    from v2.layers.raster import HeightField
    from v2.layers.render import hold_water
    step = 0.5
    jj, ii = np.meshgrid(np.arange(160), np.arange(120))
    e, n = (jj + 0.5) * step, (ii + 0.5) * step
    river = Polygon([(10, 20), (70, 31), (70, 43), (10, 32)])           # a slanted reach, 12 m wide
    d = shapely.distance(shapely.points(e, n), river.exterior)
    inside = shapely.contains_xy(river, e, n)
    mnt = np.where(inside, 200.0, 200.5 + np.minimum(d, 4.0) * 1.5)      # a bank half a metre high, then rising
    z, mask = hold_water(mnt, 0.0, 0.0, step, [river])
    hf = HeightField(z, 0.0, 0.0, step)
    rng = np.random.default_rng(1)
    pe, pn = rng.uniform(10, 70, 20000), rng.uniform(20, 43, 20000)
    w = shapely.contains_xy(river, pe, pn)
    lvl = hf.sample(pe[w], pn[w])
    assert np.ptp(lvl) < 1e-4 and abs(lvl.max() - 200.0) < 1e-4              # flat at every point of the area, at the water's level
    old = HeightField(mnt, 0.0, 0.0, step).sample(pe[w], pn[w])
    assert np.ptp(old) > 0.3                                                 # held on the cells in the water only: the teeth
    out = ~w & (shapely.distance(shapely.points(pe, pn), river.exterior) > 1.5)
    assert np.allclose(hf.sample(pe[out], pn[out]), HeightField(mnt, 0.0, 0.0, step).sample(pe[out], pn[out]))



def test_a_narrow_strip_of_ground_inside_a_face_is_a_ledge_and_a_wide_one_is_not():
    step = 0.5
    zone = np.zeros((120, 200), bool)
    zone[20:50, 20:180] = True                                 # a face ...
    zone[58:90, 20:100] = True                                 # ... a second one 4 m from it
    zone[76:90, 100:180] = True                                # ... and 13 m from it further on
    led = cliffs.ledges(zone, step)
    assert led[51:57, 30:90].all()                             # the 4 m strip between two faces
    assert not led[55:70, 115:170].any()                       # the 13 m one is open ground
    assert not led[zone].any() and not led[100:].any()         # never the face itself, never the land beyond it


def test_a_small_low_patch_in_a_tall_face_is_rock_and_a_long_low_wall_is_not():
    step = 0.5
    zone = np.zeros((80, 160), bool)
    zone[10:40, 10:150] = True
    low = np.zeros_like(zone)
    low[20:24, 20:26] = True                                   # 2 m by 3 m, inside the tall face
    low[36:40, 60:140] = True                                  # a low wall 40 m long at the face's foot
    out = cliffs.tall_faces(zone, low, step)
    assert not out[20:24, 20:26].any() and out[36:40, 60:140].all()


def test_a_small_low_face_in_the_town_is_a_built_wall_and_a_cliff_is_not():
    """The Knuedler's stairs and a car park's ramp had come out as wild rock (the owner, 24 Dec 2026)."""
    zone, h, town = np.zeros((200, 200), bool), np.zeros((200, 200)), np.ones((200, 200), bool)
    zone[10:14, 10:60], h[10:14, 10:60] = True, 4.0             # 50 m2, 4 m: a stair's side
    zone[50:120, 20:180], h[50:120, 20:180] = True, 30.0        # the Bock
    zone[150:154, 10:60], h[150:154, 10:60] = True, 12.0        # small, but tall
    zone[180:184, 10:60], h[180:184, 10:60] = True, 4.0         # out in the valley
    town[170:] = False
    b = cliffs.town_faces(zone, h, town, 0.5)
    assert b[10:14, 10:60].all() and not b[50:120].any() and not b[150:154].any() and not b[180:].any()


def test_a_ramp_into_a_car_park_gets_walls_and_an_underpass_or_a_level_mouth_none():
    from v2.layers.geometry import ramp_walls

    def graph(depth, long=60):
        return {"edges": [
            {"id": "t", "structure": "tunnel", "mode": "road", "width": 3.5, "a": 1, "b": 2, "en": [[0, 0], [long, 0]], "z": [-depth, -depth]},
            {"id": "r", "structure": "ground", "mode": "road", "width": 3.5, "a": 3, "b": 1, "en": [[-20, 0], [0, 0]], "z": [0, -depth]}]}
    flat = lambda e, n: np.zeros(np.shape(e))      # noqa: E731
    walls = ramp_walls(graph(2.0), flat)
    assert len(walls) == 3 and all((top - foot).max() > 2.5 for _, foot, top, _ in walls)
    assert all(np.ptp(line[:, 0]) > 10 for line, *_ in walls[1:])          # the two sides run along the ramp
    assert not ramp_walls(graph(0.2), flat) and not ramp_walls(graph(2.0, long=12), flat)


def test_sparse_cliff_reductions_match_full_label_statistics():
    from scipy import ndimage as ndi
    rng = np.random.default_rng(42)
    zone = rng.random((300, 240)) < .32
    low = zone & (rng.random(zone.shape) < .7)
    town = rng.random(zone.shape) > .3
    heights = rng.random(zone.shape) * cliffs.ZONE["town_face_h_m"] * 1.1
    lab, k = ndi.label(low)
    idx = np.arange(1, k + 1)
    area = ndi.sum(low, lab, idx) * .25
    touch = ndi.maximum(ndi.binary_dilation(zone & ~low, iterations=2), lab, idx) > 0
    expected = low & ~np.r_[False, (area < cliffs.ZONE["low_patch_m2"]) & touch][lab]
    np.testing.assert_array_equal(cliffs.tall_faces(zone, low, .5), expected)
    lab, k = ndi.label(zone, structure=np.ones((3, 3)))
    idx = np.arange(1, k + 1)
    small = np.bincount(lab.ravel())[1:] * .25 < cliffs.ZONE["town_face_m2"]
    short = ndi.maximum(heights, lab, idx) < cliffs.ZONE["town_face_h_m"]
    expected = np.r_[False, small & short & (ndi.mean(town, lab, idx) > .5)][lab]
    np.testing.assert_array_equal(cliffs.town_faces(zone, heights, town, .5), expected)
