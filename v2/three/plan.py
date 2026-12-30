"""The ground from straight above, in tiles (spec: v2/docs/specs/three-viewer.md rule 6): the drawing code's ground,
relief, water and ways, on a level grid of the camera's own frame (u across, f away) in place of the camera's rays."""
from __future__ import annotations

import io
import json
import os
from functools import cached_property

import numpy as np
import shapely
from PIL import Image
from scipy import ndimage
from shapely.geometry import box

from v2.config.camera import from_uf, to_uf
from v2.layers import geometry as G
from v2.layers.common import Tile, cam, pack_bin, pal
from v2.layers.render import Renderer
from v2.three import crew

TILE = 512
TOWN_K = {14: 17, 15: 18}           # a built face in the terrain (town_faces): rock and dry stone drawn as masonry
FAR_K = 32                          # a texel's class byte: its layer times this, and the layer's class (as in stages.py)
HEM = 3
QUALITY = 85                        # of the pictures; measured on Kirchberg: a colour is off by 2 of 255, a quarter of the bytes
SETS = ("c.webp", "d.bin", "g.webp", "r.webp", "w.webp", "t.webp", "k.bin")


def side():
    return TILE * cam()["mpp"]


class Plan(Renderer):
    """The renderer looking straight down. What stands (walls, decks, portals) is not in its picture."""
    walls_geo = cached_property(lambda self: G.Mesh().done())
    decks = cached_property(lambda self: G.Mesh().done())
    portals = cached_property(lambda self: G.Mesh().done())

    def ready(self):
        """Makes all that is made once and read by every tile. Left to the first tile that wants it, each worker would
        make its own: the built rock faces alone take 10 GB for a moment at the city's size."""
        self.hf, self.hf_smooth, self.ground_tree, self.surfaces, self.surface_tree, self.rock_soft, self.town_soft, self.casemate_openings
        self.water_drawn, self.water_rivers, self.water_inner, self._centre_lines, self._foot_ways
        self.walls_geo, self.decks, self.portals, self.scene.polygon
        gc = self.scene.groundcover
        if gc is not None:
            from v2.data.scene.groundcover import vegetated
            vegetated(gc, np.array([gc.e0]), np.array([gc.n0]))        # (its smooth form is made when first read)
        return self

    def deck_ceiling(self, *a, **k):
        return np.inf

    def terrain(self, tile):
        c = cam()
        oe, on = c["origin_en"]
        U, F = np.meshgrid(c["frame"]["sx0"] + tile.centres[0] * c["mpp"], self.f0 + (np.arange(tile.size) + 0.5) * c["mpp"])
        le, ln = from_uf(U, F)
        e, n = oe + le, on + ln
        hit = self.hf.inside(e, n)
        return {"hit": hit, "e": e, "n": n, "z": self.hf.sample(e, n), "u": U, "f": F, "depth": np.zeros_like(F),
                "inarea": hit & shapely.contains_xy(self.scene.polygon, e, n), "normal": self.hf.normal(e, n)}

    def draw(self, x, y):
        """Tile (x, y) at zoom 0: its files' arrays, or None where the area is not in it."""
        t = Tile(x, 0)
        a = t.apron
        self.f0 = y * side() - a * cam()["mpp"]
        cut = lambda v: v[a:-a, a:-a]                                                             # noqa: E731
        on = cut(self.terrain(t)["inarea"])
        if not on.any():
            return None
        g, r, w, s = (getattr(self, k)(t) for k in ("ground", "relief", "water", "transport"))
        with_alpha = lambda L: np.dstack([cut(L.rgb), np.where(cut(L.k) > 0, 255, 0).astype(np.uint8)])  # noqa: E731
        gr, rl, wt, tr = cut(g.rgb), cut(r.rgb), with_alpha(w), with_alpha(s)
        wt[~on], tr[~on] = 0, 0
        gk = np.where(on, cut(g.k), 0).astype(np.uint8)
        T = self.terrain(t)
        stone = np.isin(gk, list(TOWN_K))
        if stone.any():
            town = stone.copy()
            town[stone] = self.town_at(cut(T["e"])[stone], cut(T["n"])[stone])
            gk[town] = np.where(gk[town] == 14, TOWN_K[14], TOWN_K[15])
        return merge(gr, rl, wt, tr, gk, np.where(on[..., None], np.dstack([(cut(s.ids) >> 8) & 255, cut(s.ids) >> 16, cut(s.ids) & 255]), 0), on)


def merge(gr, rl, wt, tr, gk, sid, on):
    c = np.round(gr * (rl / 255.0))
    k = np.where(on, FAR_K + gk, 0)
    ids = np.zeros(gr.shape, np.uint8)
    ids[on] = (0, 0, 1)
    for L, a, i in ((3, wt, None), (4, tr, sid)):
        m = a[..., 3] > 127
        c[m] = a[m][:, :3]
        k[m] = L * FAR_K + 1
        ids[m] = (0, 0, 3) if i is None else i[m]
    return {"c.webp": c.astype(np.uint8), "d.bin": np.dstack([k, ids]).astype(np.uint8), "g.webp": gr, "r.webp": rl,
            "w.webp": wt, "t.webp": tr, "k.bin": gk}


def spread(rgb, on):
    """A picture with what is not `on` in the colour of the nearest that is: nothing foreign bleeds over its edge when
    it is compressed or read between its texels."""
    if on.all() or not on.any():
        return rgb
    i, j = ndimage.distance_transform_edt(~on, return_distances=False, return_indices=True)
    return rgb[i, j]


def lean(a):
    """What is kept of a tile (rule 6): the finished picture; the relief's shade; the two class maps; and what the
    picture hides, the ground under water and ways and the water under ways. The rest is in the picture: the ground is
    it without the shade, water and ways are it where they are. HEM: the hidden ground is kept this far past the edge
    of what hides it, so the two meet where they are the same."""
    layer = a["d.bin"][..., 0] // FAR_K
    on = layer > 0
    out = {"c.avif": spread(a["c.webp"], on), "r.avif": spread(a["r.webp"], on), "d.bin": a["d.bin"], "k.bin": a["k.bin"]}
    hid = layer > 2
    if hid.any():
        hid = ndimage.binary_dilation(hid, iterations=HEM) & on
        out["g.avif"] = np.dstack([spread(a["g.webp"], hid), np.where(hid, 255, 0)]).astype(np.uint8)
    wet = (layer == 4) & (a["w.webp"][..., 3] > 127)
    if wet.any():
        out["w.avif"] = np.dstack([spread(a["w.webp"][..., :3], wet), np.where(wet, 255, 0)]).astype(np.uint8)
    return out


def avif(a):
    """Every colour at full size (4:4:4): halved, the faint tints of paving go grey."""
    f = io.BytesIO()
    Image.fromarray(a).save(f, "AVIF", quality=QUALITY, subsampling="4:4:4", speed=6, max_threads=1)
    return f.getvalue()


def write(folder, name, a):
    for f, v in lean(a).items():
        (folder / f"{name}.{f}").write_bytes(avif(v) if f.endswith("avif") else pack_bin(v))


def has(a):
    """Which of the hidden pictures a tile has (lean): 1 the water under ways, 2 the ground under both."""
    layer = a["d.bin"][..., 0] // FAR_K
    return int(((layer == 4) & (a["w.webp"][..., 3] > 127)).any()) + 2 * int((layer > 2).any())


def halve(a):
    """A tile's arrays at half the size: colours are means (of what is there), classes are one of the four."""
    out = {}
    on = a["d.bin"][..., 0] > 0
    for f, v in a.items():
        if f.endswith("bin"):
            four = np.stack([v[0::2, 0::2], v[1::2, 0::2], v[0::2, 1::2], v[1::2, 1::2]])
            key = four[..., 0] if v.ndim == 3 else four
            out[f] = np.take_along_axis(four, key.argmax(0)[None, ..., None] if v.ndim == 3 else key.argmax(0)[None], 0)[0]
            continue
        m = (v[..., 3] > 127 if v.shape[2] == 4 else on).astype(np.float32)[..., None]
        s = lambda q: q[0::2, 0::2] + q[1::2, 0::2] + q[0::2, 1::2] + q[1::2, 1::2]             # noqa: E731
        n = s(m)
        c = np.round(s(v[..., :3] * m) / np.maximum(n, 1))
        out[f] = c.astype(np.uint8) if v.shape[2] == 3 else np.dstack([c, np.where(n[..., 0] >= 2, 255, 0)]).astype(np.uint8)
    return out


def names(polygon):
    """The zoom-0 tiles the area lies in."""
    c = cam()
    oe, on = c["origin_en"]
    s, u0 = side(), c["frame"]["sx0"]
    g = shapely.transform(polygon, lambda a: np.column_stack([(q := to_uf(a[:, 0] - oe, a[:, 1] - on))[0] - u0, q[1]]) / s)
    x0, y0, x1, y1 = g.bounds
    return [(x, y) for y in range(int(np.floor(y0)), int(np.floor(y1)) + 1) for x in range(int(np.floor(x0)), int(np.floor(x1)) + 1)
            if g.intersects(box(x, y, x + 1, y + 1))]


_R = None


def _start(scene, ground, transport):
    global _R
    os.environ["OMP_NUM_THREADS"] = "1"
    from v2.three.piece import open_scene
    _R = Plan(open_scene(scene), ground_osm=ground, transport_osm=transport)


def _one(job):
    folder, x, y = job
    done = folder / f"{x}_{y}.npz"
    if not done.exists():
        a = _R.draw(x, y)
        if a is None:
            return x, y, None
        write(folder, f"{x}_{y}", a)
        _keep(done, a)
    with np.load(done) as z:
        return x, y, int(z["has"])


def _over(job):
    """A tile made of the four under it."""
    below, folder, x, y = job
    done = folder / f"{x}_{y}.npz"
    if not done.exists():
        a = {f: np.zeros((TILE, TILE) + s, np.uint8) for f, s in zip(SETS, ((3,), (4,), (3,), (3,), (4,), (4,), ()))}
        for i in (0, 1):
            for j in (0, 1):
                f = below / f"{2 * x + j}_{2 * y + i}.npz"
                if not f.exists():
                    continue
                with np.load(f) as q:
                    for k in a:
                        a[k][i * 256:i * 256 + 256, j * 256:j * 256 + 256] = q[k.replace(".", "_")]
        write(folder, f"{x}_{y}", a)
        _keep(done, a)
    with np.load(done) as z:
        return x, y, int(z["has"])


def _keep(done, a):
    """What the tile above needs of this one: it is there only when the tile's own files are, and whole."""
    part = done.with_suffix(".part.npz")
    np.savez_compressed(part, has=has(a), **{k.replace(".", "_"): v for k, v in halve(a).items()})
    part.rename(done)


def drawn(jobs, workers, *start, log=print):
    """The zoom-0 tiles, by processes that share one renderer (crew.py) or have one each."""
    global _R
    if crew.SHARED or workers < 2:
        _start(*start)
        _R.ready()
        for j in jobs[len(jobs) // 2:len(jobs) // 2 + 2]:            # (what the renderer makes once is made before the split)
            _one(j)
        yield from crew.lasting(_one, jobs, crew.room(_one, jobs, workers, log=log), 2, log)
        _R = None
        return
    from concurrent.futures import ProcessPoolExecutor
    with ProcessPoolExecutor(max_workers=workers, initializer=_start, initargs=start) as ex:
        yield from ex.map(_one, jobs, chunksize=2)


def build(out, scene, ground, transport, polygon, workers, log=print):
    """Every tile at every zoom under out/plan/<zoom>/; the index the viewer reads."""
    from concurrent.futures import ProcessPoolExecutor
    root = out / "plan"
    if (root / "index.json").exists():
        return json.loads((root / "index.json").read_text())
    (root / "0").mkdir(parents=True, exist_ok=True)
    jobs = [(root / "0", x, y) for x, y in names(polygon)]
    idx = {"0": {}}
    pace = None
    for n, (x, y, h) in enumerate(drawn(jobs, workers, scene, ground, transport, log=log), 1):
        if h is not None:
            idx["0"][f"{x}_{y}"] = h
        pace = pace or crew.Pace("ground tiles", len(jobs), leave=0.4)     # (from the first tile on: what is made before is made once)
        if n % 50 == 0:
            left = pace.at(n)
            log(f"ground tiles {n} of {len(jobs)}" + (f", {left / 60:.0f} min to go" if left else ""))
    z = 0
    while len(idx[str(z)]) > 2 and z < 6:
        below, z = root / str(z), z + 1
        folder = root / str(z)
        folder.mkdir(exist_ok=True)
        idx[str(z)] = {}
        over = [(below, folder, x, y) for x, y in sorted({(int(a) >> 1, int(b) >> 1) for a, b in (k.split("_") for k in idx[str(z - 1)])})]
        with ProcessPoolExecutor(max_workers=max(workers, 1)) as ex:
            for x, y, h in ex.map(_over, over, chunksize=4):
                idx[str(z)][f"{x}_{y}"] = h
    for f in root.rglob("*.npz"):
        f.unlink()
    got = {"tile_px": TILE, "side_m": side(), "u0": cam()["frame"]["sx0"], "levels": z, "tiles": idx, "k_step": FAR_K}
    (root / "index.json").write_text(json.dumps(got))
    return got
