import numpy as np
from shapely.geometry import Polygon, box

from v2.config import params
from v2.data.scene.facades import eave_height, layout, wall_frame, window_world

P = params()["facades"]


def wall(L, H, gable=0.0):
    """A wall ring along E from (0, 0), L long, H to the eave, with an optional gable rising `gable` m."""
    pts = [(0, 0, 0), (L, 0, 0), (L, 0, H)]
    if gable:
        pts.append((L / 2, 0, H + gable))
    pts += [(0, 0, H), (0, 0, 0)]
    return [[x + 1000, y + 2000, z + 300] for x, y, z in pts]


def test_frame_faces_away_from_the_building():
    fr = wall_frame(wall(10, 9), centre=np.array([1005.0, 2005.0]))   # building to the north
    o, u, n, poly, L, z0, flat = fr
    assert n[1] < -0.99 and abs(L - 10) < 1e-9 and abs(z0 - 300) < 1e-9 and flat < 1e-9


def test_floors_bays_and_straight_rows():
    poly = Polygon([(0, 0), (12, 0), (12, 9.6), (0, 9.6)])
    floors, bays, wins = layout(poly, 12.0, 9.6, P)
    assert floors == 3                                    # 3.6 + 3.0 + 3.0
    assert bays == int((12 - 2 * P["edge_margin_m"]) // P["bay_m"])
    assert len(wins) == floors * bays
    rows = sorted({w[1] for w in wins})
    assert rows == sorted({round(v + P["sill_m"], 3) for v in (0, 3.6, 6.6)})
    for w in wins:                                        # inside the wall, never overlapping
        assert poly.buffer(-P["inset_m"] + 1e-6).contains(box(*w))


def test_gable_gets_no_windows_above_the_eave():
    ring = np.array(wall(8, 6.6, gable=4))
    o, u, n, poly, L, z0, flat = wall_frame(ring, centre=np.array([1004.0, 2004.0]))
    H = eave_height(poly, L)
    assert abs(H - 6.6) < 0.5
    floors, bays, wins = layout(poly, L, H, P)
    assert all(w[3] <= 6.6 for w in wins)


def test_window_world_corners():
    rec = {"base": [[0, 0, 300], [10, 0, 300]], "length": 10}
    c = window_world(rec, [1, 1, 2, 3])
    assert c[0] == (1, 0, 301) and c[2] == (2, 0, 303)


# ------------------------------------------------------------------------------------------------ places of worship
def test_a_church_wall_gets_few_tall_windows_sized_to_it_in_one_straight_row():
    from v2.data.scene.church import row, window_width
    poly = Polygon([(0, 0), (20, 0), (20, 12), (0, 12)])
    bays, wins, base = row(poly, 20.0, 12.0, P)
    h = 12 - P["church_top_m"] - P["church_sill_m"]
    w = window_width(h, 20.0, P)
    assert base == 0 and len(wins) == bays == int((20 - 2 * P["edge_margin_m"]) // max(P["church_bay_m"], w + P["church_pier_m"]))
    _, _, house = layout(poly, 20.0, 12.0, P)
    assert len(wins) < len(house) / 4                     # few
    assert {(x[1], x[3], x[4]) for x in wins} == {(P["church_sill_m"], 12 - P["church_top_m"], "traceried")}    # one sill line, one top line
    for x in wins:
        assert abs(x[2] - x[0] - w) < 2e-3 and w > 1.5 * P["window_w_m"] and x[3] - x[1] > 3 * P["window_h_m"]   # wide and tall
        assert poly.buffer(-P["inset_m"] + 1e-6).contains(box(*x[:4]))
    # a very tall narrow wall: the window stops at its greatest height and is no wider than the wall's share
    _, wins, _ = row(Polygon([(0, 0), (6, 0), (6, 40), (0, 40)]), 6.0, 40.0, P)
    assert [round(x[3] - x[1], 3) for x in wins] == [P["church_window_max_h_m"]]
    assert abs(wins[0][2] - wins[0][0] - P["church_window_wall_share"] * 6.0) < 6e-3


def test_a_buttressed_church_wall_gets_one_window_between_each_pair_of_buttresses():
    from v2.data.scene.church import row
    from v2.data.scene.facades import clear_spans
    # a nave wall 30 m long and 14 m to the eave; four buttresses 1 m wide stand in front of it up to 12 m
    notches = [box(u, -1, u + 1.0, 12.0) for u in (5.0, 11.5, 18.0, 24.5)]
    poly = Polygon([(0, 0), (30, 0), (30, 14), (0, 14)])
    for n in notches:
        poly = poly.difference(n)
    spans = clear_spans(poly, 30.0, 2.4, 13.2, P["inset_m"])
    assert [(round(a, 1), round(b, 1)) for a, b in spans] == [(0.0, 4.8), (6.2, 11.3), (12.7, 17.8), (19.2, 24.3), (25.7, 30.0)]
    bays, wins, _ = row(poly, 30.0, 14.0, P)
    assert bays == len(wins) == 5
    assert {(x[1], x[3]) for x in wins} == {(P["church_sill_m"], 14 - P["church_top_m"])}
    for x, (a, b) in zip(wins, spans):
        assert a < x[0] and x[2] < b and poly.buffer(-P["inset_m"] + 1e-6).contains(box(*x[:4]))


def test_a_low_church_wall_gets_a_small_window_a_lower_one_round_windows_and_the_lowest_none():
    from v2.data.scene.church import row
    # 6 m: a lancet in proportion, its sill lower than a nave's
    _, wins, _ = row(Polygon([(0, 0), (6, 0), (6, 6), (0, 6)]), 6.0, 6.0, P)
    assert [x[4] for x in wins] == ["lancet"] and P["church_sill_min_m"] <= wins[0][1] < P["church_sill_m"]
    assert wins[0][3] - wins[0][1] >= P["church_window_min_h_m"]
    # 4.5 m: too low for a window that tall: round windows, not tiny arches
    _, wins, _ = row(Polygon([(0, 0), (12, 0), (12, 4.5), (0, 4.5)]), 12.0, 4.5, P)
    assert wins and {x[4] for x in wins} == {"oculus"}
    assert all(abs(x[2] - x[0] - P["church_oculus_d_m"]) < 2e-3 and abs((x[3] - x[1]) - (x[2] - x[0])) < 2e-3 for x in wins)
    assert len({(x[1], x[3]) for x in wins}) == 1
    # 3 m: nothing
    assert row(Polygon([(0, 0), (6, 0), (6, 3.0), (0, 3.0)]), 6.0, 3.0, P)[1] == []


def test_a_church_wall_standing_on_a_lower_roof_starts_its_windows_there():
    from v2.data.scene.church import row
    # the wall's lowest point is the ground at one end; under its bays it stands on an aisle roof 6 m up
    poly = Polygon([(0, 0), (0.5, 0), (0.5, 6), (12, 6), (12, 16), (0, 16)])
    _, wins, base = row(poly, 12.0, 16.0, P)
    assert wins and base == 6 and {x[1] for x in wins} == {6 + P["church_sill_m"]}


def test_a_churchs_wall_given_in_triangles_is_joined_into_one_wall():
    from v2.data.scene.church import row
    from v2.data.scene.facades import join_walls
    cen = np.array([1010.0, 2010.0])
    tris = [[(0, 0, 0), (18, 0, 0), (18, 0, 11), (0, 0, 0)], [(0, 0, 0), (18, 0, 11), (0, 0, 11), (0, 0, 0)]]
    members = []
    for i, t in enumerate(tris):
        o, u, n, poly, L, z0, flat = wall_frame([[x + 1000, y + 2000, z + 300] for x, y, z in t], cen)
        alone = row(poly, L, eave_height(poly, L), P)[1]                      # a triangle holds no full-height window
        assert all(x[3] - x[1] < 11 - P["church_top_m"] - P["church_sill_m"] - 1 for x in alone)
        members.append({"o": o, "u": u, "n": n, "poly": poly, "L": L, "z0": z0, "i": i})
    # a wall of the same building in another plane stays apart
    o, u, n, poly, L, z0, flat = wall_frame(wall(5, 11)[:0] + [[1018, 2000, 300], [1018, 2006, 300], [1018, 2006, 311], [1018, 2000, 311],
                                                              [1018, 2000, 300]], cen)
    members.append({"o": o, "u": u, "n": n, "poly": poly, "L": L, "z0": z0, "i": 2})
    joined = join_walls(members)
    assert sorted(sorted(g["members"]) for g in joined) == [[0, 1], [2]]
    g = next(g for g in joined if len(g["members"]) == 2)
    assert abs(g["L"] - 18) < 1e-6 and abs(g["z0"] - 300) < 1e-6 and abs(g["poly"].area - 18 * 11) < 0.05
    assert g["n"][1] < -0.99                                                  # still facing away from the building
    _, wins, _ = row(g["poly"], g["L"], eave_height(g["poly"], g["L"]), P)
    assert len(wins) == 3 and {x[1] for x in wins} == {P["church_sill_m"]}


# ---------------------------------------------------------------------------------------------- round two
def _joined(o, u, n, L, H, z0=300.0, gable=0.0, i=0):
    pts = [(0, 0), (L, 0), (L, H)] + ([(L / 2, H + gable)] if gable else []) + [(0, H)]
    return {"o": np.array(o, float), "u": np.array(u, float), "n": np.array(n, float), "poly": Polygon(pts), "L": float(L),
            "z0": z0, "members": [i]}


def _church(tower=True, door_on=None):
    """A nave 30 x 12 m along E, 10 m to the eave, with gables at both ends, and a tower 6 x 6 m, 26 m high, at its
    west end: the joined walls, the pieces' frames and records, and the footprint."""
    gs = [_joined((1000, 2000), (1, 0), (0, -1), 30, 10, i=0),                 # south
          _joined((1030, 2012), (-1, 0), (0, 1), 30, 10, i=1),                 # north
          _joined((1030, 2000), (0, 1), (1, 0), 12, 10, gable=5, i=2),         # east gable
          _joined((1000, 2012), (0, -1), (-1, 0), 12, 10, gable=5, i=3)]       # west gable
    fp = box(1000, 2000, 1030, 2012)
    if tower:
        gs += [_joined((994, 2009), (0, -1), (-1, 0), 6, 26, i=4),             # the tower's west face
               _joined((994, 2003), (1, 0), (0, -1), 6, 26, i=5),
               _joined((1000, 2009), (-1, 0), (0, 1), 6, 26, i=6)]
        fp = fp.union(box(994, 2003, 1000, 2009))
    walls = [dict(g) for g in gs]
    recs = [{"doors": [], "street": None} for _ in gs]
    if door_on is not None:
        recs[door_on]["doors"] = [[14.0, 0.0, 15.6, 2.3, "osm:node/7", "door"]]
    return gs, walls, recs, fp


def test_the_entrance_front_is_the_tower_end_and_gets_a_portal_and_the_tower_a_belfry():
    from v2.data.scene import church
    gs, walls, recs, fp = _church()
    out = church.plan(gs, walls, recs, fp, set(), P)
    assert out["front"]["how"] == "the tower end" and out["front"]["portal"] and abs(out["main_eave"] - 310) < 1e-6
    fronts = [g for g in gs if g["portal"]]
    assert fronts == [gs[4]]                                                  # one front: the outermost wall of that end
    p0 = gs[4]["portal"]
    assert p0[1] == 0 and abs((p0[0] + p0[2]) / 2 - 3.0) < 2e-3               # on the ground, in the middle
    assert [g["tower"] for g in gs] == [False] * 4 + [True] * 3
    for g in gs[4:]:
        bell = [x for x in g["windows"] if x[4] == "belfry"]
        assert len(bell) == 2 and len({(x[1], x[3]) for x in bell}) == 1      # a pair, on one line
        assert min(x[1] for x in bell) + 300 > out["main_eave"] and max(x[3] for x in bell) <= 26 - P["church_belfry_top_m"] + 1e-6
        assert all(x[3] < bell[0][1] for x in g["windows"] if x[4] != "belfry")          # the row stays under them
        assert g["buttresses"] == []                                          # never on a tower
    assert not any(x[4] == "belfry" for g in gs[:4] for x in g["windows"])    # belfry openings only on the tower
    # the long nave walls: a row of traceried windows with a buttress between each pair and a string course under the sills
    for g in gs[:2]:
        tall = sorted(x for x in g["windows"] if x[4] == "traceried")
        assert len(tall) >= 3 and len(g["buttresses"]) >= len(tall) - 1
        assert len({b[3] for b in g["buttresses"]}) == 1 and all(abs(b[2] - b[0] - P["church_buttress_w_m"]) < 2e-3 for b in g["buttresses"])
        for b in g["buttresses"]:
            assert all(b[2] + P["church_buttress_gap_m"] <= x[0] + 1e-6 or b[0] - P["church_buttress_gap_m"] >= x[2] - 1e-6 for x in tall)
        assert g["courses"] == [round(tall[0][1] - P["church_course_under_sill_m"], 3)]


def test_without_a_tower_the_front_is_told_from_the_main_entrance_or_the_apse_and_gets_a_rose():
    from v2.data.scene import church
    # an OSM main entrance on the south wall goes before everything else; the portal stands where the door was
    gs, walls, recs, fp = _church(tower=False, door_on=0)
    out = church.plan(gs, walls, recs, fp, {"node/7"}, P)
    assert out["front"]["how"] == "the OSM main entrance" and gs[0]["portal"] and recs[0]["doors"] == []
    assert gs[0]["portal_src"] == "osm:node/7"                                # the portal is that OSM door
    assert abs((gs[0]["portal"][0] + gs[0]["portal"][2]) / 2 - 14.8) < 2e-3
    assert sum(1 for g in gs if g["portal"]) == 1
    assert all(x[0] >= gs[0]["portal"][2] or x[2] <= gs[0]["portal"][0] for x in gs[0]["windows"] if x[4] != "rose")
    # no tower, no main entrance: the east end narrows to an apse, so the front is the west gable, with a rose over the portal
    gs, walls, recs, fp = _church(tower=False)
    apse = Polygon([(1030, 2000), (1036, 2004), (1036, 2008), (1030, 2012)])
    out = church.plan(gs, walls, recs, fp.union(apse), set(), P)
    assert out["front"]["how"] == "opposite the apse" and gs[3]["portal"] and out["front"]["rose"]
    rose = [x for x in gs[3]["windows"] if x[4] == "rose"]
    assert len(rose) == 1 and abs((rose[0][3] - rose[0][1]) - (rose[0][2] - rose[0][0])) < 2e-3
    assert rose[0][1] >= gs[3]["portal"][3] + P["church_rose_over_portal_m"] - 1e-6
    assert abs((rose[0][0] + rose[0][2]) - (gs[3]["portal"][0] + gs[3]["portal"][2])) < 4e-3      # on the portal's axis
    assert gs[3]["poly"].contains(box(*rose[0][:4]))


def test_a_church_wall_is_free_where_no_neighbour_covers_it_and_faces_out_of_the_footprint():
    from shapely import STRtree
    from shapely.geometry import LineString
    from v2.data.scene import church
    # a nave wall 30 m long and 18 m high; a house 12 m long and 8 m high stands against its middle
    nave = {"b": 0, "o": np.array([1000.0, 2000.0]), "u": np.array([1.0, 0.0]), "n": np.array([0.0, -1.0]),
            "poly": Polygon([(0, 0), (30, 0), (30, 18), (0, 18)]), "L": 30.0, "z0": 300.0}
    house = {"b": 1, "o": np.array([1021.0, 2000.0]), "u": np.array([-1.0, 0.0]), "n": np.array([0.0, 1.0]),
             "poly": Polygon([(0, 0), (12, 0), (12, 8), (0, 8)]), "L": 12.0, "z0": 300.0}
    segs = [LineString([(1000, 2000), (1030, 2000)]), LineString([(1021, 2000), (1009, 2000)])]
    cover = church.covered(0, [nave, house], segs, STRtree(segs), P["party_wall_tol_m"])
    assert abs(cover.area - 12 * 8) < 1e-6 and cover.bounds == (9.0, 0.0, 21.0, 8.0)
    free = church.free_parts(nave["poly"], cover, P["church_free_min_area_m2"])
    assert len(free) == 1 and abs(free[0].area - (30 * 18 - 12.6 * 8.3)) < 0.5        # all but the house, with a margin
    _, wins, _ = church.row(free[0], 30.0, 18.0, P)
    assert wins and all(not box(*x[:4]).intersects(box(9, 0, 21, 8)) for x in wins)
    # the outward side: out of the footprint, wherever the building's centre lies
    fp = box(1000, 2000, 1030, 2012).union(box(1000, 1900, 1010, 2000))      # an L: its centre lies south of this wall
    seg = LineString([(1012, 2000), (1030, 2000)])
    assert church.points_out(seg, np.array([0.0, -1.0]), fp, fp.centroid.coords[0])
    assert not church.points_out(seg, np.array([0.0, 1.0]), fp, fp.centroid.coords[0])
    # turning a wall round keeps its doors in place
    wall_ = dict(nave, base=[[1000, 2000, 300], [1030, 2000, 300]])
    rec = {"base": [[1000, 2000, 300], [1030, 2000, 300]], "normal": [0, -1], "outline": [[0, 0], [30, 0], [30, 18], [0, 18], [0, 0]],
           "doors": [[2.0, 0.0, 3.2, 2.3, "rule:street door", "door"]], "house_rule": {"windows": [], "doors": 1, "shopfronts": 0}}
    church.flip(wall_, rec)
    assert rec["doors"][0][:4] == [26.8, 0.0, 28.0, 2.3] and rec["normal"] == [0.0, 1.0] and rec["base"][0][:2] == [1030, 2000]
    assert rec["house_rule"]["outline"][1] == [30, 0]


def test_a_listed_exception_is_not_a_place_of_worship():
    from v2.data.scene import worship
    ex = worship.load_exceptions()
    assert {"relation/11371126"} <= {x["osm"] for x in ex} and all(x["reason"] and x["date"] and x["owner"] for x in ex)
    sq = [{"lat": 49.61, "lon": 6.13}, {"lat": 49.61, "lon": 6.1302}, {"lat": 49.6102, "lon": 6.1302}, {"lat": 49.6102, "lon": 6.13},
          {"lat": 49.61, "lon": 6.13}]
    el = {"type": "way", "id": 5, "tags": {"building": "church"}, "geometry": sq}
    assert len(worship.outlines({"elements": [el]})) == 1 and worship.outlines({"elements": [el]}, {"way/5"}) == []


def _worship_json(elements):
    return {"elements": elements}


def test_places_of_worship_come_from_the_data():
    from shapely.geometry import Polygon as Pg
    from v2.data.geo import en_to_lonlat
    from v2.data.scene import worship

    def way(i, ring, tags):
        lon, lat = en_to_lonlat(np.array([p[0] for p in ring]), np.array([p[1] for p in ring]))
        return {"type": "way", "id": i, "tags": tags, "geometry": [{"lon": float(a), "lat": float(b)} for a, b in zip(lon, lat)]}
    sq = lambda x, y, s: [(x, y), (x + s, y), (x + s, y + s), (x, y + s), (x, y)]          # noqa: E731
    blds = [{"id": f"B{i}"} for i in range(6)]
    fps = [Pg(sq(77000, 75000, 20)),        # 0: a church, mapped as building=church
           Pg(sq(77100, 75000, 60)),        # 1: a convent with a chapel in one corner of it
           Pg(sq(77300, 75000, 20)),        # 2: a house with a prayer room (a node, not fetched as an outline)
           Pg(sq(77400, 75000, 20)),        # 3: a church on the landmark list only
           Pg(sq(77500, 75000, 20)),        # 4: a church in landmark_styles.json only
           Pg(sq(77021, 75000, 20))]        # 5: the first church's neighbour, 1 m from it
    osm = _worship_json([way(1, sq(77000.5, 75000.5, 20), {"building": "church", "name": "Saint A"}),
                         way(2, sq(77100, 75000, 15), {"building": "chapel"}),
                         {"type": "relation", "id": 3, "tags": {"type": "site", "amenity": "place_of_worship"},
                          "members": [{"type": "way", "role": "", "geometry": way(0, sq(77300, 75000, 20), {})["geometry"]}]}])
    places = [{"source": "landmark", "category": "church", "slug": "c", "name": "C", "e": 77410.0, "n": 75010.0},
              {"source": "landmark", "category": "culture", "slug": "m", "name": "M", "e": 77310.0, "n": 75010.0}]
    styles = {"B4": {"name": "D", "kind": "place_of_worship"}, "B2": {"name": "house", "facade": "facade_white"}}
    found = worship.find(blds, fps, osm, places, styles, P)
    assert sorted(found) == [0, 1, 3, 4]
    assert found[0]["source"] == "osm:way/1" and found[0]["share"] > 0.9
    assert found[1]["source"] == "osm:way/2" and found[1]["share"] < 0.1          # the chapel is a small part of it
    assert found[3]["source"] == "landmark:c" and found[3]["area"] is None and found[4]["source"] == "landmark_styles"
    # only the walls standing in the mapped outline are the chapel's
    from shapely.geometry import LineString
    assert worship.wall_in(found[1]["area"], LineString([(77100, 75000), (77115, 75000)]), P["worship_wall_tol_m"])
    assert not worship.wall_in(found[1]["area"], LineString([(77130, 75060), (77160, 75060)]), P["worship_wall_tol_m"])
    assert worship.wall_in(None, LineString([(0, 0), (1, 0)]), P["worship_wall_tol_m"])


# ------------------------------------------------------------------------------------------------ dormers (rule 13)
def _surface(V, T, kind, bld, pts, tri, k, b=0):
    n = sum(len(v) for v in V)
    V.append(np.array(pts, float)); T.extend([[n + i for i in t] for t in tri]); kind.extend([k] * len(tri)); bld.extend([b] * len(tri))


def _dormer_scene():
    """A building whose eave is at z = 10, with a gabled dormer (a pentagon front looking south, two cheeks, two
    roof faces, no back), a chimney (four sides and a top) and a porch at the ground."""
    V, T, kind, bld = [], [], [], []
    # the dormer: front in the plane n = 0, x from 2 to 3.4, z from 11 to 12.3 at the sides, 13 at the ridge
    _surface(V, T, kind, bld, [(2, 0, 11), (3.4, 0, 11), (3.4, 0, 12.3), (2.7, 0, 13), (2, 0, 12.3)], [(0, 1, 2), (0, 2, 3), (0, 3, 4)], 3)
    _surface(V, T, kind, bld, [(2, 0, 11), (2, 0, 12.3), (2, 1.5, 12.3)], [(0, 1, 2)], 3)                    # west cheek
    _surface(V, T, kind, bld, [(3.4, 0, 11), (3.4, 1.5, 12.3), (3.4, 0, 12.3)], [(0, 1, 2)], 3)              # east cheek
    _surface(V, T, kind, bld, [(2, 0, 12.3), (2.7, 0, 13), (2.7, 1.5, 13), (2, 1.5, 12.3)], [(0, 1, 2), (0, 2, 3)], 3)
    _surface(V, T, kind, bld, [(3.4, 0, 12.3), (3.4, 1.5, 12.3), (2.7, 1.5, 13), (2.7, 0, 13)], [(0, 1, 2), (0, 2, 3)], 3)
    # the chimney: 1 m square, 2 m high
    for a, b in (((6, 0), (7, 0)), ((7, 0), (7, 1)), ((7, 1), (6, 1)), ((6, 1), (6, 0))):
        _surface(V, T, kind, bld, [(*a, 12), (*b, 12), (*b, 14), (*a, 14)], [(0, 1, 2), (0, 2, 3)], 3)
    _surface(V, T, kind, bld, [(6, 0, 14), (7, 0, 14), (7, 1, 14), (6, 1, 14)], [(0, 1, 2), (0, 2, 3)], 3)
    # the porch: a front at the ground, no back
    _surface(V, T, kind, bld, [(10, -1, 0), (12, -1, 0), (12, -1, 2.5), (10, -1, 2.5)], [(0, 1, 2), (0, 2, 3)], 3)
    _surface(V, T, kind, bld, [(10, -1, 0), (10, -1, 2.5), (10, 0, 2.5), (10, 0, 0)], [(0, 1, 2), (0, 2, 3)], 3)
    # a wall, which is not an installation
    _surface(V, T, kind, bld, [(0, 0, 0), (20, 0, 0), (20, 0, 10), (0, 0, 10)], [(0, 1, 2), (0, 2, 3)], 2)
    return np.concatenate(V), np.array(T), np.array(kind), np.array(bld)


def test_a_dormer_gets_one_window_inside_its_front_and_a_chimney_and_a_porch_get_none():
    from shapely.geometry import Polygon, box

    from v2.config import params
    from v2.data.scene.facades import dormer_fronts, window_world
    p = params()["facades"]
    V, T, kind, bld = _dormer_scene()
    out = dormer_fronts(V, T, kind, bld, (1000.0, 2000.0), [{"id": "B1", "eave_z": 10.0}], p)
    assert len(out) == 1
    w = out[0]
    assert w["dormer"] and w["wall"] == "B1:dormer:1" and w["building"] == "B1" and len(w["windows"]) == 1
    assert not w["doors"] and not w["shopfronts"] and w["floors"] == 1
    assert abs(w["length"] - 1.4) < 1e-6 and 1.3 <= w["height"] < 1.35           # its eave (as eave_height samples it), not its ridge
    assert np.allclose(w["normal"], (0, -1), atol=1e-6)                          # out of the roof, to the south
    r = w["windows"][0]
    assert Polygon(w["outline"]).contains(box(r[0] - p["dormer_inset_m"], r[1] - p["dormer_inset_m"],
                                              r[2] + p["dormer_inset_m"], r[3] + p["dormer_inset_m"]))
    assert abs((r[0] + r[2]) / 2 - 0.7) < 1e-3                                  # centred
    c = np.array(window_world(w, r))                                             # and in the world: on the front
    assert np.allclose(c[:, 1], 2000.0) and c[:, 0].min() > 1002.0 and c[:, 0].max() < 1003.4
    assert c[:, 2].min() > 11.0 and c[:, 2].max() < 12.3


def test_dormer_windows_come_after_every_other_wall_and_in_one_order():
    from v2.config import params
    from v2.data.scene.facades import dormer_fronts
    V, T, kind, bld = _dormer_scene()
    V2 = np.concatenate([V, V + (0, 30, 0)]); T2 = np.concatenate([T, T + len(V)])
    k2 = np.concatenate([kind, kind]); b2 = np.concatenate([bld, bld + 1])
    blds = [{"id": "B1", "eave_z": 10.0}, {"id": "B2", "eave_z": 10.0}]
    a = dormer_fronts(V2, T2, k2, b2, (0.0, 0.0), blds, params()["facades"])
    assert [w["wall"] for w in a] == ["B1:dormer:1", "B2:dormer:1"]
    order = np.random.default_rng(3).permutation(len(T2))                       # the triangles in another order
    b = dormer_fronts(V2, T2[order], k2[order], b2[order], (0.0, 0.0), blds, params()["facades"])
    assert a == b


# ------------------------------------------------------------------ landmarks as they are (rules 31 to 35)
def _lm_wall(b0, b1, n, H, z0=300.0, name="w", **kw):
    L = float(np.hypot(b1[0] - b0[0], b1[1] - b0[1]))
    return dict({"building": "B", "wall": name, "base": [[*b0, z0], [*b1, z0]], "normal": list(n), "length": L, "height": H,
                 "outline": [[0, 0], [L, 0], [L, H], [0, H], [0, 0]], "windows": [[1.0, 2.6, 2.0, 8.0, "lancet"]],
                 "doors": [], "merged": [name], "worship": "pointed", "tower": False,
                 "buttresses": [[4.0, 0.0, 4.8, 6.0]], "courses": [2.25]}, **kw)


def _lm(walls, datum=300.0):
    return {"buildings": {"B": {"name": "a church", "datum": datum, "walls": walls}}}


def test_a_described_walls_openings_replace_the_rules_in_metres_from_its_left_end():
    from v2.data.scene import landmarks
    # a wall that looks south: seen from outside (from the south) its left end is its west end
    w = _lm_wall((100.0, 50.0), (110.0, 50.0), (0.0, -1.0), 12.0)
    other = _lm_wall((100.0, 60.0), (110.0, 60.0), (0.0, 1.0), 12.0, name="north")
    out = [w, other]
    rep = landmarks.apply(out, _lm([{"name": "south", "at": [100.0, 50.0], "facing": 180, "measured": "photo", "courses": [4.0],
                                    "openings": [["traceried", 2.0, 4.0, 5.0, 10.0, "pointed"], ["lancet", 6.0, 7.0, 1.0, 3.0, "flat"]]}]))["B"]
    assert rep["walls"] == 1 and rep["openings"] == {"traceried": 1, "lancet": 1} and rep["measured"] == {"photo": 1}
    assert not (rep["unmatched"] or rep["outside"] or rep["overlapping"] or rep["turned"])
    assert w["windows"] == [[2.0, 5.0, 4.0, 10.0, "traceried", "pointed"], [6.0, 1.0, 7.0, 3.0, "lancet", "flat"]]
    assert w["landmark"] == "south" and w["buttresses"] == [] and w["courses"] == [4.0]
    assert other["windows"] == [[1.0, 2.6, 2.0, 8.0, "lancet"]] and "landmark" not in other      # not described: the rule's


def test_heights_are_from_the_datum_and_a_wall_standing_on_a_roof_takes_them_from_its_own_foot():
    from v2.data.scene import landmarks
    w = _lm_wall((100.0, 50.0), (110.0, 50.0), (0.0, -1.0), 10.0, z0=312.0)
    rep = landmarks.apply([w], _lm([{"name": "upper", "at": [100.0, 50.0], "facing": 180, "measured": "capture",
                                    "openings": [["belfry", 4.0, 5.0, 16.0, 20.0, "round"]]}]))["B"]
    assert rep["walls"] == 1 and w["windows"] == [[4.0, 4.0, 5.0, 8.0, "belfry", "round"]]


def test_a_wall_whose_normal_points_the_wrong_way_is_turned_to_the_bearing_given():
    from v2.data.scene import landmarks
    # the record says the wall looks north; the source shows its outside looks south. Left end seen from the south: west
    w = _lm_wall((110.0, 50.0), (100.0, 50.0), (0.0, 1.0), 12.0)
    w["doors"] = [[1.0, 0.0, 2.0, 2.2, "rule"]]
    rep = landmarks.apply([w], _lm([{"name": "s", "at": [100.0, 50.0], "facing": 180, "measured": "photo",
                                    "openings": [["lancet", 6.0, 7.0, 5.0, 9.0, "round"]]}]))["B"]
    assert rep["turned"] == ["s"] and w["normal"] == [0.0, -1.0] and w["base"][0][:2] == [100.0, 50.0]
    assert w["windows"] == [[6.0, 5.0, 7.0, 9.0, "lancet", "round"]]
    assert w["doors"] == [[8.0, 0.0, 9.0, 2.2, "rule"]]                 # the door stays where it stands in the world
    corners = window_world(w, w["windows"][0][:4])
    assert corners[0][:2] == (106.0, 50.0) and corners[0][2] == 305.0


def test_what_does_not_fit_is_listed_and_not_drawn():
    from v2.data.scene import landmarks
    w = _lm_wall((100.0, 50.0), (110.0, 50.0), (0.0, -1.0), 12.0)
    rep = landmarks.apply([w], _lm([
        {"name": "south", "at": [100.0, 50.0], "facing": 180, "measured": "photo",
         "openings": [["lancet", 2.0, 3.0, 5.0, 9.0, "pointed"], ["lancet", 2.5, 3.5, 6.0, 8.0, "pointed"],      # over the first
                      ["lancet", 9.5, 10.5, 5.0, 9.0, "pointed"]]},                                                # past the end
        {"name": "nowhere", "at": [300.0, 50.0], "facing": 180, "measured": "photo", "openings": []},
        {"name": "east?", "at": [100.0, 50.0], "facing": 90, "measured": "photo", "openings": []},
        {"name": "no head", "at": [100.0, 50.0], "facing": 180, "measured": "photo", "openings": [["lancet", 1, 2, 1, 2]]},
    ]))["B"]
    assert w["windows"] == [[2.0, 5.0, 3.0, 9.0, "lancet", "pointed"]]
    assert len(rep["overlapping"]) == 1 and len(rep["outside"]) == 1
    assert [x[0] for x in rep["unmatched"]] == ["nowhere", "east?", "no head"]
    assert rep["walls"] == 1 and rep["described"] == 4


def test_of_two_walls_in_one_plane_the_one_that_holds_the_openings_is_the_wall():
    from v2.data.scene import landmarks
    low = _lm_wall((100.0, 50.0), (110.0, 50.0), (0.0, -1.0), 8.0, name="low")
    high = _lm_wall((100.0, 50.0), (110.0, 50.0), (0.0, -1.0), 10.0, z0=312.0, name="high")
    rep = landmarks.apply([low, high], _lm([{"name": "tower", "at": [100.0, 50.0], "facing": 180, "measured": "photo",
                                            "openings": [["belfry", 4.0, 5.0, 16.0, 20.0, "round"]]}]))["B"]
    assert rep["walls"] == 1 and high.get("landmark") == "tower" and "landmark" not in low


def test_every_landmarks_description_is_well_formed():
    from v2.data.scene import landmarks
    data = landmarks.load()
    for b in data["buildings"].values():
        assert b["sources"] and isinstance(b["datum"], float)
        names = [d["name"] for d in b["walls"]]
        assert len(names) == len(set(names))
        for d in b["walls"]:
            assert landmarks.bad_description(d) is None, d["name"]


def test_openings_stand_on_ground():
    import numpy as np
    from v2.data.scene.facades import on_ground
    from v2.data.scene.grid import Grid
    P = {"near_m": 0.6, "buried_share": 0.5, "hang_m": 1.0, "front_m": 2.0, "drop_m": 1.5}
    z = np.zeros((40, 80), np.float32)                         # flat ground at 0 ...
    z[:, 40:] = -6.0                                           # ... with a drop east of x = 20 m
    z[:, :10] = 2.0                                            # ... and ground 2 m up west of x = 5 m
    g = Grid(z, 0.0, 0.0, 0.5)

    def wall(x, normal, **k):
        return {"base": [[x, 4.0, 0.0], [x, 14.0, 0.0]], "length": 10.0, "normal": normal, "windows": [], "doors": [],
                "shopfronts": [], **k}
    ok = wall(12.0, [1.0, 0.0], windows=[[1, 1.0, 2, 2.5, "w"]], doors=[[4, 0.0, 5, 2.2, "r", "door"]])
    cliff = wall(19.0, [1.0, 0.0], windows=[[1, 1.0, 2, 2.5, "w"]], doors=[[4, 0.0, 5, 2.2, "r", "door"]],
                 shopfronts=[[6, 0.0, 9, 3.0]])                 # the ground 2 m before it is 6 m down
    over = wall(21.0, [1.0, 0.0], doors=[[4, 0.0, 5, 2.2, "r", "door"]])   # it hangs 6 m over the ground
    hill = wall(5.0, [-1.0, 0.0], windows=[[1, 1.0, 2, 2.5, "w"], [3, 0.5, 4, 2.0, "w"], [5, 3.0, 6, 4.5, "w"]],
                doors=[[7, 0.0, 8, 2.2, "r", "door"]])          # the ground at the wall is 2 m over its base
    church = wall(19.0, [1.0, 0.0], doors=[[4, 0.0, 5, 2.2, "r", "door"]], worship=True)
    n = on_ground([ok, cliff, over, hill, church], g, P)
    assert len(ok["windows"]) == 1 and len(ok["doors"]) == 1
    assert len(cliff["windows"]) == 1 and not cliff["doors"] and not cliff["shopfronts"]
    assert not over["doors"]
    assert [w[1] for w in hill["windows"]] == [3.0] and len(hill["doors"]) == 1   # the covered windows go, the door stays
    assert len(church["doors"]) == 1
    assert n == {"windows": 2, "doors": 2, "shopfronts": 1}


def test_a_door_or_a_shop_front_is_placed_only_where_it_has_ground():
    """entrances.place, rule 8: where the street-facing wall hangs over the ground, no door and no shop front is
    placed on it, its ground-floor windows stay, and the door goes to a wall that has ground."""
    import numpy as np
    from shapely.geometry import box
    from v2.data.scene import entrances
    from v2.data.scene.facades import stands
    from v2.data.scene.grid import Grid
    z = np.zeros((60, 80), np.float32)
    z[:, 30:] = -6.0                                           # the ground east of x = 15 m lies 6 m lower
    g = Grid(z, 0.0, 0.0, 0.5)
    fp = box(5.0, 5.0, 15.0, 20.0)

    def wall(i, a, b, normal):
        L = float(np.hypot(b[0] - a[0], b[1] - a[1]))
        wins = [[u - 0.5, 1.0, u + 0.5, 2.5, "w"] for u in np.arange(2.0, L - 1.0, 3.0)]
        return {"b": 0, "building": "h", "wall": f"w{i}", "base": [[*a, 0.0], [*b, 0.0]], "normal": normal, "length": L,
                "height": 9.0, "outline": [[0, 0], [L, 0], [L, 9.0], [0, 9.0], [0, 0]], "party": False, "windows": wins}
    mk = lambda: [wall(0, (15.0, 5.0), (15.0, 20.0), [1.0, 0.0]),   # east: onto the street below, over the drop
                  wall(1, (5.0, 20.0), (5.0, 5.0), [-1.0, 0.0]),    # west: on the ground, no street
                  wall(2, (5.0, 5.0), (15.0, 5.0), [0.0, -1.0]), wall(3, (15.0, 20.0), (5.0, 20.0), [0.0, 1.0])]
    blds = [{"id": "h", "height": 9.0, "footprint_m2": 150.0}]
    graph = {"edges": [{"id": "e1", "cls": "residential", "structure": "ground", "name": "Rue Basse",
                        "en": [[19.0, 0.0], [19.0, 30.0]]}]}
    pois = {"elements": []}
    free = mk()
    ds, _, _ = entrances.place(free, blds, [fp], graph, pois, P)
    assert free[0]["street"] and len(free[0]["doors"]) == 1                 # without the test: on the street wall
    walls = mk()
    ds, _, _ = entrances.place(walls, blds, [fp], graph, pois, P, ground=lambda w, r: stands(w, r, g, P["on_ground"]))
    assert not walls[0]["doors"] and walls[0]["left_out_for_the_ground"] == {"doors": 1}
    assert len(walls[0]["windows"]) == len(mk()[0]["windows"])              # its windows stay
    assert sum(len(w["doors"]) for w in walls) == 1 and not walls[0]["doors"]
    assert ds["not_placed_for_the_ground"] == {"doors": 1, "shopfronts": 0}



def test_a_way_through_a_building_has_a_gateway():
    """The wall a passage crosses gets a gate as wide as the way where it crosses, and loses the openings in it; a
    wall it does not cross, and a building it only touches, get none."""
    from shapely.geometry import box as _box
    from v2.config import params
    from v2.data.scene.facades import gateways
    p = params()["facades"]

    def wall(b, a, c, normal, wins):
        L = float(np.hypot(c[0] - a[0], c[1] - a[1]))
        return {"b": b, "base": [[*a, 100.0], [*c, 100.0]], "normal": list(normal), "length": L, "height": 12.0,
                "windows": [list(w) for w in wins], "doors": [], "shopfronts": []}
    wins = [(u, 1.0, u + 1.0, 2.5) for u in (0.5, 2.5, 4.5, 6.5, 8.5)] + [(4.5, 7.0, 5.5, 8.5)]
    walls = [wall(0, (10, 0), (10, 10), (1, 0), wins), wall(0, (0, 10), (0, 0), (-1, 0), wins),
             wall(0, (0, 0), (10, 0), (0, -1), wins), wall(1, (30, 0), (30, 10), (1, 0), wins)]
    fps = [_box(0, 0, 10, 10), _box(20, 0, 30, 10)]
    graph = {"edges": [{"id": "p", "structure": "passage", "mode": "road", "width": 4.0, "clearance_m": 4.5,
                        "en": [[0, 5], [10, 5]], "s": [0, 10], "z": [100.5, 100.5]},
                       {"id": "g", "structure": "ground", "mode": "road", "width": 4.0, "en": [[10, 5], [20, 5]], "s": [0, 10], "z": [100, 100]}]}
    made, lost = gateways(walls, fps, graph, p)
    assert made == 2 and lost == 6
    g = walls[0]["gates"][0]
    assert g["edge"] == "p" and abs(g["u"] - 5.0) < 1e-6 and abs(g["width"] - 4.0) < 1e-6 and abs(g["foot"] - 0.5) < 1e-6 and g["height"] == 4.5
    assert [w[0] for w in walls[0]["windows"]] == [0.5, 8.5, 4.5]          # the three in the gate are gone, the one over it stays
    assert "gates" not in walls[2] and "gates" not in walls[3] and len(walls[3]["windows"]) == 6


def test_a_fortification_keeps_none_of_the_house_rules_openings():
    """Rule 9 (the owner's review note of 4 Dec 2026: the Three Towers Gate was drawn as a house): a building of
    kind "fortification" loses its windows, doors and shop fronts; any other building and a church wall keep theirs."""
    from v2.data.scene.facades import fortify
    from v2.data.scene.worship import load_styles
    styles = {"buildings": {"gate": {"kind": "fortification", "stone": True}, "church": {"kind": "place_of_worship"}}}
    win = [[1.0, 1.0, 2.0, 2.5]]
    walls = [{"building": "gate", "windows": list(win), "doors": [[0, 0, 1, 2]], "shopfronts": [[3, 0, 5, 3]], "floors": 4, "bays": 1, "no_windows": None},
             {"building": "gate", "windows": list(win), "floors": 1, "bays": 1, "no_windows": None, "dormer": True},
             {"building": "house", "windows": list(win), "doors": [], "shopfronts": [], "floors": 2, "bays": 1, "no_windows": None},
             {"building": "gate", "windows": list(win), "worship": "round", "floors": 1, "bays": 1, "no_windows": None}]
    forts, n = fortify(walls, styles)
    assert forts == {"gate"} and n == 4
    assert all(w["windows"] == [] and w["no_windows"] == "fortification" and w["floors"] == 0 for w in walls[:2])
    assert walls[0]["doors"] == [] and walls[0]["shopfronts"] == []
    assert walls[2]["windows"] == win and walls[3]["windows"] == win
    # the Three Towers Gate, both of its buildings, is entered so
    real = load_styles()["buildings"]
    assert sum(1 for v in real.values() if v.get("kind") == "fortification" and "Three Towers Gate" in v["name"]) == 2


def test_a_wall_of_a_wing_faces_out_though_the_buildings_middle_is_behind_it():
    """The low wing beside the Hotel de Ville (24 Dec 2026): its south wall faced its own house."""
    from shapely.geometry import Polygon

    from v2.data.scene.frames import turned
    fp = Polygon([(0, 0), (20, 0), (20, 25), (45, 25), (45, 29), (0, 29)])          # a house, and a thin wing to the east
    cen = np.array(fp.centroid.coords[0])
    south = [[20, 25, 300], [45, 25, 300], [45, 25, 309], [20, 25, 309]]
    north = [[0, 29, 300], [45, 29, 300], [45, 29, 309], [0, 29, 309]]
    fr = wall_frame(south, cen, fp)
    assert np.allclose(fr[2], (0, -1), atol=1e-6) and np.allclose(fr[1], (1, 0), atol=1e-6)
    assert wall_frame(south, cen)[2][1] > 0.99 and turned(south, cen, fp)
    assert np.allclose(wall_frame(north, cen, fp)[2], (0, 1), atol=1e-6) and not turned(north, cen, fp)


def test_a_wall_behind_a_tunnels_mouth_has_no_windows_across_the_arch():
    """The railway that runs in under the depot: the arch stood over two windows (24 Dec 2026)."""
    from v2.data.scene.facades import gateways
    wins = [[u, 1.0, u + 1.0, 2.5] for u in (0.5, 4.5, 8.5)] + [[4.5, 7.0, 5.5, 8.5]]
    wall = lambda y, n: {"b": 0, "base": [[0, y, 100.0], [10, y, 100.0]], "normal": n, "length": 10.0, "height": 12.0,      # noqa: E731
                         "windows": [list(w) for w in wins], "doors": [], "shopfronts": []}
    walls = [wall(0, [0, -1]), wall(10, [0, 1])]
    graph = {"edges": [{"id": "t", "structure": "tunnel", "mode": "rail", "width": 3.5, "clearance_m": 5.5,
                        "en": [[5, -1], [5, 30]], "s": [0, 31], "z": [100.0, 100.0], "a": 1, "b": 2},
                       {"id": "o", "structure": "ground", "mode": "rail", "width": 3.5, "en": [[5, -9], [5, -1]], "s": [0, 8], "z": [100.0, 100.0], "a": 0, "b": 1}]}
    under = {"edges": [graph["edges"][0], {**graph["edges"][1], "structure": "tunnel"}]}           # goes on underground: no mouth
    assert gateways([wall(0, [0, -1])], [box(0, 0, 10, 10)], under, params()["facades"]) == (0, 0)
    made, lost = gateways(walls, [box(0, 0, 10, 10)], graph, params()["facades"])
    assert made == 0 and lost == 1 and [w[0] for w in walls[0]["windows"]] == [0.5, 8.5, 4.5] and len(walls[1]["windows"]) == 4
    from v2.data.scene.drawn import across                    # the photos' windows, set afterwards, keep off the arch too
    assert [across(w, walls[0]["mouths"]) for w in wins] == [False, True, False, False] and "mouths" not in walls[1]
    from v2.checks.data_checks import windows_across_mouths
    for mode in ("rail", "funicular", "steps"):               # every kind of way whose mouth is drawn
        g = {"edges": [{**graph["edges"][0], "mode": mode}, graph["edges"][1]]}
        ws = [{**wall(0, [0, -1]), "wall": "s"}, {**wall(10, [0, 1]), "wall": "n"}]
        assert windows_across_mouths(ws, g["edges"]) == ["s"]
        assert gateways(ws, [box(0, 0, 10, 10)], g, params()["facades"]) == (0, 1) and windows_across_mouths(ws, g["edges"]) == []


class Slope:
    """Ground at a fixed height."""
    def __init__(self, z):
        self.z = z

    def sample(self, e, n):
        return np.full(np.shape(e), float(self.z))


def bare(**k):
    return {"building": "b", "wall": "w", "base": [[0, 0, 100.0], [12, 0, 100.0]], "normal": [0, -1], "length": 12.0, "height": 9.6,
            "outline": [[0, 0], [12, 0], [12, 9.6], [0, 9.6], [0, 0]], "windows": [], "doors": [], "shopfronts": [], "party": False,
            "no_windows": None, **k}


def test_a_wall_left_bare_gets_windows_from_where_it_comes_out_of_the_ground():
    from v2.data.scene.facades import from_the_ground
    w = bare()
    assert from_the_ground([w], {}, Slope(105.0), P) == 1     # 5 of its 9.6 m are under the ground
    assert w["windows"] and min(r[1] for r in w["windows"]) > 5.0 and max(r[3] for r in w["windows"]) < 9.6
    up = bare()
    assert from_the_ground([up], {}, Slope(80.0), P) == 1     # an upper storey's wall: from its own foot
    assert min(r[1] for r in up["windows"]) < 1.5


def test_a_wall_bare_for_a_reason_or_under_the_ground_stays_bare():
    from v2.data.scene.facades import from_the_ground
    ws = [bare(no_windows="blank in the photos"), bare(no_windows="fortification"), bare(party=True), bare(worship="round")]
    assert from_the_ground(ws, {}, Slope(100.0), P) == 0
    assert from_the_ground([bare()], {}, Slope(108.0), P) == 0    # 1.6 m of it to be seen


def test_windows_from_the_ground_leave_the_door_its_place():
    from v2.data.scene.facades import from_the_ground
    w = bare(doors=[[5.4, 0.0, 6.6, 2.2, "rule"]])
    from_the_ground([w], {}, Slope(100.0), P)
    assert w["windows"] and all(r[2] < 5.4 or r[0] > 6.6 or r[1] >= 2.2 for r in w["windows"])


def beside(top, **k):
    """A party wall 14 m long and 16 m high, and the wall of the house beside it, `top` m high."""
    box_ = lambda h: [[0, 0], [14, 0], [14, h], [0, h], [0, 0]]
    w = bare(party=True, no_windows="party wall", length=14.0, height=16.0, outline=box_(16.0), base=[[0, 0, 100.0], [14, 0, 100.0]], **k)
    v = bare(building="c", wall="v", party=True, no_windows="party wall", length=14.0, height=top, outline=box_(top),
             base=[[14, -0.1, 100.0], [0, -0.1, 100.0]], normal=[0, 1])
    return [w, v]


def test_a_long_party_wall_gets_windows_over_a_lower_house_only():
    from v2.data.scene.facades import above_a_lower_house
    ws = beside(6.0)
    assert above_a_lower_house(ws, {}, Slope(100.0), P) == 1
    assert ws[0]["windows"] and min(r[1] for r in ws[0]["windows"]) > 6.0 and not ws[0]["party"]
    assert not ws[1]["windows"] and ws[1]["party"]            # the lower house's own wall is hidden
    seen = {"b": {"rows_z": [[102.0, 103.5, 0], [110.0, 111.5, 0]], "window": [1.0, 1.5], "bay_m": 3.0}}
    ws = beside(6.0)
    above_a_lower_house(ws, seen, Slope(100.0), P)
    assert {r[1] for r in ws[0]["windows"]} == {10.0}         # the house's own rows, where they show


def test_windows_seen_on_a_party_wall_are_kept_where_they_show():
    from v2.data.scene.facades import above_a_lower_house
    ws = beside(6.0, floors=2, bays=1, windows=[[2.0, 1.0, 3.0, 2.5], [2.0, 9.0, 3.0, 10.5]])
    assert above_a_lower_house(ws, {}, Slope(100.0), P) == 1
    assert ws[0]["windows"] == [[2.0, 9.0, 3.0, 10.5]] and not ws[0]["party"]


def test_a_gable_tip_over_a_lower_house_gets_one_window():
    from shapely.geometry import Polygon
    from v2.data.scene.facades import one_window
    tip = Polygon([(0, 0), (12, 0), (6, 7)])
    (a, b, c, d), = one_window(tip, P)
    assert abs((a + c) / 2 - 6.0) < 0.01 and b > 0 and d < 7
    assert one_window(Polygon([(0, 0), (12, 0), (6, 1.5)]), P) == []


def test_a_party_wall_stays_bare_where_little_shows_or_for_a_reason():
    from v2.data.scene.facades import above_a_lower_house
    assert above_a_lower_house(beside(14.5), {}, Slope(100.0), P) == 0
    short = beside(6.0)
    short[0].update(length=9.0, base=[[0, 0, 100.0], [9, 0, 100.0]], outline=[[0, 0], [9, 0], [9, 16], [0, 16], [0, 0]])
    assert above_a_lower_house(short, {}, Slope(100.0), P) == 0
    fort = beside(6.0)
    fort[0]["no_windows"] = "fortification"
    assert above_a_lower_house(fort, {}, Slope(100.0), P) == 0


def test_a_guess_over_a_lower_house_stays_over_it():
    from v2.data.scene.drawn import guess
    from v2.data.scene.facades import above_a_lower_house
    ws = beside(6.0)
    above_a_lower_house(ws, {}, Slope(100.0), P)
    house = {"window": (1.0, 1.5), "bay_m": 3.0, "rows_z": [(102.0, 103.5, 4), (110.0, 111.5, 4)]}
    got = guess(ws[0], None, house, {**P})
    assert got and {x["r"][1] for x in got} == {10.0}


def test_a_notched_wall_gets_its_windows_where_it_is_whole():
    """The city, 26 Dec 2026: house fronts behind a porch, whose rows all fell across the notch."""
    from shapely.geometry import Polygon
    from v2.data.scene.facades import from_the_ground, whole_rectangle
    ring = [[0, 0], [2.0, 0], [2.0, 4.4], [6.5, 4.4], [6.5, 0], [8.0, 0], [8.0, 7.9], [0, 7.9], [0, 0]]
    a, b, c, d = whole_rectangle(Polygon(ring))
    assert Polygon(ring).buffer(1e-6).contains(box(a, b, c, d)) and (c - a) * (d - b) > 0.85 * 8.0 * 3.5
    w = bare(length=8.0, height=7.9, base=[[0, 0, 100.0], [8, 0, 100.0]], outline=ring)
    assert from_the_ground([dict(w)], {}, Slope(100.0), P) == 0            # off the street it stays plain
    w["street"] = "Rue"
    assert from_the_ground([w], {}, Slope(100.0), P) == 1
    assert w["windows"] and all(Polygon(ring).contains(box(*r)) for r in w["windows"])


def test_a_chapel_too_low_for_a_church_portal_gets_a_small_one():
    from v2.data.scene.church import portal_at
    wall = box(0, 0, 3.3, 2.8)
    assert portal_at(wall, 3.3, 2.8, 1.65, 100.0, 100.0, P) is None
    r = portal_at(wall, 3.3, 2.8, 1.65, 100.0, 100.0, {**P, **P["church_small_portal"]})
    assert r and r[1] == 0 and 1.8 <= r[3] <= 2.5 and 0.9 <= r[2] - r[0] <= 1.4


def test_the_whole_part_taken_can_hold_a_window_and_what_shows_stays_on_the_wall():
    from shapely.geometry import Polygon
    from v2.data.scene.facades import in_whole_rectangle, over_the_neighbour
    arch = Polygon([[16, 0], [19, 0], [19, 4.1], [0, 4.1], [0, 0], [3, 0], [3, 2.9], [16, 2.9]])    # the long strip over it is 1.2 m high
    wins = in_whole_rectangle(arch, P, {})[2]
    assert wins and all(arch.contains(box(*r)) for r in wins)
    ws = beside(6.0)
    ws[0]["outline"] = [[0, 0], [14, 0], [14, 10.5], [7, 16], [0, 10.5], [0, 0]]
    free = over_the_neighbour(ws, P, Slope(100.0))[0]
    assert Polygon(ws[0]["outline"]).buffer(1e-6).contains(free)


def test_landmark_in_another_area_is_absent_but_missing_join_here_is_reported():
    from v2.data.scene import landmarks
    desc = _lm([{"name": "west"}])
    assert landmarks.apply([{"building": "elsewhere"}], desc) == {}
    report = landmarks.apply([{"building": "B"}], desc)
    assert report["B"]["unmatched"][0][0] == "west"
