"""Street lamps along a street (v2/layers/lamps.py): one every spacing, on alternate sides, at the kerb; none where
a place is refused; the spacing carries over the pieces of one street."""
import numpy as np

from v2.layers.lamps import POST, Taken, along, is_lit

P = {"spacing_m": {"default": 30.0, "residential": 20.0}, "both_sides_width_m": 9.0, "kerb_m": 0.8, "path_kerb_m": 0.4,
     "deck_inset_m": 0.4, "lit_by_default": ["residential"]}


def way(key, x0, x1, width=6.0, cls="residential", **kw):
    return {"key": key, "cls": cls, "width": width, "bridge": False, "road": True, "pts": np.array([[x0, 0.0], [x1, 0.0]]), "z": None, **kw}


def take(p, towards, w):
    return (float(p[0]), float(p[1]), 0.0, float(np.arctan2(towards[1], towards[0])), POST)


def test_one_every_spacing_on_alternate_sides_at_the_kerb():
    got = along([way(1, 0, 100)], P, take)
    xs = [g[0] for g in got]
    assert xs == [10.0, 30.0, 50.0, 70.0, 90.0]
    assert [round(g[1], 2) for g in got] == [-3.8, 3.8, -3.8, 3.8, -3.8]          # 3 m of carriageway and 0.8 m
    # each lamp's arm points at its street
    assert all(abs(abs(g[3]) - np.pi / 2) < 1e-9 and np.sign(g[3]) == -np.sign(g[1]) for g in got)


def test_the_spacing_carries_over_the_pieces_of_a_street():
    whole = along([way(1, 0, 100)], P, take)
    pieces = along([way(1, 0, 7), way(1, 7, 33), way(1, 33, 100)], P, take)
    assert [g[0] for g in pieces] == [g[0] for g in whole]
    # another street starts afresh
    assert [g[0] for g in along([way(1, 0, 15), way(2, 15, 40)], P, take)] == [10.0, 25.0]


def test_a_refused_place_takes_the_other_side_or_none():
    north_only = lambda p, t, w: take(p, t, w) if p[1] > 0 else None      # noqa: E731
    got = along([way(1, 0, 100)], P, north_only)
    assert len(got) == 5 and all(g[1] > 0 for g in got)
    assert along([way(1, 0, 100)], P, lambda p, t, w: None) == []


def test_a_wide_street_has_them_on_both_sides():
    got = along([way(1, 0, 100, width=12.0)], P, take)
    assert len(got) == 10 and sorted({round(g[1], 1) for g in got}) == [-6.8, 6.8]


def test_lit_by_its_tag_else_by_its_kind():
    assert is_lit("road", "residential", None, P) and is_lit("path", "footway", "yes", P)
    assert not is_lit("path", "footway", None, P) and not is_lit("road", "residential", "no", P)


def test_lamps_keep_apart():
    t = Taken()
    t.add((10.0, 10.0))
    assert t.near((14.0, 13.0), 6.0) and not t.near((14.0, 13.0), 4.0) and not t.near((60.0, 10.0), 20.0)


def test_no_mast_under_a_low_deck():
    """The rail viaduct over the Montee de Clausen: 4.6 m from the street to the deck's top, a mast of 8.6 m."""
    from v2.config import params
    from v2.layers.lamps import TALL, fits_under
    Q = params()["lamps"]
    assert not fits_under(270.8, 267.8, TALL, Q) and not fits_under(270.8, 267.8, POST, Q)
    assert fits_under(277.0, 249.3, TALL, Q) and fits_under(float("inf"), 249.3, TALL, Q)
