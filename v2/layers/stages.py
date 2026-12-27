"""Build stages of the layers (phase 1, code layers on the test area). Each colour layer is its own stage that reads
the scene only (never another layer's tiles), writes its tile set (zoom 0 and the pyramid) and index.json.

layer_ground .. layer_trees   layers 1-4 and the placeholders for 5-7 (plain code buildings, structures, trees)
layer_buffers                 layer 8: depth, normal, height above the terrain and ids of the nearest surface
layer_light                   layer 9: the shadow height map (the viewer lights from it)
layer_night                   layer 10: windows, doors, shop fronts and street lamps
layer_vehicles                layer 12: roads and profiles for the simulation, trams and trains on the graph
layer_labels                  layer 15: labels and pins
release                       the viewer's folder: every layer's tiles and data behind one index.json
(layer_tunnels, the tubes of the tunnel view, is in v2/layers/tunnels.py.)
"""
from __future__ import annotations

import json
import math
import os
import shutil
from pathlib import Path

import numpy as np

from v2.layers.common import COLOUR_LAYERS, LINE, MAP_Z, Scene, TILE, pack_bin, write_tile
from v2.layers.tiles import layer_writer, levels_for, pyramid, run_tiles, write_index

# lossless colour: relief and water (masks-like), and layers 5-7: their drawn detail (windows, tiles, leaves) loses
# more than C1c's 3/255 in lossy WebP q90 (measured 2.3-3.7 per tile, up to 6.5); about 2x the bytes
LOSSLESS = {"relief", "water", "buildings", "structures", "trees"}
# the lossy layers' WebP quality: 96 since phase 3, when the ground and the streets got drawn detail (slabs, setts,
# lawns, rock). Measured on three tiles: q90 leaves a mean error of 1.9-2.9 of 255 against C1c's limit of 3, q96
# 1.3-2.1, at 1.5 times the bytes (lossless would be 3.4 times)
QUALITY = 96
OUT_OF_SCOPE_NOTE = {
    "buildings": "placeholder for layer 5 (bake-off): plain evenly lit code buildings",
    "structures": "placeholder for layer 6 (bake-off): plain code bridges, viaducts and the lift",
    "trees": "placeholder for layer 7 (bake-off): flat code crowns at the surveyed size",
}


def _osm(ctx):
    return ctx.dep("fetch_osm_ground") / "ground.json", ctx.dep("fetch_osm_transport") / "transport.json"


def colour_layer(name):
    def build(ctx):
        sc_folder = ctx.dep("scene")
        sc = Scene(sc_folder)
        g, t = _osm(ctx)
        tiles = sc.tiles
        folder = ctx.out / "tiles"
        idx0 = run_tiles(sc_folder, g, t, tiles, layer_writer(name, name in LOSSLESS), folder / "0", q=QUALITY,
                         workers=ctx.workers)
        lv = levels_for(tiles)
        ids = name in ("transport", "buildings", "structures", "trees", "trees_bare")
        idx = pyramid(folder, idx0, lv, lossless=name in LOSSLESS, q=QUALITY, has_ids=ids,
                      workers=ctx.workers)
        write_index(folder, name, idx, ["k.bin"] + (["i.bin"] if ids else []))
        return {"layer": name, "tiles_z0": len(idx0), "levels": lv, "note": OUT_OF_SCOPE_NOTE.get(name, ""),
                "bytes_z0": sum(p.stat().st_size for p in (folder / "0").iterdir())}
    build.__name__ = f"layer_{name}"
    build.__qualname__ = build.__name__
    return build


# ------------------------------------------------------------------------------------------------ layer 8
class _BuffersJob:
    def __call__(self, R, tile):
        H = W = tile.size
        depth = np.full((H, W), np.inf)
        normal = np.zeros((H, W, 3))
        ids = np.zeros((H, W), np.uint32)
        which = np.zeros((H, W), np.uint8)
        for li, name in enumerate(COLOUR_LAYERS):
            L = R.layer(name, tile)
            d = L.depth
            if name == "relief":
                d = np.where(L.k == 3, d, np.inf)          # relief shading is not a surface; its walls are
            m = d <= depth                                  # ties go to the later layer
            depth[m] = d[m]
            normal[m] = L.normal[m]
            if L.ids is not None:
                ids[m] = L.ids[m]
            which[m] = li + 1
        if not np.isfinite(depth).any():
            return None
        from v2.layers.common import unproject
        px, py = tile.centres
        ok = np.isfinite(depth)
        e, n, z = unproject(np.broadcast_to(px[None, :], depth.shape)[ok], np.broadcast_to(py[:, None], depth.shape)[ok], depth[ok])
        hgt = np.zeros(depth.shape, np.uint16)
        hgt[ok] = np.clip(np.round((z - R.hf.sample(e, n)) * 100), 0, 65535)
        c = tile.crop
        depth, normal, ids, which, hgt = c(depth), c(normal), c(ids), c(which), c(hgt)

        def write(folder, tile, q):
            dm = write_tile(folder, tile.name, depth=depth, normal=normal, k=which, ids=ids)
            (folder / f"{tile.name}.h.bin").write_bytes(pack_bin(hgt))
            return dm
        return write


def layer_buffers(ctx):
    sc_folder = ctx.dep("scene")
    sc = Scene(sc_folder)
    g, t = _osm(ctx)
    tiles = sc.tiles
    folder = ctx.out / "tiles"
    idx0 = run_tiles(sc_folder, g, t, tiles, _BuffersJob(), folder / "0", workers=ctx.workers)
    lv = levels_for(tiles)
    idx = pyramid(folder, idx0, lv, has_ids=True, has_h=True, workers=ctx.workers)
    # the pyramid writes an (empty) colour tile per parent; layer 8 has no colour
    for p in folder.rglob("*.c.webp"):
        p.unlink()
    d = write_index(folder, "buffers", idx, ["k.bin", "i.bin", "h.bin"])
    d["files"] = ["g.bin", "k.bin", "i.bin", "h.bin"]
    d["k"] = "nearest layer: 1 + index in " + ",".join(COLOUR_LAYERS)
    (folder / "index.json").write_text(json.dumps(d, separators=(",", ":")))
    return {"tiles_z0": len(idx0), "levels": lv}


# ------------------------------------------------------------------------------------------------ layer 9
def shadow_pages(folder, A, B, side=512):
    """Layer 9. Keep both textures on the same grid, including short pages at the edges."""
    folder.mkdir(exist_ok=True)
    h, w = A.shape[:2]
    stride = 1
    while True:
        for y in range(0, h, side * stride):
            for x in range(0, w, side * stride):
                for name, grid in (("a", A), ("b", B)):
                    part = grid[y:y + side * stride:stride, x:x + side * stride:stride]
                    (folder / f"{stride}_{x // stride}_{y // stride}_{name}.bin").write_bytes(pack_bin(part))
        if max(h, w) <= side * stride * 4:
            return side
        stride *= 2


def layer_light(ctx):
    from v2.layers.light import build_heightmap, encode_bands
    from v2.layers.render import Renderer
    sc = Scene(ctx.dep("scene"))
    g, t = _osm(ctx)
    R = Renderer(sc, g, t)
    if sc.area == "commune":
        hm, A, B = encode_bands(R, ctx.out)
    else:
        hm = build_heightmap(R)
        A, B = hm.encode()
    (ctx.out / "shadow_a.bin").write_bytes(pack_bin(A))
    (ctx.out / "shadow_b.bin").write_bytes(pack_bin(B))
    np.save(ctx.out / "building_id.npy", hm.b_id.astype(np.int32))
    meta = {"e0": hm.e0, "n0": hm.n0, "step": hm.step, "width": hm.shape[1], "height": hm.shape[0], "zbase": hm.zbase,
            "files": ["shadow_a.bin", "shadow_b.bin"], "encoding": hm.encoding()}
    if max(hm.shape) > 4096:
        meta["page"] = shadow_pages(ctx.out / "shadows", A, B)
    ctx.write_json("light.json", meta, indent=1)
    return {"shape": list(hm.shape), "bytes": (ctx.out / "shadow_a.bin").stat().st_size + (ctx.out / "shadow_b.bin").stat().st_size}


def layer_flow(ctx):
    """Layer 3's flow: which way the water runs and how fast, for the viewer's moving water (flow.bin)."""
    from v2.layers import flow
    from v2.layers.render import Renderer
    sc = Scene(ctx.dep("scene"))
    g, t = _osm(ctx)
    A, meta = flow.build(Renderer(sc, g, t), ctx.params["water_flow"], json.loads(g.read_text())["elements"])
    (ctx.out / "flow.bin").write_bytes(pack_bin(A))
    ctx.write_json("flow.json", meta, indent=1)
    return {k: meta[k] for k in ("width", "height", "cells", "flowing", "white", "lines", "weirs") if k in meta}


# ------------------------------------------------------------------------------------------------ layers 10, 12, 15
def window_pages(folder, win, side=4096):
    """Layer 10: one copy per opening, with its original lighting seed."""
    import zlib
    from v2.layers.common import project_local
    folder.mkdir(exist_ok=True)
    x, y, _ = project_local(win[:, 0] + win[:, 3] / 2, win[:, 1] + win[:, 4] / 2, win[:, 2] + win[:, 5] / 2)
    a, b = np.floor(x / (side * LINE)).astype(int), np.floor(y / (side * LINE)).astype(int)
    order = np.lexsort((a, b))
    edges = np.flatnonzero((np.diff(a[order]) != 0) | (np.diff(b[order]) != 0)) + 1
    pages = []
    for group in np.split(order, edges):
        if not len(group):
            continue
        i = group[0]
        name = f"{a[i]}_{b[i]}"
        rows = np.column_stack((win[group], group)).astype("<f4")
        (folder / f"{name}.bin").write_bytes(zlib.compress(rows.tobytes()))
        pages.append(name)
    return {"side": side, "pages": pages}


def layer_night(ctx):
    from v2.layers.data import lamp_data, night_data
    from v2.layers.render import Renderer
    sc = Scene(ctx.dep("scene"))
    g, t = _osm(ctx)
    R = Renderer(sc, g, t)
    win, _ = night_data(R)
    lamps, count = lamp_data(R, ctx.params["lamps"])
    (ctx.out / "windows.bin").write_bytes(win.tobytes())
    (ctx.out / "lamps.bin").write_bytes(lamps.tobytes())
    # a lamp: local E, N, z of the ground at its foot, the way its arm points, its kind (lamps.py POST, TALL, WALL)
    pages = {"grid": window_pages(ctx.out / "windows", win)} if len(win) > 100_000 else {}
    ctx.write_json("night.json", {**pages, "windows": len(win), "lamps": len(lamps), "window_floats": 8, "lamp_floats": 5,
                                  "lamp_kinds": ["lamp_post", "lamp_tall", "lamp_wall"], "lamps_by": count})
    return {"windows": int(len(win)), "lamps": int(len(lamps)), "lamps_by": count}


def layer_vehicles(ctx):
    from v2.layers.data import transit_data, vehicles_data
    from v2.data.scene.access import way_tags
    sc = Scene(ctx.dep("scene"))
    shut = json.loads((ctx.dep("layer_events") / "events.json").read_text()).get("works", {}).get("closed", [])     # for road works
    v = vehicles_data(sc, way_tags(json.loads((ctx.dep("fetch_osm_transport") / "transport.json").read_text())["elements"]), shut)
    ctx.write_json("vehicles.json", v)
    tr = transit_data(sc, ctx.params["transit"])
    ctx.write_json("transit.json", tr)
    return {"roads": len(v["roads"]), "closed_for_works": len(shut), "edges": len(v["edges"]), "transit_paths": len(tr["shapes"]),
            "trips": len(tr["trips"]),
            "by_kind": {k: sum(1 for t in tr["trips"] if t["k"] == k) for k in ("tram", "train", "bus", "funicular")}}


def layer_labels(ctx):
    from v2.layers.data import labels_data
    from v2.layers.render import Renderer
    sc = Scene(ctx.dep("scene"))
    g, t = _osm(ctx)
    lab = labels_data(Renderer(sc, g, t))
    ctx.write_json("labels.json", lab)
    return {"labels": len(lab), "by_cat": {c: sum(1 for x in lab if x["cat"] == c) for c in sorted({x["cat"] for x in lab})}}


# ------------------------------------------------------------------------------------------------ release
# The merged set is made at every zoom. It was the far zooms' only (from 4 map pixels per tile pixel out, hence its
# name) until 30 Nov 2026: a near view then loaded seven layers a tile, 642 files and 66 MB for one laptop screen.
FAR_FROM_ZOOM = 0
# Its colour is lossless nearer than that: there it stands in for layers that are lossless themselves (LOSSLESS) or
# nearly (q96), and the frame has to be theirs (C9). From 4 map pixels per tile pixel out it is lossy q90, as it has
# been since gate G1: those few tiles are what a view loads first.
FAR_LOSSY_FROM_ZOOM = 2 + MAP_Z
# Its class byte: layer x FAR_K + the layer's class. It was 16 with the classes over 15 cut down to 15, which the far
# zooms never showed; layer 5 has classes up to 23, and a near frame's classes have to be the layers' own (C9).
FAR_K = 32


def _merged_tile(job):
    """One tile of the merged set, from the layers' tiles at the same zoom (src: their folders, dmins: their depth
    minima, None where a layer has no such tile): per pixel what the viewer's G-pass leaves when it draws the layers
    themselves (v2/web/src/gl/shaders.ts GROUND_FS, LAYER_FS), so the two frames are the same (C9). Returns the
    tile's depth minimum, or None where no layer has anything."""
    from v2.layers.common import pal, read_tile, write_tile
    src, dmins, out, z, name = job
    depth = np.full((TILE, TILE), np.inf)
    rgb = np.zeros((TILE, TILE, 3))
    oct_ = np.zeros((TILE, TILE, 2), np.uint8)
    k = np.zeros((TILE, TILE), np.uint8)
    for li, L in enumerate(COLOUR_LAYERS):
        dm = dmins[L]
        if dm is None:
            continue
        t = read_tile(Path(src[L]) / str(z), name, dm, z=z)
        d = t["depth"]
        if L == "relief":
            # The ground pass draws layers 1 and 2 together. A wall face of the relief (class 3 and over) is a surface
            # of its own where it is not behind the ground. Elsewhere the relief shades what is under it, a multiply:
            # the ground, or the paper where there is no ground, and only there is it the surface. Its class is not
            # kept (the pass writes 0).
            has, ground, rk = np.isfinite(d), np.isfinite(depth), t["k"]
            wall = has & (rk >= 3) & (~ground | (d <= depth))
            bare = has & ~wall & ~ground
            rgb[bare] = pal("ink", "paper")
            shade = has & ~wall & (rk >= 1)
            rgb[shade] = np.round(rgb[shade] * t["rgb"][shade] / 255.0)
            rgb[wall] = t["rgb"][wall]
            m = wall | bare
            depth[m] = d[m]
            oct_[m] = t["oct"][m]
            k[m] = (li + 1) * FAR_K
            continue
        m = d <= depth
        depth[m] = d[m]
        rgb[m] = t["rgb"][m]
        oct_[m] = t["oct"][m]
        kk = t["k"][m] if "k" in t else 0
        if np.max(kk, initial=0) >= FAR_K:
            raise ValueError(f"{L} {z}/{name}: class {int(np.max(kk))} does not fit beside the layer in a byte")
        k[m] = (li + 1) * FAR_K + kk
    if not np.isfinite(depth).any():
        return None
    return write_tile(Path(out) / str(z), name, rgb=np.round(rgb).astype(np.uint8), depth=depth, oct=oct_, k=k, z=z,
                      q=90 if z >= FAR_LOSSY_FROM_ZOOM else 101)


def layer_far_bare(ctx):
    """The merged set of the leafless months (layer-07-trees.md, "Bare trees"): as layer_far, with the bare trees in
    the trees' place."""
    return layer_far(ctx, {"trees": "trees_bare"}, "far_bare")


def layer_far(ctx, swap=None, name="far"):
    """The merged set (tiles-hosting.md "The merged set", PLAN_V2 section 5): the colour layers merged into one tile set
    by depth (the nearest surface per pixel, ties to the later layer, the relief multiplied onto the ground under
    it: _merged_tile), so a view loads one set of tiles instead of seven. k = layer * FAR_K + the layer's class. The viewer draws
    this set while every colour layer is on and no cutaway is, and the layers themselves otherwise; the frame is
    the same either way (check C9)."""
    from concurrent.futures import ProcessPoolExecutor
    src = {L: str(ctx.dep(f"layer_{(swap or {}).get(L, L)}") / "tiles") for L in COLOUR_LAYERS}
    idx = {L: json.loads((Path(src[L]) / "index.json").read_text())["tiles"] for L in COLOUR_LAYERS}
    out = ctx.out / "tiles"
    jobs = []
    for z in sorted(int(k) for k in idx["ground"]):
        if z < FAR_FROM_ZOOM:
            continue
        for name in sorted(set().union(*(set(idx[L].get(str(z), {})) for L in COLOUR_LAYERS))):
            jobs.append((src, {L: idx[L].get(str(z), {}).get(name) for L in COLOUR_LAYERS}, str(out), z, name))
    with ProcessPoolExecutor(max_workers=max(1, getattr(ctx, "workers", 1))) as ex:
        dmins = list(ex.map(_merged_tile, jobs, chunksize=8))
    res = {}
    for (_, _, _, z, name), dm in zip(jobs, dmins):
        res.setdefault(z, {})
        if dm is not None:
            res[z][name] = dm
    d = {"layer": name, "tile_px": TILE, "levels": max(res), "from_zoom": FAR_FROM_ZOOM, "k_step": FAR_K,
         "tiles": {str(z): v for z, v in res.items()}, "files": ["c.webp", "g.bin", "k.bin"]}
    (out / "index.json").write_text(json.dumps(d, separators=(",", ":")))
    return {"from_zoom": FAR_FROM_ZOOM, "tiles": {z: len(v) for z, v in res.items()}}


RELEASE_LAYERS = COLOUR_LAYERS + ["buffers", "far", "trees_bare", "far_bare"]


INFO_PHOTOS = 3          # photographs a landmark's box shows at most


def landmark_info(ctx, labels):
    """The landmarks' boxes (the owner, 4 Dec 2026: on a famous building or monument "a box to be open on top right with
    information, website, picture and other good stuff (don't over do it)"): for each landmark the labels name, v1's
    text, facts, visiting notes, quarter, local name, Wikipedia page and up to INFO_PHOTOS photographs with their
    credits (web/public/data/landmarks.json and web/public/landmarks/), and its Wikidata item and official website
    (v2/data/structures/landmark_sites.json). Written to info.json, the photographs under info/<slug>/."""
    import shutil
    from v2.config import REPO
    v1 = {l["slug"]: l for l in json.loads((REPO / "web/public/data/landmarks.json").read_text())}
    sites = json.loads((REPO / "v2/data/structures/landmark_sites.json").read_text())["by_slug"]
    out = {}
    for lab in labels:
        s = lab.get("slug")
        if lab.get("src") != "landmark" or not s or s not in v1 or s in out:
            continue
        l = v1[s]
        photos = []
        for ph in (l.get("photos") or [])[:INFO_PHOTOS]:
            src = REPO / "web/public" / ph["src"].lstrip("/")
            if not src.exists():
                continue
            dst = ctx.out / "info" / s / src.name
            dst.parent.mkdir(parents=True, exist_ok=True)
            shutil.copyfile(src, dst)
            photos.append({**{k: ph[k] for k in ("caption", "author", "licence", "licence_url", "source") if k in ph},
                           "file": f"info/{s}/{src.name}"})
        out[s] = {"name": l["name"], "local": l.get("local") or "", "category": l.get("category") or "", "quarter": l.get("quarter") or "",
                  "about": l.get("about") or "", "facts": l.get("facts") or [], "visiting": l.get("visiting") or "",
                  "wikipedia": l.get("wikipedia") or "", "photos": photos, **sites.get(s, {})}
    ctx.write_json("info.json", out)
    return {"file": "info.json", "landmarks": len(out)}


def release(ctx):
    """The viewer's folder: links to every layer's tiles and data, and index.json describing them."""
    from v2.config.camera import camera, frame, heading
    sc = Scene(ctx.dep("scene"))
    idx = {"area": sc.area, "camera": {k: camera()[k] for k in ("origin_en", "elevation_deg", "mpp", "v1_offset_px")},
           "tile_px": TILE, "detail": LINE, "layers": {}, "depth_cm": [None, None]}
    # the frame of the camera's heading (camera.py frame); a heading other than the first is named in the index
    idx["camera"]["frame"] = {k: v for k, v in frame().items() if k != "heading"}
    if heading():
        idx["camera"]["heading"] = heading()
    # the camera above is the map's (0.125 m per map pixel): the viewer's places are in map pixels; a tile at zoom z
    # has `detail` pixels per map pixel at zoom 0 (camera.py "Map pixels and art pixels")
    from v2.layers.common import depth_ref
    lo, hi = 10 ** 12, -10 ** 12
    for name in RELEASE_LAYERS:
        src = ctx.dep(f"layer_{name}") / "tiles"
        os.symlink(src, ctx.out / name)
        li = json.loads((src / "index.json").read_text())
        idx["layers"][name] = {"levels": li["levels"], "tiles": li["tiles"], "files": li["files"]}
        for key in ("from_zoom", "k_step"):
            if key in li:
                idx["layers"][name][key] = li[key]
        for z, v in li["tiles"].items():
            for n, dm in v.items():
                r = depth_ref(n, int(z)) * 100
                lo, hi = min(lo, int(math.floor(dm + r.min()))), max(hi, int(math.ceil(dm + 65535 + r.max())))
    idx["depth_cm"] = [lo, hi]
    idx["levels"] = max(v["levels"] for v in idx["layers"].values())
    idx["far_from_zoom"] = FAR_FROM_ZOOM
    tx = [int(n.split("_")[0]) for n in idx["layers"]["buffers"]["tiles"]["0"]]
    ty = [int(n.split("_")[1]) for n in idx["layers"]["buffers"]["tiles"]["0"]]
    idx["extent_px"] = [v * TILE // LINE for v in (min(tx), min(ty), max(tx) + 1, max(ty) + 1)]       # map pixels
    for name, files in (("layer_light", ["light.json", "shadow_a.bin", "shadow_b.bin"]),
                        ("layer_night", ["night.json", "windows.bin", "lamps.bin"]),
                        ("layer_flow", ["flow.bin"]),
                        ("layer_vehicles", ["vehicles.json", "transit.json"]),
                        ("layer_labels", ["labels.json"]),
                        ("layer_models", ["models.json", "models.bin"]),
                        ("layer_events", ["events.json"]),
                        ("layer_tunnels", ["tunnels.json"])):
        for f in files:
            os.symlink(ctx.dep(name) / f, ctx.out / f)
    idx["tunnels"] = json.loads((ctx.dep("layer_tunnels") / "meta.json").read_text())
    idx["info"] = landmark_info(ctx, json.loads((ctx.dep("layer_labels") / "labels.json").read_text()))
    # the vehicles' and the events' models (layers 12 and 13), and the events' list
    idx["models"] = {"file": "models.json", "mesh": "models.bin"}
    idx["events"] = {"file": "events.json"}
    # the landmark cutaways: a small layer of its own above layer 5 (its tiles under cutaways/<landmark>/), shown
    # only while the viewer's cutaway toggle is on
    os.symlink(ctx.dep("layer_cutaways") / "tiles", ctx.out / "cutaways")
    idx["cutaways"] = json.loads((ctx.dep("layer_cutaways") / "tiles" / "index.json").read_text())
    idx["light"] = json.loads((ctx.dep("layer_light") / "light.json").read_text())
    if "page" in idx["light"]:
        os.symlink(ctx.dep("layer_light") / "shadows", ctx.out / "shadows")
    idx["night"] = json.loads((ctx.dep("layer_night") / "night.json").read_text())
    if "grid" in idx["night"]:
        os.symlink(ctx.dep("layer_night") / "windows", ctx.out / "windows")
    idx["flow"] = json.loads((ctx.dep("layer_flow") / "flow.json").read_text())
    from v2.config import CONFIG
    idx["config"] = json.loads((CONFIG / "light.json").read_text())
    idx["palette"] = json.loads((CONFIG / "palette.json").read_text())
    # an area painted from its photos has its own light and ink (light.json "painted"; specs/photo-paint.md)
    painted = idx["config"].pop("painted", {})
    if sc.paint is not None or sc.index.get("obj_preview"):
        for part in ("look", "sun"):
            idx["config"][part].update(painted[part])
        idx["palette"]["ink"]["outline"]["rgb"] = painted["outline"]
    idx["polygon_en"] = [list(map(lambda v: round(v, 2), p)) for p in sc.polygon.exterior.coords]
    # the big files the viewer reads whole, also deflated beside themselves (<name>.z): 11 MB of the first visit's
    # 35 MB is these, and a static host sends a .bin or a .json as it is (the owner, 3 Dec 2026: "you have to wait
    # for a lot of things to load"). The viewer reads the .z of those named in idx["packed"].
    import zlib
    idx["packed"] = []
    for f in ("transit.json", "vehicles.json", "models.bin", "windows.bin", "lamps.bin", "labels.json", "events.json", "tunnels.json", "models.json"):
        src = ctx.out / f
        if src.exists():
            (ctx.out / (f + ".z")).write_bytes(zlib.compress(src.read_bytes(), 9))
            idx["packed"].append(f)
    ctx.write_json("index.json", idx)
    return {"layers": list(idx["layers"]), "levels": idx["levels"], "extent_px": idx["extent_px"]}
