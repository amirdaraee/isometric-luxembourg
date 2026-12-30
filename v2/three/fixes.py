"""The city's corrected buildings in the round (spec: v2/docs/specs/three-viewer.md rule 13).

The corrections were made for the front view (v2/build/architecture_pilot.py: five buildings of Kirchberg by their
materials; v2/build/skyline.py: walls measured one by one). Both colour a surface by its place in the world, inside the
drawing code's own _shade_buildings_a, which is what the export asks at every texel: they hold for every side they
name. A piece keeps the measured walls of its buildings in corrections.json; a scene without the file is drawn as it is."""
from __future__ import annotations

import json
from types import SimpleNamespace

import numpy as np

from v2.build import architecture_pilot as pilot
from v2.build import skyline
from v2.three.world import Whole

FILE = "corrections.json"


class Corrected(skyline.Skyline, Whole):
    """Whole, with the corrections laid over the drawing code's colours."""
    segments: dict = {}
    targets: list = []


def renderer(scene, **osm):
    """The export's renderer for a scene, corrected where it has corrections."""
    f = scene.folder / FILE
    if not f.exists():
        return Whole(scene, **osm)
    doc = json.loads(f.read_text())
    R = pilot.pilot_renderer(scene, lambda s, art, omit: Corrected(s, art=art, omit=omit, **osm))
    walls = {tuple(w["key"]): w["profile"] for w in doc["walls"]}
    return skyline.configure(R, walls, resolve=set(doc["resolve"])) if walls else R


class Casting:
    """A corrected renderer as the shadow height map wants it: with the buildings as they were before the corrections.
    The map holds one height a place, solid to the ground: a colonnade under a roof that stands out would be in its
    own roof's shadow at any hour."""

    def __init__(self, R):
        self._R, self.building_shell = R, Whole(R.scene).building_shell

    def __getattr__(self, k):
        return getattr(self._R, k)


def casting(R):
    return Casting(R) if isinstance(R, Corrected) else R


def night(R):
    """The windows that can be lit (layers/data.py night_data), with the corrected walls' panes in place of their old ones."""
    from v2.layers.data import NIGHT_DARK, night_data
    if not isinstance(R, Corrected):
        return night_data(R)[0]
    rows = pilot.pilot_night(R) if R.profiles else night_data(R)[0]
    if not R.segments:
        return rows
    sc = R.scene
    of = lambda walls: night_data(SimpleNamespace(scene=SimpleNamespace(buildings=sc.buildings, facades={"walls": walls})))[0]   # noqa: E731
    rings = {(b["id"], f["id"]): f["ring"] for b in sc.buildings for f in b["walls"]}
    shops = {w["building"] for w in sc.facades["walls"] if w["shopfronts"]}
    old, new = [], []
    for w, spec in R.segments.values():
        old.append(dict(w, doors=[], shopfronts=[]))
        v = pilot.oriented_glazing(w, rings.get((w["building"], w["wall"])))
        new.append(dict(v, windows=list(skyline.panes(v, spec)), doors=[], shopfronts=[]))
    gone = {r[:7].tobytes() for r in of(old)}
    rows = rows.copy()
    rows[[r[:7].tobytes() in gone and r[7] in (0, 4) for r in rows], 7] = NIGHT_DARK
    add = of(new)
    add[np.isin(add[:, 6], [i for i, b in enumerate(sc.buildings) if b["id"] in shops]), 7] = 4
    return np.concatenate([rows, add])
