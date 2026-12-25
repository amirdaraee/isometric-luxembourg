"""Scene: trams, trains and buses from the national GTFS timetable, matched onto the graph: trams and trains onto
the rails, buses onto the roads they may drive (spec: v2/docs/specs/transport-graph.md, "Transit").

The matching is v1's hidden Markov model (pipeline/build_transit.py, reviewed and kept), now on the unwarped OSM
geometry of the v2 graph (rail, tram and funicular edges, joined at their shared OSM nodes):
  - a point every sample_m along each GTFS shape that touches the area, with candidate positions on the graph
    within cand_m;
  - a Viterbi pass: emission cost = distance from the GTFS point moved side_m towards the running side, plus
    wrong_way_cost for a position on the wrong one of two tracks; transition cost = |distance along the graph -
    straight distance| / beta_m;
  - the matched path is a sequence of graph edges.
A track has a direction where the data gives it one: the tag railway:preferred_direction (most of the CFL's
tracks), or, for a tram track, the way it is drawn when another tram track runs beside it drawn the other way (a
double track: each is drawn the way it is driven). A position on a track against its direction is no candidate: a
trip is matched where its own track is in the graph and nowhere else. Between two such positions a train may pass
over a stretch of track against its direction (a crossover), its length counting back_cost times. A track without a direction is the wrong one
when a parallel track lies within twin_m on its running side (trams and trains both run on the right here: of 42
tagged tracks in the test area 41 are the right-hand one of their pair). Without this both directions took the
same track, whichever lay a metre nearer the timetable's coarse line, and passed through each other.
A shape is "covered" at a sample when the matched path passes within covered_within_m of it. transit.json holds, per
shape inside the area, its kind, lines, trips per day type, the matched edge runs and its coverage.
"""
from __future__ import annotations

import csv
import json
import math
from collections import defaultdict

import numpy as np
import shapely
from scipy.sparse import csr_matrix
from scipy.sparse.csgraph import dijkstra

from v2.config import raw_dir
from v2.data.geo import area_polygon, lonlat_to_en
from v2.data.scene.access import A_BUS, A_BUS_BACK, access_flags, way_tags
from v2.data.scene.transport import load

RAIL_MODES = {"rail", "tram", "funicular"}
KIND = {"0": "tram", "2": "train", "3": "bus", "7": "funicular"}


class Network:
    """Rail edges as a graph of their sample points (edges meet at shared OSM nodes), with a segment index."""

    def __init__(self, edges, pref=None, twin_m=8.0, dirs=None, back_cost=None):
        """pref: OSM way id -> railway:preferred_direction (rails). dirs: per edge +1, -1 or 0, given outright
        (roads: +1 a one-way street). back_cost: a track may be passed over against its direction, its length
        counting this many times (a crossover a train takes the other way); None: never (a one-way street)."""
        self.edges = edges
        # per edge: +1 driven the way it is drawn, -1 against it, 0 either way (no tag, or "both")
        if dirs is not None:
            self.pref = list(dirs)
        else:
            self.pref = [{"forward": 1, "backward": -1}.get((pref or {}).get(ed.get("way")), 0) for ed in edges]
            self._pairs(twin_m)
        key, self.node = {}, {}
        for wi, ed in enumerate(edges):
            pts = ed["_en"]
            for k in range(len(pts)):
                if k == 0:
                    kk = ("n", ed["a"])
                elif k == len(pts) - 1:
                    kk = ("n", ed["b"])
                else:
                    kk = ("p", wi, k)
                key.setdefault(kk, len(key))
                self.node[(wi, k)] = key[kk]
        rows, cols, dist = [], [], []
        self.seg, self.edge = [], {}
        for wi, ed in enumerate(edges):
            e = ed["_en"]
            for k in range(len(e) - 1):
                a, b = self.node[(wi, k)], self.node[(wi, k + 1)]
                if a == b:
                    continue
                L = float(np.hypot(*(e[k + 1] - e[k])))
                # an edge with a direction is an arc that way; the other way it is none, or a dear one
                for u, v, fwd, ok in ((a, b, True, self.pref[wi] >= 0), (b, a, False, self.pref[wi] <= 0)):
                    if ok or back_cost:
                        rows.append(u); cols.append(v); dist.append(L if ok else L * back_cost)
                        self.edge[(u, v)] = (wi, k, fwd)
                self.seg.append((wi, k))
        n = len(key)
        self.G = csr_matrix((dist, (rows, cols)), shape=(n, n))
        self.cm = {wi: np.r_[0, np.cumsum(np.hypot(*np.diff(ed["_en"], axis=0).T))] for wi, ed in enumerate(edges)}
        self.sa = np.array([edges[wi]["_en"][k] for wi, k in self.seg])
        self.sb = np.array([edges[wi]["_en"][k + 1] for wi, k in self.seg])
        self.cell = 60.0
        self.grid = defaultdict(list)
        for s, (p, q) in enumerate(zip(self.sa, self.sb)):
            for cx in range(int(math.floor(min(p[0], q[0]) / self.cell)), int(math.floor(max(p[0], q[0]) / self.cell)) + 1):
                for cy in range(int(math.floor(min(p[1], q[1]) / self.cell)), int(math.floor(max(p[1], q[1]) / self.cell)) + 1):
                    self.grid[(cx, cy)].append(s)

    def _pairs(self, twin_m):
        """A tram track beside another drawn the other way is one direction's track: driven as drawn."""
        trams = [wi for wi, ed in enumerate(self.edges) if ed.get("mode") == "tram" and len(ed["_en"]) >= 2]
        for wi in trams:
            if self.pref[wi]:
                continue
            en = self.edges[wi]["_en"]
            mid = (en[:-1] + en[1:]) / 2
            d = en[1:] - en[:-1]
            d = d / np.maximum(np.hypot(*d.T), 1e-9)[:, None]
            hit = 0
            for m, u in zip(mid, d):
                for wj in trams:
                    if wj == wi or self.edges[wj].get("way") == self.edges[wi].get("way"):
                        continue
                    fn = self.edges[wj]["_en"]
                    k = int(np.argmin(np.hypot(*(fn - m).T)))
                    beside = False
                    for j in (k, k + 1):                       # the stretches either side of its nearest point
                        if not 1 <= j < len(fn):
                            continue
                        a, b = fn[j - 1], fn[j]
                        v = b - a
                        L2 = float(v @ v) or 1e-9
                        t = min(max(float((m - a) @ v) / L2, 0.0), 1.0)
                        if np.hypot(*(a + v * t - m)) < twin_m and float(v @ u) / math.sqrt(L2) < -0.9:
                            beside = True
                    if beside:
                        hit += 1
                        break
            if hit * 2 >= len(mid):
                self.pref[wi] = 1

    def near(self, x, y, r):
        c = self.cell
        found = set()
        for cx in range(int(math.floor((x - r) / c)), int(math.floor((x + r) / c)) + 1):
            for cy in range(int(math.floor((y - r) / c)), int(math.floor((y + r) / c)) + 1):
                found.update(self.grid.get((cx, cy), ()))
        out = []
        for s in found:
            p, q = self.sa[s], self.sb[s]
            d = q - p
            L2 = float(d @ d) or 1e-9
            t = min(max(((x - p[0]) * d[0] + (y - p[1]) * d[1]) / L2, 0.0), 1.0)
            pt = p + d * t
            dist = math.hypot(pt[0] - x, pt[1] - y)
            if dist <= r:
                out.append((s, t, dist, pt))
        return out


def resample(en, step):
    seg = np.hypot(*np.diff(en, axis=0).T)
    cum = np.r_[0, np.cumsum(seg)]
    L = cum[-1]
    ds = np.linspace(0, L, max(2, int(math.ceil(L / step)) + 1))
    i = np.clip(np.searchsorted(cum, ds, side="right") - 1, 0, len(seg) - 1)
    t = (ds - cum[i]) / np.maximum(seg[i], 1e-9)
    pts = en[i] + (en[i + 1] - en[i]) * t[:, None]
    dirs = (en[i + 1] - en[i]) / np.maximum(seg[i], 1e-9)[:, None]
    return pts, dirs


def wrong_way(net, cs, p, d, to_side, P):
    """Per candidate position (net.near) of a point p passed in direction d: 2 when it lies on a track against the
    track's direction, 1 when on the wrong one of two tracks without a direction, else 0. to_side: the unit vector
    from p towards the running side."""
    along, lat = [], []
    for s, _, _, pt in cs:
        u = net.sb[s] - net.sa[s]
        u = u / (float(np.hypot(*u)) or 1.0)
        along.append(float(u @ d))
        lat.append(float((pt - p) @ to_side))
    out = []
    for i, (s, _, _, _) in enumerate(cs):
        wi = net.seg[s][0]
        pref = net.pref[wi]
        if abs(along[i]) < 0.7:                       # across the direction of travel: a crossover, a junction
            out.append(0)
        elif pref:
            out.append(2 if pref * along[i] < 0 else 0)
        else:
            way = net.edges[wi].get("way")
            twin = any(net.seg[cs[j][0]][0] != wi and net.edges[net.seg[cs[j][0]][0]].get("way") != way and abs(along[j]) > 0.9
                       and P["twin_min_m"] < lat[j] - lat[i] < P["twin_m"] for j in range(len(cs)))
            out.append(1 if twin else 0)
    return out


def match(net, en, kind, P):
    """Viterbi over the samples of a GTFS polyline. Returns (sample indices matched, path [(edge idx, metres)])."""
    pts, dirs = resample(en, P["sample_m"])
    side = 1.0 if P["running_side"].get(kind, "right") == "right" else -1.0
    cands = []
    for p, d in zip(pts, dirs):
        right = np.array([d[1], -d[0]])
        target = p + right * P["side_m"] * side
        cs = net.near(p[0], p[1], P["cand_m"])
        wrong = wrong_way(net, cs, p, d, right * side, P)
        scored = sorted(((float(np.sum((c[3] - target) ** 2)) / (2 * P["sigma_m"] ** 2) + w * P["wrong_way_cost"], c)
                         for c, w in zip(cs, wrong) if w < 2), key=lambda z: z[0])
        # the best position on each edge, then the best edges: the nearest stretches of one track must not crowd
        # the other track out of the list (it may be the only one that leads on)
        seen, best = set(), []
        for sc in scored:
            wi = net.seg[sc[1][0]][0]
            if wi not in seen:
                seen.add(wi)
                best.append(sc)
        cands.append(best[:P["max_cand"]])
    keep = [i for i, c in enumerate(cands) if c]
    pieces, cur = [], []
    for i in keep:
        if cur and i - cur[-1] > P["gap_samples"]:
            pieces.append(cur); cur = []
        cur.append(i)
    if cur:
        pieces.append(cur)
    out_idx, out_path = [], []
    while pieces:
        piece = pieces.pop(0)
        if len(piece) < 2:
            continue
        vit = lambda q: viterbi(net, pts[q], [cands[i] for i in q], P)   # noqa: E731
        path, stuck, _ = vit(piece)
        if path:
            out_idx += piece
            out_path.append(path)
        else:
            # One impossible step (a missing crossover, a gap in the mapped track, a street the bus may not drive)
            # must not lose the whole run: what is before it and what is after it are matched apart. The step
            # at which no way on is left is where a wrong turn shows, not where it was taken: a train that came
            # in on the only track the graph has there is on the wrong line by the time the lines part. So the
            # cut is put either at that step, or at the earliest sample from which there is a way through to
            # it, whichever leaves the longer stretch in one piece.
            head = piece[:stuck + 1]
            lo, hi = 1, stuck                      # the least j with a way from sample j to the stuck one
            while lo < hi:
                mid = (lo + hi) // 2
                if len(head[mid:]) < 2 or vit(head[mid:])[0]:
                    hi = mid
                else:
                    lo = mid + 1
            cut = lo if len(piece) - lo > stuck else stuck
            pieces[:0] = [piece[:cut], piece[cut:]]
    return pts, out_idx, out_path


def viterbi(net, pts, cands, P):
    n = len(cands)
    acc = np.array([c[0] for c in cands[0]])
    back, routes = [], []
    for k in range(1, n):
        A, B = cands[k - 1], cands[k]
        straight = float(np.hypot(*(pts[k] - pts[k - 1])))
        src = sorted({net.node[(net.seg[a[1][0]][0], net.seg[a[1][0]][1] + j)] for a in A for j in (0, 1)})
        D, Pr = dijkstra(net.G, indices=src, limit=straight * 3 + 200, return_predecessors=True)
        row = {s: i for i, s in enumerate(src)}
        cost = np.full((len(A), len(B)), np.inf)
        how = {}
        for ia, (_, ca) in enumerate(A):
            sa, ta = ca[0], ca[1]
            wa, va = net.seg[sa]
            La = net.cm[wa][va + 1] - net.cm[wa][va]
            ua_n, va_n = net.node[(wa, va)], net.node[(wa, va + 1)]
            for ib, (_, cb) in enumerate(B):
                sb, tb = cb[0], cb[1]
                wb, vb = net.seg[sb]
                Lb = net.cm[wb][vb + 1] - net.cm[wb][vb]
                best, via = math.inf, None
                pa, pb = net.pref[wa], net.pref[wb]
                if sa == sb and (tb - ta) * pa >= 0:
                    best, via = abs(tb - ta) * La, ("same",)
                # out of a's stretch by the end its direction leads to, into b's by the end its direction comes from
                outs = [o for o, ok in (((ua_n, ta * La), pa <= 0), ((va_n, (1 - ta) * La), pa >= 0)) if ok]
                ins = [i for i, ok in (((net.node[(wb, vb)], tb * Lb), pb >= 0), ((net.node[(wb, vb + 1)], (1 - tb) * Lb), pb <= 0)) if ok]
                for x, dx in outs:
                    for y, dy in ins:
                        r = dx + D[row[x], y] + dy
                        if r < best:
                            best, via = r, (x, y)
                if best < math.inf:
                    cost[ia, ib] = abs(best - straight) / P["beta_m"]
                    how[(ia, ib)] = via
        tot = acc[:, None] + cost
        arg = np.argmin(tot, axis=0)
        acc = tot[arg, np.arange(len(B))] + np.array([c[0] for c in B])
        if not np.isfinite(acc).any():
            return None, k, math.inf       # no way from any place of sample k - 1 to any of sample k
        back.append(arg)
        routes.append((how, Pr, row))
    ib = int(np.argmin(acc))
    chosen = [ib]
    for arg in reversed(back):
        ib = int(arg[ib]); chosen.append(ib)
    chosen.reverse()
    path = []

    def pos(c):
        wi, v = net.seg[c[0]]
        return wi, net.cm[wi][v] + c[1] * (net.cm[wi][v + 1] - net.cm[wi][v])
    path.append(pos(cands[0][chosen[0]][1]))
    for k in range(1, n):
        ca, cb = cands[k - 1][chosen[k - 1]][1], cands[k][chosen[k]][1]
        how, Pr, row = routes[k - 1]
        via = how[(chosen[k - 1], chosen[k])]
        if via[0] != "same":
            x, y = via
            nodes = [y]
            while nodes[-1] != x:
                nodes.append(Pr[row[x], nodes[-1]])
                if nodes[-1] < 0:
                    break
            nodes.reverse()
            wa, va = net.seg[ca[0]]
            path.append((wa, net.cm[wa][va] if x == net.node[(wa, va)] else net.cm[wa][va + 1]))
            for a, b in zip(nodes[:-1], nodes[1:]):
                wi, v, fwd = net.edge[(a, b)]
                path.append((wi, net.cm[wi][v] if fwd else net.cm[wi][v + 1]))
                path.append((wi, net.cm[wi][v + 1] if fwd else net.cm[wi][v]))
            wb, vb = net.seg[cb[0]]
            path.append((wb, net.cm[wb][vb] if y == net.node[(wb, vb)] else net.cm[wb][vb + 1]))
        path.append(pos(cb))
    return path, None, float(np.min(acc))


def runs_of(path):
    runs = []
    for wi, m in path:
        if runs and runs[-1][0] == wi:
            runs[-1][2] = m
            continue
        runs.append([wi, m, m])
    return [r for r in runs if abs(r[2] - r[1]) > 0.05]


def between_points(edges, pref, tags, most_m):
    """Rails without a direction of their own that every route through a station's throat shares: a crossover (OSM
    service=crossover), or a piece of at most most_m between two sets of points (ends where three rails or more
    meet). Trains of both directions use these, one after the other."""
    deg = defaultdict(int)
    for e in edges:
        if e["mode"] == "rail":
            deg[e["a"]] += 1; deg[e["b"]] += 1
    return sorted(e["id"] for e in edges if e["mode"] == "rail" and pref.get(e.get("way")) not in ("forward", "backward")
                  and (tags.get(e.get("way"), {}).get("service") == "crossover"
                       or (deg[e["a"]] > 2 and deg[e["b"]] > 2 and e["length"] <= most_m)))


def path_line(net, runs):
    pts = []
    for wi, a, b in runs:
        en, cm = net.edges[wi]["_en"], net.cm[wi]
        s = np.linspace(a, b, max(2, int(abs(b - a) / 2) + 1))
        pts += list(zip(np.interp(s, cm, en[:, 0]), np.interp(s, cm, en[:, 1])))
    return np.array(pts)


def rows(path):
    with open(path, newline="", encoding="utf-8-sig") as f:
        yield from csv.DictReader(f)


def build(ctx):
    P = ctx.params["transit"]
    g = load(ctx.dep("scene_transport"))
    edges = [e for e in g["edges"] if e["mode"] in RAIL_MODES]
    for e in edges:
        e["_en"] = np.array(e["en"], float)
    tags = way_tags(json.loads((ctx.dep("fetch_osm_transport") / "transport.json").read_text())["elements"])
    # a street with rails that is one-way: its trams run its way
    pref = {w: t.get("railway:preferred_direction") or ("forward" if t.get("railway") == "tram" and t.get("highway") and t.get("oneway") == "yes" else None)
            for w, t in tags.items()}
    net = Network(edges, pref, P["twin_m"], back_cost=P["back_cost"])
    # the roads a bus may drive, each the way it may drive it: a one-way street as drawn, unless buses may also
    # come the other way
    roads, dirs = [], []
    for e in g["edges"]:
        if e["mode"] != "road":
            continue
        a = access_flags(tags.get(e["way"], {}))
        if not a & A_BUS:
            continue
        e["_en"] = np.array(e["en"], float)
        roads.append(e)
        dirs.append(1 if e["oneway"] and not a & A_BUS_BACK else 0)
    nets = {"bus": Network(roads, dirs=dirs)}
    area = area_polygon(ctx.area)
    gdir = raw_dir() / P["gtfs_dir"]
    routes = {r["route_id"]: r for r in rows(gdir / "routes.txt") if r["route_type"] in KIND}
    cal = list(rows(gdir / "calendar.txt"))
    caldates = list(rows(gdir / "calendar_dates.txt"))
    DOW = ["monday", "tuesday", "wednesday", "thursday", "friday", "saturday", "sunday"]
    day_mask = defaultdict(int)
    for day, wd, bit in P["days"]:
        sv = {c["service_id"] for c in cal if c["start_date"] <= day <= c["end_date"] and c[DOW[wd]] == "1"}
        for c in caldates:
            if c["date"] == day:
                (sv.add if c["exception_type"] == "1" else sv.discard)(c["service_id"])
        for s in sv:
            day_mask[s] |= bit
    trips = defaultdict(lambda: defaultdict(int))
    shape_info = {}
    for t in rows(gdir / "trips.txt"):
        r = routes.get(t["route_id"])
        if r is None or t["service_id"] not in day_mask or not t.get("shape_id"):
            continue
        kind = KIND[r["route_type"]]
        shape_info.setdefault(t["shape_id"], {"kind": kind, "lines": set()})["lines"].add(r["route_short_name"])
        for bit in (1, 2, 4):
            if day_mask[t["service_id"]] & bit:
                trips[t["shape_id"]][bit] += 1
    shapes = defaultdict(list)
    for r in rows(gdir / "shapes.txt"):
        if r["shape_id"] in shape_info:
            shapes[r["shape_id"]].append((int(r["shape_pt_sequence"]), float(r["shape_pt_lon"]), float(r["shape_pt_lat"])))
    x0, y0, x1, y1 = area.bounds
    out, tot_in, tot_cov = [], defaultdict(int), defaultdict(int)
    done = {}                 # many bus lines share their way through the area: each way is matched once
    for sid, pts in shapes.items():
        pts.sort()
        e, n = lonlat_to_en(np.array([p[1] for p in pts]), np.array([p[2] for p in pts]))
        en = np.column_stack((e, n))
        if not ((en[:, 0] > x0 - 200) & (en[:, 0] < x1 + 200) & (en[:, 1] > y0 - 200) & (en[:, 1] < y1 + 200)).any():
            continue
        line = shapely.linestrings(en)
        if not line.intersects(area):
            continue
        # the part of the shape near the area, with 300 m either side, matched
        near = shapely.contains_xy(area.buffer(300), en[:, 0], en[:, 1])
        k = np.flatnonzero(near)
        lo, hi = max(k[0] - 1, 0), min(k[-1] + 2, len(en))
        sub = en[lo:hi]
        kind = shape_info[sid]["kind"]
        nk = nets.get(kind, net)
        key = (kind, np.round(sub).astype(np.int64).tobytes())
        if key not in done:
            done[key] = match(nk, sub, kind, P)
        samples, idx, paths = done[key]
        inside = shapely.contains_xy(area, samples[:, 0], samples[:, 1])
        runs = [r for r in (runs_of(p) for p in paths) if r]
        covered = np.zeros(len(samples), bool)
        for rr in runs:
            pl = path_line(nk, rr)
            if len(pl) >= 2:
                d = shapely.distance(shapely.linestrings(pl), shapely.points(samples))
                covered |= d <= P["covered_within_m"] + P["side_m"]
        # where the GTFS polyline cuts a corner (it is coarse), it is covered when it is matched at all
        matched = np.zeros(len(samples), bool); matched[idx] = True
        n_in, n_cov = int(inside.sum()), int((inside & (covered | matched)).sum())
        tot_in[kind] += n_in; tot_cov[kind] += n_cov
        out.append({"shape": sid, "kind": kind, "lines": sorted(shape_info[sid]["lines"]),
                    "trips": {"weekday": trips[sid][1], "saturday": trips[sid][2], "sunday": trips[sid][4]},
                    "samples_in_area": n_in, "covered": n_cov, "share": round(n_cov / n_in, 4) if n_in else None,
                    "near_share": round(float((inside & covered).sum() / n_in), 4) if n_in else None,
                    "runs": [[[nk.edges[wi]["id"], round(a, 1), round(b, 1)] for wi, a, b in rr] for rr in runs],
                    "uncovered": [[round(float(x), 1), round(float(y), 1)] for x, y in samples[inside & ~(covered | matched)][:20]]})
    out = [o for o in out if o["samples_in_area"]]
    ctx.write_json("transit.json", {"source": "GTFS, Administration des transports publics / data.public.lu, CC BY",
                                     "days": P["days"], "shapes": out,
                                     # tracks the map says are driven both ways (a single line)
                                     "between_points": between_points(edges, pref, tags, P["points_m"]),
                                     "both_ways": sorted(e["id"] for e in edges if pref.get(e.get("way")) == "both")})
    rail_in = sum(v for k, v in tot_in.items() if k != "bus")
    rail_cov = sum(v for k, v in tot_cov.items() if k != "bus")
    return {"shapes": len(out), "by_kind": {k: sum(1 for o in out if o["kind"] == k) for k in KIND.values()},
            "samples_in_area": rail_in, "covered": rail_cov, "share": round(rail_cov / rail_in, 4) if rail_in else None,
            "bus_samples_in_area": tot_in["bus"], "bus_covered": tot_cov["bus"],
            "bus_share": round(tot_cov["bus"] / tot_in["bus"], 4) if tot_in["bus"] else None,
            "ways_matched": len(done), "rail_edges": len(edges), "bus_roads": len(roads)}
