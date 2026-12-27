"""The aerial photo's tiles for an area (v2/data/fetch/ortho.py)."""
from shapely.geometry import Point, box

from v2.data.fetch import ortho


def test_only_the_tiles_that_touch_the_shape_are_asked_for():
    x, y = 135567, 89361
    n = 2 ** 18
    inside = Point((x + 0.5) / n * 360 - 180, 49.6)
    got = ortho.tiles_over(inside.buffer(1e-5), 18)
    assert len(got) == 1 and got[0][0] == x
    wide = 360 / n
    got = ortho.tiles_over(box(inside.x - wide, 49.6 - 1e-5, inside.x + wide, 49.6 + 1e-5), 18)
    assert [t[0] for t in got] == [x - 1, x, x + 1]


def test_a_server_that_does_not_answer_ends_the_fetch_at_once(monkeypatch, tmp_path):
    asked = []

    def get(url, **k):
        asked.append(url)
        raise RuntimeError("timed out")
    monkeypatch.setattr(ortho, "get", get)
    monkeypatch.setattr(ortho, "raw_dir", lambda: tmp_path)
    assert ortho.main(["square"]) == 2 and len(asked) == 1
    assert not list(tmp_path.rglob("*.jpg"))
