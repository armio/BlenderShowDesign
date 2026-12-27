import collections
import dataclasses
import itertools
import math

import pytest

from bsd_library.geometry import frame_inset, generate, joint_turns, panel_count, rectangle, size_errors
from bsd_library.geometry.mesh import MeshData, bounds, digest
from bsd_library.geometry.truss_box import BRACE_SIDES, CHORD_SIDES, generate_straight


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


def _box_shells(mesh):
    """The bounding box of every closed part of `mesh` that has the eight corners of a box."""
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
    return sorted(
        tuple(tuple(round(end(axis), 6) for axis in zip(*points)) for end in (min, max))
        for points in shells.values() if len(points) == 8)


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
    """`product` with a 10 mm plate of four corner parts and these sizes in millimetres; None leaves one out."""
    sizes = {} if inner is None else {"bolt_centres_inner": _quantity(product, inner)}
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

def _pieces(mesh):
    """How many groups of faces of `mesh` are joined through shared vertices."""
    part = list(range(len(mesh.vertices)))

    def root(i):
        while part[i] != i:
            i = part[i]
        return i

    for face in mesh.faces:
        for i in face[1:]:
            part[root(i)] = root(face[0])
    return len({root(face[0]) for face in mesh.faces})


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
    assert (_pieces(plain.standard), _pieces(g.standard)) == (52, pieces)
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

