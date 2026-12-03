"""A leafless tree (v2/layers/bare.py): it fills its crown's size and no more, stands on its foot, and is the same
tree every time."""
import numpy as np

from v2.layers.bare import foot, limbs


def test_a_bare_tree_fills_its_size_and_is_the_same_tree_each_time():
    V, T = limbs(100.0, 200.0, 300.0, 14.0, 5.0, 4.0, 0.4, key=12345)
    assert 150 < len(T) <= 400 and T.max() < len(V), "a trunk, a leader, four or five boughs and their branches: few and stout"
    assert abs(V[:, 2].min() - 300.0) < 0.3 and V[:, 2].max() <= 300.0 + 14.0 + 0.3, "from the ground to its height"
    out = np.hypot(V[:, 0] - 100.0, V[:, 1] - 200.0)
    assert 2.0 < out.max() <= 4.0 * 1.25, f"its boughs reach to its crown's radius ({out.max():.1f} m of 4)"
    # nothing leaves the trunk under the crown's foot
    low = V[(V[:, 2] < 300.0 + 4.5)]
    assert np.hypot(low[:, 0] - 100.0, low[:, 1] - 200.0).max() < 0.6
    # no limb is thinner than the least a limb is drawn (its bark shows between its outlines): every limb's far end
    # is a square of that side or more
    from v2.layers.bare import MIN_W, TRUNK
    ends = V.reshape(-1, 8, 3)[:, 4:]
    side = np.linalg.norm(ends[:, 1] - ends[:, 0], axis=1)
    assert side.min() >= MIN_W - 1e-9 and MIN_W >= 0.2 and TRUNK >= 1.2
    V2, T2 = limbs(100.0, 200.0, 300.0, 14.0, 5.0, 4.0, 0.4, key=12345)
    assert np.array_equal(V, V2) and np.array_equal(T, T2)
    V3, _ = limbs(100.0, 200.0, 300.0, 14.0, 5.0, 4.0, 0.4, key=54321)
    assert V3.shape != V.shape or not np.allclose(V, V3), "another tree is another tree"


def test_a_small_tree_has_no_more_limbs_and_a_column_keeps_narrow():
    big, _ = limbs(0, 0, 0, 16.0, 5.0, 5.0, 0.5, key=7)
    small, _ = limbs(0, 0, 0, 4.0, 1.5, 1.2, 0.2, key=7)
    assert len(small) <= len(big)
    assert np.hypot(small[:, 0], small[:, 1]).max() < 0.5 * np.hypot(big[:, 0], big[:, 1]).max()
    wide, _ = limbs(0, 0, 0, 16.0, 4.0, 3.0, 0.4, key=9, steep=0.0)
    narrow, _ = limbs(0, 0, 0, 16.0, 4.0, 3.0, 0.4, key=9, steep=1.0)
    assert np.hypot(narrow[:, 0], narrow[:, 1]).max() < np.hypot(wide[:, 0], wide[:, 1]).max()


def test_the_foot_spreads_and_its_earth_follows_the_ground():
    slope = lambda e, n: 300.0 + 0.2 * (np.asarray(e) - 10.0)      # noqa: E731
    (fv, ft), (ev, et) = foot(10.0, 20.0, 300.0, 0.4, slope)
    assert abs(np.ptp(fv[:4, 0]) - 0.84) < 1e-6 and fv[:, 2].min() < 300.0, "2.1 trunks wide, from under the ground"
    assert len(et) == 8
    rim = ev[1:]
    assert np.allclose(rim[:, 2], slope(rim[:, 0], rim[:, 1]) + 0.04), "the earth's edge lies on the ground"
