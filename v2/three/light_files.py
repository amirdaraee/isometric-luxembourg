"""What makes a world quick to open (spec: v2/docs/specs/three-viewer.md rule 17): its index deflated, its lines' shapes with each point
once, its streets' lines and heights as steps, and which part of the far view stands for which block.

    python -m v2.three.light_files <area> [workers]      an area's newest world, made before these were (export.py makes them itself)"""
from __future__ import annotations

import json
import re
import shutil
import subprocess
import sys
import zlib
from pathlib import Path

import numpy as np

from v2.layers.common import pack_bin, unpack_bin
from v2.three import city
from v2.three.bake import write_json


def shared(shapes):
    """Shapes [x, y, x, y, ...] of numbers with two decimals, each different point once, in the order they are first
    met: {"xy": hundredths, each less the point before, "runs": for each shape [first point, how many on from it, ...]}.
    A city's bus lines run over one another: two million points, of which one in twelve is another."""
    at = [np.round(np.reshape(s, (-1, 2)) * 100).astype(np.int64) for s in shapes]
    met, xy, runs = {}, [], []
    for s in at:
        r = []
        for p in map(tuple, s.tolist()):
            i = met.setdefault(p, len(xy))
            if i == len(xy):
                xy.append(p)
            if r and r[-2] + r[-1] == i:
                r[-1] += 1
            else:
                r += [i, 1]
        runs.append(r)
    return {"xy": np.diff(np.array(xy, np.int64).reshape(-1, 2), axis=0, prepend=0).ravel().tolist(), "runs": runs}


def spread(q):
    """The shapes again (sim/transit.ts unshare does the same)."""
    xy = np.cumsum(np.reshape(q["xy"], (-1, 2)), axis=0) / 100
    return [np.concatenate([xy[a:a + n] for a, n in zip(r[::2], r[1::2])]).ravel().tolist() if r else [] for r in q["runs"]]


def lines(transit):
    """The timetable with its shapes shared; as it is where that would change a number."""
    q = shared(transit["shapes"])
    if spread(q) != [[float(v) for v in s] for s in transit["shapes"]]:
        return transit
    return {**{k: v for k, v in transit.items() if k != "shapes"}, "shared": q}


def wound(lists, dim=1):
    """Lists of numbers with two decimals as how the step from one to the next changes, in hundredths, `dim` of them
    side by side (x, y, x, y, ...): {"dim", "n": how long each is, "d": all in a row}. Points at even distances are
    then mostly 0 and 1."""
    d = []
    for v in lists:
        q = np.round(np.reshape(np.array(v, np.float64), (-1, dim)) * 100).astype(np.int64)
        d += np.diff(np.diff(q, axis=0, prepend=0), axis=0, prepend=0).ravel().tolist()
    return {"dim": dim, "n": [len(v) for v in lists], "d": d}


def unwound(q):
    """The lists again (vehicles.ts unwind does the same)."""
    out, at = [], 0
    for n in q["n"]:
        v = np.reshape(np.array(q["d"][at:at + n], np.int64), (-1, q["dim"]))
        out.append((np.cumsum(np.cumsum(v, axis=0), axis=0) / 100).ravel().tolist())
        at += n
    return out


def streets(vehicles):
    """The traffic's streets with their lines and heights wound; as they are where that would change a number."""
    out = {k: v for k, v in vehicles.items() if k not in ("roads", "edges")} | {"wound": {}}
    for part, names in (("roads", {"p": 2}), ("edges", {"s": 1, "z": 1})):
        for name, dim in names.items():
            lists = [x[name] for x in vehicles[part]]
            if any(len(v) % dim for v in lists) or unwound(q := wound(lists, dim)) != lists:
                return vehicles
            out["wound"][name] = q
        out[part] = [{k: v for k, v in x.items() if k not in names} for x in vehicles[part]]
    return out


COLUMNS = ("f", "o", "lo", "hi", "n", "runs", "sheets", "t")


def columns(blocks, name=""):
    """Blocks' rows by column: names without `name`; corners, and boxes in hundredths, each less the one before (a box's far
    corner less its near one); a column that says nothing new (one run of all, no sheets) left out. None where it would change a number."""
    if not blocks or any(tuple(b) != COLUMNS or not b["f"].startswith(name) for b in blocks):
        return None
    o, lo, hi = (np.array([b[k] for b in blocks], np.float64) for k in ("o", "lo", "hi"))
    L, H = np.round(lo * 100).astype(np.int64), np.round(hi * 100).astype(np.int64)
    if (o != np.round(o)).any() or any((np.float32(q / 100).astype(np.float64) != v).any() for q, v in ((L, lo), (H, hi))):
        return None
    out = {"name": name, "f": [b["f"][len(name):] for b in blocks], "n": [b["n"] for b in blocks], "t": [b["t"] for b in blocks]}
    for k, v in (("o", np.diff(o.astype(np.int64), axis=0, prepend=0)), ("lo", L), ("hi", H - L)):
        out[k] = v.T.tolist()
    if any(b["runs"] != [[0, b["n"]]] for b in blocks):
        out["runs"] = [b["runs"] for b in blocks]
    if any(b["sheets"] for b in blocks):
        out["sheets"] = [b["sheets"] for b in blocks]
    return out


def rows(q):
    """The blocks again (web/src/three/lean.ts rows does the same)."""
    o, lo = np.cumsum(np.array(q["o"]), axis=1).T, np.array(q["lo"]).T
    hi = lo + np.array(q["hi"]).T
    f32 = lambda v: np.float32(v / 100).astype(np.float64).tolist()
    return [{"f": q["name"] + f, "o": [float(v) for v in o[i]], "lo": f32(lo[i]), "hi": f32(hi[i]), "n": q["n"][i], "runs": q["runs"][i] if "runs" in q else [[0, q["n"][i]]],
             "sheets": q["sheets"][i] if "sheets" in q else [], "t": q["t"][i]} for i, f in enumerate(q["f"])]


def strips(tiles):
    """A level's tiles {"x_y": a digit}, names one after another up a column together: [x, the first y, what follows the name, the digits]."""
    out = []
    for name, v in tiles.items():
        x, y, more = re.fullmatch(r"(-?\d+)_(-?\d+)(.*)", name).groups()
        x, y = int(x), int(y)
        if out and out[-1][0] == x and out[-1][2] == more and out[-1][1] + len(out[-1][3]) == y:
            out[-1][3] += str(v)
        else:
            out.append([x, y, more, str(v)])
    return out


def unstrips(q):
    return {f"{x}_{y + i}{more}": int(c) for x, y, more, d in q for i, c in enumerate(d)}


def reach(b):
    """The lowest and highest of each box of heights in a byte each (256 of their steps, three quarters of a metre), outwards: they
    say what can be in view, and nothing is drawn by them. Read again as low * 256 and high * 256 + 255."""
    return (b >> 8).astype(np.uint8)


def index(world, idx):
    """A world's index as the viewer reads it first: its blocks by column, its ground's tiles in strips, and each season's trees
    in a file of their own, for only one season shows. What does not come back to the last number stays as it is."""
    w, trees = dict(idx["world"]), {}
    q = columns(w["blocks"])
    if q and rows(q) == w["blocks"]:
        w["blocks"] = q
    plan = w.get("plan")
    if plan:
        s = {z: strips(t) for z, t in plan["tiles"].items()}
        if all(list(unstrips(s[z]).items()) == list(t.items()) for z, t in plan["tiles"].items()):
            w["plan"] = {**{k: v for k, v in plan.items() if k != "tiles"}, "strips": s}
    if w.get("height", {}).get("boxes"):
        n, m = w["height"]["boxes"]
        (world / "height_reach.bin").write_bytes(pack_bin(reach(unpack_bin((world / "height_boxes.bin").read_bytes(), (m, n, 2), "<u2"))))
        w["height"] = {**w["height"], "reach": True}
    for season, L in w["trees"].items():
        q = columns(L, season + "_")
        if q and rows(q) == L:
            deflated(world / f"trees_{season}.json.z", q)
            trees[season] = len(L)
    if trees:
        w["trees"], w["apart"] = {k: [] if k in trees else v for k, v in w["trees"].items()}, trees
    return deflated(world / "index.json.z", {**idx, "world": w})


PACKED = {"transit.json": lines, "vehicles.json": streets}      # the files that are packed as well as deflated, and how


def deflated(path, d):
    path.write_bytes(zlib.compress(json.dumps(d, separators=(",", ":")).encode(), 9))
    return path.stat().st_size


def lanes(world):
    """The traffic's lanes moved apart once, here, and kept in the packed streets (web/scripts/lanes.ts: the viewer's own sum,
    its longest). Without Node the viewer does it itself."""
    node = shutil.which("node")
    if not node:
        return False
    web = Path(__file__).resolve().parents[1] / "web"
    subprocess.run([node, "--experimental-strip-types", "--no-warnings", "scripts/lanes.ts", str(Path(world).resolve())], cwd=web, check=True)
    return True


def main(area, workers=4):
    root = Path(__file__).resolve().parents[2] / "data" / "v2" / area / "three"
    W = root / json.loads((root / "current.json").read_text())["folder"]
    idx = json.loads((W / "index.json").read_text())
    far = idx["world"].get("far")
    if far:
        write_json(W / "far_shares.json", city.far_shares(W / "blocks", idx["world"]["blocks"], far["blocks"], workers))
    # (from the plain file, which stays as it was exported)
    for f, pack in PACKED.items():
        print(f, deflated(W / (f + ".z"), pack(json.loads((W / f).read_text()))), "bytes")
    lanes(W)
    print("index", index(W, idx), "bytes")


if __name__ == "__main__":
    main(sys.argv[1], *map(int, sys.argv[2:3]))
