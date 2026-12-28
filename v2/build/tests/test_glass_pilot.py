"""Curtain wall audit, specs/fronts.md."""
import numpy as np

from v2.build.glass_pilot import pitch


def test_regular_mullions_require_colour_and_spacing():
    face = np.full((600, 360, 3), [143, 166, 178], dtype=np.uint8)
    assert pitch(face, 12) is None
    face[:, ::16] = [80, 90, 100]
    assert pitch(face, 12) == 16/12
    assert pitch(face[:, :, ::-1], 12) is None
    assert pitch(face[:100], 12) is None
    assert pitch(face.transpose(1, 0, 2), 12) is None
