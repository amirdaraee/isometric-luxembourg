"""The merged set's tile (stages._merged_tile): per pixel what the viewer's G-pass leaves when it draws the layers
themselves (v2/web/src/gl/shaders.ts GROUND_FS, LAYER_FS), on small made-up layers."""
import numpy as np

from v2.layers.common import COLOUR_LAYERS, TILE, depth_ref, oct_decode, pal, read_tile, write_tile
from v2.layers.stages import FAR_K, _merged_tile

NAME, Z = "3_5", 0
LAYER = {L: i + 1 for i, L in enumerate(COLOUR_LAYERS)}


def _layers(tmp_path, tiles):
    """Write the layers' tiles ({layer: {"cm": depth in cm over the row's reference, inf = empty, "rgb", "oct",
    "k"}}), merge them, and return the merged tile with its depth in the same cm."""
    ref = depth_ref(NAME, Z)[:, None]
    src, dmins = {}, {L: None for L in COLOUR_LAYERS}
    for L, t in tiles.items():
        src[L] = str(tmp_path / L)
        full = lambda v, dt, tail=(): np.broadcast_to(np.asarray(v, dt), (TILE, TILE) + tail).copy()  # noqa: E731
        dmins[L] = write_tile(tmp_path / L / str(Z), NAME, rgb=full(t["rgb"], np.uint8, (3,)), depth=ref + full(t["cm"], float) / 100,
                              oct=full(t["oct"], np.uint8, (2,)), k=full(t.get("k", 0), np.uint8), z=Z, q=101)
    for L in COLOUR_LAYERS:
        src.setdefault(L, str(tmp_path / L))
    dm = _merged_tile((src, dmins, str(tmp_path / "far"), Z, NAME))
    if dm is None:
        return None
    m = read_tile(tmp_path / "far" / str(Z), NAME, dm, z=Z)
    m["cm"] = np.round((m["depth"] - ref) * 100)
    return m


def test_the_nearest_surface_wins_and_a_tie_goes_to_the_later_layer(tmp_path):
    cm = np.full((TILE, TILE), 500.0)
    cm[:, :100] = 300                       # the building is nearer on the left
    cm[:, 200:] = np.inf                    # and absent on the right
    cm[:, 100:150] = 400                    # level with the street: the later layer wins
    m = _layers(tmp_path, {
        "ground": dict(cm=600, rgb=(10, 20, 30), oct=(128, 128), k=7),
        "transport": dict(cm=400, rgb=(90, 90, 90), oct=(128, 128), k=4),
        "buildings": dict(cm=cm, rgb=(200, 150, 100), oct=(40, 60), k=23)})
    for cols, layer, k, rgb, d in [(slice(0, 150), "buildings", 23, (200, 150, 100), None), (slice(150, None), "transport", 4, (90, 90, 90), 400)]:
        assert (m["k"][:, cols] == LAYER[layer] * FAR_K + k).all()            # the layer's own class, 23 too
        assert (m["rgb"][:, cols] == rgb).all()
        if d:
            assert (m["cm"][:, cols] == d).all()
    assert (m["cm"][:, :100] == 300).all() and (m["cm"][:, 100:150] == 400).all()
    assert (m["oct"][:, :150] == (40, 60)).all()                              # the normal as the layer's tile holds it


def test_normals_come_through_as_stored(tmp_path):
    rng = np.random.default_rng(1)
    o = rng.integers(0, 256, (TILE, TILE, 2), dtype=np.uint8)
    m = _layers(tmp_path, {"buildings": dict(cm=100, rgb=(1, 2, 3), oct=o, k=11)})
    assert np.array_equal(m["oct"], o)
    from v2.layers.common import oct_encode
    assert not np.array_equal(oct_encode(oct_decode(o)), o)                   # decoded and encoded again they would not


def test_the_relief_shades_the_ground_and_is_a_surface_only_as_a_wall_or_where_there_is_no_ground(tmp_path):
    g_cm = np.full((TILE, TILE), 800.0)
    g_cm[:, 300:] = np.inf                                                    # no ground on the right
    r_cm = np.full((TILE, TILE), np.inf)
    r_k = np.zeros((TILE, TILE), np.uint8)
    r_cm[:, 0:50], r_k[:, 0:50] = 900, 1          # shading over the ground (behind it or not: it is not a surface)
    r_cm[:, 50:100], r_k[:, 50:100] = 700, 3      # a wall in front of the ground
    r_cm[:, 100:150], r_k[:, 100:150] = 900, 3    # a wall behind the ground: it shades it
    r_cm[:, 150:200], r_k[:, 150:200] = 700, 0    # class 0: neither wall nor shading
    r_cm[:, 300:350], r_k[:, 300:350] = 650, 1    # shading with no ground under it: on the paper
    r_cm[:, 350:400], r_k[:, 350:400] = 650, 0    # the same, class 0: the paper itself
    m = _layers(tmp_path, {"ground": dict(cm=g_cm, rgb=(200, 100, 50), oct=(128, 128), k=9),
                           "relief": dict(cm=r_cm, rgb=(128, 255, 51), oct=(10, 20), k=r_k)})
    G, R = LAYER["ground"] * FAR_K + 9, LAYER["relief"] * FAR_K
    shaded = tuple(int(round(a * b / 255)) for a, b in zip((200, 100, 50), (128, 255, 51)))
    paper = tuple(int(v) for v in pal("ink", "paper"))
    on_paper = tuple(int(round(a * b / 255)) for a, b in zip(paper, (128, 255, 51)))
    want = [(0, 50, G, shaded, 800, (128, 128)), (50, 100, R, (128, 255, 51), 700, (10, 20)), (100, 150, G, shaded, 800, (128, 128)),
            (150, 200, G, (200, 100, 50), 800, (128, 128)), (200, 300, G, (200, 100, 50), 800, (128, 128)),
            (300, 350, R, on_paper, 650, (10, 20)), (350, 400, R, paper, 650, (10, 20))]
    for x0, x1, k, rgb, cm, o in want:
        assert (m["k"][:, x0:x1] == k).all(), (x0, m["k"][0, x0])
        assert (m["rgb"][:, x0:x1] == rgb).all(), (x0, m["rgb"][0, x0], rgb)
        assert (m["cm"][:, x0:x1] == cm).all(), (x0, m["cm"][0, x0])
        assert (m["oct"][:, x0:x1] == o).all(), x0
    assert not np.isfinite(m["depth"][:, 400:]).any()                         # nothing there in either layer


def test_a_tile_no_layer_has_anything_in_is_not_written(tmp_path):
    assert _layers(tmp_path, {"trees": dict(cm=np.inf, rgb=(0, 0, 0), oct=(0, 0))}) is None
    assert not (tmp_path / "far").exists()
