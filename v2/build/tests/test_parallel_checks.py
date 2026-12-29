"""Private validation and geometry regressions, specs/checks.md and specs/away.md."""
import hashlib
import json

import numpy as np
import pytest

from v2.build.archive import upload
from v2.build.archive_index import write_index
from v2.build.geometry_replay import ImportedBuildings, mismatch
from v2.build.parallel_checks import reduce_checks, select, run
from v2.build.tests.test_archive import Bucket
from v2.build.validation_worker import restore_release
from v2.checks.g1_checks import sample_tiles
from v2.layers.common import COLOUR_LAYERS, TILE, Tile, write_tile


def test_private_subset_checks_archive_and_does_not_read_other_parts(tmp_path):
    root, dest = tmp_path/"src", tmp_path/"dest"
    (root/"buffers/0").mkdir(parents=True)
    (root/"index.json").write_text('{"area":"commune"}')
    (root/"buffers/0/a").write_bytes(b"geometry")
    (root/"unused").write_bytes(b"skip")
    s = Bucket()
    manifest = upload(s, "bucket", "run/candidate", root, limit=1)
    write_index(root, tmp_path/"index.gz", 1)
    raw = (tmp_path/"index.gz").read_bytes()
    s["run/index.jsonl.gz"] = raw
    del s["run/candidate/000001.tar"]
    restore_release(s, "bucket", "run", dest, hashlib.sha256(raw).hexdigest(), manifest)
    assert (dest/"buffers/0/a").read_bytes() == b"geometry"
    assert not (dest/"unused").exists()
    with pytest.raises(ValueError, match="Digest"):
        restore_release(s, "bucket", "run", dest, "bad", manifest)


def test_same_sample_as_serial(tmp_path):
    rng = np.random.default_rng(42)
    idx = {}
    for i in range(5):
        d = np.full((TILE, TILE), np.inf)
        d[:i+1] = 4
        name = f"{i}_1"
        idx[name] = write_tile(tmp_path/"buffers/0", name, depth=d, normal=np.zeros(d.shape+(3,)),
                               k=rng.integers(0, i+2, d.shape, dtype=np.uint8))
    (tmp_path/"index.json").write_text(json.dumps({"layers":{"buffers":{"tiles":{"0":idx}}}}))
    assert select(tmp_path, 3, 2) == sample_tiles(tmp_path, 3)


def test_reduction_cannot_skip_a_layer_or_mix_samples():
    rows = [dict(layer=l, names=["1_2"], compared=6, geometry=[], different=[], colour=0)
            for l in COLOUR_LAYERS]
    with pytest.raises(ValueError):
        reduce_checks(["1_2"], rows[:-1])
    with pytest.raises(ValueError):
        reduce_checks(["3_4"], rows)
    assert run(None, ["1_2"], 1, lambda _: pytest.fail(), completed=rows)["passed"]
    rows[1]["geometry"] = ["1_2"]
    assert not reduce_checks(["1_2"], rows)["passed"]


def test_imported_geometry_uses_city_ids_and_preserves_apron(monkeypatch):
    tile = Tile(1, 2)
    a = np.ones((TILE, TILE))
    saved = dict(depth=a*44, ids=a.astype(np.uint32)*1234, normal=np.zeros(a.shape+(3,)), k=a)
    monkeypatch.setattr("v2.build.geometry_replay.load", lambda *args: saved)
    result = ImportedBuildings(None, None).layer("buildings", tile)
    assert np.isinf(result.depth[0, 0])
    assert np.all(tile.crop(result.ids) == 1234)
    buffer = dict(k=a*(1+COLOUR_LAYERS.index("buildings")), depth=tile.crop(result.depth))
    assert mismatch({"buildings":saved}, buffer) == 0
    buffer["depth"][0, 0] += .02
    assert mismatch({"buildings":saved}, buffer) == 1
    del saved["ids"]
    with pytest.raises(ValueError):
        ImportedBuildings(None, None).layer("buildings", tile)


def test_saved_surfaces_preserve_ties_and_reject_missing_wall_ids():
    from types import SimpleNamespace
    from v2.build.geometry_replay import SavedSurfaces
    from v2.layers.render import empty
    from v2.layers.common import CLASS
    tile = Tile(1, 2, apron=0)
    walls = empty(tile)
    r = SimpleNamespace(hf=None, layer=lambda name, t: walls)
    depth = np.full((TILE, TILE), 30.)
    old = dict(depth=depth, k=np.ones_like(depth), ids=np.ones_like(depth, dtype=np.uint32))
    old["k"][0, 0] = 1+COLOUR_LAYERS.index("buildings")
    relief = dict(k=np.full_like(depth, 3), depth=depth, normal=walls.normal)
    replay = SavedSurfaces(r, {"relief":relief}, old)
    with pytest.raises(ValueError, match="wall IDs"):
        replay.layer("relief", tile)
    walls.ids[0, 0] = (23 << 8) | CLASS["wall"]
    result = replay.layer("relief", tile)
    assert result.ids[0, 0] == walls.ids[0, 0]
    assert np.isinf(result.depth[0, 1])


def test_shared_fields_exclude_private_inputs_and_tile_caches():
    from types import SimpleNamespace
    from v2.build.parallel_checks import _shared_terrain
    from v2.layers.raster import HeightField
    arr = np.ones((3, 3))
    scene = SimpleNamespace(terrain={"mnt": arr}, graph={"edges": []})
    renderer = SimpleNamespace(scene=scene, hf=HeightField(arr, 0, 0, 1),
                               water_grid=arr > 2, _tcache={"a": 1}, decks=arr.copy())
    terrain, fields = _shared_terrain(renderer)
    assert set(fields) == {"hf", "water_grid"}
    assert renderer.decks.flags.writeable
    for data in (terrain["mnt"], fields["water_grid"], fields["hf"].z, fields["hf"].gx, fields["hf"].gy):
        with pytest.raises(ValueError):
            data[0, 0] = 2


def test_transport_replay_only_reopens_changed_depth_ties():
    from types import SimpleNamespace
    from v2.build.geometry_replay import SavedSurfaces
    from v2.layers.render import empty
    tile = Tile(1, 2, apron=0)
    depth = np.full((TILE, TILE), 30.)
    old = dict(depth=depth, k=np.ones_like(depth))
    old["k"][1] = COLOUR_LAYERS.index("transport")+1
    changed = np.zeros_like(depth, dtype=bool)
    changed[:, 0] = True
    road = dict(k=old["k"], depth=depth, normal=empty(tile).normal, ids=np.zeros_like(depth))
    replay = SavedSurfaces(SimpleNamespace(hf=None), {"transport":road, "ground":road}, old,
                           replaced="transport", changed=changed)
    assert np.isfinite(replay.layer("transport", tile).depth[:2, :2]).tolist() == [[True, False], [True, True]]
    assert np.isfinite(replay.layer("ground", tile).depth[:2, :2]).tolist() == [[True, True], [True, False]]


def test_corrected_front_only_fetches_present_sample_files():
    from v2.build.front_checks import sample_files
    layers = {l: dict(files=["g.bin", "c.webp"], tiles={"0": {"9_1": 0}}) for l in COLOUR_LAYERS}
    layers["buildings"]["tiles"]["0"]["2_4"] = 0
    assert list(sample_files({"layers": layers}, ["2_4", "3_4"])) == [
        "buildings/0/2_4.g.bin", "buildings/0/2_4.c.webp"]
