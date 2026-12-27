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
        rgb = np.percentile(good, 72, axis=0)
        # Discard the captured light. Match hue to the illustrated wall palette.
        s = np.array(params()["photo_paint"]["settle"]["art"]["walls"])
        chroma = rgb - rgb.mean()
        if rgb[2] - rgb[0] < 27 and rgb[2] > rgb[0]:
            chroma *= 0.2
        target = np.clip(rgb.mean() * 0.5 + 128, 155, 241) + 1.55 * chroma
        w["paint_rgb"] = s[np.argmin(np.linalg.norm(s - target, axis=1))].tolist()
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
        result = s.fn(Ctx(area, out, s.params_for(area), deps, 1))
        print(result, flush=True)
        write(out / "ready", result)


if __name__ == "__main__":
    folder = Path(sys.argv[1]).resolve()
    if sys.argv[3:] == ["prepare"]:
        prepare(folder, sys.argv[2])
    else:
        draw(folder, sys.argv[2], sys.argv[3:])
