"""The card's run (v2/docs/specs/neighbours.md, rule 7)."""
from v2.three.rented_read import fits

PARTS = (1460, 2610, 1867, 2340, 2877)
PACE = 57.1 * 60 / 2464                                                  # measured on 1 Jan 2027


def sent(hours, pace):
    now, n = 13 * 60, 0
    for b in PARTS:
        if not fits(pace, b, now, hours * 3600):
            break
        now, n = now + pace * b, n + 1
    return n


def test_the_ring_fits_in_six_and_a_half_hours():
    assert sent(6.5, PACE) == 5


def test_a_slow_card_sends_what_it_can():
    assert sent(6.5, PACE * 2) == 3
    assert sent(6.5, PACE * 20) == 0
