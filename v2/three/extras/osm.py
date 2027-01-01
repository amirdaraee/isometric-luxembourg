"""The open data the extras are made of: OpenStreetMap (ODbL), fetched once and kept with its date."""
from __future__ import annotations

import json
import time
import urllib.parse

import shapely
from shapely.geometry import LineString, Point, Polygon
from shapely.ops import polygonize, unary_union

from v2.data.fetch.http import get
from v2.data.fetch.overpass import ENDPOINTS
from v2.data.geo import lonlat_to_en

WHAT = """wr["building"~"^(roof|canopy|carport|train_station)$"]; wr["building:part"="roof"]; nwr["railway"="platform"]; nwr["public_transport"="platform"];
nwr["amenity"~"^(shelter|fuel|police|hospital|clinic|fire_station|theatre|cinema|library|arts_centre|townhall|courthouse|university|marketplace|fountain|embassy|bank|cafe|restaurant|bar|pub|fast_food|pharmacy|post_office|bench)$"];
nwr["man_made"~"^(water_tower|storage_tank|flagpole)$"]; nwr["leisure"~"^(stadium|garden|park|pitch|track|sports_centre|swimming_pool|playground)$"]; nwr["shop"]; nwr["tourism"~"^(museum|gallery|attraction|artwork|hotel)$"];
nwr["office"~"^(government|diplomatic|international_organization)$"]; nwr["government"]; nwr["historic"]; nwr["emergency"~"^(landing_site|ambulance_station)$"]; nwr["aeroway"];
node["highway"~"^(traffic_signals|crossing|stop|give_way|bus_stop)$"]; way["highway"="steps"]; way["railway"~"^(rail|tram)$"]; nwr["building"]["name"];"""

# a second list, kept in a file of its own: the car parks with the ways in and round them, and what the land is used for
LAND = """nwr["amenity"="parking"]; way["highway"]; nwr["landuse"~"^(residential|commercial|retail|industrial|education|institutional|religious|cemetery|farmland|meadow|farmyard|orchard|vineyard|greenhouse_horticulture|plant_nursery)$"];
nwr["aeroway"="terminal"]; nwr["natural"~"^(grassland|scrub|wood)$"];"""


def fetch(ring_ll, file, what=WHAT):
    """Everything `what` names inside a ring of (lon, lat), written to `file`."""
    poly = " ".join(f"{y:.5f} {x:.5f}" for x, y in ring_ll)
    ask = "".join(f'{p.strip()}(poly:"{poly}");' for p in what.replace("\n", " ").split(";") if p.strip())
    q = f"[out:json][timeout:300];({ask});out body geom;".encode()
    for i in range(4):
        try:
            d = json.loads(get(ENDPOINTS[i % 2], urllib.parse.urlencode({"data": q}).encode(), {"User-Agent": "map-build/1.0"}, timeout=400, tries=1))
            if d.get("elements") and "error" not in d.get("remark", ""):
                break
        except (OSError, RuntimeError, ValueError) as e:
            print("  asked again:", e, flush=True)
        time.sleep(20)
    else:
        raise SystemExit("OpenStreetMap did not answer")
    file.parent.mkdir(parents=True, exist_ok=True)
    file.write_text(json.dumps(d))
    return d


def _ring(g):
    return [lonlat_to_en(p["lon"], p["lat"]) for p in g if p]


def shape_of(e):
    """An element's place: a point, a line, or an area where its line closes."""
    if e["type"] == "node":
        return Point(lonlat_to_en(e["lon"], e["lat"]))
    t = e.get("tags", {})
    if e["type"] == "way":
        r = _ring(e["geometry"])
        area = len(r) > 3 and r[0] == r[-1] and not (t.get("area") == "no" or ("highway" in t and t.get("area") != "yes"))
        return shapely.make_valid(Polygon(r)) if area else LineString(r) if len(r) > 1 else Point(r[0])
    by = {k: [LineString(_ring(m["geometry"])) for m in e.get("members", []) if m.get("geometry") and len(m["geometry"]) > 1 and (m.get("role") == "inner") == k] for k in (False, True)}
    a, b = (unary_union(list(polygonize(unary_union(by[k])))) if by[k] else Polygon() for k in (False, True))
    return a.difference(b) if not b.is_empty else a


class Osm:
    def __init__(self, file):
        d = json.loads(file.read_text())
        self.date = d.get("osm3s", {}).get("timestamp_osm_base", "")
        self.all = [e for e in d["elements"] if e.get("tags")]

    def where(self, test):
        """(element, its tags, its place) of each that passes test(tags)."""
        out = []
        for e in self.all:
            if test(e["tags"]):
                g = shape_of(e)
                if not g.is_empty:
                    out.append((e, e["tags"], g))
        return out
