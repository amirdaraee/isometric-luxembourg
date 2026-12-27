"""The state's aerial photo of 2023 (CC0, geoportail.lu open data) for an area: the tiles not on disk yet.

    python -m v2.data.fetch.ortho <area> [--most-mb 150] [--dry]

Run by hand, not a build stage: the photo classes roofs and ground (roofs.py, groundcover.py), it never colours. Only
tiles that touch the area (and 80 m round it) are asked for, a few at a time; it stops at --most-mb, and a tile that is
no JPEG is not kept.
"""
from __future__ import annotations

import argparse
import math
import sys
import time
from concurrent.futures import ThreadPoolExecutor

import shapely
from shapely.geometry import box

from v2.config import params, raw_dir
from v2.data.fetch.http import get
from v2.data.geo import area_polygon, to_ll_geom

URL = "https://wmts1.geoportail.lu/opendata/wmts/ortho_2023/GLOBAL_WEBMERCATOR_4_V3/{z}/{x}/{y}.jpeg"
AGENT = {"User-Agent": "map-tile-fetch/1.0"}


def tiles_over(geom, z: int) -> list[tuple[int, int]]:
    """The web-map tiles (x, y) of zoom z that touch a shape given in degrees."""
    n = 2 ** z
    lat = lambda y: math.degrees(math.atan(math.sinh(math.pi * (1 - 2 * y / n))))
    row = lambda a: int((1 - math.asinh(math.tan(math.radians(a))) / math.pi) / 2 * n)
    w, s, e, t = geom.bounds
    shapely.prepare(geom)
    return [(x, y) for x in range(int((w + 180) / 360 * n), int((e + 180) / 360 * n) + 1) for y in range(row(t), row(s) + 1)
            if geom.intersects(box(x / n * 360 - 180, lat(y + 1), (x + 1) / n * 360 - 180, lat(y)))]


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("area")
    ap.add_argument("--most-mb", type=float, default=150.0)
    ap.add_argument("--dry", action="store_true", help="only say how many are missing")
    a = ap.parse_args(argv)
    p = params()["roofs"]
    z, folder = int(p["zoom"]), raw_dir() / p["ortho_dir"] / str(p["zoom"])
    want = tiles_over(to_ll_geom(area_polygon(a.area).buffer(80)), z)
    todo = [t for t in want if not (folder / f"{t[0]}_{t[1]}.jpg").exists()]
    print(f"{a.area}: {len(want)} tiles, {len(todo)} missing", flush=True)
    if a.dry or not todo:
        return 0
    folder.mkdir(parents=True, exist_ok=True)

    def one(t):
        try:
            d = get(URL.format(z=z, x=t[0], y=t[1]), headers=AGENT, timeout=40, tries=4, wait=3)
        except Exception as ex:
            return t, None, str(ex)
        if d[:2] != b"\xff\xd8":
            return t, None, "no JPEG"
        part = folder / f"{t[0]}_{t[1]}.part"
        part.write_bytes(d)
        part.rename(part.with_suffix(".jpg"))
        return t, len(d), None

    first = one(todo[0])
    if first[2]:
        print(f"the photo server does not answer: {first[2]}", flush=True)
        return 2
    got, size, bad, t0, todo = 1, first[1], [], time.time(), todo[1:]
    with ThreadPoolExecutor(4) as ex:
        for i in range(0, len(todo), 100):
            if size > a.most_mb * 1e6:
                print("stopped: the most allowed is reached", flush=True)
                break
            for t, n, why in ex.map(one, todo[i:i + 100]):
                got, size = got + (n is not None), size + (n or 0)
                if why:
                    bad.append((t, why))
            if len(bad) > 50:
                print("stopped: too many failed", flush=True)
                break
    print(f"{got} of {len(todo) + 1} fetched, {size / 1e6:.1f} MB, {time.time() - t0:.0f} s; failed: {bad[:5]} ({len(bad)})", flush=True)
    return 0 if got == len(todo) + 1 else 1


if __name__ == "__main__":
    sys.exit(main())
