"""Two worlds as one (spec: v2/docs/specs/neighbours.md)."""
import json
import zlib

import numpy as np
import pytest
from types import SimpleNamespace as World

from shapely.geometry import Polygon, box

from v2.layers.common import pack_bin
from v2.three import join
from v2.three.bake import VERTEX
from v2.three.world import L


def grid(e0, n0, w, h, **k):
    return {"e0": e0, "n0": n0, "step": 0.5, "width": w, "height": h, **k}


def test_the_grid_of_both_holds_both():
    assert join.union_box(grid(100, 200, 10, 20), grid(103, 195, 40, 4)) == (100, 195, 46, 30, [(10, 0), (0, 6)])
    with pytest.raises(ValueError):
        join.union_box(grid(100, 200, 10, 20), grid(100.2, 200, 10, 20))


def test_a_shadow_map_in_other_units_hides_no_less():
    A, B = np.zeros((1, 2, 4), np.uint8), np.zeros((1, 2, 4), np.uint8)
    A[0, 0] = [10, 1, 7, 4]
    B[0, 0] = [5, 9, 6, 255]
    was = dict(building_unit_m=0.3, tree_unit_m=0.25, structure_unit_m=0.25)
    now = dict(building_unit_m=0.45, tree_unit_m=0.25, structure_unit_m=0.3)
    a, b = join.recoded(A, B, was, now, 222, 200)
    assert int(a[0, 0, 0]) + int(a[0, 0, 1]) * 256 == 266 + 2200
    assert a[0, 0, 2] * 0.45 >= 7 * 0.3 - 1e-6 and (a[0, 0, 2] - 1) * 0.45 < 7 * 0.3
    assert a[0, 0, 3] == 4 and b[0, 0, 0] == 5 and b[0, 0, 3] == 255
    assert b[0, 0, 1] * 0.3 >= 9 * 0.25 and b[0, 0, 2] * 0.3 <= 6 * 0.25
    assert A[0, 0, 2] == 7                                                # (what was read is not written to)


def test_heights_on_the_citys_side_are_the_citys(tmp_path):
    worlds = []
    for name, e0, z in (("a", 0.0, 100), ("b", 2.0, 300)):
        f = tmp_path / name
        f.mkdir()
        q = np.full((8, 8), z, "<u2")
        (f / "height.bin").write_bytes(pack_bin(q))
        worlds.append(World(folder=f, own=box(e0, 0, e0 + 3, 4), idx={"world": {"height": grid(e0, 0.0, 8, 8, lo=0.0, hi=65.535, unit=0.001)}}))
    (tmp_path / "out").mkdir()
    (tmp_path / "tmp").mkdir()
    H = join.terrain(worlds, tmp_path / "out", tmp_path / "tmp")
    assert (H["width"], H["height"]) == (12, 8)
    got = next(join.Grid(tmp_path / "out", H, "height", "", "").tiles())[2] * H["unit"]
    assert np.allclose(got[0], [0.1] * 6 + [0.3] * 6, atol=1e-3)           # three metres are six cells


def test_the_other_worlds_buildings_are_numbered_on():
    v = np.zeros(3, VERTEX)
    v["meta"][:2, 0] = L["buildings"]
    v["ext"][:, 0] = 7
    assert join.moved(v, 100)["ext"][:, 0].tolist() == [107, 107, 7] and v["ext"][0, 0] == 7


def test_night_windows_keep_their_numbers(tmp_path):
    for name, n in (("a", 2), ("b", 1)):
        (tmp_path / name / "windows").mkdir(parents=True)
        r = np.arange(9 * n, dtype="<f4").reshape(n, 9)
        (tmp_path / name / "windows" / "1_1.bin").write_bytes(zlib.compress(r.tobytes()))
    (tmp_path / "out").mkdir()
    w = [World(folder=tmp_path / f, first=k, idx={"night": {"windows": n, "grid": {"m": 256.0, "pages": ["1_1"]}}}) for f, k, n in (("a", 0, 2), ("b", 50, 1))]
    g, n = join.windows(w, tmp_path / "out")
    r = np.frombuffer(zlib.decompress((tmp_path / "out/windows/1_1.bin").read_bytes()), "<f4").reshape(-1, 9)
    assert n == 3 and g["pages"] == ["1_1"] and r[:, 6].tolist() == [6, 15, 56] and r[2, 8] == 10


def test_a_way_both_have_is_the_citys():
    g = lambda *e: {"edges": [{"id": i, "z": z} for i, z in e], "nodes": [{"id": i} for i, _ in e], "portals": [{"edge": i} for i, _ in e]}            # noqa: E731
    got = join.network(g(("w1", 1), ("w2", 1)), g(("w2", 2), ("w3", 2)))
    assert len(join.network(got, g(("w4", 3)), g(("w4", 4), ("w5", 4)))["edges"]) == 5
    assert [(e["id"], e["z"]) for e in got["edges"]] == [("w1", 1), ("w2", 1), ("w3", 2)] and len(got["nodes"]) == len(got["portals"]) == 3
    assert json.dumps(got)


def test_what_is_added_to_both_keeps_its_own_numbers(tmp_path):
    from v2.three.bake import write_deflated
    from v2.three.extras.shapes import FIRST
    for w in "ab":
        (tmp_path / w / "blocks").mkdir(parents=True)
        v = np.zeros(6, VERTEX)
        v["ext"][:, 0] = FIRST + 4
        write_deflated(tmp_path / w / "blocks" / "x_1_1.v", v)
        v["ext"][:, 0], v["meta"][:, 0] = 3, L["buildings"]
        write_deflated(tmp_path / w / "blocks" / "b_1_1.v", v)
        (tmp_path / w / "index.json").write_text(json.dumps({"world": w, "add": [{"f": "x_1_1", "n": 6}], "far": [], "replace": {"b_1_1": {"n": 6}}, "shares": {}, "glass": [[3, 0]], "said": {}}))
        (tmp_path / w / "places.json").write_text("[1]")
        (tmp_path / w / "lights.json").write_text('{"lights": [1]}')
    o = tmp_path / "o"
    join.extras([World(extras=tmp_path / w, mark=m, first=k) for w, m, k in (("a", "", 0), ("b", "n", 100), ("b", "e", 200))], o, "both")
    x = json.loads((o / "index.json").read_text())
    at = lambda f: float(np.frombuffer(zlib.decompress((o / "blocks" / f"{f}.v").read_bytes()), VERTEX)["ext"][0, 0])                                   # noqa: E731
    assert [b["f"] for b in x["add"]] == ["x_1_1", "x_1_1n", "x_1_1e"] and set(x["replace"]) == {"b_1_1", "b_1_1n", "b_1_1e"} and x["glass"] == [[3, 0], [103, 0], [203, 0]]
    assert [at(f"x_1_1{m}") for m in ("", "n", "e")] == [FIRST + 4, FIRST + 9, FIRST + 14] and [at(f"b_1_1{m}") for m in ("", "n", "e")] == [3, 103, 203]
    assert json.loads((o / "places.json").read_text()) == [1, 1, 1] and json.loads((o / "lights.json").read_text()) == {"lights": [1, 1, 1]}


def test_the_outline_of_worlds_that_touch_is_one():
    g = join.outline([World(own=box(0, 0, 100, 100)), World(own=box(100.5, 0, 200, 100))])
    assert isinstance(g, Polygon) and abs(g.area - 20000) < 30 and not g.interiors
