"""Bake-off method A (PLAN_V2 section 7): the inked code render of layers 5-7, with more detail.

Everything here is albedo (layer-05 rule 1): flat material colours, generated detail and ink, never light. Detail is
computed per pixel from the pixel's world position on its surface (from the depth), so it is fixed to the 3D model:
  walls       one facade colour per building (palette buildings.facade_*) in the building's own tone, a sandstone
              plinth, a cornice line at every floor
              line of the facade layout, an eave cornice, quoins on some buildings; coursed ashlar on stone
              buildings, a banded (rusticated) ground floor on some rendered ones; a stone surround, lintel with a
              keystone and sill round every window, a surround and a lintel round every door (phase 3)
  roofs       the covering the orthophoto shows (scene/roofs.py: slate in four shades, tile, a flat roof grey,
              under gravel or planted), in the building's own tone: a light stroke down the slope every 0.9 m (v1's
              roof lines) and faint courses parallel to the eave; a flat roof its surface (gravel flecks, a membrane's
              sheets, a planted roof's tufts) inside a pale parapet rim
  fills       clean, as a cartoon's: no paper grain, no mottle, no stone-to-stone or slate-to-slate tone (GRAIN)
  openings    windows with a white frame, glazing bars (a cross, or six panes) and a sill line, each window's glass
              its own tone; shutters on some buildings; doors with a frame, panels and a fanlight; garage doors with
              panels; shop fronts with glazing bars and a striped awning band
  structures  ashlar courses and joints on stone (viaducts, piers, arches, bridge sides), railings as bars
  trees       crowns of leaf clumps (a cell pattern on the crown's surface) with darker gaps between them
Windows, doors and shop fronts are the facade layout's rectangles (straight by construction, brief 6); shutters stand
beside a window only where both fit inside the wall's outline.

Places of worship (the owner's decision of 13 Nov 2026; the facade layout says which walls, facades.md rule 6):
  walls       the stone of landmark_styles.json's kind "place_of_worship" (a building's own entry goes first), coursed
              ashlar, no floor cornices (a nave has no storeys), no banded ground floor. A rendered church
              (its own entry gives a facade colour) is that colour, with a faint mottle; a part of it named in
              stone_parts (a tower) stays ashlar
  windows     the layout's rectangle drawn by its kind, its head round or pointed (a described landmark wall's
              opening says its own: pointed, round, or flat under a lintel): a lancet (a stone frame along
              the arch, leaded glass); a traceried window (a stone mullion, two lights with their own heads and a
              round top light); a rose (a wheel of stone spokes in two rings) and an oculus (a round window with a
              cross); a belfry opening (louvres in a stone frame). Stained panes in four colours, every pane as
              light as the plain glass; no shutters
  walls       a string course under the sills, a corbel table under the eave, buttresses with a set-off where
              the layout puts them
  doors       a plank door under a round arch, in stone; no fanlight. The portal of the entrance front: two
              orders of stone round the arch, a tympanum over a lintel, two plank leaves
"""
from __future__ import annotations

import math

import numpy as np
import shapely
from shapely import contains_xy
from shapely.geometry import Polygon

from v2.layers.common import CLASS, RIGHT, UP, VIEW, cam, pal
from v2.layers.detail import band, gp, ihash, slabs, soft_band, vnoise
from v2.layers.geometry import Mesh, h01, tri_normals
from v2.config import params

MPP = cam()["mpp"]      # metres per art pixel

# a house's facade colour by rule: one of these by the building's id (the owner, 26 Nov 2026: the different colours
# are back, in the cartoon look). No data says what colour a house is: the photo is from above
FACADES = ["facade_cream", "facade_ochre", "facade_pink", "facade_yellow", "facade_blue", "facade_sage",
           "facade_white", "facade_apricot", "facade_rose", "facade_green", "facade_terracotta", "facade_grey",
           "facade_butter"]
# pitched roofs: (palette colour, courses, share of the buildings the photo does not read). A roof's covering is read
# from the orthophoto (scene/roofs.py); where it is not read the roof is slate, as 99.7% of the test area's roofs
# that are read; tile where the photo shows it or a well-known building names it
ROOFS = [("roof_tile_old", "tile", 0.0), ("roof_tile", "tile", 0.0), ("roof_tile_brown", "tile", 0.0),
         ("roof_slate_dark", "slate", 0.25), ("roof_slate_blue", "slate", 0.3), ("roof_slate_warm", "slate", 0.15),
         ("roof_slate", "slate", 0.3)]
# clean fills (v1's cartoon look): the share kept of every grain, mottle and stone-to-stone or slate-to-slate tone
GRAIN = 0.0
GRAVEL_M, GRAVEL_TONE = 0.35, 0.22       # a viaduct's gravel bed: the size of a fleck (m) and how far its tone goes
# flat roofs: the parapet rim round a level roof (m) and the dark line inside it (m; times the roof's colour), on a roof
# whose mean width is rim_min_m or more; a gravel roof's flecks, a planted roof's tufts (size in m; how far the tone
# goes), a membrane roof's sheets (m) and the seam between two (m; times the roof's colour)
FLAT_ROOF = {"rim_m": 0.45, "line_m": 0.14, "line": 0.72, "rim_min_m": 2.5, "gravel_m": 0.35, "gravel_tone": 0.2,
             "tuft_m": 0.7, "tuft_tone": 0.3, "dot_share": 0.4, "sheet_m": 1.5, "seam_m": 0.1, "seam": 0.9}


def dots(u, v, size, *seed):
    """(inside, tone): one round dot in every cell of `size` metres, at a place of its own in the cell, covering
    FLAT_ROOF["dot_share"] of it; `tone` is the cell's 0..1. The surface's own colour is the larger part of every
    cell, so it is the middle tone of any patch of the surface, however few cells the patch holds (L5.1)."""
    cu, cv = u / size, v / size
    iu, iv = np.floor(cu), np.floor(cv)
    r = math.sqrt(FLAT_ROOF["dot_share"] / math.pi)
    room = 1 - 2 * r
    ou = 0.5 + (ihash(iu, iv, 3, *seed) - 0.5) * room
    ov = 0.5 + (ihash(iu, iv, 5, *seed) - 0.5) * room
    return np.hypot(cu - iu - ou, cv - iv - ov) < r, ihash(iu, iv, *seed)
# v1's roof lines: a light stroke down the slope every `every` m along the eave, `width` m wide, `gain` times the slate;
# and the courses parallel to the eave, darker by `course`
ROOF_STROKE = {"every": 0.9, "width": 0.14, "gain": 1.22, "course": 0.14}
FLAT_ROOFS = ("roof_flat", "roof_flat_gravel", "roof_flat_green")
SHUTTERS = ["shutter_green", "shutter_blue", "shutter_red", "shutter_grey"]
SHUTTERS_SEEN = SHUTTERS + ["shutter_white", "shutter_brown"]
# the dressings of a front as read off its photos (fronts rule 12): the palette colour of each trim
TRIMS = {"sandstone": "trim_stone", "grey": "trim_grey", "white": "trim_white", "red": "trim_red"}
DOORS = ["door_green", "door_red", "door_blue", "door_wood"]
AWNINGS = ["awning_red", "awning_green", "awning_blue", "awning_yellow"]
OPEN_KIND = {"window": 0, "door": 1, "garage": 2, "shopfront": 3, "shutter": 4, "church": 5, "portal": 6,
             "traceried": 7, "rose": 8, "oculus": 9, "belfry": 10, "entrance": 11, "drawn": -1}
CHURCH_KINDS = {"lancet": "church", "traceried": "traceried", "rose": "rose", "oculus": "oculus", "belfry": "belfry"}
ROUND_KINDS = ("rose", "oculus")
HEAD = {None: 0, "round": 1, "pointed": 2, "circle": 3, "flat": 4}
STAINED = ["stained_blue", "stained_red", "stained_amber", "stained_green"]
POINTED = 0.8660254037844386          # a pointed head's height over its width (two arcs struck from the springs)
LUMA = np.array([0.2126, 0.7152, 0.0722])


def B(name):
    return pal("buildings", name)


def mix(a, b, t):
    return a * (1 - t) + b * t


def by_share(shares, r):
    """The name whose share of 0..1 holds r: shares [(name, share)], summing to 1."""
    acc = 0.0
    for name, share in shares:
        acc += share
        if r < acc:
            return name
    return [n for n, s in shares if s > 0][-1]


def landmark_styles(part="buildings") -> dict:
    """Well-known buildings' own materials, by ACT building id; part "kinds": the materials of a kind of building
    (v2/data/structures/landmark_styles.json)."""
    import json
    from v2.config import V2
    return json.loads((V2 / "data" / "structures" / "landmark_styles.json").read_text()).get(part, {})


def head_height(width, pointed):
    """How far an arched window's head rises above its springing line."""
    return width * (POINTED if pointed else 0.5)


def arch_outline(u0, v0, u1, v1, pointed, n=6, circle=False):
    """An arched opening in its wall's (u, v): the layout's rectangle with a round or a pointed head, as a convex
    polygon (counter-clockwise from the lower left corner); `circle`: the circle in the (square) rectangle."""
    W = u1 - u0
    if circle:
        return [((u0 + u1) / 2 + W / 2 * math.cos(a), (v0 + v1) / 2 + W / 2 * math.sin(a))
                for a in np.linspace(-math.pi / 2, 1.5 * math.pi, 4 * n + 1)[:-1]]
    vs = v1 - head_height(W, pointed)
    pts = [(u0, v0), (u1, v0), (u1, vs)]
    if pointed:                                                # each side an arc struck from the other spring
        pts += [(u0 + W * math.cos(a), vs + W * math.sin(a)) for a in np.linspace(0, math.pi / 3, n + 1)[1:]]
        pts += [(u1 + W * math.cos(a), vs + W * math.sin(a)) for a in np.linspace(2 * math.pi / 3, math.pi, n + 1)[1:-1]]
    else:
        pts += [((u0 + u1) / 2 + W / 2 * math.cos(a), vs + W / 2 * math.sin(a)) for a in np.linspace(0, math.pi, 2 * n + 1)[1:-1]]
    return pts + [(u0, vs)]


# Where nothing was read of a house, how often the rule gives it each dressing: as often as the readings of the test
# area found it on houses (7 Dec 2026, 275 sure ones: frames 205; bands 55; corner stones 11 of the 188 whose ends
# were seen; shutters 2 of the 243 where it could be told). Until then every house had frames and bands, 35% corner
# stones and 45% shutters: the shutters and corner stones the owner saw on houses that have none.
RULE_SHARES = {"frames": 0.75, "bands": 0.20, "quoins": 0.06, "shutters": 0.01}


class Style:
    """One building's materials, chosen once from its id (deterministic)."""

    def __init__(self, bid: str, roof_shape: str, known: dict | None = None, church: bool = False, roof: str | None = None,
                 front: dict | None = None):
        known = known or {}                    # a well-known building's own materials (landmark_styles.json)
        # `roof`: the covering the orthophoto shows (scene/roofs.py), or None where it is not read
        # `front`: the building's walls as the state model's photos show them (scene/fronts.py), or None: then the
        # rule decides, as it did for every building before 6 Dec 2026
        own = "facade" in known or "stone" in known
        seen_kind = (front or {}).get("kind")
        st = (front or {}).get("style") or {}      # the dressings read off the building's seen walls (fronts rule 12)
        # a base storey in bare stone, under the first storey line: its own entry, or the reading of its ground storey
        self.base_z = (front or {}).get("lines_z", [None])[0] if (front or {}).get("lines_z") and \
            (known.get("base") == "stone" or ("base" not in known and st.get("ground") == "stone")) else None
        front = {} if (own or church or not front) else front
        self.church = church                   # the walls of a place of worship
        self.seen = front.get("front")         # the palette facade the photos show
        # a modern or a glazed front: plain glazing in thin dark frames, no stone trim, no shutters
        self.modern = front.get("kind") in ("modern", "glazed")
        self.facade = known.get("facade") or self.seen or FACADES[int(h01(bid + "facade") * len(FACADES)) % len(FACADES)]
        if "stone" in known:
            stone = known["stone"]
        elif self.seen:                        # ashlar where the photos show a grand building in yellow sandstone
            stone = front.get("kind") == "historic" and self.seen == "facade_ochre"
        else:
            stone = h01(bid + "w") < 0.18 and "facade" not in known
        # the building's own tone: every house a little lighter or darker than its neighbour of the same colour
        self.stone = stone
        self.wall = np.minimum((B("wall_stone") if stone else B(self.facade)) * (0.93 + 0.11 * h01(bid + "t")), 255.0)
        # a grand front (a town hall, a ministry, a school; the photos' reading, or the building's own entry): its
        # dressings in sandstone (corner stones, window frames with their heads, the cornice and its dentils)
        self.grand = bool(known.get("grand", seen_kind == "historic")) and not stone and not church
        self.pediments = bool(known.get("pediments"))
        # where the dressings were read, they are as read and nothing is by chance: the trim's stone or paint, and
        # whether it frames the windows, runs in bands between the storeys and up the corners
        tname = TRIMS.get(st.get("trim")) if st and "trim" not in known else None
        read = bool(st) and not own and not church
        self.rustic = (not stone) and not church and not self.modern and not self.grand and not read and h01(bid + "g") < 0.3
        if read:
            self.trim = B(tname) * (0.97 + 0.05 * h01(bid + "u")) if tname else B("trim")
            self.surround = self.trim
            self.frames = bool(st.get("frames")) and tname is not None and not self.modern
            self.bands = bool(st.get("bands")) and tname is not None and not self.modern
            if not self.grand:
                self.grand = st.get("trim") == "sandstone" and bool(st.get("frames")) and bool(st.get("quoins")) and not stone
        else:
            self.trim = B("trim_stone") * (0.97 + 0.05 * h01(bid + "u")) if self.grand else B("trim")
            self.surround = self.trim if self.grand else \
                np.minimum(mix(B("trim"), B("plinth"), 0.12 if stone else 0.3) * (0.96 + 0.06 * h01(bid + "u")), 255.0)
            # a well-known building, a church and a grand front keep both; a house by the rule's shares
            sure = own or church or self.grand
            self.frames = not self.modern and (sure or h01(bid + "fr") < RULE_SHARES["frames"])
            self.bands = not self.modern and (sure or h01(bid + "bd") < RULE_SHARES["bands"])
        self.panes = "six" if h01(bid + "p") < 0.4 else "cross"
        rt = 0.93 + 0.12 * h01(bid + "rt")
        if roof_shape == "flat":
            name = next((n for n in (known.get("roof"), roof) if n in FLAT_ROOFS), "roof_flat")
            self.roof, self.courses, self.roof_name = B(name) * rt, None, name
        else:
            pitched = [n for n, _, _ in ROOFS]
            name = next((n for n in (known.get("roof"), roof) if n in pitched),            # known, then the photo,
                        by_share([(n, s) for n, _, s in ROOFS], h01(bid + "r")))            # then the rule
            courses = next(c for n, c, _ in ROOFS if n == name)
            self.roof, self.courses, self.roof_name = B(name) * rt, courses, name
        if "quoins" in known:
            self.quoins = bool(known["quoins"])
        elif read:
            self.quoins = bool(st.get("quoins")) and tname is not None and not self.modern
        else:
            self.quoins = not self.modern and (self.grand or h01(bid + "q") < RULE_SHARES["quoins"])
        if isinstance(front.get("shutters"), bool):            # seen in the photos, or seen to be without
            self.shutters = front["shutters"] and not self.modern
        elif own or self.grand:                                # a well-known or a grand building: only where its
            self.shutters = bool(known.get("shutters"))        # own entry says so
        else:                                                  # the rule, on houses only
            self.shutters = h01(bid + "s") < RULE_SHARES["shutters"] and front.get("kind") in (None, "house")
        self.shutter = B(SHUTTERS[int(h01(bid + "sc") * len(SHUTTERS)) % len(SHUTTERS)])
        if read:                                               # as seen on the sharper photos, with their colour;
            self.shutters = st.get("shutters") is True and not self.modern      # none where none could be told
            if "shutter_" + str(st.get("shutter_colour")) in SHUTTERS_SEEN:
                self.shutter = B("shutter_" + st["shutter_colour"])
        self.door = B(DOORS[int(h01(bid + "d") * len(DOORS)) % len(DOORS)])
        self.awning = B(AWNINGS[int(h01(bid + "a") * len(AWNINGS)) % len(AWNINGS)])


CROWN_TONES = (0.25, -0.05, 0.07, 0.35)  # a tuft's tones by how far its surface faces up: light above this, dark under this, the step's width, the mid tone's depth
SHUTTER_MIN_M = 0.3                  # a shutter narrower than this is left out
SHUTTER_GAP_M = 0.15                 # the wall kept between two neighbouring windows' shutters
CROWN_SKY = (0.5, 2.2, 0.2)          # a tuft that sees less sky is darker: strength, curve; and one that sees more, lighter


def shell_tone(e, n, z, sh):
    """The tones of a rounded shell of polished sheets, from its middle (e, n, m) and altitude z. Its photo shows what
    it mirrors, and its model is hundreds of small flats; drawn, it is one metal in a few even bands from its foot
    ("levels", "tones"), a thin light line along its shoulder, and the sheets' seams running up to it."""
    lv, w = np.asarray(sh["levels"], float), 0.35
    t = np.full(len(z), float(sh["tones"][0]))
    for a, x, y in zip(lv, sh["tones"][:-1], sh["tones"][1:]):
        t += (y - x) * np.clip((z - a) / w + 0.5, 0, 1)
    he, hn = sh["half"]
    side = np.abs(e) / he > np.abs(n) / hn                                   # which face: its seams stand along it
    c = np.where(side, n * he / np.maximum(np.abs(e), 0.3), e * hn / np.maximum(np.abs(n), 0.3))
    c = np.abs((c / sh["seam_m"] + 0.5) % 1 - 0.5) * sh["seam_m"]
    seam = (c < 0.05) & (z < sh["shoulder"])
    t = np.where(seam, t * 0.88, t)
    return np.where(np.abs(z - sh["shoulder"]) < 0.09, t * 1.12, t)


class ArtA:
    """Per-pixel materials of method A for one scene."""

    def __init__(self, scene, bmesh):
        self.scene = scene
        known = landmark_styles()
        photo = scene.roofs                    # the roofs' coverings as the orthophoto shows them
        seen = getattr(scene, "fronts", None) or {}     # the fronts as the state model's wall photos show them
        self.styles = [Style(b["id"], b.get("roof_shape", ""), known.get(b["id"]), roof=photo.get(b["id"]), front=seen.get(b["id"]))
                       for b in scene.buildings]
        walls = scene.facades["walls"]
        self.walls = walls
        # places of worship: the style of their church walls; a building that is mostly church is that style all over
        kind = landmark_styles("kinds").get("place_of_worship", {})
        self.church = {}
        for bi, b in enumerate(scene.buildings):
            rec = scene.facades.get("worship", {}).get(b["id"])
            if rec is None:
                continue
            own = known.get(b["id"], {})
            mat = own if ("facade" in own or "stone" in own) else {**kind, **own}
            self.church[bi] = Style(b["id"], b.get("roof_shape", ""), mat, church=True, roof=photo.get(b["id"]))
            if rec.get("share", 1.0) >= 0.5:
                self.styles[bi] = self.church[bi]
        self.paint_bands = {i: (np.array([a for a, _ in wall["paint_bands"]]),
                                np.array([c for _, c in wall["paint_bands"]]))
                            for i, wall in enumerate(walls) if wall.get("paint_bands")}
        self.wall_paint = None
        if any("paint_rgb" in w for w in walls):
            self.wall_paint = np.asarray([w.get("paint_rgb", [-1, -1, -1]) for w in walls], float)
        self.w_church = np.array([bool(w.get("worship")) for w in walls], bool)
        self.w_joined = np.array([bool(w.get("merged")) for w in walls], bool)      # a church's walls joined in one plane
        self.w_base = np.array([w["base"][0] for w in walls], float).reshape(-1, 3)
        b1 = np.array([w["base"][1] for w in walls], float).reshape(-1, 3)
        d = b1[:, :2] - self.w_base[:, :2]
        self.w_len = np.maximum(np.linalg.norm(d, axis=1), 1e-6)
        self.w_u = d / self.w_len[:, None]
        self.w_h = np.array([w.get("height", 0.0) for w in walls], float)
        self.w_floors = np.array([w.get("floors", 0) for w in walls], int)
        # the storey heights each wall's layout used (the rule's, or the building's own as its photos show them)
        self.w_gf = np.array([w.get("ground_m") or params()["facades"]["ground_floor_m"] for w in walls], float)
        self.w_fm = np.array([w.get("floor_m") or params()["facades"]["floor_m"] for w in walls], float)
        # every wall's windows and doors as (u0, v0, u1, v1) across and up the wall, for their stone surrounds
        # (a church's round windows have no sill: they are left out here)
        self.w_win = [np.array([r[:4] for r in w["windows"] if not (len(r) > 4 and r[4] in ROUND_KINDS)], float).reshape(-1, 4)
                      for w in walls]
        # a church's joined walls: their buttresses (u0, v0, u1, v1) and string courses (v)
        self.w_extra = {wi: (np.array(w.get("buttresses") or [], float).reshape(-1, 4), np.array(w.get("courses") or [], float))
                        for wi, w in enumerate(walls) if w.get("merged")}
        self.w_door = [np.array([r[:4] for r in w["doors"]], float).reshape(-1, 4) for w in walls]
        # the stone head over each window (m; 0 without), where the wall's photo shows one (facades rule 11), and
        # whether the window stands in the wall's lowest row
        self.w_head, self.w_low = [], []
        for w, wn in zip(walls, self.w_win):
            hd = dict((round(float(a), 3), float(b)) for a, b in w.get("heads") or [])
            self.w_head.append(np.array([hd.get(round(float(r[1]), 3), 0.0) for r in wn], float))
            self.w_low.append(wn[:, 1] <= wn[:, 1].min() + 1e-6 if len(wn) else np.zeros(0, bool))
        self.tri_wall = self._wall_of_tris(bmesh)
        self.bmesh = bmesh
        self._levels = {}
        # parts of a well-known building in sheet metal (landmark_styles.json, clad): per building index
        self.clad_parts = {bi: [(float(c["centre"][0]), float(c["centre"][1]), float(c.get("radius", 0)), float(c["above"]),
                                 B(c["colour"]), c.get("shell")) for c in known[b["id"]]["clad"]]
                           for bi, b in enumerate(scene.buildings) if known.get(b["id"], {}).get("clad")}
        # parts of a rendered well-known building left in bare stone (landmark_styles.json, stone_parts): per
        # building index, their outlines on the ground (a hand's width wider) and the building's style in stone
        self.stone_parts = {bi: ([Polygon(c["outline"]).buffer(0.15) for c in known[b["id"]]["stone_parts"]],
                                 Style(b["id"], b.get("roof_shape", ""),
                                       {**{k: v for k, v in known[b["id"]].items() if k != "facade"}, "stone": True},
                                       church=bi in self.church, roof=photo.get(b["id"])))
                            for bi, b in enumerate(scene.buildings) if known.get(b["id"], {}).get("stone_parts")}
        self.materials = None        # method B: {name: (image (H, W, 3) float, (width_m, height_m))}

    def tex(self, name, a, b):
        """Method B: material `name` sampled at (a, b) metres across and up (tiled); None without that material."""
        if not self.materials or name not in self.materials:
            return None
        img, (wm, hm) = self.materials[name]
        H, W = img.shape[:2]
        x = (np.mod(a, wm) / wm * W).astype(int).clip(0, W - 1)
        y = ((1 - np.mod(b, hm) / hm) * H).astype(int).clip(0, H - 1)
        return img[y, x]

    def _wall_of_tris(self, M):
        """The facade wall each wall triangle lies on (same building, same plane), or -1."""
        bidx = {b["id"]: i for i, b in enumerate(self.scene.buildings)}
        by_b = {}
        for wi, w in enumerate(self.walls):
            if w.get("dormer"):                                # a dormer's front is an installation's face, not a wall
                continue
            by_b.setdefault(bidx.get(w["building"], -1), []).append(wi)
        V, T = M["V"], M["T"]
        nrm, _ = tri_normals(V, T)
        cen = V[T].mean(1)
        out = np.full(len(T), -1, np.int64)
        for t in np.flatnonzero(M["kind"] == 2):
            ws = by_b.get(int(M["obj"][t]))
            if not ws:
                continue
            ws = np.array(ws)
            un = np.column_stack([-self.w_u[ws, 1], self.w_u[ws, 0]])          # wall plane normal (either side)
            align = np.abs(un @ nrm[t, :2])
            rel = cen[t, :2] - self.w_base[ws, :2]
            dist = np.abs((rel * un).sum(1))
            u = (rel * self.w_u[ws]).sum(1)
            ok = (align > 0.98) & (dist < 0.25) & (u > -0.3) & (u < self.w_len[ws] + 0.3)
            if ok.any():
                # a church's joined wall goes before the pieces it is made of (it holds the windows)
                out[t] = ws[ok][np.argmin(dist[ok] - self.w_joined[ws[ok]])]
        return out

    # ------------------------------------------------------------------ openings (and shutters) as quads
    def openings_mesh(self, offset=0.05):
        from shapely.geometry import Polygon, box
        from v2.data.scene.facades import window_world
        bidx = {b["id"]: i for i, b in enumerate(self.scene.buildings)}
        M = Mesh()
        kind, frame, bld, tone, head = [], [], [], [], []
        # an opening's own number: its place in the order of the house rule's openings (each window's glass tone
        # is a hash of it). A church wall's openings are numbered apart, below zero, and the wall passes over the
        # numbers the house rule had used on it (the layout's "house_rule"), so that every other wall's are kept
        count = [0, -1]

        def shutters_of(r, outline, others=()):
            """A window's two shutters, each half its width, narrowed to share the wall between it and the next
            opening on its floor (`others`: the wall's openings) with that opening's own; one narrower than
            SHUTTER_MIN_M is left out, as one that leaves the wall's outline (taller windows stand closer: the
            owner chose them on 5 Dec 2026, and full shutters would have run into one strip)."""
            u0, v0, u1, v1 = (float(x) for x in r[:4])
            left = right = (u1 - u0) / 2
            for o in others:
                a0, b0, a1, b1 = (float(x) for x in o[:4])
                if (a0, b0, a1, b1) == (u0, v0, u1, v1) or b1 <= v0 or b0 >= v1:
                    continue
                if a1 <= u0:
                    left = min(left, (u0 - a1 - SHUTTER_GAP_M) / 2 - 0.05)
                elif a0 >= u1:
                    right = min(right, (a0 - u1 - SHUTTER_GAP_M) / 2 - 0.05)
            out = []
            if left >= SHUTTER_MIN_M:
                out.append((u0 - left - 0.05, v0, u0 - 0.05, v1))
            if right >= SHUTTER_MIN_M:
                out.append((u1 + 0.05, v0, u1 + 0.05 + right, v1))
            return [s for s in out if outline.buffer(-0.05).contains(box(*s))]

        spec, specs = [], []

        def add(w, bi, r, k, cls, pointed=None, shape=None, look=None, off_m=None):
            c = np.array(window_world(w, [float(x) for x in r[:4]]), float)
            nx, ny = w["normal"]
            by = offset if off_m is None else off_m
            off = np.array([nx * by, ny * by, 0.0])
            c = c + off
            n = 2
            if pointed is not None and shape is None:
                shape = "pointed" if pointed else "round"
            if shape is None or shape == "flat" or k == "entrance":
                M.quad(c[0], c[1], c[2], c[3], cls, bi, "buildings.window")
            else:                                              # an arched or a round window: its outline, as a fan
                (e0, n0, z0), (e1, n1, _) = w["base"]
                L = w["length"] or 1.0
                ux, uy = (e1 - e0) / L, (n1 - n0) / L
                pts = arch_outline(*(float(x) for x in r[:4]), shape == "pointed", circle=shape == "circle")
                V = np.array([(e0 + ux * u, n0 + uy * u, z0 + v) for u, v in pts]) + off
                n = len(pts) - 2
                M.add(V, [[0, i, i + 1] for i in range(1, n + 1)], cls, bi, "buildings.window")
            kind.extend([OPEN_KIND[k]] * n)
            if look is not None:
                specs.append(look)
            spec.extend([len(specs) - 1 if look is not None else -1] * n)
            frame.extend([np.r_[c[0], c[1] - c[0], c[3] - c[0]]] * n)
            bld.extend([bi] * n)
            head.extend([HEAD[shape]] * n)
            if w.get("worship"):
                tone.extend([count[1]] * n)
                count[1] -= 1
            else:
                tone.extend([count[0]] * n)
                count[0] += 1
        for w in self.walls:
            bi = bidx.get(w["building"])
            if bi is None:
                continue
            st = self.styles[bi]
            if "drawn" in w:                                   # an area painted from its photos (scene/drawn.py)
                for xi, x in enumerate(w["drawn"]):
                    offset_ = 0.02 + 0.0004 * xi + x.get("out", 0.0)               # later ones lie over earlier ones
                    u0, v0, u1, v1 = x["r"]
                    if x["kind"] == "field":
                        add(w, bi, x["r"], "drawn", CLASS["building"], look=x, off_m=offset_)
                        continue
                    s = x["surround"]
                    low = 0.0 if x["kind"] in ("door", "gate", "shop") else x["sill"]
                    add(w, bi, [u0 - s, v0 - low, u1 + s, v1 + max(s, x["head"])], "drawn",
                        CLASS["door" if x["kind"] in ("door", "gate") else "shopfront" if x["kind"] == "shop" else "window"],
                        shape="round" if x["kind"] in ("arch", "gate") else None, look={**x, "low": low}, off_m=offset_)
                continue
            outline = Polygon(w["outline"]) if len(w.get("outline", [])) >= 4 else None
            shut = st.shutters and outline is not None and outline.is_valid and not w.get("dormer")
            if w.get("worship"):
                arch = "pointed" if w["worship"] == "pointed" else "round"
                for r in w["windows"]:
                    kd = r[4] if len(r) > 4 else "lancet"
                    # a described wall's opening says its own head (landmark_facades.json), a rule's has the church's
                    add(w, bi, r, CHURCH_KINDS[kd], CLASS["door"] if kd == "belfry" else CLASS["window"],
                        shape="circle" if kd in ROUND_KINDS else (r[5] if len(r) > 5 and r[5] else arch))
                for r in w["doors"]:
                    if len(r) > 5 and r[5] == "portal":
                        add(w, bi, r, "entrance", CLASS["door"], shape=arch)
                    else:
                        add(w, bi, r, "garage" if (len(r) > 5 and r[5] == "garage") else "portal", CLASS["door"])
                hr = w["house_rule"]
                count[0] += len(hr["windows"]) + hr["doors"] + hr["shopfronts"]
                if "outline" in hr:                            # the wall's frame was turned round: the house
                    outline = Polygon(hr["outline"]) if len(hr["outline"]) >= 4 else None     # rule's own outline
                    shut = st.shutters and outline is not None and outline.is_valid
                if shut:
                    count[0] += sum(len(shutters_of(r, outline, hr["windows"])) for r in hr["windows"])
                continue
            for r in w["windows"]:
                add(w, bi, r, "window", CLASS["window"])
                if shut:
                    for s in shutters_of(r, outline, list(w["windows"]) + list(w["doors"]) + list(w["shopfronts"])):
                        add(w, bi, s, "shutter", CLASS["shutter"])
            for r in w["doors"]:
                add(w, bi, r, "garage" if (len(r) > 5 and r[5] == "garage") else "door", CLASS["door"])
            for r in w["shopfronts"]:
                add(w, bi, r, "shopfront", CLASS["shopfront"])
        out = M.done()
        # decals: an opening is seen over its own wall even where ACT has another surface of the building within
        # 0.25 m in front of it (duplicated walls); its stored depth stays its own (render._mesh_layer)
        out["bias"] = np.full(len(out["T"]), -0.25)
        out["open_kind"] = np.array(kind, np.int8)
        out["frame"] = np.array(frame, float).reshape(-1, 9)
        out["open_bld"] = np.array(bld, np.int64)
        out["spec"], self.specs = np.array(spec, np.int64), specs
        out["tone"] = np.array(tone, np.int64)
        out["head"] = np.array(head, np.int8)                  # 0 a rectangle, 1 a round head, 2 a pointed, 3 a circle, 4 a flat one (a church's)
        return out

    # ------------------------------------------------------------------ shading
    def walls_rgb(self, bi, wi, P, px, py, cls_out=None):
        """Wall pixels: facade colour, plinth, floor cornices, eave cornice, quoins. `cls_out` (array of the pixels'
        classes) receives CLASS["trim"] where the pixel is stone trim (plinth, cornices, quoins), a material of its own."""
        n = len(bi)
        rgb = np.zeros((n, 3))
        base = np.array([self.styles[b].wall for b in bi]) if n else np.zeros((0, 3))
        sp = self.in_stone_part(bi, P)                                         # a rendered building's part in bare stone
        if sp.any():
            base[sp] = np.array([self.stone_parts[b][1].wall for b in bi[sp]])
        rgb[:] = base
        has = wi >= 0
        if has.any():
            w = wi[has]
            rel = P[has, :2] - self.w_base[w, :2]
            u = (rel * self.w_u[w]).sum(1)
            v = P[has, 2] - self.w_base[w, 2]
            H = np.maximum(self.w_h[w], 0.1)
            L = self.w_len[w]
            c = rgb[has]
            if self.wall_paint is not None:
                paint = self.wall_paint[w]
                c = np.where(paint[:, :1] >= 0, paint, c)
                if self.paint_bands:
                    for idx in self.paint_bands.keys() & set(np.unique(w)):
                        starts, colors = self.paint_bands[idx]
                        selected = w == idx
                        strip_idx = np.searchsorted(starts, u[selected], side="right") - 1
                        c[selected] = colors[strip_idx.clip(min=0)]
            ch = self.w_church[w]                                              # a church's walls: their own style
            if ch.any():
                c[ch] = np.array([self.church[b].wall for b in bi[has][ch]])
            if self.materials:
                names = np.array([("wall_stone" if self.styles[b].stone else
                                   "wall_" + self.styles[b].facade.split("_", 1)[1]) for b in bi[has]])
                for nm in np.unique(names):
                    mm = names == nm
                    t = self.tex(nm, u[mm], v[mm])
                    if t is not None:
                        c[mm] = t
            sty = [self.church[b] if k else self.styles[b] for b, k in zip(bi[has], ch)]
            if sp[has].any():
                q = sp[has]
                c[q] = np.array([self.stone_parts[b][1].wall for b in bi[has][q]])
                sty = [self.stone_parts[b][1] if k else x for x, b, k in zip(sty, bi[has], q)]
            # the wall's own surface: coursed ashlar on stone buildings; on render a faint mottle and, on some
            # buildings, a banded ground floor
            trim = np.array([getattr(x, "trim", B("trim")) for x in sty]).reshape(-1, 3)
            grand = np.array([getattr(x, "grand", False) for x in sty], bool)
            frm = np.array([getattr(x, "frames", True) for x in sty], bool)       # stone round the openings
            bnd = np.array([getattr(x, "bands", True) for x in sty], bool)        # a band at every storey line
            # a building's base storey in bare stone, under its first storey line (its own entry: base "stone")
            bz = np.array([x.base_z if getattr(x, "base_z", None) is not None else -1e9 for x in sty], float)
            base_st = P[has, 2] < bz
            c[base_st] = B("wall_stone")
            stone_w = np.array([x.stone for x in sty], bool) | base_st
            t, j = slabs(u[stone_w], v[stone_w], 0.8, 0.36, joint=0.05, tone=0.05 * GRAIN, seed=31)
            c[stone_w] *= (t * (1 - 0.1 * j))[:, None]
            rend = ~stone_w
            c[rend] *= (1 + (vnoise(u[rend] + 13.0 * w[rend], v[rend], 1.6, 33) - 0.5) * 0.05 * GRAIN)[:, None]
            gf, fm = self.w_gf[w], self.w_fm[w]                               # the wall's storey heights
            mod = np.array([x.modern for x in sty], bool)                     # a modern front: no stone trim
            rus = np.array([x.rustic for x in sty], bool) & (v > 0.82) & (v < gf - 0.18)
            c[rus] *= (1 - 0.16 * soft_band(v[rus], 0.45, 0.07))[:, None]
            plinth = v < 0.7
            c[plinth] = mix(c[plinth], B("plinth"), 0.75)
            c[(v >= 0.7) & (v < 0.82)] *= 0.86                               # the plinth's top edge
            # a cornice line at each floor line of the layout (3.6 m, then every 3.0 m; a building's own storeys
            # where its photos show them) below the eave; a modern front has none, and a thin coping for a cornice
            fl = (v > gf - 0.6) & (v < H - 0.6) & (band(v - gf, fm, 0.16) | (grand & band(v - gf, fm, 0.26))) & ~ch & bnd
            c[fl] = np.where(grand[fl][:, None], trim[fl], mix(c[fl], trim[fl], 0.55) * 0.97)
            c[(v > gf - 0.6) & (v < H - 0.6) & band(v - gf + 0.14, fm, 0.08) & ~ch & bnd & ~grand] *= 0.86   # its shadowless underside line
            eave = (v > np.where(mod, H - 0.16, np.where(grand, H - 0.55, H - 0.42))) & (v <= H + 0.02) & (H > 2.5)
            c[eave] = np.where(mod[eave][:, None], mix(c[eave], trim[eave], 0.5), trim[eave])
            c[(v > H - 0.52) & (v <= H - 0.42) & (H > 2.5) & ~mod & ~grand] *= 0.82
            # a grand front's cornice: a row of dentils under it, and the frieze they stand on
            dent = grand & (v > H - 0.9) & (v <= H - 0.55) & (H > 5.0)
            c[dent] = trim[dent] * np.where((np.floor(u[dent] / 0.32) % 2 == 0) & (v[dent] > H[dent] - 0.78), 0.72, 0.93)[:, None]
            q = np.array([x.quoins for x in sty], bool)
            # corner stones: every second course on a house; on a grand front long and short stones in turn
            qw = np.where(np.floor(v / 0.45) % 2 == 0, 0.8, 0.5)
            corner = q & (L > 2.5) & (v > 0.7) & (v < H - np.where(grand, 0.9, 0.45)) & \
                np.where(grand, (u < qw) | (u > L - qw), ((u < 0.5) | (u > L - 0.5)) & (np.floor(v / 0.4) % 2 == 0))
            c[corner] = np.where(grand[corner][:, None], trim[corner] * np.where(band(v[corner], 0.45, 0.05), 0.82, 1.0)[:, None],
                                 mix(c[corner], trim[corner], 0.8))
            # stone round the openings: jambs, a lintel with a keystone and a sill at every window; jambs and a
            # lintel at every door (the opening itself is drawn over it by its own quad)
            sur = np.zeros(len(w), bool)
            shade = np.ones(len(w))
            order = np.argsort(w, kind="stable")
            cuts = np.flatnonzero(np.diff(w[order])) + 1
            for g in np.split(order, cuts):
                wn, dr = self.w_win[w[g[0]]], self.w_door[w[g[0]]]
                if not len(wn) and not len(dr):
                    continue
                uu, vv = u[g][:, None], v[g][:, None]
                hit = np.zeros(len(g), bool)
                sh = np.ones(len(g))
                if len(wn):
                    u0, v0, u1, v1 = wn[:, 0][None], wn[:, 1][None], wn[:, 2][None], wn[:, 3][None]
                    # a window with a stone head over it (seen in its photo): wide jambs, a frieze, a cornice slab
                    # wider than the frame; on a building entered with pediments, a pediment over the slab of the
                    # windows of the wall's lowest row. A grand front's other windows: a wider frame
                    hd = np.minimum(self.w_head[w[g[0]]], 1.6)[None]
                    headed = hd >= 0.5
                    jw = np.where(headed, 0.3, 0.22 if grand[g[0]] else 0.15)
                    slab0 = v1 + np.where(headed, 0.5 * hd, 0.24)
                    box = (uu > u0 - jw) & (uu < u1 + jw) & (vv > v0 - 0.05) & (vv < slab0)
                    slab = headed & (uu > u0 - jw - 0.25) & (uu < u1 + jw + 0.25) & (vv >= slab0) & (vv < slab0 + 0.18)
                    ped = np.zeros_like(slab)
                    if sty[g[0]].pediments:
                        half = (u1 - u0) / 2 + jw + 0.25
                        rise = np.maximum(0.45 * hd, 0.4) * (1 - np.abs(uu - (u0 + u1) / 2) / half)
                        ped = headed & self.w_low[w[g[0]]][None] & (vv >= slab0 + 0.18) & (vv < slab0 + 0.18 + rise)
                    if self.w_church[w[g[0]]]:                 # an arched window has its stone frame in its own
                        box = np.zeros_like(box)               # outline (openings_rgb); the wall draws its sill
                    sill = (uu > u0 - 0.24) & (uu < u1 + 0.24) & (vv > v0 - 0.17) & (vv <= v0 - 0.03)
                    key = box & ~headed & (np.abs(uu - (u0 + u1) / 2) < 0.11) & (vv > v1)
                    under = (sill & (vv < v0 - 0.12)) | (box & headed & (vv > slab0 - 0.1)) | \
                        (ped & (vv < slab0 + 0.18 + np.maximum(rise - 0.12, 0.0)) if sty[g[0]].pediments else np.zeros_like(box))
                    hit |= (box | sill | slab | ped).any(1)
                    sh = np.where(key.any(1) | under.any(1), 0.88, sh)
                if len(dr):
                    u0, v0, u1, v1 = dr[:, 0][None], dr[:, 1][None], dr[:, 2][None], dr[:, 3][None]
                    box = (uu > u0 - 0.2) & (uu < u1 + 0.2) & (vv < v1 + 0.3)
                    top = box & (vv > v1 + 0.2)
                    hit |= box.any(1)
                    sh = np.where(top.any(1), 0.88, sh)
                sur[g] = hit & frm[g]                           # a modern front: glass set in the wall, no stone round it
                shade[g] = np.where(frm[g], sh, 1.0)
            # a church's joined walls: a corbel table under the eave, string courses, buttresses with a set-off.
            # A buttress is the wall's own stone, a little lighter, drawn by its outline and the lines of its
            # set-off and cap: a wide strip in another stone would be a second colour inside the trim's material
            butt = np.ones(len(w))
            for wi_ in np.unique(w[ch]) if ch.any() else ():
                ex = self.w_extra.get(int(wi_))
                if ex is None:
                    continue
                g = np.flatnonzero(w == wi_)
                uu, vv, Hh = u[g], v[g], H[g]
                hit = np.zeros(len(g), bool)
                sh = np.ones(len(g))
                if Hh[0] >= 5.0:
                    cb = (vv > Hh - 0.84) & (vv <= Hh - 0.52) & (np.floor(uu / 0.4) % 2 == 0)
                    hit |= cb
                    sh = np.where(cb & (vv < Hh - 0.76), 0.82, sh)
                for cv in ex[1]:
                    line = np.abs(vv - cv) < 0.1
                    under = (vv > cv - 0.18) & (vv <= cv - 0.1)
                    hit |= line | under
                    sh = np.where(under, 0.8, np.where(line, 1.0, sh))
                for b0, v0, b1, v1 in ex[0]:
                    vm = v0 + 0.55 * (v1 - v0)
                    inb = (uu > b0) & (uu < b1) & (vv >= v0) & (vv < v1)
                    up = inb & (vv > vm) & (uu > b0 + 0.14) & (uu < b1 - 0.14)
                    on = (inb & (vv <= vm)) | up
                    edge = (on & ((uu < b0 + 0.14) | (uu > b1 - 0.14))) | (up & ((uu < b0 + 0.28) | (uu > b1 - 0.28)))
                    cap = (on & (vv > vm - 0.25) & (vv <= vm)) | (up & (vv > v1 - 0.3))
                    hit &= ~inb
                    butt[g] = np.where(on, np.where(edge | cap, 0.66, 1.05), butt[g])
                sur[g] |= hit
                shade[g] = np.where(hit, sh, shade[g])
            sur &= (v > 0.82) & (v < H - 0.52) & ~corner
            c[sur] = np.array([x.surround for x in sty]).reshape(-1, 3)[sur] * shade[sur, None]
            bt = (butt != 1.0) & (v > 0.82) & (v < H - 0.52)
            c[bt] = np.minimum(c[bt] * butt[bt, None], 255.0)
            rgb[has] = c
            if cls_out is not None:
                stone = (v < 0.82) | ((v > 3.0) & (v < H - 0.6) & band(v - 3.6 + 0.04, 3.0, 0.3) & ~ch) | \
                    ((v > H - 0.52) & (v <= H + 0.02) & (H > 2.5)) | corner | sur
                sub = cls_out[has]
                sub[stone] = CLASS["trim"]
                cls_out[has] = sub
        return rgb * gp(px, py, 0.02 * GRAIN, 11)[:, None] if n else rgb

    def in_stone_part(self, bi, P):
        """Which pixels of a rendered building stand in one of its parts of bare stone (landmark_styles.json,
        stone_parts: an outline on the ground, as a tower's)."""
        m = np.zeros(len(bi), bool)
        for b in set(np.unique(bi).tolist()) & set(self.stone_parts) if len(bi) else ():
            q = np.flatnonzero(bi == b)
            for poly in self.stone_parts[b][0]:
                m[q] |= contains_xy(poly, P[q, 0], P[q, 1])
        return m

    def clad(self, bi, P, px, py):
        """Where a building's pixels lie in one of its sheet-metal parts (landmark_styles.json, clad), and their
        colour: (mask, rgb of the masked). Walls and roofs alike; plain, with the paper's grain. A part with a
        "shell" is a rounded one of polished sheets: see `shell_tone`."""
        m = np.zeros(len(bi), bool)
        rgb = np.zeros((len(bi), 3))
        for b in set(np.unique(bi).tolist()) & set(self.clad_parts):
            for ce, cn, r, z0, col, sh in self.clad_parts[b]:
                e, n = P[:, 0] - ce, P[:, 1] - cn
                near = np.hypot(e, n) <= r if sh is None else (np.abs(e) <= sh["half"][0]) & (np.abs(n) <= sh["half"][1])
                q = (bi == b) & (P[:, 2] >= z0) & near
                rgb[q] = col if sh is None else np.asarray(col) * shell_tone(e[q], n[q], P[q, 2], sh)[:, None]
                m |= q
        return m, rgb[m] * gp(px[m], py[m], 0.03 * GRAIN, 17)[:, None]

    def roofs_rgb(self, bi, P, nrm, px, py, cls_out=None, rim=True):
        """Roof pixels' albedo. `cls_out` (the pixels' classes, changed in place): a flat roof's rim is a material
        of its own (class trim), as a wall's stone trim is. `rim` False: no rim (a part's top is not the roof's)."""
        n = len(bi)
        rgb = np.zeros((n, 3))
        if not n:
            return rgb
        base = np.array([self.styles[b].roof for b in bi])
        kind = np.array([{None: 0, "slate": 1, "tile": 2}[self.styles[b].courses] for b in bi])
        h = np.linalg.norm(nrm[:, :2], axis=1)
        slope_ok = (h > 0.09) & (kind > 0)                                # pitched (over ~5 degrees)
        s = np.where(h[:, None] > 1e-6, nrm[:, :2] / np.maximum(h, 1e-6)[:, None], 0)   # downhill, horizontal
        e = np.column_stack([-s[:, 1], s[:, 0]])                            # along the eave
        along = (P[:, :2] * e).sum(1)
        sinA = np.clip(h, 1e-3, 1)
        down = -P[:, 2] / sinA                                              # distance down the slope
        # courses of 0.45 m (tile) and 0.5 m (slate): larger than life, as a drawing's are, so that at 0.125 m a pixel
        # the lines are a minority of a roof face's pixels and the face's median stays the slate's own colour
        course = np.where(kind == 2, 0.45, 0.5)
        width = np.where(kind == 2, 0.34, 0.4)
        row = np.floor(down / course)
        col = np.floor((along + (row % 2) * width / 2) / width)
        tone = 1 + (ihash(row, col, bi) - 0.5) * np.where(kind == 2, 0.09, 0.06) * GRAIN
        rgb = base * np.where(slope_ok, tone, 1.0)[:, None]
        # courses and joints by coverage, at the spacing the camera samples this roof face with (one map pixel
        # across or up the screen, measured on the face). They fade out before a line and its pixel fill half a
        # course: a face seen at a grazing angle cannot hold the lines and would show their average darkening in
        # most pixels, a tone that a face seen square on (clean slates between lines) does not have. So no face is
        # darker or lighter than another of the same roof (L5.1)
        n3 = nrm / np.maximum(np.linalg.norm(nrm, axis=1, keepdims=True), 1e-9)
        vn = n3 @ VIEW
        vn = np.where(np.abs(vn) < 0.05, -0.05, vn)
        t_down = np.column_stack([s * n3[:, 2:3], -h])
        t_along = np.column_stack([e, np.zeros(n)])
        px_down, px_along = np.zeros(n), np.zeros(n)
        for axis in (RIGHT, UP):
            d = MPP * (axis[None, :] - VIEW[None, :] * ((n3 @ axis) / vn)[:, None])
            px_down = np.maximum(px_down, np.abs((d * t_down).sum(1)))
            px_along = np.maximum(px_along, np.abs((d * t_along).sum(1)))
        px_down, px_along = np.maximum(px_down, MPP), np.maximum(px_along, MPP)
        keep_c = np.clip((0.4 * course - px_down) / (0.1 * course), 0, 1) * slope_ok
        keep_j = np.clip((0.4 * width - px_along) / (0.1 * width), 0, 1) * keep_c
        RS = ROOF_STROKE
        lines = 1 - RS["course"] * keep_c * soft_band(down, course, 0.10 * course, px_down)
        # the strokes down the slope: by coverage too, fading out before a stroke and its pixel fill half the gap
        keep_s = np.clip((0.4 * RS["every"] - px_along) / (0.1 * RS["every"]), 0, 1) * slope_ok
        lines *= 1 + (RS["gain"] - 1) * keep_s * soft_band(along, RS["every"], RS["width"], px_along)
        rgb = np.minimum(rgb * lines[:, None], 255.0)
        if self.materials:
            names = np.array([self.styles[b].roof_name for b in bi])
            for nm in np.unique(names):
                mm = names == nm
                t = self.tex(nm, along[mm], down[mm])
                if t is not None:
                    rgb[mm] = t
        flat = ~slope_ok
        rgb[flat] = base[flat] * gp(px[flat], py[flat], 0.09 * GRAIN, 13)[:, None] if flat.any() else rgb[flat]   # gravel
        on_rim = self.flat_roofs(rgb, bi, P, (h < 0.09) & (kind == 0), rim=rim)
        if cls_out is not None:
            cls_out[on_rim] = CLASS["trim"]
        return rgb

    def roof_levels(self, b):
        """The level parts of a building's roof, from its mesh: the lines round each of them (the edges only one
        level roof triangle has; a step between two levels is an edge of both), the direction of the longest (the
        roof's own axis), and whether the roof is wide enough for a rim (twice its area over the length of its
        lines, its mean width, is FLAT_ROOF["rim_min_m"] or more). None if the roof has no level part."""
        if b not in self._levels:
            M = self.bmesh
            tri = M["V"][M["T"][(M["obj"] == b) & (M["kind"] == 1)]]
            c = np.cross(tri[:, 1] - tri[:, 0], tri[:, 2] - tri[:, 0]) if len(tri) else np.zeros((0, 3))
            tri = tri[np.abs(c[:, 2]) > 0.996 * np.maximum(np.linalg.norm(c, axis=1), 1e-9)] if len(tri) else tri
            out = None
            if len(tri):
                q = np.round(tri, 2)
                ends = np.concatenate([np.stack([q[:, k], q[:, (k + 1) % 3]], axis=1) for k in range(3)])   # (E, 2, 3)
                diff = ends[:, 0] - ends[:, 1]                       # each edge with its lesser end first
                swap = diff[np.arange(len(diff)), (diff != 0).argmax(1)] > 0
                ends[swap] = ends[swap][:, ::-1]
                uniq, n = np.unique(ends.reshape(len(ends), 6), axis=0, return_counts=True)
                seg = uniq[n == 1].reshape(-1, 2, 3)[:, :, :2]
                ln = np.linalg.norm(seg[:, 1] - seg[:, 0], axis=1)
                seg, ln = seg[ln > 1e-6], ln[ln > 1e-6]
                if len(seg):
                    ax = (seg[ln.argmax(), 1] - seg[ln.argmax(), 0]) / ln.max()
                    e1, e2 = tri[:, 1, :2] - tri[:, 0, :2], tri[:, 2, :2] - tri[:, 0, :2]
                    area = 0.5 * np.abs(e1[:, 0] * e2[:, 1] - e1[:, 1] * e2[:, 0]).sum()
                    out = (shapely.MultiLineString(seg.tolist()), ax,
                           2 * area / ln.sum() >= FLAT_ROOF["rim_min_m"])
            self._levels[b] = out
        return self._levels[b]

    def flat_roofs(self, rgb, bi, P, level, rim=True):
        """A flat roof (the owner, 27 Nov 2026: "top of flat buildings look dull"; of three samples: the rim and a
        surface), in place. Its surface by what covers it (scene/roofs.py): gravel flecked stone by stone, a grey
        membrane in sheets with a seam between them, a planted roof in tufts (stones and tufts: `dots`). Round every level part of it a pale
        parapet rim and a dark line inside the rim, where the roof is wide enough to hold them. Returns the rim's
        pixels: pale stone on a roof is another material than the roof (the shadow detector, L5.1, compares a
        material in the photo's shadow with the same material beside it)."""
        F = FLAT_ROOF
        on_rim = np.zeros(len(bi), bool)
        for b in np.unique(bi[level]):
            lv = self.roof_levels(int(b))
            if lv is None:
                continue
            lines, ax, wide = lv
            k = np.flatnonzero(level & (bi == b))
            u, v = P[k, :2] @ ax, P[k, :2] @ np.array([-ax[1], ax[0]])
            name = self.styles[b].roof_name
            c = rgb[k]
            if name == "roof_flat_gravel":
                on, tone = dots(u, v, F["gravel_m"])
                c[on] *= (1 + (tone[on] - 0.5) * F["gravel_tone"])[:, None]
            elif name == "roof_flat_green":
                on, tone = dots(u, v, F["tuft_m"], b)
                c[on] *= (1 + (tone[on] - 0.5) * F["tuft_tone"])[:, None]
            else:
                c[band(v, F["sheet_m"], F["seam_m"])] *= F["seam"]
            if wide and rim:
                d = shapely.distance(shapely.points(P[k, :2]), lines)
                c[d < F["rim_m"]] = B("roof_rim")
                c[(d >= F["rim_m"]) & (d < F["rim_m"] + F["line_m"])] *= F["line"]
                on_rim[k[d < F["rim_m"]]] = True
            rgb[k] = np.minimum(c, 255.0)
        return on_rim

    def openings_rgb(self, O, ti, P, bi, body=None):
        """Opening pixels from their local (s, t) across and up the rectangle (metres): (albedo, class). Each part is
        a material of its own for the shadow detector (L5.1): glass "window", frames, bars and sills "trim", door
        panels "door", shutters "shutter", awnings "shopfront"."""
        k = O["open_kind"][ti]
        F = O["frame"][ti]
        o, au, av = F[:, 0:3], F[:, 3:6], F[:, 6:9]
        W = np.linalg.norm(au, axis=1)
        H = np.linalg.norm(av, axis=1)
        rel = P - o
        s = (rel * au).sum(1) / np.maximum(W ** 2, 1e-9) * W               # metres across
        t = (rel * av).sum(1) / np.maximum(H ** 2, 1e-9) * H               # metres up
        rgb = np.zeros((len(k), 3))
        cls = np.select([k == OPEN_KIND["shutter"], np.isin(k, (OPEN_KIND["door"], OPEN_KIND["garage"], OPEN_KIND["portal"])),
                         k == OPEN_KIND["shopfront"]], [CLASS["shutter"], CLASS["door"], CLASS["shopfront"]],
                        CLASS["window"]).astype(np.int64)
        trim, glass = B("trim"), B("window")
        done = np.zeros(len(k), bool)
        st = [self.styles[b] for b in bi]
        door = np.array([x.door for x in st]).reshape(-1, 3)
        shut = np.array([x.shutter for x in st]).reshape(-1, 3)
        awn = np.array([x.awning for x in st]).reshape(-1, 3)
        fr = 0.09
        edge = (s < fr) | (s > W - fr) | (t < fr) | (t > H - fr)
        # windows: frame, glass, a central glazing bar and a transom, a sill line at the bottom
        m = k == OPEN_KIND["window"]
        # each window's glass its own tone (curtains, blinds: a hash of the window), the same all over the window
        # the sky in the glass (the owner, 5 Dec 2026, of v1: "the size of window and reflection of the sky in
        # them"; of samples, a deeper sky blue, so that a window still reads from afar): a pane shows the sky above
        # the street, lighter at its head and deeper towards its sill, with a slanting sheen across it; each
        # window's own tone (curtains, blinds) kept
        G = params()["facades"]["glass"]
        up = np.clip(t / np.maximum(H, 1e-6), 0, 1)
        sky = mix(B("window_sky_low"), B("window_sky_top"), (up ** G["curve"])[:, None])
        d = (s / np.maximum(W, 1e-6) - 0.3) + 0.55 * (up - 0.5)
        sky = mix(sky, B("window_sheen"), (G["sheen"] * (np.abs(d) < G["sheen_w"]))[:, None])
        gl = sky * (0.9 + 0.2 * ihash(O["tone"][ti], 51))[:, None]
        # a modern front's window: a thin dark frame, one upright bar where the pane is wide, no sill
        mod = np.array([x.modern for x in st], bool)
        wtrim = np.where(mod[:, None], B("frame_modern"), trim)
        wedge = np.where(mod, (s < 0.06) | (s > W - 0.06) | (t < 0.06) | (t > H - 0.06), edge)
        c = np.where(wedge[:, None], wtrim, gl)
        six = np.array([x.panes == "six" for x in st], bool)
        bar = (np.abs(s - W / 2) < 0.04) | np.where(six, (np.abs(t - H / 3) < 0.035) | (np.abs(t - 2 * H / 3) < 0.035),
                                                     np.abs(t - H * 0.68) < 0.04)
        bar = np.where(mod, (np.abs(s - W / 2) < 0.03) & (W > 1.7), bar)
        c = np.where((bar & ~wedge)[:, None], wtrim, c)
        c = np.where(((t < 0.05) & ~mod)[:, None], trim * 0.85, c)
        rgb[m] = c[m]
        cls[m & (wedge | bar | ((t < 0.05) & ~mod))] = CLASS["trim"]
        # shutters: slats
        m = k == OPEN_KIND["shutter"]
        c = shut * np.where(band(t, 0.14, 0.03), 0.78, 1.0)[:, None]
        c = np.where(edge[:, None], shut * 0.8, c)
        rgb[m] = c[m]
        # doors: frame, two panels, a fanlight
        m = k == OPEN_KIND["door"]
        fan = t > H - 0.42
        c = np.where(fan[:, None], glass, door)
        panel = (~fan) & ((np.abs(s - W / 2) < 0.03) | band(t, 0.9, 0.05, phase=0.2))
        c = np.where(panel[:, None], door * 0.8, c)
        dtrim = edge | (np.abs(t - (H - 0.44)) < 0.04)
        c = np.where(dtrim[:, None], trim, c)
        rgb[m] = c[m]
        cls[m & fan & ~dtrim] = CLASS["window"]
        cls[m & dtrim] = CLASS["trim"]
        # a church's windows and doors: arched, in stone
        m = k >= OPEN_KIND["church"]
        if m.any():
            rgb[m], cls[m] = self.church_rgb(O, ti[m], k[m], s[m], t[m], W[m], H[m], bi[m])
        # garage doors: horizontal panels
        m = k == OPEN_KIND["garage"]
        c = door * np.where(band(t, 0.5, 0.05), 0.75, 1.0)[:, None]
        c = np.where(edge[:, None], trim, c)
        rgb[m] = c[m]
        cls[m & edge] = CLASS["trim"]
        # shop fronts: a striped awning band on top, glazing bars, a dark frame
        if self.materials:
            for kk, nm in ((OPEN_KIND["window"], "window_casement"), (OPEN_KIND["door"], "door_panel"),
                           (OPEN_KIND["garage"], "door_garage"), (OPEN_KIND["shopfront"], "window_shop")):
                mm = k == kk
                if mm.any() and nm in self.materials:
                    img = self.materials[nm][0]
                    hh, ww = img.shape[:2]
                    x = (s[mm] / np.maximum(W[mm], 1e-6) * ww).astype(int).clip(0, ww - 1)
                    y = ((1 - t[mm] / np.maximum(H[mm], 1e-6)) * hh).astype(int).clip(0, hh - 1)
                    rgb[mm] = img[y, x]
            done = np.isin(k, [OPEN_KIND[x] for x in ("window", "door", "garage", "shopfront")])
        else:
            done = np.zeros(len(k), bool)
        m = (k == OPEN_KIND["shopfront"]) & ~done
        aw = t > H - 0.5
        stripe = np.floor(s / 0.3) % 2 == 0
        ca = np.where(stripe[:, None], awn, mix(awn, trim, 0.85))
        ca = np.where((t > H - 0.08)[:, None], awn * 0.75, ca)
        bars = band(s, 1.25, 0.08) | (np.abs(t - 0.45) < 0.05) | edge
        cg = np.where(bars[:, None], door * 0.9, glass)
        c = np.where(aw[:, None], ca, cg)
        rgb[m] = c[m]
        cls[m & ~aw & bars] = CLASS["door"]                  # the shop's painted frame
        cls[m & ~aw & ~bars] = CLASS["window"]
        for si in np.unique(O["spec"][ti][k == OPEN_KIND["drawn"]]):
            m = (O["spec"][ti] == si) & (k == OPEN_KIND["drawn"])
            rgb[m], cls[m] = self.drawn_rgb(self.specs[si], s[m], t[m], float(W[m][0]), float(H[m][0]), int(O["tone"][ti][m][0]),
                                            self.styles[int(bi[m][0])].wall if body is None else np.median(body[m], axis=0))
        return rgb, cls

    def drawn_rgb(self, x, s, t, W, H, tone, wall):
        """An opening of an area painted from its photos (scene/drawn.py), from (s, t) metres across and up its
        outer rectangle (the surround, the sill and the head in it): (albedo, class)."""
        tone_ = np.array(params()["photo_paint"]["wall_tone"])    # surveyed colours in the paint's own key

        def col(name):
            if name in (None, "wall"):
                return wall
            return np.array([int(name[i:i + 2], 16) for i in range(1, 6, 2)], float) * tone_ if name[0] == "#" else B(name)
        if x["kind"] == "field":
            return np.tile(col(x["colour"]), (len(s), 1)), np.full(len(s), CLASS["building" if x["colour"] == "wall" else "trim"])
        G = params()["facades"]["glass"]
        sw, low, head = x["surround"], x["low"], max(x["surround"], x["head"])
        a, b = s - sw, t - low                                   # across and up the opening itself
        w, h = W - 2 * sw, H - low - head
        kind = x["kind"]
        stone, frame = col(x["stone"]), col(x["frame"])
        if kind in ("arch", "gate"):                             # how far inside the opening's edge
            ts = h - w / 2
            d = np.where(b > ts, w / 2 - np.hypot(a - w / 2, b - ts), np.minimum(a, w - a))
        elif kind == "segment":
            rise = 0.14 * w
            R = (w * w / 4 + rise * rise) / (2 * rise)
            d = np.minimum(np.minimum(a, w - a), R - np.hypot(a - w / 2, b - (h - R)))
        else:
            d = np.minimum(np.minimum(a, w - a), h - b)
        up = np.clip(b / max(h, 1e-6), 0, 1)
        gl = mix(B("window_sky_low"), B("window_sky_top"), (up ** G["curve"])[:, None])
        sh = (a / max(w, 1e-6) - 0.3) + 0.55 * (up - 0.5)
        gl = mix(gl, B("window_sheen"), (G["sheen"] * (np.abs(sh) < G["sheen_w"]))[:, None])
        gl = gl * (0.5 if x["glass"] == "dark" else 0.9) * (0.92 + 0.16 * float(ihash(np.array([tone]), 51)[0]))
        gl = gl * np.where(d < 0.2, 0.86, 1.0)[:, None]          # the reveal: glass lies behind the wall's face
        n_up, n_lv = x["bars"]
        f = 0.075 if kind != "band" else 0.06
        bars = (d < f) | (b < f)
        for i in range(1, n_up + 1):
            bars |= np.abs(a - w * i / (n_up + 1)) < 0.04
        if n_lv == 1:                                            # one level bar: a transom, in the upper third
            bars |= np.abs(b - (h - w / 2 if kind in ("arch", "gate") else 0.7 * h)) < 0.04
        else:
            for i in range(1, n_lv + 1):
                bars |= np.abs(b - h * i / (n_lv + 1)) < 0.035
        c = np.where(bars[:, None], frame, gl)
        cls = np.where(bars, CLASS["trim"], CLASS["window"])
        if kind in ("door", "gate"):
            leaf = b < (h - w / 2 if kind == "gate" else 0.78 * h)
            wood = frame * np.where((np.abs(a - w / 2) < 0.03) | (d < 0.09) | band(b, 0.95, 0.05, phase=0.2), 0.72, 1.0)[:, None]
            dark = kind == "gate" and x["glass"] == "dark"       # an open way through the house
            c = np.where(leaf[:, None], B("window") * 0.45 if dark else wood, B("window") * 0.45 if dark else c)
            cls = np.where(leaf, CLASS["door"], cls)
        if x["rail"] > 0:                                        # a balustrade before the opening's foot
            r = b < x["rail"]
            rail = stone if x["stone"] else B("frame_modern")
            post = (np.mod(a, 0.3) < 0.15) | (b > x["rail"] - 0.12) | (b < 0.08)
            c = np.where((r & post)[:, None], rail, np.where(r[:, None], c * 0.7, c))
            cls = np.where(r & post, CLASS["trim"], cls)
        out = d < 0
        c = np.where(out[:, None], stone, c)
        cls = np.where(out, CLASS["trim"], cls)
        if head > sw:                                            # a lintel, its slab lighter at the top
            top = b > h
            c = np.where((top & (b > h + head - 0.1))[:, None], np.minimum(stone * 1.08, 255), c)
            c = np.where((top & (b < h + 0.07))[:, None], stone * 0.82, c)
        if low > 0:
            c = np.where((b < 0)[:, None], np.minimum(stone * 1.05, 255), c)
            cls = np.where(b < 0, CLASS["trim"], cls)
        return c, cls

    def church_rgb(self, O, ti, k, s, t, W, H, bi):
        """A place of worship's windows and doors, from (s, t) metres across and up their rectangle: (albedo,
        class). Each is its outline (openings_mesh) with a stone frame along it; inside, by kind:
          lancet      a sill, leaded glass with a lead line up the middle
          traceried   a stone mullion, two lights with their own heads, a round top light between them and the arch
          rose        a wheel: a hub, spokes to a stone ring, and spokes between them from the ring to the frame
          oculus      a cross of stone bars
          belfry      louvres (slats of wood), a stone mullion in a wide one; no glass
          entrance    the portal: two orders of stone round the arch, a tympanum over a lintel, two plank leaves
          portal      a side door: planks under a round arch
        The glass is dark with stained panes in four colours (each pane's colour a hash of the window and the
        pane, no light). Every pane is as light as the plain glass: a stained pane differs in colour only, so the
        glass of a wall has one brightness whichever way the wall faces (L5.1)."""
        K = OPEN_KIND
        stone = np.array([self.church[b].surround if b in self.church else self.styles[b].surround for b in bi]).reshape(-1, 3)
        head = O["head"][ti]
        pointed, circ, flat = head == 2, head == 3, head == 4
        hh = np.where(flat, 0.0, np.where(pointed, POINTED, 0.5) * W)            # a flat head: a lintel, no arch
        ts = H - hh                                                              # the springing line
        # how far inside the outline the pixel is (metres; negative outside it)
        d_head = np.where(pointed, W - np.maximum(np.hypot(s, t - ts), np.hypot(s - W, t - ts)),
                          W / 2 - np.hypot(s - W / 2, t - ts))
        r = np.hypot(s - W / 2, t - H / 2)
        d = np.where(circ, W / 2 - r, np.where(flat, np.minimum(np.minimum(s, W - s), H - t),
                                               np.where(t > ts, d_head, np.minimum(s, W - s))))
        tone = O["tone"][ti]
        # ---- the stone inside the frame, and each pane's place (two numbers)
        frame = (d < 0.12) | (~circ & (t < 0.1))
        bar = np.zeros(len(k), bool)                                             # stone bars: trim
        lead = np.abs(np.mod(t + 0.225, 0.45) - 0.225) < 0.022                   # lead lines: dark glass
        pa, pb = np.floor(t / 0.45), np.floor(s / np.maximum(W / 2, 1e-6))
        m = k == K["church"]
        lead |= m & (np.abs(s - W / 2) < 0.04)
        # traceried: the two lights' heads spring where the window's does; the top light touches them and the arch
        m = k == K["traceried"]
        Ws = W / 2
        sl = np.where(s < Ws, s, s - Ws)
        d_sub = np.where(pointed, Ws - np.maximum(np.hypot(sl, t - ts), np.hypot(sl - Ws, t - ts)), Ws / 2 - np.hypot(sl - Ws / 2, t - ts))
        in_sub = np.where(t > ts, d_sub > 0.05, np.abs(s - Ws) > 0.1)
        cy, rc = ts + np.where(pointed, 0.5, 1 / 3) * W, np.where(pointed, 0.16, 1 / 6) * W
        rr = np.hypot(s - Ws, t - cy)
        in_top = rr < rc - 0.04
        bar |= m & ~(in_sub | in_top)
        lead |= m & in_sub & (np.abs(sl - Ws / 2) < 0.022)
        pb = np.where(m, np.floor(s / np.maximum(W / 4, 1e-6)), pb)
        ang = np.arctan2(t - cy, s - Ws)
        pa = np.where(m & in_top, 900 + np.floor((ang + np.pi) / (np.pi / 2)), pa)
        lead &= ~(m & in_top)
        # rose and oculus: spokes from the hub to a ring, and between them from the ring to the frame
        m = np.isin(k, (K["rose"], K["oculus"]))
        rose = k == K["rose"]
        n = np.where(rose, np.where(W >= 3.4, 12, 8), 4)
        R = W / 2
        ang = np.arctan2(t - H / 2, s - W / 2) + np.pi
        step = 2 * np.pi / n
        outer = rose & (r > 0.58 * R)
        a2 = np.mod(ang + np.where(outer, step / 2, 0.0), step)
        spoke = r * np.sin(np.minimum(a2, step - a2)) < np.where(rose, 0.055, 0.05)
        ring = rose & (np.abs(r - 0.58 * R) < 0.06)
        hub = r < np.where(rose, 0.13 * R, 0.0)
        bar |= m & (spoke | ring | hub)
        pa = np.where(m, np.where(outer, 700, 800) + np.floor((ang + np.where(outer, step / 2, 0.0)) / step), pa)
        pb = np.where(m, 0, pb)
        lead &= ~m
        # ---- glass: plain or stained, every pane as light as the plain glass
        glass = B("glass_church")
        h = ihash(tone, pa, pb, 53)
        jewel = np.array([B(x) for x in STAINED])[(ihash(tone, pa, pb, 54) * len(STAINED)).astype(int).clip(0, len(STAINED) - 1)]
        stained = mix(glass, jewel, 0.85)
        stained = stained * ((glass @ LUMA) / np.maximum(stained @ LUMA, 1e-6))[:, None]
        c = np.where((h < 0.7)[:, None], stained, glass)
        c = np.where(lead[:, None], glass * 0.55, c)
        c = np.where((frame | bar)[:, None], stone * np.where(bar & ~frame, 0.96, 1.0)[:, None], c)
        cls = np.where(frame | bar, CLASS["trim"], CLASS["window"]).astype(np.int64)
        # ---- belfry: louvres
        wood = B("door_wood")
        m = k == K["belfry"]
        slat = np.mod(t, 0.34) < 0.12
        cb = np.where(slat[:, None], wood * 0.62, wood)
        mull = (W >= 1.2) & (np.abs(s - W / 2) < 0.07)
        fb = frame | mull
        c = np.where(m[:, None], np.where(fb[:, None], stone, cb), c)
        cls = np.where(m, np.where(fb, CLASS["trim"], CLASS["door"]), cls)
        # ---- doors: planks, straps
        plank = band(s, 0.3, 0.035) | (np.abs(s - W / 2) < 0.03)
        strap = (np.abs(t - 0.5) < 0.04) | (np.abs(t - 1.5) < 0.04)
        leaf = np.where((plank | strap)[:, None], wood * 0.72, wood)
        m = k == K["portal"]
        out = d < 0.09
        cd = np.where(out[:, None], stone * np.where(d < 0, 1.0, 0.9)[:, None], leaf)
        c = np.where(m[:, None], cd, c)
        cls = np.where(m, np.where(out, CLASS["trim"], CLASS["door"]), cls)
        # ---- the portal of the entrance front
        m = k == K["entrance"]
        o1 = d < 0.24                                                            # the outer order, and the wall round it
        o2 = (d >= 0.24) & (d < 0.5)                                             # the inner order
        line = (np.abs(d - 0.24) < 0.035) | (np.abs(d - 0.5) < 0.035) | ((d < 0) & (t > H - 0.1))
        tymp = (d >= 0.5) & (t > ts)
        lintel = (d >= 0.5) & (np.abs(t - ts) < 0.07)
        trim = B("trim")
        ce = np.where(o1[:, None], stone, np.where(o2[:, None], stone * 0.93, np.where(tymp[:, None], trim, leaf)))
        ce = np.where((line | lintel)[:, None], stone * 0.68, ce)
        st_ = o1 | o2 | tymp | line | lintel
        c = np.where(m[:, None], ce, c)
        cls = np.where(m, np.where(st_, CLASS["trim"], CLASS["door"]), cls)
        return c, cls

    # ------------------------------------------------------------------ structures and trees
    @staticmethod
    def stone_rgb(base, P, nrm, px, py, cls):
        """Ashlar: courses every 0.5 m, joints every 0.9 m (staggered) along the face; railings as bars. By the
        surface's own colour: a parapet in stone is masonry like the wall under it (only a railing is bars); steel
        (the Red Bridge) has no joints; a gravel bed is flecked, stone by stone."""
        rgb = base.copy()
        h = np.linalg.norm(nrm[:, :2], axis=1)
        vertical = h > 0.7
        d = np.where(h[:, None] > 1e-6, nrm[:, :2] / np.maximum(h, 1e-6)[:, None], 0)
        along = P[:, 0] * -d[:, 1] + P[:, 1] * d[:, 0]
        row = np.floor(P[:, 2] / 0.5)
        is_ = lambda key: np.abs(base - pal("structures", key)).sum(1) < 1.5                  # noqa: E731
        railing = ((cls == CLASS["parapet"]) & is_("railing")) | (cls == CLASS["lift"])
        steel = (base[:, 0] > 1.8 * base[:, 1]) & (base[:, 0] > 1.8 * base[:, 2])          # painted red, also in shade
        stone = vertical & ~railing & ~steel
        tone = 1 + (ihash(row, np.floor((along + (row % 2) * 0.45) / 0.9)) - 0.5) * 0.08 * GRAIN
        rgb[stone] *= tone[stone, None]
        joint = stone & (band(P[:, 2], 0.5, 0.06) | band(along + (row % 2) * 0.45, 0.9, 0.06))
        rgb[joint] *= 0.86
        bars = vertical & railing & band(along, 0.25, 0.06)
        rgb[bars] *= 0.72
        gravel = ~vertical & is_("ballast")
        fleck = 1 + (ihash(np.floor(P[:, 0] / GRAVEL_M), np.floor(P[:, 1] / GRAVEL_M)) - 0.5) * GRAVEL_TONE
        rgb[gravel] *= fleck[gravel, None]
        return rgb * gp(px, py, 0.02 * GRAIN, 17)[:, None]

    @staticmethod
    def crown_rgb(light, dark, P, nz, tree_id, shape_id, kind, px, py, shape_r=None, tuft_id=None, sky=None, tall=None):
        """A crown's colours (v1's trees: the owner, 23 Nov 2026), per pixel: `light` and `dark` the tree's two ends,
        P the world point, nz the shape's normal's upward part, kind the shape's (render.crown_lobes).
          - a leaf clump is the tree's light green, each clump (`shape_id`, the group of its tufts) its own tone,
            each tuft (`tuft_id`) a little its own, with a fine fleck of leaves;
          - a tuft is drawn in flat tones, as by hand (CROWN_TONES): light where it faces up, a mid green on its
            side, dark underneath; one that sees little sky (`sky`, from its place on the clump and the crown) is
            darker (CROWN_SKY);
          - the crown's core, seen between clumps, is its dark inside;
          - the underside of a clump sees no sky: it goes to the dark, across a ragged, leafy edge; less so on a
            small clump (`shape_r`, its radius: under 1.3 m the dark fades, to a third at 0.67 m), where a full
            dark band would stripe the tree.
          - `tall` (a shape's half-height over its radius): on a shape taller than wide the tones go by how far up
            the shape a point is, so a long hanging tuft (a willow's) is light down its upper part as a round one
            is, not dark all down its side.
        No light in it: the pattern follows "up" and the tree, never the sun or the view (the viewer's sun lights
        the clumps by their own normals, which is what moves)."""
        if tall is not None:
            t = np.maximum(tall, 1.0)                    # only shapes taller than wide: the others are as before
            nz = nz * t / np.sqrt(np.maximum(1 - nz ** 2 + (nz * t) ** 2, 1e-9))
        from v2.layers.render import CROWN_CORE_KIND, CROWN_WHOLE
        mix = (0.85 + 0.15 * ihash(tree_id, 31))[:, None]
        out = (dark * (1 - mix) + light * mix) * (1 + (ihash(shape_id, 33) - 0.5) * 0.22)[:, None]
        if tuft_id is not None:
            out *= (1 + (ihash(tuft_id, 34) - 0.5) * 0.1)[:, None]
        if sky is not None:
            k = (CROWN_SKY[0] * (1 - sky) ** CROWN_SKY[1])[:, None]
            out = out * (1 + CROWN_SKY[2] * (sky - 0.5))[:, None] * (1 - k) + dark * k * 0.5
        q = np.floor(P / 0.3)
        out *= (1 + (ihash(q[:, 0], q[:, 1], q[:, 2], tree_id) - 0.5) * 0.08)[:, None]
        core = kind == CROWN_CORE_KIND
        out[core] = out[core] * 0.1 + dark[core] * 0.9
        q = np.floor(P / 0.45)
        a = nz + (ihash(q[:, 0], q[:, 1], q[:, 2], tree_id + 5) - 0.5) * 0.5
        u = np.clip((0.38 - a) / 0.4, 0, 1)
        u = u * u * (3 - 2 * u) * np.where(kind == CROWN_WHOLE, 0.45, 0.88) * ~core
        if shape_r is not None:
            u = u * np.where(kind == CROWN_WHOLE, 1.0, np.clip((shape_r - 0.2) / 0.5, 0.3, 1.0))
        if tuft_id is not None:
            # a tuft in three flat tones, as drawn by hand: the top light, a band of mid green, the underside dark
            step = lambda x: np.clip(x, 0, 1) ** 2 * (3 - 2 * np.clip(x, 0, 1))
            tuft = (kind != CROWN_WHOLE) & ~core
            mid = step((CROWN_TONES[0] - a) / CROWN_TONES[2]) * tuft
            u = np.where(tuft, step((CROWN_TONES[1] - a) / CROWN_TONES[2]) * 0.92, u)
            out = out * (1 - mid * CROWN_TONES[3])[:, None] + dark * (mid * CROWN_TONES[3] * 0.4)[:, None]
        out = out * (1 - u)[:, None] + dark * (u * 0.5)[:, None]
        return out * gp(px, py, 0.04, 7)[:, None]
