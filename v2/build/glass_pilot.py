"""Read-only curtain wall audit on rectified photos, specs/fronts.md."""
from collections import defaultdict
import json
import mmap

import numpy as np
from PIL import Image
from scipy.ndimage import gaussian_filter1d
from shapely.geometry import Polygon

from v2.build.city_inputs import current, read
from v2.config import params
from v2.data.scene.facades import layout


def pitch(rgb, ppm):
    """Metres per vertical mullion if the wall has repeated, cool-toned glazing evidence."""
    h, w = rgb.shape[:2]
    if h < 40*ppm or w < 10*ppm:
        return None
    a = rgb[h//10:8*h//10, w//20:-w//20].astype(float)
    if (a.max(2) > 15).mean() < .9:
        return None
    r, g, b = a.transpose(2, 0, 1)
    if ((b-r > 3) & (g-r > 1)).mean() < .6:
        return None
    grey = a.mean(2)
    high = grey - gaussian_filter1d(grey, ppm*.23, axis=1)
    signal = np.clip(high, -15, 15).mean(0)
    if signal.std() < 1:
        return None
    corr = np.correlate(signal, signal, "full")[len(signal)-1:] / (signal @ signal)
    score, period = max((np.mean([corr[i*j] for j in range(1, 4)]), i)
                        for i in range(round(.9*ppm), round(1.9*ppm)+1))
    return period / ppm if score >= .6 else None


def audit():
    root = current("scene_wall_photos")
    fronts = read(current("scene_fronts")/"fronts.json")["buildings"]
    hits = defaultdict(list)
    for name, d in read(root/"walls.json").items():
        if d["H"] < 40 or d["L"] < 10 or d["open"] <= .7:
            continue
        if fronts.get(d["building"], {}).get("kind") != "modern":
            continue
        with Image.open(root/"walls"/(name+".png")) as photo:
            spacing = pitch(np.asarray(photo.convert("RGB")), d["ppm"])
        if spacing:
            hits[d["building"]].append((name, d, spacing))
    with (current("scene_facades")/"facades.json").open("rb") as f, mmap.mmap(f.fileno(), 0, access=mmap.ACCESS_READ) as data:
        for walls in hits.values():
            for name, d, spacing in walls:
                if not any(other != name and abs(s-spacing) <= .12 for other, _, s in walls):
                    continue
                pos = data.find(d["wall"].encode())
                if pos < 0:
                    continue
                start = data.rfind(b'{"building":', 0, pos)
                if start < 0:
                    continue
                wall, _ = json.JSONDecoder().raw_decode(data[start:start+2000000].decode(errors="ignore"))
                if wall["wall"] != d["wall"] or wall["building"] != d["building"]:
                    continue
                if any(wall.get(k) for k in ("worship", "surveyed", "party", "no_windows")):
                    continue
                poly = Polygon(wall["outline"])
                _, _, trial = layout(poly, wall["length"], wall["height"], params()["facades"],
                                     {"kind": "glazed", "bay_m": spacing})
                def coverage(rectangles):
                    return round(sum((c-a)*(e-b) for a,b,c,e,*_ in rectangles)/poly.area, 3)
                yield dict(photo=name, building=d["building"], spacing=spacing,
                           current=coverage(wall["windows"]), trial=coverage(trial))


if __name__ == "__main__":
    print(json.dumps(list(audit()), indent=2))
