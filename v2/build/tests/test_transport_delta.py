"""Private transport trial coverage, specs/away.md."""

from v2.build.transport_delta import affected


def test_changed_and_removed_edges_cover_both_positions_and_vertical_lifts():
    a = dict(id="a", en=[[77000, 75000], [77010, 75000]], width=3, ground=[290, 290], z=[290, 290])
    b = dict(a, id="b", en=[[78000, 75000]]*2, z=[290, 300])
    assert not affected([a], [a])["tiles"]
    old = set(affected([a], [])["tiles"])
    new = set(affected([], [b])["tiles"])
    assert old and new and not old & new
    assert set(affected([a], [b])["tiles"]) == old | new
    assert len(affected([a, b], [b, a])["edges"]) == 2


def test_trial_combines_complete_channels_and_removes_empty_tiles(tmp_path):
    import json
    from v2.build.transport_trial import combine
    original = tmp_path/"original"
    changed = tmp_path/"overlay"
    dest = tmp_path/"trial"
    for folder, names in [(original, ["a", "b", "c"]), (changed, ["b", "d"])]:
        tiles = folder/"transport/0"
        tiles.mkdir(parents=True)
        for n in names:
            for ext in ("g.bin", "k.bin", "i.bin", "c.webp"):
                (tiles/(n+"."+ext)).write_text(folder.name)
    (original/"ground").mkdir()
    index = dict(layers=dict(transport=dict(tiles={"0": {"a": 1, "b": 2, "c": 3}})))
    (original/"index.json").write_text(json.dumps(index))
    combine(original, changed, dest, {"b", "c", "d"}, {"b": 4, "d": 5})
    result = json.loads((dest/"index.json").read_text())
    assert result["layers"]["transport"]["tiles"]["0"] == {"a": 1, "b": 4, "d": 5}
    assert (dest/"transport/0/b.i.bin").read_text() == "overlay"
    assert (dest/"transport/0/a.i.bin").read_text() == "original"
    assert not (dest/"transport/0/c.i.bin").exists()
    assert json.loads((original/"index.json").read_text()) == index
