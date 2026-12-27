"""Entrypoint after the Pod has installed boto3 (specs/obj.md)."""

import hashlib
import json
import os
from pathlib import Path
import subprocess
import sys
import tarfile

import boto3


def main():
    root = Path("/work")
    root.mkdir(exist_ok=True)
    os.chdir(root)
    os.environ.update(json.loads(os.environ.pop("RENDER_CONFIG")))
    bucket = os.environ["R2_PRIVATE_BUCKET"]
    assert bucket == "isometric-luxembourg-renders"
    client = boto3.client("s3", endpoint_url=os.environ["R2_ENDPOINT"], region_name="auto")
    prefix = "renders/" + os.environ["RUNPOD_POD_ID"]

    def progress(stage):
        print(stage, flush=True)
        client.put_object(Bucket=bucket, Key=prefix + "/progress.json", Body=json.dumps({"stage": stage}).encode())

    client.head_bucket(Bucket=bucket)
    for var in ("CODE_KEY", "DATA_KEY"):
        progress("downloading " + var)
        key = os.environ[var]
        tmp = root / "bundle.tmp"
        client.download_file(bucket, key, str(tmp))
        with tmp.open("rb") as f:
            if hashlib.file_digest(f, "sha256").hexdigest() != key.split("/")[1]:
                raise RuntimeError("Bad bundle")
        with tarfile.open(tmp) as tar:
            tar.extractall(root, filter="data")
        tmp.unlink()
    progress("installing render dependencies")
    subprocess.run(
        [sys.executable, "-m", "pip", "install", "-q", "--only-binary=:all:", "-r", "v2/requirements.txt"],
        check=True,
    )
    progress("starting private preview")
    os.execv(sys.executable, [sys.executable, "-u", "-m", "v2.bakeoff.obj.worker"])


if __name__ == "__main__":
    main()
