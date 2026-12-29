"""Private OBJ pattern checks, specs/away.md."""
import numpy as np

from v2.build.landmark_grid import measure


def test_repeated_bands_and_grid_are_distinct():
    y, x = np.indices((640, 480))
    def photo(mask):
        return np.repeat(np.where(mask, 155, 40).astype("u1")[:, :, None], 3, 2)
    bands = measure(photo(y % 46 < 24))
    assert bands["pattern"] == "horizontal bands"
    assert bands["rows"]["period"] == 46/16
    grid = measure(photo((y % 58 < 12) | (x % 43 < 9)))
    assert grid["pattern"] == "framed grid"
    assert grid["columns"]["period"] == round(43/16, 3)


def test_absent_or_incomplete_images_remain_uncertain():
    rgb = np.zeros((600, 400, 3), "u1")
    rgb[::3] = 180
    assert measure(rgb)["pattern"] == "uncertain"
    rgb[:] = 90
    assert measure(rgb)["pattern"] == "uncertain"


def test_frame_preserves_podium_and_interrupts_only_vertical_bars():
    from v2.build.framed_trial import frame
    from v2.layers.common import CLASS
    spec = dict(pitch=2.7, floor=3.625, start=0, offset=0, low=18, high=68,
                breaks=[[10, 20, 35, 45]])
    u = np.array([0, 0, 13.5, 13.5, 0])
    z = np.array([1., 38., 38., 36.25, 70.])
    c, k = np.zeros((5, 3)), np.zeros(5, int)
    frame(c, k, u, z, spec)
    assert k.tolist() == [0, CLASS["trim"], CLASS["window"], CLASS["trim"], 0]
    assert not c[[0, 4]].any()
