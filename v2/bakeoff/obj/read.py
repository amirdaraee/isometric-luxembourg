"""Private OBJ wall reader, using the existing front network and acceptance threshold (specs/obj.md)."""

import json
import os
import subprocess
import sys
from pathlib import Path

import numpy as np
from PIL import Image

from v2.data.scene import front_reader as fr


def read(folder):
    walls = json.loads((folder / "walls.json").read_text())
    inputs = {}
    for i, w in enumerate(walls):
        p = folder / f"wall{i}.png"
        if not p.exists():
            continue
        img = np.asarray(Image.open(p))
        ok = img.max(2) > 0
        if ok.mean() < 0.7 or w["length"] < 3 or w["length"] > 70:
            continue
        inputs[f"x{i}"] = fr.normal(img, ok).astype("f2")
        inputs[f"m{i}"] = ok
        if len(inputs) >= 32 or i == len(walls) - 1:
            batch(folder, i, inputs)
            inputs = {}
    if inputs:
        batch(folder, len(walls), inputs)
    if list(folder.glob("in_*.npz")):
        subprocess.run(
            [
                fr.torch_python(),
                "-I",
                str(Path(fr.__file__).with_name("front_reader_net.py")),
                "read",
                str(fr.WEIGHTS),
                str(folder),
            ],
            env=dict(os.environ, HF_HUB_OFFLINE="1", TRANSFORMERS_OFFLINE="1"),
            check=True,
        )


def batch(folder, i, inputs):
    if not (folder / f"out_{i:05d}.npz").exists():
        np.savez(folder / f"in_{i:05d}.npz", **inputs)


if __name__ == "__main__":
    read(Path(sys.argv[1]))
