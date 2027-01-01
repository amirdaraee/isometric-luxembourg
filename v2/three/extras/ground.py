"""A finished world's own ground: its heights at any place, read from its pages."""
from __future__ import annotations

import json
from functools import lru_cache
from pathlib import Path

import numpy as np

from v2.layers.common import unpack_bin


class Ground:
    def __init__(self, folder):
        self.folder = Path(folder)
        self.H = json.loads((self.folder / "index.json").read_text())["world"]["height"]
        self.page = lru_cache(64)(self._page)
        self.whole = None
        if not self.H.get("page"):
            self.whole = unpack_bin((self.folder / self.H["file"]).read_bytes(), (self.H["height"], self.H["width"]), "<u2")

    def _page(self, i, j):
        H, s = self.H, self.H["page"]
        f = self.folder / "height" / f"1_{i * s}_{j * s}.bin"
        shape = (min(s, H["height"] - j * s), min(s, H["width"] - i * s))
        return unpack_bin(f.read_bytes(), shape, "<u2") if f.exists() and min(shape) > 0 else np.zeros((s, s), "<u2")

    def cells(self, x, y):
        H = self.H
        x, y = np.clip(x, 0, H["width"] - 1), np.clip(y, 0, H["height"] - 1)
        if self.whole is not None:
            return self.whole[y, x].astype(float)
        s, out = H["page"], np.empty(x.shape)
        key = (y // s) * 100_000 + x // s
        order = np.argsort(key, kind="stable")
        for m in np.split(order, np.flatnonzero(np.diff(key[order])) + 1) if len(order) else []:
            k = key[m[0]]
            out[m] = self.page(int(k % 100_000), int(k // 100_000))[y[m] % s, x[m] % s]
        return out

    def at(self, p):
        """The ground's height (m) at places (n, 2), between its cells."""
        p, H = np.asarray(p, float).reshape(-1, 2), self.H
        x, y = (p[:, 0] - H["e0"]) / H["step"] - 0.5, (p[:, 1] - H["n0"]) / H["step"] - 0.5
        i, j = np.floor(x).astype(int), np.floor(y).astype(int)
        u, v = x - i, y - j
        z = (self.cells(i, j) * (1 - u) + self.cells(i + 1, j) * u) * (1 - v) + (self.cells(i, j + 1) * (1 - u) + self.cells(i + 1, j + 1) * u) * v
        return H["lo"] + z * H["unit"]
