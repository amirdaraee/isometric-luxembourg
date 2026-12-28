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
