"""Private OBJ city plans, in LUREF metres (specs/obj.md)."""

import sys
import time
from pathlib import Path

import numpy as np
import pyproj
import shapely as sh
from shapely.geometry import shape

from v2.config import area_geojson
from v2.bakeoff.obj.source import sample


def polygon(area):
    t = pyproj.Transformer.from_crs(4326, 2169, always_xy=True)
    return sh.transform(shape(area_geojson(area)["features"][0]["geometry"]), t.transform, interleaved=False)


def blocks(area):
    p = polygon(area)
    a, b, c, d = (int(x // 512) for x in p.bounds)
    centers = [(512 * i + 256, 512 * j + 256) for i in range(a, c + 1) for j in range(b, d + 1)]
    return sorted(
        ((e, n) for e, n in centers if p.intersects(sh.box(e - 256, n - 256, e + 256, n + 256))),
        key=lambda q: (q[0] - 77230) ** 2 + (q[1] - 75150) ** 2,
    )


def plans(root, folder):
    folder.mkdir(exist_ok=True, parents=True)
    t = pyproj.Transformer.from_crs(2169, 4326, always_xy=True)
    p = polygon("commune")
    sh.prepare(p)
    jobs = blocks("commune")
    for i, center in enumerate(jobs):
        e, n = center
        out = folder / f"{e}-{n}.npz"
        if out.exists():
            continue
        start = time.monotonic()
        img = sample(root, folder.parent / "mesh.idx", folder, *t.transform(e, n), 288, grid=center)
        y, x = np.ogrid[-255.75:256:0.5, -255.75:256:0.5]
        inside = sh.contains_xy(p, e + x, n + y)
        holes = int(((img[64:-64, 64:-64, 3] == 0) & inside).sum())
        if holes > 0.01 * inside.sum():
            raise ValueError(f"{center}: {holes} missing of {inside.sum()}")
        tmp = out.with_suffix(".tmp.npz")
        np.savez(tmp, en=center, rgb=(img[:, :, :3] * 255).astype("u1"), height=img[:, :, 3], holes=holes)
        tmp.replace(out)
        print(i + 1, len(jobs), center, holes, round(time.monotonic() - start, 1), flush=True)


if __name__ == "__main__":
    plans(*map(Path, sys.argv[1:]))
