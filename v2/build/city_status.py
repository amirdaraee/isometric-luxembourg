"""Private commune progress and verified retrieval (specs/away.md)."""
import argparse
import hashlib
import json
from pathlib import Path
import re
import shutil

from v2.build import archive


def get(client, bucket, pod, destination=None):
    if not re.fullmatch("[a-z0-9]+", pod):
        raise ValueError("Invalid pod ID")
    prefix = f"private-v2/city/runs/{pod}"
    def read(key):
        with client.get_object(Bucket=bucket, Key=prefix + "/" + key)["Body"] as f:
            return f.read()
    status = json.loads(read("progress.json"))
    if status["pod"] != pod:
        raise ValueError("Wrong pod")
    print(json.dumps(status, indent=2))
    if destination is None:
        return
    if not status.get("archive"):
        raise ValueError("No complete private archive yet")
    if hashlib.sha256(read("candidate/complete.json")).hexdigest() != status["archive"]:
        raise ValueError("Candidate manifest differs")
    if destination.exists():
        raise FileExistsError(destination)
    destination.parent.mkdir(exist_ok=True, parents=True)
    pages = client.get_paginator("list_objects_v2").paginate(Bucket=bucket, Prefix=prefix+"/candidate/")
    size = sum(item["Size"] for page in pages for item in page.get("Contents", []))
    partial = destination.with_name(destination.name+".partial")
    saved = sum(p.stat().st_size for p in partial.rglob("*") if p.is_file())
    if shutil.disk_usage(destination.parent).free < size - saved + (4 << 30):
        raise ValueError("Insufficient disk space for the commune")
    archive.download(client, bucket, prefix+"/candidate", destination)


if __name__ == "__main__":
    from v2.bakeoff.obj.pack import client
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("pod")
    parser.add_argument("--download", type=Path, help="New directory for the private candidate, including if checks failed")
    args = parser.parse_args()
    get(*client(), args.pod, args.download)
