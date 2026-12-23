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
from pathlib import Path

import numpy as np

from v2.config import REPO, raw_dir, v1_work


def on(area, params) -> bool:
    return area in params.get("photo_paint", {}).get("areas", [])


def build(ctx):
    from v2.config import params
    from v2.config.camera import art_camera, axes
    from v2.data.geo import area_polygon
    from v2.data.scene.buildings import load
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
        "buildings": str(v1_work() / "buildings.npz")})
    r = subprocess.run([str(pipeline() / ".venv/bin/python"), str(Path(__file__).with_name("photo_paint_gl.py")), str(spec)],
                       stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True)
    if r.returncode:
        raise RuntimeError("the photo paint failed:\n" + r.stdout[-3000:])
    said = json.loads(r.stdout.strip().splitlines()[-1])
    even(said["walls_by_direction"], p)
    ctx.write_json("paint.json", {"on": True, "art_px": box})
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
    """The paint of a built scene, read by place in the art's pixels."""

    def __init__(self, folder):
        from PIL import Image
        Image.MAX_IMAGE_PIXELS = None
        folder = Path(folder)
        self.x0, self.y0 = json.loads((folder / "paint.json").read_text())["art_px"][:2]
        self.rgb = np.asarray(Image.open(folder / "paint.png").convert("RGB"))
        self.plain = np.asarray(Image.open(folder / "plain.png").convert("RGB"))
        self.body = np.asarray(Image.open(folder / "body.png").convert("RGB"))
        self.depth = np.load(folder / "depth.npy", mmap_mode="r")

    def at(self, px, py, depth, tol, plain=None):
        """(paint, body, painted) of pixels at art-pixel places px, py whose surface lies `depth` away: painted where
        the photo's surface is the same one (within tol m)."""
        x = np.floor(px).astype(int) - self.x0
        y = np.floor(py).astype(int) - self.y0
        h, w = self.depth.shape
        ok = (x >= 0) & (x < w) & (y >= 0) & (y < h)
        x, y = np.clip(x, 0, w - 1), np.clip(y, 0, h - 1)
        ok &= np.abs(self.depth[y, x] - depth) < tol
        rgb = self.rgb[y, x].astype(float)
        if plain is not None:                                 # (n,) bool: where windows are drawn over the paint
            rgb = np.where(plain[:, None], self.plain[y, x], rgb)
        return rgb, self.body[y, x].astype(float), ok
