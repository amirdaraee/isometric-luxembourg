"""Gate G1's brief checks (PLAN_V2 section 8) on the built release of an area.

check_independence  brief 4  every colour layer re-rendered with each other layer's own inputs removed is identical,
                             and the built tiles are the renderer's output (C1, L*.3)
check_shadows       brief 5  no baked shadows: the shadow detector on the colour layers (L5.1, L9.2, L1.2 is in
                             check_layers); cast shadows follow the sun (L9.1); the relief ignores the sun (L2.3)
check_seams                  no tone or edge step at tile borders (v1's seam check, as a gate; L*.4, T3), depth too
check_vehicles      briefs 7, 8  vehicles on drawn road >= 99.5% over a simulated day (L4.2, L12.4); none drawn in a
                             tunnel past its portal (L12.1); per-pixel depth test at every portal and bridge (C4,
                             L6.2); smooth heights, no jump > 0.5 m between frames (L12.2); no fade guard needed (L12.3)
check_no_cars       brief 9  the vehicle detector (v1's OWLv2) finds no car in any colour layer (L1.5 ...)
check_viewer                 the viewer itself: layers off leave no trace, shadows move with ?hour and match the
                             reference, no light by day, seasons touch only their masks, labels never overlap, speed
"""
from __future__ import annotations

import datetime as dt
import json
from functools import lru_cache
import math
import os
import shutil
import subprocess
import time
from pathlib import Path

import numpy as np
import shapely
from scipy import ndimage

from v2.checks.framework import Report
from v2.checks.layer_checks import TileCache, load, project_map, release_tiles, unproject_map
from v2.config import REPO
from v2.layers.common import (CLASS, COLOUR_LAYERS, MAP_Z, TILE, Scene, Tile, VIEW, cam, lum, project, unproject)
from v2.layers.light import LIGHT, HeightMap, build_heightmap, shadow_ref, sun_vector
from v2.layers.render import Renderer

WEB = REPO / "v2" / "web"


def _renderer(ctx, omit=()):
    sc = Scene(ctx.dep("scene"))
    return Renderer(sc, ctx.dep("fetch_osm_ground") / "ground.json", ctx.dep("fetch_osm_transport") / "transport.json",
                    frozenset(omit))


def sample_tiles(rel, n):
    """Tiles holding the most layers, spread over the area (deterministic)."""
    names = sorted(release_tiles(rel, "buffers"))
    score = []
    for name in names:
        b = load(rel, "buffers", name)
        score.append((len(np.unique(b["k"][b["k"] > 0])), int(np.isfinite(b["depth"]).sum()), name))
    score.sort(reverse=True)
    rich = [s[2] for s in score[: max(n * 3, n)]]
    return [rich[int(i)] for i in np.linspace(0, len(rich) - 1, n)]


# ------------------------------------------------------------------------------------------------ brief 4
def check_independence(ctx):
    P = ctx.params["g1"]
    rel = ctx.dep("release")
    rep = Report("independence")
    tiles = [Tile(*(int(v) for v in n.split("_"))) for n in sample_tiles(rel, P["independence_tiles"])]
    full = _renderer(ctx)
    ref = {(L, t): full.layer(L, t) for L in COLOUR_LAYERS for t in tiles}
    bad, compared, ex = 0, 0, []
    for X in COLOUR_LAYERS:
        R = _renderer(ctx, omit=(X,))
        for L in COLOUR_LAYERS:
            if L == X:
                continue
            for t in tiles:
                a, b = ref[(L, t)], R.layer(L, t)
                compared += 1
                same = (np.array_equal(a.rgb, b.rgb) and np.array_equal(a.depth, b.depth)
                        and np.array_equal(a.normal, b.normal) and np.array_equal(a.k, b.k) and np.array_equal(a.ids, b.ids))
                if not same:
                    bad += 1
                    if len(ex) < 8:
                        ex.append({"layer": L, "without": X, "tile": t.name,
                                   "pixels": int((np.abs(a.rgb.astype(int) - b.rgb).sum(-1) > 0).sum())})
    rep.at_most("C1a", f"layer tiles that change when another layer's inputs are removed ({compared} renders, "
                f"{len(tiles)} tiles x 7 layers x 6 others)", bad, 0, ex)
    # the built tiles are exactly the renderer's output (depth and normals exactly, colour within the lossy coding)
    gbad, cmax, ex2 = 0, 0.0, []
    for L in COLOUR_LAYERS:
        for t in tiles:
            built = load(rel, L, t.name)
            r = ref[(L, t)]
            crop = Tile(t.tx, t.ty).crop
            d = crop(r.depth)
            if built is None:
                if np.isfinite(d).any():
                    gbad += 1
                continue
            ok = np.isfinite(d)
            if not np.array_equal(ok, np.isfinite(built["depth"])) or np.abs(built["depth"][ok] - d[ok]).max(initial=0) > 0.0051:
                gbad += 1
                if len(ex2) < 8:
                    ex2.append({"layer": L, "tile": t.name})
            if ok.any():
                cmax = max(cmax, float(np.abs(built["rgb"][ok].astype(float) - crop(r.rgb)[ok]).mean()))
    rep.at_most("C1b", "built tiles whose geometry differs from the renderer's", gbad, 0, ex2)
    rep.at_most("C1c", "mean colour difference of a built tile from the renderer (WebP: lossy for ground and transport; lossless for relief, water, layers 5-7)", round(cmax, 2), 3.0)
    rep.info("C1d", "layer off in the viewer: no pixel of it, no shadow of it (check_viewer V1, V2)", "see check_viewer")
    return rep.result()


# ------------------------------------------------------------------------------------------------ brief 5
def _when(s):
    return dt.datetime.fromisoformat(s)


def _two_wall_colours(sc):
    """The buildings (by index) whose walls are of two colours by design: a church that is a part of a building
    (its walls stone, the others rendered: layer-05, places of worship) and a rendered well-known building with a
    part left in bare stone (landmark_styles.json, stone_parts). The shadow detector keys a material by building
    and class, and both colours are one building's walls. (28 Nov 2026: a strip of cast shadow on the rendered
    wing of Neumünster Abbey was compared with the lit stone wall of its church beside it, 13% apart.)"""
    from v2.data.scene import worship
    idx = {b["id"]: i for i, b in enumerate(sc.buildings)}
    church, other = set(), set()
    for w in sc.facades["walls"]:
        if not w.get("dormer"):
            (church if w.get("worship") else other).add(w["building"])
    known = worship.load_styles()["buildings"]
    stone = {k for k, v in known.items() if v.get("stone_parts")}
    return {idx[b] for b in (church & other) | stone if b in idx}


def check_shadows(ctx):
    P = ctx.params["g1"]
    rel = ctx.dep("release")
    rep = Report("shadows")
    R = _renderer(ctx)
    hm = build_heightmap(R)
    # the viewer's shadow height map is this one
    A, B = hm.encode()
    from v2.layers.common import unpack_bin
    li = json.loads((rel / "light.json").read_text())
    A2 = unpack_bin((rel / "shadow_a.bin").read_bytes(), (li["height"], li["width"], 4), np.uint8)
    B2 = unpack_bin((rel / "shadow_b.bin").read_bytes(), (li["height"], li["width"], 4), np.uint8)
    rep.add("L9.0", "the released shadow height map is the scene's", np.array_equal(A, A2) and np.array_equal(B, B2))
    # ------------------------------------------------------------ the shadow detector (photo sun), layers 1 and 3-7
    az, el, sv = sun_vector(_when(P["shadow_photo_sun"]))
    # tones are measured at one pixel per map pixel (zoom MAP_Z): the distances below are map pixels at any detail
    names = sorted(release_tiles(rel, "buffers", MAP_Z))[::3]
    stats = {}
    for name in names:
        tx, ty = (int(v) for v in name.split("_"))
        px = tx * TILE + np.arange(TILE) + 0.5
        py = ty * TILE + np.arange(TILE) + 0.5
        PX, PY = np.meshgrid(px, py)
        for L in ("ground", "water", "transport", "buildings", "structures", "trees"):
            t = load(rel, L, name, MAP_Z)
            if t is None:
                continue
            ok = np.isfinite(t["depth"])
            if ok.sum() < 100:
                continue
            e, n, z = unproject_map(PX[ok], PY[ok], t["depth"][ok])
            nrm = t["normal"][ok]
            cast = shadow_ref(hm, e, n, z, az, el, normal=nrm)
            away = (nrm @ sv) < 0
            sh = np.zeros(ok.shape, bool)
            sh[ok] = (cast > 0) | away
            near = ndimage.binary_dilation(sh, iterations=24) & ~sh & ok
            Lm = lum(t["rgb"])
            # surface edges carry the drawing's ink lines (and the coding's ringing): only the inside of a surface is
            # its material's colour, so pixels within 2 px of a change of object, class, surface or depth are left out.
            # The ground is one surface whose direction changes at every pixel of a rough slope: there a change of
            # direction is no edge (26 Nov 2026: by direction 0.9% of the rock's pixels were left, 16,000 of 1.7
            # million, and the median of so few pixels of a material drawn in three flat tones fell on one tone in
            # the shadow and on the next beside it, 7% apart; over all of them the two medians differ by 0.2%)
            idk = t["ids"].astype(np.int64) if "ids" in t else t["k"].astype(np.int64)
            dd = np.where(ok, t["depth"], 1e9)
            nz = np.round(t["normal"] * 20)
            edge = np.zeros(ok.shape, bool)
            for a_, b_ in (((slice(None), slice(None, -1)), (slice(None), slice(1, None))),
                           ((slice(None, -1), slice(None)), (slice(1, None), slice(None)))):
                ch = (idk[a_] != idk[b_]) | (np.abs(dd[a_] - dd[b_]) > 0.5) | (ok[a_] != ok[b_])
                if L != "ground":
                    ch |= (nz[a_] != nz[b_]).any(-1)
                edge[a_] |= ch
                edge[b_] |= ch
            inner = ok & ~ndimage.binary_dilation(edge, iterations=2)
            # a material: the ground class; or one object and its class (a building's walls, roofs, windows apart)
            if L == "ground":
                key = t["k"].astype(np.int64)
            elif L == "water":
                key = np.zeros(ok.shape, np.int64)
            else:
                ids = t["ids"].astype(np.int64)
                key = (ids >> 8) * 512 + (ids & 255) * 2           # walls, roofs, parts, windows: own classes
            for which, m in (("sh", sh & inner), ("lit", near & inner)):
                kk = key[m]
                vv = Lm[m]
                if not len(kk):
                    continue
                o = np.argsort(kk, kind="stable")
                kk, vv = kk[o], vv[o]
                cut = np.flatnonzero(np.diff(kk)) + 1
                for k, part in zip(kk[np.r_[0, cut]], np.split(vv, cut)):
                    d = stats.setdefault((L, int(k)), {"sh": [], "lit": []})
                    d[which].append(part)
    two = _two_wall_colours(R.scene)
    worst, bad, ex, by_layer = 0.0, 0, [], {}
    for (L, k), d in stats.items():
        a = np.concatenate(d["sh"]) if d["sh"] else np.zeros(0)
        b = np.concatenate(d["lit"]) if d["lit"] else np.zeros(0)
        if len(a) < 50 or len(b) < 50:
            continue
        # the median: the material's own colour (its ink lines, markings and grain are a minority of its pixels)
        r = float(np.median(a)) / max(float(np.median(b)), 1e-9)
        if (L == "buildings" and k % 512 == CLASS["building"] * 2 and k // 512 in two) or \
                (L == "transport" and k % 512 == CLASS["rail"] * 2):
            # two colours by design (a wall of two colours; a railway's ballast and its sleepers, about half of it
            # each): the lit pixels next to a shadow on one may be the other's, and the median of a few pixels falls
            # on either (29 Nov 2026: 52 shadowed pixels of one railway had their median on the ballast, the 1,900
            # lit ones beside them on the sleepers, 31% apart). Compared with the lit pixels of the nearer colour
            # (the two split at the middle of their two means)
            lo, hi = float(b.min()), float(b.max())
            for _ in range(20):
                t = (lo + hi) / 2
                if not (b <= t).any() or not (b > t).any():
                    break
                lo, hi = float(b[b <= t].mean()), float(b[b > t].mean())
            parts = [g for g in (b[b <= (lo + hi) / 2], b[b > (lo + hi) / 2]) if len(g) >= 50]
            r = min((float(np.median(a)) / max(float(np.median(g)), 1e-9) for g in parts), key=lambda q: abs(q - 1), default=r)
        dev = abs(r - 1)
        bl = by_layer.setdefault(L, [0, 0.0])
        bl[0] += 1; bl[1] = max(bl[1], dev)
        worst = max(worst, dev)
        if dev > P["shadow_lum_tol"]:
            bad += 1
            if len(ex) < 8:
                ex.append({"layer": L, "material": k, "shadow_over_lit": round(r, 4), "pixels": [len(a), len(b)]})
    rep.at_most("L5.1/L9.2", f"materials darker or lighter in the 3D shadow of the photo's sun ({P['shadow_photo_sun']}) "
                f"than lit next to it by > {P['shadow_lum_tol']:.0%} (median luminance inside surfaces; of {sum(v[0] for v in by_layer.values())} compared)",
                bad, 0, ex)
    rep.info("L5.1b", "worst relative difference by layer", {k: round(v[1], 4) for k, v in by_layer.items()})
    # ------------------------------------------------------------ L9.1: cast shadows point away from the sun
    sc = R.scene
    B_ = sc.buildings
    cen = np.array([b["centre"] for b in B_], float)
    hb = np.array([float(b["height"]) for b in B_], float)
    step = 1.0
    x0, y0, x1, y1 = sc.polygon.bounds
    E, N = np.meshgrid(np.arange(x0, x1, step) + step / 2, np.arange(y0, y1, step) + step / 2)
    E, N = E.ravel(), N.ravel()
    ins = shapely.contains_xy(sc.polygon, E, N)
    E, N = E[ins], N[ins]
    ci = np.clip(((N - hm.n0) / hm.step).astype(int), 0, hm.shape[0] - 1)
    cj = np.clip(((E - hm.e0) / hm.step).astype(int), 0, hm.shape[1] - 1)
    own = hm.b_id[ci, cj]                                   # the building under the cell (-1: none)
    Z = hm.terrain[ci, cj] + hm.b_top[ci, cj] + 0.01        # the top surface: the ground, or a roof
    ok = np.isfinite(Z)
    E, N, Z, own = E[ok], N[ok], Z[ok], own[ok]
    day = dt.date.fromisoformat(P["shadow_dir_date"])
    from zoneinfo import ZoneInfo
    tz = ZoneInfo("Europe/Luxembourg")
    for hour in P["shadow_dir_hours"]:
        t = dt.datetime(day.year, day.month, day.day, hour, tzinfo=tz)
        az, el, _ = sun_vector(t)
        sh, who = shadow_ref(hm, E, N, Z, az, el, sources=("buildings",), who=True)
        errs = []
        m = (who >= 0) & (who != own)                       # the shadow a building casts, not on itself
        if m.any():
            u, inv = np.unique(who[m], return_inverse=True)
            cnt = np.bincount(inv)
            se = np.bincount(inv, weights=E[m]); sn = np.bincount(inv, weights=N[m])
            for b, c_, a_, b_ in zip(u, cnt, se, sn):
                if c_ < P["shadow_dir_min_cells"]:
                    continue
                dx, dy = a_ / c_ - cen[b, 0], b_ / c_ - cen[b, 1]
                if math.hypot(dx, dy) < 1.0:
                    continue
                ang = math.degrees(math.atan2(dx, dy)) % 360
                want = (az + 180) % 360
                errs.append(abs((ang - want + 180) % 360 - 180))
        med = float(np.median(errs)) if errs else 999.0
        rep.at_most(f"L9.1-{hour:02d}", f"shadow direction vs the sun at {hour:02d}:00 on {day} (az {az:.1f}, el {el:.1f}): "
                    f"median angle error over {len(errs)} buildings (deg; 90th pct {np.percentile(errs, 90) if errs else 0:.1f})",
                    round(med, 2), P["shadow_dir_deg"])
        del sh
    # ------------------------------------------------------------ L2.3: the relief is not light
    import v2.config.sun as sunmod
    keep = sunmod.position
    tiles = [Tile(*(int(v) for v in n.split("_"))) for n in sample_tiles(rel, 3)]
    outs = []
    for fake in ((100.0, 8.0), (280.0, 6.0)):
        sunmod.position = lambda t, *a, _f=fake: _f
        R2 = _renderer(ctx)
        outs.append([R2.layer("relief", t).rgb for t in tiles])
    sunmod.position = keep
    rep.add("L2.3", "the relief layer is identical for a morning and an evening sun", all(np.array_equal(a, b) for a, b in zip(*outs)))
    return rep.result()


# ------------------------------------------------------------------------------------------------ seams
def _lab(rgb):
    c = np.asarray(rgb, float) / 255
    c = np.where(c > 0.04045, ((c + 0.055) / 1.055) ** 2.4, c / 12.92)
    M = np.array([[0.4124, 0.3576, 0.1805], [0.2126, 0.7152, 0.0722], [0.0193, 0.1192, 0.9505]])
    xyz = c @ M.T / np.array([0.95047, 1.0, 1.08883])
    f = np.where(xyz > 0.008856, np.cbrt(xyz), 7.787 * xyz + 16 / 116)
    return np.stack([116 * f[..., 1] - 16, 500 * (f[..., 0] - f[..., 1]), 200 * (f[..., 1] - f[..., 2])], -1)


def _jumps(lab, valid, pos, axis, CH=64, NEAR=0, FAR=4):
    """Per 64-px chunk, the LAB difference of the strips either side of a line (v1's seam_check)."""
    out = []
    n = lab.shape[0] if axis == 1 else lab.shape[1]
    for a in range(0, n - CH + 1, CH):
        if axis == 1:
            A, B = lab[a:a + CH, pos - FAR:pos - NEAR], lab[a:a + CH, pos + NEAR:pos + FAR]
            va, vb = valid[a:a + CH, pos - FAR:pos - NEAR], valid[a:a + CH, pos + NEAR:pos + FAR]
        else:
            A, B = lab[pos - FAR:pos - NEAR, a:a + CH], lab[pos + NEAR:pos + FAR, a:a + CH]
            va, vb = valid[pos - FAR:pos - NEAR, a:a + CH], valid[pos + NEAR:pos + FAR, a:a + CH]
        if va.mean() < 0.9 or vb.mean() < 0.9:
            out.append((a, 0.0, True, np.zeros(3)))
            continue
        vec = A[va].mean(0) - B[vb].mean(0)
        out.append((a, float(np.linalg.norm(vec)), False, vec))
    return out


def seams_of(get, names, P, at=TILE, batch=None):
    """v1's rule: a border chunk is a seam when its jump is clearly larger than the jumps on parallel lines inside
    the tiles (or simply large), over a run of >= 3 chunks whose colour shift points the same way. v1 compared
    56 px strips 80 and 160 px away, for painted cells blended over 24 px; code tiles have no blend, so the strips
    here are the 4 px either side of a line and the parallel lines 8 and 16 px inside each tile (the same rule at
    the tiles' own scale: a content edge crossing the border changes the lines next to it as much)."""
    bad, total, ex = 0, 0, []
    have = names if isinstance(names, dict) else set(names)
    for name in sorted(names) if batch is None else batch:
        tx, ty = (int(v) for v in name.split("_"))
        for dx, dy, axis in ((1, 0, 1), (0, 1, 0)):
            other = f"{tx + dx}_{ty + dy}"
            if other not in have:
                continue
            a, b = get(name), get(other)
            if a is None or b is None:
                continue
            # Only the 20 pixels either side enter any of the five strip comparisons.
            def strip(k):
                def piece(tile, start, end):
                    return tile[k][:, start:end] if axis else tile[k][start:end]
                if at < TILE:
                    return piece(a, at-20, at+20)
                if at > TILE:
                    return piece(b, at-TILE-20, at-TILE+20)
                return np.concatenate([piece(a, TILE-20, TILE), piece(b, 0, 20)], axis=axis)

            lab, val = _lab(strip(0)), strip(1)
            line = _jumps(lab, val, 20, axis)
            side = [_jumps(lab, val, 20 + o, axis) for o in (-16, -8, 8, 16)]
            hit = []
            for k, (pos, d, skip, vec) in enumerate(line):
                local = float(np.median([s[k][1] for s in side]))
                hit.append(not skip and d > max(P["seam_de_max"], 1.5 * local))
                # (v1 also flagged any jump over its global threshold; with 4 px strips that is every content edge)
                total += 0 if skip else 1
            k = 0
            while k < len(line):
                if not hit[k]:
                    k += 1
                    continue
                j = k
                while j + 1 < len(line) and hit[j + 1]:
                    v0, v1 = line[j][3], line[j + 1][3]
                    if float(v0 @ v1) / (np.linalg.norm(v0) * np.linalg.norm(v1) + 1e-6) < 0.6:
                        break
                    j += 1
                if j - k + 1 >= P["seam_run"]:
                    bad += j - k + 1
                    if len(ex) < 8:
                        ex.append({"tiles": [name, other], "chunk": line[k][0], "dE": round(line[k][1], 2)})
                k = j + 1
    return bad, total, ex


class _Straddle(Tile):
    """A tile window moved half a tile right (dx) or down (dy): it straddles a border."""

    def __init__(self, tx, ty, dx, dy):
        super().__init__(tx, ty)
        object.__setattr__(self, "dx", dx)
        object.__setattr__(self, "dy", dy)

    @property
    def px0(self):
        return self.tx * TILE - self.apron + self.dx

    @property
    def py0(self):
        return self.ty * TILE - self.apron + self.dy

    @property
    def name(self):
        return f"s{self.tx}_{self.ty}_{self.dx}_{self.dy}"


def depth_steps(depth, ids):
    """L8.4. Compare the central step with each neighbour on the same surface."""
    jumps = total = 0
    for direction in (1, -1):
        a, b, c = depth[:, ::direction][:, :3].T
        i, j, k = ids[:, ::direction][:, :3].T
        same = (i == j) & (j == k) & np.isfinite(a) & np.isfinite(b) & np.isfinite(c)
        previous = np.abs(b[same] - a[same])
        step = np.abs(c[same] - b[same])
        jumps += int((step > 3 * previous + 0.05).sum())
        total += int(same.sum())
    return jumps, total


def check_seams(ctx):
    """A seam is a step the tile cut or the tile's coding makes. For sampled borders, the built tiles either side
    are compared with one render of a window straddling the border (no cut there): the LAB difference over the 4 px
    either side of the border, per 64 px chunk, must stay <= 3 (conventions.md). v1's seam rule (a jump at the border
    larger than the jumps on lines beside it) is also reported, against the same rule through the tiles' middles."""
    P = ctx.params["g1"]
    rel = ctx.dep("release")
    rep = Report("seams")
    R = _renderer(ctx)
    rng = np.random.default_rng(11)
    for L in COLOUR_LAYERS:
        names = release_tiles(rel, L)
        pairs = []
        for n in sorted(names):
            tx, ty = (int(v) for v in n.split("_"))
            for dx, dy in ((1, 0), (0, 1)):
                if f"{tx + dx}_{ty + dy}" in names:
                    pairs.append((tx, ty, dx, dy))
        pick = [pairs[i] for i in rng.choice(len(pairs), min(len(pairs), P["seam_pairs"]), replace=False)] if pairs else []
        worst, nchunks, ex = 0.0, 0, []
        for tx, ty, dx, dy in pick:
            a, b = load(rel, L, f"{tx}_{ty}"), load(rel, L, f"{tx + dx}_{ty + dy}")
            ax = 1 if dx else 0
            mosaic = np.concatenate([a["rgb"], b["rgb"]], axis=ax).astype(float)
            ok = np.concatenate([np.isfinite(a["depth"]), np.isfinite(b["depth"])], axis=ax)
            R._tcache.clear()
            st = _Straddle(tx, ty, TILE // 2 if dx else 0, TILE // 2 if dy else 0)
            s = R.layer(L, st)
            raw = st.crop(s.rgb).astype(float)
            sl = (slice(None), slice(TILE // 2, TILE + TILE // 2)) if dx else (slice(TILE // 2, TILE + TILE // 2), slice(None))
            m, okm = mosaic[sl], ok[sl]
            lm, lr = _lab(m), _lab(raw)
            for side in (-1, 1):                    # each side of the border on its own: a step shows on one side
                band = slice(TILE // 2 - 4, TILE // 2) if side < 0 else slice(TILE // 2, TILE // 2 + 4)
                bm, br, ob = (lm[:, band], lr[:, band], okm[:, band]) if dx else (lm[band], lr[band], okm[band])
                for c in range(0, TILE, 64):
                    ch = (slice(c, c + 64), slice(None)) if dx else (slice(None), slice(c, c + 64))
                    o = ob[ch]
                    if o.mean() < 0.5:
                        continue
                    nchunks += 1
                    # the step: the band's mean colour as built against the same band rendered without a cut
                    e = float(np.linalg.norm(bm[ch][o].mean(0) - br[ch][o].mean(0)))
                    if e > worst:
                        worst = e
                    if e > P["seam_de_max"] and len(ex) < 8:
                        ex.append({"tiles": [f"{tx}_{ty}", f"{tx + dx}_{ty + dy}"], "chunk": c, "dE": round(e, 2)})
        rep.at_most(f"S-{L}", f"{L}: largest LAB step of a 64 x 4 px band beside a border (its mean colour), "
                    f"built tiles vs one render across the border ({len(pick)} borders, {nchunks} chunks)",
                    round(worst, 3), P["seam_de_max"], ex)

        from v2.checks.layer_checks import by_tile

        def colour_counts(batch):
            @lru_cache(maxsize=160)
            def get(n, L=L):
                from PIL import Image
                from v2.layers.common import unpack_bin, EMPTY
                folder = rel / L / "0"
                with Image.open(folder / f"{n}.c.webp") as image:
                    rgb = np.asarray(image.convert("RGB"))
                raw = unpack_bin((folder / f"{n}.g.bin").read_bytes(), (TILE, TILE, 4), np.uint8)
                code = raw[..., 0].astype(np.uint16) | (raw[..., 1].astype(np.uint16) << 8)
                return rgb, code != EMPTY
            bad, total, _ = seams_of(get, names, P, batch=batch)
            c1, _, _ = seams_of(get, names, P, batch=batch, at=TILE // 2)
            c2, _, _ = seams_of(get, names, P, batch=batch, at=TILE + TILE // 2)
            get.cache_clear()
            return bad, total, c1, c2

        bad, total, c1, c2 = map(sum, zip(*by_tile(ctx, sorted(names), colour_counts)))
        rep.info(f"S-{L}-v1", f"{L}: v1's seam rule, flagged chunks at the borders and (control) through the tiles' "
                 f"middles, of {total}", {"borders": bad, "middles": (c1 + c2) / 2})
    # depth continuity across tile borders where the same surface goes on (L8.4)
    names = release_tiles(rel, "buffers")
    def count_depth(batch):
        jumps, n, ctrl_j, ctrl_n = 0, 0, 0, 0
        for name in batch:
            tx, ty = (int(v) for v in name.split("_"))
            a = load(rel, "buffers", name)
            for dx, dy in ((1, 0), (0, 1)):
                o = f"{tx + dx}_{ty + dy}"
                if o not in names:
                    continue
                b = load(rel, "buffers", o)
                # Both directions, with the same three-sample surface test at borders and controls.
                def lines(field):
                    left, right = a[field], b[field]
                    if not dx:
                        left, right = left.T, right.T
                    return np.column_stack((left[:, -2:], right[:, :2])), left[:, 254:258]

                depth, mid = lines("depth")
                ids, mid_ids = lines("ids")
                bad, count = depth_steps(depth, ids)
                jumps += bad
                n += count
                bad, count = depth_steps(mid, mid_ids)
                ctrl_j += bad
                ctrl_n += count
        return jumps, n, ctrl_j, ctrl_n

    jumps, n, ctrl_j, ctrl_n = map(sum, zip(*by_tile(ctx, sorted(names), count_depth)))
    rate, ctrl = jumps / max(n, 1), ctrl_j / max(ctrl_n, 1)
    rep.at_most("L8.4", f"depth: share of directional samples with a step on one surface, over the share across the tiles' "
                f"middle lines ({jumps} of {n} vs {ctrl_j} of {ctrl_n}; a seam would make it larger)",
                round(rate / max(ctrl, 1e-9), 3) if ctrl > 0 else (0.0 if jumps == 0 else 99.0), 1.5)
    return rep.result()


# ------------------------------------------------------------------------------------------------ briefs 7 and 8
KIND_CAR = (0, 1, 2, 3, 4, 5)


def _run_audit(rel: Path, out: Path, sample_s) -> dict:
    out.mkdir(parents=True, exist_ok=True)
    cmd = ["node", "--experimental-strip-types", "--no-warnings", str(WEB / "scripts" / "audit.ts"), str(rel), str(out), str(sample_s)]
    r = subprocess.run(cmd, capture_output=True, text=True, cwd=WEB)
    if r.returncode:
        raise RuntimeError("audit failed: " + r.stderr[-2000:])
    return json.loads((out / "jumps.json").read_text())


def box_tris(x, y, z, h, L, W, H, tilt=0.0):
    """A vehicle box (ground centre x, y, z; heading h from east) as 12 triangles of world points. tilt: the rise
    of its way along its heading (m per m): the box lies along its way, its uprights upright, as the viewer draws
    it (VEH_VS, MODEL_VS)."""
    c, s = math.cos(h), math.sin(h)
    pts = []
    for dz in (0, H):
        for a, b in ((L / 2, W / 2), (-L / 2, W / 2), (-L / 2, -W / 2), (L / 2, -W / 2)):
            pts.append((x + a * c - b * s, y + a * s + b * c, z + dz + tilt * a))
    V = np.array(pts)
    T = np.array([[4, 5, 6], [4, 6, 7], [0, 1, 5], [0, 5, 4], [1, 2, 6], [1, 6, 5], [2, 3, 7], [2, 7, 6], [3, 0, 4], [3, 4, 7],
                  [0, 2, 1], [0, 3, 2]])
    return V, T


def box_pixels(V, T, proj=project):
    """Zoom-0 pixels covered by a box and the box's depth there: (px ints, py ints, depth). proj=project_map: the
    map pixels it covers (the viewer's at ?z=1)."""
    from v2.layers.raster import raster_tris
    px, py, d = proj(V[:, 0], V[:, 1], V[:, 2])
    x0, y0 = int(math.floor(px.min())) - 1, int(math.floor(py.min())) - 1
    W, H = int(math.ceil(px.max())) - x0 + 2, int(math.ceil(py.max())) - y0 + 2
    zb = np.full((H, W), np.inf)
    tb = np.full((H, W), -1, np.int64)
    raster_tris(np.column_stack([px - x0, py - y0]), d, T, W, H, zb, tb)
    r, c = np.nonzero(np.isfinite(zb))
    return c + x0, r + y0, zb[r, c]


def drawn_on_deck(R, edges, EDGE, E, N):
    """Per vehicle sample on edge EDGE at (E, N): drawn on a deck piece of its edge (geometry.pieces), else on the
    terrain."""
    from shapely.geometry import LineString
    from v2.layers.geometry import deck_at
    out = np.zeros(len(EDGE), bool)
    for i in np.unique(EDGE):
        m = R.deck_masks[int(i)]
        if not m.any():
            continue
        sel = EDGE == i
        if m.all():
            out[sel] = True
            continue
        line = LineString(edges[int(i)]["en"])
        s = shapely.line_locate_point(line, shapely.points(E[sel], N[sel]))
        out[sel] = deck_at(R.dense_edges[int(i)], m, s)
    return out


def check_vehicles(ctx):
    P = ctx.params["g1"]
    rel = ctx.dep("release")
    rep = Report("vehicles")
    sc = Scene(ctx.dep("scene"))
    R = Renderer(sc)
    eps = float(LIGHT["vehicles"]["depth_eps_m"])
    t0 = time.time()
    J = _run_audit(rel, ctx.out / "audit", P["sim_day_sample_s"])
    rows = np.frombuffer((ctx.out / "audit" / "samples.bin").read_bytes(), np.float32).reshape(-1, 11).astype(float)
    shutil.rmtree(ctx.out / "audit", ignore_errors=True) if False else None
    from v2.config.camera import camera
    oe, on = camera()["origin_en"]
    X, Y, Z, Hd, L, W, Hh, EDGE, KIND, SEC, TILT = rows.T
    E, N = X + oe, Y + on
    EDGE = EDGE.astype(int)
    edges = sc.graph["edges"]
    st = np.array([edges[i]["structure"] for i in EDGE])
    tunnel = st == "tunnel"
    deck = st == "bridge"
    inarea = shapely.contains_xy(sc.polygon, E, N)
    car = np.isin(KIND, KIND_CAR)
    rep.info("V0", "audit: samples over a simulated day", {"car_samples": int(car.sum()), "transit_samples": int((~car).sum()),
                                                            "every_s": P["sim_day_sample_s"], "audit_s": round(J["seconds"], 1)})
    # ------------------------------------------------------------ L4.2, L12.4 on drawn road / track
    tr = TileCache(rel, "transport", maxn=400)
    deck = drawn_on_deck(R, edges, EDGE, E, N)
    zdraw = np.where(deck, Z, R.hf.sample(E, N))                  # ground ways are drawn on the terrain
    px, py, dd = project(E, N, zdraw)
    # a way behind a hill is not in view: its vehicles are hidden there, not off the road (as L4.1)
    seen = np.ones(len(E), bool)
    txs, tys = (px // TILE).astype(int), (py // TILE).astype(int)
    for key in set(zip(txs[inarea].tolist(), tys[inarea].tolist())):
        m = inarea & (txs == key[0]) & (tys == key[1])
        T = R.terrain(Tile(key[0], key[1], apron=0))
        td = T["depth"][(py[m] - key[1] * TILE).astype(int), (px[m] - key[0] * TILE).astype(int)]
        seen[m] = deck[m] | ~(td < dd[m] - 0.5)
    rep.info("V0b", "vehicle samples in the area behind the terrain (not in view)", int((inarea & ~tunnel & ~seen).sum()))
    sel = inarea & ~tunnel & seen
    # under a deck (another way's surface is nearer there): hidden, as in a tunnel (C4 tests that per pixel)
    tdep = np.array([np.inf if v is None else v for v in tr.lookup(px[sel], py[sel], "depth")])
    under = tdep < dd[sel] - 0.5
    rep.info("V0c", "vehicle samples under another way's deck (not in view)", int(under.sum()))
    sel[np.flatnonzero(sel)[under]] = False
    ids = np.array([0 if v is None else int(v) for v in tr.lookup(px[sel], py[sel], "ids")], np.int64)
    cls = ids & 255
    road_cls = [CLASS["road"], CLASS["deck"], CLASS["tram"], CLASS["path"]]
    track_cls = [CLASS["rail"], CLASS["tram"], CLASS["deck"]]
    c_on = np.isin(cls, road_cls)
    t_on = np.isin(cls, track_cls)
    cs = car[sel]
    car_share = float(c_on[cs].mean()) if cs.any() else 1.0
    tr_share = float(t_on[~cs].mean()) if (~cs).any() else 1.0
    off_ex = [{"e": round(float(e), 1), "n": round(float(n), 1), "edge": edges[i]["id"]} for e, n, i in
              zip(E[sel][cs & ~c_on][:8], N[sel][cs & ~c_on][:8], EDGE[sel][cs & ~c_on][:8])]
    rep.at_least("L4.2", f"car samples on drawn road (of {int(cs.sum())} in the area, out of tunnels)", round(car_share, 5),
                 P["vehicles_on_road_share"], off_ex)
    rep.at_least("L12.4", f"tram and train samples on drawn track (of {int((~cs).sum())})", round(tr_share, 5),
                 P["transit_on_track_share"],
                 [{"e": round(float(e), 1), "n": round(float(n), 1)} for e, n in zip(E[sel][~cs & ~t_on][:8], N[sel][~cs & ~t_on][:8])])
    rep.at_most("L12.3", "share of car samples the v1 fade guard would act on (off the drawn road)", round(1 - car_share, 5),
                P["fade_guard_share"])
    # ------------------------------------------------------------ L12.1 none drawn inside a tunnel past its portal
    buf = TileCache(rel, "buffers", maxn=400)
    portal_d = {}
    for p in sc.graph["portals"]:
        if p.get("found"):
            portal_d[str(p["chain"])] = max(portal_d.get(str(p["chain"]), 0.0), float(p["dist_m"]))
    inside_px, n_in, ex = 0, 0, []
    for k in np.flatnonzero(tunnel & inarea):
        e = edges[EDGE[k]]
        td = e.get("tunnel_d")
        if not td:
            continue
        en = np.array(e["en"], float)
        # how far into the tunnel the vehicle's nearer end is
        j = int(np.argmin(np.hypot(en[:, 0] - E[k], en[:, 1] - N[k])))
        if float(td[j]) - L[k] / 2 < portal_d.get(str(e.get("chain")), 40.0):
            continue
        n_in += 1
        V, T = box_tris(E[k], N[k], Z[k], Hd[k], L[k], W[k], Hh[k], TILT[k])
        bx, by, bd = box_pixels(V, T)
        dep = np.array([np.inf if v is None else v for v in buf.lookup(bx + 0.5, by + 0.5, "depth")])
        shown = int((bd - eps <= dep).sum())
        if shown:
            inside_px += shown
            if len(ex) < 8:
                ex.append({"edge": e["id"], "e": round(float(E[k]), 1), "n": round(float(N[k]), 1), "pixels": shown})
    rep.at_most("L12.1a", f"vehicle pixels drawn inside tunnels past their portals ({n_in} samples in tunnels)", inside_px, 0, ex)
    # ------------------------------------------------------------ C4 / L6.2: probes at every portal and bridge
    _probes(rep, ctx, sc, rel, P, eps)
    # ------------------------------------------------------------ L12.2 smooth heights
    rep.at_most("L12.2a", f"largest height change of a car between two frames (m; {J['cars']['frames']} car-frames)",
                round(J["cars"]["max_m"], 3), P["vehicle_jump_m"], [J["cars"]["worst"]])
    rep.at_most("L12.2b", f"largest height change of a tram or train section between frames (m; {J['transit']['frames']})",
                round(J["transit"]["max_m"], 3), P["vehicle_jump_m"], [J["transit"]["worst"]])
    # ------------------------------------------------------------ L12.5-L12.8 the traffic itself, over the day
    T = J["traffic"]
    ov, bus, stuck = T["overlap"], T["buses"], T["stuck"]
    rep.at_most("L12.5", f"seconds two drawn vehicles' boxes overlap, per vehicle-hour ({ov['seconds']} s in "
                         f"{round(ov['vehicle_h'])} vehicle-hours of a simulated weekday)",
                round(ov["seconds"] / max(ov["vehicle_h"], 1e-9), 3), P["vehicle_overlap_s_per_h"],
                [ov["by"]] + ov["longest"][:8])
    wanted = bus["put"] + bus["missed"]
    rep.at_most("L12.6", f"share of the timetable's buses there was no room to put on the streets (of {wanted})",
                round(bus["missed"] / wanted, 4) if wanted else 0.0, P["bus_missed_share"])
    rep.at_most("L12.7a", f"buses that left a stop before the timetable's time (of {bus['stops_left']} departures)", bus["early"], 0)
    rep.at_most("L12.7b", "seconds late leaving a stop, 9 buses in 10 no later than (median "
                          f"{round(bus['late_median_s'], 1)} s)", round(bus["late_p90_s"], 1), P["bus_late_p90_s"])
    rep.at_most("L12.8", f"stuck vehicles taken off the streets in the area, per hour ({stuck['in_area']} in the day; "
                         f"{stuck['all']} with the streets beyond it, {stuck['buses']} of them buses)",
                round(stuck["in_area"] / 24, 2), P["stuck_in_area_per_h"], [stuck["why"]])
    rep.info("V9", "seconds", round(time.time() - t0, 1))
    return rep.result()


def _probes(rep, ctx, sc, rel, P, eps):
    """Probe vehicles along every tunnel near its portals, on every bridge deck and on every way passing under a
    deck, in the area. Each probe pixel is drawn or hidden by the viewer's rule against layer 8's tiles; that must be
    exactly what the scene's geometry says, rendered at full precision for the same pixel (no tiles, no 16-bit
    depth). Pixels on a silhouette (a depth step within 1 px) are counted apart, as the rounding of an edge."""
    edges = sc.graph["edges"]
    step = P["probe_step_m"]
    probes = []   # (kind, edge, e, n, z, heading, L, W, H)
    size = {"road": (4.4, 1.8, 1.45), "rail": (26.8, 2.9, 4.6), "tram": (9.5, 2.65, 3.6), "funicular": (14.0, 2.6, 3.4)}
    nodes = {n["id"]: n for n in sc.graph["nodes"]}
    tunnels = [i for i, e in enumerate(edges) if e["structure"] == "tunnel" and e["mode"] in size]
    bridges = [i for i, e in enumerate(edges) if e["structure"] == "bridge" and e["mode"] in size]
    portal_nodes = {int(p["node"]) for p in sc.graph["portals"]}
    from shapely.geometry import LineString
    deck_polys = [(i, LineString(np.array(edges[i]["en"], float)).buffer(float(edges[i]["width"]) / 2)) for i in bridges]

    def along(i, s_from, s_to, kind):
        e = edges[i]
        en, s0, z0 = np.array(e["en"], float), np.array(e["s"], float), np.array(e["z"], float)
        for s in np.arange(max(s_from, 0), min(s_to, s0[-1]), step):
            x, y = np.interp(s, s0, en[:, 0]), np.interp(s, s0, en[:, 1])
            if not shapely.contains_xy(sc.polygon, x, y):
                continue
            a = np.interp(min(s + 1, s0[-1]), s0, en[:, 0]) - np.interp(max(s - 1, 0), s0, en[:, 0])
            b = np.interp(min(s + 1, s0[-1]), s0, en[:, 1]) - np.interp(max(s - 1, 0), s0, en[:, 1])
            probes.append((kind, i, x, y, float(np.interp(s, s0, z0)), math.atan2(b, a)) + size[e["mode"]])
    n_portals = 0
    for i in tunnels:
        e = edges[i]
        L = float(e["s"][-1])
        for end, s0 in (("a", 0.0), ("b", L)):
            if int(e[end]) in portal_nodes:
                n_portals += 1
                along(i, s0 - 60 if end == "b" else 0, 60 if end == "a" else L, "portal")
    for i in bridges:
        along(i, 0, 1e9, "deck")
    n_under = 0
    for i, e in enumerate(edges):
        if e["structure"] != "ground" or e["mode"] not in size:
            continue
        line = LineString(np.array(e["en"], float))
        for j, dp in deck_polys:
            if j == i or not line.intersects(dp):
                continue
            inter = line.intersection(dp)
            s_mid = line.project(inter.centroid)
            zdeck = float(np.median(edges[j]["z"]))
            zme = float(np.interp(s_mid, np.array(e["s"], float), np.array(e["z"], float)))
            if zdeck < zme + 2.0:
                continue
            n_under += 1
            along(i, s_mid - 20, s_mid + 20, "under")
    rep.info("C4a", "probed: tunnel portals, bridge edges, ways under a deck; probe vehicles",
             {"portals": n_portals, "bridges": len(bridges), "under_crossings": n_under, "probes": len(probes)})
    # exact geometry at the probes' tiles
    R = _renderer(ctx)
    buf = TileCache(rel, "buffers", maxn=400)
    exact = {}

    def exact_depth(tx, ty):
        if (tx, ty) not in exact:
            t = Tile(tx, ty, apron=0)
            d = np.full((TILE, TILE), np.inf)
            for L in COLOUR_LAYERS:
                lt = R.layer(L, t)
                dd = lt.depth if L != "relief" else np.where(lt.k == 3, lt.depth, np.inf)
                d = np.minimum(d, dd)
            exact.clear() if len(exact) > 64 else None
            exact[(tx, ty)] = d
        return exact[(tx, ty)]
    mism, sil, total, hidden_deck, hidden_tunnel, ex = 0, 0, 0, 0, 0, []
    for kind, i, x, y, z, h, L, W, H in probes:
        V, T = box_tris(x, y, z, h, L, W, H)
        bx, by, bd = box_pixels(V, T)
        dep = np.array([np.inf if v is None else v for v in buf.lookup(bx + 0.5, by + 0.5, "depth")])
        drawn = bd - eps <= dep
        ex_d = np.empty(len(bx))
        tx, ty = bx // TILE, by // TILE
        for k in set(zip(tx.tolist(), ty.tolist())):
            m = (tx == k[0]) & (ty == k[1])
            D = exact_depth(*k)
            ex_d[m] = D[by[m] - k[1] * TILE, bx[m] - k[0] * TILE]
        truth = bd - eps <= ex_d
        total += len(bx)
        diff = drawn != truth
        if diff.any():
            # silhouette: the exact depth jumps by > 1 m within 1 px there
            for q in np.flatnonzero(diff):
                k = (int(tx[q]), int(ty[q]))
                D = exact_depth(*k)
                r_, c_ = by[q] - k[1] * TILE, bx[q] - k[0] * TILE
                win = D[max(r_ - 1, 0):r_ + 2, max(c_ - 1, 0):c_ + 2]
                fin = win[np.isfinite(win)]
                on_edge = (not np.isfinite(win).all()) or (fin.max() - fin.min() > 1.0) or abs(bd[q] - eps - ex_d[q]) < 0.02
                if on_edge:
                    sil += 1
                else:
                    mism += 1
                    if len(ex) < 8:
                        ex.append({"kind": kind, "edge": edges[i]["id"], "e": round(x, 1), "n": round(y, 1)})
        if kind in ("under", "deck"):
            hidden_deck += int((~truth).sum())
        if kind == "portal":
            hidden_tunnel += int((~truth).sum())
    rep.at_most("C4", f"probe pixels where the viewer's depth test disagrees with the exact geometry (of {total}; "
                f"{sil} more on silhouettes, within 1 px of an edge)", mism, 0, ex)
    rep.at_most("C4b", "share of probe pixels on silhouettes (edge rounding)", round(sil / max(total, 1), 5), 0.01)
    rep.info("C4c", "probe pixels hidden (under decks or past portals)", {"deck_and_under": hidden_deck, "portals": hidden_tunnel})


# ------------------------------------------------------------------------------------------------ brief 9
def check_no_cars(ctx):
    P = ctx.params["g1"]
    rel = ctx.dep("release")
    rep = Report("no_cars")
    jobs = []
    for L in COLOUR_LAYERS:
        for name in sorted(release_tiles(rel, L, MAP_Z)):       # one pixel per map pixel: the scale the detector is set for
            job = {"layer": L, "path": str(rel / L / str(MAP_Z) / f"{name}.c.webp"), "tile": name}
            bed = rel / "ground" / str(MAP_Z) / f"{name}.c.webp"
            if L == "water" and bed.exists():
                job["under"] = str(bed)          # the water is looked at in its bed (owl_detect.py)
            jobs.append(job)
    spec = {"jobs": jobs, "queries": P["detector_queries"], "queries_water": P["detector_queries_water"],
            "queries_not": P["detector_queries_not"], "threshold": P["detector_score"], "box_m": P["detector_box_m"], "mpp": cam()["map_mpp"], "out": str(ctx.out / "owl.json")}
    (ctx.out / "owl_jobs.json").write_text(json.dumps(spec))
    script = REPO / "v2" / "checks" / "owl_detect.py"
    cmd = ["uv", "run", "--offline", "--no-project", "--with", "torch", "--with", "transformers", "--with", "pillow",
           "--with", "numpy", "python", "-I", str(script), str(ctx.out / "owl_jobs.json")]
    env = dict(os.environ, HF_HUB_OFFLINE="1", TRANSFORMERS_OFFLINE="1")
    r = subprocess.run(cmd, capture_output=True, text=True, env=env)
    if r.returncode:
        raise RuntimeError("detector failed: " + r.stderr[-3000:])
    res = json.loads((ctx.out / "owl.json").read_text())
    rep.info("D0", "detector", {"model": res["model"], "device": res["device"], "images": res["images"],
                                "seconds": round(res["seconds"], 1), "queries": P["detector_queries"]})
    for L in COLOUR_LAYERS:
        hits = [d for d in res["detections"] if d["layer"] == L]
        rep.at_most(f"D-{L}", f"{L}: detections >= {P['detector_score']} of a vehicle {P['detector_box_m'][0]}-"
                    f"{P['detector_box_m'][1]} m long", len(hits), 0, sorted(hits, key=lambda d: -d["score"]))
    rep.info("D8", "boxes of that size the detector scores highest as one of " + ", ".join(P["detector_queries_not"])
             + " (not vehicles: owl_detect.py)", sorted(res["aside"], key=lambda d: -d["score"]))
    rep.info("D9", "highest score of a vehicle query on any tile", res["max_score"])
    return rep.result()


# ------------------------------------------------------------------------------------------------ the viewer
def look_grade(c):
    """Layer 14's grade, as the viewer's shader (LOOK_FS grade): a projection, so applying it twice changes nothing."""
    k = LIGHT["look"]
    c = np.clip(np.asarray(c, float), k["lum_min"], k["lum_max"])
    mx, mn = c.max(-1, keepdims=True), c.min(-1, keepdims=True)
    s = (mx - mn) / np.maximum(mx, 1e-6)
    over = s > k["sat_max"] + 1e-4
    return np.where(over, mx - (mx - c) * (k["sat_max"] / np.maximum(s, 1e-6)), c)


def _sat(c):
    mx, mn = c.max(-1), c.min(-1)
    return (mx - mn) / np.maximum(mx, 1e-6)


def _hue_deg(c):
    """Hue in degrees (0 red, 120 green, 240 blue); 0 for a grey."""
    r, g, b = c[..., 0], c[..., 1], c[..., 2]
    return np.degrees(np.arctan2(np.sqrt(3.0) * (g - b), 2 * r - g - b)) % 360


def check_viewer(ctx):
    """Runs the viewer headless (v2/web/scripts/viewer_checks.mjs) against this release, then compares its shadow
    masks with the Python reference at the same pixels."""
    P = ctx.params["g1"]
    rel = ctx.dep("release")
    rep = Report("viewer")
    out = ctx.out
    with viewer_server(rel) as base:
        r = subprocess.run(["node", str(WEB / "scripts" / "viewer_checks.mjs"), base, str(out)],
                           cwd=WEB, capture_output=True, text=True, timeout=1800)
    if r.returncode:
        raise RuntimeError("viewer checks failed to run: " + (r.stderr or r.stdout)[-3000:])
    V = json.loads((out / "viewer.json").read_text())
    rep.info("V0", "browser and GPU", V["gpu"])
    rep.at_most("V0b", "page errors", len(V["errors"]), 0, V["errors"])
    for x, n in V["layer_off"].items():
        rep.at_most(f"V1-{x}", f"?off={x}: pixels still showing layer {x}", n, 0)
    # shadows: the viewer's masks against the Python reference at the same pixels (layer 8's depth)
    R = _renderer(ctx)
    hm = build_heightmap(R)
    from zoneinfo import ZoneInfo
    masks = {}
    for name in ("10", "16", "13", "16_nobuildings"):
        meta = json.loads((out / f"shadow_{name}.json").read_text())
        m = np.frombuffer((out / f"shadow_{name}.bin").read_bytes(), np.uint8).reshape(meta["H"], meta["W"])
        masks[name] = m
        hour = int(name.split("_")[0])
        y, mo, d = (int(v) for v in meta["date"].split("-"))
        az, el, _ = sun_vector(dt.datetime(y, mo, d, hour, tzinfo=ZoneInfo("Europe/Luxembourg")))
        px = meta["x0"] + np.arange(meta["W"]) + 0.5
        py = meta["y0"] + np.arange(meta["H"]) + 0.5
        PX, PY = np.meshgrid(px, py)
        up = np.array([0.0, 0.0, 1.0])
        if "nobuildings" in name:
            # the surface the viewer shows with the buildings off: the nearest of the other layers, with its normal
            dep = np.full(PX.shape, np.inf)
            nrm_all = np.tile(up, PX.shape + (1,))
            for L in COLOUR_LAYERS:
                if L == "buildings":
                    continue
                tc = TileCache(rel, L, maxn=64, z=MAP_Z)
                d = np.array([np.inf if v is None else v for v in tc.lookup(PX.ravel(), PY.ravel(), "depth")]).reshape(PX.shape)
                if L == "relief":
                    k = np.array([0 if v is None else v for v in tc.lookup(PX.ravel(), PY.ravel(), "k")]).reshape(PX.shape)
                    d = np.where(k == 3, d, np.inf)
                nearer = np.isfinite(d) & ((d <= dep) if L == "relief" else (d < dep))     # a relief wall wins a tie (GROUND_FS)
                if nearer.any():
                    nrm_all[nearer] = np.array([up if v is None else v for v in tc.lookup(PX[nearer], PY[nearer], "normal")], float)
                dep = np.minimum(dep, d)
            okd = np.isfinite(dep)
            nrm = nrm_all[okd]
        else:
            bt = TileCache(rel, "buffers", maxn=64, z=MAP_Z)
            dep = np.array([np.inf if v is None else v for v in bt.lookup(PX.ravel(), PY.ravel(), "depth")]).reshape(PX.shape)
            okd = np.isfinite(dep)
            nrm = np.array([up if v is None else v for v in bt.lookup(PX[okd], PY[okd], "normal")], float)
        e, n, z = unproject_map(PX[okd], PY[okd], dep[okd])       # the viewer's mask is in map pixels (?z=1)
        src = ("terrain", "trees", "structures") if "nobuildings" in name else ("terrain", "buildings", "trees", "structures")
        # the surfaces' normals, as the viewer has them, are for the march's start off the surface
        ref = np.zeros(PX.shape, bool)
        ref[okd] = shadow_ref(hm, e, n, z, az, el, sources=src, normal=nrm) > 0
        got = m < 128
        match = float((got[okd] == ref[okd]).mean())
        if name == "16_nobuildings":
            rep.at_least("V2", "?off=buildings: the viewer's shadows equal the reference without buildings (share of pixels)",
                         round(match, 4), 0.97)
        else:
            rep.at_least(f"V3-{name}", f"shadows at {name}:00 on {meta['date']} match the Python reference (share of pixels; "
                         f"{float(ref[okd].mean()):.1%} in shadow)", round(match, 4), 0.97)
    moved = float(((masks["10"] < 128) != (masks["16"] < 128)).mean())
    rep.at_least("V3b", "share of pixels whose shadow changes between 10:00 and 16:00 (shadows move with ?hour)", round(moved, 4), 0.02)
    rep.at_most("V4", "pixels changed by the night layer at 13:00 (no light by day, L10.2)", V["night_by_day"], 0)
    rep.at_most("V5", "pixels changed by the season outside the tree and green-ground masks: the map without its trees in every season, and summer against autumn with them (L11.1)", V["season_outside"], 0)
    if V.get("season_bare"):
        B = V["season_bare"]
        rep.at_most("V5b", f"winter, the trees bare ({B['tree_pixels']} pixels of trees): pixels beside the trees (past the 2 px the scaling blends) that are not the frame without trees (a bare tree changes nothing but its own pixels)", B["beside"], 0)
    if V.get("low_sun"):
        Ls = V["low_sun"]
        rep.at_most("V5c", f"a low sun (Place Guillaume II, 21 December 12:30, {Ls['sunlit']} sunlit pixels of ground): the light on sunlit level ground, "
                    "its 95th percentile over its 5th (no blotches: a step of the light is not a contour on the ground, L9.11)",
                    round(Ls["sun_p95"] / Ls["sun_p5"], 3), 1.12)
        rep.at_least("V5d", f"... the light on the ground in shadow ({Ls['shaded']} pixels) over the light on it in the sun, by their medians "
                     "(a low sun's long shadows are not noon's, L9.12)", round(Ls["shade_p50"] / Ls["sun_p50"], 3), 0.28)
    rep.at_most("V6", "overlapping labels at the reference views (L15.2)", V["label_overlaps"], 0)
    day = np.frombuffer((out / "day_13.bin").read_bytes(), np.uint8).reshape(-1, 4)[:, :3].astype(float) / 255
    once = look_grade(day)
    rep.at_most("V7", "the look pass applied again to the viewer's output: largest channel change (L14.1, in 1/255)",
                int(round(float(np.abs(once - day).max()) * 255)), 1)
    # L9.6: what the sun lights past the screen's white keeps its hue (cut off channel by channel, a cream wall turns lemon)
    lit = np.frombuffer((out / "lit_13.bin").read_bytes(), np.uint8).reshape(-1, 4)[:, :3].astype(float) / 255
    alb = np.frombuffer((out / "albedo_13.bin").read_bytes(), np.uint8).reshape(-1, 4)[:, :3].astype(float) / 255
    top = (lit.max(-1) >= 0.99) & (_sat(lit) >= 0.15) & (_sat(alb) >= 0.15)
    turn = np.abs((_hue_deg(lit[top]) - _hue_deg(alb[top]) + 180) % 360 - 180)
    rep.at_least("V8n", "coloured pixels lit to the screen's white at 13:00 (what V8 looks at)", int(top.sum()), 1000)
    rep.at_most("V8", "share of them whose hue is more than 6 degrees from the surface's own (L9.6)",
                round(float((turn > 6).mean()) if top.any() else 1.0, 4), 0.001)
    rep.info("V8b", "their hue against the surface's own (degrees: median, 99th percentile, largest)",
             [round(float(v), 2) for v in (np.median(turn), np.percentile(turn, 99), turn.max())] if top.any() else [])
    S = V["speed"]
    rep.info("C2", "speed (desktop, this machine's GPU)", S)
    rep.at_most("C2a", "first view, warm (s)", round(S["first_view_warm_s"], 3), P["speed_first_view_s"])
    rep.at_least("C2b", "panning, desktop (frames per second, all layers on, vehicles moving)", round(S["pan_fps"], 1),
                 P["speed_pan_fps_desktop"])
    rep.info("C2c", "mid phone: not measured on a device (see the report); 4x CPU throttle", S.get("throttled", {}))
    # C5: a large window asks for some 2,000 files at once; a browser refuses what it will not hold, and a tile it
    # refused was never asked for again (the view kept holes: no trees, no bridges, no shadows)
    L = V["large"]
    rep.at_most("C5", f"a large window's first view ({L['viewport']}): requests the browser refused or the network failed",
                L["requests_failed"], 0)
    if L.get("failed_urls"):
        rep.info("C5d", "the same view: the requests that failed (the first ten)", L["failed_urls"])
    rep.at_most("C5b", "the same view: its tiles not loaded, the shadow map counted as one",
                L["view_tiles_missing"] + L["tiles_waiting"] + (0 if L["shadows"] else 1) + (1 if L["timed_out"] or L["error"] else 0), 0)
    rep.info("C5c", "the same view: requests made, tiles loaded, seconds to the first whole view (this machine)",
             {"requests": L["requests"], "tiles": L["tiles"], "first_view_s": L["first_view_s"]})
    # C7 to C10: a laptop's screen. The owner found the fine map slow and heavy (30 Nov 2026): every pixel's shadow was
    # marched again every frame, and a view loaded seven layers a tile
    T = V["laptop"]
    K, F, M, N1 = T["kept"], T["frame_ms"], T["merged"], T["first"]
    rep.at_most("C7", f"kept shadows against marching every pixel ({T['viewport']}): pixels that differ at rest, after a drag "
                "in whole pixels, and after a zoom once it has rested", K["rest"] + K["drag"] + K["zoom_rested"], 0)
    rep.info("C7b", "the same while a zoom is moving (near values, made exact at rest): pixels that differ, of",
             [K["zoom_moving"], T["pixels"]])
    rep.at_most("C8", "the same screen: the dearer of a frame at rest and a frame of a drag, the GPU's work counted (ms)",
                round(max(F["rest"], F["drag"]), 1), P["speed_frame_ms"])
    rep.info("C8b", "the same: a frame at rest, of a drag, of a zoom, and at rest with every pixel marched (ms); the tiles' "
             "textures held (MB)", [round(F[k], 1) for k in ("rest", "drag", "zoom", "rest_marched")] + [round(T["tiles_mb"])])
    rep.at_most("C9", "the merged set's frame against the layers' own: pixels that differ in the frame, its depth, normals, "
                "layers and classes, shadows and colours", sum(M.values()), 0)
    if sum(M.values()):
        rep.info("C9-which", "by what differs", M)
    rep.at_most("C10", "that screen's first view: tile files asked for", N1["files"], P["first_view_files"])
    rep.at_most("C10b", "the same: their megabytes", round(N1["mb"], 1), P["first_view_mb"])
    rep.info("C10c", "the same: the sets asked for, seconds to the first whole view (this machine)",
             {"sets": N1["layers"], "first_view_s": round(N1["first_view_s"], 3)})
    # C11 to C14: the vehicles as their models, the events as objects (the owner, 30 Nov 2026: "add the car, bus,
    # train, trams to the test area (the good ones)", "add events")
    M = V.get("models")
    if M:
        rep.at_least("C11", "vehicles drawn as their models: pixels of a model's glass or lamps in the first view (a box has none)",
                     M["vehicle_part_pixels"], 1)
        rep.info("C11b", "the models of the release; pixels of vehicles in that view", {"models": len(M["list"]), "pixels": M["vehicle_pixels"]})
        dark = [k for k, e in M["events"].items() if e["pixels"] < 1]
        rep.at_most("C12", "events whose objects are not in the frame when the event is picked", len(dark), 0, dark)
        rep.info("C12b", "an event's objects, and their pixels at its place, by event",
                 {k: [e["objects"], e["pixels"]] for k, e in M["events"].items()})
        dim = [k for k, n in M.get("lights", {}).items() if n < 1]
        rep.at_most("C12c", "events of lights only (fireworks, torches) whose lights change no pixel of the frame at their hour", len(dim), 0, dim)
        rep.info("C12d", "pixels an event's lights change at its hour, by event", M.get("lights", {}))
        rep.at_most("C13", "pixels of an event's objects left with ?off=events (every event)",
                    sum(e["pixels_off"] for e in M["events"].values()), 0)
        if M.get("off_differs") is not None:
            rep.at_most("C13b", "the frame with a picked event switched off against the frame of a day of no event (pixels that differ; "
                        "an event is objects, never a change to the map)", M["off_differs"], 0)
            rep.at_least("C13c", "the same frame with the event on (pixels it changes)", M["event_changes"], 1)
            rep.at_most("C14", "events on a day of none (12 August)", len(M.get("on_a_plain_day", [])), 0, M.get("on_a_plain_day", []))
        # C15, C16: shadows on and from everything, and lamps that light (the owner, 1 Dec 2026)
        if "cast" in M:
            rep.at_least("C15", "an event's objects cast shadows: pixels darker with them than with ?off=cast (10:00)",
                         M["cast"]["darker"], 200)
            rep.at_most("C15b", "the same: pixels brighter (a shadow only takes light away)", M["cast"]["brighter"], 0)
        if "water" in M:
            rep.at_least("C17", "the water moves: pixels that differ between two frames 1.5 s apart at a weir, the vehicles off",
                         M["water"]["moving"], 200)
            rep.at_most("C17b", "the same with ?off=flow (the art's still water: the same frame twice)", M["water"]["still"], 0)
        if "rides" in M:
            rep.at_least("C18", "what turns, turns: pixels that differ between two frames 1.5 s apart on Place de la Constitution in December "
                         "(the big wheel, the roundabouts), by day, the vehicles off", M["rides"]["turning"], 200)
            rep.at_least("C18a", "the festive bulbs twinkle: the same at 18:30", M["rides"]["twinkling"], 200)
            rep.at_most("C18b", "the same two with ?nosim (everything stands: the same frame twice)", M["rides"]["still"], 0)
        if "lamplight" in M:
            rep.at_least("C16", "street lamps light what is round them: pixels brighter with them than with ?off=lamplight (23:00)",
                         M["lamplight"]["brighter"], 200)
            rep.at_most("C16b", "the same: pixels darker (a lamp only gives light)", M["lamplight"]["darker"], 0)
            rep.at_least("C16c", f"vehicles with lamps at night (of {M['vehicle_lamps']['vehicles']})",
                         M["vehicle_lamps"]["with_lamps"], max(1, int(0.9 * M["vehicle_lamps"]["vehicles"])))
            rep.at_least("C14b", "an event's objects in the frame on a day of its rule, by the date alone (5 December: pixels)",
                         M["by_date"]["pixels"], 1)
    # C6: the owner asked how to say where on the map something is wrong: ?review takes a note on a place, and the
    # address follows the view so that any view can be opened again
    N = V["notes"]
    rep.at_most("C6", "review notes and the address: a note's pin on its place and moving with the map, the note kept over "
                "a reload, the address following the view and opening the same view, none of it without ?review (faults)",
                len(N["faults"]), 0)
    if N["faults"]:
        rep.info("C6b", "the faults", N["faults"])
    return rep.result()


class viewer_server:
    """A dev server of the viewer for a release, on a free port, stopped on exit: `with viewer_server(rel) as url:`."""

    def __init__(self, rel: Path):
        self.rel = rel

    def __enter__(self):
        import socket
        with socket.socket() as s:
            s.bind(("127.0.0.1", 0))
            port = s.getsockname()[1]
        env = dict(os.environ, V2_RELEASE=str(self.rel), PORT=str(port))
        self.p = subprocess.Popen(["node", str(WEB / "node_modules" / "vite" / "bin" / "vite.js"), "--port", str(port),
                                   "--strictPort"], cwd=WEB, env=env, stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True)
        t_end = time.time() + 60
        while time.time() < t_end:
            line = self.p.stdout.readline()
            if "Local:" in line or "ready in" in line:
                break
            if self.p.poll() is not None:
                raise RuntimeError("the viewer's dev server did not start")
        time.sleep(0.5)
        return f"http://localhost:{port}/"

    def __exit__(self, *a):
        self.p.terminate()
        try:
            self.p.wait(10)
        except subprocess.TimeoutExpired:
            self.p.kill()
