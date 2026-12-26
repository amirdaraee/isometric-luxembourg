"""The anomaly rules (v2/checks/sense_checks.py): each catches the fault it was written for, and lets the mended scene pass."""
import numpy as np
from shapely.geometry import box

from v2.checks import sense_checks as S
from v2.config import params

P, AREA = params()["sense"], box(-1000, -1000, 1000, 1000)


def pit(e, n):
    """Flat ground at 0 with a hole 10 m deep from e = 40 to e = 60."""
    e = np.asarray(e, float)
    return np.where((e > 40) & (e < 60), -10.0, 0.0)


def way(structure, id_="w", z=0.0):
    return {"id": id_, "name": "", "mode": "rail", "structure": structure, "a": 1, "b": 2, "width": 3.5,
            "en": [[x, 0.0] for x in range(0, 101, 2)], "z": [z] * 51}


def scene(viaducts=(), joins=(), supports=()):
    return {"viaducts": list(viaducts), "joins": list(joins), "supports": list(supports), "frames": []}


def deck(a, b, id_="v"):
    return {"id": id_, "deck": [[x, 0.0, 0.0] for x in range(a, b + 1)], "width_m": 10.0, "deck_edges": ["w"], "deck_thickness_m": 1.6}


def test_a_road_over_a_hole_is_found_until_something_stands_under_it():
    g = {"edges": [way("ground")]}
    a = S.in_the_air(g, scene(), pit, AREA, P)
    assert len(a) == 1 and 15 < a[0]["size"] < 21 and a[0]["clear_m"] == 10.0
    assert not S.in_the_air(g, scene(supports=[{"edges": ["w"]}]), pit, AREA, P)


def test_tracks_between_two_viaducts_are_found_until_a_deck_joins_them():
    g = {"edges": [way("bridge")]}
    two = [deck(0, 44), deck(56, 100)]
    assert [round(x["size"]) for x in S.in_the_air(g, scene(two), pit, AREA, P)] == [11]
    assert not S.in_the_air(g, scene(two, joins=[deck(44, 56, "j")]), pit, AREA, P)


def house(x0, y0, x1, y1, eave=5.0, ridge=8.0):
    return {"id": "h", "footprint": [[[[x0, y0], [x1, y0], [x1, y1], [x0, y1], [x0, y0]]]], "footprint_m2": (x1 - x0) * (y1 - y0),
            "eave_z": eave, "ridge_z": ridge}


def test_a_viaduct_through_a_house_is_found_and_one_beside_or_over_it_is_not():
    v = scene([deck(0, 100)])
    assert len(S.through_houses(v, [house(20, 2, 30, 12)], P)) == 1
    assert not S.through_houses(v, [house(20, 6, 30, 16)], P)
    assert not S.through_houses(v, [house(20, 2, 30, 12, -20, -15)], P)


def test_a_house_in_the_rock_is_found():
    rock = lambda e, n: np.full(np.shape(e), 9.0)      # noqa: E731
    assert len(S.buried([house(0, 0, 10, 10)], rock, P)) == 1
    assert not S.buried([house(0, 0, 10, 10, eave=12)], rock, P)


def test_a_way_lost_in_the_ground_is_found():
    hill = lambda e, n: np.where(np.abs(np.asarray(e) - 50) < 10, 4.0, 0.0)      # noqa: E731
    assert len(S.under_the_ground({"edges": [way("ground")]}, hill, AREA, P)) == 1


def test_a_blank_front_is_one_without_a_reason():
    from v2.checks.sense_checks import blank_fronts
    p = {"blank_m2": 40.0}
    w = {"wall": "w", "building": "b", "street": "Rue X", "party": False, "length": 12.0, "height": 9.0, "outline": [],
         "windows": [], "doors": [], "shopfronts": [], "no_windows": None, "base": [[0, 0, 300.0], [12, 0, 300.0]]}
    assert len(blank_fronts([w], p)) == 1
    for q in ({"no_windows": "fortification"}, {"no_windows": "blank in the photos"}, {"worship": "round"}, {"windows": [[1, 1, 2, 2]]}):
        assert not blank_fronts([{**w, **q}], p)
    assert not blank_fronts([w], p, shown=lambda w: 6.5)      # 2.5 m of it over the ground
    strip = [[0, 9], [0, 5], [11.8, 5], [11.8, 0], [12, 0], [12, 9], [0, 9]]
    assert not blank_fronts([{**w, "outline": strip}], p)     # over a lower house's roof


def test_a_long_shared_wall_bare_over_a_lower_house_is_named():
    from v2.checks.sense_checks import bare_over_a_neighbour
    from v2.config import params
    f = params()["facades"]

    class Flat:
        def sample(self, e, n):
            return np.full(np.shape(e), 300.0)

    q = lambda h: [[0, 0], [14, 0], [14, h], [0, h], [0, 0]]
    k = {"windows": [], "party": True, "no_windows": "party wall", "length": 14.0}
    w = {**k, "wall": "w", "building": "b", "normal": [0, -1], "height": 16.0, "outline": q(16), "base": [[0, 0, 300.0], [14, 0, 300.0]]}
    v = {**k, "wall": "v", "building": "c", "normal": [0, 1], "height": 6.0, "outline": q(6), "base": [[14, 0, 300.0], [0, 0, 300.0]]}
    assert [x["id"] for x in bare_over_a_neighbour([w, v], f, Flat())] == ["w"]
    assert not bare_over_a_neighbour([{**w, "windows": [[1, 9, 2, 10]]}, v], f, Flat())
    assert not bare_over_a_neighbour([{**w, "no_windows": "fortification"}, v], f, Flat())
    assert not bare_over_a_neighbour([w, {**v, "height": 15.0, "outline": q(15)}], f, Flat())
