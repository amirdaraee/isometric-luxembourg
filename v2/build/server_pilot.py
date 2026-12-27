"""Pack a checked V2 square for a CPU rehearsal, never the city (specs/away.md)."""
import argparse
import json
import os
import time
from pathlib import Path
import subprocess
import tarfile

from v2.build import away, archive
from v2.build.stages import graph
from v2.config import REPO

LAYERS = ["layer_ground", "layer_buildings", "layer_buffers"]


def pack(dest):
    g = graph()
    if g.status("g0", "square") != "ok":
        raise ValueError("Build square g0 with this checkout before packing")
    job = away.pack(g, "square", LAYERS)
    job["g0"] = g.key("g0", "square")[0]
    dest.mkdir(parents=True, exist_ok=False)
    (dest / "job_draw.json").write_text(json.dumps(job, indent=1))
    with (dest / "inputs.tar").open("xb") as stream:
        away.send(job, stream)
    names = subprocess.check_output(["git", "ls-files", "--full-name", "-z", "--", ":(top)v2"], cwd=REPO).decode().split("\0")
    with tarfile.open(dest / "source.tar", "x") as tar:
        for name in sorted(names):
            if name and ((name.endswith(".py") and "/tests/" not in name) or name.startswith(("v2/config/", "v2/data/structures/"))
                         or name == "v2/build/away_pod.sh"):
                p = REPO / name
                if p.is_symlink() or not p.is_file():
                    raise ValueError(name)
                entry = tarfile.TarInfo(name)
                entry.size = p.stat().st_size
                with p.open("rb") as stream:
                    tar.addfile(entry, stream)
    files = {f.name: away.digest(f) for f in dest.iterdir()}
    (dest / "sha256.json").write_text(json.dumps(files, sort_keys=True))


def unpack(src, dest, expected):
    manifest = src / "sha256.json"
    if away.digest(manifest) != expected:
        raise ValueError("Wrong pilot manifest")
    files = json.loads(manifest.read_text())
    if set(files) != {"source.tar", "inputs.tar", "job_draw.json"}:
        raise ValueError("Missing pilot files")
    for name, sha in files.items():
        if away.digest(src / name) != sha:
            raise ValueError(f"Damaged pilot file {name}")
    job = json.loads((src / "job_draw.json").read_text())
    if job["area"] != "square" or sorted(j["stage"] for j in job["stages"]) != sorted(LAYERS):
        raise ValueError("Expected the three-layer square pilot")
    if dest.exists() and any(dest.iterdir()):
        raise FileExistsError(dest)
    dest.mkdir(parents=True, exist_ok=True)
    for name, folder in (("source.tar", "repo"), ("inputs.tar", "data/v2")):
        with tarfile.open(src / name) as tar:
            tar.extractall(dest / folder, filter="data")
    (dest / "job_draw.json").write_bytes((src / "job_draw.json").read_bytes())


def transfer(client, bucket, src, expected, *, download=False):
    """Upload manifest last or download it first. Validate before executing anything."""
    import re
    if not re.fullmatch("[0-9a-f]{64}", expected):
        raise ValueError("Invalid pilot ID")
    names = ["sha256.json", "source.tar", "job_draw.json", "inputs.tar"]
    prefix = f"private-v2/pilots/{expected}/"
    if download:
        src.mkdir(exist_ok=True, parents=True)
    for name in (names if download else reversed(names)):
        path = src / name
        if download:
            with path.open("wb") as stream:
                client.download_fileobj(bucket, prefix + name, stream)
        sha = expected if name == "sha256.json" else json.loads((src / "sha256.json").read_text())[name]
        if away.digest(path) != sha:
            raise ValueError(f"Damaged pilot file {name}")
        if not download:
            with path.open("rb") as stream:
                archive.store(client, bucket, prefix + name, stream)


def measure(work):
    """On the approved CPU pilot only, after boot guard and dependency setup."""
    import io
    from v2.build.unattended import contract
    pod, deadline = contract(work)
    if not 0 < deadline - time.time() <= 3600 or (work / "verified").exists():
        raise ValueError("Invalid pilot deadline or already completed")
    job = json.loads((work / "job_draw.json").read_text())
    if job["area"] != "square" or sorted(j["stage"] for j in job["stages"]) != sorted(LAYERS):
        raise ValueError("Expected a square pilot")
    bucket = os.environ["R2_PRIVATE_BUCKET"]
    client = archive.client_for(os.environ["R2_ENDPOINT"])
    client.head_bucket(Bucket=bucket)
    start = time.monotonic()
    # A cold benchmark must not inherit previous timings or restored work.
    if any((work / "data/v2" / j["folder"]).parent.exists() for j in job["stages"]):
        raise ValueError("Expected a fresh pilot disk")
    env = dict(os.environ, V2_R2_CHECKPOINTS="1", V2_CHECKPOINT_RUN=pod)
    subprocess.run(["bash", "v2/build/away_pod.sh", "draw"], check=True, env=env)
    stats = {"elapsed": time.monotonic() - start, "g0": job["g0"], "stages": {}}
    for j in job["stages"]:
        result = json.loads((work / "data/v2" / j["folder"] / "away.json").read_text())
        stats["stages"][j["stage"]] = {"seconds": result["seconds"], "summary": result["summary"]}
    receipt = archive.store(client, bucket, f"private-v2/benchmarks/{pod}.json",
                            io.BytesIO(json.dumps(stats).encode()))
    (work / "verified").write_text(receipt)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("destination", type=Path)
    args = parser.parse_args()
    pack(args.destination)
    print(away.digest(args.destination / "sha256.json"))
