"""Private OBJ input, specs/obj.md."""
import numpy as np
import shapely as sh
import pytest

from v2.data.scene.grid import Grid
from v2.data.scene.obj_input import roof_triangles, export


def test_courtyard_and_measured_peak():
    outline = sh.box(1, 1, 16, 16).difference(sh.box(7, 7, 10, 10))
    edges = {p: 9. for r in [outline.exterior, *outline.interiors] for p in r.coords}
    z = np.full((80, 80), 10.)
    z[14:18, 14:18] = 38.
    roof = np.array(list(roof_triangles(outline, Grid(z, 0, 0, .25), 0., edges)))
    tris = sh.polygons(roof[:, :, :2])
    assert sh.union_all(tris).equals(outline)
    assert sum(sh.area(tris)) == pytest.approx(outline.area)
    assert roof[:, :, 2].max() == 38.


def test_export_requires_private_root(tmp_path, monkeypatch):
    monkeypatch.setenv("ISOLUX_DATA", str(tmp_path))
    with pytest.raises(ValueError, match="isolated"):
        export(tmp_path)


def test_pilot_stays_outside_approved_release():
    from v2.build.obj_pilot import outline
    assert outline(6.12102, 49.62065)["name"] == "square"
    with pytest.raises(ValueError, match="approved"):
        outline(6.12984, 49.61096)


def test_canopy_requires_tree_and_irregular_surface():
    from v2.data.scene.obj_input import canopy
    poly = sh.box(2, 2, 14, 14)
    rgb = np.full((64, 64, 3), 78)
    rough = np.random.default_rng(42).normal(20, 2, (64, 64))
    trees = np.array([[8, 8]])
    assert canopy(poly, trees, rough, rgb, (0, 0))
    assert not canopy(poly, trees, np.full_like(rough, 20), rgb, (0, 0))
    assert not canopy(poly, trees + 20, rough, rgb, (0, 0))


def test_planar_roof_has_no_extra_edges():
    outline = sh.box(1, 1, 16, 16)
    edges = dict.fromkeys(outline.exterior.coords, 12.)
    roof = list(roof_triangles(outline, Grid(np.full((80, 80), 12.), 0, 0, .25), 0., edges))
    assert len(roof) == 2
