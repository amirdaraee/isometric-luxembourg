"""Private checks above the last drawn window row, specs/obj.md."""
import argparse
import csv
import json
from pathlib import Path
import subprocess


def key(row):
    return row.get("id", row.get("building")), row["wall"], round(float(row["length"]), 3)


def triage(root, profiles):
    with (root/"upper-walls.csv").open() as f:
        rows = list(csv.DictReader(f))
    keys = {key(w) for w in rows}
    if len(keys) != len(rows):
        raise ValueError("Duplicate upper wall")
    covered = {tuple(x["key"]) for x in json.loads(profiles.read_bytes())}
    seen = {}
    for patch in json.loads((root/"queue.json").read_bytes()):
        walls = json.loads((root/patch/"walls.json").read_bytes())
        report = json.loads((root/patch/"report.json").read_bytes())
        for i, (wall, reading) in enumerate(zip(walls, report, strict=True)):
            k = key(wall)
            if k not in keys:
                continue
            if k in seen:
                raise ValueError("Ambiguous wall")
            seen[k] = patch, i, reading
    for row in rows:
        k = key(row)
        patch, slot, reading = seen.get(k, ("", None, {}))
        step = (reading.get("rows") or {}).get("period")
        status = ("protected" if row["protected"] == "True" else "profiled" if k in covered
                  else "limited" if reading.get("coverage", 0) < .7
                  else "repeated rows" if step else "other")
        row.update(status=status, patch=patch, slot=slot, coverage=reading.get("coverage"),
                   floor_m=step, pattern=reading.get("pattern"))
    rows.sort(key=lambda w: (w["status"] != "repeated rows", -float(w["blank_m2"])))
    return rows


def sample_patch(folder, model, index):
    import numpy as np
    import pyproj
    from v2.bakeoff.obj.source import sample
    from v2.build.landmark_grid import measure

    walls = json.loads((folder/"walls.json").read_bytes())
    x, y = map(int, folder.name.split("-")[:2])
    radius = int(np.ceil(max(abs(v[i]-c) for w in walls for v in w["base"]
                             for i, c in enumerate((x, y))))) + 8
    lon, lat = pyproj.Transformer.from_crs(2169, 4326, always_xy=True).transform(x, y)
    results = []

    def collect(i, photo):
        wall = walls[i]
        photo.save(folder/f"wall{i}.png")
        n = round((wall["height"] - wall["head"]) * 16)
        result = measure(np.asarray(photo)[:n]) if n >= 112 else {}
        results.append(dict(building=wall["building"], wall=wall["wall"], photo=i, **result))

    sample(model, index, folder, lon, lat, radius, collect=collect)
    if len(results) != len(walls):
        raise ValueError("Incomplete upper-wall survey")
    tmp = folder/"readings.partial"
    tmp.write_text(json.dumps(results))
    tmp.replace(folder/"readings.json")


def run(root, profiles, out, model, index, python, verify=False):
    rows = triage(root, profiles)
    jobs = {}
    for row in rows:
        if row["status"] in ("repeated rows", "other"):
            jobs.setdefault(row["patch"], []).append(row)
    if not verify:
        out.mkdir(parents=True, exist_ok=True)
        with (out/"upper-triage.csv").open("w", newline="") as f:
            writer = csv.DictWriter(f, fieldnames=list(rows[0]) if rows else ["id", "status"])
            writer.writeheader()
            writer.writerows(rows)
    priority = []
    for patch, group in jobs.items():
        folder = out/patch
        walls = json.loads((root/patch/"walls.json").read_bytes())
        selected = [dict(walls[int(w["slot"])], head=float(w["head"])) for w in group]
        source = folder/"walls.json"
        report = folder/"readings.json"
        if source.exists() and json.loads(source.read_bytes()) != selected:
            raise ValueError("Different survey inputs, use a fresh output directory")
        if not report.exists() and not verify:
            folder.mkdir(exist_ok=True)
            source.write_text(json.dumps(selected))
            subprocess.run([str(python), "-m", "v2.build.upper_survey", str(root), str(profiles),
                            str(out), str(model), str(index), "--patch", patch], check=True)
        if not source.exists():
            raise ValueError("Missing wall input")
        for i, (wall, reading) in enumerate(zip(selected, json.loads(report.read_bytes()), strict=True)):
            photo = folder/f"wall{i}.png"
            if (reading["building"] != wall["building"] or reading["wall"] != wall["wall"]
                    or reading["photo"] != i or not photo.is_file()):
                raise ValueError("Wrong or missing wall evidence")
            if reading.get("rows"):
                priority.append(dict(reading, source=f"{patch}/{photo.name}"))
    def rank(w):
        return w["pattern"] != "framed grid", -w["rows"]["repeats"]

    priority.sort(key=lambda w: (rank(w), w["source"]))
    dest = out/"priority.json"
    if verify:
        saved = json.loads(dest.read_bytes())
        if ([rank(w) for w in saved] != [rank(w) for w in priority]
                or sorted(saved, key=lambda w: (rank(w), w["source"])) != priority):
            raise ValueError("Priority list differs")
    else:
        dest.write_text(json.dumps(priority, indent=2))
    print(len(jobs), "patches,", sum(map(len, jobs.values())), "walls,",
          len(priority), "candidates in", len({w["building"] for w in priority}), "buildings")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    for name in ("root", "profiles", "out", "model", "index"):
        parser.add_argument(name, type=Path)
    parser.add_argument("--python", type=Path, default=Path("pipeline/.venv/bin/python"))
    parser.add_argument("--verify", action="store_true")
    parser.add_argument("--patch")
    args = parser.parse_args()
    if args.patch:
        sample_patch(args.out/args.patch, args.model, args.index)
    else:
        run(args.root, args.profiles, args.out, args.model, args.index, args.python, args.verify)
