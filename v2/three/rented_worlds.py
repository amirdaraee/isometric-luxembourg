"""The worlds of the city's neighbours made on a rented machine (spec: v2/docs/specs/neighbours.md; the money's rules: away.md).

    python -m v2.three.rented_worlds pack findel north east ...            here: code and scenes to the private bucket
    python -m v2.three.rented_worlds launch <name> --hours 6 --cap 7.7     here: rent the machine (only after the owner's yes)
    python -m v2.three.rented_worlds status <machine>                      here: how far it is
    python -m v2.three.rented_worlds take <machine> north                  here: a finished world
    python -m v2.three.rented_worlds run                                   there

Made as the city's was (rented.py), one area after another in the order packed; each world is sent when it is done, so a
run that must stop loses one at most, and a part that fails does not stop the others. The paint's surfaces are made here beforehand: they need the photos and a screen."""
from __future__ import annotations

import argparse
import hashlib
import io
import json
import os
import shutil
import subprocess
import sys
import tarfile
import time
from pathlib import Path

from v2.data import neighbours

neighbours.settle()

from v2.config import REPO, params, raw_dir, v2_data                                                   # noqa: E402
from v2.three import rented, rented_read                                                                # noqa: E402

PREFIX = rented_read.PREFIX
BOOT = """import hashlib,os,tarfile,json,sys,boto3
os.environ.update(json.loads(os.environ.pop('RENDER_CONFIG')))
c=boto3.client('s3',endpoint_url=os.environ['R2_ENDPOINT'],region_name='auto')
os.makedirs('/work/repo',exist_ok=True)
c.download_file(os.environ['R2_PRIVATE_BUCKET'],'%s/bundles/'+os.environ['BUNDLE'],'/work/bundle.tar')
with open('/work/bundle.tar','rb') as f: assert hashlib.file_digest(f,'sha256').hexdigest()==os.environ['BUNDLE']
tarfile.open('/work/bundle.tar').extractall('/work/repo',filter='data')
os.remove('/work/bundle.tar')
os.chdir('/work/repo')
os.execvp(sys.executable,[sys.executable,'-u','-m','v2.three.rented_worlds','run'])
""" % PREFIX
HERE = REPO / "scenes.json"


def scene_of(area):
    from v2.three.export import newest
    return newest(area, "scene", "scene.json").parent


def painted(area):
    """The paint's surfaces of an area (export.paint_planes), made here."""
    from types import SimpleNamespace

    from v2.three.export import paint_planes
    f = scene_of(area)
    part = Path(json.loads((f / "scene.json").read_text())["parts"]["photo_paint"]["folder"])
    return paint_planes(SimpleNamespace(paint=True, part=lambda name: part, folder=f), v2_data() / area, lambda *s: print(area, *s, flush=True)).parent


def needs(area):
    """The folders a world is made from."""
    from v2.build.away import parts_of
    from v2.three.export import newest
    neighbours.release(area)
    f = scene_of(area)
    shared = [newest("_shared", a, b).parent for a, b in (("fetch_osm_ground", "ground.json"), ("fetch_osm_transport", "transport.json"))]
    return [str(p.relative_to(v2_data())) for p in (f, painted(area), *shared)] + parts_of(f)


def pack(areas):
    from v2.bakeoff.obj.pack import client
    from v2.build import away
    s3, bucket = client()
    send = sorted({d for a in areas for d in needs(a)})
    at = v2_data() / "packed.tar"
    with tarfile.open(at, "w") as tar:
        names = subprocess.run(["git", "ls-files", "-co", "--exclude-standard", "v2"], cwd=REPO, capture_output=True, text=True, check=True).stdout.split("\n")
        for n in sorted(n for n in names if n and not n.startswith(("v2/web/", "v2/docs/")) and (REPO / n).is_file()):
            tar.add(REPO / n, arcname=n)
        g = (raw_dir() / params()["transit"]["gtfs_dir"]).resolve()
        for p in sorted(q for q in g.rglob("*") if q.is_file()):
            tar.add(p, arcname=str((raw_dir() / params()["transit"]["gtfs_dir"]).relative_to(REPO) / p.relative_to(g)))
        for a in areas:
            r = v2_data() / a / "release"
            for p in sorted(q for q in r.rglob("*") if q.is_file()):
                tar.add(p.resolve(), arcname=str(p.relative_to(REPO)))
        f = io.BytesIO()
        away.send({"send": send}, f)
        f.seek(0)
        with tarfile.open(fileobj=f) as inner:
            for m in inner:
                m.name, b = str(v2_data().relative_to(REPO) / m.name), inner.extractfile(m)
                tar.addfile(m, b)
        text = json.dumps({"areas": [{"area": a, "scene": scene_of(a).name} for a in areas], "send": send}).encode()
        info = tarfile.TarInfo(HERE.name)
        info.size = len(text)
        tar.addfile(info, io.BytesIO(text))
    with open(at, "rb") as f:
        name = hashlib.file_digest(f, "sha256").hexdigest()
    s3.upload_file(str(at), bucket, f"{PREFIX}/bundles/{name}")            # (in pieces: one piece may not pass 5 GB)
    with s3.get_object(Bucket=bucket, Key=f"{PREFIX}/bundles/{name}")["Body"] as there:
        sha = hashlib.sha256()
        for b in iter(lambda: there.read(1 << 22), b""):
            sha.update(b)
    if sha.hexdigest() != name:
        raise ValueError("what was sent is not what is here")
    print(name, f"{at.stat().st_size / 1e6:.0f} MB", areas)
    at.unlink()


def one(a, s3, bucket, key, file):
    """One part's world, made and sent."""
    from v2.build import archive
    t = time.time()
    with file.open("ab") as log:
        subprocess.run([sys.executable, "-u", "-c", "import sys; from v2.data import neighbours; neighbours.settle(); from v2.three.export import main; main(sys.argv[1:])",
                        a["area"], "--scene", a["scene"], "--paged", "--workers", os.environ["V2_WORKERS"]], stdout=log, stderr=log, check=True)
    home = v2_data() / a["area"] / "three"
    world = home / json.loads((home / "current.json").read_text())["folder"]
    took = time.time() - t
    archive.upload(s3, bucket, f"{key}/{a['area']}", world)
    shutil.rmtree(home)                                                  # (room on the disk for the next)
    return {"world": world.name, "seconds": round(took), "sent": round(time.time() - t - took)}


def run():
    from v2.build import archive, away
    s3, bucket = archive.client_for(os.environ["R2_ENDPOINT"]), os.environ["R2_PRIVATE_BUCKET"]
    key, file = f"{PREFIX}/runs/{os.environ['RUNPOD_POD_ID']}", rented.WORK / "run.log"
    state = {"phase": "unpack", "started": time.time(), "areas": {}}
    tell = rented.say(s3, bucket, key, file, state, every=30)
    try:
        plan = json.loads(HERE.read_text())
        for d in plan["send"]:
            away.swap(v2_data() / d, away.HERE, str(v2_data().parent))
        for a in plan["areas"]:
            state["phase"], t = a["area"], time.time()
            try:
                state["areas"][a["area"]] = one(a, s3, bucket, key, file)
            except Exception as e:                                       # (one part's fault does not cost the others)
                state["areas"][a["area"]] = {"failed": f"{type(e).__name__}: {e}"[:300], "seconds": round(time.time() - t)}
        bad = [n for n, x in state["areas"].items() if "failed" in x]
        if bad:
            raise RuntimeError("not made: " + ", ".join(bad))
        state["phase"] = "done"
    except BaseException as e:
        state.update(failed=state["phase"], phase="failed", error=f"{type(e).__name__}: {e}"[:400])
        raise
    finally:
        state["over"] = time.time()
        tell()
        if file.exists():
            s3.upload_file(str(file), bucket, key + "/run.log")


def request(name, hours, cap, now=None):
    r = rented.request(name, "0" * 64, hours, cap + 0.5, now)
    env = {k: v for k, v in r["env"].items() if k not in ("CITY_INPUTS", "ISOLUX_DATA")}
    return {**r, "name": "isolux-ring-worlds", "disk": 200, "env": {**env, "BOOT": BOOT}}


def take(pod, area):
    from v2.bakeoff.obj.pack import client
    from v2.build.archive import download
    s3, bucket = client()
    p = json.loads(s3.get_object(Bucket=bucket, Key=f"{PREFIX}/runs/{pod}/progress.json")["Body"].read())
    home, name = v2_data() / area / "three", p["areas"][area]["world"]
    home.mkdir(parents=True, exist_ok=True)
    download(s3, bucket, f"{PREFIX}/runs/{pod}/{area}", home / name)
    (home / "current.json").write_text(json.dumps({"folder": name}))
    print(area, name)


def main(argv=None):
    ap = argparse.ArgumentParser(prog="python -m v2.three.rented_worlds", description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("what", choices=("pack", "launch", "status", "take", "run"))
    ap.add_argument("names", nargs="*")
    ap.add_argument("--hours", type=float)
    ap.add_argument("--cap", type=float)
    a = ap.parse_args(argv)
    if a.what == "pack":
        pack(a.names)
    elif a.what == "run":
        run()
    elif a.what == "take":
        for area in a.names[1:]:
            take(a.names[0], area)
    elif a.what == "status":
        rented_read.main(["status", a.names[0]])
    else:
        got = rented.api("POST", "pods", request(a.names[0], a.hours, a.cap))
        got = got.get("pod", got)
        print(json.dumps({k: got.get(k) for k in ("id", "cost", "status", "stopAt", "restarts", "dataCenterId", "disk", "cpu")}))


if __name__ == "__main__":
    main()
