"""Lines on the streets (spec: v2/docs/specs/extras.md rule 8): lane and edge lines, stop and give-way lines, arrows, bus and cycle lanes, parking bays. Where a street has
them and which way they point is OpenStreetMap's; how far from the kerb and how long is the drawing's. The dashes lie on those of the world's plan, sharp at every size."""
from __future__ import annotations

import json
from collections import Counter, defaultdict

import numpy as np
import shapely
from shapely.geometry import LineString, Point, Polygon
from shapely.ops import substring

from v2.config import v2_data
from v2.layers.render import dashes, offset_line
from v2.three.extras import kit
from v2.three.extras.open_roofs import footprint
from v2.three.extras.shapes import polygons

PAINT, YELLOW = (238, 234, 222), (250, 200, 60)
EDGED = ("motorway", "motorway_link", "trunk", "trunk_link", "primary", "primary_link", "secondary", "secondary_link", "tertiary", "tertiary_link")
WIDE, INSET = 0.2, 0.28            # a line's width; how far an edge line is from the edge (m)
STEP = 5.0                         # a line follows the ground in pieces of this (m)

_through = Polygon([(-0.09, 0), (0.09, 0), (0.09, 2.5), (0.4, 2.5), (0, 4.0), (-0.4, 2.5), (-0.09, 2.5)])
_left = Polygon([(-0.09, 0), (0.09, 0), (0.09, 2.6), (-0.55, 2.95), (-0.55, 3.4), (-1.25, 2.75), (-0.55, 2.1), (-0.55, 2.6), (-0.09, 2.35)])
_mirror = lambda p: Polygon([(-x, y) for x, y in p.exterior.coords])                       # noqa: E731
_slight = lambda p, s: shapely.affinity.rotate(p, 20 * s, origin=(0, 0))                    # noqa: E731
ARROWS = {"through": _through, "left": _left, "right": _mirror(_left), "sharp_left": _left, "sharp_right": _mirror(_left), "slight_left": _slight(_through, 1), "slight_right": _slight(_through, -1),
          "merge_to_left": _slight(_through, 1), "merge_to_right": _slight(_through, -1), "reverse": _left}


def arrow(turns):
    """The arrow of one lane ("through;right"), pointing along y; None where the lane has none."""
    got = [ARROWS[t] for t in turns.split(";") if t in ARROWS]
    return shapely.union_all(got) if got else None


def lanes_of(tags, side):
    """What is said of the lanes that run one way ("forward", "backward"; "" for a one-way street): their turns and which are for buses, left to right."""
    end = f":{side}" if side else ""
    turns = (tags.get(f"turn:lanes{end}") or tags.get(f"turn{end}") or "").split("|")
    bus = [v == "designated" for v in (tags.get(f"bus:lanes{end}") or tags.get(f"psv:lanes{end}") or "").split("|")]
    if not any(bus):
        bus = []
        if tags.get(f"lanes:psv{end}", "0") not in ("0", "") or tags.get(f"lanes:bus{end}", "0") not in ("0", ""):
            bus = ["last"]
        elif side != "backward" and "lane" in (tags.get("busway"), tags.get("busway:right"), tags.get("busway:both")) or side == "backward" and "lane" in (tags.get("busway:left"), tags.get("busway:both")):
            bus = ["last"]
    return [t for t in turns] if any(turns) else [], bus


def cycle_sides(tags, oneway):
    """On which sides a lane for bicycles is painted on the road: -1 right, 1 left."""
    is_ = lambda k: tags.get(k) == "lane"                                                 # noqa: E731
    both = is_("cycleway:both") or is_("cycleway") and not oneway
    return [s for s, k in ((-1, "right"), (1, "left")) if both or is_(f"cycleway:{k}") or s < 0 and oneway and is_("cycleway")]


class Lines:
    def __init__(self, J, tags):
        self.J, self.S, self.tags = J, J.shapes, tags
        self.count = Counter()
        self.E = [e for e in J.graph["edges"] if e["mode"] == "road" and e["structure"] != "tunnel" and len(e["en"]) > 1 and e["cls"] != "raceway"]
        self.xy = [np.asarray(e["en"], float)[:, :2] for e in self.E]
        self.line = [LineString(p) for p in self.xy]
        self.road = [line.buffer(e["width"] / 2, cap_style="flat") for line, e in zip(self.line, self.E)]
        self.tree = shapely.STRtree(self.road)
        self.at = defaultdict(list)                                                       # a node's roads
        for i, e in enumerate(self.E):
            self.at[e["a"]].append(i)
            self.at[e["b"]].append(i)
        self.zebra = [LineString(np.asarray(e["en"], float)[:, :2]) for e in J.graph["edges"] if e.get("crossing") == "zebra" and len(e["en"]) > 1]
        self.zebras = shapely.STRtree(self.zebra)
        self.free = {}
        self.map = J.outline.buffer(-0.5)
        shapely.prepare(self.map)

    # ------------------------------------------------------------------------------------------------ where
    def main(self, n):
        """Do main streets meet at this node (a yard's way out is no junction)?"""
        return sum(self.E[i]["cls"] not in ("service",) for i in self.at[n]) >= 3

    def clear(self, i):
        """The part of the plane where a street's lines may run: no other street's surface, no crossing."""
        if i not in self.free:
            e, gone = self.E[i], []
            for j in self.tree.query(self.road[i], "intersects"):
                f = self.E[j]
                if j == i or f["cls"] == "service" or f["layer"] != e["layer"]:
                    continue
                common = {e["a"], e["b"]} & {f["a"], f["b"]}
                if common and not any(self.main(n) for n in common):
                    continue                                                              # (the same street going on)
                gone.append(self.road[j].buffer(0.5))
            gone += [self.zebra[k].buffer(2.1) for k in self.zebras.query(self.road[i], "intersects")]
            self.free[i] = shapely.union_all(gone) if gone else None
        return self.free[i]

    def height(self, i, p):
        e = self.E[i]
        if e["structure"] == "ground" or not e.get("z"):
            return self.J.ground.at(p)
        s = np.array([self.line[i].project(Point(q)) for q in p])
        return np.interp(s, e["s"], e["z"])

    # ------------------------------------------------------------------------------------------------ paint
    def flat(self, i, P, col=PAINT):
        """Quads (n, 4, 2) laid on street i."""
        P = np.asarray(P, float).reshape(-1, 4, 2)
        P = P[shapely.contains_xy(self.map, P.reshape(-1, 2)).reshape(-1, 4).all(1)] if len(P) else P      # (a road goes on past the map's edge)
        if len(P):
            z = self.height(i, P.reshape(-1, 2)).reshape(-1, 4) + 0.03
            Q = np.dstack([P, z])
            self.S.place = None
            self.S.tri(np.concatenate([Q[:, [0, 1, 2]], Q[:, [0, 2, 3]]]), col)

    def stroke(self, i, g, wide=WIDE, col=PAINT, cut=True):
        """A line of paint along g, off junctions and crossings."""
        if cut and (off := self.clear(i)) is not None:
            g = g.difference(off)
        for part in shapely.get_parts(g):
            if part.geom_type != "LineString" or part.length < 0.8:
                continue
            q = np.asarray(shapely.segmentize(part.simplify(0.04), STEP).coords)[:, :2]
            d = np.diff(q, axis=0)
            d /= np.maximum(np.hypot(*d.T), 1e-9)[:, None]
            n = np.column_stack([-d[:, 1], d[:, 0]])
            m = np.vstack([n[:1], n[:-1] + n[1:], n[-1:]])
            m /= np.maximum(np.hypot(*m.T), 0.3)[:, None]
            a, b = q - m * wide / 2, q + m * wide / 2
            self.flat(i, np.stack([a[:-1], a[1:], b[1:], b[:-1]], 1), col)
            self.count["metres"] += part.length

    def shape(self, i, g, at, ahead, col=PAINT):
        """A figure drawn along y, laid on street i with y `ahead`."""
        r = np.array([ahead[1], -ahead[0]])
        for p in polygons(g):
            t = shapely.get_parts(shapely.constrained_delaunay_triangles(p))
            q = shapely.get_coordinates(t).reshape(-1, 4, 2)[:, :3]
            w = np.asarray(at) + q[..., :1] * r + q[..., 1:] * np.asarray(ahead)
            d, e = w[:, 1] - w[:, 0], w[:, 2] - w[:, 0]
            ok = shapely.contains_xy(self.map, w.reshape(-1, 2)).reshape(-1, 3).all()
            if not ok:
                return
            flip = d[:, 0] * e[:, 1] - d[:, 1] * e[:, 0] < 0
            w[flip] = w[flip][:, ::-1]
            z = self.height(i, w.reshape(-1, 2)).reshape(-1, 3) + 0.03
            self.S.place = None
            self.S.tri(np.dstack([w, z]), col)

    def word(self, i, text, at, ahead, high=2.6, wide=1.5):
        """Letters on the road, long as a driver sees them."""
        px, py = wide / (len(text) * 6 - 1), high / 7
        cells = [shapely.box((c * 6 + k) * px, (6 - r) * py, (c * 6 + k + 1) * px, (7 - r) * py) for c, ch in enumerate(text) for r in range(7) for k in range(5) if kit.FONT[ch][r] >> (4 - k) & 1]
        self.shape(i, shapely.affinity.translate(shapely.union_all(cells), -wide / 2, -high / 2), at, ahead)

    # ------------------------------------------------------------------------------------------------ streets
    def along(self, i, s):
        g = self.line[i]
        s = float(np.clip(s, 0.3, max(g.length - 0.3, 0.3)))
        p, q = (np.asarray(g.interpolate(np.clip(s + d, 0, g.length)).coords[0]) for d in (-0.5, 0.5))
        u = (q - p) / max(np.hypot(*(q - p)), 1e-9)
        return np.asarray(g.interpolate(s).coords[0]), u

    def street(self, i):
        e = self.E[i]
        t, w, en, cls = self.tags.get(e["way"], {}), float(e["width"]), self.xy[i], e["cls"]
        lanes, oneway = int(e.get("lanes") or 1), bool(e["oneway"])
        if t.get("lane_markings") == "no":
            return
        if lanes >= 2 and w >= 5.5:                                                       # the dashes, on the plan's own
            for off in ([w / 2 - k * w / lanes for k in range(1, lanes)] if oneway else [0.0]):
                P = []
                for a, b in dashes(offset_line(en, off) if off else en, 3.0, 6.0):
                    d = b - a
                    n = np.array([-d[1], d[0]]) / max(np.hypot(*d), 1e-9) * 0.125
                    P.append([a - n, b - n, b + n, a + n])
                self.flat(i, P)
                self.count["dashes"] += len(P)
        if cls in EDGED and w >= 3.0:
            for s in (-1, 1):
                self.stroke(i, LineString(offset_line(en, s * (w / 2 - INSET))))
            self.count["streets with edge lines"] += 1
        # lanes for bicycles
        if cls != "service":
            for s in cycle_sides(t, oneway):
                line = LineString(offset_line(en, s * (w / 2 - 1.5)))
                dash = t.get("cycleway:right:lane") == "advisory" or t.get("cycleway:both:lane") == "advisory"
                if dash:
                    for x in np.arange(0.5, line.length - 1, 2.0):
                        self.stroke(i, substring(line, x, x + 1.0), 0.16)
                else:
                    self.stroke(i, line, 0.16)
                for x in np.arange(8, self.line[i].length - 4, 38):
                    p, u = self.along(i, x)
                    self.bicycle(i, p + np.array([-u[1], u[0]]) * s * (w / 2 - 0.82), u if s < 0 or oneway else -u)
                self.count["cycle lanes"] += 1
                self.J.at.append(["mark", "cycle", *np.round(self.along(i, 9)[0], 1).tolist(), 0.7, -0.7])
        # each way's lanes
        for way in ([""] if oneway else ["forward", "backward"]):
            turns, bus = lanes_of(t, way)
            flip = way == "backward"
            half = w if oneway else w / 2
            n = len(turns) or len(bus) if bus != ["last"] and (turns or bus) else 0
            n = n or (lanes if oneway else max(1, int(t.get(f"lanes:{way}") or 0) if str(t.get(f"lanes:{way}") or "0").isdigit() else 1, lanes // 2))
            across = lambda k: (half if oneway else 0) - (half / 2 if oneway else 0) - (k + 0.5) * half / n                      # noqa: E731 (from the middle, left is plus)
            if bus and half / n >= 2.4:
                for k in ([n - 1] if bus == ["last"] else [k for k, b in enumerate(bus) if b and k < n]):
                    off = across(k) * (-1 if flip else 1)
                    if n > 1:
                        self.stroke(i, LineString(offset_line(en, off + half / n / 2 * (-1 if flip else 1))), 0.26)
                    for x in np.arange(9, self.line[i].length - 6, 45):
                        p, u = self.along(i, x)
                        q = p + np.array([-u[1], u[0]]) * off
                        if (o := self.clear(i)) is None or o.distance(Point(q)) > 2:
                            self.word(i, "BUS", q, -u if flip else u)
                            self.count["BUS"] += 1
                            self.J.at.append(["mark", "bus", *np.round(q, 1).tolist(), 0.7, -0.7])
            if turns and half / n >= 2.2:
                self.arrows(i, turns, across, flip)
        self.bays(i, t, w)

    def last(self, i, flip):
        """How far along street i its own surface goes on, before the junction at the end it runs to."""
        g, off = self.line[i], self.clear(i)
        if off is None:
            return 0.0 if flip else g.length
        parts = [p for p in shapely.get_parts(g.difference(off)) if p.length > 1]
        if not parts:
            return None
        s = [g.project(Point(p.coords[k])) for p in parts for k in (0, -1)]
        return min(s) if flip else max(s)

    def arrows(self, i, turns, across, flip):
        e = self.E[i]
        end = e["a"] if flip else e["b"]
        goes_on = [j for j in self.at[end] if j != i and self.E[j]["way"] == e["way"]]
        at = self.last(i, flip)
        if at is None or goes_on and not self.main(end):
            return
        side = 1 if flip else -1
        for d in (6.0, 26.0):
            s = at + side * (d + 4)
            if not 1 < s < self.line[i].length - 1:
                continue
            p, u = self.along(i, s)
            u = -u if flip else u
            left = np.array([-u[1], u[0]])
            for k, t in enumerate(turns):
                if (g := arrow(t)) is not None:
                    self.shape(i, g, p + left * across(k), u)
                    self.J.at.append(["mark", "arrow " + t, *np.round(p, 1).tolist(), 0.7, -0.7])
                    self.count["arrows"] += 1

    def bicycle(self, i, p, u):
        ring = lambda x, y: Point(x, y).buffer(0.3, 5).difference(Point(x, y).buffer(0.2, 5))                                  # noqa: E731
        bar = lambda *q: LineString(q).buffer(0.05, cap_style="flat")                                                         # noqa: E731
        self.shape(i, shapely.union_all([ring(0, -0.5), ring(0, 0.5), bar((0, -0.5), (0.35, -0.2), (0.35, 0.35), (0, 0.5)), bar((0, -0.5), (0.1, 0.05), (0.35, 0.35)), bar((0.35, -0.25), (0.5, -0.25))]), p, u)

    def bays(self, i, t, w):
        """Marks between parked cars, beside the carriageway where they stand."""
        for s, k in ((-1, "right"), (1, "left")):
            v = {t.get(f"parking:{k}"), t.get("parking:both")} & {"lane", "yes", "parallel", "street_side", "marked"}
            if not v or t.get(f"parking:{k}:orientation", t.get("parking:both:orientation", "parallel")) != "parallel":
                continue
            P = []
            for x in np.arange(6, self.line[i].length - 5, 5.6):
                p, u = self.along(i, x)
                n = np.array([-u[1], u[0]]) * s
                a, b = p + n * (w / 2 + 0.05), p + n * (w / 2 + 2.0)
                o = self.clear(i)
                if (o is None or o.distance(Point(b)) > 4) and self.F.free(LineString([a + n * 0.3, b]).buffer(0.1), -0.2):
                    P.append([a - u * 0.07, a + u * 0.07, b + u * 0.07, b - u * 0.07])
            P = [q if s > 0 else q[::-1] for q in P]
            self.flat(i, [q if _turn(q) > 0 else q[::-1] for q in P])
            self.count["parking marks"] += len(P)
            if len(P) > 4:
                self.J.at.append(["mark", "bays", *np.round(P[2][0], 1).tolist(), 0.7, -0.7])

    # ------------------------------------------------------------------------------------------------ where one stops
    def stops(self, points):
        """A line where drivers wait: at lights, stop signs, and (in teeth) where they give way. points: (kind, tags, place)."""
        lines, done = shapely.STRtree(self.line), set()
        ends = {n: Point(self.xy[I[0]][0 if self.E[I[0]]["a"] == n else -1]) for n, I in self.at.items() if self.main(n)}
        keys = list(ends)
        nodes = shapely.STRtree([ends[k] for k in keys])
        for kind, t, p in points:
            k = nodes.query_nearest(p, max_distance=1.0)
            if len(k):                                                                    # at the junction itself: every way in
                n = keys[int(k[0])]
                for i in self.at[n]:
                    e = self.E[i]
                    if e["cls"] != "service":
                        for flip in ([False] if e["b"] == n else []) + ([True] if e["a"] == n and not e["oneway"] else []):
                            if (i, flip) not in done and (s := self.last(i, flip)) is not None:
                                done.add((i, flip))
                                self.wait(i, s + (0.6 if flip else -0.6), flip, kind)
                continue
            for i in lines.query_nearest(p, max_distance=1.5)[:1]:
                e, s = self.E[int(i)], self.line[int(i)].project(p)
                i, d = int(i), t.get(f"{kind}:direction") or t.get("direction")
                if e["oneway"]:
                    ways = [False]
                elif d in ("forward", "backward"):
                    ways = [d == "backward"]
                elif d == "both":
                    ways = [False, True]
                else:                                                                     # towards the nearer junction
                    near = nodes.query_nearest(p, max_distance=60)
                    q = ends[keys[int(near[0])]] if len(near) else None
                    a, u = self.along(i, s)
                    ways = [bool(q is not None and (np.array([q.x, q.y]) - a) @ u < 0)]
                for flip in ways:
                    if (i, flip) not in done:
                        done.add((i, flip))
                        self.wait(i, s, flip, kind)

    def wait(self, i, s, flip, kind):
        e, back = self.E[i], 1 if flip else -1
        for k in self.zebras.query(self.line[i], "intersects"):                           # behind the walkers' crossing
            x = self.line[i].intersection(self.zebra[k])
            if not x.is_empty and -2.5 < ((at := self.line[i].project(x.centroid)) - s) * back < 7:
                s = at + back * 2.5
        if not 0.5 < s < self.line[i].length - 0.5:
            return
        p, u = self.along(i, s)
        u = -u if flip else u
        left, w = np.array([-u[1], u[0]]), float(e["width"])
        lo, hi = -w / 2 + 0.35, (w / 2 - 0.35 if e["oneway"] else -0.12)
        if kind == "give_way":
            P = [[p + left * x - u * 0.55, p + left * (x + 0.5) - u * 0.55, p + left * (x + 0.5), p + left * x] for x in np.arange(lo, hi - 0.5, 0.95)]
        else:
            P = [[p + left * lo - u * 0.5, p + left * hi - u * 0.5, p + left * hi, p + left * lo]]
        self.flat(i, [q if _turn(q) > 0 else q[::-1] for q in P])
        self.count["lines to wait at" if kind != "give_way" else "lines to give way at"] += 1
        if kind != "traffic_signals":
            self.J.at.append(["mark", kind, *np.round(p, 1).tolist(), 0.7, -0.7])
        self.J.waits.append([kind, i, round(float(p[0]), 2), round(float(p[1]), 2), round(float(u[0]), 3), round(float(u[1]), 3), w, bool(e["oneway"])])
        if not e["oneway"] and w >= 5.5 and e["cls"] in EDGED:                            # no overtaking before it
            a, b = sorted((s, np.clip(s + back * 14, 0.5, self.line[i].length - 0.5)))
            self.stroke(i, substring(self.line[i], a, b), 0.25)


def _turn(q):
    q = np.asarray(q)
    x, y = q[:, 0], q[:, 1]
    return float(np.sum(x * np.roll(y, -1) - np.roll(x, -1) * y))


def street_lines(J):
    files = sorted((v2_data() / "_shared" / "fetch_osm_transport").glob("*/transport.json"), key=lambda p: p.stat().st_mtime)
    ways = {e["id"]: e["tags"] for e in json.loads(files[-1].read_text())["elements"] if e["type"] == "way" and "highway" in e.get("tags", {})}
    T = Lines(J, ways)
    T.F = kit.Fronts(J, [footprint(b) for b in J.buildings])
    J.waits, J.streets = [], T.E                                                          # (a line to wait at names its street by its place in T.E)
    J.shapes.thing(None, "transport")
    J.shapes.bias = 0.25
    for i in range(len(T.E)):
        T.street(i)
    points = [(t["highway"], t, g) for _, t, g in J.inside(J.osm.where(lambda t: t.get("highway") in ("traffic_signals", "stop", "give_way"))) if g.geom_type == "Point"]
    T.stops(sorted(points, key=lambda p: ("traffic_signals", "stop", "give_way").index(p[0])))
    J.shapes.bias = 0.0
    J.said["street_lines"] = {k: round(v) for k, v in T.count.items()}
