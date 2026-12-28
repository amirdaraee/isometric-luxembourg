"""Private material comparison (specs/layer-05-buildings.md)."""
import json

import numpy as np

from v2.build.architecture_pilot import treatment
from v2.config import REPO
from v2.layers.common import CLASS


def test_materials_are_independent_of_tile_order():
    specs = json.loads((REPO/"v2/data/structures/architecture_pilot.json").read_text())
    assert set(specs["buildings"].values()) == set(specs["profiles"])
    u = np.array([.5, .5, 0, 0, .8])
    z = np.array([2., 32., 30., 10., 50.])
    xy = np.column_stack((u, z))
    v = np.array([True, True, True, False, False])
    for key, spec in specs["profiles"].items():
        def sample(s):
            rgb = np.zeros((5, 3))
            kind = np.full(5, CLASS["roof"])
            treatment(rgb, kind, u[s], z[s], xy[s], v[s], spec)
            return rgb, kind
        rgb, kind = sample(slice(None))
        other, mat = sample(slice(None, None, -1))
        assert np.allclose(rgb, other[::-1]) and np.array_equal(kind, mat[::-1])
        assert (kind[~v] == CLASS["roof"]).all()
        if key == "conference":
            assert kind[0] == CLASS["building"] and kind[1] == CLASS["window"]
            assert not np.array_equal(rgb[3], rgb[4])


def test_colonnade_has_individual_pillars():
    from v2.build.architecture_pilot import columns
    spec = json.loads((REPO/"v2/data/structures/architecture_pilot.json").read_text())["profiles"]["concert"]
    ring = [(0, 0), (0, 80), (60, 80), (60, 0), (0, 0)]
    walls = [{"ring": [[*a, 0], [*b, 0], [*b, 22], [*a, 22]]} for a,b in zip(ring, ring[1:])]
    v, t = columns({"walls":walls, "ground_z":0}, spec)
    assert len(v) == 823*20 and len(t) == 823*28
    assert (t//20 == (t[:, :1]//20)).all()
    assert np.allclose(np.linalg.norm(v[::20]-v[5::20], axis=1), .323)
