"""Private preview with v2's own building, buffer, light and night layers (specs/obj.md)."""

import json
import sys
from pathlib import Path

import numpy as np
import shapely as sh
from PIL import Image

from v2.bakeoff.obj.scene import current
from v2.build.graph import Ctx
from v2.build.stages import graph
from v2.config import params, CONFIG
from v2.data.scene import front_reader as fr


def write(path, obj):
    path.write_text(json.dumps(obj, allow_nan=False))


def roofs(folder):
    """Match the median roof texture to a v2 covering without retaining any captured shadow."""
    from v2.layers.art_a import ROOFS

    palette = json.loads((CONFIG / "palette.json").read_text())["buildings"]
    keys = [key for key, _, _ in ROOFS]
    colors = np.array([palette[key]["rgb"] for key in keys])
    plan = np.load(folder / "plan.npz")
    rgb = plan["rgb"]
    e, n = plan["en"] - len(rgb) / 8
    out = {}
    for block in json.loads((folder / "buildings.json").read_text())["buildings"]:
        shell, *holes = block["footprint"][0]
        poly = sh.Polygon(shell, holes).buffer(-1)
        if poly.is_empty:
            continue
        x, y, X, Y = poly.bounds
        j, i = np.mgrid[y:Y:1, x:X:1]
        keep = sh.contains_xy(poly, i, j)
        if not keep.any():
            continue
        pixels = rgb[((j[keep] - n) * 4).astype(int), ((i[keep] - e) * 4).astype(int)]
        color = np.median(pixels, axis=0)
        which = int(np.argmin(np.linalg.norm(colors - color, axis=1)))
        out[block["id"]] = {"roof": keys[which]}
    write(folder / "roofs.json", {"roofs": out})


def paint(pixels):
    rgb = np.percentile(pixels, 72, axis=0)
    palette = np.array(params()["photo_paint"]["settle"]["art"]["walls"])
    chroma = rgb - rgb.mean()
    if 0 < rgb[2] - rgb[0] < 27:
        chroma *= 0.2
    target = np.clip(rgb.mean() * 0.5 + 128, 155, 241) + 1.55 * chroma
    return palette[np.argmin(np.linalg.norm(palette - target, axis=1))].tolist()


def bands(im):
    """Look for sustained changes between adjacent two-metre strips, ignoring gaps."""
    from scipy.signal import find_peaks

    width = im.shape[1]
    if width < 128:
        return []
    valid = im.max(2) > 0
    values = np.where(valid[:, :, None], im, np.nan)
    columns = np.zeros((width, 3))
    ok = valid.mean(0) >= 0.6
    columns[ok] = np.nanpercentile(values[:, ok], 72, axis=0)
    sums = np.vstack((np.zeros(3), columns.cumsum(0)))
    means = (sums[32:] - sums[:-32]) / 32
    change = np.linalg.norm(means[32:] - means[:-32], axis=1)
    change[np.convolve(~ok, np.ones(64), mode="valid") > 0] = 0
    cuts = find_peaks(change, height=32, distance=64)[0] + 32
    edges = [0, *(int(x) for x in cuts if 64 <= x <= width - 64), width]
    if len(edges) == 2:
        return []
    strips = []
    for a, b in zip(edges, edges[1:]):
        samples = im[:, a:b][valid[:, a:b]]
        if not len(samples):
            return []
        color = paint(samples)
        if not strips or strips[-1][1] != color:
            strips.append([a / 16, color])
    return strips if len(strips) > 1 else []


def prepare(folder, area):
    if any(folder.glob("in_*.npz")):
        raise ValueError("Wait for the front reader to finish")
    walls = json.loads((folder / "walls.json").read_text())
    seen = 0
    for z in sorted(folder.glob("out_*.npz")):
        with np.load(z) as data:
            for k, q in data.items():
                w = walls[int(k[1:])]
                prob = q.astype("f4") / 255
                boxes = fr.boxes(prob)
                sure = fr.sureness(prob, boxes)
                if sure >= fr.card()["least_sure"] and boxes:
                    w.update(windows=[b[:4] for b in boxes], source="reader", sure=sure)
                    seen += 1
    print(seen, "confident fronts", flush=True)
    for i, w in enumerate(walls):
        path = folder / f"wall{i}.png"
        if not path.exists():
            continue
        im = np.asarray(Image.open(path))
        good = im[im.max(2) > 0]
        if len(good) < im.shape[0] * im.shape[1] * 0.6:
            continue
        w["paint_rgb"] = paint(good)
        if strips := bands(im):
            w["paint_bands"] = strips
    write(folder / "facades.json", dict(walls=walls))
    scene = json.loads((current(area, "scene") / "scene.json").read_text())
    for k in ("fronts", "roofs", "photo_paint"):
        scene["parts"].pop(k, None)
    roofs(folder)
    for k in ("buildings", "facades", "roofs"):
        scene["parts"][k] = {"folder": str(folder)}
    scene["obj_preview"] = True
    write(folder / "scene.json", scene)


def draw(folder, area, names):
    g = graph()
    prior = json.loads((current(area, "release") / "manifest.json").read_text())
    deps = {k: Path(v["folder"]) for k, v in prior["deps"].items()}
    deps["scene"] = folder
    # Cutaways are tied to the original building IDs and cannot be reused.
    empty = folder / "no_cutaways" / "tiles"
    empty.mkdir(parents=True, exist_ok=True)
    write(empty / "index.json", dict(files=[], k={}, opening_k=[], classes={}, landmarks={}))
    deps["layer_cutaways"] = empty.parent
    for name in ("fetch_osm_ground", "fetch_osm_transport"):
        deps[name] = g.folder(name, area)
    for name in (
        "layer_light",
        "layer_night",
        "layer_ground",
        "layer_transport",
        "layer_trees",
        "layer_trees_bare",
        "layer_buildings",
        "layer_buffers",
        "layer_far",
        "layer_far_bare",
        "release",
    ):
        out = folder / name
        deps[name] = out
        if names and name not in names:
            continue
        if (out / "ready").exists():
            continue
        print(name, flush=True)
        s = g.stages[name]
        out.mkdir(exist_ok=True)
        result = s.fn(Ctx(area, out, s.params_for(area), deps, 2))
        print(result, flush=True)
        write(out / "ready", result)


def check(folder, area):
    """Run the same geometric and tile checks on the isolated release."""
    g = graph()
    deps = {name: g.folder(name, area) for name in ("fetch_osm_ground", "fetch_osm_transport")}
    deps.update(scene=folder, release=folder / "release")
    failed = []
    for name in ("check_heightmap", "check_layers", "check_seams"):
        stage = g.stages[name]
        out = folder / name
        out.mkdir(exist_ok=True)
        result = stage.fn(Ctx(area, out, stage.params_for(area), deps, 1))
        (out / "results.json").write_text(json.dumps(result, default=str))
        print(name, result["passed"], flush=True)
        if not result["passed"]:
            failed.append(name)
            for line in result["lines"]:
                if line.startswith("FAIL"):
                    print(line)
    if failed:
        raise SystemExit(", ".join(failed))


if __name__ == "__main__":
    folder = Path(sys.argv[1]).resolve()
    if sys.argv[3:] == ["prepare"]:
        prepare(folder, sys.argv[2])
    elif sys.argv[3:] == ["check"]:
        check(folder, sys.argv[2])
    else:
        draw(folder, sys.argv[2], sys.argv[3:])
