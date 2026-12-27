"""Private detail pilot, supplementary OSM features (specs/layer-13-events.md)."""
import json

from v2.config import raw_dir
from v2.data.fetch import overpass
from v2.data.geo import area_bbox_lonlat

QUERY = """[out:json][timeout:180][bbox:{bbox}];
(
 nwr["amenity"~"^(bench|fountain|drinking_water|public_bookcase|bicycle_parking|shelter|waste_basket)$"];
 nwr["artwork_type"];
 nwr["tourism"="artwork"];
 nwr["memorial"~"^(bust|statue|plaque)$"];
 nwr["historic"~"^(statue|monument|memorial)$"];
 nwr["barrier"~"^(hedge|fence|bollard)$"];
 nwr["outdoor_seating"]["outdoor_seating"!="no"];
);
out body geom;"""


def fetch(*, offline=False):
    path = raw_dir() / "osm" / "v2-street-details.json"
    query = QUERY.format(bbox=overpass.bbox_str(area_bbox_lonlat("commune", 100)))
    if path.exists():
        data = json.loads(path.read_text())
        if data.get("query") != query:
            raise ValueError("Different query in existing snapshot")
    elif offline:
        raise FileNotFoundError(path)
    else:
        data = overpass.run(query, tries=2)
        data["query"] = query
    if data.get("remark") or not data.get("elements"):
        raise ValueError("Incomplete OSM response")
    if not path.exists():
        path.parent.mkdir(parents=True, exist_ok=True)
        tmp = path.with_suffix(".part")
        tmp.write_text(json.dumps(data))
        tmp.rename(path)
    return path, len(data["elements"])


if __name__ == "__main__":
    print(fetch())
