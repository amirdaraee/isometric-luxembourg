"""Private openings comparison with a fixed, checked city paint input (specs/obj.md)."""
import json
from pathlib import Path
import shutil

from v2.build.graph import fingerprint
from v2.build.hybrid_compare import SOURCE, hybrid_openings, read
from v2.build.hybrid_pilot import current
from v2.build.stages import graph
from v2.config import params, raw_dir, v1_work
from v2.data.geo import area_polygon
from v2.data.scene import buildings, photopaint

# Reviewed snapshot. Its painter differs only in how it locates the ACT archive.
PAINT_KEY = "d2aec89946a038fbf55d2472322bbc61bfd7001d0c3e8c6afafb01d4d789a539"


def checked_paint(ctx):
    folder = SOURCE.parent / "city-paint"
    m = read(folder / "manifest.json")
    if (m["status"] != "ok" or m["key"] != PAINT_KEY or m["area"] != "commune"
            or m["params"]["photo_paint"] != params()["photo_paint"]):
        raise ValueError("Expected the reviewed city paint snapshot")
    for path in (raw_dir() / buildings.BATI, v1_work() / "buildings.npz"):
        if fingerprint(path.resolve()) not in m["raw"]:
            raise ValueError(f"Different source for {path.name}")
    photopaint.even(m["summary"]["walls_by_direction"], params()["photo_paint"])
    if not m["summary"]["on"] or any(not (folder / f).is_file() for f in m["files"]):
        raise ValueError("Incomplete paint snapshot")
    shutil.copyfile(folder / "paint.json", ctx.out / "paint.json")
    (ctx.out / "tiles").symlink_to((folder / "tiles").resolve())
    return dict(m["summary"], snapshot=m["key"])


def run():
    if not SOURCE.is_dir() or area_polygon("square").intersects(area_polygon("test")):
        raise ValueError("Use a private pilot outside the approved area")
    results = {}
    failed = False
    for name in ("state", "openings"):
        g = graph()
        paint = g.stages["scene_photo_paint"]
        paint.fn = checked_paint
        paint.raw = lambda area: [SOURCE.parent / "city-paint", raw_dir() / buildings.BATI,
                                  v1_work() / "buildings.npz"]
        paint.code += ("v2.data.scene.photopaint",)
        if name == "openings":
            stage = g.stages["scene_openings"]
            stage.fn = hybrid_openings
            stage.code += ("v2.data.scene.openings",)
            original = stage.raw
            stage.raw = lambda area: original(area) + [SOURCE]
        status = g.build("square", ["g0", "layer_buildings"], workers=1)
        failed |= bool(status)
        results[name] = dict(layer=str(current("layer_buildings")), status=status)
    (SOURCE.parent / "control.json").write_text(json.dumps(results, indent=2))
    return int(failed)


if __name__ == "__main__":
    raise SystemExit(run())
