"""The drawing code asked for every side of a thing (spec: v2/docs/specs/three-viewer.md rule 2).

Some of v2/layers leaves out what its fixed camera never sees, by the sign of a normal against VIEW or TO_CAMERA. In
`all_sides()` those names hold a direction that everything faces, so nothing is left out; they are put back after."""
from __future__ import annotations

from contextlib import contextmanager

import numpy as np


class Facing:
    """Stands for a direction (`sign` 1: everything faces it; -1: nothing does)."""
    __array_ufunc__ = None

    def __init__(self, sign):
        self.sign = float(sign)

    def __rmatmul__(self, a):
        shape = np.shape(a)[:-1]
        return np.full(shape, self.sign) if shape else self.sign

    def __getitem__(self, i):
        return Part(self.sign)


class Part:
    """A coordinate of Facing: times anything, it is its own sign (no float of its own: numpy would multiply it)."""
    __array_ufunc__ = None

    def __init__(self, sign):
        self.sign = sign

    def __mul__(self, _):
        return self.sign
    __rmul__ = __mul__


@contextmanager
def all_sides():
    from v2.layers import cutaways, data, geometry, interiors
    put = [(geometry, "VIEW", Facing(-1)), (cutaways, "TO_CAMERA", Facing(1)), (interiors, "TO_CAMERA", Facing(1)),
           (data, "axes", lambda: (None, _Minus()))]
    was = [(m, k, getattr(m, k)) for m, k, _ in put]
    try:
        for m, k, v in put:
            setattr(m, k, v)
        yield
    finally:
        for m, k, v in was:
            setattr(m, k, v)


class _Minus:
    """data.py turns the view's axis round (-axes()[1]) to get the direction towards the camera."""
    def __neg__(self):
        return Facing(1)
