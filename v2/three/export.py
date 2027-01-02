"""Build an area's world for the three.js viewer (spec: v2/docs/specs/three-viewer.md):

    python -m v2.three.export square [--scene <key>] [--workers 2]

It reads a finished scene and the area's current release (the models, the events and the landmarks' boxes come from
there as they are) and writes data/v2/<area>/three/<key>/, then names it in three/current.json. No stage is built."""
from __future__ import annotations

import argparse
import hashlib
import json
import os
import subprocess
import time
from pathlib import Path

import numpy as np

from v2.config import params, raw_dir, v1_work, v2_data
from v2.three import allsides, bake, city, crew, cuts, fixes, light_files, plan, planes, stones, trees, world
from v2.three.bake import write_deflated, write_json
from v2.three.piece import open_scene


TONES = ("rock_1", "rock_2", "rock_3", "rock_cleft", "drystone_1", "drystone_2", "drystone_3", "drystone_joint", "masonry_1", "masonry_2",
         "masonry_3", "masonry_joint", "casemate_opening")            # what the viewer draws stone with (shaders.ts uTones)


def newest(area, stage, file):
    got = sorted((v2_data() / area / stage).glob(f"*/{file}"), key=lambda p: p.stat().st_mtime)
    if not got:
        raise SystemExit(f"nothing built of {area}/{stage}: build the scene first (python -m v2.build {area} scene)")
    return got[-1]


def key_of(scene, files, modules=(allsides, bake, city, cuts, fixes, plan, planes, stones, trees, world), more=""):
    """A name for what these make of this scene: from their code, the drawing code, the palette and the files' own keys."""
    import v2
    root = Path(v2.__file__ or v2.__path__[0])
    root = root if root.is_dir() else root.parent
    h = hashlib.sha256((scene.folder.name + more).encode())
    for f in [*(Path(m.__file__) for m in modules), *sorted((root / "layers").glob("*.py")), root / "config" / "palette.json", root / "config" / "params.json"]:
        h.update(f.read_bytes())
    for f in files:
        h.update(str(f.resolve().parent.name).encode())
    return h.hexdigest()[:12]


# ------------------------------------------------------------------------------------------------ parts, each kept
_P = None


def _start(scene, planes_file, own, keep):
    global _P
    from v2.config.camera import camera
    R = fixes.renderer(open_scene(scene))
    P = world.Paints(R, (lambda: world.Surfaces(planes_file, camera()["origin_en"])) if planes_file else None, keep)
    _P = P, own, world.building_blocks(P.shell)


def _block(job):
    folder, b = job
    done = folder / f"b_{b[0]}_{b[1]}.json"
    if not done.exists():
        P, own, blocks = _P
        out = world.Pieces()
        world.buildings(P, blocks[b], out, own)
        got = write_pieces(out, folder, "b")
        done.write_text(json.dumps(got))
    return json.loads(done.read_text())


def building_parts(folder, paints, scene, planes_file, own, workers, log):
    """The buildings, block by block, in `folder` (kept: a block that is there is not made again); their records."""
    from concurrent.futures import ProcessPoolExecutor
    folder.mkdir(parents=True, exist_ok=True)
    jobs = [(folder, b) for b in sorted(world.building_blocks(paints.shell))]
    kept = [folder / f"b_{b[0]}_{b[1]}.json" for _, b in jobs]
    if all(f.exists() for f in kept):
        return [r for f in kept for r in json.loads(f.read_text())]
    global _P
    out, pace = [], crew.Pace("blocks of buildings", len(jobs), leave=0.6)

    def told(results):
        for i, got in enumerate(results, 1):
            out.extend(got)
            if i % 20 == 0:
                left = pace.at(i)
                log(f"blocks of buildings {i} of {len(jobs)}" + (f", {left / 60:.0f} min to go" if left else ""))

    if crew.SHARED:
        paints.rows, paints.normals                          # (made once, before the split)
        _P = paints, own, world.building_blocks(paints.shell)
        told(crew.together(_block, jobs, workers))
        _P = None
    else:
        with ProcessPoolExecutor(max_workers=workers, initializer=_start, initargs=(scene, planes_file, own, folder.parent / f"{folder.name}.npz")) as ex:
            told(ex.map(_block, jobs))
    return out


_D = None


def _deck(b):
    R, charts, folder = _D
    pieces = world.Pieces()
    stones.decks(R, charts[b], pieces)
    return write_pieces(pieces, folder, "d")


def deck_parts(R, folder, workers):
    """The bridges' tops, block by block."""
    global _D
    _D = R, stones.deck_charts(R), folder
    R.scene.polygon
    got = [r for part in crew.together(_deck, sorted(_D[1]), workers) for r in part]
    _D = None
    return got


def halved(a):
    """A sheet at half its size, as bake.quarter."""
    h, w = a.shape[0] // 2, a.shape[1] // 2
    b = a[:h * 2, :w * 2].astype(np.float32).reshape(h, 2, w, 2, 4)
    m = b[..., 3:] / 255
    s = m.sum((1, 3))
    return np.concatenate([np.round((b[..., :3] * m).sum((1, 3)) / np.maximum(s, 1e-6)), np.where(s > 0, 255, 0)], -1).astype(np.uint8)


def _half(f):
    from PIL import Image
    f.with_name(f.stem + "h.webp").write_bytes(bake.webp(halved(np.asarray(Image.open(f).convert("RGBA")))))


def half_sheets(folder, workers):
    """Beside each whole sheet its half (for a view from the middle distance), where it is not there yet."""
    from concurrent.futures import ProcessPoolExecutor
    todo = [f for f in sorted(folder.glob("*.webp")) if f.stem[-1].isdigit() and not f.with_name(f.stem + "h.webp").exists()]
    if todo:
        with ProcessPoolExecutor(max_workers=workers) as ex:
            list(ex.map(_half, todo, chunksize=8))


def holes(renderer, at):
    """The casemates' openings as the viewer draws them (shaders.ts opening): cliffs.openings' own numbers."""
    from v2.layers import cliffs
    ends = renderer.casemate_openings
    if len(ends) > 32:
        raise ValueError(f"{len(ends)} casemate openings: the shader has room for 32")
    return {"at": list(at), "size": [cliffs.OPENING[k] for k in ("half_m", "sill_m", "side_m", "arch_m", "from_m", "to_m")],
            "list": [[round(float(v), 4) for v in (p[0] - at[0], p[1] - at[1], u[0], u[1], z)] for p, u, z in ends]}


def link(src, dst):
    """A kept part's files in an export: the same files, no copy."""
    for f in src.rglob("*"):
        if f.is_file() and f.name != "index.json" and not (src.name.startswith("b-") and f.suffix == ".json"):
            to = dst / f.relative_to(src)
            to.parent.mkdir(parents=True, exist_ok=True)
            if not to.exists():
                os.link(f, to)


def paint_planes(scene, home, log):
    """The paint's surfaces with their colours (planes.py), kept beside the exports under the paint's own key."""
    if scene.paint is None:
        return None
    from v2.data.scene.buildings import BATI
    from v2.data.scene.photopaint import pipeline
    folder = scene.part("photo_paint")
    out = home / "three" / "planes" / (folder.name if folder.name != "photo_paint" else scene.folder.name)
    whole = home / "three" / "planes" / "all" / "planes.npz"          # a city's, made in parts beforehand (paints.py)
    if whole.exists():
        return whole
    if not (out / "planes.npz").exists():
        out.mkdir(parents=True, exist_ok=True)
        spec = json.loads((folder / "spec.json").read_text())
        spec.update(texture_archive=str(raw_dir() / BATI), buildings=str(v1_work() / "buildings.npz"), pipeline=str(pipeline()))
        (out / "in.json").write_text(json.dumps(spec))
        r = subprocess.run([str(pipeline() / ".venv/bin/python"), planes.__file__, str(out / "in.json"), str(out)],
                           stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True)
        if r.returncode or not (out / "planes.npz").exists():
            raise RuntimeError("the paint's surfaces failed:\n" + r.stdout[-3000:])
        log("paint surfaces", r.stdout.strip().splitlines()[-1])
    return out / "planes.npz"


def write_pieces(pieces, folder, name, tufts=None):
    """A set of blocks as files; their list for the index. A block: its vertices (those of each sheet together, the
    plain ones last), its sheets, its trees, and the box it fills."""
    folder.mkdir(parents=True, exist_ok=True)
    out = []
    tufts = tufts or {}
    for b in sorted(set(pieces.plain) | set(pieces.charts) | set(tufts)):
        origin, parts, runs, pages, n = pieces.origin(b), [], [], [], 0
        stem = f"{name}_{b[0]}_{b[1]}"
        for i, (cs, xy, w, h) in enumerate(bake.sheets(pieces.charts.get(b, []))):
            sheet = np.zeros((h, w, 4), np.uint8)
            count = 0
            for c, (x, y) in zip(cs, xy):
                V, T, nrm, meta, bias, obj, alpha = c.n
                a = np.full(len(c.x), 255) if alpha is None else np.where(alpha, 255, 0)
                sheet[c.y + y, c.x + x] = np.column_stack([c.rgb, a])
                seen = c.rgb if alpha is None or not alpha.any() else c.rgb[alpha]
                parts.append(bake.vertices(V, T, c.rows, origin, nrm, seen.mean(0), bake.MAT["sheet"], meta, bias, c.st + (x, y),
                                           np.column_stack([obj, np.zeros(len(c.rows))])))
                count += len(parts[-1])
            (folder / f"{stem}_{i}.webp").write_bytes(bake.webp(sheet))
            (folder / f"{stem}_{i}q.webp").write_bytes(bake.webp(bake.quarter(sheet)))
            pages.append([w, h])
            runs.append([n, count])
            n += count
        plain = pieces.plain.get(b, [])
        parts += plain
        runs.append([n, sum(len(p) for p in plain)])
        v = np.concatenate(parts) if parts else np.zeros(0, bake.VERTEX)
        t = tufts.get(b, np.zeros(0, trees.TUFT))
        box = []
        if len(v):
            box += [v["pos"].min(0), v["pos"].max(0)]
        if len(t):
            r = np.column_stack([t["r"], t["r"], t["b"]])
            box += [(t["c"] - r).min(0), (t["c"] + r).max(0)]
        lo, hi = np.min(box, 0), np.max(box, 0)
        write_deflated(folder / f"{stem}.v", v)
        if len(t):
            write_deflated(folder / f"{stem}.t", t)
        out.append({"f": stem, "o": [float(origin[0]), float(origin[1])], "lo": np.round(lo, 2).tolist(), "hi": np.round(hi, 2).tolist(),
                    "n": len(v), "runs": runs, "sheets": pages, "t": len(t)})
    return out


def windows(R):
    """The night windows of every side. A window is lit by its row's number: the first camera's rows keep theirs."""
    first = fixes.night(R)
    with allsides.all_sides():
        every = fixes.night(R)
    have = {r.tobytes() for r in first}
    more = every[[r.tobytes() not in have and r[7] < 15.5 for r in every]] if len(every) else every
    return np.concatenate([first, more])


def extent(scene, zs):
    """The box of a piece on the map, in map pixels from the first camera: what the page shows when it opens."""
    from v2.layers.common import cam, project
    x0, y0, x1, y1 = scene.polygon.bounds
    k = cam()["detail"]                                             # (project gives the art's pixels)
    p = np.array([project(e, n, z)[:2] for e in (x0, x1) for n in (y0, y1) for z in (min(zs), max(zs))]) / k
    return [int(v) for v in (*np.floor(p.min(0)), *np.ceil(p.max(0)))]


def lit(config, units):
    """The light's settings for a shadow map stored in these units: the march starts a whole unit over a surface at
    least. Heights are stored rounded up, and a flat roof was in the shadow of its own stored height (specks and bars
    on every roof of Kirchberg, whose towers make the unit 0.45 m; the start was 0.3 m, a unit elsewhere)."""
    m = config["march"]
    return {**config, "march": {**m, "bias_m": max(m["bias_m"], *units.values())}}


def height(R, out):
    """The terrain's heights over the area (rule 6), 16 bits over their range."""
    hf = R.hf
    e0, n0, e1, n1 = R.scene.polygon.buffer(12).bounds
    j0, i0 = max(int((e0 - hf.e0) / hf.step), 0), max(int((n0 - hf.n0) / hf.step), 0)
    j1, i1 = min(int((e1 - hf.e0) / hf.step) + 1, hf.z.shape[1]), min(int((n1 - hf.n0) / hf.step) + 1, hf.z.shape[0])
    z = hf.z[i0:i1, j0:j1]
    lo, hi = float(np.nanmin(z)), float(np.nanmax(z))
    unit = (hi - lo) / 65535
    from v2.layers.common import pack_bin
    q = np.round((np.nan_to_num(z, nan=lo) - lo) / unit).astype("<u2")
    paged = {}
    if max(q.shape) > city.WHOLE:
        b = city.boxes(q)
        (out / "height_boxes.bin").write_bytes(pack_bin(b))
        paged = {"page": city.pages(out / "height", q), "box": city.BOX, "boxes": [b.shape[1], b.shape[0]]}
    else:
        (out / "height.bin").write_bytes(pack_bin(q))
    return {**paged, "file": "height.bin", "e0": hf.e0 + j0 * hf.step, "n0": hf.n0 + i0 * hf.step, "step": hf.step, "width": j1 - j0,
            "height": i1 - i0, "lo": lo, "hi": hi, "unit": unit}


def main(argv=None):
    ap = argparse.ArgumentParser(prog="python -m v2.three.export", description=__doc__)
    ap.add_argument("area")
    ap.add_argument("--scene", help="the scene's key (default: the newest built)")
    ap.add_argument("--workers", type=int, default=1)
    ap.add_argument("--paged", action="store_true", help="the grids and windows in pages, as a large area has them")
    a = ap.parse_args(argv)
    if a.paged:
        city.WHOLE = 0
    t0 = time.time()
    log = lambda *s: print(f"[{time.time() - t0:6.0f} s]", *s, flush=True)                      # noqa: E731
    from v2.layers.common import cam, pack_bin, pal
    from v2.config.camera import camera, frame
    home = v2_data() / a.area
    folder = home / "scene" / a.scene if a.scene else newest(a.area, "scene", "scene.json").parent
    sc = open_scene(folder)
    ground, transport = newest("_shared", "fetch_osm_ground", "ground.json"), newest("_shared", "fetch_osm_transport", "transport.json")
    release = home / "release" / json.loads((home / "release" / "current.json").read_text())["folder"]
    key = key_of(sc, [ground, transport, release / "index.json"], more=Path(__file__).read_text() + str(a.paged))
    parts = home / "three" / "parts"
    parts.mkdir(parents=True, exist_ok=True)
    out = home / "three" / key
    out.mkdir(parents=True, exist_ok=True)
    log("world", a.area, "scene", folder.name, "->", out)
    old = json.loads((release / "index.json").read_text())

    # (first: it takes the most memory, and has it to itself; a run that must fail does so early)
    tiles = parts / f"g-{key_of(sc, [ground, transport], (plan, bake))}"
    ground_tiles = plan.build(tiles, folder, ground, transport, sc.polygon, a.workers, log)
    link(tiles, out)
    log("ground tiles", len(ground_tiles["tiles"]["0"]))

    R = fixes.renderer(sc, ground_osm=ground, transport_osm=transport)
    file = paint_planes(sc, home, log)
    painted = parts / f"b-{key_of(sc, [], (allsides, bake, fixes, planes, world))}"
    paints = world.Paints(R, (lambda: world.Surfaces(file, camera()["origin_en"])) if file else None, parts / f"{painted.name}.npz")
    if file:
        log("paint found again on", f"{np.isfinite(paints.of_shell).all(1).mean():.1%} of the triangles")
    cut_index, cut_sets = cuts.build(sc, R, paints, log)
    built = building_parts(painted, paints, folder, file, {b for rec, _ in cut_sets.values() for b in rec["replaces_index"]}, a.workers, log)
    half_sheets(painted, a.workers)
    link(painted, out / "blocks")
    log("buildings")
    pieces = world.Pieces()
    with allsides.all_sides():
        R.deck_portals
    stones.stones(R, pieces)
    blocks = built + write_pieces(pieces, out / "blocks", "s") + deck_parts(R, out / "blocks", a.workers)
    log("walls, structures, decks")
    far = {"scale": city.FAR_SCALE, "blocks": city.far_blocks(out / "blocks", blocks, a.workers), "trees": {}}
    write_json(out / "far_shares.json", city.far_shares(out / "blocks", blocks, far["blocks"], a.workers))
    log("from afar", sum(b["n"] for b in far["blocks"]) // 3, "triangles of", sum(b["n"] for b in blocks) // 3)
    sets = {"summer": R.tree_geo, "bare": R.tree_geo_bare}
    tree_blocks = {}
    for name, g in sets.items():
        wood = world.Pieces()
        tufts = trees.build(R, g, wood) if g is not None else {}
        tree_blocks[name] = write_pieces(wood, out / "blocks", name, tufts)
        far["trees"][name] = city.far_trees(out / "blocks", name, g, trees.tufts)
    cut_index["landmarks"] = {}
    for name, (rec, p) in cut_sets.items():
        rec["blocks"] = write_pieces(p, out / "blocks", f"cut-{name}")
        cut_index["landmarks"][name] = rec
    log("blocks", len(blocks), "trees", sum(b["t"] for b in tree_blocks["summer"]))

    # the release's data, from this scene
    from v2.data.scene.access import way_tags
    from v2.layers import data, flow, tunnels
    from v2.layers.raster import HeightField
    P = params()
    hm, A, B = city.shadow_map(fixes.casting(R), a.workers, out)
    light = {"e0": hm.e0, "n0": hm.n0, "step": hm.step, "width": hm.shape[1], "height": hm.shape[0], "zbase": hm.zbase, "encoding": hm.encoding()}
    if max(hm.shape) > city.WHOLE:
        light["page"] = city.pages(out / "shadows", A, "_a")
        city.pages(out / "shadows", B, "_b")
    else:
        (out / "shadow_a.bin").write_bytes(pack_bin(A))
        (out / "shadow_b.bin").write_bytes(pack_bin(B))
    hm_units = hm.units
    log("shadows")
    win = windows(R)
    lamps, _ = data.lamp_data(R, P["lamps"])
    log("windows and lamps")
    large = max(hm.shape) > city.WHOLE
    grid = {"grid": city.window_pages(out / "windows", win)} if large else {}
    if not large:
        (out / "windows.bin").write_bytes(win.astype("<f4").tobytes())
    (out / "lamps.bin").write_bytes(lamps.tobytes())
    # (at 1 m the city's would be 342 MB on the graphics card, and wider than many can hold)
    fl, flow_meta = flow.build(R, {**P["water_flow"], "step_m": P["water_flow"]["step_m"] * (2 if large else 1)}, json.loads(ground.read_text())["elements"])
    (out / "flow.bin").write_bytes(pack_bin(fl))
    shut = json.loads((release / "events.json").read_text()).get("works", {}).get("closed", [])
    write_json(out / "vehicles.json", data.vehicles_data(sc, way_tags(json.loads(transport.read_text())["elements"]), shut))
    write_json(out / "transit.json", data.transit_data(sc, P["transit"]))
    write_json(out / "labels.json", data.labels_data(R))
    T = sc.terrain
    doc = json.loads(tunnels.CASEMATES.read_text()) if tunnels.CASEMATES.exists() else None
    tun = tunnels.tunnels_data(sc.graph, sc.polygon, HeightField(T["mnt"], T["e0"], T["n0"], T["step"]).sample, doc, P["tunnels"], P["checks"]["portal_max_from_end_m"])
    write_json(out / "tunnels.json", tun)
    for f in ("models.json", "models.bin", "events.json", "info.json", "info"):
        if (release / f).exists() and not (out / f).exists():
            os.symlink((release / f).resolve(), out / f)
    half_sheets(out / "blocks", a.workers)
    log("night, water, ways, labels, tunnels")
    hgt = height(R, out)
    tones = [pal("relief", k).tolist() for k in TONES]               # as drawn: a painted area has colours of its own
    gaps = holes(R, camera()["origin_en"])
    zs = [b[k][2] for bs in (blocks, *tree_blocks.values(), *(r["blocks"] for r in cut_index["landmarks"].values())) for b in bs for k in ("lo", "hi")]
    del R, paints, pieces, cut_sets, hm, A, B

    kinds = [t["kind"] for t in tun["tubes"]]
    idx = {"area": a.area, "camera": {**{k: camera()[k] for k in ("origin_en", "elevation_deg", "mpp", "v1_offset_px")},
                                       "frame": {k: v for k, v in frame().items() if k != "heading"}},
           "tile_px": 512, "detail": cam()["detail"], "levels": ground_tiles["levels"], "layers": {}, "depth_cm": old["depth_cm"],
           "extent_px": extent(sc, zs) if "piece" in sc.index else old["extent_px"], "light": light, "flow": flow_meta,
           "night": {**grid, "windows": len(win), "lamps": len(lamps), "window_floats": 8, "lamp_floats": 5, "lamp_kinds": ["lamp_post", "lamp_tall", "lamp_wall"]},
           "config": lit(old["config"], hm_units), "palette": old["palette"], "polygon_en": [[round(v, 2) for v in p] for p in sc.polygon.exterior.coords],
           "tunnels": {"file": "tunnels.json", "tubes": len(kinds), "casemates": kinds.count("casemate"), "depth_cm": tun["depth_cm"]},
           "models": old["models"], "events": old["events"], "info": old["info"], "cutaways": cut_index, "packed": [],
           "world": {"scene": folder.name, "release": release.name, "block_m": world.BLOCK_M, "plan": ground_tiles, "height": hgt,
                     "z": [min([hgt["lo"], *zs]), max([hgt["hi"], *zs])], "blocks": blocks, "trees": tree_blocks, "far": far,
                     "tones": tones, "holes": gaps, "ink": P["photo_paint"]["ink"] if sc.paint is not None else 0.65}}
    import zlib
    for f in ("transit.json", "vehicles.json", "models.bin", *([] if grid else ["windows.bin"]), "labels.json", "events.json", "tunnels.json", "models.json"):
        if f in light_files.PACKED:
            light_files.deflated(out / (f + ".z"), light_files.PACKED[f](json.loads((out / f).read_text())))
        else:
            (out / (f + ".z")).write_bytes(zlib.compress((out / f).read_bytes(), 9))
        idx["packed"].append(f)
    write_json(out / "index.json", idx)
    light_files.lanes(out)
    light_files.deflated(out / "index.json.z", idx)
    (home / "three" / "current.json").write_text(json.dumps({"folder": key}))
    size = sum(f.stat().st_size for f in out.rglob("*") if f.is_file() and not f.is_symlink())
    log("done", out, f"{size / 1e6:.0f} MB")


if __name__ == "__main__":
    main()
