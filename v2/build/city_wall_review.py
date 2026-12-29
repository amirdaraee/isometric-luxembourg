"""Resumable OBJ survey of the entire private city, specs/obj.md."""
import argparse
from collections import defaultdict
import csv
import hashlib
import json
from pathlib import Path
import subprocess
import sys

import numpy as np


def prepare(root):
    from v2.build.building_review import items
    from v2.build.city_inputs import current

    inventory = {r["id"]: r for r in csv.DictReader((root.parent/"review/audit.csv").open(encoding="utf-8-sig"))}
    batches = defaultdict(list)
    for w in items(current("scene_facades")/"facades.json", "walls.item"):
        if w["party"] or w["length"] < 3 or w["height"] < 2.5:
            continue
        row = inventory[w["building"]]
        a, b = np.array(w["base"])[:, :2]
        x, y = np.floor((a+b)/640).astype(int)*320+160
        wall = {k: w[k] for k in ("building", "wall", "base", "normal", "length", "height")}
        rects = [d["r"] for d in w.get("drawn", []) if d["kind"] in ("window", "band")]
        area = sum((c-a)*(d-b) for a,b,c,d in rects)
        wall.update(dz=1.15, openings=len(rects), floor=w.get("floor_m"),
                    protected=row["protected"]=="True", share=round(area/(w["length"]*w["height"]), 3))
        batches[int(x), int(y)].append(wall)
    def priority(pos):
        x, y = pos
        return (x-78330)**2+(y-76450)**2
    jobs = []
    for x, y in sorted(batches, key=priority):
        walls = batches[x, y]
        data = json.dumps(walls, separators=(",", ":")).encode()
        key = f"{x}-{y}-"+hashlib.sha256(data).hexdigest()[:16]
        folder = root/key
        folder.mkdir(exist_ok=True, parents=True)
        (folder/"walls.json").write_bytes(data)
        jobs.append(key)
    (root/"queue.json").write_text(json.dumps(jobs))
    print(len(jobs), "patches", sum(map(len,batches.values())), "eligible walls", flush=True)


def analyse(rgb, w):
    from v2.build.landmark_grid import measure

    valid = rgb.max(2)>15
    result = measure(rgb)
    flags = []
    if valid.mean() < .7:
        return dict(result, flags=["limited coverage"])
    tone = np.percentile(rgb[valid], 75, axis=0)
    result["upper_rgb"] = tone.round().astype(int).tolist()
    if result.get("rows"):
        step = result["rows"]["period"]
        if not w["openings"]:
            flags.append("rhythm on blank wall")
        if w["floor"] and abs(w["floor"]-step) > .55:
            flags.append("floor spacing")
    if result["pattern"]!="uncertain" and w["share"]<.3:
        flags.append("check framing")
    if tone.max()-tone.min() > 25:
        flags.append("check colour")
    return dict(result, flags=flags)


def patch(root, model, key):
    import pyproj
    from v2.bakeoff.obj.source import sample

    folder = root/key
    x, y = map(int,key.split("-")[:2])
    walls = json.loads((folder/"walls.json").read_bytes())
    radius = int(np.ceil(max(abs(v[i]-c) for w in walls for v in w["base"]
                             for i,c in enumerate((x,y)))))+8
    lon, lat = pyproj.Transformer.from_crs(2169,4326,always_xy=True).transform(x,y)
    readings = []
    def collect(i, photo):
        if i != len(readings):
            raise ValueError("Missing wall")
        readings.append(analyse(np.asarray(photo), walls[i]))
    sample(model, root.parent.parent/"v2/obj-review/mesh.idx", folder, lon, lat, radius, collect=collect)
    if len(readings)!=len(walls):
        raise ValueError("Partial patch")
    tmp = folder/"report.partial"
    tmp.write_text(json.dumps(readings, separators=(",", ":")))
    tmp.replace(folder/"report.json")


def run(root, model, python):
    jobs = json.loads((root/"queue.json").read_text())
    for i, key in enumerate(jobs):
        if (root/key/"report.json").is_file():
            continue
        if not model.is_dir():
            raise FileNotFoundError(model)
        print(i+1, len(jobs), key, flush=True)
        result = subprocess.run([str(python), "-m", "v2.build.city_wall_review", str(root), str(model), "--patch", key])
        if result.returncode:
            print("Incomplete", key, flush=True)


if __name__ == "__main__":
    p = argparse.ArgumentParser()
    p.add_argument("root", type=Path)
    p.add_argument("model", type=Path)
    p.add_argument("--patch")
    p.add_argument("--python", type=Path, default=Path("pipeline/.venv/bin/python"))
    a = p.parse_args()
    if a.patch:
        patch(a.root, a.model, a.patch)
    else:
        if not (a.root/"queue.json").exists():
            prepare(a.root)
        run(a.root, a.model, a.python)
        from v2.build.city_wall_report import report
        result = report(a.root)
        if result["patches"] != result["total"]:
            raise SystemExit("Incomplete survey. Resume the same command.")
