"""The paint's surfaces of a whole city (spec: v2/docs/specs/three-viewer.md rule 15):

    python -m v2.three.paints <scene folder> <out folder> [--parts 24] [--workers 2]

planes.py holds all the photos' triangles of its area at once. Here the buildings are parted, their photos are read part
by part, and the colours are settled over all of them together (paint_parts.py): the same as in one run. It needs a
graphics card and the photo archive, which the laptop has and a rented machine of processors has not: what it makes is
sent there. A part that is there is not read again."""
from __future__ import annotations

import argparse
import json
import subprocess
import time
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

import numpy as np

from v2.config import raw_dir, v1_work
from v2.three import paint_parts

NONE_OF_IT = [-(1 << 22), -(1 << 22), 1 << 22, 1 << 22]        # the map's own window is not asked: every building given is in


def parted(at, bld, side, count):
    """Which part each triangle is in, of `count` about alike: whole squares of `side` m, which hold the buildings whose
    middle is in them (photo_paint_gl.groups_of: the houses that are read together stay together)."""
    ids, of = np.unique(bld, return_inverse=True)
    n = np.bincount(of)
    cell = np.floor(np.column_stack([np.bincount(of, at[:, k]) / n for k in (0, 1)]) / side).astype(np.int64)
    _, sq = np.unique(cell, axis=0, return_inverse=True)
    sq = sq.ravel()[of]
    upto = np.cumsum(np.bincount(sq))
    return np.minimum((upto - 1) * count // upto[-1], count - 1)[sq]


def build(scene, out, parts=24, workers=2, log=print):
    from v2.data.scene.buildings import BATI
    from v2.data.scene.photopaint import pipeline
    from v2.layers.common import Scene
    out = Path(out)
    if (out / "planes.npz").exists():
        return out / "planes.npz"
    out.mkdir(parents=True, exist_ok=True)
    spec = json.loads((Scene(scene).part("photo_paint") / "spec.json").read_text())
    spec.update(texture_archive=str(raw_dir() / BATI), pipeline=str(pipeline()), art_px=NONE_OF_IT)
    (out / "spec.json").write_text(json.dumps(spec))
    with np.load(v1_work() / "buildings.npz") as z:
        d = {k: z[k] for k in ("tris", "tri_tex", "tri_kind", "tri_bld", "textures")}
    on = d["tri_kind"] != 0
    d = {k: v if k == "textures" else v[on] for k, v in d.items()}
    part = parted(d["tris"][..., :2].astype(float).mean(1), d["tri_bld"], spec["params"]["group_m"], parts)
    log(len(np.unique(d["tri_bld"])), "buildings", len(part), "triangles in", parts, "parts")

    def run(*args):
        r = subprocess.run([str(pipeline() / ".venv/bin/python"), paint_parts.__file__, *map(str, args)], stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True)
        if r.returncode:
            raise RuntimeError(f"{args[0]} {args[-1]} failed:\n" + r.stdout[-3000:])
        return r.stdout.strip()

    def one(k):
        to = out / f"part-{k:02d}"
        if not (to / "read.pkl").exists():
            to.mkdir(exist_ok=True)
            m = part == k
            np.savez(to / "buildings.npz", textures=d["textures"], **{f: d[f][m] for f in ("tris", "tri_tex", "tri_kind", "tri_bld")})
            (to / "in.json").write_text(json.dumps({**spec, "buildings": str(to / "buildings.npz")}))
            run("read", to / "in.json", to)
            (to / "buildings.npz").unlink()
        return k

    t0 = time.time()
    with ThreadPoolExecutor(workers) as ex:
        for i, k in enumerate(ex.map(one, range(parts)), 1):
            log(f"[{time.time() - t0:6.0f} s] part {i} of {parts}")
    log(run("settle", out, parts, out / "spec.json"))
    log("done", out / "planes.npz")
    return out / "planes.npz"


if __name__ == "__main__":
    ap = argparse.ArgumentParser(prog="python -m v2.three.paints", description=__doc__)
    ap.add_argument("scene")
    ap.add_argument("out")
    ap.add_argument("--parts", type=int, default=24)
    ap.add_argument("--workers", type=int, default=2)
    a = ap.parse_args()
    build(a.scene, a.out, a.parts, a.workers, lambda *s: print(*s, flush=True))
