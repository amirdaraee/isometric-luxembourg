"""Layer 7 without leaves (spec layer-07-trees.md, "Bare trees"): a broadleaved tree from mid November to the end
of March is its trunk and its boughs (the owner, 1 Dec 2026: "trees in winter and end of automn does not have
leaves"). A conifer keeps its needles and is drawn as ever.

A bare tree fills the size its crown has in leaf: the trunk to the crown's foot, a leader on to the tree's top,
boughs out to the crown's radius, each with its branches. It is a cartoon's tree, few limbs and stout (the owner,
2 Dec 2026, of the first, with thin boughs and twigs: "so ugly"; of eight looks shown, the stout tree in snow):
the trunk is TRUNK of its species' width, four or five boughs, three branches a bough, no twigs, and no limb
thinner than MIN_W, so that its bark shows between its outlines at the map's size. A species with a narrow crown has
steep boughs, one with a hanging crown boughs that droop at their ends. Every length and angle is a hash of the
tree's own key (render.tree_keys), so a tree is the same tree in every build. Also here: the foot every tree has,
in leaf or not, where its trunk meets the ground (the owner: "when trees goes into ground can be better").
"""
from __future__ import annotations

import math

import numpy as np

from v2.layers import detail

GOLDEN = math.pi * (3 - math.sqrt(5))
MIN_W = 0.24                   # the thinnest limb drawn (m): a limb is stout enough to show its bark between its outlines
TRUNK = 1.5                    # a leafless tree's trunk, in its species' trunk widths: a cartoon's tree, few limbs and stout


def _prism(p0, p1, w0, w1, verts, tris):
    """A four-sided limb from p0 (w0 thick) to p1 (w1 thick), closed at its far end, appended to verts and tris."""
    a = p1 - p0
    L = float(np.linalg.norm(a))
    if L < 1e-6:
        return
    a = a / L
    u = np.cross(a, [0.0, 0.0, 1.0])
    if np.linalg.norm(u) < 1e-6:
        u = np.array([1.0, 0.0, 0.0])
    u = u / np.linalg.norm(u)
    v = np.cross(a, u)
    k = len(verts)
    for p, w in ((p0, w0), (p1, w1)):
        for su, sv in ((-1, -1), (1, -1), (1, 1), (-1, 1)):
            verts.append(p + (u * su + v * sv) * (w / 2))
    for i in range(4):
        j = (i + 1) % 4
        tris.append((k + i, k + j, k + 4 + j))
        tris.append((k + i, k + 4 + j, k + 4 + i))
    tris.append((k + 4, k + 5, k + 6))
    tris.append((k + 4, k + 6, k + 7))


def limbs(e, n, base, h, foot_h, r, w, key, steep=0.0, droop=0.0):
    """One leafless tree: (verts (m, 3), tris (k, 3)). e, n, base: its foot; h: its height; foot_h: the height of its
    crown's foot (the bare trunk); r: its crown's radius; w: its trunk's thickness; steep: 0 a spreading crown, 1 a
    column's (boughs go up, not out); droop: > 0 for a weeping crown (bough ends hang)."""
    verts, tris = [], []
    H = detail.ihash(np.full(2048, int(key), np.int64), np.arange(2048))
    hsh = lambda i: float(H[int(i) % 2048])      # noqa: E731
    P0 = np.array([e, n, base])
    top = P0 + np.array([(hsh(1) - 0.5) * 0.06 * h, (hsh(2) - 0.5) * 0.06 * h, h])
    fork = P0 + (top - P0) * (foot_h / h)
    w = w * TRUNK
    _prism(P0, fork, w, w * 0.85, verts, tris)
    _prism(fork, top, w * 0.85, max(w * 0.3, MIN_W), verts, tris)
    nb = 3 + int(hsh(3) * 2) if h < 6 else 4 + int(hsh(3) * 2)
    for b in range(nb):
        t = (b + 0.3 + 0.5 * hsh(10 + b)) / nb                  # where up the crown it leaves the leader
        at = fork + (top - fork) * (0.08 + 0.74 * t)
        az = b * GOLDEN + hsh(30 + b) * 0.9
        el = math.radians(28 + 34 * t + 26 * steep + 10 * (hsh(50 + b) - 0.5))
        Lb = r * (0.95 - 0.5 * t) * (0.8 + 0.3 * hsh(70 + b)) * (1 - 0.45 * steep)
        d = np.array([math.cos(az) * math.cos(el), math.sin(az) * math.cos(el), math.sin(el)])
        el2 = el + math.radians(14) - droop * math.radians(70)
        d2 = np.array([math.cos(az) * math.cos(el2), math.sin(az) * math.cos(el2), math.sin(el2)])
        wb = max(w * (0.62 - 0.24 * t), MIN_W * 1.3)
        mid = at + d * (0.55 * Lb)
        end = mid + d2 * (0.45 * Lb)
        if end[2] > top[2]:
            end[2] = top[2]
        _prism(at, mid, wb, wb * 0.8, verts, tris)
        _prism(mid, end, wb * 0.8, max(wb * 0.5, MIN_W), verts, tris)
        # two branches off each half of a bough, to either side and a little up; on a big tree a twig off each
        for s, (p, q, dd) in enumerate(((at, mid, d), (mid, end, d2))):
            for side in ((-1, 1) if s == 0 else ((-1,) if b % 2 else (1,))):         # two off the first half, one off the second
                i = 100 + b * 8 + s * 2 + (side > 0)
                o = p + (q - p) * (0.45 + 0.4 * hsh(i))
                a2 = az + side * math.radians(38 + 30 * hsh(i + 200))
                e2 = math.atan2(dd[2], math.hypot(dd[0], dd[1])) + math.radians(8 + 14 * hsh(i + 300))
                Ls = Lb * (0.42 - 0.12 * s) * (0.8 + 0.4 * hsh(i + 400))
                ds = np.array([math.cos(a2) * math.cos(e2), math.sin(a2) * math.cos(e2), math.sin(e2)])
                ws = max(wb * 0.55, MIN_W)
                se = o + ds * Ls
                se[2] = min(se[2], top[2])
                _prism(o, se, ws, MIN_W, verts, tris)
    return np.array(verts), np.array(tris, np.int64)


def foot(e, n, base, w, ground):
    """Where a trunk meets the ground: the trunk spreads to its roots (from 0.3 m under the ground, where the ground
    slopes, to 0.55 m up), and stands in a patch of bare earth that follows the ground. ground(e[], n[]) -> z.
    Returns (flare verts, flare tris), (earth verts, earth tris)."""
    fv, ft = [], []
    _prism(np.array([e, n, base - 0.3]), np.array([e, n, base + 0.28]), w * 2.1, w * 1.5, fv, ft)
    _prism(np.array([e, n, base + 0.28]), np.array([e, n, base + 0.6]), w * 1.5, w * 1.02, fv, ft)
    R = max(0.55, w * 2.4)
    ang = np.arange(8) * (math.pi / 4)
    rim = np.column_stack([e + R * np.cos(ang), n + R * np.sin(ang)])
    z = np.asarray(ground(rim[:, 0], rim[:, 1]), float) + 0.04
    ev = [np.array([e, n, base + 0.1])] + [np.array([x, y, zz]) for (x, y), zz in zip(rim, z)]
    et = [(0, 1 + i, 1 + (i + 1) % 8) for i in range(8)]
    return (np.array(fv), np.array(ft, np.int64)), (np.array(ev), np.array(et, np.int64))
