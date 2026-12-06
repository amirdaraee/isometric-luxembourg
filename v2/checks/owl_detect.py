"""The vehicle detector of brief 9 (v1's OWLv2 check, pipeline/repair/find_vehicles.py), run on tiles.

Runs in its own environment, because it needs torch and transformers (the model is google/owlv2-base-patch16-ensemble
from the local Hugging Face cache; nothing is downloaded and nothing is paid for):

    uv run --offline --no-project --with torch --with transformers --with pillow --with numpy \\
        python -I v2/checks/owl_detect.py jobs.json

jobs.json: {"jobs": [{"layer", "path", "tile", "under" (optional)}], "queries": [...], "queries_water": [...], "threshold": 0.1,
"box_m": [3, 14], "mpp": 0.125, "out": "owl.json"}. As in v1, each tile (512 px = 64 m) is cut into overlapping
256 px crops enlarged to the model's 960 px (a car is then about 130 px), and a detection counts when its box is
3-14 m long. The water layer is also asked for boats.

A job may name a tile to lay "under" the layer's own. The water layer is looked at in its bed, over the ground layer:
its outline is the land's (a bank in front of the water cuts a gap in it), not a drawn thing's, and on black a gap
reads as a dark thing on the water (26 Nov 2026: the end of a 3 m bank scored 0.108 as "a boat"; over the ground,
under 0.03). The layer's own pixels are not changed, so anything painted in it is seen as before.

v1 cut 0.25 m art into 256 px crops so a painted car was about 55 px at the model's 960 px; at v2's 0.125 m a whole
512 px tile is the same scale (a car about 66 px), so each tile is one crop.

"queries_not" (optional) names things that are not vehicles and that a box may be instead. The model scores every box
against every query, and a box is the thing it scores highest as: a box counts as a vehicle when a vehicle query is its
best one. 6 Dec 2026: with pale sky glass, a round stair turret on a roof (two windows on its flat face) scored 0.117
as "a bus" and 0.122 as "a dormer". Control, on two 2048 px aerial frames of v1 with real cars (182 vehicle boxes of
0.1 or more): "a dormer" and "a turret on a roof" are the best label of 2 of them, both scoring under 0.17 as a vehicle;
"a house" or "a building" would take 5, so they are not asked. The boxes set aside are written out ("aside").
"""
import json
import sys
import time

import numpy as np
import torch
from PIL import Image
from transformers import Owlv2ForObjectDetection, Owlv2Processor


def main(path):
    spec = json.load(open(path))
    dev = "mps" if torch.backends.mps.is_available() else "cpu"
    name = "google/owlv2-base-patch16-ensemble"
    proc = Owlv2Processor.from_pretrained(name, local_files_only=True)
    model = Owlv2ForObjectDetection.from_pretrained(name, local_files_only=True).to(dev).eval()
    S, crop, overlap = 960, 512, 0
    mean = torch.tensor([0.48145466, 0.4578275, 0.40821073], device=dev).view(1, 3, 1, 1)
    std = torch.tensor([0.26862954, 0.26130258, 0.27577711], device=dev).view(1, 3, 1, 1)
    texts = {}
    nots = spec.get("queries_not", [])
    for key, qs in (("land", spec["queries"]), ("water", spec["queries"] + spec["queries_water"])):
        texts[key] = (qs, proc.tokenizer(qs + nots, padding="max_length", return_tensors="pt").to(dev))
    t0 = time.time()
    dets, aside, images, maxs = [], [], 0, 0.0
    lo_m, hi_m = spec["box_m"]
    for job in spec["jobs"]:
        im = np.asarray(Image.open(job["path"]).convert("RGB"))
        own = im.sum(-1) > 0                     # the layer's own pixels (a tile is black where the layer is not)
        if job.get("under"):
            im = np.where(own[..., None], im, np.asarray(Image.open(job["under"]).convert("RGB")))
        H, W = im.shape[:2]
        crops = []
        for y0 in range(0, H, crop - overlap):
            for x0 in range(0, W, crop - overlap):
                c = im[y0:y0 + crop, x0:x0 + crop]
                if own[y0:y0 + crop, x0:x0 + crop].sum() < 0.1 * crop * crop:
                    continue                     # nothing of the layer there
                if c.shape[0] < crop or c.shape[1] < crop:
                    c = np.pad(c, ((0, crop - c.shape[0]), (0, crop - c.shape[1]), (0, 0)))
                crops.append((x0, y0, c))
        if not crops:
            continue
        qs, text = texts["water" if job["layer"] == "water" else "land"]
        sc = S / crop
        for i in range(0, len(crops), 8):
            part = crops[i:i + 8]
            px = np.stack([np.asarray(Image.fromarray(c).resize((S, S), Image.BICUBIC)) for _, _, c in part])
            pv = (torch.from_numpy(px).to(dev).permute(0, 3, 1, 2).float() / 255 - mean) / std
            with torch.no_grad():
                o = model(input_ids=text["input_ids"].repeat(len(part), 1),
                          attention_mask=text["attention_mask"].repeat(len(part), 1), pixel_values=pv)
            sig = o.logits.sigmoid().cpu().numpy()               # crops x boxes x queries
            veh, part_ = sig[..., :len(qs)], sig[..., len(qs):]
            maxs = max(maxs, float(veh.max()))
            cxcywh = o.pred_boxes.cpu().numpy() * S              # as the processor's own post-processing, for a square image
            for (x0, y0, _), v, n, bx in zip(part, veh, part_, cxcywh):
                for k in np.nonzero(v.max(-1) > spec["threshold"])[0]:
                    w, h = bx[k, 2] / sc, bx[k, 3] / sc
                    if not (lo_m <= max(w, h) * spec["mpp"] <= hi_m):
                        continue
                    d = {"layer": job["layer"], "tile": job["tile"], "x": round(float(x0 + bx[k, 0] / sc - w / 2), 1),
                         "y": round(float(y0 + bx[k, 1] / sc - h / 2), 1), "w": round(float(w), 1), "h": round(float(h), 1),
                         "score": round(float(v[k].max()), 3), "query": qs[int(v[k].argmax())]}
                    if nots and n[k].max() > v[k].max():         # it is a building part first
                        aside.append(dict(d, rather=nots[int(n[k].argmax())], rather_score=round(float(n[k].max()), 3)))
                    else:
                        dets.append(d)
        images += 1
    json.dump({"model": name, "device": dev, "images": images, "seconds": time.time() - t0, "detections": dets,
               "aside": aside, "max_score": round(maxs, 4)}, open(spec["out"], "w"))


if __name__ == "__main__":
    main(sys.argv[1])
