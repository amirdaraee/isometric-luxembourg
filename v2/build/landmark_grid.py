"""Measure repeated bands and frames in private OBJ wall surveys, specs/away.md."""
import json
from pathlib import Path

import numpy as np
from PIL import Image
from scipy.ndimage import gaussian_filter1d
from scipy.signal import find_peaks



def spacing(grey, valid, axis, low, high, ppm):
    """Measure repeat distances of bright strips along one axis, rejecting gaps."""
    count = valid.sum(axis=axis)
    line = np.where(valid, grey, 0).sum(axis=axis) / np.maximum(count, 1)
    keep = count >= .65 * grey.shape[axis]
    if keep.sum() < 4 * low * ppm:
        return None
    x = np.arange(len(line))
    smooth = gaussian_filter1d(np.interp(x, x[keep], line[keep]), .09 * ppm)
    peaks, props = find_peaks(smooth, prominence=12, distance=.84 * low * ppm, width=1)
    valid_runs = np.diff(np.r_[0, (~keep).astype(int)].cumsum()[peaks])
    steps = np.diff(peaks) / ppm
    ok = (steps >= low) & (steps <= high) & (valid_runs == 0) & keep[peaks[1:]] & keep[peaks[:-1]]
    if ok.sum() < 3:
        return None
    period = np.median(steps[ok])
    agree = ok & (abs(steps - period) < .13 * period)
    if agree.sum() < max(3, .7 * len(steps)):
        return None
    ix = np.flatnonzero(agree) + 1
    return dict(period=round(float(steps[agree].mean()), 3), repeats=len(ix),
                fraction=round(float(np.median(props["widths"][ix]) / (period * ppm)), 3),
                contrast=round(float(np.median(props["prominences"][ix])), 1))


def measure(rgb, ppm=16):
    grey = rgb.mean(axis=2)
    valid = rgb.max(axis=2) > 15
    result = dict(coverage=round(float(valid.mean()), 3), pattern="uncertain")
    if valid.mean() < .6:
        return result
    row = spacing(grey, valid, 1, 2.5, 5, ppm)
    col = spacing(grey, valid, 0, .8, 4, ppm)
    result.update(rows=row, columns=col)
    if row and row["fraction"] >= .36 and (not col or col["contrast"] < .5 * row["contrast"]):
        result["pattern"] = "horizontal bands"
    elif row and col and row["fraction"] < .36 and col["fraction"] < .36:
        result["pattern"] = "framed grid"
    return result


def survey(root):
    results = {}
    for done in sorted(Path(root).glob("*/done")):
        folder = done.parent
        walls = json.loads((folder/"walls.json").read_text())
        rows = []
        for i, wall in enumerate(walls):
            if wall["building"] != folder.name:
                raise ValueError("Wrong building survey")
            with Image.open(folder/f"wall{i}.png") as im:
                data = measure(np.asarray(im.convert("RGB")))
            rows.append(dict(wall=wall["wall"], photo=i, base=wall["base"], **data))
        results[folder.name] = rows
    return results


if __name__ == "__main__":
    from v2.build.building_review import DEST
    from collections import Counter
    results = survey(DEST.parent/"landmark-surveys")
    (DEST/"landmark-grid.json").write_text(json.dumps(results, indent=2))
    print(len(results), Counter(w["pattern"] for group in results.values() for w in group))
