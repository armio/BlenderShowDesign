import dataclasses
import itertools
import math
import os
import subprocess
import sys
from pathlib import Path

import pytest

from bsd_library.geometry.mesh import (MeshData, bolt_places, bounds, box, clip_outline, corner_holes, corner_parts,
                                      corner_plate, corner_spans, digest, hole_inside, merge, plate_part, tube)
from bsd_library.geometry.truss_box import generate_straight

SRC = Path(__file__).parent.parent / "src"


def test_tube_along_x_has_exact_bounds():
    lo, hi = bounds(tube((0, 0, 0), (2, 0, 0), 0.05, 12))
    assert lo == pytest.approx((0, -0.025, -0.025), abs=1e-9) and hi == pytest.approx((2, 0.025, 0.025), abs=1e-9)


def test_tube_rejects_sides_not_multiple_of_four():
    with pytest.raises(ValueError): tube((0, 0, 0), (1, 0, 0), 0.05, 6)


def test_digest_is_stable_and_sensitive():
    a = tube((0, 0, 0), (1, 0, 0), 0.05, 8)
    assert digest(a) == digest(tube((0, 0, 0), (1, 0, 0), 0.05, 8)) and len(digest(a)) == 8
    assert digest(a) != digest(tube((0, 0, 0), (1.001, 0, 0), 0.05, 8))


def _shifted(mesh, by):
    """`mesh` with every coordinate moved by `by`, its faces untouched."""
    return MeshData(tuple(tuple(c + by for c in vertex) for vertex in mesh.vertices), mesh.faces)


def test_digest_changes_when_only_a_face_changes():
    a = box((0, 0, 0), (1, 1, 1))
    first, *rest = a.faces
    turned = dataclasses.replace(a, faces=(first[1:] + first[:1], *rest))
    assert digest(a) != digest(turned)


def test_digest_rounds_coordinates_to_a_micrometre():
    a = box((0, 0, 0), (1, 1, 1))
    assert digest(a) == digest(_shifted(a, 0.4e-6)) == digest(_shifted(a, -0.4e-6))
    assert digest(a) != digest(_shifted(a, 2e-6))


def test_digest_does_not_depend_on_the_hash_seed(fixtures_dir):
    code = (
        "import sys\n"
        "from pathlib import Path\n"
        "from bsd_library.geometry.mesh import digest\n"
        "from bsd_library.geometry.truss_box import generate_straight\n"
        "from bsd_library.load import load_catalog\n"
        "product = next(p for p in load_catalog(Path(sys.argv[1])).products if p.id == 'test.box.3000')\n"
        "print(digest(generate_straight(product).standard))\n"
    )
    digests = [
        subprocess.run(
            [sys.executable, "-c", code, str(fixtures_dir)],
            env={**os.environ, "PYTHONHASHSEED": seed, "PYTHONPATH": str(SRC)},
            capture_output=True, text=True, check=True,
        ).stdout
        for seed in ("1", "2")
    ]
    assert digests[0] == digests[1] and len(digests[0].strip()) == 8


def test_box_has_eight_vertices_and_six_quads():
    mesh = box((-1, 2, 3), (4, 6, 9))
    assert len(mesh.vertices) == 8 and [len(face) for face in mesh.faces] == [4] * 6
    assert bounds(mesh) == ((-1, 2, 3), (4, 6, 9))


@pytest.mark.parametrize(
    "mesh",
    [
        tube((0, 0, 0), (2, 0, 0), 0.05, 12),
        tube((0, 0, 0), (0, -1, 0), 0.05, 4),
        tube((1, 2, 3), (2, 0, 4), 0.05, 8),
        box((-1, 2, 3), (4, 6, 9)),
        merge([tube((0, 0, 0), (2, 0, 0), 0.05, 12), box((3, 0, 0), (4, 1, 1))]),
    ],
    ids=["tube-x", "tube-y", "tube-skew", "box", "merge"],
)
def test_primitives_are_closed_and_wound_outwards(assert_closed_and_outwards, mesh):
    assert_closed_and_outwards(mesh)


@pytest.mark.parametrize("diagonal_faces", ["all", "sides", "top-bottom"])
def test_straight_meshes_are_closed_and_wound_outwards(
        assert_closed_and_outwards, fixture_catalog, diagonal_faces):
    product = next(p for p in fixture_catalog.products if p.id == "test.box.3000")
    series = dataclasses.replace(product.series, diagonal_faces=diagonal_faces)
    g = generate_straight(dataclasses.replace(product, series=series))
    assert_closed_and_outwards(g.standard)
    assert_closed_and_outwards(g.simple)


def test_merge_keeps_every_vertex_and_face_and_offsets_the_second():
    a, b = box((0, 0, 0), (1, 1, 1)), tube((2, 0, 0), (3, 0, 0), 0.05, 4)
    merged = merge([a, b])
    assert merged.vertices == a.vertices + b.vertices
    assert merged.faces == a.faces + tuple(tuple(i + len(a.vertices) for i in face) for face in b.faces)


# A plate of four corner parts.

# Invented: a section 300 mm square, chords of 50 mm, parts that reach 140 mm. K is where a part's cut corner ends.
K = 0.0896446609
PARTS = (
    ((-K, -0.125), (-0.01, -0.125), (-0.125, -0.01), (-0.125, -K)),
    ((0.125, -K), (0.125, -0.01), (0.01, -0.125), (K, -0.125)),
    ((K, 0.125), (0.01, 0.125), (0.125, 0.01), (0.125, K)),
    ((-0.125, K), (-0.125, 0.01), (-0.01, 0.125), (-K, 0.125)),
)
FAR = ((-1.0, -1.0, -1.0), (1.0, 1.0, 1.0))
# Cubic metres of a part, 10 mm thick: whole, with one hole, with two.
PART_VOLUME, ONE_HOLE_VOLUME, TWO_HOLE_VOLUME = 5.9875e-5, 5.8064806640e-5, 5.6254613280e-5


def _part():
    return corner_parts(0.3, 0.3, 0.05, 0.14)[0]


def _near(points, expected):
    return len(points) == len(expected) and all(
        got == pytest.approx(want, rel=0, abs=1e-9) for got, want in zip(points, expected))


def _turned(points):
    """The ring of points, started at its smallest one."""
    start = min(range(len(points)), key=lambda i: tuple(round(c, 6) for c in points[i]))
    return points[start:] + points[:start]


def _area(outline):
    return sum(a[0] * b[1] - b[0] * a[1] for a, b in zip(outline, outline[1:] + outline[:1])) / 2


def _volume(mesh):
    volume = 0.0
    for face in mesh.faces:
        p0 = mesh.vertices[face[0]]
        for i, j in zip(face[1:], face[2:]):
            p1, p2 = mesh.vertices[i], mesh.vertices[j]
            cross = (p1[1] * p2[2] - p1[2] * p2[1], p1[2] * p2[0] - p1[0] * p2[2], p1[0] * p2[1] - p1[1] * p2[0])
            volume += math.sumprod(p0, cross) / 6
    return volume


def _around(mesh, axis, place, radius=0.008):
    """The vertices that are `radius` from the line along `axis` through `place` of the two other axes."""
    first, second = (k for k in range(3) if k != axis)
    return [v for v in mesh.vertices if abs(math.hypot(v[first] - place[0], v[second] - place[1]) - radius) < 1e-9]


def test_the_outlines_of_the_four_corner_parts():
    parts = corner_parts(0.3, 0.3, 0.05, 0.14)
    assert len(parts) == 4 and all(_near(got, want) for got, want in zip(parts, PARTS))
    wide = corner_parts(0.3, 0.26, 0.05, 0.12)
    assert _near(wide[0], ((-K, -0.105), (-0.03, -0.105), (-0.125, -0.01), (-0.125, -0.0696446609)))
    assert all(_area(outline) > 0 for outline in parts + wide)
    last, first = parts[0][-1], parts[0][0]
    corner = (-0.125, -0.125)
    cross = (first[0] - last[0]) * (corner[1] - last[1]) - (first[1] - last[1]) * (corner[0] - last[0])
    assert abs(cross) / math.dist(last, first) == pytest.approx(0.025, abs=1e-9)
    assert _near(corner_spans(0.3, 0.05, 0.14), ((-0.125, -0.01), (0.01, 0.125)))


def test_the_holes_of_a_part_lie_side_by_side_along_level():
    outer = ((-0.09, -0.09), (0.09, -0.09), (0.09, 0.09), (-0.09, 0.09))
    for up, inner in ((1, ((-0.07, -0.09), (0.07, -0.09), (0.07, 0.09), (-0.07, 0.09))),
                      (0, ((-0.09, -0.07), (0.09, -0.07), (0.09, 0.07), (-0.09, 0.07)))):
        holes = corner_holes(up, 0.18, 0.14)
        assert len(holes) == 4 and all(_near(got, pair) for got, pair in zip(holes, zip(outer, inner)))
    assert corner_holes(1, 0.18) == tuple((place,) for place in bolt_places(0.18))


def test_a_hole_lies_inside_an_outline_only_clear_of_every_edge():
    part = _part()
    assert hole_inside((-0.09, -0.09), 0.016, part) and hole_inside((-0.09, -0.09), 0.0489, part)
    assert not hole_inside((-0.09, -0.09), 0.0491, part)
    assert not hole_inside((0.09, 0.09), 0.016, part)
    square = ((0.0, 0.0), (0.04, 0.0), (0.04, 0.04), (0.0, 0.04))
    assert hole_inside((0.02, 0.02), 0.0399, square) and not hole_inside((0.02, 0.02), 0.04, square)
    # Clear of the edges, but by less than 1e-9.
    assert not hole_inside((0.02, 0.02), 0.04 - 1e-9, square)


def test_a_hole_is_not_inside_an_outline_with_an_edge_of_no_length():
    square = ((0.0, 0.0), (0.04, 0.0), (0.04, 0.04), (0.0, 0.04))
    assert hole_inside((0.02, 0.02), 0.016, square)
    assert not hole_inside((0.02, 0.02), 0.016, square[:2] + square[1:])


def test_an_outline_is_cut_off_at_a_box():
    part = _part()
    for side in (1.0, 0.15):
        assert clip_outline(part, ((-side, side), (-side, side))) == part
    far = (-1.0, 1.0)
    cases = (
        (((-1.0, -0.08), far), ((-K, -0.125), (-0.08, -0.125), (-0.08, -0.055), (-0.125, -0.01), (-0.125, -K))),
        ((far, (-0.1, 1.0)), ((-0.035, -0.1), (-0.125, -0.01), (-0.125, -K), (-0.1146446609, -0.1))),
    )
    for rect, expected in cases:
        assert _near(_turned(clip_outline(part, rect)), _turned(expected))
    corner = clip_outline(part, ((part[0][0], 1.0), far))
    assert len(corner) == 3 and all(math.dist(a, b) > 1e-9 for a, b in itertools.combinations(corner, 2))
    assert clip_outline(part, (far, (-1.0, -0.125))) == ()
    assert clip_outline(part, ((0.0, 1.0), far)) == ()


@pytest.mark.parametrize("axis", [0, 1, 2])
@pytest.mark.parametrize("index", [0, 1, 2, 3])
def test_a_part_is_closed_and_has_its_volume(assert_closed_and_outwards, axis, index):
    outline = corner_parts(0.3, 0.3, 0.05, 0.14)[index]
    place = bolt_places(0.18)[index]
    for hole, counts, volume in ((None, (8, 6), PART_VOLUME), ((place, 0.016), (40, 36), ONE_HOLE_VOLUME)):
        mesh = plate_part(axis, (0.2, 0.21), outline, hole)
        assert (len(mesh.vertices), len(mesh.faces)) == counts
        assert _volume(mesh) == pytest.approx(volume, rel=0, abs=1e-11)
        assert all(min(abs(v[axis] - 0.2), abs(v[axis] - 0.21)) < 1e-9 for v in mesh.vertices)
        assert len(_around(mesh, axis, place)) == (16 if hole else 0)
        assert_closed_and_outwards(mesh)


def test_a_ray_that_meets_a_corner_makes_no_second_point(assert_closed_and_outwards):
    square = ((-0.02, -0.02), (0.02, -0.02), (0.02, 0.02), (-0.02, 0.02))
    mesh = plate_part(0, (0.0, 0.01), square, ((0.0, 0.0), 0.016))
    assert (len(mesh.vertices), len(mesh.faces)) == (32, 32)
    assert _volume(mesh) == pytest.approx(1.6e-5 - 1.810193360e-6, rel=0, abs=1e-11)
    assert_closed_and_outwards(mesh)


def _plate(axis, up, **holes):
    return list(corner_plate(axis, (0.2, 0.21), 0.3, 0.3, 0.05, 0.14, *FAR, up, **holes))


@pytest.mark.parametrize("axis", [0, 1, 2])
@pytest.mark.parametrize("up", [0, 1])
def test_a_plate_of_corner_parts_across_each_axis(assert_closed_and_outwards, axis, up):
    bolts = (0.18, 0.016)
    for holes, count, volume in (({}, 4, 4 * PART_VOLUME), ({"bolts": bolts}, 4, 4 * ONE_HOLE_VOLUME),
                                 ({"bolts": bolts, "inner": 0.14}, 8, 4 * TWO_HOLE_VOLUME)):
        meshes = _plate(axis, up, **holes)
        assert len(meshes) == count
        assert sum(map(_volume, meshes)) == pytest.approx(volume, rel=0, abs=1e-11)
        for mesh in meshes:
            assert_closed_and_outwards(mesh)
    places = [place for part in corner_holes(up, 0.18, 0.14) for place in part]
    holed = _plate(axis, up, bolts=bolts, inner=0.14)
    level = [k for k in range(3) if k != axis][1 - up]
    for place in places:
        assert len(_around(merge(holed), axis, place)) == 16
    for value in (-0.08, 0.08):
        assert any(abs(v[level] - value) < 1e-9 for v in merge(holed).vertices)
    assert len(_plate(axis, up, inner=0.14)) == 4
    for meshes, expected in ((holed, places), (_plate(axis, up, bolts=bolts), bolt_places(0.18))):
        assert [[len(_around(mesh, axis, place)) for place in expected] for mesh in meshes] == [
            [16 if i == number else 0 for i in range(len(expected))] for number in range(len(meshes))]


def _cut(lo=None, hi=None):
    """The meshes of the plate across x from 0 to 10 mm, with two holes a part, cut off at a box."""
    return list(corner_plate(0, (0.0, 0.01), 0.3, 0.3, 0.05, 0.14, lo or FAR[0], hi or FAR[1], 1,
                             (0.18, 0.016), 0.14))


def _runs(mesh, axis):
    values = [v[axis] for v in mesh.vertices]
    return min(values), max(values)


@pytest.mark.parametrize(("y", "count", "high"), [
    (0.095, 8, [(10, 0.08, 0.095), (10, 0.08, 0.095), (38, 0.01, 0.08), (38, 0.01, 0.08)]),
    (0.0781, 6, [(38, 0.01, None), (38, 0.01, None)]),
    (0.078, 6, [(6, 0.01, None), (6, 0.01, None)]),
    (0.075, 6, [(6, 0.01, None), (6, 0.01, None)]),
    (0.005, 4, []),
])
def test_a_plate_of_corner_parts_is_cut_off_at_the_box(assert_closed_and_outwards, y, count, high):
    meshes = _cut(hi=(1.0, y, 1.0))
    assert len(meshes) == count
    low_side = [mesh for mesh in meshes if _runs(mesh, 1)[1] < 0]
    assert sorted(len(mesh.vertices) for mesh in low_side) == [38, 38, 42, 42]
    found = sorted((len(mesh.vertices), *_runs(mesh, 1)) for mesh in meshes if _runs(mesh, 1)[1] > 0)
    assert [(n, round(a, 9)) for n, a, _ in found] == [(n, a) for n, a, _ in sorted(high, key=lambda h: h[:2])]
    for _, _, b in found:
        assert b <= y + 1e-9
    if y == 0.095:
        assert [round(b, 9) for _, _, b in found] == [0.095, 0.095, 0.08, 0.08]
    if y == 0.075:
        for mesh in meshes:
            if _runs(mesh, 1)[1] > 0:
                assert _volume(mesh) == pytest.approx(21125e-9, rel=0, abs=1e-11)
    for mesh in meshes:
        assert_closed_and_outwards(mesh)


def test_a_plate_of_corner_parts_is_cut_off_along_its_thickness(assert_closed_and_outwards):
    assert _cut(hi=(-0.5, 1.0, 1.0)) == []
    for cut, ends in ((_cut(hi=(0.004, 1.0, 1.0)), (0.0, 0.004)), (_cut(lo=(0.004, -1.0, -1.0)), (0.004, 0.01))):
        assert len(cut) == 8
        for mesh in cut:
            assert _runs(mesh, 0) == pytest.approx(ends, rel=0, abs=1e-9)
            assert_closed_and_outwards(mesh)


# Each row: the box's corner that is moved, the axis and the place; then the two outer and the two inner cells beside
# the cut, as (vertices, from, to, volume) on that axis; None where the text gives none.
@pytest.mark.parametrize(("end", "axis", "place", "outer", "inner"), [
    (0, 2, -0.095, (10, -0.095, -0.01, None), (6, -0.095, -0.055, 8000e-9)),
    (0, 2, -0.1, (40, -0.1, -0.01, 2.8028641405e-5), (36, -0.1, -0.055, 8.31480664e-6)),
    (1, 2, 0.1, (40, 0.01, 0.1, 2.8028641405e-5), (36, 0.055, 0.1, 8.31480664e-6)),
    (0, 1, -0.095, (10, -0.095, -0.08, None), (38, -0.08, -0.01, None)),
])
def test_the_other_sides_of_the_box_cut_the_parts_beside_them(
        assert_closed_and_outwards, end, axis, place, outer, inner):
    box_ = [list(FAR[0]), list(FAR[1])]
    box_[end][axis] = place
    meshes = _cut(tuple(box_[0]), tuple(box_[1]))
    assert len(meshes) == 8
    sign = -1 if end == 0 else 1
    beside = [mesh for mesh in meshes if sign * sum(_runs(mesh, axis)) > 0]
    away = [mesh for mesh in meshes if sign * sum(_runs(mesh, axis)) < 0]
    assert [len(mesh.vertices) for mesh in away] == [42, 38, 42, 38]
    # Of each part the cell of the outer hole comes first.
    for (count, low, high, volume), cells_ in ((outer, beside[0::2]), (inner, beside[1::2])):
        assert len(cells_) == 2
        for mesh in cells_:
            assert len(mesh.vertices) == count
            assert _runs(mesh, axis) == pytest.approx((low, high), rel=0, abs=1e-9)
            if volume is not None:
                assert _volume(mesh) == pytest.approx(volume, rel=0, abs=1e-11)
    for mesh in meshes:
        assert_closed_and_outwards(mesh)


def test_nothing_and_slivers_are_left_of_no_outline():
    part = _part()
    far = (-1.0, 1.0)
    assert clip_outline((), (far, far)) == () and not hole_inside((0.0, 0.0), 0.016, ())
    # Three corners or more, but no wider than the noise of the arithmetic along one direction.
    assert clip_outline(part, ((-1.0, -0.125 + 9e-10), far)) == ()
    assert clip_outline(part, (far, (-1.0, -0.125 + 9e-10))) == ()
    assert clip_outline(part, ((-1.0, -0.125 + 5e-9), far)) != ()
    assert clip_outline(part, ((0.5, -0.5), far)) == ()
    assert _cut(hi=(5e-10, 1.0, 1.0)) == []
