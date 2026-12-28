"""Private post-render architecture inventory (specs/away.md)."""

from collections import Counter, defaultdict
import csv
import json
from pathlib import Path
import shutil

import ijson
import numpy as np
from shapely import Point, STRtree

from v2.build.city_inputs import current, read
from v2.config import REPO, v2_data
from v2.config.camera import en_to_px
from v2.data.geo import area_polygon
from v2.data.scene.buildings import footprints

DEST = REPO / "data/server-prep-v2/review"
STRUCTURES = REPO / "v2/data/structures"


def items(path, key):
    with path.open("rb") as f:
        yield from ijson.items(f, key, use_float=True)


def classify(row):
    flags = []
    urgent = row["profile"] or row["note"]
    if row["profile"]:
        flags.append("Compare landmark geometry and glazing")
    if row["note"]:
        flags.append("Owner review")
    if row["place"]:
        flags.append("Check place association and architecture")
    if row["worship"]:
        flags.append("Check nave, tower and openings")
    if row["custom"]:
        flags.append("Verify landmark treatment")
    if row["height_m"] >= 40:
        flags.append("Check tower silhouette and glass")
    if row["area_m2"] >= 3000 or row["roof_parts"] >= 60:
        flags.append("Large or complex roof")
    prominent = bool(flags)
    if row["area_m2"] >= 75 and row["height_m"] >= 6:
        if row["uncertain"] >= 2 and row["uncertain"] * 2 >= row["readable"]:
            flags.append("Uncertain wall readings")
        if row["openings"] and row["guesses"] >= 0.5 * row["openings"]:
            flags.append("Half or more openings inferred")
        if row["large_blank"]:
            flags.append("Large wall without windows")
        if not row["photos"]:
            flags.append("No registered wall photo")
    return ("P0" if urgent else "P1" if prominent else "P2" if flags else "P3"), " | ".join(
        flags
    ) or "Routine sample"


def inventory():
    parts = read(current("scene") / "scene.json")["parts"]

    def source(name):
        return Path(parts[name]["folder"]) / (name + ".json")

    styles = read(STRUCTURES / "landmark_styles.json")["buildings"]
    detailed = read(STRUCTURES / "landmark_facades.json")["buildings"]
    study = read(STRUCTURES / "architecture_pilot.json")["buildings"]
    fronts = read(source("fronts"))["buildings"]
    approved = v2_data() / "test/release/b3e544030ee1/manifest.json"
    frozen = Path(read(approved)["deps"]["scene"]["folder"]) / "scene.json"
    test = Path(read(frozen)["parts"]["buildings"]["folder"]) / "buildings.json"
    protected = {b["id"] for b in items(test, "buildings.item")}
    boundary = area_polygon("test")
    rows, polys = {}, []
    for b in items(source("buildings"), "buildings.item"):
        key = b["id"]
        if key in rows:
            raise ValueError("Duplicate ACT ID")
        poly = footprints([b])[0]
        polys.append(poly)
        e, n = b["centre"]
        px, py = en_to_px(e, n, (b["ground_z"] + b["ridge_z"]) / 2)
        coords = np.array([p[:2] for ring in b["footprint"] for p in ring[0]])
        corner_x, corner_y = en_to_px(
            np.tile(coords[:, 0], 2),
            np.tile(coords[:, 1], 2),
            np.repeat([b["ground_z"], b["ridge_z"]], len(coords)),
        )
        bounds = [int(n // 256) for n in (corner_x.min(), corner_y.min(), corner_x.max(), corner_y.max())]
        lookup = styles.get(key, {})
        rows[key] = dict(
            id=key,
            name=lookup.get("name", ""),
            profile=study.get(key, ""),
            tile_bounds=" ".join(map(str, bounds)),
            protected=key in protected or boundary.intersects(poly),
            place="",
            note="",
            height_m=round(b["height"], 2),
            area_m2=round(poly.area),
            roof_parts=len(b["roofs"]),
            custom=key in styles or key in detailed,
            worship=False,
            kind=fronts.get(key, {}).get("kind") or "unknown",
            e=e,
            n=n,
            x=round(float(px) * 2),
            y=round(float(py) * 2),
            walls=0,
            openings=0,
            guesses=0,
            uncertain=0,
            hidden=0,
            readable=0,
            large_blank=0,
            photos=0,
            photo="",
        )
    values = list(rows.values())
    tree = STRtree(polys)
    unmatched = []
    for p in read(source("places"))["places"]:
        if p["category"] in ("street", "park", "square", "quarter", "bridge", "viewpoint"):
            continue
        pt = Point(p["e"], p["n"])
        i = tree.nearest(pt)
        dist = pt.distance(polys[i])
        if dist <= 25:
            r = values[i]
            name = p["name"]
            if not r["name"]:
                r["name"] = name
            r["place"] += (" / " if r["place"] else "") + f"{name} ({dist:.0f} m)"
        else:
            unmatched.append((p["name"], p["category"], round(dist), p["e"], p["n"]))
    DEST.mkdir(parents=True, exist_ok=True)
    with (DEST / "unmatched.csv").open("w", encoding="utf-8-sig", newline="") as stream:
        writer = csv.writer(stream)
        writer.writerow(["place", "category", "nearest_distance_m", "e", "n"])
        writer.writerows(unmatched)
    # A note may refer to a feature hidden by a building. Flag nearby candidates only.
    for scope in ("test", "commune"):
        path = v2_data() / scope / "review_notes.json"
        if path.exists():
            for note in read(path):
                for r in values:
                    if np.hypot(r["x"] - note["x"] * 2, r["y"] - note["y"] * 2) <= 900:
                        r["note"] += "Nearby: " + note.get("text", "") + " "
    for w in items(source("facades"), "walls.item"):
        if w["building"] not in rows or w.get("party") or w.get("dormer"):
            continue
        r = rows[w["building"]]
        r["walls"] += 1
        r["worship"] |= bool(w.get("worship"))
        r["openings"] += len(w.get("drawn", []))
        r["guesses"] += sum("guess" in x for x in w.get("drawn", []))
        if w["length"] * w["height"] >= 150 and not w.get("windows"):
            r["large_blank"] += 1
    for w in items(current("scene_openings") / "openings.json", "item"):
        if w["building"] in rows:
            r = rows[w["building"]]
            r["hidden"] += int(w["state"] == "hidden")
            r["readable"] += int(w["state"] != "hidden")
            r["uncertain"] += int(w["state"] == "unsure")
    photos = current("scene_wall_photos")
    best = defaultdict(float)
    with (photos / "walls.json").open("rb") as f:
        for name, w in ijson.kvitems(f, "", use_float=True):
            key = w["building"]
            if key not in rows:
                continue
            r = rows[key]
            r["photos"] += 1
            score = w["L"] * w["H"] * w["open"]
            if score > best[key]:
                best[key] = score
                r["photo"] = str((photos / "walls" / (name + ".png")).relative_to(REPO / "data"))
    names = {
        "striped": "Kirchberg · striped tower",
        "conference": "Convention centre and dark tower",
        "concert": "Philharmonie Luxembourg",
        "office": "Place de l’Europe · glass tower",
        "second": "Kirchberg · second glass tower",
    }
    for r in values:
        if r["profile"]:
            r["name"] = names.get(r["profile"], r["name"])
        r["priority"], r["reason"] = classify(r)
        r["tile"] = f"{r['x'] // 512}_{r['y'] // 512}"
        r["status"] = "Protected" if r["protected"] else "Trial" if r["profile"] else "Pending"
    return sorted(values, key=lambda x: (x["priority"], -x["height_m"], x["id"]))


def build():
    rows = inventory()
    DEST.mkdir(parents=True, exist_ok=True)
    (DEST / "buildings.js").write_text(
        "window.rows=" + json.dumps(rows, ensure_ascii=False, separators=(",", ":"))
    )
    for name, group in [
        ("all", rows),
        ("priority", [r for r in rows if r["priority"] <= "P1"]),
        ("issues", [r for r in rows if r["priority"] <= "P2"]),
    ]:
        with (DEST / (name + ".csv")).open("w", encoding="utf-8-sig", newline="") as f:
            writer = csv.DictWriter(
                f,
                fieldnames=["priority", "status", "reason"]
                + [k for k in rows[0] if k not in ("priority", "status", "reason")],
            )
            writer.writeheader()
            for row in group:
                writer.writerow(
                    {
                        k: ("'" + v if isinstance(v, str) and v.lstrip().startswith(("=", "+", "-", "@")) else v)
                        for k, v in row.items()
                    }
                )
    shutil.copyfile(Path(__file__).with_name("building_review.html"), DEST / "index.html")
    print(len(rows), Counter(r["priority"] for r in rows), Counter(r["status"] for r in rows))


if __name__ == "__main__":
    build()
