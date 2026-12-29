"""A round brace tilted out of the plane of two 60 mm chords."""

import math

import pytest

from bsd_library.geometry.skew import skew_tube


@pytest.mark.parametrize("y", [-.12, .12])
@pytest.mark.parametrize("z,offsets", [(.12, (0, .002)), (-.12, (.002, 0)), (.12, (-.001, .002)), (-.12, (0, 0))])
def test_skew_brace_follows_shifted_axis_and_seats_on_chord_facets(y, z, offsets, assert_closed_and_outwards):
    ends = ((.1, y, z), (.5, y, -z))
    mesh = skew_tube(*ends, .030, .030, offsets)
    assert_closed_and_outwards(mesh)
    assert len(set(mesh.vertices)) == len(mesh.vertices)
    a = (.1, y + offsets[0], z)
    b = (.5, y + offsets[1], -z)
    unit = tuple((q - p) / math.dist(a, b) for p, q in zip(a, b))
    for point in mesh.vertices:
        # Project onto the true 3D axis, including both signed shifts.
        distance = math.sumprod(unit, (q - p for p, q in zip(a, point)))
        centre = tuple(p + distance * u for p, u in zip(a, unit))
        assert math.dist(point, centre) == pytest.approx(.015)

    # Both ends touch the same 64-sided chords used by the end frames.
    # Each saddle face must lie wholly on one chord facet.
    normals = [(math.cos(t), math.sin(t)) for t in ((i + .5) * math.tau / 64 for i in range(64))]
    flat = .030 * math.cos(math.pi / 64)
    for _, cy, cz in ends:
        caps = 0
        for face in mesh.faces:
            points = [(mesh.vertices[i][1] - cy, mesh.vertices[i][2] - cz) for i in face]
            if all(math.hypot(dy, dz) < .031 for dy, dz in points):
                caps += 1
                error = min(max(abs(dy * m + dz * n - flat) for dy, dz in points) for m, n in normals)
                assert error < 1e-12
        assert caps == len(mesh.vertices) // 4
