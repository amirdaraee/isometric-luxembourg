"""An airport's halls (v2/docs/specs/extras.md rule 15)."""
from collections import Counter
from types import SimpleNamespace

import numpy as np
import shapely

from v2.three.extras import halls
from v2.three.extras.shapes import Shapes

RING = [[0, 0, 0], [60, 0, 0], [60, 0, 12], [0, 0, 12], [0, 0, 0]]


def job():
    c = np.array([[0, 0], [60, 0], [60, 40], [0, 40], [0, 0]], float)
    walls = [{"ring": [[*a, 0], [*b, 0], [*b, 12], [*a, 12], [*a, 0]]} for a, b in zip(c[:-1], c[1:])]
    b = {"centre": [30, 20], "ground_z": 0.0, "walls": walls, "footprint": [[c.tolist()]], "height": 12}
    return SimpleNamespace(shapes=Shapes(), far=Shapes(), buildings=[b], ground=SimpleNamespace(at=lambda p: np.zeros(len(np.atleast_2d(p)))), at=[], docks=[])


ROOF = np.array([[[0, 0, 12], [60, 0, 12], [60, 40, 12]], [[0, 0, 12], [60, 40, 12], [0, 40, 12]]], float)


def test_a_wall_looks_outwards():
    S = Shapes()
    u, n, s0, s1, *_ = halls.upright(S, RING, (1, 2, 3))
    V = np.concatenate(S.V)
    N = np.cross(V[:, 1] - V[:, 0], V[:, 2] - V[:, 0])
    assert np.allclose(n, [0, -1]) and abs(s1 - s0 - 60) < 1e-9
    assert (N[:, 1] < 0).all() and abs(np.linalg.norm(N, axis=1).sum() / 2 - 720) < 1e-6


def test_doors_look_on_the_apron_and_docks_on_the_yard():
    J, said = job(), Counter()
    halls.hall(J, J.buildings[0], ROOF, shapely.box(0, -60, 60, -10), shapely.box(0, 55, 60, 60), False, "Luxair Hangar", said)
    assert said["hangar doors"] >= 6 and said["docks"] >= 8 and said["signs"] == 1


def test_a_cargo_centre_has_docks_on_both():
    J, said = job(), Counter()
    halls.hall(J, J.buildings[0], ROOF, shapely.box(0, -60, 60, -10), shapely.box(0, 55, 60, 60), True, "", said)
    assert said["hangar doors"] == 0 and said["docks"] >= 16


def heavy(J):
    c = np.array([[0, 0], [150, 0], [150, 40], [0, 40], [0, 0]], float)
    up = lambda a, b: {"ring": [[*a, 0], [*b, 0], [*b, 36], [*a, 36], [*a, 0]]}                # noqa: E731
    return {**J.buildings[0], "centre": [75, 20], "height": 40, "walls": [up(a, b) for a, b in zip(np.roll(c[:-1], 1, 0), c[:-1])] + [up([0, 15], [150, 15])]}


def test_a_heavy_hangar_has_two_great_doors_in_its_foremost_wall_only():
    J, said = job(), Counter()
    b = heavy(J)
    assert halls.great_front(b, 0.0, shapely.box(0, -60, 150, -5)) is b["walls"][1]
    halls.hall(J, b, ROOF, shapely.box(0, -60, 150, -5), shapely.Polygon(), False, "Cargolux", said)
    assert said["great doors"] == 2 and said["hangar doors"] == 0


def test_a_hall_newer_than_the_model_stands_on_its_outline():
    J, g = job(), shapely.box(0, 0, 60, 40)
    b, roof = halls.block(J, g, 18.0)
    N = np.cross(roof[:, 1] - roof[:, 0], roof[:, 2] - roof[:, 0])
    assert len(b["walls"]) == 4 and (N[:, 2] > 0).all() and abs(N[:, 2].sum() / 2 - 2400) < 1e-6
    for w in b["walls"]:
        _, n, *_ = halls.upright(Shapes(), w["ring"], (1, 2, 3))
        assert n @ (np.mean(np.asarray(w["ring"])[:, :2], 0) - [30, 20]) > 0                   # (they look outwards)
