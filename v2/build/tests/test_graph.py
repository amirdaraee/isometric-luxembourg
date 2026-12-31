"""The build graph on toy stages: versioned outputs, resume, rebuild on change, check gates."""
import json

import pytest

from v2.build.graph import Graph, Stage

CALLS = []


def make(ctx):
    CALLS.append(("make", ctx.params.get("n")))
    (ctx.out / "x.txt").write_text(str(ctx.params.get("n")))
    return {"n": ctx.params.get("n")}


def use(ctx):
    CALLS.append(("use",))
    v = (ctx.dep("make") / "x.txt").read_text()
    (ctx.out / "y.txt").write_text(v * 2)
    return {"v": v}


def gate(ctx):
    CALLS.append(("gate",))
    ok = (ctx.dep("use") / "y.txt").read_text() != "99"
    return {"passed": ok, "lines": ["PASS" if ok else "FAIL"]}


def after(ctx):
    CALLS.append(("after",))
    return {}


def graph(n):
    return Graph([Stage("make", make, params={"n": n}), Stage("use", use, deps=("make",)),
                  Stage("gate", gate, deps=("use",), kind="check"), Stage("after", after, deps=("gate",))])


@pytest.fixture(autouse=True)
def data(tmp_path, monkeypatch):
    monkeypatch.setenv("ISOLUX_DATA", str(tmp_path))
    CALLS.clear()
    return tmp_path


def test_builds_then_resumes(data):
    assert graph(1).build("test", ["after"]) == 0
    assert [c[0] for c in CALLS] == ["make", "use", "gate", "after"]
    CALLS.clear()
    assert graph(1).build("test", ["after"]) == 0
    assert CALLS == []                                    # everything up to date: nothing runs


def test_manifest_and_versioned_folder(data):
    g = graph(2)
    g.build("test", ["use"])
    folder = g.folder("use", "test")
    assert folder.parent == data / "v2" / "test" / "use"
    m = json.loads((folder / "manifest.json").read_text())
    assert m["status"] == "ok" and m["deps"]["make"]["key"] == g.key("make", "test")[0]
    assert {"code_hash", "code_version", "params", "raw", "files", "summary"} <= set(m)


def test_param_change_rebuilds_downstream_only_and_keeps_old_versions(data):
    graph(3).build("test", ["use"])
    CALLS.clear()
    g = graph(4)
    g.build("test", ["use"])
    assert [c[0] for c in CALLS] == ["make", "use"]
    assert len(list((data / "v2" / "test" / "make").glob("*/manifest.json"))) == 2


def test_current_points_at_the_build_asked_for_also_when_up_to_date(data):
    """Build with one input, then another, then the first again (nothing runs): current.json is the first's again."""
    cur = lambda: json.loads((data / "v2" / "test" / "use" / "current.json").read_text())["folder"]  # noqa: E731
    a = graph(5)
    a.build("test", ["use"])
    first = a.folder("use", "test").name
    assert cur() == first
    graph(6).build("test", ["use"])
    assert cur() != first
    CALLS.clear()
    graph(5).build("test", ["use"])
    assert CALLS == [] and cur() == first


def test_failed_check_fails_the_build_and_blocks_downstream(data):
    assert graph(9).build("test", ["after"]) == 1        # y = "99": the gate fails
    assert ("after",) not in CALLS
    m = json.loads((graph(9).folder("gate", "test") / "manifest.json").read_text())
    assert m["status"] == "failed"


def test_error_is_recorded(data):
    def boom(ctx):
        raise ValueError("nope")
    g = Graph([Stage("boom", boom)])
    assert g.build("test", ["boom"]) == 1
    m = json.loads((g.folder("boom", "test") / "manifest.json").read_text())
    assert m["status"] == "error" and "nope" in m["error"]


def test_the_areas_outline_is_part_of_a_key(data, monkeypatch):
    """Redrawing an area rebuilds its stages; the words about it do not."""
    import v2.config as config
    from v2.build import graph as G
    gj = {"type": "FeatureCollection", "about": "one", "features": [
        {"type": "Feature", "geometry": {"type": "Polygon", "coordinates": [[[0, 0], [1, 0], [1, 1], [0, 0]]]}}]}
    monkeypatch.setattr(config, "area_geojson", lambda name: gj)
    k0 = graph(1).key("make", "test")[0]
    gj["about"] = "two"
    assert graph(1).key("make", "test")[0] == k0
    gj["features"][0]["geometry"]["coordinates"][0][1] = [2, 0]
    assert graph(1).key("make", "test")[0] != k0
    assert G.area_outline("test") == G.area_outline("test")


def test_a_part_of_a_file_is_a_key_of_its_part_only(data, tmp_path):
    from v2.build.graph import JsonPart
    f = tmp_path / "paints.json"
    g = lambda: Graph([Stage("make", make, params={"n": 1}, raw=lambda area: [JsonPart(f, ("models",))])])     # noqa: E731
    f.write_text(json.dumps({"about": "words", "walls": {"a": 1}, "models": {"b": 2}}))
    k0 = g().key("make", "test")[0]
    f.write_text(json.dumps({"about": "other words", "walls": {"a": 1}, "models": {"b": 3}, }))
    assert g().key("make", "test")[0] == k0                    # a dropped group, and the words about the file
    f.write_text(json.dumps({"about": "words", "walls": {"a": 2}, "models": {"b": 2}}))
    assert g().key("make", "test")[0] != k0                    # a group the stage reads


def test_what_the_tile_stages_leave_out_of_their_keys_no_tile_code_reads():
    """stages.MODEL_PAINTS and stages.VIEWER_LIGHT are left out of the tile stages' keys: no Python but the models'
    may read those paints, and none at all those groups of the light."""
    import re
    from v2.build import stages
    from v2.config import REPO
    paints = re.compile(r'(?:\bpal|\b_c|palette_cfg\(\)\s*\[)\(?\s*"(%s)"' % "|".join(stages.MODEL_PAINTS))
    light = re.compile(r'LIGHT(?:\.get\(|\[)\s*"(%s)"' % "|".join(stages.VIEWER_LIGHT))
    models = {"v2/layers/models.py", "v2/layers/events.py",
              "v2/three/extras/trains.py"}                       # no stage: the extras are named by what is in them, and no tile code reads them
    bad = []
    for p in sorted((REPO / "v2").rglob("*.py")):
        rel = str(p.relative_to(REPO))
        if "/tests/" in rel or "/web/" in rel:
            continue
        src = p.read_text()
        if rel not in models and paints.search(src):
            bad.append((rel, "paints", paints.search(src).group(1)))
        if light.search(src):
            bad.append((rel, "light", light.search(src).group(1)))
        cut = re.search(r'(?:\bpal|\b_c|palette_cfg\(\)\s*\[)\(?\s*"(%s)"' % "|".join(stages.CUTAWAY_PAINTS), src)
        if cut and rel not in ("v2/layers/cutaways.py", "v2/layers/interiors.py", "v2/checks/cutaway_checks.py",    # K3: the paints
                           "v2/three/cuts.py"):              # no stage: the three.js export's key holds the whole palette
            bad.append((rel, "cutaway paints", cut.group(1)))
    assert not bad, bad


def test_a_colour_setting_does_not_read_the_walls_again(monkeypatch):
    from v2.build import stages
    from v2.config import params
    p, before = params(), stages._chances("test")
    monkeypatch.setattr(stages, "params", lambda: {**p, "photo_paint": {**p["photo_paint"], "photo_shade": 9}})
    assert stages._chances("test") == before
    monkeypatch.setattr(stages, "params", lambda: {**p, "photo_paint": {**p["photo_paint"], "areas": []}})
    assert stages._chances("test") != before


def test_a_data_file_has_one_name_from_the_main_checkout_and_from_a_worktree(tmp_path, monkeypatch):
    """The data folder lies inside the main checkout and outside a worktree: the keys of what was built are the same."""
    from v2.build import graph as G
    data = tmp_path / "main" / "data"
    raw = data / "raw" / "x.json"
    raw.parent.mkdir(parents=True)
    raw.write_text("{}")
    monkeypatch.setenv("ISOLUX_DATA", str(data))
    names = []
    for repo in (tmp_path / "main", tmp_path / "main" / "worktree"):
        (repo / "v2").mkdir(parents=True)
        code = repo / "v2" / "params.json"
        code.write_text("{}")
        monkeypatch.setattr(G, "REPO", repo)
        names.append((G.fingerprint(raw)["path"], G.fingerprint(code)["path"]))
    assert names == [(str(raw.resolve()), "repo:v2/params.json")] * 2
