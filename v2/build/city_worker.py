"""Private front-view worker for the checked commune snapshot (specs/away.md)."""
from concurrent.futures import ThreadPoolExecutor
import hashlib
import json
import os
from pathlib import Path
import shutil
import subprocess
import sys
import time

from v2.build import archive, away
from v2.build.city_inputs import read
from v2.config import REPO, v2_data

WORK = Path("/work")
APPROVED = "b3e544030ee15fc6a30b68b8fbfbdb55bccf86001b9d7f58a4e637d1c251a463"
INDEX = "1623ab2bc741bd2688a77462105da8e307993ca68b42e144433b9074aa10bf43"


def restore(client, bucket, key):
    def get(digest):
        for attempt in range(5):
            try:
                with client.get_object(Bucket=bucket, Key="private-v2/city/inputs/" + digest)["Body"] as f:
                    blob = f.read()
                if hashlib.sha256(blob).hexdigest() != digest:
                    raise ValueError("Bad input")
                return blob
            except Exception:
                if attempt == 4:
                    raise
                time.sleep(2**attempt)

    m = json.loads(get(key))
    path = WORK / "inputs.bin"
    with path.open("w+b") as f:
        def copy(pair):
            i, digest = pair
            blob = get(digest)
            if os.pwrite(f.fileno(), blob, i*m["limit"]) != len(blob):
                raise IOError("Short write")
        with ThreadPoolExecutor(5) as pool:
            list(pool.map(copy, enumerate(m["chunks"])))
        if f.seek(0, 2) != m["size"]:
            raise ValueError("Truncated snapshot")
        for name, (start, size) in m["files"].items():
            if not name.startswith("data/") or ".." in Path(name).parts:
                raise ValueError(name)
            p = REPO / name
            p.parent.mkdir(parents=True, exist_ok=True)
            f.seek(start)
            with p.open("xb") as out:
                while size:
                    chunk = f.read(min(size, 8 << 20))
                    if not chunk:
                        raise EOFError(name)
                    out.write(chunk)
                    size -= len(chunk)
    path.unlink()
    original = read(next(v2_data().glob("commune/scene/*/scene.json")))["parts"]["terrain"]["folder"].split("/data/v2/")[0]
    if not original.startswith("/"):
        raise ValueError("Missing origin")
    for p in v2_data().glob("*/*/*/manifest.json"):
        for name in ("manifest.json", "scene.json"):
            q = p.parent / name
            if q.exists():
                q.write_bytes(q.read_bytes().replace(original.encode(), str(REPO).encode()))


def plan(g, inputs, folders):
    result = []
    first = ["scene_groundcover", "check_groundcover", "scene"]
    order = g.order(["g3"])
    names = first + [n for n in order if n.startswith("layer_") or n == "release"]
    names += [n for n in order if n not in names and (n.startswith("check_") or n in ("g1", "g3"))
              and (n not in folders or "scene" in g.stages[n].deps)]
    for name in names:
        s = g.stages[name]
        j = dict(stage=name, params=s.params_for("commune"), code=away.module_source_hash(away.modules(s)),
                 deps={d: folders[d] for d in s.deps}, raw=[])
        key = hashlib.sha256(json.dumps([inputs, APPROVED, j], sort_keys=True).encode()).hexdigest()
        folders[name] = f"commune/{name}/{key[:12]}"
        result.append(dict(j, key=key, folder=folders[name]))
    return result


def seed(j):
    import numpy as np
    from v2.layers.common import pack_bin, unpack_bin, BUILDING_CLASSES, CLASS, LINE
    from v2.layers.tiles import _sums
    from v2.data.scene.scene import part
    from v2.config.camera import px_to_en
    from v2.data.geo import area_polygon
    from shapely.geometry import MultiPoint
    folder = WORK / "approved/buildings"
    ids = read(REPO / "approved-ids.json")
    city = part(v2_data() / j["deps"]["scene"], "buildings")
    numbers = {b["id"]: i for i, b in enumerate(read(city / "buildings.json")["buildings"])}
    lookup = np.array([numbers.get(k, -1) for k in ids])
    area = area_polygon("test")
    out = (v2_data() / j["folder"]).with_suffix(".part")
    tiles = out / "tiles/0"
    receipts = out.with_suffix(".receipts")
    tiles.mkdir(parents=True, exist_ok=True)
    receipts.mkdir(exist_ok=True)
    for name, depth in read(folder/"index.json")["tiles"]["0"].items():
        x, y = map(int, name.split("_"))
        corners = [(float(e), float(n)) for i in [x, x+1] for k in [y, y+1] for z in [200, 400]
                   for e, n in [px_to_en(i*512/LINE, k*512/LINE, z)]]
        if not area.contains(MultiPoint(corners).convex_hull):
            continue
        src = folder / "0"
        a = unpack_bin((src / (name+".i.bin")).read_bytes(), (512, 512), np.uint32).copy()
        mask = a != 0
        if not np.isin(a[mask] & 255, [CLASS[c] for c in BUILDING_CLASSES]).all():
            continue
        mapped = lookup[a[mask] >> 8]
        if (mapped < 0).any():
            continue
        a[mask] = (mapped << 8) | (a[mask] & 255)
        for ext in (".c.webp", ".g.bin", ".k.bin"):
            shutil.copyfile(src/(name+ext), tiles/(name+ext))
        (tiles/(name+".i.bin")).write_bytes(pack_bin(a))
        (receipts/name).write_text(json.dumps(dict(depth=depth, files=_sums(tiles, name))))
    count = len(list(receipts.iterdir()))
    print("Approved interior building tiles", count, flush=True)
    if not count:
        raise ValueError("No matching approved tiles")


def execute(j):
    from v2.build.stages import graph
    if j["stage"] == "layer_buildings":
        seed(j)
    away.run(graph(), dict(area="commune", send=[], stages=[j]), workers=int(os.environ["V2_WORKERS"]))


def run():
    from v2.build.stages import graph
    client = archive.client_for(os.environ["R2_ENDPOINT"])
    bucket = os.environ["R2_PRIVATE_BUCKET"]
    pod = os.environ["RUNPOD_POD_ID"]
    prefix = "private-v2/city/runs/" + pod
    log = WORK / "draw.log"
    progress = dict(pod=pod, done={}, failed=[], started=time.time(), inputs=os.environ["CITY_INPUTS"])
    def status(phase):
        progress.update(phase=phase, time=time.time(), free=shutil.disk_usage(WORK).free)
        client.put_object(Bucket=bucket, Key=prefix+"/progress.json", Body=json.dumps(progress).encode())
        print(phase, flush=True)
    try:
        status("download")
        restore(client, bucket, progress["inputs"])
        folders = {p.parent.parent.name: str(p.parent.relative_to(v2_data()))
                   for p in v2_data().glob("*/*/*/manifest.json")}
        jobs = plan(graph(), progress["inputs"], folders)
        status("approved")
        base = "private-v2/approved/" + APPROVED
        if archive.sha(client.get_object(Bucket=bucket, Key=base+"/complete.json")["Body"]) != INDEX:
            raise ValueError("Approved archive differs")
        archive.download(client, bucket, base, WORK/"approved")
        for j in jobs:
            name = j["stage"]
            status(name)
            (WORK/"stage.json").write_text(json.dumps(j))
            with log.open("ab") as out:
                proc = subprocess.Popen([sys.executable, "-u", "-m", "v2.build.city_worker", "stage"],
                                        stdout=out, stderr=subprocess.STDOUT)
                while proc.poll() is None:
                    try:
                        proc.wait(60)
                    except subprocess.TimeoutExpired:
                        receipts = (v2_data()/j["folder"]).with_suffix(".receipts")
                        progress["receipts"] = sum(1 for _ in receipts.glob("*"))
                        status(name)
            if proc.returncode:
                progress["failed"].append(name)
                if "archive" not in progress:
                    raise RuntimeError(name)
                continue
            folder = v2_data()/j["folder"]
            progress["done"][name] = read(folder/"manifest.json")["seconds"]
            if name == "release":
                status("archiving")
                progress["archive"] = archive.upload(client, bucket, prefix+"/candidate", folder)
        status("checks_failed" if progress["failed"] else "verified")
    except BaseException as e:
        progress["error"] = type(e).__name__
        progress["at"] = progress.get("phase")
        status("failed")
        raise
    finally:
        if log.exists():
            client.upload_file(str(log), bucket, prefix+"/draw.log")


if __name__ == "__main__":
    if len(sys.argv) > 1:
        execute(read(WORK/"stage.json"))
    else:
        run()
