"""Scene: a wall's own frame and its eave (facades rule 1; specs: v2/docs/specs/fronts.md). Alone in its file: the slow look at
every wall's photo stands on it, and must not run again for a change of the facade rules."""
from __future__ import annotations

import numpy as np
import shapely
from shapely.geometry import LineString, Polygon


def outward(c, n, u, half, footprint):
    """+1 if n points out of the building at a wall (middle c, half its length along u), -1 if into it, 0 if its
    footprint does not tell (both sides of the wall inside it, or neither): three places along the wall vote."""
    m = c + np.outer(np.array([-0.5, 0.0, 0.5]) * half, u)
    a, b = (shapely.contains_xy(footprint, m[:, 0] + k * n[0], m[:, 1] + k * n[1]) for k in (0.4, -0.4))
    return int(np.sign((b & ~a).sum() - (a & ~b).sum()))


def turned(ring, centre, footprint):
    """Whether the footprint turns this wall round: it points towards the building's middle, and out of it all the same."""
    a, b = wall_frame(ring, centre), wall_frame(ring, centre, footprint)
    return a is not None and float(a[2] @ b[2]) < 0


def wall_frame(ring, centre, footprint=None):
    """(origin, u axis, normal, (u, v) polygon, length, z0) of a 3D wall ring, its normal pointing out of the building:
    to the side outside its `footprint`; where that does not tell (or none is given), away from `centre`. The middle
    alone was wrong for every wing and inner corner: until 24 Dec 2026, 773 of the test area's walls had their windows
    drawn inside the house."""
    p = np.asarray(ring, float)
    if len(p) < 4:
        return None
    xy = p[:, :2]
    # the wall's horizontal direction: the longest horizontal extent of its points
    c = xy.mean(axis=0)
    _, _, vt = np.linalg.svd(xy - c, full_matrices=False)
    u = vt[0]
    if np.linalg.norm(u) < 1e-9:
        return None
    nrm = np.array([u[1], -u[0]])
    if np.dot(c - centre, nrm) < 0:
        nrm = -nrm
    if footprint is not None and outward((xy.min(0) + xy.max(0)) / 2, nrm, u, np.ptp((xy - c) @ u) / 2, footprint) < 0:
        nrm = -nrm
    # u runs so that the normal is to its right (u x n = +z): looking at the wall from outside, u goes left to right
    if u[0] * nrm[1] - u[1] * nrm[0] > 0:
        u = -u
    s = (xy - c) @ u
    o = c + u * s.min()
    us = (xy - o) @ u
    z0 = float(p[:, 2].min())
    vs = p[:, 2] - z0
    flat = float(np.abs((xy - o) @ nrm).max())          # how far the wall's points are from its plane
    return o, u, nrm, Polygon(np.column_stack((us, vs))), float(us.max()), z0, flat


def eave_height(poly: Polygon, L: float) -> float:
    """Lowest top of the outline along the wall (a gable rises above it, so it is the eave)."""
    tops = []
    for f in np.linspace(0.02, 0.98, 25):
        line = LineString([(f * L, -1), (f * L, 1e4)])
        x = poly.intersection(line)
        if not x.is_empty:
            tops.append(x.bounds[3])
    return min(tops) if tops else 0.0
