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


DOOR = {"door_w_m": 1.2, "door_h_m": 2.3, "door_window_gap_m": 0.2, "guess": {"reader_from": 0.6}}


def house(tmp_path, monkeypatch, boxes):
    """One street wall 8 m long with the rule's door in its middle, and these boxes read on its photo."""
    (tmp_path / "walls.json").write_text(json.dumps({"0": {"building": "b", "wall": "w", "L": 8.0}}))
    (tmp_path / "boxes.json").write_text(json.dumps({"0": boxes}))
    monkeypatch.setattr(drawn, "survey", dict)
    w = {"building": "b", "wall": "w", "length": 8.0, "height": 9.0, "street": "Rue", "windows": [], "shopfronts": [],
         "doors": [[3.4, 0, 4.6, 2.3, "rule:street door", "door"]]}
    return w, drawn.apply([w], tmp_path, DOOR)


def test_a_house_whose_windows_took_the_doors_place_gets_it_beside_them(tmp_path, monkeypatch):
    w, n = house(tmp_path, monkeypatch, [box(4, 1.0), box(4, 4.0)])
    assert n["doors_in_a_clear_place"] == 1 and len(w["doors"]) == 1 and len(w["windows"]) == 2
    assert all(drawn.apart(w["doors"][0], r) for r in w["windows"]) and "_door" not in w


def test_an_opening_seen_down_to_the_ground_is_the_door(tmp_path, monkeypatch):
    w, n = house(tmp_path, monkeypatch, [box(4, 0.4, h=2.2), box(6.5, 1.0)])
    assert n["doors_from_an_opening_seen"] == 1 and len(w["doors"]) == 1 and w["doors"][0][1] == 0 and len(w["windows"]) == 1


def test_a_guessed_shop_front_makes_room_for_the_door(tmp_path, monkeypatch):
    (tmp_path / "walls.json").write_text("{}")
    (tmp_path / "boxes.json").write_text("{}")
    monkeypatch.setattr(drawn, "survey", dict)
    w = {"building": "b", "wall": "w", "length": 6.0, "height": 9.0, "street": "Rue", "windows": [], "shopfronts": [[0.3, 0, 5.7, 3.2, "rule"]],
         "doors": [[2.4, 0, 3.6, 2.3, "rule:street door", "door"]]}
    drawn.apply([w], tmp_path, DOOR)
    assert len(w["doors"]) == len(w["shopfronts"]) == 1 and drawn.apart(w["doors"][0], w["shopfronts"][0], 0.15)


def test_two_pieces_of_one_wall_are_told_apart_by_where_they_start():
    a = {"length": 6.24, "height": 10.44, "base": [[0.0, 0.0, 300.0], [0.0, 6.24, 300.0]]}
    b = {"length": 6.23, "height": 10.44, "base": [[0.0, 6.24, 300.0], [0.0, 12.47, 300.0]]}
    e = {"L": 6.24, "H": 10.44, "at": [0.0, 0.0, 300.0]}
    assert drawn.fits(e, a) and not drawn.fits(e, b)
    assert drawn.fits({"L": 6.24}, b)                      # an entry without a place goes by its size alone


def test_windows_read_off_a_photo_keep_off_a_tunnels_mouth(tmp_path, monkeypatch):
    """The depot, 24 Dec 2026: the arch cleared the rule's windows, then the photo's were set across it."""
    (tmp_path / "walls.json").write_text(json.dumps({"0": {"building": "b", "wall": "w", "L": 12.0}}))
    (tmp_path / "boxes.json").write_text(json.dumps({"0": [box(2, 3), box(6, 3), box(10, 3)]}))
    monkeypatch.setattr(drawn, "survey", dict)
    w = {"building": "b", "wall": "w", "length": 12.0, "height": 9.0, "windows": [], "doors": [], "shopfronts": [], "mouths": [[4, 8, 5, 0]]}
    drawn.apply([w], tmp_path, {})
    assert [round((q[0] + q[2]) / 2) for q in w["windows"]] == [2, 10] and len(w["drawn"]) == 2


def test_two_rows_set_straight_do_not_run_into_each_other():
    """The city, 26 Dec 2026: a row's shared head reached into the row above it."""
    boxes = [box(2, 1.0, h=2.0), box(4, 1.0, h=2.0), box(6, 1.0, h=1.6), box(6, 2.65, h=1.5), box(8, 2.65, h=1.5)]
    d = [x["r"] for x in drawn.seen(boxes, 10, 9)]
    assert len(d) >= 4 and all(drawn.shared(a, b) <= 0.05 for i, a in enumerate(d) for b in d[:i])


def test_glass_over_the_whole_front_leaves_an_end_to_the_door(tmp_path, monkeypatch):
    strip = [0.4, 0.9, 7.6, 3.0, 0.9]
    (tmp_path / "walls.json").write_text("{}")
    (tmp_path / "boxes.json").write_text("{}")
    monkeypatch.setattr(drawn, "survey", dict)
    w = {"building": "b", "wall": "w", "length": 8.0, "height": 9.0, "street": "Rue", "windows": [], "shopfronts": [],
         "base": [[0, 0, 100.0], [8, 0, 100.0]], "doors": [[3.4, 0, 4.6, 2.3, "rule:street door", "door"]]}
    drawn.apply([w], tmp_path, DOOR, [{"building": "b", "wall": "w", "L": 8.0, "mid": [4, 0], "state": "read", "boxes": [strip]}])
    assert len(w["doors"]) == 1 and w["doors"][0][1] == 0 and len(w["windows"]) == 1
    assert drawn.apart(w["doors"][0], w["windows"][0], 0.15) and w["windows"][0][2] - w["windows"][0][0] > 5


def test_windows_over_a_high_foot_with_no_room_between_them_hold_the_door(tmp_path, monkeypatch):
    w, n = house(tmp_path, monkeypatch, [box(u, 2.15, w=1.5) for u in (1.0, 2.9, 4.8, 6.9)])
    assert len(w["doors"]) == 1 and w["doors"][0][1] == 0 and w["doors"][0][3] > 3.5 and len(w["windows"]) == 3


def test_windows_read_only_where_the_ground_is_drawn_over_them_leave_a_guess(tmp_path, monkeypatch):
    (tmp_path / "walls.json").write_text(json.dumps({"0": {"building": "b", "wall": "w", "L": 8.0}}))
    (tmp_path / "boxes.json").write_text(json.dumps({"0": [box(3, 1.0), box(5, 1.0)]}))
    monkeypatch.setattr(drawn, "survey", dict)
    w = {"building": "b", "wall": "w", "length": 8.0, "height": 9.0, "windows": [[3, 5, 4, 6.5]], "doors": [], "shopfronts": []}

    def ground(q):                                           # 4 m of the wall are under it
        q["windows"] = [r for r in q["windows"] if r[1] > 4]
    drawn.apply([w], tmp_path, {}, ground=ground)
    assert w["windows"] == [[3, 5, 4, 6.5]] and w["drawn"][0]["guess"] == "rule"
