"""Planes parked on an apron (v2/docs/specs/extras.md rule 16)."""
from types import SimpleNamespace

import numpy as np
import shapely
from shapely.geometry import LineString

from v2.three.extras import stands as A
from v2.three.extras.shapes import Shapes


def job(lines, docks=(), built=(), bridges=()):
    found = {"parking_position": [(0, {"aeroway": "parking_position", "ref": str(i)}, LineString(l)) for i, l in enumerate(lines)],
             "jet_bridge": [(0, {"aeroway": "jet_bridge"}, LineString(b)) for b in bridges]}
    every = [x for v in found.values() for x in v]
    return SimpleNamespace(shapes=Shapes(), far=Shapes(), docks=list(docks), said={}, outline=shapely.box(-2000, -2000, 2000, 2000), footprints=lambda: list(built),
                           osm=SimpleNamespace(where=lambda f: [x for x in every if f(x[1])]), ground=SimpleNamespace(at=lambda p: np.zeros(len(np.atleast_2d(p)))))


def test_every_model_stands_on_its_wheels():
    for kind in ["biz", *A.planes.KINDS]:
        V, col, outline, L = A.model(kind)
        high, _ = A.GEAR[kind.split("_")[1] if "_" in kind else kind]
        assert 0.25 < high + V[..., 2].min() < 2.2, kind                                # nothing of it but its wheels touches the ground
        assert outline.geom_type == "Polygon" and len(col) == len(V)


def test_no_two_touch():
    J = job([[(x, 0), (x, 40)] for x in range(0, 900, 24)])                              # stands too near to one another for all to be taken
    A.apron_life(J)
    assert J.said["apron_life"]["planes"] > 5
    t = shapely.STRtree(J.full)
    a, b = t.query(J.full, "intersects")
    assert all(J.full[i].intersection(J.full[j]).area < 1e-6 for i, j in zip(a, b) if i != j)


def test_none_stands_in_a_building():
    wall = shapely.box(-500, 20, 900, 60)
    J = job([[(x, 0), (x, 40)] for x in range(0, 900, 60)], built=[wall])
    A.apron_life(J)
    assert J.said["apron_life"]["planes"] == 0


def test_lorries_back_up_to_their_docks():
    docks = [(np.array([x, 0.0]), np.array([1.0, 0]), np.array([0, -1.0]), 0.0, False, True) for x in range(0, 200, 5)]
    J = job([], docks)
    A.apron_life(J)
    assert J.said["apron_life"]["lorries"] > 12 and all(g.bounds[3] < 0 for g in J.full)
