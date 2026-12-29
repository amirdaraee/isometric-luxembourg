"""Private segment-specific frame study, specs/layer-05-buildings.md."""
import numpy as np

from v2.layers.common import CLASS
from v2.layers.render import Renderer


def frame(rgb, kind, u, z, profile):
    """Wall coordinates in metres, with surveyed horizontal breaks in the frame."""
    pitch, floor = profile["pitch"], profile["floor"]
    row = (z - profile["offset"]) / floor
    col = (u - profile["start"]) / pitch
    use = (z >= profile["low"]) & (z <= profile["high"])
    bar = abs((col + .5) % 1 - .5) < profile.get("bar", .117)
    band = abs((row + .5) % 1 - .5) < .102
    recessed = np.zeros_like(use)
    for left, right, bottom, top in profile.get("breaks", []):
        recessed |= (u > left) & (u < right) & (z > bottom) & (z < top)
    glass = use & ~band & (~bar | recessed)
    rgb[use] = [202, 209, 213]
    kind[use] = CLASS["trim"]
    tint = 9*np.sin(np.floor(col)*17 + np.floor(row)*31) + 6*np.cos(np.floor(row)*.6)
    tint += 16 * ((col % 1) + .28 * (row % 1) > .84) - 8
    tint -= 30 * (np.sin(np.floor(col)*23 + np.floor(row)*53) > .94)
    rgb[glass] = np.array(profile.get("glass", [103, 128, 147])) + tint[glass, None]
    rgb[glass & recessed] = [56, 76, 97]
    kind[glass] = CLASS["window"]


class Frames(Renderer):
    def _shade_buildings_a(self, mi, ti, P, nrm, base, px, py, cls, obj):
        rgb, kind = super()._shade_buildings_a(mi, ti, P, nrm, base, px, py, cls, obj)
        for bi, segments in self.segments.items():
            mask = (obj == bi) & (mi == 0) & (np.abs(nrm[:, 2]) < .02)
            if not mask.any():
                continue
            points = P[mask]
            colour, material = rgb[mask].astype(float), kind[mask]
            for a, axis, length, profile in segments:
                delta = points[:, :2] - a[:2]
                u = delta @ axis
                ok = (abs(delta @ [-axis[1], axis[0]]) < .035) & (u >= 0) & (u <= length)
                c, k = colour[ok], material[ok]
                frame(c, k, u[ok], points[ok, 2] - a[2], profile)
                colour[ok], material[ok] = c, k
            rgb[mask], kind[mask] = colour, material
        return rgb, kind


def trial(scene, profiles):
    r = Frames(scene, art="a")
    ids = {b["id"]: i for i, b in enumerate(scene.buildings)}
    r.segments = {}
    seen = set()
    for w in r.art_a.walls:
        key = (w["building"], w["wall"], w["length"])
        if key not in profiles:
            continue
        if key in seen or w.get("party") or w.get("worship") or w.get("surveyed") or "drawn" not in w:
            raise ValueError("Ambiguous or reserved wall")
        seen.add(key)
        spec = profiles[key]
        a, b = np.asarray(w["base"], float)
        axis = (b-a)[:2]
        length = np.linalg.norm(axis)
        r.segments.setdefault(ids[key[0]], []).append((a, axis/length, length, spec))
        w["drawn"] = [d for d in w["drawn"] if d["kind"] not in ("window", "band")
                      or not spec["low"] <= (d["r"][1] + d["r"][3]) / 2 <= spec["high"]]
    if seen != profiles.keys():
        raise ValueError("Unmatched wall")
    return r
