"""Cars in car parks (v2/docs/specs/extras.md rule 17)."""
from types import SimpleNamespace

import numpy as np
import shapely
from shapely.geometry import LineString, Point, box

from v2.three.extras import carparks as C
from v2.three.extras.shapes import rect


def shapes(P):
    return [rect(p[:2], p[2:4], *C.CAR) for p in P]


def apart(R):
    a, b = shapely.STRtree(R).query(R, "intersects")
    return (a == b).all()


def test_bays_along_a_mapped_lane():
    lane = LineString([(0, 10), (80, 10)])
    P = C.places([box(0, 0, 80, 20)], [lane], [(lane, C.LANE - 0.15)], [], np.zeros((0, 2)))
    R = shapes(P)
    assert 50 <= len(P) <= 60 and apart(R)
    assert all(r.distance(lane) > 2.5 for r in R) and all(box(0, 0, 80, 20).contains(r) for r in R)


def test_rows_where_no_lane_is_mapped():
    P = C.places([box(0, 0, 60, 33)], [], [], [], np.zeros((0, 2)))
    assert len(P) > 60 and apart(shapes(P))


def test_one_row_along_a_kerb():
    P = C.places([box(0, 0, 60, 2.9)], [], [], [], np.zeros((0, 2)))
    assert 8 <= len(P) <= 10 and np.allclose(np.abs(P[:, 2]), 1)


def test_a_strip_that_bends_with_its_street():
    a = np.linspace(0, 1.4, 30)
    bow = np.column_stack([60 * np.cos(a), 60 * np.sin(a)])
    P = C.places([LineString(bow).buffer(1.15, cap_style="flat")], [], [], [], np.zeros((0, 2)))
    R = shapes(P)
    assert len(P) >= 6 and apart(R) and all(abs(r.centroid.distance(Point(0, 0)) - 60) < 0.8 for r in R)


def test_nothing_stands_in_a_house_a_street_or_a_tree():
    house, street, tree = box(20, 0, 30, 12), LineString([(45, -10), (45, 50)]), np.array([[5.0, 5.0]])
    P = C.places([box(0, 0, 60, 33)], [], [(street, 3.4)], [house], tree)
    R = shapes(P)
    assert len(P) > 20 and all(r.distance(house) > 0.2 and r.distance(street) > 3.4 and r.distance(Point(5, 5)) > 0.25 for r in R)


def test_a_lot_drawn_twice_has_its_cars_once():
    P = C.places([box(0, 0, 60, 33), box(10, 0, 70, 33)], [], [], [], np.zeros((0, 2)))
    assert apart(shapes(P))


def test_twelve_bytes_a_car(tmp_path):
    J = SimpleNamespace(parked=np.array([[1000.04, 2000.0, 300.0, np.pi / 2, 1, 2, 0.5], [1090.5, 2030.3, 312.5, 0.0, 3, 0, 0.999]]))
    assert C.write(J, tmp_path) == {"cars": 2}
    b = (tmp_path / "parked.bin").read_bytes()
    assert len(b) == 24
    e, n = np.frombuffer(b[12:20], "<u4")
    assert (e & 0xFFFFFF) == 905 and e >> 24 == 255 and n == 303 and b[10] == 64 and b[11] == 18


def test_only_the_body_takes_the_cars_colour():
    H, L, W = C.car()
    code = np.array(H.rows)[:, 9]
    assert 0 < (code >= 16).mean() < 0.7 and len(H.rows) // 3 < 80
