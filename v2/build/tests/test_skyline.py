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


def test_stacked_glazing_excludes_podium_and_neighbour():
    from types import SimpleNamespace
    from v2.build.skyline import bind_segments

    wall = dict(building="A", base=[[0,0,3],[8,0,3]], length=8, normal=[0,1],
                outline=[[0,0],[8,0],[8,4],[0,4]])
    mesh = dict(kind=np.array([2,2,2,2]), obj=np.array([0,0,1,0]),
                V=np.array([[0,0,7],[0,0,3],[8,0,3],[8,0,0],[0,0,0],[0,.2,7]]),
                T=np.array([[0,1,2],[1,3,4],[0,1,2],[5,1,2]]))
    art = SimpleNamespace(tri_wall=np.array([1,2,3,1]))
    bind_segments(mesh, art, {2:(wall,{})}, {"A":0})
    assert art.tri_wall.tolist() == [2,-1,3,1]
    with pytest.raises(ValueError, match="Overlapping"):
        bind_segments(mesh, art, {2:(wall,{}),4:(wall,{})}, {"A":0})


def test_panels_hide_glass_and_panes_on_stepped_front():
    wall = dict(length=6, height=3, doors=[], shopfronts=[],
                outline=[[0,0],[6,0],[6,6],[0,6]])
    spec = dict(style="glass", rows=2, columns=3, cap=0, floor=3, extent=6,
                panels=[(.35,.65,[90,130,80])])
    rgb, material = shade(np.array([1.,3.,5.]), np.full(3,4.5), 6, 3, spec)
    assert (material == CLASS["window"]).tolist() == [True,False,True]
    assert rgb[1].tolist() == [90,130,80]
    assert len(list(panes(wall,spec))) == 4


def test_glass_roof_respects_span_and_height():
    from v2.build.skyline import canopy
    wall = dict(base=[[0,0,0],[12,0,0]], length=12, normal=[0,-1])
    points = np.array([[1,2,8],[1,7,8],[1,3,1],[15,3,9]])
    mask, rgb = canopy(points, wall, dict(span=6, spring=7, folds=3))
    assert mask.tolist() == [True, False, False, False]
    assert rgb.shape == (1,3)


def test_upper_gap_uses_exposed_area_instead_of_bounding_rectangle():
    from v2.build.upper_walls import upper_gap
    w = dict(length=20, floor_m=3.5, drawn=[dict(kind="window", r=[1,3,4,5])],
             outline=[[0,0],[20,0],[20,16],[0,16]])
    assert upper_gap(w)["blank_m2"] == 220
    assert upper_gap(dict(w, party=True)) is None
    w["outline"] = [[0,0],[20,0],[20,5],[2,5],[2,16],[0,16]]
    assert upper_gap(w) is None


def test_upper_survey_resume_and_protection(tmp_path):
    import json
    from v2.build.upper_survey import run

    root = tmp_path/"review"
    folder = root/"patch"
    folder.mkdir(parents=True)
    (root/"queue.json").write_text('["patch"]')
    (root/"upper-walls.csv").write_text(
        "id,wall,length,protected,head,blank_m2\na,w,15,False,4,125\nb,w,15,True,4,140\n")
    walls = [dict(building=b, wall="w", length=15) for b in "ab"]
    (folder/"walls.json").write_text(json.dumps(walls))
    (folder/"report.json").write_text(json.dumps([dict(coverage=1)]*2))
    profiles = tmp_path/"profiles.json"
    profiles.write_text("[]")
    out = tmp_path/"survey"
    patch = out/"patch"
    patch.mkdir(parents=True)
    (patch/"walls.json").write_text(json.dumps([dict(walls[0], head=4)]))
    reading = dict(building="a", wall="w", photo=0, rows=dict(repeats=5), pattern="framed grid")
    (patch/"readings.json").write_text(json.dumps([reading]))
    (patch/"wall0.png").touch()
    args = root, profiles, out, None, None, None
    run(*args)
    assert json.loads((out/"priority.json").read_text()) == [dict(reading, source="patch/wall0.png")]
    run(*args, verify=True)
    (out/"priority.json").write_text("[]")
    with pytest.raises(ValueError, match="Priority"):
        run(*args, verify=True)
