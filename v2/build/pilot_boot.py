"""Standalone entry for an approved CPU pilot only (specs/away.md). Python 3.12 and boto3."""
import hashlib
import json
import os
from pathlib import Path
import re
import sys
import tarfile
import tempfile
import time


def fetch(client, bucket, expected, work):
    """The trusted manifest digest comes from the operator, outside the bucket."""
    if not re.fullmatch("[a-f0-9]{64}", expected):
        raise ValueError("Invalid package ID")
    if work.exists() and any(work.iterdir()):
        raise FileExistsError(work)
    work.mkdir(parents=True, exist_ok=True)
    prefix = f"private-v2/pilots/{expected}/"
    with tempfile.TemporaryDirectory(dir=work) as tmp:
        hashes = {"sha256.json": expected}
        for name in ("sha256.json", "source.tar", "job_draw.json", "inputs.tar"):
            path = Path(tmp) / name
            with path.open("w+b") as f:
                client.download_fileobj(bucket, prefix + name, f)
                f.seek(0)
                if hashlib.file_digest(f, "sha256").hexdigest() != hashes[name]:
                    raise ValueError(f"Bad checksum for {name}")
            if name == "sha256.json":
                hashes = json.loads(path.read_text())
        job = (Path(tmp) / "job_draw.json").read_bytes()
        if json.loads(job)["area"] != "square":
            raise ValueError("Only a square pilot is allowed")
        for name, folder in (("source.tar", "repo"), ("inputs.tar", "data/v2")):
            with tarfile.open(Path(tmp) / name) as tar:
                tar.extractall(work / folder, filter="data")
        (work / "job_draw.json").write_bytes(job)


def main(package, approved, deadline):
    import boto3
    if (approved != os.environ["RUNPOD_POD_ID"] or not os.environ["RUNPOD_API_KEY"]
            or not re.fullmatch("[a-zA-Z0-9_-]+", approved) or not 0 < int(deadline) - time.time() <= 3600):
        raise ValueError("Missing pilot authorization or invalid deadline")
    endpoint = os.environ["R2_ENDPOINT"]
    if not re.fullmatch(r"https://[a-f0-9]{32}(?:\.eu)?\.r2\.cloudflarestorage\.com/?", endpoint):
        raise ValueError("Expected private R2 endpoint")
    work = Path("/work")
    fetch(boto3.client("s3", endpoint_url=endpoint, region_name="auto"),
          os.environ["R2_PRIVATE_BUCKET"], package, work)
    (work / "deadline").write_text(deadline)
    (work / "approved-pod").write_text(approved)
    os.environ.update(V2_ART="a", V2_DETAIL="2", V2_HEADING="0")
    os.chdir(work / "repo")
    os.execvp("bash", ["bash", "v2/build/away_pod.sh", "pilot"])


if __name__ == "__main__":
    main(*sys.argv[1:])
