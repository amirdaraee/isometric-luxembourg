"""The landmark cutaways for a camera that goes round (spec: v2/docs/specs/three-viewer.md rule 8)."""
from __future__ import annotations

from contextlib import contextmanager

import numpy as np

from v2.layers.common import cam, pal, project
from v2.three.allsides import all_sides
from v2.three.bake import CUT, ONE_SIDED, charts_of, fill, places
from v2.three.world import FaceOn, L, Pieces, _normals, add_chart, colour_of, draw_building


@contextmanager
def wound():
    """The cut and inside faces' triangles wound so that their normal is the side they are seen from."""
    from v2.layers import cutaways
    was = cutaways.Faces.add

    def add(self, tris, kind, normal, group=None):
        t = np.asarray(tris, float).reshape(-1, 3, 3).copy()
        if len(t):
            back = np.cross(t[:, 1] - t[:, 0], t[:, 2] - t[:, 0]) @ np.asarray(normal, float) < 0
            t[back] = t[back][:, ::-1]
        return was(self, t, kind, normal, group)
    cutaways.Faces.add = add
    try:
        yield
    finally:
        cutaways.Faces.add = was


def outward(V, T, solids, obj, roofs=None):
    """Each triangle's normal turned out of its building, and whether that could be told."""
    n, _ = _normals(V[T])
    cen = V[T].mean(1)
    told = np.zeros(len(T), bool)
    for bi, S in solids.items():
        m = np.flatnonzero(obj == bi)
        if not len(m):
            continue
        a, b = cen[m] + 0.3 * n[m], cen[m] - 0.3 * n[m]
        ia, ib = S.inside(a[:, 0], a[:, 1], a[:, 2]), S.inside(b[:, 0], b[:, 1], b[:, 2])
        n[m[ia & ~ib]] *= -1
        told[m] = ia != ib
    if roofs is not None:
        n[roofs & (n[:, 2] < 0)] *= -1
        told |= roofs & (np.abs(n[:, 2]) > 0.05)
    return n, told


def solids_of(C, name):
    from v2.layers.cutaways import Solid, footprint
    shell = C.R.building_meshes[0]
    out = {}
    for bid in C.cuts["landmarks"][name]["buildings"]:
        bi = C.bidx[bid]
        info = C.scene.buildings[bi]
        rows = (shell["obj"] == bi) & (shell["kind"] == 1)
        out[bi] = Solid(footprint(info), shell["V"][shell["T"][rows]], info["ground_z"])
    return out


class Painting:
    """A landmark's painted interior, made for the first camera, laid on what that camera saw."""

    def __init__(self, scene, name):
        from v2.layers.cutaways import Cutaways, Frame
        C = Cutaways(scene)
        p = C.painting(name)
        self.on = p is not None
        if not self.on:
            return
        x, y, w, _ = p["frame_px"]
        k = round(p["meta"].get("mpp", cam()["map_mpp"]) / cam()["mpp"])
        self.x, self.y, self.size = x * k, y * k, w * k
        c = C.cut(name, Frame(self.x, self.y, self.size))
        self.rgb, self.depth, self.painted = c["rgb"], c["depth"], c["painted"]

    def lay(self, P, rgb):
        if not self.on or not len(P):
            return rgb
        px, py, d = project(P[:, 0], P[:, 1], P[:, 2])
        j, i = np.floor(px).astype(int) - self.x, np.floor(py).astype(int) - self.y
        ok = (i >= 0) & (j >= 0) & (i < self.size) & (j < self.size)
        i, j = np.where(ok, i, 0), np.where(ok, j, 0)
        ok &= self.painted[i, j] & (np.abs(self.depth[i, j] - d) < 0.3)
        rgb[ok] = self.rgb[i[ok], j[ok]]
        return rgb


def build(scene, R, paints, log=print):
    """{landmark: (its record for the index, its Pieces)} of the landmarks that stand in the area."""
    from v2.layers import interiors as I
    from v2.layers.cutaways import CUT_CLASS, KIND, Cutaways
    out = {}
    with all_sides(), wound():
        C = Cutaways(scene)
        C.R = R
        miss = C.missing()
        names = [n for n in C.cuts["landmarks"] if n not in miss]
        models = {n: C.model(n) for n in names}
        solids = {n: solids_of(C, n) for n in names}
    kind_of = {c: KIND[k] for k, c in CUT_CLASS.items()}
    for name in names:
        m, S, lm = models[name], solids[name], C.cuts["landmarks"][name]
        pieces, painting = Pieces(), Painting(scene, name)
        box = R.building_shell["V"][R.building_shell["T"][np.isin(R.building_shell["obj"], m["own"])]].reshape(-1, 3)
        block = (box.min(0) + box.max(0))[:2] / 2
        with FaceOn():
            for mi, M in enumerate((m["shell"], m["openings"])):
                if M is None or not len(M["T"]):
                    continue
                kinds = R.building_meshes[0]["kind"][M["parent"]] if mi == 0 else np.zeros(len(M["T"]), int)
                n, told = outward(M["V"], M["T"], S, M["obj"], kinds == 1 if mi == 0 else None)
                flags = CUT | np.where(told, ONE_SIDED, 0)
                for b in np.unique(M["obj"]):
                    draw_building(paints, M, mi, np.flatnonzero(M["obj"] == b), M["parent"], flags, pieces, block, nrm=n, k=KIND["outside"])
        for M, windows in ((m["faces"], True), (m.get("furniture"), False)):
            if M is None or not len(M["T"]):
                continue
            V, T = M["V"], M["T"]
            n, _ = _normals(V[T])
            col = np.array([colour_of(c) for c in M["col_keys"]])[M["col"]].astype(float)
            fold = np.unique(np.column_stack([M["group"], M["col"], np.round(n * 50)]), axis=0, return_inverse=True)[1].ravel()
            for c in charts_of(V, T, fold):
                fill(c)
                P = places(c)
                rgb = col[c.tri]
                if m.get("rooms") is not None:
                    rgb = I.shade_inside(P, n[c.tri], rgb.copy(), M["cls"][c.tri], m["rooms"], lambda k: pal("cutaway", k), CUT_CLASS, windows)
                c.rgb = np.clip(np.round(painting.lay(P, rgb.copy())), 0, 255)
                cls = M["cls"][c.rows]
                meta = np.column_stack([np.full(len(cls), L["buildings"]), [kind_of.get(int(k), KIND["other"]) for k in cls], cls,
                                        np.full(len(cls), CUT | ONE_SIDED)])
                add_chart(pieces, V, T, c, n[c.rows], meta, np.zeros(len(cls)), M["obj"][c.rows], block=block)
        out[name] = ({"name": lm["name"], "slug": lm["slug"], "replaces": lm["buildings"], "replaces_index": [int(b) for b in m["own"]],
                      "planes": lm["planes"], "floor_z": lm["floor_z"], "bbox_px": [int(v) // 2 for v in m["bbox_px"]] if cam()["detail"] == 2 else m["bbox_px"],
                      "levels": 0, "tiles": {}, "interior": "painted" if painting.on else "drawn"}, pieces)
        log(f"cutaway {name}")
    index = {"files": [], "k": KIND, "classes": CUT_CLASS,
             "opening_k": [KIND[k] for k in ("cut", "inside_wall", "inside_roof", "floor", "slab", "furniture")]}
    return index, out
