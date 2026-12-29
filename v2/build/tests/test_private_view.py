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
