"""A notched plate around the four 35 mm chords of a 220 mm box."""

import math
from itertools import pairwise

import pytest

from bsd_library.geometry.frame_plate import frame_plate


def _plate(size=.191):
    return frame_plate(.0481728, .185, .0175, .005, size, .145, .145134, .0305)


@pytest.mark.parametrize("overhang", [0, .003, .0175 * math.sin(math.tau / 48), .01237])
def test_frame_plate_is_one_triangulated_annulus(overhang, assert_closed_and_outwards):
    mesh = _plate(.185 + 2 * overhang)
    assert_closed_and_outwards(mesh)
    assert len(set(mesh.vertices)) == len(mesh.vertices)
    # A closed triangulated surface with one through hole has F = 2V.
    assert len(mesh.faces) == 2 * len(mesh.vertices)
    neighbours = [set() for _ in mesh.vertices]
    for a, b, c in mesh.faces:
        neighbours[a].add(b)
        neighbours[b].add(c)
        neighbours[c].add(a)
        (x, y, z), (u, v, w), (p, q, r) = (mesh.vertices[i] for i in (a, b, c))
        if x == u == p:
            # Every triangle on either cut face must point the same way.
            assert ((v - y) * (r - z) - (w - z) * (q - y)) * (x - .0481728) > 0
    seen, todo = set(), {0}
    while todo:
        index = todo.pop()
        seen.add(index)
        todo.update(neighbours[index] - seen)
    assert len(seen) == len(mesh.vertices)


def test_plate_extents_and_rounded_opening():
    mesh = _plate()
    assert sorted({x for x, _, _ in mesh.vertices}) == pytest.approx([.0456728, .0506728])
    assert [max(map(abs, axis)) for axis in zip(*mesh.vertices)][1:] == pytest.approx([.0955, .0955])
    opening = {(abs(y), abs(z)) for _, y, z in mesh.vertices if max(abs(y), abs(z)) < .075}
    assert max(y for y, _ in opening) == pytest.approx(.0725)
    assert max(z for _, z in opening) == pytest.approx(.072567)
    for y, z in opening:
        assert math.hypot(max(y - .042, 0), max(z - .042067, 0)) == pytest.approx(.0305)


def test_notches_follow_the_chord_facets_including_the_two_trimmed_ends():
    mesh = _plate()
    normals = [(math.cos(a), math.sin(a)) for a in ((i + .5) * math.tau / 48 for i in range(48))]
    edges = 0
    for face in mesh.faces:
        for a, b in pairwise((*face, face[0])):
            (x, y, z), (u, v, w) = mesh.vertices[a], mesh.vertices[b]
            if not (x == u and x < .0481728 and a < b and min(abs(y), abs(z), abs(v), abs(w)) >= .074):
                continue
            # A line segment can meet the circle at both ends and still cut
            # through the prism. Its midpoint must sit on the same facet.
            for s, t in ((y, z), (v, w), ((y + v) / 2, (z + w) / 2)):
                dy, dz = abs(s) - .0925, abs(t) - .0925
                support = max(dy * ny + dz * nz for ny, nz in normals)
                assert support == pytest.approx(.0175 * math.cos(math.pi / 48), abs=1e-12)
            edges += 1
    assert edges == 4 * 16
