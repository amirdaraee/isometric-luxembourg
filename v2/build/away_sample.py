"""On the rented machine: read and search the sample's walls, time it, and hold the findings against the laptop's.

    python v2/build/away_sample.py <folder>      -> one line of JSON

The seconds leave out the loading of the networks, which a long run pays once: each half is run on all its walls and
on a tenth of them, and the difference counts."""
import json
import os
import shutil
import subprocess
import sys
import time
from pathlib import Path

import numpy as np

HERE = Path(__file__).resolve().parents[1] / "data"


def timed(*cmd):
    t = time.time()
    subprocess.run([os.environ["V2_TORCH_PYTHON"], *map(str, cmd)], check=True, stdout=subprocess.DEVNULL)
    return time.time() - t


def read(S, files, out):
    shutil.rmtree(out, ignore_errors=True)
    out.mkdir()
    for f in files:
        shutil.copy(f, out)
    return timed("-I", HERE / "scene/front_reader_net.py", "read", HERE / "structures/openings_reader.npz", out)


def search(S, q, names, out):
    spec = {k: q[k] for k in ("queries", "threshold", "min_side_px")}
    p = S / "detect.json"
    p.write_text(json.dumps({**spec, "folder": str(S / "walls"), "names": names, "out": str(out), "vectors": str(S / "vectors.npz")}))
    return timed("-I", HERE / "scene/wall_detect.py", p)


def main(S):
    procs = int(os.environ.get("V2_GPU_PROCS", 3))
    q = json.loads((S / "sample.json").read_text())
    ins = sorted((S / "read").glob("in_*.npz"))
    few = read(S, ins[:procs], S / "few")
    full = read(S, ins, S / "got")
    share = 1 - min(1, procs / len(ins))
    diff, flip, n = 0.0, 0, 0
    for f in sorted((S / "want").glob("out_*.npz")):
        a, b = np.load(f), np.load(S / "got" / f.name)
        for k in a.files:
            x, y = a[k].astype(int), b[k].astype(int)
            diff += np.abs(x - y).sum()
            flip += int(((x > 127) != (y > 127)).sum())
            n += x.size
    s_few = search(S, q, q["names"][:36], S / "few.json")
    s_full = search(S, q, q["names"], S / "got.json")
    got, same, was, now = json.loads((S / "got.json").read_text())["boxes"], 0, 0, 0
    for name, boxes in q["want"].items():
        m = q["meta"][name]
        s, H = 1 / m["ppm"], m["H"]
        new = [(x0 * s, H - y1 * s, x1 * s, H - y0 * s, lb) for x0, y0, x1, y1, _, lb in got.get(name, [])]
        was, now = was + len(boxes), now + len(new)
        same += sum(any(max(abs(b[i] - c[i]) for i in range(4)) < 0.1 and b[5] == c[4] for c in new) for b in boxes)
    print(json.dumps({"procs": procs, "read_crops_per_s": round(q["crops_read"] * share / max(full - few, 0.01), 1) if share else None,
                      "read_s": round(full, 1), "search_crops_per_s": round(q["crops_detect"] * 0.9 / max(s_full - s_few, 0.01), 1), "search_s": round(s_full, 1),
                      "mean_difference_of_255": round(diff / n, 3), "pixels_across_the_half": round(flip / n, 5),
                      "boxes_here": was, "boxes_there": now, "boxes_the_same_to_10_cm": same}))


if __name__ == "__main__":
    main(Path(sys.argv[1]))
