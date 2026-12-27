"""Private cross-machine checkpoints for V2 zoom-zero stages (specs/away.md)."""
from contextlib import contextmanager
import hashlib
import io
import json
import math
import os
from pathlib import Path
import re
import select
import subprocess
import sys
import zipfile

from v2.build.archive import client_for, store

TILE = re.compile(r"-?\d+_-?\d+")
CHANNELS = {"c.webp", "g.bin", "k.bin", "i.bin", "h.bin"}
BATCH = 64


def validate(record, data):
    depth = record["depth"]
    if depth is not None and not math.isfinite(depth):
        raise ValueError("Invalid tile depth")
    if not data.keys() <= CHANNELS or record["files"] != {
            ext: hashlib.sha256(blob).hexdigest() for ext, blob in data.items()}:
        raise ValueError("Invalid checkpoint channels")


def save(client, bucket, prefix, part, names):
    receipts = part.with_suffix(".receipts")
    buf = io.BytesIO()
    with zipfile.ZipFile(buf, "w") as archive:
        for name in names:
            if not TILE.fullmatch(name):
                raise ValueError("Invalid tile")
            record = json.loads((receipts / name).read_bytes())
            if not record["files"].keys() <= CHANNELS:
                raise ValueError("Invalid channel")
            data = {ext: (part / "tiles/0" / f"{name}.{ext}").read_bytes() for ext in record["files"]}
            validate(record, data)
            for ext, blob in data.items():
                archive.writestr(zipfile.ZipInfo(f"{name}.{ext}"), blob)
            archive.writestr(zipfile.ZipInfo(name), json.dumps(record, sort_keys=True))
    key = prefix + hashlib.sha256(buf.getbuffer()).hexdigest() + ".zip"
    store(client, bucket, key, buf)


def restore(client, bucket, prefix, part):
    receipts = part.with_suffix(".receipts")
    tiles = part / "tiles/0"
    receipts.mkdir(exist_ok=True)
    tiles.mkdir(parents=True, exist_ok=True)
    done = {}
    pages = client.get_paginator("list_objects_v2").paginate(Bucket=bucket, Prefix=prefix)
    for page in pages:
        for item in page.get("Contents", []):
            key = item["Key"]
            with client.get_object(Bucket=bucket, Key=key)["Body"] as f:
                blob = f.read()
            if key != prefix + hashlib.sha256(blob).hexdigest() + ".zip":
                raise ValueError("Invalid checkpoint digest")
            with zipfile.ZipFile(io.BytesIO(blob)) as archive:
                names = {s for s in archive.namelist() if TILE.fullmatch(s)}
                expected = set(names)
                if not 0 < len(names) <= BATCH:
                    raise ValueError("Invalid tile count")
                for name in names:
                    record = json.loads(archive.read(name))
                    if not record["files"].keys() <= CHANNELS or done.get(name, record) != record:
                        raise ValueError("Conflicting tile")
                    data = {ext: archive.read(f"{name}.{ext}") for ext in record["files"]}
                    validate(record, data)
                    for ext in CHANNELS:
                        path = tiles / f"{name}.{ext}"
                        if ext in data:
                            expected.add(path.name)
                            path.write_bytes(data[ext])
                        elif path.exists():
                            raise ValueError("Unexpected local tile channel")
                    (receipts / name).write_text(json.dumps(record))
                    done[name] = record
                if sorted(expected) != sorted(archive.namelist()):
                    raise ValueError("Unexpected checkpoint entry")
    return set(done)


def watch(part, prefix):
    client = client_for(os.environ["R2_ENDPOINT"])
    bucket = os.environ["R2_PRIVATE_BUCKET"]
    done = restore(client, bucket, prefix, part)
    print("ready", flush=True)
    print(f"{prefix} restored {len(done)} tiles", file=sys.stderr, flush=True)
    while True:
        final = bool(select.select([sys.stdin], [], [], 30)[0])
        pending = sorted(p.name for p in part.with_suffix(".receipts").iterdir()
                         if TILE.fullmatch(p.name) and p.name not in done)
        for i in range(0, len(pending), BATCH):
            batch = pending[i:i+BATCH]
            save(client, bucket, prefix, part, batch)
            done.update(batch)
            print(f"{prefix} verified {len(done)} tiles", file=sys.stderr, flush=True)
        if final:
            return


@contextmanager
def checkpoint(part, stage):
    # Keep network threads out of the parent that forks the renderer.
    if os.environ.get("V2_R2_CHECKPOINTS") != "1":
        yield
        return
    run = os.environ.get("V2_CHECKPOINT_RUN", "shared")
    if not re.fullmatch(r"[a-zA-Z0-9_-]+", run):
        raise ValueError("Invalid checkpoint run")
    prefix = f"private-v2/checkpoints/{run}/{stage['stage']}/{stage['key']}/"
    with subprocess.Popen([sys.executable, "-m", __name__, str(part), prefix],
                          stdin=subprocess.PIPE, stdout=subprocess.PIPE) as proc:
        if proc.stdout.readline() != b"ready\n":
            raise RuntimeError("Checkpoint restore failed")
        try:
            yield
        finally:
            proc.stdin.close()
            if proc.wait():
                raise RuntimeError("Checkpoint upload failed")


if __name__ == "__main__":
    watch(Path(sys.argv[1]), sys.argv[2])
