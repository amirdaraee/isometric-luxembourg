"""Scene: the openings of an area painted from its photos (spec: v2/docs/specs/photo-paint.md).

The paint (photopaint.py) already shows a front's windows, softly: the photos hold 10 cm a pixel. Here they get their
crisp drawing, at the places the evidence gives and nowhere else:
  1. a wall surveyed by hand (v2/data/structures/fronts_drawn.json) has the rows entered there;
  2. another wall has the openings the front reader is sure of (scene_openings, specs/front-reader.md), else the boxes
     the detector found on its photo (scene_wall_photos), one by one, a row's set to one sill, one head and one width;
     none is filled in;
     An entrance mapped in OSM keeps its door on such a wall;
  3. a wall with neither gets typical openings, each marked "guess" (the owner, 23 Dec 2026, of walls whose photo shows
     a roof, a tree or the road: "typical windows, marked"), by the best there is to go by (`guess`): "reader", what the
     front reader saw and was nearly sure of; "house", the rows and the window of the building's known walls; "rule",
     the facade rule's for a building of its height and kind. A party wall stays bare. A door or a shop front of the
     rule stays, as a guess, where no known opening stands in its place;
  4. a house the facade rule gave a door has one (`entrance`): where the known openings took its place, the opening
     seen at the foot of a street wall is the door ("seen"), else a clear place beside the windows gets one ("rule"),
     a guessed window or a part of a guessed shop front giving way. Only where all that fails does a known opening give
     way: an end of glass over the whole front, or a window over a high foot, which the door then reaches up to.
     A house with none of these has no door, and check_facades F8 counts it.
A dormer's window, a church's walls and a described landmark's keep what they have.

A surveyed row: {"kind", "v": [sill, head], "u": [centres], "w": width, ...}, metres in the wall's frame (facades
rule 1: u from the wall's left end seen from outside, v from its lowest point). kind: window, arch (a round head),
segment (a flat arch), shop, door, gate (an arched way), band (a glazed strip). Optional: "frame" and "stone" (palette
names under buildings), "bars" [upright, level], "surround" (m, 0 none), "head" (a lintel or cornice over it, m),
"sill" (m), "out" (how far before the wall the part it is on stands, m), "rail" (a balustrade's height, m), "glass" ("sky" or "dark").
kind "field": a plain part of the wall, {"r": [u0, v0, u1, v1], "colour"}: a cornice, a corner stone, a flower box, or
the wall's own colour ("wall") over what stood in front of it in the photo. Later rows lie over earlier ones.
kind "steps": a flight before the wall, {"u": centre, "w": width, "top": its height on the wall, "n": steps, "tread": m}; it is
built, not painted (layers/geometry.steps_mesh), and goes to the wall's "steps".
A wall's record gets "drawn": [{"r": [u0, v0, u1, v1], ...the row's look}], and "windows", "doors", "shopfronts" the
same rectangles by kind, so the night's lights are where the windows are; a surveyed one has "surveyed".
"""
from __future__ import annotations

import json

import numpy as np
from shapely.geometry import Polygon, box
from shapely.ops import unary_union

from v2.config import V2
from v2.data.scene.wallphotos import load_photos

DEFAULT = {"frame": "trim_white", "stone": None, "bars": [1, 1], "surround": 0.0, "head": 0.0, "sill": 0.0, "rail": 0.0, "glass": "sky"}
DOORS, SHOPS = ("door", "gate"), ("shop",)
OPENINGS = ("window", "band")                          # what the photos show, that may hold the door (rule 4)
BOX = {0: "window", 2: "window", 4: "window"}          # the detector's queries that are a window (params wall_photos.queries)


def survey() -> dict:
    return json.loads((V2 / "data" / "structures" / "fronts_drawn.json").read_text())["walls"]


def rows_of(entry, L):
    """A surveyed wall's openings: [{"r", "kind", ...look}]."""
    out = []
    for row in entry["rows"]:
        if row["kind"] == "steps":
            continue
        if row["kind"] == "field":
            r = row["r"]
            out.append({**DEFAULT, "kind": "field", "colour": row["colour"], **({"out": row["out"]} if "out" in row else {}),
                        "r": [round(float(x), 3) for x in (max(r[0], 0), max(r[1], 0), min(r[2], L), r[3])]})
            continue
        look = {**DEFAULT, **entry.get("look", {}), **{k: v for k, v in row.items() if k not in ("u", "v", "w")}}
        for u in row["u"]:
            r = [u - row["w"] / 2, row["v"][0], u + row["w"] / 2, row["v"][1]]
            if r[0] < 0.02 or r[2] > L - 0.02:
                raise ValueError(f"an opening outside its wall ({entry.get('name')}): {r} of {L:.2f}")
            out.append({"r": [round(float(x), 3) for x in r], **look})
    return out


def seen(boxes, L, H, least=0.16):
    """Rule 2: the detector's window boxes, the better of two that overlap, each row set straight."""
    W = sorted((b for b in boxes if b[5] in BOX and b[4] >= least and 0.45 < b[2] - b[0] < 3.2 and 0.6 < b[3] - b[1] < 4.2
                and b[0] > 0.05 and b[2] < L - 0.05 and b[1] > 0.3 and b[3] < H - 0.05), key=lambda b: -b[4])
    keep = []
    for b in W:
        a = (b[2] - b[0]) * (b[3] - b[1])
        for k in keep:
            i = max(0, min(b[2], k[2]) - max(b[0], k[0])) * max(0, min(b[3], k[3]) - max(b[1], k[1]))
            if i > 0.25 * min(a, (k[2] - k[0]) * (k[3] - k[1])):
                break
        else:
            keep.append(b)
    rows = []
    for b in sorted(keep, key=lambda b: b[1] + b[3]):
        for r in rows:
            m0, m1 = np.median([x[1] for x in r]), np.median([x[3] for x in r])
            if abs(b[1] - m0) < 0.45 and abs(b[3] - m1) < 0.45:
                r.append(b)
                break
        else:
            rows.append([b])
    out = []
    for r in rows:
        v0, v1 = (float(np.median([x[i] for x in r])) for i in (1, 3))
        w = float(np.median([x[2] - x[0] for x in r]))
        row = []
        for b in sorted(r):
            c = (b[0] + b[2]) / 2
            ww = w if abs((b[2] - b[0]) - w) < 0.35 * w else b[2] - b[0]
            # a box holds the frame's outer edge or a little more: the opening is a hand inside it
            q = [max(c - ww / 2 + 0.05, 0.03), v0 + 0.05, min(c + ww / 2 - 0.05, L - 0.03), v1 - 0.05]
            if row and q[0] < row[-1][2] + 0.06:         # the row's width would run two close ones together: a post between
                m = (max(q[0], row[-1][0]) + min(q[2], row[-1][2])) / 2
                row[-1][2], q[0] = m - 0.03, m + 0.03
            row.append(q)
        for q in row:
            if any(shared(q, x["r"]) > 0.05 for x in out):  # set straight, it runs into another row's: that one stays
                continue
            ww = q[2] - q[0] + 0.1
            out.append({"r": [round(float(x), 3) for x in q], "kind": "window", **DEFAULT,
                        "bars": [2 if ww > 1.9 else 1, 1 if (v1 - v0) > 1.3 * ww else 0]})
    return out


def shared(a, b) -> float:
    """What two rectangles share, of what they cover together."""
    i = max(0.0, min(a[2], b[2]) - max(a[0], b[0])) * max(0.0, min(a[3], b[3]) - max(a[1], b[1]))
    return i / max((a[2] - a[0]) * (a[3] - a[1]) + (b[2] - b[0]) * (b[3] - b[1]) - i, 1e-9)


def read(rec, L, H):
    """Rule 2, from the front reader: the openings of a wall it is sure of (openings.py "read")."""
    grown = [[b[0] - 0.05, b[1] - 0.05, b[2] + 0.05, b[3] + 0.05, max(b[4], 0.16), 0] for b in rec["boxes"]]
    out = seen(grown, L, H)
    for b in rec["boxes"]:                               # a glazed strip: wider than any window
        r = [max(b[0], 0.05), max(b[1], 0.3), min(b[2], L - 0.05), min(b[3], H - 0.05)]
        if b[2] - b[0] >= 3.1 and r[3] - r[1] > 0.5 and not any(x["r"][0] < r[2] and x["r"][2] > r[0] and x["r"][1] < r[3] and x["r"][3] > r[1] for x in out):
            out.append({"r": [round(float(x), 3) for x in r], "kind": "band", **DEFAULT, "bars": [max(int((r[2] - r[0]) / 1.0), 1), 0]})
    return out


def house_rows(walls):
    """What a building's known walls tell of its others: {"window": (width, height), "bay_m", "rows_z"}, or None when
    fewer than three windows are known. A row is an altitude, so it holds round the corner and on a slope."""
    wins, gaps, zs = [], [], []
    for w in walls:
        z0, rows = float(w["base"][0][2]), {}
        for x in w["drawn"]:
            r = x["r"]
            if x["kind"] == "window" and r[2] - r[0] < 2.6:
                wins.append((r[2] - r[0], r[3] - r[1]))
                zs.append((z0 + r[1], z0 + r[3]))
                rows.setdefault(round(r[1], 1), []).append((r[0] + r[2]) / 2)
        for c in rows.values():
            gaps += list(np.diff(sorted(c)))
    if len(wins) < 3:
        return None
    rows = []
    for a, b in sorted(zs):
        near = next((q for q in rows if abs(np.median([x[0] for x in q]) - a) < 1.2), None)
        near.append((a, b)) if near else rows.append([(a, b)])
    size = tuple(float(np.median([x[i] for x in wins])) for i in (0, 1))
    return {"window": size, "bay_m": float(np.clip(np.median(gaps), size[0] + 0.5, 6.0)) if gaps else None,
            "rows_z": [(*(float(np.median([x[i] for x in q])) for i in (0, 1)), len(q)) for q in rows]}


def guess(w, rec, house, p, ground=None):
    """Rule 3: typical openings for a wall no photo settles, each with "guess": what it goes by. `ground` takes the
    windows the ground covers off a wall's record (facades.on_ground)."""
    from v2.data.scene.facades import layout_rows
    L, H = float(w["length"]), float(w["height"])
    if w.get("party") or w.get("no_windows"):
        return []
    poly = Polygon(w["outline"]) if len(w.get("outline", [])) >= 4 else box(0, 0, L, H)
    poly = poly if poly.is_valid else poly.buffer(0)
    if w.get("over_the_neighbour"):                      # rule 39: only the part over the lower house shows
        poly = unary_union([Polygon(q) for q in w["over_the_neighbour"]])
    if rec and rec["state"] == "unsure" and rec.get("sure", 0) >= p["guess"]["reader_from"] and len(rec["boxes"]) >= 2:
        d = [x for x in read(rec, L, H) if poly.buffer(0.05).contains(box(*x["r"]))]
        if len(d) >= 2:
            return [{**x, "guess": "reader"} for x in d]
    by, wins = "rule", [r[:4] for r in w.get("windows", [])]
    if house:
        found = layout_rows(poly, L, float(w["base"][0][2]), house, p)[2]
        if found:
            if ground:
                q = {**w, "windows": found, "doors": [], "shopfronts": []}
                ground(q)
                found = q["windows"]
            if found:                                    # else the known rows are under this wall's ground: the rule's
                by, wins = "house", found
    return [{**DEFAULT, "r": [round(float(v), 3) for v in r], "kind": "window", "guess": by,
             "bars": [2 if r[2] - r[0] > 1.9 else 1, 1 if r[3] - r[1] > 1.3 * (r[2] - r[0]) else 0]} for r in wins]


def entrance(ws, p, ground=None):
    """Rule 4: a door for a house whose known openings took the rule's. `ws`: its walls that may have it, the best
    first, each with the rule's door place in "_door" (or None). In place; the way it was found, or None."""
    from v2.data.scene.entrances import bottom_at
    shapes = {}
    for w in ws:
        poly = Polygon(w["outline"]) if len(w.get("outline", [])) >= 4 else box(0, 0, w["length"], w["height"])
        shapes[id(w)] = poly if poly.is_valid else poly.buffer(0)

    def stands(w, r):
        if any(r[2] >= g["u"] - g["width"] / 2 and r[0] <= g["u"] + g["width"] / 2 for g in w.get("gates", [])):
            return False
        if ground is None:
            return True
        q = {**w, "windows": [], "doors": [r], "shopfronts": [], "left_out_for_the_ground": {}}
        ground(q)
        return bool(q["doors"])

    def seen_low(sill, head):
        """The first opening seen with its sill no more than `sill` over the wall's foot and its head `head` or more."""
        for w in ws:
            for x in sorted(w["drawn"], key=lambda x: x["r"][1]):
                r = x["r"]
                foot = bottom_at(shapes[id(w)], r[0], r[2])
                if x["kind"] != "window" or "guess" in x or foot is None or not 0.7 <= r[2] - r[0] <= 2.6:
                    continue
                to = [r[0], round(float(foot), 3), r[2], r[3]]
                if abs(r[1] - foot) < sill and head <= r[3] - foot <= 5.0 and stands(w, to) \
                        and shapes[id(w)].buffer(0.05).contains(box(*to)) and all(x is y or y["kind"] == "field" or apart(to, y["r"], 0) for y in w["drawn"]):
                    x.update(kind="door", r=to, bars=[0, 0], guess="seen")
                    return "seen"

    if seen_low(0.7, 2.0):                               # an opening seen that reaches down to the wall's foot
        return "seen"
    # a clear place; then one where only guessed windows stand; then room for a narrow door
    for gives, wide, gap in ((False, p["door_w_m"], p["door_window_gap_m"]), (True, p["door_w_m"], p["door_window_gap_m"]), (True, 0.9, 0.1)):
        for w in ws:
            L = float(w["length"])
            mid = w["_door"] if w.get("_door") is not None else L / 2
            for u in sorted(np.arange(wide / 2 + 0.25, L - wide / 2 - 0.25, 0.1), key=lambda u: abs(u - mid)):
                a, b = float(u - wide / 2), float(u + wide / 2)
                foot = bottom_at(shapes[id(w)], a, b)
                if foot is None:
                    continue
                r = [round(v, 3) for v in (a, float(foot), b, float(foot) + p["door_h_m"])]
                hit = [x for x in w["drawn"] if x["kind"] != "field" and not apart(r, x["r"], gap)]
                if any(not gives or "guess" not in x or x["kind"] != "window" for x in hit):
                    continue
                if not shapes[id(w)].buffer(0.02).contains(box(a, foot, b, r[3])) or not stands(w, r):
                    continue
                w["drawn"][:] = [x for x in w["drawn"] if not any(x is h for h in hit)]
                w["drawn"].append({**DEFAULT, "r": r, "kind": "door", "bars": [0, 0], "guess": "rule"})
                return "rule"
    for w in ws:                                         # a guessed shop front over the whole ground floor: beside the house's door
        for x in w["drawn"]:
            if x["kind"] not in SHOPS or "guess" not in x:
                continue
            a, _, b, _ = x["r"]
            wide, gap = p["door_w_m"], p["door_window_gap_m"]
            both = b - a >= wide + gap + 1.5
            for u in (b - wide, a) if both else ((a + b - wide) / 2,):
                foot = bottom_at(shapes[id(w)], u, u + wide)
                r = None if foot is None else [round(float(v), 3) for v in (u, foot, u + wide, foot + p["door_h_m"])]
                if r is None or not shapes[id(w)].buffer(0.02).contains(box(*r)) or not stands(w, r) \
                        or not all(x is y or y["kind"] == "field" or apart(r, y["r"]) for y in w["drawn"]):
                    continue
                if both:
                    x["r"] = [a, x["r"][1], round(u - gap, 3), x["r"][3]] if u > a else [round(a + wide + gap, 3), x["r"][1], b, x["r"][3]]
                else:
                    w["drawn"].remove(x)
                w["drawn"].append({**DEFAULT, "r": r, "kind": "door", "bars": [0, 0], "guess": "rule"})
                return "rule"
    if seen_low(1.95, 1.8):                              # no room at all: the lowest window read is taken for the door
        return "seen"
    wide, gap = p["door_w_m"], p["door_window_gap_m"]
    for w in ws:                                         # glass seen over the whole front: the door is at one end of it
        for x in sorted(w["drawn"], key=lambda x: x["r"][1]):
            a, low, b, top = x["r"]
            if x["kind"] not in OPENINGS or b - a < wide + gap + 0.9:
                continue
            for u in (b - wide, a):
                foot = bottom_at(shapes[id(w)], u, u + wide)
                if foot is None or low - foot > 2.4:
                    continue
                r = [round(float(v), 3) for v in (u, foot, u + wide, foot + p["door_h_m"])]
                if not shapes[id(w)].buffer(0.02).contains(box(*r)) or not stands(w, r) \
                        or not all(x is y or y["kind"] == "field" or apart(r, y["r"]) for y in w["drawn"]):
                    continue
                x["r"] = [a, low, round(u - gap, 3), top] if u > a else [round(a + wide + gap, 3), low, b, top]
                w["drawn"].append({**DEFAULT, "r": r, "kind": "door", "bars": [0, 0], "guess": "rule"})
                return "rule"
    return seen_low(2.4, 1.8)                            # a high ground floor: the door reaches up to its windows' heads


def clear_of_ground(w, d, ground):
    """In place: seen or guessed, what the ground covers cannot be drawn."""
    if not ground:
        return
    q = {**w, **{k: [x["r"] for x in d if x["kind"] in ks] for k, ks in (("doors", DOORS), ("shopfronts", SHOPS))},
         "windows": [x["r"] for x in d if x["kind"] not in DOORS + SHOPS + ("field",)], "left_out_for_the_ground": {}}
    ground(q)
    left = q["windows"] + q["doors"] + q["shopfronts"]
    d[:] = [x for x in d if x["kind"] == "field" or x["r"] in left]


def apart(r, q, m=0.05):
    return r[2] <= q[0] - m or r[0] >= q[2] + m or r[3] <= q[1] - m or r[1] >= q[3] + m


def fits(e, w) -> bool:
    """Whether a survey's entry is of this piece of its wall."""
    if abs(e["L"] - w["length"]) > 0.05 or abs(e.get("H", w["height"]) - w["height"]) > 0.2:
        return False
    return "at" not in e or max(abs(a - b) for a, b in zip(e["at"], w["base"][0])) < 0.3


def across(r, mouths) -> bool:
    """Whether opening r (u0, v0, u1, v1) touches the arch of a tunnel's mouth (facades.behind_mouths)."""
    return any(r[2] > m[0] and r[0] < m[1] and r[1] < m[2] and r[3] > m[3] for m in mouths)


def apply(walls, photos, p, openings=(), ground=None) -> dict:
    """In place: rules 1 to 3 on the wall records. Returns the counts."""
    meta, boxes, _ = load_photos(photos)
    at = {(m["building"], m["wall"], round(m["L"], 1)): n for n, m in meta.items()}
    known, used = survey(), set()
    said = {}
    for r in openings:
        said.setdefault((r["building"], r["wall"], round(r["L"], 1)), []).append(r)
    pieces = {}
    for k in known:
        pieces.setdefault(k.split("#")[0], []).append(k)
    n = {"drawn_by_survey": 0, "drawn_by_reader": 0, "mapped_doors_kept": 0, "drawn_by_photo": 0, "openings_drawn": 0,
         "guessed_by_reader": 0, "guessed_by_house": 0, "guessed_by_rule": 0, "guessed_openings": 0}
    n.update(doors_from_an_opening_seen=0, doors_in_a_clear_place=0, houses_left_without_a_door=0)
    todo, had = [], {w["building"] for w in walls if w.get("doors")}
    for w in walls:
        if w.get("dormer") or w.get("worship") or w.get("landmark") or w.get("merged"):
            continue
        L, H = float(w["length"]), float(w["height"])
        # a wall in several flat pieces has one entry a piece, "<id>#<anything>", told apart by length, height and where
        # its left end stands ("at")
        key = next((k for k in pieces.get(w["wall"], []) if fits(known[k], w)), None)
        e = known.get(key)
        if e is not None:
            used.add(key)
            w["surveyed"] = True
            w["party"] = False                              # its photo shows it: whatever stands on its line is lower
            flights = [{k: row[k] for k in ("u", "w", "top", "n", "tread")} for row in e["rows"] if row["kind"] == "steps"]
            if flights:
                w["steps"] = flights
            d = rows_of(e, L)
            if any(x["kind"] == "gate" for x in d):
                w.pop("gates", None)                     # the way through the house as surveyed, not by the rule
            n["drawn_by_survey"] += 1
        else:
            mid = [(a + b) / 2 for a, b in zip(w["base"][0], w["base"][1])] if "base" in w else None
            r = min(said.get((w["building"], w["wall"], round(L, 1)), []), default=None,
                    key=lambda r: abs(r["mid"][0] - mid[0]) + abs(r["mid"][1] - mid[1]) if mid else 0)
            if r is not None and r["state"] == "read":
                d = read(r, L, H)
                n["drawn_by_reader"] += bool(d)
            else:
                name = at.get((w["building"], w["wall"], round(L, 1)))
                d = seen(boxes.get(name, []), L, H) if name else []
                n["drawn_by_photo"] += bool(d)
            if d and len(w.get("outline", [])) >= 4:     # a gable or a slanting wall: only what lies on it
                shape = Polygon(w["outline"]).buffer(0.05)
                d = [x for x in d if shape.contains(box(*x["r"]))]
            # an entrance someone mapped (OSM) is evidence too: its door stays, and a window read over it goes
            ways = [q for q in w.get("doors", []) if len(q) > 4 and str(q[4]).startswith("osm:")]
            d = [x for x in d if not any(x["r"][0] < q[2] + 0.05 and x["r"][2] > q[0] - 0.05 and x["r"][1] < q[3] + 0.05 for q in ways)]
            d += [{**DEFAULT, "r": [round(float(v), 3) for v in q[:4]], "kind": "door", "bars": [0, 0], "source": q[4:]} for q in ways]
            n["mapped_doors_kept"] += len(ways)
        w["_door"] = next(((q[0] + q[2]) / 2 for q in w.get("doors", [])), None)
        w["_known"] = e is not None or any(x["kind"] not in DOORS for x in d)
        w["_rec"] = None if e is not None else r
        for g in w.get("gates", []):
            d = [x for x in d if x["r"][2] < g["u"] - g["width"] / 2 or x["r"][0] > g["u"] + g["width"] / 2 or x["r"][1] > g["foot"] + g["height"]]
        w["drawn"] = d
        todo.append(w)
    of = {}
    for w in todo:
        if w["_known"] and "base" in w:
            of.setdefault(w["building"], []).append(w)
    of = {b: house_rows(ws) for b, ws in of.items()}
    for w in todo:
        d, sure, rec = w["drawn"], w.pop("_known"), w.pop("_rec")
        if not w.get("surveyed", False):
            shape = Polygon(w["outline"]).convex_hull.buffer(0.05) if len(w.get("outline", [])) >= 4 else box(0, 0, w["length"], w["height"])
            if sure:                                     # all that was seen is under the drawn ground or in a gateway: not known after all
                clear_of_ground(w, d, ground)
                sure = any(x["kind"] not in DOORS for x in d)
            g = [{**DEFAULT, "r": [round(float(v), 3) for v in q[:4]], "kind": k, "bars": b, "guess": "rule", **s}
                 for k, kind, b, s in (("shop", "shopfronts", [2, 1], {"frame": "frame_modern", "glass": "dark"}), ("door", "doors", [0, 0], {}))
                 for q in w.get(kind, []) if not (len(q) > 4 and str(q[4]).startswith("osm:") and k == "door")
                 and not (k == "door" and any(x["kind"] in DOORS for x in d))]
            g = [x for x in g if shape.contains(box(*x["r"])) and all(apart(x["r"], y["r"]) for y in d)]
            if not sure:
                g += guess(w, rec, of.get(w["building"]), p, ground)
            for x in g:
                if all(apart(x["r"], y["r"]) for y in d) and all(x["r"][2] < q["u"] - q["width"] / 2 or x["r"][0] > q["u"] + q["width"] / 2
                                                                 or x["r"][1] > q["foot"] + q["height"] for q in w.get("gates", [])):
                    d.append(x)
            clear_of_ground(w, d, ground)
            kinds = {x["guess"] for x in d if "guess" in x and x["kind"] not in DOORS + SHOPS}
            for k in kinds:
                n["guessed_by_" + k] += 1
    mine = {id(w) for w in todo}
    of = {}
    for w in walls:
        of.setdefault(w["building"], []).append(w)
    for b in sorted(had):                                # rule 4
        ws = [w for w in of[b] if id(w) in mine]
        if any(x["kind"] in DOORS for w in ws if w.get("street") or not any(v.get("street") for v in ws) for x in w["drawn"]) or any(w.get("gates") for w in of[b]) \
                or any(w.get("doors") for w in of[b] if id(w) not in mine):
            continue
        may = [w for w in ws if not w.get("surveyed") and not w.get("party") and w.get("no_windows") != "fortification"]
        may = [w for w in may if w.get("street")] or [w for w in may if w["_door"] is not None]
        how = entrance(sorted(may, key=lambda w: (w["_door"] is None, -w["length"])), p, ground)
        n[{"seen": "doors_from_an_opening_seen", "rule": "doors_in_a_clear_place"}.get(how, "houses_left_without_a_door")] += 1
    for w in todo:
        d = w["drawn"]
        w.pop("_door")
        d[:] = [x for x in d if x["kind"] in DOORS + ("field",) or not across(x["r"], w.get("mouths", []))]
        n["guessed_openings"] += sum("guess" in x for x in d)
        w["windows"] = [x["r"] for x in d if x["kind"] not in DOORS + SHOPS + ("field",)]
        w["doors"] = [x["r"] + x.get("source", ["guess" if "guess" in x else "survey", "door"]) for x in d if x["kind"] in DOORS]
        w["shopfronts"] = [x["r"] + ["guess" if "guess" in x else "survey"] for x in d if x["kind"] in SHOPS]
        n["openings_drawn"] += sum(x["kind"] != "field" for x in d)
    n["surveyed_walls_not_here"] = len(set(known) - used)
    return n
