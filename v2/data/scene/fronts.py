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

import numpy as np
import shapely
from PIL import Image, ImageDraw

from v2.config import raw_dir
from v2.data.scene.buildings import BATI, BLDG, GML, footprints, load, ring_pts
from v2.data.scene.frames import eave_height, wall_frame

from v2.data.scene.wallphotos import APP, Sheets, lum, match, openness, per_building, read, straighten  # noqa: F401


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
            fr = wall_frame(b["walls"][k]["ring"], cen, fps[bi])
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


def grid(boxes, L, g):
    """Rule 7: a wall's windows as the detector's boxes show them ([[u0, v0, u1, v1, score, label]], metres in the
    wall's frame), set straight. The boxes of a window query, of a window's size, are gathered into rows by their
    height on the wall; a row of one box on a long wall is a stray (a van, a sign) and goes. In a row every window
    gets the row's sill, head and width (their medians), so the row is straight by construction. The pitch is the
    usual distance between neighbours; a gap of two to max_fill + 1 pitches between two windows of a row is filled,
    and a row that has half the wall's columns or more gets the others (the detector misses a window behind a flag
    or a tree). Returns {"windows": [[u0, v0, u1, v1]], "rows": [[v0, v1, n]], "pitch", "win": [w, h]} or None."""
    W = [b for b in boxes if b[5] in g["window_labels"] and b[4] >= g["score"]
         and g["w_m"][0] <= b[2] - b[0] <= g["w_m"][1] and g["h_m"][0] <= b[3] - b[1] <= g["h_m"][1]]
    if not W:
        return None
    W.sort(key=lambda b: b[1] + b[3])
    rows = []
    for b in W:                                                # a row: boxes at one height on the wall, of one size
        cv, h = (b[1] + b[3]) / 2, b[3] - b[1]
        for r in reversed(rows[-3:]):
            hr = float(np.median([x[3] - x[1] for x in r]))
            if abs(cv - np.mean([(x[1] + x[3]) / 2 for x in r])) < g["row_gap"] * hr and 0.5 < h / hr < 2.0:
                r.append(b)
                break
        else:
            rows.append([b])
    rows = [r for r in rows if len(r) >= 2 or L < g["single_under_m"]]
    R = []
    for r in rows:
        r.sort(key=lambda b: b[0] + b[2])
        keep = []
        for b in r:                                            # two boxes of one window: the better one
            if keep and (b[0] + b[2]) / 2 - (keep[-1][0] + keep[-1][2]) / 2 < 0.6 * min(b[2] - b[0], keep[-1][2] - keep[-1][0]):
                if b[4] > keep[-1][4]:
                    keep[-1] = b
            else:
                keep.append(b)
        # a window with a stone frame and a head over it is boxed whole by some queries and by its glass by others:
        # the row's size is the smaller boxes', and what the bigger ones add above is the head
        ws = np.array([b[2] - b[0] for b in keep])
        tight = [b for b in keep if b[2] - b[0] < g["tight"] * ws.max()] if ws.min() < g["tight"] * ws.max() else []
        size = tight if tight else keep
        v0, v1 = float(np.median([b[1] for b in size])), float(np.median([b[3] - 0.0 for b in size]))
        big = [b for b in keep if b not in size]
        R.append({"v0": max(v0, 0.0), "v1": v1, "w": float(np.median([b[2] - b[0] for b in size])),
                  "cu": [(b[0] + b[2]) / 2 for b in keep], "tight": bool(tight),
                  "head": max(0.0, float(np.median([b[3] for b in big])) - v1) if big else 0.0,
                  "arched": all(b[5] == g["arched_label"] for b in keep)})
    R.sort(key=lambda r: r["v0"])
    kept = []
    for r in R:                                                # two rows in one storey: the one of more windows
        if kept and r["v0"] < kept[-1]["v1"] - 0.3 * min(r["v1"] - r["v0"], kept[-1]["v1"] - kept[-1]["v0"]):
            if (len(r["cu"]), r["v1"] - r["v0"]) <= (len(kept[-1]["cu"]), kept[-1]["v1"] - kept[-1]["v0"]):
                continue
            kept.pop()
        kept.append(r)
    R = kept
    tw = [r["w"] for r in R if r["tight"] or not r["arched"]]
    for r in R:                                                # a row boxed whole in every window: the wall's own
        if tw and r["arched"] and not r["tight"] and r["w"] > g["whole"] * float(np.median(tw)):     # glass width
            f = float(np.median(tw)) / r["w"]
            top = r["v0"] + (r["v1"] - r["v0"]) * max(f, g["whole_h"])
            r["head"], r["v1"], r["w"], r["arched"] = r["v1"] - top, top, float(np.median(tw)), False
    if not R:
        return None
    d = np.array([b - a for r in R for a, b in zip(r["cu"], r["cu"][1:])])
    pitch = None
    if len(d):
        base = float(np.percentile(d, 25))
        near = d[(d > 0.7 * base) & (d < 1.4 * base)]
        pitch = float(np.median(near)) if len(near) else base
        for r in R:                                            # a gap of whole pitches between two windows of a row
            cu = [r["cu"][0]]
            for c in r["cu"][1:]:
                k = int(round((c - cu[-1]) / pitch))
                if 2 <= k <= g["max_fill"] + 1 and abs((c - cu[-1]) / pitch - k) < g["fill_tol"] * k:
                    cu += [cu[-1] + (c - cu[-1]) * j / k for j in range(1, k)]
                cu.append(c)
            r["cu"] = cu
        cols = []                                              # the wall's columns: every row's centres together
        for c in sorted(c for r in R for c in r["cu"]):
            if cols and c - np.mean(cols[-1]) < 0.35 * pitch:
                cols[-1].append(c)
            else:
                cols.append([c])
        kept = []                                              # two columns closer than a window and its pier: the
        for c in cols:                                         # one more rows have
            if kept and np.mean(c) - np.mean(kept[-1]) < g["col_gap"] * pitch:
                if len(c) > len(kept[-1]):
                    kept[-1] = c
            else:
                kept.append(c)
        cols = [float(np.mean(c)) for c in kept]
        for r in R:                                            # a row's windows stand in the wall's columns
            near = sorted({min(cols, key=lambda k: abs(k - c)) for c in r["cu"]})
            r["cu"] = near
            if len(cols) >= 2 and len(near) >= 0.5 * len(cols):
                r["cu"] = list(cols)
    wins = []
    for r in R:
        for c in r["cu"]:
            u0, u1 = c - r["w"] / 2, c + r["w"] / 2
            if u0 >= 0.1 and u1 <= L - 0.1:
                wins.append([round(u0, 3), round(r["v0"], 3), round(u1, 3), round(r["v1"], 3)])
    if len(wins) < (g["min_windows"] if L >= g["single_under_m"] else 2):
        return None
    return {"windows": wins, "rows": [[round(r["v0"], 3), round(r["v1"], 3), len(r["cu"]), round(r["head"], 2), bool(r["arched"])] for r in R],
            "pitch": round(pitch, 3) if pitch else None,
            "win": [round(float(np.median([r["w"] for r in R])), 3), round(float(np.median([r["v1"] - r["v0"] for r in R])), 3)]}


def dressings(img, mask, ppm, G, L, g):
    """Rule 8: the colours of a wall's parts in its photo, now that its windows are known (G: `grid`'s): the *body*
    (the wall between the windows of its upper rows, away from them and from the wall's ends), the *ring* (round
    each window, beside and above it, where a stone surround is), the *ends* (the wall's two ends, where corner
    stones are) and the *base* (the wall of the lowest storey, where there are two rows or more). Medians, greenery
    left out; None where a part has too few pixels."""
    Hh, Ww = img.shape[:2]
    yy, xx = np.mgrid[0:Hh, 0:Ww]
    u, v = (xx + 0.5) / ppm, (Hh - yy - 0.5) / ppm
    px = img.astype(float)
    ok = mask & ~((px[..., 1] > px[..., 0] + g["green_by"]) & (px[..., 1] > px[..., 2] + g["green_by"]))
    wn = np.array(G["windows"], float)

    def near(d, below=True):
        m = np.zeros((Hh, Ww), bool)
        for u0, v0, u1, v1 in wn:
            m |= (u > u0 - d) & (u < u1 + d) & (v > (v0 - d if below else v0)) & (v < v1 + d)
        return m

    rows = G["rows"]
    upper = rows[1:] if len(rows) > 1 else rows
    lo, hi = upper[0][0] - 0.2, upper[-1][1] + 0.3
    band = ok & (v > lo) & (v < hi)
    parts = {"body": band & ~near(g["clear_m"]) & (u > g["end_m"] + 0.3) & (u < L - g["end_m"] - 0.3),
             "ring": band & near(g["ring_m"], below=False) & ~near(g["ring_in_m"]),
             "ends": band & ((u < g["end_m"]) | (u > L - g["end_m"])) & ~near(0.1)}
    if len(rows) > 1:
        parts["base"] = ok & (v > 0.9) & (v < rows[1][0] - 0.7) & ~near(g["clear_m"])
    return {k: ([round(float(x), 1) for x in np.median(px[m], axis=0)] if m.sum() >= g["min_px"] else None)
            for k, m in parts.items()}


def stone_like(part, body, g):
    """Is a part of a wall dressed stone beside its body: darker than it by `darker` or warmer than it by `warmer`
    (red over blue, as a share of its lightness)? The body and the part are in one photo, in one light."""
    if part is None or body is None:
        return None
    a, b = np.asarray(part, float), np.asarray(body, float)
    la, lb = max(float(lum(a)), 1.0), max(float(lum(b)), 1.0)
    return bool(la / lb < g["darker"] and (a[0] - a[2]) / la - (b[0] - b[2]) / lb > g["warmer"])


def seen_walls(photos, p, log=print):
    """Rules 7 and 8 over a scene_wall_photos output: {building id: {"walls": {wall id: {"windows", "rows", "k", "L",
    "H", "win", "pitch", "body", "ring", "ends", "base"}}}}."""
    meta, boxes, folder = photos
    g = p["grid"]
    out = {}
    for name, m in meta.items():
        G = grid(boxes.get(name, []), m["L"], g)
        if G is None:
            continue
        img = np.asarray(Image.open(folder / f"{name}.png").convert("RGB"))
        mask = img.any(-1)
        # a window stands in the wall: one whose rectangle leaves the photo's own pixels is not kept
        Hh = img.shape[0]
        ins = []
        for u0, v0, u1, v1 in G["windows"]:
            sub = mask[max(0, int(Hh - v1 * m["ppm"])):max(1, int(Hh - v0 * m["ppm"])), int(u0 * m["ppm"]):max(1, int(u1 * m["ppm"]))]
            if sub.size and sub.mean() > 0.95:
                ins.append([u0, v0, u1, v1])
        if len(ins) < 2:
            continue
        G["windows"] = ins
        out.setdefault(m["building"], {"walls": {}})["walls"][m["wall"]] = {
            **G, "k": m["k"], "L": m["L"], "H": m["H"], "name": name, **dressings(img, mask, m["ppm"], G, m["L"], g)}
    log(f"{sum(len(v['walls']) for v in out.values())} walls of {len(out)} buildings with their windows seen")
    return out


def as_seen(b, seen, rec, p, palette):
    """Rule 9: a building's record with what the detector's windows add. Its *main* wall is the seen wall of most
    windows: its rows, as altitudes, are the building's storeys (a wall that was not seen gets its windows at those
    heights, facades.py), its pitch the bay and its window the size. The storey lines for the art lie under each
    row's sills. The colour of the body of its best lit seen wall, where that wall is lit (lit_lum), decides
    between the plain renders (white, ivory, beige, grey, concrete): a reading tells a painted or a stone front
    from a plain one, the measure between the windows tells how light and how warm a plain one is."""
    walls = seen["walls"]
    rec = dict(rec or {"front": None, "source": None, "kind": None, "shutters": None, "form": None})
    main = max(walls.values(), key=lambda w: (len(w["windows"]), w["L"]))
    z0 = float(np.min(np.asarray(b["walls"][main["k"]]["ring"], float)[:, 2]))
    rows = main["rows"]
    rec["rows_z"] = [[round(z0 + r[0], 2), round(z0 + r[1], 2), r[3]] for r in rows]
    lines = [rows[i][0] - min(0.9, 0.6 * max(rows[i][0] - rows[i - 1][1], 0.0)) for i in range(1, len(rows))]
    rec["lines_z"] = [round(z0 + v, 2) for v in lines]
    sp = np.diff([r[0] for r in rows])
    rec.update({"floors": None, "ground_m": None, "bay_m": main["pitch"], "window": main["win"],
                "floor_m": round(float(np.median(sp)), 2) if len(sp) else None, "seen_walls": len(walls),
                "wall_windows": {wid: {"windows": w["windows"], "heads": [[r[0], r[3]] for r in w["rows"] if r[3] >= p["grid"]["head_min_m"]]}
                          for wid, w in walls.items()}})
    lit = max((w for w in walls.values() if w.get("body")), key=lambda w: lum(np.asarray(w["body"], float)), default=None)
    if lit is not None and lum(np.asarray(lit["body"], float)) >= p["lit_lum"]:
        true = true_colour(lit["body"], p)
        rec["body"] = [round(float(x)) for x in true]
        if rec["front"] is None or rec["front"] in p["measure_classes"]:
            rec["front"] = nearest(true, p["measure_classes"], palette)
            rec["colour_by"] = "the wall between the windows"
    if rec["front"] is None:
        return None
    rec["source"] = rec["source"] or "seen"
    return rec


KINDS = ("house", "modern", "glazed", "historic", "blank")


def read_front(reading, p):
    """The palette facade of a reading's colour word, or None where it is none of the classes."""
    name = p["read_as"].get(str(reading.get("front")), "facade_" + str(reading.get("front")))
    return name if name in p["classes"] else None


def decide(b, measured, reading, p, palette, cen=None, models=None):
    """Rule 6 for one building: its record of fronts.json, or None where neither the reading nor the measure says.
    models: the reader on the laptop (reader.load()), asked the colour of a building nobody read."""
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
    if measured:             # never on a sheet: the colour the reader on the laptop gives its measure (rule 13);
        from v2.data.scene.reader import ask, colour_features      # without a reader, the plain render nearest to it
        name = ask(models or {}, "front", colour_features(measured))[0]
        out.update({"front": name or nearest(measured["true"], p["measure_classes"], palette), "source": "measured", **blank})
        if name:
            out["front_by"] = "reader"
        return out
    return None


def readings() -> dict:
    """The buildings read off their sheets: {building id: reading} (v2/data/structures/fronts_read.json)."""
    import json
    from v2.config import REPO
    f = REPO / "v2/data/structures/fronts_read.json"
    return json.loads(f.read_text())["buildings"] if f.exists() else {}


def styles() -> dict:
    """The dressings read off the seen walls: {building id: reading} (v2/data/structures/fronts_style.json)."""
    import json
    from v2.config import REPO
    f = REPO / "v2/data/structures/fronts_style.json"
    return json.loads(f.read_text())["buildings"] if f.exists() else {}


STYLE_KEYS = ("trim", "frames", "quoins", "bands", "shutters", "shutter_colour", "balconies", "ground")


def with_style(rec, st, p):
    """Rule 12: a building's record with the reading of its dressings (a sure one): the trim and where it is (round
    the windows, at the corners, in bands), shutters and their colour, balconies, the ground storey; its kind, from
    the sharper photos; and its wall's colour, but between two plain renders the measure between the windows
    (rule 10) stays."""
    if not st or not st.get("sure") or rec is None:
        return rec
    rec = dict(rec, style=dict({k: st.get(k) for k in STYLE_KEYS}, by="read"))
    if st.get("kind") in KINDS:
        rec["kind"] = st["kind"]
    name = p["read_as"].get(str(st.get("wall")), "facade_" + str(st.get("wall")))
    if name in p["classes"] and not (rec.get("colour_by") and name in p["measure_classes"]):
        rec["front"] = name
    return rec


def with_reader(rec, vecs, seen, models, p):
    """Rule 13: a building nobody read, asked of the reader on the laptop (reader.py). vecs: the vectors of its seen
    walls (its own ones), or of its best photo where no wall was seen. Its kind, where the reader is sure and the
    first reading did not say it surely. Where walls were seen, whether a trim frames its windows: the trim's
    colour is a rule by the wall's colour (`reader.trim_by_front`); bands, corner stones, shutters and balconies
    the reader cannot tell, and they are not drawn."""
    if rec is None or not vecs or not models:
        return rec
    from v2.data.scene.reader import ask
    x = np.mean(np.asarray(vecs, np.float32), axis=0)
    rec = dict(rec)
    kind, sure = ask(models, "kind", x)
    if sure and kind in KINDS and rec.get("source") != "read":
        rec["kind"], rec["kind_by"] = kind, "reader"
    if seen and rec.get("kind") != "blank":
        frames, sure = ask(models, "frames", x)
        if frames is not None:
            r = p["reader"]
            rec["style"] = {"trim": r["trim_by_front"].get(rec.get("front"), r["trim_else"]) if frames else "none",
                            "frames": bool(frames), "quoins": None, "bands": False, "shutters": None, "shutter_colour": None,
                            "balconies": False, "ground": "hidden", "by": "reader", "sure": sure}
    return rec


def build(ctx):
    from v2.config import palette
    from v2.data.scene import reader
    p = ctx.params["fronts"]
    blds = load(ctx.dep("scene_buildings"))
    M, counts = survey(blds, raw_dir() / BATI, p, palette()["buildings"], ctx.log)
    R = readings()
    out = {}
    fps = footprints(blds)
    pal = palette()["buildings"]
    from v2.data.scene.wallphotos import load_photos, load_vectors
    photos = load_photos(ctx.dep("scene_wall_photos"))
    S = seen_walls(photos, p, ctx.log)
    ST = styles()
    V, RD = load_vectors(ctx.dep("scene_wall_photos")), reader.load()
    best = {}                                  # a building's best photo (the stage's first of it)
    for name, m in photos[0].items():
        best.setdefault(m["building"], name)
    for bi, b in enumerate(blds):
        rec = decide(b, M.get(b["id"]), R.get(b["id"]), p, pal, np.array(fps[bi].centroid.coords[0]), RD)
        st, own = ST.get(b["id"]), {}
        if b["id"] in S and (rec or {}).get("kind") != "blank":
            # a wall whose photo shows what stood in front of it is not seen: the reading of the dressings says so,
            # or, of a building nobody read, the reader on the laptop where it is sure
            if st:
                own = {wid: w for wid, w in S[b["id"]]["walls"].items() if wid not in st.get("not_own", [])}
            else:
                own = {wid: w for wid, w in S[b["id"]]["walls"].items() if reader.ask(RD, "own", V.get(w["name"])) != (False, True)}
                counts["walls_not_their_own_by_reader"] = counts.get("walls_not_their_own_by_reader", 0) + len(S[b["id"]]["walls"]) - len(own)
            counts["walls_not_their_own"] = counts.get("walls_not_their_own", 0) + len(S[b["id"]]["walls"]) - len(own)
            if own:
                rec = as_seen(b, {"walls": own}, rec, p, pal)
        if st and st.get("sure"):
            rec = with_style(rec, st, p)
        else:                                  # nobody read it, or the reading was not sure
            vecs = [V[w["name"]] for w in own.values() if w["name"] in V] or [V[n] for n in [best.get(b["id"])] if n in V]
            rec = with_reader(rec, vecs, bool(own), RD, p)
        if rec is not None:
            out[b["id"]] = rec
    counts["styled"] = sum(1 for v in out.values() if v.get("style"))
    counts["styled_by_reader"] = sum(1 for v in out.values() if (v.get("style") or {}).get("by") == "reader")
    counts["framed_by_reader"] = sum(1 for v in out.values() if (v.get("style") or {}).get("by") == "reader" and v["style"]["frames"])
    counts["kinds_by_reader"] = sum(1 for v in out.values() if v.get("kind_by") == "reader")
    counts["fronts_by_reader"] = sum(1 for v in out.values() if v.get("front_by") == "reader")
    counts["seen"] = sum(1 for v in out.values() if v.get("wall_windows"))
    counts["seen_walls"] = sum(len(v.get("wall_windows", {})) for v in out.values())
    counts["seen_windows"] = sum(len(w["windows"]) for v in out.values() for w in v.get("wall_windows", {}).values())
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


def style_sheets(photos, p, out_dir, per=4, log=print):
    """Rule 11: the seen walls of every building whose windows were seen, enlarged three times, on numbered sheets
    for the reading of their dressings (index.json: {sheet: [{"n", "id", "walls": [wall id]}]}). Up to two walls of a building, those
    of most windows. Returns the number of sheets."""
    import json
    from pathlib import Path
    out_dir = Path(out_dir)
    out_dir.mkdir(parents=True, exist_ok=True)
    meta, _, folder = photos
    name_of = {(m["building"], m["wall"]): n for n, m in meta.items()}
    S = seen_walls(photos, p, log)
    rows = []
    for bid, rec in S.items():
        ws = sorted(rec["walls"].items(), key=lambda t: -len(t[1]["windows"]))[:2]
        rows.append((bid, [(name_of[(bid, wid)], w["L"], w["H"], wid) for wid, w in ws]))
    RW, RH, index = 1180, 330, {}
    for si in range(0, len(rows), per):
        part = rows[si:si + per]
        im = Image.new("RGB", (RW, RH * len(part)), (38, 38, 38))
        dr = ImageDraw.Draw(im)
        name = f"style_{si // per:03d}"
        index[name] = []
        for j, (bid, walls) in enumerate(part):
            y = j * RH
            dr.rectangle([0, y, RW, y + 1], fill=(120, 120, 120))
            dr.text((8, y + 8), f"#{j + 1}", fill=(255, 255, 0))
            x = 44
            for wi, (nm, L, H, _) in enumerate(walls):
                t = Image.open(folder / f"{nm}.png").convert("RGB")
                sc = min((RW - 70) / len(walls) / t.size[0], (RH - 30) / t.size[1], 3.0)
                t = t.resize((max(1, int(t.size[0] * sc)), max(1, int(t.size[1] * sc))), Image.BICUBIC)
                dr.text((x, y + 6), f"wall {'ab'[wi]}: {L:.0f} m long, {H:.0f} m high", fill=(255, 255, 255))
                im.paste(t, (x, y + 22))
                x += t.size[0] + 16
            index[name].append({"n": j + 1, "id": bid, "walls": [w[3] for w in walls]})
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
    if len(sys.argv) > 3 and sys.argv[3] == "style":           # python -m v2.data.scene.fronts <area> <folder> style
        from v2.data.scene.wallphotos import load_photos
        d = v2_data() / sys.argv[1] / "scene_wall_photos"
        style_sheets(load_photos(d / json.loads((d / "current.json").read_text())["folder"]), params()["fronts"], Path(sys.argv[2]))
        sys.exit(0)
    d = v2_data() / sys.argv[1] / "scene_buildings"
    sheets(load(d / json.loads((d / "current.json").read_text())["folder"]), raw_dir() / BATI, params()["fronts"],
           palette()["buildings"], Path(sys.argv[2]))
