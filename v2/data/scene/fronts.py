"""Scene: what each building's walls look like, read from the state's own photos (spec: v2/docs/specs/fronts.md;
the owner, 6 Dec 2026, of the first build of the centre: "most of the buildings are the same", "I want a true to
reality design").

The 3D buildings come with an *appearance*: 29,554 sheets of aerial photos, and for every wall polygon its place on a
sheet (CityGML ParameterizedTexture, theme "Aerial"; about 10 cm a pixel). v1 painted over a render of them; v2 read
only the shapes and drew every wall by one rule. This stage reads the photos. As for the roofs (roofs.py), a photo is
used to *class* and to *count*, never as a colour or a picture: a wall gets one of the palette's facade colours and
its windows are the layout's rectangles, so no shadow, tree or car in a photo can reach a layer.

Rules, in order:
  1. a wall's photo is straightened into the wall's own frame (facades.wall_frame: u along the wall, v up) at ppm
     pixels a metre. The sheet holds each wall as a flat patch, so the frame maps onto it by one affine fit of the
     polygon's corners (a wall whose fit is off by more than fit_px sheet pixels is not used);
  2. a wall is *open* by the share of open_at_m distances in front of it (at three places along it) that lie in no
     building's footprint: a wall with a building close in front was not seen by the camera, and its photo shows the
     roofs and yards that lay before it. In a narrow street the camera saw the top of a wall and not its foot, so a
     wall is measured in its upper top_share only;
  3. a wall is *measured* when it is min_len_m by min_height_m or more, open by min_open, with min_px of photo and
     less than max_green of greenery (a tree stood in front). Its *body* is the lighter part of what is not greenery
     (between body_lo and body_hi of its luminance): the body's median is the wall's colour in the photo; what is
     darker than dark_ratio of the body is *dark* (glass, a window's reveal);
  4. a building's colour in the photo is the area-weighted mean of its better lit measured walls (the lighter
     lit_share of them by area: a wall in shadow is blue and dark). Its *front* by measure is the palette facade
     nearest to that colour with the photo's haze taken off (white: the photo's sunlit white wall; chroma: how much
     the haze flattened colour), among `classes`; its dark share is that of all its measured walls;
  5. the *reading* (v2/data/structures/fronts_read.json): the best walls of every building of read_min_m2 and
     read_min_height_m or more are laid out on sheets (`sheets`), and each building is read off its sheet by a vision
     model, into the same few words for every building: its front (a palette facade), its kind (house, modern,
     glazed, historic, blank), its storeys, the windows of one storey of one named wall, the windows' form (small,
     tall, wide, band), whether it has shutters, and how sure the reading is. A reading is evidence like the photo's
     measure and is kept in the repository with what read it and when;
  6. a building's front is its reading where that is sure, else its measure, else nothing (the art's rule decides,
     art_a.py). From a sure reading come also: floor_m, the wall's height over the storeys; bay_m, the named wall's
     length over its windows; the window's size by its form (`forms`); glazed and modern buildings are drawn with
     plain glazing (no stone surround, shutters, cornices or quoins).
fronts.json: {"buildings": {id: {"front", "source": "read" | "read, not sure" | "measured", "kind", "floors", "ground_m", "floor_m", "bay_m",
"window": [w, h] or null, "form", "shutters": true | false | null, "rgb": the photo's colour, "true": the colour
without haze, "dark", "walls": measured walls}}, "counts"}.
"""
from __future__ import annotations

import io
import zipfile

import numpy as np
import shapely
from lxml import etree
from PIL import Image, ImageDraw

from v2.config import raw_dir
from v2.data.scene.buildings import BATI, BLDG, GML, footprints, load, ring_pts
from v2.data.scene.facades import eave_height, wall_frame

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


def measure(img, mask, p):
    """Rule 3 for one wall photo (its upper part): None when not measured, else {"rgb", "lum", "dark", "green"}."""
    top = max(1, int(round(p["top_share"] * img.shape[0])))
    px = img[:top][mask[:top]].astype(float)
    if len(px) < p["min_px"]:
        return None
    r, g, b = px[:, 0], px[:, 1], px[:, 2]
    green = (g > r + p["green_by"]) & (g > b + p["green_by"])
    if green.mean() >= p["max_green"] or (~green).sum() < p["min_px"] / 2:
        return None
    lu = lum(px)
    lo, hi = np.percentile(lu[~green], [100 * p["body_lo"], 100 * p["body_hi"]])
    body = ~green & (lu >= lo) & (lu <= hi)
    if not body.any():
        return None
    cut = p["dark_ratio"] * float(np.median(lu[body]))
    return {"rgb": np.median(px[body], axis=0), "lum": float(np.median(lu[body])), "dark": float((lu[~green] < cut).mean()),
            "green": float(green.mean())}


def openness(frame, tree, fps, own, p):
    """Rule 2: the share of the places in front of a wall that lie in no footprint."""
    o, u, nrm, _, L, _, _ = frame
    pts = [o + u * (f * L) + nrm * d for f in (0.25, 0.5, 0.75) for d in p["open_at_m"]]
    free = 0
    for q in pts:
        g = shapely.Point(float(q[0]), float(q[1]))
        free += not any(fps[j].contains(g) for j in tree.query(g))
    return free / len(pts)


def true_colour(rgb, p):
    """A photo's colour with the haze taken off (rule 4): the photo's white wall is white, its colour stronger."""
    c = np.asarray(rgb, float) * (245.0 / np.asarray(p["white"], float))
    grey = lum(c)
    return np.clip(grey + p["chroma"] * (c - grey), 0, 255)


def nearest(colour, names, palette):
    """The palette facade nearest to a colour: its luminance weighs less than its hue (a wall in the photo is lit
    by the hour it was taken)."""
    c = np.asarray(colour, float)
    best, bd = None, 1e18
    for n in names:
        q = np.asarray(palette[n]["rgb"], float)
        dl = lum(c) - lum(q)
        dc = (c - lum(c)) - (q - lum(q))
        d = 0.5 * dl * dl + float(dc @ dc)
        if d < bd:
            best, bd = n, d
    return best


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


def survey(blds, zip_path, p, palette, log=print, keep=None):
    """Rules 1 to 4 over the buildings `blds`. `keep`: a function (building, [(score, k, image, mask, L, H)]) called
    with every building's usable walls, the best first (the sheets). Returns ({id: measure}, counts)."""
    rings, tex = read(zip_path, {b["id"] for b in blds}, log)
    per = {}
    for rid, (bid, pts) in rings.items():
        per.setdefault(bid, []).append((rid, pts))
    sheets = Sheets(zip_path)
    fps = footprints(blds)
    tree = shapely.STRtree(fps)
    B = {}
    counts = {"walls": 0, "with_photo": 0, "measured": 0, "buildings": len(blds), "buildings_measured": 0}
    for bi, b in enumerate(blds):
        cen = np.array(fps[bi].centroid.coords[0])
        got, shown = [], []
        for k, hit in enumerate(match(b["walls"], per.get(b["id"], []))):
            counts["walls"] += 1
            if hit is None or hit[0] not in tex:
                continue
            counts["with_photo"] += 1
            fr = wall_frame(b["walls"][k]["ring"], cen)
            if fr is None or fr[4] < p["min_len_m"] or fr[6] > 0.5:
                continue
            op = openness(fr, tree, fps, bi, p)
            if op < p["min_open"]:
                continue
            name, uv = tex[hit[0]]
            st = straighten(hit[1], uv, fr, sheets(name), p["ppm"])
            if st is None or st[2] > p["fit_px"] or st[0].shape[0] < p["min_height_m"] * p["ppm"]:
                continue
            img, mask, _ = st
            area = float(mask.sum()) / p["ppm"] ** 2
            m = measure(img, mask, p)
            shown.append((area * op * (1.0 if m else 0.3), k, img, mask, fr[4], img.shape[0] / p["ppm"]))
            if m is None:
                continue
            counts["measured"] += 1
            got.append((area, m))
        if keep is not None:
            keep(b, sorted(shown, key=lambda t: -t[0]))
        if not got:
            continue
        got.sort(key=lambda t: -t[1]["lum"])
        tot = sum(a for a, _ in got)
        acc, lit = 0.0, []
        for a, m in got:
            lit.append((a, m)); acc += a
            if acc >= p["lit_share"] * tot:
                break
        wts = np.array([a for a, _ in lit])
        rgb = (np.array([m["rgb"] for _, m in lit]) * wts[:, None]).sum(0) / wts.sum()
        true = true_colour(rgb, p)
        B[b["id"]] = {"front": nearest(true, p["classes"], palette), "rgb": [round(float(x)) for x in rgb],
                      "true": [round(float(x)) for x in true], "dark": round(float(sum(a * m["dark"] for a, m in got) / tot), 3),
                      "walls": len(got)}
        counts["buildings_measured"] += 1
    return B, counts


KINDS = ("house", "modern", "glazed", "historic", "blank")


def decide(b, measured, reading, p, palette, cen=None):
    """Rule 6 for one building: its record of fronts.json, or None where neither the reading nor the measure says."""
    blank = {"kind": None, "shutters": None, "floors": None, "ground_m": None, "floor_m": None, "bay_m": None,
             "window": None, "form": None}
    out = dict(measured or {})
    reading = reading or {}
    name = p["read_as"].get(str(reading.get("front")), "facade_" + str(reading.get("front")))
    if name in p["classes"] and not reading.get("sure"):       # not sure of the building: its colour as best seen
        out.update({"front": name, "source": "read, not sure", **blank})
        return out
    if name in p["classes"]:
        out.update({"front": name, "source": "read", **blank,
                    "kind": reading.get("kind") if reading.get("kind") in KINDS else "house",
                    "shutters": reading.get("shutters") if isinstance(reading.get("shutters"), bool) else None})
        # the storeys were counted on one wall: its eave height holds them
        n, k = reading.get("storeys"), reading.get("wall_k")
        H = float(b["eave_z"]) - float(b["ground_z"])
        if isinstance(k, int) and 0 <= k < len(b.get("walls", [])) and cen is not None:
            fr = wall_frame(b["walls"][k]["ring"], cen)
            if fr is not None:
                H = eave_height(fr[3] if fr[3].is_valid else fr[3].buffer(0), fr[4]) or H
        lo, hi = p["floor_range_m"]
        if isinstance(n, int) and n == 1 and H <= hi + 1.5:
            out["floors"], out["ground_m"] = 1, round(max(H, lo), 2)
        elif isinstance(n, int) and 2 <= n <= 40:
            g = max(p["ground_m"], H / n)                      # a ground floor as high as the rule's (as the other
            fm = (H - g) / (n - 1)                             # storeys, where they are higher), the rest equal
            if fm < lo:
                g = fm = H / n
            if lo <= fm <= hi:
                out["floors"], out["ground_m"], out["floor_m"] = n, round(g, 2), round(fm, 2)
        w = reading.get("wall_m"), reading.get("windows")
        if all(isinstance(x, (int, float)) and x > 0 for x in w) and p["bay_range_m"][0] <= w[0] / w[1] <= p["bay_range_m"][1]:
            out["bay_m"] = round(w[0] / w[1], 2)
        if reading.get("form") in p["forms"]:
            out["form"], out["window"] = reading["form"], p["forms"][reading["form"]]
        return out
    if measured:             # never on a sheet: how light its walls are, among the plain renders (shade is no paint)
        out.update({"front": nearest(measured["true"], p["measure_classes"], palette), "source": "measured", **blank})
        return out
    return None


def readings() -> dict:
    """The buildings read off their sheets: {building id: reading} (v2/data/structures/fronts_read.json)."""
    import json
    from v2.config import REPO
    f = REPO / "v2/data/structures/fronts_read.json"
    return json.loads(f.read_text())["buildings"] if f.exists() else {}


def build(ctx):
    from v2.config import palette
    p = ctx.params["fronts"]
    blds = load(ctx.dep("scene_buildings"))
    M, counts = survey(blds, raw_dir() / BATI, p, palette()["buildings"], ctx.log)
    R = readings()
    out = {}
    fps = footprints(blds)
    pal = palette()["buildings"]
    for bi, b in enumerate(blds):
        rec = decide(b, M.get(b["id"]), R.get(b["id"]), p, pal, np.array(fps[bi].centroid.coords[0]))
        if rec is not None:
            out[b["id"]] = rec
    for src, key in (("read", "read"), ("read, not sure", "read_not_sure"), ("measured", "by_measure")):
        counts[key] = sum(1 for v in out.values() if v["source"] == src)
    fr = {}
    for v in out.values():
        fr[v["front"]] = fr.get(v["front"], 0) + 1
    counts["fronts"] = dict(sorted(fr.items(), key=lambda t: -t[1]))
    kd = {}
    for v in out.values():
        kd[str(v["kind"])] = kd.get(str(v["kind"]), 0) + 1
    counts["kinds"] = kd
    ctx.write_json("fronts.json", {"buildings": out, "counts": counts})
    return counts


def sheets(area_blds, zip_path, p, palette, out_dir, per=6, log=print):
    """Rule 5: the best walls of every building worth reading, on numbered sheets (JPEG) with an index (index.json:
    {sheet: [{"n", "id", "walls": [[k, length m, height m]]}]}). Returns the number of sheets."""
    import json
    from pathlib import Path
    out_dir = Path(out_dir)
    out_dir.mkdir(parents=True, exist_ok=True)
    rows, index = [], {}

    def keep(b, shown):
        if b["footprint_m2"] < p["read_min_m2"] or b["height"] < p["read_min_height_m"] or not shown:
            return
        rows.append((b["id"], shown[:3]))

    survey(area_blds, zip_path, p, palette, log, keep=keep)
    RW, RH, PAD = 1180, 250, 6
    for si in range(0, len(rows), per):
        part = rows[si:si + per]
        im = Image.new("RGB", (RW, RH * len(part)), (38, 38, 38))
        dr = ImageDraw.Draw(im)
        name = f"sheet_{si // per:03d}"
        index[name] = []
        for j, (bid, shown) in enumerate(part):
            y = j * RH
            dr.rectangle([0, y, RW, y + 1], fill=(120, 120, 120))
            dr.text((8, y + 8), f"#{j + 1}", fill=(255, 255, 0))
            x, walls = 44, []
            for wi, (_, k, img, mask, L, H) in enumerate(shown):
                a = img.copy()
                a[~mask] = 38
                t = Image.fromarray(a)
                sc = min((RW - 60) / 3 / t.size[0], (RH - 30) / t.size[1], 4.0)
                t = t.resize((max(1, int(t.size[0] * sc)), max(1, int(t.size[1] * sc))), Image.BICUBIC)
                dr.text((x, y + 6), f"wall {'abc'[wi]}: {L:.0f} m long, {H:.0f} m high", fill=(255, 255, 255))
                im.paste(t, (x, y + 22))
                x += max(t.size[0], 190) + PAD + 10
                walls.append([k, round(L, 1), round(H, 1)])
            index[name].append({"n": j + 1, "id": bid, "walls": walls})
        im.save(out_dir / f"{name}.jpg", quality=90)
    (out_dir / "index.json").write_text(json.dumps(index))
    log(f"{len(rows)} buildings on {len(index)} sheets in {out_dir}")
    return len(index)


def load_fronts(folder) -> dict:
    """fronts.json of a scene_fronts stage output: {"buildings": {...}, "walls": {...}}."""
    import json
    from pathlib import Path
    return json.loads((Path(folder) / "fronts.json").read_text())


if __name__ == "__main__":      # python -m v2.data.scene.fronts <area> <folder for the sheets>
    import json
    import sys
    from pathlib import Path
    from v2.config import palette, params, v2_data
    d = v2_data() / sys.argv[1] / "scene_buildings"
    sheets(load(d / json.loads((d / "current.json").read_text())["folder"]), raw_dir() / BATI, params()["fronts"],
           palette()["buildings"], Path(sys.argv[2]))
