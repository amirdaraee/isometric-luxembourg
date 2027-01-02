"""The neighbours' scenes made on a rented graphics card (spec: v2/docs/specs/neighbours.md; the money's rules: away.md).

    python -m v2.three.rented_read pack findel north east ...            here: code, jobs and inputs to the private bucket
    python -m v2.three.rented_read launch <name> --hours 8.5 --cap 2.5   here: rent the card (only after the owner's yes)
                                                                         (a part with settings of its own alone, with V2_PART=<part> before both)
    python -m v2.three.rented_read status <machine>                      here: how far it is
    python -m v2.three.rented_read take <machine> north ...              here: its stages under this build's keys
    python -m v2.three.rented_read run                                   there

Every stage of an area's scene runs there as it is (v2/build/away.py): one part of the ring takes 9 GB, too much for a
laptop in use. The first area is one the laptop has made: where the card does not read its walls as the laptop did, the run
stops. What an area gave is sent before the next begins; a stage that fails takes with it only what depends on it."""
from __future__ import annotations

import argparse
import functools
import hashlib
import io
import json
import os
import shutil
import subprocess
import sys
import tarfile
import threading
import time
from pathlib import Path

from v2.data import neighbours

neighbours.settle()

from v2.config import REPO, v2_data                                                                     # noqa: E402
from v2.build.away import digest as WHOLE, place                                                        # noqa: E402
from v2.three import rented                                                                             # noqa: E402

PREFIX = "private-v2/ring"
STAGES = ("scene_wall_photos", "scene_wall_chances")                                                    # what needs the card
ALONE = ("fetch_lidar", "scene_terrain", "scene_buildings")                                             # one at a time: they take the memory
AT_ONCE = 4
CARD, PRICE = "NVIDIA RTX A5000", 0.27                                                                  # dollars an hour, 1 Jan 2027
MODEL = "google/owlv2-base-patch16-ensemble"
TORCH = "torch==2.7.1 torchvision==0.22.1 --index-url https://download.pytorch.org/whl/cu126"
LIBS = rented.LIBS + " transformers==5.22.2 huggingface_hub moderngl opencv-python-headless"
SCREEN = "apt-get update -qq && apt-get install -y -qq xvfb libgl1 libgl-dev libglx-mesa0 libgl1-mesa-dri libegl1 > /dev/null"                 # the wall colours are drawn by OpenGL
BOOT = rented.BOOT.replace(rented.PREFIX, PREFIX).replace("v2.three.rented'", "v2.three.rented_read'")
NEAR = {"boxes": 0.97, "chances": 2.0}          # the least share of the laptop's boxes found again, the most mean difference of 255


def job_of(area):
    """An area's whole scene, but for what all areas share."""
    from v2.build import away
    from v2.build.stages import graph
    g = graph()
    away.digest = summed
    return away.pack(g, area, [n for n in g.order(["scene"]) if g.folder(n, area).parent.parent.name != "_shared"])


def buildings(area):
    """How many stand in it: the card's time goes by them, not by the ground."""
    import numpy as np
    import shapely
    from v2.data.geo import area_polygon
    with np.load(neighbours.ROOT / "work" / "buildings.npz") as d:
        g = d["bld_ground"]
    return int(shapely.contains_xy(area_polygon(area), g[:, 0] + 70000, g[:, 1] + 65000).sum())


@functools.cache
def summed(path):
    return WHOLE(path)


def pack(areas):
    from v2.bakeoff.obj.pack import client
    from v2.build.archive import store
    s3, bucket = client()
    names = subprocess.run(["git", "ls-files", "-co", "--exclude-standard", "v2"], cwd=REPO, capture_output=True, text=True, check=True).stdout.split("\n")
    names = sorted(n for n in names if n and not n.startswith(("v2/web/", "v2/docs/")) and (REPO / n).is_file())
    f = io.BytesIO()
    with tarfile.open(fileobj=f, mode="w") as tar:
        for n in names:
            tar.add(REPO / n, arcname=n)
        jobs, files = [job_of(a) for a in areas], {}
        from v2.data.geo import area_polygon
        for job in jobs:
            job["km2"], job["buildings"] = round(area_polygon(job["area"]).area / 1e6, 2), buildings(job["area"])
            files.update({tuple(r["at"]): r["sha256"] for s in job["stages"] for r in s["raw"]})
        for at in files:
            p = place(at)
            if not at[1].endswith(".zip") and not (at[0] == "repo" and at[1].startswith("v2/")):
                tar.add(p, arcname=str(p.relative_to(REPO)))
        for d in sorted({d for job in jobs for d in job["send"]}):
            tar.add(v2_data() / d, arcname=str((v2_data() / d).relative_to(REPO)))
        for p in sorted((REPO / "pipeline").glob("*.py")):
            tar.add(p, arcname=str(p.relative_to(REPO)))
        kept = [[f.parent for f in (v2_data() / areas[0] / s).glob("*/manifest.json") if json.loads(f.read_text()).get("status") == "ok" and any(f.parent.glob("*.npz"))] for s in STAGES]
        want = [max(k, key=lambda p: p.stat().st_mtime) for k in kept] if all(kept) else []
        for w in want:                                                  # what the laptop read of the first area, to be held against
            tar.add(w, arcname=f"want/{Path(w).parent.name}")
        raw = {v for at, v in files.items() if at[1].endswith(".zip")}
        text = json.dumps({"jobs": jobs, "archive": raw.pop(), "compare": bool(want)}).encode()
        assert not raw
        info = tarfile.TarInfo("jobs.json")
        info.size = len(text)
        tar.addfile(info, io.BytesIO(text))
    name = hashlib.sha256(f.getvalue()).hexdigest()
    store(s3, bucket, f"{PREFIX}/bundles/{name}", f)
    print(name, f"{len(f.getvalue()) / 1e6:.0f} MB", {j["area"]: len(j["stages"]) for j in jobs})


# ------------------------------------------------------------------------------------------------ there
def compare(area, jobs):
    """(share of the laptop's boxes found again within 10 cm or 3 pixels, mean difference of the chances of 255)."""
    import numpy as np
    here = {j["stage"]: v2_data() / j["folder"] for j in jobs["stages"]}
    a, b = (json.loads((f / "boxes.json").read_text()) for f in (REPO / "want" / STAGES[0], here[STAGES[0]]))
    count = lambda w: sum(map(len, (w.get("boxes") or w).values()))                                      # noqa: E731
    diff = n = 0
    for f in sorted((REPO / "want" / STAGES[1]).rglob("*.npz")):
        g = here[STAGES[1]] / f.relative_to(REPO / "want" / STAGES[1])
        with np.load(f) as p, np.load(g) as q:
            for k in p.files:
                if p[k].dtype == np.uint8:
                    diff += np.abs(p[k].astype(int) - q[k].astype(int)).sum()
                    n += p[k].size
    was, now = count(a), count(b)
    return min(was, now) / max(was, now, 1), float(diff / max(n, 1))


AWAY = "import sys; from v2.data import neighbours; neighbours.settle(); from v2.build.away import main; main(['run', sys.argv[1]])"
PLANES = "import sys; from v2.three.rented_worlds import painted; painted(sys.argv[1])"


def one(job, state):
    """An area's stages, each as soon as what it needs is there; what failed, by name."""
    todo, runs, done, bad = {s["stage"]: s for s in job["stages"]}, {}, set(), {}
    took = state["areas"].setdefault(job["area"], {"seconds": {}})["seconds"]
    while todo or runs:
        for n, s in list(todo.items()):
            needs = [d for d in s["deps"] if d in took or d in todo or d in runs or d in bad]
            if any(d in bad for d in needs):
                bad[n] = "what it needs failed"
                del todo[n]
            elif all(d in done for d in needs) and len(runs) < AT_ONCE and not any(r in ALONE for r in runs) and not (n in ALONE and runs):
                q = rented.WORK / f"job-{job['area']}-{n}.json"
                q.write_text(json.dumps({"area": job["area"], "stages": [s], "send": []}))
                out = open(rented.WORK / f"{job['area']}-{n}.log", "wb")
                runs[n] = (subprocess.Popen([sys.executable, "-u", "-c", AWAY, str(q)], stdout=out, stderr=subprocess.STDOUT), out, time.time())
                del todo[n]
        time.sleep(1)
        for n, (p, out, t) in list(runs.items()):
            if p.poll() is not None:
                out.close()
                took[n] = round(time.time() - t)
                if p.returncode:
                    bad[n] = Path(out.name).read_text(errors="replace")[-600:]
                else:
                    done.add(n)
                del runs[n]
                with open(rented.WORK / "run.log", "a") as log:
                    log.write(f"{job['area']} {n} {took[n]} s{' FAILED ' + bad[n] if n in bad else ''}\n")
    if "scene" in done:
        r = subprocess.run([sys.executable, "-c", PLANES, job["area"]], stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True)
        if r.returncode:
            bad["planes"] = r.stdout[-600:]
    return bad


def fits(pace, buildings, now, stop, spare=300):
    """Whether the next area, and only that, is done and sent before the deadline: every area sent is kept."""
    return now + pace * buildings + spare < stop


def links():
    """What the neighbours' root has of the city's by a link (neighbours.prepare), and a Python for the wall colours."""
    for n in ("gtfs", "terrarium"):
        neighbours.link(neighbours.ROOT / "raw" / n, REPO / "data" / "raw" / n)
    neighbours.link(neighbours.ROOT / "work" / "terrain.npz", REPO / "data" / "work" / "terrain.npz")
    sh = REPO / "pipeline" / ".venv" / "bin" / "python"
    sh.parent.mkdir(parents=True, exist_ok=True)
    sh.write_text(f'#!/bin/bash\nexec {sys.executable} "$@"\n')
    sh.chmod(0o755)


def run():
    from v2.build import archive
    s3, bucket = archive.client_for(os.environ["R2_ENDPOINT"]), os.environ["R2_PRIVATE_BUCKET"]
    stop = float(os.environ["V2_STOP_AT"])
    key, file = f"{PREFIX}/runs/{os.environ['RUNPOD_POD_ID']}", rented.WORK / "run.log"
    state = {"phase": "download", "started": time.time(), "areas": {}}
    tell = rented.say(s3, bucket, key, file, state, every=30)
    try:
        plan = json.loads((REPO / "jobs.json").read_text())
        links()
        to = next(place(r["at"]) for s in plan["jobs"][0]["stages"] for r in s["raw"] if r["at"][1].endswith(".zip"))
        if not to.exists():
            to.parent.mkdir(parents=True, exist_ok=True)
            s3.download_file(bucket, f"{PREFIX}/raw/{plan['archive']}", str(to))
        state["phase"] = "networks"
        if not os.environ.get("V2_TORCH_PYTHON"):
            from huggingface_hub import snapshot_download
            snapshot_download(MODEL)
            os.environ.update(HF_HUB_OFFLINE="1", TRANSFORMERS_OFFLINE="1")
            sh = rented.WORK / "torch-python"
            sh.write_text(f'#!/bin/bash\nexec {sys.executable} {REPO}/v2/build/away_gpu.py "$@"\n')
            sh.chmod(0o755)
            os.environ["V2_TORCH_PYTHON"] = str(sh)
            import torch
            state["card"] = [torch.__version__, torch.cuda.get_device_name(0)]
            subprocess.Popen(["Xvfb", ":9", "-screen", "0", "64x64x24"], stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
            os.environ["DISPLAY"] = ":9"
        pace = 0
        for i, job in enumerate(plan["jobs"]):
            state["phase"], t = job["area"], time.time()
            bad = one(job, state)
            here = state["areas"][job["area"]]
            here.update(km2=job["km2"], minutes=round((time.time() - t) / 60, 1), **({"failed": bad} if bad else {}))
            if i == 0 and plan["compare"]:
                if any(s in bad for s in STAGES):
                    raise RuntimeError("the card's own stages do not run")
                share, diff = compare(job["area"], job)
                state["compared"] = {"boxes": round(share, 3), "chances": round(diff, 3)}
                if share < NEAR["boxes"] or diff > NEAR["chances"]:
                    raise RuntimeError(f"the card does not read as the laptop does: {state['compared']}")
            f = rented.WORK / f"{job['area']}.tar"
            with tarfile.open(f, "w") as tar:
                for s in job["stages"]:
                    if s["stage"] not in ("fetch_lidar", *bad):
                        tar.add(v2_data() / s["folder"], arcname=s["folder"])
                planes = v2_data() / job["area"] / "three" / "planes"
                if planes.exists():
                    tar.add(planes, arcname=f"{job['area']}/three/planes")
            s3.upload_file(str(f), bucket, f"{key}/{job['area']}.tar")
            here["sent_mb"] = f.stat().st_size // 10 ** 6
            f.unlink()
            shutil.rmtree(v2_data() / job["area"])                       # (the next one's card stages look through what is finished, and can not read a record made here)
            if any(s in bad for s in STAGES):
                raise RuntimeError(f"{job['area']}: the card's own stages failed")
            pace = max(pace, (time.time() - t) / job["buildings"]) if i else 0       # (the first is small: most of its time is starting up)
            if i + 1 < len(plan["jobs"]) and not fits(pace, plan["jobs"][i + 1]["buildings"], time.time(), stop):
                raise RuntimeError(f"{plan['jobs'][i + 1]['area']} is not done by the deadline at this pace; what is sent stays")
        state["phase"] = "done"
    except BaseException as e:
        state.update(failed=state["phase"], phase="failed", error=f"{type(e).__name__}: {e}"[:400])
        raise
    finally:
        state["over"] = time.time()
        tell()
        if file.exists():
            s3.upload_file(str(file), bucket, key + "/run.log")


# ------------------------------------------------------------------------------------------------ here
def request(name, hours, cap, now=None):
    if hours * PRICE > cap:
        raise ValueError(f"{hours} hours at ${PRICE} pass the cap of ${cap}")
    stop = int((now or time.time()) + hours * 3600)
    inside = stop - 120
    cmd = (f"set -eu\nleft=$((DEADLINE-$(date +%s)))\ntest \"$left\" -gt 0\nexec timeout -k 10s \"$left\" bash -c "
           f"'({SCREEN}) ; python -m pip install -q --root-user-action=ignore {TORCH} && python -m pip install -q --root-user-action=ignore {LIBS} && exec python -u -c \"$BOOT\"'")
    return {"name": "isolux-ring-read", "cloud": "SECURE", "gpu": {"id": CARD, "count": 1, "minCudaVersion": "12.6", "minVcpuCountPerGpu": 8, "minRamPerGpu": 40},
            "disk": 120, "image": "python:3.12-bookworm", "ports": [], "startSsh": False, "startJupyter": False, "restarts": {"policy": "NEVER", "terminateOnExit": True},
            "stopAt": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime(stop)), "entrypoint": ["/bin/bash", "-c"], "cmd": [cmd],
            "env": {"DEADLINE": str(inside), "V2_STOP_AT": str(inside), "BOOT": BOOT, "RENDER_CONFIG": "{{ RUNPOD_SECRET_ISOLUX_FRONT_R2_20261227 }}", "BUNDLE": name, "V2_PART": os.environ.get("V2_PART", ""),
                    "V2_WORKERS": "4", "V2_GPU_PROCS": "3", "OMP_NUM_THREADS": "2", "OPENBLAS_NUM_THREADS": "2", "PYTHONDONTWRITEBYTECODE": "1"}}


def take(pod, area, folder=None):
    """An area's findings from the bucket, filed under this build's keys."""
    from v2.bakeoff.obj.pack import client
    from v2.build import away
    from v2.build.stages import graph
    s3, bucket = client()
    f = v2_data() / "taken" / pod
    f.mkdir(parents=True, exist_ok=True)
    s3.download_file(bucket, f"{PREFIX}/runs/{pod}/{area}.tar", str(f / f"{area}.tar"))
    with tarfile.open(f / f"{area}.tar") as tar:
        tar.extractall(f, filter="data")
    job = job_of(area)
    job["stages"] = [s for s in job["stages"] if (f / s["folder"] / "away.json").exists()]
    away.take(graph(), job, f)
    if (f / area / "three" / "planes").exists():
        shutil.copytree(f / area / "three" / "planes", v2_data() / area / "three" / "planes", dirs_exist_ok=True)
    shutil.rmtree(f)


def main(argv=None):
    ap = argparse.ArgumentParser(prog="python -m v2.three.rented_read", description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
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
    elif a.what == "launch":
        got = rented.api("POST", "pods", request(a.names[0], a.hours, a.cap))
        got = got.get("pod", got)
        print(json.dumps({k: got.get(k) for k in ("id", "cost", "status", "stopAt", "restarts", "dataCenterId", "disk", "gpu")}))
    else:
        from v2.bakeoff.obj.pack import client
        s3, bucket = client()
        p = json.loads(s3.get_object(Bucket=bucket, Key=f"{PREFIX}/runs/{a.names[0]}/progress.json")["Body"].read())
        print(p.pop("log")[-900:])
        print({**p, "minutes": round((p["time"] - p["started"]) / 60), "seconds_ago": round(time.time() - p["time"])})


if __name__ == "__main__":
    main()
