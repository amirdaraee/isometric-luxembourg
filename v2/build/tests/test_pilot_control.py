"""Private control snapshot checks (specs/obj.md)."""
import json
from types import SimpleNamespace

import pytest

from v2.build import pilot_control as pc


def test_reject_other_paint_snapshot(tmp_path, monkeypatch):
    monkeypatch.setattr(pc, "SOURCE", tmp_path / "candidate")
    path = tmp_path / "city-paint"
    path.mkdir()
    (path / "manifest.json").write_text(json.dumps({"status": "ok", "key": "other"}))
    with pytest.raises(ValueError, match="reviewed"):
        pc.checked_paint(SimpleNamespace(out=tmp_path))
    assert not (tmp_path / "tiles").exists()


def test_never_run_in_approved_area(tmp_path, monkeypatch):
    monkeypatch.setattr(pc, "SOURCE", tmp_path)
    from v2.data.geo import area_polygon
    monkeypatch.setattr(pc, "area_polygon", lambda area: area_polygon("test"))
    with pytest.raises(ValueError, match="outside"):
        pc.run()
