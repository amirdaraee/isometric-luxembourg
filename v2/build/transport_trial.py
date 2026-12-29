"""Private city transport pilot against a verified frozen release. See specs/away.md."""
import hashlib
import json
from pathlib import Path

from v2.build import archive
from v2.build.transport_delta import affected
from v2.build.validation_worker import fetch
from v2.checks.framework import Report
from v2.checks.layer_checks import _l41, _l46, _l47
from v2.layers.common import Scene, Tile
from v2.layers.stages import LOSSLESS, QUALITY
from v2.layers.tiles import layer_writer, run_tiles


_warm = None


class TransportJob:
    name = "transport"

    def __call__(self, renderer, tile):
        global _warm
        _warm = renderer
        return layer_writer(self.name, self.name in LOSSLESS)(renderer, tile)


def combine(rel, overlay, dest, selected, new):
    """Make an isolated z0 check directory without editing either source."""
    index = json.loads((rel/"index.json").read_text())
    depths = index["layers"]["transport"]["tiles"]["0"]
    if not new.keys() <= selected:
        raise ValueError("Unexpected transport tile")
    for name in selected:
        depths.pop(name, None)
    depths.update(new)
    target = dest/"transport/0"
    target.mkdir(parents=True)
    (dest/"ground").symlink_to((rel/"ground").resolve(), target_is_directory=True)
    for name in depths:
        root = overlay if name in new else rel
        for ext in ("g.bin", "k.bin", "i.bin", "c.webp"):
            p = root/"transport/0"/(name+"."+ext)
            if not p.is_file():
                raise FileNotFoundError(p)
            (target/p.name).symlink_to(p.resolve())
    (dest/"index.json").write_text(json.dumps(index))


def run(ctx, env, s, bucket, output, save):
    root = ctx.dep("release").parent
    graph = root/"revised"
    key = env["TRIAL_PREFIX"]
    fetch(s, bucket, key+"/complete.json", env["TRIAL_SHA"])
    archive.download(s, bucket, key, graph)
    meta = json.loads((graph/"index.json").read_text())
    if meta["base"] != env["SOURCE_RUN"]:
        raise ValueError("Wrong baseline")
    for name in ("graph.json", "transport.json", "delta.json", "check_transport_profiles.json", "check_transport_graph.json"):
        if hashlib.sha256((graph/name).read_bytes()).hexdigest() != meta["files"][name]:
            raise ValueError(name)
        if name.startswith("check_") and not json.loads((graph/name).read_text())["passed"]:
            raise ValueError("Failed graph gate")
    original = Scene(ctx.dep("scene"))
    revised = json.loads((graph/"graph.json").read_text())
    delta = affected(original.graph["edges"], revised["edges"])
    if delta != json.loads((graph/"delta.json").read_text()):
        raise ValueError("Unexpected scope")
    selected = set(delta["tiles"])
    scene = root/"transport-scene"
    scene.mkdir()
    original.index["parts"]["transport"]["folder"] = str(graph)
    (scene/"scene.json").write_text(json.dumps(original.index))
    save("scope", dict(count=len(selected), source=meta, trial=env["TRIAL_SHA"]))
    items = [Tile(*map(int, n.split("_"))) for n in sorted(selected)]
    overlay = root/"roads.part"
    new = run_tiles(scene, ctx.dep("fetch_osm_ground")/"ground.json", graph/"transport.json",
                    items, TransportJob(), overlay/"transport/0", q=QUALITY, workers=10)
    (overlay/"index.json").write_text(json.dumps({"selected": sorted(selected), "depths": new}))
    save("transport", dict(digest=archive.upload(s, bucket, output+"/tiles", overlay), drawn=len(new)))
    dest = root/"trial-check"
    combine(ctx.dep("release"), overlay, dest, selected, new)
    for name, check in (("continuity", _l46), ("crossings", _l47), ("coverage", _l41)):
        r = Report(name)
        if check in (_l46, _l41):
            check(r, _warm, dest, ctx.params["g1"])
        else:
            check(r, _warm, dest)
        save(name, r.result())
