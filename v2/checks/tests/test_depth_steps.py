"""Surface continuity at a tile edge (specs/layer-08-buffers.md)."""
import numpy as np
from v2.checks.g1_checks import depth_steps


def test_depth_step_at_border_is_counted_from_both_sides():
    ids = np.ones((1, 4), dtype=int)
    assert depth_steps(np.array([[0, 0, 1, 1]]), ids) == (2, 2)
    assert depth_steps(np.array([[0, 0, 1, 2]]), ids) == (1, 2)
    assert depth_steps(np.array([[2, 1, 0, 0]]), ids) == (1, 2)
    assert depth_steps(np.array([[1, 1, 1.09, 1.18]]), np.array([[25, 12, 12, 12]])) == (0, 1)
    assert depth_steps(np.array([[1, 1, np.inf, np.inf]]), ids) == (0, 0)


def test_tile_chunks_include_cross_chunk_edges():
    from v2.checks.g1_checks import seams_of
    names = {f"{i}_1": i for i in range(3)}
    valid = np.ones((512, 512), bool)
    def get(name):
        return np.full((512, 512, 3), names[name] * 100, dtype=np.uint8), valid
    limits = {"seam_de_max": 3, "seam_run": 3}
    ref = seams_of(get, names, limits)
    parts = [seams_of(get, names, limits, batch=[n]) for n in names]
    assert ref[0] > 0
    assert tuple(map(sum, zip(*(p[:2] for p in parts)))) == ref[:2]
