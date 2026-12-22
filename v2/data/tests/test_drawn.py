"""The openings of an area painted from its photos (v2/data/scene/drawn.py)."""
import json

import pytest

from v2.data.scene import drawn


def box(u, v, w=1.2, h=1.8, score=0.5, label=0):
    return [u - w / 2, v, u + w / 2, v + h, score, label]


def test_a_row_of_boxes_gets_one_sill_and_one_head():
    d = drawn.seen([box(2, 3.0), box(4, 3.1), box(6, 2.95)], 8, 9)
    assert len(d) == 3
    assert len({x["r"][1] for x in d}) == 1 and len({x["r"][3] for x in d}) == 1


def test_the_better_of_two_overlapping_boxes_stays_and_no_gap_is_filled():
    d = drawn.seen([box(2, 3, score=0.3), box(2.1, 3, score=0.6), box(8, 3)], 10, 9)
    assert sorted(round((x["r"][0] + x["r"][2]) / 2, 1) for x in d) == [2.1, 8.0]


def test_a_door_box_is_no_window():
    assert drawn.seen([box(2, 3, label=1)], 8, 9) == []


def test_a_surveyed_row_stays_in_its_wall():
    e = {"rows": [{"kind": "window", "v": [1, 2], "w": 1, "u": [0.2]}]}
    with pytest.raises(ValueError):
        drawn.rows_of(e, 5)


def test_apply_takes_the_survey_then_the_photo_then_nothing(tmp_path, monkeypatch):
    def wall(i, **k):
        return {"building": "b", "wall": i, "length": 8.0, "height": 9.0, "windows": [[1, 1, 2, 2]], "doors": [], "shopfronts": [], **k}
    (tmp_path / "walls.json").write_text(json.dumps({"0": {"building": "b", "wall": "photo", "L": 8.0}}))
    (tmp_path / "boxes.json").write_text(json.dumps({"0": [box(3, 3)]}))
    monkeypatch.setattr(drawn, "survey", lambda: {"known": {"L": 8.0, "rows": [
        {"kind": "field", "r": [0, 0, 9, 1], "colour": "wall"}, {"kind": "gate", "v": [0, 3], "w": 2, "u": [4]},
        {"kind": "arch", "v": [4, 6], "w": 1, "u": [2, 6]}]}})
    ws = [wall("known", gates=[{"u": 4, "width": 2, "foot": 0, "height": 3}]), wall("photo"), wall("neither"), wall("d", dormer=True)]
    n = drawn.apply(ws, tmp_path, {})
    assert n["drawn_by_survey"] == 1 and n["drawn_by_photo"] == 1 and n["surveyed_walls_not_here"] == 0
    known, photo, neither, dormer = ws
    assert len(known["windows"]) == 2 and len(known["doors"]) == 1 and "gates" not in known
    assert known["drawn"][0]["r"][2] == 8.0                  # a field ends with its wall
    assert len(photo["windows"]) == 1 and neither["windows"] == [] and dormer["windows"] == [[1, 1, 2, 2]]


def test_the_survey_file_reads_and_every_opening_lies_in_its_wall():
    walls = drawn.survey()
    assert walls
    for w in walls.values():
        assert drawn.rows_of(w, w["L"])
