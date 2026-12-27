"""Writing a layer's tile set: zoom 0 from the renderer (in parallel), then the zoom pyramid, then index.json.

Zoom z > 0 is made from the four tiles of zoom z - 1 below it: colour by the mean of the pixels that hold something,
the geometry (depth, normal, class, ids) from the nearest of the four pixels, never averaged (layer-08-buffers.md).
"""
from __future__ import annotations

import gc
import hashlib
import json
import math
import multiprocessing
import sys
from concurrent.futures import ProcessPoolExecutor
from contextlib import nullcontext
from pathlib import Path

import numpy as np

from v2.layers.common import EMPTY, TILE, Tile, oct_decode, pack_bin, read_tile, unpack_bin, write_tile

_R = None
WARM_TILES = 40           # tiles tried, at most, for one that holds something before the workers are forked


def _init(scene_folder, ground_osm, transport_osm, omit):
    global _R
    from v2.layers.common import Scene
    from v2.layers.render import Renderer
    _R = Renderer(Scene(Path(scene_folder)), Path(ground_osm) if ground_osm else None,
                  Path(transport_osm) if transport_osm else None, frozenset(omit))


CHANNELS = ("c.webp", "g.bin", "k.bin", "i.bin", "h.bin")


def _sums(folder, name):
    return {ext: hashlib.sha256(path.read_bytes()).hexdigest() for ext in CHANNELS
            if (path := folder / f"{name}.{ext}").is_file()}


def _render_one(args):
    fn, tile, folder, q = args
    stage = folder.parent.parent
    receipt = None
    if stage.name.endswith(".part"):
        receipts = stage.with_suffix(".receipts")
        receipts.mkdir(exist_ok=True)
        receipt = receipts / tile.name
        if receipt.is_file():
            try:
                saved = json.loads(receipt.read_text())
                if saved["files"] == _sums(folder, tile.name):
                    return tile.name, saved["depth"]
            except (ValueError, KeyError, TypeError):
                pass
        for ext in CHANNELS:
            (folder / f"{tile.name}.{ext}").unlink(missing_ok=True)
    out = fn(_R, tile)
    depth = None if out is None else out(folder, tile, q)
    if receipt:
        temp = receipt.with_suffix(".tmp")
        temp.write_text(json.dumps({"depth": depth, "files": _sums(folder, tile.name)}, allow_nan=False))
        temp.replace(receipt)
    return tile.name, depth


def shares_memory() -> bool:
    """Whether workers can be forked from a process that holds the scene. On Linux only: a forked process on macOS may
    crash in the system's own libraries, so there every worker loads its own scene."""
    return sys.platform.startswith("linux")


def run_tiles(scene_folder, ground_osm, transport_osm, tiles, job, folder, q=90, workers=2, omit=(), share=None):
    """Run job(renderer, tile) -> writer(folder, tile, q) -> dmin (or None) over tiles; returns {name: dmin}.

    With `share` (by default where shares_memory() says so) the scene is loaded once, here, and the workers are forked
    from this process, so they read the same copy: a city's scene is too large to hold once per worker. Tiles are drawn
    here, from the middle of the area outwards, until one holds something: that loads what the layer needs before the
    fork."""
    global _R
    folder.mkdir(parents=True, exist_ok=True)
    args = [(job, t, folder, q) for t in tiles]
    init = (str(scene_folder), str(ground_osm) if ground_osm else None,
            str(transport_osm) if transport_osm else None, tuple(omit))
    done = {}
    try:
        if workers <= 1:
            _init(*init)
            done.update(map(_render_one, args))
        elif shares_memory() if share is None else share:
            _init(*init)
            if getattr(getattr(_R, "scene", None), "area", None) == "commune":
                # A warm tile can miss every cliff. Building the entire city's cliff field
                # independently in each child exhausts memory when they reach the valley.
                layer = getattr(job, "name", "buffers")
                if layer in ("ground", "buffers"):
                    _ = _R.town_soft
                if layer in ("transport", "buffers"):
                    _ = _R._foot_ways, _R._centre_lines
                if layer in ("trees", "trees_bare"):
                    _ = _R.hf
            mx, my = (np.median([getattr(t, k) for t in tiles]) if tiles else 0 for k in ("tx", "ty"))
            for a in sorted(args, key=lambda a: abs(a[1].tx - mx) + abs(a[1].ty - my))[:WARM_TILES]:
                # Restored receipts can bypass rendering. Warm shared geometry before the fork anyway.
                receipt = folder.parent.parent.with_suffix(".receipts") / a[1].name
                if folder.parent.parent.name.endswith(".part") and receipt.exists():
                    job(_R, a[1])
                n, d = _render_one(a)
                done[n] = d
                if d is not None:
                    break
            gc.collect()
            gc.freeze()                       # the collector then leaves the shared pages alone in the workers
            try:
                from concurrent.futures.process import BrokenProcessPool
                while True:
                    try:
                        with ProcessPoolExecutor(workers, mp_context=multiprocessing.get_context("fork")) as ex:
                            done.update(ex.map(_render_one, [a for a in args if a[1].name not in done], chunksize=4))
                        break
                    except BrokenProcessPool:
                        if workers <= 4 or not folder.parent.parent.name.endswith(".part"):
                            raise
                        workers = max(4, workers // 2)
                        print(f"Tile worker exited. Resuming verified tiles with {workers} workers", flush=True)
            finally:
                gc.unfreeze()
        else:
            with ProcessPoolExecutor(workers, initializer=_init, initargs=init) as ex:
                done.update(ex.map(_render_one, args, chunksize=4))
    finally:
        _R = None
    return {t.name: done[t.name] for t in tiles if done[t.name] is not None}


def layer_writer(name, lossless=False):
    """A job for run_tiles drawing one colour layer."""
    return _LayerJob(name, lossless)


class _LayerJob:
    def __init__(self, name, lossless):
        self.name, self.lossless = name, lossless

    def __call__(self, R, tile):
        L = R.layer(self.name, tile)
        if not np.isfinite(L.depth).any():
            return None
        c = tile.crop
        rgb, depth, normal = c(L.rgb), c(L.depth), c(L.normal)
        k = c(L.k) if L.k is not None else None
        ids = c(L.ids) if (L.ids is not None and self.name in ("transport", "buildings", "structures", "trees")) else None
        if not np.isfinite(depth).any():
            return None

        def write(folder, tile, q):
            return write_tile(folder, tile.name, rgb=rgb, depth=depth, normal=normal, k=k, ids=ids,
                              q=101 if self.lossless else q)
        return write


# ------------------------------------------------------------------------------------------------ pyramid
def _parent(job):
    """One tile of zoom z from its four at zoom z - 1 (kids: their names and depth minima). Returns its depth minimum,
    or None where nothing is in it."""
    src, dst, z, name, kids, lossless, q, has_k, has_ids, has_h = job
    px, py = (int(v) for v in name.split("_"))
    big = {"rgb": np.zeros((2 * TILE, 2 * TILE, 3)), "depth": np.full((2 * TILE, 2 * TILE), np.inf),
           "oct": np.zeros((2 * TILE, 2 * TILE, 2), np.uint8), "k": np.zeros((2 * TILE, 2 * TILE), np.uint8),
           "ids": np.zeros((2 * TILE, 2 * TILE), np.uint32), "h": np.zeros((2 * TILE, 2 * TILE), np.uint16)}
    for dy in (0, 1):
        for dx in (0, 1):
            n = f"{2 * px + dx}_{2 * py + dy}"
            if n not in kids:
                continue
            t = read_tile(src, n, kids[n], z=z - 1)
            sl = (slice(dy * TILE, (dy + 1) * TILE), slice(dx * TILE, (dx + 1) * TILE))
            if "rgb" in t:
                big["rgb"][sl] = t["rgb"]
            big["depth"][sl] = t["depth"]
            big["oct"][sl] = t["oct"]
            if "k" in t:
                big["k"][sl] = t["k"]
            if "ids" in t:
                big["ids"][sl] = t["ids"]
            hp = src / f"{n}.h.bin"
            if hp.exists():
                big["h"][sl] = unpack_bin(hp.read_bytes(), (TILE, TILE), np.uint16)
    d4 = big["depth"].reshape(TILE, 2, TILE, 2).transpose(0, 2, 1, 3).reshape(TILE, TILE, 4)
    arg = np.argmin(d4, axis=2)
    dmin = np.take_along_axis(d4, arg[..., None], 2)[..., 0]
    if not np.isfinite(dmin).any():
        return None

    def pick(a):
        s = a.shape[2:] if a.ndim > 2 else ()
        a4 = a.reshape((TILE, 2, TILE, 2) + s).swapaxes(1, 2).reshape((TILE, TILE, 4) + s)
        return np.take_along_axis(a4, arg.reshape(TILE, TILE, 1, *([1] * len(s))), 2)[:, :, 0]
    valid = np.isfinite(big["depth"]).astype(float)
    v4 = valid.reshape(TILE, 2, TILE, 2).sum((1, 3))
    rgb = (big["rgb"] * valid[..., None]).reshape(TILE, 2, TILE, 2, 3).sum((1, 3)) / np.maximum(v4, 1)[..., None]
    dm = write_tile(dst, name, rgb=np.round(rgb).astype(np.uint8), depth=dmin, normal=oct_decode(pick(big["oct"])),
                    k=pick(big["k"]) if has_k else None, ids=pick(big["ids"]) if has_ids else None,
                    q=101 if lossless else q, z=z)
    if has_h:
        (dst / f"{name}.h.bin").write_bytes(pack_bin(pick(big["h"])))
    return dm


def pyramid(folder: Path, index0: dict, levels: int, lossless=False, q=90, has_k=True, has_ids=False,
            has_h=False, workers=1):
    """Build zoom 1..levels from zoom 0 in folder/0, each zoom's tiles in `workers` processes. Returns
    {z: {name: dmin}}."""
    idx = {0: dict(index0)}
    with ProcessPoolExecutor(workers) if workers > 1 else nullcontext() as ex:
        for z in range(1, levels + 1):
            kids = {}
            for n, d in idx[z - 1].items():
                x, y = (int(v) >> 1 for v in n.split("_"))
                kids.setdefault((x, y), {})[n] = d
            src, dst = folder / str(z - 1), folder / str(z)
            dst.mkdir(parents=True, exist_ok=True)
            jobs = [(src, dst, z, f"{x}_{y}", kids[x, y], lossless, q, has_k, has_ids, has_h) for x, y in sorted(kids)]
            dmins = ex.map(_parent, jobs, chunksize=4) if ex and len(jobs) > 4 else map(_parent, jobs)
            idx[z] = {j[3]: d for j, d in zip(jobs, dmins) if d is not None}
    return idx


def levels_for(tiles) -> int:
    xs = [t.tx for t in tiles]
    ys = [t.ty for t in tiles]
    span = max(max(xs) - min(xs) + 1, max(ys) - min(ys) + 1)
    return max(1, int(math.ceil(math.log2(span))))


def write_index(folder: Path, layer: str, idx: dict, extra=None):
    d = {"layer": layer, "tile_px": TILE, "levels": max(idx), "tiles": {str(z): v for z, v in idx.items()},
         "files": ["c.webp", "g.bin"] + (extra or [])}
    (folder / "index.json").write_text(json.dumps(d, separators=(",", ":")))
    return d
