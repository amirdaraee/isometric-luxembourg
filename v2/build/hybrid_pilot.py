"""Private hybrid comparison on two isolated square builds (specs/obj.md)."""
import json
from pathlib import Path
import subprocess
import sys

import numpy as np
from PIL import Image, ImageDraw
from scipy import ndimage as nd
import shapely as sh

from v2.config import REPO, params, raw_dir
from v2.data.scene import buildings, front_reader as fr, wallphotos
from v2.data.scene.frames import wall_frame


def current(stage):
    root = REPO / "data/v2/square" / stage
    marker = json.loads((root / "current.json").read_text())
    if marker["status"] != "ok":
        raise RuntimeError(stage)
    return root / marker["folder"]


def project(folder, model, index, center, dz):
    """Use the exact ACT wall frames and coordinates for both photo sources."""
    blds = buildings.load(current("scene_buildings"))
    fps = list(buildings.footprints(blds))
    tree = sh.STRtree(fps)
    p = params()["wall_chances"]
    walls = []
    for bi, (b, fp) in enumerate(zip(blds, fps)):
        for w in b["walls"]:
            frame = wall_frame(w["ring"], np.array(fp.centroid.coords[0]), fp)
            if frame is None:
                continue
            o, u, n, poly, length, z, flat = frame
            h = poly.bounds[3]
            if flat > .5 or not 3 <= length <= 70 or h < p["least_height_m"]:
                continue
            op = wallphotos.openness(frame, tree, fps, bi, p)
            if op < p["min_open"]:
                continue
            walls.append(dict(building=b["id"], wall=w["id"], base=[[*o, z], [*(o+length*u), z]],
                              normal=list(n), length=length, height=h, dz=dz, polygon=list(poly.exterior.coords)))
    folder.mkdir()
    (folder / "walls.json").write_text(json.dumps(walls, allow_nan=False))
    print(len(blds), "buildings", len(walls), "wall frames", flush=True)
    subprocess.run([str(REPO / "pipeline/.venv/bin/python"), "-m", "v2.bakeoff.obj.source", "sample",
                    str(model), str(index), str(folder), *map(str, center), "190"], check=True)


def inputs(folder):
    walls = json.loads((folder / "walls.json").read_text())
    batch, good = {}, []
    for i, w in enumerate(walls):
        img = np.asarray(Image.open(folder / f"wall{i}.png").convert("RGB"))
        mask = Image.new("1", (img.shape[1], img.shape[0]))
        ImageDraw.Draw(mask).polygon([(x*fr.PPM, (w["height"]-y)*fr.PPM) for x, y in w["polygon"]], fill=1)
        inside = np.asarray(mask, bool)
        valid = inside & (img.max(2) > 0)
        if not inside.any() or valid.sum() < .9 * inside.sum():
            continue
        if fr.leaves(img)[valid].mean() >= params()["openings"]["tree_most"]:
            continue
        good.append(i)
        batch[f"x{i}"] = fr.normal(img, valid).astype("f2")
        batch[f"m{i}"] = valid
        if len(batch) >= 48:
            np.savez(folder / f"in_{i:05}.npz", **batch)
            batch = {}
    if batch:
        np.savez(folder / f"in_{len(walls):05}.npz", **batch)
    print(len(good), "usable projections", flush=True)
    (folder / "usable.json").write_text(json.dumps(good))
    subprocess.run([fr.torch_python(), "-I", str(Path(fr.__file__).with_name("front_reader_net.py")),
                    "read", str(fr.WEIGHTS), str(folder)], check=True)


def sharpness(img, mask):
    """Contrast-normalised edge energy, a diagnostic only."""
    x = wallphotos.lum(img.astype(float))
    return round(float(np.std(nd.laplace(nd.gaussian_filter(x, .6))[mask]) / max(np.std(x[mask]), 10)), 4)


def pair(folder):
    walls = json.loads((folder / "walls.json").read_text())
    usable = json.loads((folder / "usable.json").read_text())
    ids = {(walls[i]["building"], walls[i]["wall"], round(walls[i]["length"], 2)): i for i in usable}
    blds = buildings.load(current("scene_buildings"))
    p = dict(params()["wall_chances"], min_len_m=2.9, min_height_m=2)
    scores = {}
    for b, items, _, _ in wallphotos.per_building(blds, raw_dir()/buildings.BATI, p, ppm=fr.PPM):
        for k, img, mask, length, _ in items:
            key = b["id"], b["walls"][k]["id"], round(length, 2)
            if key not in ids:
                continue
            i = ids[key]
            with Image.open(folder / f"wall{i}.png") as photo:
                if max(abs(x-y) for x, y in zip(img.shape[:2], photo.size[::-1])) > 1:
                    continue
                other = np.array(photo.resize((img.shape[1], img.shape[0])))
            valid = nd.binary_erosion((other.max(2) > 0) & mask, iterations=4)
            if valid.sum() < 100:
                continue
            Image.fromarray(np.where(mask[:, :, None], img, 0)).save(folder / f"state{i}.png")
            scores[i] = [sharpness(img, valid), sharpness(other, valid),
                         np.median(img[valid], 0).tolist(), np.median(other[valid], 0).tolist()]
    (folder / "scores.json").write_text(json.dumps(scores))


if __name__ == "__main__":
    from v2.data.geo import area_polygon
    if area_polygon("square").intersects(area_polygon("test")):
        raise SystemExit("Use an isolated square outside the approved test area")
    root = REPO / "candidate"
    project(root, Path(sys.argv[1]), Path(sys.argv[2]), list(map(float, sys.argv[3:5])), float(sys.argv[5]))
    inputs(root)
    pair(root)
