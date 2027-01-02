"""What makes a world quick to open (three-viewer.md rule 17)."""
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
