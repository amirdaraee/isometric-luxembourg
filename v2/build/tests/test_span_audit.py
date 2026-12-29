"""Private span diagnostics, see specs/away.md and layer-05-buildings.md."""
import numpy as np
import pytest

from v2.build.span_audit import elevated, spans
from v2.build.span_pilot import paired, span_shell


def test_span_requires_raised_path_and_two_matched_side_walls():
    path = dict(id="walk", mode="path", structure="bridge", en=[[0, 2], [40, 2]], z=[8, 8], ground=[0, 0])
    walls = [dict(id=str(y), ring=[[0, y, 0], [40, y, 0], [40, y, 12], [0, y, 12]]) for y in [0, 4]]
    b = dict(id="station", walls=walls)
    rows = list(spans(b, *elevated([path])))
    assert len(rows) == 2
    assert not list(spans(b, *elevated([dict(path, ground=[7, 7])])))
    assert not list(spans(b, *elevated([dict(path, en=[[20, -5], [20, 7]])])))
    assert not list(paired(rows[:1]))
    assert not list(paired([rows[0], dict(rows[1], building="other")]))
    _, _, corners = next(paired(rows))
    shell = dict(V=np.vstack([w["ring"] for w in walls]), T=np.array([[0, 1, 2], [4, 5, 6], [0, 1, 2]]),
                 obj=np.array([0, 0, 1]), group=np.arange(3), cls=np.zeros(3), kind=np.full(3, 2), col=np.zeros(3))
    result, start = span_shell(shell, 0, corners, 8, 3.8)
    assert start == 1 and result["obj"][0] == 1
    assert np.all(result["obj"][1:] == 0)
    assert result["V"][result["T"][start:], 2].min() == pytest.approx(7.35)
    assert len(shell["T"]) == 3
    with pytest.raises(ValueError, match="Unmatched"):
        span_shell(shell, 1, corners, 8, 3.8)


def test_covered_span_preserves_approaches_and_lift_branch():
    from v2.build.span_pilot import covered_edges
    pair = ({"paths":["left", "span", "lift"]}, {"paths":["span", "right"]}, None)
    assert covered_edges(pair) == {"span"}
