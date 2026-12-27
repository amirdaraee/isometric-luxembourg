"""Private hybrid input comparison through the ordinary V2 graph (specs/obj.md)."""
from collections import Counter
import json
from pathlib import Path
import subprocess
import zipfile

import numpy as np
import shapely as sh

from v2.build.hybrid_pilot import current
from v2.config import REPO
from v2.config.camera import camera
from v2.data.scene import front_reader as fr, openings, photopaint

SOURCE = REPO / "candidate"


def read(path):
    return json.loads(path.read_text())


def use_paint(rgb, alt):
    """Only try a brighter, warmer view of a blue-shaded wall."""
    return (np.mean(rgb) < 125 and rgb[2] - rgb[0] > 10
            and 50 < np.mean(alt) - np.mean(rgb) and alt[0] > alt[2] and max(alt) < 235)


def map_texture(points, wall):
    """Only triangles lying on this wall and within its own polygon, including the gable."""
    a, b = np.array(wall["base"])
    n = np.asarray(wall["normal"])
    d = points - a
    plane = np.max(np.abs(d[:, :, :2] @ n), axis=1) < .02
    ids = np.flatnonzero(plane)
    u = d[ids, :, :2] @ ((b-a)[:2] / wall["length"])
    uv = np.stack([u, d[ids, :, 2]], axis=2)
    poly = sh.Polygon(wall["polygon"]).buffer(.02)
    inside = sh.covered_by(sh.polygons(uv), poly)
    return ids[inside], np.clip(uv[inside] / [wall["length"], wall["height"]], 0, 1)


def paint(ctx):
    """Reproject only the selected walls, then run V2's original paint code and guard."""
    src = read(SOURCE / "baseline.json")
    spec = read(Path(src["scene_photo_paint"]) / "spec.json")
    walls = read(SOURCE / "walls.json")
    selected = [int(i) for i, (_, _, rgb, alt) in read(SOURCE / "scores.json").items() if use_paint(rgb, alt)]
    with np.load(spec["buildings"]) as d:
        tris, tex, kind, owner, names = [d[k] for k in ("tris","tri_tex","tri_kind","tri_bld","textures")]
    # Keep whole buildings in the art camera's view, as photo_paint_gl does.
    ax, mpp = spec["axes"], spec["mpp"]
    x0, y0, x1, y1 = spec["art_px"]
    x = tris[..., 0]*ax[0]+tris[..., 1]*ax[1]
    y = (tris[..., 0]*ax[2]+tris[..., 1]*ax[3])*.5 + tris[..., 2]*np.cos(np.pi/6)
    visible = ((x.max(1)>spec["sx0"]+x0*mpp-1) & (x.min(1)<spec["sx0"]+x1*mpp+1)
               & (y.max(1)>spec["sy1"]-y1*mpp-1) & (y.min(1)<spec["sy1"]-y0*mpp+1))
    use = np.isin(owner, np.unique(owner[visible]))
    tris, tex, kind, owner = tris[use], tex[use], kind[use], owner[use]
    idx = np.flatnonzero(kind == 2)
    vertices = tris[idx, :, :3].astype(float) + np.r_[camera()["origin_en"], 0]
    archive = ctx.out / "textures.zip"
    changed = {}
    sheets = list(names)
    with zipfile.ZipFile(spec["texture_archive"]) as source, zipfile.ZipFile(archive, "x") as dest:
        for i in np.unique(tex[tex >= 0]):
            dest.writestr(str(names[i]), source.read(str(names[i])))
        for i in selected:
            ids, uv = map_texture(vertices, walls[i])
            if not len(ids):
                continue
            if (tex[idx[ids]] >= len(names)).any():
                raise ValueError("ambiguous wall match")
            name = f"wall{i}.png"
            dest.write(SOURCE / name, name)
            tex[idx[ids]] = len(sheets)
            tris[idx[ids], :, 3:] = uv
            sheets.append(name)
            changed[i] = len(ids)
    path = ctx.out / "paint-input.npz"
    np.savez(path, tris=tris, tri_tex=tex, tri_kind=kind, tri_bld=owner, textures=sheets)
    spec.update(out=str(ctx.out), texture_archive=str(archive), buildings=str(path))
    job = ctx.write_json("spec.json", spec)
    result = subprocess.run([str(photopaint.pipeline()/".venv/bin/python"),
                             str(Path(photopaint.__file__).with_name("photo_paint_gl.py")), str(job)],
                            check=True, text=True, stdout=subprocess.PIPE)
    stats = json.loads(result.stdout.splitlines()[-1])
    photopaint.even(stats["walls_by_direction"], spec["params"])
    ctx.write_json("paint.json", {"on": True, "art_px": spec["art_px"], "block": 1024})
    ctx.log("OBJ paint triangles by candidate", changed)
    return dict(stats, changed=changed)


def hybrid_openings(ctx):
    summary = openings.build(ctx)
    records = read(ctx.out / "openings.json")
    walls = read(SOURCE / "walls.json")
    good = set(read(SOURCE / "usable.json"))
    seen, changes = set(), []
    for path in sorted(SOURCE.glob("out_*.npz")):
        with np.load(path) as d:
            for k in d.files:
                i = int(k[1:])
                seen.add(i)
                w = walls[i]
                c = d[k].astype("f4")/255
                boxes = fr.boxes(c)
                confidence = round(fr.sureness(c, boxes), 3)
                if not boxes or confidence < fr.card()["least_sure"]:
                    continue
                match = [r for r in records if r["wall"] == w["wall"] and r["building"] == w["building"]
                         and abs(r["L"]-w["length"]) < .01 and abs(r["H"]-w["height"]) < .1]
                if len(match) != 1 or match[0]["state"] != "unsure":
                    continue
                rec = match[0]
                rec.update(state="read", sure=confidence, source="private_obj",
                           boxes=[[round(x, 3) for x in b] for b in boxes])
                changes.append(i)
    if seen != good:
        raise ValueError("Incomplete OBJ wall predictions")
    ctx.write_json("openings.json", records)
    review = sorted((r for r in records if r["state"] == "unsure"), key=lambda r: -r["L"]*r["H"])
    ctx.write_json("review.json", [{k: r[k] for k in ("building","wall","L","H","mid","sure","tree")} for r in review])
    summary.update(Counter(r["state"] for r in records))
    summary.update(changed=changes, openings=sum(len(r["boxes"]) for r in records if r["state"]=="read"))
    ctx.log("OBJ openings on walls", changes)
    return summary


def compare():
    from v2.build.stages import graph
    from v2.data.geo import area_polygon
    if not SOURCE.is_dir() or area_polygon("square").intersects(area_polygon("test")):
        raise ValueError("Isolated pilot outside the approved release required")
    g = graph()
    pin = SOURCE / "baseline.json"
    if not pin.exists():
        pin.write_text(json.dumps({s: str(current(s)) for s in ("scene_photo_paint", "scene_openings", "layer_buildings")}))
    for stage, fn in (("scene_photo_paint", paint), ("scene_openings", hybrid_openings)):
        st = g.stages[stage]
        st.fn = fn
        st.code += ("v2.data.scene.photopaint", "v2.data.scene.openings")
        st.raw = lambda area, raw=st.raw: raw(area) + [SOURCE]
    return g.build("square", ["check_facades", "check_openings", "check_sense", "layer_buildings"], workers=1)


if __name__ == "__main__":
    raise SystemExit(compare())
