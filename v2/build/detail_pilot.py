"""Private, reversible V2 street-detail pilot (specs/layer-13-events.md)."""
from collections import Counter
import json
import math
from pathlib import Path
import zlib

import numpy as np
import shapely as sh

from v2.config import v2_data
from v2.config.camera import en_to_px
from v2.data.fetch.details import fetch
from v2.data.geo import area_polygon, lonlat_to_en
from v2.data.scene import buildings
from v2.data.scene.grid import Grid
from v2.data.scene.water import load_polygons
from v2.layers import events, models


def furniture():
    """Lengths in metres. Only known point locations get models."""
    metal, brass = (52, 69, 71), (187, 149, 78)
    wood, edge, stone = (171, 106, 60), (120, 71, 48), (177, 165, 146)
    box, ring = models.box, models.frustum
    seat = [box(x, 0, .41, .105, 1.8, .055, wood) for x in (-.18, -.06, .06, .18)]
    for y in (-.68, .68):
        seat += [box(0, y, .33, .54, .08, .08, metal)]
        seat += [box(x, y, 0, .07, .08, .35, metal) for x in (-.18, .18)]
    back = [box(-.23, y, .38, .065, .065, .53, metal) for y in (-.68, .68)]
    back += [box(-.20, 0, z, .065, 1.8, .115, wood if z > .7 else edge) for z in (.61, .76)]
    post = ring(0, 0, 0, .77, .077, .062, metal) + ring(0, 0, .68, .72, .072, .072, stone)
    bin_ = ring(0, 0, 0, .77, .19, .23, metal) + ring(0, 0, .77, .8, .2, .2, (31, 37, 39))
    bin_ += ring(0, 0, .8, .87, .24, .24, metal) + ring(0, 0, .871, .88, .16, .16, (26, 34, 36))
    tap = ring(0, 0, 0, .12, .31, .26, stone) + ring(0, 0, .12, 1.03, .15, .12, metal)
    tap += ring(0, 0, 1.03, 1.10, .17, .08, brass) + [box(.17, 0, .84, .2, .06, .06, brass)]
    tap += ring(.26, 0, .48, .55, .13, .23, stone) + ring(.26, 0, .55, .56, .19, .19, metal)
    return {"bench": seat + back, "backless": seat, "bollard": post, "waste_basket": bin_, "drinking_water": tap}


def read(p):
    return json.loads(p.read_text())


def direction(tags, pt, paths):
    """Use a mapped compass bearing, or face the nearest footpath."""
    bearing = tags.get("direction", "")
    try:
        deg = float(bearing)
        if math.isfinite(deg) and 0 <= deg <= 360:
            return 90 - deg
    except ValueError:
        pass
    if len(paths.geometries):
        q = sh.shortest_line(pt, paths.geometries[paths.nearest(pt)]).coords[-1]
        if .2 < pt.distance(sh.Point(q)) <= 10:
            return math.degrees(math.atan2(q[1]-pt.y, q[0]-pt.x))
    return -45.


def locations(elements, area):
    for el in sorted(elements, key=lambda x: x["id"]):
        if el["type"] != "node":
            continue
        tags = el.get("tags", {})
        if tags.get("access") in ("private", "no") or tags.get("indoor") == "yes" or tags.get("level", "0") != "0":
            continue
        e, n = lonlat_to_en(np.array([el["lon"]]), np.array([el["lat"]]))
        pt = sh.Point(round(float(e[0]), 2), round(float(n[0]), 2))
        if area.contains(pt):
            yield el["id"], tags, pt


def build(dest):
    if dest.exists():
        raise FileExistsError(dest)
    base = v2_data() / "test/release"
    src = base / read(base / "current.json")["folder"]
    release = read(src / "manifest.json")
    deps = release["deps"]
    scene = read(Path(deps["scene"]["folder"]) / "manifest.json")["deps"]
    def source(name):
        return Path(scene["scene_" + name]["folder"])
    area = area_polygon("test")
    footprints = list(buildings.footprints(buildings.load(source("buildings"))))
    blockers = sh.STRtree(footprints)
    water = sh.union_all(load_polygons(source("water") / "water.json"))
    ground = Grid.load(source("terrain") / "terrain.npz").sample
    stands = events.standing(events.height_map(Path(deps["layer_light"]["folder"])))
    with np.load(source("trees") / "trees.npz") as tree:
        trunks = np.c_[tree["e"], tree["n"]]
    roads, paths = [], []
    for edge in read(source("transport") / "graph.json")["edges"]:
        if edge["structure"] != "ground" or len(edge["en"]) < 2:
            continue
        line = sh.LineString(edge["en"])
        if edge["mode"] == "path":
            paths.append(line)
        elif edge["mode"] in ("road", "rail", "tram", "steps"):
            roads.append(line.buffer(edge["width"]/2 + .25))
    roads, paths = sh.STRtree(roads), sh.STRtree(paths)
    ev, catalog = read(src / "events.json"), read(src / "models.json")
    info = catalog["models"]
    binary = bytearray((src / "models.bin").read_bytes())
    original = len(binary)
    if catalog["vertex_floats"] != 10 or original % 40:
        raise ValueError("Unexpected V2 mesh layout")
    prior = ev["monuments"]["objects"] + ev["works"]["objects"] + ev["street"]["terraces"] + ev["street"]["awnings"]
    prior += [r for event in ev["events"] for r in event["objects"]]
    occupied = sh.STRtree([events.outline(info[i]["box"], x, y, math.degrees(a), s)
                           for i, x, y, z, a, col, s in prior])
    kinds = {}
    for kind, parts in furniture().items():
        mesh = models.mesh(parts)
        lo, hi = models.extent(mesh)
        kinds[kind] = len(info)
        info.append(dict(kind="street_" + kind, first=len(binary)//40, count=len(mesh),
                         size=(hi-lo).tolist(), colours=[], box=[lo.tolist(), hi.tolist()],
                         turns=[], cone=False, cast=None))
        binary.extend(mesh.astype("<f4").tobytes())
    points, murals, taken, why, rows = [], [], [], Counter(), []
    snapshot, _ = fetch()
    for osm, tags, pt in locations(read(snapshot)["elements"], area):
        if tags.get("artwork_type") in ("mural", "painting", "graffiti", "street_art", "mosaic"):
            dist = blockers.geometries[blockers.nearest(pt)].boundary.distance(pt)
            murals.append(dict(osm=osm, name=tags.get("name"), distance_m=round(dist, 2),
                               status="needs wall photo" if dist < 1 else "no matching wall"))
            continue
        kind = tags.get("amenity") or tags.get("barrier")
        if kind == "bench" and tags.get("backrest") == "no":
            kind = "backless"
        if kind not in kinds or tags.get("location") == "underground":
            continue
        i = kinds[kind]
        angle = direction(tags, pt, paths)
        g = events.outline(info[i]["box"], pt.x, pt.y, angle, 1)
        if len(roads.query(g, predicate="intersects")):
            why["on transport"] += 1
            continue
        if len(occupied.query(g.buffer(.25), predicate="intersects")):
            why["existing object"] += 1
            continue
        reason, z = events.refusal(g, blockers, trunks, water, area, [], taken, ground, stands)
        if reason or np.ptp(z) > .18:
            why[reason or "uneven ground"] += 1
            continue
        taken.append(g)
        h = round(float(z.max()), 2)
        rows.append([i, pt.x, pt.y, h, round(math.radians(angle), 5), -1, 1.])
        points.append(dict(osm=osm, kind=kind, px=[round(float(v)) for v in en_to_px(pt.x, pt.y, h)]))
    ev["street"]["furniture"] = rows
    report = dict(base=release["key"], added=Counter(x["kind"] for x in points), skipped=why,
                  murals=murals, models_bytes=len(binary)-original, monuments=len(ev["monuments"]["objects"]))
    dest.mkdir(parents=True)
    data = {"events.json": json.dumps(ev).encode(), "models.json": json.dumps(catalog).encode(),
            "models.bin": bytes(binary)}
    for f in src.iterdir():
        if f.name not in data and f.name.removesuffix(".z") not in data and f.name != "manifest.json":
            (dest / f.name).symlink_to(f.resolve())
    for name, blob in data.items():
        (dest / name).write_bytes(blob)
        (dest / (name+".z")).write_bytes(zlib.compress(blob, 9))
    (dest / "details.json").write_text(json.dumps(dict(report, points=points), indent=2))
    print(json.dumps(report, indent=2))


if __name__ == "__main__":
    import sys
    build(Path(sys.argv[1]))
