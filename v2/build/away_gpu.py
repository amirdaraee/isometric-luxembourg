"""On a rented machine with a graphics card: the two networks of the wall photos, several processes to the card (spec:
v2/docs/specs/away.md). Installed there as `uv` and as $V2_TORCH_PYTHON, so the stages run as they are:

    uv run ... python -I .../wall_detect.py detect.json                          the detector (wallphotos.py)
    away_gpu.py -I .../front_reader_net.py read <weights> <folder>               the front reader (openings.py)

The work is dealt out to V2_GPU_PROCS processes and their findings put together again in the order one process gives.
Anything else is handed to Python as it stands.
"""
import json
import os
import subprocess
import sys
from pathlib import Path

PROCS = int(os.environ.get("V2_GPU_PROCS", 3))
# wall_detect.py knows the Mac's card and the processor only; its text stays as it is, for its findings are kept under
# the sum of its text: here it is told that the card is "cuda"
CUDA = ("import sys; p = sys.argv[1]; sys.argv = sys.argv[1:]; s = open(p).read(); a = '\"mps\" if torch.backends.mps.is_available() else \"cpu\"'; "
        "assert a in s; exec(compile(s.replace(a, '\"cuda\"'), p, 'exec'), {'__name__': '__main__'})")


def all_of(cmds):
    ps = [subprocess.Popen(c) for c in cmds]
    if any([p.wait() for p in ps]):
        raise SystemExit("one of the processes on the graphics card failed")


def deal(items, n):
    """n hands of the items, each in the items' order; none empty."""
    return [h for h in (items[i::n] for i in range(n)) if h]


def detect(script, path):
    import numpy as np
    spec, cmds, parts = json.loads(Path(path).read_text()), [], []
    for i, names in enumerate(deal(spec["names"], PROCS)):
        q = dict(spec, names=names, out=f"{spec['out']}.{i}", vectors=f"{spec['vectors']}.{i}.npz")
        f = Path(f"{path}.{i}")
        f.write_text(json.dumps(q))
        parts.append((q, f))
        cmds.append([sys.executable, "-I", "-c", CUDA, script, str(f)])
    all_of(cmds)
    boxes, vec, secs = {}, {}, 0
    for q, f in parts:
        d, z = json.loads(Path(q["out"]).read_text()), np.load(q["vectors"])
        boxes |= d["boxes"]
        vec |= dict(zip(z["names"].tolist(), z["patch"]))
        secs = max(secs, d["seconds"])
        for p in (f, q["out"], q["vectors"]):
            Path(p).unlink()
    names = [n for n in spec["names"] if n in vec]
    Path(spec["out"]).write_text(json.dumps({"boxes": boxes, "seconds": secs, "device": "cuda", "model": "google/owlv2-base-patch16-ensemble"}))
    np.savez_compressed(spec["vectors"], names=np.array(names), patch=np.stack([vec[n] for n in names]) if names else np.zeros((0, 768), np.float16))
    print(f"{len(spec['names'])} walls, {sum(map(len, boxes.values()))} boxes in {secs:.0f} s on cuda")


def read(script, weights, folder):
    folder, hands = Path(folder), []
    for i, files in enumerate(deal(sorted(folder.glob("in_*.npz")), PROCS)):
        h = folder / f"hand{i}"
        h.mkdir()
        for f in files:
            f.rename(h / f.name)
        hands.append(h)
    all_of([[sys.executable, "-I", script, "read", weights, str(h)] for h in hands])
    for h in hands:
        for f in sorted(h.iterdir()):
            f.rename(folder / f.name)
        h.rmdir()
    print(f"{len(list(folder.glob('out_*.npz')))} files read")


def main(a):
    if a[:1] == ["run"]:                                    # as uv: what follows "python" is the command
        a = a[a.index("python") + 1:]
    if len(a) == 3 and a[0] == "-I" and a[1].endswith("wall_detect.py"):
        detect(a[1], a[2])
    elif len(a) == 5 and a[0] == "-I" and a[1].endswith("front_reader_net.py") and a[2] == "read":
        read(a[1], a[3], a[4])
    else:
        raise SystemExit(subprocess.run([sys.executable, *a]).returncode)


if __name__ == "__main__":
    main(sys.argv[1:])
