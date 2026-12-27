"""Private, reduced previews of completed colour tiles, independent of delivery (specs/obj.md)."""

from collections import defaultdict
import io
import json
import os
from pathlib import Path
import time

import numpy as np
from PIL import Image

from v2.build.archive import client_for
from v2.layers.common import COLOUR_LAYERS, EMPTY, unpack_bin

SIDE = 8
PX = 128
WIDTH = PX * SIDE
SAMPLE = np.s_[2::4, 2::4]


def composite(folder, name, minimum, layer, rgba, depth):
    g = unpack_bin((folder / (name + ".g.bin")).read_bytes(), (512, 512, 4), np.uint8)[SAMPLE]
    code = g[..., 0].astype(np.int32) + 256 * g[..., 1].astype(np.int32)
    # The per-row reference is identical across layers of a given tile.
    d = code + minimum
    on = (code != EMPTY) & (d <= depth)
    with Image.open(folder / (name + ".c.webp")) as im:
        rgb = np.asarray(im.convert("RGB"))[SAMPLE]
    if layer == "relief":
        k = unpack_bin((folder / (name + ".k.bin")).read_bytes(), (512, 512), np.uint8)[SAMPLE]
        on &= k >= 3
        shade = (code != EMPTY) & ~on & (k >= 1)
        rgba[shade, :3] = np.round(rgba[shade, :3].astype(float) * rgb[shade] / 255)
    rgba[on, :3] = rgb[on]
    rgba[on, 3] = 255
    depth[on] = d[on]


def watch(root, put):
    cache = root / "preview-cache"
    cache.mkdir(exist_ok=True)
    state = {"blocks": {}, "layers": {}}
    seen = defaultdict(set)
    last = 0

    def publish():
        nonlocal last
        state["updated"] = int(time.time())
        put("map.json", json.dumps(state, separators=(",", ":")).encode())
        last = time.time()

    while True:
        for layer in COLOUR_LAYERS:
            receipts = root / ("layer_" + layer + ".receipts")
            if not receipts.exists():
                break
            groups = defaultdict(list)
            for name in set(os.listdir(receipts)) - seen[layer]:
                if "." in name:
                    continue
                x, y = map(int, name.split("_"))
                groups[x // SIDE, y // SIDE].append((x, y, name))
            for bx, by in sorted(groups, key=lambda p: (p[0] - 29) ** 2 + (p[1] - 15) ** 2):
                block = f"{bx}_{by}"
                path = cache / (block + ".npy")
                if path.exists() and block in state["blocks"]:
                    buf = np.load(path)
                else:
                    buf = np.zeros((WIDTH, WIDTH, 2), dtype="i4")
                    buf[:, :, 1] = 2**31 - 1
                rgba = buf.view("u1")[:, :, :4]
                changed = False
                for x, y, name in groups[bx, by]:
                    minimum = json.loads((receipts / name).read_text())["depth"]
                    if minimum is None:
                        continue
                    a, b = (y % SIDE) * PX, (x % SIDE) * PX
                    sl = np.s_[a : a + PX, b : b + PX]
                    composite(
                        root / ("layer_" + layer + ".part/tiles/0"),
                        name,
                        minimum,
                        layer,
                        rgba[sl],
                        buf[:, :, 1][sl],
                    )
                    changed = True
                if changed:
                    data = io.BytesIO()
                    Image.fromarray(rgba).save(data, format="WEBP", quality=86, method=1)
                    put(block + ".webp", data.getvalue())
                    np.save(path, buf)
                    state["blocks"][block] = [time.time_ns() // 1000000, layer]
                seen[layer].update(n for x, y, n in groups[bx, by])
                state["layers"][layer] = len(seen[layer])
                if time.time() - last >= 20:
                    publish()
            if not (root / ("layer_" + layer + ".part/ready")).exists():
                break
        publish()
        if (root / "release.part/ready").exists():
            break
        time.sleep(45)


if __name__ == "__main__":
    if "RENDER_CONFIG" in os.environ:
        os.environ.update(json.loads(os.environ.pop("RENDER_CONFIG")))
    client = client_for(os.environ["R2_ENDPOINT"])
    prefix = "renders/" + os.environ["RUNPOD_POD_ID"] + "/live/"

    def upload(key, data):
        for i in range(6):
            try:
                client.put_object(Bucket=os.environ["R2_PRIVATE_BUCKET"], Key=prefix + key, Body=data)
                return
            except Exception:
                if i == 5:
                    raise
                time.sleep(2**i)

    watch(Path.cwd(), upload)
