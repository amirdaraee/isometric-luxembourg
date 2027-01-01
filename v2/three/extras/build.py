"""Makes an area's extras (spec: v2/docs/specs/extras.md)."""
from __future__ import annotations

import argparse
import hashlib
import json
import time
import zlib
from pathlib import Path

import numpy as np
import shapely

from v2.config import area_geojson, v2_data
from v2.data.scene.water import load_polygons
from v2.layers.common import CLASS
from v2.three import world
from v2.three.bake import VERTEX, write_deflated, write_json
from v2.three.export import newest, write_pieces
from v2.three.extras import open_roofs, osm
from v2.three.extras import glass
from v2.three.extras.airport import airport
from v2.three.extras.findel import findel
from v2.three.extras.ground import Ground
from v2.three.extras.halls import airport_halls
from v2.three.extras.lines import street_lines
from v2.three.extras.places import public_places
from v2.three.extras import carparks, farm_models, farms, planes, signals
from v2.three.extras.shapes import Shapes
from v2.three.extras.shops import shopping_streets
from v2.three.extras.stands import apron_life
from v2.three.extras.trains import standing_trains
from v2.three.extras.towers import water_towers

SCENE_OF = {"city": "commune"}                 # the world whose scene has another area's name


class Job:
    """What the makers share: the world, its ground, the scene's lists and the open data."""

    def __init__(self, area, fetch=False):
        self.root = v2_data() / area / "three"
        self.world = self.root / json.loads((self.root / "current.json").read_text())["folder"]
        self.index = json.loads((self.world / "index.json").read_text())
        self.W = self.index["world"]
        self.scene_area = SCENE_OF.get(area, area)
        self.ground = Ground(self.world)
        self.buildings_file = newest(self.scene_area, "scene_buildings", "buildings.json")
        self.buildings = json.loads(self.buildings_file.read_text())["buildings"]
        self.graph = json.loads(newest(self.scene_area, "scene_transport", "graph.json").read_text())
        raw = v2_data() / area / "extras-raw"
        kept, land = sorted(raw.glob("osm-*.json")), sorted(raw.glob("land-*.json"))
        if fetch or not kept or not land:
            g = max(shapely.get_parts(shapely.geometry.shape(area_geojson(self.scene_area)["features"][0]["geometry"])), key=lambda p: p.area)
            ring = g.buffer(0.002).simplify(0.0008).exterior.coords
            for name, what, there in (("osm", osm.WHAT, kept), ("land", osm.LAND, land)):
                if fetch or not there:
                    osm.fetch([(x, y) for x, y in ring], raw / f"{name}-{time.strftime('%Y-%m-%d')}.json", what)
            kept, land = sorted(raw.glob("osm-*.json")), sorted(raw.glob("land-*.json"))
        self.raw, self.raw_land = kept[-1], land[-1]
        self.osm, self.land = osm.Osm(self.raw), osm.Osm(self.raw_land)
        wet = load_polygons(newest(self.scene_area, "scene_water", "water.json"))
        self.water = shapely.union_all([w[0] if isinstance(w, tuple) else w for w in wet])
        self.outline = shapely.Polygon(self.index["polygon_en"])
        self.shapes, self.far, self.edits, self.said = Shapes(), Shapes(), [self.taken], {}
        self.at = []                                                        # what is where, for whoever checks the pictures
        self.gone = set()                                                   # buildings something else stands in the place of

    def taken(self, t, origin):
        return np.isin(t["ext"][:, 0, 0].astype(int), list(self.gone)) & (t["meta"][:, 0, 0] == world.L["buildings"])

    def footprints(self):
        return [open_roofs.footprint(b) for b in self.buildings]

    def trees(self):
        """Where trees stand, and how wide their crowns are."""
        with np.load(newest(self.scene_area, "scene_trees", "trees.npz")) as z:
            return np.column_stack([z["e"], z["n"], z["crown_r"]])

    def inside(self, found):
        return [f for f in found if self.outline.contains(f[2].representative_point())]

    def roofs_of(self, blocks):
        """Each building's roof as triangles in the world (for what must reach it), of some of the world's blocks."""
        out = {}
        for b in blocks:
            t = read(self.world, b)
            t = t[t["meta"][:, 0, 2] == CLASS["roof"]]
            P, o = t["pos"].astype(float) + [*b["o"], 0], t["ext"][:, 0, 0].astype(int)
            for r in np.split(np.argsort(o, kind="stable"), np.flatnonzero(np.diff(np.sort(o))) + 1) if len(o) else []:
                out.setdefault(int(o[r[0]]), []).append(P[r])
        return {k: np.concatenate(v) for k, v in out.items()}


def read(folder, b):
    return np.frombuffer(zlib.decompress((folder / "blocks" / f"{b['f']}.v").read_bytes()), VERTEX).reshape(-1, 3)


def stations(J):
    """Roofs on columns, and platforms under them."""
    rail = J.inside(J.osm.where(lambda t: t.get("railway") == "platform" and t.get("tram") != "yes" and t.get("funicular") != "yes" and t.get("bus") != "yes"))
    tram = J.inside(J.osm.where(lambda t: t.get("railway") == "platform" and t.get("tram") == "yes"))
    wide = lambda g, m: g if g.area > 1 else g.buffer(m, cap_style="flat")                                      # noqa: E731 (mapped as a line: its middle)
    rail, tram = [wide(g, 2.0) for *_, g in rail if g.length > 20], [wide(g, 1.6) for *_, g in tram if g.length > 12]
    roofs = [g for _, t, g in J.inside(J.osm.where(lambda t: t.get("building") in ("roof", "canopy", "carport") or t.get("building:part") == "roof")) if g.area > 4]
    O = open_roofs.OpenRoofs(J.buildings, J.ground, rail, roofs)
    at = {j: O.foot[j] for j in O.walls}
    touched = [b for b in J.W["blocks"] if b["f"].startswith("b_") and any(g.intersects(shapely.box(b["o"][0] + b["lo"][0] - 1, b["o"][1] + b["lo"][1] - 1, b["o"][0] + b["hi"][0] + 1, b["o"][1] + b["hi"][1] + 1)) for g in at.values())]
    # ways down to the subways: in the middle of a platform, the lower end last
    down, wells, tops = [], [], []
    for _, t, g in J.inside(J.osm.where(lambda t: t.get("highway") == "steps")):
        if g.geom_type == "LineString" and t.get("incline") in ("up", "down") and ("-" in t.get("level", "") or "-" in t.get("layer", "") or t.get("tunnel", "no") != "no"):
            down.append(g if t["incline"] == "down" else g.reverse())
    for g in rail:
        mine = [s for s in down if g.contains(s.interpolate(0.5, normalized=True))]
        tops.append(open_roofs.platform(J.shapes, g, J.ground, keep=shapely.union_all([s.buffer(1.3) for s in mine]) if mine else None))
        for s in mine:
            open_roofs.stairs(J.shapes, s, g, tops[-1])
        wells += mine
    for g in tram:
        open_roofs.platform(J.shapes, g, J.ground, tram=True)
    own, posts, floors = J.roofs_of(touched), 0, []
    for j in O.walls:
        if j not in own:
            continue
        high = open_roofs.roof(J.shapes, O, j, own[j])
        if high is None:
            continue
        for g in O.under[j]:
            k = next((i for i, r in enumerate(rail) if r is g), None)
            base = tops[k] if k is not None else None
            if base is None and (part := O.foot[j].intersection(g)).area > 20:
                base = open_roofs.floor(J.shapes, part, J.ground)
                if base:
                    floors.append(part)
            posts += open_roofs.columns(J.shapes, O.foot[j].intersection(g), high, base or J.ground.at)
    # the dark mouths the world has where a path goes under a platform: a stair, or nothing, is there now
    over = shapely.union_all([g.buffer(0.5) for g in [*rail, *floors]])
    shapely.prepare(over)

    def mouths(t, origin):
        c = t["pos"].astype(float).mean(1) + origin
        return (t["meta"][:, 0, 2] == CLASS["portal"]) & (t["meta"][:, 0, 0] == world.L["transport"]) & shapely.contains_xy(over, c[:, 0], c[:, 1])

    J.edits += [O.drop, mouths]
    J.said["stations"] = {"platforms": len(rail), "tram platforms": len(tram), "stairs": len(wells), "open roofs": len(O.walls), "walls that are none": sum(map(len, O.walls.values())), "columns": posts, "floors": len(floors)}
    return O


def edited(J, folder):
    """The world's blocks with something taken out: their vertices in `folder`, their records, and the far blocks' shares anew."""
    out, shares = {}, None
    f = J.world / "far_shares.json"
    old = json.loads(f.read_text()) if f.exists() else {}
    for b in [*J.W["blocks"], *J.W.get("far", {}).get("blocks", [])]:
        if not b["f"].startswith(("b_", "s_", "far_")):
            continue
        t = read(J.world, b)
        gone = np.zeros(len(t), bool)
        for e in J.edits:
            gone |= e(t, np.array([*b["o"], 0.0]))
        if not gone.any():
            continue
        runs, n = [], 0
        for a, c in b["runs"]:
            k = int((~gone[a // 3:(a + c) // 3]).sum()) * 3
            runs.append([n, k])
            n += k
        write_deflated(folder / f"{b['f']}.v", t[~gone])
        out[b["f"]] = {"n": n, "runs": runs}
        if b["f"] in old:
            shares, at, s = shares or {}, 0, []
            for cell, c in old[b["f"]]:
                s.append([cell, int((~gone[at // 3:(at + c) // 3]).sum()) * 3])
                at += c
            shares[b["f"]] = [q for q in s if q[1]]
    return out, shares or {}


MAKERS = [stations, water_towers, public_places, shopping_streets, street_lines, standing_trains, findel, airport_halls, airport, apron_life, carparks.car_parks, farms.farms]


def main(argv=None):
    ap = argparse.ArgumentParser(prog="python -m v2.three.extras", description=__doc__)
    ap.add_argument("area")
    ap.add_argument("--fetch", action="store_true", help="ask OpenStreetMap anew")
    a = ap.parse_args(argv)
    t0 = time.time()
    J = Job(a.area, a.fetch)
    h = hashlib.sha256((J.world.name + J.buildings_file.parent.name).encode() + J.raw.read_bytes() + J.raw_land.read_bytes())
    for f in [*sorted(Path(__file__).parent.glob("*.py")), glass.FILE]:
        h.update(f.read_bytes())
    out = J.root / "extras" / h.hexdigest()[:12]
    for make in MAKERS:
        make(J)
        print(f"{make.__name__}: {J.said.get(make.__name__)} ({time.time() - t0:.0f} s)", flush=True)
    folder = out / "blocks"
    folder.mkdir(parents=True, exist_ok=True)
    pieces = world.Pieces()
    J.shapes.into(pieces)
    add = write_pieces(pieces, folder, "x")
    pieces = world.Pieces()                                                  # what is also seen from afar
    J.far.into(pieces)
    far = write_pieces(pieces, folder, "x_far")
    replace, shares = edited(J, folder)
    J.said["planes"] = planes.write(out, {**signals.KINDS, **carparks.KINDS, **farm_models.KINDS})
    J.said["signals"] = signals.write(J, out)
    J.said["parked"] = carparks.write(J, out)
    write_json(out / "farms.json", J.farms)
    write_json(out / "index.json", {"world": J.world.name, "osm": J.osm.date, "add": add, "far": far, "replace": replace, "shares": shares, "glass": glass.glass(J), "concrete": getattr(J, "concrete", []), "said": J.said})
    write_json(out / "places.json", J.at)
    write_json(out.parent / "current.json", {"folder": out.name})
    size = sum(f.stat().st_size for f in folder.iterdir())
    print(f"{out}: {len(add)} blocks, {sum(b['n'] for b in add) // 3} triangles, {len(replace)} of the world's edited, {size / 1e6:.1f} MB, {time.time() - t0:.0f} s")


