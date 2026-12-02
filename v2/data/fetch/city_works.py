"""Fetch: the city's road works and digs (Ville de Luxembourg, Service Topographie et géomatique, "Trafic info").

The layers behind the city's map of works in progress (maps.vdl.lu, "Chantiers en cours" and "Fouilles"). They are
published for consultation and state no licence; they are used by the owner's decision (2 Dec 2026). The list is
the city's of one day (the snapshot), as the map's own data is of its day."""
from __future__ import annotations

import datetime
import json
import urllib.parse

from v2.config import params


def city_works_params(area: str) -> dict:
    return dict(params()["fetch"]["city_works"])


def _day(ms):
    return datetime.datetime.fromtimestamp(ms / 1000, datetime.timezone.utc).date().isoformat() if ms else None


def _all(url, layer, get):
    """Every feature of a layer, in LUREF metres, a page at a time."""
    out, offset = [], 0
    while True:
        q = urllib.parse.urlencode({"where": "1=1", "outFields": "*", "returnGeometry": "true", "outSR": 2169,
                                    "orderByFields": "OBJECTID", "resultOffset": offset, "f": "json"})
        d = json.loads(get(f"{url}/{layer}/query?{q}", headers={"User-Agent": "Mozilla/5.0 (compatible; map-build)"}))
        if "error" in d:
            raise RuntimeError(f"city works, layer {layer}: {d['error']}")
        got = d.get("features", [])
        out += got
        offset += len(got)
        if not got or not d.get("exceededTransferLimit"):
            return out


def parse(works, digs):
    """The two layers' features as the build keeps them: a work with its outline's rings, a dig with its point."""
    W, D = [], []
    for f in works:
        a, g = f["attributes"], f.get("geometry") or {}
        rings = [[[round(x, 2), round(y, 2)] for x, y in r] for r in g.get("rings", []) if len(r) >= 4]
        if rings:
            W.append({"id": a["ROAD_WORK_ID"], "what": (a.get("OBJECTIVE") or "").strip(), "by": (a.get("ENTREPRISE_TRAVAUX") or "").strip(),
                      "quarter": (a.get("FK_QUART_NAME") or "").strip(), "streets": (a.get("STREET_TYPICAL_NAME_LIST") or "").strip(),
                      "from": _day(a.get("START_DATE")), "to": _day(a.get("END_DATE")), "rings": rings})
    for f in digs:
        a, g = f["attributes"], f.get("geometry") or {}
        if g.get("x") is not None:
            D.append({"id": a["ID"], "what": (a.get("DESCRIPTION") or "").strip(), "address": " ".join((a.get("ADDRESS") or "").split()),
                      "quarter": (a.get("FK_QUART_NAME") or "").strip(), "from": a.get("DATE_START"), "to": a.get("DATE_END"),
                      "e": round(g["x"], 2), "n": round(g["y"], 2)})
    return sorted(W, key=lambda w: w["id"]), sorted(D, key=lambda d: d["id"])


def fetch_city_works(ctx):
    """city_works.json: the works in progress (outlines) and the digs (points) of the whole city on the snapshot
    day, in LUREF metres."""
    from v2.data.fetch.http import get
    p = ctx.params
    W, D = parse(_all(p["url"], p["works_layer"], get), _all(p["url"], p["digs_layer"], get))
    ctx.log(f"city works: {len(W)} works, {len(D)} digs")
    (ctx.out / "city_works.json").write_text(json.dumps({"source": p["url"], "snapshot": p["snapshot"], "works": W, "digs": D}, ensure_ascii=False))
    return {"works": len(W), "digs": len(D)}
