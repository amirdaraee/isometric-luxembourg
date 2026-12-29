"""Private building coverage and colour screening for all survey patches, specs/obj.md."""
from collections import Counter, defaultdict
import csv
import json
from pathlib import Path

import numpy as np


def screen(tones, pixels):
    """Compare chromaticity only. Brightness differences can be lighting."""
    if len(tones) < 2 or not pixels or pixels[2] < 500:
        return None
    wall = np.array(pixels[10:13], float)/pixels[2]
    samples = np.asarray(tones, float)
    samples = samples[(samples.mean(1) >= 70) & (samples.max(1) < 251)]
    if len(samples) < 2 or wall.mean() < 1:
        return None
    delta = (samples / samples.mean(1, keepdims=True) - wall / wall.mean()) * 160
    centre = np.median(delta, axis=0)
    agree = np.linalg.norm(delta - centre, axis=1) < 18
    if agree.sum() < max(2, .65 * len(samples)):
        return None
    return round(float(np.linalg.norm(centre)), 1)


def batches(rows):
    """Keep ambiguous and missing evidence actionable without proposing replacement art."""
    groups = defaultdict(list)
    for r in rows:
        if r["protected"] == "True" or r["status"] == "pending":
            continue
        if r["flags"] or r["earlier"]:
            task = "compare"
        elif r["status"] != "sampled" or 2*r["usable"] < r["eligible"]:
            task = "coverage"
        else:
            task = "verify"
        family = "tower" if float(r["height_m"] or 0) >= 40 else "street"
        groups[task, family, r["tile"]].append(r["id"])
    return [dict(task=t, family=f, tile=k, ids=sorted(ids))
            for (t,f,k), ids in sorted(groups.items())]


def report(root):
    folder = root.parent/"review"
    render = json.loads((folder/"building-audit.json").read_text())["counts"]
    index = json.loads((folder/"evidence.json").read_text())
    inventory = {r["id"]:r for r in csv.DictReader((folder/"audit.csv").open(encoding="utf-8-sig"))}
    jobs = json.loads((root/"queue.json").read_text())
    complete = 0
    totals, measured, clear = Counter(), Counter(), Counter()
    tones, issues = defaultdict(list), defaultdict(Counter)
    sources = defaultdict(list)
    for key in jobs:
        path = root/key
        walls = json.loads((path/"walls.json").read_text())
        for bid in {w["building"] for w in walls}:
            sources[bid].append(key)
        totals.update(w["building"] for w in walls)
        if not (path/"report.json").is_file():
            continue
        readings = json.loads((path/"report.json").read_text())
        complete += 1
        for w,r in zip(walls, readings, strict=True):
            bid = w["building"]
            measured[bid] += 1
            if r["coverage"] < .7 or "upper_rgb" not in r:
                continue
            clear[bid] += 1
            if w["share"] < .45 and r["pattern"] == "uncertain":
                tones[bid].append(r["upper_rgb"])
            for signal in r["flags"]:
                if signal != "check colour":
                    issues[bid][signal] += 1
    rows = []
    for bid, row in inventory.items():
        score = screen(tones[bid], render.get(str(index[bid]["index"])))
        state = ("no eligible wall" if not totals[bid] else "pending" if measured[bid] < totals[bid]
                 else "low coverage" if not clear[bid] else "sampled")
        if score is not None and score >= 24 and state == "sampled":
            issues[bid]["colour disagreement"] += 1
        rows.append(dict(id=bid, tile=row["tile"], protected=row["protected"], status=state,
                         eligible=totals[bid], processed=measured[bid], usable=clear[bid],
                         colour_difference=score, flags=" | ".join(sorted(issues[bid])),
                         earlier=row["conflicts"], height_m=row["height_m"], kind=row["kind"],
                         roof_parts=row["roof_parts"], patches=" ".join(sources[bid])))
    rows.sort(key=lambda r: (r["protected"]=="True", not r["flags"], -(r["colour_difference"] or 0)))
    tmp = root/"inventory.partial"
    with tmp.open("w", newline="") as f:
        writer = csv.DictWriter(f, fieldnames=list(rows[0]))
        writer.writeheader()
        writer.writerows(rows)
    tmp.replace(root/"inventory.csv")
    tasks = batches(rows)
    tmp = root/"batches.partial"
    tmp.write_text(json.dumps(tasks))
    tmp.replace(root/"batches.json")
    queue = Counter()
    for task in tasks:
        queue[task["task"]+" "+task["family"]] += len(task["ids"])
    summary = dict(queue=queue, patches=complete, total=len(jobs), processed=sum(measured.values()),
                   eligible=sum(totals.values()), usable=sum(clear.values()),
                   buildings=Counter(r["status"] for r in rows),
                   flags=Counter(flag for item in issues.values() for flag in item))
    (root/"summary.json").write_text(json.dumps(summary, indent=2))
    print(summary, flush=True)
    return summary


if __name__ == "__main__":
    import sys
    report(Path(sys.argv[1]))
