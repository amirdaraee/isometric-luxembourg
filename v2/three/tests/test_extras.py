"""Extras (spec: v2/docs/specs/extras.md): shapes, open roofs, platforms."""
import numpy as np
import shapely
from shapely.geometry import LineString, box

from v2.layers.common import CLASS
from v2.three.bake import VERTEX
from v2.three.extras import open_roofs
from v2.three.extras.shapes import Shapes


class Level:
    def at(self, p):
        return np.full(np.size(p) // 2, 100.0)


def house(x0, y0, x1, y1, h):
    q = [(x0, y0), (x1, y0), (x1, y1), (x0, y1)]
    walls = [{"ring": [[*a, 100], [*b, 100], [*b, 100 + h], [*a, 100 + h], [*a, 100]]} for a, b in zip(q, q[1:] + q[:1])]
    return {"footprint": [[[*q, q[0]]]], "walls": walls}


def test_a_prism_is_closed_and_looks_outward():
    S = Shapes()
    S.prism(box(0, 0, 4, 2).difference(box(1, 0.5, 2, 1.5)), 0, 3, (1, 2, 3), bottom=True)
    V = np.concatenate(S.V)
    assert abs(np.einsum("ij,ij->i", V[:, 0], np.cross(V[:, 1], V[:, 2])).sum() / 6 - 21) < 1e-6          # its volume, by its faces


def test_walls_go_only_where_the_inner_side_is_a_platform():
    B = [house(0, 0, 60, 8, 5), house(100, 0, 160, 8, 5), house(200, 0, 260, 8, 14)]
    O = open_roofs.OpenRoofs(B, Level(), [box(-5, 1, 65, 7), box(195, 1, 265, 7)], [])
    assert set(O.walls) == {0} and len(O.walls[0]) == 4                      # (the second has no platform, the third stands high over one)
    t = np.zeros((2, 3), VERTEX)
    t["pos"][0], t["pos"][1] = [[1, 0, 100], [2, 0, 100], [2, 0, 104]], [[1, 1, 105], [2, 1, 105], [2, 2, 105]]
    t["nrm"][0, :, 1], t["nrm"][1, :, 2] = -32767, 32767
    t["meta"][0, :, 2], t["meta"][1, :, 2] = CLASS["window"], CLASS["roof"]
    assert O.drop(t, np.zeros(3)).tolist() == [True, False]
    t["ext"][:, :, 0] = 1
    assert not O.drop(t, np.zeros(3)).any()


def test_the_rim_follows_the_roof_not_the_wall():
    roof = np.array([[[0, 0, 105], [10, 0, 105], [10, 8, 105]], [[0, 0, 105], [10, 8, 105], [0, 8, 105]]], float)
    P = open_roofs.rim(roof, {"a": np.array([0.0, 0]), "b": np.array([10.0, 0]), "n": np.array([0.0, -1])})
    assert len(P) == 2 and P[..., 2].min() > 104.4 and np.allclose(P[..., 1], 0)


def test_columns_reach_the_roof_and_a_platform_clears_the_ground():
    S = Shapes()
    top = open_roofs.platform(S, box(0, 0, 60, 6), Level())
    assert np.allclose(top([[5, 3], [55, 3]]), 100.55)
    roof = np.array([[[0, 0, 105], [60, 0, 105], [60, 6, 105]], [[0, 0, 105], [60, 6, 105], [0, 6, 105]]], float)
    S = Shapes()
    n = open_roofs.columns(S, box(0, 0, 60, 6), open_roofs.Heights(roof), top)
    z = np.concatenate(S.V)[..., 2]
    assert n == 7 and z.min() < 100.55 and z.max() < 105
    open_roofs.stairs(S, LineString([(10, 3), (16, 3)]), None, top)
    assert np.isfinite(np.concatenate(S.V)).all() and shapely.__version__


def test_each_water_tower_has_its_height_and_stands_in_its_outline():
    from v2.three.extras import towers
    # the official model's height; Gasperich 68.43 m as published
    for draw, high, wide in ((towers.belair, 33.2, 9), (towers.cessange, 25.5, 13), (towers.limpertsberg, 27.8, 7), (towers.kirchberg, 44.9, 14), (towers.gasperich, 68.43, 9), (towers.rham, 6.2, 4)):
        S = Shapes()
        S.thing((0, 0))
        draw(S, np.zeros(2), 300.0)
        V = np.concatenate(S.V)
        assert np.isfinite(V).all()
        body = V[np.ptp(V[..., :2], axis=1).max(1) > 0.15]                      # (masts are thinner)
        assert abs(body[..., 2].max() - 300 - high) < 2, draw.__name__
        assert np.hypot(*V.reshape(-1, 3)[:, :2].T).max() < wide, draw.__name__


def test_letters_read_from_outside_and_have_their_width():
    from v2.three.extras import kit
    assert all(len(rows) == 7 and max(rows) < 32 for rows in kit.FONT.values())
    assert kit.plain("Théâtre d’été") == "THEATRE D'ETE"
    S = Shapes()
    S.thing((0, 0))
    kit.letters(S, "POLICE", (0, 0), (1, 0), 3.0, 0.7, (1, 2, 3), (0, -1))
    V = np.concatenate(S.V)
    n = np.cross(V[:, 1] - V[:, 0], V[:, 2] - V[:, 0])
    assert (n[:, 1] < 0).all()                                                # (they look the way their wall does)
    assert abs(np.ptp(V[..., 0]) - kit.text_width("POLICE", 0.7)) < 0.01 and V[..., 2].min() >= 3 - 1e-9 and V[..., 2].max() <= 3.7 + 1e-9


def test_every_flag_and_emblem_can_be_drawn():
    from v2.three.extras import kit
    for kind in kit.FLAGS:
        S = Shapes()
        S.thing((0, 0))
        kit.flag(S, (0, 0), 100.0, kind)
        kit.wall_flag(S, (0, 0), (0, -1), 104.0, kind)
        V = np.concatenate(S.V)
        assert np.isfinite(V).all() and np.abs(V[..., :2]).max() < 3


def test_a_front_looks_on_the_street_and_not_on_a_neighbour():
    from types import SimpleNamespace

    from v2.three.extras import kit
    road = {"mode": "road", "structure": "ground", "width": 6, "en": [[-20, -12, 0], [40, -12, 0]]}
    foot = [box(0, 0, 12, 8), box(0, 10, 12, 18)]
    F = kit.Fronts(SimpleNamespace(graph={"edges": [road]}), foot)
    m, u, n, size = F.front(0)
    assert np.allclose(n, [0, -1]) and np.allclose(m, [6, 0]) and size == 12 and np.allclose(u, [1, 0])
    assert not F.free(box(4, -12, 6, -11)) and not F.free(box(4, 3, 6, 5)) and F.free(box(4, -6, 6, -4))


def test_a_shop_has_its_front_and_its_tables_stand_clear():
    from types import SimpleNamespace

    from v2.three.extras.shops import Streets
    road = {"mode": "road", "structure": "ground", "width": 6, "en": [[-20, -16, 0], [40, -16, 0]], "cls": "residential", "name": "Rue"}
    tram = {"mode": "tram", "structure": "ground", "width": 3, "en": [[-20, -9, 0], [40, -9, 0]], "cls": "tram", "name": ""}
    b = {**house(0, 0, 12, 8, 9), "ridge_z": 109.0, "eave_z": 109.0, "ground_z": 100.0}
    J = SimpleNamespace(graph={"edges": [road, tram]}, shapes=Shapes(), buildings=[b], ground=Level())
    T = Streets(J, np.array([[2.0, -3.0, 2.0]]))
    T.fronts([({"shop": "books", "name": "Livres"}, shapely.Point(3, 2)), ({"amenity": "cafe", "name": "Café", "outdoor_seating": "yes"}, shapely.Point(9, 2))])
    assert T.count["fronts"] == 2 and T.count["tables"] >= 2 and T.count["people"] > 0
    V, how = np.concatenate(J.shapes.V), np.concatenate(J.shapes.how)
    assert V[..., 1].min() > -7.4 and V[..., 0].min() > -0.5                      # off the track; no wider than the wall
    assert not any(q.distance(shapely.Point(2, -3)) < 0.6 for c in T.taken.values() for q in c)            # none on the tree
    assert (how[:, 0] == 3).any() and (how[:, 1] & 4).any() and set(np.unique(how[:, 1])) == {0, 8, 12}


def crossroads():
    from types import SimpleNamespace
    e = lambda i, a, b, p, **k: {"way": i, "a": a, "b": b, "mode": "road", "structure": "ground", "layer": 0, "cls": "primary", "name": "", "width": 6.5, "lanes": 2, "oneway": False, "en": p, **k}    # noqa: E731
    E = [e(1, 10, 0, [[-60, 0], [0, 0]]), e(2, 0, 11, [[0, 0], [60, 0]]), e(3, 12, 0, [[0, -60], [0, 0]]), e(4, 0, 13, [[0, 0], [0, 60]]),
         {**e(5, 20, 21, [[-8, -8], [-8, 8]]), "mode": "path", "cls": "footway", "crossing": "zebra", "width": 2}]
    return SimpleNamespace(graph={"edges": E}, shapes=Shapes(), ground=Level(), at=[], waits=[], outline=box(-50, -50, 50, 50), buildings=[])


def test_lines_keep_off_junctions_crossings_and_the_maps_edge():
    from v2.three.extras.lines import Lines
    J = crossroads()
    T = Lines(J, {1: {"turn:lanes:forward": "left|through;right"}})
    J.shapes.thing(None, "transport")
    for i in range(4):
        T.stroke(i, shapely.LineString(T.xy[i] + [0, 2.9] if i < 2 else T.xy[i] + [2.9, 0]))
    V = np.concatenate(J.shapes.V)
    c = V.mean(1)
    assert np.abs(V[..., :2]).max() <= 50
    assert not ((np.abs(c[:, 0]) < 3.2) & (np.abs(c[:, 1]) < 3.2)).any()
    assert not ((np.abs(c[:, 0] + 8) < 1.9) & (np.abs(c[:, 1]) < 3.25)).any()
    T.stops([("traffic_signals", {}, shapely.Point(0, 0))])
    assert T.count["lines to wait at"] == 4
    west = next(w for w in J.waits if w[1] == 0)
    assert -11.5 < west[2] < -10 and west[4:6] == [1.0, 0.0]                       # behind the crossing, looking to the junction


def test_arrows_and_lanes_are_read_from_the_tags():
    from v2.three.extras.lines import arrow, cycle_sides, lanes_of
    assert arrow("none") is None and arrow("") is None
    assert arrow("left").bounds[0] < -1 and arrow("right").bounds[2] > 1 and arrow("through;right").bounds[3] == 4.0
    assert lanes_of({"turn:lanes:forward": "left|through", "bus:lanes:forward": "|designated"}, "forward") == (["left", "through"], [False, True])
    assert lanes_of({"lanes:psv:backward": "1"}, "backward") == ([], ["last"]) and lanes_of({}, "") == ([], [])
    assert cycle_sides({"cycleway:both": "lane"}, False) == [-1, 1] and cycle_sides({"cycleway:right": "lane"}, False) == [-1] and cycle_sides({"cycleway": "no"}, False) == []


def test_a_standing_train_fits_its_siding_and_faces_look_outward():
    from v2.layers import models as M
    from v2.three.extras.trains import GAP, container, faces_of, make_up, tank
    for seed in range(40):
        t = make_up(120, seed)
        assert sum(v[0] + GAP for v in t) <= 120
        assert not t or t[0][0] != 26.0 or t[0][3] is False
    for parts in (M.coach(True), container(1), tank(0)):
        for v, *_ in parts:
            mid = v.reshape(-1, 3).mean(0)
            for q, _ in faces_of([(v, (1, 2, 3), None)]):
                n = np.cross(q[1] - q[0], q[2] - q[0])
                assert n @ (q.mean(0) - mid) >= -1e-9


def test_the_tracks_in_use_are_found_on_the_map(tmp_path):
    import json

    from v2.three.extras.trains import used_tracks
    (tmp_path / "vehicles.json").write_text(json.dumps({"origin_en": [100, 200], "unit_m": 0.25}))
    (tmp_path / "transit.json").write_text(json.dumps({"shapes": [[0, 0, 40, -80], [0, 0, 4, 4]], "trips": [{"s": 0, "k": "train"}, {"s": 1, "k": "bus"}]}))        # (north is less there)
    got = used_tracks(tmp_path, box(90, 190, 130, 240))
    assert len(got) == 1 and np.allclose(got[0].coords, [[100, 200], [110, 220]])


def test_a_siding_is_cut_where_no_train_can_turn():
    from v2.three.extras.trains import runs
    got = runs(shapely.LineString([(0, 0), (50, 2), (100, 8), (50, 5), (0, 5)]))
    assert [len(g.coords) for g in got] == [3, 3] and got[0].coords[-1] == got[1].coords[0] == (100, 8)
