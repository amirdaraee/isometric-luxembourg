"""Scene: terrain and relief (spec: v2/docs/specs/scene.md, "Terrain").

From the LiDAR 2024 ground model (MNT) and surface model (MNS), over the area plus its margin:
  terrain.npz   mnt (ground, m), mns (surface, m), slope (deg), cls (0 ground, 1 steep, 2 cliff), e0, n0, step
  walls.json    OSM retaining walls, city walls, cliffs and embankments, with their top and foot heights
                measured on the terrain either side of the line
Small holes in the MNT (under buildings the survey has no ground there) are filled from their edges and counted.
Small deep pits inside paved squares (stairs and ramps down to what lies under the square) are filled to the
square's level and counted (fill_pits).
The buildings stand free of the ground (free_buildings): where the survey's ground runs over a building (a roof
terrace taken for ground, a house built against a cliff), the ground gives way to the building.
"""
from __future__ import annotations

import json

import numpy as np
from scipy import ndimage

from v2.config import REPO
from v2.data.geo import osm_area_en, way_en
from v2.data.scene.grid import Grid

CASEMATES = REPO / "v2" / "data" / "structures" / "casemates.json"


def fill_holes(z):
    bad = ~np.isfinite(z)
    if not bad.any():
        return z, 0
    idx = ndimage.distance_transform_edt(bad, return_distances=False, return_indices=True)
    return z[tuple(idx)], int(bad.sum())


def squares(transport_osm):
    """The paved squares of the transport data: areas of pedestrian streets (highway=pedestrian, area=yes), as the
    ground layer draws them."""
    out = []
    for el in transport_osm["elements"]:
        tg = el.get("tags", {})
        if el["type"] == "way" and tg.get("area") == "yes" and tg.get("highway") == "pedestrian":
            g = osm_area_en(el)
            if g is not None and not g.is_empty:
                out.append(g)
    return out


def fill_pits(z, e0, n0, step, areas, p):
    """Pits in paved squares filled to the square's level (params terrain.square_pits). The square's level at a
    cell is the median ground within level_window_m around it. A dip (cells of the square more than edge_m under
    the level, joined) is a pit when it goes more than min_depth_m under the level and covers at most max_area_m2:
    its cells are put at the level. Returns (z, pits filled, cells filled)."""
    import shapely
    z = np.array(z, np.float32)
    H, W = z.shape
    win = max(3, int(round(p["level_window_m"] / step)) | 1)
    pad = win // 2 + 1
    pits = cells = 0
    for g in areas:
        x0, y0, x1, y1 = g.bounds
        j0, j1 = max(0, int((x0 - e0) / step) - pad), min(W, int((x1 - e0) / step) + pad + 1)
        i0, i1 = max(0, int((y0 - n0) / step) - pad), min(H, int((y1 - n0) / step) + pad + 1)
        if j1 - j0 < 3 or i1 - i0 < 3:
            continue
        sub = z[i0:i1, j0:j1]
        ee, nn = np.meshgrid(e0 + (np.arange(j0, j1) + 0.5) * step, n0 + (np.arange(i0, i1) + 0.5) * step)
        inside = shapely.contains_xy(g, ee, nn)
        if not inside.any():
            continue
        coarse = max(1, win // 20)                                 # the level on a coarser grid: it varies slowly
        for _ in range(8):                                         # a filled pit moves the level a little: until none is left
            level = ndimage.median_filter(sub[::coarse, ::coarse], size=max(3, (win // coarse) | 1), mode="nearest")
            level = np.repeat(np.repeat(level, coarse, 0), coarse, 1)[:sub.shape[0], :sub.shape[1]]
            lab, k = ndimage.label(inside & (sub < level - p["edge_m"]))
            idx = np.arange(1, k + 1)
            deepest = ndimage.maximum(level - sub, lab, idx) if k else np.zeros(0)
            size = ndimage.sum(np.ones_like(lab), lab, idx) * step * step if k else np.zeros(0)
            hit = idx[(deepest > p["min_depth_m"]) & (size <= p["max_area_m2"])]
            if not len(hit):
                break
            m = np.isin(lab, hit)
            sub[m] = level[m]
            pits += len(hit); cells += int(m.sum())
    return z, pits, cells


PATHS = ("footway", "path", "steps", "cycleway", "bridleway", "track", "corridor", "platform", "elevator")


def way_lines(transport_osm, kind="open"):
    """The lines of the transport data's ways (not their areas, never a bridge), in LUREF metres. kind:
    "open"         roads, rails, paths, steps and tracks under the sky;
    "through"      the ways mapped as a tunnel or a passage (through or under what stands there);
    "carriageway"  the roads and rails under the sky, without the paths and steps."""
    out = []
    for el in transport_osm["elements"]:
        tg = el.get("tags", {})
        if el["type"] != "way" or "geometry" not in el or tg.get("area") == "yes" or not ("highway" in tg or "railway" in tg) \
                or tg.get("bridge") not in (None, "no"):
            continue
        through = tg.get("tunnel") not in (None, "no")
        if through != (kind == "through"):
            continue
        if kind == "carriageway" and (tg.get("highway", tg.get("railway")) in PATHS or tg.get("railway") == "platform"):
            continue
        en = way_en(el)
        if len(en) >= 2:
            out.append(en)
    return out


def galleries(casemates):
    """The casemates' galleries as areas on the map (their line, as wide as they are and half a metre more)."""
    from shapely.geometry import LineString
    return [LineString(g["en"]).buffer(float(g["width_m"]) / 2 + 0.5, cap_style="flat") for g in casemates["galleries"]]


def line_cells(en, e0, n0, step, shape):
    """A line sampled every 0.5 m: its points (n, 2) and the grid cells under them, inside the grid."""
    seg = np.hypot(*np.diff(en, axis=0).T)
    cum = np.r_[0, np.cumsum(seg)]
    s = np.arange(0.0, cum[-1] + 0.25, 0.5).clip(max=cum[-1])
    e, n = np.interp(s, cum, en[:, 0]), np.interp(s, cum, en[:, 1])
    ci, cj = ((n - n0) / step).astype(int), ((e - e0) / step).astype(int)
    ok = (ci >= 0) & (ci < shape[0]) & (cj >= 0) & (cj < shape[1])
    return np.column_stack([e[ok], n[ok]]), ci[ok], cj[ok]


def cells_in(g, e0, n0, step, shape):
    """Index arrays (i, j) of the grid cells whose centre lies in a polygon."""
    import shapely
    x0, y0, x1, y1 = g.bounds
    j0, j1 = max(int((x0 - e0) / step) - 1, 0), min(int((x1 - e0) / step) + 2, shape[1])
    i0, i1 = max(int((y0 - n0) / step) - 1, 0), min(int((y1 - n0) / step) + 2, shape[0])
    if i1 <= i0 or j1 <= j0:
        return np.zeros(0, int), np.zeros(0, int)
    jj, ii = np.meshgrid(np.arange(j0, j1), np.arange(i0, i1))
    m = shapely.contains_xy(g, e0 + (jj + 0.5) * step, n0 + (ii + 0.5) * step)
    return ii[m], jj[m]


def near_lines(lines, e0, n0, step, shape, ii, jj, r):
    """Which of the cells (ii, jj) lie within r m of one of the lines."""
    from scipy.spatial import cKDTree
    pts = [line_cells(np.asarray(en, float), e0, n0, step, shape)[0] for en in lines]
    pts = [q for q in pts if len(q)]
    if not pts or not len(ii):
        return np.zeros(len(ii), bool)
    d, _ = cKDTree(np.concatenate(pts)).query(np.column_stack([e0 + (jj + 0.5) * step, n0 + (ii + 0.5) * step]),
                                              distance_upper_bound=r)
    return np.isfinite(d)


class WayGround:
    """The ground the ways lie on (params terrain.free_buildings): a cell within way_half_m of a way's line whose
    height is within way_dz_m of the way's own height there. The way's own height is the survey's ground under its
    line, taken as the lower quartile over way_smooth_m (a line drawn a metre off a path at a cliff's foot runs over
    the cliff's top for a stretch; the median would take the top), plus half of what that climbs over way_grade_m
    either side (on a steep lane the lower quartile alone lies a metre and more under the lane, and the lane was
    taken for a crust and dug out)."""

    def __init__(self, raw, e0, n0, step, ways, p):
        from scipy.spatial import cKDTree
        self.raw, self.e0, self.n0, self.step, self.p = raw, e0, n0, step, p
        pts, zs = [], []
        k = max(int(round(p["way_smooth_m"] / 0.5)) | 1, 3)
        g = max(int(round(p["way_grade_m"] / 0.5)), 1) * 2 + 1
        for en in ways:
            xy, ci, cj = line_cells(np.asarray(en, float), e0, n0, step, raw.shape)
            if len(xy) < 2:
                continue
            zc = ndimage.percentile_filter(raw[ci, cj], 25, size=min(k, len(xy) | 1), mode="nearest")
            zc = zc + 0.5 * (ndimage.maximum_filter1d(zc, g, mode="nearest") - ndimage.minimum_filter1d(zc, g, mode="nearest"))
            pts.append(xy); zs.append(zc)
        self.tree = cKDTree(np.concatenate(pts)) if pts else None
        self.zs = np.concatenate(zs) if pts else np.zeros(0)

    def holds(self, ii, jj):
        """Which of the cells (ii, jj) are a way's ground."""
        if self.tree is None or not len(ii):
            return np.zeros(len(ii), bool)
        d, q = self.tree.query(np.column_stack([self.e0 + (jj + 0.5) * self.step, self.n0 + (ii + 0.5) * self.step]),
                               distance_upper_bound=self.p["way_half_m"])
        held = np.isfinite(d)
        held[held] = np.abs(self.raw[ii[held], jj[held]] - self.zs[q[held]]) <= self.p["way_dz_m"]
        return held


def roof_caps(bases, e0, n0, step, shape, gap, kept=None):
    """Per cell of the grid: whether it lies in a building's outline, the lowest base of the buildings over it, and
    how high the ground under a roof may stand: `gap` under the lowest point of the roof surface over the cell (of
    the building's lowest roof point where none of its surfaces lies over the cell), and never under the building's
    base. `bases`: (outline, base height, roof) per building, the roof a list of (outline on the map, lowest point)
    per surface, or one height, or None. The cells `kept` are left out."""
    from shapely.geometry import Polygon
    inside = np.zeros(shape, bool)
    base_ = np.full(shape, np.inf, np.float32)
    cap = np.full(shape, np.inf, np.float32)
    for fp, base, low in bases:
        ii, jj = cells_in(fp, e0, n0, step, shape)
        if kept is not None:
            ii, jj = ii[~kept[ii, jj]], jj[~kept[ii, jj]]
        if not len(ii):
            continue
        inside[ii, jj] = True
        base_[ii, jj] = np.minimum(base_[ii, jj], base)
        parts = low if isinstance(low, (list, tuple)) else ([] if low is None else None)
        if parts is not None and not parts:
            continue
        i0, j0 = ii.min(), jj.min()
        local = np.full((ii.max() - i0 + 1, jj.max() - j0 + 1), np.inf, np.float32)
        for ring, zmin in parts or ():
            g = Polygon(ring)
            if not g.is_valid:
                g = g.buffer(0)
            if g.is_empty or g.area < 0.05:
                continue                                       # a surface on edge: nothing lies under it
            pi, pj = cells_in(g, e0, n0, step, shape)
            ok = (pi >= i0) & (pi - i0 < local.shape[0]) & (pj >= j0) & (pj - j0 < local.shape[1])
            pi, pj = pi[ok] - i0, pj[ok] - j0
            local[pi, pj] = np.minimum(local[pi, pj], zmin)
        c = local[ii - i0, jj - j0]
        c[~np.isfinite(c)] = min(z for _, z in parts) if parts else float(low)
        cap[ii, jj] = np.minimum(cap[ii, jj], np.maximum(c - gap, base))
    return inside, base_, cap


def free_buildings(z, e0, n0, step, bases, ways, p, keep=(), roads=(), through=(), roof=None):
    """The ground gives way to the buildings (params terrain.free_buildings; the owner, 27 Nov 2026: "this is
    totally wrong", "building inside cliff"). The building model is the measured thing; the survey's ground under
    and beside a building is a guess (the survey sees the roof, not the ground), and on a cliff side it runs over
    roof terraces and up walls. `bases`: (outline, base height, roof surfaces) per building (roof_caps). Three steps:
      1. beside a building: a crust of ground left standing between a building and lower ground, narrower than
         crust_m and more than crust_min_m high, is taken down to that lower ground (the ground's opening over a
         disc of half that width, with every building taken as a hole down to its base, within near_m of ground
         standing more than min_m over a base): it showed as teeth of rock up the walls. Level ground is no
         crust: a piece of ledge_m2 or more that slopes less than level_deg is a ledge a house stands on, with
         its trees and its paving, and stays with its rim (the cells within ledge_rim_m that do not stand over it).
         Level ground within terrace_m of ground standing through a roof does not count: it is that roof's
         terrace, going on a metre or two past the outline. Measured in the
         test area on what a rule without this took down: the teeth are 0 to 16% level (2 m2 at most), the ledges
         31 to 89% (18 m2 at least). Width does not tell them apart: with crusts up to 5 m and no test of level
         the rule cut the ledges down and left jagged trenches along the walls of ordinary streets, and at 3 m a
         paved terrace with five trees before a house still went. Wide ground beside a wall stays, whatever its
         height (a street on the uphill side of a house);
      2. inside a building's outline the ground is never above the ground just outside the nearest wall (so none
         laps over a wall), and never nearer than roof_gap_m under the lowest point of the roof surface over it,
         or of one within a cell of it (so none shows through a roof). The ground outside the nearest wall is
         evened out over follow_m: along a wall on a steep slope the nearest cell's height jumps from cell to
         cell, and in a third build the ground met such walls in a saw's edge. (Leaving the ground inside as
         surveyed wherever the ground outside was not taken down was tried on the real data: ground lapped up the
         walls again, in the owner's own crop.) The roof is taken surface by surface: with one height for the
         whole building, a low annex made the street beside the main house count as ground standing through a
         roof;
      3. the step up to ground that stays lies outside the building and runs along its wall: the ground within
         margin_m of an outline, next to ground that step 2 took down under a roof, goes down to that roof's
         lowest point at the wall and rises to its own height over margin_m, by its exact distance from the
         outline. A house freed from a cliff that rises over its eave has that cliff as a steep face behind its
         wall. With the step at the outline itself, inside one cell, the shadows' height map threw needles of
         shadow up it; with the cells that touch the building taken down whole (a third build), the face followed
         the grid in stairs and showed as stripes when the sun stood beside it. (A slope cut back from the
         lowered ground at 2:1 was tried on the real data: behind a house at a cliff's foot it cut 24 m into the
         cliff.)
    A first build took the ground inside every outline down to the building's base. That dug pits under the
    buildings, as deep as 28 m, and everything that reads the ground there went wrong with them: a lane's roadway,
    a passage through a house and two tunnels' mouths sank, the rock over a casemate was gone, the shadows' height
    map (a building's top is stored above its ground) threw false shadows along the eaves, and a fort under its
    earth became a house with a flat roof. So the ground inside an outline is lowered no further than step 2
    needs, and what else stands on the ground, or lies under it, keeps it:
      - `ways`, the ways under the sky: a way's ground (WayGround) is never taken down as a crust, unless it is a
        patch smaller than way_min_m2 that touches no ground that stays (needles of rock left standing by a path's
        line). Inside an outline it stays where the building covers it: where the surface model `roof` lies
        covered_m or more over it (a path under an arch). Where a path's ground would stand over the roof, the
        building wins;
      - `roads`, the roads and rails under the sky: the ground within way_half_m of their lines is never lowered,
        as a crust or inside an outline (a road's line is surveyed, a path's is drawn by hand);
      - `through`, every way mapped as a tunnel or a passage: the same inside an outline (over a tunnel the ground
        is not the way's height, so no test of height can apply);
      - ground that is itself the roof, over a wide stretch: where the survey's ground lies on a building with
        nothing of the surface model over it (less than covered_m), in one piece of open_top_m2 or more, it is an
        earthwork or a deck (a fort under its grass, a court over a car park), with its paths, and it stays. A
        smaller piece is a house's terrace, and the house wins;
      - the areas `keep` are left as they are: the paved squares (whose pits fill_pits has filled: a square's level
        wins over the base of what stands in it or lies under it) and the ground over the casemates' galleries.
    Never raises a cell. Returns (z, counts)."""
    raw = np.array(z, np.float32)
    kept = np.zeros(raw.shape, bool)
    for g in keep:
        ii, jj = cells_in(g, e0, n0, step, raw.shape)
        kept[ii, jj] = True
    inside, base_, cap = roof_caps(bases, e0, n0, step, raw.shape, p["roof_gap_m"], kept)
    hole = np.where(inside, np.minimum(raw, base_), raw)   # the ground with every building a hole down to its base
    info = {"buildings": 0, "cells": 0, "largest_m": 0.0, "way_cells_kept": 0, "open_top_kept": 0, "open_top_kept_m2": 0.0,
            "crust_cells": 0, "crust_largest_m": 0.0, "margin_cells": 0, "margin_largest_m": 0.0, "ledge_cells_kept": 0}
    # what keeps its ground inside an outline
    soft = WayGround(raw, e0, n0, step, ways, p)
    stay = np.zeros(raw.shape, bool)
    ii, jj = np.nonzero(inside)
    m = near_lines(list(roads) + list(through), e0, n0, step, raw.shape, ii, jj, p["way_half_m"])
    if roof is not None:
        covered = raw <= np.asarray(roof) - p["covered_m"]
        m |= soft.holds(ii, jj) & covered[ii, jj]
        info["way_cells_kept"] = int((m & (raw[ii, jj] > hole[ii, jj])).sum())
        lab, k_ = ndimage.label(inside & ~covered & (raw - hole > p["min_m"]))
        if k_:
            area = ndimage.sum(lab > 0, lab, np.arange(1, k_ + 1)) * step * step
            big = np.r_[False, area >= p["open_top_m2"]]
            m |= big[lab[ii, jj]]
            info["open_top_kept"], info["open_top_kept_m2"] = int(big.sum()), round(float(area[big[1:]].sum()), 1)
    stay[ii[m], jj[m]] = True
    hole[stay] = raw[stay]
    out = raw.copy()
    capn = ndimage.minimum_filter(cap, size=3, mode="nearest")     # ... a roof within a cell counts as the cell's own
    deep = (raw - hole) > p["min_m"]                    # where the survey's ground stands over a building's base
    if deep.any():
        r = max(int(round(p["crust_m"] / 2 / step)), 1)
        yy, xx = np.ogrid[-r:r + 1, -r:r + 1]
        op = ndimage.grey_opening(hole, footprint=xx * xx + yy * yy <= r * r)
        cand = ~inside & ~kept & ndimage.binary_dilation(deep, iterations=max(int(round(p["near_m"] / step)), 1)) \
            & (hole - op > p["crust_min_m"])
        ii, jj = np.nonzero(cand)
        on_road = near_lines(roads, e0, n0, step, raw.shape, ii, jj, p["way_half_m"])
        cand[ii[on_road], jj[on_road]] = False
        # level ground beside a wall is a ledge, not a crust: a piece of ledge_m2 or more that slopes less than
        # level_deg, with its rim and its foot at the wall. Not the level ground within terrace_m of ground standing
        # through a roof: that is the roof's terrace, going on a metre or two past the outline
        eight = np.ones((3, 3), bool)
        gy, gx = np.gradient(raw, step)
        level = ~inside & (np.hypot(gx, gy) < np.tan(np.radians(p["level_deg"])))
        level &= ~ndimage.binary_dilation(inside & ~stay & (raw > capn), structure=eight,
                                          iterations=max(int(round(p["terrace_m"] / step)), 1))
        lab, k_ = ndimage.label(level)
        if k_:
            ledge = np.r_[False, ndimage.sum(level, lab, np.arange(1, k_ + 1)) * step * step >= p["ledge_m2"]][lab]
            # ... its rim: the cells within ledge_rim_m of it that do not stand over it (a tooth beside a ledge goes)
            k = 2 * max(int(round(p["ledge_rim_m"] / step)), 1) + 1
            ledge = raw <= ndimage.maximum_filter(np.where(ledge, raw, -np.inf), size=k, mode="nearest") + 0.5
            info["ledge_cells_kept"] = int((cand & ledge).sum())
            cand &= ~ledge
        ii, jj = np.nonzero(cand)
        held = soft.holds(ii, jj)
        if held.any():
            # a way's ground is a stretch of ground: a few cells held alone, with no ground that stays beside them
            # at their height, would stand as needles of rock
            hm = np.zeros(raw.shape, bool)
            hm[ii[held], jj[held]] = True
            stays = np.pad(~inside & ~cand, 1)
            zp = np.pad(raw, 1, mode="edge")
            anchored = np.zeros(raw.shape, bool)
            H, W = raw.shape
            for di, dj in ((0, 1), (2, 1), (1, 0), (1, 2)):
                anchored |= stays[di:di + H, dj:dj + W] & (np.abs(zp[di:di + H, dj:dj + W] - raw) <= p["way_dz_m"])
            lab, k_ = ndimage.label(hm)
            idx = np.arange(1, k_ + 1)
            small = np.r_[False, (ndimage.sum(hm, lab, idx) * step * step < p["way_min_m2"])
                          & (ndimage.maximum(anchored & hm, lab, idx) == 0)]
            held &= ~small[lab[ii, jj]]
        ii, jj = ii[~held], jj[~held]
        if len(ii):
            info["crust_cells"] = int(len(ii))
            info["crust_largest_m"] = round(float((raw[ii, jj] - op[ii, jj]).max()), 2)
            out[ii, jj] = op[ii, jj]
    # inside the outlines: under the ground just outside the nearest wall, and under the roof
    low = inside & ~stay
    near = None

    def follow():
        # the ground outside the nearest wall, evened out over follow_m inside the outlines: along a wall on a steep
        # slope the nearest cell's height jumps from cell to cell, and the ground met the wall in a saw's edge
        k = 2 * max(int(round(p["follow_m"] / step)), 1) + 1
        o = np.where(inside, out[tuple(near)], 0.0).astype(np.float32)
        lim = ndimage.uniform_filter(o, size=k, mode="constant") / np.maximum(
            ndimage.uniform_filter(inside.astype(np.float32), size=k, mode="constant"), 1e-6)
        out[low] = np.where(lim[low] < out[low] - 0.005, lim[low], out[low])     # (the mean's rounding is no lowering)

    if inside.any() and not inside.all():
        near = ndimage.distance_transform_edt(inside, return_distances=False, return_indices=True)
        follow()
        capped = capn[low] < out[low] - 0.01
        out[low] = np.minimum(out[low], capn[low])
    # the step up to ground that stays lies outside the building, and runs along its wall: the ground within margin_m
    # of an outline next to ground taken down under a roof goes down to that roof's lowest point at the wall and
    # rises to its own height over margin_m, by its distance from the outline
    under = np.zeros(raw.shape, bool)
    if near is not None:
        under[low] = capped
    if under.any():
        import shapely
        dc, src = ndimage.distance_transform_edt(~under, return_indices=True)
        ii, jj = np.nonzero(~inside & ~kept & (dc * step <= p["margin_m"] + step))
        guard = near_lines(list(roads) + list(through), e0, n0, step, raw.shape, ii, jj, p["way_half_m"]) | soft.holds(ii, jj)
        ii, jj = ii[~guard], jj[~guard]                    # a road's, a tunnel's and a way's ground stays as it is
        if len(ii):
            foot = out[src[0][ii, jj], src[1][ii, jj]] + np.float32(p["roof_gap_m"])
            pts = shapely.points(e0 + (jj + 0.5) * step, n0 + (ii + 0.5) * step)
            fps = [fp for fp, _, _ in bases]
            dist = shapely.STRtree(fps).query_nearest(pts, return_distance=True, all_matches=False)[1]
            # ... and, past the end of that lowered ground, by its distance from it (to the cell)
            dist = np.maximum(dist, dc[ii, jj] * step - step)
            ramp = foot + (out[ii, jj] - foot) * np.clip(dist / p["margin_m"], 0.0, 1.0)
            cut = ramp < out[ii, jj] - 0.01
            if cut.any():
                info["margin_cells"] = int(cut.sum())
                info["margin_largest_m"] = round(float((out[ii, jj] - ramp)[cut].max()), 2)
                out[ii[cut], jj[cut]] = ramp[cut]
                follow()                                   # ... and the ground inside stays under it
    d = raw - out
    lab, k_ = ndimage.label(inside)
    info["buildings"] = int((ndimage.maximum(d, lab, np.arange(1, k_ + 1)) > p["min_m"]).sum()) if k_ else 0
    info["cells"], info["largest_m"] = int((inside & (d > p["min_m"])).sum()), round(float(d[inside].max()) if inside.any() else 0.0, 2)
    return out, info


def lowered_under(before, after, e0, n0, step, lines, min_m=0.1):
    """How many cells under the lines (sampled every 0.5 m) lie more than min_m lower in `after` than in `before`."""
    n = 0
    for en in lines:
        _, ci, cj = line_cells(np.asarray(en, float), e0, n0, step, before.shape)
        n += int((before[ci, cj] - after[ci, cj] > min_m).sum())
    return n


def slope_deg(z, step):
    gy, gx = np.gradient(z, step)
    return np.degrees(np.arctan(np.hypot(gx, gy)))


def classify(z, step, p):
    s = slope_deg(z, step)
    cls = np.zeros(z.shape, np.uint8)
    cls[s >= p["steep_deg"]] = 1
    # a cliff: very steep and a real drop (max - min over a 3 m neighbourhood), not a kerb or a step in the data
    k = max(3, int(round(3.0 / step)) | 1)
    drop = ndimage.maximum_filter(z, k) - ndimage.minimum_filter(z, k)
    cls[(s >= p["cliff_deg"]) & (drop >= p["cliff_min_drop_m"])] = 2
    return s, cls


def wall_features(ground_osm, grid: Grid, p):
    tags = p["osm_wall_tags"]
    out = []
    for el in ground_osm["elements"]:
        if el["type"] != "way" or "geometry" not in el:
            continue
        tg = el.get("tags", {})
        kind = next((f"{k}={tg[k]}" for k, vs in tags.items() if tg.get(k) in vs), None)
        if not kind:
            continue
        en = way_en(el)
        if not grid.inside(en[:, 0], en[:, 1]).any():
            continue
        # densify every 1 m, measure the terrain 1.5 m either side: top and foot of the wall
        seg = np.hypot(*np.diff(en, axis=0).T)
        L = float(seg.sum())
        if L < 1:
            continue
        s = np.linspace(0, L, max(2, int(L) + 1))
        cum = np.r_[0, np.cumsum(seg)]
        e = np.interp(s, cum, en[:, 0]); n = np.interp(s, cum, en[:, 1])
        d = np.gradient(np.column_stack((e, n)), axis=0)
        d /= np.maximum(np.hypot(d[:, 0], d[:, 1]), 1e-9)[:, None]
        nx, ny = -d[:, 1], d[:, 0]
        a = grid.sample(e + nx * 1.5, n + ny * 1.5)
        b = grid.sample(e - nx * 1.5, n - ny * 1.5)
        top, foot = np.fmax(a, b), np.fmin(a, b)
        ok = np.isfinite(top) & np.isfinite(foot)
        out.append({"osm": f"way/{el['id']}", "kind": kind, "name": tg.get("name", ""), "length_m": round(L, 1),
                    "en": [[round(x, 2), round(y, 2)] for x, y in en],
                    "top_m": [round(float(v), 2) if np.isfinite(v) else None for v in top[::5]],
                    "foot_m": [round(float(v), 2) if np.isfinite(v) else None for v in foot[::5]],
                    "drop_m": round(float(np.median(top[ok] - foot[ok])), 2) if ok.any() else None})
    return out


def build(ctx):
    d = np.load(ctx.dep("fetch_lidar") / "lidar.npz")
    e0, n0, step = float(d["e0"]), float(d["n0"]), float(d["step"])
    mnt, holes_mnt = fill_holes(d["mnt"].astype(np.float32))
    mns, holes_mns = fill_holes(d["mns"].astype(np.float32))
    tr = json.loads((ctx.dep("fetch_osm_transport") / "transport.json").read_text())
    sq = squares(tr)
    mnt, pits, pit_cells = fill_pits(mnt, e0, n0, step, sq, ctx.params["terrain"]["square_pits"])
    from v2.data.scene.buildings import bases
    survey = mnt
    mnt, freed = free_buildings(mnt, e0, n0, step, bases(ctx.area, ctx.params["buildings"], ctx.log), way_lines(tr),
                                ctx.params["terrain"]["free_buildings"], keep=sq + galleries(json.loads(CASEMATES.read_text())),
                                roads=way_lines(tr, "carriageway"), through=way_lines(tr, "through"), roof=mns)
    freed["carriageway_cells_lowered"] = lowered_under(survey, mnt, e0, n0, step, way_lines(tr, "carriageway"))
    s, cls = classify(mnt, step, ctx.params["terrain"])
    np.savez_compressed(ctx.out / "terrain.npz", mnt=mnt, mns=mns, slope=s.astype(np.float16), cls=cls,
                        e0=e0, n0=n0, step=step)
    ground = json.loads((ctx.dep("fetch_osm_ground") / "ground.json").read_text())
    walls = wall_features(ground, Grid(mnt, e0, n0, step), ctx.params["terrain"])
    ctx.write_json("walls.json", {"walls": walls})
    cell = step * step
    return {"shape": list(mnt.shape), "step_m": step, "z_range": [float(mnt.min()), float(mnt.max())],
            "holes_filled": {"mnt": holes_mnt, "mns": holes_mns}, "squares": len(sq), "square_pits_filled": pits,
            "square_pit_cells": pit_cells, "free_buildings": freed, "steep_m2": float((cls == 1).sum() * cell),
            "cliff_m2": float((cls == 2).sum() * cell), "walls": len(walls),
            "walls_km": round(sum(w["length_m"] for w in walls) / 1000, 2)}
