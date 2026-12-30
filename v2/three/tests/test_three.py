"""The three.js export's own sums (spec: v2/docs/specs/three-viewer.md T4)."""
import numpy as np
import pytest

from v2.three import bake, plan
from v2.three.allsides import all_sides


def quad(w, h, z=300.0):
    V = np.array([[0, 0, z], [w, 0, z], [w, 0, z + h], [0, 0, z + h]], float)
    return V, np.array([[0, 1, 2], [0, 2, 3]])


def test_a_chart_lays_its_texels_back_on_the_surface():
    V, T = quad(4.0, 3.0)
    c, = bake.charts_of(V, T, np.zeros(2, int))
    bake.fill(c)
    P = bake.places(c)
    assert np.abs(P[:, 1]).max() < 1e-9                                        # in the wall's own plane
    inside = (P[:, 0] > 0) & (P[:, 0] < 4) & (P[:, 2] > 300) & (P[:, 2] < 303)
    assert inside.sum() == pytest.approx(4 * 3 / bake.TEXEL ** 2, rel=0.02)    # every texel of the wall, once
    # a corner's place on the chart is the corner
    back = c.o + (c.st[..., :1] - bake.PAD) * bake.TEXEL * c.a + (c.st[..., 1:] - bake.PAD) * bake.TEXEL * c.b
    assert np.abs(back - V[T]).max() < 1e-9


def test_a_bent_group_is_cut_into_flat_charts():
    V = np.array([[0, 0, 0], [2, 0, 0], [0, 2, 0], [2, 2, 1.0]], float)
    cs = bake.charts_of(V, np.array([[0, 1, 2], [1, 3, 2]]), np.zeros(2, int))
    assert sorted(len(c.rows) for c in cs) == [1, 1]


def test_packed_charts_do_not_overlap():
    rng = np.random.default_rng(1)
    sizes = [tuple(v) for v in rng.integers(3, 60, (80, 2))]
    xy, h = bake.pack(sizes, 256)
    got = np.zeros((h, 256), int)
    for (w, k), (x, y) in zip(sizes, xy):
        got[y:y + k, x:x + w] += 1
    assert got.max() == 1 and got.sum() == sum(w * k for w, k in sizes)


def test_vertices_keep_place_normal_bias_and_number():
    V, T = quad(4.0, 3.0)
    v = bake.vertices(V + [64, 128, 0], T, np.arange(2), np.array([64, 128, 0.0]), np.tile([0, -1.0, 0], (2, 1)), [10, 20, 30], 5, (5, 1, 11, 2), 0.4, None, (4000, 7))
    assert v.dtype.itemsize == 44 and len(v) == 6
    assert np.allclose(v["pos"], V[T].reshape(-1, 3))
    assert np.allclose(v["nrm"][:, 3] / 32767 * 4, 0.4, atol=1e-3)              # as shaders.ts BLOCK_VS reads it
    assert (v["ext"] == (4000, 7)).all() and (v["col"] == (10, 20, 30, 5)).all() and (v["meta"] == (5, 1, 11, 2)).all()


def test_all_sides_leaves_nothing_out_and_puts_the_names_back():
    from v2.layers import geometry
    was = geometry.VIEW
    n = np.random.default_rng(2).normal(size=(50, 3))
    with all_sides():
        assert (n @ geometry.VIEW < 0).all() and 0.3 * geometry.VIEW[0] + -0.9 * geometry.VIEW[1] <= 0
    assert geometry.VIEW is was


def test_halving_a_tile_keeps_its_colours_and_its_empty_half():
    a = {"c.webp": np.zeros((8, 8, 3), np.uint8), "d.bin": np.zeros((8, 8, 4), np.uint8), "w.webp": np.zeros((8, 8, 4), np.uint8), "k.bin": np.zeros((8, 8), np.uint8)}
    a["c.webp"][:, :5] = 200
    a["d.bin"][:, :5] = (33, 0, 0, 1)
    a["k.bin"][:, :5] = 1
    h = plan.halve(a)
    assert (h["c.webp"][:, :3] == 200).all() and (h["c.webp"][:, 3] == 0).all()     # no edge darkened by what is not there
    assert (h["d.bin"][:, :3, 0] == 33).all() and (h["k.bin"][:, 3] == 0).all()


def test_a_wall_ends_where_a_rock_face_begins():
    from v2.three.stones import off_the_rock

    class R:
        @staticmethod
        def rock_face_en(e, n):
            return e > 6.0, e > 9e9
    V, T = quad(10.0, 2.0)
    M = off_the_rock(R, {"V": V, "T": T, "obj": np.array([3, 3]), "cls": np.array([2, 2]), "col": np.array([0, 0]), "col_keys": ["x"]})
    P = M["V"][M["T"]]
    area = np.linalg.norm(np.cross(P[:, 1] - P[:, 0], P[:, 2] - P[:, 0]), axis=1).sum() / 2
    assert area == pytest.approx(12.0, rel=0.03) and P[..., 0].max() < 6.3
    assert len(M["obj"]) == len(M["T"]) and (M["obj"] == 3).all()


def test_all_sides_keeps_a_mouth_whichever_way_it_faces():
    from v2.layers.geometry import portal_shown
    e = {"structure": "tunnel", "mode": "road", "width": 6.0}
    ways = [np.array([np.cos(a), np.sin(a)]) for a in np.linspace(0, 6, 9)]          # (numpy's own numbers, as the ways' are)
    assert 0 < sum(portal_shown(e, (0, 0), w) for w in ways) < 9
    with all_sides():
        assert all(portal_shown(e, (0, 0), w) for w in ways)
