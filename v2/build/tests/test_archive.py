"""Private archive round trips and failure handling (specs/away.md)."""
import io
import pytest
from v2.build.archive import download, upload


class Exists(Exception):
    response = {"ResponseMetadata": {"HTTPStatusCode": 412}}


class Bucket(dict):
    corrupt = False

    def put_object(self, *, Key, Body, Bucket, IfNoneMatch):
        assert IfNoneMatch == "*"
        if Key in self:
            raise Exists()
        self[Key] = Body.read()

    def get_object(self, *, Key, Bucket):
        return {"Body": io.BytesIO(b"damaged" if self.corrupt else self[Key])}

    def download_fileobj(self, bucket, key, stream):
        stream.write(self[key])


def test_archive_retries_and_can_be_read_without_the_original_machine(tmp_path):
    root = tmp_path / "release"
    root.mkdir()
    (root / "index.json").write_text("{}")
    layer = tmp_path / "layer"
    layer.mkdir()
    (layer / "a").write_bytes(b"tile")
    (root / "ground").symlink_to(layer)
    s = Bucket()
    s.corrupt = True
    with pytest.raises(ValueError, match="verification"):
        upload(s, "bucket", "run", root, limit=1)
    assert "run/complete.json" not in s
    s.corrupt = False
    upload(s, "bucket", "run", root, limit=1)
    key = "run/000001.tar"
    data = s[key]
    s[key] = b"bad"
    with pytest.raises(ValueError, match="Damaged"):
        download(s, "bucket", "run", tmp_path / "restored")
    s[key] = data
    download(s, "bucket", "run", tmp_path / "restored")
    assert (tmp_path / "restored/ground/a").read_bytes() == b"tile"
    assert not (tmp_path / "restored/ground").is_symlink()
    (layer / "a").write_bytes(b"changed")
    with pytest.raises(ValueError, match="verification"):
        upload(s, "bucket", "run", root, limit=1)


def test_deadline_is_bound_to_the_approved_pod(tmp_path, monkeypatch):
    from v2.build import unattended
    (tmp_path / "deadline").write_text("1")
    (tmp_path / "approved-pod").write_text("expected")
    monkeypatch.setenv("RUNPOD_POD_ID", "different")
    with pytest.raises(ValueError, match="approved"):
        unattended.contract(tmp_path)
    monkeypatch.setenv("RUNPOD_POD_ID", "expected")
    monkeypatch.setenv("RUNPOD_API_KEY", "dummy")
    requests = []

    def accept(req, timeout):
        requests.append((req.get_method(), req.full_url))
        response = io.BytesIO()
        response.status = 204
        return response

    monkeypatch.setattr(unattended.urllib.request, "urlopen", accept)
    unattended.guard(tmp_path)
    assert requests == [("DELETE", "https://api.runpod.io/v2/pods/expected")]
    with pytest.raises(ValueError, match="both drawing gates"):
        unattended.release({"stages": [{"stage": "release"}]})
