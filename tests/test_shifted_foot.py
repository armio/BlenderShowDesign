"""The bore can move along a diagonal stacking plate without moving its edges."""

import math
from dataclasses import replace

import pytest

from bsd_library.geometry.corner_foot import corner_foot, foot_plan


@pytest.fixture
def shifted(fixture_catalog):
    base = next(s for s in fixture_catalog.series if s.id == "test.boxb")
    sizes = dict(width=410, height=390, chord_od=60, end_frame_depth=60,
                 stack_width=58, stack_depth=51, stack_plate=7, stack_lip=2,
                 stack_foot=17, stack_offset=55, stack_hole_shift=4.5,
                 stack_countersink=20, stack_sink_depth=5.2, stack_hole=11,
                 stack_counterbore=31, stack_counterbore_depth=42)
    return replace(base, **{name: replace(base.width, value=n) for name, n in sizes.items()})


def test_shift_keeps_all_five_rings_coaxial_and_leaves_the_seat_fixed(shifted, assert_closed_and_outwards):
    centred = replace(shifted, stack_hole_shift=None)
    for start, direction in ((.114, 1), (1.886, -1)):
        for sy in (-1, 1):
            args = (start, direction, sy)
            assert corner_foot(shifted, *args, True) == corner_foot(centred, *args, True)
            mesh = corner_foot(shifted, *args, False)
            assert_closed_and_outwards(mesh)
            cx, cy = start + direction * .0505, sy * .1155
            rings = [(-.181, .010), (-.1862, .0055), (-.204, .0055), (-.204, .0155), (-.246, .0155)]
            for z, radius in rings:
                assert sum(math.isclose(h, z) and math.isclose(math.hypot(x - cx, y - cy), radius)
                           for x, y, h in mesh.vertices) == 64
            old = corner_foot(centred, *args, False)
            assert len(set(mesh.vertices) - set(old.vertices)) == 5 * 64


def test_shift_moves_both_plan_circles_toward_the_nearest_end_and_centreline(shifted):
    frames = (.114, 1.886)
    circle = ((1, 0), (0, 1), (-1, 0), (0, -1))
    args = (frames, .175, .030, circle)
    lines = list(foot_plan(shifted, *args))
    assert lines[::3] == list(foot_plan(replace(shifted, stack_hole_shift=None), *args))[::3]
    centres = ((.1645, -.1155), (.1645, .1155), (1.8355, -.1155), (1.8355, .1155))
    for i, (cx, cy) in enumerate(centres):
        for line, radius in zip(lines[3 * i + 1:3 * i + 3], (.0055, .010), strict=True):
            assert line[0] == line[-1]
            for x, y in line:
                assert math.hypot(x - cx, y - cy) == pytest.approx(radius)
