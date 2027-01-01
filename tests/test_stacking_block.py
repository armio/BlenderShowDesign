"""A bevelled seat and two pairs of saddles on a fictional box."""

import math
from dataclasses import replace
from itertools import pairwise

import pytest

from bsd_library.geometry.mesh import bounds
from bsd_library.geometry.stacking_block import stacking_block


@pytest.fixture
def block_series(fixture_catalog):
    series = next(s for s in fixture_catalog.series if s.id == "test.boxb")
    sizes = dict(height=280, chord_od=60, stack_width=56, stack_depth=51, stack_plate=7,
                 stack_lip=2, stack_foot=18, stack_bevel=8,
                 stack_hole_pitch=150, stack_hole=10, stack_countersink=20, stack_sink_depth=6)
    return replace(series, **{k: replace(series.width, value=v) for k, v in sizes.items()})


@pytest.mark.parametrize("simple", [False, True])
def test_bevel_meets_the_block_without_a_buried_face(block_series, simple, assert_closed_and_outwards):
    mesh = stacking_block(block_series, .16, simple)
    assert_closed_and_outwards(mesh)
    assert len(set(mesh.vertices)) == len(mesh.vertices)
    lo, hi = bounds(mesh)
    assert lo == pytest.approx((.132, -.122, -.191))
    assert hi == pytest.approx((.188, .122, -.126))
    shoulder = .119 - math.sqrt(.030**2 - .023**2)
    for height, width in [(-.126, shoulder - .008), (-.133, shoulder), (-.191, .09)]:
        points = [(x, y) for x, y, z in mesh.vertices if math.isclose(z, height)]
        for x in (.132, .188):
            for y in (-width, width):
                assert any(point == pytest.approx((x, y)) for point in points)
        assert max(abs(y) for _, y in points) == pytest.approx(width)
    floors = [f for f in mesh.faces if all(math.isclose(mesh.vertices[i][2], -.133) for i in f)]
    assert len(floors) == (0 if simple else 2)
    for face in floors:
        assert all(math.isclose(math.hypot(mesh.vertices[i][0] - .16, abs(mesh.vertices[i][1]) - .075), .005)
                   for i in face)


@pytest.mark.parametrize("pitch", [54, 150, 162])
def test_two_blind_countersinks_have_a_taper_straight_sides_and_clear_mouths(
        block_series, pitch, assert_closed_and_outwards):
    series = replace(block_series, stack_hole_pitch=replace(block_series.stack_hole_pitch, value=pitch))
    mesh = stacking_block(series, .42, False)
    assert_closed_and_outwards(mesh)
    assert len(set(mesh.vertices)) == len(mesh.vertices)
    assert len(mesh.vertices) - sum(map(len, mesh.faces)) // 2 + len(mesh.faces) == 2
    for centre in (-pitch / 2000, pitch / 2000):
        for level, radius in ((-.126, .010), (-.132, .005), (-.133, .005)):
            ring = [(x, y) for x, y, z in mesh.vertices if math.isclose(z, level)
                    and math.isclose(math.hypot(x - .42, y - centre), radius)]
            assert len(ring) == 32
    # The top triangles cover exactly the plate minus both polygonal openings.
    area = 0
    for face in mesh.faces:
        if all(math.isclose(mesh.vertices[i][2], -.126) for i in face):
            (a, b, _), (c, d, _), (e, f, _) = (mesh.vertices[i] for i in face)
            signed = ((c - a) * (f - b) - (d - b) * (e - a)) / 2
            assert signed > 0
            area += signed
    half = .119 - math.sqrt(.030**2 - .023**2) - .008
    assert area == pytest.approx(.056 * 2 * half - 32 * .010**2 * math.sin(math.tau / 32))
    assert stacking_block(series, .42, True) == stacking_block(block_series, .42, True)


@pytest.mark.parametrize("simple,sides", [(True, 16), (False, 64)])
def test_both_saddles_clear_the_chords_at_every_facet(block_series, simple, sides):
    mesh = stacking_block(block_series, .42, simple)
    normals = [(math.sin(a), math.cos(a)) for a in ((i + .5) * math.tau / sides for i in range(sides))]
    apothem = .030 * math.cos(math.pi / sides)
    lower = upper = 0
    for face in mesh.faces:
        for a, b in pairwise((*face, face[0])):
            (x, y, z), (u, v, w) = mesh.vertices[a], mesh.vertices[b]
            if a > b or x != u or x > .42 or min(y, v) < .09 - 1e-10:
                continue
            for j, k in ((y, z), (v, w), ((y + v) / 2, (z + w) / 2)):
                def support(centre):
                    return max((j - .12) * ny + (k - centre) * nz for ny, nz in normals)

                assert min(support(-.11), support(-.173)) >= apothem - 1e-12
                if min(z, w) >= -.173 and max(z, w) <= -.143:
                    assert support(-.173) == pytest.approx(apothem, abs=1e-12)
                    lower += 1
                if math.isclose(support(-.11), apothem):
                    upper += 1
    assert lower >= 3 * sides // 4
    assert upper > 0
    # The upper scallop starts half a lip inboard of the chord centre.
    arc = [(y, z) for x, y, z in mesh.vertices if x < .42 and .10 < y < .119 and -.14 < z < -.133]
    assert arc
    for y, z in arc:
        assert math.hypot(y - .119, z + .11) == pytest.approx(.030)
