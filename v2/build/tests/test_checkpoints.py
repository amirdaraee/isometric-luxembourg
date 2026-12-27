"""Cross-disk checkpoint and pilot delivery tests (specs/away.md)."""
import hashlib
import json

import pytest

from v2.build import checkpoints as cp, server_pilot
from v2.build.tests.test_archive import Bucket


class Store(Bucket):
    def get_paginator(self, operation):
        assert operation == "list_objects_v2"
        return self

    def paginate(self, *, Bucket, Prefix):
        for key in self:
            if key.startswith(Prefix):
                yield {"Contents": [{"Key": key}]}


def test_cross_machine_restore_and_corruption(tmp_path):
    remote = Store()
    src = tmp_path / "a.part"
    cp.restore(remote, "b", "p/", src)
    for i, data in enumerate((b"wall", b"", b"canopy")):
        tile = f"1_{i}"
        sums = {}
        if data:
            (src / "tiles/0" / (tile + ".g.bin")).write_bytes(data)
            sums["g.bin"] = hashlib.sha256(data).hexdigest()
        (src.with_suffix(".receipts") / tile).write_text(json.dumps(dict(depth=-1 if data else None, files=sums)))
        cp.save(remote, "b", "p/", src, [tile])
        cp.save(remote, "b", "p/", src, [tile])
    assert len(remote) == 3
    target = tmp_path / "b.part"
    assert cp.restore(remote, "b", "p/", target) == {"1_0", "1_1", "1_2"}
    assert (target / "tiles/0/1_2.g.bin").read_bytes() == b"canopy"
    assert not (target / "tiles/0/1_1.g.bin").exists()
    (src / "tiles/0/1_0.g.bin").write_bytes(b"other")
    with pytest.raises(ValueError, match="channels"):
        cp.save(remote, "b", "p/", src, ["1_0"])
    remote.corrupt = True
    with pytest.raises(ValueError, match="digest"):
        cp.restore(remote, "b", "p/", target)


def test_pilot_manifest_and_transfer(tmp_path):
    remote = Store()
    files = {}
    for name in ("source.tar", "inputs.tar", "job_draw.json"):
        (tmp_path / name).write_bytes(name.encode())
        files[name] = hashlib.sha256(name.encode()).hexdigest()
    manifest = tmp_path / "sha256.json"
    manifest.write_text(json.dumps(files))
    key = hashlib.sha256(manifest.read_bytes()).hexdigest()
    server_pilot.transfer(remote, "b", tmp_path, key)
    assert list(remote)[-1].endswith("sha256.json")
    server_pilot.transfer(remote, "b", tmp_path / "other", key, download=True)
    assert (tmp_path / "other/source.tar").read_bytes() == b"source.tar"
    remote[next(iter(remote))] = b"damaged"
    with pytest.raises(ValueError, match="Damaged"):
        server_pilot.transfer(remote, "b", tmp_path / "fresh", key, download=True)


def test_boot_refuses_foreign_job_or_deadline(tmp_path, monkeypatch):
    from v2.build import pilot_boot
    monkeypatch.setenv("RUNPOD_POD_ID", "current")
    monkeypatch.setenv("RUNPOD_API_KEY", "dummy")
    monkeypatch.setitem(__import__("sys").modules, "boto3", object())
    with pytest.raises(ValueError, match="authorization"):
        pilot_boot.main("a" * 64, "other", str(int(pilot_boot.time.time()) + 600))
    with pytest.raises(ValueError, match="deadline"):
        pilot_boot.main("a" * 64, "current", "1")
    with pytest.raises(ValueError, match="package"):
        pilot_boot.fetch(None, "bucket", "../", tmp_path)


def test_pilot_cannot_pack_failed_data(tmp_path, monkeypatch):
    class Failed:
        def status(self, name, area):
            assert name == "g0" and area == "square"
            return "failed"
    monkeypatch.setattr(server_pilot, "graph", Failed)
    with pytest.raises(ValueError, match="g0"):
        server_pilot.pack(tmp_path / "pilot")
    assert not (tmp_path / "pilot").exists()
