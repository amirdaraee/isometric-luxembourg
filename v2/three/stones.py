"""Stone, measured walls, tunnel mouths and bridge decks, as triangles (spec: v2/docs/specs/three-viewer.md rule 5)."""
from __future__ import annotations

import numpy as np
import shapely

from v2.config.camera import to_uf
from v2.layers.common import CLASS, VIEW, pal
from v2.layers.render import STYLE_COLOUR, Canvas, colour_of, surface_style
from v2.three.bake import MAT, TEXEL, charts_of, fill, places
from v2.three.world import L, Pieces, _normals, add_chart


def seen_from_first(nrm):
    """A face's normal on the side heading 0 sees: which way a stone pattern runs is taken from it, as in the tiles."""
    return nrm * np.where(nrm @ VIEW > 0, -1.0, 1.0)[:, None]


# ------------------------------------------------------------------------------------------------ stone, walls, portals
def stones(R, out):
    """Structures and measured walls: their stone is drawn by the viewer from its place (ArtA.stone_rgb,
    cliffs.masonry, cliffs.rock), so they carry the place along the face, and no sheet."""
    for M in R.structure_meshes:
        if not len(M["T"]):
            continue
        V, T = M["V"], M["T"]
        n, _ = _normals(V[T])
        seen = seen_from_first(n)
        base = np.array([colour_of(c) for c in M["col_keys"]])[M["col"]]
        h = np.linalg.norm(n[:, :2], axis=1)
        is_ = lambda key: np.abs(base - pal("structures", key)).sum(1) < 1.5                    # noqa: E731
        rail = ((M["cls"] == CLASS["parapet"]) & is_("railing")) | (M["cls"] == CLASS["lift"])
        steel = (base[:, 0] > 1.8 * base[:, 1]) & (base[:, 0] > 1.8 * base[:, 2])
        up = h > 0.7
        mat = np.where(up & rail, MAT["bars"], np.where(up & ~steel, MAT["stone"], np.where(~up & is_("ballast"), MAT["ballast"], 0)))
        uv, cell = along(V, T, seen, 0.9)
        meta = np.column_stack([np.full(len(T), L["structures"]), np.ones(len(T), int), M["cls"], np.zeros(len(T), int)])
        out.put(V, T, base, mat, meta, ext=np.column_stack([M["obj"], cell]), uv=uv, nrm=n)
    M = off_the_rock(R, R.walls_geo)
    if len(M["T"]):
        V, T = M["V"], M["T"]
        n, _ = _normals(V[T])
        natural = np.array([w["kind"] in ("natural=cliff", "man_made=embankment") for w in R.scene.walls], bool)[M["obj"]]
        base = np.array([colour_of(c) for c in M["col_keys"]])[M["col"]]
        face = np.abs(n[:, 2]) < 0.3
        mat = np.where(face, np.where(natural, MAT["rock"], MAT["masonry"]), 0)
        uv, cell = along(V, T, seen_from_first(n), 1.0)
        meta = np.column_stack([np.full(len(T), L["relief"]), np.zeros(len(T), int), M["cls"], np.zeros(len(T), int)])
        out.put(V, T, base, mat, meta, bias=0.4, ext=np.column_stack([M["obj"], cell]), uv=uv, nrm=n)
    M = R.deck_portals
    if len(M["T"]):
        meta = np.column_stack([np.full(len(M["T"]), L["transport"]), np.full(len(M["T"]), 1), M["cls"], np.zeros(len(M["T"]), int)])
        out.put(M["V"], M["T"], pal("ink", "line"), 0, meta, bias=0.1, ext=np.column_stack([M["obj"], np.zeros(len(M["T"]))]))


CUT_M = 0.25                       # a wall that ends on a rock face is cut there this finely


def off_the_rock(R, M):
    """The walls without what stands on a rock face: there the face is the wall (Renderer.relief)."""
    if not len(M["T"]):
        return M
    per = [k for k, v in M.items() if k not in ("V", "T", "col_keys") and isinstance(v, np.ndarray) and len(v) == len(M["T"])]
    tri, row, done = M["V"][M["T"]], np.arange(len(M["T"])), []
    while len(tri):
        P = np.concatenate([tri, (tri + np.roll(tri, 1, 1)) / 2, tri.mean(1, keepdims=True)], 1)       # corners, sides, middle
        on = R.rock_face_en(P[..., 0].ravel(), P[..., 1].ravel())[0].reshape(-1, 7)
        long = np.linalg.norm(tri - np.roll(tri, 1, 1), axis=2).max(1) > CUT_M
        whole = ~on.any(1) & ~(long & (np.linalg.norm(np.ptp(tri[..., :2], 1), axis=1) > 2.0))      # (a long wall may cross a face between them)
        keep = whole | (~long & (on.sum(1) < 4))
        done.append((tri[keep], row[keep]))
        cut = long & ~whole & ~on.all(1) | (long & on.all(1) & (np.linalg.norm(np.ptp(tri[..., :2], 1), axis=1) > 2.0))
        t, row = tri[cut], np.tile(row[cut], 2)
        # halved across the longest side
        k = np.linalg.norm(t - np.roll(t, -1, 1), axis=2).argmax(1)
        i = np.arange(len(t))
        A, B, C = t[i, k], t[i, (k + 1) % 3], t[i, (k + 2) % 3]
        mid = (A + B) / 2
        tri = np.concatenate([np.stack([A, mid, C], 1), np.stack([mid, B, C], 1)])
    tri, row = np.concatenate([d[0] for d in done]), np.concatenate([d[1] for d in done])
    return {**M, **{k: M[k][row] for k in per}, "V": tri.reshape(-1, 3), "T": np.arange(len(tri) * 3).reshape(-1, 3)}


def along(V, T, nrm, stone):
    """Each corner's place along its face, counted from a whole number of stones (the second result, a triangle's)."""
    h = np.maximum(np.linalg.norm(nrm[:, :2], axis=1), 1e-6)
    d = nrm[:, :2] / h[:, None]
    P = V[T]
    a = P[..., 0] * -d[:, None, 1] + P[..., 1] * d[:, None, 0]
    cell = 2 * np.floor(a.min(1) / stone / 2)
    return np.stack([a - cell[:, None] * stone, P[..., 2]], -1), cell


# ------------------------------------------------------------------------------------------------ bridge decks
DECK_PIECE_M = 12.0


def deck_charts(R):
    """The decks' charts by the block they stand in."""
    M = R.decks
    out = {}
    if not len(M["T"]):
        return out
    V, T = M["V"], M["T"]
    cen = V[T].mean(1)
    grid = np.floor(cen[:, :2] / DECK_PIECE_M).astype(np.int64)
    key = np.unique(np.column_stack([M["obj"], grid]), axis=0, return_inverse=True)[1].ravel()
    for c in charts_of(V, T, key, plan=True):
        out.setdefault(Pieces.block(*V[T[c.rows]].reshape(-1, 3).mean(0)[:2]), []).append(c)
    return out


def decks(R, charts, out):
    """The tops of bridges and raised approaches: their picture is the ways' own canvas, straight down."""
    from v2.layers import detail
    M = R.decks
    V, T, c0 = M["V"], M["T"], cam_origin()
    for c in charts:
        inside = shapely.contains_xy(R.scene.polygon, *V[T[c.rows]][..., :2].reshape(-1, 2).T).reshape(-1, 3).any(1)
        if not inside.any():
            continue                                    # (its picture would be empty, and from afar there is no picture)
        c.rows, c.st = c.rows[inside], c.st[inside]
        fill(c)
        P = places(c)
        u, f = to_uf(P[:, 0] - c0[0], P[:, 1] - c0[1])
        cv = Window(u.min(), u.max(), f.min(), f.max())
        rgb, ids, has = R._draw_transport(cv, bridge=True)
        obj = M["obj"][c.tri]
        col = np.array([STYLE_COLOUR[surface_style(R.edges[o])]() for o in obj]).reshape(-1, 3)
        on = cv.sample(has, u, f) > 0
        col[on] = cv.sample(rgb, u[on], f[on])
        asphalt = on & ((cv.sample(ids, u, f) & 255) == CLASS["road"])
        col[asphalt] *= detail.asphalt(P[asphalt, 0], P[asphalt, 1])[:, None]
        c.rgb = np.clip(np.round(col), 0, 255)
        inside = shapely.contains_xy(R.scene.polygon, P[:, 0], P[:, 1])
        n, _ = _normals(V[T[c.rows]])
        meta = np.column_stack([np.full(len(c.rows), L["transport"]), np.full(len(c.rows), 2), np.full(len(c.rows), CLASS["deck"]),
                                np.zeros(len(c.rows), int)])
        add_chart(out, V, T, c, n, meta, np.zeros(len(c.rows)), M["obj"][c.rows], alpha=inside)


def cam_origin():
    from v2.config.camera import camera
    return camera()["origin_en"]


class Window(Canvas):
    """A plan canvas of any size."""

    def __init__(self, u0, u1, f0, f1):
        self.u0, self.f0 = np.floor(u0 / TEXEL) * TEXEL - 1.0, np.floor(f0 / TEXEL) * TEXEL - 1.0
        self.W, self.H = int((u1 - self.u0) / TEXEL) + 16, int((f1 - self.f0) / TEXEL) + 16
        self.oe, self.on = cam_origin()
