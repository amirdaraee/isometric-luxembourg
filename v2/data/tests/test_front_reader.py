"""The front reader and its guard rails (v2/docs/specs/front-reader.md)."""
import hashlib

import numpy as np
import pytest

from v2.checks.openings_checks import clashes
from v2.config import params
from v2.data.scene import drawn, openings
from v2.data.scene import front_reader as fr


def chance(rects, H=160, W=200):
    """The chances a perfect reader gives for these openings (metres)."""
    p = np.zeros((2, H, W), np.float32)
    for u0, v0, u1, v1 in rects:
        for k, c in ((0, 0), (1, fr.CORE)):
            p[k, round(H - (v1 - c) * fr.PPM):round(H - (v0 + c) * fr.PPM), round((u0 + c) * fr.PPM):round((u1 - c) * fr.PPM)] = 1
    return p


def test_two_windows_side_by_side_stay_two():
    want = [[2, 3, 3, 5], [3, 3, 4, 5]]
    got = sorted(fr.boxes(chance(want)))
    assert len(got) == 2
    assert np.abs(np.array(got)[:, :4] - want).max() < 0.08


def test_a_clean_reading_is_surer_than_a_smeared_one():
    p = chance([[2, 3, 3, 5]])
    q = p.copy()
    q[0][q[0] == 0] = 0.3
    assert fr.sureness(p, fr.boxes(p)) > 0.9 > fr.sureness(q, fr.boxes(q))
    assert fr.sureness(p, []) == 0


def test_the_score_counts_found_missed_and_wrong():
    t = [([2, 3, 3, 5], False), ([5, 3, 6, 5], False)]
    assert fr.score(t, [[2, 3, 3, 5, 1], [8, 3, 9, 5, 1]]) == (1, 2, 1)


def test_a_strip_read_pane_by_pane_is_read():
    panes = [[u, 3, u + 0.9, 4.2, 1] for u in range(1, 9)]
    assert fr.score([([1, 3, 9, 4.2], True)], panes) == (1, 1, 0)
    assert fr.score([([1, 3, 9, 4.2], True)], panes[:2]) == (0, 1, 2)


def test_every_wall_gets_one_of_four_states():
    p, card = params()["openings"], {"least_sure": 0.8}
    base = {"open": 1.0, "boxes": [[1, 1, 2, 2, 0.9]], "sure": 0.9, "most": 0.9, "tree": 0.0}
    say = lambda **k: openings.state({**base, **k}, p, card)  # noqa: E731
    assert say() == "read"
    assert say(sure=0.7) == "unsure"
    assert say(open=0.1) == "hidden"
    assert say(boxes=[], most=0.1) == "blank"
    assert say(boxes=[], most=0.45) == "unsure"
    assert say(boxes=[], most=0.1, tree=0.8) == "unsure"


def test_an_unsure_reading_is_not_drawn_as_known(monkeypatch, tmp_path):
    (tmp_path / "walls.json").write_text("{}")
    (tmp_path / "boxes.json").write_text("{}")
    monkeypatch.setattr(drawn, "survey", lambda: {})
    rec = {"building": "b", "wall": "w", "L": 8.0, "mid": [4, 0, 0], "boxes": [[2, 3, 3, 5, 0.9]]}
    for state, n in (("read", 1), ("unsure", 0), ("hidden", 0)):
        w = {"building": "b", "wall": "w", "length": 8.0, "height": 9.0, "base": [[0, 0, 0], [8, 0, 0]], "windows": [[1, 1, 2, 2]]}
        drawn.apply([w], tmp_path, params()["facades"], [{**rec, "state": state}])
        assert len([x for x in w["drawn"] if "guess" not in x]) == n
        assert all(x["r"] == [1, 1, 2, 2] for x in w["drawn"] if "guess" in x)      # the rule's window, said to be one


def test_a_sure_opening_is_drawn_where_it_was_read():
    d = drawn.read({"boxes": [[2, 3, 3, 5, 0.9], [4, 6, 8.5, 7.2, 0.9]]}, 10, 9)
    assert [x["kind"] for x in d] == ["window", "band"]
    assert np.allclose(d[0]["r"], [2, 3, 3, 5], atol=0.02)


def test_openings_off_the_wall_or_on_another_are_caught():
    w = lambda *r: {"length": 8.0, "outline": [[0, 0], [8, 0], [8, 9], [4, 12], [0, 9]], "drawn": [{"kind": "window", "r": list(x)} for x in r]}  # noqa: E731
    assert not clashes(w((1, 1, 2, 2), (3, 1, 4, 2)))
    assert clashes(w((7.5, 1, 8.5, 2)))
    assert not clashes(w((3.5, 9.5, 4.5, 10.5)))         # in the gable
    assert clashes(w((0.5, 9.5, 1.5, 10.5)))             # over the eave, beside the gable
    assert clashes(w((1, 1, 2, 2), (1.5, 1, 2.5, 2)))


def test_the_card_belongs_to_the_weights():
    c = fr.card()
    assert c["sha256"] == hashlib.sha256(fr.WEIGHTS.read_bytes()).hexdigest()
    assert c["accepted"]["right"] >= params()["openings"]["check"]["right"]


def test_without_its_environment_the_reader_stops_the_build(monkeypatch, tmp_path):
    monkeypatch.delenv("V2_TORCH_PYTHON", raising=False)
    monkeypatch.setenv("UV_CACHE_DIR", str(tmp_path))
    with pytest.raises(RuntimeError, match="V2_TORCH_PYTHON"):
        fr.torch_python()


def test_a_box_as_wide_as_two_of_its_row_is_two_windows():
    row = [[u, 3, u + 1, 5, 0.9] for u in (1, 3, 5)] + [[7, 3.1, 9, 5.1, 0.9]]
    got = fr.in_rows(row)
    assert len(got) == 5 and len({(b[1], b[3]) for b in got}) == 1


def test_a_doubtful_box_in_no_row_and_no_column_is_dropped():
    row = [[u, 3, u + 1, 5, 0.9] for u in (1, 3, 5)]
    assert len(fr.in_rows(row + [[7, 8, 8, 9, 0.6]])) == 3
    assert len(fr.in_rows(row + [[7, 8, 8, 9, 0.95]])) == 4


def test_a_mapped_entrance_keeps_its_door_and_the_rules_guess_goes(monkeypatch, tmp_path):
    (tmp_path / "walls.json").write_text("{}")
    (tmp_path / "boxes.json").write_text("{}")
    monkeypatch.setattr(drawn, "survey", lambda: {})
    w = {"building": "b", "wall": "w", "length": 8.0, "height": 9.0, "windows": [],
         "doors": [[1, 0, 2, 2.2, "osm:7", "door"], [5, 0, 6, 2.2, "rule", "door"]]}
    drawn.apply([w], tmp_path, {})
    assert [d[4] for d in w["doors"]] == ["osm:7"] and [x["kind"] for x in w["drawn"]] == ["door"]


def test_a_rows_common_width_does_not_run_close_windows_together():
    """Three windows of 0.9, 1.1 and 1.1 m, the first two 0.1 m apart: one width for the row, and still a post between them."""
    boxes = [[0.6, 1.5, 1.5, 3.2, 0.9, 0], [1.6, 1.5, 2.7, 3.2, 0.8, 0], [4.5, 1.5, 5.9, 3.2, 0.8, 0], [6.0, 1.5, 7.0, 3.2, 0.7, 0]]
    r = sorted(x["r"] for x in drawn.seen(boxes, 7.3, 9.0))
    assert len(r) == 4
    assert all(b[0] - a[2] > 0.05 for a, b in zip(r, r[1:]))
    assert all(x[2] - x[0] > 0.7 for x in r)


def _house(monkeypatch, tmp_path, state, **rec):
    """A house of two like walls, the first read, the second as given: the second's record."""
    (tmp_path / "walls.json").write_text("{}")
    (tmp_path / "boxes.json").write_text("{}")
    monkeypatch.setattr(drawn, "survey", lambda: {})
    box9 = [[u, v, u + 1, v + 1.6, 0.9] for u in (1, 4, 7) for v in (4, 7)]
    wall = lambda k, y: {"building": "b", "wall": k, "length": 9.0, "height": 10.0, "base": [[0, y, 300], [9, y, 300]], "normal": [0, 1],  # noqa: E731
                         "windows": [[1, 1, 2, 2]], "doors": [[4, 0, 5, 2.1]], "shopfronts": []}
    said = [{"building": "b", "wall": "a", "L": 9.0, "mid": [4, 0, 0], "boxes": box9, "sure": 0.9, "state": "read"},
            {"building": "b", "wall": "z", "L": 9.0, "mid": [4, 9, 0], "boxes": [], "sure": 0.0, "state": state, **rec}]
    ws = [wall("a", 0), wall("z", 9)]
    n = drawn.apply(ws, tmp_path, params()["facades"], said)
    return ws, n


def test_a_wall_no_photo_shows_takes_its_houses_rows_and_says_so(monkeypatch, tmp_path):
    (a, z), n = _house(monkeypatch, tmp_path, "blank")
    assert not any("guess" in x for x in a["drawn"] if x["kind"] == "window")
    wins = [x for x in z["drawn"] if x["kind"] == "window"]
    assert len(wins) == 6 and all(x["guess"] == "house" for x in wins)
    assert {round(x["r"][1], 1) for x in wins} == {round(x["r"][1], 1) for x in a["drawn"] if x["kind"] == "window"}
    assert n["guessed_by_house"] == 1 and [x["guess"] for x in z["drawn"] if x["kind"] == "door"] == ["rule"]


def test_a_nearly_sure_reading_is_the_better_guess(monkeypatch, tmp_path):
    near = [[2, 3, 3, 4.5, 0.6], [5, 3, 6, 4.5, 0.6]]
    (_, z), n = _house(monkeypatch, tmp_path, "unsure", boxes=near, sure=0.65)
    assert [x["guess"] for x in z["drawn"] if x["kind"] == "window"] == ["reader"] * 2
    (_, z), n = _house(monkeypatch, tmp_path, "unsure", boxes=near, sure=0.4)
    assert {x["guess"] for x in z["drawn"] if x["kind"] == "window"} == {"house"}


def test_a_party_wall_gets_no_guess():
    w = {"length": 9.0, "height": 9.0, "base": [[0, 0, 0], [9, 0, 0]], "party": True, "windows": [[1, 1, 2, 2]]}
    assert drawn.guess(w, None, None, params()["facades"]) == []
