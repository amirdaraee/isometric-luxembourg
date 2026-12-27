"""The state's aerial photo of 2023 from its open-data file, for when the map service (ortho.py) does not answer.

    python -m v2.data.fetch.ortho_open <area> [--check 40] [--most-mb 150] [--dry]

The whole country is one JPEG 2000 file of 78 GB (data.public.lu, CC0): 10 cm a pixel, one single tile of the format, so
no usual reader can open a part of it. But the file begins with the length of every packet, ordered by resolution, then by
place, and a packet is 128 x 128 pixels of one resolution and one colour. So the packets over an area at 40 cm a pixel (the
web map's zoom 18 is 39 cm) are asked for alone:
  1. the country at 12.8 m a pixel, whole (resolutions 0 to BASE);
  2. over each window, the packets of the finer resolutions. They are put in a small file of their own whose coarsest
     picture is empty; decoded, it holds the detail alone;
  3. picture = detail + the coarse picture made larger, then the format's own colour transform.
A window is read with a margin and only its middle is used. The tiles written are ortho.py's: same names, same grid. `--check n` makes n tiles that
are on disk already, writes nothing, and says how far they are from the map service's; a fetch does so first and stops if they differ.
"""
from __future__ import annotations

import argparse
import math
import struct
import sys
import time
import urllib.request
from concurrent.futures import ThreadPoolExecutor
from io import BytesIO

import numpy as np

from v2.config import params, raw_dir
from v2.data.fetch.ortho import AGENT, tiles_over
from v2.data.geo import area_polygon, lonlat_to_en, to_ll_geom

URL = ("https://s3.eu-central-1.amazonaws.com/download.data.public.lu/resources/"
       "orthophoto-officielle-du-grand-duche-de-luxembourg-edition-2023/orthophoto_2023_10cm_rgb.jp2")
W, H, LEVELS, TOP = 590000, 830000, 14, 12        # pixels of 10 cm; the finest resolution; the one read (40 cm)
E0, N0, STEP = 48000.05, 138999.95, 0.4           # the centre of the first pixel (LUREF); one pixel of resolution TOP
BASE = 7                                          # read whole
K = TOP - BASE
CORE, MARGIN = 4096, 2048                         # a window's side and margin, pixels of TOP: whole packets at every resolution
REACH = 6                                         # how many pixels of its own resolution a detail is felt away from its place
APART = 6.0                                       # of 255: a made tile further than this from the service's is not the same photo


def grid(r):
    """(columns, rows) of the packets of resolution r."""
    side = 128 if r else 64
    return tuple(math.ceil(math.ceil(n / 2 ** (LEVELS - r)) / side) for n in (W, H))


def first_packet(r):
    """The number of the first packet of resolution r: by resolution, row, column, colour."""
    return sum(a * b * 3 for a, b in map(grid, range(r)))


def lengths(segments, n):
    """The first n packet lengths of the index: seven bits a byte, the high bit set on all but a number's last."""
    b = np.frombuffer(segments, np.uint8)
    last = np.flatnonzero(b < 128)[:n]
    if len(last) < n:
        raise ValueError(f"the index holds {len(last)} lengths, not {n}")
    b = b[:last[-1] + 1].astype(np.int64)
    which = np.repeat(np.arange(n), np.diff(np.r_[-1, last]))
    return np.bincount(which, (b & 127) * 128.0 ** (last[which] - np.arange(len(b))), n).astype(np.int64)


def codestream(width, height, levels, exps, packets, at=(0, 0)):
    """A JPEG 2000 file of these packets, its three colours as they are stored (signed, no colour transform)."""
    seg = lambda m, body: struct.pack(">HH", m, len(body) + 2) + body
    x, y = at
    out = b"\xff\x4f" + seg(0xFF51, struct.pack(">HIIIIIIIIH", 0, x + width, y + height, x, y, x + width, y + height, x, y, 3) + b"\x8b\x01\x01" * 3)
    out += seg(0xFF52, bytes([5, 2, 0, 1, 0, levels, 4, 4, 0, 1]) + bytes([0x66 if levels == BASE else 0x77]) + b"\x77" * levels)
    out += seg(0xFF5C, exps)
    body = b"".join(packets)
    return out + struct.pack(">HHHIBB", 0xFF90, 10, 0, len(body) + 14, 0, 1) + b"\xff\x93" + body + b"\xff\xd9"


def larger(a):
    """A coarse picture (rows, columns, colours) at the next resolution: the wavelet's own way back with no detail."""
    for ax in (0, 1):
        b = np.moveaxis(a, ax, 0)
        nxt = np.concatenate([b[1:], b[-1:]])
        a = np.moveaxis(np.stack([b, (b + nxt) / 2], 1).reshape(-1, *b.shape[1:]), 0, ax)
    return a


def colours(a):
    """The stored planes (rows, columns, 3) as red, green, blue."""
    y, cb, cr = np.moveaxis(a, -1, 0)
    g = y - np.floor((cb + cr) / 4)
    return np.clip(np.rint(np.stack([cr + g, g, cb + g], -1) + 128), 0, 255).astype(np.uint8)


class Photo:
    def __init__(self, folder):
        self.folder, self.got = folder, 0
        folder.mkdir(parents=True, exist_ok=True)
        self.open_index()

    def bytes_at(self, a, n):
        for t in range(5):
            try:
                q = urllib.request.Request(URL, headers={**AGENT, "Range": f"bytes={a}-{a + n - 1}"})
                with urllib.request.urlopen(q, timeout=60) as r:
                    if r.status != 206:
                        raise OSError(f"no part of the file was given: {r.status}")
                    d = r.read()
                if len(d) == n:
                    self.got += n
                    return d
            except OSError:
                if t == 4:
                    raise
            time.sleep(2 * (t + 1))
        raise OSError("the photo file came back short")

    def open_index(self):
        """The packets' places, kept beside the photo's tiles once worked out."""
        f = self.folder / "index.npz"
        if f.exists():
            z = np.load(f)
            self.at, self.exps = z["at"], z["exps"].tobytes()
            return
        head = self.bytes_at(0, 1 << 14)
        p = head.index(b"\xff\x4f\xff\x51") + 2
        while (m := struct.unpack(">H", head[p:p + 2])[0]) != 0xFF90:
            n = struct.unpack(">H", head[p + 2:p + 4])[0]
            body = head[p + 4:p + 2 + n]
            if m == 0xFF51 and struct.unpack(">8I", body[2:34]) != (W, H, 0, 0, W, H, 0, 0) \
                    or m == 0xFF52 and body != bytes([5, 2, 0, 1, 1, LEVELS, 4, 4, 0, 1, 0x66]) + b"\x77" * LEVELS:
                raise ValueError("the photo file is not laid out as it was")
            if m == 0xFF5C:
                self.exps = body
            p += 2 + n
        parts = []                                       # the tile-parts: all but the last hold the index alone
        while True:
            h = self.bytes_at(p, 12)
            parts.append((p, struct.unpack(">I", h[6:10])[0]))
            if parts[-1][1] == 0:
                break
            p += parts[-1][1]
        q = parts[-1][0] + 12                            # its last segments, then the data
        while (h := self.bytes_at(q, 4))[:2] == b"\xff\x58":
            q += 2 + struct.unpack(">H", h[2:])[0]
        if h[:2] != b"\xff\x93":
            raise ValueError("no data after the index")
        n, seg = first_packet(TOP + 1), b""
        for a, size in parts[:-1]:
            d, i = self.bytes_at(a, size), 12
            while d[i:i + 2] == b"\xff\x58":
                k = struct.unpack(">H", d[i + 2:i + 4])[0]
                seg += d[i + 5:i + 2 + k]
                i += 2 + k
            if np.count_nonzero(np.frombuffer(seg, np.uint8) < 128) >= n:
                break
        self.at = q + 2 + np.r_[0, np.cumsum(lengths(seg, n))]
        np.savez(f, at=self.at, exps=np.frombuffer(self.exps, np.uint8))

    def packets(self, runs):
        """The bytes of runs of packets (first, last + 1), near ones asked for together."""
        ask = []
        for a, b in sorted(runs):
            s, e = int(self.at[a]), int(self.at[b])
            if ask and s - ask[-1][1] < 30000:
                ask[-1][1] = max(e, ask[-1][1])
            else:
                ask.append([s, e])
        with ThreadPoolExecutor(6) as ex:
            blocks = list(ex.map(lambda q: self.bytes_at(q[0], q[1] - q[0]), ask))
        starts = np.array([q[0] for q in ask])
        out = []
        for a, b in runs:
            i = int(np.searchsorted(starts, self.at[a], "right")) - 1
            s = int(self.at[a]) - ask[i][0]
            out.append(blocks[i][s:s + int(self.at[b] - self.at[a])])
        return out

    def base(self):
        from imagecodecs import jpeg2k_decode
        f = self.folder / "base.npy"
        if not f.exists():
            w, h = (math.ceil(n / 2 ** (LEVELS - BASE)) for n in (W, H))
            np.save(f, np.asarray(jpeg2k_decode(codestream(w, h, BASE, self.exps[:2 + 3 * BASE], self.packets([(0, first_packet(BASE + 1))])))).astype(np.int16))
        return np.load(f, mmap_mode="r")

    def window(self, x, y, spots):
        """The photo at 40 cm a pixel over CORE pixels from (x, y), multiples of CORE: (its first pixel, colours), a little
        margin kept. Only what the `spots` (u0, u1, v0, v1) in it need is asked for: elsewhere it is coarse."""
        from imagecodecs import jpeg2k_decode
        x0, y0, side = x - MARGIN, y - MARGIN, CORE + 2 * MARGIN
        w, h = W // 4, H // 4
        if x0 < 0 or y0 < 0 or x0 + side > w or y0 + side > h:
            raise ValueError("a window at the edge of the country")
        far = 128 * 2 ** K                               # the empty coarsest picture's packets: the window may begin inside one
        n0 = math.prod(-(-(q + side) // far) - q // far for q in (x0, y0))
        none, body, runs = b"\x00\xff\x92", [], []          # body: bytes, or the number of a run
        body.append(none * (n0 * 3))
        for r in range(BASE + 1, TOP + 1):
            step, m = 128 * 2 ** (TOP - r), REACH * 2 ** (TOP - r)
            c, first = grid(r)[0], first_packet(r)
            use = np.zeros((side // step, side // step), bool)
            for u0, u1, v0, v1 in spots:
                u0, u1, v0, v1 = max(u0, x - 8), min(u1, x + CORE + 8), max(v0, y - 8), min(v1, y + CORE + 8)
                use[int(v0 - m - y0) // step:int(v1 + m + 1 - y0) // step + 1, int(u0 - m - x0) // step:int(u1 + m + 1 - x0) // step + 1] = True
            for j, row in enumerate(use):
                cut = np.flatnonzero(np.diff(np.r_[False, row, False].astype(int)))
                at = 0
                for a, b in zip(cut[::2], cut[1::2]):
                    p = first + ((y0 // step + j) * c + x0 // step) * 3
                    body += [none * (3 * (int(a) - at)), len(runs)]
                    runs.append((p + 3 * int(a), p + 3 * int(b)))
                    at = int(b)
                body.append(none * (3 * (len(row) - at)))
        got = self.packets(runs)
        d = codestream(side, side, K, self.exps[:2] + self.exps[2 + 3 * BASE:2 + 3 * TOP], [got[q] if isinstance(q, int) else q for q in body], (x0, y0))
        detail = np.asarray(jpeg2k_decode(d)).astype(np.float32)
        s = 2 ** K
        a = np.asarray(self.base()[y0 // s:(y0 + side) // s + 1, x0 // s:(x0 + side) // s + 1]).astype(np.float32)
        for _ in range(K):
            a = larger(a)
        keep = slice(MARGIN - 8, MARGIN + CORE + 8)
        return (x - 8, y - 8), colours(detail[keep, keep] + a[:side, :side][keep, keep])


def places(tile, z):
    """The pixels of a web-map tile in the photo at 40 cm: (columns, rows), each 256 x 256."""
    n = 256 * 2 ** z
    lon = (tile[0] * 256 + np.arange(256) + 0.5) / n * 360 - 180
    lat = np.degrees(np.arctan(np.sinh(np.pi * (1 - 2 * (tile[1] * 256 + np.arange(256) + 0.5) / n))))
    e, m = lonlat_to_en(*(q.ravel() for q in np.meshgrid(lon, lat)))
    return (np.asarray(e).reshape(256, 256) - E0) / STEP, (N0 - np.asarray(m).reshape(256, 256)) / STEP


def sample(img, u, v):
    """The colours at (u, v) of a picture, between its pixels."""
    i, j = np.floor(u).astype(int), np.floor(v).astype(int)
    a, b = (u - i)[..., None], (v - j)[..., None]
    q = img.astype(np.float32)[j.min():j.max() + 2, i.min():i.max() + 2]
    i, j = i - i.min(), j - j.min()
    return np.clip(np.rint((q[j, i] * (1 - a) + q[j, i + 1] * a) * (1 - b) + (q[j + 1, i] * (1 - a) + q[j + 1, i + 1] * a) * b), 0, 255).astype(np.uint8)


def made(photo, tiles, z, most, log=print):
    """(tile, its colours) for each, window by window; a tile over two windows is put together."""
    by, part, spot = {}, {}, {}
    for t in tiles:
        u, v = places(t, z)
        spot[t] = u.min(), u.max(), v.min(), v.max()
        for k in {(int(a) // CORE, int(b) // CORE) for a in (u.min(), u.max()) for b in (v.min(), v.max())}:
            by.setdefault(k, []).append(t)
    left = {t: sum(t in v for v in by.values()) for t in tiles}
    for n, (k, ts) in enumerate(sorted(by.items())):
        if photo.got > most:
            raise SystemExit("stopped: the most allowed is reached")
        (x, y), img = photo.window(k[0] * CORE, k[1] * CORE, [spot[t] for t in ts])
        for t in ts:
            u, v = places(t, z)
            here = (np.floor(u / CORE) == k[0]) & (np.floor(v / CORE) == k[1])
            out = part.setdefault(t, np.zeros((256, 256, 3), np.uint8))
            out[here] = sample(img, np.clip(u - x, 0, CORE + 14), np.clip(v - y, 0, CORE + 14))[here]
            left[t] -= 1
            if not left[t]:
                yield t, part.pop(t)
        log(f"window {n + 1} of {len(by)}: {len(ts)} tiles, {photo.got / 1e6:.0f} MB so far", flush=True)


def check(photo, have, folder, z, n, most):
    """How far made tiles are from the map service's, for n tiles that are here, near each other: the largest mean difference."""
    from PIL import Image
    mid = have[len(have) // 2]
    some = sorted(have, key=lambda t: abs(t[0] - mid[0]) + abs(t[1] - mid[1]))[:n]
    d = []
    for t, a in made(photo, some, z, most):
        b = np.asarray(Image.open(folder / f"{t[0]}_{t[1]}.jpg").convert("RGB")).astype(float)
        d.append(np.abs(np.median(a.reshape(-1, 3), 0) - np.median(b.reshape(-1, 3), 0)).max())
        d[-1] = max(d[-1], np.abs(a.reshape(32, 8, 32, 8, 3).mean((1, 3)) - b.reshape(32, 8, 32, 8, 3).mean((1, 3))).mean())
    print(f"{len(d)} tiles made and compared: apart by {np.mean(d):.2f} of 255 on average, {max(d):.2f} at most", flush=True)
    return max(d)


def main(argv=None) -> int:
    from PIL import Image
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("area")
    ap.add_argument("--check", type=int, default=0)
    ap.add_argument("--most-mb", type=float, default=150.0)
    ap.add_argument("--dry", action="store_true")
    a = ap.parse_args(argv)
    p = params()["roofs"]
    z = int(p["zoom"])
    folder = raw_dir() / p["ortho_dir"] / str(z)
    want = tiles_over(to_ll_geom(area_polygon(a.area).buffer(80)), z)
    have = [t for t in want if (folder / f"{t[0]}_{t[1]}.jpg").exists()]
    todo = sorted(set(want) - set(have))
    print(f"{a.area}: {len(want)} tiles, {len(todo)} missing", flush=True)
    if a.dry or not (todo or a.check):
        return 0
    photo, most = Photo(raw_dir() / p["ortho_dir"] / "open"), a.most_mb * 1e6
    if check(photo, have, folder, z, a.check or 40, most) > APART:
        print("not the same photo: nothing written")
        return 2
    if a.check:
        return 0
    n = 0
    for t, img in made(photo, todo, z, most):
        b = BytesIO()
        Image.fromarray(img).save(b, "JPEG", quality=90)
        part = folder / f"{t[0]}_{t[1]}.part"
        part.write_bytes(b.getvalue())
        part.rename(part.with_suffix(".jpg"))
        n += 1
    print(f"{n} of {len(todo)} made, {photo.got / 1e6:.1f} MB", flush=True)
    return 0 if n == len(todo) else 1


if __name__ == "__main__":
    sys.exit(main())
