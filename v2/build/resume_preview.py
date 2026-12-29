"""Recover a private front comparison from its pinned receipt. See specs/away.md."""
import argparse
import hashlib
import json
from pathlib import Path
import re

from v2.build import archive, private_view


def recover(client, bucket, receipt, dest):
    """Reuse completed comparisons or resume verified archive batches after interruption."""
    args = []
    layers = receipt["layers"]
    if not 1 <= len(layers) <= 5:
        raise ValueError("Unexpected preview count")
    for layer, expected in zip(layers, ("geometry", "transport", "architecture", "structures", "merged")):
        key = layer["prefix"]
        if layer["name"] != expected or not re.fullmatch("private-v2/city/validation/[a-z0-9-]+/[a-z0-9-]+", key):
            raise ValueError("Unexpected preview source")
        if not re.fullmatch("[0-9a-f]{64}", layer["manifest"]):
            raise ValueError("Bad preview digest")
        folder = dest/("private-"+expected+"-overlay")
        if not folder.exists():
            with client.get_object(Bucket=bucket, Key=key+"/complete.json")["Body"] as f:
                if archive.sha(f) != layer["archive"]:
                    raise ValueError("Archive source mismatch")
            archive.download(client, bucket, key, folder)
        if hashlib.sha256((folder/"overlay.json").read_bytes()).hexdigest() != layer["manifest"]:
            raise ValueError("Unexpected local preview")
        args.extend([str(folder), layer["manifest"]])
    return args


if __name__ == "__main__":
    from v2.bakeoff.obj.pack import client

    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("receipt", type=Path)
    parser.add_argument("digest")
    parser.add_argument("dest", type=Path)
    parser.add_argument("--port", type=int, default=5199)
    args = parser.parse_args()
    raw = args.receipt.read_bytes()
    if hashlib.sha256(raw).hexdigest() != args.digest:
        raise ValueError("Unrecognised preview receipt")
    data = json.loads(raw)
    previews = recover(*client(), data, args.dest)
    private_view.main(data["pod"], data["index"], args.port, *previews)
