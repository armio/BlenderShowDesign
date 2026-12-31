"""Invented fittings for a square chord with a transverse pin."""

import math

import pytest

from bsd_library.geometry.mesh import bounds
from bsd_library.geometry.square_fork import fitting


def _piece(fork, simple, **changes):
    args = dict(radius=.033, pin=.010, reach=.027, shank=.057, slot=.024, root=.038,
                spot=.017, floor=.026, thickness=.020, shoulder=.032, bend=.014)
    return fitting(**(args | changes), simple=simple, fork=fork)


@pytest.mark.parametrize("simple, count", [(False, 64), (True, 16)])
def test_closed_mates_with_flat_tips(simple, count, assert_closed_and_outwards):
    fork = _piece(True, simple)
    tab = _piece(False, simple)
    for mesh, holes in ((fork, 2), (tab, 1)):
        assert_closed_and_outwards(mesh)
        v = mesh.vertices
        assert len(set(v)) == len(v)
        assert len(v) - sum(map(len, mesh.faces)) // 2 + len(mesh.faces) == 2 - 2 * holes
        lo, hi = bounds(mesh)
        assert lo == pytest.approx((-.027, -.033, -.033))
        assert hi == pytest.approx((.057, .033, .033))
        assert (.057, 0., 0.) in v
        assert sum(x == .057 for x, _, _ in v) == count + 1
        # The tip is a plane cut through the stock at its full radius.
        assert max(math.hypot(y, z) for x, y, z in v if x == -.027) == pytest.approx(.033)
        assert min(math.hypot(x, z) for x, _, z in v) == pytest.approx(.010)

    # The flats clear each other when the two pins coincide.
    assert min(abs(y) for x, y, _ in fork.vertices if x <= .027) == pytest.approx(.012)
    assert max(abs(y) for x, y, _ in tab.vertices if x <= .027) == pytest.approx(.010)


@pytest.mark.parametrize("simple, count", [(False, 64), (True, 16)])
def test_only_the_outside_cheek_is_counterbored(simple, count):
    fork = _piece(True, simple)
    tab = _piece(False, simple)

    def circle(mesh, level, radius=.010):
        return {(x, z) for x, y, z in mesh.vertices if y == level and abs(math.hypot(x, z) - radius) < 1e-10}

    pin = circle(tab, .010)
    assert len(pin) == count
    assert pin == circle(tab, -.010) == circle(fork, .012) == circle(fork, -.012) == circle(fork, .026)
    assert len(circle(fork, .026, .017)) == count
    assert not circle(fork, -.026)
    for sign, r in ((-1, .010), (1, .017)):
        rim = [(y, z) for x, y, z in fork.vertices if sign * y > .026 and abs(math.hypot(x, z) - r) < 1e-10]
        assert len(rim) == count
        assert all(math.hypot(y, z) == pytest.approx(.033) for y, z in rim)


def test_slot_and_shoulders_follow_their_cylinders():
    fork = _piece(True, False)
    tab = _piece(False, False)
    assert (.050, 0., 0.) in fork.vertices
    assert (.046, .024, 0.) in tab.vertices
    for x, y, z in fork.vertices:
        if .038 < x < .050 and z == 0 and abs(y) <= .012:
            assert math.hypot(x - .038, y) == pytest.approx(.012)
    for x, y, z in tab.vertices:
        if .032 < x < .046 and z == 0:
            assert math.hypot(x - .032, abs(y) - .024) == pytest.approx(.014)


@pytest.mark.parametrize("changes", [dict(floor=.029), dict(spot=.009), dict(shank=.049),
                                     dict(thickness=.025), dict(shoulder=.026), dict(bend=.023)])
def test_reject_cuts_that_do_not_fit(changes):
    with pytest.raises(ValueError, match="spotface"):
        _piece(True, False, **changes)
