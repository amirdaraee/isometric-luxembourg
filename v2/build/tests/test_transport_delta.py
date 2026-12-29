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
