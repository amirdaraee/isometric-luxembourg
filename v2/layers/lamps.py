"""Layer 10: where the street lamps stand (spec layer-10-night.md, "Lamps").

OSM has 108 street lamps in the test area; the streets have many more. A lamp stands where it is mapped, and along
every lit street and path where none is mapped: one every `spacing_m` of its kind, on alternate sides (on both, on a
wide street), at the kerb; on a wall where a house stands at the kerb; at the deck's edge on a bridge. A street is
lit when its way is tagged lit=yes (or the like), and without the tag when it is a street of a kind in
`lit_by_default`; never when tagged lit=no, and never in a tunnel. No lamp stands in a house, in water, on a
carriageway, at a drop, or nearer another than `min_gap` of its spacing.

The placing itself (`along`) knows nothing of the scene: it is given the ways as lines and asked-for tests, so it
is tested on its own (v2/layers/tests/test_lamps.py).
"""
from __future__ import annotations

import math

import numpy as np

POST, TALL, WALL = 0, 1, 2
LIT = {"yes", "24/7", "automatic", "limited", "interval", "sunset-sunrise", "dusk-dawn"}


def is_lit(mode, cls, lit, P):
    if lit == "no" or lit == "disused":
        return False
    if lit in LIT:
        return True
    return cls in P["lit_by_default"]


def fits_under(ceiling, z, kind, P):
    """Whether a lamp of this kind with its foot at z stands clear under a deck whose underside is at `ceiling`."""
    return ceiling >= z + P["height_m"][kind] + P["under_deck_m"]


def along(ways, P, place):
    """Lamps along ways. ways: [{key, cls, width, bridge, pts (n, 2), z (n,) or None}], the pieces of one street
    one after the other under the same `key` (the distance since its last lamp carries over from piece to piece).
    place(p, towards, way) -> (e, n, z, heading, kind) or None: the lamp for a place p at a kerb (towards: the unit
    vector from p to the way), or None when none can stand there. Returns the list of what place returned."""
    out, since, flip = [], {}, {}
    for w in ways:
        sp = float(P["spacing_m"].get(w["cls"], P["spacing_m"]["default"]))
        pts = np.asarray(w["pts"], float)
        seg = np.hypot(*np.diff(pts, axis=0).T)
        cum = np.r_[0.0, np.cumsum(seg)]
        L = float(cum[-1])
        d = sp - since.get(w["key"], sp / 2)          # how far along this piece the next lamp is due
        both = w["width"] >= P["both_sides_width_m"]
        off = w["width"] / 2 - P["deck_inset_m"] if w["bridge"] else w["width"] / 2 + (P["kerb_m"] if w["road"] else P["path_kerb_m"])
        while d <= L:
            i = min(int(np.searchsorted(cum, d, side="right")) - 1, len(seg) - 1)
            t = (d - cum[i]) / max(seg[i], 1e-9)
            c = pts[i] + (pts[i + 1] - pts[i]) * t
            u = (pts[i + 1] - pts[i]) / max(seg[i], 1e-9)
            right = np.array([u[1], -u[0]])
            side = flip.get(w["key"], 1)
            flip[w["key"]] = -side
            zc = None if w.get("z") is None else float(w["z"][i] + (w["z"][i + 1] - w["z"][i]) * t)
            # the side whose turn it is, else the other; on a wide street both
            done = 0
            for s in ((side, -side) if both else (side, -side)):
                p = c + right * s * off
                got = place(p, -right * s, {**w, "at": c, "zc": zc})
                if got is not None:
                    out.append(got)
                    done += 1
                    if not both or done == 2:
                        break
            d += sp
        since[w["key"]] = L - (d - sp) if d - sp >= 0 else since.get(w["key"], sp / 2) + L
    return out


class Taken:
    """The places lamps stand at, to keep them apart."""

    def __init__(self, cell=12.0):
        self.cell, self.g = cell, {}

    def near(self, p, r):
        c, k = self.cell, int(math.ceil(r / self.cell))
        cx, cy = int(math.floor(p[0] / c)), int(math.floor(p[1] / c))
        for i in range(cx - k, cx + k + 1):
            for j in range(cy - k, cy + k + 1):
                for q in self.g.get((i, j), ()):
                    if math.hypot(q[0] - p[0], q[1] - p[1]) < r:
                        return True
        return False

    def add(self, p):
        self.g.setdefault((int(math.floor(p[0] / self.cell)), int(math.floor(p[1] / self.cell))), []).append((float(p[0]), float(p[1])))


def place_all(R, P, way_tags, mapped):
    """The lamps of the scene: (n, 5) float32 of E, N, z of the ground at the foot, heading (the way its arm
    points: towards its street), kind (POST, TALL, WALL); and counts by source. mapped: the OSM lamps as
    [(e, n, tags)]. way_tags: OSM way id -> tags."""
    import shapely
    from shapely import STRtree
    from shapely.geometry import LineString, Point

    from v2.data.scene.buildings import footprints
    sc = R.scene
    area = sc.polygon
    fps = footprints(sc.buildings)
    btree = STRtree(fps) if fps else None
    water = R.water_polys
    wtree = STRtree(water) if water else None
    edges = [e for e in sc.graph["edges"] if e["mode"] in ("road", "path", "steps") and e["structure"] in ("ground", "bridge")]
    lines = [LineString(e["en"]) for e in edges]
    ltree = STRtree(lines)
    roads = [i for i, e in enumerate(edges) if e["mode"] == "road"]
    rtree = STRtree([lines[i] for i in roads])
    taken = Taken()
    out, count = [], {"mapped": 0, "by_rule": 0, "on_walls": 0, "no_place": 0, "under_deck": 0}

    def in_building(p, r=0.0):
        if btree is None:
            return False
        q = Point(p).buffer(r) if r else Point(p)
        return any(fps[i].intersects(q) for i in btree.query(q))

    def in_water(p):
        return wtree is not None and any(water[i].contains(Point(p)) for i in wtree.query(Point(p)))

    def on_carriageway(p, skip=None):
        pt = Point(p)
        for k in rtree.query(pt.buffer(12)):
            e = edges[roads[int(k)]]
            if e is skip or (skip is not None and e["way"] == skip.get("way")):
                continue
            if lines[roads[int(k)]].distance(pt) < e["width"] / 2 + 0.2:
                return True
        return False

    def kind_at(p):
        """A tall lamp beside a big street, else a post."""
        pt = Point(p)
        for k in rtree.query(pt.buffer(14)):
            e = edges[roads[int(k)]]
            if e["cls"] in P["tall"] and lines[roads[int(k)]].distance(pt) < 14:
                return TALL
        return POST

    def nearest_way(p, r=20.0):
        pt, best = Point(p), None
        for k in ltree.query(pt.buffer(r)):
            d = lines[int(k)].distance(pt)
            if best is None or d < best[0]:
                best = (d, int(k))
        return best

    def under_deck(p, z, kind):
        """Whether a lamp of this kind would run into a deck over it (the owner's rail viaduct over the Montee de
        Clausen, 24 Dec 2026: a mast of 8 m under a deck of 5 stood through the tracks)."""
        return not fits_under(R.deck_ceiling(float(p[0]), float(p[1]), z, P["under_deck_m"]), z, kind, P)

    # 1. the lamps of the map
    for e_, n_, tg in mapped:
        p = np.array([e_, n_])
        if not area.contains(Point(p)):
            continue
        near = nearest_way(p)
        heading, z = 0.0, float(R.hf.sample(np.array([e_]), np.array([n_]))[0])
        if near is not None:
            ln, ed = lines[near[1]], edges[near[1]]
            q = ln.interpolate(ln.project(Point(p)))
            heading = math.atan2(q.y - p[1], q.x - p[0])
            if ed["structure"] == "bridge" and near[0] < ed["width"] / 2 + 1.5:
                z = float(np.interp(ln.project(Point(p)), ed["s"], ed["z"]))
        wall = tg.get("lamp_mount") in ("wall", "wall_mounted", "wall mounted") or tg.get("support") in ("wall_mounted", "wall")
        # mapped inside a house's outline: it hangs on that house's wall, at the nearest point of it
        if btree is not None:
            for i in btree.query(Point(p)):
                if fps[i].contains(Point(p)):
                    ring = fps[i].exterior
                    q = ring.interpolate(ring.project(Point(p)))
                    v = np.array([q.x - p[0], q.y - p[1]])
                    v = v / (float(np.hypot(*v)) or 1.0)
                    p = np.array([q.x, q.y]) + v * 0.15
                    heading, wall = math.atan2(v[1], v[0]), True
                    z = float(R.hf.sample(np.array([p[0]]), np.array([p[1]]))[0])
                    break
        kind = WALL if wall else kind_at(p)
        if under_deck(p, z, kind):
            count["under_deck"] += 1
            continue
        out.append((float(p[0]), float(p[1]), z, heading, kind))
        taken.add(p)
        count["mapped"] += 1

    # 2. along the lit streets and paths
    def place(p, towards, w):
        ed = w["edge"]
        sp = float(P["spacing_m"].get(w["cls"], P["spacing_m"]["default"]))
        if not area.contains(Point(p)) or taken.near(p, P["min_gap"] * sp):
            return None
        kind = TALL if w["cls"] in P["tall"] else POST
        if w["bridge"]:
            if on_carriageway(p, ed):
                return None
            taken.add(p)
            return (float(p[0]), float(p[1]), float(w["zc"]), math.atan2(towards[1], towards[0]), kind)
        if in_water(p) or on_carriageway(p, ed):
            return None
        z, zc = (float(v) for v in R.hf.sample(np.array([p[0], w["at"][0]]), np.array([p[1], w["at"][1]])))
        if abs(z - zc) > P["max_drop_m"]:
            return None                                  # the kerb is at a wall's foot or a drop's edge
        if under_deck(p, z, kind):
            count["under_deck"] += 1
            return None
        if in_building(p, 0.3):
            # a house at the kerb: a lantern on its wall, where the wall is (between the street and the place)
            if not P["wall_lamps"]:
                return None
            q = None
            for t in np.linspace(0.0, 1.0, 9):
                c = p + towards * t * (w["width"] / 2 + 1.0)
                if not in_building(c):
                    q = c
                    break
            if q is None or on_carriageway(q, None) and np.hypot(*(q - w["at"])) < w["width"] / 2 - 0.4:
                return None
            if taken.near(q, P["min_gap"] * sp):
                return None
            taken.add(q)
            count["on_walls"] += 1
            return (float(q[0]), float(q[1]), float(R.hf.sample(np.array([q[0]]), np.array([q[1]]))[0]), math.atan2(towards[1], towards[0]), WALL)
        taken.add(p)
        return (float(p[0]), float(p[1]), z, math.atan2(towards[1], towards[0]), kind)

    ways = []
    for ed in sorted(edges, key=lambda e: (e["way"], int(e["id"].rsplit("_", 1)[1]))):
        tg = way_tags.get(ed["way"], {})
        if not is_lit(ed["mode"], ed["cls"], tg.get("lit"), P):
            continue
        ways.append({"key": ed["way"], "cls": ed["cls"], "width": float(ed["width"]), "bridge": ed["structure"] == "bridge",
                     "road": ed["mode"] == "road", "pts": np.array(ed["en"], float),
                     "z": np.array(ed["z"], float) if ed["structure"] == "bridge" else None, "edge": ed})
    # the big streets first: where two meet, the lamp is the bigger street's
    order = {c: i for i, c in enumerate(P["tall"])}
    ways.sort(key=lambda w: order.get(w["cls"], len(order) + (0 if w["road"] else 1)))
    for w in ways:
        # the place() of along() needs z along a bridge's own points: its profile is by s, the points by en
        if w["z"] is not None and len(w["z"]) != len(w["pts"]):
            s = np.array(w["edge"]["s"], float)
            cum = np.r_[0.0, np.cumsum(np.hypot(*np.diff(w["pts"], axis=0).T))]
            w["z"] = np.interp(cum, s, w["z"])
    got = along(ways, P, place)
    count["by_rule"] = len(got)
    out += got
    arr = np.array(sorted(out), np.float64).reshape(-1, 5)
    return arr, count
