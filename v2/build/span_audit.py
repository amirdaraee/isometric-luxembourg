"""Find solid building walls along elevated pedestrian spans. See specs/away.md."""
import json
from pathlib import Path
import sys

import numpy as np
from shapely import LineString, STRtree

from v2.build.building_review import items


def elevated(edges):
    paths = [e for e in edges if e["mode"] == "path" and e["structure"] == "bridge"
             and len(e["en"]) > 1 and max(np.subtract(e["z"], e["ground"])) >= 3]
    return paths, STRtree([LineString(e["en"]) for e in paths])


def spans(building, paths, tree):
    """Sample long walls against the measured horizontal path and solved walk level."""
    for wall in building["walls"]:
        ring = np.asarray(wall["ring"])
        if np.ptp(ring[:, 2]) < 5:
            continue
        a = ring[0, :2]
        b = ring[np.argmax(np.linalg.norm(ring[:, :2] - a, axis=1)), :2]
        line = LineString([a, b])
        if line.length < 10:
            continue
        near = tree.query(line, predicate="dwithin", distance=4)
        if not len(near):
            continue
        axis = (b-a)/line.length
        x = np.arange(.5, line.length, 1)
        z = np.full(len(x), np.nan)
        ways = set()
        for i in sorted(near):
            path = paths[i]
            en = np.asarray(path["en"]) - a
            u, v = en @ axis, en @ np.array([-axis[1], axis[0]])
            for j in range(len(en)-1):
                du = u[j+1]-u[j]
                if abs(du) < .1 or abs(v[j+1]-v[j]) > abs(du)*.15:
                    continue
                t = (x-u[j])/du
                level = path["z"][j] + t*(path["z"][j+1]-path["z"][j])
                ground = path["ground"][j] + t*(path["ground"][j+1]-path["ground"][j])
                side = np.abs(v[j] + t*(v[j+1]-v[j]))
                top = ring[:, 2].max() - level
                valid = ((t >= 0) & (t <= 1) & (side < 4) & (level-ground > 3) &
                         (level-ring[:, 2].min() > 3) & (top > 1.8) & (top < 7))
                if valid.any():
                    z[valid] = level[valid]
                    ways.add(path["id"])
        if np.isfinite(z).mean() >= .65 and np.nanmax(z)-np.nanmin(z) < 1:
            yield dict(building=building["id"], wall=wall["id"], a=a.tolist(), b=b.tolist(),
                       span_m=round(line.length, 2), level_m=round(float(np.nanmedian(z)), 2),
                       overlap=round(float(np.isfinite(z).mean()), 3), paths=sorted(ways))


def run(buildings, graph):
    paths, tree = elevated(json.loads(Path(graph).read_bytes())["edges"])
    count = 0
    flags = []
    for building in items(Path(buildings), "buildings.item"):
        count += 1
        flags.extend(spans(building, paths, tree))
    return dict(checked=count, flagged=flags)


if __name__ == "__main__":
    print(json.dumps(run(*sys.argv[1:])))
