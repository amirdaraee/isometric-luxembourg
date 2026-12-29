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
    if not layers or (len(layers) > 6 and len(layers) % 3):
        raise ValueError("Unexpected preview count")
    order = ["geometry", "transport", "architecture", "structures", "merged", "night"]
    for i in range(1, (len(layers)-6)//3+1):
        order.extend(f"{name}-{i}" for name in ("architecture", "merged", "night"))
    for layer, expected in zip(layers, order):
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
    parser.add_argument("receipt", help="Local receipt file or private R2 object key")
    parser.add_argument("digest")
    parser.add_argument("dest", type=Path)
    parser.add_argument("--port", type=int, default=5199)
    action = parser.add_mutually_exclusive_group()
    action.add_argument("--download", type=Path)
    action.add_argument("--estimate", action="store_true")
    args = parser.parse_args()
    s, b = client()
    if re.fullmatch("private-v2/city/validation/[a-z0-9-]+/[a-z0-9-]+[.]json", args.receipt):
        with s.get_object(Bucket=b, Key=args.receipt)["Body"] as f:
            raw = f.read()
    else:
        raw = Path(args.receipt).read_bytes()
    if hashlib.sha256(raw).hexdigest() != args.digest:
        raise ValueError("Unrecognised preview receipt")
    data = json.loads(raw)
    previews = recover(s, b, data, args.dest)
    if args.download or args.estimate:
        from v2.build.front_download import download
        view = private_view.open_view(data["pod"], data["index"], *previews)
        download(view, args.download, args.digest, estimate=args.estimate)
    else:
        private_view.main(data["pod"], data["index"], args.port, *previews)
