"""Private release range access, specs/away.md."""

import io
import pytest

from v2.build.archive import upload
from v2.build.archive_index import write_index
from v2.build.private_view import Archive
from v2.build.tests.test_archive import Bucket


class Ranges(Bucket):
    def get_object(self, Bucket, Key, Range=None):
        if not Range:
            return super().get_object(Bucket=Bucket, Key=Key)
        start, end = map(int, Range.split("=")[1].split("-"))
        return {"Body": io.BytesIO(self[Key][start : end + 1])}


def test_range_across_batches_pax_and_corruption(tmp_path):
    root = tmp_path / "release"
    root.mkdir()
    files = {"index.json": b"{}", "empty.bin": b"", "x" * 140 + ".bin": b"1234" * 300, "é.webp": b"tile"}
    for k, v in files.items():
        (root / k).write_bytes(v)
    index = tmp_path / "index.gz"
    assert write_index(root, index, 2250) == 4
    s = Ranges()
    upload(s, "b", "test", root, 2250)
    with index.open("rb") as f:
        a = Archive(s, "b", "test", f, limit=20)
    for k, v in files.items():
        assert a.get(k) == v
        assert a.size <= 20
    key = "x" * 140 + ".bin"
    part = f"test/{a.files[key][0]:06d}.tar"
    s[part] = b"bad"
    with pytest.raises(ValueError):
        a.get(key)
    with pytest.raises(KeyError):
        a.get("../private")


def test_geometry_preview_requires_complete_verified_channels(tmp_path):
    import hashlib
    import json
    from v2.build.private_view import GeometryPreview
    def digest(raw):
        return hashlib.sha256(raw).hexdigest()
    def index(depth):
        return json.dumps({"layers": {"buffers": {"tiles": {"0": {"1_2": depth}}}}}).encode()
    base = {"index.json": index(1), "trees": b"unchanged"}
    hashes = {"index.json": digest(index(2))}
    (tmp_path/"index.json").write_bytes(index(2))
    def preview():
        manifest = json.dumps(dict(base=digest(base["index.json"]), sha256=hashes)).encode()
        (tmp_path/"overlay.json").write_bytes(manifest)
        return GeometryPreview(base, tmp_path, digest(manifest))
    with pytest.raises(ValueError, match="Partial"):
        preview()
    for channel in "gikh":
        name = f"buffers/0/1_2.{channel}.bin"
        path = tmp_path/name
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_bytes(channel.encode())
        hashes[name] = digest(channel.encode())
    viewer = preview()
    assert viewer.get("trees") == b"unchanged"
    assert viewer.get(name) == b"h"
    path.write_bytes(b"bad")
    with pytest.raises(ValueError, match="Corrupt"):
        viewer.get(name)
    hashes["../other"] = digest(b"other")
    with pytest.raises(ValueError, match="Unexpected"):
        preview()


@pytest.mark.parametrize("surface", ["transport", "buildings", "structures"])
def test_surface_preview_pairs_verified_zoom_files_and_hides_removed_tiles(tmp_path, surface):
    import hashlib
    import json
    from types import SimpleNamespace
    from v2.build.private_view import ArchitecturePreview, StructurePreview, TransportPreview
    preview_type = {"buildings": ArchitecturePreview, "structures": StructurePreview, "transport": TransportPreview}[surface]

    def digest(b):
        return hashlib.sha256(b).hexdigest()

    original = json.dumps({"layers": {k: {"files":["g.bin"], "tiles":{"0":{"1_2":1}, "1":{"0_1":2}}}
                                      for k in ("buffers", surface)}}).encode()
    base = SimpleNamespace(get=lambda n: original if n == "index.json" else b"old")
    index = json.loads(original)
    index["layers"][surface]["tiles"]["0"].clear()
    hashes = {}
    changed = {}
    for layer, d in index["layers"].items():
        changed[layer] = {"0":["1_2"], "1":["0_1"]}
        for z, tiles in d["tiles"].items():
            for n in tiles:
                name = f"{layer}/{z}/{n}.g.bin"
                (tmp_path/name).parent.mkdir(parents=True)
                (tmp_path/name).write_bytes(b"trial")
                hashes[name] = digest(b"trial")
    data = json.dumps(index).encode()
    (tmp_path/"index.json").write_bytes(data)
    hashes["index.json"] = digest(data)

    def preview():
        manifest = json.dumps(dict(base=digest(original), sha256=hashes, tiles=changed)).encode()
        (tmp_path/"overlay.json").write_bytes(manifest)
        return preview_type(base, tmp_path, digest(manifest))

    view = preview()
    assert view.get(f"{surface}/1/0_1.g.bin") == b"trial"
    assert view.get("other") == b"old"
    with pytest.raises(KeyError):
        view.get(f"{surface}/0/1_2.g.bin")
    del hashes["buffers/0/1_2.g.bin"]
    with pytest.raises(ValueError, match="incomplete"):
        preview()
    changed[surface]["1"] = []
    with pytest.raises(ValueError, match="parent"):
        preview()


def test_recover_preview_reuses_only_pinned_manifest(tmp_path):
    import hashlib
    from v2.build.resume_preview import recover
    s = Bucket()
    root = tmp_path/"src"
    root.mkdir()
    (root/"index.json").write_bytes(b"{}")
    (root/"overlay.json").write_bytes(b"pinned")
    key = "private-v2/city/validation/test/geometry-pyramid"
    layer = dict(prefix=key, archive=upload(s, "bucket", key, root), name="geometry",
                 manifest=hashlib.sha256(b"pinned").hexdigest())
    receipt = dict(layers=[layer])
    dest = tmp_path/"out"
    folder, digest = recover(s, "bucket", receipt, dest)
    assert recover(None, None, receipt, dest) == [folder, digest]
    layer["manifest"] = "0"*64
    with pytest.raises(ValueError, match="local preview"):
        recover(s, "bucket", receipt, dest)


def test_stale_merged_tiles_bypassed_until_both_seasons_supplied(tmp_path):
    import hashlib
    import json
    from types import SimpleNamespace
    from v2.build.private_view import MergedPreview

    def digest(b):
        return hashlib.sha256(b).hexdigest()

    raw = json.dumps({"layers": {k: {"files":["c.webp"], "levels":0, "tiles":{"0":{"1_2":1}}}
                                 for k in ("far", "far_bare")}}).encode()
    base = SimpleNamespace(get=lambda n: raw)
    fallback = json.loads(MergedPreview(base).get("index.json"))
    assert fallback["layers"]["far"]["from_zoom"] == 1
    (tmp_path/"index.json").write_bytes(raw)
    hashes = {"index.json":digest(raw)}

    def view():
        manifest = json.dumps(dict(base=digest(raw), sha256=hashes)).encode()
        (tmp_path/"overlay.json").write_bytes(manifest)
        return MergedPreview(base, tmp_path, digest(manifest))

    hashes["far/0/1_2.c.webp"] = digest(b"summer")
    with pytest.raises(ValueError, match="seasonal"):
        view()
    path = "far_bare/0/1_2.c.webp"
    hashes[path] = digest(b"winter")
    (tmp_path/path).parent.mkdir(parents=True)
    (tmp_path/path).write_bytes(b"winter")
    assert view().get(path) == b"winter"


def test_front_download_resumes_and_preserves_latest_layer(tmp_path, monkeypatch):
    from types import SimpleNamespace
    from v2.build import front_download
    from v2.build.front_download import download

    monkeypatch.setattr(front_download.shutil, "disk_usage", lambda p: SimpleNamespace(free=12 << 30))
    s = Ranges()
    release = tmp_path/"release"
    release.mkdir()
    for name in ("index.json", "old", "unchanged", "new"):
        (release/name).write_bytes(name.encode())
    upload(s, "bucket", "src", release)
    index = tmp_path/"index.gz"
    write_index(release, index)
    base = Archive(s, "bucket", "src", io.BytesIO(index.read_bytes()))
    view = SimpleNamespace(base=base, hashes={"index.json":"", "new":""}, removed={"old"},
                           get=lambda n: b"revised")
    dest = tmp_path/"download"
    assert download(view, dest, "test", estimate=True) == 23
    assert not dest.exists()
    download(view, dest, "test")
    assert (dest/"unchanged").read_bytes() == b"unchanged"
    assert (dest/"new").read_bytes() == b"revised"
    assert not (dest/"old").exists()
    s.clear()
    download(view, dest, "test")
    (dest/"unchanged").write_bytes(b"edited")
    with pytest.raises(ValueError, match="Different"):
        download(view, dest, "test")
    with pytest.raises(FileExistsError):
        download(view, dest, "other")


def test_night_preview_checks_window_seeds_and_retains_doors(tmp_path):
    import hashlib
    import json
    from types import SimpleNamespace
    import zlib
    import numpy as np
    from v2.build.private_view import NightPreview
    from v2.layers.data import NIGHT_DARK

    def digest(b):
        return hashlib.sha256(b).hexdigest()

    original = np.zeros((2, 8), "<f4")
    original[1, 7] = 1
    night = dict(grid=dict(pages=["1_2"]), windows=2)
    raw = json.dumps(dict(night=night)).encode()
    base = SimpleNamespace(get=lambda n: raw if n == "index.json" else original.tobytes())
    night["windows"] = 3
    rows = np.vstack([original, original[0]])
    rows[0, 7] = NIGHT_DARK
    (tmp_path/"windows").mkdir()

    def preview(seeds):
        page = np.column_stack([rows, seeds]).astype("<f4")
        files = {"index.json": json.dumps(dict(night=night)).encode(), "night.json": json.dumps(night).encode(),
                 "windows.bin": rows.tobytes(), "windows.bin.z": zlib.compress(rows.tobytes()),
                 "windows/1_2.bin": zlib.compress(page.tobytes())}
        for name, blob in files.items():
            (tmp_path/name).write_bytes(blob)
        manifest = json.dumps(dict(base=digest(raw), sha256={k:digest(v) for k,v in files.items()})).encode()
        (tmp_path/"overlay.json").write_bytes(manifest)
        return NightPreview(base, tmp_path, digest(manifest))

    assert preview([0, 1, 2]).get("windows.bin") == rows.tobytes()
    with pytest.raises(ValueError, match="page"):
        preview([1, 0, 2])
    rows[1, 7] = NIGHT_DARK
    with pytest.raises(ValueError, match="night opening"):
        preview([0, 1, 2])
