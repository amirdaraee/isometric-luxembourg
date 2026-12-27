"""Stage the private front-view inputs with no state building assets (specs/obj.md)."""

import hashlib
import io
import json
import os
from pathlib import Path
import subprocess
import sys
import tarfile

from v2.bakeoff.obj.scene import current
from v2.config import REPO, params, raw_dir
from v2.build.archive import client_for


def config():
    path = Path.home() / ".config/isometric-lu/r2-renders.env"
    if path.stat().st_mode & 0o077:
        raise PermissionError("Private configuration must be owner-only")
    data = dict(l.split("=", 1) for l in path.read_text().splitlines() if l)
    if data["R2_PRIVATE_BUCKET"] != "isometric-luxembourg-renders":
        raise ValueError("Wrong render bucket")
    return data


def client():
    data = config()
    os.environ.update(data)
    return client_for(data["R2_ENDPOINT"]), data["R2_PRIVATE_BUCKET"]


def pack(area, scene, dest):
    index = json.loads((scene / "scene.json").read_text())
    assert index["area"] == area and index.get("obj_preview")
    assert set(index["parts"]) == set(
        "buildings facades roofs terrain water places structures trees transit transport groundcover".split()
    )
    with tarfile.open(dest, "w") as tar:
        for name, part in index["parts"].items():
            folder = Path(part["folder"])
            if name in ("buildings", "facades", "roofs"):
                assert folder.resolve() == scene.resolve()
                files = [name + ".json"] + (["mesh.npz"] if name == "buildings" else [])
            else:
                files = part["files"]
            for f in files:
                tar.add(folder / f, arcname=f"parts/{name}/{f}", recursive=False)
            part.clear()
            part["folder"] = "parts/" + name
        for name in ("fetch_osm_ground", "fetch_osm_transport", "fetch_city_works", "fetch_osm_monuments"):
            for f in current("_shared", name).glob("*.json"):
                if f.name != "manifest.json":
                    tar.add(f, arcname=f"deps/{name}/{f.name}")
        raw = ("osm/places.json", params()["transit"]["gtfs_dir"])
        for f in raw:
            tar.add(raw_dir() / f, arcname=f"data/raw/{f}")
        for f in ("web/public/data/landmarks.json", "web/public/landmarks"):
            tar.add(REPO / f, arcname=f)
        info = tarfile.TarInfo("scene.json")
        data = json.dumps(index).encode()
        info.size = len(data)
        tar.addfile(info, io.BytesIO(data))


def code(dest):
    paths = subprocess.check_output(["git", "ls-files", "v2"], cwd=REPO, text=True).splitlines()
    with tarfile.open(dest, "w:gz") as tar:
        for name in sorted(set(paths) | {str(p.relative_to(REPO)) for p in (REPO / "v2/bakeoff/obj").glob("*.py")}):
            if name.endswith((".py", ".json", ".geojson", ".txt", ".npz")) and not name.startswith(
                ("v2/docs/", "v2/web/")
            ):
                tar.add(REPO / name, arcname=name)


def stage(path):
    s, b = client()
    with path.open("rb") as f:
        digest = hashlib.file_digest(f, "sha256").hexdigest()
    key = f"private-input/{digest}/{path.name}"
    s.upload_file(str(path), b, key)
    with s.get_object(Bucket=b, Key=key)["Body"] as f:
        if hashlib.file_digest(f, "sha256").hexdigest() != digest:
            raise RuntimeError("Upload verification failed")
    print(key, flush=True)
    path.with_suffix(".key").write_text(key)


if __name__ == "__main__":
    path = Path(sys.argv[1])
    if len(sys.argv) == 4:
        pack(sys.argv[2], Path(sys.argv[3]), path)
    else:
        code(path)
    stage(path)
