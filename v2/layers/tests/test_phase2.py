"""Phase 2: bridge ends (layer 4 rule 1, L4.6), method A's materials, the line score's model lines."""
import numpy as np

from v2.layers import geometry as G
from v2.layers.art_a import FACADES, ROOFS, Style, band, ihash
from v2.layers.common import pal


def edge(z, structure="ground", step=2.0):
    n = len(z)
    return {"en": [[i * step, 0.0] for i in range(n)], "z": list(z), "s": [i * step for i in range(n)],
            "structure": structure, "a": 1, "b": 2}


def flat(e, n):
    return np.zeros(len(np.atleast_1d(e)))


def test_an_approach_cut_out_of_the_terrain_is_a_deck_up_to_where_it_meets_the_ground():
    # the red bridge's east end: the road stays at 11 m over the terrain model for its first metres, then lands
    z = [11.0, 9.0, 6.0, 3.0, 0.5, 0.05, 0.0, 0.0]
    m = G.deck_mask(edge(z), flat)
    assert m.tolist() == [True, True, True, True, True, False, False, False]
    parts = G.pieces(m)
    assert parts[0][0] and not parts[-1][0]
    assert parts[0][2] == parts[1][1]                         # the pieces share their joint sample


def test_a_small_bump_alone_is_draped_but_not_at_a_bridge_end():
    z = [0.5, 0.4, 0.3, 0.0, 0.0]
    assert not G.deck_mask(edge(z), flat).any()               # under DECK_CORE_M: on the terrain
    assert G.deck_mask(edge(z), flat, abutment=(True, False)).tolist()[:3] == [True, True, True]
    assert G.deck_mask(edge([1, 1], "bridge"), flat).all()
    assert not G.deck_mask(edge([5, 5], "tunnel"), flat).any()


def test_densify_keeps_the_polyline_and_profile():
    e = edge([0.0, 2.0, 2.0], step=3.0)
    d = G.densify(e, 0.5)
    assert np.allclose(d["en"][0], [0, 0]) and np.allclose(d["en"][-1], [6, 0])
    assert np.allclose(np.diff(d["s"]), 0.5)
    assert np.isclose(np.interp(1.5, d["s"], d["z"]), 1.0)
    m = np.zeros(len(d["s"]), bool); m[:3] = True
    assert G.deck_at(d, m, np.array([0.2, 0.9, 5.0])).tolist() == [True, True, False]


def test_method_a_styles_are_deterministic_palette_colours():
    a, b = Style("ACT_x", "gable"), Style("ACT_x", "gable")
    assert (a.wall == b.wall).all() and a.facade == b.facade and a.facade in FACADES
    # the wall is a palette colour in the building's own tone (0.93 to 1.04 of it), never another colour
    pals = [pal("buildings", k) for k in FACADES + ["wall_stone"]]
    ratio = [a.wall / p for p in pals]
    assert any(np.ptp(r[p < 245]) < 1e-9 and 0.93 <= r[1] <= 1.04 + 1e-9 for r, p in zip(ratio, pals))
    assert a.roof_name in [r[0] for r in ROOFS] and abs(sum(r[2] for r in ROOFS) - 1) < 1e-9
    assert Style("ACT_y", "flat").courses is None
    assert band(np.array([0.0, 0.5, 3.0]), 3.0, 0.2).tolist() == [True, False, True]
    h = ihash(np.arange(1000), np.zeros(1000))
    assert 0 <= h.min() and h.max() <= 1 and h.std() > 0.2


def test_feature_edges_of_a_box_are_its_12_edges():
    from v2.checks.line_checks import feature_edges, samples
    M = G.Mesh()
    G.box(M, np.array([0.0, 0.0]), np.array([1.0, 0.0]), 2.0, 4.0, 0.0, 3.0, 11, 0, "buildings.wall_render")
    D = M.done()
    A, B, O = feature_edges(D)
    assert len(A) == 12 and (O == 0).all()
    P, Dir, Ob = samples(A, B, O, step=0.25)
    assert len(P) > 0 and np.allclose(np.linalg.norm(Dir, axis=1), 1)


def test_drawn_detail_is_even_and_knows_no_side():
    """Phase 3's patterns (detail.py): tones are symmetric about 1 and lines a minority, so a material's median stays
    its palette colour (what L5.1 measures); a pattern is a function of the place only (the same on every call)."""
    from v2.layers import detail
    rng = np.random.default_rng(3)
    e, n, z = rng.uniform(0, 400, 200_000), rng.uniform(0, 400, 200_000), rng.uniform(250, 300, 200_000)
    t, j = detail.slabs(e, n, 1.5, 0.75, 0.2, joint=0.07, tone=0.035, seed=1)
    assert abs(np.median(t) - 1) < 0.005 and (j > 0.5).mean() < 0.25
    assert abs(np.median(detail.vnoise(e, n, 3.0, 5)) - 0.5) < 0.02
    # a line 0.06 m wide seen by samples 0.125 m apart covers about half of the samples it passes through
    c = detail.soft_band(np.arange(0, 100, 0.125) + 0.01, 1.0, 0.06, 0.125)
    assert abs(c.mean() - 0.06) < 0.005 and c.max() <= 0.5 + 1e-9
    # the ground's detail keeps each class's median within 3% of its colour (rock is not drawn here: cliffs.py)
    names = ["none", "paved", "square", "grass", "garden", "rock", "wood"]
    px, py = rng.integers(0, 4000, 200_000), rng.integers(0, 4000, 200_000)
    for i, c in enumerate(names[1:], 1):
        rgb = np.full((len(e), 3), 180.0)
        out = detail.ground_detail(rgb, np.full(len(e), i), names, e, n, z, px, py)
        assert abs(np.median(out[:, 1]) / 180 - 1) < (1e-9 if c == "rock" else 0.03), c


def test_crown_lobes_stay_inside_the_measured_crown():
    from v2.layers.render import CLUMP_PETALS, CROWN_CLUMP, CROWN_CORE_KIND, crown_lobes
    rng = np.random.default_rng(5)
    k = 500
    C = np.column_stack([rng.uniform(0, 100, k), rng.uniform(0, 100, k), rng.uniform(260, 300, k)])
    r, b, typ = rng.uniform(0.6, 6.5, k), rng.uniform(1.0, 9.0, k), rng.integers(0, 4, k)
    C2, r2, b2, own, kind, group, sky = crown_lobes(C, r, b, typ)
    assert set(own.tolist()) == set(range(k))
    d = np.hypot(C2[:, 0] - C[own, 0], C2[:, 1] - C[own, 1])
    assert (d + r2 <= r[own] + 1e-9).all()                               # never wider than the measured crown
    assert (C2[:, 2] + b2 <= C[own, 2] + b[own] + 1e-9).all()             # never above the measured top
    assert (C2[:, 2] - b2 >= C[own, 2] - b[own] - 1e-9).all()             # never below the crown's foot
    top = np.full(k, -np.inf)
    np.maximum.at(top, own, C2[:, 2] + b2)
    assert np.allclose(top, C[:, 2] + b)                                  # and its top is the measured top
    again = crown_lobes(C, r, b, typ)
    assert all(np.array_equal(x, y) for x, y in zip((C2, r2, b2, own, kind, group, sky), again))
    # a crown that is not small: a dark inside (up to five shapes up the crown), and leaf clumps all round it, up
    # to the measured width; a clump is CLUMP_PETALS leaf tufts, and a tuft knows how much sky it sees
    lob = r >= 1.2
    cores = np.bincount(own[kind == CROWN_CORE_KIND], minlength=k)
    tufts = np.bincount(own[kind == CROWN_CLUMP], minlength=k)
    assert ((cores[lob] >= 1) & (cores[lob] <= 5)).all() and (cores[~lob] == 0).all() and (tufts[~lob] == 0).all()
    assert (tufts[lob] >= 8 * CLUMP_PETALS).all() and (tufts % CLUMP_PETALS == 0).all()
    per_clump = np.unique(group[kind == CROWN_CLUMP], return_counts=True)[1]
    assert (per_clump == CLUMP_PETALS).all() and (group // 1024 == own).all()
    assert ((sky >= 0) & (sky <= 1)).all() and (sky[kind != CROWN_CLUMP] == 1).all()
    low = kind == CROWN_CLUMP
    high = low & (C2[:, 2] > C[own, 2] + 0.5 * b[own]); low &= C2[:, 2] < C[own, 2] - 0.5 * b[own]
    assert sky[high].mean() > sky[low].mean() + 0.2                       # more sky at the top of a crown than under it
    reach = np.zeros(k)
    np.maximum.at(reach, own, d + r2)
    assert (reach[lob] > 0.97 * r[lob]).all()


def test_every_species_crown_stays_inside_its_size_and_has_its_outline():
    from v2.layers import tree_forms
    from v2.layers.render import CROWN_CLUMP, crown_lobes
    F = tree_forms.table()
    rng = np.random.default_rng(7)
    k = 40
    for s, name in enumerate(F["names"]):
        C = np.column_stack([rng.uniform(0, 100, k), rng.uniform(0, 100, k), rng.uniform(260, 300, k)])
        r, b = rng.uniform(1.3, 7.0, k), rng.uniform(1.5, 9.0, k)
        C2, r2, b2, own, kind, group, sky = crown_lobes(C, r, b, np.zeros(k, int), tree_forms.form_of(np.full(k, s)))
        d = np.hypot(C2[:, 0] - C[own, 0], C2[:, 1] - C[own, 1])
        assert (d + r2 <= r[own] + 1e-9).all(), name                         # never wider than the tree's crown
        assert (C2[:, 2] + b2 <= C[own, 2] + b[own] + 1e-9).all(), name       # never above its top
        assert (C2[:, 2] - b2 >= C[own, 2] - b[own] - 1e-9).all(), name       # never below its foot
        top = np.full(k, -np.inf)
        np.maximum.at(top, own, C2[:, 2] + b2)
        assert np.allclose(top, C[:, 2] + b), name                           # its top is the tree's top
        # the outline: the foliage's reach at each height follows the species' form (widest where the form is)
        tuft = kind == CROWN_CLUMP
        zz = (C2[tuft, 2] - C[own[tuft], 2]) / b[own[tuft]]
        reach = (d[tuft] + r2[tuft]) / r[own[tuft]]
        w = 2 * F["widest"][s] - 1
        near, far = np.abs(zz - w) < 0.25, np.abs(zz - w) > 0.8
        if far.sum() > 20:
            assert np.percentile(reach[near], 90) > np.percentile(reach[far], 90) + 0.1, name
    # outlines differ: a column is boxier than a cone at three quarters of the height
    f = lambda form: tree_forms.profile(0.5, *(tree_forms._surface.__wrapped__ and [tree_forms.tree_species()["forms"][form][q] for q in ("widest", "top", "bottom")]))
    assert f("column") > f("round") > f("cone") + 0.3


def test_a_crown_s_colours_follow_up_and_never_the_sun():
    from v2.layers.art_a import ArtA
    from v2.layers.common import lum, pal
    from v2.layers.render import CROWN_CLUMP, CROWN_CORE_KIND
    rng = np.random.default_rng(2)
    n = 4000
    light, dark = np.tile(pal("trees", "summer_light"), (n, 1)), np.tile(pal("trees", "summer_dark"), (n, 1))
    P = rng.uniform(0, 30, (n, 3)); px, py = rng.uniform(0, 500, n), rng.uniform(0, 500, n)
    tree, shape = np.zeros(n, np.int64), rng.integers(0, 20, n)
    clump = np.full(n, CROWN_CLUMP)
    top = lum(ArtA.crown_rgb(light, dark, P, np.full(n, 0.9), tree, shape, clump, px, py))
    under = lum(ArtA.crown_rgb(light, dark, P, np.full(n, -0.6), tree, shape, clump, px, py))
    core = lum(ArtA.crown_rgb(light, dark, P, np.full(n, 0.9), tree, shape, np.full(n, CROWN_CORE_KIND), px, py))
    assert np.median(top) > 3 * np.median(under) and np.median(top) > 2.5 * np.median(core)  # light tops, dark below and inside
    assert np.median(top) > 0.8 * lum(pal("trees", "summer_light"))
    # a tuft is drawn in flat tones: light where it faces up, a mid green on its side, dark underneath; and a tuft
    # that sees little sky is darker than one that sees it all
    tuft = lambda nz, sky: lum(ArtA.crown_rgb(light, dark, P, np.full(n, nz), tree, shape, clump, px, py, np.full(n, 1.2),
                                                tuft_id=shape, sky=np.full(n, sky)))
    up, side, down = (np.median(tuft(nz, 1.0)) for nz in (0.9, 0.0, -0.7))
    assert up > 1.2 * side > 1.2 * 2 * down
    assert abs(np.median(tuft(0.9, 1.0)) - np.median(tuft(0.7, 1.0))) < 0.03 * up     # flat inside a tone
    assert np.median(tuft(0.9, 1.0)) > 1.3 * np.median(tuft(0.9, 0.1))
    # the same inputs give the same colours: nothing in the function knows the hour or the view
    assert np.array_equal(top, lum(ArtA.crown_rgb(light, dark, P, np.full(n, 0.9), tree, shape, clump, px, py)))


def test_a_well_known_building_gets_its_own_materials():
    from v2.layers.art_a import landmark_styles
    known = landmark_styles()
    assert known and all(set(v) <= {"name", "stone", "facade", "roof", "kind", "windows", "clad", "stone_parts", "quoins", "grand", "pediments", "base"} for v in known.values())
    assert all(v.get("kind", "place_of_worship") in ("place_of_worship", "fortification") and v.get("windows", "round") in ("round", "pointed")
               for v in known.values())
    assert landmark_styles("kinds")["fortification"]["stone"] is True
    assert all(v.get("stone") is True for v in known.values() if v.get("kind") == "fortification")
    assert landmark_styles("kinds")["place_of_worship"]["stone"] is True
    for bid, k in known.items():
        st = Style(bid, "gable", k)
        assert ("roof" not in k or st.roof_name == k["roof"]) and st.stone == bool(k.get("stone"))
        assert "quoins" not in k or st.quoins is k["quoins"]
        assert "facade" not in k or (st.facade == k["facade"] and k["facade"] in FACADES)


def test_a_part_in_sheet_metal_is_one_palette_colour_inside_its_cylinder_and_nowhere_else():
    """landmark_styles.json, clad: what the model has of the building inside an upright cylinder, from an altitude
    up, is that colour (walls and roofs alike); nothing below it, beside it or on another building."""
    from types import SimpleNamespace
    from v2.layers.art_a import ArtA, landmark_styles
    from v2.layers.common import pal
    bid, own = next((k, v) for k, v in landmark_styles().items() if v.get("clad"))
    c = own["clad"][0]
    assert set(c) == {"name", "centre", "radius", "above", "colour"} and c["radius"] > 0
    scene = SimpleNamespace(roofs={}, buildings=[{"id": bid, "roof_shape": "gable"}, {"id": "B1", "roof_shape": "gable"}],
                            facades={"walls": [], "worship": {}})
    empty = {"V": np.zeros((0, 3)), "T": np.zeros((0, 3), np.int64), "kind": np.zeros(0, np.int64), "obj": np.zeros(0, np.int64)}
    A = ArtA(scene, empty)
    e, n, r, z = c["centre"][0], c["centre"][1], c["radius"], c["above"]
    P = np.array([[e, n, z + 5], [e + r - 0.1, n, z + 0.1], [e, n, z - 0.5], [e + r + 0.3, n, z + 5], [e, n, z + 5]])
    bi = np.array([0, 0, 0, 0, 1])
    m, rgb = A.clad(bi, P, np.arange(5.0), np.arange(5.0))
    assert m.tolist() == [True, True, False, False, False]
    assert np.abs(rgb / pal("buildings", c["colour"]) - 1).max() < 0.05                 # the colour, with the paper's grain


def test_a_rounded_shell_is_one_metal_in_bands_with_a_light_shoulder():
    """landmark_styles.json, clad with a shell: darker at its foot than on its top, whatever way it faces, the light
    line along its shoulder the lightest place of its side."""
    from v2.layers.art_a import landmark_styles, shell_tone
    sh = next(c["shell"] for v in landmark_styles().values() for c in v.get("clad", []) if "shell" in c)
    assert len(sh["tones"]) == len(sh["levels"]) + 1
    z = np.array([sh["levels"][0] - 1, sh["shoulder"] - 1, sh["shoulder"], sh["levels"][-1] + 1])
    e = np.full(4, 0.5 * sh["seam_m"])                                      # between two seams
    a, b = shell_tone(e, np.full(4, sh["half"][1]), z, sh), shell_tone(e, np.full(4, -sh["half"][1]), z, sh)
    assert np.allclose(a, b) and a[0] < a[1] < a[2] and a[0] < a[3]
    on_seam = shell_tone(np.zeros(1), np.array([sh["half"][1]]), z[1:2], sh)
    assert on_seam[0] < a[1]


def test_a_rendered_buildings_part_in_bare_stone_is_stone_inside_its_outline_and_render_outside():
    """landmark_styles.json, stone_parts: the walls of a rendered building that stand in the part's outline on the
    ground are sandstone; its other walls are its facade colour; another building there is not touched."""
    from types import SimpleNamespace
    from v2.layers.art_a import ArtA, landmark_styles
    from v2.layers.common import pal
    bid, own = next((k, v) for k, v in landmark_styles().items() if v.get("stone_parts"))
    part = own["stone_parts"][0]
    assert set(part) == {"name", "outline"} and len(part["outline"]) >= 3 and "facade" in own and not own.get("stone")
    scene = SimpleNamespace(roofs={}, buildings=[{"id": bid, "roof_shape": "gable"}, {"id": "B1", "roof_shape": "gable"}],
                            facades={"walls": [], "worship": {}})
    empty = {"V": np.zeros((0, 3)), "T": np.zeros((0, 3), np.int64), "kind": np.zeros(0, np.int64), "obj": np.zeros(0, np.int64)}
    A = ArtA(scene, empty)
    e, n = np.mean(part["outline"], 0)
    P = np.array([[e, n, 260.0], [e + 40.0, n, 260.0], [e, n, 260.0]])
    bi = np.array([0, 0, 1])
    assert A.in_stone_part(bi, P).tolist() == [True, False, False]
    rgb = A.walls_rgb(bi, np.full(3, -1), P, np.arange(3.0), np.arange(3.0))
    assert np.ptp(rgb[0] / pal("buildings", "wall_stone")) < 0.01                       # the stone's hue, in its own tone
    assert np.ptp(rgb[1] / pal("buildings", own["facade"])) < 0.01                      # the render's


# ------------------------------------------------------------------------------------------------ places of worship
def _scene(walls, worship=None, n_buildings=3):
    """The least of a scene the art needs: buildings by id and the facade layout."""
    from types import SimpleNamespace
    return SimpleNamespace(roofs={}, buildings=[{"id": f"B{i}", "roof_shape": "gable"} for i in range(n_buildings)],
                           facades={"walls": walls, "worship": worship or {}})


def _wall(b, e0, windows, doors=(), **more):
    w = {"building": f"B{b}", "wall": f"w{e0}", "base": [[e0, 0.0, 300.0], [e0 + 12.0, 0.0, 300.0]], "normal": [0.0, -1.0],
         "length": 12.0, "height": 12.0, "outline": [[0, 0], [12, 0], [12, 12], [0, 12], [0, 0]], "floors": 3,
         "windows": [list(x) for x in windows], "doors": [list(x) for x in doors], "shopfronts": []}
    w.update(more)
    return w


def _art(scene):
    from v2.layers.art_a import ArtA
    empty = {"V": np.zeros((0, 3)), "T": np.zeros((0, 3), np.int64), "kind": np.zeros(0, np.int64), "obj": np.zeros(0, np.int64)}
    return ArtA(scene, empty)


def test_an_arched_window_is_the_layouts_rectangle_with_a_round_or_a_pointed_head():
    from shapely.geometry import Polygon
    from v2.layers.art_a import POINTED, arch_outline, head_height
    for pointed in (False, True):
        pts = arch_outline(2.0, 3.0, 3.3, 10.0, pointed)
        poly = Polygon(pts)
        assert poly.is_valid and poly.exterior.is_ccw and abs(poly.convex_hull.area - poly.area) < 1e-9    # convex: a fan
        x0, y0, x1, y1 = poly.bounds
        assert (round(x0, 6), round(y0, 6), round(x1, 6), round(y1, 6)) == (2.0, 3.0, 3.3, 10.0)       # never outside it
        assert abs(head_height(1.3, pointed) - (1.3 * POINTED if pointed else 0.65)) < 1e-12
        top = [p for p in pts if abs(p[1] - 10.0) < 1e-9]
        assert len(top) == 1 and abs(top[0][0] - 2.65) < 1e-9                                         # one apex, in the middle
    assert Polygon(arch_outline(0, 0, 1.3, 9, True)).area < Polygon(arch_outline(0, 0, 1.3, 9, False)).area


def test_a_church_has_arched_windows_no_shutters_and_keeps_every_other_walls_window_numbers():
    from v2.layers.art_a import OPEN_KIND
    house = [(1.0, 0.9, 2.1, 2.35), (4.0, 0.9, 5.1, 2.35), (7.0, 0.9, 8.1, 2.35)]
    door = [(9.5, 0.0, 10.7, 2.3, "rule:street door", "door")]
    before = _art(_scene([_wall(0, 0, house, door), _wall(1, 20, house, door), _wall(2, 40, house, door)])).openings_mesh()
    # building 1 becomes a church: its wall keeps what the house rule had as a count, and gets one tall window
    church = _wall(1, 20, [(5.35, 2.6, 6.65, 11.0)], door, worship="pointed",
                   house_rule={"windows": [list(x) for x in house], "doors": 1, "shopfronts": 0})
    A = _art(_scene([_wall(0, 0, house, door), church, _wall(2, 40, house, door)],
                    {"B1": {"source": "osm:way/1", "name": "x", "share": 1.0, "walls": 1}}))
    after = A.openings_mesh()

    def numbers(M, b):
        on = M["open_bld"] == b
        return sorted(set(zip(M["open_kind"][on].tolist(), M["tone"][on].tolist())))
    assert numbers(after, 0) == numbers(before, 0) and numbers(after, 2) == numbers(before, 2)
    assert before["tone"].tolist() == (np.arange(len(before["T"])) // 2).tolist()      # the numbers the art always used
    k1 = after["open_kind"][after["open_bld"] == 1]
    assert set(k1.tolist()) == {OPEN_KIND["church"], OPEN_KIND["portal"]}             # no house window, no shutter
    assert (after["tone"][after["open_bld"] == 1] < 0).all()
    assert (after["head"][after["open_kind"] == OPEN_KIND["church"]] == 2).all()
    assert A.styles[1].church and A.styles[1].stone and not A.styles[1].rustic
    # the arched window's triangles stay inside the layout's rectangle and reach its top and bottom
    V = after["V"][after["T"][after["open_kind"] == OPEN_KIND["church"]]].reshape(-1, 3)
    assert V[:, 0].min() >= 25.35 - 1e-9 and V[:, 0].max() <= 26.65 + 1e-9
    assert abs(V[:, 2].min() - 302.6) < 1e-9 and abs(V[:, 2].max() - 311.0) < 1e-9


def test_church_glass_and_doors_are_their_own_materials_without_light():
    from v2.layers.art_a import OPEN_KIND
    from v2.layers.common import CLASS, pal
    church = _wall(1, 20, [(5.35, 2.6, 6.65, 11.0)], [(9.5, 0.0, 10.7, 2.3, "rule:street door", "door")], worship="round",
                   house_rule={"windows": [], "doors": 1, "shopfronts": 0})
    A = _art(_scene([church], {"B1": {"source": "osm:way/1", "name": "x", "share": 1.0, "walls": 1}}))
    O = A.openings_mesh()
    for kind, lo, hi in (("church", (25.35, 302.6), (26.65, 311.0)), ("portal", (29.5, 300.0), (30.7, 302.3))):
        ti = np.flatnonzero(O["open_kind"] == OPEN_KIND[kind])
        xs, zs = np.meshgrid(np.linspace(lo[0] + 0.01, hi[0] - 0.01, 60), np.linspace(lo[1] + 0.01, hi[1] - 0.01, 200))
        P = np.column_stack([xs.ravel(), np.full(xs.size, -0.05), zs.ravel()])
        rgb, cls = A.openings_rgb(O, np.full(len(P), ti[0]), P, np.full(len(P), 1))
        names = {int(c) for c in set(cls.tolist())}
        if kind == "church":
            assert names == {CLASS["window"], CLASS["trim"]}
            glass = rgb[cls == CLASS["window"]]
            house = pal("buildings", "window")
            assert np.abs(glass - house).max(1).min() > 8                       # nowhere the house window's glass
            assert len(np.unique(np.round(glass), axis=0)) >= 4                 # leaded panes in several colours
            lum = glass @ np.array([0.2126, 0.7152, 0.0722])
            panes = lum > 0.8 * lum.max()                                       # the panes, without the lead lines
            assert panes.mean() > 0.7 and np.ptp(lum[panes]) < 0.02 * lum.max()  # every pane as light as the next
            assert (cls.reshape(xs.shape)[:2] == CLASS["trim"]).all()           # a stone sill at its foot
        else:
            assert names == {CLASS["door"], CLASS["trim"]} and CLASS["window"] not in names     # no fanlight
        # the same picture whatever the wall's direction: nothing here knows a sun
        rgb2, cls2 = A.openings_rgb(O, np.full(len(P), ti[0]), P, np.full(len(P), 1))
        assert (rgb == rgb2).all() and (cls == cls2).all()


def test_church_window_kinds_tracery_rose_and_belfry_are_drawn_in_stone_glass_and_wood_without_light():
    """Round two (13 Nov 2026): a traceried window has a straight stone mullion, a rose is a circle with stone
    spokes, a belfry opening has louvres and no glass, the portal is stone and wood; stained panes differ in colour
    and not in brightness."""
    from v2.layers.art_a import OPEN_KIND
    from v2.layers.common import CLASS
    from v2.layers.data import NIGHT_CHURCH
    wins = [(1.0, 2.6, 3.2, 11.0, "traceried"), (5.0, 6.0, 8.0, 9.0, "rose"), (9.0, 7.0, 10.0, 10.0, "belfry")]
    church = _wall(1, 20, wins, [(5.4, 0.0, 7.6, 4.0, "rule:church portal", "portal")], worship="pointed", merged=["a"],
                   house_rule={"windows": [], "doors": 0, "shopfronts": 0}, buttresses=[[3.6, 0.0, 4.5, 8.0]], courses=[2.25])
    A = _art(_scene([church], {"B1": {"source": "osm:way/1", "name": "x", "share": 1.0, "walls": 1}}))
    O = A.openings_mesh()
    assert set(O["open_kind"].tolist()) == {OPEN_KIND[k] for k in ("traceried", "rose", "belfry", "entrance")}
    assert set(O["head"][O["open_kind"] == OPEN_KIND["rose"]].tolist()) == {3}             # a circle
    V = O["V"][O["T"][O["open_kind"] == OPEN_KIND["rose"]]].reshape(-1, 3)
    assert np.hypot(V[:, 0] - 26.5, V[:, 2] - 307.5).max() <= 1.5 + 1e-9                   # inside its square's circle

    def draw(kind, lo, hi):
        ti = np.flatnonzero(O["open_kind"] == OPEN_KIND[kind])
        xs, zs = np.meshgrid(np.linspace(lo[0] + 0.01, hi[0] - 0.01, 111), np.linspace(lo[1] + 0.01, hi[1] - 0.01, 201))
        P = np.column_stack([xs.ravel(), np.full(xs.size, -0.05), zs.ravel()])
        rgb, cls = A.openings_rgb(O, np.full(len(P), ti[0]), P, np.full(len(P), 1))
        return rgb.reshape(xs.shape + (3,)), cls.reshape(xs.shape), xs, zs
    lumw = np.array([0.2126, 0.7152, 0.0722])
    # traceried: the mullion is stone all the way up its centre line to the springing; glass either side of it
    rgb, cls, xs, zs = draw("traceried", (21.0, 302.6), (23.2, 311.0))
    mid = xs.shape[1] // 2
    below = zs[:, 0] < 311.0 - 0.866 * 2.2 - 0.1
    assert (cls[below, mid] == CLASS["trim"]).all() and (cls[below][:, mid - 12] == CLASS["window"]).mean() > 0.9
    glass = rgb[cls == CLASS["window"]] @ lumw
    panes = glass > 0.8 * glass.max()
    assert np.ptp(glass[panes]) < 0.02 * glass.max() and len(np.unique(np.round(rgb[cls == CLASS["window"]]), axis=0)) >= 5
    # rose: stone spokes and glass between them, the same count on every ring of pixels round the hub
    rgb, cls, xs, zs = draw("rose", (25.0, 306.0), (28.0, 309.0))
    r = np.hypot(xs - 26.5, zs - 307.5)
    assert (cls[r < 0.15] == CLASS["trim"]).all() and (cls[(r > 0.3) & (r < 0.8)] == CLASS["window"]).mean() > 0.6
    # belfry: louvres of wood in a stone frame, no glass
    rgb, cls, xs, zs = draw("belfry", (29.0, 307.0), (30.0, 310.0))
    assert set(cls.ravel().tolist()) == {CLASS["door"], CLASS["trim"]}
    wood = rgb[cls == CLASS["door"]]
    assert len(np.unique(np.round(wood), axis=0)) == 2                                     # slats and the dark between them
    # the portal: stone orders and a tympanum, plank leaves, no glass
    rgb, cls, xs, zs = draw("entrance", (25.4, 300.0), (27.6, 304.0))
    assert set(cls.ravel().tolist()) == {CLASS["door"], CLASS["trim"]} and (cls[:60, mid - 20] == CLASS["door"]).all()
    assert (cls[-12:] == CLASS["trim"]).all()
    # the wall: the string course is stone trim, straight
    n = 400
    u, v = np.linspace(0.05, 11.95, n), np.full(n, 2.25)
    P = np.column_stack([20 + u, np.zeros(n), 300 + v])
    cl = np.full(n, CLASS["building"])
    A.tri_wall = np.zeros(1, np.int64)
    A.walls_rgb(np.full(n, 1), np.zeros(n, np.int64), P, np.zeros(n), np.zeros(n), cls_out=cl)
    assert (cl[(u < 3.6) | (u > 4.5)] == CLASS["trim"]).all()                              # the course, up to the buttress
    v = np.linspace(1.0, 7.9, n)
    P = np.column_stack([np.full(n, 20 + 4.05), np.zeros(n), 300 + v])
    cl = np.full(n, CLASS["building"])
    face = A.walls_rgb(np.full(n, 1), np.zeros(n, np.int64), P, np.zeros(n), np.zeros(n), cls_out=cl)
    P[:, 0] = 20 + 3.66
    line = A.walls_rgb(np.full(n, 1), np.zeros(n, np.int64), P, np.zeros(n), np.zeros(n))
    P[:, 0] = 20 + 5.0                                                                     # plain wall, off any drawn line
    wall = A.walls_rgb(np.full(n, 1), np.zeros(n, np.int64), P, np.zeros(n), np.zeros(n))
    # the buttress: the wall's own stone a little lighter, between two dark upright lines, bottom to top
    assert (cl[np.abs(v - 2.25) > 0.3] == CLASS["building"]).all()
    low = (v < 4.0) & (np.abs(v - 2.25) > 0.3)                                             # its lower stage, off the course
    assert (line @ lumw)[low].mean() < 0.75 * (wall @ lumw)[low].mean()
    assert 1.0 < np.median(face @ lumw) / np.median(wall @ lumw) < 1.08
    # by night: glass kinds have a row, a belfry opening has none
    assert NIGHT_CHURCH[("traceried", "pointed")] == 11 and NIGHT_CHURCH[("rose", "round")] == 12 and ("belfry", "round") not in NIGHT_CHURCH


def test_a_church_wall_turned_round_keeps_the_night_rows_the_house_rule_had():
    """A window's seed in the viewer is its row number. A church wall whose frame was turned round (its normal had
    pointed into the building) keeps the dark rows it had when it faced the camera in the house rule's frame, and
    gives none when it did not: every other building's rows stay where they were."""
    from types import SimpleNamespace
    from v2.layers.data import NIGHT_DARK, night_data
    house = [(1.0, 0.9, 2.1, 2.35), (4.0, 0.9, 5.1, 2.35)]
    hr = {"windows": [list(x) for x in house], "doors": 1, "shopfronts": 0}
    out = [[0, 0], [12, 0], [12, 12], [0, 12], [0, 0]]
    glass = [(5.0, 2.6, 7.0, 11.0, "traceried"), (9.0, 7.0, 10.0, 10.0, "belfry")]

    def rows(walls):
        sc = _scene(walls, {"B1": {"source": "osm:way/1", "name": "x", "share": 1.0, "walls": 1}})
        win, _ = night_data(SimpleNamespace(scene=sc, ground_osm_path=None))
        return win
    before = rows([_wall(0, 0, house), _wall(1, 20, house), _wall(2, 40, house)])          # all three face the camera
    assert before[:, 6].tolist() == [0, 0, 1, 1, 2, 2]
    # building 1 is a church; its wall faced the camera and still does: dark rows in place, its glass at the end
    same = rows([_wall(0, 0, house), _wall(1, 20, glass, worship="round", house_rule=hr), _wall(2, 40, house)])
    assert same[:, 7].tolist() == [0, 0, NIGHT_DARK, NIGHT_DARK, NIGHT_DARK, 0, 0, 10]      # no row for the belfry opening
    assert (same[[0, 1, 5, 6]] == before[[0, 1, 4, 5]]).all()
    # the wall was turned round and now faces away: the dark rows stay, no glass is seen
    away = rows([_wall(0, 0, house), _wall(1, 20, glass, worship="round", normal=[0.0, 1.0], house_rule=dict(hr, outline=out)),
                 _wall(2, 40, house)])
    assert away[:, 7].tolist() == [0, 0, NIGHT_DARK, NIGHT_DARK, NIGHT_DARK, 0, 0]
    # it had faced away and was turned to the camera: no dark rows (it had none), its glass at the end
    to = rows([_wall(0, 0, house), _wall(1, 20, glass, worship="round", house_rule=dict(hr, outline=out)), _wall(2, 40, house)])
    assert to[:, 7].tolist() == [0, 0, 0, 0, 10] and (to[:4] == before[[0, 1, 4, 5]]).all()


def test_a_described_walls_opening_has_its_own_head_and_a_flat_one_is_its_rectangle():
    """Landmarks as they are (23 Nov 2026): on a church whose windows are pointed, a described opening can be round
    or flat. A flat head is a lintel: glass up to a stone frame under the rectangle's top, in every corner."""
    from v2.layers.art_a import HEAD, OPEN_KIND
    from v2.layers.common import CLASS
    wins = [(1.0, 2.0, 2.0, 5.0, "lancet"), (3.0, 2.0, 4.0, 5.0, "lancet", "round"), (5.0, 2.0, 6.0, 5.0, "lancet", "flat"),
            (7.0, 6.0, 8.3, 9.5, "belfry", "round")]
    church = _wall(1, 20, wins, worship="pointed", merged=["a"], landmark="x",
                   house_rule={"windows": [], "doors": 0, "shopfronts": 0}, buttresses=[], courses=[])
    A = _art(_scene([church], {"B1": {"source": "osm:way/1", "name": "x", "share": 1.0, "walls": 1}}))
    O = A.openings_mesh()
    heads = {}
    for t in range(len(O["T"])):
        x = O["V"][O["T"][t]][:, 0].min()
        heads.setdefault(int(np.floor(x - 20.0 + 1e-6)), set()).add(int(O["head"][t]))
    assert heads == {1: {HEAD["pointed"]}, 3: {HEAD["round"]}, 5: {HEAD["flat"]}, 7: {HEAD["round"]}}
    # the flat one is the whole rectangle: two triangles, and glass in its top corners inside the frame
    flat = np.flatnonzero(O["head"] == HEAD["flat"])
    assert len(flat) == 2
    V = O["V"][O["T"][flat]].reshape(-1, 3)
    assert abs(V[:, 0].min() - 25.0) < 1e-9 and abs(V[:, 0].max() - 26.0) < 1e-9 and abs(V[:, 2].max() - 305.0) < 1e-9
    xs, zs = np.meshgrid(np.linspace(25.01, 25.99, 99), np.linspace(302.01, 304.99, 299))
    P = np.column_stack([xs.ravel(), np.full(xs.size, -0.05), zs.ravel()])
    _, cls = A.openings_rgb(O, np.full(len(P), flat[0]), P, np.full(len(P), 1))
    cls = cls.reshape(xs.shape)
    assert (cls[-5:] == CLASS["trim"]).all() and (cls[:5] == CLASS["trim"]).all()          # a lintel and a sill
    corner = (xs > 25.2) & (xs < 25.4) & (zs > 304.6) & (zs < 304.8)                        # where an arch would be stone
    assert (cls[corner] == CLASS["window"]).mean() > 0.8
    # the pointed one beside it is stone there: the head has come in
    xs2 = xs - 4.0
    P2 = np.column_stack([xs2.ravel(), np.full(xs.size, -0.05), zs.ravel()])
    ti = np.flatnonzero(O["head"] == HEAD["pointed"])
    _, cls2 = A.openings_rgb(O, np.full(len(P2), ti[0]), P2, np.full(len(P2), 1))
    cls2 = cls2.reshape(xs.shape)
    edge = (xs2 > 21.0) & (xs2 < 21.08) & (zs > 304.6) & (zs < 304.8)
    assert (cls2[edge] == CLASS["trim"]).all()


def test_houses_by_rule_have_their_colours_and_a_roof_is_the_photos():
    """The owner, 26 Nov 2026: the houses' different colours are back, in the cartoon look; a roof's covering is the
    one the orthophoto shows (scene/roofs.py), else slate."""
    from v2.layers.art_a import FLAT_ROOFS, GRAIN, ROOF_STROKE, by_share
    styles = [Style(f"ACT_{i}", "gable") for i in range(400)]
    assert {s.facade for s in styles} == set(FACADES)                    # every colour is used
    assert all(s.roof_name.startswith("roof_slate") and s.courses == "slate" for s in styles)   # not read: slate
    assert by_share([("a", 0.5), ("b", 0.5), ("c", 0.0)], 0.999999) == "b" and by_share([("a", 1.0)], 0.0) == "a"
    # the photo's covering wins over the rule, a well-known building's own over the photo
    t = Style("ACT_1", "gable", roof="roof_tile_brown")
    assert t.roof_name == "roof_tile_brown" and t.courses == "tile"
    k = Style("ACT_z", "gable", {"facade": "facade_pink", "roof": "roof_tile"}, roof="roof_slate_blue")
    assert k.facade == "facade_pink" and k.roof_name == "roof_tile" and k.courses == "tile"
    # a flat roof takes a flat roof's covering only; a pitched roof never a flat roof's
    assert Style("ACT_2", "flat", roof="roof_flat_gravel").roof_name == "roof_flat_gravel"
    assert Style("ACT_2", "flat", roof="roof_tile").roof_name == "roof_flat" and Style("ACT_2", "flat").courses is None
    assert Style("ACT_3", "hip", roof="roof_flat_green").roof_name.startswith("roof_slate")
    assert set(FLAT_ROOFS) == {"roof_flat", "roof_flat_gravel", "roof_flat_green"}
    assert GRAIN == 0.0 and ROOF_STROKE["gain"] > 1
