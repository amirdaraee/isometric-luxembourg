"""The windows and doors on straightened wall photos, by OWLv2 (wallphotos.py rule 3).

Runs in its own environment, because it needs torch and transformers (the model is google/owlv2-base-patch16-ensemble
from the local Hugging Face cache; nothing is downloaded and nothing is paid for):

    uv run --offline --no-project --with torch --with transformers --with pillow --with numpy \\
        python -I v2/data/scene/wall_detect.py detect.json

detect.json: {"folder", "names": [image names without .png], "queries": [...], "threshold", "min_side_px", "out",
"vectors"}.
A wall is cut into square crops as high as the wall (min_side_px at least), half a crop apart, each enlarged to the
model's 960 px: a window of 1.2 m is then 40 px or more. A box counts under the query it scores highest as; boxes
that are most of a crop are left out; of two boxes that overlap by 40% of the smaller, the better one stays.
out: {"boxes": {name: [[x0, y0, x1, y1, score, query index]]} in the image's pixels, "seconds", "device"}.

vectors (an .npz; reader.py reads it): what the model's vision tower holds of each wall, from the same pass. Per crop,
its patch tokens after the tower's last norm, averaged over the patches that lie on the wall (the photo is black
outside it); per wall, the crops' means weighted by their share of wall. names (n), patch (n, 768), float16.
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
    S = 960
    mean = torch.tensor([0.48145466, 0.4578275, 0.40821073], device=dev).view(1, 3, 1, 1)
    std = torch.tensor([0.26862954, 0.26130258, 0.27577711], device=dev).view(1, 3, 1, 1)
    text = proc.tokenizer(spec["queries"], padding="max_length", return_tensors="pt").to(dev)
    thr = spec["threshold"]
    t0 = time.time()
    found, n_crops, vec = {}, 0, {}
    tower, G = model.owlv2.vision_model, S // 16

    def crops():                                 # (name, x0, side, H, pixels), one wall at a time
        for nm in spec["names"]:
            im = Image.open(f"{spec['folder']}/{nm}.png").convert("RGB")
            W, H = im.size
            side = min(max(H, spec["min_side_px"]), max(W, H))
            xs = [0] if W <= side else list(range(0, W - side, side // 2)) + [W - side]
            for x0 in xs:
                c = Image.new("RGB", (side, side), (0, 0, 0))
                c.paste(im.crop((x0, 0, min(W, x0 + side), min(H, side))), (0, 0))
                yield nm, x0, side, H, np.asarray(c.resize((S, S), Image.BICUBIC))

    def run(part):
        pv = (torch.from_numpy(np.stack([c[4] for c in part])).to(dev).permute(0, 3, 1, 2).float() / 255 - mean) / std
        with torch.no_grad():
            o = model(input_ids=text["input_ids"].repeat(len(part), 1),
                      attention_mask=text["attention_mask"].repeat(len(part), 1), pixel_values=pv)
            tok = tower.post_layernorm(o.vision_model_output.last_hidden_state)[:, 1:].float().cpu().numpy()
        sig = o.logits.sigmoid().cpu().numpy()
        box = o.pred_boxes.cpu().numpy()
        for (nm, _, _, _, px), t in zip(part, tok):
            on = px.reshape(G, 16, G, 16, 3).max((1, 3, 4)).reshape(-1) > 8
            if on.sum() >= 20:
                v = vec.setdefault(nm, [np.zeros(t.shape[1]), 0])
                v[0] += t[on].sum(0)
                v[1] += int(on.sum())
        for (nm, x0, side, H, _), sg, bx in zip(part, sig, box):
            bx = bx * side
            for k in np.nonzero(sg.max(-1) > thr)[0]:
                w, h = bx[k, 2], bx[k, 3]
                if w > 0.6 * side or h > 0.6 * H:
                    continue
                found.setdefault(nm, []).append([float(x0 + bx[k, 0] - w / 2), float(bx[k, 1] - h / 2), float(x0 + bx[k, 0] + w / 2),
                                                 float(bx[k, 1] + h / 2), float(sg[k].max()), int(sg[k].argmax())])

    part = []
    for c in crops():
        part.append(c)
        n_crops += 1
        if len(part) == 4:
            run(part)
            part = []
            if n_crops % 400 == 0:
                print(f"{n_crops} crops, {time.time() - t0:.0f} s", flush=True)
    if part:
        run(part)
    out = {}
    for nm, boxes in found.items():
        boxes.sort(key=lambda b: -b[4])
        keep = []
        for b in boxes:
            for k in keep:
                ix = max(0.0, min(b[2], k[2]) - max(b[0], k[0]))
                iy = max(0.0, min(b[3], k[3]) - max(b[1], k[1]))
                if ix * iy > 0.4 * min((b[2] - b[0]) * (b[3] - b[1]), (k[2] - k[0]) * (k[3] - k[1])):
                    break
            else:
                keep.append(b)
        out[nm] = [[round(x, 1) for x in b[:4]] + [round(b[4], 3), b[5]] for b in keep]
    json.dump({"boxes": out, "seconds": round(time.time() - t0, 1), "device": dev, "model": name}, open(spec["out"], "w"))
    if spec.get("vectors"):
        keep = [nm for nm in spec["names"] if nm in vec]
        np.savez_compressed(spec["vectors"], names=np.array(keep),
                            patch=np.stack([vec[k][0] / vec[k][1] for k in keep]).astype(np.float16) if keep else np.zeros((0, 768), np.float16))
    print(f"{len(spec['names'])} walls, {n_crops} crops, {sum(len(v) for v in out.values())} boxes in {time.time() - t0:.0f} s on {dev}")


if __name__ == "__main__":
    main(sys.argv[1])
