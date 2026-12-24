"""Scene: every wall's openings read off its photo, and how sure each reading is (spec: v2/docs/specs/front-reader.md).

One record for every wall that is worth a look (a photo, least_len_m by least_height_m), so that none is passed over
in silence:
  read     the reader is as sure as its card asks: its openings are drawn
  unsure   it is not: nothing it says is drawn; the wall is on the list (review.json), the largest first
  blank    nothing on the photo looks like an opening: a bare wall, or a photo of what stands before it (the reader
           does not tell these apart: of six looked at, four or more were a roof or a tree)
  hidden   another building stands close before it: its photo shows that one, not the wall
openings.json: [{"building", "wall", "L", "H", "mid", "state", "sure", "tree", "boxes"}], boxes in metres in the wall's
frame. A wall surveyed by hand is read too: the survey is what is drawn, and the check compares the two.
"""
from __future__ import annotations

import hashlib
import json
import os
import subprocess
import zlib
from itertools import islice
from pathlib import Path

import numpy as np

from v2.config import raw_dir, v2_data
from v2.data.scene import front_reader as fr
from v2.data.scene.buildings import BATI, footprints, load
from v2.data.scene.frames import turned
from v2.data.scene.wallphotos import per_building


def state(rec, p, card):
    if rec["open"] < p["min_open"]:
        return "hidden"
    if not rec["boxes"]:
        return "blank" if rec["most"] < p["blank_most"] and rec["tree"] < p["tree_most"] else "unsure"
    return "read" if rec["sure"] >= card["least_sure"] else "unsure"


def walls(blds, p, log):
    """(record, photo, mask) of every wall worth a look; no photo for a hidden one."""
    q = {"min_open": 0.0, "min_len_m": p["least_len_m"], "min_height_m": p["least_height_m"], "fit_px": p["fit_px"], "open_at_m": p["open_at_m"]}
    fps = dict(zip((b["id"] for b in blds), footprints(blds)))
    for b, items, _, _ in per_building(blds, raw_dir() / BATI, q, log, ppm=fr.PPM):
        cen = np.array(fps[b["id"]].centroid.coords[0])
        for k, img, mask, L, op in items:
            w = b["walls"][k]
            yield ({"building": b["id"], "wall": w["id"], "L": round(float(L), 3), "H": round(img.shape[0] / fr.PPM, 2), "open": round(float(op), 2),
                    "mid": [round(float(x), 2) for x in np.array(w["ring"], float)[:, :2].mean(0)],
                    **({"turned": True} if turned(w["ring"], cen, fps[b["id"]]) else {})},
                   *((img, mask) if op >= p["min_open"] else (None, None)))


def same(r):
    return (r["building"], r["wall"], r["L"], r["H"], *r["mid"], r.get("turned", False))


def earlier(p):
    """What the same reader, with the same limits, has read before, in any area: {wall (`same`): (output folder, its file,
    its number there, the sum of what it was shown)}. Two walls that cannot be told apart are left out."""
    now = {f.name: hashlib.sha256(f.read_bytes()).hexdigest() for f in (fr.WEIGHTS, Path(__file__).with_name("front_reader_net.py"))}
    known = {}
    for m in sorted(v2_data().glob("*/scene_wall_chances/*/manifest.json")):
        d = json.loads(m.read_text())
        had = {Path(r["path"]).name: r.get("sha256") for r in d["raw"]}
        if d.get("status") != "ok" or d["params"].get("wall_chances") != p or any(had.get(k) != v for k, v in now.items()):
            continue
        one, twice = {}, set()
        for i, r in enumerate(json.loads((m.parent / "walls.json").read_text())):
            if "file" in r:
                k = same(r)
                (twice.add(k) if k in one else one.update({k: (m.parent, r["file"], i, r.get("shown"))}))
        known |= {k: v for k, v in one.items() if k not in twice}
    return known


def look(ctx):
    """Stage scene_wall_chances: the network's chances for every wall in view. The slow part, so it stands alone: a
    change of the rules or the limits does not run it again."""
    if ctx.area not in ctx.params["photo_paint"]["areas"]:
        ctx.write_json("walls.json", [])
        return {"on": False}
    p, recs, n = ctx.params["wall_chances"], [], 0
    known, kept, used = earlier(p), {}, 0
    todo = walls(load(ctx.dep("scene_buildings")), p, ctx.log)
    while batch := list(islice(todo, 200)):              # a batch at a time: the photos of a city do not fit in memory
        held = {}
        for rec, img, mask in batch:
            if img is not None:
                x = fr.normal(img, mask).astype(np.float16)
                rec["shown"] = zlib.crc32((mask > 0).tobytes(), zlib.crc32(x.tobytes()))
                old = known.get(same(rec))
                if old and old[3] in (None, rec["shown"]):       # read before, and the photo is the same
                    kept.setdefault(len(recs) // 200, {}).setdefault(old[:2], {})[f"p{len(recs)}"] = (f"p{old[2]}", mask.shape)
                    used += 1
                else:
                    held |= {f"x{len(recs)}": x, f"m{len(recs)}": mask > 0}
                rec["tree"] = round(float(fr.leaves(img)[mask > 0].mean()), 2) if mask.any() else 0.0
                rec["file"], n = len(recs) // 200, n + 1
            recs.append(rec)
        if held:
            np.savez(ctx.out / f"in_{recs[-len(batch)].get('file', (len(recs) - len(batch)) // 200):04d}.npz", **held)
    env = dict(os.environ, HF_HUB_OFFLINE="1", TRANSFORMERS_OFFLINE="1", PYTHONDONTWRITEBYTECODE="1")
    r = subprocess.run([fr.torch_python(), "-I", str(Path(__file__).with_name("front_reader_net.py")), "read", str(fr.WEIGHTS), str(ctx.out)],
                       env=env, stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True)
    if r.returncode != 0:
        raise RuntimeError("the front reader failed: " + r.stdout[-2000:])
    for k, files in kept.items():
        f = ctx.out / f"out_{k:04d}.npz"
        out = dict(np.load(f)) if f.exists() else {}
        for (folder, j), want in files.items():
            z = np.load(folder / f"out_{j:04d}.npz")
            for new, (was, shape) in want.items():
                out[new] = z[was]
                if out[new].shape[-2:] != shape:
                    raise RuntimeError(f"{folder.name}: an earlier reading of another size: {out[new].shape}, {shape}")
        np.savez_compressed(f, **out)
    ctx.log(f"{used} of {n} walls read before")
    ctx.log(r.stdout.strip().splitlines()[-1] if r.stdout.strip() else "no walls")
    ctx.write_json("walls.json", recs)
    return {"on": True, "walls": len(recs), "looked_at": n, "read_before": used}


def build(ctx):
    """Stage scene_openings: the openings and the state of every wall, from the chances."""
    f = ctx.dep("scene_wall_chances")
    out, p, card, files = json.loads((f / "walls.json").read_text()), ctx.params["openings"], fr.card(), {}
    for i, r in enumerate(out):
        r.update(boxes=[], sure=0.0, most=0.0, tree=r.get("tree", 0.0))
        k = r.pop("file", None)
        if k is not None:
            if k not in files:
                files = {k: np.load(f / f"out_{k:04d}.npz")}
            c = files[k][f"p{i}"].astype(np.float32) / 255
            b = fr.boxes(c)
            r.update(boxes=[[round(x, 3) for x in q] for q in b], sure=round(fr.sureness(c, b), 3), most=round(float(c[1].max()), 3))
        r["state"] = state(r, p, card)
        del r["most"]
    out.sort(key=lambda r: (r["building"], r["wall"], r["mid"], r["L"]))
    ctx.write_json("openings.json", out)
    review = sorted((r for r in out if r["state"] == "unsure"), key=lambda r: -r["L"] * r["H"])
    ctx.write_json("review.json", [{k: r[k] for k in ("building", "wall", "L", "H", "mid", "sure", "tree")} for r in review])
    n = {s: sum(r["state"] == s for r in out) for s in ("read", "unsure", "blank", "hidden")}
    ctx.log(", ".join(f"{v} {k}" for k, v in n.items()))
    return {"walls": len(out), **n, "openings": sum(len(r["boxes"]) for r in out if r["state"] == "read")}
