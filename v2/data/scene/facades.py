"""Scene: the facade layout of every wall: floors and a window grid (spec: v2/docs/specs/facades.md).

Windows are known positions, straight by construction (PLAN_V2 section 6). For each LoD2 wall polygon:
  1. Wall frame: u along the wall's base (metres from its first base corner), v up (metres above the wall's lowest
     point), outward normal from the building's footprint. The wall's outline in (u, v) is its polygon.
  2. Walls that get no windows: shorter than min_wall_len_m, lower than min_wall_height_m, not vertical (> 10 deg
     off), or party walls (another building's wall within party_wall_tol_m, facing the other way, overlapping at
     least party_wall_min_overlap of the shorter one).
  3. Floors: the wall's eave height H (the lowest top of the outline along it) gives
     floors = max(1, min(max_floors, 1 + floor((H - ground_floor_m) / floor_m + 0.35))) when H >= ground_floor_m,
     else 1. Floor k's floor line is v = 0 for k = 0, ground_floor_m + (k - 1) floor_m after.
  4. Bays: n = floor((L - 2 edge_margin_m) / bay_m); n = 1 when the wall fits one window. Bays are centred on the
     wall: centre of bay i at u = L/2 + (i - (n - 1)/2) * (L - 2 edge_margin_m) / n.
  5. A window (window_w_m x window_h_m, sill_m above its floor line) is kept only when its rectangle, grown by
     inset_m, lies inside the wall outline (so gables and stepped walls lose the windows that don't fit).
  6. Places of worship (the owner's decisions of 13 Nov 2026; worship.py tells them from the data). The walls of a
     church, a cathedral or a chapel get the church rule in place of rule 4 and 5 (church.py). First each church
     wall's outward side is set by the building's footprint, and what a neighbour's wall covers is cut out of
     its outline. ACT gives many of a church's walls in pieces (triangles), which cannot hold a tall window, so the
     church's walls that lie in one plane and touch are then joined into one wall (a record of its own at the end
     of the list, "merged": the walls it is made of; walls that are not planar stay out). Each joined wall gets
     one row of windows sized to it (tall, with tracery where they are big enough; round on a low wall; none on a
     lower one), in its clear spans: the stretches along it where the wall is whole from under the sills to
     over the tops (between two buttresses, beside a porch). A tower wall also gets louvred belfry openings near
     its top. The church's one entrance front gets a portal and, where it fits, a rose window. Long rows get
     buttresses between their bays, and every wall high enough a string course under the sills. No shop fronts.
     Doors stay where the door rules put them, but for the one the portal replaces.
  7. Dormers (rule 13; the owner's decision of 22 Nov 2026, "Model's details, painted surfaces"). ACT gives a
     dormer as a BuildingInstallation: its front, its cheeks and its little roof, with no back (that is in the
     roof). Of each installation on a roof, the largest upright face is its front when no face of comparable
     size looks the other way (a chimney has four sides) and it is as wide and as high as a window needs. It gets
     one window, centred, sized to the face, kept only when it lies inside the face's outline (`dormer_fronts`).
     Each such front is a record of its own after every other wall ("dormer": true), so every other opening
     keeps its place in the order.
  8. Landmarks as they are (rules 31 to 35; the owner's decision of 23 Nov 2026). The church rule is a layout, not
     a survey. A building entered in v2/data/structures/landmark_facades.json has its walls described one by one
     from named sources; each description's openings replace the rule's on the joined wall it names
     (landmarks.py). A wall that is not described keeps the rule.
  9. Fortifications (rule 36; the owner's review note of 4 Dec 2026). A building entered in
     v2/data/structures/landmark_styles.json with kind "fortification" (a gate or a tower of the walls) is no house:
     its walls keep none of the rule's windows, doors or shop fronts ("no_windows": "fortification").
 10. Fronts as the photos show them (the owner, 6 Dec 2026: "I want a true to reality design"). The state model
     has a photo of every wall; fronts.py reads from them, per building, the storeys, the spacing and the form of
     the windows. Where a building has them, rules 3 and 4 take the storey heights (ground_m, floor_m), the bay
     (bay_m: the wall gets round(L / bay_m) windows) and the window's size from there; a glazed front's glass runs
     from post to post and from a low sill to the slab; a front with no window in its photos gets none; a grand
     (historic) front, and one whose ground storey was read as plain, stone or arches, gets no shop fronts by the
     shopping-street rule (OSM's own shops stay). A wall's record names
     the storey heights used ("ground_m", "floor_m"), for the art's floor lines.
 11. Openings as the photos show them (the owner, 7 Dec 2026, with a photograph of the Hotel de Ville: "your
     hotel de ville is nothing like this"). Where a detector found a wall's windows on its photo (fronts.py rules
     7 to 9), the wall has those windows, row by row, in place of rules 3 to 5, also where rule 2 had left it
     without ("heads": the rows whose windows have a stone head over them, and its height). A wall of such a
     building that was not seen gets the building's rows at their altitudes, as many windows as the building's
     bay gives it, of the building's window size (`layout_rows`). The storey lines lie under the rows' sills.
Output facades.json: per wall {building, wall id, base [e, n, z] x 2, normal [e, n], length, height, floors, bays,
party, windows: [[u0, v0, u1, v1], ...]}; a church's walls also "worship" (the head of its windows) and "house_rule"
(what the house rule had given the wall: see `build`), its joined walls "merged", windows with their kind
([u0, v0, u1, v1, "lancet" | "traceried" | "oculus" | "rose" | "belfry"]), "tower", "front", "buttresses" and
"courses"; a described wall also "landmark" (the description's name) and "measured", and its windows their head
([..., kind, "pointed" | "round" | "flat"]); "worship": the places of worship, by building id, each with its entrance
front and how it was told; and "landmarks": per described building what was set and what did not fit.
"""
from __future__ import annotations

import math

import numpy as np
from shapely import STRtree, contains_xy
from shapely.affinity import affine_transform, translate
from shapely.geometry import LineString, Polygon, box
from shapely.ops import unary_union

from v2.data.scene.buildings import footprints, load
from v2.data.scene.frames import eave_height, wall_frame


def layout(poly, L, H, p, seen=None):
    """The window rectangles (u0, v0, u1, v1) of one wall. `seen`: the building's front as its photos show it
    (fronts.py; rule 10): its storey heights, its windows' spacing and size in place of the rule's."""
    seen = seen or {}
    gf, fm = seen.get("ground_m") or p["ground_floor_m"], seen.get("floor_m") or p["floor_m"]
    if H >= gf:
        floors = 1 + int(math.floor((H - gf) / fm + 0.35))
    else:
        floors = 1
    floors = max(1, min(p["max_floors"], floors))
    ww, wh = seen.get("window") or (p["window_w_m"], p["window_h_m"])
    if seen.get("floor_m") and seen.get("form") == "tall":     # tall windows grow with a high storey (a town hall's)
        wh = max(wh, 0.5 * fm - 0.3)
        ww = max(ww, 0.25 * wh + 0.65)
    usable = L - 2 * p["edge_margin_m"]
    if seen.get("bay_m"):                      # the spacing seen: as many windows as it gives this wall
        bays = int(round(L / seen["bay_m"])) if usable >= min(seen["bay_m"], ww + 0.4) else 0
        bays = min(bays, int(usable // (min(ww, 0.9) + 0.3))) if usable > 0 else 0
    else:
        bays = int(usable // p["bay_m"]) if usable >= p["bay_m"] else 0
    if bays <= 0:
        bays = 1 if L >= min(ww, p["window_w_m"]) + 2 * p["inset_m"] else 0
    wins = []
    if bays:
        pitch = usable / bays if usable > 0 else L
        if seen.get("kind") == "glazed" or seen.get("form") == "band":
            ww = pitch - (0.25 if seen.get("kind") == "glazed" else 0.12)      # glass from post to post
        ww = min(ww, pitch - 0.25) if bays > 1 else min(ww, L - 2 * p["inset_m"] - 0.1)
        sill = p["sill_m"]
        if seen.get("kind") == "glazed":
            sill, wh = 0.55, fm - 1.0                                          # glass from a low sill to the slab
        lines = [0.0] + [gf + (k - 1) * fm for k in range(1, floors)]
        shrink = poly.buffer(-p["inset_m"], join_style=2)
        for i_, v in enumerate(lines):
            top = (lines[i_ + 1] if i_ + 1 < len(lines) else v + (gf if i_ == 0 else fm))
            h = max(0.5, min(wh, top - v - sill - 0.3))
            for i in range(bays):
                cu = L / 2 + (i - (bays - 1) / 2) * pitch
                r = (cu - ww / 2, v + sill, cu + ww / 2, v + sill + h)
                if ww >= 0.4 and not shrink.is_empty and shrink.contains(box(*r)):
                    wins.append([round(x, 3) for x in r])
    return floors, bays, wins


def layout_rows(poly, L, z0, seen, p):
    """The windows of a wall whose photo did not show them, on a building whose main wall's did (rule 11): its
    rows at the same altitudes (`rows_z`), as many windows as the building's bay gives this wall, of its size."""
    ww = seen["window"][0]
    pitch0 = seen.get("bay_m") or max(p["bay_m"], ww + 0.8)
    usable = L - 2 * p["edge_margin_m"]
    bays = int(round(L / pitch0)) if usable >= ww + 0.4 else 0
    bays = min(bays, int(usable // (ww + 0.3))) if usable > 0 else 0
    if bays <= 0:
        return 0, 0, []
    pitch = usable / bays
    shrink = poly.buffer(-p["inset_m"], join_style=2)
    wins, rows = [], 0
    for a, b, _ in seen["rows_z"]:
        v0, v1 = a - z0, b - z0
        if v0 < 0.3:
            continue
        n = 0
        for i in range(bays):
            cu = L / 2 + (i - (bays - 1) / 2) * pitch
            r = (cu - ww / 2, v0, cu + ww / 2, v1)
            if not shrink.is_empty and shrink.contains(box(*r)):
                wins.append([round(x, 3) for x in r])
                n += 1
        rows += n > 0
    return rows, bays, wins


def clear_spans(poly, L, v0, v1, margin):
    """The stretches (u0, u1) along a wall where its outline is whole from v0 to v1, each kept `margin` away from
    where it is not (a buttress standing in front of it, a porch, a step in its top or bottom)."""
    band = box(0.0, v0, L, v1)
    gone = band.difference(poly.buffer(1e-6))
    blocked = sorted((g.bounds[0] - margin, g.bounds[2] + margin) for g in getattr(gone, "geoms", [gone])
                     if not g.is_empty and g.area > 1e-6)
    spans, at = [], 0.0
    for a, b in blocked:
        if a > at:
            spans.append((at, min(a, L)))
        at = max(at, b)
    if at < L:
        spans.append((at, L))
    return [(a, b) for a, b in spans if b - a > 1e-6]


def join_walls(members, tol_cos=0.9994, tol_m=0.15):
    """The walls of one building that lie in one plane and touch, as joined walls. `members`: wall frames (dicts with
    o, u, n, poly, L, z0 and "i", their index). Returns [{o, u, n, poly, L, z0, members: [i, ...]}], each a wall
    frame like wall_frame's: u along the wall from its left end seen from outside, v up from its lowest point."""
    groups = []
    for w in sorted(members, key=lambda w: -w["L"]):
        for g in groups:
            if float(np.dot(w["n"], g["n"])) > tol_cos and abs(float(np.dot(w["o"] - g["o"], g["n"]))) < tol_m:
                g["walls"].append(w)
                break
        else:
            groups.append({"o": w["o"], "u": w["u"], "n": w["n"], "walls": [w]})
    out = []
    for g in groups:
        polys = []
        for w in g["walls"]:
            c = np.array(w["poly"].exterior.coords)
            xy = w["o"][None, :] + c[:, :1] * w["u"][None, :]
            q = Polygon(np.column_stack([(xy - g["o"]) @ g["u"], w["z0"] + c[:, 1]]))
            polys.append(q if q.is_valid else q.buffer(0))
        whole = unary_union([q.buffer(0.03, join_style=2) for q in polys]).buffer(-0.03, join_style=2)
        for part in getattr(whole, "geoms", [whole]):
            if part.geom_type != "Polygon" or part.area < 1.0:
                continue
            s0, z0, s1, _ = part.bounds
            ring = np.array(part.exterior.coords) - [s0, z0]
            near = part.buffer(0.05)
            out.append({"o": g["o"] + g["u"] * s0, "u": g["u"], "n": g["n"], "poly": Polygon(ring), "L": float(s1 - s0),
                        "z0": float(z0), "members": [w["i"] for w, q in zip(g["walls"], polys) if near.contains(q.representative_point())]})
    return out


def dormer_fronts(verts, tris, tri_kind, tri_bld, origin, blds, p):
    """Rule 7: the fronts of the dormers among the installations of the buildings' mesh (scene_buildings'
    mesh.npz: every surface triangulated on its own vertices, kind 3 = installation), each with its one window.
    Returns wall records in facades.json's form, in the order of the buildings and, on a building, from west
    to east, south to north and low to high."""
    from scipy.sparse import coo_matrix
    from scipy.sparse.csgraph import connected_components
    sel = np.flatnonzero(np.asarray(tri_kind) == 3)
    if not len(sel):
        return []
    T = np.asarray(tris)[sel]; V = np.asarray(verts, float)
    # a surface: the triangles on one set of vertices
    used, inv = np.unique(T, return_inverse=True)
    t = inv.reshape(T.shape)
    g = coo_matrix((np.ones(len(t) * 2), (np.r_[t[:, 0], t[:, 1]], np.r_[t[:, 1], t[:, 2]])), shape=(len(used), len(used)))
    _n, vlab = connected_components(g, directed=False)
    surf_of = vlab[t[:, 0]]
    surfaces = {}
    for s in np.unique(surf_of):
        tt = T[surf_of == s]
        P = V[tt]                                             # (n, 3, 3)
        cr = np.cross(P[:, 1] - P[:, 0], P[:, 2] - P[:, 0])
        area = 0.5 * np.linalg.norm(cr, axis=1)
        if area.sum() < 1e-4:
            continue
        nrm = cr.sum(0)
        nrm = nrm / max(np.linalg.norm(nrm), 1e-9)
        cen = (P.mean(1) * area[:, None]).sum(0) / area.sum()
        surfaces[int(s)] = {"tris": P, "n": nrm, "area": float(area.sum()), "c": cen,
                            "b": int(np.asarray(tri_bld)[sel][surf_of == s][0])}
    # an installation: surfaces of one building that share a corner
    parent = {s: s for s in surfaces}

    def find(a):
        while parent[a] != a:
            parent[a] = parent[parent[a]]
            a = parent[a]
        return a
    at = {}
    for s, q in surfaces.items():
        for k in {(q["b"], *np.round(v * 50).astype(int)) for v in q["tris"].reshape(-1, 3)}:
            if k in at:
                parent[find(s)] = find(at[k])
            else:
                at[k] = s
    groups = {}
    for s in surfaces:
        groups.setdefault(find(s), []).append(s)
    out = []
    for members in groups.values():
        qs = [surfaces[s] for s in members]
        b = blds[qs[0]["b"]]
        up = [q for q in qs if abs(q["n"][2]) < 0.2 and q["area"] >= p["dormer_min_face_m2"]]
        if not up:
            continue
        f = max(up, key=lambda q: q["area"])
        nh = f["n"][:2] / max(np.linalg.norm(f["n"][:2]), 1e-9)
        allc = np.concatenate([q["tris"].reshape(-1, 3) for q in qs])
        if np.dot(nh, f["c"][:2] - allc[:, :2].mean(0)) < 0:      # outward: away from the installation's middle
            nh = -nh
        back = [q for q in up if q is not f and np.dot(q["n"][:2] / max(np.linalg.norm(q["n"][:2]), 1e-9), nh) < -0.8
                and q["area"] > p["dormer_back_share"] * f["area"]]
        if back:                                              # four sides: a chimney, a lift head
            continue
        pts = f["tris"].reshape(-1, 3)
        z0 = float(pts[:, 2].min())
        if z0 < b["eave_z"] - p["dormer_under_eave_m"]:           # not on the roof: a porch, a balcony
            continue
        u = np.array([-nh[1], nh[0]])
        a = pts[:, :2] @ u
        o = pts[:, :2][np.argmin(a)]                          # the front's first base corner
        L = float(a.max() - a.min())
        tri2 = [Polygon([((q[:2] - o) @ u, q[2] - z0) for q in tri]) for tri in f["tris"]]
        poly = unary_union([t_ for t_ in tri2 if t_.is_valid and t_.area > 1e-6])
        if poly.geom_type != "Polygon" or not (p["dormer_min_w_m"] <= L <= p["dormer_max_w_m"]):
            continue
        H = eave_height(poly, L)
        if H < p["dormer_min_h_m"] or poly.bounds[3] > p["dormer_max_h_m"]:
            continue
        w = min(max(p["dormer_window_w_share"] * L, p["dormer_window_min_m"]), p["window_w_m"])
        h = min(p["dormer_window_h_share"] * H, p["window_h_m"])
        v0 = p["dormer_sill_share"] * H
        r = [round(L / 2 - w / 2, 3), round(v0, 3), round(L / 2 + w / 2, 3), round(v0 + h, 3)]
        if h < p["dormer_window_min_m"] or not poly.contains(box(r[0] - p["dormer_inset_m"], r[1] - p["dormer_inset_m"],
                                                                 r[2] + p["dormer_inset_m"], r[3] + p["dormer_inset_m"])):
            continue
        e0 = o + np.asarray(origin, float)
        base = [[float(e0[0]), float(e0[1]), z0], [float(e0[0] + u[0] * L), float(e0[1] + u[1] * L), z0]]
        out.append({"building": b["id"], "base": [[round(x, 3) for x in q] for q in base],
                    "normal": [round(float(x), 4) for x in nh], "length": round(L, 3), "height": round(H, 3),
                    "outline": [[round(x, 3), round(y, 3)] for x, y in poly.exterior.coords],
                    "floors": 1, "bays": 1, "party": False, "no_windows": None, "windows": [r], "doors": [],
                    "shopfronts": [], "dormer": True, "_b": qs[0]["b"]})
    out.sort(key=lambda w: (w["_b"], w["base"][0][0], w["base"][0][1], w["base"][0][2]))
    seen = {}
    for w in out:
        k = seen[w["building"]] = seen.get(w["building"], 0) + 1
        w["wall"] = f"{w['building']}:dormer:{k}"
        del w["_b"]
    return out


def fortify(walls, styles):
    """Rule 9, in place: the walls of a building that landmark_styles.json (`styles`) enters with kind
    "fortification" keep no window, door or shop front of the house rule; a place of worship's walls are left alone.
    Returns the fortifications' ids and the number of openings left out."""
    forts = {k for k, v in styles.get("buildings", {}).items() if v.get("kind") == "fortification"}
    n = 0
    for w in walls:
        if w["building"] in forts and not w.get("worship"):
            n += len(w["windows"]) + len(w.get("doors", [])) + len(w.get("shopfronts", []))
            w.update(windows=[], doors=[], shopfronts=[], floors=0, bays=0, no_windows="fortification")
    return forts, n


def build(ctx):
    p = ctx.params["facades"]
    blds = load(ctx.dep("scene_buildings"))
    fps = footprints(blds)
    from v2.data.scene.fronts import load_fronts
    seen_of = load_fronts(ctx.dep("scene_fronts"))["buildings"]    # rule 10: each building as its photos show it
    walls = []
    for bi, b in enumerate(blds):
        cen = np.array(fps[bi].centroid.coords[0])
        for w in b["walls"]:
            fr = wall_frame(w["ring"], cen, fps[bi])
            if fr is None:
                continue
            o, u, nrm, poly, L, z0, flat = fr
            if not poly.is_valid:
                poly = poly.buffer(0)
            base = [[*map(float, o), z0], [*map(float, o + u * L), z0]]
            walls.append({"b": bi, "building": b["id"], "wall": w["id"], "o": o, "u": u, "n": nrm, "poly": poly,
                          "L": L, "z0": z0, "flat": flat, "base": base})
    # party walls: another building's wall on the same line, facing the other way
    segs = [LineString([w["base"][0][:2], w["base"][1][:2]]) for w in walls]
    tree = STRtree(segs)
    party = np.zeros(len(walls), bool)
    for i, w in enumerate(walls):
        if w["L"] < 0.5:
            continue
        for j in tree.query(segs[i].buffer(p["party_wall_tol_m"])):
            v = walls[j]
            if v["b"] == w["b"] or np.dot(v["n"], w["n"]) > -0.9:
                continue
            ov = segs[j].buffer(p["party_wall_tol_m"], cap_style=2).intersection(segs[i]).length
            if ov >= p["party_wall_min_overlap"] * min(w["L"], v["L"]):
                party[i] = True
                break
    out = []
    n_win = 0
    n_seen = {"walls": 0, "windows": 0, "by_rows": 0}
    for i, w in enumerate(walls):
        H = eave_height(w["poly"], w["L"])
        reason = None
        if party[i]:
            reason = "party wall"
        elif w["L"] < p["min_wall_len_m"]:
            reason = "short"
        elif H < p["min_wall_height_m"]:
            reason = "low"
        elif w["flat"] > 0.5:
            reason = "not planar"
        seen = seen_of.get(w["building"]) or {}
        if not reason and seen.get("kind") == "blank":
            reason = "blank in the photos"
        sw = (seen.get("wall_windows") or {}).get(w["wall"])
        heads, gf, fm = [], seen.get("ground_m") or p["ground_floor_m"], seen.get("floor_m") or p["floor_m"]
        if sw and reason != "blank in the photos" and w["poly"].geom_type == "Polygon":
            # rule 11: this wall's own windows, as its photo shows them
            shrink = w["poly"].buffer(-0.05, join_style=2)
            wins = [list(r) for r in sw["windows"] if not shrink.is_empty and shrink.contains(box(*r))]
            floors, bays = len({r[1] for r in wins}), max((sum(1 for r in wins if r[1] == v) for v in {r[1] for r in wins}), default=0)
            heads, reason = [h for h in sw["heads"] if any(r[1] == h[0] for r in wins)], None
            n_seen["walls"] += 1
            n_seen["windows"] += len(wins)
        elif reason:
            floors, bays, wins = 0, 0, []
        elif seen.get("rows_z"):
            floors, bays, wins = layout_rows(w["poly"], w["L"], w["z0"], seen, p)
            heads = [[round(a - w["z0"], 3), h] for a, _, h in seen["rows_z"] if h >= 0.5]
            n_seen["by_rows"] += 1
        else:
            floors, bays, wins = layout(w["poly"], w["L"], H, p, seen)
        if seen.get("rows_z"):                  # the storey lines under the rows' sills, from this wall's own foot
            lines = [z - w["z0"] for z in seen.get("lines_z", []) if z - w["z0"] > 1.2]
            gf, fm = (lines[0] if lines else H + 10.0), seen.get("floor_m") or p["floor_m"]
        n_win += len(wins)
        out.append({"building": w["building"], "wall": w["wall"], "base": [[round(x, 3) for x in q] for q in w["base"]],
                    "normal": [round(float(x), 4) for x in w["n"]], "length": round(w["L"], 3), "height": round(H, 3),
                    "outline": [[round(x, 3), round(y, 3)] for x, y in w["poly"].exterior.coords] if w["poly"].geom_type == "Polygon" else [],
                    "floors": floors, "bays": bays, "party": bool(party[i]), "no_windows": reason, "windows": wins,
                    "ground_m": round(gf, 3), "floor_m": round(fm, 3), "heads": heads, "seen": bool(sw) and bool(wins),
                    "grand": seen.get("kind") == "historic" or (seen.get("style") or {}).get("ground") in ("plain", "stone", "arches"),
                    "b": w["b"]})
    # doors and shop fronts (entrances.py): OSM entrances and shops, else the street-door and commercial-street rules
    from v2.data.scene import entrances
    import json as _json
    graph = _json.loads((ctx.dep("scene_transport") / "graph.json").read_text())
    pois = _json.loads((ctx.dep("fetch_osm_pois") / "pois.json").read_text())
    from v2.data.scene.grid import Grid
    terrain = Grid.load(ctx.dep("scene_terrain") / "terrain.npz", "mnt")
    had = {i: [list(r) for r in w["windows"]] for i, w in enumerate(out) if w["grand"]}
    had_seen = {i: [list(r) for r in w["windows"]] for i, w in enumerate(out) if w.get("seen")}
    ds, unplaced, commercial = entrances.place(out, blds, fps, graph, pois, p,
                                               ground=lambda w, r: stands(w, r, terrain, p["on_ground"]))
    # rule 10: a grand front has no shop fronts by the shopping-street rule: they go, and the windows they took
    # come back where no door or shop of OSM's stands
    for i, wins in had.items():
        w = out[i]
        keep = [r for r in w["shopfronts"] if not str(r[4]).startswith("rule:commercial")]
        if len(keep) < len(w["shopfronts"]):
            w["shopfronts"] = keep
            taken = [r[:4] for r in list(w["doors"]) + keep]
            w["windows"] = [r for r in wins if not any(r[0] < t[2] and t[0] < r[2] and r[1] < t[3] and t[1] < r[3] for t in taken)]
    # rule 11: on a wall whose windows were seen, a door the rule placed stands under the nearest of the wall's
    # columns (within door_snap_m), and the windows it took at its old place come back
    n_snap = 0
    for i, wins in had_seen.items():
        w = out[i]
        cols = sorted({round((r[0] + r[2]) / 2, 2) for r in wins})
        moved = False
        for d in w["doors"]:
            if not str(d[4]).startswith("rule") or not cols:
                continue
            cu, half = (d[0] + d[2]) / 2, (d[2] - d[0]) / 2
            c = min(cols, key=lambda c: abs(c - cu))
            others = [r for r in list(w["doors"]) + list(w["shopfronts"]) if r is not d]
            if 0.05 < abs(c - cu) <= p["door_snap_m"] and c - half >= 0.2 and c + half <= w["length"] - 0.2 \
                    and not any(c - half < r[2] + 0.2 and r[0] - 0.2 < c + half for r in others):
                d[0], d[2] = round(c - half, 3), round(c + half, 3)
                moved = True
                n_snap += 1
        if moved:
            gap = p["door_window_gap_m"]
            taken = [r[:4] for r in list(w["doors"]) + list(w["shopfronts"])]
            w["windows"] = [r for r in wins if not any(r[0] < t[2] + gap and t[0] - gap < r[2] and r[1] < t[3] and t[1] < r[3] for t in taken)]
    for w in out:
        w.pop("grand", None)
    # places of worship (rule 6): the church rule on their walls, in place of what the house rule gave
    from v2.data.scene import church, worship
    styles = worship.load_styles()
    places = _json.loads((ctx.dep("scene_places") / "places.json").read_text())
    skip = {x["osm"] for x in worship.load_exceptions()}
    found = worship.find(blds, fps, _json.loads((ctx.dep("fetch_osm_worship") / "worship.json").read_text()),
                         places["places"] if isinstance(places, dict) else places, styles["buildings"], p, skip)
    kind = styles.get("kinds", {}).get("place_of_worship", {})
    main_ids = {f"{el['type']}/{el['id']}" for el in pois["elements"] if el.get("tags", {}).get("entrance") == "main"}
    n_church = {"walls": 0, "windows": 0, "house_windows": 0, "shopfronts": 0, "joined": 0, "turned": 0, "freed": 0}
    by_church, parts = {}, {}
    for i, w in enumerate(out):
        f = found.get(w["b"])
        if f is None or not worship.wall_in(f["area"], segs[i], p["worship_wall_tol_m"]):
            continue
        # what the house rule gave this wall is kept as a count: a window's glass tone (art_a.py) and a night
        # window's seed (the viewer) go by the opening's place in the order of all openings, so every other
        # building keeps exactly the windows it had
        w["house_rule"] = {"windows": w["windows"], "doors": len(w["doors"]), "shopfronts": len(w["shopfronts"])}
        w["worship"] = styles["buildings"].get(w["building"], {}).get("windows") or kind.get("windows", "round")
        n_church["house_windows"] += len(w["windows"])
        n_church["shopfronts"] += len(w["shopfronts"])
        w["shopfronts"], w["windows"], w["bays"] = [], [], 0
        n_church["walls"] += 1
        m = walls[i]
        if m["flat"] > 0.5 or m["poly"].geom_type != "Polygon" or m["poly"].area <= 1e-4:
            continue
        # the church part of the building: its footprint in the mapped outline
        if w["b"] not in parts:
            part = fps[w["b"]] if f["area"] is None else fps[w["b"]].intersection(f["area"].buffer(p["worship_wall_tol_m"]))
            parts[w["b"]] = fps[w["b"]] if part.is_empty else part
        # free where no other building's wall stands against it (the outlines of the walls on its line cut out)
        free = church.free_parts(m["poly"], church.covered(i, walls, segs, tree, p["party_wall_tol_m"]), p["church_free_min_area_m2"])
        if party[i] and free:
            w["party_free"] = round(sum(g.area for g in free) / m["poly"].area, 3)
            n_church["freed"] += 1
        # its outward side: the side outside the footprint, else away from the church part's centre
        if not church.points_out(segs[i], m["n"], fps[w["b"]], parts[w["b"]].centroid.coords[0]):
            L = m["L"]
            church.flip(m, w)
            free = [church.mirror(g, L) for g in free]
            n_church["turned"] += 1
        for g in free:
            by_church.setdefault(w["b"], []).append(dict(m, poly=g, i=i))
    # the church's walls joined plane by plane, each joined wall a record of its own after every other wall (so the
    # other walls keep their place in the list), laid out by the church rule (church.py)
    fronts = {}
    for b, members in by_church.items():
        gs = join_walls(members)
        fronts[b] = church.plan(gs, walls, out, parts[b], main_ids, p)
        for g in gs:
            H = g["H"]
            first = out[g["members"][0]]
            floors = max(1, min(p["max_floors"], 1 + int(math.floor((H - p["ground_floor_m"]) / p["floor_m"] + 0.35)))) \
                if H >= p["ground_floor_m"] else 1
            base = [[*map(float, g["o"]), g["z0"]], [*map(float, g["o"] + g["u"] * g["L"]), g["z0"]]]
            out.append({"building": first["building"], "wall": first["wall"] + f"+{len(g['members']) - 1}",
                        "base": [[round(x, 3) for x in q] for q in base], "normal": [round(float(x), 4) for x in g["n"]],
                        "length": round(g["L"], 3), "height": round(H, 3),
                        "outline": [[round(x, 3), round(y, 3)] for x, y in g["poly"].exterior.coords],
                        "floors": floors, "bays": g["bays"], "party": False, "no_windows": g["reason"], "windows": g["windows"],
                        "b": b, "doors": [g["portal"] + [g["portal_src"] or "rule:church portal", "portal"]] if g["portal"] else [],
                        "shopfronts": [], "street": g["street"], "worship": first["worship"],
                        "house_rule": {"windows": [], "doors": 0, "shopfronts": 0},
                        "merged": [out[i]["wall"] for i in g["members"]], "tower": g["tower"], "front": g["portal"] is not None,
                        "buttresses": g["buttresses"], "courses": g["courses"]})
            n_church["joined"] += 1
            n_church["windows"] += len(g["windows"])
    # fortifications (rule 36; the owner's review note of 4 Dec 2026 on the Three Towers Gate, drawn as a house with
    # rows of shuttered windows): a building entered in landmark_styles.json with kind "fortification" (a gate, a
    # tower of the walls) keeps none of the house rule's openings; its walls are bare stone
    forts, n_fort = fortify(out, styles)
    # landmarks as they are (rule 31): a described wall's openings in place of the rule's
    from v2.data.scene import landmarks
    landmark_out = landmarks.apply(out)
    worship_out = {}
    for j, f in sorted(found.items()):
        ws = [w for w in out if w["building"] == blds[j]["id"] and w.get("worship")]
        kinds = {}
        for w in ws:
            for x in w["windows"]:
                kinds[x[4]] = kinds.get(x[4], 0) + 1
        worship_out[blds[j]["id"]] = {"source": f["source"], "name": f["name"], "osm_building": f["osm_building"],
                                      "whole_building": f["area"] is None, "share": f["share"], "walls": len(ws),
                                      "windows": kinds, "towers": sum(1 for w in ws if w.get("tower")),
                                      "buttresses": sum(len(w.get("buttresses", [])) for w in ws),
                                      **fronts.get(j, {"main_eave": None, "front": {"how": "no wall to lay out", "portal": False, "rose": False}})}
    # a way through a building has a gateway in the walls it crosses (rule 37)
    n_gates, n_gate_lost = gateways(out, fps, graph, p)
    for w in out:
        w.pop("b", None)
    # openings stand on ground (rule 36): no window the ground covers; the doors and shop fronts were placed where
    # they have ground (entrances.place), and what the church and landmark rules added since is tested here
    lost = ds.pop("not_placed_for_the_ground")
    grounded = on_ground(out, terrain, p["on_ground"])
    grounded = {k: grounded[k] + lost.get(k, 0) for k in grounded}
    n_clear = from_the_ground(out, seen_of, terrain, p)
    n_over = above_a_lower_house(out, seen_of, terrain, p)
    # dormers (rule 7): each front a record after every other wall
    mesh = np.load(ctx.dep("scene_buildings") / "mesh.npz")
    dorm = dormer_fronts(mesh["verts"], mesh["tris"], mesh["tri_kind"], mesh["tri_bld"], mesh["origin_en"], blds, p)
    out.extend(dorm)
    # an area painted from the photos (specs/photo-paint.md): the openings are the photos' too, never a rule's
    from v2.data.scene import drawn
    n_drawn = drawn.apply(out, ctx.dep("scene_wall_photos"), p, _json.loads((ctx.dep("scene_openings") / "openings.json").read_text()),
                          lambda w: on_ground([w], terrain, p["on_ground"])) if ctx.area in ctx.params["photo_paint"]["areas"] else {}
    ctx.write_json("facades.json", {"rule": p, "walls": out, "unplaced_entrances": unplaced,
                                    "commercial_streets": commercial, "worship": worship_out, "landmarks": landmark_out,
                                    "worship_exceptions": worship.load_exceptions()})
    return {"walls": len(out), "with_windows": sum(1 for w in out if w["windows"]), "party_walls": int(party.sum()),
            "dormer_windows": len(dorm), "buildings_with_dormer_windows": len({w["building"] for w in dorm}),
            "windows": sum(len(w["windows"]) for w in out), "windows_before_doors": n_win,
            "doors_moved_to_a_seen_column": n_snap, "walls_as_seen": n_seen["walls"], "windows_as_seen": n_seen["windows"], "walls_by_seen_rows": n_seen["by_rows"],
            "floors_max": max((w["floors"] for w in out), default=0), **ds,
            "places_of_worship": len(found), "church_walls": n_church["walls"], "church_walls_joined": n_church["joined"],
            "church_windows": n_church["windows"], "church_walls_turned": n_church["turned"],
            "church_party_walls_freed": n_church["freed"],
            "church_portals": sum(1 for v in worship_out.values() if v["front"]["portal"]),
            "house_windows_replaced": n_church["house_windows"], "shopfronts_removed_from_churches": n_church["shopfronts"],
            "landmark_walls": sum(v["walls"] for v in landmark_out.values()),
            "landmark_openings": sum(sum(v["openings"].values()) for v in landmark_out.values()),
            "fortifications": len(forts), "fortification_openings_left_out": n_fort,
            "left_out_for_the_ground": grounded, "walls_laid_out_from_the_ground": n_clear, "party_walls_laid_out_over_a_lower_house": n_over, "gateways": n_gates, "openings_left_out_for_a_gateway": n_gate_lost, **n_drawn}


def gateways(walls, fps, graph, p):
    """A way through a building has a gateway in each wall it crosses (params facades.gateway; the owner, 1 Dec
    2026, of the gate tower over the Rue du Rham: "building on the road"). The 3D model's buildings are whole
    blocks; OSM says where a street or a path runs through one at ground level (structure "passage"). Each wall of
    that building the way's line crosses (the line run on reach_m past its ends: mappers end a passage at the wall)
    gets a gate: centred where the line crosses, as wide along the wall as the way (its width over the cosine of
    the crossing's angle, at most the wall less margin_m at each end), its foot at the way's level, as high as the
    way's clearance and no higher than under_eave_m below the wall's top. A wall with no room for one min_width_m
    wide and min_height_m high gets none. The wall's windows, doors and shop fronts that touch the gate (clear_m
    round it) are left out. `walls` are the wall records with "b" (the building's index into `fps`).
    Returns the number of gates and of openings left out."""
    g = p["gateway"]
    by_b = {}
    for w in walls:
        if w.get("dormer") or w.get("party") or w.get("worship") or w.get("landmark") or "b" not in w:
            continue
        by_b.setdefault(w["b"], []).append(w)
    tree = STRtree(list(fps)) if len(fps) else None
    made, lost = 0, 0
    for w, box_ in behind_mouths([w for ws in by_b.values() for w in ws], graph, g):
        w.setdefault("mouths", []).append([round(float(v), 3) for v in box_])     # the photos' windows keep off it too (drawn.apply)
        lost += leave_out(w, box_, ("windows", "shopfronts"))
    for e in graph["edges"]:
        if tree is None or e["structure"] != "passage" or e["mode"] not in ("road", "path") or float(e["width"]) < g["min_width_m"]:
            continue
        en = np.array(e["en"], float)
        if len(en) < 2:
            continue
        line = LineString(en)
        d0, d1 = en[0] - en[1], en[-1] - en[-2]
        d0, d1 = d0 / (np.hypot(*d0) or 1.0), d1 / (np.hypot(*d1) or 1.0)
        long = LineString([en[0] + d0 * g["reach_m"], *en, en[-1] + d1 * g["reach_m"]])
        s0 = np.asarray(e["s"], float) if e.get("s") else np.r_[0, np.cumsum(np.hypot(*np.diff(en, axis=0).T))]
        for b in tree.query(line, predicate="intersects"):
            if fps[b].intersection(line).length < min(g["min_inside_m"], 0.5 * line.length):
                continue
            for w in by_b.get(int(b), []):
                (e0, n0, z0), (e1, n1, _) = w["base"]
                L = float(w["length"])
                x = long.intersection(LineString([(e0, n0), (e1, n1)]))
                if x.is_empty or L < g["min_width_m"] + 2 * g["margin_m"]:
                    continue
                x = x if x.geom_type == "Point" else x.representative_point()
                u = float(np.hypot(x.x - e0, x.y - n0))
                s = float(np.clip(line.project(x), 0.0, line.length))
                a, c = line.interpolate(max(s - 0.5, 0.0)), line.interpolate(min(s + 0.5, line.length))
                dirn = np.array([c.x - a.x, c.y - a.y]); dirn = dirn / (np.hypot(*dirn) or 1.0)
                cos = abs(float(dirn[0] * w["normal"][0] + dirn[1] * w["normal"][1]))
                width = min(float(e["width"]) / max(cos, 0.5), L - 2 * g["margin_m"])
                u = float(np.clip(u, g["margin_m"] + width / 2, L - g["margin_m"] - width / 2))
                foot = float(np.interp(s, s0, np.asarray(e["z"], float))) - z0
                height = min(float(e.get("clearance_m", 4.5)), float(w["height"]) - g["under_eave_m"] - max(foot, 0.0))
                if width < g["min_width_m"] or height < g["min_height_m"]:
                    continue
                gate = {"u": round(u, 3), "width": round(width, 3), "foot": round(foot, 3), "height": round(height, 3), "edge": e["id"]}
                w.setdefault("gates", []).append(gate)
                made += 1
                box_ = (u - width / 2 - g["clear_m"], u + width / 2 + g["clear_m"], foot + height + g["clear_m"])
                lost += leave_out(w, box_)
    return made, lost


def leave_out(w, box_, kinds=("windows", "doors", "shopfronts")):
    """Takes the openings of wall w that touch box_ (u from, u to, v up to[, v from]) out; how many."""
    n, low = 0, box_[3] if len(box_) > 3 else -np.inf
    for kind in kinds:
        if kind in w:
            keep = [r for r in w[kind] if float(r[2]) <= box_[0] or float(r[0]) >= box_[1] or float(r[1]) >= box_[2] or float(r[3]) <= low]
            n += len(w[kind]) - len(keep)
            w[kind] = keep
    return n


def behind_mouths(walls, graph, g):
    """[(wall, box)]: where a tunnel's mouth (geometry.portal_mesh: an end that meets a way
    in the open) stands against a wall, or up to mouth_m before it: no window is drawn
    across its arch. A door there stays (it may be the house's only one), and so does what is over or under the arch."""
    ends, at = [], {}
    for k, e in enumerate(graph["edges"]):
        for end in ("a", "b"):
            if end in e:
                at.setdefault(int(e[end]), []).append(k)
    for k, e in enumerate(graph["edges"]):
        if e["structure"] != "tunnel" or (e["mode"] in ("path", "steps") and float(e["width"]) < g["min_width_m"]) or len(e["en"]) < 2:
            continue
        for i, j, end in ((0, 1, "a"), (-1, -2, "b")):
            if all(graph["edges"][o]["structure"] == "tunnel" for o in at.get(int(e[end]), []) if o != k):
                continue
            d = np.subtract(e["en"][i], e["en"][j])
            ends.append((*e["en"][i], *(d / (np.hypot(*d) or 1.0)), float(e["z"][i]), float(e["width"]) + 1.0, float(e.get("clearance_m", 4.5))))
    if not ends or not walls:
        return []
    ends, out = np.array(ends), []
    for w in walls:
        (e0, n0, z0), (e1, n1, _) = w["base"]
        L = float(w["length"]) or 1.0
        ux, uy = (e1 - e0) / L, (n1 - n0) / L
        u = (ends[:, 0] - e0) * ux + (ends[:, 1] - n0) * uy
        off = np.abs((ends[:, 0] - e0) * -uy + (ends[:, 1] - n0) * ux)
        faces = ends[:, 2] * w["normal"][0] + ends[:, 3] * w["normal"][1] > 0.5
        for i in np.flatnonzero(faces & (off < g["mouth_m"]) & (u > 0) & (u < L)):
            half = ends[i, 5] / 2 + g["clear_m"]
            out.append((w, (u[i] - half, u[i] + half, ends[i, 4] + ends[i, 6] - z0 + g["clear_m"], ends[i, 4] - z0)))
    return out


def stands(w, r, terrain, p):
    """Whether a door or a shop front (rectangle r: u0, v0, u1, v1 on wall record w) has ground (params
    facades.on_ground): the ground at the wall (near_m outside it) is no more than hang_m under its foot, and the
    ground front_m before it no more than drop_m under it. Where the ground is not known, it has."""
    (e0, n0, z0), (e1, n1, _) = w["base"]
    L = w["length"] or 1.0
    u, foot = (float(r[0]) + float(r[2])) / 2, z0 + float(r[1])
    e, n = e0 + (e1 - e0) / L * u, n0 + (n1 - n0) / L * u
    nx, ny = w["normal"]
    near = float(terrain.sample(np.array([e + nx * p["near_m"]]), np.array([n + ny * p["near_m"]]))[0])
    if not np.isfinite(near):
        return True
    front = float(terrain.sample(np.array([e + nx * p["front_m"]]), np.array([n + ny * p["front_m"]]))[0])
    return not (foot - near > p["hang_m"] or (np.isfinite(front) and foot - front > p["drop_m"]))


def on_ground(walls, terrain, p):
    """Openings stand on ground (params facades.on_ground; the owner, 28 Nov 2026, of a door opening onto a cliff
    and windows half under rock: "do you see these as acceptable?"). The rule lays a wall out from the building's
    base up; on a slope or a cliff side the ground covers part of the wall or falls away before it. In place:
      a window  is left out where the ground at the wall (near_m outside it) covers more than buried_share of its
        height: a sliver of a window over the ground line. One the ground covers less of stays, cut by the ground,
        as a window on the uphill side of a house is;
      a door or a shop front  has ground (`stands`): the ground at the wall is no more than hang_m under its foot
        (else it hangs: a door laid out on the wall of an upper storey), and the ground front_m before it no more
        than drop_m under it (else it opens onto a drop). One the ground partly covers stays (a street door on a
        sloping street). The house rule places none without ground (entrances.place, rule 8: the windows stay, the
        door goes where there is ground); here one that still has none is left out. A place of worship's and a
        landmark's doors are as described and stay.
    Returns the numbers left out."""
    n = {"windows": 0, "doors": 0, "shopfronts": 0}
    for w in walls:
        (e0, n0, z0), (e1, n1, _) = w["base"]
        L = w["length"] or 1.0
        ux, uy = (e1 - e0) / L, (n1 - n0) / L
        nx, ny = w["normal"]
        fixed = bool(w.get("worship") or w.get("landmark"))
        for kind in n:
            keep = []
            for r in w.get(kind, []):
                if kind == "windows":
                    u, foot = (float(r[0]) + float(r[2])) / 2, z0 + float(r[1])
                    near = float(terrain.sample(np.array([e0 + ux * u + nx * p["near_m"]]),
                                                np.array([n0 + uy * u + ny * p["near_m"]]))[0])
                    out = np.isfinite(near) and near - foot > p["buried_share"] * (float(r[3]) - float(r[1]))
                else:
                    out = not fixed and not stands(w, r, terrain, p)
                if out:
                    n[kind] += 1
                else:
                    keep.append(r)
            if kind in w:
                if len(keep) < len(w[kind]):
                    q = w.setdefault("left_out_for_the_ground", {})
                    q[kind] = q.get(kind, 0) + len(w[kind]) - len(keep)
                w[kind] = keep
    return n


def shown_from(w, terrain, p):
    """How high over its foot a wall comes out of the ground: (lowest, highest) along it, 0 where it is clear of it;
    and whether it begins above the ground (the wall of an upper storey). None where the ground is not known."""
    (e0, n0, z0), (e1, n1, _) = w["base"]
    t = np.linspace(0.05, 0.95, 15)
    nx, ny = w["normal"]
    g = terrain.sample(e0 + (e1 - e0) * t + nx * p["near_m"], n0 + (n1 - n0) * t + ny * p["near_m"]) - z0
    if not np.isfinite(g).any():
        return None
    return max(float(np.nanmin(g)), 0.0), max(float(np.nanmax(g)), 0.0), float(np.nanmedian(g)) < -1.5


def wall_poly(w):
    q = Polygon(w["outline"]) if len(w.get("outline") or []) >= 4 else box(0, 0, w["length"], w["height"])
    return q if q.is_valid else q.buffer(0)


def from_the_ground(walls, seen_of, terrain, p):
    """Rule 38, in place: a wall the rules left without a window, though enough of it stands clear of the ground (the
    rows seen on the building are another wing's, or the storeys counted from its foot are under the ground), gets
    typical ones counted from where it comes out of the ground; a wall that begins higher, from its own foot; a large
    street front (whole_m2) whose outline no whole row fits, in the largest whole rectangle of it. A wall
    bare for a reason (party, short, blank in the photos, a fortification) stays so. Returns the number of walls."""
    q, n = p["from_the_ground"], 0
    for w in walls:
        if w["windows"] or w.get("no_windows") or w.get("party") or w.get("dormer") or w.get("worship") or w.get("landmark") or w.get("merged"):
            continue
        at = shown_from(w, terrain, p["on_ground"])
        if at is None:
            continue
        poly, L, H, seen = wall_poly(w), float(w["length"]), float(w["height"]), dict(seen_of.get(w["building"]) or {})
        starts = list(dict.fromkeys(at[:2]))
        for start, whole in [(s, False) for s in starts] + [(starts[-1], True)] * bool(w.get("street")):
            part = poly.intersection(box(-1, start, L + 1, H + 50))
            if whole and (part.area < q["whole_m2"] or part.area < 0.5 * L * (part.bounds[3] - start)):
                continue
            if (H - start < q["least_h_m"] and not whole) or part.area < q["least_m2"]:
                continue
            gf = p["floor_m"] if at[2] else seen.get("ground_m") or p["ground_floor_m"]
            if whole:
                floors, bays, wins = in_whole_rectangle(translate(part, 0, -start), p, {**seen, "ground_m": gf})
            else:
                seen["ground_m"] = min(gf, H - start)
                floors, bays, wins = layout(translate(part, 0, -start), L, H - start, p, seen)
            taken = [x[:4] for k in ("doors", "shopfronts") for x in w.get(k, [])]
            gap = p["door_window_gap_m"]
            x = {**w, "windows": [[a, round(b + start, 3), c, round(d + start, 3)] for a, b, c, d in wins], "doors": [], "shopfronts": []}
            on_ground([x], terrain, p["on_ground"])
            keep = [a for a in x["windows"] if not any(a[0] < t[2] + gap and t[0] - gap < a[2] and a[1] < t[3] and t[1] < a[3] for t in taken)]
            if keep:
                w.update(windows=keep, floors=floors, bays=bays, from_the_ground=round(start, 2))
                n += 1
                break
    return n


def over_the_neighbour(walls, p, terrain):
    """{index: outline} of each long party wall's part that no neighbour's wall covers, in the wall's own (u, v): what
    is seen of it over a lower house's roof and over the ground. Only parts least_h_m or more across both ways, least_m2 or more in all."""
    q, out = p["over_the_neighbour"], {}
    use = [i for i, w in enumerate(walls) if "base" in w and not w.get("dormer") and not w.get("merged") and w["length"] > 0.5]
    segs = [LineString([walls[i]["base"][0][:2], walls[i]["base"][1][:2]]) for i in use]
    tree = STRtree(segs)
    for k, i in enumerate(use):
        w = walls[i]
        if not (w.get("party") or w.get("over_the_neighbour")) or w["length"] < q["least_len_m"]:
            continue
        (e0, n0, z0), (e1, n1, _) = w["base"]
        L, cover = w["length"], []
        ux, uy = (e1 - e0) / L, (n1 - n0) / L
        for j in tree.query(segs[k].buffer(q["near_m"])):
            v = walls[use[j]]
            if v["building"] == w["building"] or np.dot(v["normal"], w["normal"]) > -0.9:
                continue
            (a, b, z), (c, d, _) = v["base"]
            s = (a - e0) * ux + (b - n0) * uy
            t = ((c - e0) * ux + (d - n0) * uy - s) / v["length"]
            cover.append(affine_transform(wall_poly(v), [t, 0, 0, 1, s, z - z0]).buffer(q["clear_m"], join_style=2))
        half = q["least_h_m"] / 2
        at = shown_from(w, terrain, p["on_ground"])
        cover.append(box(-1, -100, L + 1, at[1] if at else 0.0))
        free = wall_poly(w).difference(unary_union(cover)).buffer(-half, join_style=2).buffer(half, join_style=2).intersection(wall_poly(w))
        free = unary_union([g for g in getattr(free, "geoms", [free]) if g.geom_type == "Polygon"])    # grown back, a sharp corner leaves the wall
        if free.area >= q["least_m2"]:
            out[i] = free
    return out


def whole_rectangle(poly, least=(0.0, 0.0), step=0.25):
    """The largest upright rectangle (u0, v0, u1, v1) inside a wall's part, to `step`, `least` wide and high, or None: where its outline is
    notched by a porch or a neighbour's roof, or its eave jumps, the rows laid out over its whole width fall outside it."""
    u0, v0, u1, v1 = poly.bounds
    nu, nv = int((u1 - u0) / step), int((v1 - v0) / step)
    if nu < 1 or nv < 1:
        return None
    U, V = np.meshgrid(u0 + (np.arange(nu) + 0.5) * step, v0 + (np.arange(nv) + 0.5) * step)
    inside, high, best = contains_xy(poly, U, V), np.zeros(nu, int), (0, None)
    for j in range(nv):
        high = np.where(inside[j], high + 1, 0)
        stack = []                                       # columns of rising height: (first column, height)
        for i, h in enumerate([*high.tolist(), 0]):
            at = i
            while stack and stack[-1][1] >= h:
                at, k = stack.pop()
                if k * (i - at) > best[0] and (i - at) * step >= least[0] and k * step >= least[1]:
                    best = (k * (i - at), (at, j + 1 - k, i, j + 1))
            stack.append((at, h))
    if best[1] is None:
        return None
    a, b, c, d = best[1]
    return u0 + a * step, v0 + b * step, u0 + c * step, v0 + d * step


def in_whole_rectangle(poly, p, seen):
    """(floors, bays, windows) of the rule in the largest whole rectangle of a wall's part; one window where no row fits."""
    r = whole_rectangle(poly, (p["window_w_m"] + 2 * p["inset_m"] + 0.1, p["window_h_m"] + 2 * p["inset_m"] + 0.1))
    if r is None:
        return 0, 0, []
    a, b, c, d = r
    gf = min(seen.get("ground_m") or p["ground_floor_m"], d - b)
    floors, bays, wins = layout(box(0, 0, c - a, d - b), c - a, d - b, p, {**seen, "ground_m": gf})
    if not wins:
        floors, bays, wins = 1, 1, one_window(box(0, 0, c - a, d - b), p)
    return floors, bays, [[round(x, 3) for x in (q[0] + a, q[1] + b, q[2] + a, q[3] + b)] for q in wins]


def one_window(poly, p):
    """One window of the usual size in the middle of a wall's part, or none where it does not fit."""
    u, v = poly.centroid.coords[0]
    w, h = p["window_w_m"] / 2, p["window_h_m"] / 2
    r = [round(x, 3) for x in (u - w, v - h, u + w, v + h)]
    return [r] if poly.buffer(-p["inset_m"], join_style=2).contains(box(*r)) else []


def above_a_lower_house(walls, seen_of, terrain, p):
    """Rule 39, in place: a long party wall that stands well over the house beside it gets typical windows on the part
    that shows: the house's own rows where its photos gave them, else the rule's storeys from the wall's foot, else
    from where it comes out of the neighbour, else (a gable's tip) one window in its middle, else those of its largest whole rectangle. A narrower one is a gable end and stays bare. Returns the number of walls."""
    def lifted(found, by):
        return *found[:2], [[a, round(b + by, 3), c, round(d + by, 3)] for a, b, c, d in found[2]]

    n = 0
    for i, free in over_the_neighbour(walls, p, terrain).items():
        w = walls[i]
        if w.get("no_windows") in ("blank in the photos", "fortification") or w.get("worship") or w.get("landmark"):
            continue
        seen, L = dict(seen_of.get(w["building"]) or {}), float(w["length"])
        low, H = free.bounds[1], free.bounds[3]
        ways = [lambda: (w["floors"], w["bays"], [r for r in w["windows"] if free.contains(box(*r[:4]))])] if w["windows"] else []
        ways += [lambda: layout_rows(free, L, w["base"][0][2], seen, p)] if seen.get("rows_z") else []
        ways += [lambda: layout(free, L, H, p, seen),
                 lambda: lifted(layout(translate(free, 0, -low), L, H - low, p,
                                       {**seen, "ground_m": min(seen.get("floor_m") or p["floor_m"], H - low)}), low),
                 lambda: (1, 1, one_window(free, p)),
                 lambda: in_whole_rectangle(free, p, seen)]
        for way in ways:
            floors, bays, wins = way()
            x = {**w, "windows": wins, "doors": [], "shopfronts": []}
            on_ground([x], terrain, p["on_ground"])
            if x["windows"]:
                w.update(windows=x["windows"], floors=floors, bays=bays, party=False, no_windows=None,
                         over_the_neighbour=[[[round(a, 3), round(b, 3)] for a, b in g.exterior.coords] for g in getattr(free, "geoms", [free])])
                n += 1
                break
    return n


def window_world(w, win):
    """A window rectangle (u0, v0, u1, v1) of wall record w as 4 world corners (E, N, z)."""
    (e0, n0, z0), (e1, n1, _) = w["base"]
    L = w["length"] or 1.0
    ux, uy = (e1 - e0) / L, (n1 - n0) / L
    u0, v0, u1, v1 = win
    return [(e0 + ux * u, n0 + uy * u, z0 + v) for u, v in ((u0, v0), (u1, v0), (u1, v1), (u0, v1))]
