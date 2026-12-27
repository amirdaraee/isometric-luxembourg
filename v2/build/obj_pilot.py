"""Set up a private, isolated V2 square at Saint-Joseph (specs/obj.md)."""
import argparse
import json
import os
from pathlib import Path
import shutil
import subprocess
import sys

import pyproj
import shapely as sh
from shapely.geometry import mapping

from v2.config import REPO, data_root
from v2.data.geo import area_polygon


def outline(lon, lat):
    x, y = pyproj.Transformer.from_crs(4326, 2169, always_xy=True).transform(lon, lat)
    bounds = sh.box(x-94, y-94, x+94, y+94)
    if not area_polygon("commune").covers(bounds) or bounds.intersects(area_polygon("test")):
        raise ValueError("Pilot must be in the city and clear of the approved test area")
    geo = sh.transform(bounds, pyproj.Transformer.from_crs(2169, 4326, always_xy=True).transform, interleaved=False)
    return dict(type="FeatureCollection", name="square", features=[
        dict(type="Feature", properties={"name": "Private OBJ pilot"}, geometry=mapping(geo))])


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("model", type=Path)
    parser.add_argument("destination", type=Path)
    parser.add_argument("--centre", type=float, nargs=2, default=(6.12102, 49.62065))
    args = parser.parse_args()
    if os.environ.get("ISOLUX_DATA") or os.environ.get("PYTHONPATH"):
        raise ValueError("Run from the repository with default data and Python paths")
    from v2.data.scene.front_reader import torch_python
    os.environ["V2_TORCH_PYTHON"] = torch_python()
    os.environ["V2_WORKERS"] = "1"
    geo = outline(*args.centre)
    root = data_root()
    work = args.destination.resolve()
    work.relative_to(root)
    work.mkdir(exist_ok=False)
    sample = work / "sample"
    sample.mkdir()
    d = work / "data"
    (d / "raw/bati3d").mkdir(parents=True)
    (d / "work").mkdir()
    (d / "PRIVATE_OBJ_PILOT").touch()
    for name in ("gtfs", "lidar", "ortho2023", "osm", "terrarium"):
        (d / "raw" / name).symlink_to(root / "raw" / name)
    (d / "work/terrain.npz").symlink_to(root / "work/terrain.npz")
    for name in ("pipeline", "web"):
        (work / name).symlink_to(REPO / name)
    shutil.copytree(root / "v2/_shared", d / "v2/_shared")
    shutil.copytree(REPO / "v2", work / "v2", ignore=shutil.ignore_patterns("node_modules", "__pycache__", ".pytest_cache"))
    (work / "v2/config/areas/square.geojson").write_text(json.dumps(geo))
    run = [sys.executable, "-m"]
    subprocess.run(run + ["v2.build", "square", "fetch_lidar", "fetch_trees", "scene_water"], cwd=work, check=True)
    capture = [str(REPO / "pipeline/.venv/bin/python"), "-m", "v2.bakeoff.obj.source", "sample",
               str(args.model.resolve()), str(root / "v2/obj-review/mesh.idx"), str(sample), *map(str, args.centre), "190"]
    for phase in ("prepare", "export"):
        subprocess.run(capture, cwd=REPO, check=True)
        subprocess.run(run + ["v2.data.scene.obj_input", phase], cwd=work, check=True)
    subprocess.run(run + ["v2.build", "square", "g0"], cwd=work, check=True)


if __name__ == "__main__":
    main()
