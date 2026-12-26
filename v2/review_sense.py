"""The anomaly list as a page to look at: python -m v2.review_sense <area> [--port 5184] (spec: v2/docs/specs/sense.md)."""
from __future__ import annotations

import argparse
import html
import json

from v2.config import v2_data

CSS = """body{font:16px/1.5 system-ui,sans-serif;margin:0 auto;max-width:60rem;padding:2rem 1rem;background:#fbf6ec;color:#2c2a33}
h1{font-size:1.6rem}h2{font-size:1.1rem;margin-top:2rem}table{border-collapse:collapse;width:100%}
td,th{text-align:left;padding:.35rem .6rem;border-bottom:1px solid #ddd2bd}a{color:#1f5f8b}.wrap{overflow-x:auto}"""
SIZE = {"a wall facing into its house": "m2", "a blank front on a street": "m2", "a viaduct through a house": "m2", "a house sunk in the ground": "of its sides"}


def page(area, found, port):
    kinds = {}
    for x in found:
        kinds.setdefault(x["what"], []).append(x)
    out = [f"<!doctype html><html lang=en><meta charset=utf-8><meta name=viewport content='width=device-width'><title>Oddities: {area}</title>"
           f"<style>{CSS}</style><h1>Oddities found in the area \"{area}\"</h1><p>{len(found)} places. Each link opens the map there; the viewer must be running "
           f"(<code>python -m v2.view {area} --port {port}</code>).</p>"]
    for what, xs in kinds.items():
        out.append(f"<h2>{html.escape(what[0].upper() + what[1:])} ({len(xs)})</h2><div class=wrap><table><tr><th>Place<th>Size<th>Id</tr>")
        for x in xs:
            u = f"http://localhost:{port}/?nosim&date=2026-07-10&hour=13&z=3&x={x['at'][0]}&y={x['at'][1]}&heading=0"
            out.append(f"<tr><td><a href='{html.escape(u)}'>{x['at'][0]}, {x['at'][1]}</a><td>{x['size']} {SIZE.get(x['what'], 'm')}<td><code>{html.escape(x['id'])}</code></tr>")
        out.append("</table></div>")
    return "\n".join(out)


def main():
    a = argparse.ArgumentParser()
    a.add_argument("area")
    a.add_argument("--port", type=int, default=5184)
    a = a.parse_args()
    r = v2_data() / a.area / "check_sense"
    found = json.loads((r / json.loads((r / "current.json").read_text())["folder"] / "review.json").read_text())
    f = v2_data() / "review" / f"sense-{a.area}.html"
    f.parent.mkdir(parents=True, exist_ok=True)
    f.write_text(page(a.area, found, a.port))
    print(f)


if __name__ == "__main__":
    main()
