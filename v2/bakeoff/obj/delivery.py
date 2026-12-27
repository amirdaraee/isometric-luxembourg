"""Private, seekable front-view archive on R2 (specs/obj.md, specs/away.md)."""

import gzip
import io
import json
from pathlib import Path
import tarfile
import tempfile

from v2.build.archive import batches, store


class Delivery:
    """Store each tile layer once. Keep the final manifest unpublished until verification."""

    def __init__(self, client, bucket, prefix, limit=256 << 20):
        self.client, self.bucket, self.prefix = client, bucket, prefix
        self.limit = limit
        self.parts = []
        self.layers = set()
        self.index = tempfile.TemporaryFile()
        self.zipped = gzip.GzipFile(fileobj=self.index, mode="wb", mtime=0, compresslevel=3)

    def put(self, name, stream):
        return store(self.client, self.bucket, self.prefix + "/" + name, stream)

    def add(self, root, layer=""):
        for files in batches(root, self.limit):
            entries = []
            with tempfile.TemporaryFile() as tmp:
                with tarfile.open(fileobj=tmp, mode="w") as archive:
                    for p in files:
                        rel = p.relative_to(root)
                        if not layer and rel.parts[0] in self.layers:
                            continue
                        name = (Path(layer) / rel).as_posix()
                        info = tarfile.TarInfo(name)
                        info.size = p.stat().st_size
                        with p.open("rb") as f:
                            archive.addfile(info, f)
                        offset = tmp.tell() - ((info.size + 511) // 512) * 512
                        entries.append((name, len(self.parts), offset, info.size))
                if not entries:
                    continue
                key = f"{len(self.parts):06d}.tar"
                digest = self.put(key, tmp)
                self.parts.append(digest)
                for entry in entries:
                    self.zipped.write(json.dumps(entry, separators=(",", ":")).encode() + b"\n")
        if layer:
            self.layers.add(layer)
            self.put("checkpoints/" + layer + ".json", io.BytesIO(json.dumps(self.parts).encode()))

    def prepare(self, release):
        if not (release / "index.json").is_file():
            raise ValueError("Missing release index")
        self.add(release)
        self.zipped.close()
        self.put("files.jsonl.gz", self.index)
        self.index.close()
        self.put("pending.json", io.BytesIO(json.dumps(self.parts).encode()))

    def finish(self, release):
        if not self.index.closed:
            self.prepare(release)
        return self.put("complete.json", io.BytesIO(json.dumps(self.parts).encode()))


def read_entry(client, bucket, prefix, location):
    part, offset, length = location
    if not length:
        return b""
    key = f"{prefix}/{part:06d}.tar"
    with client.get_object(Bucket=bucket, Key=key, Range=f"bytes={offset}-{offset + length - 1}")["Body"] as f:
        data = f.read()
    if len(data) != length:
        raise IOError("Incomplete tile")
    return data


def restore_layers(client, bucket, prefix, root, expected, latest):
    """Reuse a named, verified checkpoint on a fresh machine with identical inputs."""
    from v2.build.archive import sha
    from v2.layers.stages import RELEASE_LAYERS

    if latest not in RELEASE_LAYERS:
        raise ValueError("Invalid checkpoint")
    with client.get_object(Bucket=bucket, Key=prefix + "/inputs.json")["Body"] as f:
        if json.load(f) != expected:
            raise ValueError("Checkpoint uses different inputs")
    with client.get_object(Bucket=bucket, Key=prefix + "/checkpoints/" + latest + ".json")["Body"] as f:
        parts = json.load(f)
    restored = set()
    for i, digest in enumerate(parts):
        with tempfile.TemporaryFile() as tmp:
            client.download_fileobj(bucket, f"{prefix}/{i:06d}.tar", tmp)
            tmp.seek(0)
            if sha(tmp) != digest:
                raise ValueError(f"Damaged checkpoint part {i}")
            tmp.seek(0)
            with tarfile.open(fileobj=tmp) as archive:
                for entry in archive:
                    path = Path(entry.name)
                    if not entry.isfile() or ".." in path.parts or path.parts[0] not in RELEASE_LAYERS:
                        raise ValueError("Bad checkpoint path")
                    layer = path.parts[0]
                    target = root / ("layer_" + layer + ".part") / "tiles" / path.relative_to(layer)
                    target.parent.mkdir(parents=True, exist_ok=True)
                    with archive.extractfile(entry) as src, target.open("xb") as out:
                        import shutil

                        shutil.copyfileobj(src, out)
                    restored.add(layer)
    if latest not in restored or any(
        not (root / ("layer_" + k + ".part") / "tiles/index.json").exists() for k in restored
    ):
        raise ValueError("Missing layer")
    return {"layer_" + k for k in restored}
