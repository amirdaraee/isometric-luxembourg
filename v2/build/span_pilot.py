"""Private covered footbridge geometry trial. See specs/layer-05-buildings.md."""
from itertools import combinations

import numpy as np

from v2.layers.common import CLASS
from v2.layers.geometry import Mesh, box
from v2.layers.render import Renderer


def paired(rows):
    for left, right in combinations(rows, 2):
        if left["building"] != right["building"] or min(left["span_m"], right["span_m"]) < 25:
            continue
        if abs(left["level_m"] - right["level_m"]) > .1 or not set(left["paths"]).intersection(right["paths"]):
            continue
        a, b = np.array([left["a"], left["b"]])
        c, d = np.array([right["a"], right["b"]])
        if (b-a) @ (d-c) < 0:
            c, d = d, c
        u = (b-a)/np.linalg.norm(b-a)
        if max(abs((c-a)@u), abs((d-b)@u)) > .2 or np.linalg.norm((c-a)-(d-b)) > .2:
            continue
        if 2 <= np.linalg.norm(c-a) <= 6:
            yield left, right, np.array([a, b, c, d])


def span_shell(shell, bi, corners, level, pitch):
    """Remove only the matching side faces. Keep the surveyed roof and both end structures."""
    a, b, c, d = corners
    length, width = np.linalg.norm(b-a), np.linalg.norm(c-a)
    u = (b-a)/length
    v = np.array([-u[1], u[0]])
    xy = shell["V"][shell["T"], :2]
    remove = np.zeros(len(xy), bool)
    for start in [a, c]:
        delta = xy - start
        along = delta @ u
        on = ((np.abs(delta @ v).max(1) < .035) & (along.min(1) >= -.05) &
              (along.max(1) <= length+.05) & (shell["obj"] == bi) & (shell["kind"] == 2))
        if not on.any():
            raise ValueError("Unmatched surveyed span")
        remove |= on
    mesh = Mesh()
    style = CLASS["part"], bi, "buildings.roof_slate"
    box(mesh, corners.mean(0), u, width, length, level-.65, level-.05, *style)
    n = round(length/pitch)
    for start in [a, c]:
        for z, h in [(level, .93), (level+3.26, .44)]:
            box(mesh, start + .5*length*u, u, .18, length, z-.05, z+h, *style)
        for j in range(n+1):
            box(mesh, start + j*length/n*u, u, .19, .13, level+.9, level+3.3, *style)
        for j in range(n):
            lo = start + length*j/n*u
            hi = lo + length/n*u
            if j % 2:
                lo, hi = hi, lo
            for offset in (-.07, .07):
                p, q = lo+offset*v, hi+offset*v
                mesh.quad([*p, level+.85], [*q, level+3.16], [*q, level+3.4], [*p, level+1.09], *style)
    m = mesh.done()
    result = dict(shell)
    result["V"] = np.vstack((shell["V"], m["V"]))
    result["T"] = np.vstack((shell["T"][~remove], m["T"]+len(shell["V"])))
    m["kind"] = np.full(len(m["T"]), 3, dtype=shell["kind"].dtype)
    m["group"] += shell["group"].max()+1
    for key in ("group", "obj", "cls", "kind", "col"):
        result[key] = np.concatenate((shell[key][~remove], m[key]))
    return result, int((~remove).sum())


class SpanTrial(Renderer):
    def _shade_buildings_a(self, mi, ti, P, nrm, base, px, py, cls, obj):
        rgb, material = super()._shade_buildings_a(mi, ti, P, nrm, base, px, py, cls, obj)
        steel = (mi == 0) & (ti >= self.first)
        rgb[steel] = [135, 152, 166]
        rgb[steel & (P[:, 2] < self.level)] = [81, 92, 113]
        rgb[steel & (P[:, 2] > self.level + 3.2)] = [191, 199, 205]
        return rgb, material


def pilot(scene, pair, pitch):
    left, right, corners = pair
    r = SpanTrial(scene, art="a")
    bi = next(i for i, b in enumerate(scene.buildings) if b["id"] == left["building"])
    r.level = left["level_m"]
    r.building_shell, r.first = span_shell(r.building_shell, bi, corners, r.level, pitch)
    for wall in r.art_a.walls:
        if wall["building"] == left["building"] and wall["wall"] in (left["wall"], right["wall"]):
            wall["drawn"] = []
    return r


def covered_edges(pair):
    """Only edges shared by the two walls of an independently verified covered span."""
    left, right, _ = pair
    return set(left["paths"]) & set(right["paths"])


def span_structures(renderer, pair, eligible):
    """Retain the road surface and leave the truss, floor and rails to the span model."""
    from v2.layers.geometry import structures_mesh

    excluded = covered_edges(pair)
    return structures_mesh(renderer.scene, masks=renderer.deck_masks, terrain=renderer.hf.sample,
                           dense=renderer.dense_edges, on_face=renderer.near_rock,
                           edge_ok=lambda edge: edge["id"] not in excluded and eligible(edge))
