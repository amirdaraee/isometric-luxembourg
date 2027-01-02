"""Scene: water, where the map has a river as a line only (spec: v2/docs/specs/neighbours.md, rule 8).

OpenStreetMap draws a river's surface where someone has drawn it, and its middle line everywhere. In the city every river has a
surface; round it the Alzette above Hesperange and the Mamer have none for kilometres, and ended dead in a field.

This is the water stage (scene/water.py) with one rule more: what of a river has no surface gets one along its line, as wide as the
way says (width), or as the river is where it is drawn (the middle one of many places), or `else_m`. It is one shape with the
drawn surface it meets, so that no bank runs across the stream. Culverts stay as they are, and streams and ditches are lines."""
from __future__ import annotations

import json
from statistics import median

import shapely
from shapely.geometry import LineString, Polygon, box

from v2.data.geo import area_bbox_en
from v2.data.scene import water


def across(line, surface, step=40.0, reach=40.0):
    """How wide a surface is along a line, at places `step` metres apart."""
    out = []
    for s in range(int(step // 4), int(line.length), int(step)):
        p, q = line.interpolate(s), line.interpolate(s + 1)
        dx, dy = q.x - p.x, q.y - p.y
        cut = LineString([(p.x - reach * dy, p.y + reach * dx), (p.x + reach * dy, p.y - reach * dx)]).intersection(surface)
        out += [g.length for g in shapely.get_parts(cut) if g.distance(p) < 0.5][:1]
    return out


def shape(a):
    return shapely.union_all([Polygon(r[0], r[1:]).buffer(0) for r in a["rings"]])


def filled(w, widths, clip, else_m, least_m):
    """water.json with a surface for what of its rivers has none. widths: {osm: metres} of the ways that say it."""
    rivers = [x for x in w["lines"] if x["kind"] == "river" and not x["tunnel"]]
    areas = [(a, shape(a)) for a in w["areas"]]
    drawn = shapely.union_all([g for a, g in areas])
    lines = {x["osm"]: LineString(x["en"]).intersection(clip) for x in rivers}
    wide = {}
    for x in rivers:
        wide.setdefault(x["name"] or x["osm"], []).extend(across(lines[x["osm"]], drawn))
    new, said = [], {}
    for x in rivers:
        bare = lines[x["osm"]].difference(drawn)
        if bare.length < least_m:
            continue
        name = x["name"] or x["osm"]
        m = widths.get(x["osm"]) or (round(median(wide[name]), 1) if wide[name] else else_m)
        new.append((name, bare.buffer(m / 2, cap_style="round")))
        said[name] = [round(said.get(name, [0])[0] + bare.length), m]
    kept = [a for a, g in areas]
    for name in sorted({n for n, g in new}):
        g = shapely.union_all([g for n, g in new if n == name])
        while True:                                                     # (the drawn surfaces it meets, and those they meet, are one river)
            met = [(a, h) for a, h in areas if a in kept and a["kind"] in ("river", "riverbank") and h.intersects(g)]
            if not met:
                break
            g = shapely.union_all([g, *(h for _, h in met)])
            kept = [a for a in kept if all(a is not b for b, _ in met)]
        g = g.intersection(clip)
        kept.append({"osm": f"line/{name}", "kind": "river", "name": name, "rings": water.rings_of(g), "area_m2": round(g.area, 1)})
    return {**w, "areas": kept}, said


def metres(text):
    try:
        return float(str(text).replace("m", "").replace(",", ".").strip())
    except ValueError:
        return None


def build(ctx):
    got = water.build(ctx)
    w = json.loads((ctx.out / "water.json").read_text())
    ground = json.loads((ctx.dep("fetch_osm_ground") / "ground.json").read_text())
    widths = {f"way/{el['id']}": metres(el["tags"]["width"]) for el in ground["elements"] if el["type"] == "way" and "width" in el.get("tags", {}) and "waterway" in el["tags"]}
    w, said = filled(w, widths, box(*area_bbox_en(ctx.area, 300)), ctx.params["else_m"], ctx.params["least_m"])
    ctx.write_json("water.json", w)
    return {**got, "areas": len(w["areas"]), "given a surface (m, width)": said}


def stage(stages, params):
    """The build's stages with this one in the place of scene/water.py's."""
    from dataclasses import replace
    s = stages["scene_water"]
    return {**stages, "scene_water": replace(s, fn=build, params=params, code=tuple(s.code) + ("v2.data.scene.water",))}
