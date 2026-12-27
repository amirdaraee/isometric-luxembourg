"""Private model import (specs/obj.md), using only synthetic triangles."""

import numpy as np
import pytest
import shapely
from v2.bakeoff.obj import source, scene


def test_index_random_access_including_last_record(tmp_path):
    path = tmp_path / "model.obj"
    index = tmp_path / "idx"
    record = b"\nusemtl tex1\n# vertices\nv 6371000 0 0\nv 6371000 1 0\nv 6371000 1 1\n# texture\nvt 0 0\nvt 1 0\nvt 1 1\n# faces\nf 7/7/7 8/8/8 9/9/9\n"
    path.write_bytes(b"mtllib model.mtl" + record + record.replace(b"6371000 0 0", b"0 6371000 0"))
    source.index(path, index)
    assert list(source.parts(path, index, 0, 0, 30)) == [record]
    assert len(list(source.parts(path, index, 90, 0, 30))) == 1
    name, points, uv, faces = source.mesh(record)
    assert name == "tex1" and points.shape == (3, 3) and uv.shape == (3, 2)
    assert faces.tolist() == [[0, 1, 2]]
    with pytest.raises(ValueError):
        source.mesh(record.replace(b"8/8", b"8/7"))
    path.write_bytes(record)
    with pytest.raises(ValueError, match="Reindex"):
        list(source.parts(path, index, 0, 0, 30))


def test_roof_contour_preserves_courtyard_and_outward_normals():
    mask = np.ones((64, 64), bool)
    mask[16:48, 16:48] = False
    (block,) = scene.polygons(mask, [120, 140])
    assert len(block.interiors) == 1 and block.is_valid
    assert shapely.is_ccw(block.exterior) and not shapely.is_ccw(block.interiors[0])
    assert block.bounds == (120, 140, 136, 156)


def test_paint_bands_require_a_sustained_change_and_valid_coverage():
    from v2.bakeoff.obj.preview import bands

    im = np.full((32, 256, 3), 205, dtype="u1")
    assert bands(im) == []
    im[:, 128:] = [190, 100, 65]
    left, right = bands(im)
    assert left[0] == 0 and right[0] == 8 and left[1] != right[1]
    im[:, 120:136] = 0
    assert bands(im) == []


def test_private_delivery_random_access_and_full_restore(tmp_path):
    import io
    import gzip
    import json
    from v2.bakeoff.obj.delivery import Delivery, read_entry
    from v2.build.archive import download
    from v2.build.tests.test_archive import Bucket

    class Ranges(Bucket):
        def get_object(self, *, Key, Bucket, Range=None):
            data = self[Key]
            if Range:
                a, b = map(int, Range.split("=")[1].split("-"))
                data = data[a : b + 1]
            return {"Body": io.BytesIO(data)}

    s = Ranges()
    release = tmp_path / "release"
    layer = release / "ground"
    layer.mkdir(parents=True)
    (layer / "a").write_bytes(b"example")
    (layer / ("x" * 130)).write_bytes(b"z" * 1792)
    (release / "index.json").write_text("{}")
    archive = Delivery(s, "bucket", "run", limit=8192)
    from v2.bakeoff.obj.delivery import restore_layers

    (layer / "index.json").write_text("{}")
    archive.put("inputs.json", io.BytesIO(b"{}"))
    archive.add(layer, "ground")
    with pytest.raises(ValueError, match="different inputs"):
        restore_layers(s, "bucket", "run", tmp_path / "fresh", {"changed": True}, "ground")
    assert restore_layers(s, "bucket", "run", tmp_path / "fresh", {}, "ground") == {"layer_ground"}
    assert (tmp_path / "fresh/layer_ground.part/tiles/a").read_bytes() == b"example"
    assert "run/complete.json" not in s and "run/checkpoints/ground.json" in s
    from v2.bakeoff.obj.view import directory

    archive.prepare(release)
    assert "run/complete.json" not in s
    archive.finish(release)
    index = directory(s, "bucket", "run")
    entries = gzip.decompress(s["run/files.jsonl.gz"]).splitlines()
    assert len(entries) == 4
    download(s, "bucket", "run", tmp_path / "restored")
    for entry in entries:
        name, *location = json.loads(entry)
        assert index[name] == tuple(location)
        assert read_entry(s, "bucket", "run", location) == (release / name).read_bytes()
        assert (tmp_path / "restored" / name).read_bytes() == (release / name).read_bytes()


def test_canopy_requires_texture_relief_and_tree_evidence():
    j, i = np.mgrid[3:17, 3:17]
    slope = np.add.outer(np.arange(20), np.arange(20)).astype("f4")
    foliage = np.random.default_rng(42).normal(size=(20, 20))
    dark = [55, 66, 75]
    assert scene.canopy(foliage, j, i, dark, 2)
    assert not scene.canopy(slope, j, i, dark, 2)
    assert not scene.canopy(foliage, j, i, dark, 0)
    assert not scene.canopy(foliage, j, i, [145, 145, 145], 3)
    assert not scene.canopy(foliage, j, i, [116, 117, 88], 1)


def test_patch_restores_complete_tiles_and_rejects_bad_bytes(tmp_path):
    import json
    from types import SimpleNamespace
    from v2.bakeoff.obj.patches import save, restore_batch
    from v2.build.tests.test_archive import Bucket
    from v2.layers.tiles import _sums, _render_one

    name, layer = "15_23", "layer_ground"
    receipts = tmp_path / "layer_ground.receipts"
    folder = tmp_path / "layer_ground.part/tiles/0"
    receipts.mkdir()
    folder.mkdir(parents=True)
    (folder / (name + ".g.bin")).write_bytes(b"test data")
    (receipts / name).write_text(json.dumps({"depth": 45, "files": _sums(folder, name)}))
    storage = Bucket()
    save(storage, "bucket", "run", tmp_path, layer, [name])
    key = next(k for k in storage if k.endswith(".tar"))
    record = json.loads(storage[key[:-4] + ".json"])
    target = tmp_path / "restored"
    restore_batch(storage, "bucket", key, record, target, layer)
    assert _render_one((None, SimpleNamespace(name=name), target / "layer_ground.part/tiles/0", 90)) == (name, 45)
    storage[key] = b"corrupt"
    with pytest.raises(ValueError, match="Damaged patch"):
        restore_batch(storage, "bucket", key, record, target, layer)
