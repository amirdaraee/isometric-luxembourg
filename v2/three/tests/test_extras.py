"""Extras (spec: v2/docs/specs/extras.md): shapes, open roofs, platforms."""
import numpy as np
import shapely
from shapely.geometry import LineString, box

from v2.layers.common import CLASS
from v2.three.bake import VERTEX
from v2.three.extras import open_roofs
from v2.three.extras.shapes import Shapes


class Level:
    def at(self, p):
        return np.full(np.size(p) // 2, 100.0)


def house(x0, y0, x1, y1, h):
    q = [(x0, y0), (x1, y0), (x1, y1), (x0, y1)]
    walls = [{"ring": [[*a, 100], [*b, 100], [*b, 100 + h], [*a, 100 + h], [*a, 100]]} for a, b in zip(q, q[1:] + q[:1])]
    return {"footprint": [[[*q, q[0]]]], "walls": walls}


def test_a_prism_is_closed_and_looks_outward():
    S = Shapes()
    S.prism(box(0, 0, 4, 2).difference(box(1, 0.5, 2, 1.5)), 0, 3, (1, 2, 3), bottom=True)
    V = np.concatenate(S.V)
    assert abs(np.einsum("ij,ij->i", V[:, 0], np.cross(V[:, 1], V[:, 2])).sum() / 6 - 21) < 1e-6          # its volume, by its faces


def test_walls_go_only_where_the_inner_side_is_a_platform():
    B = [house(0, 0, 60, 8, 5), house(100, 0, 160, 8, 5), house(200, 0, 260, 8, 14)]
    O = open_roofs.OpenRoofs(B, Level(), [box(-5, 1, 65, 7), box(195, 1, 265, 7)], [])
    assert set(O.walls) == {0} and len(O.walls[0]) == 4                      # (the second has no platform, the third stands high over one)
    t = np.zeros((2, 3), VERTEX)
    t["pos"][0], t["pos"][1] = [[1, 0, 100], [2, 0, 100], [2, 0, 104]], [[1, 1, 105], [2, 1, 105], [2, 2, 105]]
    t["nrm"][0, :, 1], t["nrm"][1, :, 2] = -32767, 32767
    t["meta"][0, :, 2], t["meta"][1, :, 2] = CLASS["window"], CLASS["roof"]
    assert O.drop(t, np.zeros(3)).tolist() == [True, False]
    t["ext"][:, :, 0] = 1
    assert not O.drop(t, np.zeros(3)).any()


def test_the_rim_follows_the_roof_not_the_wall():
    roof = np.array([[[0, 0, 105], [10, 0, 105], [10, 8, 105]], [[0, 0, 105], [10, 8, 105], [0, 8, 105]]], float)
    P = open_roofs.rim(roof, {"a": np.array([0.0, 0]), "b": np.array([10.0, 0]), "n": np.array([0.0, -1])})
    assert len(P) == 2 and P[..., 2].min() > 104.4 and np.allclose(P[..., 1], 0)


def test_columns_reach_the_roof_and_a_platform_clears_the_ground():
    S = Shapes()
    top = open_roofs.platform(S, box(0, 0, 60, 6), Level())
    assert np.allclose(top([[5, 3], [55, 3]]), 100.55)
    roof = np.array([[[0, 0, 105], [60, 0, 105], [60, 6, 105]], [[0, 0, 105], [60, 6, 105], [0, 6, 105]]], float)
    S = Shapes()
    n = open_roofs.columns(S, box(0, 0, 60, 6), open_roofs.Heights(roof), top)
    z = np.concatenate(S.V)[..., 2]
    assert n == 7 and z.min() < 100.55 and z.max() < 105
    open_roofs.stairs(S, LineString([(10, 3), (16, 3)]), None, top)
    assert np.isfinite(np.concatenate(S.V)).all() and shapely.__version__
