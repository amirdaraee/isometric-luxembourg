"""Find repetitive glazing and differences in facade rhythm, specs/away.md."""

from collections import defaultdict
import json

import numpy as np
from PIL import Image

from v2.build.building_review import DEST, items
from v2.build.wall_match import matches
from v2.build.city_inputs import current, read


def rhythm(grey, axis, low, high, ppm):
    line = np.minimum(np.abs(np.diff(grey, axis=axis)), 40).mean(1 - axis)
    if len(line) < low * ppm * 4 or line.std() < 0.65:
        return None
    line -= line.mean()
    # Power of each component relative to total non-constant signal energy.
    fft = np.fft.rfft(line, n=len(line) * 4)
    freq = np.fft.rfftfreq(len(line) * 4) * ppm
    strength = 2 * abs(fft) ** 2 / (len(line) * (line @ line))
    inside = (freq >= 1 / high) & (freq <= 1 / low) & (freq * len(line) / ppm >= 4)
    if not inside.any():
        return None
    i = np.argmax(strength * inside)
    if strength[i] < 0.14:
        return None
    return round(float(1 / freq[i]), 3)


def scan():
    folder = current("scene_wall_photos")
    readings = []
    count = defaultdict(int)
    for name, w in read(folder / "walls.json").items():
        if w["open"] < 0.7 or w["L"] < 6 or w["H"] < 6:
            continue
        with Image.open(folder / "walls" / (name + ".png")) as photo:
            a = np.array(photo.convert("RGB"), np.float32)
        h, b = a.shape[:2]
        a = a[h // 10 : 9 * h // 10, b // 16 : -b // 16]
        if (a.max(2) > 15).mean() < 0.9:
            continue
        r, g, blue = a.transpose(2, 0, 1)
        if ((g > r * 1.03) & (g > blue * 1.12)).mean() > 0.2:
            continue
        grey = a.mean(2)
        count[w["building"]] += 1
        vertical = rhythm(grey, 1, 0.9, 3.8, w["ppm"])
        horizontal = rhythm(grey, 0, 2.7, 4.6, w["ppm"])
        if vertical or horizontal:
            cool = float(((blue > r + 3) & (g > r + 1)).mean())
            readings.append((w, (name, vertical, horizontal, cool)))
    hits = defaultdict(list)
    facades = items(current("scene_facades") / "facades.json", "walls.item")
    for w, reading in matches(readings, facades):
        if w.get("party") or w.get("worship") or w.get("surveyed"):
            continue
        name, pitch, floor, cool = reading
        area = sum((x[2] - x[0]) * (x[3] - x[1]) for x in w["windows"])
        share = area / max(1, w["length"] * w["height"])
        issue = None
        if pitch and floor and pitch <= 1.8 and cool > 0.6 and w["height"] >= 15 and share < 0.42:
            issue = "Possible curtain wall"
        elif floor and pitch and not w["windows"] and w["height"] >= 12:
            issue = "Pattern on blank wall"
        elif pitch and floor and w.get("floor_m") and abs(floor - w["floor_m"]) > 0.55:
            issue = "Floor spacing conflict"
        hits[w["building"]].append(dict(photo=name, pitch=pitch, floor=floor, share=round(share, 3), issue=issue))
    result = {k: dict(measured=v, walls=hits[k]) for k, v in count.items()}
    (DEST / "wall-evidence.json").write_text(json.dumps(result))
    print(sum(count.values()), len(result), len(readings), sum(bool(w["issue"]) for h in hits.values() for w in h))


if __name__ == "__main__":
    scan()
