"""Timetable matching: each direction takes its own track (v2/data/scene/transit.py)."""
import numpy as np

from v2.config import params
from v2.data.scene.transit import Network, match, runs_of

P = params()["transit"]


def track(way, mode, x0, x1, y, node0):
    en = [[float(x), float(y)] for x in np.linspace(x0, x1, 41)]
    return {"id": f"w{way}", "way": way, "mode": mode, "a": node0, "b": node0 + 1, "en": en, "_en": np.array(en)}


def edges_of(net, en, kind):
    _, _, paths = match(net, np.array(en, float), kind, P)
    return [[net.edges[wi]["id"] for wi, _, _ in runs_of(p)] for p in paths if runs_of(p)]


def test_tram_double_track_each_direction_its_own():
    # two tram tracks 3.4 m apart, each drawn the way it is driven (the northern one westwards: trams keep right)
    net = Network([track(1, "tram", 0, 800, 0.0, 10), track(2, "tram", 800, 0, 3.4, 20)], {}, P["twin_m"])
    assert net.pref == [1, 1]
    # the timetable's line lies between the tracks, nearer the northern one, for both directions
    line = [[0, 2.5], [800, 2.5]]
    assert edges_of(net, line, "tram") == [["w1"]]
    assert edges_of(net, line[::-1], "tram") == [["w2"]]


def test_rail_takes_the_tagged_direction_and_else_the_running_side():
    # tagged: the southern track forward (eastwards), the northern backward... drawn eastwards both
    pref = {1: "forward", 2: "backward"}
    net = Network([track(1, "rail", 0, 800, 0.0, 10), track(2, "rail", 0, 800, 4.0, 20)], pref, P["twin_m"])
    line = [[0, 3.5], [800, 3.5]]
    assert edges_of(net, line, "train") == [["w1"]]
    assert edges_of(net, line[::-1], "train") == [["w2"]]
    # no tags: the right-hand track of the two
    net = Network([track(1, "rail", 0, 800, 0.0, 10), track(2, "rail", 0, 800, 4.0, 20)], {}, P["twin_m"])
    assert net.pref == [0, 0]
    assert edges_of(net, line, "train") == [["w1"]]
    assert edges_of(net, line[::-1], "train") == [["w2"]]


def test_single_track_is_driven_both_ways():
    net = Network([track(1, "tram", 0, 800, 0.0, 10)], {}, P["twin_m"])
    assert net.pref == [0]
    line = [[0, 1.0], [800, 1.0]]
    assert edges_of(net, line, "tram") == [["w1"]]
    assert edges_of(net, line[::-1], "tram") == [["w1"]]


def test_short_rails_between_points_and_crossovers_are_shared():
    from v2.data.scene.transit import between_points
    e = lambda i, a, b, L: {"id": i, "way": i, "mode": "rail", "a": a, "b": b, "length": L}
    edges = [e("mid", 1, 2, 60.0), e("w1", 1, 3, 500.0), e("w2", 1, 4, 500.0), e("e1", 2, 5, 500.0), e("e2", 2, 6, 500.0),
             e("x", 7, 8, 300.0)]
    assert between_points(edges, {}, {}, 100.0) == ["mid"]
    assert between_points(edges, {"mid": "forward"}, {}, 100.0) == []              # it has a direction of its own
    assert between_points(edges, {}, {"x": {"service": "crossover"}}, 100.0) == ["mid", "x"]
    assert between_points(edges, {}, {}, 50.0) == []                               # a long line between stations is not one
