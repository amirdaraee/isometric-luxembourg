"""Fetch: OSM's statues, memorials, monuments and obelisks (for the monuments that stand on the map, layer 13).

The owner, 3 Dec 2026: "the golden lady is missing", "the statues in luxembourg city are missing". The map's data
held ways and shops, and of the things that stand in a square only what a shop's or an amenity's tag happened to
carry.

And the flagpoles (the owner, 4 Dec 2026: "there is a big luxembourg flag somewhere, add it")."""
from __future__ import annotations

QUERY = """[out:json][timeout:300][bbox:{bbox}];
(
 nwr["historic"~"^(memorial|monument|statue)$"];
 nwr["tourism"="artwork"];
 nwr["man_made"="obelisk"];
 nwr["man_made"="flagpole"];
);
out center tags;"""


def fetch_osm_monuments(ctx):
    """OSM memorials, monuments, statues, artworks and obelisks, each with its middle (Overpass, ODbL), over the
    commune."""
    from v2.data.fetch import overpass
    from v2.data.geo import area_bbox_lonlat
    p = ctx.params
    bbox = area_bbox_lonlat(p["extent_area"], p["margin_m"])
    q = QUERY.format(bbox=overpass.bbox_str(bbox))
    d = overpass.run(q)
    d["query"] = q
    ctx.write_json("monuments.json", d)
    n = {}
    for el in d["elements"]:
        t = el.get("tags", {})
        k = t.get("memorial") or t.get("artwork_type") or t.get("historic") or t.get("man_made") or "-"
        n[k] = n.get(k, 0) + 1
    return {"elements": len(d["elements"]), "by_kind": n, "osm_timestamp": d.get("osm3s", {}).get("timestamp_osm_base")}
