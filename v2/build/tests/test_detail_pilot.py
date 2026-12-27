"""Private detail pilot and offline preflight (layer-13-events.md, checks.md)."""
from io import BytesIO
import json
import zipfile

import numpy as np
import pytest
import shapely as sh

from v2.build import detail_pilot as pilot, ready
from v2.data.fetch import details
from v2.layers import models


def test_furniture():
    items = pilot.furniture()
    assert set(items) == {"bench", "backless", "drinking_water", "bollard", "waste_basket"}
    for kind, parts in items.items():
        mesh = models.mesh(parts)
        assert np.isfinite(mesh).all() and mesh.shape[1] == 10 and len(mesh) % 3 == 0
        lo, hi = models.extent(mesh)
        assert lo[2] == 0 and .4 < hi[2] < 1.2
        if kind in ("bench", "backless"):
            assert hi[1] - lo[1] == pytest.approx(1.8)
            assert bool(hi[2] > .5) == (kind == "bench")


def test_direction():
    pt = sh.Point(0, 0)
    paths = sh.STRtree([sh.LineString([(2, -1), (2, 1)])])
    assert pilot.direction({"direction": "180"}, pt, paths) == -90
    assert pilot.direction({"direction": "nan"}, pt, paths) == 0
    assert pilot.direction({}, pt, sh.STRtree([])) == -45


def test_public_ground_nodes():
    node = dict(type="node", id=1, lon=6.13, lat=49.61)
    rows = [node, dict(node, type="way")] + [
        dict(node, tags=tags) for tags in ({"level": "1"}, {"indoor": "yes"}, {"access": "private"})]
    assert len(list(pilot.locations(rows, sh.box(0, 0, 200000, 200000)))) == 1
    assert not list(pilot.locations(rows, sh.box(0, 0, 1, 1)))


def test_index_gap():
    blob = b"v 1 1 1\n" + b" " * (1024*1024-9) + b"\nf 1 2 3\n"
    ready.check_gap(BytesIO(blob), 0, 12)
    with pytest.raises(ValueError):
        ready.check_gap(BytesIO(blob), 0, len(blob))


def test_offline_details(tmp_path, monkeypatch):
    monkeypatch.setattr(details, "raw_dir", lambda: tmp_path)
    monkeypatch.setattr(details.overpass, "run", lambda *a, **k: pytest.fail("network"))
    with pytest.raises(FileNotFoundError):
        details.fetch(offline=True)
    (tmp_path / "osm").mkdir()
    (tmp_path / "osm/v2-street-details.json").write_text(json.dumps({"query": "wrong"}))
    with pytest.raises(ValueError):
        details.fetch(offline=True)


def test_gtfs_extract(tmp_path):
    folder = tmp_path / "extract"
    folder.mkdir()
    with zipfile.ZipFile(tmp_path / "gtfs.zip", "w") as archive:
        for name in ("routes", "calendar", "calendar_dates", "trips", "shapes"):
            p = folder / (name + ".txt")
            p.write_text(name)
            archive.write(p, p.name)
    ready.check_gtfs(folder)
    (folder / "shapes.txt").write_text("wrong")
    with pytest.raises(ValueError, match="shapes"):
        ready.check_gtfs(folder)
