"""Rivers the map has as a line only (spec: v2/docs/specs/neighbours.md, rule 8)."""
import shapely
from shapely.geometry import box

from v2.data import rivers

CLIP = box(0, -500, 2000, 500)


def line(osm, a, b, kind="river", name="Alzette", tunnel=False):
    return {"osm": osm, "kind": kind, "name": name, "tunnel": tunnel, "en": [[a, 0], [b, 0]]}


def area(a, b, half, kind="river"):
    return {"osm": "way/9", "kind": kind, "name": "", "rings": [[[[a, -half], [b, -half], [b, half], [a, half]]]], "area_m2": (b - a) * 2 * half}


def test_a_river_goes_on_as_wide_as_it_is_drawn_and_is_one_shape():
    w, said = rivers.filled({"areas": [area(0, 1000, 6), area(0, 100, 20, "pond")], "lines": [line("way/1", 0, 1800)]}, {}, CLIP, 5, 30)
    assert said == {"Alzette": [800, 12]} and [a["kind"] for a in w["areas"]] == ["pond", "river"]
    g = rivers.shape(w["areas"][1])
    assert g.geom_type == "Polygon" and g.covers(shapely.LineString([(1, 0), (1800, 0)])) and abs(g.intersection(box(1400, -50, 1410, 50)).area - 120) < 1


def test_its_own_width_goes_before_and_a_river_never_drawn_has_the_settings():
    lines = [line("way/1", 0, 300, name="Mamer"), line("way/2", 500, 900, name="Syre")]
    w, said = rivers.filled({"areas": [], "lines": lines}, {"way/2": 3.5}, CLIP, 5, 30)
    assert said == {"Mamer": [300, 5], "Syre": [400, 3.5]}


def test_streams_culverts_and_short_ends_stay():
    w, said = rivers.filled({"areas": [], "lines": [line("way/1", 0, 300, "stream"), line("way/2", 0, 300, tunnel=True), line("way/3", 0, 20)]}, {}, CLIP, 5, 30)
    assert not said and not w["areas"]
    assert rivers.metres("4,5 m") == 4.5 and rivers.metres("wide") is None
