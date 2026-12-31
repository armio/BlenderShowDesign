"""Through holes in a round top tie with saddled end posts."""

import math

import pytest

from bsd_library.geometry.fork_frame import open_frame


@pytest.mark.parametrize("sides", [16, 64])
@pytest.mark.parametrize("hole", [.012, .018, .060 * math.sin(math.pi / 16)])
def test_open_frame_holes(sides, hole, assert_closed_and_outwards):
    # Include a drill tangent to the edge between two longitudinal faces.
    x, half, rise, radius, pitch = .670, .240, .124, .030, .200
    args = x, half, rise, radius, sides
    original = open_frame(*args)
    drilled = open_frame(*args, hole=hole, pitch=pitch)
    assert_closed_and_outwards(drilled)
    v = drilled.vertices
    assert v[:len(original.vertices)] == original.vertices
    assert len(v) - sum(map(len, drilled.faces)) // 2 + len(drilled.faces) == -2
    assert len(set(v)) == len(v)

    # The saddles vary with the chord resolution, but the rail itself has
    # 64 facets at both detail levels. Every new point lies on one of them.
    angles = [(i + .5) * math.tau / 64 for i in range(64)]
    normals = [(math.cos(t), math.sin(t)) for t in angles]
    for u, y, z in v[len(original.vertices):]:
        support = max((u - x) * a + (z - rise) * b for a, b in normals)
        assert support == pytest.approx(radius * math.cos(math.pi / 64), abs=1e-11)
        assert math.hypot(u - x, abs(y) - pitch / 2) == pytest.approx(hole / 2)

    edges = {(i, j) for f in drilled.faces for i, j in zip(f, f[1:] + f[:1])}
    for centre in (-pitch / 2, pitch / 2):
        # Each rim is joined directly to its opposite through the rail.
        walls = [(v[i][0], v[i][1]) for i, j in edges
                 if v[i][2] < rise < v[j][2] and v[i][:2] == v[j][:2]
                 and abs(math.hypot(v[i][0] - x, v[i][1] - centre) - hole / 2) < 1e-10]
        assert len(walls) >= 32
        assert (x, centre + hole / 2) in walls and (x, centre - hole / 2) in walls
        assert (x - hole / 2, centre) in walls and (x + hole / 2, centre) in walls


@pytest.mark.parametrize("hole, pitch", [(.01, .01), (.06, .2), (.01, .420), (0., .2), (-.01, .2)])
def test_impossible_drills(hole, pitch):
    with pytest.raises(ValueError):
        open_frame(.1, .24, .124, .03, 64, hole=hole, pitch=pitch)


def test_top_and_bottom_share_matching_stops(assert_closed_and_outwards):
    # The upper and lower facets meet these X positions through different
    # trigonometric expressions. Retain a single top-to-bottom edge there.
    mesh = open_frame(.074, .240, .124, .0201, 64, hole=.012, pitch=.200)
    assert_closed_and_outwards(mesh)
    assert len({tuple(round(c, 11) for c in p) for p in mesh.vertices}) == len(mesh.vertices)
