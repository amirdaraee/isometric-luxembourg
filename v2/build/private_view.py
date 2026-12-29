"""Read-only local viewer for a verified private archive, specs/away.md."""

from collections import OrderedDict
import gzip
import hashlib
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
import io
import json
import mimetypes
from pathlib import Path
import re
import sys
import threading
from urllib.parse import unquote, urlsplit

from v2.config import REPO


class Archive:
    def __init__(self, client, bucket, prefix, index, limit=256 << 20):
        self.s, self.bucket, self.prefix = client, bucket, prefix
        with gzip.GzipFile(fileobj=index) as rows:
            self.files = {name: (i, start, size, digest) for name, i, start, size, digest in map(json.loads, rows)}
        self.lock = threading.Lock()
        self.slots = threading.BoundedSemaphore(12)
        self.cache = OrderedDict()
        self.limit = limit
        self.size = 0

    def get(self, name):
        i, start, size, digest = self.files[name]
        with self.lock:
            if name in self.cache:
                self.cache.move_to_end(name)
                return self.cache[name]
        with self.slots:
            data = b""
            if size:
                obj = self.s.get_object(
                    Bucket=self.bucket, Key=f"{self.prefix}/{i:06d}.tar", Range=f"bytes={start}-{start + size - 1}"
                )
                with obj["Body"] as f:
                    data = f.read()
            if len(data) != size or hashlib.sha256(data).hexdigest() != digest:
                raise ValueError("Invalid archive byte range")
        with self.lock:
            if size <= self.limit and name not in self.cache:
                self.cache[name] = data
                self.size += size
                while self.size > self.limit:
                    self.size -= len(self.cache.popitem(last=False)[1])
        return data


class GeometryPreview:
    """Verified private geometry replacement, never a published release."""

    def __init__(self, base, folder, digest):
        self.base, self.folder = base, Path(folder)
        raw = (self.folder/"overlay.json").read_bytes()
        if hashlib.sha256(raw).hexdigest() != digest:
            raise ValueError("Overlay manifest mismatch")
        spec = json.loads(raw)
        original = base.get("index.json")
        if hashlib.sha256(original).hexdigest() != spec["base"]:
            raise ValueError("Wrong source release")
        self.hashes = spec["sha256"]
        if "index.json" not in self.hashes or any(
                n != "index.json" and not re.fullmatch(r"buffers/\d+/-?\d+_-?\d+\.[gikh]\.bin", n)
                for n in self.hashes):
            raise ValueError("Unexpected overlay file")
        before, after = json.loads(original), json.loads(self.get("index.json"))
        old = before["layers"]["buffers"].pop("tiles")
        new = after["layers"]["buffers"].pop("tiles")
        if before != after or old.keys() != new.keys():
            raise ValueError("Only buffer depths may change in index")
        for z, tiles in new.items():
            if tiles.keys() != old[z].keys():
                raise ValueError("Buffer coverage changed")
            for n, d in tiles.items():
                supplied = [f"buffers/{z}/{n}.{k}.bin" in self.hashes for k in "gikh"]
                if (d != old[z][n] or any(supplied)) and not all(supplied):
                    raise ValueError("Partial buffer replacement")

    def get(self, name):
        if name not in self.hashes:
            return self.base.get(name)
        data = (self.folder/name).read_bytes()
        if hashlib.sha256(data).hexdigest() != self.hashes[name]:
            raise ValueError("Corrupt geometry preview")
        return data


class TransportPreview:
    """Paired roads and depth preview over a verified geometry trial."""

    surface = "transport"

    def __init__(self, base, folder, digest):
        self.base, self.folder = base, Path(folder)
        raw = (self.folder/"overlay.json").read_bytes()
        if hashlib.sha256(raw).hexdigest() != digest:
            raise ValueError("Overlay manifest mismatch")
        spec = json.loads(raw)
        original = base.get("index.json")
        if hashlib.sha256(original).hexdigest() != spec["base"]:
            raise ValueError("Wrong surface preview source")
        self.hashes = spec["sha256"]
        if "index.json" not in self.hashes:
            raise ValueError("Missing trial index")
        before, after = json.loads(original), json.loads(self.get("index.json"))
        expected = {"index.json"}
        self.removed = set()
        for layer in (self.surface, "buffers"):
            files = before["layers"][layer]["files"]
            old = before["layers"][layer].pop("tiles")
            new = after["layers"][layer].pop("tiles")
            if old.keys() != new.keys() or set(spec["tiles"][layer]) != set(old):
                raise ValueError("Missing zoom level")
            parents = None
            for z in sorted(old, key=int):
                names = set(spec["tiles"][layer][z])
                if parents is not None and names != parents:
                    raise ValueError("Missing or unexpected parent")
                if layer == "buffers" and old[z].keys() != new[z].keys():
                    raise ValueError("Buffer coverage changed")
                for name in old[z].keys() | new[z].keys():
                    if name not in names and old[z].get(name) != new[z].get(name):
                        raise ValueError("Unlisted change")
                parents = set()
                for name in names:
                    if not re.fullmatch(r"-?\d+_-?\d+", name):
                        raise ValueError("Unexpected tile")
                    x, y = map(int, name.split("_"))
                    parents.add(f"{x//2}_{y//2}")
                    target = expected if name in new[z] else self.removed
                    target.update(f"{layer}/{z}/{name}.{ext}" for ext in files)
        if before != after or expected != self.hashes.keys():
            raise ValueError("Unexpected or incomplete surface preview")
        if not set(spec["tiles"]["buffers"]["0"]) <= set(spec["tiles"][self.surface]["0"]):
            raise ValueError("Unrelated buffer replacement")

    def get(self, name):
        if name in getattr(self, "removed", ()):
            raise KeyError(name)
        if name not in self.hashes:
            return self.base.get(name)
        data = (self.folder/name).read_bytes()
        if hashlib.sha256(data).hexdigest() != self.hashes[name]:
            raise ValueError("Corrupt surface preview")
        return data


class ArchitecturePreview(TransportPreview):
    """Building and depth comparison only. The original lighting and night data remain separate."""

    surface = "buildings"


class StructurePreview(TransportPreview):
    """Structures and matching buffers, following a verified architecture comparison."""

    surface = "structures"


class MergedPreview:
    """Replace both seasonal composites for the same positions, or bypass stale composites."""

    def __init__(self, base, folder=None, digest=None):
        self.base = base
        raw = base.get("index.json")
        before = json.loads(raw)
        self.hashes = {}
        if folder is None:
            for layer in ("far", "far_bare"):
                before["layers"][layer]["from_zoom"] = before["layers"][layer]["levels"] + 1
            self.index = json.dumps(before, separators=(",", ":")).encode()
            return
        self.folder = Path(folder)
        manifest = (self.folder/"overlay.json").read_bytes()
        if hashlib.sha256(manifest).hexdigest() != digest:
            raise ValueError("Merged preview manifest mismatch")
        spec = json.loads(manifest)
        if spec["base"] != hashlib.sha256(raw).hexdigest():
            raise ValueError("Wrong merged preview base")
        self.hashes = spec["sha256"]
        self.index = (self.folder/"index.json").read_bytes()
        if hashlib.sha256(self.index).hexdigest() != self.hashes["index.json"]:
            raise ValueError("Merged preview index mismatch")
        after = json.loads(self.index)
        expected = {"index.json"}
        for layer in ("far", "far_bare"):
            old = before["layers"][layer].pop("tiles")
            new = after["layers"][layer].pop("tiles")
            if old.keys() != new.keys() or any(old[z].keys() != new[z].keys() for z in old):
                raise ValueError("Merged coverage changed")
            for z, tiles in new.items():
                for name, d in tiles.items():
                    paths = {f"{season}/{z}/{name}.{ext}" for season in ("far", "far_bare")
                             for ext in before["layers"][season]["files"]}
                    if d != old[z][name] or any(p in self.hashes for p in paths):
                        expected.update(paths)
        if before != after or expected != self.hashes.keys():
            raise ValueError("Incomplete seasonal preview")

    def get(self, name):
        if name == "index.json":
            return self.index
        if name not in self.hashes:
            return self.base.get(name)
        data = (self.folder/name).read_bytes()
        if hashlib.sha256(data).hexdigest() != self.hashes[name]:
            raise ValueError("Corrupt merged tile")
        return data


class NightPreview:
    """Compare corrected glass panes while preserving all unrelated window seeds."""

    def __init__(self, base, folder, digest):
        import numpy as np
        import zlib
        from v2.layers.data import NIGHT_DARK

        self.base, self.folder = base, Path(folder)
        manifest = (self.folder/"overlay.json").read_bytes()
        if hashlib.sha256(manifest).hexdigest() != digest:
            raise ValueError("Night preview manifest mismatch")
        spec = json.loads(manifest)
        raw = base.get("index.json")
        if hashlib.sha256(raw).hexdigest() != spec["base"]:
            raise ValueError("Wrong night preview base")
        self.hashes = spec["sha256"]
        before = json.loads(raw)
        expected = {"index.json", "night.json", "windows.bin", "windows.bin.z"}
        expected.update(f"windows/{n}.bin" for n in before["night"]["grid"]["pages"])
        if self.hashes.keys() != expected:
            raise ValueError("Incomplete night pages")
        after = json.loads(self.get("index.json"))
        original = np.frombuffer(base.get("windows.bin"), "<f4").reshape(-1, 8)
        updated = self.get("windows.bin")
        if zlib.decompress(self.get("windows.bin.z")) != updated:
            raise ValueError("Night compression mismatch")
        rows = np.frombuffer(updated, "<f4").reshape(-1, 8)
        before["night"]["windows"] = len(rows)
        if before != after or json.loads(self.get("night.json")) != after["night"]:
            raise ValueError("Unexpected night metadata")
        prior = rows[:len(original)]
        if len(prior) != len(original) or not np.array_equal(prior[:, :7], original[:, :7]):
            raise ValueError("Window order changed")
        retired = prior[:, 7] != original[:, 7]
        if not (np.isin(original[retired, 7], [0, 4]).all() and (prior[retired, 7] == NIGHT_DARK).all()
                and np.isin(rows[len(original):, 7], [0, 4]).all() and np.isfinite(rows).all()):
            raise ValueError("Unexpected night opening")
        seen = np.zeros(len(rows), int)
        for page in after["night"]["grid"]["pages"]:
            part = zlib.decompress(self.get(f"windows/{page}.bin"))
            data = np.frombuffer(part, "<f4").reshape(-1, 9)
            ix = data[:, 8].astype(int)
            if (ix < 0).any() or (ix >= len(rows)).any() or not np.array_equal(ix, data[:, 8]):
                raise ValueError("Bad window seed")
            if not np.array_equal(rows[ix], data[:, :8]):
                raise ValueError("Incorrect window page")
            np.add.at(seen, ix, 1)
        if not (seen == 1).all():
            raise ValueError("Missing or repeated window seed")

    def get(self, name):
        if name not in self.hashes:
            return self.base.get(name)
        data = (self.folder/name).read_bytes()
        if hashlib.sha256(data).hexdigest() != self.hashes[name]:
            raise ValueError("Corrupt night preview")
        return data


def serve(archive, dist, port=5196):
    class Handler(BaseHTTPRequestHandler):
        def do_HEAD(self):
            self.do_GET()

        def do_GET(self):
            if self.headers.get("Host") not in (f"127.0.0.1:{port}", f"localhost:{port}"):
                return self.send_error(403)
            path = unquote(urlsplit(self.path).path)
            try:
                if path.startswith("/data/"):
                    payload = archive.get(path[6:])
                else:
                    file = (dist / (path[1:] or "index.html")).resolve()
                    if not file.is_relative_to(dist) or not file.is_file():
                        return self.send_error(404)
                    payload = file.read_bytes()
                    path = file.name
            except KeyError:
                return self.send_error(404)
            except Exception:
                return self.send_error(502)
            self.send_response(200)
            self.send_header("Content-Type", mimetypes.guess_type(path)[0] or "application/octet-stream")
            self.send_header("Content-Length", str(len(payload)))
            self.send_header("Cache-Control", "private, max-age=120" if path.startswith("/data/") else "no-cache")
            self.send_header("Cross-Origin-Resource-Policy", "same-origin")
            self.end_headers()
            if self.command != "HEAD":
                self.wfile.write(payload)

    class Server(ThreadingHTTPServer):
        request_queue_size = 64

    Server(("127.0.0.1", port), Handler).serve_forever()


def open_view(pod, index_sha, *preview):
    from v2.bakeoff.obj.pack import client

    if not re.fullmatch("[a-z0-9]+", pod):
        raise ValueError("Invalid pod ID")
    s, b = client()
    prefix = "private-v2/city/runs/" + pod

    def load(name):
        with s.get_object(Bucket=b, Key=prefix + "/" + name)["Body"] as stream:
            return stream.read()

    status = json.loads(load("progress.json"))
    if status["pod"] != pod or not status.get("archive"):
        raise ValueError("No complete candidate")
    if hashlib.sha256(load("candidate/complete.json")).hexdigest() != status["archive"]:
        raise ValueError("Archive digest mismatch")
    index = load("index.jsonl.gz")
    if hashlib.sha256(index).hexdigest() != index_sha:
        raise ValueError("Index digest mismatch")
    a = Archive(s, b, prefix + "/candidate", io.BytesIO(index))
    if json.loads(a.get("index.json"))["area"] != "commune":
        raise ValueError("Unexpected release")
    return stack(a, *preview)


def stack(base, *preview, buffers=None):
    """Apply the same ordered revisions for both viewing and validation."""
    if len(preview) % 2 or (len(preview) > 12 and len(preview) % 6):
        raise ValueError("Provide directory and digest per preview")
    kinds = [GeometryPreview, TransportPreview, ArchitecturePreview, StructurePreview,
             MergedPreview, NightPreview]
    kinds += [ArchitecturePreview, MergedPreview, NightPreview] * max(0, (len(preview)-12)//6)
    count = len(preview)//2
    # Without rebuilt seasonal composites, hide stale distant levels.
    if 2 <= count <= 4:
        kinds = kinds[:count] + [MergedPreview]
    else:
        kinds = kinds[:count]
    a = base
    for i, kind in enumerate(kinds):
        a = kind(a, *preview[2*i:2*i+2])
        if buffers is not None:
            buffers.update(name for name in a.hashes if name.startswith("buffers/0/"))
    return a


def main(pod, index_sha, port, *preview):
    a = open_view(pod, index_sha, *preview)
    dist = REPO / "v2/web/dist"
    if not (dist / "index.html").exists():
        raise ValueError("Run npm run build in v2/web first")
    print(f"Private candidate on http://127.0.0.1:{port}/", flush=True)
    serve(a, dist, port)


if __name__ == "__main__":
    main(sys.argv[1], sys.argv[2], int(sys.argv[3]) if len(sys.argv) > 3 else 5196, *sys.argv[4:])
