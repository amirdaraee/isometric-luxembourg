"""Private model import (specs/obj.md), using only synthetic triangles."""

import numpy as np
import pytest
import shapely
from v2.bakeoff.obj import source, scene


def test_index_random_access_including_last_record(tmp_path):
    path = tmp_path / "model.obj"
    index = tmp_path / "idx"
    record = b"\nusemtl tex1\n# vertices\nv 6371000 0 0\nv 6371000 1 0\nv 6371000 1 1\n# texture\nvt 0 0\nvt 1 0\nvt 1 1\n# faces\nf 7/7/7 8/8/8 9/9/9\n"
    path.write_bytes(b"mtllib model.mtl" + record + record.replace(b"6371000 0 0", b"0 6371000 0"))
    source.index(path, index)
    assert list(source.parts(path, index, 0, 0, 30)) == [record]
    assert len(list(source.parts(path, index, 90, 0, 30))) == 1
    name, points, uv, faces = source.mesh(record)
    assert name == "tex1" and points.shape == (3, 3) and uv.shape == (3, 2)
    assert faces.tolist() == [[0, 1, 2]]
    with pytest.raises(ValueError):
        source.mesh(record.replace(b"8/8", b"8/7"))
    path.write_bytes(record)
    with pytest.raises(ValueError, match="Reindex"):
        list(source.parts(path, index, 0, 0, 30))


def test_roof_contour_preserves_courtyard_and_outward_normals():
    mask = np.ones((64, 64), bool)
    mask[16:48, 16:48] = False
    (block,) = scene.polygons(mask, [120, 140])
    assert len(block.interiors) == 1 and block.is_valid
    assert shapely.is_ccw(block.exterior) and not shapely.is_ccw(block.interiors[0])
    assert block.bounds == (120, 140, 136, 156)


def test_paint_bands_require_a_sustained_change_and_valid_coverage():
    from v2.bakeoff.obj.preview import bands

    im = np.full((32, 256, 3), 205, dtype="u1")
    assert bands(im) == []
    im[:, 128:] = [190, 100, 65]
    left, right = bands(im)
    assert left[0] == 0 and right[0] == 8 and left[1] != right[1]
    im[:, 120:136] = 0
    assert bands(im) == []
