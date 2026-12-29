"""Private C1 against the corrected front buffers and graph, specs/checks.md."""
from concurrent.futures import ThreadPoolExecutor
import io
import json

from v2.build import archive, parallel_checks, private_view, resume_preview
from v2.build.validation_worker import fetch
from v2.layers.common import COLOUR_LAYERS, Scene


def sample_files(index, names):
    for layer in COLOUR_LAYERS:
        meta = index["layers"][layer]
        for name in names:
            if name in meta["tiles"]["0"]:
                for ext in meta["files"]:
                    yield f"{layer}/0/{name}.{ext}"


def run(ctx, env, s, bucket, save):
    rel = ctx.dep("release")
    root = rel.parent
    receipt = json.loads(fetch(s, bucket, env["FRONT_KEY"], env["FRONT_SHA"]))
    if receipt["pod"] != env["SOURCE_RUN"] or receipt["index"] != env["INDEX_SHA"]:
        raise ValueError("Wrong front")
    # Later passes change only seasonal composites and night data.
    receipt["layers"] = receipt["layers"][:4]
    preview = resume_preview.recover(s, bucket, receipt, root/"preview")
    prefix = "private-v2/city/runs/"+receipt["pod"]
    raw = fetch(s, bucket, prefix+"/index.jsonl.gz", receipt["index"])
    view = private_view.Archive(s, bucket, prefix+"/candidate", io.BytesIO(raw))
    kinds = (private_view.GeometryPreview, private_view.TransportPreview,
             private_view.ArchitecturePreview, private_view.StructurePreview)
    if len(preview) != 2 * len(kinds):
        raise ValueError("Missing corrections")
    for kind, folder, digest in zip(kinds, preview[::2], preview[1::2]):
        view = kind(view, folder, digest)
        for name in view.hashes:
            if name.startswith("buffers/0/"):
                (rel/name).write_bytes(view.get(name))
    (rel/"index.json").write_bytes(view.get("index.json"))
    names = parallel_checks.select(rel, ctx.params["g1"]["independence_tiles"], 10)
    save("tiles", names)

    def download(name):
        p = rel/name
        p.parent.mkdir(parents=True, exist_ok=True)
        p.write_bytes(view.get(name))

    with ThreadPoolExecutor(8) as pool:
        list(pool.map(download, sample_files(json.loads(view.get("index.json")), names)))
    graph = root/"revised"
    key = env["TRIAL_PREFIX"]
    fetch(s, bucket, key+"/complete.json", env["TRIAL_SHA"])
    archive.download(s, bucket, key, graph)
    if json.loads((graph/"index.json").read_text())["base"] != receipt["pod"]:
        raise ValueError("Wrong graph")
    original = Scene(ctx.dep("scene"))
    original.index["parts"]["transport"]["folder"] = str(graph)
    scene = root/"transport-scene"
    scene.mkdir()
    (scene/"scene.json").write_text(json.dumps(original.index))
    ctx.deps.update(scene=scene, fetch_osm_transport=graph)
    save("ready", dict(front=env["FRONT_SHA"], graph=env["TRIAL_SHA"], names=names))
    report = parallel_checks.run(ctx, names, 3, lambda row: save(row["layer"], row))
    save("independence", report)
