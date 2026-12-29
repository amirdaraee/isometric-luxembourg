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


def test_roof_light_is_closed_and_finite():
    from v2.build.architecture_pilot import columns, canopy
    ring = [(-40,-60), (40,-60), (40,60), (-40,60), (-40,-60)]
    walls = [{"ring": [[*a,0], [*b,0], [*b,22], [*a,22]]} for a,b in zip(ring, ring[1:])]
    b = dict(walls=walls, ground_z=0, ridge_z=26, centre=[0,0])
    posts, _ = columns(b, {"diameter":.323,"rows":[65,65,66]})
    v, t = canopy(b, posts)
    assert np.isfinite(v).all() and t.min() == 0 and t.max() == len(v)-1
    assert (t == len(v)-1).sum() == 360
    a, b, c = v[t].transpose(1,0,2)
    assert np.all(np.linalg.norm(np.cross(b-a,c-a),axis=1)>1e-8)


def test_panes_clear_frames_entrances_and_party_walls():
    from v2.build.architecture_pilot import glazing_rectangles, retain_entrances
    from shapely.geometry import box
    wall = dict(base=[[0, 0, 100], [8, 0, 100]], normal=[0, -1], length=8,
                outline=[[0, 0], [8, 0], [8, 10], [0, 10]], doors=[[2, 0, 4, 3]], shopfronts=[],
                drawn=[{"kind": k} for k in ("window", "door", "band", "shop", "gate")])
    retain_entrances(wall)
    assert [r["kind"] for r in wall["drawn"]] == ["door", "shop", "gate"]
    building = dict(centre=[4, 0], ground_z=100)
    spec = dict(style="curtain", pitch=2, floor=5, frame=[80, 90, 100], glass=[130, 140, 180])
    panes = glazing_rectangles(wall, building, spec)
    assert panes and not any(box(*r).intersects(box(2, 0, 4, 3)) for r in panes)
    for x, y, X, Y in panes:
        u = 4 - np.array([x, X, x, X])
        z = np.array([y, y, Y, Y])
        kind = np.zeros(4)
        treatment(np.zeros((4, 3)), kind, u, z, np.zeros((4, 2)), np.ones(4, bool), spec)
        assert np.all(kind == CLASS["window"])
    assert glazing_rectangles(dict(wall, party=True), building, spec) == []


def test_night_preview_keeps_unrelated_seeds_and_doors():
    from types import SimpleNamespace
    from v2.build.architecture_pilot import pilot_night
    from v2.layers.data import NIGHT_DARK, night_data, axes
    n = -axes()[1]
    u = np.array([n[1], -n[0]])
    walls = [dict(base=[[0, 0, 100], [*list(u*8), 100]], normal=n, length=8,
                  outline=[[0, 0], [8, 0], [8, 10], [0, 10]], doors=[[2, 0, 4, 3]], shopfronts=[],
                  building=k, windows=[[0, 4, 2, 6]]) for k in ("target", "ordinary")]
    scene = SimpleNamespace(buildings=[dict(id=k, centre=[0, 0], ground_z=100) for k in ("target", "ordinary")],
                            facades={"walls": walls})
    r = SimpleNamespace(scene=scene, profiles={0: dict(style="curtain", pitch=2, floor=5)})
    original, _ = night_data(r)
    result = pilot_night(r)
    assert len(result) > len(original) == 4
    assert result[0, 7] == NIGHT_DARK
    assert np.array_equal(result[1:4], original[1:])
    assert np.all(result[4:, 6:] == 0)
    walls[0]["shopfronts"] = [[4, 0, 6, 3]]
    commercial = pilot_night(r)
    assert commercial[2, 7] == 6
    assert len(commercial) > 5 and np.all(commercial[5:, 7] == 4)


def test_cropped_openings_keep_the_city_tint_when_an_earlier_window_goes():
    from types import SimpleNamespace
    import pytest
    from v2.build.opening_order import city_order, opening_indices, restore
    source = [dict(wall=str(i), building=str(i), drawn=[{}, {}, {}]) for i in range(3)]
    order = list(city_order(None, source, {"1", "2"}))
    assert order == [("1", 3, 0), ("2", 6, 0)]
    saved = opening_indices(source[1:])
    source[1]["drawn"].pop(0)
    tones = np.array([0, 0, 1, 2, 3, 4])
    r = SimpleNamespace(art_a=SimpleNamespace(walls=source[1:]), building_meshes=[None, dict(tone=tones)])
    restore(r, order, saved)
    assert tones.tolist() == [4, 4, 5, 6, 7, 8]
    with pytest.raises(ValueError, match="order"):
        restore(r, order[::-1], saved)
    source[1]["drawn"].append({})
    with pytest.raises(ValueError, match="new opening"):
        restore(r, order, saved)


def test_upper_glass_uses_source_winding_inside_a_wide_podium():
    from v2.build.architecture_pilot import oriented_glazing
    wall = dict(normal=[-1, 0])
    ring = [[5, 0, 25], [5, 8, 25], [5, 8, 80], [5, 0, 80], [5, 0, 25]]
    assert oriented_glazing(wall, ring)["normal"] == [1, 0]
    assert oriented_glazing(wall, ring[::-1]) is wall
    assert oriented_glazing(wall, None) is wall
    assert oriented_glazing(wall, ring[:2]) is wall
    assert wall["normal"] == [-1, 0]
