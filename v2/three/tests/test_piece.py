"""Cutting a piece out of a scene (v2/three/piece.py; spec: v2/docs/specs/three-viewer.md rule 12)."""
import json

import numpy as np
import pytest
from shapely.geometry import box

from v2.three import piece


def test_a_window_of_a_grid_is_the_grids_own_cells(tmp_path):
    a = np.arange(40 * 30, dtype=np.float32).reshape(40, 30)
    np.savez(tmp_path / "t.npz", mnt=a, e0=100.0, n0=200.0, step=0.5)
    w = piece.grid_window(tmp_path / "t.npz", (103.0, 205.0, 108.0, 212.0), ["mnt"])
    j, i = int((w["e0"] - 100) / 0.5), int((w["n0"] - 200) / 0.5)
    assert (w["e0"], w["n0"]) == (103.0, 205.0)
    assert np.array_equal(w["mnt"], a[i:i + len(w["mnt"]), j:j + w["mnt"].shape[1]])
    assert w["e0"] + 0.5 * (w["mnt"].shape[1] - 1) >= 108.0 and w["n0"] + 0.5 * (len(w["mnt"]) - 1) >= 212.0


def test_a_window_past_the_grids_edge_stops_there(tmp_path):
    a = np.ones((10, 10), np.uint8)
    np.savez(tmp_path / "t.npz", cls=a, e0=0.0, n0=0.0, step=1.0)
    assert piece.grid_window(tmp_path / "t.npz", (-5, -5, 50, 50), ["cls"])["cls"].shape == (10, 10)


def test_a_cut_mesh_keeps_each_buildings_triangles_and_numbers_them_anew():
    rng = np.random.default_rng(1)
    m = {"verts": rng.random((60, 3)).astype("f4"), "tris": np.arange(60, dtype="i4").reshape(-1, 3), "tri_kind": np.arange(20, dtype="i1") % 3,
         "tri_bld": np.repeat(np.arange(5, dtype="i4"), 4), "origin_en": np.zeros(2)}
    c = piece.cut_mesh(m, np.array([1, 4]))
    for new, old in ((0, 1), (1, 4)):
        assert np.array_equal(c["verts"][c["tris"][c["tri_bld"] == new]], m["verts"][m["tris"][m["tri_bld"] == old]])
    assert len(c["tris"]) == 8 and len(c["verts"]) == 24


def test_a_line_is_kept_as_its_stretches_on_the_ways_kept():
    run = [["a", 1.0, 0.0], ["b", 2.0, 0.0], ["x", 1.0, 0.0], ["c", 3.0, 0.0]]
    assert piece.runs_within([run, [["x", 1.0, 0.0]]], {"a", "b", "c"}) == [run[:2], run[3:]]


def test_ways_come_whole_with_their_nodes_and_portals():
    e = lambda i, a, b, en: {"id": i, "a": a, "b": b, "en": en}                                  # noqa: E731
    g = {"edges": [e("in", "1", "2", [[70000, 70000], [70500, 70000]]), e("out", "2", "3", [[70500, 70000], [71000, 70000]])],
         "nodes": [{"id": k} for k in "123"], "portals": [{"edge": "in"}, {"edge": "out"}, {"edge": "in", "at_edge": "out"}]}
    c = piece.cut_graph(g, box(69990, 69990, 70010, 70010))
    assert [x["id"] for x in c["edges"]] == ["in"] and [x["id"] for x in c["nodes"]] == ["1", "2"] and c["portals"] == [{"edge": "in"}]


def test_a_bridge_without_all_its_ways_is_left_out():
    rec = {"edges": ["a", "b"], "line": [[70000.0, 70000.0, 300.0], [70010.0, 70000.0, 300.0]]}
    area = box(69990, 69990, 70100, 70100)
    assert piece.cut_structures({"supports": [rec]}, area, {"a", "b"})["supports"] == [rec]
    assert piece.cut_structures({"supports": [rec]}, area, {"a"})["supports"] == []
    assert piece.cut_structures({"supports": [rec]}, box(0, 0, 1, 1), {"a", "b"})["supports"] == []


def test_the_facades_are_read_wall_by_wall_and_the_rest_whole(tmp_path):
    doc = {"rule": {"a": {"b": [1, 2.5]}}, "walls": [{"building": "x", "length": 2.5}, {"building": "y"}], "worship": {"x": {"n": 1}, "y": {}},
           "worship_exceptions": [{"osm": "r/1"}], "n": 3}
    (tmp_path / "a.json").write_text(json.dumps(doc))
    assert piece.walls_of(tmp_path / "a.json", tmp_path / "b.json", {"x"}) == 1
    got = json.loads((tmp_path / "b.json").read_text())
    assert got == {**doc, "walls": doc["walls"][:1], "worship": {"x": {"n": 1}}}


def test_a_pieces_events_are_those_that_stand_in_it():
    row = lambda e: [3, e, 5.0, 300.0, 0.0, -1, 1.0]      # noqa: E731
    ev = {"events": [{"id": "in", "objects": [row(5), row(50)], "places": [{"e": 5, "n": 5}, {"e": 50, "n": 5}]},
                     {"id": "out", "objects": [row(50)], "places": [], "sparks": {"at": [[50, 5, 300]], "rgb": [1, 2, 3]}},
                     {"id": "lights", "objects": [], "places": [], "sparks": {"at": [[50, 5, 300], [5, 5, 300]], "rgb": [1, 2, 3]}}],
          "works": {"objects": [row(50), row(6)], "sites": [{"e": 50, "n": 5}], "closed": ["w1"]}, "street": {"terraces": [row(50)], "places": [{"id": "x"}]}}
    got = piece.trimmed(ev, box(0, 0, 10, 10))
    assert [e["id"] for e in got["events"]] == ["in", "lights"] and got["events"][0]["objects"] == [row(5)]
    assert got["events"][1]["sparks"]["at"] == [[5, 5, 300]] and got["works"] == {"objects": [row(6)], "sites": [], "closed": ["w1"]}
    assert got["street"] == {"terraces": [], "places": [{"id": "x"}]} and len(ev["events"]) == 3


def test_the_shadows_march_starts_a_stored_step_over_a_surface():
    from v2.three.export import lit
    c = {"march": {"bias_m": 0.3, "steps": 110}, "sun": 1}
    assert lit(c, {"building_unit_m": 0.45, "tree_unit_m": 0.25})["march"] == {"bias_m": 0.45, "steps": 110}
    assert lit(c, {"building_unit_m": 0.3, "tree_unit_m": 0.25}) == c and c["march"]["bias_m"] == 0.3


def test_an_info_file_stays_in_its_folder(tmp_path):
    (tmp_path / "info").mkdir()
    assert piece.inside(tmp_path, "info/a/b.jpg") == (tmp_path / "info/a/b.jpg").resolve()
    for f in ("info/../x", "info/../../x", "info/a/../../../x", "info/."):
        with pytest.raises(ValueError):
            piece.inside(tmp_path, f)


def test_a_piece_opens_on_its_own_box():
    from types import SimpleNamespace
    from v2.config.camera import en_to_px
    from v2.three.export import extent
    x0, y0, x1, y1 = extent(SimpleNamespace(polygon=box(77740, 75850, 78760, 76800)), [290.0, 434.0])
    px, py = en_to_px(78250, 76325, 330.0)[:2]
    assert x0 < px < x1 and y0 < py < y1 and 5000 < x1 - x0 < 20000          # map pixels of 0.125 m, not the art's
