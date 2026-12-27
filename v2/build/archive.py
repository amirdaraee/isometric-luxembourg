"""Private, resumable transfer of a finished release (specs/away.md).

On the worker: python -m v2.build.archive put RELEASE BUCKET RUN
At home: python -m v2.build.archive get NEW_DIRECTORY BUCKET RUN
Requires boto3, R2_ENDPOINT and bucket-scoped AWS credentials.
"""

from __future__ import annotations

import hashlib
import io
import json
import os
from pathlib import Path
import re
import sys
import tarfile
import tempfile


def sha(stream):
    return hashlib.file_digest(stream, "sha256").hexdigest()


def batches(root, limit):
    """Follow release symlinks, never include the server's absolute paths."""
    batch, size = [], 0
    for folder, dirs, names in os.walk(root, followlinks=True, onerror=fail):
        dirs.sort()
        for name in sorted(names):
            if name in ("away.json", "manifest.json", "ready"):
                continue
            p = Path(folder) / name
            if not p.is_file():
                raise ValueError(f"Missing release file {p}")
            cost = p.stat().st_size + 1024
            if size and size + cost > limit:
                yield batch
                batch, size = [], 0
            batch.append(p)
            size += cost
    if batch:
        yield batch


def fail(error):
    raise error


def store(client, bucket, key, stream):
    stream.seek(0)
    expected = sha(stream)
    stream.seek(0)
    try:
        client.put_object(Bucket=bucket, Key=key, Body=stream, IfNoneMatch="*")
    except Exception as exc:
        # A retry cannot replace a different release, including a different completion marker.
        if getattr(exc, "response", {}).get("ResponseMetadata", {}).get("HTTPStatusCode") != 412:
            raise
    with client.get_object(Bucket=bucket, Key=key)["Body"] as remote:
        if sha(remote) != expected:
            raise ValueError(f"Remote verification failed for {key}")
    return expected


def upload(client, bucket, prefix, root, limit=256 << 20):
    if not (root / "index.json").is_file():
        raise ValueError("Missing release index")
    parts = []
    for i, batch in enumerate(batches(root, limit)):
        with tempfile.TemporaryFile() as tmp:
            with tarfile.open(fileobj=tmp, mode="w") as tar:
                for p in batch:
                    info = tarfile.TarInfo(p.relative_to(root).as_posix())
                    info.size = p.stat().st_size
                    with p.open("rb") as f:
                        tar.addfile(info, f)
            key = f"{prefix}/{i:06d}.tar"
            parts.append(store(client, bucket, key, tmp))
            print(f"verified {key}", flush=True)
    return store(client, bucket, prefix + "/complete.json", io.BytesIO(json.dumps(parts).encode()))


def download(client, bucket, prefix, root):
    with client.get_object(Bucket=bucket, Key=prefix + "/complete.json")["Body"] as f:
        parts = json.load(f)
    if not parts or not all(re.fullmatch("[0-9a-f]{64}", s) for s in parts):
        raise ValueError("Bad manifest")
    work = root.with_name(root.name + ".partial")
    if root.exists():
        raise FileExistsError(root)
    work.mkdir(parents=True, exist_ok=True)
    for i, expected in enumerate(parts):
        marker = work / f".verified-{i}"
        if marker.is_file() and marker.read_text() == expected:
            continue
        with tempfile.TemporaryFile() as tmp:
            client.download_fileobj(bucket, f"{prefix}/{i:06d}.tar", tmp)
            tmp.seek(0)
            if sha(tmp) != expected:
                raise ValueError(f"Damaged part {i}")
            tmp.seek(0)
            with tarfile.open(fileobj=tmp) as tar:
                for member in tar:
                    if not member.isfile() or member.name.startswith(("/", ".")) or ".." in Path(member.name).parts:
                        raise ValueError("Invalid archive entry")
                    tar.extract(member, work, filter="data")
        marker.write_text(expected)
    if not (work / "index.json").is_file():
        raise ValueError("Missing downloaded index")
    for i in range(len(parts)):
        (work / f".verified-{i}").unlink()
    work.rename(root)


def client_for(endpoint):
    import boto3

    if not re.fullmatch(r"https://[a-f0-9]{32}(?:\.eu)?\.r2\.cloudflarestorage\.com/?", endpoint):
        raise ValueError("Expected an R2 endpoint")
    return boto3.client("s3", endpoint_url=endpoint, region_name="auto")


if __name__ == "__main__":
    action, folder, bucket, run = sys.argv[1:]
    if not re.fullmatch("[a-zA-Z0-9_-]+", run):
        raise ValueError("Use a unique run name")
    s3 = client_for(os.environ["R2_ENDPOINT"])
    print({"put": upload, "get": download}[action](s3, bucket, "renders/" + run, Path(folder)))
