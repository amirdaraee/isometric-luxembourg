"""Private architecture inventory rules, specs/away.md."""
from v2.build.building_review import classify


def test_independent_priority_and_protection():
    row = dict(profile="", note="", place="", worship=False, custom=False, height_m=10,
               area_m2=120, roof_parts=2, uncertain=0, readable=2, openings=12, guesses=0,
               large_blank=0, photos=2, protected=True)
    assert classify(row)[0] == "P3"
    assert classify(dict(row, guesses=6))[0] == "P2"
    assert classify(dict(row, height_m=41))[0] == "P1"
    assert classify(dict(row, profile="concert"))[0] == "P0"
    assert classify(dict(row, note="check roof"))[0] == "P0"
    assert classify(dict(row, uncertain=2, readable=10))[0] == "P3"
    assert classify(dict(row, uncertain=2, readable=4))[0] == "P2"
