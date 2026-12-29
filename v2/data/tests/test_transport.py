"""The transport graph on a synthetic valley: junctions, a bridge deck over it, a tunnel through a hill."""
import numpy as np

from v2.config import params
from v2.data.geo import en_to_lonlat
from v2.data.scene.grid import Grid
from v2.data.scene.transport import solve_graph, structure, ways_to_edges

P = params()["transport"]
C = params()["checks"]
E0, N0 = 77000.0, 75000.0


def way(wid, nodes, en, **tags):
    lon, lat = en_to_lonlat(np.array([p[0] for p in en]), np.array([p[1] for p in en]))
    return {"type": "way", "id": wid, "nodes": nodes, "tags": tags,
            "geometry": [{"lon": float(a), "lat": float(b)} for a, b in zip(lon, lat)]}


def grids():
    e = E0 + (np.arange(800) + 0.5); n = N0 + (np.arange(400) + 0.5)
    E, N = np.meshgrid(e - E0, n - N0)
    mnt = np.full(E.shape, 300.0)
    mnt[(E > 200) & (E < 400)] = 270.0                         # a 30 m deep valley, 200 m wide
    mnt[(E > 500) & (E < 700)] = 330.0                         # a 30 m high hill
    mns = mnt.copy()
    mns[(E > 200) & (E < 400) & (np.abs(N - 200) < 6)] = 300.0  # the deck over the valley
    return Grid(mnt.astype(np.float32), E0, N0, 1.0), Grid(mns.astype(np.float32), E0, N0, 1.0)


def network():
    y = N0 + 200
    pts = lambda xs: [(E0 + x, y) for x in xs]  # noqa: E731
    return [
        way(1, [1, 2], pts([50, 190]), highway="primary"),
        way(2, [2, 3], pts([190, 410]), highway="primary", bridge="viaduct", layer="1"),
        way(3, [3, 4], pts([410, 480]), highway="primary"),
        way(4, [4, 5], pts([480, 720]), highway="primary", tunnel="yes", layer="-1"),
        way(5, [5, 6], pts([720, 780]), highway="primary"),
        way(6, [4, 7], [(E0 + 480, y), (E0 + 480, y + 100)], highway="residential"),   # a junction at node 4
    ]


def solved():
    mnt, mns = grids()
    edges, boundary = ways_to_edges(network(), mnt, __import__("shapely").geometry.box(E0, N0, E0 + 800, N0 + 400), P)
    for ed in edges:
        ed["structure"] = structure(ed["el"]["tags"], P)
        ed["L"] = float(np.hypot(*np.diff(ed["en"], axis=0).T).sum())
    return solve_graph(edges, boundary, mnt, mns, P, C)


def test_split_at_junctions():
    nodes, edges, portals, unsolved = solved()
    assert len(edges) == 6
    deg = {n["id"]: n["deg"] for n in nodes}
    assert deg[4] == 3 and deg[2] == 2 and deg[1] == 1


def test_bridge_follows_the_deck_and_joins_its_approaches():
    nodes, edges, _, unsolved = solved()
    br = next(e for e in edges if e["structure"] == "bridge")
    z = np.array(br["z"])
    assert np.all(np.abs(z - 300.0) <= 0.31)                   # on the deck (kept 0.3 m over the ground at its ends), not in the valley (270)
    N = {n["id"]: n["z"] for n in nodes}
    for e in edges:
        assert abs(e["z"][0] - N[e["a"]]) < 1e-6 and abs(e["z"][-1] - N[e["b"]]) < 1e-6
    assert unsolved == 0


def test_tunnel_stays_under_the_hill_with_portals():
    nodes, edges, portals, _ = solved()
    tu = next(e for e in edges if e["structure"] == "tunnel")
    z, cov, d = np.array(tu["z"]), np.array(tu["cover"]), np.array(tu["tunnel_d"])
    need = P["clearance_m"]["road"] + C["tunnel_min_cover_m"]
    interior = (d >= C["portal_max_from_end_m"]) & (cov > 320)
    assert np.all(cov[interior] - z[interior] >= need - 0.05)
    assert np.all(np.abs(np.diff(z)) <= P["max_grade"]["road"] * 2.0 + 1e-6)
    assert len(portals) == 2 and all(p["found"] for p in portals)
    assert all(p["dist_m"] <= 40 for p in portals)


def test_a_mapped_crossing_is_striped_unless_osm_says_it_is_unmarked():
    from v2.data.scene.transport import crossing_marking
    foot = {"highway": "footway", "footway": "crossing"}
    assert crossing_marking(dict(foot, crossing="marked")) == "zebra"
    assert crossing_marking(dict(foot, crossing="traffic_signals")) == "zebra"
    assert crossing_marking(dict(foot, crossing="uncontrolled")) == "zebra"
    assert crossing_marking(foot) == "zebra"                               # a crossing OSM says no more about
    assert crossing_marking({"highway": "cycleway", "cycleway": "crossing"}) == "zebra"
    assert crossing_marking(dict(foot, crossing="marked", **{"crossing:markings": "no"})) == ""     # the marking tag decides
    assert crossing_marking(dict(foot, crossing="unmarked", **{"crossing:markings": "zebra"})) == "zebra"
    assert crossing_marking(dict(foot, crossing="unmarked")) == ""
    assert crossing_marking(dict(foot, crossing="informal")) == ""
    assert crossing_marking({"highway": "footway", "crossing": "marked"}) == ""          # not a crossing way


def _solve(ways, mnt, mns, **kw):
    import shapely
    edges, boundary = ways_to_edges(ways, mnt, shapely.geometry.box(E0, N0, E0 + 800, N0 + 400), P)
    return solve_graph(edges, boundary, mnt, mns, P, C, **kw)


def test_a_span_osm_does_not_tag_is_driven_at_the_surface():
    """A ground road over a 45 m gap the ground model has cut out, the surface model showing the road across it:
    the road keeps its level (it sank into the gap and climbed out again)."""
    e = E0 + (np.arange(800) + 0.5); n = N0 + (np.arange(400) + 0.5)
    E, N = np.meshgrid(e - E0, n - N0)
    road = 300.0 - 0.08 * (E - 100)                              # the road falls 8 in 100 eastwards
    mnt = road.copy()
    gap = (E > 200) & (E < 245)
    mnt[gap] = road[gap] - 10.0
    mns = mnt.copy()
    mns[gap & (np.abs(N - 200) < 5)] = road[gap & (np.abs(N - 200) < 5)]
    y = N0 + 200
    ways = [way(1, [1, 2], [(E0 + 100, y), (E0 + 350, y)], highway="primary")]
    _, edges, _, _ = _solve(ways, Grid(mnt.astype(np.float32), E0, N0, 1.0), Grid(mns.astype(np.float32), E0, N0, 1.0))
    ed = edges[0]
    x = np.array(ed["en"])[:, 0] - E0
    assert ed["structure"] == "ground" and 40 <= ed["span_m"] <= 48
    assert np.abs(np.array(ed["z"]) - (300.0 - 0.08 * (x - 100))).max() < 0.6
    # a hedge or a wall beside the street (the surface jumps up and down along it) is no span
    mns2 = mnt.copy()
    mns2[gap & (np.abs(N - 200) < 5) & ((E.astype(int) // 4) % 2 == 0)] += 10.0
    _, edges, _, _ = _solve(ways, Grid(mnt.astype(np.float32), E0, N0, 1.0), Grid(mns2.astype(np.float32), E0, N0, 1.0))
    assert "span_m" not in edges[0]


def test_a_bridge_that_lies_on_the_ground_is_ground():
    """OSM's bridge tag on a footway the models show lying on the ground, with nothing passing under it: a way on
    the ground. With a stream under it, or standing clear of the ground, it stays a bridge."""
    import shapely
    e = E0 + (np.arange(800) + 0.5); n = N0 + (np.arange(400) + 0.5)
    E, N = np.meshgrid(e - E0, n - N0)
    mnt = np.full(E.shape, 300.0)
    flat = Grid(mnt.astype(np.float32), E0, N0, 1.0)
    y = N0 + 200
    ways = [way(1, [1, 2], [(E0 + 100, y), (E0 + 200, y)], highway="footway"),
            way(2, [2, 3], [(E0 + 200, y), (E0 + 226, y)], highway="footway", bridge="yes", layer="1"),
            way(3, [3, 4], [(E0 + 226, y), (E0 + 300, y)], highway="footway")]
    _, edges, _, _ = _solve(ways, flat, flat)
    br = next(e for e in edges if e["way"] == 2)
    assert br["structure"] == "ground" and br["tagged_bridge"] and np.abs(np.array(br["z"]) - 300.0).max() < 0.05
    stream = shapely.geometry.box(E0 + 210, N0 + 100, E0 + 215, N0 + 300)
    _, edges, _, _ = _solve(ways, flat, flat, water=stream)
    assert next(e for e in edges if e["way"] == 2)["structure"] == "bridge"
    mnt2 = mnt.copy(); mnt2[(E > 203) & (E < 223)] = 296.0        # a real one: 4 m clear of a ditch
    _, edges, _, _ = _solve(ways, Grid(mnt2.astype(np.float32), E0, N0, 1.0), flat)
    assert next(e for e in edges if e["way"] == 2)["structure"] == "bridge"
    # a footbridge the surface model does not see, over a ditch or off a face, stays a bridge: the ground says so
    mns3 = mnt2.copy()
    _, edges, _, _ = _solve(ways, Grid(mnt2.astype(np.float32), E0, N0, 1.0), Grid(mns3.astype(np.float32), E0, N0, 1.0))
    assert next(e for e in edges if e["way"] == 2)["structure"] == "bridge"
    mnt4 = mnt.copy(); mnt4[E > 212] = 280.0
    _, edges, _, _ = _solve(ways[:2], Grid(mnt4.astype(np.float32), E0, N0, 1.0), Grid(mnt4.astype(np.float32), E0, N0, 1.0))
    assert next(e for e in edges if e["way"] == 2)["structure"] == "bridge"
    # another way passing under it in the open keeps it a bridge too
    ways2 = ways + [way(4, [5, 6], [(E0 + 213, y - 50), (E0 + 213, y + 50)], highway="path")]
    _, edges, _, _ = _solve(ways2, flat, flat)
    assert next(e for e in edges if e["way"] == 2)["structure"] == "bridge"


def test_a_street_with_tram_rails_gives_a_road_and_a_track():
    import shapely
    mnt, _ = grids()
    here = shapely.geometry.box(E0, N0, E0 + 800, N0 + 400)
    street = way(1, [1, 2, 3], [(E0 + 50, N0 + 100), (E0 + 100, N0 + 100), (E0 + 150, N0 + 100)], highway="residential", railway="tram", oneway="yes", lanes="2", width="9")
    side = way(2, [4, 5], [(E0 + 50, N0 + 200), (E0 + 150, N0 + 200)], highway="residential")
    edges, _ = ways_to_edges([street, side], mnt, here, P)
    assert [(e["el"]["id"], e["mode"]) for e in edges] == [(1, "road"), (2, "road"), (1, "tram")]     # not split at node 2
    assert "width" not in edges[2]["el"]["tags"] and edges[0]["el"]["tags"]["width"] == "9"
    assert (edges[0]["a"], edges[0]["b"]) == (edges[2]["a"], edges[2]["b"])
    old = way(3, [6, 7], [(E0 + 50, N0 + 300), (E0 + 150, N0 + 300)], highway="residential", railway="razed")
    assert [e["mode"] for e in ways_to_edges([old], mnt, here, P)[0]] == ["road"]


def test_unobserved_short_approach_does_not_dip_between_pins():
    from shapely.geometry import box
    mnt, mns = grids()
    y = N0 + 200
    ways = network() + [
        way(8, [2, 8], [(E0+190, y), (E0+190, y+5.4)], highway="footway", footway="crossing", crossing="zebra")]
    edges, boundary = ways_to_edges(ways, mnt, box(E0, N0, E0+800, N0+400), P)
    _, solved_edges, _, _ = solve_graph(edges, boundary, mnt, mns, P, C)
    edge = next(e for e in solved_edges if e["b"] == 8)
    assert len(edge["z"]) > 2
    z = np.asarray(edge["z"])
    assert np.max(np.abs(z - np.linspace(z[0], z[-1], len(z)))) <= P["profile_bin_m"]


def test_unseen_path_end_needs_both_stable_bank_and_raw_span():
    from v2.data.scene.transport import node_heights
    mnt, mns = grids()
    x, y = E0 + 100, N0 + 100
    br = dict(a=1, b=2, en=np.array([[x-30, y], [x, y]]), mode="path", structure="bridge",
              deck_raw=np.array([301., 301., 301.]), free=None)
    path = dict(a=2, b=3, en=np.array([[x, y], [x+5, y]]), mode="path", structure="ground",
                ground=np.array([300., 300.8, 300.85, 300.85]), free=None)
    assert node_heights([br, path], mnt, mns, P)[0][2] == 300.85
    br["deck_raw"][1] = 307.
    assert node_heights([br, path], mnt, mns, P)[0][2] == 300.


def test_parallel_tram_requires_matching_geometry_and_independent_deck():
    from v2.data.scene.transport import parallel_tram_decks
    def track(y, z, wid, layer="1"):
        s = np.arange(0., 22., 2.)
        pts = np.column_stack((s, np.full_like(s, y)))
        return dict(structure="bridge", mode="tram", pts=pts, s=s, deck=np.full_like(s, z),
                    deck_hold=np.full_like(s, z), ground=np.full_like(s, 290.),
                    el={"id": wid, "tags": {"layer": layer, "operator": "Luxtram", "gauge": "1435"}})
    ref = track(0, 298, 1)
    target = track(4, 290, 2)
    wrong = track(4, 290, 3, "2")
    far = track(8, 290, 4)
    seen = track(4, 296, 5)
    parallel_tram_decks([ref, target, wrong, far], P)
    assert target["parallel_deck"] == [1]
    assert target["free"] == (298., 298.)
    assert (target["deck"] == 290.).all()
    assert "parallel_deck" not in far and "parallel_deck" not in wrong
    parallel_tram_decks([ref, seen], P)
    assert "parallel_deck" not in seen


def test_mapped_lift_splits_path_and_joins_deck_at_its_level():
    mnt, mns = grids()
    pts = lambda xs: [(E0 + x, N0 + 200) for x in xs]
    elements = [way(10, [10, 11], pts([190, 300]), highway="footway", bridge="yes"),
                way(11, [11, 12, 13], pts([300, 305, 325]), highway="footway"),
                {"type": "node", "id": 12, "tags": {"highway": "elevator"}}]
    bounds = __import__("shapely").geometry.box(E0, N0, E0+800, N0+400)
    edges, boundary = ways_to_edges(elements, mnt, bounds, P)
    nodes, edges, _, relaxed = solve_graph(edges, boundary, mnt, mns, P, C)
    lift, = [e for e in edges if e["mode"] == "elevator"]
    assert lift["en"][0] == lift["en"][1]
    assert lift["z"][0] == 270 and abs(lift["z"][1] - 300) < .5
    assert lift["a"] == 12 and lift["b"] == -12
    assert not relaxed
    assert next(e for e in edges if e["solved"] == "lift_landing")["z"][-1] == lift["z"][1]
    for node in nodes:
        joined = [e["z"][i] for e in edges for k, i in [("a", 0), ("b", -1)] if e[k] == node["id"]]
        assert node["deg"] == len(joined) and all(z == node["z"] for z in joined)
    from v2.checks.data_checks import point_lift_faults
    assert not point_lift_faults(edges)
    assert point_lift_faults([e for e in edges if e is not lift])
    ordinary, _ = ways_to_edges(elements[:-1], mnt, bounds, P)
    assert len(ordinary) == 2


def test_point_lift_does_not_renumber_other_ways():
    mnt, _ = grids()
    pts = lambda xs: [(E0 + x, N0 + 200) for x in xs]
    elements = [way(10, [10, 11, 12], pts([190, 300, 305]), highway="footway"),
                way(11, [13, 14], pts([325, 360]), highway="footway")]
    bounds = __import__("shapely").geometry.box(E0, N0, E0+800, N0+400)
    before, _ = ways_to_edges(elements, mnt, bounds, P)
    elements.append({"type": "node", "id": 11, "tags": {"highway": "elevator"}})
    after, _ = ways_to_edges(elements, mnt, bounds, P)
    assert len(after) == 3 and after[1]["k"] == before[1]["k"] == 1
    assert after[1]["el"]["id"] == before[1]["el"]["id"] == 11
    assert after[2]["a"] == 11 and after[2]["k"] == 2


def test_counted_flights_require_agreement_on_shared_deck():
    from v2.data.scene.transport import concourse_levels
    lifts = {1: 11, 2: 12, 3: 13}
    heights = {1: 280., 2: 280., 3: 280., 11: 280.1, 12: 280.2, 13: 280.1}
    edges = [dict(mode="path", structure="bridge", a=11, b=12),
             dict(mode="path", structure="bridge", a=12, b=13)]
    for nid in lifts.values():
        edges.append(dict(mode="steps", structure="passage", a=nid, b=nid+20, ground=[280., 280.],
                          el=dict(id=nid, tags={"level": "0;1", "step_count": "34"})))
    assert not concourse_levels(lifts, edges[:-1], heights)
    edges[-1]["ground"][-1] = 282
    assert not concourse_levels(lifts, edges, heights)
    edges[-1]["ground"][-1] = 280
    assert concourse_levels(lifts, edges, heights)[11] == [11, 12, 13]
    assert heights[11] == heights[12] == heights[13] == 285.78
