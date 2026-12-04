"""Layers 12 and 13: the models and the events' objects (v2/layers/models.py, events.py)."""
import json
import re

import numpy as np
import shapely

from v2.config import REPO
from v2.layers import events, models


def test_the_models_are_flat_faced_meshes_with_their_parts_classes():
    M, info = models.build_all()
    assert M.shape[1] == 10 and len(M) % 3 == 0 and np.isfinite(M).all()
    assert np.abs(np.linalg.norm(M[:, 3:6], axis=1) - 1).max() < 1e-4
    assert set(np.mod(M[:, 9], 16).astype(int)) <= set(models.CLASSES.values())
    by = {m["kind"]: M[m["first"]:m["first"] + m["count"]] for m in info}
    assert sum(m["count"] for m in info) == len(M) and info[0]["first"] == 0
    # a car: tinted paint (one mesh for every colour), glass, head and tail lamps; its nose is at +x
    car = by["car"]
    cls = np.mod(car[:, 9], 16).astype(int)
    assert (car[:, 9] >= 16).any() and {1, 2, 3} <= set(cls)
    assert car[cls == models.CLASSES["head"], 0].min() > 2.0 and car[cls == models.CLASSES["tail"], 0].max() < -2.0
    assert (car[car[:, 9] >= 16, 6:9] <= 1.0).all()                        # a tinted part's own colour is a share
    # nothing reaches under the ground, and a model's underside is not drawn
    assert M[:, 2].min() >= -1e-6
    assert not ((M[:, 5] < -0.99) & (M[:, 2] < 0.05)).any()
    # an event's lamps are of the classes the viewer lights at night: a lit star, and the bulbs that twinkle
    assert (np.mod(by["chalet"][:, 9], 16) == models.CLASSES["glow"]).any()
    assert (np.mod(by["chalet"][:, 9], 16) == models.CLASSES["twinkle"]).sum() > 100
    assert (np.mod(by["fir"][:, 9], 16) == models.CLASSES["twinkle"]).sum() > 1000


def test_a_rides_turning_parts_turn_and_the_rest_stands():
    """What turns (models.py): a roundabout about its mast, a big wheel's rim about its axle with its cabins hanging
    level, a pyramid's sails; a model's code holds which part a vertex is of."""
    M, info = models.build_all()
    by = {m["kind"]: (M[m["first"]:m["first"] + m["count"]], m["turns"]) for m in info}
    assert all(len(t) <= models.MAX_TURNS and int((v[:, 9] // 32).max()) <= len(t) for v, t in by.values())
    assert [k for k, (_, t) in by.items() if t] == ["roundabout", "reindeer_ride", "big_wheel", "pyramid", "big_flag"]
    # a roundabout: its step stands, the rest goes round its middle, a quarter turn in pi seconds at 0.5 rad/s
    V, T = by["roundabout"]
    P = models.turned(V, T, np.pi)
    still = V[:, 9] < 32
    assert still.any() and np.allclose(P[still], V[still, :3])
    assert np.allclose(P[~still, 0], -V[~still, 1], atol=1e-5) and np.allclose(P[~still, 1], V[~still, 0], atol=1e-5)
    assert np.allclose(P[~still, 2], V[~still, 2], atol=1e-6)
    # the big wheel: the rim's points keep their distance from the axle; a cabin goes round and stays as it hangs
    V, T = by["big_wheel"]
    W = models.WHEEL
    t = 0.25 * 2 * np.pi / W["rad_s"]                                   # a quarter of a turn
    P = models.turned(V, T, t)
    which = (V[:, 9] // 32).astype(int)
    rim = which == 1
    d0 = np.hypot(V[rim, 1], V[rim, 2] - W["cz"]); d1 = np.hypot(P[rim, 1], P[rim, 2] - W["cz"])
    assert np.allclose(d0, d1, atol=1e-4) and np.allclose(P[rim, 0], V[rim, 0], atol=1e-6) and np.abs(P[rim] - V[rim, :3]).max() > 10
    assert len(T) == 1 + W["cabins"] and all(x["anchor"] is not None for x in T[1:]) and T[0]["anchor"] is None
    for j in range(W["cabins"]):
        cab = which == 2 + j
        moved = P[cab] - V[cab, :3]
        assert cab.any() and np.allclose(moved, moved[0], atol=1e-5) and np.linalg.norm(moved[0]) > 10      # carried, not turned
    assert P[:, 2].min() >= -1e-6                                       # no cabin goes through the ground
    for t in np.linspace(0, 2 * np.pi / W["rad_s"], 13):
        assert models.turned(V, T, t)[:, 2].min() >= -1e-6


def test_a_vehicles_model_is_as_long_as_the_simulation_moves_it():
    """The viewer's sizes (vehicles.ts SIZES) and the models' are the same numbers, and each mesh has that length."""
    ts = (REPO / "v2/web/src/vehicles.ts").read_text()
    body = ts[ts.index("export const SIZES"):ts.index("};", ts.index("export const SIZES"))]
    sizes = {k: tuple(float(x) for x in v.split(",")) for k, v in re.findall(r"(\w+): \[([^\]]+)\]", body)}
    assert sizes == {k: tuple(map(float, v)) for k, v in models.SIZES.items()}
    M, info = models.build_all()
    for m in info:
        if m["kind"] in models.SIZES:
            v = M[m["first"]:m["first"] + m["count"]]
            assert abs((v[:, 0].max() - v[:, 0].min()) - models.SIZES[m["kind"]][0]) < 1e-4, m["kind"]
            assert abs((v[:, 1].max() - v[:, 1].min()) - models.SIZES[m["kind"]][1]) < 0.35, m["kind"]


def test_a_layouts_pieces():
    row = events.wanted([{"row": "chalet", "from": [0, 0], "to": [10, 0], "every": 4.0, "face": 90}])
    assert [r[:4] for r in row] == [("chalet", 1.0, 0.0, 90.0), ("chalet", 5.0, 0.0, 90.0), ("chalet", 9.0, 0.0, 90.0)]   # centred on its line
    ring = events.wanted([{"ring": "pumpkin", "at": [5, 5], "radius": 2.0, "count": 4, "scale": 2.0}])
    assert len(ring) == 4 and np.allclose([r[1:3] for r in ring], [[7, 5], [5, 7], [3, 5], [5, 3]]) and ring[1][3] == 90.0
    one = events.wanted([{"one": "fir", "at": [1, 2], "within": 6}])
    assert one == [("fir", 1.0, 2.0, 0.0, 1.0, 6.0)]


def _place(objs, **kw):
    boxes = {"hut": [[-1.0, -1.5, 0.0], [1.0, 1.5, 3.0]]}
    args = dict(blockers=[shapely.box(20, -5, 30, 5)], trunks=np.array([[10.0, 0.0]]), water=shapely.box(-40, -5, -30, 5),
                area=shapely.box(-100, -100, 100, 100), keep_out=[[0.0, 40.0, 3.0]], ground=lambda e, n: np.where(np.asarray(e) > 60, np.asarray(e) - 60.0, 0.0) + 300.0)
    args.update(kw)
    return events.place(objs, boxes, **args)


def test_an_object_stands_only_where_it_can():
    objs = [("hut", 0.0, 0.0, 0.0, 1.0), ("hut", 0.5, 0.5, 0.0, 1.0), ("hut", 21.0, 0.0, 0.0, 1.0), ("hut", 18.9, 0.0, 0.0, 1.0),
            ("hut", 10.5, 0.0, 0.0, 1.0), ("hut", -35.0, 0.0, 0.0, 1.0), ("hut", 0.0, 40.0, 0.0, 1.0), ("hut", 70.0, 0.0, 0.0, 1.0),
            ("hut", 99.5, 0.0, 0.0, 1.0), ("hut", 0.0, -20.0, 90.0, 2.0)]
    kept, why = _place(objs)
    assert [k[1:3] for k in kept] == [[0.0, 0.0], [0.0, -20.0]] and kept[0][3] == 300.0 and kept[1][5] == 2.0
    assert why == {"in another object": 1, "in or against a building": 2, "on a tree's trunk": 1, "in water": 1,
                   "in a keep-out circle": 1, "on a slope": 1, "outside the area": 1}
    # ... nor on anything else the map draws standing
    kept, why = _place([("hut", 0.0, 0.0, 0.0, 1.0)], stands=lambda g: True)
    assert not kept and why == {"on something the map draws standing": 1}


def test_an_object_with_a_reach_takes_the_nearest_place_that_can_hold_it():
    kept, why = _place([("hut", 24.0, 0.0, 0.0, 1.0, 12.0)])               # in the building: the nearest free ground
    assert len(kept) == 1 and not why
    e, n = kept[0][1:3]
    assert 4.0 < np.hypot(e - 24.0, n) <= 12.0
    g = events.outline([[-1.0, -1.5, 0.0], [1.0, 1.5, 3.0]], e, n, 0.0, 1.0)
    assert g.distance(shapely.box(20, -5, 30, 5)) >= events.RULES["wall_m"] - 1e-9
    kept, why = _place([("hut", 24.0, 0.0, 0.0, 1.0, 2.0)])                # none within its reach
    assert not kept and why == {"in or against a building": 1}


def test_standing_reads_the_height_maps_cells():
    from v2.layers.light import HeightMap
    hm = HeightMap(0, 0, 0.5, (40, 40), 240)
    hm.s_top[10:14, 10:14] = 3.0                                             # something 2 m square at (5..7, 5..7)
    f = events.standing(hm)
    assert f(shapely.box(4, 4, 6, 6)) and f(shapely.box(6.6, 6.6, 9, 9)) and not f(shapely.box(7.1, 5, 9, 7)) and not f(shapely.box(0, 0, 4.9, 4.9))


def test_the_events_file_names_models_and_rules_that_exist():
    spec = json.loads(events.SOURCE.read_text())
    kinds = set(models.objects())
    cal = (REPO / "v2/web/src/calendar.ts").read_text()
    for ev in spec["events"]:
        assert re.search(rf"^\s+{ev['rule']}: \(y\)", cal, re.M), ev["rule"]
        assert ev["season"] in ("spring", "summer", "autumn", "winter") and 0 <= ev["hour"] < 24
        for pl in ev["places"]:
            for piece in pl["layout"]:
                assert (piece.get("one") or piece.get("row") or piece.get("ring")) in kinds, piece


def test_the_big_flag_waves_out_from_its_pole_and_the_pole_stands():
    parts, turns = models.big_flag()
    M = models.mesh(parts, None)
    flag = (M[:, 9] // 32) == 1
    for t in (0.0, 0.7, 2.1):
        P = models.turned(M, turns, t)
        assert np.allclose(P[~flag], M[~flag, :3])                  # the pole and its foot never move
        d = np.abs(P[flag] - M[flag, :3])
        assert d[:, [0, 2]].max() == 0 and d[:, 1].max() <= 0.7 + 1e-6   # the flag moves across itself only
        near = M[flag, 0] < 0.2
        assert d[near, 1].max() < 0.05                              # still at the pole
