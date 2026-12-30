"""The three.js export's own sums (spec: v2/docs/specs/three-viewer.md T4)."""
import numpy as np
import pytest

from v2.three import bake, plan, world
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


def test_slices_hold_every_texel_once_and_keep_a_kind_together():
    kind = np.random.default_rng(3).integers(0, 9, 1000)
    for runs in (world.slices(1000, None, 150), world.slices(1000, kind, 150)):
        assert len(runs) > 3 and (np.sort(np.concatenate(runs)) == np.arange(1000)).all()
        assert all((np.diff(r) > 0).all() for r in runs)
    where = np.empty(1000, int)
    for i, r in enumerate(world.slices(1000, kind, 150)):
        where[r] = i
    assert all(len(set(where[kind == k])) == 1 for k in range(9))
    assert len(world.slices(100, None, 150)) == 1


def test_a_median_of_counted_values_is_the_median_of_them_all():
    rng = np.random.default_rng(4)
    for _ in range(50):
        v, n = rng.integers(0, 255, 7).astype(float), rng.integers(1, 6, 7)
        assert world._median(v, n) == np.median(np.repeat(v, n))


def test_a_roof_the_paint_missed_has_the_same_colour_in_slices(monkeypatch):
    """Renderer._painted looks at all of a building at once for such a roof: slices of it must not see less."""
    from types import SimpleNamespace
    from v2.layers.render import Renderer
    V = np.concatenate([quad(3.0, 2.0)[0][:, [0, 2, 1]] + [k * 4.0, -300.0, 300.0] for k in range(4)])   # four level roofs
    T = np.concatenate([quad(3.0, 2.0)[1] + 4 * k for k in range(4)])
    n = len(T)
    of = np.repeat([[200.0, 80, 60], [90, 90, 120], [210, 100, 70], [np.nan] * 3], 2, axis=0)
    shell = {"V": V, "T": T, "obj": np.zeros(n, int), "kind": np.ones(n, int), "cls": np.zeros(n, np.uint8), "col": np.zeros(n, int),
             "group": np.arange(n) // 2, "col_keys": ["roof"]}

    class R:
        art_a = SimpleNamespace(styles={0: SimpleNamespace(roof=(100, 100, 100))})
        _painted, _paint_of = Renderer._painted, lambda self, b: None

        def _shade_buildings_a(self, mi, ti, P, nrm, base, px, py, cls, obj):
            self._paint = self.paint_by_texel
            drawn = np.repeat(90.0 + 20 * (np.floor(P[:, :1] * 3) % 2), 3, axis=1)                         # courses
            return self._painted(P, px, py, drawn, shell["kind"][ti], obj, np.zeros(len(P), int), nrm), cls

    monkeypatch.setattr(world, "colour_of", lambda k: (1, 2, 3))
    made = []
    for most in (10 ** 9, 300):
        monkeypatch.setattr(world, "SLICE", most)
        P = world.Paints.__new__(world.Paints)
        P.R, P.painted, P.shell, P.opn, P.of_shell, P.of_open = R(), True, shell, {}, of, None
        P.R.paint_by_texel = world.Texels()
        got = {}
        monkeypatch.setattr(world, "add_chart", lambda out, V, T, c, *a, **k: got.__setitem__(tuple(c.rows), c.rgb.copy()))
        world.draw_building(P, shell, 0, np.arange(n), np.arange(n), 0, None, (0, 0))
        made.append(got)
    whole, cut = made
    assert whole.keys() == cut.keys() and all(np.array_equal(whole[k], cut[k]) for k in whole)
    assert (whole[(6, 7)] == [200, 90, 70]).all()                              # the middle colour of the painted roofs, plain
    assert np.ptp(whole[(0, 1)], axis=0).max() > 0                             # a painted roof has its courses


def test_a_wall_longer_than_a_sheet_is_halved_and_stays_whole():
    V, T = quad(600.0, 23.0)
    with pytest.raises(ValueError, match="sheet"):
        bake.charts_of(V, T[:1], np.zeros(1, int))
    v, t, of = bake.shorten(V, T)
    area = lambda V, T: np.linalg.norm(np.cross(V[T[:, 1]] - V[T[:, 0]], V[T[:, 2]] - V[T[:, 0]]), axis=1) / 2      # noqa: E731
    assert np.allclose(np.bincount(of, area(v, t)), area(V, T)) and set(of) == {0, 1}
    n = np.cross(v[t[:, 1]] - v[t[:, 0]], v[t[:, 2]] - v[t[:, 0]])
    assert (n[:, 1] < 0).all()                                                  # each half faces as its whole did
    cs = bake.charts_of(v, t, np.zeros(len(t), int))
    assert max(max(c.w, c.h) for c in cs) <= bake.SHEET
    same = quad(20.0, 9.0)
    assert bake.shorten(*same)[1] is same[1]


def tile(seed=5):
    """A tile's arrays: ground with a shade, a river across it, a road over both, and a corner outside the area."""
    rng = np.random.default_rng(seed)
    n = 512
    smooth = lambda lo, hi: (lo + (hi - lo) * (0.5 + 0.5 * np.sin(np.arange(n) / rng.uniform(30, 60))[:, None, None]) * np.ones((n, n, 3)))    # noqa: E731
    on = np.add.outer(np.arange(n), np.arange(n)) > 150
    gr, rl = smooth(90, 200).astype(np.uint8), smooth(200, 255).astype(np.uint8)
    wt, tr = np.zeros((n, n, 4), np.uint8), np.zeros((n, n, 4), np.uint8)
    wt[200:260], tr[:, 300:340] = (40, 110, 160, 255), (120, 118, 110, 255)
    wt[~on], tr[~on] = 0, 0
    sid = np.where(on[..., None], np.array([1, 2, 3]), 0)
    return plan.merge(gr, rl, wt, tr, np.where(on, 6, 0).astype(np.uint8), sid, on)


def test_a_lean_tile_gives_every_layer_back():
    """What the shader makes of a lean tile with ways or water off (three/shaders.ts GROUND_FS) is the layer as it was drawn."""
    from PIL import Image
    import io
    a, k = tile(), plan.lean(tile())
    seen, shade, g, w = (np.asarray(Image.open(io.BytesIO(plan.avif(k[f])))).astype(float) for f in ("c.avif", "r.avif", "g.avif", "w.avif"))
    top = a["d.bin"][..., 0] // plan.FAR_K
    on = top > 0
    ground = np.where(g[..., 3:] > 127, g[..., :3], np.minimum(seen / shade * 255, 255))
    assert np.abs(ground - a["g.webp"])[on].max() <= 12 and np.abs(ground - a["g.webp"])[on].mean() < 1.5
    water = np.where((top == 3)[..., None], seen, w[..., :3])
    wet = a["w.webp"][..., 3] > 127
    assert ((top == 3) | (w[..., 3] > 127))[wet].all() and np.abs(water - a["w.webp"][..., :3])[wet].mean() < 1.5
    assert np.abs(seen - a["t.webp"][..., :3])[top == 4].mean() < 1.5
    assert plan.has(a) == 3 and "t.avif" not in k


def test_nothing_foreign_stands_past_the_areas_edge():
    k = plan.lean(tile())
    assert k["c.avif"][0, 0].min() > 60                        # outside the area: its nearest ground, not black
