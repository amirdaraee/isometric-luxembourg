"""Segment connected OBJ rooftops after stitching overlapping plan sections (specs/obj.md)."""

import json
import shutil
import sys
import time
import zipfile
from pathlib import Path

import numpy as np
from rasterio.features import shapes, rasterize
from affine import Affine
from scipy import ndimage as nd
import shapely as sh
from shapely.geometry import shape
from skimage.segmentation import watershed

from v2.bakeoff.obj.city import blocks, polygon
from v2.bakeoff.obj.scene import current


def terrain(root):
    dest = root / "mnt.npy"
    path = current("commune", "scene_terrain") / "terrain.npz"
    if not dest.exists():
        tmp = dest.with_suffix(".partial")
        with zipfile.ZipFile(path) as z, z.open("mnt.npy") as f, tmp.open("wb") as out:
            shutil.copyfileobj(f, out)
        tmp.replace(dest)
    with np.load(path) as meta:
        assert meta["step"] == 0.5
        return np.load(dest, mmap_mode="r"), np.array([meta["e0"], meta["n0"]])


def mask(plan, ground, origin):
    z, rgb = plan["height"], plan["rgb"].astype("f4")
    x, y = ((plan["en"] - 288 - origin) * 2).astype(int)
    # The commune's surveyed ground extends 300 m past the boundary.
    a = ground[
        np.ix_(
            np.clip(np.arange(y, y + len(z)), 0, len(ground) - 1),
            np.clip(np.arange(x, x + len(z)), 0, ground.shape[1] - 1),
        )
    ]
    h = z - a
    hist, edges = np.histogram(h, bins=np.arange(-8, 8, 0.1))
    correction = -float(edges[hist.argmax()] + 0.05)
    if abs(correction - 1.2) > 1:
        correction = 1.2
    r, g, b = rgb.transpose(2, 0, 1)
    green = (g > r * 1.03) & (g > b * 1.12)
    high = (h + correction > 4.5) & (nd.uniform_filter(green.astype("f4"), 7) < 0.3)
    high = nd.binary_opening(nd.binary_closing(high, iterations=2), iterations=4)
    high = ~nd.binary_opening(~high, iterations=3)
    return high[64:-64, 64:-64], z[64:-64, 64:-64] + correction


def stitch(root, area, out):
    ground, origin = terrain(root)
    bounds = polygon(area)
    jobs = blocks(area)
    low = np.min(jobs, axis=0) - 256
    size = ((np.max(jobs, axis=0) + 256 - low) * 2)[::-1]
    stacks = [
        np.lib.format.open_memmap(out / f"{name}.npy", mode="w+", shape=tuple(map(int, size)) + extra, dtype=dtype)
        for name, dtype, extra in [("height", "f4", ()), ("rgb", "u1", (3,))]
    ]
    pieces = []
    for i, (e, n) in enumerate(jobs):
        src = root / "plans" / f"{e}-{n}.npz"
        while not src.exists():
            time.sleep(3)
        with np.load(src) as plan:
            high, z = mask(plan, ground, origin)
            x, y = (np.array([e, n]) - 256 - low) * 2
            stacks[0][y : y + 1024, x : x + 1024] = z
            stacks[1][y : y + 1024, x : x + 1024] = plan["rgb"][64:-64, 64:-64]
        frame = Affine(0.5, 0, e - 256, 0, 0.5, n - 256)
        pieces.extend(shape(g) for g, v in shapes(high.astype("u1"), mask=high, transform=frame) if v)
        print(i + 1, len(jobs), len(pieces), flush=True)
    for s in stacks:
        s.flush()
    joined = sh.union_all(sh.make_valid(pieces))
    keep = [p for p in sh.get_parts(joined) if p.area >= 36 and bounds.intersects(p)]
    (out / "joined.json").write_text(json.dumps(dict(origin=low.tolist(), wkb=sh.to_wkb(keep, hex=True).tolist())))


def lots(poly, z, offset):
    """Use distance to edges and local peaks in the roof surface to separate terraces."""
    a, b, c, d = poly.bounds
    x, y = np.maximum(0, (np.array([a, b]) - offset) * 2 - 2).astype(int)
    X, Y = ((np.array([c, d]) - offset) * 2 + 2).astype(int)
    patch = z[y:Y, x:X]
    frame = Affine(0.5, 0, offset[0] + x / 2, 0, 0.5, offset[1] + y / 2)
    inside = rasterize([poly], out_shape=patch.shape, transform=frame).astype(bool)
    if not inside.any():
        return
    margin = nd.distance_transform_edt(inside) * 0.5
    h = nd.gaussian_filter(np.where(inside, patch, np.median(patch[inside])), 2.4)
    signal = np.minimum(margin, 7) * 0.7 + h * 0.55
    peaks = inside & (margin > 2) & (signal == nd.maximum_filter(signal, size=31))
    seeds, n = nd.label(peaks)
    if n < 2 or poly.area < 240:
        yield poly
        return
    labels = watershed(-signal, seeds, mask=inside).astype("i4")
    for g, v in shapes(labels, mask=inside, transform=frame):
        lot = shape(g)
        if lot.area >= 28:
            yield lot


if __name__ == "__main__":
    root, area = Path(sys.argv[1]), sys.argv[2]
    out = root / ("assembled-" + area)
    out.mkdir(exist_ok=True)
    stitch(root, area, out)
