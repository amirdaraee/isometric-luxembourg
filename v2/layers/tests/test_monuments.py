"""Monuments (v2/layers/monuments.py): each by its kind, the named ones by their own model, one entry a monument,
nothing flat, none in a building."""
import numpy as np
import shapely

from v2.data.geo import en_to_lonlat
from v2.layers import models, monuments

OWN = {"by_wikidata": {"Q1": {"model": "gelle_fra", "name": "Gëlle Fra"}}, "by_name": {"Guillaume II": {"model": "horseman"}}}


def _node(i, e, n, **tags):
    lon, lat = en_to_lonlat(np.array([e]), np.array([n]))
    return {"type": "node", "id": i, "lon": float(lon[0]), "lat": float(lat[0]), "tags": tags}


def _way(i, e, n, **tags):
    lon, lat = en_to_lonlat(np.array([e]), np.array([n]))
    return {"type": "way", "id": i, "center": {"lon": float(lon[0]), "lat": float(lat[0])}, "tags": tags}


def test_a_monument_is_drawn_by_its_kind_and_the_named_ones_by_their_own_model():
    kind = lambda **t: monuments.kind(t, OWN)[0]     # noqa: E731
    assert kind(historic="memorial", memorial="statue") == "statue" and kind(tourism="artwork", artwork_type="bust") == "statue"
    assert kind(tourism="artwork", artwork_type="sculpture") == "sculpture" and kind(tourism="artwork") == "sculpture"
    assert kind(historic="memorial", memorial="obelisk") == "obelisk" and kind(man_made="obelisk") == "obelisk"
    assert kind(historic="memorial", memorial="war_memorial") == "stele" and kind(historic="monument") == "stele"
    assert kind(historic="monument", wikidata="Q1") == "gelle_fra" and kind(historic="memorial", memorial="statue", name="Guillaume II") == "horseman"
    # what hangs on a wall or lies in the ground is not drawn, nor what is no monument
    for t in (dict(historic="memorial", memorial="plaque"), dict(tourism="artwork", artwork_type="mural"), dict(historic="memorial", memorial="stolperstein"),
              dict(tourism="artwork", artwork_type="installation"), dict(amenity="fountain")):
        assert monuments.kind(t, OWN)[0] is None, t


def test_one_entry_a_monument_and_none_in_a_building_or_outside():
    area = shapely.box(77000, 74900, 77400, 75300)
    els = [_node(1, 77198.4, 74960.7, historic="monument", name="Gëlle Fra", wikidata="Q1"),
           _node(2, 77199.1, 74964.1, historic="memorial", memorial="obelisk", name="Monument du souvenir", wikidata="Q1"),      # the same monument
           _way(3, 77338.5, 75118.0, historic="memorial", memorial="statue", name="Guillaume II"),
           _node(4, 77270.2, 75080.4, tourism="artwork", artwork_type="statue", name="Deux Lions"),
           _node(5, 77289.5, 75081.4, tourism="artwork", artwork_type="statue", name="Deux Lions"),                                # 19 m on: another
           _node(6, 77100.0, 75000.0, historic="memorial", memorial="plaque"),
           _node(7, 77050.0, 75050.0, tourism="artwork", artwork_type="sculpture"),                                                # in a building
           _node(8, 77900.0, 75050.0, historic="memorial")]                                                                        # outside
    _, info = models.build_all()
    boxes = {m["kind"]: m["box"] for m in info}
    index = {m["kind"]: i for i, m in enumerate(info)}
    flat = lambda e, n: np.full(np.shape(e), 300.0)  # noqa: E731
    house = shapely.STRtree([shapely.box(77040, 75040, 77060, 75060)])
    rows, L, shapes, left = monuments.build(els, area, boxes, index, house, None, flat, OWN)
    assert [(m["id"], m["model"], m["stands"]) for m in L] == [("node/1", "gelle_fra", True), ("node/4", "statue", True), ("node/5", "statue", True),
                                                             ("node/7", "sculpture", False), ("way/3", "horseman", True)]
    assert L[0]["name"] == "Gëlle Fra" and left == {"flat, or no monument": 1, "a second entry of one monument": 1, "in or against a building": 1}
    assert len(rows) == 4 == len(shapes) and all(r[3] == 300.0 and r[5] == -1 for r in rows)
    assert [info[r[0]]["kind"] for r in rows] == ["gelle_fra", "statue", "statue", "horseman"]
    # the same list gives the same monuments
    assert monuments.build(els, area, boxes, index, house, None, flat, OWN)[0] == rows


def test_the_named_monuments_are_as_they_stand():
    """The Gëlle Fra: the gilded lady on an obelisk some 21 m high, lit by night; the horseman on his tall plinth,
    green with age; each named monument has its model and its own materials."""
    M, info = models.build_all()
    by = {x["kind"]: (M[x["first"]:x["first"] + x["count"]], x) for x in info}
    rgb = lambda name: np.array(models._c("monuments", name)) / 255     # noqa: E731
    of = lambda V, name: V[np.all(np.isclose(V[:, 6:9], rgb(name), atol=1e-6), axis=1)]     # noqa: E731
    V, m = by["gelle_fra"]
    lady = of(V, "gilt")
    assert len(lady) and lady[:, 2].min() >= 24.0 and 27.0 <= V[:, 2].max() <= 29.0
    assert (np.mod(lady[:, 9], 16) == models.CLASSES["glow"]).all() and m["cone"]
    stone = of(V, "limestone")
    assert 20.0 <= stone[:, 2].max() - 3.8 <= 21.5                    # the obelisk on its block
    V, m = by["horseman"]
    green = of(V, "verdigris")
    assert len(green) and green[:, 2].min() >= 4.0 and 7.0 <= m["box"][1][2] <= 8.5 and not m["cone"]
    assert len(of(by["melusina"][0], "melusina")) and len(of(by["haemmelsmarsch"][0], "basin_water")) and len(of(by["charlotte"][0], "bronze"))
    for kind in ("charlotte", "dicks_lentz", "haemmelsmarsch", "renert", "melusina", "lion"):
        assert kind in by and by[kind][0][:, 2].min() >= -1e-6
    assert 2.6 <= by["charlotte"][1]["box"][1][2] - 0.52 <= 2.9      # 2.75 m, by the city's word


def test_a_monument_faces_as_the_list_says_or_has_its_back_to_the_nearest_wall():
    """Nothing in the data says which way a monument faces (the owner, 3 Dec 2026: "orientation of the statues are
    not correct"): the list's facing for a named one; any other has its back to a wall within WALL_M, and in the
    open faces the map's eye."""
    area = shapely.box(77000, 74900, 77400, 75300)
    own = {"by_wikidata": {}, "by_name": {"Guillaume II": {"model": "horseman", "face": 8}}}
    els = [_way(1, 77338.5, 75118.0, historic="memorial", memorial="statue", name="Guillaume II"),
           _node(2, 77100.0, 75006.0, historic="memorial", memorial="statue"),            # 6 m north of a wall
           _node(3, 77200.0, 75100.0, historic="memorial", memorial="statue"),            # in the open
           _node(4, 77066.0, 75050.0, historic="memorial", memorial="statue")]            # 6 m east of another
    _, info = models.build_all()
    boxes = {m["kind"]: m["box"] for m in info}
    index = {m["kind"]: i for i, m in enumerate(info)}
    flat = lambda e, n: np.full(np.shape(e), 300.0)  # noqa: E731
    walls = shapely.STRtree([shapely.box(77090, 74990, 77110, 75000), shapely.box(77040, 75040, 77060, 75060)])
    _, L, _, _ = monuments.build(els, area, boxes, index, walls, None, flat, own)
    face = {m["id"]: m["face"] for m in L}
    assert face == {"way/1": 8.0, "node/2": 90.0, "node/3": monuments.FACE, "node/4": 0.0}
    assert monuments.facing(77200.0, 75100.0, None) == monuments.FACE


def test_the_list_of_named_monuments_holds_models_that_are_made_and_a_facing_for_each_seen():
    import json
    own = json.loads(monuments.OWN.read_text())
    _, info = models.build_all()
    kinds = {m["kind"] for m in info}
    rows = list(own["by_wikidata"].values()) + list(own["by_name"].values())
    assert {r["model"] for r in rows} <= kinds
    assert all(-180 <= r["face"] <= 180 for r in rows if "face" in r)
    # each of the four drawn on 3 Dec 2026 ("yes" to the others as they stand) is its own things, in its own stone
    by = {x["kind"]: x for x in info}
    assert len(by["solidarite"]["cast"]) == 4 and by["solidarite"]["box"][1][2] >= 8.0 and by["kaddish"]["cone"]
    assert by["big_wheel"]["cast"][0][5] == 3 and by["chalet"]["cast"] is None       # a wheel is rods and air; a chalet casts its box
