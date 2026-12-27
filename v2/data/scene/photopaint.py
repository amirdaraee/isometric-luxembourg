"""Scene: the buildings' paint, from the state model's own photos (spec: v2/docs/specs/photo-paint.md).

Until 23 Dec 2026 a photo was used to class and to count, and the drawing was made of a rule's parts: thirteen wall
colours, one window, one slate. The owner: "make it close to reality as possible". Here the photo is the paint: every
wall and roof polygon has its place on a photo sheet, so the photo is seen by the map's own camera, cleaned
(photo_paint_gl.py) and kept in the art's pixels. The building layer takes its colours from it and draws the ink, the
windows and the doors over it. It costs no reading and works for any building and any heading.

Only the areas named in params photo_paint.areas are painted so.
"""
from __future__ import annotations

import json
import subprocess
from collections import OrderedDict
from pathlib import Path

import numpy as np

from v2.config import REPO, raw_dir, v1_work


def on(area, params) -> bool:
    return area in params.get("photo_paint", {}).get("areas", [])


def build(ctx):
    from v2.config import params
    from v2.config.camera import art_camera, axes
    from v2.data.geo import area_polygon
    from v2.data.scene.buildings import BATI, load
    from v2.layers.common import TILE, area_tiles
    p = params()["photo_paint"]
    if ctx.area not in p["areas"]:
        ctx.write_json("paint.json", {"on": False})
        return {"on": False}
    b = load(ctx.dep("scene_buildings"))
    z0, z1 = min(x["ground_z"] for x in b) - 15, max(x["ridge_z"] for x in b) + 5
    t = area_tiles(area_polygon(ctx.area), z0, z1)
    pad = 32
    box = [min(a.tx for a in t) * TILE - pad, min(a.ty for a in t) * TILE - pad,
           (max(a.tx for a in t) + 1) * TILE + pad, (max(a.ty for a in t) + 1) * TILE + pad]
    c = art_camera()
    right, fwd = axes()
    spec = ctx.write_json("spec.json", {
        "params": p, "out": str(ctx.out), "pipeline": str(pipeline()), "art_px": box, "mpp": c["mpp"],
        "sx0": c["frame"]["sx0"], "sy1": c["frame"]["sy1"], "axes": [*map(float, right), *map(float, fwd)],
        "texture_archive": str(raw_dir() / BATI),
        "buildings": str(v1_work() / "buildings.npz")})
    r = subprocess.run([str(pipeline() / ".venv/bin/python"), str(Path(__file__).with_name("photo_paint_gl.py")), str(spec)],
                       stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True)
    if r.returncode:
        raise RuntimeError("the photo paint failed:\n" + r.stdout[-3000:])
    said = json.loads(r.stdout.strip().splitlines()[-1])
    even(said["walls_by_direction"], p)
    ctx.write_json("paint.json", {"on": True, "art_px": box, "block": 1024})
    return {"on": True, "art_px": box, **said}


def even(ways, p):
    """The guard rail on the colours: walls are as light whichever way they face, or the photos' own light was taken for
    the houses' colour (23 Dec 2026: the sun was assumed south-east, stood south, and a third of the streets came out dark)."""
    v = [m for n, m in ways if n >= p["even_least_walls"]]
    if len(v) > 1 and max(v) - min(v) > p["even_most"]:
        raise RuntimeError(f"the paint holds the photos' light: median lightness of the walls by direction, N to NW: {ways}")


def pipeline() -> Path:
    """v1's pipeline with its environment: beside the data (a worktree has no environment of its own)."""
    here = REPO / "pipeline"
    return here if (here / ".venv").exists() else raw_dir().parent.parent / "pipeline"


class Paint:
    """The paint of a built scene, read by place in the art's pixels, a square at a time (photo_paint_gl.py)."""

    KEPT = 24                                                # squares held, 7 MB each

    def __init__(self, folder):
        self.folder = Path(folder)
        d = json.loads((self.folder / "paint.json").read_text())
        (self.x0, self.y0, self.x1, self.y1), self.block = d["art_px"], d["block"]
        self.has = {f.stem for f in (self.folder / "tiles").glob("*.npz")}
        self.held = OrderedDict()

    def square(self, name):
        if name not in self.held:
            with np.load(self.folder / "tiles" / f"{name}.npz") as z:
                self.held[name] = (z["body"], z["depth"])
            if len(self.held) > self.KEPT:
                self.held.popitem(last=False)
        self.held.move_to_end(name)
        return self.held[name]

    def at(self, px, py, depth, tol):
        """(paint, body, painted) of pixels at art-pixel places px, py whose surface lies `depth` away: painted where
        the photo's surface is the same one (within tol m). A surface is one flat colour, so paint and body are the
        same, each its own array: the renderer shades the paint in place."""
        x = np.floor(px).astype(int) - self.x0
        y = np.floor(py).astype(int) - self.y0
        shape = x.shape
        x, y, depth = x.ravel(), y.ravel(), np.broadcast_to(depth, shape).ravel()
        body, ok = np.zeros((len(x), 3)), np.zeros(len(x), bool)
        i = np.flatnonzero((x >= 0) & (x < self.x1 - self.x0) & (y >= 0) & (y < self.y1 - self.y0))
        code = (y[i] // self.block) * (1 << 24) + x[i] // self.block
        o = np.argsort(code, kind="stable")
        for g in np.split(i[o], np.flatnonzero(np.diff(code[o])) + 1) if len(i) else []:
            name = f"{x[g[0]] // self.block}_{y[g[0]] // self.block}"
            if name in self.has:
                b, d = self.square(name)
                u, v = x[g] % self.block, y[g] % self.block
                body[g] = b[v, u]
                ok[g] = np.abs(d[v, u] - depth[g]) < tol
        body = body.reshape(shape + (3,))
        return body.copy(), body, ok.reshape(shape)
