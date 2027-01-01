"""Two finished worlds side by side as one (spec: v2/docs/specs/neighbours.md): the city's and that of what lies round it.

    python -m v2.three.join <the city's world> <the other world> <buildings.json of the city> <both networks> <the OSM ways> <out>

Neither is changed. Blocks, ground tiles and pictures are the same files (linked), the other world's under their own
names with an n behind; along the border both worlds have tiles and blocks, and each shows its own side only. What one
grid must hold for all is put together anew: the terrain, the shadow map, the water's flow, the night windows. Ways and
timetable are made from both networks as one (network), so that cars and trains go over the border."""
from __future__ import annotations

import argparse
import json
import os
import tempfile
import time
import zlib
from pathlib import Path
from types import SimpleNamespace

import numpy as np
import shapely
from shapely.geometry import Polygon

from v2.layers.common import pack_bin, unpack_bin
from v2.three import city, light_files
from v2.three.bake import VERTEX, write_deflated, write_json
from v2.three.world import L

MARK = "n"                                                          # behind the name of a file of the other world
UNITS = ("building_unit_m", "tree_unit_m", "structure_unit_m")


def index(folder):
    return json.loads((folder / "index.json").read_text())


def link(a, b):
    b.parent.mkdir(parents=True, exist_ok=True)
    if not b.exists():
        os.link(a.resolve(), b)


# ------------------------------------------------------------------------------------------------ grids
class Grid:
    """A world's grid in pages (city.pages) or in one file, read by its cells."""

    def __init__(self, folder, H, where, name, whole, shape=(), dtype="<u2"):
        self.f, self.where, self.name, self.more, self.dtype = folder, where, name, tuple(shape), dtype
        self.h, self.w, self.page = H["height"], H["width"], H.get("page")
        self.all = None if self.page else unpack_bin((folder / whole).read_bytes(), (self.h, self.w, *self.more), dtype)

    def tiles(self):
        """(row, column, cells) of every page."""
        if self.all is not None:
            yield 0, 0, self.all
            return
        s = self.page
        for y in range(0, self.h, s):
            for x in range(0, self.w, s):
                yield y, x, unpack_bin((self.f / self.where / f"1_{x}_{y}{self.name}.bin").read_bytes(), (min(s, self.h - y), min(s, self.w - x), *self.more), self.dtype)


def union_box(a, b):
    """The grid that holds two grids of one step whose cells lie on each other: e0, n0, width, height, and where each starts."""
    s = a["step"]
    if b["step"] != s:
        raise ValueError("two steps")
    e0, n0 = min(a["e0"], b["e0"]), min(a["n0"], b["n0"])
    at = [(round((g["n0"] - n0) / s), round((g["e0"] - e0) / s)) for g in (a, b)]
    for g, (i, j) in zip((a, b), at):
        if abs(n0 + i * s - g["n0"]) > 1e-6 or abs(e0 + j * s - g["e0"]) > 1e-6:
            raise ValueError("the grids' cells do not lie on each other")
    w, h = (max(at[k][1 - q] + g[d] for k, g in enumerate((a, b))) for q, d in ((0, "width"), (1, "height")))
    return e0, n0, w, h, at


def mine(shape, e0, n0, step, own):
    """Which cells of a page lie in an outline."""
    h, w = shape
    b = shapely.box(e0, n0, e0 + w * step, n0 + h * step)
    if not own.intersects(b):
        return np.zeros(shape, bool)
    if own.contains_properly(b):
        return np.ones(shape, bool)
    X, Y = np.meshgrid(e0 + (np.arange(w) + 0.5) * step, n0 + (np.arange(h) + 0.5) * step)
    return shapely.contains_xy(own, X, Y)


def terrain(a, b, A, B, own, out, tmp):
    """The heights of both over one range; where both have one the city's own side is the city's, the rest the other's."""
    Ha, Hb = A["world"]["height"], B["world"]["height"]
    e0, n0, w, h, at = union_box(Ha, Hb)
    lo, hi = min(Ha["lo"], Hb["lo"]), max(Ha["hi"], Hb["hi"])
    unit = (hi - lo) / 65535
    q = np.lib.format.open_memmap(tmp / "height.npy", "w+", "<u2", (h, w))
    for k, (folder, H) in enumerate(((a, Ha), (b, Hb))):
        for y, x, z in Grid(folder, H, "height", "", "height.bin").tiles():
            v = np.round((H["lo"] + z * H["unit"] - lo) / unit).astype("<u2")
            i, j = at[k][0] + y, at[k][1] + x
            spot = q[i:i + z.shape[0], j:j + z.shape[1]]
            m = np.ones(z.shape, bool) if k == 0 else ~mine(z.shape, e0 + j * Ha["step"], n0 + i * Ha["step"], Ha["step"], own)
            if k == 1:                                              # (the other world's empty cells are its lowest: no height of the city's gives way to one)
                m &= (z > 0) | (spot == 0)
            spot[m] = v[m]
    paged = {"page": city.pages(out / "height", q), "box": city.BOX}
    box = city.boxes(q)
    (out / "height_boxes.bin").write_bytes(pack_bin(box))
    return {**paged, "boxes": [box.shape[1], box.shape[0]], "file": "height.bin", "e0": e0, "n0": n0, "step": Ha["step"], "width": w, "height": h, "lo": lo, "hi": hi, "unit": unit}


def recoded(A, B, was, now, base_was, base_now):
    """A shadow map's cells in other units (light.HeightMap.encode): what rises is rounded up, what hangs down."""
    A, B = A.copy(), B.copy()
    if base_was != base_now:
        t = A[..., 0].astype(np.int32) + A[..., 1].astype(np.int32) * 256 + round((base_was - base_now) * 100)
        t = np.clip(t, 0, 65535)
        A[..., 0], A[..., 1] = t & 255, t >> 8
    v = np.arange(256)
    for a, c, key, up in ((A, 2, UNITS[0], True), (A, 3, UNITS[1], True), (B, 0, UNITS[1], False), (B, 1, UNITS[2], True), (B, 2, UNITS[2], False)):
        k = was[key] / now[key]
        if abs(k - 1) > 1e-9:
            to = np.ceil(v * k - 1e-9) if up else np.floor(v * k + 1e-9)
            a[..., c] = np.clip(to, 0, 255).astype(np.uint8)[a[..., c]]
    return A, B


def shadow(a, b, A, B, own, out, tmp):
    La, Lb = A["light"], B["light"]
    e0, n0, w, h, at = union_box(La, Lb)
    now = {k: max(La["encoding"][k], Lb["encoding"][k]) for k in UNITS}
    base = min(La["zbase"], Lb["zbase"])
    X, Y = (np.lib.format.open_memmap(tmp / f"shadow_{k}.npy", "w+", np.uint8, (h, w, 4)) for k in "ab")
    for k, (folder, M) in enumerate(((a, La), (b, Lb))):
        pair = [Grid(folder, M, "shadows", f"_{c}", f"shadow_{c}.bin", (4,), np.uint8).tiles() for c in "ab"]
        for (y, x, p), (_, _, q) in zip(*pair):
            p, q = recoded(p, q, M["encoding"], now, M["zbase"], base)
            i, j = at[k][0] + y, at[k][1] + x
            m = np.ones(p.shape[:2], bool) if k == 0 else ~mine(p.shape[:2], e0 + j * La["step"], n0 + i * La["step"], La["step"], own)
            X[i:i + p.shape[0], j:j + p.shape[1]][m] = p[m]
            Y[i:i + p.shape[0], j:j + p.shape[1]][m] = q[m]
    city.pages(out / "shadows", X, "_a")
    page = city.pages(out / "shadows", Y, "_b")
    return {"e0": e0, "n0": n0, "step": La["step"], "width": w, "height": h, "zbase": base, "encoding": {**La["encoding"], **now}, "page": page}


def flow(a, b, A, B, out):
    Fa, Fb = A["flow"], B["flow"]
    if Fb["width"] < 2:
        link(a / Fa["file"], out / Fa["file"])
        return Fa
    if Fb["step"] != Fa["step"]:
        raise ValueError("the water's flow: two steps")
    # (its cells need not lie on the other's: a current is carried to the nearest, half a cell off at most)
    off = {**Fb, **{k: Fa[k] + round((Fb[k] - Fa[k]) / Fa["step"]) * Fa["step"] for k in ("e0", "n0")}}
    e0, n0, w, h, at = union_box(Fa, off)
    q = np.zeros((h, w, 4), np.uint8)
    for (i, j), folder, F in ((at[1], b, Fb), (at[0], a, Fa)):
        v = unpack_bin((folder / F["file"]).read_bytes(), (F["height"], F["width"], 4), np.uint8)
        spot = q[i:i + v.shape[0], j:j + v.shape[1]]
        m = v.any(-1)
        spot[m] = v[m]
    (out / Fa["file"]).write_bytes(pack_bin(q))
    return {**Fa, "e0": e0, "n0": n0, "width": w, "height": h, **{k: Fa.get(k, 0) + Fb.get(k, 0) for k in ("cells", "flowing", "white", "lines", "weirs") if k in Fa}}


# ------------------------------------------------------------------------------------------------ what stands
def moved(v, n):
    """A block's vertices with its buildings numbered on from n."""
    v = v.copy()
    on = v["meta"][:, 0] == L["buildings"]
    v["ext"][on, 0] += n
    return v


def block_files(b, folder, out, n):
    """The files of the other world's block under their new names; its record."""
    name = b["f"] + MARK
    if b["n"]:
        write_deflated(out / f"{name}.v", moved(np.frombuffer(zlib.decompress((folder / f"{b['f']}.v").read_bytes()), VERTEX), n))
    elif (folder / f"{b['f']}.v").exists():
        link(folder / f"{b['f']}.v", out / f"{name}.v")
    if b["t"]:
        link(folder / f"{b['f']}.t", out / f"{name}.t")
    for i in range(len(b["sheets"])):
        for k in ("", "q", "h"):
            if (folder / f"{b['f']}_{i}{k}.webp").exists():
                link(folder / f"{b['f']}_{i}{k}.webp", out / f"{name}_{i}{k}.webp")
    return {**b, "f": name}


def windows(a, b, A, B, n, out):
    """The night windows by their square of ground; the other world's rows numbered on, their buildings too."""
    na, ga, gb = A["night"]["windows"], A["night"]["grid"], B["night"]["grid"]
    if ga["m"] != gb["m"]:
        raise ValueError("night windows: two sizes of page")
    for p in ga["pages"]:
        if p not in gb["pages"]:
            link(a / "windows" / f"{p}.bin", out / "windows" / f"{p}.bin")
    for p in gb["pages"]:
        r = np.frombuffer(zlib.decompress((b / "windows" / f"{p}.bin").read_bytes()), "<f4").reshape(-1, 9).copy()
        r[:, 6] += n
        r[:, 8] += na
        if p in ga["pages"]:
            r = np.concatenate([np.frombuffer(zlib.decompress((a / "windows" / f"{p}.bin").read_bytes()), "<f4").reshape(-1, 9), r])
        (out / "windows").mkdir(exist_ok=True)
        (out / "windows" / f"{p}.bin").write_bytes(zlib.compress(r.tobytes()))
    return {"m": ga["m"], "pages": sorted({*ga["pages"], *gb["pages"]})}, na + B["night"]["windows"]


def extras(a, b, n, out, world):
    """What is added to each world (v2/three/extras), as one for both. a, b: the extras' folders; world: the joined one's name."""
    from v2.three.extras.shapes import FIRST
    A, B = index(a), index(b)
    (out / "blocks").mkdir(parents=True, exist_ok=True)
    for f in (a / "blocks").iterdir():
        link(f, out / "blocks" / f.name)
    for f in a.iterdir():
        if f.name.startswith("planes."):
            link(f, out / f.name)
    load = lambda f: np.frombuffer(zlib.decompress(f.read_bytes()), VERTEX)                              # noqa: E731
    top = max([FIRST, *(int(load(a / "blocks" / f"{x['f']}.v")["ext"][:, 0].max()) + 1 for x in A["add"] + A["far"] if x["n"])])
    for f in (b / "blocks").glob("*.v"):                            # (the world's own edited, and what is added)
        v = load(f).copy()
        new = v["ext"][:, 0] >= FIRST
        v["ext"][new, 0] += top - FIRST
        v["ext"][~new & (v["meta"][:, 0] == L["buildings"]), 0] += n
        write_deflated(out / "blocks" / f"{f.stem}{MARK}.v", v)
    named = lambda xs: [{**x, "f": x["f"] + MARK} for x in xs]                                           # noqa: E731
    write_json(out / "index.json", {**A, "world": world, "add": A["add"] + named(B["add"]), "far": A["far"] + named(B["far"]),
                                    **{k: {**A[k], **{f + MARK: v for f, v in B[k].items()}} for k in ("replace", "shares")},
                                    "glass": A["glass"] + [[r[0] + n, *r[1:]] for r in B["glass"]], "said": {"city": A["said"], "other": B["said"]}})
    for f in ("places.json", "lights.json"):
        p, q = (json.loads((w / f).read_text()) for w in (a, b))
        write_json(out / f, p + q if isinstance(p, list) else {k: p[k] + q[k] for k in p})


# ------------------------------------------------------------------------------------------------ ways
def network(one, two):
    """Two graphs as one: a way or a node both have is the first's (OpenStreetMap's numbers are the same in both)."""
    ids, nodes = {e["id"] for e in one["edges"]}, {n["id"] for n in one["nodes"]}
    new = [e for e in two["edges"] if e["id"] not in ids]
    return {**one, "edges": one["edges"] + new, "nodes": one["nodes"] + [n for n in two["nodes"] if n["id"] not in nodes],
            "portals": one["portals"] + [p for p in two["portals"] if p["edge"] not in ids]}


def outline(a, b):
    """The edge of both together."""
    g = shapely.union_all([Polygon(a).buffer(2), Polygon(b).buffer(2)]).buffer(-2)
    return max(shapely.get_parts(g), key=lambda p: p.area)


def join(a, b, n, graph_a, graph_b, transport, out, log=print):
    """a, b: the worlds' folders; n: how many buildings the city has; graph_a, graph_b: their networks; transport: the OSM ways of both."""
    from v2.config import params
    from v2.data.scene.access import way_tags
    from v2.layers import data
    t0 = time.time()
    say = lambda *s: log(f"[{time.time() - t0:5.0f} s]", *s)                                            # noqa: E731
    A, B = index(a), index(b)
    WA, WB = A["world"], B["world"]
    own = Polygon(A["polygon_en"])
    shapely.prepare(own)
    out.mkdir(parents=True, exist_ok=True)
    for f in a.rglob("*"):                                          # all of the city's, as it is
        r = f.relative_to(a)
        if f.is_file() and r.parts[0] in ("blocks", "plan", "info") or f.name in ("models.json", "models.bin", "models.json.z", "models.bin.z", "events.json", "events.json.z", "info.json"):
            link(f, out / r)
    say("the city's files")
    plan = {**WA["plan"], "tiles": {z: dict(t) for z, t in WA["plan"]["tiles"].items()}}
    if any(WA["plan"][k] != WB["plan"][k] for k in ("tile_px", "side_m", "u0", "k_step")):
        raise ValueError("the ground tiles are not of one cut")
    if WB["plan"]["levels"] < plan["levels"]:
        say(f"NOTE: the other world's ground has {WB['plan']['levels']} levels, the city's {plan['levels']}: from further off it is not drawn (a small area's, for a trial)")
    for z, t in WB["plan"]["tiles"].items():
        if int(z) <= plan["levels"]:
            for name, has in t.items():
                for f in (b / "plan" / z).glob(f"{name}.*"):
                    link(f, out / "plan" / z / f"{name}{MARK}{f.suffix if f.name.count('.') == 1 else f.name[len(name):]}")
                plan["tiles"][z][name + MARK] = has
    say("ground tiles")
    take = lambda bs: [block_files(x, b / "blocks", out / "blocks", n) for x in bs]                       # noqa: E731
    blocks = WA["blocks"] + take(WB["blocks"])
    trees = {k: WA["trees"][k] + take(WB["trees"].get(k, [])) for k in WA["trees"]}
    far = {**WA["far"], "blocks": WA["far"]["blocks"] + take(WB["far"]["blocks"]), "trees": {k: v + take(WB["far"]["trees"].get(k, [])) for k, v in WA["far"]["trees"].items()}}
    shares = [json.loads((w / "far_shares.json").read_text()) for w in (a, b)]
    write_json(out / "far_shares.json", {**shares[0], **{k + MARK: v for k, v in shares[1].items()}})
    say("blocks", len(blocks))
    with tempfile.TemporaryDirectory(dir=out) as t:
        high = terrain(a, b, A, B, own, out, Path(t))
        say("terrain", high["width"], "x", high["height"])
    with tempfile.TemporaryDirectory(dir=out) as t:
        light = shadow(a, b, A, B, own, out, Path(t))
        say("shadow map")
    stream = flow(a, b, A, B, out)
    grid, count = windows(a, b, A, B, n, out)
    (out / "lamps.bin").write_bytes((a / "lamps.bin").read_bytes() + (b / "lamps.bin").read_bytes())
    say("water, night")
    edge = outline(A["polygon_en"], B["polygon_en"])
    ways = json.loads(Path(transport).read_text())["elements"]
    graph = network(json.loads(Path(graph_a).read_text()), json.loads(Path(graph_b).read_text()))
    sc = SimpleNamespace(graph=graph, polygon=edge)
    write_json(out / "vehicles.json", data.vehicles_data(sc, way_tags(ways), json.loads((a / "vehicles.json").read_text())["closed"]))
    say("ways", len(graph["edges"]))
    sc.transit = timetable(graph, transport, edge)
    write_json(out / "transit.json", data.transit_data(sc, params()["transit"]))
    say("timetable", len(sc.transit["shapes"]))
    write_json(out / "labels.json", json.loads((a / "labels.json").read_text()) + [x for x in json.loads((b / "labels.json").read_text()) if not own.contains(shapely.Point(x["e"], x["n"]))])
    tubes = [json.loads((w / "tunnels.json").read_text()) for w in (a, b)]
    same = {json.dumps(x, sort_keys=True) for x in tubes[0]["tubes"]}
    deep = [f([t["depth_cm"][i] for t in tubes if t["tubes"]] or [0]) for i, f in enumerate((min, max))]
    write_json(out / "tunnels.json", {**tubes[0], "depth_cm": deep, "tubes": tubes[0]["tubes"] + [x for x in tubes[1]["tubes"] if json.dumps(x, sort_keys=True) not in same and x.get("kind") != "casemate"]})
    box = [f(A["extent_px"][i], B["extent_px"][i]) for i, f in enumerate((min, min, max, max))]
    march = A["config"]["march"]
    idx = {**A, "extent_px": box, "light": light, "flow": stream, "polygon_en": [[round(v, 2) for v in p] for p in edge.exterior.coords],
           "night": {**A["night"], "grid": grid, "windows": count, "lamps": A["night"]["lamps"] + B["night"]["lamps"]},
           "config": {**A["config"], "march": {**march, "bias_m": max(march["bias_m"], *(light["encoding"][k] for k in UNITS))}},
           "tunnels": {**A["tunnels"], "depth_cm": deep, "tubes": A["tunnels"]["tubes"] + B["tunnels"]["tubes"] - B["tunnels"]["casemates"]},
           "world": {**WA, "plan": plan, "height": high, "z": [min(WA["z"][0], WB["z"][0]), max(WA["z"][1], WB["z"][1])], "blocks": blocks, "trees": trees, "far": far,
                     "joined": {"city": a.name, "other": b.name, "buildings_from": n}}}
    for f in ("transit.json", "vehicles.json", "labels.json", "tunnels.json"):
        if f == "transit.json":
            light_files.deflated(out / (f + ".z"), light_files.lines(json.loads((out / f).read_text())))
        else:
            (out / (f + ".z")).write_bytes(zlib.compress((out / f).read_bytes(), 9))
    write_json(out / "index.json", idx)
    light_files.deflated(out / "index.json.z", idx)
    say("done", out)
    return idx


def timetable(graph, transport, edge):
    """The scene's own matching of the timetable (data/scene/transit.py) on the whole network."""
    from v2.config import params
    from v2.data.scene import transit
    with tempfile.TemporaryDirectory() as t:
        t = Path(t)
        (t / "graph.json").write_text(json.dumps(graph))
        os.symlink(Path(transport).resolve(), t / "transport.json")
        was, transit.area_polygon = transit.area_polygon, lambda area: edge
        got = {}
        try:
            transit.build(SimpleNamespace(params={"transit": params()["transit"]}, area="joined", out=t, dep=lambda name: t, log=lambda *s: None,
                                          write_json=lambda name, d, **k: got.update({name: d})))
        finally:
            transit.area_polygon = was
    return next(iter(got.values()))


def main(argv=None):
    ap = argparse.ArgumentParser(prog="python -m v2.three.join", description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    for k in ("city", "other", "buildings", "graph_of_city", "graph_of_other", "osm_transport", "out"):
        ap.add_argument(k, type=Path)
    a = ap.parse_args(argv)
    n = len(json.loads(a.buildings.read_text())["buildings"])
    join(a.city, a.other, n, a.graph_of_city, a.graph_of_other, a.osm_transport, a.out, lambda *s: print(*s, flush=True))


if __name__ == "__main__":
    main()
