"""Read-only parallel validation of a private city candidate. See specs/away.md."""
from concurrent.futures import ThreadPoolExecutor, ProcessPoolExecutor
import gzip
import hashlib
import io
import json
import multiprocessing
import os
from pathlib import Path
import tempfile
import subprocess
import sys
import time

from v2.build import archive, city_worker, parallel_checks
from v2.build.graph import Ctx
from v2.checks.framework import Report
from v2.checks.g1_checks import _renderer
from v2.checks.layer_checks import _l46, _l47
from v2.config import v2_data
from v2.layers.common import COLOUR_LAYERS


def fetch(s, bucket, key, digest):
    with s.get_object(Bucket=bucket, Key=key)["Body"] as f:
        data = f.read()
    if hashlib.sha256(data).hexdigest() != digest:
        raise ValueError(f"Digest mismatch: {key}")
    return data


def restore_release(s, bucket, prefix, dest, index_sha, archive_sha, layers=(*COLOUR_LAYERS, "buffers")):
    """Read only necessary verified archive parts, and validate each indexed file."""
    index = fetch(s, bucket, prefix+"/index.jsonl.gz", index_sha)
    sums = json.loads(fetch(s, bucket, prefix+"/candidate/complete.json", archive_sha))
    groups = {}
    with gzip.GzipFile(fileobj=io.BytesIO(index)) as f:
        for line in f:
            name, part, start, size, digest = json.loads(line)
            if name == "index.json" or name.startswith(tuple(l+"/0/" for l in layers)):
                if ".." in Path(name).parts or Path(name).is_absolute():
                    raise ValueError("Invalid path")
                groups.setdefault(part, []).append((name, start, size, digest))

    def extract(i):
        with tempfile.TemporaryFile() as tmp:
            for attempt in range(4):
                try:
                    tmp.seek(0)
                    tmp.truncate()
                    with s.get_object(Bucket=bucket, Key=f"{prefix}/candidate/{i:06d}.tar")["Body"] as stream:
                        while chunk := stream.read(4194304):
                            tmp.write(chunk)
                    tmp.seek(0)
                    if archive.sha(tmp) != sums[i]:
                        raise ValueError("Part checksum mismatch")
                    break
                except Exception:
                    if attempt == 3:
                        raise
                    time.sleep(2**attempt)
            for name, start, size, digest in groups[i]:
                tmp.seek(start)
                blob = tmp.read(size)
                if len(blob) != size or hashlib.sha256(blob).hexdigest() != digest:
                    raise ValueError(name)
                path = dest/name
                path.parent.mkdir(parents=True, exist_ok=True)
                path.write_bytes(blob)
    with ThreadPoolExecutor(6) as pool:
        for n, _ in enumerate(pool.map(extract, groups), 1):
            if n % 10 == 0:
                print("Verified archive parts", n, len(groups), flush=True)
    if json.loads((dest/"index.json").read_bytes())["area"] != "commune":
        raise ValueError("Unexpected release")


def roads(ctx):
    rep = Report("roads")
    r = _renderer(ctx)
    _l46(rep, r, ctx.dep("release"), ctx.params["g1"])
    _l47(rep, r, ctx.dep("release"))
    return rep.result()


def main():
    from v2.build.stages import graph
    env = os.environ
    s = archive.client_for(env["R2_ENDPOINT"])
    bucket = env["R2_PRIVATE_BUCKET"]
    prefix = "private-v2/city/runs/"+env["SOURCE_RUN"]
    output = "private-v2/city/validation/"+env["RUNPOD_POD_ID"]
    def save(name, value):
        raw = json.dumps(value, default=str).encode()
        digest = archive.store(s, bucket, output+"/"+name+".json", io.BytesIO(raw))
        print("Saved", name, digest, flush=True)

    def inputs():
        city_worker.restore(s, bucket, env["CITY_INPUTS"])
        folders = {p.parent.parent.name: str(p.parent.relative_to(v2_data()))
                   for p in v2_data().glob("*/*/*/manifest.json")}
        jobs = city_worker.plan(graph(), env["CITY_INPUTS"], folders)
        for job in jobs[:3]:
            Path("/work/stage.json").write_text(json.dumps(job))
            subprocess.run([sys.executable, "-u", "-m", "v2.build.city_worker", "stage"], check=True)
        return next(j for j in jobs if j["stage"] == "check_independence")

    rel = Path("/work/candidate")
    signature = dict(source=env["SOURCE_RUN"], code=env["CODE_SHA"], inputs=env["CITY_INPUTS"],
                       archive=env["ARCHIVE_SHA"], index=env["INDEX_SHA"])
    if env.get("FRONT_SHA"):
        signature.update(front=env["FRONT_SHA"], graph=env["TRIAL_SHA"])
    save("start", signature)
    try:
        with ThreadPoolExecutor(1) as pool:
            layers = ("ground", "transport") if env.get("TRIAL_SHA") else (*COLOUR_LAYERS, "buffers")
            if env.get("FRONT_SHA"):
                layers = ("buffers",)
            future = pool.submit(restore_release, s, bucket, prefix, rel, env["INDEX_SHA"], env["ARCHIVE_SHA"], layers)
            job = inputs()
            future.result()
        deps = {k: v2_data()/v for k, v in job["deps"].items()}
        deps["release"] = rel
        ctx = Ctx("commune", Path("/work"), job["params"], deps, 1)
        if env.get("FRONT_SHA"):
            from v2.build.front_checks import run
            return run(ctx, env, s, bucket, save)
        if env.get("TRIAL_SHA"):
            from v2.build.transport_trial import run
            return run(ctx, env, s, bucket, output, save)
        with ProcessPoolExecutor(1, mp_context=multiprocessing.get_context("spawn")) as pool:
            road = pool.submit(roads, ctx)
            def persist(f):
                if not f.exception():
                    save("roads", f.result())
            road.add_done_callback(persist)
            names = parallel_checks.select(rel, ctx.params["g1"]["independence_tiles"], 10)
            save("tiles", names)
            completed = []
            if env.get("RESUME_RUN"):
                previous = "private-v2/city/validation/"+env["RESUME_RUN"]+"/"
                def prior(key):
                    with s.get_object(Bucket=bucket, Key=previous+key+".json")["Body"] as f:
                        return json.loads(f.read())
                if prior("start") != signature or prior("tiles") != names:
                    raise ValueError("Different input or code on resume")
                for layer in COLOUR_LAYERS:
                    try:
                        row = prior(layer)
                    except s.exceptions.NoSuchKey:
                        continue
                    if row["layer"] != layer or row["names"] != names:
                        raise ValueError("Different sample")
                    save(layer, row)
                    completed.append(row)
            report = parallel_checks.run(ctx, names, 3, lambda row: save(row["layer"], row), completed)
            save("independence", report)
            save("roads", road.result())
    except Exception as exc:
        save("error", {"type":type(exc).__name__})
        raise


if __name__ == "__main__":
    main()
