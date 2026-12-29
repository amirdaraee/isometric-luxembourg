"""L4.6 pixel batching, specs/layer-04-transport.md."""
import numpy as np
from v2.checks.layer_checks import _approach_pixels, pixel_of


def test_approaches_preserve_order_missing_tiles_and_negative_coordinates():
    calls = []
    rows, cols = np.indices((512, 512))
    def get(x, y):
        calls.append((x, y))
        return None if x < 0 else {"depth": rows+1000*x, "ids": cols+2000*y}
    def ground(x, y):
        return rows+cols if y == 0 else None
    positions = [(None, np.array([512., 0., 512., 7.5])+v, np.array([0., 511., 512., 512.]), None)
                 for v in [0, .9]]
    offsets = [(0, 0), (-1, 0), (1, 1), (0, -1)]
    samples = _approach_pixels(positions, offsets, get, ground)
    for _, px, py, _ in positions:
        for dx, dy in offsets:
            d, ids, front = next(samples)
            x, y, r, c = pixel_of(px+dx, py+dy)
            np.testing.assert_equal(d, np.where(x < 0, np.inf, r+1000*x))
            np.testing.assert_equal(ids, np.where(x < 0, 0, c+2000*y))
            np.testing.assert_equal(front, np.where(y == 0, r+c, np.inf))
    assert len(calls) == len(set(calls))


def test_hidden_approach_requires_both_decks_and_matching_front_depth():
    from v2.checks.layer_checks import _hidden_approach
    from v2.layers.common import unproject

    x = np.array([4., 7., 5.])
    y = np.array([4., 4., 7.])
    verts = np.vstack([np.column_stack(unproject(x, y, d)) for d in [10., 5.]])
    decks = dict(V=verts, T=np.array([[0, 1, 2], [3, 4, 5]]), obj=np.array([1, 2]))
    assert _hidden_approach(decks, 1, 5.5, 5.5, 10., 5., .2)
    assert not _hidden_approach(decks, 1, 5.5, 5.5, 10., 5.01, .2)
    assert not _hidden_approach(decks, 1, 5.5, 5.5, 11., 5., .2)
    assert not _hidden_approach(decks, 3, 5.5, 5.5, 10., 5., .2)
    assert not _hidden_approach(decks, 1, 8., 8., 10., 5., .2)
