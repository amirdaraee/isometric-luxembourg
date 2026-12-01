"""Layer 3, the water's flow (spec layer-03-water.md, "Flow"): for the viewer's moving water, a grid over the
water of which way it flows and how fast, and where it runs white under a weir.

The way it flows is the map's: an OSM waterway line is drawn downstream. A cell of water takes the direction of
the nearest line (smoothed over a few metres, so a bend is a bend and not a corner); it flows fastest in the middle
and slower by the banks; water further than `still_m` from any line (a pond, a basin) stands still. A weir (OSM
waterway=weir) has white water on it and for `foam_m` downstream of it, fading.

The field itself (`field`) is given lines and a mask and knows nothing of the scene, so it is tested on its own
(v2/layers/tests/test_flow.py).
"""
from __future__ import annotations

import numpy as np
from scipy import ndimage


def _nearest_on_lines(px, py, lines):
    """Per point: the distance to the nearest of the lines, the unit tangent there, and the line's index."""
    best = np.full(px.shape, np.inf)
    tx, ty, which = np.zeros(px.shape), np.zeros(px.shape), np.full(px.shape, -1)
    for li, ln in enumerate(lines):
        ln = np.asarray(ln, float)
        for a, b in zip(ln[:-1], ln[1:]):
            v = b - a
            L2 = float(v @ v)
            if L2 < 1e-9:
                continue
            t = np.clip(((px - a[0]) * v[0] + (py - a[1]) * v[1]) / L2, 0.0, 1.0)
            d = np.hypot(a[0] + v[0] * t - px, a[1] + v[1] * t - py)
            m = d < best
            best[m] = d[m]
            L = np.sqrt(L2)
            tx[m], ty[m], which[m] = v[0] / L, v[1] / L, li
    return best, tx, ty, which


def field(mask, e0, n0, step, lines, speeds, weirs, P):
    """The flow on a grid. mask: (H, W) bool, a cell of water (row 0 at n0, north up; column 0 at e0; a cell's
    centre at e0 + (c + 0.5) step). lines: the waterways as (n, 2) arrays, drawn downstream; speeds: one per line
    (1 a river). weirs: lines across the water. Returns (H, W, 4) uint8: the direction's east and north parts
    (0..255 for -1..1), the speed (0 still, 255 the fastest), and 0 where there is no water, else 1 + the white
    water (0..254)."""
    H, W = mask.shape
    out = np.zeros((H, W, 4), np.uint8)
    ys, xs = np.nonzero(mask)
    if not len(ys):
        return out
    px, py = e0 + (xs + 0.5) * step, n0 + (ys + 0.5) * step
    dx, dy = np.zeros((H, W)), np.zeros((H, W))
    sp = np.zeros((H, W))
    if lines:
        d, tx, ty, which = _nearest_on_lines(px, py, lines)
        near = d < P["still_m"]
        dx[ys[near], xs[near]], dy[ys[near], xs[near]] = tx[near], ty[near]
        sp[ys[near], xs[near]] = np.asarray(speeds, float)[which[near]]
        # a bend is a bend: the direction smoothed over the water (not over the land, which has none)
        s = P["smooth_m"] / step
        w = ndimage.gaussian_filter((sp > 0).astype(float), s)
        gx, gy = ndimage.gaussian_filter(dx, s), ndimage.gaussian_filter(dy, s)
        with np.errstate(invalid="ignore", divide="ignore"):
            gx, gy = np.where(w > 1e-6, gx / w, 0), np.where(w > 1e-6, gy / w, 0)
        n = np.hypot(gx, gy)
        ok = (sp > 0) & (n > 1e-3)
        dx, dy = np.where(ok, gx / np.maximum(n, 1e-9), 0), np.where(ok, gy / np.maximum(n, 1e-9), 0)
        sp = np.where(ok, sp, 0)
        # slower by the banks: by the distance to the water's edge
        bank = ndimage.distance_transform_edt(mask) * step
        sp = sp * np.clip(bank / P["bank_m"], P["bank_speed"], 1.0)
    foam = np.zeros((H, W))
    for wl in weirs:
        d, _, _, _ = _nearest_on_lines(px, py, [wl])
        wl = np.asarray(wl, float)
        mid = wl.mean(0)
        # downstream of it: on the side the water at the weir's middle flows to
        j = np.argmin(np.hypot(px - mid[0], py - mid[1]))
        fl = np.array([dx[ys[j], xs[j]], dy[ys[j], xs[j]]])
        down = ((px - mid[0]) * fl[0] + (py - mid[1]) * fl[1]) > -P["weir_m"]
        f = np.where(down, np.clip(1.0 - d / P["foam_m"], 0.0, 1.0), np.where(d < P["weir_m"], 1.0, 0.0))
        foam[ys, xs] = np.maximum(foam[ys, xs], f)
    out[..., 0] = np.clip(np.round(dx * 127 + 128), 0, 255)
    out[..., 1] = np.clip(np.round(dy * 127 + 128), 0, 255)
    out[..., 2] = np.clip(np.round(sp * 255), 0, 255)
    out[..., 3] = np.where(mask, 1 + np.clip(np.round(foam * 254), 0, 254), 0)
    return out


def build(R, P, ground_osm):
    """The flow grid of the scene's drawn water: (array, meta). ground_osm: the fetched OSM ground elements (its
    weirs)."""
    import shapely

    from v2.data.geo import lonlat_to_en
    sc = R.scene
    polys = R.water_drawn
    step = float(P["step_m"])
    if not polys:
        return np.zeros((1, 1, 4), np.uint8), {"e0": 0.0, "n0": 0.0, "step": step, "width": 1, "height": 1}
    u = shapely.unary_union(polys).intersection(sc.polygon.buffer(20))
    x0, y0, x1, y1 = u.bounds
    e0, n0 = np.floor(x0) - step, np.floor(y0) - step
    W, H = int(np.ceil((x1 - e0) / step)) + 2, int(np.ceil((y1 - n0) / step)) + 2
    xs, ys = e0 + (np.arange(W) + 0.5) * step, n0 + (np.arange(H) + 0.5) * step
    X, Y = np.meshgrid(xs, ys)
    mask = shapely.contains_xy(u, X.ravel(), Y.ravel()).reshape(H, W)
    lines, speeds = [], []
    for ln in sc.water["lines"]:
        if ln.get("tunnel") or ln["kind"] not in P["speed"]:
            continue
        lines.append(np.array(ln["en"], float))
        speeds.append(float(P["speed"][ln["kind"]]))
    weirs = []
    for el in ground_osm:
        if el.get("tags", {}).get("waterway") != "weir":
            continue
        geo = [el] if el["type"] == "node" else el.get("geometry", [])
        if not geo:
            continue
        e, n = lonlat_to_en(np.array([g["lon"] for g in geo]), np.array([g["lat"] for g in geo]))
        pts = np.column_stack([e, n])
        if len(pts) == 1:                    # a weir mapped as a point: across the water there, 12 m wide
            _, tx, ty, _ = _nearest_on_lines(pts[:, 0], pts[:, 1], lines) if lines else (0, np.array([1.0]), np.array([0.0]), 0)
            across = np.array([-ty[0], tx[0]])
            pts = np.array([pts[0] - across * 6, pts[0] + across * 6])
        if u.buffer(3).intersects(shapely.LineString(pts)):
            weirs.append(pts)
    A = field(mask, e0, n0, step, lines, speeds, weirs, P)
    return A, {"e0": float(e0), "n0": float(n0), "step": step, "width": W, "height": H, "file": "flow.bin",
               "cells": int(mask.sum()), "flowing": int((A[..., 2] > 0).sum()), "white": int((A[..., 3] > 1).sum()),
               "lines": len(lines), "weirs": len(weirs)}
