"""What a large area needs besides (v2/three/city.py, crew.py; spec three-viewer.md rule 15)."""
import os
import shutil
import sys
import zlib
from pathlib import Path
from types import SimpleNamespace

import numpy as np
import pytest

from v2.layers.common import CLASS, unpack_bin
from v2.three import bake, city, crew, paints, world


def test_grouped_is_a_search_for_each_value():
    rng = np.random.default_rng(1)
    for key in (rng.integers(-3, 4, 200), rng.integers(-2, 3, (300, 2))):
        got = list(world.grouped(key))
        want = np.unique(key, axis=0)
        assert len(got) == len(want)
        for (k, rows), w in zip(got, want):
            assert np.array_equal(k, w)
            assert np.array_equal(rows, np.flatnonzero((key.reshape(len(key), -1) == w).all(1)))
    assert list(world.grouped(np.zeros((0, 2)))) == []


def test_pages_hold_the_grid(tmp_path):
    a = np.random.default_rng(2).integers(0, 65536, (70, 41)).astype("<u2")
    assert city.pages(tmp_path, a, side=8) == 8
    for stride in (1, 2, 4):
        want = a[::stride, ::stride]
        got = np.zeros_like(want)
        for y in range(0, want.shape[0], 8):
            for x in range(0, want.shape[1], 8):
                h, w = min(8, want.shape[0] - y), min(8, want.shape[1] - x)
                got[y:y + h, x:x + w] = unpack_bin((tmp_path / f"{stride}_{x}_{y}.bin").read_bytes(), (h, w), "<u2")
        assert np.array_equal(got, want)
    assert not (tmp_path / "8_0_0.bin").exists()


def test_boxes_know_what_a_mesh_over_them_reaches():
    q = np.zeros((40, 70), "<u2")
    q[31, 5], q[32, 40] = 9, 7
    b = city.boxes(q)
    assert b.shape == (2, 3, 2)
    assert b[0, 0, 1] == 9 and b[1, 0, 1] == 9                       # the row before a box is read by it too
    assert b[0, 1, 1] == 7 and b[1, 1, 1] == 7 and b[0, 2, 1] == 0


def test_a_window_keeps_its_number(tmp_path):
    win = np.zeros((5, 8), np.float32)
    win[:, 5] = 1
    win[:, 0] = [10, 300, 20, -5, 0]
    win[4, 5] = 0                                                    # a row that only keeps the count
    got = city.window_pages(tmp_path, win)
    rows = {n: np.frombuffer(zlib.decompress((tmp_path / f"{n}.bin").read_bytes()), "<f4").reshape(-1, 9) for n in got["pages"]}
    assert {n: r[:, 8].tolist() for n, r in rows.items()} == {"-1_0": [3], "0_0": [0, 2], "1_0": [1]}


def tri(size, cls, mat=0):
    v = np.zeros(3, bake.VERTEX)
    v["pos"] = [[0, 0, 0], [size, 0, 0], [0, size, 0]]
    v["meta"][:, 2], v["col"][:, 3], v["uv"] = CLASS[cls], mat, 7
    return v


def test_from_afar_a_block_is_its_large_faces(tmp_path):
    v = np.concatenate([tri(4, "roof", 1), tri(1, "roof"), tri(4, "window"), tri(1.5, "deck")])
    bake.write_deflated(tmp_path / "b_1_1.v", v)
    rec = {"f": "b_1_1", "o": [600.0, 1100.0], "n": len(v)}
    [got] = city.far_blocks(tmp_path, [rec], 1)
    assert got["o"] == [512.0, 1024.0] and got["n"] == 6 and got["sheets"] == [] and got["runs"] == [[0, 6]]
    t = np.frombuffer(zlib.decompress((tmp_path / f"{got['f']}.v").read_bytes()), bake.VERTEX)
    assert (t["col"][:, 3] == 0).all()                               # no picture is asked for
    assert t["pos"][0].tolist() == [88, 76, 0]
    assert got["lo"] == [88, 76, 0] and got["hi"] == [92, 80, 0]


def test_one_ball_stands_for_a_tree():
    from v2.three.trees import TUFT
    g = {"tree": np.array([0, 0, 2]), "C": np.array([[0., 0, 10], [4, 0, 12], [50, 50, 5]]), "r": np.array([1., 1, 2]), "b": np.array([1., 1, 3]), "kind": np.array([1, 2, 0])}

    def tufts(g):
        v = np.zeros(3, TUFT)
        v["light"] = [[0, 0, 0, 1], [90, 100, 80, 2], [10, 20, 30, 0]]
        return v
    v, C = city.crowns(g, tufts)
    assert C.tolist() == [[2, 0, 11], [50, 50, 5]]
    assert v["b"].tolist() == [2, 3] and v["light"][:, 3].tolist() == [0, 0]
    assert abs(int(v["light"][0, 1]) - 100) <= 1                     # the dark inside is not what is seen
    assert v["id"][:, 0].tolist() == [1, 3]


def test_the_pace_stops_a_run_that_would_be_late(monkeypatch):
    now = [1000.0]
    monkeypatch.setenv("V2_STOP_AT", "2000")
    p = crew.Pace("x", 100, clock=lambda: now[0])
    now[0] = 1010
    assert p.at(2) is None                                           # too early to say
    assert p.at(10) == pytest.approx(90)
    now[0] = 1200
    with pytest.raises(SystemExit):
        p.at(10)
    now[0] = 1050
    with pytest.raises(SystemExit):
        late(now)
    monkeypatch.setenv("V2_STOP_AT", "0")
    assert crew.Pace("z", 10, clock=lambda: now[0]).at(1) == 0


def late(now):
    p = crew.Pace("y", 100, leave=0.6, clock=lambda: now[0])
    now[0] += 60
    p.at(10)


def test_a_city_is_parted_by_whole_squares():
    rng = np.random.default_rng(3)
    mid = rng.random((400, 2)) * 5000
    bld = np.repeat(np.arange(400), 5)
    at = mid[bld]
    p = paints.parted(at, bld, 400.0, 8)
    assert set(p) == set(range(8)) and np.bincount(p).min() > 120
    for sq in np.unique(np.floor(at / 400), axis=0):
        assert len(set(p[(np.floor(at / 400) == sq).all(1)])) == 1


def test_parts_are_joined_under_one_numbering():
    from v2.three.paint_parts import joined
    a = {"own": {0: 1, 1: 2}, "leaves": {1: .5}, "P": np.zeros((3, 3, 3)), "P_plane": np.array([0, 1, 1]), "size": np.array([4, 5]), "plane": np.array([1, 0, 1]),
         "bld": np.array([7, 7, 7]), "upright": np.array([True, False, True]), "nrm": np.eye(3)[:2]}
    b = {**a, "own": {1: 9}, "leaves": None}
    d = joined([a, b])
    assert d["own"] == {0: 1, 1: 2, 3: 9} and d["leaves"] == {1: .5}
    assert d["P_plane"].tolist() == [0, 1, 1, 2, 3, 3] and d["plane"].tolist() == [1, 0, 1, 3, 2, 3] and len(d["nrm"]) == 4


def test_what_is_rented_ends_within_the_cap():
    from v2.three import rented
    r = rented.request("a" * 64, "b" * 64, 7, 10, now=1_000_000_000)
    assert r["stopAt"] == "2001-09-09T08:46:40Z" and r["restarts"] == {"policy": "NEVER", "terminateOnExit": True}
    assert int(r["env"]["DEADLINE"]) == 1_000_000_000 + 7 * 3600 - 120 and "timeout" in r["cmd"][0]
    assert r["env"]["RENDER_CONFIG"].startswith("{{ RUNPOD_SECRET_")                # the bucket's key itself is never in the request
    compile(r["env"]["BOOT"], "boot", "exec")
    with pytest.raises(ValueError):
        rented.request("a" * 64, "b" * 64, 8, 10)
    with pytest.raises(ValueError):
        rented.request("../x", "b" * 64, 1, 10)


def test_a_far_block_of_trees_has_its_empty_mesh_too(tmp_path):
    from v2.three.trees import TUFT
    g = {"tree": np.array([0]), "C": np.array([[600., 100, 10]]), "r": np.array([2.]), "b": np.array([3.]), "kind": np.array([0])}
    [r] = city.far_trees(tmp_path, "summer", g, lambda g: np.zeros(1, TUFT))
    assert r["f"] == "far-summer_1_0" and r["n"] == 0 and r["t"] == 1
    assert zlib.decompress((tmp_path / "far-summer_1_0.v").read_bytes()) == b""


def test_from_afar_a_front_has_its_windows_colour():
    wall, win, back = tri(4, "building", 1), tri(2, "window"), tri(4, "building")
    for v, c in ((wall, 200), (win, 100), (back, 50)):
        v["col"][:, :3] = c
        v["ext"][:, 0] = 7
    back["pos"][:, 2] += 9                                           # another plane of the same building
    got = city.simple(np.concatenate([wall, win, back])).reshape(-1, 3)
    assert got["col"][:, 0, 0].tolist() == [175, 50]                 # a quarter of the wall is window


def test_a_leafless_tree_stays_a_stroke():
    from v2.layers import tree_forms
    one = np.ones(2)
    wood = (one * 5, one * 6, one * 200, one * 210, np.array([True, False]), one * 20, one * 4, one * 8, np.zeros(2, int), np.arange(2))
    v, C = city.bare_trees(wood)
    assert C.tolist() == [[5, 6, 210]] and v["b"][0] == 10 and v["r"][0] <= 1
    assert v["dark"][0, 3] == city.WOOD_K and v["light"][0, :3].sum() > 0 and tree_forms


class Bucket:
    """As much of a bucket as the run asks of it."""

    def __init__(self):
        self.held = {}

    def put_object(self, Bucket, Key, Body, IfNoneMatch=None):
        self.held[Key] = Body if isinstance(Body, bytes) else Body.read()

    def get_object(self, Bucket, Key):
        import io
        return {"Body": io.BytesIO(self.held[Key])}

    def upload_file(self, path, Bucket, Key):
        with open(path, "rb") as f:
            self.held[Key] = f.read()


@pytest.mark.parametrize("fails", [False, True])
def test_a_rented_run_sends_what_it_made_and_what_is_left_of_a_failed_one(tmp_path, monkeypatch, fails):
    import json
    import subprocess
    from v2.build import archive, city_worker
    from v2.three import rented
    b, home = Bucket(), tmp_path / "city" / "three"
    (home / "parts" / "b-1").mkdir(parents=True)
    (home / "parts" / "b-1" / "x.v").write_bytes(b"block")
    (home / "w").mkdir()
    (home / "w" / "index.json").write_text("{}")
    (home / "current.json").write_text(json.dumps({"folder": "w"}))
    monkeypatch.setattr(rented, "WORK", tmp_path)
    monkeypatch.setattr(rented, "v2_data", lambda: tmp_path)
    monkeypatch.setattr(archive, "client_for", lambda url: b)
    monkeypatch.setattr(city_worker, "restore", lambda *a: None)

    def making(cmd, stdout, stderr, check):
        stdout.write(b"at work")
        if fails:
            raise subprocess.CalledProcessError(1, cmd)
    monkeypatch.setattr(rented.subprocess, "run", making)
    for k, v in {"R2_ENDPOINT": "x", "R2_PRIVATE_BUCKET": "b", "RUNPOD_POD_ID": "pod", "CITY_INPUTS": "k", "V2_STOP_AT": "9e12"}.items():
        monkeypatch.setenv(k, v)
    at = rented.PREFIX + "/runs/pod/"
    if fails:
        with pytest.raises(subprocess.CalledProcessError):
            rented.run()
    else:
        rented.run()
    told = json.loads(b.held[at + "progress.json"])
    assert told["phase"] == ("failed" if fails else "done") and "at work" in told["log"] and b.held[at + "run.log"] == b"at work"
    assert (at + "parts.tar" in b.held) == fails and (at + "world/complete.json" in b.held) != fails


def _dies_once(job):
    folder, i = job
    if i == 5 and not (folder / "died").exists():
        (folder / "died").touch()
        os._exit(9)
    return i


@pytest.mark.skipif(sys.platform != "linux", reason="forked workers")
def test_the_work_goes_on_when_a_worker_is_ended(tmp_path, monkeypatch):
    monkeypatch.setattr(crew, "SHARED", True)
    said = []
    assert list(crew.lasting(_dies_once, [(tmp_path, i) for i in range(20)], 4, 2, said.append)) == list(range(20))
    assert len(said) == 1 and said[0].endswith("on with 2")


def test_half_as_many_go_on_from_the_first_not_handed_back(monkeypatch):
    from concurrent.futures.process import BrokenProcessPool
    asked = []

    def pool(fn, jobs, workers, chunk):
        asked.append((list(jobs), workers))
        for j in jobs:
            if j == 3 and workers > 2:
                raise BrokenProcessPool
            yield fn(j)
    monkeypatch.setattr(crew, "together", pool)
    assert list(crew.lasting(lambda j: j * 10, list(range(6)), 8, log=lambda *_: None)) == [0, 10, 20, 30, 40, 50]
    assert asked == [([0, 1, 2, 3, 4, 5], 8), ([3, 4, 5], 4), ([3, 4, 5], 2)]


def test_a_later_run_takes_up_what_a_failed_one_kept(tmp_path, monkeypatch):
    from v2.three import rented
    monkeypatch.setattr(rented, "WORK", tmp_path)
    monkeypatch.setattr(rented, "v2_data", lambda: tmp_path)
    block = tmp_path / "city" / "three" / "parts" / "b-1" / "b_0_0.json"
    block.parent.mkdir(parents=True)
    block.write_text("[]")
    (tmp_path / "city" / "three" / "parts" / "x-1").mkdir()
    held = {}
    s3 = SimpleNamespace(upload_file=lambda f, b, k: held.update({k: Path(f).read_bytes()}), download_file=lambda b, k, f: Path(f).write_bytes(held[k]))
    monkeypatch.setenv("V2_STOP_AT", "9999999999")
    rented.keep(s3, "bucket", rented.PREFIX + "/runs/podpodpod", {})
    shutil.rmtree(tmp_path / "city")
    assert rented.take_up(s3, "bucket", "podpodpod") == ["b-1"]
    assert block.read_text() == "[]"
    assert rented.request("a" * 64, "b" * 64, 7, 10, kept="podpodpod")["env"]["KEPT"] == "podpodpod"


def test_what_every_tile_reads_is_made_before_the_split():
    """Each thing the ground's drawing makes once and keeps is named in Plan.ready()."""
    import inspect
    import re
    from functools import cached_property
    from v2.layers.render import Renderer
    from v2.three.plan import Plan
    once = {n for c in Plan.__mro__ for n, v in vars(c).items() if isinstance(v, cached_property)}
    uses = lambda f: set(re.findall(r"self\.(\w+)", inspect.getsource(f)))                     # noqa: E731
    seen, todo = set(), {"ground", "relief", "water", "transport", "town_at", "rock_at"}
    while todo:
        n = todo.pop()
        seen.add(n)
        v = getattr(Plan, n, None)
        if callable(v) and not isinstance(v, cached_property):
            todo |= {u for u in uses(v) if hasattr(Plan, u)} - seen
    assert {"town_soft", "water_inner", "_centre_lines"} <= seen & once
    made, todo = set(), uses(Plan.ready) & once                 # (what those need is made with them)
    while todo:
        n = todo.pop()
        made.add(n)
        v = next(vars(c)[n] for c in Plan.__mro__ if n in vars(c))
        todo |= (uses(v.func) & once) - made
    assert (seen & once) - made == set()
