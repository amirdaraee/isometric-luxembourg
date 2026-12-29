"""Private per-segment landmark materials and pane layout, specs/layer-05-buildings.md."""
import json
from pathlib import Path

import numpy as np
from PIL import Image

from v2.build.architecture_pilot import ArchitecturePilot
from v2.layers.common import CLASS


def slots(photo, width, height, count, floors, step, cap):
    """Read the occupancy of narrow vertical openings from the owner's model."""
    from scipy.ndimage import gaussian_filter1d

    grey = np.asarray(photo, float).mean(2)
    result = []
    for row in range(floors):
        y = round((cap+(row+.5)*step)*grey.shape[0]/height)
        section = grey[max(0, y-12):y+12]
        if not len(section):
            break
        line = section.mean(0)
        contrast = gaussian_filter1d(line, 10) - gaussian_filter1d(line, 1.6)
        level = [max(v) if np.mean(l > 10) > .85 else 0
                 for l, v in zip(np.array_split(line, count), np.array_split(contrast, count))]
        result.append([bool(x > max(6, np.percentile(level, 53))) for x in level])
    return result


def profile(w, style, pitch, floor, cap, low, photo=None):
    columns = round(w["length"]/pitch)
    rows = int((w["height"]-cap-low)/floor)
    if columns < 1 or rows < 1:
        raise ValueError("No complete bays")
    out = dict(style=style, columns=columns, rows=rows, floor=floor, cap=cap)
    if style == "fins":
        with Image.open(photo) as im:
            out["slots"] = slots(im.convert("RGB"), w["length"], w["height"], columns, rows, floor, cap)
    return out


def measured(root, selection):
    """Use the verified photo number only inside the matching survey directory."""
    profiles = {}
    for key, assignments in selection.items():
        folder = Path(root)/key
        if not (folder/"done").exists():
            raise ValueError("Incomplete survey")
        walls = json.loads((folder/"walls.json").read_text())
        for numbers, *args in assignments:
            for i in numbers:
                w = walls[i]
                match = (key, w["wall"], round(w["length"], 3))
                if w["building"] != key or match in profiles:
                    raise ValueError("Ambiguous wall")
                profiles[match] = profile(w, *args, photo=folder/f"wall{i}.png")
    return profiles


def layout(spec, length, height):
    style = spec["style"]
    w = length / spec["columns"]
    h = spec["floor"]
    top = spec.get("extent", height) - spec["cap"]
    edge, slab = {"fins": (.31, .07), "glass": (.039, .15), "lattice": (.08, .08),
                  "screen": (.18, .046), "arcade": (.065, .065)}[style]
    return w, h, top, spec.get("edge", edge), spec.get("slab", slab)


def panes(wall, spec):
    from shapely.geometry import Polygon, box
    shape = Polygon(wall["outline"])
    if not shape.is_valid:
        raise ValueError("Invalid wall outline")
    for d in wall["doors"] + wall["shopfronts"]:
        shape = shape.difference(box(*d[:4]).buffer(.18))
    w, h, top, edge, slab = layout(spec, wall["length"], wall["height"])
    for j in range(spec["rows"]):
        for i in range(spec["columns"]):
            if any(lo <= (i+.5)/spec["columns"] < hi for lo, hi, _ in spec.get("panels", [])):
                continue
            if "slots" in spec and not spec["slots"][j][i]:
                continue
            rect = [(i+edge+.02)*w, top-(j+1-slab-.02)*h, (i+1-edge-.02)*w, top-(j+slab+.02)*h]
            if shape.covers(box(*rect)):
                yield rect


def shade(u, z, length, height, spec):
    w, h, top, edge, slab = layout(spec, length, height)
    style = spec["style"]
    col, row = u / w, (top-z) / h
    i, j = np.floor(col).astype(int), np.floor(row).astype(int)
    a, b = abs((col+.5) % 1-.5), abs((row+.5) % 1-.5)
    inside = (j >= 0) & (j < spec["rows"]) & (i >= 0) & (i < spec["columns"])
    clear = inside & (a > edge) & (b > slab)
    metal, glass = {
        "fins": ([179, 146, 98], [46, 50, 59]),
        "screen": ([167, 127, 78], [69, 64, 62]),
        "glass": ([42, 50, 69], [79, 99, 125]),
        "lattice": ([196, 198, 198], [77, 95, 116]),
        "arcade": ([102, 80, 68], [54, 60, 74]),
    }[style]
    rgb = np.broadcast_to(np.array(metal, float), (len(u), 3)).copy()
    if style == "fins":
        clear[inside] &= np.asarray(spec["slots"])[j[inside], i[inside]]
        rgb += (13*np.cos(col*4*np.pi) - 25*(a < .05) - 15*(b < .03))[:, None]
        rgb[clear] = glass
    else:
        rgb[clear] = glass
        minor = clear & (abs((col * 4 + .5) % 1 - .5) < .043)
        if style in ("glass", "arcade"):
            rgb[minor] -= 23
            rgb[clear & (abs(b-.42)<.035)] -= 16
        if style == "lattice":
            rgb[clear & (z < height*.54)] += 53
            rgb[clear & (b < .16)] -= 22
        if style == "screen":
            rgb[inside & (a < .055)] += 31
    if "spandrel" in spec:
        rgb[inside & (b <= slab)] = spec["spandrel"]
        rgb[inside & (b < .035)] -= 24
    for lo, hi, colour in spec.get("panels", []):
        panel = inside & ((i+.5)/spec["columns"] >= lo) & ((i+.5)/spec["columns"] < hi)
        rgb[panel] = colour
        rgb[panel & (b < .04)] -= 28
        rgb[panel & (a < .05)] -= 9
        clear[panel] = False
    rgb[clear] += (8*np.cos(17*i[clear]+j[clear]*23) + 10*(a[clear]+b[clear]>.56))[:, None]
    return np.clip(rgb, 0, 255), np.where(clear, CLASS["window"], CLASS["trim"])


class Skyline(ArchitecturePilot):
    def _shade_buildings_a(self, mi, ti, P, nrm, base, px, py, cls, obj):
        rgb, material = super()._shade_buildings_a(mi, ti, P, nrm, base, px, py, cls, obj)
        mask = (mi == 0) & (abs(nrm[:, 2]) < .02) & np.isin(obj, self.targets)
        if mask.any():
            positions = np.flatnonzero(mask)
            walls = self.art_a.tri_wall[ti[positions]]
            for wid in np.unique(walls):
                if wid not in self.segments:
                    continue
                w, spec = self.segments[wid]
                sel = positions[walls == wid]
                a, b = np.asarray(w["base"])
                delta = P[sel] - a
                u = delta[:, :2] @ ((b-a)[:2] / w["length"])
                rgb[sel], material[sel] = shade(u, delta[:, 2], w["length"], w["height"], spec)
        for bid, wall, spec in getattr(self, "canopies", ()):
            roof = np.flatnonzero((mi == 0) & (obj == bid) & (nrm[:, 2] > .1))
            if len(roof):
                use, colours = canopy(P[roof], wall, spec)
                rgb[roof[use]] = colours
        return rgb, material


def configure(renderer, profiles, *, resolve=()):
    ids = {b["id"]: i for i, b in enumerate(renderer.scene.buildings)}
    renderer.targets = sorted({ids[key[0]] for key in profiles})
    renderer.segments = {}
    seen = set()
    for i, w in enumerate(renderer.art_a.walls):
        key = (w["building"], w["wall"], w["length"])
        if key not in profiles:
            continue
        if key in seen or w.get("party") or w.get("surveyed") or w.get("worship") or "drawn" not in w:
            raise ValueError("Ambiguous or reserved wall")
        seen.add(key)
        renderer.segments[i] = w, profiles[key]
        w["drawn"] = [d for d in w["drawn"] if d["kind"] not in ("window", "band")]
    if seen != profiles.keys():
        raise ValueError("Missing selected segment")
    chosen = {i: pair for i, pair in renderer.segments.items() if pair[0]["building"] in resolve}
    renderer.canopies = [(ids[w["building"]], w, spec["canopy"]) for w, spec in chosen.values()
                         if "canopy" in spec]
    if chosen:
        bind_segments(renderer.building_meshes[0], renderer.art_a, chosen, ids)
    return renderer


def bind_segments(mesh, art, segments, ids):
    """Match complete faces in local (along, elevation) space, including stacked walls."""
    from shapely import contains_xy
    from shapely.geometry import Polygon

    assigned = {}
    for wid, (wall, _) in segments.items():
        bid = ids[wall["building"]]
        index = np.flatnonzero((mesh["kind"] == 2) & (mesh["obj"] == bid))
        a, b = np.asarray(wall["base"])
        rel = mesh["V"][mesh["T"][index]] - a
        plane = np.abs(rel[:, :, :2] @ wall["normal"]).max(axis=1)
        centre = rel.mean(axis=1)
        u = centre[:, :2] @ ((b-a)[:2] / wall["length"])
        shape = Polygon(wall["outline"])
        if not shape.is_valid:
            raise ValueError("Invalid measured outline")
        hit = (plane < .06) & contains_xy(shape, u, centre[:, 2])
        for t in index[hit]:
            if t in assigned:
                raise ValueError("Overlapping measured segments")
            assigned[t] = wid
    # Undo stale centroid-only matches outside a measured polygon.
    art.tri_wall[np.isin(art.tri_wall, list(segments))] = -1
    for t, wid in assigned.items():
        art.tri_wall[t] = wid


def canopy(points, wall, spec):
    """Glass barrel with transverse ribs and underlying folded light panels."""
    a, b = np.asarray(wall["base"])
    d = points - a
    u = d[:, :2] @ ((b-a)[:2] / wall["length"])
    v = -d[:, :2] @ wall["normal"]
    width = spec["span"]
    mask = (u >= -.1) & (u <= wall["length"]+.1) & (v >= -.1) & (v <= width+.1)
    mask &= d[:, 2] >= spec["spring"]
    u, v = u[mask], v[mask]
    phase = u / wall["length"] * spec["folds"]
    light = np.abs(v/width - (.2 + .6*np.abs(phase % 1 * 2 - 1))) < .115
    rgb = np.broadcast_to([91., 120., 148.], (len(u), 3)).copy()
    rgb[light] = [190, 207, 213]
    rgb += (14*np.cos(v/width*np.pi*2) + 5*np.sin(np.floor(u/2)*15))[:, None]
    rgb[(u % 2 < .115) | (v % 2 < .105)] -= 30
    rgb[(u % 8 < .18)] = [176, 190, 199]
    return mask, rgb
