"""Private segment evidence and correction tests, specs/obj.md and layer-05-buildings.md."""
import numpy as np
import pytest

from v2.build.city_wall_review import analyse
from v2.build.skyline import panes, shade
from v2.build.resume_preview import recover
from v2.layers.common import CLASS


def test_fins_and_night_panes_follow_same_visibility():
    spec = dict(style="fins", rows=2, columns=2, cap=1, floor=3,
                slots=[[True, False], [False, True]])
    w = dict(length=4, height=8, doors=[], shopfronts=[], outline=[[0,0],[4,0],[4,8],[0,8]])
    windows = list(panes(w, spec))
    assert len(windows) == 2
    _, kind = shade(np.array([1.,3.,1.,3.]), np.array([5.5,5.5,2.5,2.5]), 4, 8, spec)
    assert (kind == CLASS["window"]).tolist() == [True, False, False, True]
    w["doors"] = [[2,0,4,4]]
    assert list(panes(w, spec)) == windows[:1]


def test_empty_photo_and_incomplete_stack_cannot_pass():
    assert analyse(np.zeros((100, 100, 3)), {})["flags"] == ["limited coverage"]
    for size in (7, 8, 10, 11):
        with pytest.raises(ValueError, match="count"):
            recover(None, None, {"layers":[{}]*size}, None)


def test_colour_comparison_requires_consensus_and_ignores_exposure():
    from v2.build.city_wall_report import screen
    pix = [0]*22
    pix[2] = 1000
    pix[10:13] = [200000]*3
    assert screen([[80]*3, [150]*3], pix) == 0
    assert screen([[90,130,165], [100,140,175]], pix) > 24
    assert screen([[90,130,165], [165,130,90]], pix) is None
    assert screen([[90,130,165]], pix) is None


def test_validation_includes_later_buffer_changes(monkeypatch):
    from v2.build import private_view

    class Overlay:
        def __init__(self, base, folder, digest):
            self.chain = base.chain + [folder]
            self.hashes = {"buffers/0/"+folder, "other"}

    for kind in ("Geometry", "Transport", "Architecture", "Structure", "Merged", "Night"):
        monkeypatch.setattr(private_view, kind+"Preview", Overlay)
    folders = list("abcdefghi")
    buffers = set()
    base = type("Base", (), {"chain":[]})()
    result = private_view.stack(base, *(v for f in folders for v in (f, "digest")), buffers=buffers)
    assert result.chain == folders
    assert buffers == {"buffers/0/"+f for f in folders}


def test_batches_cover_ordinary_and_missing_buildings_without_protected_changes():
    from v2.build.city_wall_report import batches
    base = dict(tile="23_24", protected="False", status="sampled", usable=2, eligible=3,
                flags="", earlier="", height_m="9")
    rows = [dict(base, id=str(i)) for i in range(6)]
    rows[0]["flags"] = "check framing"
    rows[1]["height_m"] = "48"
    rows[2]["protected"] = "True"
    rows[3]["status"] = "pending"
    rows[4]["status"] = "no eligible wall"
    assert {(b["task"], b["family"], tuple(b["ids"])) for b in batches(rows)} == {
        ("compare", "street", ("0",)), ("verify", "tower", ("1",)),
        ("coverage", "street", ("4",)), ("verify", "street", ("5",))}
