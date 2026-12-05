"""Fetch, once: each landmark's official website and its Wikidata item (the owner, 4 Dec 2026: on a famous building
"a box ... with information, website, picture and other good stuff"; asked, they chose the information downloaded
and kept). v1's landmarks (web/public/data/landmarks.json) have a text, photographs with their credits and a
Wikipedia page each, and no website: Wikipedia gives each page's Wikidata item, and Wikidata its official website
(P856, CC0). Written to v2/data/structures/landmark_sites.json, which is kept in the repository.

    python -m v2.data.fetch.landmark_sites
"""
from __future__ import annotations

import json
import urllib.parse
import urllib.error
import urllib.request

from v2.config import REPO

UA = "Mozilla/5.0 (compatible; map-build)"
OUT = REPO / "v2/data/structures/landmark_sites.json"


def get(url: str) -> dict:
    """A JSON answer; asked to wait (429), it waits and asks again, a few times, slowly."""
    import time
    for k in range(4):
        time.sleep(2 + 20 * k)
        try:
            with urllib.request.urlopen(urllib.request.Request(url, headers={"User-Agent": UA}), timeout=60) as r:
                return json.loads(r.read())
        except urllib.error.HTTPError as e:
            if e.code != 429 or k == 3:
                raise
    raise RuntimeError("unreachable")


def main():
    L = json.loads((REPO / "web/public/data/landmarks.json").read_text())
    by_title = {}                                     # (language, title) -> slug
    for l in L:
        u = l.get("wikipedia") or ""
        if ".wikipedia.org/wiki/" in u:
            lang = u.split("//", 1)[1].split(".", 1)[0]
            by_title[(lang, urllib.parse.unquote(u.split("/wiki/", 1)[1]).replace("_", " "))] = l["slug"]
    qid = {}
    for lang in sorted({k[0] for k in by_title}):
        titles = [t for (lg, t) in by_title if lg == lang]
        for i in range(0, len(titles), 50):
            q = urllib.parse.urlencode({"action": "query", "prop": "pageprops", "ppprop": "wikibase_item", "redirects": 1,
                                        "titles": "|".join(titles[i:i + 50]), "format": "json"})
            d = get(f"https://{lang}.wikipedia.org/w/api.php?" + q)["query"]
            back = {r["to"]: r["from"] for r in d.get("redirects", []) + d.get("normalized", [])}
            for p in d["pages"].values():
                t = p.get("title", "")
                t0 = back.get(back.get(t, t), back.get(t, t))
                if "pageprops" in p and (lang, t0) in by_title:
                    qid[by_title[(lang, t0)]] = p["pageprops"]["wikibase_item"]
    sites = {}
    ids = sorted(set(qid.values()))
    for i in range(0, len(ids), 50):
        q = urllib.parse.urlencode({"action": "wbgetentities", "ids": "|".join(ids[i:i + 50]), "props": "claims", "format": "json"})
        ents = get("https://www.wikidata.org/w/api.php?" + q)["entities"]
        for k, e in ents.items():
            c = e.get("claims", {}).get("P856", [])
            v = [x["mainsnak"]["datavalue"]["value"] for x in c if x["mainsnak"].get("datavalue")]
            if v:
                sites[k] = v[0]
    out = {"about": "Each landmark's Wikidata item and official website (P856), by its v1 slug; fetched by "
                     "v2/data/fetch/landmark_sites.py from Wikipedia (page props) and Wikidata (CC0).",
           "by_slug": {s: {"wikidata": q, **({"website": sites[q]} if q in sites else {})} for s, q in sorted(qid.items())}}
    OUT.write_text(json.dumps(out, ensure_ascii=False, indent=1) + "\n")
    print(len(L), "landmarks,", len(qid), "items,", len(sites), "websites")


if __name__ == "__main__":
    main()
