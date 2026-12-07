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


def boxes_grid(cols, rows, w=1.2, h=1.8, label=0, score=0.3):
    return [[c - w / 2, v, c + w / 2, v + h, score, label] for v in rows for c in cols]


def test_a_walls_windows_are_the_detectors_boxes_set_straight():
    g = P["grid"]
    B = boxes_grid([2.0, 5.0, 8.0, 11.0], [4.5, 8.0])
    B[1][1] += 0.12                                            # a box a little off its row
    del B[6]                                                   # a window the detector missed (behind a flag)
    B.append([6.0, 0.2, 8.0, 2.4, 0.2, 0])                     # a van at the wall's foot: one box, a stray
    G = F.grid(B, 13.0, g)
    assert [r[2] for r in G["rows"]] == [4, 4] and len(G["windows"]) == 8 and G["pitch"] == 3.0
    assert len({w[1] for w in G["windows"]}) == 2 and all(abs(w[2] - w[0] - 1.2) < 1e-6 for w in G["windows"])
    assert F.grid([[1.0, 1.0, 2.0, 2.5, 0.3, 0]], 13.0, g) is None          # one window on a long wall: not believed
    assert F.grid([[1.0, 1.0, 2.0, 2.5, 0.05, 0]] * 4, 13.0, g) is None     # under the score


def test_a_window_boxed_whole_gives_its_glass_and_its_head():
    g = P["grid"]
    # a row of windows in stone frames with pediments: two boxed by their glass, the others whole
    whole = boxes_grid([3.0, 7.0, 15.0, 19.0], [6.0], w=3.2, h=5.2, label=2)
    glass = boxes_grid([11.0, 23.0], [6.4], w=1.8, h=3.5)
    lamps = boxes_grid([5.0, 9.0, 13.0], [9.0], w=0.6, h=1.2)   # between them, lamps on the wall
    G = F.grid(whole + glass + lamps, 26.0, g)
    assert len(G["rows"]) == 1 and G["rows"][0][2] == 6
    v0, v1, n, head, _ = G["rows"][0]
    assert (v0, v1) == (6.4, 9.9) and abs(G["win"][0] - 1.8) < 1e-6 and abs(head - 1.3) < 1e-6


def test_a_wall_that_was_not_seen_gets_its_buildings_rows():
    from v2.data.scene.facades import layout_rows
    poly = Polygon([(0, 0), (12, 0), (12, 14), (0, 14)])
    seen = {"rows_z": [[101.0, 103.0, 0.0], [305.0, 307.4, 1.2], [309.0, 311.4, 0.0]], "window": [1.4, 2.4], "bay_m": 3.0}
    floors, bays, wins = layout_rows(poly, 12.0, 300.0, seen, PF)       # the first row lies under this wall's foot
    assert (floors, bays) == (2, 4) and sorted({w[1] for w in wins}) == [5.0, 9.0] and all(abs(w[2] - w[0] - 1.4) < 1e-6 for w in wins)


def test_the_reading_of_the_dressings_goes_into_the_record_where_it_is_sure():
    rec = {"front": "facade_white", "source": "read", "kind": "house", "colour_by": "the wall between the windows"}
    st = {"wall": "cream", "kind": "historic", "trim": "sandstone", "frames": True, "quoins": True, "bands": True,
          "shutters": False, "shutter_colour": None, "balconies": False, "ground": "stone", "sure": True}
    out = F.with_style(rec, st, P)
    # between two plain renders the measure between the windows stays; the kind and the dressings are the reading's
    assert out["front"] == "facade_white" and out["kind"] == "historic" and out["style"]["trim"] == "sandstone"
    assert F.with_style(rec, dict(st, wall="pink"), P)["front"] == "facade_pink"
    assert F.with_style(rec, dict(st, sure=False), P) is rec and F.with_style(None, st, P) is None


def test_the_art_draws_the_dressings_as_read_and_nothing_by_chance():
    from v2.layers.art_a import B, Style
    plain = {"front": "facade_white", "kind": "house", "style": {"trim": "none", "frames": False, "quoins": None, "bands": False, "shutters": True, "shutter_colour": "brown"}}
    for bid in ("a", "b", "c", "d", "e", "f"):
        s = Style(bid, "gabled", front=plain)
        assert not (s.frames or s.bands or s.quoins or s.rustic or s.grand) and s.shutters
        assert np.allclose(s.shutter, B("shutter_brown"))
    grand = {"front": "facade_white", "kind": "house", "style": {"trim": "sandstone", "frames": True, "quoins": True, "bands": True, "shutters": None}}
    s = Style("a", "hipped", front=grand)
    assert s.grand and s.frames and s.bands and s.quoins and not s.shutters and np.allclose(s.surround, s.trim)
    # a building's own entry goes first
    s = Style("a", "hipped", known={"facade": "facade_white", "grand": True, "pediments": True}, front=plain)
    assert s.grand and s.pediments and s.frames and not s.shutters


def test_the_reader_on_the_laptop_learns_an_answer_and_knows_when_it_is_sure(tmp_path):
    from v2.data.scene import reader
    rng = np.random.default_rng(1)
    # 200 walls in 16 numbers: the first number says the answer, clearly for some and barely for others
    y = [bool(i % 2) for i in range(200)]
    X = rng.normal(0, 1, (200, 16)).astype(np.float32)
    X[:, 0] = [(1 if v else -1) * (3.0 if i < 100 else 0.3) for i, v in enumerate(y)] + rng.normal(0, 1, 200)
    g = [f"b{i}" for i in range(200)]
    pred, marg = reader.crossed(X, y, g, 10.0)
    sure = reader.sure_margins(pred, marg, y, 0.95, 15)
    assert sure["True"]["cases"] >= 40 and sure["True"]["right"] >= 0.95 and sure["True"]["cases"] < sure["True"]["said"]
    m = reader.fit(X, y, 10.0)
    m["sure"] = {c: s["margin"] for c, s in sure.items()}
    reader.save({"frames": m}, {"test": 1}, tmp_path / "r.npz")
    M = reader.load(tmp_path / "r.npz")
    clear, faint = np.zeros(16, np.float32), np.zeros(16, np.float32)
    clear[0], faint[0] = 3.0, 0.05
    assert reader.ask(M, "frames", clear) == (True, True) and reader.ask(M, "frames", faint)[1] is False
    assert reader.ask(M, "kind", clear) == (None, False) and reader.ask(M, "frames", None) == (None, False)
    assert reader.load(tmp_path / "none.npz") == {}


def test_a_building_nobody_read_is_asked_of_the_reader():
    yes = {"classes": [False, True], "mu": np.zeros(2, np.float32), "sd": np.ones(2, np.float32),
           "W": np.array([[-1, 1], [0, 0], [0, 0]], np.float32), "sure": {"True": 0.5, "False": None}}
    kind = {"classes": ["house", "modern"], "mu": np.zeros(2, np.float32), "sd": np.ones(2, np.float32),
            "W": np.array([[0, 0], [-1, 1], [0, 0]], np.float32), "sure": {"modern": 1.0, "house": None}}
    M = {"frames": yes, "kind": kind}
    rec = {"front": "facade_white", "source": "measured", "kind": None}
    out = F.with_reader(rec, [np.array([2.0, 2.0])], True, M, P)
    assert out["kind"] == "modern" and out["kind_by"] == "reader"
    assert out["style"]["frames"] is True and out["style"]["trim"] == "sandstone" and out["style"]["by"] == "reader"
    assert out["style"]["bands"] is False and out["style"]["shutters"] is None and out["style"]["quoins"] is None
    # a coloured wall's trim is white paint; a wall said to be without frames has no trim
    assert F.with_reader(dict(rec, front="facade_pink"), [np.array([2.0, 0.0])], True, M, P)["style"]["trim"] == "white"
    assert F.with_reader(rec, [np.array([-2.0, 0.0])], True, M, P)["style"]["trim"] == "none"
    # no wall seen: its kind only; a sure first reading keeps its kind; nothing without a vector or a model
    out = F.with_reader(rec, [np.array([2.0, 2.0])], False, M, P)
    assert out["kind"] == "modern" and "style" not in out
    assert F.with_reader(dict(rec, source="read", kind="house"), [np.array([2.0, 2.0])], False, M, P)["kind"] == "house"
    assert F.with_reader(rec, [], True, M, P) is rec and F.with_reader(rec, [np.array([2.0, 2.0])], True, {}, P) is rec


def test_the_colour_of_a_building_nobody_read_is_the_readers_of_its_measure():
    from v2.data.scene import reader
    pal = palette()["buildings"]
    rng = np.random.default_rng(1)
    # read buildings: white ones measured light and bluish (in shade), ochre ones warm; one pink, too few to be a class
    M, fronts = {}, {}
    for i in range(60):
        name = "facade_white" if i % 2 else "facade_ochre"
        rgb = (np.array([150, 158, 170.0]) if i % 2 else np.array([170, 140, 90.0])) + rng.normal(0, 4, 3)
        M[f"b{i}"] = {"rgb": rgb.tolist(), "true": F.true_colour(rgb, P).tolist(), "dark": 0.1}
        fronts[f"b{i}"] = name
    M["p"], fronts["p"] = {"rgb": [200, 150, 150], "true": [250, 160, 160], "dark": 0.1}, "facade_pink"
    assert set(reader.folded(list(fronts.values()), pal, 15)) == {"facade_white", "facade_ochre"}
    models, about = reader.train({}, {}, {}, {}, dict(P["reader"], lam_front=1.0), lambda *a: None, M, fronts, pal)
    assert set(models) == {"front"} and about["front"]["right"] > 0.9
    ring, _ = wall(12.0, 12.6)
    b = {"eave_z": 104.0, "ground_z": 100.0, "walls": [{"id": "w", "ring": ring.tolist()}]}
    shade = {"front": "facade_blue", "rgb": [150, 158, 170], "true": F.true_colour((150, 158, 170), P).tolist(), "dark": 0.1, "walls": 2}
    # the rule calls the white wall in shade something darker; the reader, taught by the readings, white
    assert F.decide(b, shade, None, P, pal)["front"] != "facade_white" and "front_by" not in F.decide(b, shade, None, P, pal)
    d = F.decide(b, shade, None, P, pal, models=models)
    assert d["front"] == "facade_white" and d["front_by"] == "reader" and d["source"] == "measured"
    # a reading still decides
    r = {"front": "pink", "kind": "house", "sure": True}
    assert F.decide(b, shade, r, P, pal, models=models)["front"] == "facade_pink"


def test_the_rule_gives_a_house_its_dressings_as_often_as_the_readings_found_them():
    from v2.layers.art_a import RULE_SHARES, Style
    n = 3000
    S = [Style(f"house{i}", "gabled") for i in range(n)]
    plain = [s for s in S if not s.stone and not s.grand]
    for key in ("frames", "bands", "quoins", "shutters"):
        share = sum(bool(getattr(s, key)) for s in plain) / len(plain)
        assert abs(share - RULE_SHARES[key]) < 0.03, (key, share)
    # a well-known building keeps its frames and bands
    s = Style("a", "hipped", known={"facade": "facade_white"})
    assert s.frames and s.bands
