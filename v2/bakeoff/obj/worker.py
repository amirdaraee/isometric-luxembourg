"""Private, pre-publication front view on a disposable CPU Pod (specs/obj.md)."""

import io
import gc
import shutil
import json
import os
from pathlib import Path
import time
import subprocess
import sys
import traceback

from v2.build.archive import client_for, upload, download
from v2.bakeoff.obj.delivery import Delivery, restore_layers
from v2.build.graph import Ctx
from v2.build.stages import graph
from v2.layers.common import Scene


def run(root, report, workers, selected=(), delivery=None, restored=()):
    scene = Scene(root)
    assert scene.index["obj_preview"] and not {"fronts", "photo_paint"}.intersection(scene.index["parts"])
    area = scene.area
    deps = {"scene": root, **{"scene_" + k: root / v["folder"] for k, v in scene.index["parts"].items()}}
    for folder in (root / "deps").iterdir():
        deps[folder.name] = folder
    empty = root / "layer_cutaways" / "tiles"
    empty.mkdir(exist_ok=True, parents=True)
    (empty / "index.json").write_text(json.dumps(dict(files=[], k={}, opening_k=[], classes={}, landmarks={})))
    deps["layer_cutaways"] = empty.parent
    g = graph()
    order = [
        "layer_ground",
        "layer_light",
        "layer_night",
        "layer_models",
        "layer_events",
        "layer_flow",
        "layer_labels",
        "layer_vehicles",
        "layer_tunnels",
        *g.stages["release"].deps,
        "release",
        "check_heightmap",
        "check_layers",
        "check_seams",
    ]
    times = {}
    failures = []
    for name in dict.fromkeys(order):
        if name in deps:
            continue
        path = root / (name + ".part")
        deps[name] = path
        if selected and name not in selected:
            continue
        stage = g.stages[name]
        auxiliary = name in {
            "layer_light",
            "layer_night",
            "layer_models",
            "layer_events",
            "layer_flow",
            "layer_labels",
            "layer_vehicles",
            "layer_tunnels",
        }
        if delivery and auxiliary and name in os.environ.get("RESTORE_AUX", "").split(","):
            source = "renders/" + os.environ["RESUME_POD"] + "/aux/" + name
            report("restoring " + name, times)
            download(delivery.client, delivery.bucket, source, path)
        path.mkdir(exist_ok=True)
        marker = path / "ready"
        if name in restored:
            report("copying " + name, times)
            delivery.add(path / "tiles", name.removeprefix("layer_"))
            times[name] = 0
            continue
        if marker.exists() and not delivery:
            times[name] = json.loads(marker.read_text())["seconds"]
            continue
        report(name, times)
        start = time.monotonic()
        if delivery and auxiliary and (path / "index.json").exists():
            result = json.loads((path / "index.json").read_text())["summary"]
        else:
            result = stage.fn(Ctx(area, path, stage.params_for(area), deps, workers))
        times[name] = round(time.monotonic() - start, 2)
        print(name, times[name], flush=True)
        if delivery and auxiliary:
            report("saving " + name, times)
            (path / "index.json").write_text(json.dumps({"summary": result}, default=str))
            upload(delivery.client, delivery.bucket, delivery.prefix + "/aux/" + name, path)
        if delivery and name == "release":
            report("saving release", times)
            delivery.prepare(path)
        if delivery and stage.kind == "check":
            delivery.put("checks/" + name + ".json", io.BytesIO(json.dumps(result, default=str).encode()))
        if stage.kind == "check" and not result["passed"]:
            failures.append(name)
            failures.extend(s for s in result["lines"] if s.startswith("FAIL"))
        else:
            marker.write_text(json.dumps(dict(seconds=times[name], result=result), default=str))
        if delivery and name.startswith("layer_") and (path / "tiles/index.json").exists():
            report("saving " + name, times)
            delivery.add(path / "tiles", name.removeprefix("layer_"))
        gc.collect()
    if failures:
        report("failed checks", times, failures=failures)
        raise RuntimeError("Private preview checks failed")
    return deps["release"], times


def main():
    client = client_for(os.environ["R2_ENDPOINT"])
    bucket = os.environ["R2_PRIVATE_BUCKET"]
    pod = os.environ["RUNPOD_POD_ID"]
    prefix = f"renders/{pod}"

    def report(stage, times, **kw):
        body = json.dumps(dict(stage=stage, times=times, ts=time.time(), free=shutil.disk_usage(".").free, **kw))
        client.put_object(Bucket=bucket, Key=prefix + "/progress.json", Body=body.encode())

    try:
        delivery = Delivery(client, bucket, prefix)
        inputs = {k: os.environ[k] for k in ("CODE_KEY", "DATA_KEY", "V2_HEADING", "V2_DETAIL")}
        delivery.put("inputs.json", io.BytesIO(json.dumps(inputs).encode()))
        restored = set()
        if os.environ.get("RESTORE_PATCHES"):
            from v2.bakeoff.obj.patches import restore_patches

            report("restoring patches", {})
            restore_patches(
                client,
                bucket,
                "renders/" + os.environ["RESUME_POD"],
                Path.cwd(),
                inputs,
                os.environ["RESTORE_PATCHES"].split(","),
            )
        if os.environ.get("RESUME_LAYER"):
            report("restoring", {})
            restored = restore_layers(
                client,
                bucket,
                "renders/" + os.environ["RESUME_POD"],
                Path.cwd(),
                inputs,
                os.environ["RESUME_LAYER"],
            )
        if Scene(Path.cwd()).area == "commune":
            for module in ("patches", "live", "counts"):
                subprocess.Popen(
                    ["nice", "-n", "10", sys.executable, "-u", "-m", "v2.bakeoff.obj." + module],
                    stdin=subprocess.DEVNULL,
                )
        release, times = run(
            Path.cwd(), report, int(os.environ["V2_WORKERS"]), delivery=delivery, restored=restored
        )
        report("archiving", times)
        digest = delivery.finish(release)
        report("verified", times, sha256=digest)
    except Exception:
        client.put_object(Bucket=bucket, Key=prefix + "/failure.txt", Body=traceback.format_exc().encode())
        raise


if __name__ == "__main__":
    main()
