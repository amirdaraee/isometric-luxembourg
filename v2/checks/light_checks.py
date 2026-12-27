"""The shadow height map against the faces it is drawn from (gate G1, check_heightmap).

The map is drawn in plan from the renderer's meshes, and check_shadows only asks that the released map is the one the
same code draws again. This check holds each cell to the faces themselves: no building or structure stands higher in
the map than the highest corner of any face over its cell, no structure's underside hangs lower than the lowest, and
no height sits at the most the map can store (light.py fit_units makes the unit coarser for a tall thing).
(29 Nov 2026: a margin at the faces' edges let the walls, lines in plan as tall as the building, write heights far
outside their own: 1,698 cells stood more than 3 m over their roofs, 294 at the map's ceiling, and cast streaks of
shadow across the roofs. Every other check passed. The same day the underside rule found the Red Bridge's deck,
75 m over the valley, stored at the map's ceiling of 63.75 m, top and underside alike.)
"""
from __future__ import annotations

import json

import numpy as np

from v2.checks.framework import Report
from v2.layers.common import Scene, unpack_bin
from v2.layers.light import HeightMap
from v2.layers.render import Renderer

REACH = 1.0       # cells: a face counts over a cell when its plan bounding box, grown by this much, holds the centre
ROUND_M = 0.01    # the ground is stored to the centimetre


def face_bounds(hm, V, T):
    """Per plan cell, the highest and the lowest corner of the faces over it (-inf and inf where there is none).
    V: (n, 3) world E, N, z; T: (m, 3) corner indices."""
    h, w = hm.shape
    hi = np.full((h, w), -np.inf)
    lo = np.full((h, w), np.inf)
    if not len(T):
        return hi, lo
    x = (V[T, 0] - hm.e0) / hm.step
    y = (V[T, 1] - hm.n0) / hm.step
    z = V[T, 2]
    j0 = np.maximum(np.ceil(x.min(1) - REACH - 0.5).astype(np.int64), 0)
    j1 = np.minimum(np.floor(x.max(1) + REACH - 0.5).astype(np.int64), w - 1)
    i0 = np.maximum(np.ceil(y.min(1) - REACH - 0.5).astype(np.int64), 0)
    i1 = np.minimum(np.floor(y.max(1) + REACH - 0.5).astype(np.int64), h - 1)
    zt, zb = z.max(1), z.min(1)
    for k in np.flatnonzero((j0 <= j1) & (i0 <= i1)):
        a = hi[i0[k]:i1[k] + 1, j0[k]:j1[k] + 1]
        np.maximum(a, zt[k], out=a)
        b = lo[i0[k]:i1[k] + 1, j0[k]:j1[k] + 1]
        np.minimum(b, zb[k], out=b)
    return hi, lo


def over_and_under(hm, hi, lo, top, bottom=None, least=0.0):
    """How far (m) each cell's top stands over the highest corner above it, and its underside under the lowest: zero
    where it is within them. top, bottom: heights over the map's ground; least: the smallest top the map stores."""
    on = top > 0
    over = np.where(on, hm.terrain + top - np.maximum(hi, hm.terrain + least), 0.0)
    under = np.zeros(hm.shape)
    if bottom is not None:
        under = np.where(on & (bottom > 0), lo - (hm.terrain + bottom), 0.0)
    return np.maximum(over, 0.0), np.maximum(under, 0.0)


def _examples(hm, a, n=4):
    idx = np.argpartition(a, -min(a.size, n), axis=None)[-n:]
    idx = idx[np.argsort(a.flat[idx])[::-1]]
    i, j = np.unravel_index(idx, a.shape)
    return [{"e": round(hm.e0 + (jj + 0.5) * hm.step, 2), "n": round(hm.n0 + (ii + 0.5) * hm.step, 2), "m": round(float(a[ii, jj]), 2)}
            for ii, jj in zip(i, j) if a[ii, jj] > 0]


def check_heightmap(ctx):
    rel = ctx.dep("release")
    rep = Report("heightmap")
    R = Renderer(Scene(ctx.dep("scene")), ctx.dep("fetch_osm_ground") / "ground.json", ctx.dep("fetch_osm_transport") / "transport.json")
    li = json.loads((rel / "light.json").read_text())
    shape = (li["height"], li["width"], 4)
    A = unpack_bin((rel / "shadow_a.bin").read_bytes(), shape, np.uint8)
    B = unpack_bin((rel / "shadow_b.bin").read_bytes(), shape, np.uint8)
    U = li["encoding"]
    shell = R.building_shell
    meshes = [m for m in (R.structure_meshes or []) + [R.decks] if len(m["T"])]
    groups = []
    if shell is not None:
        groups.append(("building", shell["V"], shell["T"]))
    if meshes:
        V = np.concatenate([m["V"] for m in meshes])
        off = np.cumsum([0] + [len(m["V"]) for m in meshes])[:-1]
        T = np.concatenate([m["T"] + o for m, o in zip(meshes, off)])
        groups.append(("structure", V, T))
    for kind, V, T in groups:
        lim = round(U[kind + "_unit_m"] + ROUND_M, 3)
        building = kind == "building"
        north = (V[T, 1] - li["n0"]) / li["step"]
        first = np.ceil(north.min(1) - REACH - 0.5)
        last = np.floor(north.max(1) + REACH - 0.5)
        n = above = below = 0
        peak = 0.
        high, low = [], []
        for i in range(0, len(A), 512):
            j = min(len(A), i + 512)
            hm = HeightMap.decode(A[i:j], B[i:j], li["e0"], li["n0"] + i * li["step"], li["step"], li["zbase"], U)
            hi, lo = face_bounds(hm, V, T[(first < j) & (last >= i)])
            top = hm.b_top if building else hm.s_top
            over, under = over_and_under(hm, hi, lo, top, None if building else hm.s_bot, least=0 if building else 0.25)
            n += int((top > 0).sum())
            above += int((over > lim).sum())
            below += int((under > lim).sum())
            peak = max(peak, float(over.max()))
            if over.max() > 0:
                high.extend(_examples(hm, over))
            if under.max() > 0:
                low.extend(_examples(hm, under))
        high.sort(key=lambda x: -x["m"])
        low.sort(key=lambda x: -x["m"])
        rep.at_most("L9.7" if building else "L9.8",
                    f"cells where a {kind} stands more than {lim} m over the highest corner of the faces over it (of {n})",
                    above, 0, high[:4])
        if building:
            rep.info("L9.7a", "the most a building's cell stands over its faces (m; the map rounds up by its unit)", round(peak, 3))
        else:
            rep.at_most("L9.9", f"cells where a structure's underside hangs more than {lim} m under the lowest corner of the faces over it (of {n})",
                        below, 0, low[:4])
    full = {name: int((a == 255).sum()) for name, a in (("building top", A[..., 2]), ("tree top", A[..., 3]), ("tree underside", B[..., 0]),
                                                         ("structure top", B[..., 1]), ("structure underside", B[..., 2]))}
    rep.at_most("L9.10", "cells whose height sits at the most the map can store (255 units)", sum(full.values()), 0,
                [{k: v} for k, v in full.items() if v])
    rep.info("L9.10a", "metres per stored unit (building, tree, structure)", [U[k] for k in ("building_unit_m", "tree_unit_m", "structure_unit_m")])
    # L9.11: a cell's cover (30 Nov 2026: the edge of what casts a shadow is read where the thing's own edge is)
    steps = int(U.get("cover_steps", 0))
    cb, cs = B[..., 3] & 15, B[..., 3] >> 4
    wrong = int(((A[..., 2] > 0) != (cb > 0)).sum() + ((B[..., 1] > 0) != (cs > 0)).sum())
    rep.at_most("L9.11", "cells with a building or a structure and no cover stored, or with cover and neither", wrong if steps else 1, 0)
    rim = (A[..., 3] > 0) & (B[..., 0] > A[..., 3])
    rep.info("L9.11a", "cells partly covered by a building, partly by a structure, and cells of a crown's rim (bottom over top)",
             [int(((cb > 0) & (cb < steps)).sum()), int(((cs > 0) & (cs < steps)).sum()), int(rim.sum())])
    return rep.result()
