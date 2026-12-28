"""Private, content-addressed V2 city input transport (specs/away.md)."""
from concurrent.futures import ThreadPoolExecutor
import hashlib
import io
import json
from pathlib import Path

from v2.build.archive import store
from v2.config import REPO, v2_data, raw_dir, params


def read(path):
    return json.loads(path.read_text())


def current(stage):
    root = v2_data() / "commune" / stage
    marker = read(root / "current.json")
    folder = root / marker["folder"]
    m = read(folder / "manifest.json")
    if marker["key"] != m["key"] or m["status"] != "ok":
        raise ValueError(stage)
    return folder


def inputs():
    gate = read(current("g0") / "manifest.json")
    if not gate["summary"]["passed"]:
        raise ValueError("Unapproved source scene")
    scope = read(Path(gate["deps"]["check_scope"]["folder"]) / "manifest.json")
    scene = current("scene")
    if scope["deps"]["scene"]["key"] != read(scene / "manifest.json")["key"]:
        raise ValueError("Scene differs from checked data")
    folders = [scene, current("g0"), current("scene_openings"), current("scene_wall_photos")]
    folders.extend(Path(v["folder"]) for v in read(scene / "scene.json")["parts"].values())
    folders.extend(Path(v["folder"]) for v in gate["deps"].values())
    shared = v2_data() / "_shared"
    for stage in sorted(shared.glob("fetch_*")):
        folders.append(stage / read(stage / "current.json")["folder"])
    for folder in folders:
        m = read(folder / "manifest.json")
        if m["status"] != "ok":
            raise ValueError(folder)
        for f in ["manifest.json", *m["files"]]:
            p = folder / f
            yield p, str(p.relative_to(REPO))
    for p in [raw_dir() / "osm/places.json", *sorted((raw_dir()/params()["transit"]["gtfs_dir"]).glob("*.txt")),
              *sorted((raw_dir()/"ortho2023/18").glob("*.jpg"))]:
        yield p, str(p.relative_to(REPO))


def upload(client, bucket, out):
    prefix = "private-v2/city/inputs/"
    entries, pieces = {}, []
    size = 0
    for p, name in inputs():
        if name in entries:
            continue
        length = p.stat().st_size
        entries[name] = [size, length]
        pieces.append((p, length))
        size += length
    limit = 64 << 20

    def chunks():
        buf = bytearray()
        for path, length in pieces:
            with path.open("rb") as stream:
                while length:
                    data = stream.read(min(limit-len(buf), length))
                    if not data:
                        raise ValueError(path)
                    length -= len(data)
                    buf.extend(data)
                    if len(buf) == limit:
                        yield bytes(buf)
                        buf.clear()
        if buf:
            yield bytes(buf)

    def put(data):
        sha = hashlib.sha256(data).hexdigest()
        return store(client, bucket, prefix + sha, io.BytesIO(data))

    print(len(entries), size, "bytes", flush=True)
    pending, hashes = [], []
    with ThreadPoolExecutor(4) as pool:
        for chunk in chunks():
            pending.append(pool.submit(put, chunk))
            if len(pending) >= 5:
                hashes.append(pending.pop(0).result())
                print(len(hashes), flush=True)
        hashes.extend(f.result() for f in pending)
    body = json.dumps(dict(files=entries, chunks=hashes, limit=limit, size=size)).encode()
    key = put(body)
    out.write_bytes(body)
    print("verified", key, flush=True)


if __name__ == "__main__":
    from v2.bakeoff.obj.pack import client
    upload(*client(), REPO / "data/server-prep-v2/city-inputs.json")
