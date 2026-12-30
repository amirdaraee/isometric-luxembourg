"""A piece of a large area's scene, cut out on disk (spec: v2/docs/specs/three-viewer.md rule 12):

    python -m v2.three.piece kirchberg commune 8a1e499b276a 77740 75850 78760 76800 [--graph graph.json]

The city's scene does not fit in a laptop's memory (AGENTS.md). A piece is a scene of its own with the same parts, each
cut to a box in LUREF metres, so that all the drawing code runs on it as it is. It keeps the large area's name, for the
look goes by it, and has an outline of its own. The city's scene is only read.

A building belongs to the piece its middle stands in, so that pieces side by side have each building once."""
from __future__ import annotations

import argparse
import hashlib
import json
import os
import re
import tempfile
import zipfile
from functools import cached_property
from pathlib import Path

import numpy as np
import shapely
from shapely.geometry import box, mapping, shape

from v2.config import v2_data
from v2.layers.common import Scene, project

MARGIN_M = 200.0            # terrain, ways and trees are kept this far round a piece: shadows and joins reach over its edge


class Piece(Scene):
    """A scene with an outline of its own."""

    @cached_property
    def polygon(self):
        return shape(self.index["piece"]["outline"])


def open_scene(folder):
    """The scene in a folder, a piece or a whole one."""
    s = Scene(folder)
    if "piece" not in s.index:
        return s
    s = Piece(folder)
    from v2.layers import geometry as G
    G.scene_area = lambda scene, was=G.scene_area: scene.polygon if isinstance(scene, Piece) else was(scene)
    return s


# ------------------------------------------------------------------------------------------------ cutting
def grid_window(npz, bounds, names):
    """A window of the grids in an npz file, row by row: the whole is never in memory."""
    with np.load(npz) as z:
        e0, n0, step = (float(z[k]) for k in ("e0", "n0", "step"))
    out = {}
    with zipfile.ZipFile(npz) as z:
        for name in names:
            with z.open(name + ".npy") as g:
                version = np.lib.format.read_magic(g)
                (h, w), fortran, dt = getattr(np.lib.format, f"read_array_header_{version[0]}_0")(g)
                if fortran:
                    raise ValueError(f"{name}: not stored row by row")
                j0, i0 = max(int((bounds[0] - e0) / step), 0), max(int((bounds[1] - n0) / step), 0)
                j1, i1 = min(int((bounds[2] - e0) / step) + 1, w), min(int((bounds[3] - n0) / step) + 1, h)
                g.seek(i0 * w * dt.itemsize, 1)
                a = np.empty((i1 - i0, j1 - j0), dt)
                for i in range(len(a)):
                    a[i] = np.frombuffer(g.read(w * dt.itemsize), dt)[j0:j1]
                out[name] = a
    return {**out, "e0": np.float64(e0 + j0 * step), "n0": np.float64(n0 + i0 * step), "step": np.float64(step)}


def cut_mesh(mesh, rows):
    """The triangles of some buildings, which are numbered anew in the order of `rows`."""
    new = np.full(int(mesh["tri_bld"].max()) + 1, -1)
    new[rows] = np.arange(len(rows))
    keep = new[mesh["tri_bld"]] >= 0
    used, tris = np.unique(mesh["tris"][keep], return_inverse=True)
    return {**mesh, "verts": mesh["verts"][used], "tris": tris.reshape(-1, 3).astype(mesh["tris"].dtype), "tri_kind": mesh["tri_kind"][keep],
            "tri_bld": new[mesh["tri_bld"][keep]].astype(mesh["tri_bld"].dtype)}


def cut_graph(graph, near):
    """The ways that come near, whole, with their nodes."""
    edges = [e for e in graph["edges"] if near.intersects(box(*np.min(e["en"], 0), *np.max(e["en"], 0)))]
    ids, ends = {e["id"] for e in edges}, {n for e in edges for n in (e["a"], e["b"])}
    return {**graph, "edges": edges, "nodes": [n for n in graph["nodes"] if n["id"] in ends],
            "portals": [p for p in graph["portals"] if p["edge"] in ids and p.get("at_edge", p["edge"]) in ids]}


def runs_within(runs, ids):
    """Lines of the timetable as the stretches of them that lie on the ways kept."""
    out = []
    for run in runs:
        part = []
        for step in run:
            if step[0] in ids:
                part.append(step)
            elif part:
                out.append(part)
                part = []
        if part:
            out.append(part)
    return out


def places_in(v):
    """Every (E, N) in a record, wherever it stands in it."""
    if isinstance(v, dict):
        if isinstance(v.get("e"), (int, float)) and isinstance(v.get("n"), (int, float)):
            yield v["e"], v["n"]
        for x in v.values():
            yield from places_in(x)
    elif isinstance(v, list):
        if len(v) >= 2 and all(isinstance(x, (int, float)) for x in v[:2]) and v[0] > 40_000 and v[1] > 40_000:
            yield v[0], v[1]
        else:
            for x in v:
                yield from places_in(x)


def touches(rec, area):
    p = np.array(list(places_in(rec)), float)
    return len(p) > 0 and area.intersects(box(*p.min(0), *p.max(0)))


def cut_structures(doc, area, ids):
    """The bridges and supports that come into the area and whose ways are all kept."""
    ways = lambda r: [*(r.get("edges") or []), *(r.get("deck_edges") or [])]                     # noqa: E731
    return {k: [r for r in v if touches(r, area) and all(w in ids for w in ways(r))] if isinstance(v, list) else v for k, v in doc.items()}


def walls_of(source, target, keep):
    """The facades of some buildings, read one wall at a time (the city's file is 324 MB)."""
    import ijson
    doc = {}
    with source.open("rb") as f:
        doc["walls"] = [w for w in ijson.items(f, "walls.item", use_float=True) if w["building"] in keep]
    with source.open("rb") as f:                       # what stands beside the walls: rules and the churches
        depth_key, build = None, None
        for prefix, event, value in ijson.parse(f, use_float=True):
            if prefix == "" and event == "map_key":
                depth_key, build = value, (None if value == "walls" else ijson.ObjectBuilder())
                continue
            if depth_key and build is not None and prefix:
                build.event(event, value)
                if prefix == depth_key and event in ("end_map", "end_array", "string", "number", "boolean", "null"):
                    doc[depth_key], depth_key = build.value, None
    if isinstance(doc.get("worship"), dict):
        doc["worship"] = {k: v for k, v in doc["worship"].items() if k in keep}
    target.write_text(json.dumps(doc))
    return len(doc["walls"])


def _cover_code(cover):
    from v2.data.scene import groundcover
    return Path(groundcover.__file__).read_bytes() if cover else b""


def cover_of(src, bounds):
    """The ground cover read anew from the photo (v2/data/scene/groundcover.py as it is now), over a box: the city's
    front view was drawn with it read anew, not with its scene's own."""
    from types import SimpleNamespace
    from v2.build.building_review import items
    from v2.config import params
    from v2.data.scene import groundcover as gc
    with tempfile.TemporaryDirectory() as tmp:
        tmp = Path(tmp)
        near = box(*bounds).buffer(100)
        b = [{"footprint": x["footprint"]} for x in items(src.part("buildings") / "buildings.json", "buildings.item") if shapely.contains_xy(near, *x["centre"])]
        (tmp / "buildings.json").write_text(json.dumps({"buildings": b}))
        ctx = SimpleNamespace(params=params(), area=None, out=tmp, dep=lambda k: src.part("trees") if k == "scene_trees" else tmp)
        was, gc.area_polygon = gc.area_polygon, lambda area: box(*bounds)
        try:
            gc.build(ctx)
        finally:
            gc.area_polygon = was
        with np.load(tmp / "groundcover.npz") as z:
            return {k: z[k] for k in z.files}


def trimmed(events, area):
    """A release's events, works, monuments and street life, those that stand in an area."""
    at = lambda e, n: bool(shapely.contains_xy(area, e, n))                                     # noqa: E731
    rows = lambda v: [r for r in v if at(r[1], r[2])]                                           # noqa: E731
    here = lambda v: [x for x in v if "e" not in x or at(x["e"], x["n"])]                       # noqa: E731
    out = {**events, "events": []}
    for ev in events["events"]:
        ev = {**ev, "objects": rows(ev["objects"]), "places": here(ev["places"])}
        if ev.get("sparks"):
            ev["sparks"] = {**ev["sparks"], "at": [p for p in ev["sparks"]["at"] if at(p[0], p[1])]}
        if ev["objects"] or (ev.get("sparks") or {}).get("at"):
            out["events"].append(ev)
    if "works" in events:
        out["works"] = {**events["works"], "objects": rows(events["works"]["objects"]), "sites": here(events["works"]["sites"])}
    if "monuments" in events:
        out["monuments"] = {**events["monuments"], "objects": rows(events["monuments"]["objects"]), "list": here(events["monuments"]["list"])}
    if "street" in events:
        out["street"] = {k: rows(v) if k in ("terraces", "awnings", "furniture") else v for k, v in events["street"].items()}
    return out


def cut(name, source, bounds, graph=None, corrections=None, cover=False, log=print):
    """Write the piece and name it in data/v2/<name>/scene/current.json; its folder."""
    from v2.build.building_review import items
    src = Scene(source)
    outline = src.polygon.intersection(box(*bounds))
    area, wide = outline.buffer(1.0), box(*bounds).buffer(MARGIN_M, join_style="mitre")
    graph = Path(graph) if graph else src.part("transport") / "graph.json"
    h = hashlib.sha256(Path(__file__).read_bytes() + json.dumps([src.folder.name, *bounds]).encode() + _cover_code(cover) + hashlib.sha256(graph.read_bytes()).digest()
                       + b"".join(Path(f).read_bytes() for f in corrections or ()))
    out = v2_data() / name / "scene" / h.hexdigest()[:12]
    if (out / "scene.json").exists():
        log("there already:", out)
        return out
    parts = {}

    def part(k):
        parts[k] = {"folder": str(out / k)}
        (out / k).mkdir(parents=True, exist_ok=True)
        return out / k

    b = wide.bounds
    np.savez(part("terrain") / "terrain.npz", **grid_window(src.part("terrain") / "terrain.npz", b, ("mnt", "mns", "slope", "cls")))
    (out / "terrain/walls.json").write_text(json.dumps({"walls": [w for w in src.walls if touches(w, area)]}))
    np.savez(part("groundcover") / "groundcover.npz", **(cover_of(src, b) if cover else grid_window(src.part("groundcover") / "groundcover.npz", b, ("veg", "photo"))))
    log("terrain, ground cover")

    rows, kept = [], []
    for i, x in enumerate(items(src.part("buildings") / "buildings.json", "buildings.item")):
        if shapely.contains_xy(outline, *x["centre"]):
            rows.append(i)
            kept.append(x)
    ids = {x["id"] for x in kept}
    (part("buildings") / "buildings.json").write_text(json.dumps({"buildings": kept}))
    np.savez(out / "buildings/mesh.npz", **cut_mesh(src.mesh, np.array(rows)))
    log(len(kept), "buildings")
    log(walls_of(src.part("facades") / "facades.json", part("facades") / "facades.json", ids), "walls")
    for k, key in (("roofs", "roofs"), ("fronts", "buildings")):
        doc = json.loads((src.part(k) / f"{k}.json").read_text())
        (part(k) / f"{k}.json").write_text(json.dumps({**doc, key: {i: v for i, v in doc[key].items() if i in ids}}))

    t = src.trees
    on = shapely.contains_xy(outline, t["e"], t["n"])
    np.savez(part("trees") / "trees.npz", **{k: v[on] if v.shape[:1] == on.shape else v for k, v in t.items()})
    log(int(on.sum()), "trees")

    g = cut_graph(json.loads(graph.read_text()), wide)
    ways = {e["id"] for e in g["edges"]}
    (part("transport") / "graph.json").write_text(json.dumps(g))
    (part("structures") / "structures.json").write_text(json.dumps(cut_structures(src.structures, area, ways)))
    tr = src.transit
    shapes = [{**s, "runs": r} for s in tr["shapes"] if (r := runs_within(s["runs"], ways))]
    (part("transit") / "transit.json").write_text(json.dumps({**tr, "shapes": shapes, **{k: [w for w in tr[k] if w in ways] for k in ("between_points", "both_ways")}}))
    (part("places") / "places.json").write_text(json.dumps({"places": [p for p in src.places if shapely.contains_xy(area, p["e"], p["n"])]}))
    (part("water") / "water.json").write_text(json.dumps({k: [w for w in v if touches(w, wide)] if isinstance(v, list) else v for k, v in src.water.items()}))
    log(len(ways), "ways", len(shapes), "lines")

    if "photo_paint" in src.index["parts"]:            # the paint is looked for by place: the box says whose photos are read
        z = src.part("photo_paint")
        p = part("photo_paint")
        zs = [x["ground_z"] - 15 for x in kept] + [x["ridge_z"] + 5 for x in kept]
        c = np.array([project(e, n, h) for e in b[::2] for n in b[1::2] for h in (min(zs), max(zs))])
        px = [int(c[:, 0].min()) - 32, int(c[:, 1].min()) - 32, int(c[:, 0].max()) + 32, int(c[:, 1].max()) + 32]
        (p / "spec.json").write_text(json.dumps({**json.loads((z / "spec.json").read_text()), "art_px": px}))
        (p / "paint.json").write_text((z / "paint.json").read_text())
        if not (p / "tiles").exists():
            os.symlink(z / "tiles", p / "tiles")
    if corrections:                                    # the walls measured for the front view (fixes.py)
        walls, resolve = (json.loads(Path(f).read_text()) for f in corrections)
        (out / "corrections.json").write_text(json.dumps({"walls": [w for w in walls if w["key"][0] in ids], "resolve": [i for i in resolve if i in ids]}))
    x = {**src.index, "area_km2": round(outline.area / 1e6, 3), "bounds_en": list(outline.bounds), "parts": parts,
         "piece": {"name": name, "of": src.folder.name, "bounds": list(bounds), "outline": mapping(outline), "graph": str(graph)}}
    (out / "scene.json").write_text(json.dumps(x))
    (out.parent / "current.json").write_text(json.dumps({"folder": out.name}))
    return out


def inside(out, f):
    """The place of a release's info file, which its info.json names: never outside the info folder."""
    root, to = (out / "info").resolve(), (out / f).resolve()
    if ".." in Path(f).parts or root not in to.parents:
        raise ValueError(f"info.json names a file outside its folder: {f!r}")
    return to


def release(name, scene, url):
    """What the exporter takes from a release as it is (models, events, the landmarks' boxes), fetched from a running
    viewer of the large area, for the places in the piece: data/v2/<name>/release/<key>/."""
    from urllib.request import urlopen
    get = lambda f: urlopen(f"{url.rstrip('/')}/data/{f}", timeout=60).read()                    # noqa: E731
    files = {f: get(f) for f in ("index.json", "models.json", "models.bin", "events.json", "info.json")}
    sc = open_scene(scene)
    here = {p["slug"] for p in sc.places if p.get("slug")}
    info = {k: v for k, v in json.loads(files["info.json"]).items() if k in here}
    files["info.json"] = json.dumps(info).encode()
    files["events.json"] = json.dumps(trimmed(json.loads(files["events.json"]), sc.polygon)).encode()
    idx = json.loads(files["index.json"])
    idx = {k: v for k, v in idx.items() if k not in ("layers", "polygon_en", "cutaways")} | {"info": {**idx["info"], "landmarks": len(info)}}
    files["index.json"] = json.dumps(idx).encode()
    out = v2_data() / name / "release" / hashlib.sha256(b"".join(files.values())).hexdigest()[:12]
    (out / "info").mkdir(parents=True, exist_ok=True)
    for f, data in files.items():
        (out / f).write_bytes(data)
    text = files["info.json"].decode()
    for f in sorted(set(re.findall(r"info/[\w./-]+", text))):
        to = inside(out, f)
        to.parent.mkdir(parents=True, exist_ok=True)
        to.write_bytes(get(f))
    (out.parent / "current.json").write_text(json.dumps({"folder": out.name}))
    return out


def main(argv=None):
    ap = argparse.ArgumentParser(prog="python -m v2.three.piece", description=__doc__)
    ap.add_argument("name")
    ap.add_argument("area")
    ap.add_argument("scene")
    ap.add_argument("bounds", type=float, nargs=4, help="W S E N in LUREF metres")
    ap.add_argument("--graph", help="ways solved anew, in place of the scene's own")
    ap.add_argument("--release", help="a running viewer of the large area, for its models, events and boxes")
    ap.add_argument("--corrections", nargs=2, metavar=("PROFILES", "IDS"), help="the measured walls, and the buildings whose walls are found face by face")
    ap.add_argument("--cover", action="store_true", help="read the ground cover from the photo anew, not the scene's own")
    a = ap.parse_args(argv)
    got = cut(a.name, v2_data() / a.area / "scene" / a.scene, a.bounds, a.graph, a.corrections, a.cover)
    print(got)
    if a.release:
        print(release(a.name, got, a.release))


if __name__ == "__main__":
    main()
