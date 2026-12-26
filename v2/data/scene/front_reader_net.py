"""The front reader's network, in an environment of its own with torch, transformers and numpy (and scipy to teach)
(spec: v2/docs/specs/front-reader.md; front_reader.torch_python finds it). Nothing is downloaded.

    python -I front_reader_net.py features <data.npz> <feats.npz>              what the vision tower sees of the lessons
    python -I front_reader_net.py teach <data.npz> <feats.npz> <fold> <folder>  net<fold>.npz, held<fold>.npz
    python -I front_reader_net.py read <weights.npz> <folder>                  in_*.npz (photos) to out_*.npz (chances)

The tower is OWLv2's (google/owlv2-base-patch16-ensemble, from the local cache), as it comes; its view of a wall, from
two depths, is laid on the wall in cells of CELL m and brought down to 64 numbers a cell. A U-Net taught on the surveyed
fronts reads the photo and those together. The network never sees the buildings of its fold: what it reads there is
its score.
"""
import sys
import time
from pathlib import Path

import numpy as np
import torch
import torch.nn as nn
import torch.nn.functional as F

try:
    from scipy import ndimage as nd                      # teaching only
except ImportError:
    nd = None

N, STEPS, BATCH, CH = 192, 900, 12, 20
PPM, SIDE, CELL, KEEP = 16, 176, 0.2, 64                 # SIDE: a crop of 11 m, seen at 960 px


def device():
    return "cuda" if torch.cuda.is_available() else "mps" if torch.backends.mps.is_available() else "cpu"


class Tower:
    def __init__(s):
        from transformers import Owlv2ForObjectDetection
        s.dev = device()
        s.net = Owlv2ForObjectDetection.from_pretrained("google/owlv2-base-patch16-ensemble", local_files_only=True).owlv2.vision_model
        s.half = torch.float32 if s.dev == "cpu" else torch.float16
        s.net = s.net.to(s.dev, s.half).eval()
        s.net.encoder.layers = s.net.encoder.layers[:11]                      # what lies deeper is not used
        s.mean = torch.tensor([0.4815, 0.4578, 0.4082], device=s.dev).view(1, 3, 1, 1)
        s.std = torch.tensor([0.2686, 0.2613, 0.2758], device=s.dev).view(1, 3, 1, 1)

    def __call__(s, x):
        """x: a photo as front_reader.normal gives it. (rows, columns, 1536)"""
        x = np.clip(x, 0, 1)
        h, w = x.shape[:2]
        gh, gw = int(np.ceil(h / PPM / CELL)), int(np.ceil(w / PPM / CELL))
        acc, cnt = np.zeros((gh, gw, 1536), np.float32), np.zeros((gh, gw, 1), np.float32)

        def starts(n):
            return [0] if n <= SIDE else [int(round(a)) for a in np.linspace(0, n - SIDE, int(np.ceil((n - SIDE) / (SIDE * 0.6))) + 1)]
        at = [(a, b) for a in starts(h) for b in starts(w)]
        for g in range(0, len(at), 4):
            c = np.zeros((len(at[g:g + 4]), SIDE, SIDE, 3), np.float32)
            for n, (a, b) in enumerate(at[g:g + 4]):
                q = x[a:a + SIDE, b:b + SIDE]
                c[n, :q.shape[0], :q.shape[1]] = q
            t = F.interpolate(torch.tensor(c, device=s.dev).permute(0, 3, 1, 2), size=(960, 960), mode="bicubic").clamp(0, 1)
            with torch.no_grad():
                hs = s.net(pixel_values=((t - s.mean) / s.std).to(s.half), output_hidden_states=True).hidden_states
                f = torch.cat([F.layer_norm(hs[k][:, 1:].float(), (768,)) for k in (6, 11)], 2).reshape(-1, 60, 60, 1536).cpu().numpy()
            for n, (a, b) in enumerate(at[g:g + 4]):
                yy, xx = (np.arange(gh) + 0.5) * CELL * PPM - a, (np.arange(gw) + 0.5) * CELL * PPM - b
                i, j = np.flatnonzero((yy >= 0) & (yy < SIDE)), np.flatnonzero((xx >= 0) & (xx < SIDE))
                acc[np.ix_(i, j)] += f[n][np.ix_((yy[i] / SIDE * 60).astype(int), (xx[j] / SIDE * 60).astype(int))]
                cnt[np.ix_(i, j)] += 1
        return acc / np.maximum(cnt, 1)


def few(f, mu, V, sd):
    return (((f.reshape(-1, 1536).astype(np.float32) - mu) @ V.T) / sd).reshape(*f.shape[:2], KEEP).astype(np.float16)


def up(f, shape):
    """The cells' numbers at the photo's pixels."""
    i, j = (np.minimum((np.arange(n) / (CELL * PPM)).astype(int), m - 1) for n, m in zip(shape, f.shape))
    return f[i][:, j]


def features(data, out):
    D = np.load(data)
    tower = Tower()
    f = {k[1:]: tower(D[k].astype(np.float32)).astype(np.float16) for k in D.files if k[0] == "x"}
    Z = np.concatenate([v.reshape(-1, 1536)[::7] for v in f.values()]).astype(np.float32)
    mu = Z.mean(0)
    V = np.linalg.svd((Z - mu)[np.random.default_rng(0).permutation(len(Z))[:12000]], full_matrices=False)[2][:KEEP]
    sd = ((Z - mu) @ V.T).std(0)
    np.savez(out, mu=mu, V=V, sd=sd, **{f"f{k}": few(v, mu, V, sd) for k, v in f.items()})


def block(a, b):
    return nn.Sequential(nn.Conv2d(a, b, 3, padding=1, bias=False), nn.BatchNorm2d(b), nn.ReLU(),
                         nn.Conv2d(b, b, 3, padding=1, bias=False), nn.BatchNorm2d(b), nn.ReLU())


class Net(nn.Module):
    def __init__(s, c=CH):
        super().__init__()
        s.f = nn.Sequential(nn.Dropout2d(0.2), nn.Conv2d(64, 24, 1), nn.ReLU())
        s.d = nn.ModuleList([block(27, c), block(c, 2 * c), block(2 * c, 4 * c), block(4 * c, 6 * c)])
        s.m = block(6 * c, 6 * c)
        s.u = nn.ModuleList([block(12 * c, 4 * c), block(8 * c, 2 * c), block(4 * c, c), block(2 * c, c)])
        s.o = nn.Conv2d(c, 2, 1)

    def forward(s, x):
        x = torch.cat([x[:, :3], s.f(x[:, 3:])], 1)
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


def teach(data, feats, fold, out):
    D = np.load(data)
    n = sum(k[0] == "x" for k in D.files)
    Z = np.load(feats)
    X, O = [np.concatenate((D[f"x{i}"].astype(np.float16), up(Z[f"f{i}"], D[f"o{i}"].shape)), 2) for i in range(n)], [D[f"o{i}"] for i in range(n)]
    T = [targets(D[f"y{i}"].astype(int)) for i in range(n)]
    teach = [i for i in range(n) if int(D[f"fold{i}"]) != fold]
    rng = np.random.default_rng(fold)
    torch.manual_seed(fold)
    dev = device()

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
        xx = x[g].astype(np.float32)
        xx[..., :3] = xx[..., :3] * rng.uniform(0.7, 1.3) + rng.uniform(-0.12, 0.12) + rng.normal(0, 0.06, (1, 1, 3))
        if rng.random() < 0.3:
            xx[..., :3] = nd.gaussian_filter(xx[..., :3], (0.8, 0.8, 0))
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
        q = np.zeros((67, -(-h // 16) * 16, -(-w // 16) * 16), np.float32)
        q[:, :h, :w] = X[i].transpose(2, 0, 1)
        with torch.no_grad():
            q = torch.tensor(q, device=dev)[None]
            z = (torch.sigmoid(net(q)) + torch.sigmoid(net(q.flip(3))).flip(3)) / 2
        held[str(i)] = z[0, :, :h, :w].cpu().numpy().astype(np.float16)
    np.savez_compressed(f"{out}/held{fold}.npz", **held)
    np.savez_compressed(f"{out}/net{fold}.npz", **{k: v.cpu().numpy().astype(np.float32) for k, v in net.state_dict().items() if "num_batches" not in k})


def read(weights, folder):
    W = np.load(weights)
    nets = []
    for i in range(3):
        net = Net()
        net.load_state_dict({k[2:]: torch.tensor(W[k].astype(np.float32)) for k in W.files if k.startswith(f"{i}/")}, strict=False)
        nets.append(net.to(device()).eval())
    mu, V, sd = (W[k].astype(np.float32) for k in ("mu", "V", "sd"))
    tower, t0, n = Tower(), time.time(), 0
    for p in sorted(Path(folder).glob("in_*.npz")):
        D, out = np.load(p), {}
        for k in (k for k in D.files if k[0] == "x"):
            x, mask = D[k].astype(np.float32), D["m" + k[1:]]
            h, w = mask.shape
            q = np.zeros((3 + KEEP, -(-h // 16) * 16, -(-w // 16) * 16), np.float32)
            q[:, :h, :w] = np.concatenate((x, up(few(tower(x), mu, V, sd), mask.shape)), 2).transpose(2, 0, 1)
            with torch.no_grad():
                q = torch.tensor(q, device=device())[None]
                z = sum((torch.sigmoid(m(q)) + torch.sigmoid(m(q.flip(3))).flip(3)) / 2 for m in nets) / len(nets)
            out["p" + k[1:]] = np.round(z[0, :, :h, :w].cpu().numpy() * mask * 255).astype(np.uint8)
            n += 1
        np.savez_compressed(p.with_name(p.name.replace("in_", "out_")), **out)
        p.unlink()
        print(f"{n} walls {time.time() - t0:.0f}s", flush=True)


if __name__ == "__main__":
    do, a = sys.argv[1], sys.argv[2:]
    if do == "teach":
        teach(a[0], a[1], int(a[2]), a[3])
    else:
        {"features": features, "read": read}[do](*a)
