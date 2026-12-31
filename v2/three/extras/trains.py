"""Trains at rest in the yards (spec: v2/docs/specs/extras.md rule 9): on sidings only, never on a track the timetable uses, clear of every switch. Where the sidings
are is OpenStreetMap's; which trains stand there is the drawing's. The coaches are the map's own (v2/layers/models.py)."""
from __future__ import annotations

import json
from collections import Counter

import numpy as np
import shapely
from shapely.geometry import LineString
from shapely.ops import substring

from v2.layers import models as M
from v2.three.extras.shapes import polygons

GREY, RUST, STEEL = (120, 124, 130), (150, 84, 58), (168, 172, 178)
BOXES = [(214, 74, 52), (40, 104, 170), (236, 160, 48), (60, 140, 96), (232, 232, 226), (120, 60, 110)]
# whose train it is: what CFL's red, white and green become
LIVERY = {"CFL": {}, "TER": {M.CFL_RED: (0, 92, 168), M.TRAIN_WHITE: (238, 240, 242), M._c("vehicles", "train_green"): (120, 190, 60)},
          "DB": {M.TRAIN_WHITE: (226, 40, 36), M.CFL_RED: (190, 24, 28), M._c("vehicles", "train_green"): (240, 240, 240)},
          "SNCB": {M.CFL_RED: (250, 204, 40), M.TRAIN_WHITE: (206, 210, 214), M._c("vehicles", "train_green"): (0, 72, 150)}}
CLEAR_TRACK, CLEAR_USED, GAP = 3.7, 3.2, 1.0       # m: from another track's middle (none so near a switch), from a track in use, between vehicles


def container(i):
    L = 19.6
    p = [M.box(x, 0, 0.0, 2.0, 2.2, 0.85, M.DARK) for x in (-7, 7)] + [M.box(0, 0, 0.85, L, 2.5, 0.3, RUST)]
    n = 1 + i % 2
    return p + [M.box((k - (n - 1) / 2) * 6.3 * (3 - n), 0, 1.15, 6.06 * (3 - n), 2.44, 2.6, BOXES[(i * 3 + k) % 6]) for k in range(n)]


def hopper(i):
    p = [M.box(x, 0, 0.0, 2.0, 2.2, 0.85, M.DARK) for x in (-4.6, 4.6)]
    return p + [M.hexa(-6.6, 6.6, -1.1, 1.1, 0.85, 1.7, RUST), M.hexa(-6.8, 6.8, -1.4, 1.4, 1.7, 3.5, (RUST, GREY, (96, 120, 90))[i % 3])]


def tank(i):
    p = [M.box(x, 0, 0.0, 2.0, 2.2, 0.85, M.DARK) for x in (-5, 5)] + [M.box(0, 0, 0.85, 14.4, 2.3, 0.25, GREY)]
    r = np.array([(np.cos(a), np.sin(a)) for a in np.arange(9) * np.pi / 4 + np.pi / 8]) * 1.35
    q = [[(-6.8, *a), (6.8, *a), (6.8, *b), (-6.8, *b)] for a, b in zip(r[:-1], r[1:])]
    q += [[(x, *r[0]), (x, *r[k]), (x, *r[k + 1]), (x, *r[k + 1])] for x in (-6.8, 6.8) for k in range(1, 7)]
    Q = np.array(q, float) + [0, 0, 2.5]
    return p + [(Q, (STEEL, (232, 232, 226), (60, 64, 70))[i % 3], None), M.box(0, 0, 3.8, 1.2, 1.0, 0.35, GREY)]


def faces_of(parts, paint=None):
    """A model's faces, each with its colour, looking outward: (quad, colour)."""
    for v, col, *_ in parts:
        col, mid = (paint or {}).get(tuple(col), col), v.reshape(-1, 3).mean(0)
        for q in v if v.ndim == 3 else [v[list(f)] for f in M.FACES[1:]]:
            n = np.cross(q[1] - q[0], q[2] - q[0])
            n = np.cross(q[2] - q[0], q[3] - q[0]) if np.linalg.norm(n) < 1e-9 else n
            yield (q if n @ (q.mean(0) - mid) >= 0 else q[::-1]), col


def make_up(room, seed):
    """The vehicles of one train of at most this length: (length, parts, livery, turned about)."""
    r = np.random.default_rng(seed)
    if r.random() < 0.3:                                                                  # goods wagons, a kind or two together
        kind, out = r.integers(3), []
        for k in range(int(r.integers(4, 14))):
            f, L = ((container, 19.8), (hopper, 13.8), (tank, 14.6))[kind]
            out.append((L, f(int(r.integers(12))), "CFL", False))
        head = []
    else:
        who = r.choice(["CFL", "CFL", "CFL", "TER", "DB", "SNCB"])
        n = int(r.integers(1, 5))
        head = [(26.0, M.coach(True), who, False)]
        out = [(26.0, M.coach(False), who, False)] * n + ([(19.0, M.loco(), who, False)] if r.random() < 0.6 else [(26.0, M.coach(True), who, True)])
    got, long = [], 0.0
    for v in [*head, *out]:
        if long + v[0] + GAP > room:
            break
        got.append(v)
        long += v[0] + GAP
    return got if len(got) > 1 or not head else []


def used_tracks(world, outline):
    """The tracks trains run on by the timetable, as lines: those on the map."""
    V, T = (json.loads((world / f).read_text()) for f in ("vehicles.json", "transit.json"))
    o, k = np.asarray(V["origin_en"][:2], float), V["unit_m"]
    shapes = {t["s"] for t in T["trips"] if t["k"] == "train"}
    lines = [LineString(np.asarray(T["shapes"][s], float).reshape(-1, 2) * [k, -k] + o).intersection(outline.envelope).simplify(0.05) for s in shapes]
    lines = [g for g in lines if not g.is_empty]
    assert lines or not shapes, "no train of the timetable is on the map: its paths are not read right"
    return lines


def runs(line, most=20.0):
    """A line cut where it turns more sharply than a train can: two sidings that meet at a switch are joined end to end, and lead back beside themselves."""
    p = np.asarray(line.coords)[:, :2]
    d = np.diff(p, axis=0)
    turn = np.abs((np.diff(np.degrees(np.arctan2(d[:, 1], d[:, 0]))) + 180) % 360 - 180)
    cut = [0, *(np.nonzero(turn > most)[0] + 1), len(p) - 1]
    return [LineString(p[a:b + 1]) for a, b in zip(cut[:-1], cut[1:])]


def standing_trains(J):
    rail = J.inside(J.osm.where(lambda t: t.get("railway") == "rail"))
    yard = [g for _, t, g in rail if t.get("service") in ("yard", "siding", "spur") and t.get("tunnel", "no") == "no" and t.get("bridge", "no") == "no"]
    lines = [r for g in shapely.get_parts(shapely.line_merge(shapely.union_all(yard))) for r in runs(g)]
    every, used = [g for *_, g in rail], [g.buffer(CLEAR_USED) for g in used_tracks(J.world, J.outline)]
    busy = shapely.STRtree(used)
    tree = shapely.STRtree(every)
    ways = [LineString(np.asarray(e["en"], float)[:, :2]).buffer(e["width"] / 2 + 3) for e in J.graph["edges"] if e["mode"] in ("road", "path", "tram") and e["structure"] == "ground" and len(e["en"]) > 1]
    cross = shapely.STRtree(ways)
    foot = shapely.STRtree(solid := [shapely.union_all(polygons(g)) for g in J.footprints()])
    S, said, J.standing = J.shapes, Counter(), []
    on_map, taken = J.outline.buffer(-3), []                                              # taken: the tracks under the trains already placed
    for g in sorted(lines, key=lambda q: -q.length):
        if g.length < 60:
            continue
        # where a train may stand: no other track beside it nearer than a yard's, none in use, no way across, no shed
        near = []
        for i in tree.query(g.buffer(CLEAR_TRACK), "intersects"):
            other = every[i].difference(g.buffer(0.3))                                    # (its own ways, joined in g, are no others)
            if not other.is_empty:
                near.append(other.buffer(CLEAR_TRACK, cap_style="flat"))
        near += [used[i] for i in busy.query(g, "intersects")] + [ways[i] for i in cross.query(g, "intersects")] + [solid[i].buffer(2.2) for i in foot.query(g.buffer(2.2), "intersects")]
        for part in shapely.get_parts(g.intersection(on_map).difference(shapely.union_all(near))):
            if part.is_empty or part.length < 50:
                continue
            seed = int(part.centroid.x * 3 + part.centroid.y * 7)
            r = np.random.default_rng(seed)
            s = 6.0 + r.uniform(0, 12)
            while part.geom_type == "LineString" and s < part.length - 45:
                if r.random() < 0.4:                                                      # (part of a yard is empty)
                    s += r.uniform(50, 140)
                    continue
                train = make_up(part.length - s - 6, int(r.integers(1 << 30)))
                if not train:
                    break
                under = substring(part, s, s + sum(v[0] + GAP for v in train))
                if any(under.distance(o) < CLEAR_TRACK - 0.2 for o in taken):               # (a track that comes back beside itself)
                    s += 20
                    continue
                taken.append(under)
                for long, parts, who, turned in train:
                    a, b = (np.asarray(part.interpolate(s + long * q).coords[0]) for q in (0.18, 0.82))       # on its bogies
                    s += long + GAP
                    z = J.ground.at([a, b]) + 0.32
                    a, b = np.append(a, z[0]), np.append(b, z[1])
                    if turned:
                        a, b = b, a
                    u = (b - a) / np.linalg.norm(b - a)
                    v = np.cross([0, 0, 1.0], u)
                    v /= np.linalg.norm(v)
                    R = np.stack([-u, -v, np.cross(u, v)])                                  # (a cab's nose is at +x: ahead of its train)
                    S.thing()                                                             # (gathered by wide squares: a yard is few files, few draws)
                    for q, col in faces_of(parts, LIVERY[who]):
                        S.quad(*(q @ R + (a + b) / 2), col)
                    J.standing.append(LineString([a[:2], b[:2]]))
                    said["vehicles"] += 1
                said["trains"] += 1
                J.at.append(["train", train[0][2], *np.round((a + b)[:2] / 2, 1).tolist(), 0.7, -0.7])
                s += r.uniform(8, 60)
    J.said["standing_trains"] = dict(said)
