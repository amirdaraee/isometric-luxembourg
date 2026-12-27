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
