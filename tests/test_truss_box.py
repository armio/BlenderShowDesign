import collections
import dataclasses
import itertools
import math
import random

import pytest

from bsd_library.geometry import frame_inset, generate, joint_turns, panel_count, rectangle, size_errors
from bsd_library.geometry.mesh import CORNERS_OF_SECTION, MeshData, _beside, bounds, corner_plate, digest, long_edge_depth
from bsd_library.geometry.truss_box import BRACE_SIDES, CHORD_SIDES, _distance, generate_straight


def _product(catalog):
    return next(p for p in catalog.products if p.id == "test.box.3000")


def test_straight_matches_record(fixture_catalog):
    product = _product(fixture_catalog)
    g = generate_straight(product)
    assert size_errors(g) == []
    assert g.expected_lo == pytest.approx((0, -0.15, -0.15), abs=1e-9) and g.expected_hi == pytest.approx((3, 0.15, 0.15), abs=1e-9)
    for i in (0, 1):
        assert bounds(g.simple)[i] == pytest.approx(g.expected_lo if i == 0 else g.expected_hi, abs=1e-9)
        assert bounds(g.standard)[i] == pytest.approx(bounds(g.simple)[i], abs=1e-9)
    assert len(g.simple.faces) < len(g.standard.faces) / 4


def test_centre_line_sizes_grow_the_box_by_one_chord(fixture_catalog):
    product = _product(fixture_catalog)
    centres = dataclasses.replace(product, series=dataclasses.replace(product.series, cross_section_reference="centres"))
    g = generate_straight(centres)
    assert size_errors(g) == [] and g.expected_hi == pytest.approx((3, 0.175, 0.175), abs=1e-9)


def test_straight_connections_and_symbol(fixture_catalog):
    product = _product(fixture_catalog)
    g = generate_straight(product)
    assert [(c.name, c.pos, c.dir, c.up) for c in g.connections] == [
        ("end_a", (0.0, 0.0, 0.0), (-1.0, 0.0, 0.0), (0.0, 0.0, 1.0)),
        ("end_b", (3.0, 0.0, 0.0), (1.0, 0.0, 0.0), (0.0, 0.0, 1.0))]
    assert [c for point in g.symbol[0] for c in point] == pytest.approx([0, -0.15, 3, -0.15, 3, 0.15, 0, 0.15, 0, -0.15], abs=1e-9)


def test_estimates_are_named(fixture_catalog):
    product = _product(fixture_catalog)
    assert generate_straight(product).estimated == ("brace_panels", "frame_layout")
    assert generate_straight(dataclasses.replace(product, brace_panels=6)).estimated == ("frame_layout",)
    unknown = dataclasses.replace(product, series=dataclasses.replace(product.series, diagonal_faces=None))
    assert generate_straight(unknown).estimated == ("brace_panels", "diagonal_faces", "frame_layout")


def test_diagonals_only_on_the_side_faces(fixture_catalog):        # 10 panels, so 9 straight members on top
    product = _product(fixture_catalog)
    sides = dataclasses.replace(product, series=dataclasses.replace(product.series, diagonal_faces="sides"))
    g, full = generate_straight(sides), generate_straight(product)
    assert size_errors(g) == [] and len(g.standard.faces) < len(full.standard.faces) and len(full.symbol) == 4
    assert len(g.symbol) == 3 + 9 and all(len(line) == 2 and line[0][0] == line[1][0] for line in g.symbol[3:])


def test_same_record_same_mesh(fixture_catalog):
    product = _product(fixture_catalog)
    assert digest(generate_straight(product).standard) == digest(generate_straight(product).standard)


def test_size_errors_catches_two_millimetres(fixture_catalog):
    product = _product(fixture_catalog)
    g = generate_straight(product)
    bad = dataclasses.replace(g, expected_hi=(g.expected_hi[0] + 0.002, g.expected_hi[1], g.expected_hi[2]))
    assert size_errors(bad) != []


MESHES = ("standard", "simple")


def _moved(mesh, axis, end, by):
    """`mesh` with its min (end 0) or max (end 1) side on one axis moved outwards by `by` metres."""
    side = bounds(mesh)[end][axis]
    step = by if end else -by
    return MeshData(
        tuple(
            tuple(c + step if k == axis and math.isclose(c, side, abs_tol=1e-9) else c for k, c in enumerate(vertex))
            for vertex in mesh.vertices
        ),
        mesh.faces,
    )


def _with_coordinate(mesh, value):
    """`mesh` with one coordinate of its last vertex replaced."""
    *rest, (x, _, z) = mesh.vertices
    return MeshData((*rest, (x, value, z)), mesh.faces)


@pytest.mark.parametrize("name", MESHES)
def test_size_errors_reports_a_mesh_without_vertices(fixture_catalog, name):
    g = generate_straight(_product(fixture_catalog))
    errors = size_errors(dataclasses.replace(g, **{name: MeshData((), ())}))
    assert len(errors) == 1 and errors[0].startswith(f"{name} mesh:") and "no vertices" in errors[0]


@pytest.mark.parametrize("value", [math.nan, math.inf, -math.inf])
@pytest.mark.parametrize("name", MESHES)
def test_size_errors_reports_a_coordinate_that_is_not_finite(fixture_catalog, name, value):
    g = generate_straight(_product(fixture_catalog))
    errors = size_errors(dataclasses.replace(g, **{name: _with_coordinate(getattr(g, name), value)}))
    assert len(errors) == 1 and errors[0].startswith(f"{name} mesh:") and "finite" in errors[0]


@pytest.mark.parametrize("end", [0, 1], ids=["min", "max"])
@pytest.mark.parametrize("axis", [0, 1, 2], ids=["x", "y", "z"])
@pytest.mark.parametrize("name", MESHES)
def test_size_errors_allows_one_millimetre_and_no_more(fixture_catalog, name, axis, end):
    g = generate_straight(_product(fixture_catalog))
    mesh = getattr(g, name)
    assert size_errors(dataclasses.replace(g, **{name: _moved(mesh, axis, end, 0.001)})) == []
    assert size_errors(dataclasses.replace(g, **{name: _moved(mesh, axis, end, 0.00101)})) != []


@pytest.mark.parametrize("end", [0, 1], ids=["min", "max"])
@pytest.mark.parametrize("axis", [0, 1, 2], ids=["x", "y", "z"])
@pytest.mark.parametrize("name", MESHES)
def test_size_errors_checks_every_side_of_both_meshes(fixture_catalog, name, axis, end):
    g = generate_straight(_product(fixture_catalog))
    bad = dataclasses.replace(g, **{name: _moved(getattr(g, name), axis, end, 0.002)})
    errors = size_errors(bad)
    assert len(errors) == 1 and errors[0].startswith(f"{name} mesh: {'xyz'[axis]} {('min', 'max')[end]} ")


# test.box.3000: 3 m long, 300 mm square outside, 50 mm chords and 25 mm braces.
NODE_START, NODE_END = 0.0125, 2.9875
CHORD_YZ = 0.125


def _nodes(panels):
    return [NODE_START + i * (NODE_END - NODE_START) / panels for i in range(panels + 1)]


def _segment(p0, p1):
    """A centre line, the same whichever end is given first."""
    return frozenset(tuple(round(c, 6) for c in point) for point in (p0, p1))


def _brace_lines(mesh):
    """The centre line of every 8-sided tube in `mesh`, read from the centres of its two end caps."""
    shell = list(range(len(mesh.vertices)))

    def root(i):
        while shell[i] != i:
            i = shell[i]
        return i

    for face in mesh.faces:
        for i in face[1:]:
            shell[root(i)] = root(face[0])
    ends = collections.defaultdict(list)
    for face in mesh.faces:
        if len(face) == 8:
            centre = tuple(sum(axis) / 8 for axis in zip(*(mesh.vertices[i] for i in face)))
            ends[root(face[0])].append(centre)
    return collections.Counter(_segment(*pair) for pair in ends.values())


@pytest.mark.parametrize(
    ("diagonal_faces", "with_diagonals"),
    [("all", {"top", "bottom", "left", "right"}), ("sides", {"left", "right"}), ("top-bottom", {"top", "bottom"})],
)
def test_the_mesh_braces_the_faces_the_series_names(fixture_catalog, diagonal_faces, with_diagonals):
    product = _product(fixture_catalog)
    series = dataclasses.replace(product.series, diagonal_faces=diagonal_faces)
    g = generate_straight(dataclasses.replace(product, series=series))
    s, nodes = CHORD_YZ, _nodes(10)
    # Each face's two chords as (y, z), the one with the lower y or z first.
    faces = {
        "top": ((-s, s), (s, s)),
        "bottom": ((-s, -s), (s, -s)),
        "left": ((-s, -s), (-s, s)),
        "right": ((s, -s), (s, s)),
    }
    expected = []
    for name, chords in faces.items():
        for x in (NODE_START, NODE_END):
            expected.append(_segment((x, *chords[0]), (x, *chords[1])))
        if name in with_diagonals:
            # Even diagonals leave the lower chord and odd ones return to it, so neighbours lean opposite ways.
            expected += [_segment((nodes[i], *chords[i % 2]), (nodes[i + 1], *chords[1 - i % 2])) for i in range(10)]
        else:
            expected += [_segment((x, *chords[0]), (x, *chords[1])) for x in nodes[1:-1]]
    assert _brace_lines(g.standard) == collections.Counter(expected)


def test_simple_is_four_square_chords(fixture_catalog):
    g = generate_straight(_product(fixture_catalog))
    assert len(g.simple.vertices) == 4 * 2 * 4 and len(g.simple.faces) == 4 * (4 + 2)


def test_explicit_brace_panels_shape_the_mesh_and_the_symbol(fixture_catalog):
    product = _product(fixture_catalog)
    given, default = generate_straight(dataclasses.replace(product, brace_panels=6)), generate_straight(product)
    assert "brace_panels" not in given.estimated and "brace_panels" in default.estimated
    for g, panels in ((given, 6), (default, 10)):
        # Four faces of diagonals and two end frames of four members.
        assert sum(_brace_lines(g.standard).values()) == 4 * panels + 8
        assert [x for x, _ in g.symbol[3]] == pytest.approx(_nodes(panels), abs=1e-9)


def test_symbol_inner_edges_are_the_inner_sides_of_the_chords(fixture_catalog):
    g = generate_straight(_product(fixture_catalog))
    edges = sorted(g.symbol[1:3], key=lambda line: line[0][1])
    for line, y in zip(edges, (-0.1, 0.1)):
        assert [c for point in line for c in point] == pytest.approx([0, y, 3, y], abs=1e-9)


# How many ways round a joint fits.

def _sized(product, width, height, reference="outside"):
    series = product.series
    return dataclasses.replace(product, series=dataclasses.replace(
        series, cross_section_reference=reference, width=dataclasses.replace(series.width, value=width),
        height=dataclasses.replace(series.height, value=height)))


@pytest.mark.parametrize(("width", "height", "turns"), [
    (300.0, 300.0, 4), (300.0, 300.09, 4), (300.09, 300.0, 4), (300.0, 300.11, 2), (300.11, 300.0, 2), (520.0, 300.0, 2),
])
@pytest.mark.parametrize("reference", ["outside", "centres"])
@pytest.mark.parametrize("ident", ["test.box.3000", "test.box.c3"])
def test_a_square_section_joins_at_four_turns_and_any_other_at_two(
        fixture_catalog, ident, reference, width, height, turns):
    product = next(p for p in fixture_catalog.products if p.id == ident)
    g = generate(_sized(product, width, height, reference))
    assert g.connections and [c.turns for c in g.connections] == [turns] * len(g.connections)


# The spacing the maker draws.

def _series(product, **changes):
    return dataclasses.replace(product, series=dataclasses.replace(product.series, **changes))


def _mm(product, value):
    """A quantity of `value` millimetres."""
    return dataclasses.replace(product.series.brace_od, value=value)


@pytest.mark.parametrize(("pitch", "panels"), [(500.0, 6), (400.0, 8), (2000.0, 2), (1200.0, 3), (6000.0, 1),
                                               (90000.0, 1)])
def test_brace_pitch_counts_the_panels_of_the_length_with_halves_going_up(fixture_catalog, pitch, panels):
    product = _product(fixture_catalog)                        # 3000 mm: 400 gives 7.5 and 1200 gives 2.5
    g = generate_straight(_series(product, brace_pitch=_mm(product, pitch)))
    assert [x for x, _ in g.symbol[3]] == pytest.approx(_nodes(panels), abs=1e-9)
    assert g.estimated == ("brace_panels", "frame_layout")


def test_estimated_boundaries_override_pitch_and_keep_the_count_estimated(fixture_catalog):
    p = _product(fixture_catalog)
    p = _series(p, brace_pitch=_mm(p, 500))
    p = dataclasses.replace(p, brace_panels=None, panel_nodes=(120, 1300, 2870), not_published=("brace_panels",))
    g = generate_straight(p)
    assert {"panel_nodes", "brace_panels"} <= set(g.estimated)
    assert [x for x, _ in g.symbol[3]] == pytest.approx([.12, 1.3, 2.87])


def test_recorded_brace_panels_win_over_the_pitch(fixture_catalog):
    product = _product(fixture_catalog)
    given = dataclasses.replace(_series(product, brace_pitch=_mm(product, 500.0)), brace_panels=4)
    g = generate_straight(given)
    assert len(g.symbol[3]) == 4 + 1 and g.estimated == ("frame_layout",)


# Uprights between the diagonals.

@pytest.mark.parametrize(
    ("diagonal_faces", "with_diagonals"),
    [("all", {"top", "bottom", "left", "right"}), ("sides", {"left", "right"}), ("top-bottom", {"top", "bottom"})],
)
def test_brace_verticals_adds_uprights_to_the_faces_with_diagonals(
        assert_closed_and_outwards, fixture_catalog, diagonal_faces, with_diagonals):
    product = _product(fixture_catalog)
    plain = generate_straight(_series(product, diagonal_faces=diagonal_faces))
    g = generate_straight(_series(product, diagonal_faces=diagonal_faces, brace_verticals=True))
    s, inner = CHORD_YZ, _nodes(10)[1:-1]
    faces = {"top": ((-s, s), (s, s)), "bottom": ((-s, -s), (s, -s)),
             "left": ((-s, -s), (-s, s)), "right": ((s, -s), (s, s))}
    added = [_segment((x, *faces[name][0]), (x, *faces[name][1])) for name in with_diagonals for x in inner]
    assert _brace_lines(g.standard) == _brace_lines(plain.standard) + collections.Counter(added)
    assert (g.simple, g.estimated) == (plain.simple, plain.estimated)
    assert_closed_and_outwards(g.standard)
    assert g.symbol[:len(plain.symbol)] == plain.symbol
    uprights = g.symbol[len(plain.symbol):]
    assert len(uprights) == (9 if "top" in with_diagonals else 0)
    for line, x in zip(uprights, inner):
        assert [c for point in line for c in point] == pytest.approx([x, -s, x, s], abs=1e-9)


# Connection plates.

def _quantity(product, value):
    return dataclasses.replace(product.series.brace_od, value=value)


def _shells(mesh):
    """The vertices of `mesh` in groups that are joined through its faces."""
    part = list(range(len(mesh.vertices)))

    def root(i):
        while part[i] != i:
            i = part[i]
        return i

    for face in mesh.faces:
        for i in face[1:]:
            part[root(i)] = root(face[0])
    shells = collections.defaultdict(list)
    for i, vertex in enumerate(mesh.vertices):
        shells[root(i)].append(vertex)
    return list(shells.values())


def _box_shells(mesh):
    """The bounding box of every closed part of `mesh` that has the eight corners of a box."""
    return sorted(
        tuple(tuple(round(end(axis), 6) for axis in zip(*points)) for end in (min, max))
        for points in _shells(mesh) if len(points) == 8)


def test_end_plate_draws_a_flat_ring_at_each_end_of_a_straight(assert_closed_and_outwards, fixture_catalog):
    product = _product(fixture_catalog)
    plain = generate_straight(product)
    g = generate_straight(_series(product, end_plate=_quantity(product, 10.0)))
    # 300 mm square outside with 50 mm chords: two uprights and two crossbars between them.
    ring = [((-0.15, -0.15), (-0.1, 0.15)), ((0.1, -0.15), (0.15, 0.15)),
            ((-0.1, -0.15), (0.1, -0.1)), ((-0.1, 0.1), (0.1, 0.15))]
    expected = sorted(((x0, *lo), (x1, *hi)) for x0, x1 in ((0.0, 0.01), (2.99, 3.0)) for lo, hi in ring)
    assert _box_shells(g.standard) == expected and _box_shells(plain.standard) == []
    assert len(g.standard.faces) == len(plain.standard.faces) + 8 * 6
    assert size_errors(g) == []
    assert (g.simple, g.estimated, g.connections, g.expected_lo, g.expected_hi) == (
        plain.simple, plain.estimated, plain.connections, plain.expected_lo, plain.expected_hi)
    assert_closed_and_outwards(g.standard)
    assert g.symbol[:3] == plain.symbol[:3]
    # The brace nodes of a plated straight start behind its plates.
    assert [x for x, _ in g.symbol[3]] == pytest.approx([0.0225 + i * 2.955 / 10 for i in range(11)], abs=1e-9)
    assert [y for _, y in g.symbol[3]] == [y for _, y in plain.symbol[3]]
    added = g.symbol[len(plain.symbol):]
    assert [[c for point in line for c in point] for line in added] == [
        pytest.approx([x0, -0.15, x1, -0.15, x1, 0.15, x0, 0.15, x0, -0.15], abs=1e-9)
        for x0, x1 in ((0.0, 0.01), (2.99, 3.0))]


def test_a_plate_on_a_section_of_two_chords_has_no_empty_crossbar(assert_closed_and_outwards, fixture_catalog):
    product = _sized(_product(fixture_catalog), 100.0, 300.0)
    g = generate_straight(_series(product, end_plate=_quantity(product, 10.0)))
    assert len(_box_shells(g.standard)) == 2 * 2
    assert_closed_and_outwards(g.standard)


# Plates with bars on two sides, and their bolt holes.

def _plated(product, bar=None, centres=None, hole=None, **changes):
    """`product` with a 10 mm plate, and the bar width, bolt centres and hole given in millimetres."""
    sizes = {name: _quantity(product, value) for name, value in
             (("end_plate_bar", bar), ("bolt_centres", centres), ("bolt_hole", hole)) if value is not None}
    return _series(product, end_plate=_quantity(product, 10.0), **sizes, **changes)


# The two faces of the plate at each end, in metres.
PLATE_ENDS = ((0.0, 0.01), (2.99, 3.0))


def _rounded(lines):
    return [tuple(tuple(round(c, 6) for c in point) for point in line) for line in lines]


@pytest.mark.parametrize("first, sign", [("up", 1), ("down", -1)])
@pytest.mark.parametrize("panels", [1, 4, 5])
def test_cross_tubes_alternate_at_the_side_diagonal_nodes(fixture_catalog, first, sign, panels):
    product = _series(_product(fixture_catalog), diagonal_faces="sides", cross_tubes="alternating")
    g = generate_straight(dataclasses.replace(product, first_diagonal=first, brace_panels=panels))
    nodes, s = _nodes(panels), CHORD_YZ
    lines = _brace_lines(g.standard)
    assert _segment((nodes[0], -s, -sign * s), (nodes[1], -s, sign * s)) in lines
    top = []
    for i, x in enumerate(nodes[1:-1]):
        z = sign * s * (-1) ** i
        assert _segment((x, -s, z), (x, s, z)) in lines
        assert _segment((x, -s, -z), (x, s, -z)) not in lines
        if z > 0:
            top.append(x)
    assert [line[0][0] for line in g.symbol[3:]] == pytest.approx(top)


@pytest.mark.parametrize("panels", [1, 2, 5, 6])
@pytest.mark.parametrize("first", ["up", "down"])
def test_cross_tubes_in_pairs_at_every_second_bend(fixture_catalog, first, panels):
    p = _series(_product(fixture_catalog), diagonal_faces="sides", cross_tubes="paired-every-second")
    g = generate_straight(dataclasses.replace(p, first_diagonal=first, brace_panels=panels))
    nodes, lines = _nodes(panels), _brace_lines(g.standard)
    for i, x in enumerate(nodes[1:-1], 1):
        for z in (-CHORD_YZ, CHORD_YZ):
            axis = _segment((x, -CHORD_YZ, z), (x, CHORD_YZ, z))
            assert (axis in lines) == (i % 2 == 0)
    assert [line[0][0] for line in g.symbol[3:]] == pytest.approx(nodes[2:-1:2])
    assert "brace_panels" not in g.estimated


@pytest.mark.parametrize("panels,bends", [
    (2, [1]), (4, [2]), (6, [3]), (8, [1, 4, 7]), (10, [2, 5, 8]), (14, [1, 4, 7, 10, 13]),
])
def test_cross_pairs_every_third_bend_from_the_middle(fixture_catalog, panels, bends):
    p = _series(_product(fixture_catalog), diagonal_faces="sides", cross_tubes="paired-every-third")
    g = generate_straight(dataclasses.replace(p, brace_panels=panels, first_diagonal="down"))
    nodes, lines = _nodes(panels), _brace_lines(g.standard)
    for i, x in enumerate(nodes[1:-1], 1):
        for z in (-CHORD_YZ, CHORD_YZ):
            assert (_segment((x, -CHORD_YZ, z), (x, CHORD_YZ, z)) in lines) == (i in bends)
    assert [line[0][0] for line in g.symbol[3:]] == pytest.approx([nodes[i] for i in bends])
    assert "brace_panels" not in g.estimated


@pytest.mark.parametrize("panels,gap,centre", [
    (2, [], [1]), (4, [], [2]), (6, [1, 5], [3]), (8, [2, 6], [2, 4, 6]),
    (10, [3, 7], [3, 5, 7]), (14, [1, 5, 9, 13], [3, 5, 7, 9, 11]),
])
@pytest.mark.parametrize("layout", ["paired-every-fourth", "paired-from-centre"])
def test_cross_pairs_around_the_middle(fixture_catalog, layout, panels, gap, centre):
    bends = gap if layout == "paired-every-fourth" else centre
    p = _series(_product(fixture_catalog), diagonal_faces="sides", cross_tubes=layout)
    g = generate_straight(dataclasses.replace(p, brace_panels=panels))
    nodes, lines = _nodes(panels), _brace_lines(g.standard)
    for i, x in enumerate(nodes[1:-1], 1):
        for z in (-CHORD_YZ, CHORD_YZ):
            assert (_segment((x, -CHORD_YZ, z), (x, CHORD_YZ, z)) in lines) == (i in bends)
    assert [line[0][0] for line in g.symbol[3:]] == pytest.approx([nodes[i] for i in bends])


def test_centre_pairs_follow_inset_panels_with_short_diagonals(fixture_catalog, assert_closed_and_outwards):
    # A 2600 mm span at 320 mm per panel gives eight panels, with the pair at 4 in the middle.
    p = _product(fixture_catalog)
    p = _series(p, diagonal_faces="sides", cross_tubes="paired-every-third",
                brace_inset=_mm(p, 200), brace_pitch=_mm(p, 320), diagonal_run=_mm(p, 250))
    g = generate_straight(p)
    assert "brace_panels" in g.estimated
    assert [line[0][0] for line in g.symbol[3:]] == pytest.approx([.525, 1.5, 2.475])
    s = CHORD_YZ
    axes = _brace_lines(g.standard)
    for y in (-s, s):
        for i in range(8):
            middle = .2 + (i + .5) * .325
            start = s if i % 2 else -s
            assert _segment((middle - .125, y, start), (middle + .125, y, -start)) in axes
    assert_closed_and_outwards(g.standard)


@pytest.mark.parametrize("pitch,panels", [(450, 6), (500, 6), (600, 4), (5000, 2)])
def test_estimate_complete_pairs_of_panels_between_insets(fixture_catalog, pitch, panels):
    # Between the two 250 mm insets there are 2500 mm. Five panels round up to six.
    p = _product(fixture_catalog)
    g = generate_straight(_series(p, diagonal_faces="sides", cross_tubes="paired-every-second",
                                  brace_pitch=_mm(p, pitch), brace_inset=_mm(p, 250)))
    assert "brace_panels" in g.estimated
    assert [line[0][0] for line in g.symbol[3:]] == pytest.approx(
        [.25 + i * 2.5 / panels for i in range(2, panels, 2)])
    s = CHORD_YZ
    assert _segment((.25, -s, -s), (.25 + 2.5 / panels, -s, s)) in _brace_lines(g.standard)


def test_recessed_bars_follow_the_chords_and_leave_the_bolt_holes_open(assert_closed_and_outwards, fixture_catalog):
    product = _product(fixture_catalog)
    plated = _plated(product, bar=80.0, centres=180.0, hole=16.0, end_plate_bars="sides")
    plain = generate_straight(plated)
    g = generate_straight(_series(plated, end_plate_recess=_quantity(product, 15.0)))
    assert size_errors(g) == []
    assert_closed_and_outwards(g.standard)
    assert (g.connections, g.simple, g.symbol) == (plain.connections, plain.simple, plain.symbol)
    frames = _box_shells(g.standard)
    assert ((0.01, -0.125, 0.125), (0.035, 0.125, 0.15)) in frames
    assert ((2.965, 0.14, -0.125), (2.99, 0.15, 0.125)) in frames
    assert ((2.965, 0.07, -0.125), (2.99, 0.08, 0.125)) in frames
    for x0, x1 in PLATE_ENDS:
        end = 0 if x0 == 0 else 3
        face = {(round(abs(y), 6), round(abs(z), 6)) for x, y, z in g.standard.vertices if x == end}
        assert (0.15, 0.15) not in face
        assert (0.125, 0.15) in face and (0.15, 0.125) in face
        assert (0.07, 0.135) in face
        arc = [(y, z) for y, z in face if z > 0.135]
        assert len(arc) >= 5
        assert all(math.hypot(y - 0.125, z - 0.125) == pytest.approx(0.025, abs=1e-6) for y, z in arc)
        for y, z in itertools.product((-0.09, 0.09), repeat=2):
            assert len(_hole_vertices(g.standard, x0, x1, y, z)) == 32


@pytest.mark.parametrize("deep", [12.0, 40.0])
def test_the_inner_returns_of_a_recessed_bar_can_have_their_own_depth(
        assert_closed_and_outwards, fixture_catalog, deep):
    product = _product(fixture_catalog)
    plated = _series(_plated(product, bar=80.0, centres=180.0, hole=16.0, end_plate_bars="sides"),
                     end_plate_recess=_quantity(product, 15.0))
    before, after = generate_straight(plated), generate_straight(_series(plated, end_plate_return=_mm(product, deep)))
    assert size_errors(after) == []
    assert_closed_and_outwards(after.standard)
    assert (after.connections, after.simple, after.symbol) == (before.connections, before.simple, before.symbol)
    x = deep / 1000
    # Only the flat strips behind the inner edges change. The outer strips and the members across stay.
    assert set(_box_shells(before.standard)) - set(_box_shells(after.standard)) == {
        ((x0, y, -0.125), (x1, y + 0.01, 0.125)) for x0, x1 in ((0.01, 0.035), (2.965, 2.99)) for y in (-0.08, 0.07)}
    assert set(_box_shells(after.standard)) - set(_box_shells(before.standard)) == {
        ((x0, y, -0.125), (x1, y + 0.01, 0.125))
        for x0, x1 in ((0.01, round(0.01 + x, 6)), (round(2.99 - x, 6), 2.99)) for y in (-0.08, 0.07)}


def test_side_bars_are_two_bars_at_each_end_of_a_straight(assert_closed_and_outwards, fixture_catalog):
    g = generate_straight(_plated(_product(fixture_catalog), bar=80.0, end_plate_bars="sides"))
    bars = [((-0.15, -0.15), (-0.07, 0.15)), ((0.07, -0.15), (0.15, 0.15))]
    assert _box_shells(g.standard) == sorted(((x0, *lo), (x1, *hi)) for x0, x1 in PLATE_ENDS for lo, hi in bars)
    assert size_errors(g) == []
    assert_closed_and_outwards(g.standard)


def test_top_and_bottom_bars_are_two_bars_at_each_end_of_a_straight(assert_closed_and_outwards, fixture_catalog):
    g = generate_straight(_plated(_product(fixture_catalog), bar=80.0, end_plate_bars="top-bottom"))
    bars = [((-0.15, -0.15), (0.15, -0.07)), ((-0.15, 0.07), (0.15, 0.15))]
    assert _box_shells(g.standard) == sorted(((x0, *lo), (x1, *hi)) for x0, x1 in PLATE_ENDS for lo, hi in bars)
    assert size_errors(g) == []
    assert_closed_and_outwards(g.standard)


def test_plate_bars_default_to_the_ring_and_to_the_chord_diameter(fixture_catalog):
    product = _product(fixture_catalog)
    absent = generate_straight(_plated(product))
    every = generate_straight(_plated(product, end_plate_bars="all"))
    assert (every.standard, every.symbol, every.connections) == (absent.standard, absent.symbol, absent.connections)
    sides = generate_straight(_plated(product, end_plate_bars="sides"))
    assert [(lo[1], hi[1]) for lo, hi in _box_shells(sides.standard)] == [(-0.15, -0.1), (0.1, 0.15)] * 2
    wide = generate_straight(_plated(product, bar=80.0, end_plate_bars="all"))
    ring = [((-0.15, -0.15), (-0.07, 0.15)), ((0.07, -0.15), (0.15, 0.15)),
            ((-0.07, -0.15), (0.07, -0.07)), ((-0.07, 0.07), (0.07, 0.15))]
    assert _box_shells(wide.standard) == sorted(((x0, *lo), (x1, *hi)) for x0, x1 in PLATE_ENDS for lo, hi in ring)


def _volume(mesh):
    volume = 0.0
    for face in mesh.faces:
        p0 = mesh.vertices[face[0]]
        for i, j in zip(face[1:], face[2:]):
            p1, p2 = mesh.vertices[i], mesh.vertices[j]
            cross = (p1[1] * p2[2] - p1[2] * p2[1], p1[2] * p2[0] - p1[0] * p2[2], p1[0] * p2[1] - p1[1] * p2[0])
            volume += math.sumprod(p0, cross) / 6
    return volume


def _hole_vertices(mesh, x0, x1, y, z, radius=0.008):
    """The vertices between `x0` and `x1` that are `radius` from the axis along x through (y, z)."""
    return [v for v in mesh.vertices
            if x0 - 1e-9 <= v[0] <= x1 + 1e-9 and abs(math.hypot(v[1] - y, v[2] - z) - radius) < 1e-9]


def test_bolt_holes_go_through_the_bars(assert_closed_and_outwards, fixture_catalog):
    product = _product(fixture_catalog)
    plain = generate_straight(_plated(product, bar=80.0, end_plate_bars="sides"))
    g = generate_straight(_plated(product, bar=80.0, centres=180.0, hole=16.0, end_plate_bars="sides"))
    assert_closed_and_outwards(g.standard)
    assert size_errors(g) == [] and bounds(g.standard) == bounds(plain.standard)
    for x0, x1 in PLATE_ENDS:
        for y, z in ((-0.09, -0.09), (-0.09, 0.09), (0.09, -0.09), (0.09, 0.09)):
            hole = _hole_vertices(g.standard, x0, x1, y, z)
            assert len(hole) == 16
            assert [sum(v[0] == pytest.approx(x, abs=1e-9) for v in hole) for x in (x0, x1)] == [8, 8]
            for axis in (1, 2):
                assert max(v[axis] for v in hole) - min(v[axis] for v in hole) == pytest.approx(0.016, abs=1e-12)
    removed = 8 * 2 * math.sqrt(2) * 0.008 ** 2 * 0.010
    assert _volume(plain.standard) - _volume(g.standard) == pytest.approx(removed, rel=0, abs=1e-12)
    assert (g.symbol, g.simple, g.estimated) == (plain.symbol, plain.simple, plain.estimated)


@pytest.mark.parametrize("bars", ["all", "top-bottom"])
def test_bolt_holes_lie_in_one_bar_of_a_ring_and_of_top_and_bottom_bars(
        assert_closed_and_outwards, fixture_catalog, bars):
    product = _product(fixture_catalog)
    plain = generate_straight(_plated(product, bar=80.0, end_plate_bars=bars))
    g = generate_straight(_plated(product, bar=80.0, centres=180.0, hole=16.0, end_plate_bars=bars))
    assert_closed_and_outwards(g.standard)
    assert bounds(g.standard) == bounds(plain.standard)
    removed = 8 * 2 * math.sqrt(2) * 0.008 ** 2 * 0.010
    assert _volume(plain.standard) - _volume(g.standard) == pytest.approx(removed, rel=0, abs=1e-12)


def test_a_bolt_hole_outside_the_bars_is_left_out(fixture_catalog):
    product = _product(fixture_catalog)
    holed = generate_straight(_plated(product, centres=180.0, hole=16.0, end_plate_bars="sides"))
    assert holed.standard == generate_straight(_plated(product, end_plate_bars="sides")).standard


# Bars 80 wide from y = 70 mm: holes of 16 mm at y = 78 mm and at 142 mm touch an edge.
@pytest.mark.parametrize(("centres", "drawn"), [(156.0, False), (156.1, True), (284.0, False), (283.9, True)])
def test_a_bolt_hole_that_touches_an_edge_of_its_bar_is_left_out(fixture_catalog, centres, drawn):
    product = _product(fixture_catalog)
    plain = generate_straight(_plated(product, bar=80.0, end_plate_bars="sides"))
    g = generate_straight(_plated(product, bar=80.0, centres=centres, hole=16.0, end_plate_bars="sides"))
    assert (g.standard != plain.standard) is drawn


@pytest.mark.parametrize("sizes", [{"centres": 180.0}, {"hole": 16.0}])
def test_holes_need_both_their_centres_and_their_size(fixture_catalog, sizes):
    product = _product(fixture_catalog)
    plain = generate_straight(_plated(product, bar=80.0))
    assert generate_straight(_plated(product, bar=80.0, **sizes)).standard == plain.standard


def test_no_plate_is_drawn_without_its_thickness(fixture_catalog):
    product = _product(fixture_catalog)
    listed = _series(product, end_plate_bars="sides", end_plate_bar=_quantity(product, 80.0),
                     bolt_centres=_quantity(product, 180.0), bolt_hole=_quantity(product, 16.0))
    g, plain = generate_straight(listed), generate_straight(product)
    assert (g.standard, g.symbol) == (plain.standard, plain.symbol)


def test_the_plan_symbol_draws_each_side_bar(fixture_catalog):
    product = _product(fixture_catalog)
    sides = _rounded(generate_straight(_plated(product, bar=80.0, end_plate_bars="sides")).symbol)
    across = _rounded([rectangle(0.0, -0.150, 0.010, 0.150)])[0]
    for x0, x1 in PLATE_ENDS:
        for bar in _rounded([rectangle(x0, -0.150, x1, -0.070), rectangle(x0, 0.070, x1, 0.150)]):
            assert bar in sides
    assert across not in sides
    assert across in _rounded(generate_straight(_plated(product, bar=80.0, end_plate_bars="top-bottom")).symbol)


def test_joint_turns_is_two_for_bars_on_two_sides(fixture_catalog):
    product = _product(fixture_catalog)
    for bars, turns in ((None, 4), ("all", 4), ("sides", 2), ("top-bottom", 2)):
        record = _series(product, end_plate_bars=bars)
        assert joint_turns(record.series) == turns
        assert [c.turns for c in generate_straight(record).connections] == [turns, turns]


# Cross tubes of their own size.

def _tubes(mesh):
    """Each tube of 8 or 12 sides as (centre line, sides, diameter in metres)."""
    part = list(range(len(mesh.vertices)))

    def root(i):
        while part[i] != i:
            i = part[i]
        return i

    for face in mesh.faces:
        for i in face[1:]:
            part[root(i)] = root(face[0])
    caps = collections.defaultdict(list)
    for face in mesh.faces:
        if len(face) in (8, 12):
            points = [mesh.vertices[i] for i in face]
            centre = tuple(sum(axis) / len(face) for axis in zip(*points))
            caps[root(face[0])].append((centre, len(face), round(2 * math.dist(points[0], centre), 6)))
    return collections.Counter((_segment(a[0], b[0]), a[1], a[2]) for a, b in caps.values())


def test_cross_od_sizes_the_cross_tubes_and_the_end_frames(assert_closed_and_outwards, fixture_catalog):
    product = _product(fixture_catalog)
    record = _series(product, diagonal_faces="sides", cross_od=_quantity(product, 50.0))
    g = generate_straight(record)
    s, nodes = CHORD_YZ, [0.025 + i * (2.975 - 0.025) / 10 for i in range(11)]
    faces = {"top": ((-s, s), (s, s)), "bottom": ((-s, -s), (s, -s)),
             "left": ((-s, -s), (-s, s)), "right": ((s, -s), (s, s))}
    across = lambda x, name: _segment((x, *faces[name][0]), (x, *faces[name][1]))
    cross = [across(x, name) for x in (0.025, 2.975) for name in faces]
    cross += [across(x, name) for x in nodes[1:-1] for name in ("top", "bottom")]
    diagonals = [_segment((nodes[i], *faces[name][i % 2]), (nodes[i + 1], *faces[name][1 - i % 2]))
                 for name in ("left", "right") for i in range(10)]
    chords = [_segment((0.0, y, z), (3.0, y, z)) for y in (-s, s) for z in (-s, s)]
    expected = collections.Counter(
        [(line, CHORD_SIDES, 0.05) for line in cross + chords] + [(line, BRACE_SIDES, 0.025) for line in diagonals])
    assert _tubes(g.standard) == expected
    assert [x for x, _ in g.symbol[3]] == pytest.approx([nodes[1], nodes[1]], abs=1e-9)
    assert size_errors(g) == [] and "frame_layout" in g.estimated
    assert_closed_and_outwards(g.standard)

    upright = generate_straight(_series(record, brace_verticals=True))
    added = _tubes(upright.standard) - expected
    assert added == collections.Counter(
        (across(x, name), BRACE_SIDES, 0.025) for x in nodes[1:-1] for name in ("left", "right"))


def test_diagonals_start_and_end_at_the_nodes_of_the_cross_tubes(fixture_catalog):
    product = _product(fixture_catalog)
    g = generate_straight(_series(product, cross_od=_quantity(product, 40.0), brace_pitch=_quantity(product, 1000.0)))
    assert [x for x, _ in g.symbol[3]] == pytest.approx([0.02, 0.02 + 2.96 / 3, 0.02 + 2 * 2.96 / 3, 2.98], abs=1e-9)


def test_cross_od_leaves_the_rest_of_a_straight(fixture_catalog):
    product = _product(fixture_catalog)
    plain = generate_straight(product)
    g = generate_straight(_series(product, cross_od=_quantity(product, 50.0)))
    assert (g.simple, g.estimated, g.connections, g.expected_lo, g.expected_hi) == (
        plain.simple, plain.estimated, plain.connections, plain.expected_lo, plain.expected_hi)
    assert g.standard != plain.standard


def test_cross_od_sizes_the_cross_tubes_of_the_side_faces_without_diagonals(fixture_catalog):
    product = _product(fixture_catalog)
    g = generate_straight(_series(product, diagonal_faces="top-bottom", cross_od=_quantity(product, 40.0)))
    nodes = [0.02 + i * 2.96 / 10 for i in range(11)]
    tubes = _tubes(g.standard)
    for x in nodes[1:-1]:
        for y in (-CHORD_YZ, CHORD_YZ):
            assert tubes[(_segment((x, y, -CHORD_YZ), (x, y, CHORD_YZ)), CHORD_SIDES, 0.04)] == 1


# The frame behind a connection plate.

def _parts(mesh):
    """The vertices of every closed part of `mesh`."""
    part = list(range(len(mesh.vertices)))

    def root(i):
        while part[i] != i:
            i = part[i]
        return i

    for face in mesh.faces:
        for i in face[1:]:
            part[root(i)] = root(face[0])
    parts = collections.defaultdict(list)
    for i, vertex in enumerate(mesh.vertices):
        parts[root(i)].append(vertex)
    return list(parts.values())


def _chord_lines(x0, x1):
    return [_segment((x0, y, z), (x1, y, z)) for y in (-CHORD_YZ, CHORD_YZ) for z in (-CHORD_YZ, CHORD_YZ)]


def test_the_chords_stop_behind_a_plate_that_covers_them(assert_closed_and_outwards, fixture_catalog):
    product = _product(fixture_catalog)
    plated = _series(product, end_plate=_quantity(product, 10.0))
    for record in (plated, _series(plated, end_plate_bars="sides", end_plate_bar=_quantity(product, 80.0))):
        g = generate_straight(record)
        tubes = _tubes(g.standard)
        assert [tubes[(line, CHORD_SIDES, 0.05)] for line in _chord_lines(0.01, 2.99)] == [1] * 4
        assert sum(count for (_, sides, _), count in tubes.items() if sides == CHORD_SIDES) == 4
        for x, y, z in g.standard.vertices:
            if min(abs(x), abs(x - 3.0)) < 1e-9:
                assert all(abs(math.hypot(y - cy, z - cz) - 0.025) > 1e-6
                           for cy in (-CHORD_YZ, CHORD_YZ) for cz in (-CHORD_YZ, CHORD_YZ))
        assert sorted({round(x, 9) for x, _, _ in g.simple.vertices}) == [0.0, 3.0]
        assert size_errors(g) == []
        assert_closed_and_outwards(g.standard)


@pytest.mark.parametrize(("bar", "start"), [(40.0, 0.0), (50.0, 0.01), (49.9999995, 0.01)])
def test_a_chord_runs_to_the_end_where_the_bars_are_narrower_than_it(fixture_catalog, bar, start):
    product = _product(fixture_catalog)
    g = generate_straight(_series(product, end_plate=_quantity(product, 10.0), end_plate_bar=_quantity(product, bar)))
    tubes = _tubes(g.standard)
    assert [tubes[(line, CHORD_SIDES, 0.05)] for line in _chord_lines(start, 3.0 - start)] == [1] * 4


@pytest.mark.parametrize(("plate", "cross", "first"), [
    (10.0, None, 0.0225), (10.0, 50.0, 0.035), (None, None, 0.0125), (None, 50.0, 0.025),
])
def test_the_end_frames_stand_behind_the_plates(fixture_catalog, plate, cross, first):
    product = _product(fixture_catalog)
    changes = {name: _quantity(product, value) for name, value in (("end_plate", plate), ("cross_od", cross))
               if value is not None}
    g = generate_straight(_series(product, **changes))
    last = 3.0 - first
    assert [g.symbol[3][i][0] for i in (0, -1)] == pytest.approx([first, last], abs=1e-9)
    tubes = _tubes(g.standard)
    sides, od = (CHORD_SIDES, 0.05) if cross else (BRACE_SIDES, 0.025)
    for x in (first, last):
        for a, b in itertools.pairwise([(-1, -1), (1, -1), (1, 1), (-1, 1), (-1, -1)]):
            member = _segment((x, a[0] * CHORD_YZ, a[1] * CHORD_YZ), (x, b[0] * CHORD_YZ, b[1] * CHORD_YZ))
            assert tubes[(member, sides, od)] == 1
    if plate is not None:
        for points in _parts(g.standard):
            xs = [x for x, _, _ in points]
            middle = (min(xs) + max(xs)) / 2
            if min(abs(middle - first), abs(middle - last)) < 1e-9:
                assert min(xs) >= 0.01 - 1e-9 and max(xs) <= 2.99 + 1e-9


# Diagonals as long as the record says.

# The middles of the six panels of a straight without a plate, and each face's chords as (y, z), low first.
MIDDLES = [NODE_START + (i + 0.5) * (NODE_END - NODE_START) / 6 for i in range(6)]
FACES_YZ = {"top": ((-CHORD_YZ, CHORD_YZ), (CHORD_YZ, CHORD_YZ)),
            "bottom": ((-CHORD_YZ, -CHORD_YZ), (CHORD_YZ, -CHORD_YZ)),
            "left": ((-CHORD_YZ, -CHORD_YZ), (-CHORD_YZ, CHORD_YZ)),
            "right": ((CHORD_YZ, -CHORD_YZ), (CHORD_YZ, CHORD_YZ))}


def _short_diagonals(product, **changes):
    """`product` with six panels, and these changes of its series."""
    return dataclasses.replace(_series(product, **changes), brace_panels=6)


def test_a_diagonal_run_draws_short_diagonals_in_the_middle_of_their_panels(assert_closed_and_outwards,
                                                                            fixture_catalog):
    product = _product(fixture_catalog)
    record = _short_diagonals(product, diagonal_faces="sides", diagonal_run=_quantity(product, 250.0))
    g = generate_straight(record)
    expected, frames, others = [], [], []
    for name, (low, high) in FACES_YZ.items():
        frames += [_segment((x, *low), (x, *high)) for x in (NODE_START, NODE_END)]
        if name in ("left", "right"):
            expected += [_segment((c - 0.125, *(low, high)[i % 2]), (c + 0.125, *(high, low)[i % 2]))
                         for i, c in enumerate(MIDDLES)]
        else:
            others += [_segment((x, *low), (x, *high)) for x in _nodes(6)[1:-1]]
    assert len(expected) == 12
    assert [math.dist(*line) for line in expected] == pytest.approx([math.hypot(0.250, 0.250)] * 12, abs=1e-6)
    assert _brace_lines(g.standard) == collections.Counter(expected + frames + others)
    assert size_errors(g) == []
    assert_closed_and_outwards(g.standard)

    upright = generate_straight(_series(record, brace_verticals=True))
    added = _brace_lines(upright.standard) - _brace_lines(g.standard)
    assert added == collections.Counter(
        _segment((x, *FACES_YZ[name][0]), (x, *FACES_YZ[name][1]))
        for x in _nodes(6)[1:-1] for name in ("left", "right"))


def test_a_diagonal_run_no_shorter_than_the_panel_changes_nothing(fixture_catalog):
    product = _product(fixture_catalog)
    plain = generate_straight(_short_diagonals(product))
    panel = 1000 * (NODE_END - NODE_START) / 6
    for run in (600.0, panel):
        g = generate_straight(_short_diagonals(product, diagonal_run=_quantity(product, run)))
        assert (g.standard, g.symbol) == (plain.standard, plain.symbol)


def test_the_plan_symbol_draws_short_diagonals_one_by_one(fixture_catalog):
    product = _product(fixture_catalog)
    g = generate_straight(_short_diagonals(product, diagonal_faces="all", diagonal_run=_quantity(product, 250.0)))
    lines = _rounded(g.symbol)
    for i, c in enumerate(MIDDLES):
        y0, y1 = (-0.125, 0.125) if i % 2 == 0 else (0.125, -0.125)
        assert _rounded([((c - 0.125, y0), (c + 0.125, y1))])[0] in lines
    # The outline alone has more than two points: there is no plate.
    assert [line for line in g.symbol if len(line) > 2] == [g.symbol[0]]
    assert len(g.symbol) == 3 + 6
    zigzag = generate_straight(_short_diagonals(product, diagonal_faces="all")).symbol
    assert len(zigzag) == 4 and [x for x, _ in zigzag[3]] == pytest.approx(_nodes(6), abs=1e-9)


# Braces inside the truss.

def test_section_braces_cross_the_inside_of_the_truss(assert_closed_and_outwards, fixture_catalog):
    product = _product(fixture_catalog)
    plain = generate_straight(product)
    g = generate_straight(dataclasses.replace(product, section_braces=(1000.0, 2000.0)))
    s = CHORD_YZ
    first = (_segment((1.0, -s, s), (1.0, s, -s)), BRACE_SIDES, 0.025)
    second = (_segment((2.0, s, s), (2.0, -s, -s)), BRACE_SIDES, 0.025)
    assert _tubes(g.standard) - _tubes(plain.standard) == collections.Counter([first, second])
    assert not _tubes(plain.standard) - _tubes(g.standard)
    assert "section_braces" in g.estimated and "section_braces" not in plain.estimated
    assert (g.simple, g.symbol, g.connections) == (plain.simple, plain.symbol, plain.connections)
    assert size_errors(g) == []
    assert_closed_and_outwards(g.standard)

    three = generate_straight(dataclasses.replace(product, section_braces=(1000.0, 2000.0, 2500.0)))
    third = (_segment((2.5, -s, s), (2.5, s, -s)), BRACE_SIDES, 0.025)
    assert _tubes(three.standard) - _tubes(g.standard) == collections.Counter([third])
    # The order of the list, not of the places, says which way a brace runs.
    turned = generate_straight(dataclasses.replace(product, section_braces=(2000.0, 1000.0)))
    assert _tubes(turned.standard) - _tubes(plain.standard) == collections.Counter([
        (_segment((2.0, -s, s), (2.0, s, -s)), BRACE_SIDES, 0.025),
        (_segment((1.0, s, s), (1.0, -s, -s)), BRACE_SIDES, 0.025)])


# Bays between full frames.

@pytest.mark.parametrize(("ident", "standard", "simple"), [
    ("other.box.2000", "c6be08fd", "bf2d634e"),
    ("test.box.1000", "d747ea1e", "6ce549cd"),
    ("test.box.3000", "94a73547", "21c71be6"),
    ("test.box.c3", "b9e700e9", "8da19c42"),
    ("test.boxb.2000", "c6be08fd", "bf2d634e"),
    ("every fact", "7c8ca859", "21c71be6"),
])
def test_records_without_frames_build_what_they_built_before(fixture_catalog, ident, standard, simple):
    if ident == "every fact":
        product = _product(fixture_catalog)
        sizes = {name: _quantity(product, value) for name, value in
                 (("end_plate", 10.0), ("end_plate_bar", 80.0), ("cross_od", 40.0), ("diagonal_run", 250.0))}
        record = dataclasses.replace(
            _series(product, diagonal_faces="sides", brace_verticals=True, **sizes), brace_panels=6)
    else:
        record = next(p for p in fixture_catalog.products if p.id == ident)
    g = generate(record)
    assert (digest(g.standard), digest(g.simple)) == (standard, simple)


def test_the_lines_across_keep_the_order_of_the_nodes_without_frames(fixture_catalog):
    # Plates of 600 mm on a straight of 1 m: its two insets are longer than it is, so the nodes run backwards.
    product = next(p for p in fixture_catalog.products if p.id == "test.box.1000")
    record = dataclasses.replace(
        _series(product, diagonal_faces="sides", end_plate=_quantity(product, 600.0)), brace_panels=3)
    assert _rounded(generate_straight(record).symbol[3:5]) == _lines_across(0.5375, 0.4625)


def _bays(product, every, panels, **changes):
    """`product` with a frame at every `every`-th node, `panels` panels, and these changes of its series; a number is mm."""
    changes = {name: value if isinstance(value, str) else _quantity(product, value) for name, value in changes.items()}
    return dataclasses.replace(_series(product, frame_every=every, **changes), brace_panels=panels)


def _across(face, x):
    low, high = FACES_YZ[face]
    return _segment((x, *low), (x, *high))


def _framed(xs, sides, od):
    """The tubes of a full frame at each of `xs`."""
    return [(_across(face, x), sides, od) for x in xs for face in FACES_YZ]


def _diagonals(faces, spans):
    """The diagonals of `faces`, one for each (x0, x1) of `spans`."""
    return [(_segment((x0, *FACES_YZ[face][i % 2]), (x1, *FACES_YZ[face][1 - i % 2])), BRACE_SIDES, 0.025)
            for face in faces for i, (x0, x1) in enumerate(spans)]


def _chords(x0=0.0, x1=3.0):
    return [(line, CHORD_SIDES, 0.05) for line in _chord_lines(x0, x1)]


def _lines_across(*xs):
    """The lines of the plan symbol straight across at each of `xs`."""
    return _rounded([((x, -CHORD_YZ), (x, CHORD_YZ)) for x in xs])


# The diagonals of four panels with frames at every second node and a cross tube of 40 mm.
PEAKS = ((0.02, 0.76), (0.76, 1.50), (1.50, 2.24), (2.24, 2.98))
PEAKS_WITH_A_FOOT = ((0.08, 0.76), (0.76, 1.44), (1.56, 2.24), (2.24, 2.92))


def test_frames_divide_a_straight_into_bays_of_peaked_diagonals(assert_closed_and_outwards, fixture_catalog):
    product = _product(fixture_catalog)
    plain = generate_straight(product)
    g = generate_straight(_bays(product, 2, 4, diagonal_faces="sides", cross_od=40.0, diagonal_foot=60.0,
                                bay_top_od=20.0, bay_bottom_od=40.0))
    expected = (_chords() + _framed((0.02, 1.50, 2.98), CHORD_SIDES, 0.04)
                + _diagonals(("left", "right"), PEAKS_WITH_A_FOOT)
                + [(_across("top", x), BRACE_SIDES, 0.02) for x in (0.76, 2.24)]
                + [(_across("bottom", x), CHORD_SIDES, 0.04) for x in (0.76, 2.24)])
    assert len(expected) == 28 and _tubes(g.standard) == collections.Counter(expected)
    assert size_errors(g) == []
    assert_closed_and_outwards(g.standard)
    assert g.estimated == ("frame_layout",)
    assert (g.simple, g.connections, g.expected_lo, g.expected_hi) == (
        plain.simple, plain.connections, plain.expected_lo, plain.expected_hi)
    assert _rounded(g.symbol[3:]) == _lines_across(0.76, 1.5, 2.24)


def test_a_bay_without_its_members_and_its_foot_has_the_diagonals_alone(fixture_catalog):
    g = generate_straight(_bays(_product(fixture_catalog), 2, 4, diagonal_faces="sides", cross_od=40.0))
    expected = _chords() + _framed((0.02, 1.50, 2.98), CHORD_SIDES, 0.04) + _diagonals(("left", "right"), PEAKS)
    assert len(expected) == 24 and _tubes(g.standard) == collections.Counter(expected)
    assert _rounded(g.symbol[3:]) == _lines_across(1.5)


def test_frames_are_as_thick_as_the_braces_without_cross_od(fixture_catalog):
    g = generate_straight(_bays(_product(fixture_catalog), 2, 4, diagonal_faces="sides", bay_bottom_od=40.0))
    spans = ((0.0125, 0.75625), (0.75625, 1.5), (1.5, 2.24375), (2.24375, 2.9875))
    expected = (_chords() + _framed((0.0125, 1.5, 2.9875), BRACE_SIDES, 0.025) + _diagonals(("left", "right"), spans)
                + [(_across("bottom", x), CHORD_SIDES, 0.04) for x in (0.75625, 2.24375)])
    assert len(expected) == 26 and _tubes(g.standard) == collections.Counter(expected)
    assert len(g.symbol) == 4


def test_bays_of_three_panels_behind_plates(assert_closed_and_outwards, fixture_catalog):
    g = generate_straight(_bays(_product(fixture_catalog), 3, 6, diagonal_faces="sides", end_plate=10.0,
                                cross_od=40.0, diagonal_foot=50.0, bay_top_od=20.0))
    spans = ((0.08, 0.52), (0.52, 1.01), (1.01, 1.45), (1.55, 1.99), (1.99, 2.48), (2.48, 2.92))
    expected = (_chords(0.01, 2.99) + _framed((0.03, 1.50, 2.97), CHORD_SIDES, 0.04)
                + _diagonals(("left", "right"), spans)
                + [(_across("top", x), BRACE_SIDES, 0.02) for x in (0.52, 1.01, 1.99, 2.48)])
    assert len(expected) == 32 and _tubes(g.standard) == collections.Counter(expected)
    assert _rounded(g.symbol[3:8]) == _lines_across(0.52, 1.01, 1.5, 1.99, 2.48)
    assert len(g.symbol) == 10
    assert_closed_and_outwards(g.standard)


@pytest.mark.parametrize("foot", [None, 60.0])
def test_frames_cross_faces_with_diagonals(fixture_catalog, foot):
    product = _product(fixture_catalog)
    feet = {} if foot is None else {"diagonal_foot": foot}
    symbols = []
    for diagonal_faces, faces, count in (("all", tuple(FACES_YZ), 32), ("top-bottom", ("top", "bottom"), 24)):
        g = generate_straight(_bays(product, 2, 4, diagonal_faces=diagonal_faces, cross_od=40.0, **feet))
        expected = (_chords() + _framed((0.02, 1.50, 2.98), CHORD_SIDES, 0.04)
                    + _diagonals(faces, PEAKS if foot is None else PEAKS_WITH_A_FOOT))
        assert len(expected) == count and _tubes(g.standard) == collections.Counter(expected)
        symbols.append(g.symbol)
        plated = generate_straight(
            _bays(product, 2, 4, diagonal_faces=diagonal_faces, cross_od=40.0, end_plate=10.0))
        assert len(plated.symbol) == 7
        assert _rounded(plated.symbol[3:5]) == _rounded(
            [((0.03, -0.125), (0.765, 0.125), (1.5, -0.125), (2.235, 0.125), (2.97, -0.125))]) + _lines_across(1.5)
        assert _rounded(plated.symbol[5:]) == _rounded(
            [rectangle(x0, -0.15, x1, 0.15) for x0, x1 in PLATE_ENDS])
    assert symbols[0] == symbols[1]
    if foot is None:
        lines = _rounded([((0.02, -0.125), (0.76, 0.125), (1.5, -0.125), (2.24, 0.125), (2.98, -0.125))])
    else:
        lines = _rounded([((0.08, -0.125), (0.76, 0.125)), ((0.76, 0.125), (1.44, -0.125)),
                          ((1.56, -0.125), (2.24, 0.125)), ((2.24, 0.125), (2.92, -0.125))])
    assert _rounded(symbols[0][3:]) == lines + _lines_across(1.5)


def test_one_bay_has_no_inner_frame_and_keeps_its_zigzag(fixture_catalog):
    g = generate_straight(
        _bays(_product(fixture_catalog), 4, 4, diagonal_faces="all", cross_od=40.0, diagonal_foot=60.0))
    spans = ((0.08, 0.76), (0.76, 1.50), (1.50, 2.24), (2.24, 2.92))
    expected = _chords() + _framed((0.02, 2.98), CHORD_SIDES, 0.04) + _diagonals(tuple(FACES_YZ), spans)
    assert len(expected) == 28 and _tubes(g.standard) == collections.Counter(expected)
    assert _rounded(g.symbol[3:]) == _rounded(
        [((0.08, -0.125), (0.76, 0.125), (1.5, -0.125), (2.24, 0.125), (2.92, -0.125))])


@pytest.mark.parametrize(("ident", "every", "pitch", "panels"), [
    ("test.box.3000", 2, None, 10),
    ("test.box.3000", 3, None, 9),
    ("test.box.3000", 4, None, 8),          # 2.5 bays round to 2
    ("test.box.3000", 7, None, 7),
    ("test.box.3000", 12, None, 12),
    ("test.box.1000", 2, None, 4),          # 1.5 bays round to 2
    ("test.box.1000", 7, None, 7),          # 0.43 bays round to 0, and one bay is the least
    ("test.box.3000", 3, 400.0, 9),
    ("test.box.3000", 3, 500.0, 6),
])
def test_estimated_panels_fill_whole_bays(fixture_catalog, ident, every, pitch, panels):
    product = next(p for p in fixture_catalog.products if p.id == ident)
    changes = {} if pitch is None else {"brace_pitch": pitch}
    record = _bays(product, every, None, diagonal_faces="all", **changes)
    g = generate_straight(record)
    assert len(g.symbol[3]) - 1 == panels == panel_count(record)
    assert g.estimated == ("brace_panels", "frame_layout")
    assert len(g.symbol) == 4 + panels // every - 1


@pytest.mark.parametrize(("name", "face"), [("bay_top_od", "top"), ("bay_bottom_od", "bottom")])
@pytest.mark.parametrize(("mm", "sides"), [(24.0, 8), (25.0, 8), (25.0000005, 8), (25.1, 12), (40.0, 12)])
def test_a_bay_member_thicker_than_a_brace_has_the_sides_of_a_chord(fixture_catalog, name, face, mm, sides):
    g = generate_straight(
        _bays(_product(fixture_catalog), 2, 4, diagonal_faces="sides", cross_od=40.0, **{name: mm}))
    line = _across(face, 0.76)
    assert [key[1:] for key in _tubes(g.standard).elements() if key[0] == line] == [(sides, round(mm / 1000, 6))]


@pytest.mark.parametrize("diagonal_faces", ["all", "sides"])
def test_the_keys_of_a_bay_do_nothing_without_frames(fixture_catalog, diagonal_faces):
    product = _product(fixture_catalog)
    plain = generate_straight(_series(product, diagonal_faces=diagonal_faces))
    g = generate_straight(_series(
        product, diagonal_faces=diagonal_faces, bay_top_od=_quantity(product, 20.0),
        bay_bottom_od=_quantity(product, 40.0), diagonal_foot=_quantity(product, 60.0)))
    assert (g.standard, g.symbol) == (plain.standard, plain.symbol)


def test_frame_inset_is_the_plate_and_half_a_cross_tube(fixture_catalog):
    product = _product(fixture_catalog)
    plate, cross = _quantity(product, 10.0), _quantity(product, 50.0)
    for changes, inset in (({}, 0.0125), ({"end_plate": plate}, 0.0225), ({"cross_od": cross}, 0.025),
                           ({"end_plate": plate, "cross_od": cross}, 0.035)):
        assert frame_inset(_series(product, **changes).series) == pytest.approx(inset, abs=1e-12)
    assert frame_inset(_inset_product(fixture_catalog).series) == pytest.approx(0.034, abs=1e-12)


@pytest.mark.parametrize(("ident", "every", "panels", "pitch", "reference", "count"), [
    ("test.box.3000", None, None, None, "outside", 10),
    ("test.box.1000", None, None, None, "outside", 3),
    ("test.box.3000", None, None, 400.0, "outside", 8),     # 7.5 goes up
    ("test.box.3000", None, None, None, "centres", 9),      # the section is 350 mm high
    ("test.box.3000", 2, None, None, "centres", 8),         # 4.5 bays round to 4
    ("test.box.3000", None, 6, 400.0, "outside", 6),
    ("test.box.3000", 4, 6, None, "outside", 6),            # a recorded number is not rounded
])
def test_panel_count_is_the_recorded_number_or_the_estimate(
        fixture_catalog, ident, every, panels, pitch, reference, count):
    product = next(p for p in fixture_catalog.products if p.id == ident)
    changes = {} if pitch is None else {"brace_pitch": pitch}
    assert panel_count(_bays(product, every, panels, cross_section_reference=reference, **changes)) == count


def test_a_block_and_the_braces_inside_do_not_change_with_frames(fixture_catalog):
    corner = next(p for p in fixture_catalog.products if p.id == "test.box.c3")
    framed = _series(corner, frame_every=2, bay_top_od=_quantity(corner, 20.0),
                     bay_bottom_od=_quantity(corner, 40.0), diagonal_foot=_quantity(corner, 60.0))
    assert generate(framed) == generate(corner)

    record = _bays(_product(fixture_catalog), 2, 4, diagonal_faces="sides", cross_od=40.0)
    plain = generate_straight(record)
    g = generate_straight(dataclasses.replace(record, section_braces=(1000.0,)))
    s = CHORD_YZ
    brace = (_segment((1.0, -s, s), (1.0, s, -s)), BRACE_SIDES, 0.025)
    assert _tubes(g.standard) == _tubes(plain.standard) + collections.Counter([brace])
    assert sum(_tubes(g.standard).values()) == 25
    assert g.estimated == ("frame_layout", "section_braces")


def test_a_top_with_diagonals_has_no_members_inside_a_bay(fixture_catalog):
    product = _product(fixture_catalog)
    plain = generate_straight(_bays(product, 2, 4, diagonal_faces="all"))
    g = generate_straight(_bays(product, 2, 4, diagonal_faces="all", bay_top_od=20.0, bay_bottom_od=40.0))
    assert (g.standard, g.symbol) == (plain.standard, plain.symbol)


# A plate of four corner parts.

@pytest.mark.parametrize(("ident", "bars", "standard", "simple"), [
    ("test.box.3000", None, "cf3833a3", "21c71be6"),
    ("test.box.3000", "all", "cf3833a3", "21c71be6"),
    ("test.box.3000", "sides", "8fe86b31", "21c71be6"),
    ("test.box.3000", "top-bottom", "aceda42f", "21c71be6"),
    ("test.box.c3", None, "1dce64b1", "8da19c42"),
    ("test.box.c3", "all", "1dce64b1", "8da19c42"),
    ("test.box.c3", "sides", "43fb5d9e", "8da19c42"),
    ("test.box.c3", "top-bottom", "6738dbf2", "8da19c42"),
])
def test_other_plates_build_these_meshes(fixture_catalog, ident, bars, standard, simple):
    product = next(p for p in fixture_catalog.products if p.id == ident)
    changes = {} if bars is None else {"end_plate_bars": bars}
    g = generate(_plated(product, bar=80.0, centres=180.0, hole=16.0, **changes))
    assert (digest(g.standard), digest(g.simple)) == (standard, simple)


def _cornered(product, reach=140.0, centres=180.0, inner=140.0, hole=16.0, **changes):
    """`product` with a 10 mm plate of four corner parts and these sizes in millimetres; None leaves one out.

    It records no chord wall, so its tubes are closed, unless `changes` gives one."""
    sizes = {} if inner is None else {"bolt_centres_inner": _quantity(product, inner)}
    changes = {"chord_wall": None, **changes}
    return _plated(product, bar=reach, centres=centres, hole=hole, end_plate_bars="corners", **sizes, **changes)


def _no_holes(product, **changes):
    return _cornered(product, centres=None, inner=None, hole=None, **changes)


# The four parts of each end in (y, z), on the 300 mm square section with a reach of 140 mm.
CORNER_BOXES = [((-0.125, -0.125), (-0.01, -0.01)), ((-0.125, 0.01), (-0.01, 0.125)),
                ((0.01, -0.125), (0.125, -0.01)), ((0.01, 0.01), (0.125, 0.125))]


def test_corner_parts_stand_at_each_end_of_a_straight_and_its_chords_run_through(
        assert_closed_and_outwards, fixture_catalog):
    product = _product(fixture_catalog)
    plain = generate_straight(product)
    g = generate_straight(_no_holes(product))
    tubes = _tubes(g.standard)
    assert [tubes[(line, CHORD_SIDES, 0.05)] for line in _chord_lines(0.0, 3.0)] == [1] * 4
    assert sum(count for (_, sides, _), count in tubes.items() if sides == CHORD_SIDES) == 4
    assert _box_shells(g.standard) == sorted(
        ((x0, *lo), (x1, *hi)) for x0, x1 in PLATE_ENDS for lo, hi in CORNER_BOXES)
    assert size_errors(g) == []
    assert_closed_and_outwards(g.standard)
    assert (g.simple, g.estimated, g.connections, g.expected_lo, g.expected_hi) == (
        plain.simple, plain.estimated, plain.connections, plain.expected_lo, plain.expected_hi)
    assert g.symbol[3][0][0] == pytest.approx(0.0225, abs=1e-9)


@pytest.mark.parametrize("reach", [70.0, 140.0, 150.0])
def test_the_chords_run_through_whatever_the_reach_of_a_part(fixture_catalog, reach):
    g = generate_straight(_no_holes(_product(fixture_catalog), reach=reach))
    tubes = _tubes(g.standard)
    assert [tubes[(line, CHORD_SIDES, 0.05)] for line in _chord_lines(0.0, 3.0)] == [1] * 4


def test_a_corner_part_has_two_holes_in_a_level_row(assert_closed_and_outwards, fixture_catalog):
    product = _product(fixture_catalog)
    solid = generate_straight(_no_holes(product))
    g = generate_straight(_cornered(product))
    for x0, x1 in PLATE_ENDS:
        for y in (-0.09, -0.07, 0.07, 0.09):
            for z in (-0.09, 0.09):
                assert len(_hole_vertices(g.standard, x0, x1, y, z)) == 16
        for y in (-0.09, 0.09):
            for z in (-0.07, 0.07):
                assert _hole_vertices(g.standard, x0, x1, y, z) == []
    removed = 16 * 2 * math.sqrt(2) * 0.008 ** 2 * 0.010
    assert _volume(solid.standard) - _volume(g.standard) == pytest.approx(removed, rel=0, abs=1e-11)
    assert g.symbol == solid.symbol
    assert_closed_and_outwards(g.standard)


def test_the_plan_symbol_draws_two_marks_at_each_end(fixture_catalog):
    g = generate_straight(_cornered(_product(fixture_catalog)))
    assert _rounded(g.symbol[4:]) == _rounded(
        rectangle(x0, y0, x1, y1) for x0, x1 in ((0.0, 0.01), (2.99, 3.0))
        for y0, y1 in ((-0.125, -0.01), (0.01, 0.125)))


def test_the_marks_of_corner_parts_follow_the_width_of_the_section(fixture_catalog):
    product = _product(fixture_catalog)
    # A mark runs from a chord's centre line, 25 mm in from the side, to the reach of 120 mm from that side.
    for width, height, spans in ((300.0, 260.0, ((-0.125, -0.03), (0.03, 0.125))),
                                 (260.0, 300.0, ((-0.105, -0.01), (0.01, 0.105)))):
        g = generate_straight(_no_holes(_sized(product, width, height), reach=120.0))
        assert _rounded(g.symbol[4:6]) == _rounded(rectangle(0.0, y0, 0.01, y1) for y0, y1 in spans)


def test_corner_parts_join_at_four_turns_on_a_square_section(fixture_catalog):
    product = _product(fixture_catalog)
    for width, height, turns in ((300.0, 300.0, 4), (300.0, 260.0, 2)):
        record = _cornered(_sized(product, width, height))
        assert joint_turns(record.series) == turns
        assert [c.turns for c in generate_straight(record).connections] == [turns, turns]
    g = generate_straight(_no_holes(_sized(product, 300.0, 260.0), reach=120.0))
    boxes = [((-0.125, -0.105), (-0.03, -0.01)), ((-0.125, 0.01), (-0.03, 0.105)),
             ((0.03, -0.105), (0.125, -0.01)), ((0.03, 0.01), (0.125, 0.105))]
    assert _box_shells(g.standard)[:4] == [((0.0, *lo), (0.01, *hi)) for lo, hi in boxes]


def test_corner_parts_stand_on_the_outside_section_of_a_series_recorded_between_centres(fixture_catalog):
    product = _product(fixture_catalog)
    outside = generate_straight(_cornered(product))
    centres = generate_straight(_cornered(_sized(product, 250.0, 250.0, "centres")))
    assert _box_shells(generate_straight(_no_holes(_sized(product, 250.0, 250.0, "centres"))).standard) == _box_shells(
        generate_straight(_no_holes(product)).standard)
    assert (centres.standard.faces, centres.symbol[4:]) == (outside.standard.faces, outside.symbol[4:])


# One solid for each bar and each corner part.

@pytest.mark.parametrize(("plate", "pieces", "turns", "across"), [
    ({"bar": 80.0, "end_plate_bars": "sides"}, 56, 2, ((-0.15, -0.07), (0.07, 0.15))),
    ({"bar": 140.0, "inner": 140.0, "end_plate_bars": "corners"}, 60, 4, ((-0.125, -0.01), (0.01, 0.125))),
], ids=["two-bars", "corner-parts"])
def test_a_straight_has_one_solid_for_each_bar_and_corner_part(
        assert_closed_and_outwards, fixture_catalog, plate, pieces, turns, across):
    plate = dict(plate)
    inner = plate.pop("inner", None)
    sizes = {} if inner is None else {"bolt_centres_inner": _quantity(_product(fixture_catalog), inner)}
    product = _product(fixture_catalog)
    record = _plated(product, centres=180.0, hole=16.0, **plate, **sizes)
    g = generate_straight(record)
    assert_closed_and_outwards(g.standard)
    assert bounds(g.standard) == (pytest.approx(g.expected_lo, abs=1e-9), pytest.approx(g.expected_hi, abs=1e-9))
    plain = generate_straight(_series(product))
    assert (len(_shells(plain.standard)), len(_shells(g.standard))) == (52, pieces)
    assert digest(g.simple) == "21c71be6"
    assert g.expected_lo == pytest.approx((0, -0.15, -0.15), abs=1e-9)
    assert g.expected_hi == pytest.approx((3, 0.15, 0.15), abs=1e-9)
    assert g.estimated == ("brace_panels", "frame_layout")
    assert [(c.name, c.turns) for c in g.connections] == [("end_a", turns), ("end_b", turns)]
    assert [x for c in g.connections for x in c.pos] == pytest.approx([0, 0, 0, 3, 0, 0], abs=1e-9)
    zigzag = [(0.0225 + i * 0.2955, 0.125 if i % 2 else -0.125) for i in range(11)]
    expected = [rectangle(0, -0.15, 3, 0.15), ((0, -0.1), (3, -0.1)), ((0, 0.1), (3, 0.1)), zigzag]
    expected += [rectangle(x0, low, x1, high) for x0, x1 in PLATE_ENDS for low, high in across]
    assert [[c for point in line for c in point] for line in g.symbol] == [
        pytest.approx([c for point in line for c in point], abs=1e-9) for line in expected]


# Inset side plates with chamfered outer corners and exposed chord ends.

def _inset_product(catalog, alignment="outside"):
    product = _product(catalog)
    sizes = dict(end_plate_inset=18, end_plate_height=264, end_plate_chamfer=56,
                 end_plate_return=24, end_frame_depth=48, end_frame_width=24)
    return _plated(product, bar=80, centres=174, hole=16, end_plate_bars="sides",
                   end_frame_alignment=alignment, diagonal_faces="sides",
                   **{name: _mm(product, mm) for name, mm in sizes.items()})


@pytest.mark.parametrize("alignment", ["outside", "centres"])
def test_inset_bars_have_four_chamfers_and_clear_holes_on_each_end(
    fixture_catalog, assert_closed_and_outwards, alignment,
):
    product = _inset_product(fixture_catalog, alignment)
    g = generate_straight(product)
    assert not size_errors(g)
    assert_closed_and_outwards(g.standard)
    assert g.simple == generate_straight(_product(fixture_catalog)).simple
    assert [c.turns for c in g.connections] == [2, 2]
    for x0, x1 in PLATE_ENDS:
        for sy, sz in itertools.product((-1, 1), repeat=2):
            for x in (x0, x1):
                profile = {(round(y * sy, 6), round(z * sz, 6))
                           for a, y, z in g.standard.vertices if abs(a - x) < 1e-9}
                assert {(.052, .132), (.076, .132), (.132, .076)} <= profile
                assert (.132, .132) not in profile
            rim = _hole_vertices(g.standard, x0, x1, sy * .087, sz * .087)
            assert len(rim) >= 32
            assert sum(abs(x - x0) < 1e-9 for x, _, _ in rim) == len(rim) // 2
        assert rectangle(x0, .052, x1, .132) in _rounded(g.symbol)


def test_inset_side_bars_can_have_a_rectangular_bolt_pattern(fixture_catalog, assert_closed_and_outwards):
    product = _sized(_inset_product(fixture_catalog), 440, 300)
    product = _series(product, bolt_centres=_mm(product, 314), bolt_centres_vertical=_mm(product, 174))
    g = generate_straight(product)
    assert not size_errors(g)
    assert_closed_and_outwards(g.standard)
    for x0, x1 in PLATE_ENDS:
        for y, z in itertools.product((-.157, .157), (-.087, .087)):
            rim = _hole_vertices(g.standard, x0, x1, y, z)
            for x in (x0, x1):
                assert sum(abs(a - x) < 1e-9 for a, _, _ in rim) >= 24
            assert not _hole_vertices(g.standard, x0, x1, y, math.copysign(.157, z))


def test_inset_bars_default_to_a_square_bolt_pattern(fixture_catalog):
    p = _inset_product(fixture_catalog)
    square = _series(p, bolt_centres_vertical=p.series.bolt_centres)
    assert generate_straight(p) == generate_straight(square)


def test_inset_plates_leave_hollow_chords_at_full_length(fixture_catalog):
    g = generate_straight(_inset_product(fixture_catalog))
    for cy, cz in itertools.product((-.125, .125), repeat=2):
        for x in (0, 3):
            for r in (.025, .022):
                assert len(_hole_vertices(g.standard, x, x, cy, cz, r)) >= 24
        # Neither the frame nor the braces can stick into a chord bore.
        assert all(math.hypot(y - cy, z - cz) >= .022 - 1e-9 for _, y, z in g.standard.vertices)


def test_hollow_end_inserts_set_back_the_chords_and_clear_the_bore(fixture_catalog, assert_closed_and_outwards):
    p = _series(_inset_product(fixture_catalog), end_plate_bars="top-bottom")
    plain = generate_straight(p)
    g = generate_straight(_series(p, end_insert_bore=_mm(p, 32), end_insert_depth=_mm(p, 39),
                                  end_insert_lip=_mm(p, 8), end_insert_clearance=_mm(p, 2.75)))
    assert (g.simple, g.symbol, g.connections) == (plain.simple, plain.symbol, plain.connections)
    assert "end_insert_profile" in g.estimated and "end_insert_profile" not in plain.estimated
    assert not size_errors(g)
    assert_closed_and_outwards(g.standard)
    parts = _parts(g.standard)
    assert len(parts) == len(_parts(plain.standard)) + 8
    for cy, cz in itertools.product((-CHORD_YZ, CHORD_YZ), repeat=2):
        # The chord starts at the shoulder. The shank has 2.75 mm of radial clearance.
        corner = [part for part in parts if all(math.hypot(y - cy, z - cz) <= .025 + 1e-9 for _, y, z in part)]
        assert len(corner) == 3
        chord, = [part for part in corner if max(x for x, _, _ in part) - min(x for x, _, _ in part) > 2]
        assert {(round(x, 6), round(math.hypot(y - cy, z - cz), 6)) for x, y, z in chord} == {
            (.008, .022), (.008, .025), (2.992, .022), (2.992, .025)}
        for end in (0, 3):
            insert, = [part for part in corner if any(x == end for x, _, _ in part)]
            # Axial distance from the face and radius in mm, including all three bevels.
            profile = {(round(abs(x - end) * 1000, 6), round(math.hypot(y - cy, z - cz) * 1000, 6))
                       for x, y, z in insert}
            assert profile == {(0, 17), (0, 24), (1, 25), (8, 25), (8, 19.25),
                               (38, 19.25), (39, 18.25), (39, 16), (1, 16)}


@pytest.mark.parametrize(("alignment", "outer"), [("outside", .15), ("centres", .137)])
def test_frame_depth_alignment_and_return_behind_each_inset_plate(fixture_catalog, alignment, outer):
    g = generate_straight(_inset_product(fixture_catalog, alignment))
    parts = _rounded(bounds(MeshData(part, ())) for part in _parts(g.standard))
    for x0, x1, a, b in ((.01, .058, .01, .034), (2.942, 2.99, 2.966, 2.99)):
        h = round(outer - .024, 6)
        assert ((a, .052, -h), (b, .062, h)) in parts
        assert ((a, -.062, -h), (b, -.052, h)) in parts
        assert sum(lo[0] == x0 and hi[0] == x1 for lo, hi in parts) == 4
        assert any(lo[0] == x0 and lo[2] == h and hi[2] == outer for lo, hi in parts)


def test_shorter_returns_leave_equal_gaps_at_top_and_bottom(fixture_catalog, assert_closed_and_outwards):
    p = _inset_product(fixture_catalog)
    g = generate_straight(_series(p, end_plate_return_height=_mm(p, 240)))
    parts = _rounded(bounds(MeshData(part, ())) for part in _parts(g.standard))
    assert_closed_and_outwards(g.standard)
    for a, b in ((.01, .034), (2.966, 2.99)):
        assert ((a, .052, -.12), (b, .062, .12)) in parts
        assert ((a, -.062, -.12), (b, -.052, .12)) in parts
    assert g.simple == generate_straight(p).simple


def test_panel_inset_is_independent_of_end_frames_and_internal_brace_direction(fixture_catalog):
    p = _product(fixture_catalog)
    p = _series(p, diagonal_faces="sides", brace_inset=_mm(p, 60))
    p = dataclasses.replace(p, brace_panels=3, first_diagonal="down",
                            section_braces=(820, 2180), first_section_brace="up")
    g = generate_straight(p)
    assert [line[0][0] for line in g.symbol[3:]] == pytest.approx([1.02, 1.98])
    axes, s = _brace_lines(g.standard), CHORD_YZ
    assert _segment((.06, -s, s), (1.02, -s, -s)) in axes
    assert _segment((.82, -s, -s), (.82, s, s)) in axes
    assert _segment((2.18, -s, s), (2.18, s, -s)) in axes
    assert _segment((.0125, -s, s), (.0125, s, s)) in axes


def test_default_panel_boundaries_use_the_rectangular_frame_depth(fixture_catalog):
    p = dataclasses.replace(_inset_product(fixture_catalog), brace_panels=3)
    # 10 mm plate + half the 48 mm end member. The cross tube size is independent.
    g = generate_straight(_series(p, cross_od=_mm(p, 40)))
    assert [line[0][0] for line in g.symbol[3:5]] == pytest.approx([.034 + 2.932 * i / 3 for i in (1, 2)])


@pytest.mark.parametrize("span,pairs", [(880, 1), (884, 2)])
def test_estimated_panels_leave_room_for_paired_tubes_at_the_saddle(fixture_catalog, span, pairs):
    # A 25 mm diagonal and a 50 mm cross tube on a 50 mm chord need just
    # over 220 mm of run across the 250 mm gap between chord centres.
    p = _inset_product(fixture_catalog)
    p = _series(p, cross_tubes="paired-every-second", cross_od=_mm(p, 50),
                brace_inset=_mm(p, 65), brace_pitch=_mm(p, 225))
    p = dataclasses.replace(p, length=_mm(p, span + 130))
    g = generate_straight(p)
    assert len(g.symbol[3:-4]) == pairs - 1
    assert "brace_panels" in g.estimated
    # A count supplied by the record is never reduced by the estimate.
    given = generate_straight(dataclasses.replace(p, brace_panels=4))
    assert len(given.symbol[3:-4]) == 1
    assert "brace_panels" not in given.estimated


def test_horizontal_chamfered_bars_follow_the_width_and_leave_the_bores_open(
        fixture_catalog, assert_closed_and_outwards):
    p = _sized(_inset_product(fixture_catalog), 330, 300)
    p = _series(p, end_plate_bars="top-bottom", end_plate_height=_mm(p, 294), end_plate_return=None)
    g = generate_straight(p)
    assert size_errors(g) == []
    assert_closed_and_outwards(g.standard)
    assert [c.turns for c in g.connections] == [2, 2]
    assert g.simple == generate_straight(_sized(_product(fixture_catalog), 330, 300)).simple
    assert not _box_shells(g.standard)  # No return behind either bar.
    for x0, x1 in PLATE_ENDS:
        assert rectangle(x0, -.147, x1, .147) in _rounded(g.symbol)
        for sy, sz in itertools.product((-1, 1), repeat=2):
            for x in (x0, x1):
                face = {(round(y * sy, 6), round(z * sz, 6))
                        for a, y, z in g.standard.vertices if abs(a - x) < 1e-9}
                assert {(.147, .052), (.147, .076), (.091, .132), (0, .132)} <= face
                assert (.147, .132) not in face and (.132, 0) not in face
            assert len(_hole_vertices(g.standard, x0, x1, sy * .087, sz * .087)) >= 32
            assert all(math.hypot(y - sy * .14, z - sz * .125) >= .022 - 1e-9
                       for _, y, z in g.standard.vertices)


def test_measured_panel_nodes_position_diagonals_uprights_cross_tubes_and_plan(fixture_catalog):
    p = _product(fixture_catalog)
    p = _series(p, diagonal_faces="sides", brace_verticals=True, diagonal_run=_mm(p, 500))
    p = dataclasses.replace(p, brace_panels=3, panel_nodes=(90, 790, 2210, 2910))
    g = generate_straight(p)
    lines, s = _brace_lines(g.standard), CHORD_YZ
    assert "panel_nodes" in g.estimated and "brace_panels" not in g.estimated
    for y in (-s, s):
        assert _segment((.19, y, -s), (.69, y, s)) in lines
        assert _segment((1.25, y, s), (1.75, y, -s)) in lines
        assert _segment((2.31, y, -s), (2.81, y, s)) in lines
        for x in (.79, 2.21):
            assert _segment((x, y, -s), (x, y, s)) in lines
            assert _segment((x, -s, y), (x, s, y)) in lines
    assert [line[0][0] for line in g.symbol[3:]] == pytest.approx([.79, 2.21])


@pytest.mark.parametrize("first,top_first,start", [
    ("up", "down", CHORD_YZ), ("down", "up", -CHORD_YZ), ("down", None, CHORD_YZ),
])
@pytest.mark.parametrize("top_nodes", [(), (115, 914, 2860)])
def test_horizontal_panels_control_both_faces_and_the_plan(fixture_catalog, first, top_first, start, top_nodes):
    p = dataclasses.replace(_product(fixture_catalog), brace_panels=2, panel_nodes=(90, 790, 2910),
                            first_diagonal=first, first_top_diagonal=top_first, top_panel_nodes=top_nodes)
    g = generate_straight(p)
    assert ("top_panel_nodes" in g.estimated) is bool(top_nodes)
    lines = _brace_lines(g.standard)
    a, b, c = (.115, .914, 2.86) if top_nodes else (.09, .79, 2.91)
    side = CHORD_YZ if first == "down" else -CHORD_YZ
    for centre in (-CHORD_YZ, CHORD_YZ):
        assert _segment((.09, centre, side), (.79, centre, -side)) in lines
        assert _segment((.79, centre, -side), (2.91, centre, side)) in lines
        assert _segment((a, start, centre), (b, -start, centre)) in lines
        assert _segment((b, -start, centre), (c, start, centre)) in lines
    assert g.symbol[3] == ((a, start), (b, -start), (c, start))


@pytest.mark.parametrize("nodes,cross_od", [((90, 350, 680, 980), None), ((90, 420, 700, 985, 1250), 30)])
@pytest.mark.parametrize("shifted", [False, True])
@pytest.mark.parametrize("first,start", [("down", .155), ("up", -.155)])
@pytest.mark.parametrize("layout", ["all", "all-rotated"])
def test_measured_diagonals_follow_all_four_faces_and_clear_both_frames(
        fixture_catalog, assert_closed_and_outwards, nodes, cross_od, first, start, shifted, layout):
    p = _sized(_product(fixture_catalog), 360, 360)
    p = _series(p, diagonal_faces=layout, frame_inset=_mm(p, 90), receiver_rings=1,
                cross_od=_mm(p, cross_od) if cross_od else None,
                receiver_length=_mm(p, 44), receiver_od=_mm(p, 48), receiver_bore=_mm(p, 34),
                pin_hole=_mm(p, 12), pin_exit=_mm(p, 10), pin_offset=_mm(p, 27))
    # Alternate overlaps and gaps. Neither outer span ends on a frame axis.
    spans = ()
    if shifted:
        spans = tuple((a + .6, b + .7 if i % 2 == 0 and b != nodes[-1] else b - .8)
                      for i, (a, b) in enumerate(zip(nodes, nodes[1:])))
    p = dataclasses.replace(p, opposite_spans=spans, length=_mm(p, nodes[-1] + 90), first_diagonal=first,
                            brace_panels=len(nodes) - 1, panel_nodes=nodes)
    g = generate_straight(p)
    assert ("opposite_spans" in g.estimated) is shifted
    assert size_errors(g) == []
    assert_closed_and_outwards(g.standard)
    xs = [x / 1000 for x in nodes]
    ends = [start * (-1)**i for i in range(len(xs))]
    assert [x for x, _ in g.symbol[3]] == pytest.approx(xs)
    assert [y for _, y in g.symbol[3]] == pytest.approx(ends)

    parts = _parts(g.standard)
    for i, (a, b) in enumerate(zip(xs, xs[1:])):
        diagonals = [part for part in parts if all(a < x < b for x, _, _ in part)]
        assert len(diagonals) == 4
        # On top and bottom the changing coordinate is Y, on both sides it is Z.
        for (across, fixed), centre in itertools.product(((1, 2), (2, 1)), (-.155, .155)):
            brace, = [part for part in diagonals if all(abs(v[fixed] - centre) < .013 for v in part)]
            # Check the tube axis on every face, including the unequal opposite pair.
            x0, x1 = a, b
            opposite = (fixed == 2 and centre < 0) or (fixed == 1 and centre > 0)
            face = [-end for end in ends] if opposite and layout == "all-rotated" else ends
            if shifted and opposite:
                x0, x1 = (x / 1000 for x in spans[i])
            dx, dy = x1 - x0, face[i + 1] - face[i]
            for v in brace:
                across_axis = ((v[0] - x0) * dy - (v[across] - face[i]) * dx) / math.hypot(dx, dy)
                assert math.hypot(across_axis, v[fixed] - centre) == pytest.approx(.0125)
            for j in (i, i + 1):
                rim = [v for v in brace if abs(v[0] - xs[j]) < (b - a) / 2]
                assert rim
                chord = [math.hypot(v[across] - face[j], v[fixed] - centre) for v in rim]
                if j in (0, len(xs) - 1):
                    # The rim vertices touch both cylinders and stay out of their interiors.
                    frame = [math.hypot(v[0] - xs[j], v[fixed] - centre) for v in rim]
                    assert min(frame) == pytest.approx((cross_od or 25) / 2000)
                    assert min(chord) == pytest.approx(.025)
                else:
                    assert chord == pytest.approx([.025] * len(rim))


@pytest.mark.parametrize("positions", [(), (640, 2330)])
def test_side_spans_are_independent_of_the_recorded_cross_pairs(fixture_catalog, positions):
    p = _series(_product(fixture_catalog), diagonal_faces="sides")
    p = dataclasses.replace(p, brace_panels=3, first_diagonal="down", cross_positions=positions,
                            diagonal_spans=((170, 840), (930, 1970), (1950, 2810)))
    g = generate_straight(p)
    assert {"diagonal_spans", "cross_positions"} <= set(g.estimated)
    s = CHORD_YZ
    expected = []
    for side in (-s, s):
        expected.extend([_segment((.17, side, s), (.84, side, -s)),
                         _segment((.93, side, -s), (1.97, side, s)),
                         _segment((1.95, side, s), (2.81, side, -s))])
        for x in (NODE_START, NODE_END):
            expected.append(_segment((x, side, -s), (x, side, s)))
            expected.append(_segment((x, -s, side), (x, s, side)))
        for x in positions:
            expected.append(_segment((x / 1000, -s, side), (x / 1000, s, side)))
    assert _brace_lines(g.standard) == collections.Counter(expected)
    assert list(g.symbol[3:]) == [((x / 1000, -s), (x / 1000, s)) for x in positions]


@pytest.mark.parametrize("cross", [40, 50])
def test_section_diagonals_clear_coincident_cross_pairs(fixture_catalog, assert_closed_and_outwards, cross):
    p = _inset_product(fixture_catalog)
    p = _series(p, cross_od=_mm(p, cross))
    p = dataclasses.replace(p, cross_positions=(860, 2190), section_braces=(860, 1620, 2190),
                            section_directions=("up", "down", "down"))
    mesh = generate_straight(p).standard
    assert_closed_and_outwards(mesh)
    parts = _parts(mesh)
    for station, sign in ((.86, 1), (1.62, -1), (2.19, -1)):
        # The middle section brace meets the chords alone.
        brace, = [part for part in parts if all(abs(x - station) < .013 for x, _, _ in part)
                  and min(z for _, _, z in part) < 0 < max(z for _, _, z in part)]
        for end in (-1, 1):
            rim = {v for v in brace if v[2] * end > 0}
            assert len(rim) >= 16
            for x, y, z in rim:
                chord_gap = math.hypot(y - sign * end * CHORD_YZ, z - end * CHORD_YZ) - .025
                if station == 1.62:
                    assert chord_gap == pytest.approx(0, abs=1e-9)
                else:
                    cross_gap = math.hypot(x - station, z - end * CHORD_YZ) - cross / 2000
                    assert min(chord_gap, cross_gap) == pytest.approx(0, abs=1e-9)
            if station == 1.62:
                continue
            # A strip across the wrong diameter can reach inside the cross tube
            # even if every rim vertex lies on its surface. Allow for faceting.
            caps = [face for face in mesh.faces if all(mesh.vertices[i] in rim for i in face)]
            assert caps
            for face in caps:
                x, _, z = (sum(axis) / len(face) for axis in zip(*(mesh.vertices[i] for i in face)))
                assert math.hypot(x - station, z - end * CHORD_YZ) >= cross / 2000 - .0002


def test_estimated_upright_spacing_leaves_room_for_the_diagonal_run(fixture_catalog):
    p = _product(fixture_catalog)
    p = _series(p, diagonal_faces="sides", brace_verticals=True, brace_pitch=_mm(p, 1600),
                diagonal_run=_mm(p, 1480), brace_inset=_mm(p, 75))
    # The pitch suggests two panels but only one complete run fits in the inner 2850 mm.
    g = generate_straight(p)
    assert len(g.symbol) == 3 and "brace_panels" in g.estimated
    s = CHORD_YZ
    assert _segment((.76, -s, -s), (2.24, -s, s)) in _brace_lines(g.standard)
    explicit = generate_straight(dataclasses.replace(p, brace_panels=2))
    assert len(explicit.symbol) == 4 and "brace_panels" not in explicit.estimated


def test_uprights_clear_both_equal_tubes_at_the_joint(fixture_catalog, assert_closed_and_outwards):
    p = _inset_product(fixture_catalog)
    p = _series(p, cross_od=p.series.chord_od, brace_verticals=True, diagonal_run=_mm(p, 300))
    g = generate_straight(dataclasses.replace(p, brace_panels=2))
    assert_closed_and_outwards(g.standard)
    # The two uprights at x=1.5 must meet the chords *and* the cross tubes,
    # even between consecutive vertices of the cut.
    uprights = [part for part in _parts(g.standard)
                if all(abs(x - 1.5) < .013 and abs(y) > .11 for x, y, z in part)]
    assert len(uprights) == 2
    for part in uprights:
        for end in (-1, 1):
            rim = [(x - 1.5, abs(y) - .125, .125 - abs(z)) for x, y, z in part if end * z > 0]
            assert len(rim) == 16
            for x, y, z in rim:
                if y >= -1e-9:  # The outside edge rests on the chord alone.
                    assert math.hypot(y, z) == pytest.approx(.025)
            assert min(z for _, y, z in rim if y < 0) < .025
            for a, b in zip(rim, rim[1:] + rim[:1]):
                if max(a[1], b[1]) > 1e-9:
                    continue
                for step in range(11):
                    x, y, z = (u + (v - u) * step / 10 for u, v in zip(a, b))
                    assert math.hypot(x, z) >= .025 - 1e-9
                    assert math.hypot(y, z) >= .025 - 1e-9


@pytest.mark.parametrize("first", [None, "up", "down"])
@pytest.mark.parametrize("top_first", [None, "up", "down"])
def test_opposed_directions_are_independent_and_the_plan_follows_the_top(fixture_catalog, first, top_first):
    p = _series(_product(fixture_catalog), diagonal_faces="all-opposed")
    p = dataclasses.replace(p, brace_panels=2, panel_nodes=(90, 790, 2910),
                            first_diagonal=first, first_top_diagonal=top_first)
    g = generate_straight(p)
    s, lines = CHORD_YZ, _brace_lines(g.standard)
    side = -s if first == "up" else s
    top = s if top_first == "down" else -s
    assert g.symbol[3] == ((.09, top), (.79, -top), (2.91, top))
    for a, b in ((.09, .79), (.79, 2.91)):
        assert _segment((a, -s, side), (b, -s, -side)) in lines
        assert _segment((a, s, -side), (b, s, side)) in lines
        assert _segment((a, top, s), (b, -top, s)) in lines
        assert _segment((a, -top, -s), (b, top, -s)) in lines
        side, top = -side, -top


@pytest.mark.parametrize("offset", [None, -12.75, 30])
def test_opposed_faces_and_measured_runs(fixture_catalog, assert_closed_and_outwards, offset):
    p = _series(_product(fixture_catalog), diagonal_faces="all-opposed")
    p = dataclasses.replace(p, brace_panels=2, panel_nodes=(200, 1500, 2800), panel_run=1350,
                            opposed_panel_offset=offset, section_braces=(100, 1400, 1600, 2900),
                            section_directions=("up", "down", "down", "up"))
    g = generate_straight(p)
    s, lines = CHORD_YZ, _brace_lines(g.standard)
    # A centre line can cross the bend by half the excess run.
    for i, (x0, x1) in enumerate(((.175, 1.525), (1.475, 2.825))):
        a = -s if i == 0 else s
        shift = (offset or 0) / 1000
        assert _segment((x0, a, s), (x1, -a, s)) in lines
        assert _segment((x0, -s, -a), (x1, -s, a)) in lines
        assert _segment((x0 + shift, -a, -s), (x1 + shift, a, -s)) in lines
        assert _segment((x0 + shift, s, a), (x1 + shift, s, -a)) in lines
        assert [x for x, _ in g.symbol[3 + i]] == pytest.approx([x0, x1])
    for x, start in ((.1, -s), (1.4, s), (1.6, s), (2.9, -s)):
        assert _segment((x, -s, start), (x, s, -start)) in lines
    assert {"panel_nodes", "panel_run", "section_braces"} <= set(g.estimated)
    assert ("opposed_panel_offset" in g.estimated) == (offset is not None)
    assert_closed_and_outwards(g.standard)


@pytest.mark.parametrize("first", [None, "up", "down"])
def test_rotated_faces_repeat_each_span_at_quarter_turns(fixture_catalog, first):
    p = _series(_product(fixture_catalog), diagonal_faces="all-rotated")
    # One overlap and one gap. No two spans have the same length.
    spans = ((180, 910), (895, 1830), (1940, 2800))
    g = generate_straight(dataclasses.replace(p, brace_panels=3, first_diagonal=first, diagonal_spans=spans))
    s = CHORD_YZ
    corners = ((-s, -s), (-s, s), (s, s), (s, -s))
    expected = []
    for a, b in zip(corners, corners[1:] + corners[:1]):
        expected.extend(_segment((x, *a), (x, *b)) for x in (NODE_START, NODE_END))
        if first == "down":
            a, b = b, a
        for start, end in spans:
            expected.append(_segment((start / 1000, *a), (end / 1000, *b)))
            a, b = b, a
    assert _brace_lines(g.standard) == collections.Counter(expected)
    y = s if first == "down" else -s
    assert _rounded(g.symbol[3:]) == [((.18, y), (.91, -y)), ((.895, -y), (1.83, y)), ((1.94, y), (2.8, -y))]
    assert "diagonal_spans" in g.estimated


@pytest.mark.parametrize("rings,od", [(1, 48), (2, 50)])
def test_receivers_have_open_mouths_and_radial_pin_holes(
        fixture_catalog, assert_closed_and_outwards, rings, od):
    p = _product(fixture_catalog)
    p = _series(p, receiver_rings=rings, receiver_length=_mm(p, 44), receiver_od=_mm(p, od),
                receiver_bore=_mm(p, 34), pin_hole=_mm(p, 12), pin_exit=_mm(p, 10),
                pin_offset=_mm(p, 27), brace_od=_mm(p, 16))
    p = dataclasses.replace(p, section_braces=(60, 2930))
    g = generate_straight(p)
    assert size_errors(g) == []
    assert "receiver_profile" in g.estimated
    assert_closed_and_outwards(g.standard)
    assert [line[0][0] for line in g.symbol[-2:]] == pytest.approx([.06, 2.93])
    assert all(len(part) > 1 for part in _parts(g.standard))
    # Isolate each continuous hollow chord. Every pin opening adds a handle
    # to the surface (two at each end, in addition to the through bore).
    chords = [part for part in _parts(g.standard) if any(v[0] == 0 for v in part)]
    assert len(chords) == 4
    for chord in chords:
        cy, cz = (math.copysign(CHORD_YZ, a) for a in chord[0][1:])
        for end in (0, 3):
            rim = {round(math.hypot(y - cy, z - cz), 6) for x, y, z in chord if x == end}
            assert rim == {.017, od / 2000}
            radial = []
            for x, y, z in chord:
                dx, dy, dz = abs(x - end), y - cy, z - cz
                if abs(dx - .027) < 1e-9:
                    # Pin edges lie on two circular cylinders around the diagonal axis.
                    along = (dy * cy + dz * cz) / (CHORD_YZ * math.sqrt(2))
                    across = (dy * cz - dz * cy) / (CHORD_YZ * math.sqrt(2))
                    radial.append((along, abs(across)))
            for sign, hole in ((1, .006), (-1, .005)):
                offsets = [distance for along, distance in radial if sign * along > 1e-9]
                assert min(offsets) == pytest.approx(hole)
            # Outside the openings a second recessed band changes the radius.
            band = max(math.hypot(y - cy, z - cz) for x, y, z in chord if abs(abs(x - end) - .027) < 1e-9)
            assert (band < od / 2000 - 1e-6) == (rings == 2)
    edges = {tuple(sorted((a, b))) for face in g.standard.faces for a, b in zip(face, face[1:] + face[:1])}
    parts = _parts(g.standard)
    assert len(g.standard.vertices) - len(edges) + len(g.standard.faces) == 2 * len(parts) - 2 * 5 * 4


# The strips behind corner parts. Invented: 10 mm plate, strips 30 mm behind it, on the 300 mm section, reach 140 mm.

# The bore of a 50 mm chord with a 3 mm wall, within the flats of its forty sides.
BORE = 0.022 * math.cos(math.pi / 40)
# The long edge of a part runs 115 * sqrt(2) mm between the chord axis lines; its ends are cut at 45 degrees.
STRIP_AREA = 0.010 * (0.115 * math.sqrt(2) - 0.010)


def _stripped(product, deep=30.0, reach=140.0, **sizes):
    sizes = {"inner": 150.0, "chord_wall": product.series.chord_wall, **sizes}
    return _cornered(product, reach=reach, end_plate_return=_mm(product, deep), **sizes)


def _faces_are_single(mesh):
    """No face lies on another one."""
    seen = collections.Counter(frozenset(tuple(round(c, 7) for c in mesh.vertices[i]) for i in f) for f in mesh.faces)
    return set(seen.values()) == {1}


def test_a_strip_stands_behind_the_long_edge_of_each_corner_part(assert_closed_and_outwards, fixture_catalog):
    product = _product(fixture_catalog)
    flat = generate_straight(_cornered(product, inner=150.0, chord_wall=product.series.chord_wall))
    g = generate_straight(_stripped(product))
    assert_closed_and_outwards(g.standard)
    assert _faces_are_single(g.standard)
    # Plate part and strip are one solid, so there are no more pieces than without the strips.
    assert len(_shells(g.standard)) == len(_shells(flat.standard))
    assert _volume(g.standard) - _volume(flat.standard) == pytest.approx(8 * STRIP_AREA * 0.030, rel=0, abs=1e-11)
    assert (g.symbol, g.simple, g.connections, g.estimated) == (
        flat.symbol, flat.simple, flat.connections, flat.estimated)
    assert size_errors(g) == []
    inner = 0.15 - (0.165 - 0.010 * math.sqrt(2) - 0.025)
    for x0, deep in ((0.0, 0.040), (3.0, 2.960)):
        for sy, sz in itertools.product((-1, 1), repeat=2):
            found = {(round(y * sy, 6), round(z * sz, 6)) for x, y, z in g.standard.vertices
                     if abs(x - deep) < 1e-9 and y * sy > 0 and z * sz > 0}
            # The strip keeps the part's ends, and is as thick as the plate inwards of the long edge.
            expected = {(0.01, 0.125), (0.125, 0.01), (round(inner, 6), 0.125), (0.125, round(inner, 6))}
            assert expected <= found


@pytest.mark.parametrize("sizes", [{}, {"centres": None, "inner": None, "hole": None}, {"inner": None}])
def test_the_strips_weld_whatever_holes_the_parts_have(assert_closed_and_outwards, fixture_catalog, sizes):
    product = _product(fixture_catalog)
    g = generate_straight(_stripped(product, **sizes))
    assert_closed_and_outwards(g.standard)
    assert _faces_are_single(g.standard)


def test_two_holes_a_part_and_a_strip_weld_whatever_the_figures(assert_closed_and_outwards, fixture_catalog):
    # The two holed cells of a part hold their own copies of the point where their cut meets the strip, and the two
    # often differ by a rounding step. Invented figures, all with room for two holes and a strip of 25 mm.
    product = _product(fixture_catalog)
    invented = random.Random(1)
    for _ in range(200):
        reach = round(invented.uniform(138.0, 146.0), 1)
        centres = round(invented.uniform(178.0, 192.0), 1)
        inner = round(centres - invented.uniform(30.0, 45.0), 1)
        g = generate_straight(_stripped(product, deep=25.0, reach=reach, centres=centres, inner=inner,
                                        hole=12.0))
        assert_closed_and_outwards(g.standard)
        assert _faces_are_single(g.standard)
        # No edge of no length.
        assert all(math.dist(g.standard.vertices[a], g.standard.vertices[b]) > 1e-9
                   for face in g.standard.faces for a, b in zip(face, face[1:] + face[:1])), (reach, centres, inner)


def test_a_cut_strip_stays_flush_with_the_long_edge(assert_closed_and_outwards, fixture_catalog):
    # Cut off at a tube that lies under the strip's end, along y and then along z.
    for across in (0, 1):
        cells = list(corner_plate(0, (0.0, 0.010), 0.3, 0.3, 0.05, 0.14, (0.0, -0.15, -0.15), (1.0, 0.15, 0.15), 1,
                                  back=0.030, tube=(across, (-0.125, 0.125), 0.025)))
        for mesh, corner in zip(cells, CORNERS_OF_SECTION):
            assert_closed_and_outwards(mesh)
            behind = [(y, z) for x, y, z in mesh.vertices if x > 0.010 + 1e-9]
            depths = [long_edge_depth(point, corner, 0.3, 0.3, 0.05, 0.14) for point in behind]
            # Every point behind the plate is on the strip's visible face or on its hidden one.
            assert all(abs(d) < 1e-9 or abs(d - 0.010) < 1e-9 for d in depths)


def test_a_strip_is_cut_round_the_tube_past_its_centre_line(fixture_catalog):
    # The tube of radius 25 mm lies against the plate: its centre line is 35 mm deep, and the strip ends 50 mm deep.
    cells = corner_plate(0, (0.0, 0.010), 0.3, 0.3, 0.05, 0.14, (0.0, -0.15, -0.15), (1.0, 0.15, 0.15), 1,
                         back=0.040, tube=(0, (-0.125, 0.125), 0.025))
    vertices = next(iter(cells)).vertices
    for depth in (0.035, 0.050):
        half = math.sqrt(0.025**2 - (depth - 0.035)**2)
        assert max(abs(y) for x, y, z in vertices if abs(x - depth) < 1e-9) == pytest.approx(0.125 - half, abs=1e-9)


def test_a_strip_never_reaches_past_its_part_towards_a_tube_further_out():
    cells = corner_plate(0, (0.0, 0.010), 0.3, 0.3, 0.05, 0.14, (0.0, -0.2, -0.2), (1.0, 0.2, 0.2), 1,
                         back=0.030, tube=(0, (-0.175, 0.175), 0.025))
    for mesh in cells:
        assert max(max(abs(y), abs(z)) for _, y, z in mesh.vertices) == pytest.approx(0.125, abs=1e-12)


def test_strips_are_cut_off_at_the_box(assert_closed_and_outwards):
    # A box narrower than the parts and shallower than the strips; validation refuses this for a block.
    cells = list(corner_plate(0, (0.0, 0.010), 0.3, 0.3, 0.05, 0.14, (0.0, -0.1, -0.15), (0.025, 0.15, 0.15), 1,
                              back=0.030))
    assert len(cells) == 4
    for mesh in cells:
        assert_closed_and_outwards(mesh)
        assert min(y for _, y, _ in mesh.vertices) >= -0.1 - 1e-12
        assert max(x for x, _, _ in mesh.vertices) == pytest.approx(0.025, abs=1e-12)


def test_no_strip_is_drawn_where_the_box_ends_within_the_plate(assert_closed_and_outwards):
    cells = list(corner_plate(0, (0.0, 0.010), 0.3, 0.3, 0.05, 0.14, (0.0, -0.15, -0.15), (0.006, 0.15, 0.15), 1,
                              back=0.030))
    assert len(cells) == 4
    for mesh in cells:
        assert_closed_and_outwards(mesh)
        assert max(x for x, _, _ in mesh.vertices) == pytest.approx(0.006, abs=1e-12)


def test_a_part_that_lies_wholly_within_a_plate_thickness_of_its_long_edge_is_drawn(assert_closed_and_outwards):
    cells = list(corner_plate(0, (0.0, 0.010), 0.3, 0.3, 0.05, 0.07, (0.0, -0.15, -0.15), (1.0, 0.15, 0.15), 1,
                              back=0.030))
    assert len(cells) == 4
    for mesh in cells:
        assert_closed_and_outwards(mesh)
        assert max(x for x, _, _ in mesh.vertices) == pytest.approx(0.040, abs=1e-12)


def test_a_part_that_ends_at_the_box_leaves_no_strip_of_no_area():
    # The box keeps of the lower left part only its end on the inner line of the band.
    cells = corner_plate(0, (0.0, 0.010), 0.3, 0.3, 0.05, 0.14, (0.0, 0.0, 0.0), (1.0, 0.15, 0.15), 1, back=0.030)
    assert len(list(cells)) == 1


def test_an_outline_cut_down_to_a_line_is_nothing():
    # Three points of the outline lie on the cut and the rest beyond it: points enough for an outline, but no area.
    outline = ((0.0, -1.0), (2.0, -1.0), (2.0, 0.0), (1.0, 0.0), (0.0, 0.0))
    assert _beside(outline, lambda point: point[1]) == ()


def test_the_uprights_are_among_the_members_held_clear_of_the_strips(fixture_catalog):
    product = _product(fixture_catalog)
    product = dataclasses.replace(
        product, brace_panels=4, series=dataclasses.replace(product.series, brace_verticals=True))
    drawn = []
    generate_straight(_stripped(product), drawn)
    across = [(p0, p1) for p0, p1, _ in drawn if p0[0] == p1[0]]
    # Three inner nodes, four faces.
    assert len(across) == 12


def test_corner_parts_show_open_chords_where_the_wall_is_recorded(
        assert_closed_and_outwards, assert_bore_clear, fixture_catalog):
    product = _product(fixture_catalog)
    # Cross tubes of their own size, so that the end frames have their own number of sides.
    g = generate_straight(_stripped(product, cross_od=_mm(product, 40.0)))
    assert_closed_and_outwards(g.standard)
    assert size_errors(g) == []
    for y, z in itertools.product((-0.125, 0.125), repeat=2):
        assert_bore_clear(g.standard, 0, (y, z), BORE)
        for x in (0.0, 3.0):
            for radius in (0.025, 0.022):
                ring = [v for v in g.standard.vertices
                        if abs(v[0] - x) < 1e-9 and abs(math.hypot(v[1] - y, v[2] - z) - radius) < 1e-9]
                assert len(ring) >= 40
    sides = collections.Counter(len(part) for part in _parts(g.standard))
    # Four chords of two rings of 40 each way, the end frames of 24 sides and the diagonals of 16.
    assert (sides[160], sides[48], sides[32]) == (4, 8, 40)


def test_corner_parts_without_a_wall_keep_closed_tubes(fixture_catalog):
    product = _product(fixture_catalog)
    g = generate_straight(_no_holes(product))
    tubes = _tubes(g.standard)
    assert [tubes[(line, CHORD_SIDES, 0.05)] for line in _chord_lines(0.0, 3.0)] == [1] * 4


def test_a_member_that_lies_wholly_inside_a_strip_is_no_distance_from_it():
    outline = ((0.0, 0.0), (0.02, 0.0), (0.02, 0.02), (0.0, 0.02))
    # Every point of the member is 5 mm or more from the sides of the outline, and inside it.
    assert _distance((0.01, 0.005, 0.01), (0.02, 0.015, 0.01), (0.0, 0.03), outline) == 0.0


def test_section_diagonals_fit_both_frame_members_and_chord(fixture_catalog, assert_closed_and_outwards):
    p = _product(fixture_catalog)
    p = _series(p, receiver_rings=2, receiver_length=_mm(p, 44), receiver_od=_mm(p, 50),
                receiver_bore=_mm(p, 34), pin_hole=_mm(p, 12), pin_exit=_mm(p, 10),
                pin_offset=_mm(p, 27), brace_od=_mm(p, 22))
    planes = (70, 1500, 2930)
    p = dataclasses.replace(p, section_braces=planes, section_directions=("up", "up", "down"))
    g = generate_straight(p)
    assert_closed_and_outwards(g.standard)
    for plane in planes:
        at = plane / 1000
        diagonal, = (part for part in _parts(g.standard)
                     if all(abs(x - at) <= .011001 for x, _, _ in part)
                     and all(max(axis) - min(axis) > .1 for axis in list(zip(*part))[1:]))
        contacts = set()
        ring = diagonal if plane == 1500 else diagonal[:-2]
        for x, y, z in ring:
            dy, dz = CHORD_YZ - abs(y), CHORD_YZ - abs(z)
            gaps = [math.hypot(dy, dz) - .025]
            if plane != 1500:
                gaps.extend(math.hypot(x - at, d) - .011 for d in (dy, dz))
            assert min(gaps) == pytest.approx(0, abs=1e-9)
            contacts.add(gaps.index(min(gaps)))
        assert contacts == ({0} if plane == 1500 else {0, 1, 2})


@pytest.mark.parametrize("cross", [25, 40])
@pytest.mark.parametrize("first, supported", [("down", 1), ("up", -1)])
def test_section_brace_fits_a_single_alternating_cross(fixture_catalog, assert_closed_and_outwards,
                                                       cross, first, supported):
    p = _product(fixture_catalog)
    p = _series(p, receiver_rings=1, receiver_length=_mm(p, 45), receiver_od=_mm(p, 50),
                receiver_bore=_mm(p, 36), pin_hole=_mm(p, 12), pin_exit=_mm(p, 10),
                pin_offset=_mm(p, 28), diagonal_faces="sides", cross_tubes="alternating",
                cross_od=_mm(p, cross), brace_od=_mm(p, 25))
    p = dataclasses.replace(p, brace_panels=4, first_diagonal=first, panel_nodes=(120, 810, 1500, 2190, 2880),
                            section_braces=(100, 1500, 2900), section_directions=("up", "down", "up"))
    mesh = generate_straight(p).standard
    assert_closed_and_outwards(mesh)
    diagonal, = [part for part in _parts(mesh) if all(abs(x - 1.5) < .013 for x, _, _ in part)
                 and min(z for _, _, z in part) < 0 < max(z for _, _, z in part)]
    touches = False
    for x, y, z in diagonal[:-2]:
        end = math.copysign(1, z)
        chord_gap = math.hypot(y + end * CHORD_YZ, z - end * CHORD_YZ) - .025
        if end == supported:
            gap = math.hypot(x - 1.5, z - end * CHORD_YZ) - cross / 2000
            assert min(chord_gap, gap) == pytest.approx(0, abs=1e-9)
            touches |= chord_gap > 1e-6
        else:
            assert chord_gap == pytest.approx(0, abs=1e-9)
    assert touches


def _offset_frame(catalog):
    p = _product(catalog)
    p = _series(p, receiver_rings=1, receiver_length=_mm(p, 45), receiver_od=_mm(p, 50),
                receiver_bore=_mm(p, 36), pin_hole=_mm(p, 12), pin_exit=_mm(p, 10),
                pin_offset=_mm(p, 28), diagonal_faces="sides", cross_tubes="alternating",
                cross_od=_mm(p, 46), brace_od=_mm(p, 28), section_brace_span=_mm(p, 180),
                frame_post_inset=_mm(p, 92))
    # One interior brace sits between bends. The other shares a bend to within two microns.
    return dataclasses.replace(p, brace_panels=4, first_diagonal="down", panel_nodes=(120, 810, 1500, 2190, 2880),
                               section_braces=(100, 1190, 1500.002, 2900),
                               section_directions=("up", "up", "down", "down"))


def test_short_section_braces_land_on_cross_pairs_without_duplicate_tubes(fixture_catalog, assert_closed_and_outwards):
    p = _offset_frame(fixture_catalog)
    g = generate_straight(p)
    assert_closed_and_outwards(g.standard)
    assert size_errors(g) == []
    parts = _parts(g.standard)
    top = [.1, 1.19, 1.500002, 2.9]
    assert [a[0] for a, b in g.symbol[3:]] == pytest.approx(top, abs=1e-9)
    for level, expected in ((CHORD_YZ, top), (-CHORD_YZ, [.1, .81, 1.19, 1.500002, 2.19, 2.9])):
        crosses = [part for part in parts if all(abs(z - level) < .024 for _, _, z in part)
                   and min(y for _, y, _ in part) < 0 < max(y for _, y, _ in part)]
        assert sorted(sum(x for x, _, _ in part) / len(part) for part in crosses) == pytest.approx(expected, abs=1e-9)
    for station, sign in zip(top, (1, 1, -1, -1)):
        section, = [part for part in parts if all(abs(x - station) < .015 for x, _, _ in part)
                    and all(min(axis) < 0 < max(axis) for axis in list(zip(*part))[1:])]
        for x, y, z in section:
            # Both rims fit the horizontal cylinders and lie on one oblique cylinder.
            assert math.hypot(x - station, CHORD_YZ - abs(z)) == pytest.approx(.023)
            distance = (CHORD_YZ * y - sign * .09 * z) / math.hypot(CHORD_YZ, .09)
            assert math.hypot(x - station, distance) == pytest.approx(.014)
            assert math.hypot(CHORD_YZ - abs(y), CHORD_YZ - abs(z)) > .025
        # Hidden strips must follow the cross tube along Y. Check their midpoints,
        # allowing for the small chord error between adjacent rim samples.
        rim = set(section)
        for face in g.standard.faces:
            if g.standard.vertices[face[0]] not in rim:
                continue
            points = [g.standard.vertices[i] for i in face]
            for a, b in zip(points, points[1:] + points[:1]):
                x, _, z = ((u + v) / 2 for u, v in zip(a, b))
                assert math.hypot(x - station, CHORD_YZ - abs(z)) >= .023 - .000025


def test_offset_posts_fit_inner_cross_and_outer_chord(fixture_catalog):
    parts = _parts(generate_straight(_offset_frame(fixture_catalog)).standard)
    for (post, cross), cy in itertools.product(((.092, .1), (2.908, 2.9)), (-CHORD_YZ, CHORD_YZ)):
        upright, = [part for part in parts if all(abs(x - post) < .015 and abs(y - cy) < .015 for x, y, _ in part)]
        contacts = set()
        for rim in upright[:-2]:
            x, y, z = rim
            assert math.hypot(x - post, y - cy) == pytest.approx(.014)
            centre = upright[-1] if z > 0 else upright[-2]
            # Check the cap as well as the saddle, all the way to the inset point.
            for step in range(11):
                x, y, z = (a + (b - a) * step / 10 for a, b in zip(rim, centre))
                gaps = [math.hypot(y - cy, CHORD_YZ - abs(z)) - .025]
                if abs(y) < CHORD_YZ:
                    gaps.append(math.hypot(x - cross, CHORD_YZ - abs(z)) - .023)
                assert min(gaps) >= -1e-9
                if step == 0:
                    assert min(gaps) == pytest.approx(0, abs=1e-9)
                    contacts.add(gaps.index(min(gaps)))
        assert contacts == {0, 1}


@pytest.mark.parametrize("width", [260, 350])
def test_section_caps_clear_both_end_frame_tubes(fixture_catalog, assert_closed_and_outwards, width):
    p = _product(fixture_catalog)
    p = _series(p, width=_mm(p, width), height=_mm(p, 350), receiver_rings=1, receiver_length=_mm(p, 45),
                receiver_od=_mm(p, 50), receiver_bore=_mm(p, 36), pin_hole=_mm(p, 12),
                pin_exit=_mm(p, 10), pin_offset=_mm(p, 28), brace_od=_mm(p, 25))
    mesh = generate_straight(dataclasses.replace(p, section_braces=(100, 2900))).standard
    assert_closed_and_outwards(mesh)
    for station in (.1, 2.9):
        section, = [part for part in _parts(mesh) if all(abs(x - station) < .013 for x, _, _ in part)
                    and all(min(axis) < 0 < max(axis) for axis in list(zip(*part))[1:])]
        for rim in section[:-2]:
            centre = section[-2] if rim[2] > 0 else section[-1]
            for step in range(11):
                x, y, z = (a + (b - a) * step / 10 for a, b in zip(rim, centre))
                dy, dz = (width - 50) / 2000 - abs(y), .15 - abs(z)
                assert math.hypot(dy, dz) >= .025 - 1e-9
                assert math.hypot(x - station, dy) >= .0125 - 1e-9
                assert math.hypot(x - station, dz) >= .0125 - 1e-9


@pytest.mark.parametrize(("layout", "turns"), [("top-vertical", 1), ("horizontal", 2), ("upper-diagonal", 1)])
def test_enlarged_collars_retain_centres_and_align_pin_axes(fixture_catalog, assert_closed_and_outwards, layout, turns):
    p = _product(fixture_catalog)
    p = _series(p, cross_section_reference="centres", width=_mm(p, 250), height=_mm(p, 250),
                receiver_rings=1, receiver_length=_mm(p, 74), receiver_od=_mm(p, 62),
                receiver_bore=_mm(p, 46), pin_hole=_mm(p, 16), pin_exit=_mm(p, 12), pin_offset=_mm(p, 32),
                pin_layout=layout, receiver_outer_profile=((0, 31), (69, 31), (74, 22)),
                receiver_inner_profile=((0, 23), (18, 17), (116, 17)))
    g = generate_straight(dataclasses.replace(p, section_braces=(100, 2900)))
    assert size_errors(g) == []
    assert g.expected_hi == pytest.approx((3, .156, .156))
    assert g.expected_lo == pytest.approx((0, -.156, -.156))
    assert all(c.turns == turns for c in g.connections)
    for mesh in (g.standard, g.simple):
        assert_closed_and_outwards(mesh)
        chords = [part for part in _parts(mesh) if any(x == 0 for x, _, _ in part)]
        assert len(chords) == 4
        for chord in chords:
            cy, cz = (math.copysign(CHORD_YZ, a) for a in chord[0][1:])
            for end in (0, 3):
                mouth = max(math.hypot(y - cy, z - cz) for x, y, z in chord if x == end)
                assert mouth == pytest.approx(.031)
                if mesh is g.simple:
                    continue
                rim = [(y - cy, z - cz) for x, y, z in chord if abs(abs(x - end) - .032) < 1e-9]
                if layout == "upper-diagonal":
                    # Project onto the 45 degree pin axis and its perpendicular.
                    # The wide opening is above the axis even on the lower chords.
                    side = math.copysign(1, cy)
                    rim = [((side * dy + dz) / math.sqrt(2), (side * dy - dz) / math.sqrt(2))
                           for dy, dz in rim]
                elif layout == "top-vertical" and cz > 0:
                    rim = [(dz, dy) for dy, dz in rim]
                elif cy < 0:
                    rim = [(-dy, dz) for dy, dz in rim]
                # The pin tapers from radius 8 to 6 mm across the 62 mm
                # collar. Both inner and outer rims must follow that cone.
                for sign in (-1, 1):
                    gaps = [abs(v) - (.007 + u * .001 / .031) for u, v in rim if sign * u > 1e-9]
                    assert min(gaps) == pytest.approx(0, abs=1e-9)
    assert max(abs(y) for line in g.symbol for _, y in line) == pytest.approx(.156)
    for sign in (-1, 1):
        assert any(len(line) == 2 and line[0] == pytest.approx((.074, sign * .15))
                   and line[1] == pytest.approx((2.926, sign * .15)) for line in g.symbol)


@pytest.mark.parametrize("layout", ["horizontal", "negative-y-vertical"])
@pytest.mark.parametrize("diameter", [4, 12, 50 * math.sin(math.tau / 48)])
def test_insert_caps_follow_the_outer_chord_wall(fixture_catalog, assert_closed_and_outwards, layout, diameter):
    p = _product(fixture_catalog)
    p = _series(p, receiver_rings=1, receiver_length=_mm(p, 74), receiver_od=_mm(p, 50),
                receiver_bore=_mm(p, 36), pin_hole=_mm(p, 14), pin_exit=_mm(p, 12), pin_offset=_mm(p, 38),
                pin_layout="upper-diagonal", frame_inset=_mm(p, 145),
                insert_cap_offset=_mm(p, 105), insert_cap_diameter=_mm(p, diameter))
    g = generate_straight(dataclasses.replace(p, insert_cap_layout=layout))
    assert not size_errors(g)
    assert "insert_cap_layout" in g.estimated
    assert_closed_and_outwards(g.standard)
    chords = [part for part in _parts(g.standard) if any(x == 0 for x, _, _ in part)]
    assert len(chords) == 4
    for chord in chords:
        cy, cz = (math.copysign(CHORD_YZ, a) for a in chord[0][1:])
        vertical = layout == "negative-y-vertical" and cy < 0
        for centre in (.105, 2.895):
            # A complete circular contour in the outer tangent plane, with
            # both axial tips shared by the cap and the tube wall.
            rim = []
            for x, y, z in chord:
                normal, across = (z - cz, y - cy) if vertical else (y - cy, z - cz)
                if abs(normal - math.copysign(.025, cz if vertical else cy)) < 1e-10:
                    if abs(x - centre) <= diameter / 2000 + 1e-10:
                        rim.append((x - centre, across))
            assert len(rim) >= 32
            assert max(abs(math.hypot(dx, t) - diameter / 2000) for dx, t in rim) < 1e-10
            for dx, dt in ((1, 0), (-1, 0), (0, 1), (0, -1)):
                assert max(dx * u + dt * v for u, v in rim) == pytest.approx(diameter / 2000)


def _gusseted(fixture_catalog):
    p = _product(fixture_catalog)
    p = _series(p, height=_mm(p, 400), diagonal_faces="sides", cross_tubes="alternating",
                frame_inset=_mm(p, 110), cross_od=_mm(p, 44),
                corner_gusset_leg=_mm(p, 70), corner_gusset_thickness=_mm(p, 6),
                receiver_rings=1, receiver_length=_mm(p, 74), receiver_od=_mm(p, 62),
                receiver_bore=_mm(p, 46), pin_hole=_mm(p, 16), pin_exit=_mm(p, 12), pin_offset=_mm(p, 32),
                pin_layout="horizontal", receiver_outer_profile=((0, 31), (69, 31), (74, 22)),
                receiver_inner_profile=((0, 23), (18, 17), (116, 17)))
    p = dataclasses.replace(p, brace_panels=4, first_diagonal="down", panel_run=570,
                            panel_nodes=(200, 850, 1500, 2150, 2800))
    return generate_straight(p)


def test_alternating_ties_follow_chord_facets_between_saddle_vertices(fixture_catalog):
    mesh = _gusseted(fixture_catalog).standard
    parts = _parts(mesh)
    normals = [(math.cos(t), math.sin(t)) for t in ((i + .5) * math.tau / 48 for i in range(48))]
    for station, height in ((.85, -.175), (1.5, .175), (2.15, -.175)):
        tie, = [part for part in parts if all(abs(x - station) < .0221 for x, _, _ in part)]
        for sign in (-1, 1):
            # Each strip closing the saddle must lie on a single chord facet.
            rim = {point for point in tie if sign * point[1] > .09}
            caps = [face for face in mesh.faces if all(mesh.vertices[i] in rim for i in face)]
            assert caps
            for face in caps:
                offsets = [(sign * mesh.vertices[i][1] - .125, mesh.vertices[i][2] - height) for i in face]
                deviation = min(max(abs(y * m + z * n - .025 * math.cos(math.pi / 48)) for y, z in offsets)
                                for m, n in normals)
                assert deviation < 1e-10


def test_corner_gussets_fit_the_inside_of_both_open_frames(fixture_catalog, assert_closed_and_outwards):
    g = _gusseted(fixture_catalog)
    assert size_errors(g) == []
    assert_closed_and_outwards(g.standard)
    assert len(_parts(g.simple)) == 4
    parts = _parts(g.standard)
    # Four chords, eight diagonals, three cross tubes, two frames and eight plates.
    assert len(parts) == 4 + 8 + 3 + 2 + 8
    assert [a[0] for a, b in g.symbol[-3:]] == pytest.approx([1.5, .11, 2.89])
    for x in (.11, 2.89):
        end = [part for part in parts if all(abs(u - x) < .0221 for u, _, _ in part)]
        frame, = [part for part in end if len(part) > 6]
        plates = [part for part in end if len(part) == 6]
        assert len(plates) == 4
        # Each frame tube meets its neighbour on the bisector. No tube
        # continues inside the other or diagonally across the opening.
        for u, y, z in frame:
            distance = min(.125 - abs(y), .175 - abs(z))
            assert math.hypot(u - x, distance) == pytest.approx(.022)
        for sy, sz in itertools.product((-1, 1), repeat=2):
            plate, = [part for part in plates if part[0][1] * sy > 0 and part[0][2] * sz > 0]
            # The two 70 mm legs start at the tangent to both 44 mm rails.
            assert sorted((round(u - x, 8), round(sy * y, 8), round(sz * z, 8)) for u, y, z in plate) == [
                (dx, y, z) for dx in (-.003, .003) for y, z in ((.033, .153), (.103, .083), (.103, .153))]


def test_repeated_face_directions_in_plan_and_mesh(fixture_catalog):
    p = _series(_product(fixture_catalog), diagonal_faces="all-rotated")
    p = dataclasses.replace(p, brace_panels=3, diagonal_spans=((100, 850), (950, 1700), (1850, 2600)))
    down = dataclasses.replace(p, diagonal_directions=("down", "up", "down"))
    assert generate_straight(down) == generate_straight(dataclasses.replace(p, first_diagonal="down"))
    changed = generate_straight(dataclasses.replace(p, diagonal_directions=("down", "up", "up")))
    assert digest(changed.standard) != digest(generate_straight(down).standard)
    assert changed.symbol[-1][0] == pytest.approx((1.85, -.125))
    assert changed.symbol[-1][1] == pytest.approx((2.6, .125))


def test_chord_pitch_preserves_nominal_size_and_sets_actual_spacings(fixture_catalog, assert_closed_and_outwards):
    p = _product(fixture_catalog)
    p = _series(p, receiver_rings=1, receiver_length=_mm(p, 80), receiver_od=_mm(p, 48),
                receiver_bore=_mm(p, 36), pin_hole=_mm(p, 9), pin_exit=_mm(p, 7), pin_offset=_mm(p, 36),
                frame_inset=_mm(p, 110), chord_pitch=_mm(p, 249))
    g = generate_straight(dataclasses.replace(p, brace_panels=0))
    assert p.series.width.value == p.series.height.value == 300
    assert size_errors(g) == []
    for mesh in (g.standard, g.simple):
        assert_closed_and_outwards(mesh)
        assert bounds(mesh)[1] == pytest.approx((3, .1495, .1495))
    assert max(abs(y) for line in g.symbol for _, y in line) == pytest.approx(.1495)
    assert g.symbol[-1][1][1] - g.symbol[-1][0][1] == pytest.approx(.249)


def test_measured_receivers_and_independent_frame_insets(fixture_catalog, assert_closed_and_outwards):
    p = _product(fixture_catalog)
    outer = ((0, 22), (2, 24), (6, 23), (11, 24), (15, 22.5), (19, 24), (56, 24), (61, 21))
    inner = ((0, 17), (3, 16), (13, 14), (97, 14))
    p = _series(p, receiver_rings=2, receiver_length=_mm(p, 61), receiver_od=_mm(p, 48),
                receiver_bore=_mm(p, 34), receiver_outer_profile=outer, receiver_inner_profile=inner,
                pin_hole=_mm(p, 13), pin_exit=_mm(p, 7), pin_offset=_mm(p, 31), frame_inset=_mm(p, 117),
                brace_od=_mm(p, 16), diagonal_faces="all-rotated")
    g = generate_straight(dataclasses.replace(p, brace_panels=2, diagonal_spans=((160, 1370), (1480, 2770))))
    mesh = g.standard
    assert size_errors(g) == []
    assert_closed_and_outwards(mesh)
    assert set(itertools.chain.from_iterable(mesh.faces)) == set(range(len(mesh.vertices)))
    assert [line[0][0] for line in g.symbol[-2:]] == pytest.approx([.117, 2.883])
    parts = _parts(mesh)
    # All four bars in each frame sit at the inset, independently of the diagonal ends.
    frames = [part for part in parts if max(x for x, _, _ in part) - min(x for x, _, _ in part) < .02]
    assert sorted(sum(x for x, _, _ in part) / len(part) for part in frames) == pytest.approx([.117] * 4 + [2.883] * 4)

    chords = [part for part in parts if any(x == 0 for x, _, _ in part)]
    assert len(chords) == 4
    for chord in chords:
        cy, cz = (math.copysign(CHORD_YZ, a) for a in chord[0][1:])
        for end in (0, 3):
            rings, rims = collections.Counter(), collections.Counter()
            for x, y, z in chord:
                # Measure in millimetres from the mating face and the chord axis.
                dx, dy, dz = 1000 * abs(x - end), 1000 * (y - cy), 1000 * (z - cz)
                radius = round(math.hypot(dy, dz), 6)
                rings[round(dx, 6), radius] += 1
                if abs(dx - 31) > 7:
                    continue
                # Both walls meet one cone. Its radius grows from 3.5 to 6.5 mm
                # along the 48 mm radial pin axis, with the large opening outside.
                along = (dy * cy + dz * cz) / (CHORD_YZ * math.sqrt(2))
                across = (dy * cz - dz * cy) / (CHORD_YZ * math.sqrt(2))
                clearance = math.hypot(dx - 31, across) - (5 + along / 16)
                assert clearance >= -1e-8
                if abs(clearance) < 1e-8:
                    rims[along > 0, radius] += 1
            # The outer bevel meets the chord at 61 mm and the throat ends deeper inside.
            for place in (*outer, *inner, (61, 25), (97, 22)):
                assert rings[place] == rings[0, 17] >= 16
            for side in (True, False):
                for radius in (14, 24):
                    assert rims[side, radius] >= 16


def _smooth_receivers(catalog):
    p = next(p for p in catalog.products if p.id == "test.box.1000")
    return _series(p, receiver_rings=0, receiver_length=_mm(p, 57), receiver_od=_mm(p, 46),
                   receiver_bore=_mm(p, 32), pin_offset=_mm(p, 30), pin_hole=_mm(p, 11),
                   pin_exit=_mm(p, 9), frame_inset=_mm(p, 81), brace_od=_mm(p, 12),
                   receiver_outer_profile=((0, 22), (3, 23), (54, 23), (57, 21)),
                   receiver_inner_profile=((0, 16), (16, 13), (84, 13)), diagonal_faces="all-rotated")


def test_horizontal_panels_cut_back_to_both_frame_tubes(fixture_catalog):
    p = _series(_smooth_receivers(fixture_catalog), diagonal_faces="all")
    p = dataclasses.replace(p, length=_mm(p, 280), brace_panels=1, panel_nodes=(81, 199), top_panel_nodes=(82, 198))
    g = generate_straight(p)
    # Each horizontal diagonal starts and ends 1 mm inboard of the side nodes.
    braces = [part for part in _parts(g.standard) if all(.081 < x < .199 and abs(z) > .11 for x, y, z in part)]
    assert len(braces) == 2
    for part in braces:
        for frame in (.081, .199):
            closest = min(math.hypot(x - frame, abs(z) - CHORD_YZ) for x, _, z in part)
            assert closest == pytest.approx(.006)


def test_section_diagonals_on_a_spacer_do_not_add_panels(fixture_catalog, assert_closed_and_outwards):
    p = _smooth_receivers(fixture_catalog)
    p = dataclasses.replace(p, length=_mm(p, 232), brace_panels=0)
    g = generate_straight(dataclasses.replace(p, section_braces=(81, 151), first_section_brace="up"))
    assert_closed_and_outwards(g.standard)
    assert g.symbol == generate_straight(p).symbol
    parts = _parts(g.standard)
    assert len(parts) == 14
    across = [part for part in parts if all(0 < x < .232 for x, _, _ in part)
              and max(y for _, y, _ in part) > 0 > min(y for _, y, _ in part)
              and max(z for _, _, z in part) > 0 > min(z for _, _, z in part)]
    assert len(across) == 2
    for part in across:
        assert all(y * z > 0 if x < .116 else y * z < 0 for x, y, z in part)


def test_zero_panels_leave_just_the_chords_and_end_frames(fixture_catalog, assert_closed_and_outwards):
    p = _smooth_receivers(fixture_catalog)
    g = generate_straight(dataclasses.replace(p, length=_mm(p, 232), brace_panels=0))
    assert "brace_panels" not in g.estimated
    assert size_errors(g) == []
    assert_closed_and_outwards(g.standard)
    parts = _parts(g.standard)
    assert len(_parts(g.simple)) == 4 and len(parts) == 12
    frames = [part for part in parts if all(0 < x < .232 for x, _, _ in part)]
    assert sorted(sum(x for x, _, _ in part) / len(part) for part in frames) == pytest.approx([.081] * 4 + [.151] * 4)
    # Only the two cross tubes join the chord outlines in plan.
    for line, x in zip(g.symbol[3:], (.081, .151), strict=True):
        start, end = line
        assert start == pytest.approx((x, -CHORD_YZ)) and end == pytest.approx((x, CHORD_YZ))


@pytest.mark.parametrize("first,sign,end_bend", [("up", 1, False), ("down", -1, True)])
def test_one_bent_rod_per_face_touches_the_chords_without_cutting_through(
        fixture_catalog, assert_closed_and_outwards, first, sign, end_bend):
    p = _smooth_receivers(fixture_catalog)
    p = dataclasses.replace(p, brace_panels=3, panel_nodes=(145, 335, 590, 857),
                            first_diagonal=first, bend_radius=_mm(p, 18), end_bend=end_bend)
    g = generate_straight(p)
    mesh = g.standard
    # Only the four rods lie entirely between the end frames.
    rods = [set(part) for part in _parts(mesh) if all(.1 < x < .9 for x, _, _ in part)]
    assert len(rods) == 4
    for rod in rods:
        faces = tuple(f for f in mesh.faces if mesh.vertices[f[0]] in rod)
        assert_closed_and_outwards(MeshData(mesh.vertices, faces))
        for _, y, z in rod:
            assert math.hypot(abs(y) - CHORD_YZ, abs(z) - CHORD_YZ) >= .025 - 1e-9

    plan, _, _ = g.symbol[3:]
    assert plan[0] == pytest.approx((.145, -sign * .1))
    assert plan[-1] == pytest.approx((.857, sign * (.094 if end_bend else .1)))
    # The outside of each 6 mm radius rod touches the chord, 18 mm
    # beyond the centre of the turn. Check the arc, not just the apex.
    bends = [(.335, sign), (.590, -sign)]
    if end_bend:
        bends.append((.857, sign))
    for x, side in bends:
        arc = [(a, b) for a, b in plan if abs(a - x) <= .018]
        assert len(arc) >= 3
        assert all(math.dist(point, (x, side * .076)) == pytest.approx(.018) for point in arc)
        y, z = side * .1, CHORD_YZ
        for _ in range(4):
            assert any(math.dist(v, (x, y, z)) < 1e-9 for rod in rods for v in rod)
            y, z = -z, y


def test_a_straight_can_have_its_own_smooth_receivers_and_wall(fixture_catalog, assert_closed_and_outwards):
    p = _smooth_receivers(fixture_catalog)
    fitting = dict(chord_wall=_mm(p, 2.4), frame_inset=_mm(p, 95), receiver_length=_mm(p, 65),
                   receiver_od=_mm(p, 48), receiver_bore=_mm(p, 36), pin_offset=_mm(p, 33),
                   pin_hole=_mm(p, 13), pin_exit=_mm(p, 10),
                   receiver_outer_profile=((0, 23), (4, 24), (60, 24), (65, 22)),
                   receiver_inner_profile=((0, 18), (20, 15), (90, 15)))
    g = generate_straight(dataclasses.replace(p, end_fitting=fitting))
    assert_closed_and_outwards(g.standard)
    assert [line[0][0] for line in g.symbol[-2:]] == pytest.approx([.095, .905])
    chords = [part for part in _parts(g.standard) if any(x == 0 for x, _, _ in part)]
    assert len(chords) == 4
    for chord in chords:
        for end in (0, 1):
            rings = set()
            for x, y, z in chord:
                radius = math.hypot(abs(y) - CHORD_YZ, abs(z) - CHORD_YZ)
                rings.add((round(abs(x - end) * 1000, 6), round(radius * 1000, 6)))
            assert {(0, 18), (0, 23), (4, 24), (33, 24), (65, 25), (90, 15), (90, 22.6)} <= rings


def test_receiver_bore_keeps_the_pin_land_before_an_internal_step(fixture_catalog, assert_closed_and_outwards):
    inner = ((0, 16), (16, 13), (48, 13), (48, 12.5), (84, 12.5))
    p = _series(_smooth_receivers(fixture_catalog), receiver_inner_profile=inner)
    mesh = generate_straight(p).standard
    assert_closed_and_outwards(mesh)
    chords = [part for part in _parts(mesh) if any(x == 0 for x, _, _ in part)]
    assert len(chords) == 4
    for chord in chords:
        for end in (0, 1):
            rings = collections.Counter()
            for x, y, z in chord:
                dx = round(abs(x - end) * 1000, 6)
                radius = round(1000 * math.hypot(abs(y) - CHORD_YZ, abs(z) - CHORD_YZ), 6)
                rings[dx, radius] += 1
                if 24 <= dx <= 36:
                    assert radius in (13, 23)
            assert rings[30, 13] > 0
            assert rings[48, 13] == rings[48, 12.5] == rings[84, 12.5] == rings[0, 16] > 0


@pytest.mark.parametrize("first,sign", [("up", 1), ("down", -1)])
def test_mitred_centre_frame_and_offset_diagonal(fixture_catalog, assert_closed_and_outwards, first, sign):
    p = _smooth_receivers(fixture_catalog)
    p = _series(p, frame_inset=None, width=_mm(p, 290), height=_mm(p, 290), chord_od=_mm(p, 50),
                cross_od=_mm(p, 50), cross_wall=_mm(p, 3), centre_frame_setback=_mm(p, 11),
                brace_od=_mm(p, 20), brace_wall=_mm(p, 3), section_brace_rise=_mm(p, 218))
    p = dataclasses.replace(p, length=_mm(p, 180), brace_panels=0, section_braces=(90,), first_section_brace=first)
    g = generate_straight(p)
    assert_closed_and_outwards(g.standard)
    assert len(g.symbol) == 4
    assert g.symbol[-1][0] == pytest.approx((.09, -.12))
    assert g.symbol[-1][1] == pytest.approx((.09, .12))
    parts = _parts(g.standard)
    assert len(parts) == 9
    for part in parts[4:8]:
        radii = []
        for x, y, z in part:
            along, fixed = sorted((abs(y), abs(z)))
            inward = .12 - fixed
            radii.append(math.hypot(x - .09, inward))
            saddle = math.sqrt(max(0, .025**2 - inward**2))
            assert .12 - along == pytest.approx(max(.011, saddle, inward), abs=1e-9)
        assert (min(radii), max(radii)) == pytest.approx((.022, .025))
    radii = []
    for x, y, z in parts[-1]:
        distance = (109 * y - sign * 120 * z) / math.hypot(109, 120)
        radii.append(math.hypot(x - .09, distance))
        assert math.hypot(x - .09, .12 - max(abs(y), abs(z))) == pytest.approx(.025)
    assert (min(radii), max(radii)) == pytest.approx((.007, .01))

@pytest.mark.parametrize("centres", [(), (85.25, 913.75)])
@pytest.mark.parametrize("bent", [False, True])
def test_frame_plates_replace_cross_tubes_at_both_ends(fixture_catalog, centres, bent):
    p = _smooth_receivers(fixture_catalog)
    p = _series(p, frame_plate_size=_mm(p, 260), frame_plate_thickness=_mm(p, 5),
                frame_opening_width=_mm(p, 190), frame_opening_height=_mm(p, 192),
                frame_corner_radius=_mm(p, 30))
    p = dataclasses.replace(p, frame_centres=centres, panel_nodes=(120, 500, 880), brace_panels=2,
                            bend_radius=_mm(p, 16) if bent else None)
    g = generate_straight(p)
    parts = _parts(g.standard)
    assert len(parts) == 4 + 2 + (4 if bent else 8)
    assert len(_parts(g.simple)) == 4
    assert size_errors(g) == []
    assert ("frame_centres" in g.estimated) is bool(centres)
    for mm, line in zip(centres or (81, 919), g.symbol[-2:], strict=True):
        x = mm / 1000
        lo, hi = x - .0025, x + .0025
        assert line == rectangle(lo, -.13, hi, .13)
        plate, = [part for part in parts if all(lo <= v[0] <= hi for v in part)]
        assert {v[0] for v in plate} == {lo, hi}
        for axis in (1, 2):
            assert max(abs(v[axis]) for v in plate) == pytest.approx(.13)


def test_rolled_plates_keep_their_overall_size_in_the_plan(fixture_catalog):
    p = _smooth_receivers(fixture_catalog)
    p = _series(p, frame_plate_size=_mm(p, 262), frame_plate_thickness=_mm(p, 6),
                frame_opening_width=_mm(p, 198), frame_opening_height=_mm(p, 199),
                frame_corner_radius=_mm(p, 32), frame_edge_radius=_mm(p, 3))
    p = dataclasses.replace(p, panel_nodes=(120, 500, 880), brace_panels=2)
    g = generate_straight(p)
    for x, line in zip((.081, .919), g.symbol[-2:], strict=True):
        assert line == rectangle(x - .003, -.131, x + .003, .131)
        plate, = [part for part in _parts(g.standard) if all(abs(v[0] - x) < .0031 for v in part)]
        for axis in (1, 2):
            for offset, radius in ((0, .131), (.003, .128)):
                edge = max(abs(v[axis]) for v in plate if abs(abs(v[0] - x) - offset) < 1e-10)
                assert edge == pytest.approx(radius)


@pytest.mark.parametrize("nodes", [(), (123, 849), (123, 492, 849)])
def test_tubular_frame_centres_position_the_four_tubes_and_plan(fixture_catalog, nodes, assert_closed_and_outwards):
    p = dataclasses.replace(_smooth_receivers(fixture_catalog), frame_centres=(91.125, 899.25),
                            brace_panels=max(len(nodes) - 1, 0), panel_nodes=nodes)
    g = generate_straight(p)
    assert "frame_centres" in g.estimated
    assert_closed_and_outwards(g.standard)
    parts = _parts(g.standard)
    assert len(parts) == 12 + 4 * p.brace_panels
    for x, line in zip((.091125, .89925), g.symbol[-2:], strict=True):
        tubes = [part for part in parts if all(abs(v[0] - x) < .0061 for v in part)]
        assert len(tubes) == 4
        assert all(sum(v[0] for v in part) / len(part) == pytest.approx(x) for part in tubes)
        assert line[0] == pytest.approx((x, -CHORD_YZ))
        assert line[1] == pytest.approx((x, CHORD_YZ))

@pytest.mark.parametrize("direction", ["up", "down"])
def test_three_braced_faces_and_offset_lower_rails(fixture_catalog, assert_closed_and_outwards, direction):
    p = _product(fixture_catalog)
    p = _series(p, width=_mm(p, 287), height=_mm(p, 387), chord_od=_mm(p, 48), brace_od=_mm(p, 20),
                receiver_rings=2, receiver_length=_mm(p, 40), receiver_od=_mm(p, 48), receiver_bore=_mm(p, 36),
                pin_offset=_mm(p, 25), pin_hole=_mm(p, 12), pin_exit=_mm(p, 10), pin_layout="top-vertical",
                diagonal_faces="sides-and-top", frame_inset=_mm(p, 60), cross_tubes="bottom", cross_od=_mm(p, 48))
    p = dataclasses.replace(p, length=_mm(p, 500), brace_panels=2, first_diagonal="up", first_top_diagonal=direction,
                            diagonal_spans=((96, 236), (264, 404)), top_spans=((99, 237), (263, 401)),
                            cross_positions=(74.15, 250, 425.85), section_braces=(60, 440),
                            section_directions=(direction, direction))
    g = generate_straight(p)
    assert size_errors(g) == []
    assert_closed_and_outwards(g.standard)
    assert "top_spans" in g.estimated
    # The plan shows the top zigzag and two thin end ties, without the bottom rails.
    side = .1195 if direction == "up" else -.1195
    assert g.symbol[3:] == (((.099, -side), (.237, side)), ((.263, side), (.401, -side)),
                            ((.06, -.1195), (.06, .1195)), ((.44, -.1195), (.44, .1195)))
    parts = _parts(g.standard)
    assert len(parts) == 4 + 6 + 3 + 6 + 2  # chords, frames, rails, face and section diagonals
    rails = [part for part in parts if max(z for _, _, z in part) < -.14
             and min(y for _, y, _ in part) < 0 < max(y for _, y, _ in part)]
    assert len(rails) == 3
    for part, station in zip(sorted(rails, key=lambda part: part[0][0]), (.07415, .25, .42585)):
        for x, _, z in part:
            assert math.hypot(x - station, z + .1695) == pytest.approx(.024, abs=1e-9)

    for frame, rail in ((.06, .07415), (.44, .42585)):
        section, = [part for part in parts if all(abs(x - frame) < .011 for x, _, _ in part)
                    and all(min(axis) < 0 < max(axis) for axis in list(zip(*part))[1:])]
        # The smaller top tie stays clear. The larger offset rail cuts the lower saddle.
        sides = len(section) // 2 - 1
        for sign, rim in ((1, section[:sides]), (-1, section[sides:-2])):
            contact = set()
            for x, y, z in rim:
                dy, dz = .1195 - abs(y), .1695 - abs(z)
                assert y * side * sign > 0
                distances = (math.hypot(dy, dz) - .024, math.hypot(x - frame, dy) - .01,
                             math.hypot(x - frame, dz) - .01 if sign > 0 else math.hypot(x - rail, dz) - .024)
                assert min(distances) == pytest.approx(0, abs=1e-9)
                contact.add(distances.index(min(distances)))
            assert contact == ({0, 1} if sign > 0 else {0, 1, 2})

@pytest.mark.parametrize(("outer", "inner", "opening", "bevel"), [
    (9, 6, 14.4, 15), (19, 12, 60, 20), (4, 2, 22, 12),
    # The tapered rim meets a chord crease at its widest point.
    (50 * (math.sin(math.pi / 24) - (1 - math.cos(math.pi / 24)) * math.tan(math.pi / 12)), 4, 12, 15),
])
def test_slotted_cap_returns_to_the_chord_and_opens_inward(fixture_catalog, assert_closed_and_outwards,
                                                          outer, inner, opening, bevel):
    p = _product(fixture_catalog)
    p = _series(p, receiver_rings=1, receiver_length=_mm(p, 74), receiver_od=_mm(p, 50),
                receiver_bore=_mm(p, 36), pin_hole=_mm(p, 14), pin_exit=_mm(p, 12), pin_offset=_mm(p, 38),
                pin_layout="horizontal", frame_inset=_mm(p, 145))
    p = dataclasses.replace(p, insert_cap_layout="horizontal", insert_cap_offset=_mm(p, 105),
                            insert_cap_diameter=_mm(p, outer), insert_cap_inner_diameter=_mm(p, inner),
                            insert_cap_slot_angle=opening, insert_cap_bevel_angle=bevel)
    g = generate_straight(p)
    assert not size_errors(g)
    assert_closed_and_outwards(g.standard)
    assert {"insert_cap_slot_angle", "insert_cap_bevel_angle"} <= set(g.estimated)
    chords = [part for part in _parts(g.standard) if any(x == 0 for x, _, _ in part)]
    assert len(chords) == 4
    for chord in chords:
        cz = math.copysign(CHORD_YZ, chord[0][2])
        for centre, sign in ((.105, 1), (2.895, -1)):
            for diameter in (inner, outer):
                angles = [math.atan2(z - cz, sign * (x - centre)) for x, y, z in chord
                          if abs(abs(y) - .15) < 1e-9 and abs(math.hypot(x - centre, z - cz) - diameter / 2000) < 1e-9
                          and abs(z - cz) > 1e-9]
                assert len(angles) >= 40
                assert min(a for a in angles if a > 0) == pytest.approx(math.radians(opening / 2))
                assert max(a for a in angles if a < 0) == pytest.approx(-math.radians(opening / 2))
            depth = outer / 2000 * math.tan(math.pi / 48)
            # The bevel flares away from its face towards the underlying tube.
            assert any(abs(x - centre) < 1e-9 and abs(y) < .15 - depth / 2 and
                       abs(abs(z - cz) - outer / 2000 - (.15 - abs(y)) * math.tan(math.radians(bevel))) < 1e-9
                       for x, y, z in chord)


@pytest.mark.parametrize("on_rung", [True, False])
def test_ladder_rungs_align_with_frames_and_cut_only_the_lower_saddle(fixture_catalog, assert_closed_and_outwards,
                                                                      on_rung):
    p = _product(fixture_catalog)
    p = _series(p, width=_mm(p, 390), height=_mm(p, 390), receiver_rings=2, receiver_length=_mm(p, 40),
                receiver_od=_mm(p, 49.5), receiver_bore=_mm(p, 36), pin_offset=_mm(p, 25), pin_hole=_mm(p, 12),
                pin_exit=_mm(p, 10.5), diagonal_faces="sides-and-top", brace_od=_mm(p, 25),
                cross_tubes="ladder", cross_od=_mm(p, 30), cross_wall=_mm(p, 3), frame_inset=_mm(p, 75))
    spans = ((97, 300), (320, 490), (510, 680), (700, 903))
    rungs = (75, 310, 690, 925)
    middle = 310 if on_rung else 500
    p = dataclasses.replace(p, length=_mm(p, 1000), brace_panels=4, first_diagonal="down", first_top_diagonal="down",
                            diagonal_spans=spans, top_spans=spans, cross_positions=rungs,
                            section_braces=(75, middle, 925), section_directions=("up", "down", "up"))
    g = generate_straight(p)
    assert size_errors(g) == []
    assert_closed_and_outwards(g.standard)
    assert joint_turns(p.series) == 1
    parts = _parts(g.standard)
    assert len(parts) == 4 + 6 + 12 + len(rungs) + 3
    for station in rungs:
        x = station / 1000
        rail, = [part for part in parts if all(abs(a - x) < .016 and c < -.15 for a, _, c in part)]
        assert all(math.hypot(a - x, c + .17) == pytest.approx(.015, abs=1e-9) for a, _, c in rail)
    for station in p.section_braces:
        x = station / 1000
        section, = [part for part in parts if all(abs(a - x) < .013 for a, _, _ in part)
                    and all(min(axis) < 0 < max(axis) for axis in list(zip(*part))[1:])]
        lower = [(a, b, c) for a, b, c in section if c < 0]
        if station in rungs:
            gap = min(math.hypot(a - x, c + .17) for a, _, c in lower)
            assert gap == pytest.approx(.015, abs=1e-9)
        else:
            # Both ends meet only the chord where there is no rung.
            assert all(math.hypot(.17 - abs(b), .17 - abs(c)) == pytest.approx(.025, abs=1e-9)
                       for _, b, c in section)


def test_upper_ladder_keeps_all_four_diagonal_faces_and_replaces_the_upper_ties(fixture_catalog,
                                                                              assert_closed_and_outwards):
    p = _product(fixture_catalog)
    p = _series(p, width=_mm(p, 530), height=_mm(p, 530), chord_od=_mm(p, 60), brace_od=_mm(p, 30),
                receiver_rings=1, receiver_length=_mm(p, 70), receiver_od=_mm(p, 58.8), receiver_bore=_mm(p, 46),
                pin_hole=_mm(p, 17), pin_exit=_mm(p, 14), pin_offset=_mm(p, 29), pin_layout="top-vertical",
                diagonal_faces="all", cross_tubes="top-ladder", cross_od=_mm(p, 48), cross_wall=_mm(p, 3),
                frame_inset=_mm(p, 95), insert_cap_offset=_mm(p, 92), insert_cap_diameter=_mm(p, 10))
    rungs = (104, 500, 896)
    p = dataclasses.replace(p, length=_mm(p, 1000), brace_panels=2, first_diagonal="down", first_top_diagonal="down",
                            diagonal_spans=((158, 475), (525, 842)), top_spans=((144, 460), (540, 856)),
                            cross_positions=rungs, insert_cap_layout="top-vertical")
    g = generate_straight(p)
    assert not size_errors(g)
    assert_closed_and_outwards(g.standard)
    assert joint_turns(p.series) == 1
    plan = [((.144, .235), (.46, -.235)), ((.54, -.235), (.856, .235))]
    plan.extend(((r / 1000, -.235), (r / 1000, .235)) for r in rungs)
    for line, expected in zip(g.symbol[3:], plan, strict=True):
        for vertex, position in zip(line, expected, strict=True):
            assert vertex == pytest.approx(position, abs=1e-9)
    parts = _parts(g.standard)
    assert len(parts) == 4 + 6 + 4 * 2 + 3
    for r in rungs:
        rail, = [part for part in parts if all(abs(a - r / 1000) < .025 and c > .21 for a, _, c in part)]
        assert all(math.hypot(a - r / 1000, c - .235) == pytest.approx(.024, abs=1e-9) for a, _, c in rail)
    chords = [part for part in parts if any(x == 0 for x, _, _ in part)]
    for chord in chords:
        cy, cz = (math.copysign(.235, a) for a in chord[0][1:])
        for centre in (.092, .908):
            x, y, z = (centre + .005, cy, .265) if cz > 0 else (centre + .005, cy + math.copysign(.03, cy), cz)
            assert min(math.dist((x, y, z), v) for v in chord) < 1e-9


def test_transverse_insert_pin_pierces_both_walls_and_clears_its_seat(fixture_catalog, assert_closed_and_outwards):
    p = _smooth_receivers(fixture_catalog)
    p = _series(p, pin_layout="horizontal", insert_cap_offset=_mm(p, 70), insert_cap_diameter=_mm(p, 9))
    p = dataclasses.replace(p, insert_cap_layout="horizontal", insert_cap_inner_diameter=_mm(p, 6),
                            insert_cap_slot_angle=14.4, insert_cap_bevel_angle=15,
                            insert_pin_shank=_mm(p, 10), insert_pin_hole=_mm(p, 10.2))
    g = generate_straight(p)
    assert not size_errors(g)
    assert_closed_and_outwards(g.standard)
    parts = _parts(g.standard)
    for chord in (part for part in parts if any(x == 0 for x, _, _ in part)):
        cy, cz = (math.copysign(CHORD_YZ, a) for a in chord[0][1:])
        for centre, sign in ((.070, 1), (.930, -1)):
            # Four closed rims where the hole enters and exits the cylindrical walls.
            rims = collections.Counter()
            for x, y, z in chord:
                if abs(math.hypot(x - centre, z - cz) - .0051) < 1e-9:
                    rims[round(math.copysign(math.hypot(y - cy, z - cz) * 1000, y - cy))] += 1
            assert rims == {-25: 28, -13: 28, 13: 28, 25: 28}
            pin, = [part for part in parts if all(abs(y - cy) <= .0250001 and
                    math.hypot(x - centre, z - cz) <= .0050001 for x, y, z in part)]
            assert {round(math.hypot(x - centre, z - cz) * 1e6) for x, _, z in pin} == {3000, 4500, 5000}
            assert min(abs(math.atan2(z - cz, sign * (x - centre))) for x, _, z in pin) == pytest.approx(math.radians(7.2))
            assert max(abs(y) for _, y, _ in pin) == pytest.approx(.15)
            assert min(abs(y) for _, y, _ in pin) > .1


def test_horizontal_webs_share_their_own_diameter_and_stations(fixture_catalog, assert_closed_and_outwards):
    p = _product(fixture_catalog)
    p = _series(p, width=_mm(p, 580), height=_mm(p, 1010), chord_od=_mm(p, 60), brace_od=_mm(p, 48),
                plan_brace_od=_mm(p, 30), cross_od=_mm(p, 48), diagonal_faces="all",
                corner_gusset_leg=_mm(p, 100), corner_gusset_thickness=_mm(p, 5), frame_inset=_mm(p, 104),
                receiver_rings=1, receiver_length=_mm(p, 70), receiver_od=_mm(p, 58.8), receiver_bore=_mm(p, 46),
                pin_hole=_mm(p, 17), pin_exit=_mm(p, 14), pin_offset=_mm(p, 29), pin_layout="horizontal")
    p = dataclasses.replace(p, length=_mm(p, 800), brace_panels=1, first_diagonal="down", first_top_diagonal="up",
                            diagonal_spans=((163, 637),), top_spans=((140, 660),))
    g = generate_straight(p)
    assert not size_errors(g)
    assert_closed_and_outwards(g.standard)
    assert g.symbol[3] == ((.14, -.26), (.66, .26))
    parts = _parts(g.standard)
    assert len(parts) == 4 + 2 + 8 + 4
    for sign in (-1, 1):
        top, = [part for part in parts if all(abs(z - sign * .475) < .016 for _, _, z in part)
                and min(x for x, _, _ in part) < .25 and max(x for x, _, _ in part) > .55]
        side, = [part for part in parts if all(abs(y - sign * .26) < .025 for _, y, _ in part)
                 and min(x for x, _, _ in part) < .25 and max(x for x, _, _ in part) > .55]
        for x, y, z in top:
            assert math.hypot(z - sign * .475, (x - .4 - y) / math.sqrt(2)) == pytest.approx(.015)
        for x, y, z in side:
            distance = (.95 * (x - .4) + .474 * z) / math.hypot(.95, .474)
            assert math.hypot(y - sign * .26, distance) == pytest.approx(.024)


def _rolling_box(catalog):
    p = _product(catalog)
    p = _series(p, width=_mm(p, 596), height=_mm(p, 826), chord_od=_mm(p, 56), brace_od=_mm(p, 32),
                plan_brace_od=_mm(p, 23), cross_od=_mm(p, 40), diagonal_faces="all",
                corner_gusset_leg=_mm(p, 72), corner_gusset_thickness=_mm(p, 4), frame_inset=_mm(p, 112),
                receiver_rings=1, receiver_length=_mm(p, 67), receiver_od=_mm(p, 54), receiver_bore=_mm(p, 39),
                pin_hole=_mm(p, 15), pin_exit=_mm(p, 12), pin_offset=_mm(p, 31), pin_layout="horizontal")
    return dataclasses.replace(
        p, brace_panels=4, first_diagonal="up", first_top_diagonal="up",
        diagonal_spans=((190, 643), (684, 1170), (1820, 2290), (2380, 2780)),
        top_spans=((200, 600), (670, 1180), (1810, 2230), (2400, 2770)),
        bottom_spans=((220, 560), (615, 1190), (1830, 2210), (2390, 2760)),
        internal_frames=(1290, 1710), frame_cutback=_mm(p, 17),
        castor_diameter=_mm(p, 84), rolling_height=_mm(p, 930),
        castors=((388, -142, 13), (524, 142, 0), (1500, -121, -27),
                 (1500, 121, 157), (2410, -142, 165), (2568, 142, 180)))


def test_castors_preserve_the_joint_grid_and_roll_with_the_axles(fixture_catalog, assert_closed_and_outwards):
    p = _rolling_box(fixture_catalog)
    g = generate_straight(p)
    assert not size_errors(g)
    assert {"castors", "internal_frames", "bottom_spans"} <= set(g.estimated)
    assert [joint.pos for joint in g.connections] == [(0, 0, 0), (3, 0, 0)]
    assert all(joint.turns == 1 for joint in g.connections)
    assert g.expected_hi == pytest.approx((3, .298, .413))
    assert g.expected_lo == pytest.approx((0, -.298, .413 - .930))
    for mesh in (g.standard, g.simple):
        assert_closed_and_outwards(mesh)
        # Each roller touches the floor at both edges of its tread. Its
        # midpoint must trail the pivot in the measured direction.
        floor = min(z for x, y, z in mesh.vertices)
        assert abs(floor - g.expected_lo[2]) < .001
        mounts = [part for part in _parts(mesh) if min(w for _, _, w in part) < -.5]
        assert len(mounts) == 5
        assert all(max(w for _, _, w in part) > -.37 for part in mounts)
        for x, y, angle in p.castors:
            a = math.radians(angle)
            cx = x / 1000 + .084 * .41 * math.cos(a)
            cy = y / 1000 + .084 * .41 * math.sin(a)
            points = [(u, v) for u, v, w in mesh.vertices if abs(w - floor) < 1e-9 and math.hypot(u-cx, v-cy) < .05]
            assert len(points) == 2
            assert [(p+q)/2 for p, q in zip(*points)] == pytest.approx([cx, cy])
            assert math.dist(*points) == pytest.approx(.084 * .444)
    assert len(g.simple.faces) * 4 < len(g.standard.faces)


def test_wheeled_box_has_independent_bottom_spans_and_plain_internal_frames(fixture_catalog):
    p = _rolling_box(fixture_catalog)
    g = generate_straight(p)
    for x in p.internal_frames:
        assert any(len(line) == 2 and line[0] == pytest.approx((x / 1000, -.27))
                   and line[1] == pytest.approx((x / 1000, .27)) for line in g.symbol)
    parts = _parts(g.standard)
    for z, spans in ((.385, p.top_spans), (-.385, p.bottom_spans)):
        a, b = (v / 1000 for v in spans[0])
        member, = [part for part in parts if all(abs(h - z) < .012 and a < x < b for x, y, h in part)
                   and min(y for x, y, h in part) < -.2 and max(y for x, y, h in part) > .2]
        for x, y, h in member:
            axis = ((x - a) * .54 - (y + .27) * (b - a)) / math.hypot(.54, b - a)
            assert math.hypot(axis, h - z) == pytest.approx(.0115)
    # Paired pivots share a single tie. Outboard arms end short of the centre.
    mounts = [part for part in parts if min(h for x, y, h in part) < -.5
              and all(h < -.34 for x, y, h in part) and max(h for x, y, h in part) > -.36]
    assert len(mounts) == 5
    assert sum(min(y for x, y, h in part) < 0 < max(y for x, y, h in part) for part in mounts) == 1


def test_cutback_leaves_short_flats_at_the_saddle_on_both_sides_of_the_frame(assert_closed_and_outwards):
    from bsd_library.geometry.fork_frame import receiver_frame

    radius, cutback = .027, .026
    rail = receiver_frame(.18, .29, .41, .034, radius, cutback)
    assert_closed_and_outwards(rail)
    # The two member ends meet on a straight line between the shoulders.
    reach = math.sqrt(radius**2 - cutback**2)
    for sy, sz, end in itertools.product((-1, 1), repeat=3):
        corner = (.18 + end * reach, sy * (.29 - cutback), sz * (.41 - cutback))
        assert min(math.dist(corner, p) for p in rail.vertices) < 1e-12
        outer = (.18, sy * (.29 + radius), sz * (.41 - cutback))
        assert min(math.dist(outer, p) for p in rail.vertices) < 1e-12


def test_castors_share_an_open_tie_only_where_specified(assert_closed_and_outwards):
    from bsd_library.geometry.castor import assemblies

    wheels = ((240, -130, 10), (720, -100, 0), (720, 100, 180))
    args = (wheels, .084, .27, -.385, .026, .0215, .0203)
    stub, (solid, simple, lines) = assemblies(*args)
    same, (tie, low, plan) = assemblies(*args, wall=.0038)
    assert same == stub
    assert (simple, lines) == (low, plan)
    assert_closed_and_outwards(tie)
    assert len(_parts(tie)) == 1
    # The bore breaks through each shoulder. Check the inner and outer
    # edges of both openings, then the exposed stems between the flats.
    def present(point, mesh):
        return any(math.dist(point, v) < 1e-8 for v in mesh.vertices)

    for side in (-1, 1):
        for sign in (-1, 1):
            for radius in (.0177, .0215):
                rim = (.72, side * .2497, -.385 + sign * radius)
                assert present(rim, tie)
                assert present(rim, solid) == (radius == .0215)
            stem = (.72, side * (.1 + .084 * .1096966), -.385 + sign * .084 * .1915)
            assert present(stem, tie)
            assert not present(stem, solid)


def test_rolled_inset_bars_keep_the_plate_back_and_open_the_bolt_mouth(
    fixture_catalog, assert_closed_and_outwards,
):
    p = _inset_product(fixture_catalog)
    rolled = dataclasses.replace(p, plate_corner_cut=_mm(p, 58), plate_edge_radius=_mm(p, 4),
                                 bolt_edge_radius=_mm(p, 1.5))
    g = generate_straight(rolled)
    assert_closed_and_outwards(g.standard)
    assert g.simple == generate_straight(p).simple
    assert not size_errors(g)
    for sy, sz in itertools.product((-1, 1), repeat=2):
        for x, sign in ((0., 1), (3., -1)):
            def has(depth, y, z):
                target = x + sign * depth, sy * y, sz * z
                return any(math.dist(v, target) < 1e-9 for v in g.standard.vertices)

            assert has(.010, .132, .074)
            assert has(.004, .132, .074)
            assert has(0, .128, .074 - .004 * (math.sqrt(2) - 1))
            assert has(0, .056, .128)
            assert has(0, .0965, .087)
            assert has(.0015, .095, .087)
            assert has(.010, .095, .087)
            assert not has(0, .095, .087)


def test_bevelled_bores_and_half_round_returns_follow_the_piece_fitting(fixture_catalog, assert_closed_and_outwards):
    p = _inset_product(fixture_catalog)
    piece = dataclasses.replace(p, plate_corner_cut=_mm(p, 59), plate_edge_radius=_mm(p, 3),
                                bolt_edge_bevel=_mm(p, 2), plate_return_radius=_mm(p, 5),
                                end_fitting={"bolt_hole": _mm(p, 18), "end_plate_inset": _mm(p, 17)})
    g = generate_straight(piece)
    assert_closed_and_outwards(g.standard)
    assert not size_errors(g)
    assert g.simple == generate_straight(p).simple
    for sy, sz in itertools.product((-1, 1), repeat=2):
        for end, direction in ((0., 1), (3., -1)):
            points = [((x - end) * direction, sy * y, sz * z) for x, y, z in g.standard.vertices]
            # Three rings only. A rounded mouth would leave intermediate samples.
            rings = {(round(x, 6), round(math.hypot(y - .087, z - .087), 6))
                     for x, y, z in points if x <= .010001 and math.hypot(y - .087, z - .087) < .012}
            assert rings == {(0., .011), (.002, .009), (.010, .009)}
            assert min(math.dist(q, (.010, .133, .073)) for q in points) < 1e-9
            nose = [(x, y) for x, y, z in points if .028999 < x < .035 and .052 < y < .064 and z > .12]
            assert len(nose) >= 13
            assert max(x for x, y in nose) == pytest.approx(.034)
            for x, y in nose:
                assert math.hypot(x - .029, y - .058) == pytest.approx(.005)


def test_open_frame_tubes_have_sloping_cuts_tangent_to_the_chords(
    fixture_catalog, assert_closed_and_outwards,
):
    p = _inset_product(fixture_catalog)
    p = _series(p, end_frame_wall=_mm(p, 3), end_frame_cut=_mm(p, 12.5), end_frame_width=_mm(p, 25))
    g = generate_straight(p)
    assert_closed_and_outwards(g.standard)
    tubes = [part for part in _parts(g.standard) if len(part) == 16 and
             abs(max(x for x, y, z in part) - min(x for x, y, z in part) - .048) < 1e-9]
    assert len(tubes) == 8
    for tube in tubes:
        assert len({round(x, 6) for x, y, z in tube}) == 4
        for _, y, z in tube:
            along, across = sorted((abs(y), abs(z)))
            d = across - .125
            assert round(d, 6) in {0, .003, .022, .025}
            # The 1 in 2 cut touches the nearest vertex at 27 degrees.
            angle = math.radians(27)
            reach = .025 * math.cos(angle) + .5 * (.025 * math.sin(angle) - d)
            assert .125 - along == pytest.approx(reach, abs=1e-10)


@pytest.mark.parametrize("diameter", [.048, .024])
def test_sloped_frame_web_follows_the_chord_facets_between_rim_points(diameter):
    from bsd_library.geometry.inset import fitted_tube

    start = (0, 0, 0)
    end = (.24, 0, .24) if diameter < .048 else (0, .24, 0)
    step = math.tau / 120
    tube = fitted_tube(start, end, diameter, 120, .024, chord_sides=120)
    n = len(tube.vertices) // 2
    for ring, origin in ((tube.vertices[:n], start), (tube.vertices[n:], end)):
        for a, b in zip(ring, ring[1:] + ring[:1]):
            # The whole edge lies on one plane even where two facets meet.
            y, z = ((a[k] + b[k]) / 2 - origin[k] for k in (1, 2))
            support = max(y * math.cos(t) + z * math.sin(t) for t in ((i + .5) * step for i in range(120)))
            assert support == pytest.approx(.024 * math.cos(step / 2), abs=1e-10)


def test_flat_tie_ends_on_the_chord_facet_at_each_shoulder(assert_closed_and_outwards):
    from bsd_library.geometry.inset import fitted_tube

    tie = fitted_tube((0, -.15, 0), (0, .15, 0), .048, 120, .024, chord_sides=120, cutback=.014)
    assert_closed_and_outwards(tie)
    assert max(abs(y) for x, y, z in tie.vertices) == pytest.approx(.136)
    ends = [(x, z) for x, y, z in tie.vertices if abs(y - .136) < 1e-9]
    assert max(abs(x) for x, z in ends) == pytest.approx(.014, abs=.00002)
    assert min(abs(y) for x, y, z in tie.vertices) == pytest.approx(.126)


def _corner_product(catalog):
    p = _sized(_product(catalog), 460, 460)
    p = _plated(p, bar=102, centres=300, hole=15, end_plate_bars="clipped-corners", end_plate_return=_mm(p, 25),
                cross_tubes="alternating-frames", diagonal_faces="sides", cross_od=_mm(p, 50))
    return dataclasses.replace(
        p, brace_panels=4, first_diagonal="up", first_section_brace="down",
        diagonal_spans=((110, 710), (820, 1430), (1570, 2180), (2290, 2890)),
        section_braces=(1860,), frame_cutback=_mm(p, 14), corner_plate_offset=_mm(p, 29))


@pytest.mark.parametrize("direction", ["up", "down"])
def test_corner_frames_with_independent_tie_pairs(fixture_catalog, assert_closed_and_outwards, direction):
    p = _sized(_corner_product(fixture_catalog), 410, 410, "centres")
    p = _series(p, cross_tubes=None)
    p = dataclasses.replace(p, cross_positions=(1240,), first_section_brace=direction)
    g = generate_straight(p)
    assert_closed_and_outwards(g.standard)
    assert_closed_and_outwards(g.simple)
    assert not size_errors(g)
    assert g.expected_hi == pytest.approx((3, .230, .230))
    assert [joint.turns for joint in g.connections] == [4, 4]
    assert set(g.estimated) == {"cross_positions", "diagonal_spans", "section_braces"}
    assert len(_parts(g.simple)) == 4
    # Four chords, two full end frames, eight plates, eight side
    # diagonals, a single pair of ties and a separate section brace.
    parts = _parts(g.standard)
    assert len(parts) == 4 + 2 + 8 + 8 + 2 + 1
    ties = [part for part in parts if all(abs(x - 1.24) < .026 for x, _, _ in part)]
    assert len(ties) == 2
    for part in ties:
        assert max(abs(y) for _, y, _ in part) == pytest.approx(.205 - .014)
        assert max(x for x, _, _ in part) - min(x for x, _, _ in part) == pytest.approx(.050)
    assert sorted(min(z for _, _, z in part) for part in ties) == pytest.approx([-.230, .180])
    section, = [part for part in parts if all(abs(x - 1.86) < .013 for x, _, _ in part)]
    assert all((y * z > 0) == (direction == "up") for _, y, z in section)
    assert [line[0][0] for line in g.symbol if len(line) == 2 and line[0][0] == line[1][0]] == pytest.approx(
        [.035, 1.24, 2.965])


@pytest.mark.parametrize("radius", [0, 4])
def test_individual_corner_plates_clear_the_chords_and_bolts(fixture_catalog, assert_closed_and_outwards, radius):
    p = _corner_product(fixture_catalog)
    if radius:
        p = dataclasses.replace(p, corner_plate_radius=_mm(p, radius))
    g = generate_straight(p)
    assert_closed_and_outwards(g.standard)
    assert_closed_and_outwards(g.simple)
    assert not size_errors(g)
    assert [joint.turns for joint in g.connections] == [1, 1]
    assert len(_parts(g.simple)) == 4
    for x, sign in ((0, 1), (3, -1)):
        # Topology alone does not catch a triangle that folds over the
        # adjacent fan on a plate face. Check every projected triangle.
        for face in g.standard.faces:
            if len(face) != 3:
                continue
            a, b, c = (g.standard.vertices[j] for j in face)
            if all(abs(v[0] - x) < 1e-10 for v in (a, b, c)):
                area = (b[1] - a[1]) * (c[2] - a[2]) - (c[1] - a[1]) * (b[2] - a[2])
                assert sign * area < 0
        for sy, sz in itertools.product((-1, 1), repeat=2):
            def exists(depth, y, z):
                target = x + sign * depth, sy * y, sz * z
                return any(math.dist(v, target) < 1e-9 for v in g.standard.vertices)

            assert exists(0, .1575, .15)
            assert exists(.01, .1575, .15)
            for offset in (.029 + radius / 1000, .131 - radius / 1000):
                assert exists(0, .205, .205 - math.sqrt(2) * offset)
            assert exists(.035, .180, .205 - math.sqrt(2) * .131 + .025)
            assert exists(0, .205, .205 - .025)


def test_independent_upper_and_lower_ties_on_round_frames(fixture_catalog, assert_closed_and_outwards):
    p = _series(_corner_product(fixture_catalog), cross_tubes=None)
    p = dataclasses.replace(p, cross_positions=(635, 1025, 2280))
    paired = generate_straight(p)
    explicit = generate_straight(dataclasses.replace(p, cross_faces=("both",) * 3))
    assert explicit.standard == paired.standard and explicit.symbol == paired.symbol
    assert "cross_faces" not in paired.estimated
    g = generate_straight(dataclasses.replace(p, cross_faces=("bottom", "both", "top")))
    assert_closed_and_outwards(g.standard)
    assert g.simple == paired.simple and g.connections == paired.connections
    assert "cross_faces" in g.estimated
    parts = _parts(g.standard)
    assert len(parts) == len(_parts(paired.standard)) - 2
    for x, levels in ((.635, [-.205]), (1.025, [-.205, .205]), (2.28, [.205])):
        ties = [part for part in parts if all(abs(i - x) < .026 for i, _, _ in part)]
        assert sorted(min(z for _, _, z in part) + .025 for part in ties) == pytest.approx(levels)
    # An upper tie appears in plan once, even where it shares a station.
    assert [a[0] for a, b in (line for line in g.symbol if len(line) == 2) if a[0] == b[0]] == pytest.approx(
        [.035, 1.025, 2.28, 2.965])


@pytest.mark.parametrize("width,height", [(460, 630), (630, 460)])
def test_corner_frames_keep_both_chord_pitches(fixture_catalog, assert_closed_and_outwards, width, height):
    p = _sized(_corner_product(fixture_catalog), width, height)
    p = _series(p, bolt_centres=_mm(p, width - 160), bolt_centres_vertical=_mm(p, height - 160))
    g = generate_straight(p)
    assert not size_errors(g)
    assert_closed_and_outwards(g.standard)
    assert_closed_and_outwards(g.simple)
    half, rise = (width - 50) / 2000, (height - 50) / 2000
    for x, sy, sz in itertools.product((0, 3), (-1, 1), (-1, 1)):
        # Outer rim of each hole. Each centre is 55 mm in from both chord axes.
        rim = (x, sy * (half - .055 + .0075), sz * (rise - .055))
        assert min(math.dist(v, rim) for v in g.standard.vertices) < 1e-9
        seat = (.035 if x == 0 else 2.965, sy * (half - .025), sz * (rise + .025 - math.sqrt(2) * .131))
        assert min(math.dist(v, seat) for v in g.standard.vertices) < 1e-9
    parts = _parts(g.standard)
    ties = [part for part in parts if all(abs(x - .7675) <= .025001 for x, _, _ in part)]
    assert len(ties) == 2
    assert sorted(round((min(z for _, _, z in part) + max(z for _, _, z in part)) / 2, 6)
                  for part in ties) == pytest.approx([-rise, rise])
    frame, = [part for part in parts if all(abs(x - 1.5) <= .025001 for x, _, _ in part)]
    assert max(z for _, _, z in frame) == pytest.approx(rise + .025)
    assert max(y for _, y, _ in frame) == pytest.approx(half + .025)

    # Check the rims and the edges between samples against the actual chord
    # facets. The transverse brace no longer points at a 45 degree vertex.
    brace, = [part for part in parts if all(abs(x - 1.86) < .025 for x, _, _ in part)]
    step = math.tau / 120
    n = len(brace) // 2
    samples = list(brace)
    for rim in (brace[:n], brace[n:]):
        samples.extend(tuple((a + b) / 2 for a, b in zip(rim[i - 1], point)) for i, point in enumerate(rim))
    for _, y, z in samples:
        sign = 1 if y > 0 else -1
        dy, dz = y - sign * half, z + sign * rise
        normal = (math.floor(math.atan2(dz, dy) / step) + .5) * step
        assert dy * math.cos(normal) + dz * math.sin(normal) == pytest.approx(.025 * math.cos(step / 2))


def test_even_bays_have_full_frames_and_odd_bays_have_light_upper_tubes(fixture_catalog):
    p = _corner_product(fixture_catalog)
    g = generate_straight(p)
    parts = _parts(g.standard)
    assert {"diagonal_spans", "section_braces"} <= set(g.estimated)
    assert len(parts) == 4 + 8 + 3 + 4 + 8 + 1
    for i in range(5):
        x = .035 + i * (3 - .070) / 4
        centred = [part for part in parts if max(abs(a-x) for a, _, _ in part) <= .025001]
        if i % 2:
            assert len(centred) == 2
            upper, lower = sorted(centred, key=lambda part: -part[0][2])
            assert max(a for a, _, _ in upper) == pytest.approx(x + p.series.brace_od.value / 2000)
            assert max(a for a, _, _ in lower) == pytest.approx(x + .025)
            assert max(b for _, b, _ in lower) == pytest.approx(.191)
        else:
            assert any(min(c for _, _, c in part) < -.2 < .2 < max(c for _, _, c in part)
                       for part in centred)


@pytest.mark.parametrize("rounding", [0, 4])
def test_rectangular_frame_corner_plates_overlap_the_rails_but_returns_stop_inside(
        fixture_catalog, assert_closed_and_outwards, rounding):
    p = _corner_product(fixture_catalog)
    p = _series(p, cross_tubes="alternating", end_plate_inset=_mm(p, 15), end_frame_alignment="outside",
                end_frame_depth=_mm(p, 50), end_frame_width=_mm(p, 25),
                end_frame_wall=_mm(p, 3), end_frame_cut=_mm(p, 12))
    p = dataclasses.replace(p, corner_plate_radius=_mm(p, rounding) if rounding else None,
                            panel_nodes=(60, 780, 1500, 2220, 2940), panel_run=660, diagonal_spans=(),
                            section_braces=(), first_section_brace=None)
    g = generate_straight(p)
    assert not size_errors(g)
    assert_closed_and_outwards(g.standard)
    assert_closed_and_outwards(g.simple)
    assert [c.turns for c in g.connections] == [4, 4]
    parts = _parts(g.standard)
    assert len(parts) == 4 + 8 + 8 + 8 + 3  # chords, rails, plates, diagonals, ties
    for station, height in ((.78, .205), (1.50, -.205), (2.22, .205)):
        tie, = [part for part in parts if all(abs(x - station) < .0251 for x, _, _ in part)]
        assert max(z for _, _, z in tie) == pytest.approx(height + .025)
    for end, direction in ((0, 1), (3, -1)):
        plates = [part for part in parts if all(abs(x - end) < .0351 for x, _, _ in part)]
        assert len(plates) == 4
        # A polygon spanning both rails can contain several collinear
        # points and yield a zero-area triangle in Blender.
        vertices = set().union(*plates)
        for face in g.standard.faces:
            if g.standard.vertices[face[0]] in vertices:
                assert len(face) <= 4
        for plate in plates:
            assert max(max(abs(y), abs(z)) for x, y, z in plate) == pytest.approx(.215)
            lip = [(abs(y), abs(z)) for x, y, z in plate if abs(x - end - direction * .035) < 1e-9]
            assert len(lip) == 4 and all(max(pair) == pytest.approx(.205) for pair in lip)
            for depth in (0, .01):
                rim = [v for v in plate if abs(v[0] - end - direction * depth) < 1e-9 and
                       abs(math.hypot(abs(v[1]) - .15, abs(v[2]) - .15) - .0075) < 1e-9]
                assert len(rim) == 64


@pytest.mark.parametrize("horizontal", [False, True])
@pytest.mark.parametrize("rolled", [False, True])
def test_rectangular_hole_pattern_on_chamfered_bars(fixture_catalog, assert_closed_and_outwards, horizontal, rolled):
    p = _inset_product(fixture_catalog)
    y, z = (75, 117) if horizontal else (117, 75)
    p = _sized(p, 300 if horizontal else 360, 360 if horizontal else 300)
    p = _series(p, end_plate_bars="top-bottom" if horizontal else "sides",
                bolt_centres=_mm(p, 2 * y), bolt_centres_vertical=_mm(p, 2 * z))
    if rolled:
        p = dataclasses.replace(p, plate_corner_cut=_mm(p, 56), plate_edge_radius=_mm(p, 2),
                                bolt_edge_radius=_mm(p, 1))
    g = generate_straight(p)
    assert not size_errors(g)
    assert_closed_and_outwards(g.standard)
    assert [c.turns for c in g.connections] == [2, 2]
    for x0, x1 in PLATE_ENDS:
        for sy, sz in itertools.product((-1, 1), repeat=2):
            assert len(_hole_vertices(g.standard, x0, x1, sy * y / 1000, sz * z / 1000)) >= 40
            assert not _hole_vertices(g.standard, x0, x1, sy * z / 1000, sz * y / 1000)


@pytest.mark.parametrize("cut", [None, "flat"])
def test_recessed_tie_leaves_the_post_saddle_on_the_chord_alone(fixture_catalog, cut):
    p = _inset_product(fixture_catalog)
    p = _series(p, brace_verticals=True, cross_od=_mm(p, 50), cross_wall=_mm(p, 3),
                end_frame_depth=_mm(p, 50), end_frame_width=_mm(p, 25), end_frame_wall=_mm(p, 3),
                end_frame_cut=_mm(p, 11), brace_wall=_mm(p, 3), diagonal_run=_mm(p, 250), brace_inset=_mm(p, 50))
    p = dataclasses.replace(p, brace_panels=4, frame_cutback=_mm(p, 16), diagonal_cut=cut)
    # The middle post has a 12.5 mm radius. The ties stop 16 mm from its centre.
    post, = [part for part in _parts(generate_straight(p).standard)
             if all(abs(x - 1.5) < .013 and abs(y - .125) < .013 for x, y, z in part)]
    step = math.tau / 120
    for x, y, z in post:
        dy, dz = y - .125, abs(z) - .125
        support = max(dy * math.cos(t) + dz * math.sin(t) for t in ((i + .5) * step for i in range(120)))
        assert support == pytest.approx(.025 * math.cos(step / 2), abs=1e-10)


def test_flat_side_web_keeps_the_internal_brace_between_opposite_chords(fixture_catalog, assert_closed_and_outwards):
    p = _inset_product(fixture_catalog)
    p = _series(p, brace_verticals=True, cross_od=_mm(p, 50), cross_wall=_mm(p, 3),
                end_frame_depth=_mm(p, 50), end_frame_width=_mm(p, 25), end_frame_wall=_mm(p, 3),
                end_frame_cut=_mm(p, 11), brace_wall=_mm(p, 3), diagonal_run=_mm(p, 250), brace_inset=_mm(p, 50))
    p = dataclasses.replace(p, brace_panels=4, frame_cutback=_mm(p, 16), diagonal_cut="flat",
                            section_braces=(900,), first_section_brace="down")
    g = generate_straight(p)
    assert_closed_and_outwards(g.standard)
    # At the centre, a section diagonal crosses from one side to the other.
    internal = [part for part in _parts(g.standard) if all(abs(x - .9) < .013 for x, y, z in part)]
    assert len(internal) == 1
    assert max(y for x, y, z in internal[0]) > .1 and min(y for x, y, z in internal[0]) < -.1
    # The first panel centre is at 412.5 mm. The lower flat is 100 mm below the axis.
    rim = [(x, y) for x, y, z in g.standard.vertices if abs(z + .1) < 1e-8
           and abs(x - .3125) < .021 and abs(y - .125) < .013]
    assert {round(math.hypot((x - .3125) / math.sqrt(2), y - .125), 7) for x, y in rim} == {.0125, .0095}


def test_plain_corner_plates_end_at_the_frame_tangents(fixture_catalog, assert_closed_and_outwards):
    p = _sized(_corner_product(fixture_catalog), 460, 630)
    p = _series(p, end_plate_return=None, bolt_centres_vertical=_mm(p, 470))
    g = generate_straight(p)
    assert_closed_and_outwards(g.standard)
    assert not size_errors(g)
    parts = _parts(g.standard)
    for x, sign in ((0., 1), (3., -1)):
        plates = [part for part in parts if max(abs(a - x) for a, _, _ in part) < .011]
        assert len(plates) == 4
        for part in plates:
            depths = {round(sign * (a - x), 6) for a, _, _ in part}
            assert depths == {0., .01}
            assert len([a for a, _, _ in part if abs(a - x) < 1e-9]) == 4 + 64
        frame, = [part for part in parts if max(abs(a - x) for a, _, _ in part) < .061 and part not in plates]
        assert min(abs(a - x) for a, _, _ in frame) == pytest.approx(.01)


@pytest.mark.parametrize("inset", [1.25, 13.0])
def test_setback_follows_chord_flats_at_both_lips(fixture_catalog, assert_closed_and_outwards, inset):
    from bsd_library.geometry.inset import SETBACK_CHORD_SIDES

    p = _sized(_inset_product(fixture_catalog), 300, 360)
    p = _series(p, end_plate_bars="top-bottom", end_plate_return=None, end_frame_setback=_mm(p, inset),
                bolt_centres=_mm(p, 150), bolt_centres_vertical=_mm(p, 234),
                cross_od=p.series.chord_od, brace_verticals=True, diagonal_run=_mm(p, 300))
    p = dataclasses.replace(p, brace_panels=2)
    g = generate_straight(p)
    assert not size_errors(g)
    assert_closed_and_outwards(g.standard)
    assert g.simple == generate_straight(_series(p, end_frame_setback=None)).simple
    # Frame members run 48 mm back from the 10 mm plates, with their
    # edges inset from the outside of the section, independently of the bars.
    step = math.tau / SETBACK_CHORD_SIDES
    angles = [(i + .5) * step for i in range(SETBACK_CHORD_SIDES)]
    for x in (.058, 2.942):
        frame = [(y, z) for u, y, z in g.standard.vertices if abs(u - x) < 1e-10]
        assert max(abs(y) for y, _ in frame) == pytest.approx(.15 - inset / 1000)
        assert max(abs(z) for _, z in frame) == pytest.approx(.18 - inset / 1000)
        for y, z in frame:
            dy, dz = abs(y) - .125, abs(z) - .155
            support = max(dy * math.cos(a) + dz * math.sin(a) for a in angles)
            assert support == pytest.approx(.025 * math.cos(step / 2), abs=1e-10)
    posts = [part for part in _parts(g.standard)
             if all(abs(x - 1.5) < .013 and abs(y) > .11 for x, y, z in part)]
    assert len(posts) == 2
    for post in posts:
        for x, y, z in post:
            t = min(abs(x - 1.5), .125 - abs(y))
            assert max(t * math.cos(a) + (.155 - abs(z)) * math.sin(a)
                       for a in angles) == pytest.approx(.025 * math.cos(step / 2), abs=1e-10)


def test_flat_side_bars_on_a_wide_frame_have_no_returns(fixture_catalog, assert_closed_and_outwards):
    p = _sized(_inset_product(fixture_catalog), 360, 300)
    p = _series(p, end_plate_return=None, end_frame_setback=_mm(p, 1.25),
                bolt_centres=_mm(p, 234), bolt_centres_vertical=_mm(p, 150))
    g = generate_straight(p)
    assert_closed_and_outwards(g.standard)
    assert not size_errors(g)
    assert not _box_shells(g.standard)
    assert [point.turns for point in g.connections] == [2, 2]
    for x0, x1 in PLATE_ENDS:
        for sy in (-1, 1):
            assert rectangle(x0, round(sy * .122 - .04, 6), x1, round(sy * .122 + .04, 6)) in _rounded(g.symbol)
            for sz in (-1, 1):
                assert len(_hole_vertices(g.standard, x0, x1, sy * .117, sz * .075)) >= 40


@pytest.mark.parametrize("inner", [110, 132])
def test_both_bolt_pitches_go_through_each_horizontal_bar(fixture_catalog, assert_closed_and_outwards, inner):
    p = _sized(_inset_product(fixture_catalog), 300, 360)
    p = _series(p, end_plate_bars="top-bottom", end_plate_return=None,
                bolt_centres=_mm(p, 174), bolt_centres_inner=_mm(p, inner), bolt_centres_vertical=_mm(p, 234))
    g = generate_straight(p)
    assert_closed_and_outwards(g.standard)
    assert not size_errors(g)
    assert g.simple == generate_straight(_series(p, bolt_centres_inner=None)).simple
    for x0, x1 in PLATE_ENDS:
        plates = [part for part in _parts(g.standard) if all(x0 - 1e-9 <= x <= x1 + 1e-9 for x, _, _ in part)]
        assert len(plates) == 2
        # A watertight ring can still have a triangle folded back over
        # the opening. Every cap triangle must face out of the plate.
        plate_vertices = set().union(*plates)
        for face in g.standard.faces:
            points = [g.standard.vertices[v] for v in face]
            if points[0] not in plate_vertices:
                continue
            for plane, sign in ((x0, -1), (x1, 1)):
                if not all(abs(x - plane) < 1e-9 for x, _, _ in points):
                    continue
                _, u, v = points[0]
                for (_, a, b), (_, c, d) in zip(points[1:], points[2:]):
                    assert sign * ((a - u) * (d - v) - (b - v) * (c - u)) > 0
        for z in (-.117, .117):
            for y in (-.087, -inner / 2000, inner / 2000, .087):
                bore = _hole_vertices(g.standard, x0, x1, y, z)
                for plane in (x0, x1):
                    assert sum(abs(x - plane) < 1e-9 for x, _, _ in bore) >= 64


@pytest.mark.parametrize("reach", [0, 25])
@pytest.mark.parametrize("equal", [True, False])
def test_round_frames_have_one_piece_horizontal_bars_and_measured_ties(
        fixture_catalog, assert_closed_and_outwards, reach, equal):
    p = dataclasses.replace(_corner_product(fixture_catalog), corner_plate_offset=None)
    p = _series(p, end_plate_bars="top-bottom", end_plate_inset=_mm(p, 25),
                end_plate_height=_mm(p, 410), end_plate_chamfer=_mm(p, 40),
                end_plate_return=_mm(p, reach) if reach else None, bolt_centres_inner=_mm(p, 208),
                upper_tie_od=p.series.cross_od if equal else None)
    if equal:
        p = dataclasses.replace(p, cross_positions=(750, 1510, 2250))
    g = generate_straight(p)
    assert not size_errors(g)
    assert_closed_and_outwards(g.standard)
    assert [joint.turns for joint in g.connections] == ([2, 2] if equal else [1, 1])
    # Four chords, three frames, two tie pairs, eight side webs, a section brace and four bars.
    parts = _parts(g.standard)
    assert len(parts) == 24
    for x0, x1 in PLATE_ENDS:
        bars = [part for part in parts if all(x0 - 1e-9 <= x <= x1 + 1e-9 for x, _, _ in part)]
        if reach:
            # The flange reaches the axes of the posts and ends at their inner tangents.
            front, sign = (0., 1) if x0 == 0 else (3., -1)
            bars = [part for part in parts if all(-1e-9 <= sign * (x - front) <= .035001 for x, _, _ in part)]
            for bar in bars:
                ends = [(abs(y), abs(z)) for x, y, z in bar if abs(sign * (x - front) - .035) < 1e-9]
                assert max(y for y, _ in ends) == pytest.approx(.18)
                assert (min(z for _, z in ends), max(z for _, z in ends)) == pytest.approx((.103, .113))
        assert len(bars) == 2
        for y, z in itertools.product((-.15, -.104, .104, .15), (-.15, .15)):
            assert len(_hole_vertices(g.standard, x0, x1, y, z, .0075)) >= 128
    assert ("cross_positions" in g.estimated) == equal
    if equal:
        assert ((1.51, -.205), (1.51, .205)) in _rounded(g.symbol)
        assert any(all(abs(x - 1.51) < .026 for x, _, _ in part) for part in parts)
    for station in ((.75, 2.25) if equal else (.7675, 2.2325)):
        ties = [part for part in parts if all(abs(x - station) < .026 for x, _, _ in part)]
        assert len(ties) == 2
        for tie in ties:
            diameter = p.series.brace_od.value / 1000 if tie[0][2] > 0 and not equal else .05
            assert 2 * max(abs(x - station) for x, _, _ in tie) == pytest.approx(diameter)


def test_thinner_second_section_brace_keeps_first_and_side_webs(fixture_catalog, assert_closed_and_outwards):
    p = dataclasses.replace(_corner_product(fixture_catalog), section_braces=(410, 1860))
    uniform = generate_straight(p)
    g = generate_straight(dataclasses.replace(p, second_section_brace_od=_mm(p, 18)))
    assert_closed_and_outwards(g.standard)
    assert not size_errors(g)
    assert g.connections == uniform.connections
    assert g.simple == uniform.simple
    assert g.symbol == uniform.symbol
    original, revised = _parts(uniform.standard), _parts(g.standard)
    assert len(original) == len(revised)
    for station, diameter in ((.410, p.series.brace_od.value / 1000), (1.860, .018)):
        match, = [part for part in revised if all(abs(x - station) < .025 for x, _, _ in part)]
        assert 2 * max(abs(x - station) for x, _, _ in match) == pytest.approx(diameter)
    assert sum(part not in original for part in revised) == 1
