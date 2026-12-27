"""Remote draw, checked upload and self-termination (specs/away.md). Run inside the approved Pod only."""

from __future__ import annotations

import json
import os
from pathlib import Path
import re
import subprocess
import sys
import time
import urllib.error
import urllib.request

from v2.build.archive import upload
from v2.config import v2_data


def contract(work):
    pod = os.environ["RUNPOD_POD_ID"]
    deadline = int((work / "deadline").read_text())
    if not re.fullmatch(r"[a-zA-Z0-9_-]+", pod) or pod != (work / "approved-pod").read_text().strip():
        raise ValueError("This is not the approved pod")
    if not os.environ.get("RUNPOD_API_KEY"):
        raise ValueError("No self-termination credential")
    return pod, deadline


def guard(work):
    pod, deadline = contract(work)
    while time.time() < deadline and not any((work / f).exists() for f in ("verified", "stop-requested")):
        time.sleep(5)
    request = urllib.request.Request(
        f"https://api.runpod.io/v2/pods/{pod}",
        method="DELETE",
        headers={"Authorization": "Bearer " + os.environ["RUNPOD_API_KEY"]},
    )
    while True:
        try:
            with urllib.request.urlopen(request, timeout=15) as result:
                if result.status in (200, 202, 204):
                    return
        except urllib.error.HTTPError as error:
            if error.code == 404:
                return
            print("Deletion failed", error.code, flush=True)
        except OSError:
            print("Deletion unavailable", flush=True)
        time.sleep(10)


def release(job):
    stages = {s["stage"]: s for s in job["stages"]}
    if not {"release", "g1", "g3"} <= stages.keys():
        raise ValueError("A delivery job must include release and both drawing gates")
    return v2_data() / stages["release"]["folder"]


def run(work):
    pod, deadline = contract(work)
    if deadline <= time.time() or (work / "verified").exists():
        raise ValueError("Expired or completed run")
    with (work / "guard.log").open("a") as log:
        guard_process = subprocess.Popen(
            [sys.executable, "-m", "v2.build.unattended", "guard"],
            stdin=subprocess.DEVNULL,
            stdout=log,
            stderr=subprocess.STDOUT,
            start_new_session=True,
        )
    from v2.build.archive import client_for

    job = json.loads((work / "job_draw.json").read_text())
    root = release(job)
    client = client_for(os.environ["R2_ENDPOINT"])
    bucket = os.environ["R2_PRIVATE_BUCKET"]
    client.head_bucket(Bucket=bucket)
    if guard_process.poll() is not None:
        raise RuntimeError("Deadline guard did not start")
    subprocess.run(["bash", "v2/build/away_pod.sh", "draw"], check=True)
    result = upload(client, bucket, f"renders/{pod}", root)
    print("Verified archive", result, flush=True)
    (work / "verified").write_text(result)


if __name__ == "__main__":
    {"run": run, "guard": guard}[sys.argv[1]](Path("/work"))
