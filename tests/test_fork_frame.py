"""Invented 240 mm frame on four 60 mm chords."""

import math

import pytest

from bsd_library.geometry.fork_frame import frame


@pytest.mark.parametrize("z", [.120, .144])
def test_crossed_frame_has_four_openings(z, assert_closed_and_outwards):
    mesh = frame(.1, .120, z, .030, .015)
    assert_closed_and_outwards(mesh)
    assert len(set(mesh.vertices)) == len(mesh.vertices)
    # Four through openings give Euler characteristic 2 - 2 * 4.
    edges = sum(map(len, mesh.faces)) // 2
    assert len(mesh.vertices) - edges + len(mesh.faces) == -6
    assert max(abs(x - .1) for x, _, _ in mesh.vertices) == pytest.approx(.015)
    # Inside the central crossing the four coplanar cylinders meet along
    # the two symmetry planes. There are no buried faces between them.
    length = math.hypot(.120, z)
    seams = set()
    for x, u, v in mesh.vertices:
        if math.hypot(u, v) < .050:
            assert u == 0 or v == 0
            across = (abs(u) * z - abs(v) * .120) / length
            assert math.hypot(x - .1, across) == pytest.approx(.015)
            if x == .1:
                seams.add((u, v))
    assert len(seams) == 4


def test_frame_saddles_follow_the_chord_without_crossing_facets():
    mesh = frame(.1, .12, .12, .030, .015)
    normals = [(math.cos(t), math.sin(t)) for t in ((i + .5) * math.tau / 64 for i in range(64))]
    flat = .030 * math.cos(math.pi / 64)
    for cy in (-.12, .12):
        for cz in (-.12, .12):
            # Each face must lie outside the chord. For these cuts there
            # is a chord face plane that separates the whole face.
            saddles = 0
            for face in mesh.faces:
                offsets = [(mesh.vertices[i][1] - cy, mesh.vertices[i][2] - cz) for i in face]
                support = max(min(y * a + z * b for y, z in offsets) for a, b in normals)
                assert support >= flat - 1e-12
                if all(abs(max(y * a + z * b for a, b in normals) - flat) < 1e-12 for y, z in offsets):
                    saddles += 1
            assert saddles > 32

def test_where_rail_and_diagonal_leave_the_chord():
    mesh = frame(.1, .12, .12, .030, .015)
    # Both tubes meet on the 22.5 degree bisector at a chord vertex.
    a = .030 * math.sin(math.pi / 8)
    b = .030 * math.cos(math.pi / 8)
    depth = math.sqrt(.015**2 - a**2)
    for px in (.1 - depth, .1 + depth):
        for py, pz in ((.12 - a, .12 - b), (.12 - b, .12 - a)):
            assert min(math.dist(point, (px, py, pz)) for point in mesh.vertices) < 1e-12
