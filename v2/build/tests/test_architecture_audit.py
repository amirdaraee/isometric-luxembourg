"""Private post-render evidence gates, specs/away.md."""
import numpy as np

from v2.build.architecture_audit import assess, ground_shift
from v2.build.wall_audit import rhythm
from v2.layers.common import BUILDING_CLASSES


def test_registration_needs_ground_consensus():
    ground = np.linspace(2.56, 2.73, 300)
    assert abs(ground_shift(np.r_[ground, np.full(90, 14)]) - 2.65) < .02
    assert np.isnan(ground_shift(np.full(50, .1)))
    assert np.isnan(ground_shift(np.r_[ground, np.linspace(-2, -1, 200)]))


def test_vertical_grid_and_no_evidence():
    a = np.full((300, 240), 130.)
    assert rhythm(a, 1, .9, 3.8, 12) is None
    a[:, ::16] = 50
    assert abs(rhythm(a, 1, .9, 3.8, 12) - 16/12) < .04


def test_audit_cannot_promote_missing_data_or_conflicts():
    row = dict(openings=10, profile=None, priority="P2", note="")
    m = dict(seen=0, covered=0)
    assert assess(row, m, {}, None, BUILDING_CLASSES)[0] == "Limited evidence"
    m.update(samples=100, roof_diff=.77, seen=20, covered=5)
    result = assess(row, m, {}, None, BUILDING_CLASSES)
    assert result[0] == "Conflict" and len(result[1]) == 2
    m.update(roof_diff=.1, covered=18)
    pix = [1,6000,3000,3000]+[0]*18
    assert assess(row, m, {"measured":1}, pix, BUILDING_CLASSES)[0] == "No conflict found"
    assert assess(dict(row, priority="P1"), m, {"measured":1}, pix, BUILDING_CLASSES)[0] == "Limited evidence"


def test_repeated_wall_ids_require_one_matching_segment():
    from v2.build.wall_match import matches
    source = dict(building="a", wall="same", L=30.032, H=73.333, ppm=12)
    wall = dict(building="a", wall="same", length=30.032, height=73.328)
    readings = [(source, "photo")]
    assert list(matches(readings, [dict(wall, length=44.281), wall])) == [(wall, "photo")]
    assert not list(matches(readings, [wall, dict(wall, party=True)]))
    assert not list(matches(readings * 2, [wall]))
    assert not list(matches(readings, [dict(wall, height=30)]))
