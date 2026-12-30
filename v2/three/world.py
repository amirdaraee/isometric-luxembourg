"""What stands, as triangles in blocks, and the buildings among it (spec: v2/docs/specs/three-viewer.md rules 2 to 4)."""
from __future__ import annotations

from collections import defaultdict
from functools import cached_property

import numpy as np
import shapely
from shapely.strtree import STRtree

from v2.layers import geometry as G
from v2.layers.render import Renderer, colour_of
from v2.three.bake import PAD, TEXEL, UNCUT, charts_of, fill, shorten, vertices

BLOCK_M = 64.0                     # things stand in square blocks of ground this wide, loaded and culled as one
SLICE = 400_000                    # texels coloured in one call: the drawing code holds over a kilobyte for each
NEAR_M, FACE_COS = 0.4, 0.93       # a photo's surface is a triangle's own: this near its plane, facing its way
L = {"relief": 2, "transport": 4, "buildings": 5, "structures": 6, "trees": 7}


class Texels:
    """Stands for the area's photo paint while a sheet is drawn: the renderer asks by a pixel's place, which here is
    the texel's number, and gets the colour of the surface the texel lies on."""

    def __init__(self):
        self.rgb, self.lent, self.number = np.zeros((0, 3)), None, None

    def at(self, px, py, depth, tol):
        i = np.searchsorted(self.number, np.asarray(px).astype(np.int64))
        c = self.rgb[i]
        ok = np.isfinite(c).all(-1)
        c = np.where(ok[..., None], c, 0.0)
        # a lent colour is laid on plain: it is no surface's own, so the drawing puts no slates on it
        return c.copy(), c if self.lent is None else np.where(self.lent[i][..., None], np.inf, c), ok


class Whole(Renderer):
    """The renderer, asked for what stands: its meshes and their colours, not its pictures."""
    paint_by_texel = None

    @property
    def _paint(self):
        return self.paint_by_texel

    @cached_property
    def deck_portals(self):
        return G.portal_mesh(self.scene, ceiling=self.deck_ceiling)

    def _paint_of(self, b):
        return self.wall_of.get(b)

    wall_of: dict = {}


class Surfaces:
    """The photo paint's surfaces (planes.py), found again by place."""

    def __init__(self, file, origin):
        with np.load(file) as z:
            self.P = z["P"].astype(float) + np.array([*origin, 0.0])
            self.rgb = z["rgb"].astype(float)
        self.n, area = _normals(self.P)
        ok = np.isfinite(self.rgb).all(1) & (area > 1e-6)
        self.P, self.rgb, self.n = self.P[ok], self.rgb[ok], self.n[ok]
        lo, hi = self.P[..., :2].min(1), self.P[..., :2].max(1)
        self.tree = STRtree(shapely.box(lo[:, 0], lo[:, 1], hi[:, 0], hi[:, 1]))

    def colours(self, V, T, bld):
        """The colour of each triangle's surface, NaN where the paint has none there."""
        out = np.full((len(T), 3), np.nan)
        tri = V[T]
        n, _ = _normals(tri)
        # four places on each triangle, and the surface most of them lie on
        W = np.array([[1, 1, 1], [4, 1, 1], [1, 4, 1], [1, 1, 4]], float)
        W /= W.sum(1, keepdims=True)
        pts = np.einsum("kc,tcx->tkx", W, tri)
        for _, rows in grouped(bld):
            q = tri[rows].reshape(-1, 3)
            cand = self.tree.query(shapely.box(q[:, 0].min() - .5, q[:, 1].min() - .5, q[:, 0].max() + .5, q[:, 1].max() + .5))
            if not len(cand):
                continue
            A, e1, e2, cn = self.P[cand, 0], self.P[cand, 1] - self.P[cand, 0], self.P[cand, 2] - self.P[cand, 0], self.n[cand]
            d11, d12, d22 = (e1 * e1).sum(1), (e1 * e2).sum(1), (e2 * e2).sum(1)
            det = np.maximum(d11 * d22 - d12 * d12, 1e-12)
            for part in np.array_split(rows, max(1, len(rows) * len(cand) // 1_000_000)):
                same = np.abs(n[part] @ cn.T) > FACE_COS                                  # (t, c)
                best = np.full((len(part), 4), -1)
                for k in range(4):
                    r = pts[part, k][:, None, :] - A[None]
                    dist = np.abs((r * cn[None]).sum(-1))
                    r1, r2 = (r * e1[None]).sum(-1), (r * e2[None]).sum(-1)
                    u, v = (d22 * r1 - d12 * r2) / det, (d11 * r2 - d12 * r1) / det
                    ok = same & (dist < NEAR_M) & (u > -0.02) & (v > -0.02) & (u + v < 1.02)
                    dist = np.where(ok, dist, np.inf)
                    j = dist.argmin(1)
                    best[:, k] = np.where(np.isfinite(dist[np.arange(len(part)), j]), j, -1)
                for i, t in enumerate(part):
                    got = best[i][best[i] >= 0]
                    if len(got):
                        c, m = np.unique(self.rgb[cand[got]], axis=0, return_counts=True)
                        out[t] = c[m.argmax()]
        return out


def grouped(key):
    """(a value, its rows in order) for every value of `key`, in order: numbers (n,), or rows of numbers (n, k). Asked
    once for all, where a search of the whole for each value grows with the square of the area."""
    key = np.asarray(key)
    if not len(key):
        return
    k = key.reshape(len(key), -1)
    order = np.lexsort(k.T[::-1])
    s = k[order]
    for r in np.split(order, np.flatnonzero((s[1:] != s[:-1]).any(1)) + 1):
        yield key[r[0]], r


def _normals(tri):
    c = np.cross(tri[:, 1] - tri[:, 0], tri[:, 2] - tri[:, 0])
    a = np.linalg.norm(c, axis=1)
    return c / np.maximum(a, 1e-12)[:, None], a / 2


class Pieces:
    """What stands, by the block it stands in: ready vertices, and charts whose colours want a sheet."""

    def __init__(self):
        self.plain, self.charts = defaultdict(list), defaultdict(list)

    @staticmethod
    def block(e, n):
        return int(np.floor(e / BLOCK_M)), int(np.floor(n / BLOCK_M))

    @staticmethod
    def origin(b):
        return np.array([b[0] * BLOCK_M, b[1] * BLOCK_M, 0.0])

    def put(self, V, T, col, mat, meta, bias=0.0, ext=None, uv=None, nrm=None, by=None):
        """Triangles with a colour each. `by`: the place that says each one's block (else its own middle)."""
        nrm = _normals(V[T])[0] if nrm is None else nrm
        cen = V[T].mean(1)[:, :2] if by is None else by
        ij = np.floor(cen / BLOCK_M).astype(int)
        n = len(T)
        col, mat, meta, bias = (np.broadcast_to(a, s) for a, s in ((col, (n, 3)), (mat, (n,)), (meta, (n, 4)), (bias, (n,))))
        ext = np.zeros((n, 2)) if ext is None else np.broadcast_to(ext, (n, 2))
        for b, r in grouped(ij):
            b = (int(b[0]), int(b[1]))
            self.plain[b].append(vertices(V, T, r, self.origin(b), nrm[r], col[r], mat[r], meta[r], bias[r],
                                          None if uv is None else uv[r], ext[r]))


def add_chart(out, V, T, c, nrm, meta, bias, obj, alpha=None, block=None):
    """A filled chart with its colours: onto the block's sheets, or, of one colour, as plain triangles."""
    rows = c.rows
    if alpha is None and len(c.rgb) and np.ptp(c.rgb, axis=0).max() <= 2:
        cen = V[T[rows]].reshape(-1, 3).mean(0)[:2] if block is None else block
        out.put(V, T[rows], np.median(c.rgb, axis=0), 0, meta, bias, np.column_stack([obj, np.zeros(len(rows))]), nrm=nrm,
                by=np.tile(cen, (len(rows), 1)))
        return
    cen = V[T[rows]].reshape(-1, 3).mean(0)[:2] if block is None else block
    c.n = (V, T, nrm, meta, bias, obj, alpha)
    out.charts[Pieces.block(*cen)].append(c)


# ------------------------------------------------------------------------------------------------ buildings
class Paints:
    """The buildings' colours: the drawing code's own (Renderer._shade_buildings_a), at texels in place of pixels."""

    def __init__(self, R, surfaces, keep=None):
        """keep: a file for the triangles' colours, found once (Surfaces.colours) and read after."""
        self.R = R
        shell, opn = R.building_meshes
        self.shell, self.opn = shell, opn
        self.painted = surfaces is not None
        if self.painted:
            if keep is None or not keep.exists():
                S = surfaces()
                self.of_shell = S.colours(shell["V"], shell["T"], shell["obj"])
                self.of_open = S.colours(opn["V"], opn["T"], opn["obj"]) if len(opn["T"]) else np.zeros((0, 3))
                if keep is not None:
                    np.savez(keep, shell=self.of_shell, open=self.of_open)
            else:
                with np.load(keep) as z:
                    self.of_shell, self.of_open = z["shell"], z["open"]
            wall = (shell["kind"] == 2) & np.isfinite(self.of_shell).all(1)
            _, area = _normals(shell["V"][shell["T"]])
            R.wall_of = {}
            on = np.flatnonzero(wall)
            for b, r in grouped(shell["obj"][on]):                # a building's commonest wall colour, by area
                r = on[r]
                c, i = np.unique(self.of_shell[r], axis=0, return_inverse=True)
                R.wall_of[int(b)] = c[np.bincount(i.ravel(), area[r]).argmax()]
            R.paint_by_texel = Texels()

    @cached_property
    def short(self):
        """The shell and the openings with no triangle longer than a sheet, and whose part each one is."""
        out = []
        for M in (self.shell, self.opn):
            V, T, of = shorten(M["V"], M["T"])
            if len(T) > len(M["T"]):
                M = {k: v[of] if isinstance(v, np.ndarray) and k not in ("V", "T") and len(v) == len(M["T"]) else v for k, v in M.items()} | {"V": V, "T": T}
            out.append((M, of))
        return out

    @cached_property
    def rows(self):
        """The triangles of each building: of the shell, and of `short`'s two meshes."""
        return [{int(b): r for b, r in grouped(M["obj"])} for M in (self.shell, *(M for M, _ in self.short))]

    @cached_property
    def normals(self):
        return [_normals(M["V"][M["T"]])[0] for M, _ in self.short]

    def shade(self, mi, parent, P, nrm, base, cls, obj, number=None, src=None, lent=None):
        """The colours at places P on triangles `parent` of the shell (mi 0) or the openings (1). Of a slice:
        `number`, the texels' numbers in the whole (rising); `src`, `lent`: a colour a triangle and whether it is
        lent (`lend`), in place of the paint's own."""
        n = len(P)
        px = np.arange(n) if number is None else number
        if self.painted:
            t = self.R.paint_by_texel
            t.number, t.rgb = px, ((self.of_shell if mi == 0 else self.of_open) if src is None else src)[parent]
            t.lent = None if lent is None else lent[parent]
        return self.R._shade_buildings_a(np.full(n, mi), parent, P, nrm, base, px, px, cls, obj)[0]

    def lend(self, parent, up, count):
        """What Renderer._painted does for a roof the paint did not reach, over one whole building: it takes the
        middle colour of the building's painted surfaces that face its way. For triangles of the shell, their normals
        and their texels' count: the shell's colours, and which triangles' are lent."""
        src, lent = self.of_shell.copy(), np.zeros(len(self.of_shell), bool)
        ok = np.isfinite(src[parent]).all(1)
        key = np.round(up * 6).astype(np.int64)
        hid = ~ok & (self.shell["kind"][parent] == 1) & (count > 0)
        for q in np.unique(key[hid], axis=0):
            same = (key == q).all(1)
            r = np.flatnonzero(same & ok & (count > 0))
            n = count[r].sum()
            if n >= 24:
                src[parent[same & hid]] = [_median(src[parent[r], k], count[r]) for k in range(3)]
                lent[parent[same & hid]] = True
        return src, lent


def _median(v, n):
    """The median of values v, each there n times."""
    i = np.argsort(v)
    upto = np.cumsum(n[i])
    a, b = np.searchsorted(upto, [(upto[-1] - 1) // 2, upto[-1] // 2], side="right")
    return (v[i[a]] + v[i[b]]) / 2


def slices(n, kind=None, most=None):
    """0..n in runs of `most`, each rising. `kind`: a number a texel; texels of one kind stay in one run."""
    most = SLICE if most is None else most
    if n <= most:
        return [np.arange(n)]
    if kind is None:
        return [np.arange(i, min(i + most, n)) for i in range(0, n, most)]
    order = np.argsort(kind, kind="stable")
    ends = np.append(np.flatnonzero(np.diff(kind[order])) + 1, n)
    out, a = [], 0
    for e, after in zip(ends, np.append(ends[1:], n + most + 1)):
        if after - a > most:
            out.append(np.sort(order[a:e]))
            a = e
    return out


def draw_building(paints, M, mi, rows, parent, flags, out, block, nrm=None, k=1):
    """One building's part of a mesh (its shell or its openings), every chart coloured in one call."""
    if not len(rows):
        return
    V, T = M["V"], M["T"]
    n = _normals(V[T])[0] if nrm is None else nrm
    colours = np.array([colour_of(c) for c in M["col_keys"]])
    # a chart is one surface of one colour of paint
    src = paints.of_shell if mi == 0 else paints.of_open
    tone = np.zeros(len(rows), np.int64)
    if paints.painted:
        tone = np.unique(np.nan_to_num(src[parent[rows]], nan=-1.0), axis=0, return_inverse=True)[1].ravel()
    key = np.unique(np.column_stack([M["group"][rows], tone, np.broadcast_to(flags, len(M["T"]))[rows]]), axis=0, return_inverse=True)[1].ravel()
    sub = {"V": V, "T": T[rows]}
    cs = [fill(c) for c in charts_of(V, sub["T"], key)]
    if not cs:
        return
    tri = np.concatenate([rows[c.tri].astype(np.int32) for c in cs])
    at = np.cumsum([0] + [len(c.tri) for c in cs])
    chart = np.repeat(np.arange(len(cs), dtype=np.int32), np.diff(at))
    x, y = (np.concatenate([getattr(c, k).astype(np.int32) for c in cs]) for k in ("x", "y"))
    o, a_, b_ = (np.array([getattr(c, k) for c in cs]) for k in ("o", "a", "b"))
    up = lambda r: n[r] * np.where(n[r, 2] < 0, -1.0, 1.0)[:, None]                # a roof faces up       # noqa: E731
    what = None if mi == 0 else paints.opn.get("spec")                            # a drawn opening's kind: one wall colour each
    runs = slices(len(tri), None if what is None else what[parent[tri]])
    lent = (None, None)
    if len(runs) > 1 and mi == 0 and paints.painted:
        some, back = np.unique(parent[rows], return_index=True)
        # a triangle cut in parts (cuts.py) counts with all its parts' texels
        count = np.bincount(np.searchsorted(some, parent[tri]), minlength=len(some))
        lent = paints.lend(some, up(rows[back]), count)
    rgb = np.empty((len(tri), 3), np.uint8)
    for r in runs:
        t, c = tri[r], chart[r]
        P = o[c] + ((x[r] + 0.5 - PAD) * TEXEL)[:, None] * a_[c] + ((y[r] + 0.5 - PAD) * TEXEL)[:, None] * b_[c]       # bake.places
        rgb[r] = np.clip(np.round(paints.shade(mi, parent[t], P, up(t), colours[M["col"][t]].astype(float), M["cls"][t].copy(),
                                               M["obj"][t], r, *lent)), 0, 255)
    bias = M.get("bias")
    for c, a, b in zip(cs, at[:-1], at[1:]):
        c.rgb = rgb[a:b]
        own = rows[c.rows]
        c.rows = own
        meta = np.column_stack([np.full(len(own), L["buildings"]), np.full(len(own), k), M["cls"][own], np.broadcast_to(flags, len(M["T"]))[own]])
        add_chart(out, V, T, c, n[own], meta, np.zeros(len(own)) if bias is None else -bias[own], M["obj"][own], block=block)


class FaceOn:
    """The drawing thins a roof's courses where its camera sees the roof edge on; a sheet is seen face on. Its palette
    is asked once a colour here, not once a texel (it was three quarters of the time)."""

    def __enter__(self):
        from v2.layers import art_a
        self.was = art_a.RIGHT, art_a.UP, art_a.VIEW, art_a.B
        art_a.RIGHT = art_a.UP = np.zeros(3)
        art_a.VIEW = np.array([0.0, 0.0, -1.0])
        ask, known = art_a.B, {}

        def once(name):
            if name not in known:
                known[name] = ask(name)
                known[name].flags.writeable = False
            return known[name]
        art_a.B = once

    def __exit__(self, *_):
        from v2.layers import art_a
        art_a.RIGHT, art_a.UP, art_a.VIEW, art_a.B = self.was


NO_ROWS = np.zeros(0, np.int64)


def building_blocks(shell):
    """{block: the buildings that stand in it}, a building in the block of its box's middle."""
    out = defaultdict(list)
    for b, rows in grouped(shell["obj"]):
        out[Pieces.block(*middle(shell, rows))].append(int(b))
    return out


def middle(shell, rows):
    """The middle of the box of a building, given its triangles."""
    q = shell["V"][shell["T"][rows]].reshape(-1, 3)[:, :2]
    return (q.min(0) + q.max(0)) / 2


def buildings(paints, which, out, own_flag=()):
    """Some buildings' walls, roofs and openings. own_flag: the buildings a cutaway replaces (their rows are marked,
    so the viewer leaves them out while it is on)."""
    shell, short = paints.shell, paints.short
    with FaceOn():
        for b in which:
            flag = UNCUT if b in own_flag else 0
            block = middle(shell, paints.rows[0][b])
            for mi, (M, parent) in enumerate(short):
                draw_building(paints, M, mi, paints.rows[1 + mi].get(b, NO_ROWS), parent, flag, out, block, nrm=paints.normals[mi])
