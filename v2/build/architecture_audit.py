"""Private per-building evidence checks after V2 draw, specs/away.md."""

from collections import defaultdict
import csv
import json
from pathlib import Path

import numpy as np

from v2.build.building_review import DEST, items
from v2.build.wall_match import matches
from v2.build.city_inputs import current, read
from v2.config import v2_data


def ground_shift(deltas):
    """Dominant near-ground height difference on non-green samples. Reject thin support."""
    data = deltas[np.isfinite(deltas)]
    hist, edges = np.histogram(data, np.arange(-4.05, 4.1, 0.1))
    peak = edges[hist.argmax()] + 0.05
    near = data[abs(data - peak) < 0.27]
    if len(near) < max(100, len(data) * 0.08) or np.mean(data < peak - 0.7) > 0.18:
        return np.nan
    return float(np.median(near))


def reference_grid(model, z, rgb, origin):
    mnt = np.load(model.parent / "mnt.npy", mmap_mode="r")
    with np.load(current("scene_terrain") / "terrain.npz") as terrain:
        if terrain["step"] != 0.5:
            raise ValueError("Wrong terrain scale")
        offset = np.rint(2 * (origin - [terrain["e0"], terrain["n0"]])).astype(int)
    shift = np.full((z.shape[0] // 1024, z.shape[1] // 1024), np.nan)
    for j, i in np.ndindex(shift.shape):
        x, y = np.meshgrid(np.arange(i * 1024, (i + 1) * 1024, 5), np.arange(j * 1024, (j + 1) * 1024, 5))
        u, v = x + offset[0], y + offset[1]
        ok = (u >= 0) & (u < mnt.shape[1]) & (v >= 0) & (v < mnt.shape[0]) & (z[y, x] > 100)
        if ok.sum() < 100:
            continue
        r, g, b = rgb[y[ok], x[ok]].astype(float).T
        delta = z[y[ok], x[ok]] - mnt[v[ok], u[ok]]
        shift[j, i] = ground_shift(delta[~((g > r * 1.03) & (g > b * 1.12))])
    return shift


def roof_samples(buildings, model):
    """Sample ACT roof triangles in proportion to plan area, independently of camera."""
    with (model / "joined.json").open("rb") as f:
        import ijson

        origin = np.asarray(next(ijson.items(f, "origin", use_float=True)))
    z = np.load(model / "height.npy", mmap_mode="r")
    rgb = np.load(model / "rgb.npy", mmap_mode="r")
    shift = reference_grid(model, z, rgb, origin)
    m = np.load(buildings / "mesh.npz")
    keep = m["tri_kind"] == 1
    ids = m["tri_bld"][keep]
    order = np.argsort(ids, kind="stable")
    ids = ids[order]
    triangles = m["tris"][keep][order]
    vertices = m["verts"]
    offset = m["origin_en"] - origin
    starts = np.searchsorted(ids, np.arange(ids.max() + 2))
    for bi, (first, last) in enumerate(zip(starts, starts[1:])):
        if first == last:
            continue
        v = vertices[triangles[first:last]].astype(float)
        areas = np.abs(np.cross(v[:, 1] - v[:, 0], v[:, 2] - v[:, 0])[:, 2]) * 0.5
        if areas.sum() < 1:
            continue
        rng = np.random.default_rng(bi)
        n = min(1100, max(80, int(areas.sum())))
        sample = v[rng.choice(len(v), n, p=areas / areas.sum())]
        weights = rng.dirichlet([1.0, 1.0, 1.0], n)
        points = (weights[:, :, None] * sample).sum(1)
        ix, iy = np.floor((points[:, :2] + offset) * 2).astype(int).T
        valid = (ix >= 0) & (iy >= 0) & (ix < z.shape[1]) & (iy < z.shape[0])
        x, y = ix[valid], iy[valid]
        obs = z[y, x]
        r, g, b = rgb[y, x].astype(float).T
        usable = (obs > 100) & np.isfinite(obs) & ~((g > 1.03 * r) & (g > 1.12 * b))
        local = shift[y // 1024, x // 1024]
        usable &= np.isfinite(local)
        delta = (obs - local - points[valid, 2])[usable]
        if len(delta) < n * 0.5:
            continue
        yield (
            bi,
            dict(
                samples=len(delta),
                datum=round(float(np.median(local[usable])), 2),
                roof_med=round(float(np.median(delta)), 2),
                roof_diff=round(float((abs(delta) > 3).mean()), 3),
                roof_p90=round(float(np.percentile(abs(delta), 90)), 2),
            ),
        )


def facade_samples():
    """Compare confident photo detections with final geometry, including doorway substitutions."""
    sources = []
    for w in items(current("scene_openings") / "openings.json", "item"):
        if w["state"] != "read" or w["sure"] < 0.8 or w["open"] < 0.7:
            continue
        boxes = [x[:4] for x in w["boxes"] if x[4] >= 0.75]
        if len(boxes) >= 3:
            sources.append((w, boxes))
    counts = defaultdict(lambda: [0, 0, 0])
    facades = items(current("scene_facades") / "facades.json", "walls.item")
    for w, boxes in matches(sources, facades):
        if w.get("party") or w.get("worship") or w.get("surveyed"):
            continue
        actual = [x["r"] for x in w.get("drawn", []) if x["kind"] != "field"]
        rec = counts[w["building"]]
        rec[0] += 1
        rec[1] += len(boxes)
        for a, b, c, d in boxes:
            x, y = (a + c) / 2, (b + d) / 2
            rec[2] += any(
                l - 0.15 <= x <= r + 0.15 and low - 0.15 <= y <= high + 0.15 for l, low, r, high in actual
            )
    return dict(counts)


def evidence():
    root = current("scene_buildings")
    geometry = dict(roof_samples(root, v2_data() / "obj-review/assembled-commune"))
    windows = facade_samples()
    result = {}
    for i, b in enumerate(items(root / "buildings.json", "buildings.item")):
        key = b["id"]
        faces, seen, covered = windows.get(key, [0, 0, 0])
        result[key] = dict(index=i, **geometry.get(i, {}), compared_walls=faces, seen=seen, covered=covered)
    (DEST / "evidence.json").write_text(json.dumps(result))
    print("buildings", len(result), "roofs", len(geometry), "opening comparisons", len(windows))


def assess(row, model, walls, pixels, classes):
    """Keep unknowns separate from mismatches. Missing evidence is never a pass."""
    problems, limits = [], []
    if not pixels:
        limits.append("Not visible in this heading")
    else:
        counts = dict(zip(classes, pixels[2:10]))
        if sum(counts.values()) != pixels[1]:
            problems.append("Unclassified rendered pixels")
        if pixels[1] >= 2500 and pixels[19] / pixels[1] > 0.05:
            problems.append("Black surface coverage")
        if pixels[1] >= 5000 and counts["building"] > 2500 and row["openings"] >= 10 and not counts["window"]:
            problems.append("Check visible façade without window pixels")
    if row["profile"]:
        problems.append("Confirmed landmark mismatch · isolated trial")
    if not model.get("samples"):
        limits.append("No stable OBJ roof comparison")
    elif model["roof_diff"] > 0.5:
        problems.append("Major roof disagreement")
    if model["seen"] >= 6 and model["covered"] < 0.60 * model["seen"]:
        problems.append("Detected openings absent from layout")
    if not model["seen"]:
        limits.append("No reliable box comparison")
    flags = [w for w in walls.get("walls", []) if w["issue"]]
    problems.extend(sorted(set(w["issue"] for w in flags)))
    if not walls:
        limits.append("No clear wall sample")
    if row["priority"] in ("P0", "P1") and not row["profile"]:
        limits.append("Landmark details unverified")
    if row["note"]:
        limits.append("Check note location")
    if row["profile"]:
        finding = "Trial"
    elif problems:
        finding = "Conflict"
    elif limits:
        finding = "Limited evidence"
    else:
        finding = "No conflict found"
    return finding, problems, limits, flags


def report():
    from collections import Counter

    rows = json.loads((DEST / "buildings.js").read_text().split("=", 1)[1])
    models = read(DEST / "evidence.json")
    walls = read(DEST / "wall-evidence.json")
    render = read(DEST / "building-audit.json")
    if len(models) != len(rows) or set(models) != {x["id"] for x in rows}:
        raise ValueError("Audit and inventory cover different buildings")
    if set(map(int, render["counts"])) - set(range(len(rows))):
        raise ValueError("Building ID outside the scene")
    for row in rows:
        key = row["id"]
        m = models[key]
        pix = render["counts"].get(str(m["index"]))
        w = walls.get(key, {})
        finding, problems, limits, flags = assess(row, m, w, pix, render["classes"])
        row.update(
            finding=finding,
            conflicts=" | ".join(problems),
            limitations=" | ".join(limits),
            roof_samples=m.get("samples", 0),
            median_m=m.get("roof_med", ""),
            over_3m=m.get("roof_diff", ""),
            local_offset_m=m.get("datum", ""),
            strong_boxes=m["seen"],
            aligned_boxes=m["covered"],
            clear_photos=w.get("measured", 0),
            visible_pixels=pix[1] if pix else 0,
            visible_tiles=pix[0] if pix else 0,
            flagged_photos=" ".join(x["photo"] for x in flags),
        )
        if flags and row["photo"]:
            row["photo"] = str(Path(row["photo"]).with_name(flags[0]["photo"] + ".png"))
    order = ["Trial", "Conflict", "Limited evidence", "No conflict found"]
    rows.sort(key=lambda r: (order.index(r["finding"]), r["priority"], -r["height_m"]))
    summary = dict(
        buildings=len(rows),
        tiles=render["tiles"],
        layer=render["stage"],
        depth_id_disagreements=render["bad"],
        findings=Counter(r["finding"] for r in rows),
        signals=Counter(k for r in rows for k in r["conflicts"].split(" | ") if k),
        protected=sum(r["protected"] for r in rows),
        roof_compared=sum(bool(r["roof_samples"]) for r in rows),
        visible=sum(bool(r["visible_pixels"]) for r in rows),
    )
    (DEST / "summary.json").write_text(json.dumps(summary, indent=2))
    (DEST / "audit.js").write_text(
        "window.rows="
        + json.dumps(rows, ensure_ascii=False, separators=(",", ":"))
        + ";window.summary="
        + json.dumps(summary)
    )
    for file, group in [("audit", rows), ("conflicts", [r for r in rows if r["conflicts"]])]:
        with (DEST / (file + ".csv")).open("w", encoding="utf-8-sig", newline="") as f:
            writer = csv.DictWriter(f, fieldnames=list(rows[0]))
            writer.writeheader()
            for row in group:
                writer.writerow(
                    {
                        k: ("'" + v if isinstance(v, str) and v.lstrip().startswith(("=", "+", "-", "@")) else v)
                        for k, v in row.items()
                    }
                )
    (DEST / "audit.html").write_text(Path(__file__).with_suffix(".html").read_text())
    print({**summary, "depth_id_disagreements": len(render["bad"])})


if __name__ == "__main__":
    import sys

    if sys.argv[1:] == ["report"]:
        report()
    else:
        evidence()
