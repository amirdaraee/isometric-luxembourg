"""What makes a world quick to open (three-viewer.md rule 17)."""
import json
import zlib

import numpy as np

from v2.three import bake, city, light_files
from v2.three.world import BLOCK_M


def test_shared_shapes_come_back_as_they_were():
    road = [[round(v * 1.37, 2), round(-v * 0.51, 2)] for v in range(400)]
    flat = lambda p: [float(v) for q in p for v in q]                     # noqa: E731
    shapes = [flat(road), flat(road[100:300]), flat(road[200:90:-1]), [], flat(road[:5] + road[350:])]
    q = light_files.shared(shapes)
    assert light_files.spread(q) == shapes
    assert len(q["xy"]) == 800 and q["runs"][1] == [100, 200]
    assert "shapes" not in light_files.lines({"shapes": shapes, "trips": []})


def test_shapes_with_finer_numbers_stay_as_they_are():
    t = {"shapes": [[0.123, 4.0, 5.0, 6.0]], "trips": []}
    assert light_files.lines(t) is t


def test_far_shares_say_whose_each_vertex_is(tmp_path):
    def block(name, x, y, n):
        v = np.zeros(n * 3, bake.VERTEX)
        v["pos"] = np.tile([[0, 0, 0], [9, 0, 0], [0, 9, 0]], (n, 1))
        bake.write_deflated(tmp_path / f"{name}.v", v)
        return {"f": name, "o": [x * BLOCK_M, y * BLOCK_M], "n": len(v)}
    blocks = [block("a", 8, 16, 3), block("b", 9, 16, 1), block("c", 15, 23, 2), block("d", 16, 16, 1)]
    far = city.far_blocks(tmp_path, blocks, 1)
    assert city.far_shares(tmp_path, blocks, far, 1) == {"far_1_2": [[0, 9], [1, 3], [63, 6]], "far_2_2": [[0, 3]]}


def test_streets_come_back_to_the_last_number_and_odd_ones_stay():
    d = {"unit_m": 0.25, "closed": [3], "roads": [{"id": 0, "p": [35588.0, -38279.76, 35593.68, -38284.72, 35599.36, -38289.68]}, {"id": 1, "p": []}],
         "edges": [{"id": "a", "s": [0.0, 7.52, 15.08], "z": [299.63, 299.67, 299.69]}, {"id": "b", "s": [0.0], "z": [-0.01]}]}
    q = light_files.streets(d)
    assert q["closed"] == [3] and "p" not in q["roads"][0] and "z" not in q["edges"][0]
    assert light_files.unwound(q["wound"]["p"]) == [r["p"] for r in d["roads"]]
    assert light_files.unwound(q["wound"]["z"]) == [e["z"] for e in d["edges"]]
    d["edges"][0]["z"][1] = 299.6712
    assert light_files.streets(d) is d


def test_an_index_comes_back_to_the_last_number(tmp_path):
    f = lambda *v: [float(np.float32(x)) for x in v]                      # noqa: E731
    b = lambda name, x, more: {"f": name, "o": [x * 64.0, 77248.0], "lo": f(55.52, -0.57, 323.76), "hi": f(57.2, 62.25, 326.34), "n": 114, "runs": [[0, 114]], "sheets": [], "t": 1, **more}     # noqa: E731
    blocks = [b("b_1_2", 1138, {}), b("b_3_2e", 1140, {"runs": [[0, 45], [45, 69]], "sheets": [[128, 144]]})]
    trees = [b("summer_1_2", 1138, {}), b("summer_1_3g", 1137, {"t": 7})]
    tiles = {"0": {"343_-2": 2, "343_-1": 0, "343_0": 3, "343_1e": 1, "343_2e": 1, "9_4": 2}}
    w = {"blocks": blocks, "trees": {"summer": trees, "bare": []}, "plan": {"u0": 1.5, "tiles": tiles}}
    light_files.index(tmp_path, {"world": w, "area": "x"})
    read = lambda n: json.loads(zlib.decompress((tmp_path / n).read_bytes()))      # noqa: E731
    q = read("index.json.z")["world"]
    assert q["apart"] == {"summer": 2} and q["trees"] == {"summer": [], "bare": []} and "runs" not in read("trees_summer.json.z")
    assert light_files.rows(q["blocks"]) == blocks and light_files.rows(read("trees_summer.json.z")) == trees
    assert q["plan"]["strips"]["0"][0] == [343, -2, "", "203"] and list(light_files.unstrips(q["plan"]["strips"]["0"]).items()) == list(tiles["0"].items())
    b16 = np.array([[[0, 256], [511, 65535]], [[255, 255], [1000, 1001]]], "<u2")
    lo, hi = light_files.reach(b16)[..., 0].astype(int) * 256, light_files.reach(b16)[..., 1].astype(int) * 256 + 255
    assert (lo <= b16[..., 0]).all() and (hi >= b16[..., 1]).all() and (hi - b16[..., 1] < 256).all()
    blocks[0]["lo"][0] = 55.521
    light_files.index(tmp_path, {"world": w})
    assert read("index.json.z")["world"]["blocks"] == blocks
