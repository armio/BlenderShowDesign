"""Corner feet on a fictional rectangular truss with a diagonal plate."""

import math
from dataclasses import replace
from itertools import product

import pytest

from bsd_library.geometry.corner_foot import corner_foot


@pytest.fixture
def seat(fixture_catalog):
    base = next(s for s in fixture_catalog.series if s.id == "test.boxb")
    sizes = dict(width=410, height=390, chord_od=60, stack_width=58, stack_depth=51,
                 stack_plate=7, stack_lip=2, stack_foot=17, stack_offset=55,
                 stack_countersink=20, stack_sink_depth=5.2, stack_hole=11,
                 stack_counterbore=31, stack_counterbore_depth=42)
    return replace(base, **{k: replace(base.width, value=v) for k, v in sizes.items()})


@pytest.mark.parametrize("simple", [False, True])
def test_one_outward_shell_in_each_corner(seat, simple, assert_closed_and_outwards):
    start = .114
    reference = None
    for direction, sy in product((-1, 1), repeat=2):
        mesh = corner_foot(seat, start, direction, sy, simple)
        assert_closed_and_outwards(mesh)
        assert len(set(mesh.vertices)) == len(mesh.vertices)
        edges = sum(map(len, mesh.faces)) // 2
        assert len(mesh.vertices) - edges + len(mesh.faces) == (2 if simple else 0)
        local = {(round(direction * (x - start), 10), round(.175 - sy * y, 10), z)
                 for x, y, z in mesh.vertices}
        if reference is None:
            reference = local
        assert local == reference
        assert min(min(u, v) for u, v, z in local) == pytest.approx(-.002)
        assert max(max(u, v) for u, v, z in local) == pytest.approx(.112 + .058 / math.sqrt(2))
        assert min(z for u, v, z in local) == pytest.approx(-.246)
        assert max(z for u, v, z in local) == pytest.approx(-.181)


def test_plate_ledge_curved_seats_and_short_flat(seat):
    mesh = corner_foot(seat, .114, 1, -1, False)
    near, far = .110 - .058 / math.sqrt(2), .110 + .058 / math.sqrt(2)
    local = [(x - .114, y + .175, z) for x, y, z in mesh.vertices]
    profile = [(u, v, z) for u, v, z in local if min(abs(u + v - t) for t in (near, far)) < 1e-10]
    for t in (near, far):
        for level, edge in ((-.181, math.sqrt(.030**2 - .016**2)),
                            (-.188, math.sqrt(.030**2 - .016**2)),
                            (-.188, math.sqrt(.030**2 - .023**2)),
                            (-.246, .030)):
            for u, v in ((edge, t - edge), (t - edge, edge)):
                assert any(p == pytest.approx((u, v, level)) for p in profile)
    for centre, low, high in ((-.165, -.196, -.188), (-.229, -.229, -.198)):
        saddle = [(min(u, v), z) for u, v, z in profile if low <= z <= high and min(u, v) <= .021]
        assert len(saddle) >= 24
        for offset, z in saddle:
            assert math.hypot(offset, z - centre) == pytest.approx(.030)


def test_top_countersink_and_lower_counterbore_are_coaxial(seat):
    mesh = corner_foot(seat, .114, 1, -1, False)
    rings = [(-.181, .010), (-.1862, .0055), (-.204, .0055), (-.204, .0155), (-.246, .0155)]
    for level, radius in rings:
        points = [(x, y) for x, y, z in mesh.vertices if math.isclose(z, level)
                  and math.isclose(math.hypot(x - .169, y + .12), radius)]
        assert len(points) == 64
    for face in mesh.faces:
        points = [mesh.vertices[i] for i in face]
        if all(math.isclose(z, -.188) for _, _, z in points):
            # Only the exposed ledges at the ends of the plate lie on the seam.
            assert all(min(x - .114, y + .175) < .026 for x, y, _ in points)
        if all(math.isclose(z, -.181) or math.isclose(z, -.246) for _, _, z in points):
            a, b, c = points
            area2 = (b[0] - a[0]) * (c[1] - a[1]) - (b[1] - a[1]) * (c[0] - a[0])
            assert area2 > 0 if math.isclose(a[2], -.181) else area2 < 0


@pytest.mark.parametrize("simple", [False, True])
def test_foot_with_plate_at_axis_level_and_through_bore(seat, simple, assert_closed_and_outwards):
    series = replace(seat, stack_lip=None, stack_foot=None, stack_counterbore=None,
                     stack_counterbore_depth=None, stack_depth=replace(seat.stack_depth, value=35),
                     stack_saddle_drop=replace(seat.stack_depth, value=8),
                     stack_block_hole=replace(seat.stack_hole, value=12))
    mesh = corner_foot(series, .114, 1, -1, simple)
    assert_closed_and_outwards(mesh)
    assert len(set(mesh.vertices)) == len(mesh.vertices)
    assert len(mesh.vertices) - sum(map(len, mesh.faces)) // 2 + len(mesh.faces) == (2 if simple else 0)
    # The plate sits above the axes. The lower arcs stop on the base
    # before reaching the centre of the chord of the stacked truss.
    local = [(x - .114, y + .175, z + .165) for x, y, z in mesh.vertices]
    span = .110 + .058 / math.sqrt(2)
    for level, cut in ((.007, .030), (0, .030), (-.030, 0), (-.043, 0),
                       (-.065, math.sqrt(.030**2 - .008**2))):
        for a, b in ((cut, span - cut), (span - cut, cut)):
            assert any(q == pytest.approx((a, b, level)) for q in local)
    for level, radius in ((.007, .010), (.0018, .0055), (0, .0055), (0, .006), (-.065, .006)):
        rim = [1 for u, v, z in local if abs(z - level) < 1e-10 and
               math.isclose(math.hypot(u - .055, v - .055), radius)]
        assert len(rim) == (0 if simple else 64)
    for u, v, z in local:
        if min(u, v) < .030 - 1e-10:
            centre = 0 if z > -.035 else -.073
            assert math.hypot(min(u, v), z - centre) == pytest.approx(.030)
