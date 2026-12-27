"""Scene: the state model's photo of every wall, straightened, and what a detector finds on it (spec:
v2/docs/specs/fronts.md, "The wall photos" and "Openings as the photos show them").

The 3D buildings come with an *appearance*: 29,554 sheets of aerial photos and, for every wall polygon, its place on
a sheet (CityGML ParameterizedTexture, theme "Aerial"; about 10 cm a pixel). This module reads them:
  1. a wall's photo is straightened into the wall's own frame (facades.wall_frame, which is facades rule 1 and is not
     this stage's to change: u along the wall, v up) at ppm pixels a metre, by one affine fit of the polygon's corners
     to their places on the sheet (a wall whose fit is off by more than fit_px sheet pixels is not used);
  2. a wall is *open* by the share of open_at_m distances in front of it (at three places along it) that lie in no
     building's footprint: a wall with a building close in front was not seen by the camera;
  3. stage scene_wall_photos (the owner, 7 Dec 2026, with a photograph of the Hotel de Ville: "your hotel de ville is
     nothing like this"; "do everything right, color, windows, doors, roofs"): the open walls of min_len_m by
     min_height_m or more of every building of min_m2 and min_building_m or more, the best per_building of each
     (by area and openness), are written as images, and an open-vocabulary detector (OWLv2, from the local cache,
     run in its own environment by wall_detect.py; nothing is downloaded or paid for) is asked for the windows and
     doors on each. Its boxes are kept as they come, in metres in the wall's frame; what is made of them (rows,
     columns, sizes) is fronts.py's to decide, so that changing those rules does not run the detector again.
walls.json: {name: {"building", "wall", "k", "L", "H", "open", "ppm"}}; walls/<name>.png (black outside the wall);
boxes.json: {name: [[u0, v0, u1, v1, score, label]]}, label one of `queries` by its index.
"""
from __future__ import annotations

import io
import json
import os
import subprocess
import sys
import zipfile
from pathlib import Path

import numpy as np
import shapely
from lxml import etree
from PIL import Image, ImageDraw

from v2.config import raw_dir
from v2.data.scene.buildings import BATI, BLDG, GML, footprints, load, ring_pts
from v2.data.scene.frames import turned, wall_frame

APP = "{http://www.opengis.net/citygml/appearance/2.0}"


def read(zip_path, want, log=print):
    """One pass over the CityGML: the wall polygons of the buildings `want` ({id}), then their places on the sheets.
    Returns ({ring id: (building id, points (E, N, z))}, {ring id: (sheet's name in the zip, uv)})."""
    rings, tex = {}, {}
    with zipfile.ZipFile(zip_path) as z:
        name = next(n for n in z.namelist() if n.endswith(".gml"))
        with z.open(name) as f:
            for _, el in etree.iterparse(f, events=("end",), huge_tree=True, tag=(BLDG + "Building", APP + "ParameterizedTexture")):
                if el.tag == BLDG + "Building":
                    bid = el.get(GML + "id")
                    if bid in want:
                        for ws in el.iter(BLDG + "WallSurface"):
                            if any(a.tag == BLDG + "BuildingInstallation" for a in ws.iterancestors()):
                                continue
                            for poly in ws.iter(GML + "Polygon"):
                                ring = poly.find(f"{GML}exterior/{GML}LinearRing")
                                if ring is not None and ring.get(GML + "id"):
                                    rings[ring.get(GML + "id")] = (bid, ring_pts(ring))
                else:
                    uri = (el.findtext(APP + "imageURI") or "").replace("/", "\\")
                    for tc in el.iter(APP + "textureCoordinates"):
                        rid = (tc.get("ring") or "")[1:]
                        if rid in rings:
                            tex[rid] = (uri, np.array(tc.text.split(), float).reshape(-1, 2))
                el.clear()
                while el.getprevious() is not None:
                    del el.getparent()[0]
    log(f"{len(rings)} wall polygons, {len(tex)} with a photo")
    return rings, tex


class Sheets:
    """The photo sheets of the zip, a few kept open."""

    def __init__(self, zip_path, keep=48):
        self.zip, self.keep, self.got = zipfile.ZipFile(zip_path), keep, {}

    def __call__(self, name):
        if name not in self.got:
            if len(self.got) >= self.keep:
                self.got.pop(next(iter(self.got)))
            self.got[name] = np.asarray(Image.open(io.BytesIO(self.zip.read(name))).convert("RGB"))
        return self.got[name]


def straighten(pts, uv, frame, sheet, ppm):
    """A wall's photo in the wall's frame: (image [H, W, 3], mask of the wall's own pixels, the fit's error in sheet
    pixels), row 0 the wall's top. None when the corners do not fit."""
    o, u, _, _, L, z0, _ = frame
    us, vs = (pts[:, :2] - o) @ u, pts[:, 2] - z0
    n = min(len(us), len(uv))
    if n < 4:
        return None
    X = np.column_stack((us[:n], vs[:n], np.ones(n)))
    A, *_ = np.linalg.lstsq(X, uv[:n], rcond=None)
    size = np.array([sheet.shape[1], sheet.shape[0]], float)
    err = float(np.abs((X @ A - uv[:n]) * size).max())
    H = float(vs.max())
    W_, H_ = max(2, int(np.ceil(L * ppm))), max(2, int(np.ceil(H * ppm)))
    m = Image.new("1", (W_, H_), 0)
    ImageDraw.Draw(m).polygon([(float(a) * ppm, (H - float(b)) * ppm) for a, b in zip(us, vs)], fill=1)
    mask = np.asarray(m, bool)
    yy, xx = np.mgrid[0:H_, 0:W_]
    g = np.stack(((xx + 0.5) / ppm, H - (yy + 0.5) / ppm, np.ones((H_, W_))), axis=-1) @ A
    px = np.clip((g[..., 0] * size[0]).astype(int), 0, sheet.shape[1] - 1)
    py = np.clip(((1 - g[..., 1]) * size[1]).astype(int), 0, sheet.shape[0] - 1)
    img = sheet[py, px]
    return img, mask, err


def lum(a):
    return 0.299 * a[..., 0] + 0.587 * a[..., 1] + 0.114 * a[..., 2]


def openness(frame, tree, fps, own, p):
    """Rule 2: the share of the places in front of a wall that lie in no footprint."""
    o, u, nrm, _, L, _, _ = frame
    pts = [o + u * (f * L) + nrm * d for f in (0.25, 0.5, 0.75) for d in p["open_at_m"]]
    free = 0
    for q in pts:
        g = shapely.Point(float(q[0]), float(q[1]))
        free += not any(fps[j].contains(g) for j in tree.query(g))
    return free / len(pts)


def match(walls, polys):
    """Each of a building's walls (scene_buildings) to its polygon of the CityGML: [(ring id, points) or None]."""
    out = []
    for w in walls:
        r = np.asarray(w["ring"], float)
        hit = None
        for rid, pts in polys:
            if len(pts) == len(r) and np.abs(pts - r).max() < 0.003:
                hit = (rid, pts)
                break
        out.append(hit)
    return out


def per_building(blds, zip_path, p, log=print, ppm=None):
    """Every building's usable wall photos (rules 1 and 2): yields (building, [(k, image, mask, L, openness)],
    walls, walls with a photo). `p`: ppm, fit_px, open_at_m, min_open, min_len_m, min_height_m."""
    ppm = ppm or p["ppm"]
    rings, tex = read(zip_path, {b["id"] for b in blds}, log)
    per = {}
    for rid, (bid, pts) in rings.items():
        per.setdefault(bid, []).append((rid, pts))
    sheets = Sheets(zip_path)
    fps = footprints(blds)
    tree = shapely.STRtree(fps)
    for bi, b in enumerate(blds):
        cen = np.array(fps[bi].centroid.coords[0])
        items, n, n_photo = [], 0, 0
        for k, hit in enumerate(match(b["walls"], per.get(b["id"], []))):
            n += 1
            if hit is None or hit[0] not in tex:
                continue
            n_photo += 1
            fr = wall_frame(b["walls"][k]["ring"], cen, fps[bi])
            if fr is None or fr[4] < p["min_len_m"] or fr[6] > 0.5:
                continue
            op = openness(fr, tree, fps, bi, p)
            if op < p["min_open"]:
                continue
            name, uv = tex[hit[0]]
            st = straighten(hit[1], uv, fr, sheets(name), ppm)
            if st is None or st[2] > p["fit_px"] or st[0].shape[0] < p["min_height_m"] * ppm:
                continue
            items.append((k, st[0], st[1], fr[4], op))
        yield b, items, n, n_photo


def build(ctx):
    p = ctx.params["wall_photos"]
    blds = load(ctx.dep("scene_buildings"))
    folder = ctx.out / "walls"
    folder.mkdir(parents=True, exist_ok=True)
    meta = {}
    fps = dict(zip((b["id"] for b in blds), footprints(blds)))
    for b, items, _, _ in per_building(blds, raw_dir() / BATI, p, ctx.log):
        if b["footprint_m2"] < p["min_m2"] or b["height"] < p["min_building_m"]:
            continue
        items.sort(key=lambda t: -float(t[2].sum()) * t[4])
        for k, img, mask, L, op in items[:p["per_building"]]:
            name = f"{len(meta):06d}"
            a = img.copy()
            a[~mask] = 0
            Image.fromarray(a).save(folder / f"{name}.png")
            meta[name] = {"building": b["id"], "wall": b["walls"][k]["id"], "k": k, "L": round(float(L), 3),
                          "H": round(img.shape[0] / p["ppm"], 3), "open": round(float(op), 3), "ppm": p["ppm"]}
            fp = fps[b["id"]]
            if turned(b["walls"][k]["ring"], np.array(fp.centroid.coords[0]), fp):
                meta[name]["turned"] = True                  # its photo is the mirror of the one before 24 Dec 2026
    ctx.write_json("walls.json", meta)
    ctx.log(f"{len(meta)} wall photos of {len({m['building'] for m in meta.values()})} buildings")
    if reuse(ctx, p, meta):
        return {"walls": len(meta), "buildings": len({m["building"] for m in meta.values()}), "reused": True}
    known = reuse(ctx, p, meta, least=0.5, part=True) or {}     # the detector looks only at the walls it has not seen
    todo = [n for n in meta if n not in known]
    had = {k: v for k, v in np.load(ctx.out / "vectors.npz").items()} if known else None
    # the detector, in its own environment (torch and transformers; the model from the local cache)
    spec = ctx.write_json("detect.json", {"folder": str(folder), "names": todo, "queries": p["queries"],
                                          "threshold": p["threshold"], "min_side_px": int(p["crop_min_m"] * p["ppm"]),
                                          "out": str(ctx.out / "raw.json"), "vectors": str(ctx.out / "vectors.npz")})
    cmd = ["uv", "run", "--offline", "--no-project", "--with", "torch", "--with", "transformers", "--with", "pillow",
           "--with", "numpy", "python", "-I", str(Path(__file__).with_name("wall_detect.py")), str(spec)]
    if os.environ.get("V2_TORCH_PYTHON"):
        cmd = [os.environ["V2_TORCH_PYTHON"], "-I", str(Path(__file__).with_name("wall_detect.py")), str(spec)]
    env = dict(os.environ, HF_HUB_OFFLINE="1", TRANSFORMERS_OFFLINE="1")
    r = subprocess.run(cmd, env=env, stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True)
    if r.returncode != 0 and reuse(ctx, p, meta, least=0.75):
        # the detector's environment is not here (its packages are gone from the cache): an earlier build's findings
        # serve; the walls it lacks are those at this area's cut edge, which look open only because of the cut
        (ctx.out / "detect.json").unlink()
        return {"walls": len(meta), "buildings": len({m["building"] for m in meta.values()}), "reused": True, "partly": True}
    if r.returncode != 0:
        sys.stdout.write(r.stdout[-3000:])
        raise RuntimeError("the wall detector failed")
    ctx.log(r.stdout.strip().splitlines()[-1])
    for f in ("detect.json",):
        (ctx.out / f).unlink()
    raw = json.loads((ctx.out / "raw.json").read_text())
    boxes = dict(known)
    for name in todo:
        m = meta[name]
        H, s = m["H"], 1.0 / m["ppm"]
        boxes[name] = [[round(x0 * s, 3), round(H - y1 * s, 3), round(x1 * s, 3), round(H - y0 * s, 3), round(sc, 3), int(lb)]
                       for x0, y0, x1, y1, sc, lb in raw["boxes"].get(name, [])]
    boxes = {n: boxes[n] for n in meta}
    ctx.write_json("boxes.json", boxes)
    if had:
        new = np.load(ctx.out / "vectors.npz")
        np.savez_compressed(ctx.out / "vectors.npz", **{k: np.concatenate([had[k], new[k]]) for k in had})
    (ctx.out / "raw.json").unlink()
    return {"walls": len(meta), "buildings": len({m["building"] for m in meta.values()}),
            "boxes": sum(len(v) for v in boxes.values()), "walls_with_boxes": sum(1 for v in boxes.values() if v),
            "seconds": raw["seconds"], "device": raw["device"]}


def reuse(ctx, p, meta, least=1.0, part=False):
    """The detector's boxes and vectors for these walls from a build of any area that has them all (or the share `least` of them), made with the same
    parameters from the same photos (the centre holds every wall of a smaller area in it). False where none has.
    `part`: the boxes of the walls it has, {name: boxes}, and only those walls' vectors."""
    from v2.config import v2_data
    for m in sorted(v2_data().glob("*/scene_wall_photos/*/manifest.json")):
        d = json.loads(m.read_text())
        f = m.parent
        if d.get("status") != "ok" or d["params"].get("wall_photos") != p or not (f / "vectors.npz").exists():
            continue
        if any(r.get("sha256") and r["path"].endswith("wall_detect.py") and r["sha256"] != _sha(Path(__file__).with_name("wall_detect.py"))
               for r in d["raw"]):
            continue
        walls, boxes, _ = load_photos(f)
        at = {(w["building"], w["wall"], w["k"], w["L"], w["H"], w.get("turned", False)): n for n, w in walls.items()}
        src = {n: at.get((w["building"], w["wall"], w["k"], w["L"], w["H"], w.get("turned", False))) for n, w in meta.items()}
        have = sum(v is not None for v in src.values())
        if have < least * len(src):
            continue
        ctx.write_json("boxes.json", {n: boxes.get(o, []) if o else [] for n, o in src.items()})
        z = np.load(f / "vectors.npz")
        row = {str(n): i for i, n in enumerate(z["names"])}
        keep = [n for n, o in src.items() if o in row]
        idx = np.array([row[src[n]] for n in keep], int)
        np.savez_compressed(ctx.out / "vectors.npz", **{k: (np.array(keep) if k == "names" else z[k][idx]) for k in z.files})
        if part:
            ctx.log(f"the detector has seen {have} of {len(src)} walls: {f.parent.parent.name}/{f.name}")
            return {n: boxes.get(o, []) for n, o in src.items() if o}
        ctx.log(f"the detector's findings for {have} of {len(src)} walls taken from {f.parent.parent.name}/{f.name}")
        return True
    return False


def _sha(path):
    import hashlib
    return hashlib.sha256(Path(path).read_bytes()).hexdigest()


def load_photos(folder):
    """(walls.json, boxes.json, the folder of the images) of a scene_wall_photos output."""
    folder = Path(folder)
    return json.loads((folder / "walls.json").read_text()), json.loads((folder / "boxes.json").read_text()), folder / "walls"


def load_vectors(folder):
    """{image name: what the detector's vision tower holds of that wall (768 numbers)} of a scene_wall_photos output
    (wall_detect.py "vectors"); {} for an output from before them."""
    f = Path(folder) / "vectors.npz"
    if not f.exists():
        return {}
    z = np.load(f)
    return dict(zip((str(n) for n in z["names"]), z["patch"].astype(np.float32)))
