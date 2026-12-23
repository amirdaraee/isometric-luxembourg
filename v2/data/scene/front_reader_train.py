"""Teaches front_reader.py's network on the surveyed fronts. Run by hand, in an environment with torch, numpy and scipy:

    python v2/data/scene/front_reader_train.py <data.npz> <fold 0-2> <out folder>

data.npz (front_reader_data.py): x<i> the photo, y<i> its openings numbered from 1 (0 wall), o<i> 1 where the wall is
seen, fold<i>. The network never sees the buildings of its fold: what it reads there is its score. Writes
net<fold>.npz (weights) and held<fold>.npz (its chances on the held-out fronts).
"""
import sys
import time

import numpy as np
import torch
import torch.nn as nn
import torch.nn.functional as F
from scipy import ndimage as nd

N, STEPS, BATCH, CH = 192, 900, 12, 20


def block(a, b):
    return nn.Sequential(nn.Conv2d(a, b, 3, padding=1, bias=False), nn.BatchNorm2d(b), nn.ReLU(),
                         nn.Conv2d(b, b, 3, padding=1, bias=False), nn.BatchNorm2d(b), nn.ReLU())


class Net(nn.Module):
    def __init__(s, c=CH):
        super().__init__()
        s.d = nn.ModuleList([block(3, c), block(c, 2 * c), block(2 * c, 4 * c), block(4 * c, 6 * c)])
        s.m = block(6 * c, 6 * c)
        s.u = nn.ModuleList([block(12 * c, 4 * c), block(8 * c, 2 * c), block(4 * c, c), block(2 * c, c)])
        s.o = nn.Conv2d(c, 2, 1)

    def forward(s, x):
        kept = []
        for d in s.d:
            x = d(x)
            kept.append(x)
            x = F.max_pool2d(x, 2)
        x = s.m(x)
        for u in s.u:
            x = u(torch.cat([F.interpolate(x, scale_factor=2), kept.pop()], 1))
        return s.o(x)


def targets(y):
    """(opening, core, weight): the core is the opening less 2 px all round; the gap between two openings counts more."""
    core = np.zeros(y.shape, bool)
    for k, s in enumerate(nd.find_objects(y), 1):
        if s is not None:
            core[s[0].start + 2:s[0].stop - 2, s[1].start + 2:s[1].stop - 2] = True
    near = nd.grey_dilation(y, (3, 13)) != -nd.grey_dilation(-np.where(y, y, 9999), (3, 13))
    return y > 0, core, 1 + 3 * (near & (nd.grey_dilation(y, (3, 13)) > 0) & ~core)


def main(data, fold, out):
    D = np.load(data)
    n = sum(k[0] == "x" for k in D.files)
    X, O = [D[f"x{i}"] for i in range(n)], [D[f"o{i}"] for i in range(n)]
    T = [targets(D[f"y{i}"].astype(int)) for i in range(n)]
    teach = [i for i in range(n) if int(D[f"fold{i}"]) != fold]
    rng = np.random.default_rng(fold)
    torch.manual_seed(fold)
    dev = "cuda" if torch.cuda.is_available() else "mps" if torch.backends.mps.is_available() else "cpu"

    def crop(i):
        x, (y, c, w), o = X[i], T[i], O[i]
        zv, zu = np.array([1, rng.uniform(0.85, 1.18)]) * rng.uniform(0.75, 1.35)
        h, wd = y.shape
        a = rng.integers(-N // 4, max(h - 3 * N // 4, 1))
        b = rng.integers(-N // 4, max(wd - 3 * N // 4, 1))
        r, q = (np.arange(N) / zv + a).astype(int), (np.arange(N) / zu + b).astype(int)
        if rng.random() < 0.5:
            q = q[::-1]
        ok = ((r >= 0) & (r < h))[:, None] & ((q >= 0) & (q < wd))[None]
        g = np.ix_(np.clip(r, 0, h - 1), np.clip(q, 0, wd - 1))
        xx = x[g] * rng.uniform(0.7, 1.3) + rng.uniform(-0.12, 0.12) + rng.normal(0, 0.06, (1, 1, 3))
        if rng.random() < 0.3:
            xx = nd.gaussian_filter(xx, (0.8, 0.8, 0))
        return np.where(ok[..., None], xx, 0).transpose(2, 0, 1), np.stack((y[g], c[g])) & ok, w[g] * o[g] * ok

    p = np.sqrt([X[i].shape[0] * X[i].shape[1] for i in teach])
    net = Net().to(dev)
    opt = torch.optim.AdamW(net.parameters(), 2e-3, weight_decay=1e-2)
    rate = torch.optim.lr_scheduler.OneCycleLR(opt, 2e-3, total_steps=STEPS)
    t0 = time.time()
    for step in range(STEPS):
        b = [crop(i) for i in rng.choice(teach, BATCH, p=p / p.sum())]
        x, y, w = (torch.tensor(np.stack([c[j] for c in b]), dtype=torch.float32, device=dev) for j in range(3))
        w = w[:, None]
        z = net(x)
        s = torch.sigmoid(z)
        bce = (F.binary_cross_entropy_with_logits(z, y, reduction="none") * w).sum() / w.sum().clamp(1)
        seen = (w > 0).float()
        dice = 1 - (2 * (s * y * seen).sum() + 1) / ((s * seen).sum() + (y * seen).sum() + 1)
        opt.zero_grad()
        (bce + dice).backward()
        opt.step()
        rate.step()
        if step % 150 == 149:
            print(f"fold {fold} step {step + 1} loss {float((bce + dice).detach()):.3f} {time.time() - t0:.0f}s", flush=True)
    net.eval()
    held = {}
    for i in range(n):
        if i in teach:
            continue
        h, w = O[i].shape
        q = np.zeros((3, -(-h // 16) * 16, -(-w // 16) * 16), np.float32)
        q[:, :h, :w] = X[i].transpose(2, 0, 1)
        with torch.no_grad():
            q = torch.tensor(q, device=dev)[None]
            z = (torch.sigmoid(net(q)) + torch.sigmoid(net(q.flip(3))).flip(3)) / 2
        held[str(i)] = z[0, :, :h, :w].cpu().numpy().astype(np.float16)
    np.savez_compressed(f"{out}/held{fold}.npz", **held)
    np.savez_compressed(f"{out}/net{fold}.npz", **{k: v.cpu().numpy().astype(np.float32) for k, v in net.state_dict().items() if "num_batches" not in k})


if __name__ == "__main__":
    main(sys.argv[1], int(sys.argv[2]), sys.argv[3])
