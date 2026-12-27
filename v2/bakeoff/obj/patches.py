"""Small verified tile checkpoints during a private render (specs/obj.md)."""

import hashlib
import io
import json
import os
import re
import shutil
from pathlib import Path
import tarfile
import tempfile
import time

from v2.build.archive import client_for, store, sha
from v2.layers.tiles import _sums, CHANNELS

BATCH = 256


def save(s, bucket, prefix, root, layer, names):
    receipts = root / (layer + ".receipts")
    folder = root / (layer + ".part") / "tiles" / "0"
    with tempfile.TemporaryFile() as tmp:
        with tarfile.open(fileobj=tmp, mode="w") as tar:
            for name in names:
                receipt = receipts / name
                files = json.loads(receipt.read_text())["files"]
                if files != _sums(folder, name):
                    raise ValueError("Tile changed before checkpoint")
                for ext in files:
                    p = folder / (name + "." + ext)
                    tar.add(p, arcname="tiles/" + p.name, recursive=False)
                tar.add(receipt, arcname="receipts/" + name, recursive=False)
        key = prefix + "/patches/" + layer + "/" + hashlib.sha256(json.dumps(names).encode()).hexdigest()
        digest = store(s, bucket, key + ".tar", tmp)
        meta = json.dumps(dict(sha256=digest, names=names)).encode()
        store(s, bucket, key + ".json", io.BytesIO(meta))


def records(s, bucket, prefix, layer):
    path = prefix + "/patches/" + layer + "/"
    for page in s.get_paginator("list_objects_v2").paginate(Bucket=bucket, Prefix=path):
        for obj in page.get("Contents", []):
            key = obj["Key"]
            if key.endswith(".json"):
                with s.get_object(Bucket=bucket, Key=key)["Body"] as f:
                    yield key[:-5] + ".tar", json.load(f)


def restore_batch(s, bucket, key, record, root, layer):
    """Check each archive and tile, committing the receipt last so partial copies are never skipped."""
    if not re.fullmatch(r"layer_[a-z_]+", layer):
        raise ValueError("Invalid layer")
    folder = root / (layer + ".part") / "tiles" / "0"
    receipts = root / (layer + ".receipts")
    folder.mkdir(parents=True, exist_ok=True)
    receipts.mkdir(exist_ok=True)
    with tempfile.TemporaryFile() as tmp:
        s.download_fileobj(bucket, key, tmp)
        tmp.seek(0)
        if sha(tmp) != record["sha256"]:
            raise ValueError("Damaged patch")
        tmp.seek(0)
        with tarfile.open(fileobj=tmp) as archive:
            for name in record["names"]:
                if not re.fullmatch(r"-?\d+_-?\d+", name):
                    raise ValueError("Invalid tile")
                receipt = receipts / name
                with archive.extractfile("receipts/" + name) as f:
                    data = f.read()
                files = json.loads(data)["files"]
                if not set(files).issubset(CHANNELS):
                    raise ValueError("Invalid channel")
                if receipt.exists() and receipt.read_bytes() == data and _sums(folder, name) == files:
                    continue
                for ext in files:
                    target = folder / (name + "." + ext)
                    with archive.extractfile("tiles/" + target.name) as src, target.open("wb") as out:
                        shutil.copyfileobj(src, out)
                if _sums(folder, name) != files:
                    raise ValueError("Damaged tile")
                tmp_receipt = receipt.with_suffix(".tmp")
                tmp_receipt.write_bytes(data)
                tmp_receipt.replace(receipt)


def restore_patches(s, bucket, prefix, root, expected, layers):
    with s.get_object(Bucket=bucket, Key=prefix + "/inputs.json")["Body"] as f:
        if json.load(f) != expected:
            raise ValueError("Cannot mix different builds")
    for layer in layers:
        for key, record in records(s, bucket, prefix, layer):
            restore_batch(s, bucket, key, record, root, layer)


def watch(s, bucket, prefix, root):
    saved = {}
    finished = set()
    while True:
        try:
            for directory in sorted(root.glob("layer_*.receipts")):
                layer = directory.stem
                if layer in finished:
                    continue
                if layer not in saved:
                    saved[layer] = {n for _, record in records(s, bucket, prefix, layer) for n in record["names"]}
                done = (root / (layer + ".part") / "ready").exists()
                names = sorted({p.name for p in directory.iterdir() if not p.suffix} - saved[layer])
                while names and (len(names) >= BATCH or done):
                    batch, names = names[:BATCH], names[BATCH:]
                    save(s, bucket, prefix, root, layer, batch)
                    saved[layer].update(batch)
                    print(layer, len(saved[layer]), flush=True)
                if done:
                    finished.add(layer)
            if (root / "release.part" / "ready").exists():
                break
        except Exception as exc:
            print("Retry", type(exc).__name__, flush=True)
        time.sleep(20)


if __name__ == "__main__":
    if "RENDER_CONFIG" in os.environ:
        os.environ.update(json.loads(os.environ.pop("RENDER_CONFIG")))
    client = client_for(os.environ["R2_ENDPOINT"])
    watch(client, os.environ["R2_PRIVATE_BUCKET"], "renders/" + os.environ["RUNPOD_POD_ID"], Path.cwd())
