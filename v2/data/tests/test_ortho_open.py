"""The state's photo from its one large file (v2/data/fetch/ortho_open.py)."""
import numpy as np
import pytest

from v2.data.fetch import ortho_open as O


def test_the_indexs_lengths_are_read_seven_bits_a_byte():
    assert O.lengths(bytes([0x03, 0x8B, 0x33, 0x81, 0x80, 0x00, 0x05]), 4).tolist() == [3, 0x0B * 128 + 0x33, 1 << 14, 5]
    with pytest.raises(ValueError):
        O.lengths(bytes([0x03, 0x8B]), 2)


def test_packets_are_counted_by_resolution():
    assert O.grid(0) == (1, 1) and O.grid(O.LEVELS) == (4610, 6485)
    assert O.first_packet(1) == 3 and O.first_packet(2) - O.first_packet(1) == 3 * np.prod(O.grid(1))


def test_a_picture_comes_back_from_its_stored_planes():
    rgb = np.random.default_rng(1).integers(0, 256, (8, 8, 3)).astype(int)
    r, g, b = np.moveaxis(rgb - 128, -1, 0)
    stored = np.stack([(r + 2 * g + b) // 4, b - g, r - g], -1).astype(float)
    assert (O.colours(stored) == rgb).all()


def test_a_coarse_picture_made_larger_keeps_its_pixels_and_runs_between_them():
    a = np.arange(12.0).reshape(2, 2, 3)
    b = O.larger(a)
    assert b.shape == (4, 4, 3) and (b[::2, ::2] == a).all() and (b[0, 1] == (a[0, 0] + a[0, 1]) / 2).all()


def test_a_web_maps_tile_is_placed_where_the_photo_has_it():
    u, v = O.places((135567, 89361), 18)
    assert u.shape == (256, 256) and (np.diff(u, axis=1) > 0).all() and (np.diff(v, axis=0) > 0).all()
    assert 0.9 < np.diff(u, axis=1).mean() < 1.0                      # 39 cm a pixel against 40
    img = np.dstack([np.tile(np.arange(20, dtype=np.uint8) * 10, (20, 1))] * 3)
    assert O.sample(img, np.array([[2.5, 3.0]]), np.array([[1.0, 1.5]]))[0, :, 0].tolist() == [25, 30]
