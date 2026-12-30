"""The city's world made on a rented machine (spec: v2/docs/specs/three-viewer.md rule 15; the money's rules: away.md).

    python -m v2.three.rented pack               here: code and private inputs to the private bucket; prints their name
    python -m v2.three.rented launch <name> --hours 7 --cap 10     here: rent the machine (only after the owner's yes)
    python -m v2.three.rented status <machine>   here: how far it is
    python -m v2.three.rented run                there

The scene's own files are in the bucket already (city_inputs.py, city_worker.restore). The machine is deleted when the
run ends, and stopped by its provider at a time given when it is rented. A pace that would not be done by then stops
the run (crew.Pace). What was made of the buildings is kept in the bucket if a later step fails."""
from __future__ import annotations

import argparse
import hashlib
import io
import json
import os
import re
import shutil
import subprocess
import sys
import tarfile
import threading
import time
from pathlib import Path

from v2.config import REPO, v2_data
from v2.three import crew

SCENE = "8a1e499b276a"
WHOLE = (72850.0, 69590.0, 82568.0, 80033.0)                   # the box of the whole commune; its own outline is what counts
FIXES = ("data/server-prep-v2/city-road-concourse/graph.json", "data/server-prep-v2/wings-recipe/profiles.json", "data/server-prep-v2/wings-ids.json")
PLANES = "data/v2/city/three/planes/all/planes.npz"
WORK = Path("/work")
PREFIX = "private-v2/city/three"
LIBS = "numpy==2.5.4 scipy==1.18.1 shapely==2.2.0 pillow==13.0.0 lxml==6.1.3 pyproj==3.8.0 mapbox_earcut==2.1.0 matplotlib==3.11.2 tifffile imagecodecs ijson boto3"
MACHINE = {"id": "cpu3g", "vcpuCount": 32}                      # 128 GB
PRICE = 1.28                                                    # dollars an hour, 30 Dec 2026
BOOT = """import hashlib,io,os,tarfile,json,sys,boto3
os.environ.update(json.loads(os.environ.pop('RENDER_CONFIG')))
c=boto3.client('s3',endpoint_url=os.environ['R2_ENDPOINT'],region_name='auto')
b=c.get_object(Bucket=os.environ['R2_PRIVATE_BUCKET'],Key='%s/bundles/'+os.environ['BUNDLE'])['Body'].read()
assert hashlib.sha256(b).hexdigest()==os.environ['BUNDLE']
tarfile.open(fileobj=io.BytesIO(b)).extractall('/work/repo',filter='data')
os.chdir('/work/repo')
os.execvp(sys.executable,[sys.executable,'-u','-m','v2.three.rented','run'])
""" % PREFIX


def bundle():
    """The code as it is in this folder, and what the bucket has not: the ways solved anew, the measured walls, the
    paint's colours and the release's models, events and boxes."""
    names = subprocess.run(["git", "ls-files", "-co", "--exclude-standard", "v2"], cwd=REPO, capture_output=True, text=True, check=True).stdout.split("\n")
    names = [n for n in names if n and not n.startswith(("v2/web/dist/", "v2/web/node_modules/")) and (REPO / n).is_file()]
    release = v2_data() / "city" / "release"
    rel = release / json.loads((release / "current.json").read_text())["folder"]
    more = [*FIXES, PLANES, str((release / "current.json").relative_to(REPO)), *(str(p.relative_to(REPO)) for p in sorted(rel.rglob("*")) if p.is_file())]
    f = io.BytesIO()
    with tarfile.open(fileobj=f, mode="w") as tar:
        for n in sorted(names) + more:
            info = tarfile.TarInfo(n)
            info.size = (REPO / n).stat().st_size
            with open(REPO / n, "rb") as g:
                tar.addfile(info, g)
    return f.getvalue(), len(names), len(more)


def pack():
    from v2.bakeoff.obj.pack import client
    from v2.build.archive import store
    data, code, more = bundle()
    name = hashlib.sha256(data).hexdigest()
    s3, bucket = client()
    store(s3, bucket, f"{PREFIX}/bundles/{name}", io.BytesIO(data))
    print(name, f"{len(data) / 1e6:.0f} MB", code, "files of code", more, "of data")
    return name


# ------------------------------------------------------------------------------------------------ there
def say(s3, bucket, key, log, state, every=60):
    """Tells how far the run is, once a minute, in the bucket."""
    def tell():
        text = log.read_text(errors="replace")[-3000:] if log.exists() else ""
        mem = [round(x / 1e9, 1) for x in crew.memory() or ()]            # (used and allowed, GB: the machine's, not its host's)
        s3.put_object(Bucket=bucket, Key=key + "/progress.json", Body=json.dumps(
            {**state, "time": time.time(), "load": os.getloadavg(), "memory": mem, "disk_free_gb": shutil.disk_usage(REPO).free >> 30, "log": text}).encode())

    def go():
        while not state.get("over"):
            try:
                tell()
            except Exception as e:                                     # (a message lost is no reason to stop)
                print("progress not sent:", type(e).__name__, flush=True)
            time.sleep(every)
    threading.Thread(target=go, daemon=True).start()
    return tell


def make(name, bounds, workers, paged=()):
    """The city as one piece of its scene, and its world."""
    from v2.three import export, piece
    got = piece.cut(name, v2_data() / "commune" / "scene" / SCENE, bounds, REPO / FIXES[0], [REPO / f for f in FIXES[1:]], True,
                    lambda *s: print(*s, flush=True))
    print("scene", got, flush=True)
    export.main([name, "--workers", str(workers), *paged])


def run():
    from v2.build import archive, city_worker
    s3, bucket = archive.client_for(os.environ["R2_ENDPOINT"]), os.environ["R2_PRIVATE_BUCKET"]
    key, log, state = f"{PREFIX}/runs/{os.environ['RUNPOD_POD_ID']}", WORK / "run.log", {"phase": "download", "started": time.time()}
    tell = say(s3, bucket, key, log, state)
    try:
        city_worker.restore(s3, bucket, os.environ["CITY_INPUTS"])
        if os.environ.get("KEPT"):
            state["phase"] = "take up"
            state["taken"] = take_up(s3, bucket, os.environ["KEPT"])
        state["phase"] = "make"
        with log.open("wb") as out:
            subprocess.run([sys.executable, "-u", "-m", "v2.three.rented", "make"], stdout=out, stderr=subprocess.STDOUT, check=True)
        state["phase"] = "send"
        home = v2_data() / "city" / "three"
        world = home / json.loads((home / "current.json").read_text())["folder"]
        state["world"], state["archive"] = world.name, archive.upload(s3, bucket, key + "/world", world)
        state["phase"] = "done"
    except BaseException as e:
        state.update(failed=state["phase"], phase="failed", error=f"{type(e).__name__}: {e}"[:300])
        tell()
        keep(s3, bucket, key, state)
        raise
    finally:
        state["over"] = time.time()
        tell()
        if log.exists():
            s3.upload_file(str(log), bucket, key + "/run.log")


def take_up(s3, bucket, run):
    """What a failed run kept (keep): the exporter makes no part again that is there under its own key."""
    parts = v2_data() / "city" / "three" / "parts"
    parts.mkdir(parents=True, exist_ok=True)
    f = WORK / "kept.tar"
    s3.download_file(bucket, f"{PREFIX}/runs/{run}/parts.tar", str(f))
    with tarfile.open(f) as tar:
        tar.extractall(parts, filter="data")
    f.unlink()
    return sorted(p.name for p in parts.iterdir())


def keep(s3, bucket, key, state):
    """The buildings' blocks and the ground's tiles, the dearest parts, if there are any and time is left to send them."""
    parts = v2_data() / "city" / "three" / "parts"
    if not parts.exists() or time.time() > float(os.environ["V2_STOP_AT"]) - 300:
        return
    f = WORK / "parts.tar"
    with tarfile.open(f, "w") as tar:
        for p in sorted([*parts.glob("b-*"), *parts.glob("g-*")]):
            tar.add(p, arcname=p.name)
    s3.upload_file(str(f), bucket, key + "/parts.tar")
    state["kept"] = f.stat().st_size


# ------------------------------------------------------------------------------------------------ here
def api(method, path, body=None):
    import tomllib
    from urllib.request import Request, urlopen

    def key(d):
        for k, v in d.items():
            got = key(v) if isinstance(v, dict) else v if "key" in k.lower() and isinstance(v, str) else None
            if got:
                return got
    token = key(tomllib.loads((Path.home() / ".runpod/config.toml").read_text()))
    r = Request("https://api.runpod.io/v2/" + path, None if body is None else json.dumps(body).encode(), method=method,
                headers={"Authorization": "Bearer " + token, "Content-Type": "application/json", "User-Agent": "python-client"})
    with urlopen(r, timeout=60) as f:
        text = f.read().decode()
    return json.loads(text) if text.strip() else {}


def request(name, inputs, hours, cap, now=None, kept="", secret="ISOLUX_FRONT_R2_20261227", disk=160):
    """What is asked of the provider. It is refused if its last hour would pass the cap."""
    if not all(re.fullmatch("[0-9a-f]{64}", x) for x in (name, inputs)):
        raise ValueError("not the name of a bundle or of the city's inputs")
    if kept and not re.fullmatch("[0-9a-z]{8,20}", kept):
        raise ValueError("not the name of a run")
    if hours * PRICE > cap - 0.5:
        raise ValueError(f"{hours} hours at ${PRICE} pass the cap of ${cap}")
    stop = int((now or time.time()) + hours * 3600)
    inside = stop - 120
    cmd = (f"set -eu\nleft=$((DEADLINE-$(date +%s)))\ntest \"$left\" -gt 0\nexec timeout -k 10s \"$left\" bash -c "
           f"'python -m pip install -q --root-user-action=ignore {LIBS} && exec python -u -c \"$BOOT\"'")
    return {"name": "isolux-city-three", "cloud": "SECURE", "cpu": MACHINE, "disk": disk, "image": "python:3.12-bookworm", "ports": [], "startSsh": False,
            "startJupyter": False, "restarts": {"policy": "NEVER", "terminateOnExit": True},
            "stopAt": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime(stop)), "entrypoint": ["/bin/bash", "-c"], "cmd": [cmd],
            "env": {"DEADLINE": str(inside), "V2_STOP_AT": str(inside), "BOOT": BOOT, "RENDER_CONFIG": "{{ RUNPOD_SECRET_%s }}" % secret, "BUNDLE": name,
                    "CITY_INPUTS": inputs, **({"KEPT": kept} if kept else {}), "V2_WORKERS": str(MACHINE["vcpuCount"]), "V2_HEADING": "0", "V2_DETAIL": "2", "V2_ART": "a", "V2_FORK": "1",
                    "OMP_NUM_THREADS": "1", "OPENBLAS_NUM_THREADS": "1", "ISOLUX_DATA": "/work/repo/data", "PYTHONDONTWRITEBYTECODE": "1"}}


def main(argv=None):
    ap = argparse.ArgumentParser(prog="python -m v2.three.rented", description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("what", choices=("pack", "launch", "status", "run", "make"))
    ap.add_argument("name", nargs="?")
    ap.add_argument("--inputs", help="the city's inputs in the bucket (city_inputs.py)")
    ap.add_argument("--kept", default="", help="a failed run whose parts are taken up")
    ap.add_argument("--hours", type=float)
    ap.add_argument("--cap", type=float)
    a = ap.parse_args(argv)
    if a.what == "pack":
        pack()
    elif a.what == "run":
        run()
    elif a.what == "make":
        make("city", WHOLE, os.environ["V2_WORKERS"])
    elif a.what == "launch":
        got = api("POST", "pods", request(a.name, a.inputs, a.hours, a.cap, kept=a.kept))
        got = got.get("pod", got)
        print(json.dumps({k: got.get(k) for k in ("id", "cost", "status", "stopAt", "restarts", "dataCenterId", "disk", "cpu")}))
    else:
        from v2.bakeoff.obj.pack import client
        s3, bucket = client()
        p = json.loads(s3.get_object(Bucket=bucket, Key=f"{PREFIX}/runs/{a.name}/progress.json")["Body"].read())
        print(p.pop("log")[-1500:])
        print({**p, "minutes": round((p["time"] - p["started"]) / 60), "seconds_ago": round(time.time() - p["time"])})


if __name__ == "__main__":
    main()
