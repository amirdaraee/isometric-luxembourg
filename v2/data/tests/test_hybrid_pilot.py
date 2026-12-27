"""Private hybrid input trials, specs/obj.md."""
import numpy as np

from v2.build.hybrid_compare import map_texture, use_paint


def test_photo_selection_preserves_bright_walls_and_rejects_blue_replacements():
    assert use_paint([81, 87, 99], [197, 177, 160])
    assert not use_paint([161, 167, 179], [229, 217, 210])
    assert not use_paint([81, 87, 99], [145, 150, 166])
    assert not use_paint([81, 87, 99], [110, 108, 106])


def test_texture_stays_in_its_own_wall_and_gable():
    wall = dict(base=[[10, 4, 6], [14, 4, 6]], normal=[0, -1], length=4, height=6,
                polygon=[[0, 0], [4, 0], [4, 4], [2, 6], [0, 4]])
    face = np.array([[10, 4, 6], [14, 4, 6], [12, 4, 12]], float)
    above = face.copy()
    above[2, 0] = 10
    ids, uv = map_texture(np.array([face, face + [0, .1, 0], above]), wall)
    assert ids.tolist() == [0]
    np.testing.assert_allclose(uv[0], [[0, 0], [1, 0], [.5, 1]])
