"""What a large area needs besides (spec: v2/docs/specs/three-viewer.md rule 15): its shadow map, its terrain and its night windows
in pages, and the whole of it once more in few triangles, for a view from afar."""
from __future__ import annotations

import tempfile
import zlib
from pathlib import Path
from types import SimpleNamespace

import numpy as np

from v2.layers.common import CLASS, pack_bin
from v2.three import bake
from v2.three.crew import together
from v2.three.trees import TUFT
from v2.three.world import BLOCK_M, grouped

PAGE = 512                         # cells a side of a page of a grid
WHOLE = 4096                       # a grid no longer than this is one file
BOX = 32                           # cells of the terrain a side of a box that knows its lowest and highest
WINDOWS_M = 256.0                  # a page of night windows, on the ground
FAR_M = 512.0                      # a block of the far view
FAR_SCALE = 0.13                   # under this many screen pixels a map pixel the far view is drawn
# the least triangle (m2) of a kind that is in the far view, where a pixel is over half a metre: 2 m2 keeps 97 parts in
# a hundred of the walls and roofs (the test area), and leaves out what a dormer or a chimney is made of
SMALL_M2 = {"building": 2.0, "roof": 2.0, "part": 4.0, "window": np.inf, "door": np.inf, "shopfront": np.inf, "parapet": np.inf}
OTHERS_M2 = 0.4
WOOD_K = 8                         # what a trunk is to the light (trees.build)


# ------------------------------------------------------------------------------------------------ shadows
_BAND = None


def _low(job):
    """A band's grids on disk, and the greatest unit each height wants (light.encode_bands, first pass)."""
    from v2.layers.light import UNITS, build_heightmap
    R, (x, y, step, (h, w), base), folder, rows, fields = _BAND
    low, end = max(job - 1, 0), min(job + rows, h)
    hm = build_heightmap(R, grid=(x, y + step * low, step, (min(h, end + 1) - low, w), base))
    keep = slice(job - low, end - low)
    np.savez(folder / f"{job}.npz", **{k: getattr(hm, k)[keep] for k in fields})
    return {k: hm.units[k] for k in UNITS}


def shadow_map(R, workers, tmp, rows=PAGE):
    """light.build_heightmap, in bands where the area is large, with every band in the same units; its two pictures."""
    global _BAND
    from v2.layers import light
    spec = light.grid_spec(R)
    x, y, step, (h, w), base = spec
    if max(h, w) <= WHOLE:
        hm = light.build_heightmap(R)
        return hm, *hm.encode()
    fields = ("terrain", "b_top", "b_cov", "s_top", "s_bot", "s_cov", "t_top", "t_bot")
    R.hf, R.building_shell, R.tree_geo                                                          # (made once, before the split)
    with tempfile.TemporaryDirectory(dir=tmp) as t:
        _BAND = R, spec, Path(t), rows, fields
        bands = list(range(0, h, rows))
        got = list(together(_low, bands, min(workers, 12)))          # (a band of the city takes some 2 GB)
        _BAND = None
        units = {k: max(g[k] for g in got) for k in light.UNITS}
        A = np.empty((h, w, 4), np.uint8)
        B = np.empty_like(A)
        for i in bands:
            end = min(i + rows, h)
            hm = light.HeightMap(x, y + step * i, step, (end - i, w), base, units)
            with np.load(Path(t) / f"{i}.npz") as f:
                for k in fields:
                    setattr(hm, k, f[k])
            A[i:end], B[i:end] = hm.encode()
    return SimpleNamespace(e0=x, n0=y, step=step, shape=(h, w), zbase=base, units=units,
                           encoding=lambda: {**light.LIGHT["heightmap"], **units}), A, B


# ------------------------------------------------------------------------------------------------ the terrain
def pages(folder, a, name="", side=PAGE):
    """A grid in pages, whole and at every second, fourth ... cell, until four pages a side hold it (stages.shadow_pages)."""
    folder.mkdir(parents=True, exist_ok=True)
    stride = 1
    while True:
        s = side * stride
        for y in range(0, a.shape[0], s):
            for x in range(0, a.shape[1], s):
                (folder / f"{stride}_{x // stride}_{y // stride}{name}.bin").write_bytes(pack_bin(a[y:y + s:stride, x:x + s:stride]))
        if max(a.shape[:2]) <= side * stride * 4:
            return side
        stride *= 2


def boxes(q, side=BOX):
    """The lowest and the highest of each box of cells and of the row and column past it (a mesh reaches over them)."""
    h, w = q.shape
    out = np.empty((-(-h // side), -(-w // side), 2), q.dtype)
    for i in range(out.shape[0]):
        for j in range(out.shape[1]):
            b = q[max(i * side - 1, 0):(i + 1) * side + 1, max(j * side - 1, 0):(j + 1) * side + 1]
            out[i, j] = b.min(), b.max()
    return out


# ------------------------------------------------------------------------------------------------ night windows
def window_pages(folder, win, side=WINDOWS_M):
    """The windows by the square of ground they stand on, each with its number in the whole, which says when it is lit.
    (layers/stages.py parts them by the first camera's picture, which is no help to a camera that turns.)"""
    folder.mkdir(parents=True, exist_ok=True)
    rows = np.column_stack([win, np.arange(len(win))]).astype("<f4")
    rows = rows[rows[:, 5] > 0]                                            # (a row that only keeps the count has no size)
    at = np.floor((rows[:, :2] + rows[:, 3:5] / 2) / side).astype(int)
    names = []
    for (i, j), r in grouped(at):
        names.append(f"{i}_{j}")
        (folder / f"{i}_{j}.bin").write_bytes(zlib.compress(rows[r].tobytes()))
    return {"m": side, "pages": names}


# ------------------------------------------------------------------------------------------------ from afar
LEAST = np.full(256, OTHERS_M2)
for _k, _m in SMALL_M2.items():
    LEAST[CLASS[_k]] = _m
_FAR = None


def simple(v):
    """A block's vertices without what is too small to see from afar. What had a picture has
    its mean colour, which its vertices carry."""
    t = v.reshape(-1, 3)
    a, b, c = (t["pos"][:, i].astype(float) for i in range(3))
    n = np.cross(b - a, c - a)
    area = np.linalg.norm(n, axis=1) / 2
    t = blended(t, n / np.maximum(2 * area, 1e-9)[:, None], area)
    t = t[area > LEAST[t["meta"][:, 0, 2]]]
    sheet = t["col"][..., 3] == bake.MAT["sheet"]
    t["col"][..., 3][sheet] = bake.MAT["flat"]
    t["uv"][sheet] = 0
    return t.reshape(-1)


def blended(t, n, area):
    """Each wall in one colour, with its windows' and doors' in it by their share of it: what is left of a front whose
    windows are a pixel wide. A wall: what one building has in one plane."""
    t, cls = t.copy(), t["meta"][:, 0, 2]
    wall, hole = cls == CLASS["building"], np.isin(cls, [CLASS[k] for k in ("window", "door", "shopfront")])
    on = np.flatnonzero((wall | hole) & (area > 0))
    side = np.where((n[:, 0] > 1e-3) | ((np.abs(n[:, 0]) <= 1e-3) & (n[:, 1] > 0)), 1, -1)[:, None] * n             # (which way round a triangle runs says nothing)
    off = (t["pos"].astype(float).mean(1) * side).sum(1)
    key = np.column_stack([t["ext"][:, 0, 0], np.round(side * 10), np.round(off)])
    for _, r in grouped(key[on]):
        r = on[r]
        w, h = r[wall[r]], r[hole[r]]
        if not len(w):
            continue
        mean = lambda q: (t["col"][q, 0, :3] * area[q, None]).sum(0) / area[q].sum()                                # noqa: E731
        c = mean(w)
        if len(h):
            s = min(area[h].sum() / area[w].sum(), 1.0)
            c = c * (1 - s) + mean(h) * s
        t["col"][w, :, :3] = np.round(c)
    return t


def _far(job):
    folder, name = _FAR
    (i, j), recs = job
    at, parts = np.array([i * FAR_M, j * FAR_M]), []
    for r in recs:
        if not r["n"]:
            continue
        v = simple(np.frombuffer(zlib.decompress((folder / f"{r['f']}.v").read_bytes()), bake.VERTEX))
        v["pos"][:, :2] += (np.array(r["o"]) - at).astype("f4")
        parts.append(v)
    v = np.concatenate(parts) if parts else np.zeros(0, bake.VERTEX)
    return record(folder, f"{name}_{i}_{j}", at, v, np.zeros(0, TUFT))


def _shares(job):
    folder, recs = job
    return [len(simple(np.frombuffer(zlib.decompress((folder / f"{r['f']}.v").read_bytes()), bake.VERTEX))) if r["n"] else 0 for r in recs]


def far_shares(folder, blocks, far, workers):
    """Which of a far block's vertices stand for which block of the near view (far_blocks puts them one after another):
    for each far block, by its name, [cell, vertices] in their order. A cell: the near block's square of BLOCK_M in the far one, row by
    row from the south-west. The viewer draws the far block in the place of a near one that has not arrived."""
    at = np.floor((np.array([b["o"] for b in blocks]) + 1e-6) / FAR_M).astype(int)
    jobs, known = [(k, [blocks[r] for r in rows]) for k, rows in grouped(at)], {b["f"]: b["n"] for b in far}
    out, side = {}, round(FAR_M / BLOCK_M)
    for (k, recs), counts in zip(jobs, together(_shares, [(folder, recs) for _, recs in jobs], workers)):
        name = f"far_{int(k[0])}_{int(k[1])}"
        if sum(counts) != known.get(name, 0):
            raise ValueError(f"{name}: {sum(counts)} vertices, and it has {known.get(name, 0)}")
        cells = [np.floor((np.array(r["o"]) + 1e-6) / BLOCK_M).astype(int) - np.array(k) * side for r in recs]
        if name in known:
            out[name] = [[int(c[1] * side + c[0]), n] for c, n in zip(cells, counts) if n]
    return out


def record(folder, stem, at, v, t):
    """A far block's files and its line in the index (export.write_pieces); None where it is empty."""
    box = []
    if len(v):
        box += [v["pos"].min(0), v["pos"].max(0)]
    if len(t):
        bake.write_deflated(folder / f"{stem}.t", t)
        r = np.column_stack([t["r"], t["r"], t["b"]])
        box += [(t["c"] - r).min(0), (t["c"] + r).max(0)]
    if not box:
        return None
    bake.write_deflated(folder / f"{stem}.v", v)                          # (the viewer asks for it of every block)
    return {"f": stem, "o": [float(x) for x in at], "lo": np.round(np.min(box, 0), 2).tolist(), "hi": np.round(np.max(box, 0), 2).tolist(),
            "n": len(v), "runs": [[0, len(v)]], "sheets": [], "t": len(t)}


def far_blocks(folder, blocks, workers, name="far"):
    """All that stands but the trees, from the blocks as they were written."""
    global _FAR
    _FAR = folder, name
    at = np.floor((np.array([b["o"] for b in blocks]) + 1e-6) / FAR_M).astype(int)
    jobs = [((int(k[0]), int(k[1])), [blocks[r] for r in rows]) for k, rows in grouped(at)]
    return [r for r in together(_far, jobs, workers) if r]


def crowns(g, tufts_of):
    """One ball a tree in place of its tufts: over the box they fill, in their mean tone. As TUFT rows in LUREF metres
    (float64 centres beside them), and their trees."""
    v, C = tufts_of(g), g["C"]
    order = np.argsort(g["tree"], kind="stable")
    tree = g["tree"][order]
    first = np.append(0, np.flatnonzero(np.diff(tree)) + 1)
    r = np.column_stack([g["r"], g["r"], g["b"]])
    lo, hi = np.minimum.reduceat((C - r)[order], first), np.maximum.reduceat((C + r)[order], first)
    clump = np.where(g["kind"] == 1, 1e-3, 1.0)[order]                    # (the dark inside is not what is seen)
    n = np.add.reduceat(clump, first)
    mean = lambda k: np.add.reduceat(v[k][order][:, :3] * clump[:, None], first) / n[:, None]    # noqa: E731
    out = np.zeros(len(first), TUFT)
    half = (hi - lo) / 2
    out["r"], out["b"] = half[:, :2].mean(1) * 0.92, half[:, 2]
    out["light"][:, :3], out["dark"] = np.round(mean("light")), v["dark"][order][first]
    out["id"][:, 0], out["id"][:, 1] = tree[first] % 65521 + 1, 1
    return out, (lo + hi) / 2


def bare_trees(wood):
    """The leafless trees of a winter's set, each an upright stroke of its bark's colour as high as the tree: what its
    trunk and boughs come to where a pixel is a metre."""
    from v2.layers import tree_forms
    from v2.three.world import colour_of
    e, n, base, _, leafless, h, _, _, sp, _ = wood
    on = np.flatnonzero(leafless)
    names, of = np.unique(np.asarray(tree_forms.table()["trunk"])[sp[on]], return_inverse=True)
    bark = np.array([colour_of(f"trees.{k}") for k in names]).reshape(-1, 3)[of.ravel()]
    v = np.zeros(len(on), TUFT)
    v["r"], v["b"] = np.clip(0.05 * h[on], 0.35, 0.8), h[on] / 2
    v["light"][:, :3], v["dark"][:, :3], v["dark"][:, 3] = np.round(bark), np.round(bark * 0.6), WOOD_K
    v["id"][:, 0], v["id"][:, 1] = on % 65521 + 1, 1
    return v, np.column_stack([e[on], n[on], base[on] + h[on] / 2])


def far_trees(folder, name, g, tufts_of):
    if g is None:
        return []
    sets = [crowns(g, tufts_of)] if len(g["tree"]) else []
    if "wood" in g and np.any(g["wood"][4]):
        sets.append(bare_trees(g["wood"]))
    if not sets:
        return []
    v, C = (np.concatenate([q[i] for q in sets]) for i in (0, 1))
    out = []
    for (i, j), r in grouped(np.floor(C[:, :2] / FAR_M).astype(int)):
        at, q = np.array([i * FAR_M, j * FAR_M]), v[r]
        q["c"] = C[r] - np.array([*at, 0.0])
        out.append(record(folder, f"far-{name}_{i}_{j}", at, np.zeros(0, bake.VERTEX), q))
    return out
