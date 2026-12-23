"""The openings of an area painted from its photos (v2/data/scene/drawn.py)."""
import json

import numpy as np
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


def test_apply_takes_the_survey_then_the_photo_then_a_guess(tmp_path, monkeypatch):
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
    assert len(photo["windows"]) == 1 and [x["guess"] for x in neither["drawn"]] == ["rule"] and dormer["windows"] == [[1, 1, 2, 2]]


def test_the_survey_file_reads_and_every_opening_lies_in_its_wall():
    walls = drawn.survey()
    assert walls
    for w in walls.values():
        assert drawn.rows_of(w, w["L"])


def test_a_wall_in_pieces_takes_each_piece_its_own_entry(tmp_path, monkeypatch):
    (tmp_path / "walls.json").write_text("{}")
    (tmp_path / "boxes.json").write_text("{}")
    row = {"kind": "window", "v": [1, 2], "w": 1}
    monkeypatch.setattr(drawn, "survey", lambda: {"w#4.6": {"L": 4.64, "H": 13.9, "rows": [{**row, "u": [1, 3]}]},
                                                  "w#2.2": {"L": 2.18, "H": 13.9, "rows": [{**row, "u": [1.1]}]}})
    ws = [{"building": "b", "wall": "w", "length": a, "height": h, "windows": [], "doors": [], "shopfronts": []}
          for a, h in ((4.64, 13.89), (2.18, 13.93), (2.18, 2.36))]
    drawn.apply(ws, tmp_path, {})
    assert [len(w["windows"]) for w in ws] == [2, 1, 0]          # the third is another piece of the same length


def test_a_wall_with_drawn_windows_takes_the_plain_paint(tmp_path):
    from PIL import Image

    from v2.data.scene.photopaint import Paint
    (tmp_path / "paint.json").write_text(json.dumps({"art_px": [10, 20, 14, 24]}))
    for name, c in (("paint", 10), ("plain", 20), ("body", 30)):
        Image.new("RGB", (4, 4), (c, c, c)).save(tmp_path / f"{name}.png")
    np.save(tmp_path / "depth.npy", np.full((4, 4), 5.0, np.float32))
    rgb, body, ok = Paint(tmp_path).at(np.array([11, 12, 12, 99]), np.array([21, 21, 21, 21]), np.array([5.0, 5.0, 9.0, 5.0]),
                                       0.5, np.array([False, True, False, False]))
    assert rgb[:2, 0].tolist() == [10, 20] and body[0, 0] == 30 and ok.tolist() == [True, True, False, False]


def test_two_pieces_of_one_wall_are_told_apart_by_where_they_start():
    a = {"length": 6.24, "height": 10.44, "base": [[0.0, 0.0, 300.0], [0.0, 6.24, 300.0]]}
    b = {"length": 6.23, "height": 10.44, "base": [[0.0, 6.24, 300.0], [0.0, 12.47, 300.0]]}
    e = {"L": 6.24, "H": 10.44, "at": [0.0, 0.0, 300.0]}
    assert drawn.fits(e, a) and not drawn.fits(e, b)
    assert drawn.fits({"L": 6.24}, b)                      # an entry without a place goes by its size alone
