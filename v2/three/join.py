"""Finished worlds side by side as one (spec: v2/docs/specs/neighbours.md): the city's and those of what lies round it.

    python -m v2.three.join city.json <out>      {"city": {"world", "extras", "graph", "buildings"}, "others": [the same, with a "mark"], "ways"}

None is changed. Blocks, ground tiles and pictures are the same files (linked), the others' under their own names with
their world's mark, a letter, behind; along a border both worlds have tiles and blocks, and each shows its own side only.
What one grid must hold for all is put together anew: the terrain, the shadow map, the water's flow, the night windows.
Ways and timetable are made from all networks as one (network), so that cars and trains go over the borders."""
from __future__ import annotations

import argparse
import json
import os
import tempfile
import time
import zlib
from collections import defaultdict
from pathlib import Path
from types import SimpleNamespace

import numpy as np
import shapely
from shapely.geometry import Polygon

from v2.layers.common import pack_bin, unpack_bin
from v2.three import city, light_files
from v2.three.bake import VERTEX, write_deflated, write_json
from v2.three.world import L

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


def union_box(*grids):
    """The grid that holds grids of one step whose cells lie on each other: e0, n0, width, height, and where each starts."""
    s = grids[0]["step"]
    if any(g["step"] != s for g in grids):
        raise ValueError("two steps")
    e0, n0 = min(g["e0"] for g in grids), min(g["n0"] for g in grids)
    at = [(round((g["n0"] - n0) / s), round((g["e0"] - e0) / s)) for g in grids]
    for g, (i, j) in zip(grids, at):
        if abs(n0 + i * s - g["n0"]) > 1e-6 or abs(e0 + j * s - g["e0"]) > 1e-6:
            raise ValueError("the grids' cells do not lie on each other")
    w, h = (max(at[k][1 - q] + g[d] for k, g in enumerate(grids)) for q, d in ((0, "width"), (1, "height")))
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


def before(worlds):
    """Of each world, the ground of those before it: theirs to say."""
    out, g = [], Polygon()
    for w in worlds:
        out.append(g)
        shapely.prepare(g)
        g = g.union(w.own)
    return out


def terrain(worlds, out, tmp):
    """The heights of all over one range; on a world's own side of a border they are its own."""
    Hs = [w.idx["world"]["height"] for w in worlds]
    e0, n0, w, h, at = union_box(*Hs)
    step = Hs[0]["step"]
    lo, hi = min(H["lo"] for H in Hs), max(H["hi"] for H in Hs)
    unit = (hi - lo) / 65535
    q = np.lib.format.open_memmap(tmp / "height.npy", "w+", "<u2", (h, w))
    for W, H, (i0, j0), theirs in zip(worlds, Hs, at, before(worlds)):
        for y, x, z in Grid(W.folder, H, "height", "", "height.bin").tiles():
            v = np.round((H["lo"] + z * H["unit"] - lo) / unit).astype("<u2")
            i, j = i0 + y, j0 + x
            spot = q[i:i + z.shape[0], j:j + z.shape[1]]
            m = ~mine(z.shape, e0 + j * step, n0 + i * step, step, theirs)
            if W is not worlds[0]:                                  # (a world's empty cells are its lowest: no height of another's gives way to one)
                m &= (z > 0) | (spot == 0)
            spot[m] = v[m]
    paged = {"page": city.pages(out / "height", q), "box": city.BOX}
    box = city.boxes(q)
    (out / "height_boxes.bin").write_bytes(pack_bin(box))
    return {**paged, "boxes": [box.shape[1], box.shape[0]], "file": "height.bin", "e0": e0, "n0": n0, "step": step, "width": w, "height": h, "lo": lo, "hi": hi, "unit": unit}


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


def shadow(worlds, out, tmp):
    Ls = [w.idx["light"] for w in worlds]
    e0, n0, w, h, at = union_box(*Ls)
    step = Ls[0]["step"]
    now = {k: max(M["encoding"][k] for M in Ls) for k in UNITS}
    base = min(M["zbase"] for M in Ls)
    X, Y = (np.lib.format.open_memmap(tmp / f"shadow_{k}.npy", "w+", np.uint8, (h, w, 4)) for k in "ab")
    for W, M, (i0, j0), theirs in zip(worlds, Ls, at, before(worlds)):
        pair = [Grid(W.folder, M, "shadows", f"_{c}", f"shadow_{c}.bin", (4,), np.uint8).tiles() for c in "ab"]
        for (y, x, p), (_, _, q) in zip(*pair):
            p, q = recoded(p, q, M["encoding"], now, M["zbase"], base)
            i, j = i0 + y, j0 + x
            m = ~mine(p.shape[:2], e0 + j * step, n0 + i * step, step, theirs)
            X[i:i + p.shape[0], j:j + p.shape[1]][m] = p[m]
            Y[i:i + p.shape[0], j:j + p.shape[1]][m] = q[m]
    city.pages(out / "shadows", X, "_a")
    page = city.pages(out / "shadows", Y, "_b")
    return {"e0": e0, "n0": n0, "step": step, "width": w, "height": h, "zbase": base, "encoding": {**Ls[0]["encoding"], **now}, "page": page}


def flow(worlds, out):
    first = worlds[0].idx["flow"]
    wet = [(w, w.idx["flow"]) for w in worlds if w.idx["flow"]["width"] > 1]
    if any(F["step"] != first["step"] for _, F in wet):
        raise ValueError("the water's flow: two steps")
    # (their cells need not lie on each other: a current is carried to the nearest, half a cell off at most)
    on = [{**F, **{k: first[k] + round((F[k] - first[k]) / first["step"]) * first["step"] for k in ("e0", "n0")}} for _, F in wet]
    e0, n0, w, h, at = union_box(*on)
    q = np.zeros((h, w, 4), np.uint8)
    for (W, F), (i, j) in reversed(list(zip(wet, at))):
        v = unpack_bin((W.folder / F["file"]).read_bytes(), (F["height"], F["width"], 4), np.uint8)
        spot = q[i:i + v.shape[0], j:j + v.shape[1]]
        m = v.any(-1)
        spot[m] = v[m]
    (out / first["file"]).write_bytes(pack_bin(q))
    return {**first, "e0": e0, "n0": n0, "width": w, "height": h, **{k: sum(F.get(k, 0) for _, F in wet) for k in ("cells", "flowing", "white", "lines", "weirs") if k in first}}


# ------------------------------------------------------------------------------------------------ what stands
def moved(v, n):
    """A block's vertices with its buildings numbered on from n."""
    v = v.copy()
    on = v["meta"][:, 0] == L["buildings"]
    v["ext"][on, 0] += n
    return v


def block_files(b, folder, out, n, mark):
    """The files of another world's block under their new names; its record."""
    name = b["f"] + mark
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


def windows(worlds, out):
    """The night windows by their square of ground; the others' rows numbered on, their buildings too."""
    grids, count, rows = [w.idx["night"]["grid"] for w in worlds], 0, {}
    if len({g["m"] for g in grids}) > 1:
        raise ValueError("night windows: two sizes of page")
    for W, g in zip(worlds, grids):
        for p in g["pages"]:
            rows.setdefault(p, []).append((W, count))
        count += W.idx["night"]["windows"]
    (out / "windows").mkdir(parents=True, exist_ok=True)
    for p, of in rows.items():
        if len(of) == 1 and of[0][0] is worlds[0]:
            link(worlds[0].folder / "windows" / f"{p}.bin", out / "windows" / f"{p}.bin")
            continue
        got = []
        for W, n in of:
            r = np.frombuffer(zlib.decompress((W.folder / "windows" / f"{p}.bin").read_bytes()), "<f4").reshape(-1, 9).copy()
            r[:, 6] += W.first
            r[:, 8] += n
            got.append(r)
        (out / "windows" / f"{p}.bin").write_bytes(zlib.compress(np.concatenate(got).tobytes()))
    return {"m": grids[0]["m"], "pages": sorted(rows)}, count


def extras(worlds, out, name):
    """What is added to each world (v2/three/extras), as one for all. name: the joined world's."""
    from v2.three.extras.shapes import FIRST
    city_, *others = worlds
    A = index(city_.extras)
    (out / "blocks").mkdir(parents=True, exist_ok=True)
    for f in [*(city_.extras / "blocks").iterdir(), *city_.extras.glob("planes.*")]:
        link(f, out / f.relative_to(city_.extras))
    load = lambda f: np.frombuffer(zlib.decompress(f.read_bytes()), VERTEX)                              # noqa: E731
    over = lambda at, x: max([FIRST, *(int(load(at / "blocks" / f"{b['f']}.v")["ext"][:, 0].max()) + 1 for b in x["add"] + x["far"] if b["n"])])     # noqa: E731
    lists = {f: json.loads((city_.extras / f).read_text()) for f in ("places.json", "lights.json")}
    for f in city_.extras.glob("parked*.bin"):
        link(f, out / f.name)
    cars = json.loads((city_.extras / "parked.json").read_text()) if (city_.extras / "parked.json").exists() else {"sets": [], "paint": []}
    fields = json.loads((city_.extras / "farms.json").read_text()) if (city_.extras / "farms.json").exists() else {"crops": [], "fields": []}
    got, top = {**A, "world": name, "said": {"city": A["said"]}}, over(city_.extras, A)
    for W in others:
        B = index(W.extras)
        for f in (W.extras / "blocks").iterdir():                  # (the world's own edited, and what is added)
            if f.suffix != ".v":
                raise ValueError(f"{f.name}: an added block with a picture")
            v = load(f).copy()
            new = v["ext"][:, 0] >= FIRST
            v["ext"][new, 0] += top - FIRST
            v["ext"][~new & (v["meta"][:, 0] == L["buildings"]), 0] += W.first
            write_deflated(out / "blocks" / f"{f.stem}{W.mark}.v", v)
        for k in ("add", "far"):
            got[k] = got[k] + [{**x, "f": x["f"] + W.mark} for x in B[k]]
        for k in ("replace", "shares"):
            got[k] = {**got[k], **{f + W.mark: v for f, v in B[k].items()}}
        got["glass"] = got["glass"] + [[r[0] + W.first, *r[1:]] for r in B["glass"]]
        got["said"][W.mark] = B["said"]
        got["concrete"] = got.get("concrete", []) + B.get("concrete", [])
        if (W.extras / "farms.json").exists():
            c = json.loads((W.extras / "farms.json").read_text())
            fields = {"crops": fields["crops"] or c["crops"], "fields": fields["fields"] + c["fields"]}
        if (W.extras / "parked.json").exists():
            c = json.loads((W.extras / "parked.json").read_text())
            for s in c["sets"]:
                link(W.extras / s["file"], out / f"parked{W.mark}.bin")
                cars["sets"].append({**s, "file": f"parked{W.mark}.bin"})
            cars["paint"] = cars["paint"] or c["paint"]
        top += over(W.extras, B) - FIRST
        for f, p in lists.items():
            q = json.loads((W.extras / f).read_text())
            lists[f] = p + q if isinstance(p, list) else {k: p[k] + q[k] for k in p}
    write_json(out / "index.json", got)
    write_json(out / "parked.json", cars)
    write_json(out / "farms.json", fields)
    for f, p in lists.items():
        write_json(out / f, p)


# ------------------------------------------------------------------------------------------------ ways
def piece(e):
    """What a piece of a way is known by in every network: each numbers its pieces for itself."""
    return e["way"], e["a"], e["b"]


def beyond(e, there, ends, near=1.0, least=5.0):
    """What of a piece of a way is not there yet: the whole, nothing, or the stretches beyond. Networks of another day cut a way elsewhere.
    there: the way's lines in the first network; ends: {node: (e, n)} of them, for a stretch to begin where they end."""
    p = np.array(e["en"], float)
    mid = (p[1:] + p[:-1]) / 2
    long = np.hypot(*np.diff(p, axis=0).T)
    has = shapely.distance(shapely.points(mid), shapely.union_all(there)) < near
    if long[has].sum() < least:
        return [e]
    out, i = [], 0
    while i < len(has):
        if has[i]:
            i += 1
            continue
        j = i
        while j < len(has) and not has[j]:
            j += 1
        if long[i:j].sum() >= least:
            x = {**e, "id": f"{e['id']}_{i}", **{k: list(e[k][i:j + 1]) for k in ("en", "s", "z", "ground") if isinstance(e.get(k), list) and len(e[k]) == len(p)}}
            for end, at, cut in (("a", 0, i > 0), ("b", -1, j < len(has))):
                if cut:
                    node, spot = min(ends.items(), key=lambda q: np.hypot(q[1][0] - x["en"][at][0], q[1][1] - x["en"][at][1]))
                    if np.hypot(spot[0] - x["en"][at][0], spot[1] - x["en"][at][1]) < 15:
                        x[end], x["en"][at] = node, list(spot)
            if "s" in x:
                x["s"] = [round(v - x["s"][0], 2) for v in x["s"]]
            x["length"] = round(float(np.hypot(*np.diff(np.array(x["en"], float), axis=0).T).sum()), 2)
            out.append(x)
        i = j
    return out


def renumbered(edges, new, near=1.0):
    """The new pieces that lie for most of their length on one of the same kind and level: a way that has got another number since."""
    lines = [shapely.LineString(e["en"]) if "en" in e else shapely.LineString() for e in edges]
    tree, out = shapely.STRtree(lines), set()
    kind = lambda e: (e.get("mode"), e.get("cls"), e.get("layer"), e.get("structure"))                    # noqa: E731
    for e in new:
        if "en" not in e:
            continue
        a = shapely.LineString(e["en"])
        on = [lines[i] for i in tree.query(a, "dwithin", near) if kind(edges[i]) == kind(e)]
        if on and a.intersection(shapely.union_all(on).buffer(near)).length > a.length / 2 and a.length > 5:
            out.add(e["id"])
    return out


def network(one, *more):
    """Graphs as one: a piece of a way or a node several have is the first's (OpenStreetMap's numbers are the same in all)."""
    if not more:
        return one
    two = more[0]
    have, ids, nodes = {piece(e): e["id"] for e in one["edges"]}, {e["id"] for e in one["edges"]}, {n["id"] for n in one["nodes"]}
    there, ends = defaultdict(list), defaultdict(dict)
    for e in one["edges"]:
        if "en" in e:
            there[e["way"]].append(shapely.LineString(e["en"]))
            ends[e["way"]].update({e["a"]: e["en"][0], e["b"]: e["en"][-1]})
    new, now = [], {}                                                # now: what a piece of the second is called in the whole
    for e in two["edges"]:
        if piece(e) in have:
            now[e["id"]] = have[piece(e)]
            continue
        for x in beyond(e, there[e["way"]], ends[e["way"]]) if there.get(e["way"]) else [e]:
            if x["id"] in ids:
                x = {**x, "id": f"{x['id']}_{len(ids)}"}
            ids.add(x["id"])
            now.setdefault(e["id"], x["id"])
            new.append(x)
    gone = renumbered(one["edges"], new)
    new = [e for e in new if e["id"] not in gone]
    now = {k: v for k, v in now.items() if v not in gone}
    known = {(p.get("node"), p.get("mode")) for p in one["portals"]}
    gates = [{**p, **{k: now[p[k]] for k in ("edge", "at_edge") if p.get(k) in now}} for p in two["portals"]
             if p["edge"] in now and (p.get("node"), p.get("mode")) not in known]
    both = {**one, "edges": one["edges"] + new, "nodes": one["nodes"] + [n for n in two["nodes"] if n["id"] not in nodes], "portals": one["portals"] + gates}
    return network(both, *more[1:])


def outline(worlds):
    """The edge of all together."""
    g = shapely.union_all([w.own.buffer(2) for w in worlds]).buffer(-2)
    return max(shapely.get_parts(g), key=lambda p: p.area)


def opened(d, first=0):
    """A world as the plan names it. first: the number its first building has in the whole."""
    f = Path(d["world"])
    idx = index(f)
    return SimpleNamespace(folder=f, idx=idx, W=idx["world"], own=Polygon(idx["polygon_en"]), mark=d.get("mark", ""), first=first, graph=Path(d["graph"]),
                           count=len(json.loads(Path(d["buildings"]).read_text())["buildings"]), extras=Path(d["extras"]) if d.get("extras") else None)


def roads(worlds, ways, edge, out, say=print):
    """vehicles.json and transit.json: cars, trams, trains and buses on the networks of all as one."""
    from v2.config import params
    from v2.data.scene.access import way_tags
    from v2.layers import data
    sc = SimpleNamespace(graph=network(*(json.loads(w.graph.read_text()) for w in worlds)), polygon=edge)
    write_json(out / "vehicles.json", data.vehicles_data(sc, way_tags(json.loads(Path(ways).read_text())["elements"]),
                                                         json.loads((worlds[0].folder / "vehicles.json").read_text())["closed"]))
    say("ways", len(sc.graph["edges"]))
    sc.transit = timetable(sc.graph, ways, edge)
    write_json(out / "transit.json", data.transit_data(sc, params()["transit"]))
    say("timetable", len(sc.transit["shapes"]))


def join(what, out, log=print):
    t0 = time.time()
    say = lambda *s: log(f"[{time.time() - t0:5.0f} s]", *s)                                            # noqa: E731
    worlds = [opened(what["city"])]
    for d in what["others"]:
        if not (len(d["mark"]) == 1 and d["mark"].islower()) or d["mark"] in [w.mark for w in worlds]:
            raise ValueError("a world's mark is a small letter of its own")
        worlds.append(opened(d, worlds[-1].first + worlds[-1].count))
    first, *others = worlds
    a, A, WA = first.folder, first.idx, first.W
    out.mkdir(parents=True, exist_ok=True)
    for f in a.rglob("*"):                                          # all of the city's, as it is
        r = f.relative_to(a)
        if f.is_file() and (r.parts[0] in ("blocks", "plan", "info") or f.name.removesuffix(".z") in ("models.json", "models.bin", "events.json", "info.json")):
            link(f, out / r)
    say("the city's files")
    plan = {**WA["plan"], "tiles": {z: dict(t) for z, t in WA["plan"]["tiles"].items()}}
    blocks, trees = list(WA["blocks"]), {k: list(v) for k, v in WA["trees"].items()}
    far = {**WA["far"], "blocks": list(WA["far"]["blocks"]), "trees": {k: list(v) for k, v in WA["far"]["trees"].items()}}
    shares = json.loads((a / "far_shares.json").read_text())
    for w in others:
        P = w.W["plan"]
        if any(WA["plan"][k] != P[k] for k in ("tile_px", "side_m", "u0", "k_step")):
            raise ValueError("the ground tiles are not of one cut")
        if P["levels"] < plan["levels"]:
            say(f"NOTE: {w.mark}: the ground has {P['levels']} levels, the city's {plan['levels']}: from further off it is not drawn (a small area's, for a trial)")
        for f in (w.folder / "plan").glob("*/*_*.*"):
            name, rest = f.name.split(".", 1)
            if int(f.parent.name) <= plan["levels"]:
                link(f, out / "plan" / f.parent.name / f"{name}{w.mark}.{rest}")
        for z, t in P["tiles"].items():
            if int(z) <= plan["levels"]:
                plan["tiles"][z].update({name + w.mark: has for name, has in t.items()})
        take = lambda bs, w=w: [block_files(x, w.folder / "blocks", out / "blocks", w.first, w.mark) for x in bs]                       # noqa: E731
        blocks += take(w.W["blocks"])
        far["blocks"] += take(w.W["far"]["blocks"])
        for to, of in ((trees, w.W["trees"]), (far["trees"], w.W["far"]["trees"])):
            for k in to:
                to[k] += take(of.get(k, []))
        shares.update({k + w.mark: v for k, v in json.loads((w.folder / "far_shares.json").read_text()).items()})
        say("ground tiles and blocks of", w.mark)
    write_json(out / "far_shares.json", shares)
    with tempfile.TemporaryDirectory(dir=out) as t:
        high = terrain(worlds, out, Path(t))
        say("terrain", high["width"], "x", high["height"])
    with tempfile.TemporaryDirectory(dir=out) as t:
        light = shadow(worlds, out, Path(t))
        say("shadow map")
    stream = flow(worlds, out)
    grid, count = windows(worlds, out)
    (out / "lamps.bin").write_bytes(b"".join((w.folder / "lamps.bin").read_bytes() for w in worlds))
    say("water, night")
    edge = outline(worlds)
    roads(worlds, what["ways"], edge, out, say)
    labels, tubes, known, theirs = [], [], set(), before(worlds)
    for w, g in zip(worlds, theirs):
        labels += [x for x in json.loads((w.folder / "labels.json").read_text()) if not g.contains(shapely.Point(x["e"], x["n"]))]
        for x in json.loads((w.folder / "tunnels.json").read_text())["tubes"]:
            k = json.dumps(x, sort_keys=True)
            if k not in known and (w is first or x.get("kind") != "casemate"):
                known.add(k)
                tubes.append(x)
    write_json(out / "labels.json", labels)
    deep = [f([A["tunnels"]["depth_cm"][i], *(w.idx["tunnels"]["depth_cm"][i] for w in others if w.idx["tunnels"]["tubes"])]) for i, f in enumerate((min, max))]
    write_json(out / "tunnels.json", {**json.loads((a / "tunnels.json").read_text()), "depth_cm": deep, "tubes": tubes})
    march = A["config"]["march"]
    idx = {**A, "extent_px": [f(w.idx["extent_px"][i] for w in worlds) for i, f in enumerate((min, min, max, max))], "light": light, "flow": stream,
           "polygon_en": [[round(v, 2) for v in p] for p in edge.exterior.coords],
           "night": {**A["night"], "grid": grid, "windows": count, "lamps": sum(w.idx["night"]["lamps"] for w in worlds)},
           "config": {**A["config"], "march": {**march, "bias_m": max(march["bias_m"], *(light["encoding"][k] for k in UNITS))}},
           "tunnels": {**A["tunnels"], "depth_cm": deep, "tubes": len(tubes)},
           "world": {**WA, "plan": plan, "height": high, "z": [f(w.W["z"][i] for w in worlds) for i, f in enumerate((min, max))], "blocks": blocks, "trees": trees, "far": far,
                     "joined": [{"world": w.folder.name, "mark": w.mark, "buildings_from": w.first} for w in worlds]}}
    for f in ("transit.json", "vehicles.json", "labels.json", "tunnels.json"):
        if f in light_files.PACKED:
            light_files.deflated(out / (f + ".z"), light_files.PACKED[f](json.loads((out / f).read_text())))
        else:
            (out / (f + ".z")).write_bytes(zlib.compress((out / f).read_bytes(), 9))
    light_files.lanes(out)
    write_json(out / "index.json", idx)
    light_files.deflated(out / "index.json.z", idx)
    if all(w.extras for w in worlds):
        to = out.parent / "extras" / out.name
        extras(worlds, to, out.name)
        write_json(out.parent / "extras" / "current.json", {"folder": to.name})
    write_json(out.parent / "current.json", {"folder": out.name})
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
    ap.add_argument("plan", type=Path)
    ap.add_argument("out", type=Path)
    a = ap.parse_args(argv)
    join(json.loads(a.plan.read_text()), a.out, lambda *s: print(*s, flush=True))


if __name__ == "__main__":
    main()
