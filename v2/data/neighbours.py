"""What lies round the city (spec: v2/docs/specs/neighbours.md): a data root of its own, so that the same stages build it
and nothing of the city's is touched.

    python -m v2.data.neighbours prepare        the six communes' buildings as one archive, and links to what is shared
    python -m v2.data.neighbours photo <area>   the aerial photo's tiles
    python -m v2.data.neighbours build findel scene [...]     as python -m v2.build, with that root and neighbours.json
    python -m v2.data.neighbours export findel [...]          its world, as python -m v2.three.export
    python -m v2.data.neighbours extras findel                what is added to it, as python -m v2.three.extras
    python -m v2.data.neighbours glass findel                 which of its buildings are glass, as python -m v2.data.glass

The state publishes its 3D buildings a commune a file (ACT 2023 v2, CC0). The stages read one archive by one name, so
the six are written as one CityGML with all their sheets; a sheet's name holds its commune's and is its own.
Settings that differ (v2/config/neighbours.json; under "apart" those of one part only, V2_PART) are laid over params.json from here: v2.config is part of every
stage's key, and a line changed there would build the city again."""
from __future__ import annotations

import json
import os
import shutil
import subprocess
import sys
import zipfile
from pathlib import Path

from v2 import config
from v2.config import REPO

DATA = REPO / "data"
ROOT = DATA / "v2" / "ring" / "data"
COMMUNES = ("sandweiler", "niederanven", "hesperange", "strassen", "bertrange", "walferdange")
NAME = "act2023v2-bati3d-{}.zip"
END = b"</core:CityModel>"
RANGE_M = (200, 450)                                                # the lowest and highest the map's first box reckons with


def laid_over(p, over):
    return {**p, **{k: laid_over(p[k], v) if isinstance(v, dict) and isinstance(p.get(k), dict) else v for k, v in over.items()}}


def settle(was=config.load_json):
    """This process (and those it starts, which come by here too) works in the neighbours' root with their settings."""
    os.environ.update(ISOLUX_DATA=str(ROOT), V2_NEIGHBOURS="1", PYTHONPATH=str(Path(__file__).with_name("large_sheets")))
    over = json.loads((config.CONFIG / "neighbours.json").read_text())
    own = over.pop("apart").get(os.environ.get("V2_PART", ""), {})       # (a part's own settings: put with the others' they would change all keys)
    rivers = own.pop("rivers", None)
    over = laid_over(over, own)
    if rivers:
        from v2.build import stages
        from v2.data.rivers import stage
        made = stages.graph

        def graph():
            g = made()
            g.stages = stage(g.stages, rivers)
            return g
        stages.graph = graph
    config.load_json = lambda name: laid_over(was(name), over) if name == "params.json" else was(name)
    config.params.cache_clear()


if os.environ.get("V2_NEIGHBOURS"):
    settle()


def joined(sources, to):
    """Several communes' archives as one: one CityGML, and every sheet under its own name."""
    part = to.with_suffix(".part")
    with zipfile.ZipFile(part, "w", zipfile.ZIP_STORED, allowZip64=True) as out:
        zips = [zipfile.ZipFile(s) for s in sources]
        gml = zipfile.ZipInfo("neighbours.gml")
        gml.compress_type = zipfile.ZIP_DEFLATED
        with out.open(gml, "w", force_zip64=True) as f:
            for i, z in enumerate(zips):
                name = next(n for n in z.namelist() if n.endswith(".gml"))
                with z.open(name) as g:
                    head = b""
                    while b"</gml:boundedBy>" not in head:
                        more = g.read(1 << 16)
                        assert more, f"{name}: no envelope"
                        head += more
                    a, b = head.split(b"</gml:boundedBy>", 1)
                    if i == 0:
                        f.write(a + b"</gml:boundedBy>")
                    tail = b
                    while more := g.read(1 << 22):
                        f.write(tail[:-64])
                        tail = tail[-64:] + more
                    assert tail.count(END) == 1, f"{name}: not whole"
                    f.write(tail[:tail.index(END)])
            f.write(END)
        seen = set()
        for z in zips:
            for n in z.infolist():
                if not n.filename.endswith(".gml") and not n.is_dir():
                    assert n.filename not in seen, n.filename
                    seen.add(n.filename)
                    with z.open(n) as g, out.open(zipfile.ZipInfo(n.filename), "w") as f:
                        shutil.copyfileobj(g, f, 1 << 20)
    part.rename(to)
    return len(seen)


def link(at, to):
    if not at.exists() and not at.is_symlink():
        at.parent.mkdir(parents=True, exist_ok=True)
        at.symlink_to(os.path.relpath(to, at.parent))


def prepare():
    raw, work = ROOT / "raw", ROOT / "work"
    for n in ("gtfs", "lidar", "osm", "terrarium"):
        link(raw / n, DATA / "raw" / n)
    for n in ("terrain.npz",):
        link(work / n, DATA / "work" / n)
    for n in ("fetch_city_trees", "fetch_city_works"):
        if (DATA / "v2" / "_shared" / n).exists():
            link(ROOT / "v2" / "_shared" / n, DATA / "v2" / "_shared" / n)
    # (the aerial photo's tiles are its own: a tile more in the city's folder would change the keys of what reads it)
    (raw / "ortho2023").mkdir(parents=True, exist_ok=True)
    (raw / "bati3d").mkdir(parents=True, exist_ok=True)
    to = raw / "bati3d" / NAME.format("luxembourg")                    # the name the stages know
    if not to.exists():
        print(joined([DATA / "raw" / "bati3d" / NAME.format(c) for c in COMMUNES], to), "sheets,", to.stat().st_size // 10 ** 6, "MB")
    if not (work / "buildings.npz").exists():
        code = "import common,pathlib,sys; common.BATI_ZIP=pathlib.Path(sys.argv[1]); common.WORK=pathlib.Path(sys.argv[2]); import parse_citygml; parse_citygml.main()"
        subprocess.run([str(REPO / "pipeline/.venv/bin/python"), "-c", code, str(to), str(work)], cwd=REPO / "pipeline", check=True)


def emptied(d):
    """The same lists with nothing in them."""
    return {k: emptied(v) for k, v in d.items()} if isinstance(d, dict) else [] if isinstance(d, list) else d


def release(area):
    """What a world takes from a release (models, settings, palette): the city's, with no events and a box of the area's own."""
    from types import SimpleNamespace

    from v2.data.geo import area_polygon
    from v2.three.export import extent
    city = DATA / "v2" / "city" / "release"
    city = city / json.loads((city / "current.json").read_text())["folder"]
    home = ROOT / "v2" / area / "release"
    out = home / city.name
    out.mkdir(parents=True, exist_ok=True)
    for n in ("models.json", "models.bin"):
        link(out / n, city / n)
    idx = {**json.loads((city / "index.json").read_text()), "area": area, "extent_px": extent(SimpleNamespace(polygon=area_polygon(area)), RANGE_M)}
    for n, d in (("index.json", idx), ("events.json", emptied(json.loads((city / "events.json").read_text()))), ("info.json", {})):
        (out / n).write_text(json.dumps(d))
    (home / "current.json").write_text(json.dumps({"folder": out.name}))


def main(argv):
    os.environ.setdefault("V2_PART", argv[1] if len(argv) > 1 else "")
    if argv[:1] == ["prepare"]:
        return prepare()
    if argv[:1] == ["photo"]:                                         # the aerial photo's tiles: photo <area> [...]
        settle()
        from v2.data.fetch.ortho import main as photo
        return photo(argv[1:])
    if argv[:1] == ["build"]:
        settle()
        from v2.build.__main__ import main as build
        return build(argv[1:])
    if argv[:1] == ["export"]:
        settle()
        release(argv[1])
        from v2.three.export import main as export
        return export(argv[1:])
    if argv[:1] == ["extras"]:
        settle()
        from v2.three.extras.build import main as extras
        return extras(argv[1:])
    if argv[:1] == ["glass"]:
        settle()
        from v2.data.glass import main as glass
        return glass(argv[1:])
    raise SystemExit(__doc__)


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
