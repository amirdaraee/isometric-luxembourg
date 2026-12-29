"""Private parallel C1 validation of a frozen release. See specs/checks.md."""

from concurrent.futures import ProcessPoolExecutor, as_completed
import gc
import multiprocessing
import time

import numpy as np

from v2.checks.g1_checks import _renderer
from v2.checks.layer_checks import load, release_tiles
from v2.checks.framework import Report
from v2.layers.common import COLOUR_LAYERS, EMPTY, TILE, Tile, unpack_bin


def _scores(args):
    folder, names = args
    scores = []
    for name in names:
        k = unpack_bin((folder / f"{name}.k.bin").read_bytes(), (TILE, TILE), np.uint8)
        g = unpack_bin((folder / f"{name}.g.bin").read_bytes(), (TILE, TILE, 4), np.uint8)
        code = g[..., 0].astype(np.uint16) | (g[..., 1].astype(np.uint16) << 8)
        scores.append((int(np.count_nonzero(np.bincount(k.ravel())[1:])), int((code != EMPTY).sum()), name))
    return scores


def select(rel, n, workers):
    names = sorted(release_tiles(rel, "buffers"))
    jobs = [(rel / "buffers/0", names[i:i+64]) for i in range(0, len(names), 64)]
    with ProcessPoolExecutor(workers, mp_context=multiprocessing.get_context("spawn")) as pool:
        scores = sorted((s for batch in pool.map(_scores, jobs) for s in batch), reverse=True)
    rich = scores[:3*n]
    return [rich[int(i)][2] for i in np.linspace(0, len(rich)-1, n)]


def _shared_terrain(renderer):
    """Freeze only the shared terrain fields actually used by this output layer."""
    terrain = renderer.scene.__dict__.get("terrain")
    fields = {k: renderer.__dict__[k] for k in ("hf", "hf_smooth", "water_grid") if k in renderer.__dict__}
    arrays = list(terrain.values()) if terrain is not None else []
    for field in fields.values():
        arrays.extend([field] if isinstance(field, np.ndarray) else [field.z, field.gx, field.gy])
    for a in arrays:
        a.flags.writeable = False
    return terrain, fields


def check_one(ctx, names, layer, notify=None):
    """Isolate one output layer. Each omission starts with a new renderer and fresh scene."""
    start = time.monotonic()
    tiles = [Tile(*map(int, name.split("_"))) for name in names]
    full = _renderer(ctx)
    ref = [full.layer(layer, t) for t in tiles]
    terrain, fields = _shared_terrain(full)
    del full
    gc.collect()
    different, geometry, cmax, count = [], [], 0., 0
    for t, a in zip(tiles, ref):
        built = load(ctx.dep("release"), layer, t.name)
        d = t.crop(a.depth)
        ok = np.isfinite(d)
        if built is None:
            if ok.any():
                geometry.append(t.name)
            continue
        if not np.array_equal(ok, np.isfinite(built["depth"])) or np.abs(built["depth"][ok]-d[ok]).max(initial=0) > 0.0051:
            geometry.append(t.name)
        if ok.any():
            cmax = max(cmax, float(np.abs(built["rgb"][ok].astype(float)-t.crop(a.rgb)[ok]).mean()))
    for omit in COLOUR_LAYERS:
        if omit == layer:
            continue
        renderer = _renderer(ctx, omit=(omit,))
        if terrain is not None:
            renderer.scene.__dict__["terrain"] = terrain.copy()
        renderer.__dict__.update(fields)
        for t, a in zip(tiles, ref):
            b = renderer.layer(layer, t)
            count += 1
            if any(not np.array_equal(getattr(a, k), getattr(b, k)) for k in ("rgb", "depth", "normal", "k", "ids")):
                different.append(dict(layer=layer, without=omit, tile=t.name,
                                      pixels=int((np.abs(a.rgb.astype(int)-b.rgb).sum(-1)>0).sum())))
        del renderer
        gc.collect()
        if notify:
            notify(layer, omit, count)
    return dict(layer=layer, names=names, compared=count, different=different, geometry=geometry,
                colour=cmax, seconds=round(time.monotonic()-start, 2))


def reduce_checks(names, rows):
    by_layer = {r["layer"]: r for r in rows}
    expected = len(names)*(len(COLOUR_LAYERS)-1)
    if (not names or len(rows) != len(COLOUR_LAYERS) or set(by_layer) != set(COLOUR_LAYERS)
            or any(r["names"] != names or r["compared"] != expected for r in rows)):
        raise ValueError("Incomplete or inconsistent C1 results")
    errors = [e for layer in COLOUR_LAYERS for e in by_layer[layer]["different"]]
    errors.sort(key=lambda e: COLOUR_LAYERS.index(e["without"]))
    geometry = [dict(layer=l, tile=t) for l in COLOUR_LAYERS for t in by_layer[l]["geometry"]]
    r = Report("independence")
    r.at_most("C1a", f"changed layer tiles in {expected*len(rows)} renders", len(errors), 0, errors)
    r.at_most("C1b", "geometry differences", len(geometry), 0, geometry)
    r.at_most("C1c", "mean colour difference", round(max(row["colour"] for row in rows), 2), 3.0)
    r.info("C1d", "viewer independence", "see check_viewer")
    return r.result()


def run(ctx, names, workers, save, completed=()):
    rows = list(completed)
    done = {r["layer"] for r in rows}
    with ProcessPoolExecutor(workers, mp_context=multiprocessing.get_context("spawn"), max_tasks_per_child=1) as pool:
        jobs = [pool.submit(check_one, ctx, names, l) for l in sorted(COLOUR_LAYERS, key=lambda x: x != "buildings") if l not in done]
        for f in as_completed(jobs):
            row = f.result()
            save(row)
            rows.append(row)
    return reduce_checks(names, rows)
