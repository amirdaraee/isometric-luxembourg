"""The v2 camera and map-pixel coordinate system (spec: v2/docs/specs/camera.md).

v1's camera is kept exactly: an orthographic 2:1 dimetric view from the south-east, looking north-west, 30 degrees
above the horizon, in LUREF (EPSG:2169) metres with the local origin (70000, 65000). Screen metres:

    sx = (le + ln) / sqrt(2)                              le, ln = E - 70000, N - 65000
    sy = (ln - le) / sqrt(2) * sin(30) + z * cos(30)      (y up)
    depth = (ln - le) / sqrt(2) * cos(30) - z * sin(30)   (smaller is nearer the camera)

Map pixels: px = (sx - sx0) / mpp, py = (sy1 - sy) / mpp, with v2's mpp = 0.125 m (v1: 0.25 m). v2's frame origin
(sx0, sy1) is v1's moved by whole v1 frames (2048 v1 px = 512 m) so the whole commune has positive pixels, which
makes the conversion to v1 pixels exact and simple:

    v1_px = v2_px / 2 - v1_offset_px        (v1_offset_px from camera.json, whole multiples of 2048)

**Map pixels and art pixels.** A map pixel (0.125 m, `camera()`) is the unit of places: the scene's pixel positions,
the viewer's address (?x, ?y, ?z) and the owner's notes are in map pixels and never change. The art (every layer
tile, and everything the layer stages and their checks measure in pixels) is drawn at `detail()` art pixels per map
pixel along each axis: `art_camera()` is the same camera with mpp = 0.125 / detail. Detail 1 is the quick draft,
detail 2 the fine build (camera.json "detail", or V2_DETAIL).

**Heading.** The owner, 3 Dec 2026, asked for a map that turns, as the Rio map does, in four directions. The camera
can stand in the south-east (heading 0, v1's and the formulas above), the north-east (1), the north-west (2) or the
south-west (3): `heading()`, V2_HEADING, a quarter turn counter-clockwise each. Only the screen frame (u across the
screen, f into it) turns with it: `to_uf`, `from_uf` (exact for each heading: sums of le and ln times 1/sqrt(2)), and
the frame of map pixels, `frame()` (heading 0: camera.json's; the others: the commune's extent seen that way, whole
512 m frames from the origin). Places stay in LUREF; the viewer's address keeps the heading.
"""
from __future__ import annotations

import json
import math
import os
from functools import lru_cache

import numpy as np

from v2.config import CONFIG

R = 1 / math.sqrt(2)


@lru_cache(maxsize=None)
def camera() -> dict:
    return json.loads((CONFIG / "camera.json").read_text())


DETAILS = (1, 2)


def detail() -> int:
    """Art pixels per map pixel along each axis: V2_DETAIL, or camera.json "detail" (1 the draft, 2 the fine build)."""
    d = int(os.environ.get("V2_DETAIL") or camera().get("detail", 1))
    if d not in DETAILS:
        raise SystemExit(f"unknown detail {d!r}; known: {', '.join(map(str, DETAILS))}")
    return d


@lru_cache(maxsize=None)
def art_camera() -> dict:
    """The camera of the art: `camera()` with detail() art pixels per map pixel (mpp, and the frame's size in pixels)."""
    c, d = camera(), detail()
    f = frame()
    return {**c, "detail": d, "map_mpp": c["mpp"], "mpp": c["mpp"] / d, "heading": heading(),
            "frame": {**f, "width_px": f["width_px"] * d, "height_px": f["height_px"] * d}}


HEADINGS = (0, 1, 2, 3)


def heading() -> int:
    """The camera's heading in quarter turns counter-clockwise from the south-east: V2_HEADING, else 0."""
    h = int(os.environ.get("V2_HEADING") or camera().get("heading", 0))
    if h not in HEADINGS:
        raise SystemExit(f"unknown heading {h!r}; known: 0 1 2 3")
    return h


def to_uf(le, ln, h=None):
    """Plan offsets from the origin (m) to the screen frame: u across the screen (right), f into it (forward)."""
    h = heading() if h is None else h
    le, ln = np.asarray(le, float), np.asarray(ln, float)
    if h == 0:
        return (le + ln) * R, (ln - le) * R
    if h == 1:
        return (ln - le) * R, -(le + ln) * R
    if h == 2:
        return -(le + ln) * R, (le - ln) * R
    return (le - ln) * R, (le + ln) * R


def from_uf(u, f, h=None):
    """The inverse of to_uf: (le, ln)."""
    h = heading() if h is None else h
    u, f = np.asarray(u, float), np.asarray(f, float)
    if h == 0:
        return (u - f) * R, (u + f) * R
    if h == 1:
        return -(u + f) * R, (u - f) * R
    if h == 2:
        return (f - u) * R, -(u + f) * R
    return (u + f) * R, (f - u) * R


def axes(h=None):
    """The screen's right and the view's forward (into the screen) as horizontal unit vectors (E, N)."""
    r = from_uf(1.0, 0.0, h)
    f = from_uf(0.0, 1.0, h)
    return np.array([float(r[0]), float(r[1])]), np.array([float(f[0]), float(f[1])])


@lru_cache(maxsize=None)
def frame(h=None) -> dict:
    """The frame of map pixels for a heading: camera.json's for heading 0; for another, the commune's extent with
    300 m round it, from 150 to 480 m high, seen that way, its corner on whole 512 m steps from the origin."""
    h = heading() if h is None else h
    c = camera()
    if h == 0:
        return dict(c["frame"])
    from v2.data.geo import area_polygon
    e0, n0, e1, n1 = area_polygon("commune").buffer(300).bounds
    oe, on = c["origin_en"]
    E = np.array([e0, e1, e0, e1] * 2) - oe; N = np.array([n0, n0, n1, n1] * 2) - on
    Z = np.r_[[150.0] * 4, [480.0] * 4]
    el = math.radians(c["elevation_deg"])
    u, f = to_uf(E, N, h)
    sy = f * math.sin(el) + Z * math.cos(el)
    step = 512.0
    sx0, sy1 = math.floor(u.min() / step) * step, math.ceil(sy.max() / step) * step
    tile = c["tile_px"]
    return {"sx0": sx0, "sy1": sy1, "width_px": math.ceil((u.max() - sx0) / c["mpp"] / tile) * tile,
            "height_px": math.ceil((sy1 - sy.min()) / c["mpp"] / tile) * tile, "heading": h}


def _c():
    c = camera()
    return c["origin_en"][0], c["origin_en"][1], math.radians(c["elevation_deg"]), c


def to_screen(e, n, z):
    """LUREF metres and height (m) to screen metres (sx, sy), y up."""
    oe, on, el, _ = _c()
    sx, f = to_uf(np.asarray(e, float) - oe, np.asarray(n, float) - on)
    sy = f * math.sin(el) + np.asarray(z, float) * math.cos(el)
    return sx, sy


def depth(e, n, z):
    """Distance along the view ray, in metres: smaller is nearer the camera."""
    oe, on, el, _ = _c()
    _, f = to_uf(np.asarray(e, float) - oe, np.asarray(n, float) - on)
    return f * math.cos(el) - np.asarray(z, float) * math.sin(el)


def en_to_px(e, n, z, mpp: float | None = None):
    """LUREF metres and height to v2 map pixels (float)."""
    c, fr = camera(), frame()
    mpp = mpp or c["mpp"]
    sx, sy = to_screen(e, n, z)
    return (sx - fr["sx0"]) / mpp, (fr["sy1"] - sy) / mpp


def px_to_en(px, py, z):
    """Inverse of en_to_px for a known height."""
    oe, on, el, c = _c()
    fr = frame()
    sx = fr["sx0"] + np.asarray(px, float) * c["mpp"]
    sy = fr["sy1"] - np.asarray(py, float) * c["mpp"]
    f = (sy - np.asarray(z, float) * math.cos(el)) / math.sin(el)
    le, ln = from_uf(sx, f)
    return le + oe, ln + on


def v2_to_v1_px(px, py):
    c = camera()
    k = c["mpp"] / c["v1"]["mpp"]
    return np.asarray(px) * k - c["v1_offset_px"][0], np.asarray(py) * k - c["v1_offset_px"][1]


def v1_to_v2_px(x, y):
    c = camera()
    k = c["v1"]["mpp"] / c["mpp"]
    return (np.asarray(x) + c["v1_offset_px"][0]) * k, (np.asarray(y) + c["v1_offset_px"][1]) * k


def v1_px_to_en(x, y, ground, zmin=150.0, zmax=480.0, dz=0.02):
    """v1 map pixels (on the ground) to LUREF metres, solving for the ground height with `ground(e, n)`.

    A pixel is a ray; the place is where the ray meets the ground. On cliffs the ray can meet it more than once, so
    the ray is scanned from the camera side (high z first) and the first crossing is kept (the visible one), then
    refined by bisection. v1's pixels were made with v1's terrain, so pass v1's sampler for exact round trips."""
    c = camera()
    v = c["v1"]
    sx = v["sx0"] + np.atleast_1d(np.asarray(x, float)) * v["mpp"]
    sy = v["sy1"] - np.atleast_1d(np.asarray(y, float)) * v["mpp"]
    oe, on, el, _ = _c()

    def at(z):
        f = (sy - z * math.cos(el)) / math.sin(el)
        return (sx - f) * R + oe, (sx + f) * R + on

    zs = np.arange(zmax, zmin, -dz)
    hi = np.full(sx.shape, np.nan); lo = np.full(sx.shape, np.nan)
    exact = np.full(sx.shape, np.nan)
    prev = None
    for z in zs:
        e, n = at(np.full(sx.shape, z))
        d = z - ground(e, n)                     # > 0 above the ground
        if prev is not None:
            hit = np.isnan(hi) & (prev > 0) & (d <= 0)
            hi[hit] = z + dz; lo[hit] = z
        near = np.isnan(exact) & (np.abs(d) <= dz / 2)
        exact[near] = z                          # a true root (a stepped terrain can jump past one)
        prev = d
    for _ in range(30):
        mid = (hi + lo) / 2
        e, n = at(mid)
        above = mid - ground(e, n) > 0
        hi = np.where(above, mid, hi); lo = np.where(above, lo, mid)
    z = (hi + lo) / 2
    # prefer a true root to a jump in a stepped (cell-valued) terrain
    e, n = at(z)
    off = np.abs(z - ground(e, n)) > dz
    z = np.where(off & np.isfinite(exact), exact, z)
    e, n = at(z)
    return e, n, z


def suggest_frame(bbox_en, zmin=150.0, zmax=480.0, tile_px=512):
    """The v2 frame for an extent: v1's origin moved by whole v1 frames so every pixel is positive."""
    v = camera()["v1"]
    e0, n0, e1, n1 = bbox_en
    E = np.array([e0, e1, e0, e1] * 2); N = np.array([n0, n0, n1, n1] * 2); Z = np.r_[[zmin] * 4, [zmax] * 4]
    sx, sy = to_screen(E, N, Z)
    step = v["frame_px"] * v["mpp"]                       # 512 m
    k = max(0, math.ceil((v["sx0"] - sx.min()) / step))
    j = max(0, math.ceil((sy.max() - v["sy1"]) / step))
    sx0, sy1 = v["sx0"] - k * step, v["sy1"] + j * step
    mpp = camera()["mpp"]
    w = math.ceil((sx.max() - sx0) / mpp / tile_px) * tile_px
    h = math.ceil((sy1 - sy.min()) / mpp / tile_px) * tile_px
    return {"sx0": sx0, "sy1": sy1, "width_px": w, "height_px": h,
            "v1_offset_px": [k * v["frame_px"], j * v["frame_px"]]}
