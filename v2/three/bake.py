"""Surfaces with a picture on them: charts, their colours and their sheets (spec: v2/docs/specs/three-viewer.md rule 4).

A chart is one flat piece of a mesh laid out at TEXEL metres. Its colours come from the drawing code, asked at each
texel's own place in the world. A chart of one colour needs no picture: its triangles carry the colour."""
from __future__ import annotations

import io
import json
import zlib

import numpy as np
from scipy import ndimage

from v2.layers.common import cam
from v2.layers.geometry import tri_normals

TEXEL = cam()["mpp"]            # the art's own pixel
PAD = 4                         # texels drawn past a chart's edge (two halvings of the sheet read inside it)
SHEET = 4096                    # a sheet's longest side
FLAT_TOL = 0.04                 # a chart's corners lie this near its plane (m), else it is cut into triangles

VERTEX = np.dtype([("pos", "<f4", 3), ("nrm", "<i2", 4), ("col", "u1", 4), ("uv", "<f4", 2), ("meta", "u1", 4), ("ext", "<f4", 2)])
MAT = {"flat": 0, "sheet": 1, "stone": 2, "bars": 3, "ballast": 4, "masonry": 5, "rock": 6}
ONE_SIDED, UNCUT, CUT = 1, 2, 4   # meta w: seen from its normal's side only; a landmark's own whole; its cut


def shorten(V, T, most=(SHEET - 2 * PAD - 2) * TEXEL):
    """A mesh with no edge longer than a sheet: (V, T, the triangle each one is a part of). Such a triangle is halved
    at the middle of its longest edge, as its neighbour across that edge is; a mesh without one is given back."""
    of = np.arange(len(T))
    while len(T):
        q = V[T]
        e = np.linalg.norm(q - np.roll(q, -1, axis=1), axis=2)            # edge k: corner k to k + 1
        long = e.max(1) > most
        if not long.any():
            break
        k = e[long].argmax(1)
        t, i = T[long], np.arange(long.sum())
        a, b, c = t[i, k], t[i, (k + 1) % 3], t[i, (k + 2) % 3]
        mid = len(V) + i
        V = np.concatenate([V, (V[a] + V[b]) / 2])
        T = np.concatenate([T[~long], np.column_stack([a, mid, c]), np.column_stack([mid, b, c])])
        of = np.concatenate([of[~long], of[long], of[long]])
    return V, T, of


def basis(n):
    """Two directions in the plane of normal n: level (along an eave or a wall's courses), and up it."""
    if abs(n[2]) > 0.9995:
        a = np.array([1.0, 0.0, 0.0])
    else:
        a = np.array([-n[1], n[0], 0.0]) / np.hypot(n[0], n[1])
    b = np.cross(n, a)
    return a, b / np.linalg.norm(b)


class Chart:
    __slots__ = ("rows", "a", "b", "n", "o", "w", "h", "st", "rgb", "on", "x", "y", "tri")


def charts_of(V, T, key, plan=False):
    """The charts of a mesh: its triangles by `key` (a number a triangle), each group in one plane or cut up."""
    nrm, area = tri_normals(V, T)
    order = np.argsort(key, kind="stable")
    out = []
    for rows in np.split(order, np.flatnonzero(np.diff(key[order])) + 1) if len(order) else []:
        rows = rows[area[rows] > 1e-6]
        if not len(rows):
            continue
        todo = [rows]
        while todo:
            r = todo.pop()
            n = np.array([0.0, 0.0, 1.0]) if plan else nrm[r[area[r].argmax()]]
            P = V[T[r]].reshape(-1, 3)
            off = (P - P.mean(0)) @ n
            if not plan and len(r) > 1 and np.ptp(off) > 2 * FLAT_TOL:
                todo.extend(r[i:i + 1] for i in range(len(r)))
                continue
            c = Chart()
            c.rows, c.n = r, n
            c.a, c.b = basis(n)
            if not plan and abs(n[2]) > 0.9995:                    # a level face: along its longest side, less waste
                q = V[T[r]]
                e = (q - np.roll(q, 1, axis=1)).reshape(-1, 3)
                k = e[np.linalg.norm(e, axis=1).argmax()]
                c.a = np.array([k[0], k[1], 0.0]) / max(np.hypot(k[0], k[1]), 1e-9)
                c.b = np.cross(n, c.a)
            s, t = P @ c.a, P @ c.b
            c.w, c.h = (int(np.ceil(np.ptp(v) / TEXEL)) + 2 * PAD + 1 for v in (s, t))
            if max(c.w, c.h) > SHEET and len(r) > 1:
                k = V[T[r]].mean(1) @ (c.a if c.w > c.h else c.b)
                half = k <= np.median(k)
                if half.all():
                    half = np.arange(len(r)) < len(r) // 2
                todo.extend([r[half], r[~half]])
                continue
            if max(c.w, c.h) > SHEET:
                raise ValueError(f"a triangle of {max(c.w, c.h) * TEXEL:.0f} m does not fit on a sheet: shorten() the mesh first")
            c.o = c.a * s.min() + c.b * t.min() + n * (P.mean(0) @ n)
            c.st = np.stack([(s - s.min()) / TEXEL + PAD, (t - t.min()) / TEXEL + PAD], -1).reshape(-1, 3, 2)
            out.append(c)
    return out


def fill(c):
    """The texels of a chart to draw: c.on (a mask), and for each of them its x, y and the triangle it belongs to."""
    who = np.full((c.h, c.w), -1, np.int32)
    for i, t in enumerate(c.st):
        x0, y0 = np.maximum(np.floor(t.min(0)).astype(int) - 1, 0)
        x1, y1 = np.minimum(np.ceil(t.max(0)).astype(int) + 1, [c.w, c.h])
        X, Y = np.meshgrid(np.arange(x0, x1) + 0.5, np.arange(y0, y1) + 0.5)
        ins = np.ones(X.shape, bool)
        p, q = t[1] - t[0], t[2] - t[0]
        d = p[0] * q[1] - p[1] * q[0]
        for k in range(3):
            p, q = t[k], t[(k + 1) % 3]
            L = max(np.hypot(*(q - p)), 1e-9)
            ins &= np.sign(d) * ((q[0] - p[0]) * (Y - p[1]) - (q[1] - p[1]) * (X - p[0])) >= -0.75 * L
        who[y0:y1, x0:x1][ins] = i
    far, (iy, ix) = ndimage.distance_transform_edt(who < 0, return_indices=True)
    c.on = far <= PAD + 1
    y, x = np.nonzero(c.on)
    c.x, c.y = x.astype(np.int32), y.astype(np.int32)
    c.tri = c.rows[np.maximum(who[iy[c.on], ix[c.on]], 0)].astype(np.int32)
    return c


def places(c):
    """The world points of a filled chart's texels."""
    return c.o + np.outer((c.x + 0.5 - PAD) * TEXEL, c.a) + np.outer((c.y + 0.5 - PAD) * TEXEL, c.b)


def pack(sizes, width):
    """Places of (w, h) boxes on a sheet `width` wide, in shelves: x, y of each and the height used."""
    xy = np.zeros((len(sizes), 2), int)
    x = y = shelf = 0
    for i in sorted(range(len(sizes)), key=lambda i: (-sizes[i][1], -sizes[i][0])):
        w, h = sizes[i]
        if x + w > width:
            x, y, shelf = 0, y + shelf, 0
        xy[i] = x, y
        x, shelf = x + w, max(shelf, h)
    return xy, y + shelf


def sheets(charts):
    """Charts with a picture onto as few sheets as hold them: [(charts, places, width, height)]."""
    out, left = [], sorted(charts, key=lambda c: -c.h)
    while left:
        n = len(left)
        while True:
            part = left[:n]
            area = sum(c.w * c.h for c in part)
            width = min(SHEET, max(64, max(c.w for c in part), int(2 ** np.ceil(np.log2(max(area, 1) ** 0.5)))))
            xy, height = pack([(c.w, c.h) for c in part], width)
            if height <= SHEET or n == 1:
                break
            n = max(1, int(n * 0.7))
        out.append((part, xy, width, min(int(np.ceil(height / 4) * 4), SHEET)))
        left = left[n:]
    return out


def vertices(V, T, rows, origin, nrm, col, mat, meta, bias=0.0, uv=None, ext=None):
    """Triangles as VERTEX rows, three each. col, mat, meta, bias, ext: one per triangle (or one for all)."""
    v = np.zeros((len(rows), 3), VERTEX)
    v["pos"] = V[T[rows]] - origin
    v["nrm"][..., :3] = np.round(nrm[:, None, :] * 32767)
    v["nrm"][..., 3] = np.round(np.broadcast_to(bias, len(rows))[:, None] * 8192)       # m, up to 4
    v["col"][..., :3] = np.clip(np.round(np.broadcast_to(col, (len(rows), 3)))[:, None, :], 0, 255)
    v["col"][..., 3] = np.broadcast_to(mat, len(rows))[:, None]
    v["meta"] = np.broadcast_to(meta, (len(rows), 4))[:, None, :]
    if uv is not None:
        v["uv"] = uv
    if ext is not None:
        v["ext"] = np.broadcast_to(ext, (len(rows), 2))[:, None, :]
    return v.reshape(-1)


def webp(a):
    from PIL import Image
    f = io.BytesIO()
    Image.fromarray(a).save(f, "WEBP", lossless=True, quality=60, method=4, exact=True)
    return f.getvalue()


def quarter(a):
    """A sheet at a quarter of its size, its empty texels left out of the means."""
    h, w = a.shape[0] // 4, a.shape[1] // 4
    b = a[:h * 4, :w * 4].astype(np.float32).reshape(h, 4, w, 4, 4)
    m = b[..., 3:] / 255
    s = m.sum((1, 3))
    c = (b[..., :3] * m).sum((1, 3)) / np.maximum(s, 1e-6)
    return np.concatenate([np.round(c), np.where(s > 0, 255, 0)], -1).astype(np.uint8)


def write_deflated(path, data):
    path.write_bytes(zlib.compress(data if isinstance(data, bytes) else data.tobytes(), 6))
    return path.stat().st_size


def write_json(path, d):
    path.write_text(json.dumps(d, separators=(",", ":")))
