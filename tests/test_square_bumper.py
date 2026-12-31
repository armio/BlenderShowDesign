"""Synthetic stepped mounting holes and relieved ends for a tapered side pad."""

import math

import pytest

from bsd_library.geometry.mesh import bounds
from bsd_library.geometry.square_bumper import bumper


def _pad(**changes):
    args = dict(width=.040, height=.340, depth=.008, bevel=.006, neck=.022, neck_height=.020,
                outer_z=.150, inner_z=.080, drill=.005, counter=.012, simple=False)
    return bumper(**(args | changes))


@pytest.mark.parametrize("simple", [False, True])
def test_bumper_taper(simple, assert_closed_and_outwards):
    pad = _pad(simple=simple)
    assert_closed_and_outwards(pad)
    lo, hi = bounds(pad)
    assert lo == pytest.approx((-.020, 0., -.170))
    assert hi == pytest.approx((.020, .008, .170))
    v = pad.vertices
    assert len(set(v)) == len(v)
    assert len(v) - sum(map(len, pad.faces)) // 2 + len(pad.faces) == (2 if simple else -6)
    for side in (-1, 1):
        for sign in (-1, 1):
            for y, cut in ((0., 0.), (.008 - .006 / math.sqrt(3), 0.), (.008, .006)):
                assert any(p == pytest.approx((side * (.020-cut), y, sign * (.170-cut))) for p in v)
                if not simple:
                    for z in (.140, .160):
                        assert any(p == pytest.approx((side * .011, y, sign * z)) for p in v)


def test_bumper_steps():
    pad = _pad()
    for centre in (-.150, -.080, .080, .150):
        for size, levels in ((.005, (0., .004)), (.012, (.004, .008))):
            for y in (0., .004, .008):
                ring = [(x, z) for x, u, z in pad.vertices
                        if u == y and abs(math.hypot(x, z - centre) - size / 2) < 1e-10]
                assert len(ring) == (24 if y in levels else 0)


@pytest.mark.parametrize("changes", [
    dict(depth=.003), dict(bevel=0.), dict(drill=.012), dict(counter=.022), dict(neck=.028),
    dict(outer_z=.154), dict(inner_z=.134), dict(inner_z=.006), dict(neck_height=.012),
])
def test_invalid_pad(changes):
    with pytest.raises(ValueError):
        _pad(**changes)
