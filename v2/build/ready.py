"""Offline inputs for the private commune build, specs/checks.md. No scene or tile build."""
import argparse
import csv
import json
from pathlib import Path
import shutil
import subprocess
import zipfile

from PIL import Image

from v2.build.stages import graph
from v2.config import params, raw_dir, v1_work, v2_data, V2, REPO
from v2.data.fetch import details
from v2.data.fetch.ortho import tiles_over
from v2.data.geo import area_polygon, to_ll_geom
from v2.data.scene import buildings, front_reader


def archive(path):
    with zipfile.ZipFile(path) as z:
        bad = z.testzip()
        if bad or not z.namelist():
            raise ValueError(f"{path}: damaged or empty archive {bad}")
        return len(z.namelist())


def check_gap(source, start, stop):
    source.seek(start)
    tail = b"\n"
    while source.tell() < stop:
        buf = source.read(min(stop - source.tell(), 1024 * 1024))
        if not buf or b"\nf " in tail + buf or b"\nf\t" in tail + buf:
            raise ValueError(f"Incomplete mesh index at {start}")
        tail = buf[-2:]


def check_gtfs(folder):
    with zipfile.ZipFile(folder.parent / "gtfs.zip") as z:
        for name in ("routes.txt", "calendar.txt", "calendar_dates.txt", "trips.txt", "shapes.txt"):
            with z.open(name) as reference, (folder / name).open("rb") as extracted:
                while True:
                    chunk = reference.read(1024 * 1024)
                    if chunk != extracted.read(1024 * 1024):
                        raise ValueError(f"GTFS mismatch: {name}")
                    if not chunk:
                        break


def model(root, index):
    obj = root / "model.obj"
    length = obj.stat().st_size
    with index.open() as stream, obj.open("rb") as source:
        if stream.readline().split() != [str(obj.stat().st_size), str(obj.stat().st_mtime_ns)]:
            raise ValueError("Changed OBJ, rebuild mesh index")
        end, blocks = 0, 0
        for line in stream:
            start, size, _, _ = line.split()
            if int(start) < end or int(size) <= 0 or int(start) + int(size) > length:
                raise ValueError(f"Invalid material range {blocks}")
            # The index skips materials with vertices but no faces.
            if int(start) > end:
                check_gap(source, end, int(start))
            end = int(start) + int(size)
            blocks += 1
        check_gap(source, end, length)
        if not blocks:
            raise ValueError("Incomplete mesh index")
    with (root / "texture-map.csv").open() as f:
        names = set()
        for row in csv.DictReader(f):
            p = root / row["organized_texture"]
            if p.stat().st_size != int(row["bytes"]):
                raise ValueError(f"Bad texture length {p}")
            names.add(Path(row["original_texture"]).stem)
    with (root / "model.mtl").open() as f:
        materials = {line.split()[1] for line in f if line.startswith("newmtl ")}
    if not materials or materials - names:
        raise ValueError(f"Missing material mappings: {len(materials - names)}")
    return dict(blocks=blocks, textures=len(names), bytes=obj.stat().st_size)


def check(root):
    g = graph()
    checked = {"street_details": details.fetch(offline=True)[1]}
    check_gtfs(raw_dir() / params()["transit"]["gtfs_dir"])
    checked["transit_extract"] = "matches archive"
    for stage in g.stages.values():
        if stage.kind != "fetch":
            continue
        d = g.folder(stage.name, "commune")
        m = json.loads((d / "manifest.json").read_text())
        if m["status"] != "ok" or m["key"] != g.key(stage.name, "commune")[0] or not m["files"]:
            raise ValueError(stage.name)
        size = 0
        for name in m["files"]:
            path = d / name
            size += path.stat().st_size
            if path.suffix == ".npz":
                archive(path)
            elif path.suffix == ".json":
                data = json.loads(path.read_text())
                if not data or ("elements" in data and len(data["elements"]) != m["summary"]["elements"]):
                    raise ValueError(path)
        if size != m["bytes"]:
            raise ValueError(f"Size mismatch in {stage.name}")
        checked[stage.name] = m["summary"]
        print(stage.name, "ok", flush=True)
    for name in g.order(["g0", "release"]):
        g.key(name, "commune")
    for path in (raw_dir() / buildings.BATI, raw_dir() / params()["transit"]["gtfs_dir"] / "../gtfs.zip",
                 v1_work() / "buildings.npz", v1_work() / "terrain.npz",
                 front_reader.WEIGHTS, V2 / "data/structures/fronts_reader.npz"):
        checked[str(path.name)] = archive(path)
        print(path.name, "CRC ok", flush=True)
    for layer in ("groundcover", "roofs"):
        p = params()[layer]
        z = int(p["zoom"])
        folder = raw_dir() / p["ortho_dir"] / str(z)
        if str(folder) in checked:
            continue
        tiles = tiles_over(to_ll_geom(area_polygon("commune").buffer(80)), z)
        for x, y in tiles:
            with Image.open(folder / f"{x}_{y}.jpg") as im:
                if im.size != (256, 256):
                    raise ValueError((x, y))
                im.load()
        checked[str(folder)] = len(tiles)
        print(len(tiles), "orthophoto tiles decoded", flush=True)
    checked["obj"] = model(root, v2_data() / "obj-review/mesh.idx")
    print(checked["obj"], flush=True)
    py = front_reader.torch_python()
    subprocess.run([py, "-I", "-c", """from transformers import Owlv2ForObjectDetection, Owlv2Processor
for cls in (Owlv2ForObjectDetection, Owlv2Processor):
    cls.from_pretrained('google/owlv2-base-patch16-ensemble', local_files_only=True)
"""], check=True)
    subprocess.run([str(REPO / "pipeline/.venv/bin/python"), "-c",
                    "import moderngl, cv2; moderngl.create_standalone_context(require=410).release()"], check=True)
    checked["reader"] = "offline load ok"
    checked["paint"] = "OpenGL ok"
    checked["local_free_bytes"] = shutil.disk_usage(v2_data()).free
    return checked


if __name__ == "__main__":
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("model", type=Path)
    ap.add_argument("report", type=Path)
    args = ap.parse_args()
    result = check(args.model)
    args.report.write_text(json.dumps(result, indent=2))
    print("Source checks passed")
