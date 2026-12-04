"""The camera's heading (camera.py): heading 0 is v1's camera to the last bit; each heading is a quarter turn; the
screen frame's inverse is exact; each heading's frame holds the commune."""
import math

import numpy as np
import pytest

from v2.config import camera as C

R = 1 / math.sqrt(2)


def test_heading_0_is_the_camera_as_it_was():
    le, ln = np.random.default_rng(1).uniform(-9000, 9000, (2, 1000))
    u, f = C.to_uf(le, ln, 0)
    assert np.array_equal(u, (le + ln) * R) and np.array_equal(f, (ln - le) * R)
    a, b = C.from_uf(u, f, 0)
    assert np.array_equal(a, (u - f) * R) and np.array_equal(b, (u + f) * R)
    assert C.frame(0) == C.camera()["frame"]


@pytest.mark.parametrize("h", C.HEADINGS)
def test_each_heading_is_a_quarter_turn_more_and_its_inverse_exact(h):
    le, ln = np.random.default_rng(h).uniform(-9000, 9000, (2, 500))
    u, f = C.to_uf(le, ln, h)
    a, b = C.from_uf(u, f, h)
    assert np.allclose(a, le, atol=1e-9) and np.allclose(b, ln, atol=1e-9)
    r, fw = C.axes(h)
    r0, f0 = C.axes(0)
    t = h * math.pi / 2
    rot = np.array([[math.cos(t), -math.sin(t)], [math.sin(t), math.cos(t)]])
    assert np.allclose(r, rot @ r0) and np.allclose(fw, rot @ f0)
    assert abs(r @ fw) < 1e-12                             # right is across the view


@pytest.mark.parametrize("h", (1, 2, 3))
def test_each_headings_frame_holds_the_commune(h):
    from v2.data.geo import area_polygon
    fr = C.frame(h)
    oe, on = C.camera()["origin_en"]
    e0, n0, e1, n1 = area_polygon("commune").bounds
    E, N = np.array([e0, e1, e0, e1]) - oe, np.array([n0, n0, n1, n1]) - on
    u, f = C.to_uf(E, N, h)
    for z in (150.0, 480.0):
        sy = f * 0.5 + z * math.sqrt(3) / 2
        px, py = (u - fr["sx0"]) / C.camera()["mpp"], (fr["sy1"] - sy) / C.camera()["mpp"]
        assert (px >= 0).all() and (py >= 0).all() and (px < fr["width_px"]).all() and (py < fr["height_px"]).all()


def test_a_headings_build_points_to_itself(tmp_path, monkeypatch):
    """Building another heading does not move the map that is served: its stages' pointer is current_h<h>.json."""
    from v2.build.graph import Graph
    dest = tmp_path / "release" / "abc"
    dest.mkdir(parents=True)
    monkeypatch.setenv("V2_HEADING", "2")
    Graph._point(dest, "k2", "ok")
    monkeypatch.setenv("V2_HEADING", "0")
    Graph._point(dest, "k0", "ok")
    names = sorted(p.name for p in (tmp_path / "release").glob("current*.json"))
    assert names == ["current.json", "current_h2.json"]
