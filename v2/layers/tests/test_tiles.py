"""Drawing a tile set in several processes (tiles.py run_tiles)."""
from types import SimpleNamespace

import numpy as np
import pytest

from v2.layers import tiles as T


class Job:
    """Stands in for a layer: a tile's number is read from the scene; tiles left of the middle hold nothing."""

    def __call__(self, R, tile):
        if tile.tx < 3:
            return None
        v = R["scene"] + tile.tx + 100 * tile.ty
        return lambda folder, tile, q: v


@pytest.fixture
def loads(monkeypatch):
    seen = []

    def init(scene, ground, transport, omit):
        seen.append(scene)
        T._R = {"scene": 1000}
    monkeypatch.setattr(T, "_init", init)
    return seen


TILES = [SimpleNamespace(tx=x, ty=y, name=f"{x}_{y}") for y in range(4) for x in range(7)]
WANT = {t.name: 1000 + t.tx + 100 * t.ty for t in TILES if t.tx >= 3}


def test_workers_forked_from_a_loaded_scene_draw_what_one_process_draws(tmp_path, loads):
    one = T.run_tiles("s", None, None, TILES, Job(), tmp_path / "0", workers=1)
    many = T.run_tiles("s", None, None, TILES, Job(), tmp_path / "1", workers=2, share=True)
    assert one == many == WANT
    assert list(one) == list(many) == [t.name for t in TILES if t.tx >= 3]     # the order of the tiles, for the index
    assert loads == ["s", "s"]                                                 # once a run: no worker loads its own
    assert T._R is None                                                        # and the scene is let go of afterwards


def test_an_area_that_holds_nothing_gives_no_tiles(tmp_path, loads):
    left = [t for t in TILES if t.tx < 3]
    assert T.run_tiles("s", None, None, left, Job(), tmp_path / "0", workers=2, share=True) == {}
    assert T.run_tiles("s", None, None, [], Job(), tmp_path / "1", workers=2, share=True) == {}


def test_a_failing_tile_stops_the_run(tmp_path, monkeypatch):
    monkeypatch.setattr(T, "_init", lambda *a: setattr(T, "_R", {}))
    with pytest.raises(KeyError):
        T.run_tiles("s", None, None, TILES, Job(), tmp_path / "0", workers=2, share=True)
    assert T._R is None


def test_the_zoom_levels_are_the_same_from_one_process_and_from_several(tmp_path):
    from v2.layers.common import TILE, write_tile
    names = [f"{x}_{y}" for x in range(5) for y in range(5) if (x, y) != (4, 4)]
    made = []
    for workers in (1, 2):
        f = tmp_path / str(workers)
        (f / "0").mkdir(parents=True)
        rng = np.random.default_rng(1)
        idx0 = {}
        for n in names:
            depth = np.where(rng.random((TILE, TILE)) < 0.8, 50 + rng.random((TILE, TILE)), np.inf)
            normal = np.zeros((TILE, TILE, 3))
            normal[..., 2] = 1
            idx0[n] = write_tile(f / "0", n, rgb=rng.integers(0, 255, (TILE, TILE, 3), np.uint8), depth=depth, normal=normal,
                                 k=rng.integers(1, 9, (TILE, TILE), np.uint8))
        idx = T.pyramid(f, idx0, 3, lossless=True, workers=workers)
        made.append((idx, {str(p.relative_to(f)): p.read_bytes() for p in sorted(f.rglob("*.*"))}))
    assert made[0] == made[1]
    assert [len(made[0][0][z]) for z in range(4)] == [24, 8, 3, 1]          # the missing corner was its parent's only tile


def test_remote_resume_checks_each_channel_and_empty_tile(tmp_path, loads):
    folder = tmp_path / "key.part/tiles/0"
    calls = []

    def job(renderer, tile):
        calls.append(tile.name)
        if tile.tx == 0:
            return None

        def write(folder, tile, q):
            (folder / f"{tile.name}.g.bin").write_bytes(b"geometry")
            return 5
        return write

    def draw():
        return T.run_tiles("s", None, None, TILES[:3], job, folder, workers=1)

    assert draw() == {"1_0": 5, "2_0": 5}
    calls.clear()
    (folder / "1_0.g.bin").write_bytes(b"corrupt")
    assert draw() == {"1_0": 5, "2_0": 5}
    assert calls == ["1_0"]
    assert (folder / "1_0.g.bin").read_bytes() == b"geometry"


def test_shadow_pages_preserve_channels_and_edges(tmp_path):
    from v2.layers.stages import shadow_pages
    from v2.layers.common import unpack_bin
    a = np.arange(11 * 7 * 4, dtype=np.uint8).reshape(11, 7, 4)
    b = 255 - a
    shadow_pages(tmp_path, a, b, side=2)
    for stride in (1, 2):
        for name, grid in (("a", a), ("b", b)):
            for y in range(0, 11, 2 * stride):
                for x in range(0, 7, 2 * stride):
                    want = grid[y:y + 2 * stride:stride, x:x + 2 * stride:stride]
                    data = (tmp_path / f"{stride}_{x // stride}_{y // stride}_{name}.bin").read_bytes()
                    np.testing.assert_array_equal(unpack_bin(data, want.shape, np.uint8), want)


def test_window_pages_use_map_pixels_and_preserve_light_seed(tmp_path):
    import zlib
    from v2.layers.stages import window_pages
    from v2.layers.common import project_local, LINE
    win = np.array([[7210, 10110, 300, 1, 0, 2, 1, 0], [7220, 10120, 302, 1, 0, 2, 2, 0]], "f4")
    grid = window_pages(tmp_path, win)
    x, y, _ = project_local(7210.5, 10110, 301)
    name = f"{int(x // LINE // grid['side'])}_{int(y // LINE // grid['side'])}"
    assert grid["pages"] == [name]
    rows = np.frombuffer(zlib.decompress((tmp_path / f"{name}.bin").read_bytes()), "<f4").reshape(-1, 9)
    np.testing.assert_array_equal(rows[:, :8], win)
    np.testing.assert_array_equal(rows[:, 8], [0, 1])
