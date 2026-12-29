"""Private material pilot on the original building geometry (specs/layer-05-buildings.md)."""

import numpy as np

from v2.layers.common import CLASS
from v2.layers.render import Renderer


class ArchitecturePilot(Renderer):
    """Classify surfaces in model space before V2 draws outlines and resolves depth."""

    profiles = {}

    def _shade_buildings_a(self, mi, ti, P, nrm, base, px, py, cls, obj):
        rgb, material = super()._shade_buildings_a(mi, ti, P, nrm, base, px, py, cls, obj)
        for bi, spec in self.profiles.items():
            mask = (obj == bi) & (mi == 0)
            if not mask.any():
                continue
            building = self.scene.buildings[bi]
            points = P[mask]
            xy = points[:, :2] - building["centre"]
            z = points[:, 2] - building["ground_z"]
            normals = nrm[mask]
            vertical = np.abs(normals[:, 2]) < 0.45
            u = xy[:, 0] * normals[:, 1] - xy[:, 1] * normals[:, 0]
            c = rgb[mask].astype(float)
            kind = material[mask].copy()
            treatment(c, kind, u, z, xy, vertical, spec)
            if spec["style"] == "colonnade":
                column = (ti[mask] >= self.column_start) & (ti[mask] < self.column_end)
                c[column] = [232, 232, 225]
                kind[column] = CLASS["trim"]
            rgb[mask], material[mask] = np.clip(c, 0, 255), kind
        return rgb, material


def treatment(c, kind, u, z, xy, vertical, spec):
    roof = ~vertical
    x, y = xy.T
    style = spec["style"]
    if style == "colonnade":
        c[vertical] = [54, 72, 90]
        kind[vertical] = CLASS["window"]
        c[roof] = [199, 205, 211]
        cap = roof & (z > spec["cap"])
        along = (x + 3.6) * 0.31 + (y - 1) * 0.951
        across = (x + 3.6) * 0.951 - (y - 1) * 0.31
        radial = np.hypot(across, np.maximum(0, abs(along) - 14))
        roof_grid = (along % 1.65 < 0.115) | (across % 1.65 < 0.115)
        cap &= radial < 20.25
        c[cap] = [106, 129, 143]
        c[cap & (radial < 15.5)] = [67, 82, 105]
        c[cap & roof_grid] += 23
        c[cap & (abs(radial - 15.5) < 0.24)] = [191, 199, 205]
        c[vertical & (z > 24.7)] = [210, 216, 222]
        c[roof & (z < 8)] = [231, 233, 232]
        return
    podium = z <= spec.get("podium", -100)
    col = u / spec["pitch"]
    row = (z - spec.get("offset", 0)) / spec["floor"]
    a = np.abs((col + 0.5) % 1 - 0.5)
    b = np.abs((row + 0.5) % 1 - 0.5)
    pane = np.floor(col) * 17 + np.floor(row) * 31
    tint = 6 * np.sin(pane) + 4 * np.cos(np.floor(col) * 1.3) + 6 * np.cos(np.floor(row) * 0.68)
    c[vertical] = np.asarray(spec["glass"]) + tint[vertical, None]
    kind[vertical] = CLASS["window"]
    band = vertical & (b < 0.105)
    c[band] *= 0.79
    kind[band] = CLASS["building"]
    frame = vertical & ((a < 0.053) | (b < 0.023))
    c[frame] = spec["frame"]
    kind[frame] = CLASS["trim"]
    if style == "curtain":
        lobby = vertical & (z < 5)
        c[lobby] *= 0.64
    if style == "strip":
        c[vertical & (b < 0.064)] = [222, 225, 228]
    if style == "conference":
        lower = vertical & podium
        c[lower] = [99, 123, 137]
        c[lower & ((a < 0.07) | (b < 0.03))] = [182, 191, 197]
        stone = lower & ((z < 6) | (z > spec["podium"] - 1.6))
        c[stone] = [205, 201, 188]
        kind[stone] = CLASS["building"]
        low_roof = roof & podium
        c[low_roof] = [163, 156, 142]
        c[low_roof & ((x % 4 < 0.09) | (y % 4 < 0.09))] = [149, 142, 131]
        # Long axis of the podium from its survey. Raised glazing and roof vents.
        along = 0.5 * x + 0.8660254 * y
        across = 0.8660254 * x - 0.5 * y
        skylight = low_roof & (along > 69) & (along < 150) & (abs(across + 11.6) < 12)
        c[skylight] = [112, 134, 153]
        c[skylight & (along % 4.7 < 0.55)] = [211, 210, 203]
        c[low_roof & (z < 21)] = [202, 202, 194]
        c[low_roof & (z < 17)] = [173, 174, 177]
    c[roof & ~podium] = [155, 162, 170]


def pilot_renderer(scene, renderer_type=ArchitecturePilot, omit=frozenset()):
    """Only call with a new scene for the pilot. Leave the input files unchanged."""
    import json
    from v2.config import REPO

    config = json.loads((REPO / "v2/data/structures/architecture_pilot.json").read_text())
    chosen = config["buildings"]
    renderer = renderer_type(scene, art="a", omit=omit)
    renderer.profiles = {
        i: config["profiles"][chosen[b["id"]]] for i, b in enumerate(scene.buildings) if b["id"] in chosen
    }
    add_columns(renderer)
    for wall in renderer.art_a.walls:
        if wall["building"] in chosen:
            retain_entrances(wall)
    return renderer


def columns(building, spec):
    """Fit staggered column rings to the upper envelope of the surveyed outer walls."""
    from shapely.geometry import MultiPoint
    from shapely.geometry.polygon import orient
    from scipy.spatial import cKDTree

    walls = [np.asarray(w["ring"]) for w in building["walls"]]
    points = np.vstack([w for w in walls if np.ptp(w[:, 2]) > 14])
    upper = points[points[:, 2] > building["ground_z"] + 19]
    hull = orient(MultiPoint(upper[:, :2]).convex_hull)
    boundary = hull.exterior
    lookup = cKDTree(upper[:, :2])
    verts, tris = [], []
    sides = 10
    angle = np.arange(sides) * (2 * np.pi / sides)
    circle = np.column_stack([np.cos(angle), np.sin(angle)]) * spec["diameter"] / 2
    for row, count in enumerate(spec["rows"]):
        for i in range(count):
            dist = ((i + row * 0.32) % count) * boundary.length / count
            pos = np.array(boundary.interpolate(dist).coords[0])
            tangent = np.array(boundary.interpolate((dist + 0.1) % boundary.length).coords[0]) - pos
            normal = np.array([tangent[1], -tangent[0]]) / np.linalg.norm(tangent)
            xy = pos + (0.2 + row * 0.43) * normal
            dif, indices = lookup.query(pos, k=3)
            top = np.average(upper[indices, 2], weights=1 / np.maximum(dif, 0.05))
            start = len(verts)
            for z in [building["ground_z"] + 0.88, top]:
                verts.extend(np.column_stack([xy + circle, np.full(sides, z)]))
            for j in range(sides):
                a, b = start + j, start + (j + 1) % sides
                tris.extend([[a, b, b + sides], [a, b + sides, a + sides]])
            for j in range(1, sides - 1):
                tris.append([start + sides, start + sides + j, start + sides + j + 1])
    return np.array(verts), np.array(tris)


def add_columns(renderer):
    original = renderer.building_shell
    shell = dict(original)
    renderer.column_start = len(shell["T"])
    for i, spec in renderer.profiles.items():
        if spec["style"] != "colonnade":
            continue
        v, t = columns(renderer.scene.buildings[i], spec)
        shell["T"] = np.vstack((shell["T"], t + len(shell["V"])))
        shell["V"] = np.vstack((shell["V"], v))
        for key, value in dict(
            obj=i, cls=CLASS["part"], kind=3, col=0, group=int(shell["group"].max()) + 1
        ).items():
            shell[key] = np.concatenate((shell[key], np.full(len(t), value, dtype=shell[key].dtype)))
        renderer.column_end = len(shell["T"])
        v, t = canopy(renderer.scene.buildings[i], v)
        shell["T"] = np.vstack((shell["T"], t + len(shell["V"])))
        shell["V"] = np.vstack((shell["V"], v))
        for key, value in dict(
            obj=i, cls=CLASS["roof"], kind=1, col=0, group=int(shell["group"].max()) + 1
        ).items():
            shell[key] = np.concatenate((shell[key], np.full(len(t), value, dtype=shell[key].dtype)))
    renderer.building_shell = shell


def canopy(building, posts):
    """Continuous curved canopy and inset roof light aligned to the outer column ring."""
    from shapely.geometry import MultiPoint, LineString
    from scipy.spatial import cKDTree

    top = posts[10::20]
    tree = cKDTree(top[:, :2])
    outer = MultiPoint(top[:, :2]).convex_hull.buffer(0.38).exterior
    origin = np.asarray(building["centre"]) + [-3.6, 1.0]
    centre_line = np.array([0.31, 0.951]) * 14
    glass = LineString([origin - centre_line, origin + centre_line]).buffer(20.25, quad_segs=60).exterior
    n = 360
    rings = [[] for _ in range(5)]
    for angle in np.linspace(0, 2 * np.pi, n, endpoint=False):
        ray = LineString([origin, origin + 140 * np.array([np.cos(angle), np.sin(angle)])])
        a = np.array(outer.intersection(ray).coords[0])
        b = np.array(glass.intersection(ray).coords[0])
        h = top[tree.query(a, 4)[1], 2].mean()
        peak = building["ridge_z"] + 0.15
        for ring, pt, z in zip(rings, (a, a, b, b, b), (h - 0.48, h + 0.11, peak + 0.65, peak + 0.22, peak)):
            ring.append([*pt, z])
    verts = np.array(sum(rings, []) + [[*origin, peak]])
    tris = []
    for i in range(n):
        j = (i + 1) % n
        for k in range(4):
            a, b = k * n + i, k * n + j
            tris.extend([[a, b, a + n], [b, b + n, a + n]])
        tris.append([4 * n + i, 4 * n + j, 5 * n])
    return verts, np.array(tris)


def retain_entrances(wall):
    """Keep the original door, gate and shop locations, including their provenance."""
    if "drawn" in wall:
        wall["drawn"] = [d for d in wall["drawn"] if d["kind"] in ("door", "gate", "shop")]
    else:
        wall["windows"] = []


def glazing_rectangles(wall, building, spec):
    """Interior of complete glass panes in the wall frame, clear of trim and entrances."""
    from shapely.geometry import Polygon, box

    if wall.get("party") or wall.get("no_windows") or spec["style"] == "colonnade":
        return []
    poly = Polygon(wall["outline"])
    if not poly.is_valid or poly.is_empty:
        return []
    for r in wall["doors"] + wall["shopfronts"]:
        poly = poly.difference(box(*r[:4]).buffer(.18))
    a, b = np.array(wall["base"], float)
    tangent = np.array([wall["normal"][1], -wall["normal"][0]])
    scale = ((b - a)[:2] @ tangent) / wall["length"]
    if abs(scale) < .99:
        return []
    u = (a[:2] - building["centre"]) @ tangent
    pitch, floor = spec["pitch"], spec["floor"]
    h = a[2] - building["ground_z"]
    offset = spec.get("offset", 0)
    left, right = sorted((u, u + scale * wall["length"]))
    panes = []
    for j in range(int(np.floor((h - offset)/floor)), int(np.ceil((h + poly.bounds[3] - offset)/floor))):
        low, high = (j + .13)*floor + offset, (j + .87)*floor + offset
        if spec["style"] == "conference" and (low < 6 or
                (low < spec["podium"] and high > spec["podium"] - 1.6)):
            continue
        for i in range(int(np.floor(left/pitch)), int(np.ceil(right/pitch))):
            x0, x1 = sorted(((i + q)*pitch - u)/scale for q in (.09, .91))
            rect = [x0, low - h, x1, high - h]
            if poly.covers(box(*rect)):
                panes.append(rect)
    return panes


def oriented_glazing(wall, ring):
    """An upper storey may sit entirely inside the podium footprint on both sides."""
    if ring is None:
        return wall
    points = np.asarray(ring, float)
    points = points - points[0]
    normal = np.cross(points, np.roll(points, -1, axis=0)).sum(axis=0)
    # Use the source surface winding only for a clear reversal on the same plane.
    if normal[:2] @ wall["normal"] < -.999 * np.linalg.norm(normal):
        return dict(wall, normal=[-x for x in wall["normal"]])
    return wall


def pilot_night(renderer):
    """Keep unrelated night seeds in place. Append only panes in the measured glazing grid."""
    from types import SimpleNamespace
    from v2.layers.data import NIGHT_DARK, night_data

    scene = renderer.scene
    original, _ = night_data(renderer)
    old_windows = np.isin(original[:, 6], list(renderer.profiles)) & np.isin(original[:, 7], [0, 4])
    original[old_windows, 7] = NIGHT_DARK
    selected = {scene.buildings[i]["id"]: (scene.buildings[i], spec) for i, spec in renderer.profiles.items()}
    rings = {(key, face["id"]): face["ring"] for key, (b, _) in selected.items() for face in b.get("walls", [])}
    revised = []
    for w in scene.facades["walls"]:
        if w["building"] in selected:
            w = oriented_glazing(w, rings.get((w["building"], w.get("wall"))))
            panes = glazing_rectangles(w, *selected[w["building"]])
            revised.append(dict(w, windows=panes, doors=[], shopfronts=[]))
    view = SimpleNamespace(buildings=scene.buildings, facades={"walls": revised})
    extra, _ = night_data(SimpleNamespace(scene=view))
    shops = {w["building"] for w in scene.facades["walls"] if w["shopfronts"]}
    commercial = [i for i in renderer.profiles if scene.buildings[i]["id"] in shops]
    extra[np.isin(extra[:, 6], commercial), 7] = 4
    return np.concatenate([original, extra])
