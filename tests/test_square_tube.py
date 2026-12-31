"""Invented hollow sections with different drill patterns on each wall."""

import math

import pytest

from bsd_library.geometry.mesh import bounds
from bsd_library.geometry.square_tube import square_tube


def _tube(**changes):
    args = dict(start=-.100, stop=.190, size=.060, wall=.005, simple=False)
    return square_tube(**(args | changes))


@pytest.mark.parametrize("simple, sides", [(False, 24), (True, 12)])
@pytest.mark.parametrize("corner, inner", [(0., 0.), (.007, .003), (0., .004), (.008, 0.)])
def test_open_section_with_independent_drilling(simple, sides, corner, inner, assert_closed_and_outwards):
    # One radial hole through both side walls, two in the top only.
    # The top cell boundary crosses the side hole in projection.
    top = ((.062, .012), (.038, .012))
    side = ((.050, .022),)
    tube = _tube(simple=simple, corner=corner, inner_corner=inner, y_pos=side, y_neg=side, z_pos=top)
    lo, hi = bounds(tube)
    assert lo == pytest.approx((-.100, -.030, -.030))
    assert hi == pytest.approx((.190, .030, .030))
    assert_closed_and_outwards(tube)
    v = tube.vertices
    assert len(set(v)) == len(v)
    # The open centre gives one passage even before drilling the walls.
    assert len(v) - sum(map(len, tube.faces)) // 2 + len(tube.faces) == -8

    for sign in (1, -1):
        for level in (.030, .025):
            bore = [(x, z) for x, y, z in v if y == sign * level and abs(math.hypot(x - .050, z) - .011) < 1e-10]
            assert len(bore) == sides
            for centre, diameter in top:
                rim = [(x, y) for x, y, z in v if z == sign * level
                       and abs(math.hypot(x - centre, y) - diameter / 2) < 1e-10]
                assert len(rim) == (sides if sign > 0 else 0)

    for x in (-.100, .190):
        for half, r in ((.030, corner), (.025, inner)):
            centre = half - r
            arc = [(y, z) for u, y, z in v if u == x and y >= centre - 1e-10 and z >= centre - 1e-10
                   and abs(math.hypot(y - centre, z - centre) - r) < 1e-10]
            assert len(arc) == (1 + sides // 4 if r else 1)


def test_sharp_undrilled_tube_has_open_ends(assert_closed_and_outwards):
    tube = _tube()
    assert_closed_and_outwards(tube)
    assert len(tube.vertices) == len(tube.faces) == 16
    assert all(max(abs(y), abs(z)) in (.025, .030) for _, y, z in tube.vertices)
    assert all(len(set(face)) == 4 for face in tube.faces)


@pytest.mark.parametrize("changes", [
    dict(start=.2), dict(wall=.04), dict(corner=.02), dict(inner_corner=.025),
    dict(y_pos=((.185, .012),)), dict(z_neg=((.024, .012), (.031, .010))),
    dict(y_neg=((0., .040),), inner_corner=.007), dict(z_pos=((.001, -.002),)),
])
def test_impossible_wall_and_drill_sizes(changes):
    with pytest.raises(ValueError):
        _tube(**changes)
