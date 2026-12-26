"""Scene: reading a front's windows off its straightened photo (spec: v2/docs/specs/front-reader.md).

A network taught on the fronts surveyed by hand (fronts_drawn.json; front_reader_net.py, in an environment of its own)
gives each pixel the chance of lying in an opening and in an opening's core (the opening less CORE m all round, so that
two windows side by side stay two). Here those chances become openings, metres in the wall's frame, and how sure the
reading is (0 to 1). The least sureness that is used is in the network's card (v2/data/structures/openings_reader.json),
set on buildings it was not taught.
"""
from __future__ import annotations

import json
import os
import subprocess
from pathlib import Path

import numpy as np
from scipy import ndimage as nd

from v2.config import V2

PPM, CORE = 16, 0.125
WEIGHTS = V2 / "data" / "structures" / "openings_reader.npz"
CARD = V2 / "data" / "structures" / "openings_reader.json"


def normal(img, mask):
    """The photo with its own darkest and lightest at 0 and 1, so that sun and shade read alike."""
    x = img.astype(np.float32)
    g = x[mask > 0] if (mask > 0).sum() > 50 else x.reshape(-1, 3)
    lo, hi = np.percentile(g, [2, 98], axis=0)
    return np.where(mask[..., None] > 0, np.clip((x - lo) / np.maximum(hi - lo, 25), -0.3, 1.3), 0).astype(np.float32)


def leaves(img):
    """Where a tree stands before the wall: green, over more than a window's size."""
    x = nd.uniform_filter(img.astype(np.float32), (7, 7, 0))
    g = (x[..., 1] > x[..., 0] * 1.03) & (x[..., 1] > x[..., 2] * 1.12)
    return nd.binary_opening(g, iterations=4)


def torch_python():
    """The interpreter that has torch and transformers: $V2_TORCH_PYTHON, or a whole environment in uv's cache (uv can
    no longer put one together offline). Raises when there is none: a build must not go on without its reader."""
    own = os.environ.get("V2_TORCH_PYTHON")
    cache = Path(os.environ.get("UV_CACHE_DIR", Path.home() / ".cache/uv")) / "archive-v0"
    for py in [Path(own)] if own else sorted(cache.glob("*/bin/python")):
        r = subprocess.run([str(py), "-I", "-c", "import torch, transformers"], capture_output=True, env=dict(os.environ, PYTHONDONTWRITEBYTECODE="1"))
        if r.returncode == 0:
            return str(py)
    raise RuntimeError("the front reader needs a Python with torch and transformers: set V2_TORCH_PYTHON to one")


def card():
    return json.loads(CARD.read_text())


def boxes(p, ppm=PPM):
    """The openings in a (2, H, W) of chances: [[u0, v0, u1, v1, sureness]], metres, v up from the photo's foot."""
    H = p.shape[1]
    on = nd.binary_closing(np.pad(p[1] > 0.5, 8), np.ones((5, 1)))[8:-8, 8:-8]      # a glazing bar does not part a window
    lab, _ = nd.label(on)
    out, c = [], CORE
    for k, s in enumerate(nd.find_objects(lab), 1):
        m = lab[s] == k
        h, w = m.shape
        if h < 0.3 * ppm or w < 0.12 * ppm or m.sum() < 0.05 * ppm * ppm:
            continue
        r = [s[1].start / ppm - c, (H - s[0].stop) / ppm - c, s[1].stop / ppm + c, (H - s[0].start) / ppm + c]
        full = m.mean()                                  # an opening is a rectangle: a ragged one is a guess
        out.append([*map(float, r), float(p[1][s][m].mean() * min(1, full / 0.85))])
    return in_rows([b for b in out if (b[2] - b[0]) * (b[3] - b[1]) >= 0.5])


def in_rows(found):
    """A front's openings stand in rows: a row of three or more has one sill and one head, one as wide as two to four of
    its row is that many run together, and a lone one in no row and no column is kept only when it is clear."""
    if len(found) < 3:
        return found
    out = []
    for x in found:
        mid, c, w = (x[1] + x[3]) / 2, (x[0] + x[2]) / 2, x[2] - x[0]
        row = [y for y in found if abs((y[1] + y[3]) / 2 - mid) < 0.5]
        if len(row) == 1 and x[4] < 0.8 and not any(y is not x and abs((y[0] + y[2]) / 2 - c) < 0.35 for y in found):
            continue
        if len(row) >= 3:
            lo, hi, usual = (float(np.median(v)) for v in ([y[1] for y in row], [y[3] for y in row], [y[2] - y[0] for y in row]))
            n = int(round(w / usual))
            if w > 1.75 * usual and n <= 4 and w < 3.2:
                out += [[x[0] + w * j / n, lo, x[0] + w * (j + 1) / n, hi, x[4] * 0.9] for j in range(n)]
                continue
            if abs(x[1] - lo) < 0.6 and abs(x[3] - hi) < 0.6:
                x = [x[0], lo, x[2], hi, x[4]]
        out.append(x)
    return out


def sureness(p, found):
    """How sure a whole front's reading is: clear edges and clean rectangles; 0 where nothing was found."""
    if not found:
        return 0.0
    on, maybe = p[0] > 0.5, p[0] > 0.15
    clear = float((p[0] * on).sum() / max((p[0] * maybe).sum(), 1e-6))
    return clear * float(np.mean([b[4] for b in found]))


def iou(a, b):
    i = max(0, min(a[2], b[2]) - max(a[0], b[0])) * max(0, min(a[3], b[3]) - max(a[1], b[1]))
    return i / ((a[2] - a[0]) * (a[3] - a[1]) + (b[2] - b[0]) * (b[3] - b[1]) - i)


def score(truth, found, least=0.4):
    """(found rightly, in truth, found wrongly). truth: [(box, a glazed strip or not)]; a strip read pane by pane is
    read, when the panes cover 60 % of its length."""
    left, ok = list(found), 0
    for t, strip in sorted(truth, key=lambda t: t[1]):
        best = max(left, key=lambda b: iou(t, b), default=None)
        if best is not None and iou(t, best) >= least:
            left.remove(best)
            ok += 1
        elif strip:
            inside = [b for b in left if t[1] - 0.4 < (b[1] + b[3]) / 2 < t[3] + 0.4 and t[0] - 0.3 < (b[0] + b[2]) / 2 < t[2] + 0.3]
            if sum(b[2] - b[0] for b in inside) >= 0.6 * (t[2] - t[0]):
                ok += 1
                left = [b for b in left if b not in inside]
    return ok, len(truth), len(left)
