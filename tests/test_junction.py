import collections
import dataclasses
import itertools
import math

import pytest

from bsd_library.geometry import generate, has_generator, rectangle, size_errors
from bsd_library.geometry.junction import generate_junction
from bsd_library.geometry.mesh import MeshData, bounds, box, corner_parts, digest
from bsd_library.geometry.truss_box import generate_straight

FACES = ("+x", "-x", "+y", "-y", "+z", "-z")


def _product(catalog, ident):
    return next(p for p in catalog.products if p.id == ident)


def _corner(catalog):
    return _product(catalog, "test.box.c3")


def _straight(catalog):
    return _product(catalog, "test.box.3000")


def _with_extents(product, **mm):
    """`product` with exactly these extents, given as px, mx, py, my, pz, mz in millimetres."""
    template = product.extent["+x"]
    names = dict(zip(("px", "mx", "py", "my", "pz", "mz"), FACES))
    extent = {names[key]: dataclasses.replace(template, value=value) for key, value in mm.items()}
    return dataclasses.replace(product, extent=extent)


@pytest.mark.parametrize("axis", range(3))
def test_recessed_plates_follow_the_way_up_and_clip_to_the_block(axis, assert_closed_and_outwards, fixture_catalog):
    corner = _corner(fixture_catalog)
    quantity = corner.series.chord_od
    series = dataclasses.replace(corner.series, end_plate=dataclasses.replace(quantity, value=10.0),
                                 end_plate_bars="sides", end_plate_bar=dataclasses.replace(quantity, value=80.0),
                                 end_plate_recess=dataclasses.replace(quantity, value=15.0))
    way = "+" + "xyz"[axis]
    block = dataclasses.replace(corner, series=series, ways=(way,))
    g = generate_junction(block)
    assert_closed_and_outwards(g.standard)
    up = 0 if axis == 2 else 2
    across = 3 - axis - up
    face = [v for v in g.standard.vertices if v[axis] == g.expected_hi[axis]]
    assert any(abs(p[across]) == pytest.approx(0.07) and abs(p[up]) == pytest.approx(0.135) for p in face)
    assert not any(abs(p[across]) > 0.149 and abs(p[up]) > 0.149 for p in face)
    clipped = _with_extents(block, **{"p" + "xyz"[up]: 140.0, "m" + "xyz"[across]: 143.0})
    g = generate_junction(clipped)
    assert_closed_and_outwards(g.standard)
    assert size_errors(g) == []


def test_junction_matches_record(fixture_catalog):
    corner = _corner(fixture_catalog)
    g = generate_junction(corner)
    assert size_errors(g) == []
    assert g.expected_lo == pytest.approx((-0.16, -0.15, -0.15), abs=1e-9) and g.expected_hi == pytest.approx((0.16, 0.16, 0.15), abs=1e-9)
    assert bounds(g.standard)[0] == pytest.approx(g.expected_lo, abs=1e-9) and bounds(g.standard)[1] == pytest.approx(g.expected_hi, abs=1e-9)
    assert len(g.simple.faces) == 6


def test_junction_connections(fixture_catalog):
    corner = _corner(fixture_catalog)
    g = generate_junction(corner)
    assert [(c.name, c.dir) for c in g.connections] == [
        ("+x", (1.0, 0.0, 0.0)), ("-x", (-1.0, 0.0, 0.0)), ("+y", (0.0, 1.0, 0.0))]
    assert [x for c in g.connections for x in c.pos] == pytest.approx([0.16, 0, 0, -0.16, 0, 0, 0, 0.16, 0], abs=1e-9)


def test_junction_flags_estimates(fixture_catalog):
    corner = _corner(fixture_catalog)
    assert generate_junction(corner).estimated == ("frame_layout", "extent_default")   # z extents were defaulted


def test_dispatch(fixture_catalog):
    corner, straight = _corner(fixture_catalog), _straight(fixture_catalog)
    assert generate(straight).connections[0].name == "end_a" and generate(corner).connections[0].name == "+x"
    assert has_generator(straight) and has_generator(corner)


def test_dispatch_rejects_unknown_shape(fixture_catalog):
    straight = _straight(fixture_catalog)
    p = dataclasses.replace(straight, series=dataclasses.replace(straight.series, profile="triangle"))
    with pytest.raises(NotImplementedError, match="triangle"): generate(p)
    assert not has_generator(p) and has_generator(dataclasses.replace(straight, length=None))


def test_dispatch_returns_what_the_picked_generator_makes(fixture_catalog):
    corner, straight = _corner(fixture_catalog), _straight(fixture_catalog)
    assert generate(corner) == generate_junction(corner)
    assert generate(straight) == generate_straight(straight)


@pytest.mark.parametrize(("profile", "kind"), [("triangle", "junction"), ("box", "base"), (None, "straight")])
def test_dispatch_names_the_unsupported_pair(fixture_catalog, profile, kind):
    straight = _straight(fixture_catalog)
    series = dataclasses.replace(straight.series, profile=profile)
    product = dataclasses.replace(straight, series=series, kind=kind)
    assert not has_generator(product)
    with pytest.raises(NotImplementedError) as error:
        generate(product)
    assert repr(profile) in str(error.value) and repr(kind) in str(error.value)


def test_has_generator_needs_only_the_profile_and_the_kind(fixture_catalog):
    corner = _corner(fixture_catalog)
    series = dataclasses.replace(corner.series, chord_od=None, width=None, height=None)
    assert has_generator(dataclasses.replace(corner, series=series, ways=(), size={}, extent={}))


# Six different distances, so that a face that takes another's extent shows.
SIX = {"px": 210.0, "mx": 190.0, "py": 180.0, "my": 170.0, "pz": 160.0, "mz": 140.0}
SIX_LO, SIX_HI = (-0.19, -0.17, -0.14), (0.21, 0.18, 0.16)
# What each face's connection is: position, direction out and up.
SIX_CONNECTIONS = {
    "+x": ((0.21, 0.0, 0.0), (1.0, 0.0, 0.0), (0.0, 0.0, 1.0)),
    "-x": ((-0.19, 0.0, 0.0), (-1.0, 0.0, 0.0), (0.0, 0.0, 1.0)),
    "+y": ((0.0, 0.18, 0.0), (0.0, 1.0, 0.0), (0.0, 0.0, 1.0)),
    "-y": ((0.0, -0.17, 0.0), (0.0, -1.0, 0.0), (0.0, 0.0, 1.0)),
    "+z": ((0.0, 0.0, 0.16), (0.0, 0.0, 1.0), (1.0, 0.0, 0.0)),
    "-z": ((0.0, 0.0, -0.14), (0.0, 0.0, -1.0), (1.0, 0.0, 0.0)),
}


def test_every_face_has_its_own_extent_and_connection(fixture_catalog):
    g = generate_junction(dataclasses.replace(_with_extents(_corner(fixture_catalog), **SIX), ways=FACES))
    assert g.expected_lo == pytest.approx(SIX_LO, abs=1e-9) and g.expected_hi == pytest.approx(SIX_HI, abs=1e-9)
    assert [c.name for c in g.connections] == list(FACES)
    for c in g.connections:
        pos, direction, up = SIX_CONNECTIONS[c.name]
        assert c.pos == pytest.approx(pos, abs=1e-9) and (c.dir, c.up) == (direction, up)


@pytest.mark.parametrize(
    "ways",
    [ways for count in range(2, 7) for ways in itertools.combinations(FACES, count)],
    ids=",".join,
)
def test_every_way_combination_fills_the_box_with_closed_meshes(
        assert_closed_and_outwards, fixture_catalog, ways):
    product = _with_extents(_corner(fixture_catalog), **SIX)
    g = generate_junction(dataclasses.replace(product, ways=ways))
    assert size_errors(g) == []
    assert [c.name for c in g.connections] == list(ways)
    assert_closed_and_outwards(g.standard)
    assert_closed_and_outwards(g.simple)


def test_the_order_of_ways_orders_the_connections_and_not_the_mesh(fixture_catalog):
    corner = _corner(fixture_catalog)
    turned = generate_junction(dataclasses.replace(corner, ways=("+y", "-x", "+x")))
    g = generate_junction(corner)
    assert [c.name for c in turned.connections] == ["+y", "-x", "+x"]
    assert (turned.standard, turned.simple) == (g.standard, g.simple)
    # The centre lines of the symbol, one each, follow the order of `ways`.
    assert turned.symbol == (g.symbol[0], g.symbol[3], g.symbol[2], g.symbol[1])


def test_same_record_same_junction(fixture_catalog):
    corner = _corner(fixture_catalog)
    assert digest(generate_junction(corner).standard) == digest(generate_junction(corner).standard)


def test_extents_default_to_half_the_published_size(fixture_catalog):
    g = generate_junction(dataclasses.replace(_corner(fixture_catalog), extent={}))
    assert g.expected_lo == pytest.approx((-0.16, -0.155, -0.15), abs=1e-9)
    assert g.expected_hi == pytest.approx((0.16, 0.155, 0.15), abs=1e-9)
    assert g.estimated == ("frame_layout", "extent_default")


def test_no_default_is_flagged_when_all_six_extents_are_given(fixture_catalog):
    assert generate_junction(_with_extents(_corner(fixture_catalog), **SIX)).estimated == ("frame_layout",)


@pytest.mark.parametrize("missing", ["px", "mx", "py", "my", "pz", "mz"])
def test_any_one_defaulted_extent_is_flagged(fixture_catalog, missing):
    given = {key: value for key, value in SIX.items() if key != missing}
    g = generate_junction(_with_extents(_corner(fixture_catalog), **given))
    assert g.estimated == ("frame_layout", "extent_default")


def _shells(mesh):
    """The separate closed parts of `mesh`, each as its faces."""
    part = list(range(len(mesh.vertices)))

    def root(i):
        while part[i] != i:
            i = part[i]
        return i

    for face in mesh.faces:
        for i in face[1:]:
            part[root(i)] = root(face[0])
    shells = collections.defaultdict(list)
    for face in mesh.faces:
        shells[root(face[0])].append(face)
    return list(shells.values())


def test_standard_is_twelve_chords_along_the_edges(fixture_catalog):
    g = generate_junction(_with_extents(_corner(fixture_catalog), **SIX))
    radius = 0.025  # test.box chords are 50 mm
    centre_lines = []
    for faces in _shells(g.standard):
        caps = [face for face in faces if len(face) == 12]
        assert len(caps) == 2 and len(faces) == 12 + 2
        ends = []
        for cap in caps:
            points = [g.standard.vertices[i] for i in cap]
            centre = tuple(sum(axis) / 12 for axis in zip(*points))
            assert [math.dist(p, centre) for p in points] == pytest.approx([radius] * 12, abs=1e-9)
            ends.append(tuple(round(c, 6) for c in centre))
        centre_lines.append(tuple(sorted(ends)))
    inner_lo = [c + radius for c in SIX_LO]
    inner_hi = [c - radius for c in SIX_HI]
    expected = []
    for axis in range(3):
        across = [k for k in range(3) if k != axis]
        for sides in itertools.product((inner_lo, inner_hi), repeat=2):
            start, end = [0.0] * 3, [0.0] * 3
            start[axis], end[axis] = SIX_LO[axis], SIX_HI[axis]
            for k, side in zip(across, sides):
                start[k] = end[k] = side[k]
            expected.append(tuple(tuple(round(c, 6) for c in point) for point in (start, end)))
    assert sorted(centre_lines) == sorted(expected)


def test_simple_is_the_expected_box(fixture_catalog):
    g = generate_junction(_corner(fixture_catalog))
    assert g.simple == box(g.expected_lo, g.expected_hi)


def test_symbol_is_the_expected_box_in_plan(fixture_catalog):
    g = generate_junction(_with_extents(_corner(fixture_catalog), **SIX))
    assert len(g.symbol) == 1 + 3
    assert [c for point in g.symbol[0] for c in point] == pytest.approx(
        [-0.19, -0.17, 0.21, -0.17, 0.21, 0.18, -0.19, 0.18, -0.19, -0.17], abs=1e-9)


# Connection plates.

def _plated(product, mm=10.0, **series_changes):
    plate = dataclasses.replace(product.series.brace_od, value=mm)
    return dataclasses.replace(product, series=dataclasses.replace(product.series, end_plate=plate, **series_changes))


def _part_boxes(mesh):
    """The bounding box of every part of `mesh` with eight vertices, to a micrometre."""
    boxes = []
    for faces in _shells(mesh):
        points = [mesh.vertices[i] for i in {i for face in faces for i in face}]
        if len(points) == 8:
            boxes.append(tuple(tuple(round(end(axis), 6) for axis in zip(*points)) for end in (min, max)))
    return sorted(boxes)


def test_two_and_three_way_blocks_have_the_same_mesh_only_without_a_plate(fixture_catalog):
    corner = _corner(fixture_catalog)
    two = dataclasses.replace(corner, ways=("+x", "-x"))
    assert generate_junction(two).standard == generate_junction(corner).standard
    assert generate_junction(two).symbol != generate_junction(corner).symbol
    assert generate_junction(_plated(two)).standard != generate_junction(_plated(corner)).standard
    assert generate_junction(_plated(two)).symbol != generate_junction(_plated(corner)).symbol


@pytest.mark.parametrize(("way", "boxes"), [
    # The block spans x -0.19..0.21, y -0.17..0.18, z -0.14..0.16; the section is 300 x 260 mm, chords 50 mm.
    ("+x", [((0.2, -0.15, -0.13), (0.21, -0.1, 0.13)), ((0.2, 0.1, -0.13), (0.21, 0.15, 0.13)),
            ((0.2, -0.1, -0.13), (0.21, 0.1, -0.08)), ((0.2, -0.1, 0.08), (0.21, 0.1, 0.13))]),
    ("-y", [((-0.15, -0.17, -0.13), (-0.1, -0.16, 0.13)), ((0.1, -0.17, -0.13), (0.15, -0.16, 0.13)),
            ((-0.1, -0.17, -0.13), (0.1, -0.16, -0.08)), ((-0.1, -0.17, 0.08), (0.1, -0.16, 0.13))]),
    # On z the ring is W along x and H along y.
    ("+z", [((-0.15, -0.13, 0.15), (-0.1, 0.13, 0.16)), ((0.1, -0.13, 0.15), (0.15, 0.13, 0.16)),
            ((-0.1, -0.13, 0.15), (0.1, -0.08, 0.16)), ((-0.1, 0.08, 0.15), (0.1, 0.13, 0.16))]),
])
def test_the_ring_of_a_way_lies_on_its_face(fixture_catalog, way, boxes):
    product = _with_extents(_corner(fixture_catalog), **SIX)
    height = dataclasses.replace(product.series.height, value=260.0)
    g = generate_junction(dataclasses.replace(_plated(product, height=height), ways=(way,)))
    assert _part_boxes(g.standard) == sorted(boxes)


def test_rings_are_clipped_to_the_block_and_empty_boxes_left_out(assert_closed_and_outwards, fixture_catalog):
    # The block ends at y = 0.12 and at z = -0.09, inside the 300 mm section.
    product = _with_extents(_corner(fixture_catalog), **{**SIX, "py": 120.0, "my": 230.0, "mz": 90.0, "pz": 210.0})
    g = generate_junction(dataclasses.replace(_plated(product), ways=("+x",)))
    assert _part_boxes(g.standard) == sorted([
        ((0.2, -0.15, -0.09), (0.21, -0.1, 0.15)), ((0.2, 0.1, -0.09), (0.21, 0.12, 0.15)),
        ((0.2, -0.1, 0.1), (0.21, 0.1, 0.15))])          # the lower crossbar, below z = -0.09, is gone
    assert size_errors(g) == []
    assert_closed_and_outwards(g.standard)


@pytest.mark.parametrize("ways", [ways for count in (2, 6) for ways in itertools.combinations(FACES, count)],
                         ids=",".join)
def test_a_plated_block_stays_closed_and_inside_its_box(assert_closed_and_outwards, fixture_catalog, ways):
    product = dataclasses.replace(_with_extents(_corner(fixture_catalog), **SIX), ways=ways)
    plain, g = generate_junction(product), generate_junction(_plated(product))
    assert size_errors(g) == [] and bounds(g.standard) == bounds(plain.standard)
    # The outline, a centre line for each level way, one diamond for the upright ones, a plate for each way.
    level = sum(way[1] != "z" for way in ways)
    assert len(_part_boxes(g.standard)) == 4 * len(ways)
    assert len(g.symbol) == 1 + level + (level < len(ways)) + len(ways)
    assert (g.simple, g.estimated, g.connections, g.expected_lo, g.expected_hi) == (
        plain.simple, plain.estimated, plain.connections, plain.expected_lo, plain.expected_hi)
    assert_closed_and_outwards(g.standard)


def test_the_symbol_of_a_plated_block_shows_each_way(fixture_catalog):
    product = _with_extents(_corner(fixture_catalog), **SIX)
    height = dataclasses.replace(product.series.height, value=260.0)
    product = dataclasses.replace(_plated(product, height=height), ways=("+x", "-y", "-z"))
    g = generate_junction(product)
    assert [[c for point in line for c in point] for line in g.symbol[4:]] == [
        pytest.approx([0.2, -0.15, 0.21, -0.15, 0.21, 0.15, 0.2, 0.15, 0.2, -0.15], abs=1e-9),
        pytest.approx([-0.15, -0.17, 0.15, -0.17, 0.15, -0.16, -0.15, -0.16, -0.15, -0.17], abs=1e-9),
        pytest.approx([-0.15, -0.13, 0.15, -0.13, 0.15, 0.13, -0.15, 0.13, -0.15, -0.13], abs=1e-9)]


def test_the_order_of_ways_does_not_change_the_plates(fixture_catalog):
    corner = _plated(_corner(fixture_catalog))
    turned = generate_junction(dataclasses.replace(corner, ways=("+y", "-x", "+x")))
    g = generate_junction(corner)
    assert turned.standard == g.standard and turned.symbol[4:] == g.symbol[4:]


# The plan symbol.

def _inside_outline(g):
    (x0, y0), (x1, y1) = g.expected_lo[:2], g.expected_hi[:2]
    return all(x0 - 1e-9 <= x <= x1 + 1e-9 and y0 - 1e-9 <= y <= y1 + 1e-9 for line in g.symbol for x, y in line)


def _numbers(lines):
    return [[c for point in line for c in point] for line in lines]


def test_the_plates_of_the_symbol_are_clipped_to_the_block(fixture_catalog):
    # The block spans x -0.19..0.21 and y -0.1..0.12, inside the 300 mm section on y.
    product = _with_extents(_corner(fixture_catalog), **{**SIX, "py": 120.0, "my": 100.0})
    g = generate_junction(dataclasses.replace(_plated(product), ways=("+x", "+z")))
    assert _inside_outline(g)
    assert _numbers(g.symbol[-2:]) == [
        pytest.approx([0.2, -0.1, 0.21, -0.1, 0.21, 0.12, 0.2, 0.12, 0.2, -0.1], abs=1e-9),
        pytest.approx([-0.15, -0.1, 0.15, -0.1, 0.15, 0.12, -0.15, 0.12, -0.15, -0.1], abs=1e-9)]


def test_a_plate_outline_that_clipping_leaves_without_area_is_left_out(fixture_catalog):
    product = dataclasses.replace(_with_extents(_corner(fixture_catalog), **SIX), ways=("+x",))
    # A plate of no thickness is a line in plan.
    g = generate_junction(_plated(product, mm=0.0))
    assert g.symbol == generate_junction(product).symbol and len(g.symbol) == 2


def test_a_plate_thicker_than_the_block_is_cut_off_at_the_far_face(fixture_catalog):
    product = dataclasses.replace(_with_extents(_corner(fixture_catalog), **SIX), ways=("+x",))
    g = generate_junction(_plated(product, mm=500.0))
    assert _inside_outline(g) and g.symbol[-1][0] == pytest.approx((-0.19, -0.15), abs=1e-9)


@pytest.mark.parametrize("plated", [False, True])
def test_ways_show_in_the_symbol(fixture_catalog, plated):
    make = _plated if plated else (lambda product: product)
    two, three = (generate_junction(dataclasses.replace(make(_corner(fixture_catalog)), ways=ways))
                  for ways in (("+x", "-y"), ("+x", "-x", "-y")))
    assert two.symbol != three.symbol


def test_the_centre_line_of_each_way_ends_at_its_connection_point(fixture_catalog):
    product = dataclasses.replace(_with_extents(_corner(fixture_catalog), **SIX), ways=("-y", "+z", "+x", "-x", "+y"))
    g = generate_junction(product)
    level = [c for c in g.connections if c.name[1] != "z"]
    assert list(g.symbol[1:5]) == [((0.0, 0.0), c.pos[:2]) for c in level]
    assert _numbers(g.symbol[1:5]) == [pytest.approx(line, abs=1e-9) for line in
                                       ([0, 0, 0, -0.17], [0, 0, 0.21, 0], [0, 0, -0.19, 0], [0, 0, 0, 0.18])]
    assert _inside_outline(g)


@pytest.mark.parametrize(("ways", "diamonds"), [
    (("+z", "-z"), 1), (("+z",), 1), (("-z",), 1), (("+x", "-y"), 0),
])
def test_a_way_on_z_shows_as_one_diamond(fixture_catalog, ways, diamonds):
    product = _with_extents(_corner(fixture_catalog), **SIX)
    height = dataclasses.replace(product.series.height, value=260.0)       # the smaller side of the section
    product = dataclasses.replace(product, series=dataclasses.replace(product.series, height=height), ways=ways)
    g = generate_junction(product)
    level = sum(way[1] != "z" for way in ways)
    assert len(g.symbol) == 1 + level + diamonds and _inside_outline(g)
    if diamonds:
        assert _numbers(g.symbol[-1:]) == [
            pytest.approx([0.065, 0, 0, 0.065, -0.065, 0, 0, -0.065, 0.065, 0], abs=1e-9)]


@pytest.mark.parametrize("short", ["px", "mx", "py", "my"])
def test_the_diamond_stays_inside_a_block_that_reaches_little_from_its_origin(fixture_catalog, short):
    # A quarter of the 300 mm section is 75 mm; this side reaches 60 mm.
    extents = {**dict.fromkeys(("px", "mx", "py", "my"), 260.0), "pz": 160.0, "mz": 140.0, short: 60.0}
    product = dataclasses.replace(_with_extents(_corner(fixture_catalog), **extents), ways=("+x", "+z"))
    g = generate_junction(product)
    assert _inside_outline(g) and len(g.symbol) == 3
    assert _numbers(g.symbol[-1:]) == [
        pytest.approx([0.06, 0, 0, 0.06, -0.06, 0, 0, -0.06, 0.06, 0], abs=1e-9)]


@pytest.mark.parametrize("reach", [0.0, -20.0])
def test_a_block_that_does_not_reach_past_its_origin_has_no_diamond(fixture_catalog, reach):
    product = dataclasses.replace(_with_extents(_corner(fixture_catalog), **{**SIX, "mx": reach}), ways=("+x", "+z"))
    g = generate_junction(product)
    assert len(g.symbol) == 2


# Plates with bars on two sides, and their bolt holes, on a block.

def _sized_plate(product, bars, bar=None, centres=None, hole=None, mm=10.0):
    """`product` with a plate of these bars, and the sizes given in millimetres."""
    sizes = {name: dataclasses.replace(product.series.brace_od, value=value) for name, value in
             (("end_plate_bar", bar), ("bolt_centres", centres), ("bolt_hole", hole)) if value is not None}
    return _plated(product, mm=mm, end_plate_bars=bars, **sizes)


def _plate_of(catalog, way, bars, **sizes):
    """The model of a block with only this way, on a 300 x 260 mm section."""
    product = _with_extents(_corner(catalog), **SIX)
    height = dataclasses.replace(product.series.height, value=260.0)
    product = dataclasses.replace(product, series=dataclasses.replace(product.series, height=height), ways=(way,))
    return generate_junction(_sized_plate(product, bars, **sizes))


# The block spans x -0.19..0.21, y -0.17..0.18, z -0.14..0.16; the section is 300 x 260 mm, bars 80 mm.
@pytest.mark.parametrize(("way", "boxes"), [
    # On x, up is z: the bars run along z and stand at -y and +y.
    ("+x", [((0.2, -0.15, -0.13), (0.21, -0.07, 0.13)), ((0.2, 0.07, -0.13), (0.21, 0.15, 0.13))]),
    # On y, up is z: they run along z and stand at -x and +x.
    ("-y", [((-0.15, -0.17, -0.13), (-0.07, -0.16, 0.13)), ((0.07, -0.17, -0.13), (0.15, -0.16, 0.13))]),
    # On z, up is x: they run along x and stand at -y and +y.
    ("+z", [((-0.15, -0.13, 0.15), (0.15, -0.05, 0.16)), ((-0.15, 0.05, 0.15), (0.15, 0.13, 0.16))]),
])
def test_side_bars_of_a_block_run_along_up(fixture_catalog, way, boxes):
    g = _plate_of(fixture_catalog, way, "sides", bar=80.0)
    assert _part_boxes(g.standard) == sorted(boxes)


@pytest.mark.parametrize(("way", "boxes"), [
    # On x the bars run along y and stand at -z and +z.
    ("+x", [((0.2, -0.15, -0.13), (0.21, 0.15, -0.05)), ((0.2, -0.15, 0.05), (0.21, 0.15, 0.13))]),
    # On y they run along x and stand at -z and +z.
    ("-y", [((-0.15, -0.17, -0.13), (0.15, -0.16, -0.05)), ((-0.15, -0.17, 0.05), (0.15, -0.16, 0.13))]),
    # On z they run along y and stand at -x and +x.
    ("+z", [((-0.15, -0.13, 0.15), (-0.07, 0.13, 0.16)), ((0.07, -0.13, 0.15), (0.15, 0.13, 0.16))]),
])
def test_top_and_bottom_bars_of_a_block_run_across_up(fixture_catalog, way, boxes):
    g = _plate_of(fixture_catalog, way, "top-bottom", bar=80.0)
    assert _part_boxes(g.standard) == sorted(boxes)


@pytest.mark.parametrize("ways", [ways for count in (2, 6) for ways in itertools.combinations(FACES, count)],
                         ids=",".join)
@pytest.mark.parametrize("bars", ["all", "sides", "top-bottom"])
def test_bars_and_holes_of_a_block_stay_closed_and_inside_its_box(
        assert_closed_and_outwards, fixture_catalog, bars, ways):
    product = dataclasses.replace(_with_extents(_corner(fixture_catalog), **SIX), ways=ways)
    plain = generate_junction(product)
    solid = generate_junction(_sized_plate(product, bars, bar=80.0))
    g = generate_junction(_sized_plate(product, bars, bar=80.0, centres=180.0, hole=16.0))
    assert size_errors(g) == [] and bounds(g.standard) == bounds(plain.standard)
    # The bars have holes: more vertices than without them.
    assert len(g.standard.vertices) > len(solid.standard.vertices)
    assert_closed_and_outwards(g.standard)


@pytest.mark.parametrize("way", FACES)
def test_each_way_of_a_block_has_its_four_holes(assert_closed_and_outwards, fixture_catalog, way):
    product = dataclasses.replace(_with_extents(_corner(fixture_catalog), **SIX), ways=(way,))
    g = generate_junction(_sized_plate(product, "sides", bar=80.0, centres=180.0, hole=16.0))
    axis = "xyz".index(way[1])
    first, second = (k for k in range(3) if k != axis)
    for a, b in itertools.product((-0.09, 0.09), repeat=2):
        hole = [v for v in g.standard.vertices if abs(math.hypot(v[first] - a, v[second] - b) - 0.008) < 1e-9]
        assert len(hole) == 16
    # Each part on its own: one that is inside out would hide in the volume of the whole.
    for faces in _shells(g.standard):
        assert_closed_and_outwards(MeshData(g.standard.vertices, tuple(faces)))


def test_a_hole_cut_by_the_block_is_left_out(assert_closed_and_outwards, fixture_catalog):
    # The block ends at y = 0.095, inside the hole of 16 mm at y = 0.09.
    product = _with_extents(_corner(fixture_catalog), **{**SIX, "py": 95.0, "my": 255.0})
    product = dataclasses.replace(product, ways=("+x",))
    solid = generate_junction(_sized_plate(product, "sides", bar=80.0))
    g = generate_junction(_sized_plate(product, "sides", bar=80.0, centres=180.0, hole=16.0))
    for z in (-0.09, 0.09):
        near, far = ([v for v in g.standard.vertices if abs(math.hypot(v[1] - y, v[2] - z) - 0.008) < 1e-9]
                     for y in (-0.09, 0.09))
        assert (len(near), len(far)) == (16, 0)
    assert _part_boxes(g.standard) == [box for box in _part_boxes(solid.standard) if box[0][1] > 0]
    assert size_errors(g) == []
    assert_closed_and_outwards(g.standard)


@pytest.mark.parametrize(("way", "bars", "outlines"), [
    ("+x", "top-bottom", [(0.2, -0.15, 0.21, 0.15)]),
    ("+x", "sides", [(0.2, -0.15, 0.21, -0.07), (0.2, 0.07, 0.21, 0.15)]),
    ("+z", "sides", [(-0.15, -0.13, 0.15, -0.05), (-0.15, 0.05, 0.15, 0.13)]),
    ("+z", "top-bottom", [(-0.15, -0.13, -0.07, 0.13), (0.07, -0.13, 0.15, 0.13)]),
])
def test_the_plan_symbol_of_a_block_draws_each_bar_once(fixture_catalog, way, bars, outlines):
    g = _plate_of(fixture_catalog, way, bars, bar=80.0)
    # The outline of the block, then the one line that the way has.
    added = g.symbol[2:]
    assert _numbers(added) == [pytest.approx(line, abs=1e-9) for line in _numbers(rectangle(*o) for o in outlines)]


def test_bars_on_opposite_faces_that_fall_on_each_other_in_plan_are_drawn_once(fixture_catalog):
    product = _with_extents(_corner(fixture_catalog), **SIX)
    one, both = (generate_junction(_sized_plate(dataclasses.replace(product, ways=ways), "sides", bar=80.0))
                 for ways in (("+z",), ("+z", "-z")))
    assert both.symbol == one.symbol


def test_the_plate_of_a_block_without_bars_named_is_the_ring(fixture_catalog):
    corner = _corner(fixture_catalog)
    absent, every = generate_junction(_plated(corner)), generate_junction(_sized_plate(corner, "all"))
    assert (every.standard, every.symbol) == (absent.standard, absent.symbol)


def test_the_connections_of_a_block_with_side_bars_have_two_positions(fixture_catalog):
    g = generate_junction(_sized_plate(_corner(fixture_catalog), "sides"))
    assert [c.turns for c in g.connections] == [2, 2, 2]


@pytest.mark.parametrize("bars", ["sides", "top-bottom"])
def test_bars_on_two_sides_give_two_positions_to_a_section_that_is_not_square(fixture_catalog, bars):
    corner = _corner(fixture_catalog)
    height = dataclasses.replace(corner.series.height, value=260.0)
    series = dataclasses.replace(corner.series, height=height, end_plate_bars=bars)
    assert [c.turns for c in generate_junction(dataclasses.replace(corner, series=series)).connections] == [2, 2, 2]


def test_a_block_does_not_use_cross_od(fixture_catalog):
    corner = _corner(fixture_catalog)
    cross = dataclasses.replace(corner.series.brace_od, value=40.0)
    changed = dataclasses.replace(corner, series=dataclasses.replace(corner.series, cross_od=cross))
    assert generate_junction(changed) == generate_junction(corner)


# The frame behind the plates of a block.

def _tube_lines(mesh):
    """Each twelve-sided tube of `mesh` as its two ends, to a micrometre, and all its vertices."""
    lines, vertices = [], []
    for faces in _shells(mesh):
        caps = [face for face in faces if len(face) == 12]
        if caps:
            ends = [tuple(round(sum(axis) / 12, 6) for axis in zip(*(mesh.vertices[i] for i in face)))
                    for face in caps]
            lines.append(tuple(sorted(ends)))
            vertices += [mesh.vertices[i] for face in faces for i in face]
    return sorted(lines), vertices


def _lines_along(axis, start, end, first, second):
    """The four tubes along `axis` from `start` to `end`, at `first` and `second` on the other two axes."""
    across = [k for k in range(3) if k != axis]
    found = []
    for sides in itertools.product(first, second):
        ends = []
        for place in (start, end):
            point = [place] * 3
            for k, side in zip(across, sides):
                point[k] = side
            ends.append(tuple(point))
        found.append(tuple(ends))
    return found


def test_the_frame_of_a_block_stands_behind_its_plates(assert_closed_and_outwards, fixture_catalog):
    corner = _corner(fixture_catalog)
    s = (-0.125, 0.125)
    expected = sorted(line for axis in range(3) for line in _lines_along(axis, -0.15, 0.15, s, s))
    for record in (_plated(corner), _sized_plate(corner, "sides", bar=80.0, centres=180.0, hole=16.0)):
        g = generate_junction(record)
        lines, vertices = _tube_lines(g.standard)
        assert lines == expected
        assert not any(min(abs(x - 0.16), abs(x + 0.16), abs(y - 0.16)) < 1e-9 for x, y, _ in vertices)
        assert size_errors(g) == []
        assert_closed_and_outwards(g.standard)


def test_the_frame_of_a_block_without_plates_fills_its_box(fixture_catalog):
    lines, _ = _tube_lines(generate_junction(_corner(fixture_catalog)).standard)
    assert [line for line in lines if line[0][0] != line[1][0]] == sorted(
        _lines_along(0, -0.16, 0.16, (-0.125, 0.135), (-0.125, 0.125)))


def test_every_side_of_a_plated_block_that_is_a_way_holds_the_frame_back(fixture_catalog):
    # Six different reaches and one way on each axis, on the low side of x and the high sides of y and z.
    product = dataclasses.replace(_with_extents(_corner(fixture_catalog), **SIX), ways=("-x", "+y", "+z"))
    _, vertices = _tube_lines(generate_junction(_plated(product)).standard)
    mesh = MeshData(tuple(vertices), ())
    assert [c for point in bounds(mesh) for c in point] == pytest.approx(
        [-0.18, -0.17, -0.14, 0.21, 0.17, 0.15], abs=1e-9)


# The frame on the truss lines on a side without a way. The section is 300 mm square outside, the chords 50 mm.

# Larger than the section on -x, which has no way below, and on the ways themselves.
LONG = {"px": 160.0, "mx": 160.0, "py": 150.0, "my": 160.0, "pz": 150.0, "mz": 150.0}


def _long(catalog):
    return dataclasses.replace(_with_extents(_corner(catalog), **LONG), ways=("+x", "-y"))


def _places(lines, along, on):
    """Where on the axis `on` the four tubes along the axis `along` stand."""
    found = [start[on] for start, end in lines if start[along] != end[along]]
    assert len(found) == 4
    return sorted(set(found))


def _runs(lines, along):
    """Where the four tubes along the axis `along` start and end."""
    found = [(start[along], end[along]) for start, end in lines if start[along] != end[along]]
    assert len(found) == 4
    return sorted(set(found))


def test_the_members_across_stand_on_the_truss_lines_on_a_side_without_a_way(
        assert_closed_and_outwards, fixture_catalog):
    product = _long(fixture_catalog)
    s = (-0.125, 0.125)
    expected = sorted(_lines_along(0, -0.16, 0.15, s, s) + _lines_along(1, -0.15, 0.15, s, s)
                      + _lines_along(2, -0.15, 0.15, s, s))
    for record in (_plated(product), _sized_plate(product, "sides", bar=80.0, centres=180.0, hole=16.0)):
        g = generate_junction(record)
        lines, vertices = _tube_lines(g.standard)
        assert lines == expected
        assert min(x for x, _, _ in vertices) == pytest.approx(-0.16, abs=1e-9)
        assert size_errors(g) == []
        assert_closed_and_outwards(g.standard)


def test_a_block_without_plates_keeps_its_frame_at_its_faces(fixture_catalog):
    lines, _ = _tube_lines(generate_junction(_long(fixture_catalog)).standard)
    x, y, z = (-0.135, 0.135), (-0.135, 0.125), (-0.125, 0.125)
    assert lines == sorted(_lines_along(0, -0.16, 0.16, y, z) + _lines_along(1, -0.16, 0.15, x, z)
                           + _lines_along(2, -0.15, 0.15, x, y))


def test_a_side_without_a_way_no_larger_than_the_section_keeps_its_face(fixture_catalog):
    extents = {"px": 160.0, "mx": 150.0, "py": 150.0, "my": 160.0, "pz": 150.0, "mz": 140.0}
    product = dataclasses.replace(_with_extents(_corner(fixture_catalog), **extents), ways=("+x", "-y"))
    lines, _ = _tube_lines(generate_junction(_plated(product)).standard)
    assert _places(lines, 1, 0) == _places(lines, 2, 0) == [-0.125, 0.125]
    assert _places(lines, 0, 2)[0] == _places(lines, 1, 2)[0] == -0.115


def test_a_side_is_held_to_the_section_only_by_a_way_on_another_axis(fixture_catalog):
    extents = {"px": 160.0, "mx": 160.0, "py": 180.0, "my": 170.0, "pz": 150.0, "mz": 150.0}
    product = _plated(_with_extents(_corner(fixture_catalog), **extents))
    lines, _ = _tube_lines(generate_junction(dataclasses.replace(product, ways=("+x", "-x"))).standard)
    assert _places(lines, 0, 1) == [-0.125, 0.125]
    assert _runs(lines, 1) == [(-0.17, 0.18)]
    lines, _ = _tube_lines(generate_junction(dataclasses.replace(product, ways=("+y",))).standard)
    assert _places(lines, 0, 1)[0] == _places(lines, 2, 1)[0] == -0.145
    assert _places(lines, 1, 0) == _places(lines, 2, 0) == [-0.125, 0.125]


def test_the_section_across_a_way_is_laid_out_as_its_plate_is(fixture_catalog):
    product = _with_extents(_corner(fixture_catalog), **SIX)
    height = dataclasses.replace(product.series.height, value=260.0)
    product = _plated(product, height=height)
    lines, _ = _tube_lines(generate_junction(dataclasses.replace(product, ways=("+x",))).standard)
    assert _places(lines, 0, 2) == _places(lines, 1, 2) == [-0.105, 0.105]
    assert _places(lines, 0, 1) == _places(lines, 2, 1) == [-0.125, 0.125]
    lines, _ = _tube_lines(generate_junction(dataclasses.replace(product, ways=("+z",))).standard)
    assert _places(lines, 1, 0) == _places(lines, 2, 0) == [-0.125, 0.125]
    assert _places(lines, 0, 1) == _places(lines, 2, 1) == [-0.105, 0.105]


def test_the_frame_of_a_block_uses_the_outside_section_of_a_series_recorded_between_centres(fixture_catalog):
    product = _long(fixture_catalog)
    width = dataclasses.replace(product.series.width, value=250.0)
    height = dataclasses.replace(product.series.height, value=250.0)
    lines, _ = _tube_lines(generate_junction(
        _plated(product, cross_section_reference="centres", width=width, height=height)).standard)
    s = (-0.125, 0.125)
    assert lines == sorted(_lines_along(0, -0.16, 0.15, s, s) + _lines_along(1, -0.15, 0.15, s, s)
                           + _lines_along(2, -0.15, 0.15, s, s))


def test_every_way_side_still_holds_the_frame_back_by_the_plate(fixture_catalog):
    lines, vertices = _tube_lines(generate_junction(_plated(_long(fixture_catalog))).standard)
    assert [end for _, end in _runs(lines, 0)] == [0.15]
    assert [start for start, _ in _runs(lines, 1)] == [-0.15]
    assert not any(min(abs(x - 0.16), abs(y + 0.16)) < 1e-9 for x, y, _ in vertices)


@pytest.mark.parametrize(("ways", "places"), [(("+x", "+y"), [-0.125, 0.175]), (("-x", "-y"), [-0.155, 0.125])])
def test_a_way_side_larger_than_the_section_keeps_the_frame_at_its_plate(fixture_catalog, ways, places):
    product = dataclasses.replace(_with_extents(_corner(fixture_catalog), **SIX), ways=ways)
    lines, _ = _tube_lines(generate_junction(_plated(product)).standard)
    # The plates of +x and -x stand at 0.2 and -0.18, the section of the way on y ends at 0.15.
    assert _places(lines, 1, 0) == _places(lines, 2, 0) == places


@pytest.mark.parametrize(("height", "places"), [(260.0, [-0.125, 0.125]), (330.0, [-0.14, 0.14])])
def test_the_largest_section_along_an_axis_holds_the_frame(fixture_catalog, height, places):
    # Along y the way on x measures the width of 300 mm and the way on z the height.
    product = _with_extents(_corner(fixture_catalog), **SIX)
    height = dataclasses.replace(product.series.height, value=height)
    product = dataclasses.replace(_plated(product, height=height), ways=("+x", "+z"))
    lines, _ = _tube_lines(generate_junction(product).standard)
    assert _places(lines, 0, 1) == _places(lines, 2, 1) == places


def test_a_plated_block_without_a_way_keeps_its_frame_at_its_faces(fixture_catalog):
    product = dataclasses.replace(_with_extents(_corner(fixture_catalog), **SIX), ways=())
    assert generate_junction(_plated(product)).standard == generate_junction(product).standard


# A plate of four corner parts.

def _cornered(product, reach=140.0, centres=180.0, inner=140.0, hole=16.0, mm=10.0):
    """`product` with a plate of four corner parts and these sizes in millimetres; None leaves one out.

    It records no chord wall, so its tubes are closed; the open ones are tested with the strips, further down.
    """
    changes = {} if inner is None else {
        "bolt_centres_inner": dataclasses.replace(product.series.brace_od, value=inner)}
    changes["chord_wall"] = None
    product = dataclasses.replace(product, series=dataclasses.replace(product.series, **changes))
    return _sized_plate(product, "corners", bar=reach, centres=centres, hole=hole, mm=mm)


def _no_holes(product, **sizes):
    return _cornered(product, centres=None, inner=None, hole=None, **sizes)


def _through(product, axis):
    return dataclasses.replace(product, through=axis)


S = (-0.125, 0.125)


def _frame(x, y, z):
    """The twelve chords at S whose tubes along x, y and z run between these places."""
    return sorted(line for axis, ends in enumerate((x, y, z)) for line in _lines_along(axis, *ends, S, S))


def test_the_tubes_of_a_block_stop_behind_corner_parts_as_behind_any_plate(
        assert_closed_and_outwards, fixture_catalog):
    corner, long_ = _corner(fixture_catalog), _long(fixture_catalog)
    cases = ((corner, _frame((-0.15, 0.15), (-0.15, 0.15), (-0.15, 0.15))),
             (long_, _frame((-0.16, 0.15), (-0.15, 0.15), (-0.15, 0.15))))
    for product, expected in cases:
        g = generate_junction(_cornered(product))
        lines = _tube_lines(g.standard)[0]
        assert lines == expected == _tube_lines(generate_junction(_plated(product)).standard)[0]
        assert size_errors(g) == []
        assert_closed_and_outwards(g.standard)
    assert [c.turns for c in generate_junction(_cornered(corner)).connections] == [4, 4, 4]


@pytest.mark.parametrize(("block", "axis", "runs"), [
    (_corner, "x", ((-0.16, 0.16), (-0.125, 0.125), (-0.125, 0.125))),
    (_corner, "y", ((-0.125, 0.125), (-0.15, 0.16), (-0.125, 0.125))),
    (_long, "x", ((-0.16, 0.16), (-0.125, 0.125), (-0.125, 0.125))),
    (_long, "y", ((-0.16, 0.125), (-0.16, 0.15), (-0.125, 0.125))),
])
def test_the_tubes_along_the_through_axis_run_to_the_face_between_corner_parts(
        assert_closed_and_outwards, fixture_catalog, block, axis, runs):
    product = block(fixture_catalog)
    for sizes in ({}, {"centres": None, "inner": None, "hole": None}):
        plain = generate_junction(_cornered(product, **sizes))
        g = generate_junction(_through(_cornered(product, **sizes), axis))
        assert _tube_lines(g.standard)[0] == _frame(*runs)
        assert dataclasses.replace(g, standard=plain.standard) == plain
        assert size_errors(g) == []
        assert_closed_and_outwards(g.standard)
        if sizes:
            assert _part_boxes(g.standard) == _part_boxes(plain.standard)


@pytest.mark.parametrize(("block", "runs"), [
    (_corner, ((-0.125, 0.125), (-0.125, 0.125), (-0.15, 0.15))),
    (_long, ((-0.16, 0.125), (-0.125, 0.125), (-0.15, 0.15))),
])
def test_a_through_axis_without_a_way_still_ends_the_other_tubes(fixture_catalog, block, runs):
    record = _cornered(block(fixture_catalog))
    plain, g = generate_junction(record), generate_junction(_through(record, "z"))
    assert _tube_lines(g.standard)[0] == _frame(*runs)
    assert dataclasses.replace(g, standard=plain.standard) == plain


@pytest.mark.parametrize(("axis", "runs"), [
    ("x", [(-0.19, 0.21), (-0.17, 0.145), (-0.115, 0.125)]),
    ("y", [(-0.155, 0.21), (-0.17, 0.18), (-0.115, 0.125)]),
    ("z", [(-0.155, 0.21), (-0.17, 0.145), (-0.14, 0.16)]),
])
def test_the_through_axis_of_a_way_on_one_side_reaches_that_side(fixture_catalog, axis, runs):
    product = dataclasses.replace(_with_extents(_corner(fixture_catalog), **SIX), ways=("-x", "+y", "+z"))
    plain = _tube_lines(generate_junction(_cornered(product)).standard)[0]
    lines = _tube_lines(generate_junction(_through(_cornered(product), axis)).standard)[0]
    without = [(-0.18, 0.21), (-0.17, 0.17), (-0.14, 0.15)]
    assert [_runs(plain, k) for k in range(3)] == [[ends] for ends in without]
    assert [_runs(lines, k) for k in range(3)] == [[ends] for ends in runs]
    for along in range(3):
        for on in (k for k in range(3) if k != along):
            assert _places(lines, along, on) == _places(plain, along, on)


def _other_plates(corner):
    yield corner
    yield _plated(corner)
    for bars in ("all", "sides", "top-bottom"):
        yield _sized_plate(corner, bars, bar=80.0, centres=180.0, hole=16.0)
    record = _cornered(corner)
    yield dataclasses.replace(record, series=dataclasses.replace(record.series, end_plate=None))


def test_through_changes_nothing_without_corner_parts(fixture_catalog):
    records = list(_other_plates(_corner(fixture_catalog)))
    assert len(records) == 6
    for record in records:
        assert generate_junction(_through(record, "x")) == generate_junction(record)


def _way_block(catalog, *ways):
    """A block with these ways on a 300 x 260 mm section, the extents SIX."""
    product = _with_extents(_corner(catalog), **SIX)
    height = dataclasses.replace(product.series.height, value=260.0)
    return dataclasses.replace(
        product, series=dataclasses.replace(product.series, height=height), ways=ways)


# The four parts of a way, across it, in the order of the two directions.
PART_SPANS = [((-0.125, -0.105), (-0.03, -0.01)), ((-0.125, 0.01), (-0.03, 0.105)),
              ((0.03, -0.105), (0.125, -0.01)), ((0.03, 0.01), (0.125, 0.105))]
PART_PLACES = {"+x": (0, (0.2, 0.21)), "-y": (1, (-0.17, -0.16)), "+z": (2, (0.15, 0.16))}


@pytest.mark.parametrize("way", ["+x", "-y", "+z"])
def test_the_corner_parts_of_a_way(fixture_catalog, way):
    product = _way_block(fixture_catalog, way)
    axis, (start, end) = PART_PLACES[way]
    g = generate_junction(_no_holes(product, reach=120.0))
    expected = []
    for low, high in PART_SPANS:
        lo, hi = list(low), list(high)
        lo.insert(axis, start)
        hi.insert(axis, end)
        expected.append((tuple(lo), tuple(hi)))
    assert _part_boxes(g.standard) == sorted(expected)

    holed = generate_junction(_cornered(product, reach=120.0))
    assert len(_shells(holed.standard)) == 12 + 4
    first, second = (k for k in range(3) if k != axis)
    # Level is the first direction across x and y, and y across z, where up is x.
    level, up = (second, first) if way == "+z" else (first, second)
    for a, b in itertools.product((-0.09, -0.07, 0.07, 0.09), (-0.09, -0.07, 0.07, 0.09)):
        place = {level: a, up: b}
        hole = [v for v in holed.standard.vertices
                if abs(math.hypot(v[first] - place[first], v[second] - place[second]) - 0.008) < 1e-9]
        assert len(hole) == (16 if abs(b) == 0.09 else 0)


def _closed_lines(line):
    assert line[0] == line[-1]
    return [tuple(round(c, 6) for c in point) for point in line[:-1]]


@pytest.mark.parametrize("sizes", [{}, {"centres": None, "inner": None, "hole": None}], ids=["holes", "solid"])
def test_the_plan_symbol_of_a_block_with_corner_parts(fixture_catalog, sizes):
    def drawn(*ways):
        return generate_junction(_cornered(_way_block(fixture_catalog, *ways), reach=120.0, **sizes)).symbol

    def rounded(lines):
        return [tuple(tuple(round(c, 6) for c in point) for point in line) for line in lines]

    assert rounded(drawn("+x")[2:]) == rounded(
        [rectangle(0.2, -0.125, 0.21, -0.03), rectangle(0.2, 0.03, 0.21, 0.125)])
    assert rounded(drawn("-y")[2:]) == rounded(
        [rectangle(-0.125, -0.17, -0.03, -0.16), rectangle(0.03, -0.17, 0.125, -0.16)])
    top = drawn("+z")[2:]
    outlines = corner_parts(0.3, 0.26, 0.05, 0.12)
    assert len(top) == 4 and [len(line) for line in top] == [5] * 4
    assert [_closed_lines(line) for line in top] == [
        [tuple(round(c, 6) for c in point) for point in outline] for outline in outlines]
    assert rounded(top[:1]) == [((-0.089645, -0.105), (-0.03, -0.105), (-0.125, -0.01), (-0.125, -0.069645),
                                 (-0.089645, -0.105))]
    assert drawn("+z", "-z") == drawn("+z")


@pytest.mark.parametrize("z", [{}, {"pz": 60.0, "mz": 60.0}], ids=["whole", "cut"])
def test_a_block_that_cuts_its_parts_in_z_draws_the_spans_of_whole_parts(fixture_catalog, z):
    product = dataclasses.replace(_with_extents(_corner(fixture_catalog), **{**SIX, **z}), ways=("+x",))
    g = generate_junction(_no_holes(product))
    assert _numbers(g.symbol[2:]) == [pytest.approx(line, abs=1e-9) for line in _numbers(
        [rectangle(0.2, -0.125, 0.21, -0.01), rectangle(0.2, 0.01, 0.21, 0.125)])]
    if z:
        parts = [faces for faces in _shells(g.standard) if not any(len(face) == 12 for face in faces)]
        assert len(parts) == 4
        for faces in parts:
            points = [g.standard.vertices[i] for i in {i for face in faces for i in face}]
            ys = [round(y, 6) for _, y, _ in points]
            assert len(points) == 6 and (min(ys), max(ys)) in ((-0.125, -0.075), (0.075, 0.125))


def _turned(points):
    start = min(range(len(points)), key=lambda i: points[i])
    return points[start:] + points[:start]


def _small(catalog, py, my, axis=None):
    product = _with_extents(_corner(catalog), **{**SIX, "py": py, "my": my})
    return _through(_cornered(dataclasses.replace(product, ways=("+x", "+z"))), axis)


def _holes_on_x(mesh, y, z):
    return [v for v in mesh.vertices
            if 0.2 - 1e-9 <= v[0] <= 0.21 + 1e-9 and abs(math.hypot(v[1] - y, v[2] - z) - 0.008) < 1e-9]


def test_a_block_smaller_than_the_section_cuts_its_corner_parts(assert_closed_and_outwards, fixture_catalog):
    g = generate_junction(_small(fixture_catalog, 95.0, 255.0))
    marks = [rectangle(0.2, -0.125, 0.21, -0.01), rectangle(0.2, 0.01, 0.21, 0.095)]
    assert _numbers(g.symbol[3:5]) == [pytest.approx(line, abs=1e-9) for line in _numbers(marks)]
    outlines = corner_parts(0.3, 0.3, 0.05, 0.14)
    cut = [[tuple(round(c, 6) for c in point) for point in outline] for outline in outlines[:2]] + [
        [(0.04, 0.095), (0.125, 0.01), (0.125, 0.089645), (0.119645, 0.095)],
        [(-0.125, 0.01), (-0.04, 0.095), (-0.119645, 0.095), (-0.125, 0.089645)]]
    assert len(g.symbol) == 9
    assert [_turned(_closed_lines(line)) for line in g.symbol[5:]] == [_turned(outline) for outline in cut]
    for z in (-0.09, 0.09):
        assert not _holes_on_x(g.standard, 0.09, z)
        for y in (-0.09, -0.07, 0.07):
            assert len(_holes_on_x(g.standard, y, z)) == 16
    assert len(_shells(g.standard)) == 12 + 8
    lines = _tube_lines(g.standard)[0]
    assert _runs(lines, 0) == [(-0.19, 0.2)] and _runs(lines, 2) == [(-0.14, 0.15)]
    assert _runs(lines, 1) == [(-0.255, 0.095)]
    assert _places(lines, 0, 1) == _places(lines, 2, 1) == [-0.125, 0.07]

    through = generate_junction(_small(fixture_catalog, 95.0, 255.0, "x"))
    longer = _tube_lines(through.standard)[0]
    assert _runs(longer, 0) == [(-0.19, 0.21)] and _places(longer, 0, 1) == [-0.125, 0.07]
    assert _runs(longer, 2) == [(-0.115, 0.125)] and _runs(longer, 1) == [(-0.255, 0.07)]
    assert _places(longer, 1, 0) == _places(longer, 2, 0) == [-0.125, 0.175]
    assert _places(longer, 2, 1) == [-0.125, 0.07]
    assert _places(longer, 0, 2) == _places(longer, 1, 2) == [-0.115, 0.125]
    assert through.symbol == g.symbol and len(_shells(through.standard)) == 12 + 8
    for model in (g, through):
        assert size_errors(model) == []
        for faces in _shells(model.standard):
            assert_closed_and_outwards(MeshData(model.standard.vertices, tuple(faces)))


def test_parts_wholly_outside_the_block_are_gone(fixture_catalog):
    g = generate_junction(_small(fixture_catalog, 5.0, 345.0))
    assert _numbers(g.symbol[3:4]) == [pytest.approx(line, abs=1e-9)
                                       for line in _numbers([rectangle(0.2, -0.125, 0.21, -0.01)])]
    outlines = corner_parts(0.3, 0.3, 0.05, 0.14)[:2]
    assert [_closed_lines(line) for line in g.symbol[4:]] == [
        [tuple(round(c, 6) for c in point) for point in outline] for outline in outlines]
    assert len(_shells(g.standard)) == 12 + 4


@pytest.mark.parametrize("axis", [None, "x", "y", "z"])
@pytest.mark.parametrize("ways", [ways for count in (1, 2, 6) for ways in itertools.combinations(FACES, count)],
                         ids=",".join)
def test_corner_parts_stay_closed_and_inside_the_box_for_every_set_of_ways(
        assert_closed_and_outwards, fixture_catalog, ways, axis):
    product = dataclasses.replace(_with_extents(_corner(fixture_catalog), **SIX), ways=ways)
    g = generate_junction(_through(_cornered(product), axis))
    assert size_errors(g) == []
    shells = _shells(g.standard)
    assert len(shells) == 12 + 4 * len(ways)
    for faces in shells:
        assert_closed_and_outwards(MeshData(g.standard.vertices, tuple(faces)))
    level = sum(way[1] != "z" for way in ways)
    upright = int(any(way[1] == "z" for way in ways))
    assert len(g.symbol) == 1 + level + upright + 2 * level + 4 * upright


# One solid for each bar and each corner part.

@pytest.mark.parametrize(("plated", "pieces", "turns", "across"), [
    (lambda corner: _sized_plate(corner, "sides", bar=80.0, centres=180.0, hole=16.0), 18, 2,
     ((-0.15, -0.07), (0.07, 0.15))),
    (_cornered, 24, 4, ((-0.125, -0.01), (0.01, 0.125))),
], ids=["two-bars", "corner-parts"])
def test_a_block_has_one_solid_for_each_bar_and_corner_part(
        assert_closed_and_outwards, fixture_catalog, plated, pieces, turns, across):
    corner = _corner(fixture_catalog)
    g = generate_junction(plated(corner))
    assert_closed_and_outwards(g.standard)
    assert bounds(g.standard) == (pytest.approx(g.expected_lo, abs=1e-9), pytest.approx(g.expected_hi, abs=1e-9))
    assert (len(_shells(generate_junction(corner).standard)), len(_shells(g.standard))) == (12, pieces)
    assert len(_tube_lines(g.standard)[0]) == 12
    assert digest(g.simple) == "8da19c42"
    assert g.expected_lo == pytest.approx((-0.16, -0.15, -0.15), abs=1e-9)
    assert g.expected_hi == pytest.approx((0.16, 0.16, 0.15), abs=1e-9)
    assert g.estimated == ("frame_layout", "extent_default")
    assert [(c.name, c.turns) for c in g.connections] == [("+x", turns), ("-x", turns), ("+y", turns)]
    assert [x for c in g.connections for x in c.pos] == pytest.approx([0.16, 0, 0, -0.16, 0, 0, 0, 0.16, 0], abs=1e-9)
    expected = [rectangle(-0.16, -0.15, 0.16, 0.16),
                ((0, 0), (0.16, 0)), ((0, 0), (-0.16, 0)), ((0, 0), (0, 0.16))]
    # In the order of the faces: +x and -x seen edge on along x, then +y.
    expected += [rectangle(x0, low, x1, high) for x0, x1 in ((0.15, 0.16), (-0.16, -0.15)) for low, high in across]
    expected += [rectangle(low, 0.15, high, 0.16) for low, high in across]
    assert [[c for point in line for c in point] for line in g.symbol] == [
        pytest.approx([c for point in line for c in point], abs=1e-9) for line in expected]


# The tubes across the through tubes end inside them.

def _six(catalog):
    return dataclasses.replace(_with_extents(_corner(catalog), **SIX), ways=("-x", "+y", "+z"))


def test_the_tubes_still_run_on_to_a_face_that_is_larger_than_the_section_without_a_way(fixture_catalog):
    record = _cornered(_long(fixture_catalog))
    plain = _tube_lines(generate_junction(record).standard)[0]
    lines = _tube_lines(generate_junction(_through(record, "y")).standard)[0]
    assert _runs(plain, 0) == [(-0.16, 0.15)] and _runs(lines, 0) == [(-0.16, 0.125)]


def test_a_side_larger_than_the_section_by_one_millimetre_keeps_its_tubes_running_to_the_face(fixture_catalog):
    product = dataclasses.replace(_with_extents(_corner(fixture_catalog), **{**LONG, "mx": 151.0}), ways=("+x", "-y"))
    lines = _tube_lines(generate_junction(_through(_cornered(product), "y")).standard)[0]
    assert _runs(lines, 0) == [(-0.151, 0.125)]


# The sides on which the block is larger than the section of the truss that joins it, and has no way.
@pytest.mark.parametrize("axis", [0, 1, 2], ids=["x", "y", "z"])
@pytest.mark.parametrize(("block", "larger"), [(_corner, ()), (_long, ("-x",)), (_six, ("+x", "-y"))],
                         ids=["corner", "long", "six-reaches"])
def test_no_end_of_a_tube_across_lies_outside_the_through_tubes(fixture_catalog, block, larger, axis):
    g = generate_junction(_through(_cornered(block(fixture_catalog)), "xyz"[axis]))
    lines = _tube_lines(g.standard)[0]
    assert size_errors(g) == []
    for along in (k for k in range(3) if k != axis):
        places = _places(lines, axis, along)
        for number, (sign, face) in enumerate((("-", g.expected_lo), ("+", g.expected_hi))):
            expected = face[along] if sign + "xyz"[along] in larger else places[number]
            assert [run[number] for run in _runs(lines, along)] == pytest.approx([expected], abs=1e-6)


def test_a_side_that_no_truss_measures_counts_as_the_same_place(fixture_catalog):
    product = dataclasses.replace(_with_extents(_corner(fixture_catalog), **SIX), ways=())
    lines = _tube_lines(generate_junction(_through(_cornered(product), "x")).standard)[0]
    assert [_runs(lines, k) for k in range(3)] == [[(-0.19, 0.21)], [(-0.145, 0.155)], [(-0.115, 0.135)]]


def _narrow(catalog, across):
    """A block that reaches `across` millimetres each way along y, with a way on each side along x."""
    product = _with_extents(_corner(catalog), **{**SIX, "py": across, "my": across})
    return _cornered(dataclasses.replace(product, ways=("+x", "-x")))


def test_a_tube_with_no_length_is_left_out(assert_closed_and_outwards, fixture_catalog):
    record = _narrow(fixture_catalog, 25.0)
    g = generate_junction(_through(record, "x"))
    lines = _tube_lines(g.standard)[0]
    assert len(lines) == 8
    expected = [((-0.19, 0.0, z), (0.21, 0.0, z)) for z in (-0.115, 0.125)]
    expected += [((x, 0.0, -0.115), (x, 0.0, 0.16)) for x in (-0.155, 0.175)]
    # So narrow that they stand in pairs, two tubes in one place.
    assert lines == sorted(expected * 2)
    # With the tubes, the four cut-off parts of each of the two plates; none has the vertices of a hole.
    parts = [faces for faces in _shells(g.standard) if not any(len(face) == 12 for face in faces)]
    assert (len(_shells(g.standard)), len(parts)) == (16, 8)
    assert all(len({i for face in faces for i in face}) < 16 for faces in parts)
    assert size_errors(g) == []
    assert_closed_and_outwards(g.standard)
    assert len(_tube_lines(generate_junction(record).standard)[0]) == 12


def test_a_tube_whose_ends_would_pass_each_other_is_left_out(fixture_catalog):
    record = _narrow(fixture_catalog, 10.0)
    lines = _tube_lines(generate_junction(_through(record, "x")).standard)[0]
    assert len(lines) == 8 and all(start[1] == end[1] for start, end in lines)
    assert len(_tube_lines(generate_junction(record).standard)[0]) == 12


# Strips behind corner parts and open tube ends on a block. The bore of a 50 mm chord with a 3 mm wall.

BORE = 0.022 * math.cos(math.pi / 40)
# The block whose chords stand on the corners of the 300 mm section: its way sides reach a plate further.
CUBE = dict.fromkeys(("px", "mx", "py", "my", "pz", "mz"), 160.0)


def _stripped_block(catalog, ways=FACES, through=None, deep=30.0, wall=True):
    """A block 320 mm each way with 10 mm corner parts that reach 140 mm, and strips `deep` behind them."""
    product = _with_extents(_corner(catalog), **CUBE)
    quantity = product.series.brace_od
    sizes = {name: dataclasses.replace(quantity, value=value) for name, value in
             (("end_plate_bar", 140.0), ("bolt_centres", 180.0), ("bolt_centres_inner", 150.0), ("bolt_hole", 16.0))}
    if deep is not None:
        sizes["end_plate_return"] = dataclasses.replace(quantity, value=deep)
    if not wall:
        sizes["chord_wall"] = None
    product = _plated(product, end_plate_bars="corners", **sizes)
    return dataclasses.replace(product, ways=ways, through=through)


@pytest.mark.parametrize("ways", [("+x",), ("+x", "-y"), ("-x", "+y", "+z"), FACES], ids=",".join)
def test_a_block_has_strips_on_every_way(assert_closed_and_outwards, fixture_catalog, ways):
    flat = generate_junction(_stripped_block(fixture_catalog, ways, deep=None))
    g = generate_junction(_stripped_block(fixture_catalog, ways))
    assert_closed_and_outwards(g.standard)
    assert size_errors(g) == [] and len(_shells(g.standard)) == len(_shells(flat.standard))
    assert (g.symbol, g.simple, g.connections) == (flat.symbol, flat.simple, flat.connections)
    for way in ways:
        axis, sign = "xyz".index(way[1]), 1 if way[0] == "+" else -1
        # 160 mm out to the face, then the plate and the strip inwards.
        deep = [v for v in g.standard.vertices if abs(v[axis] - sign * 0.12) < 1e-9
                and all(abs(v[k]) <= 0.125 + 1e-9 for k in range(3) if k != axis)]
        assert len(deep) >= 16


@pytest.mark.parametrize("through", ["x", "y", "z"])
def test_the_through_tubes_of_a_block_are_open_and_nothing_stands_in_them(
        assert_closed_and_outwards, assert_bore_clear, fixture_catalog, through):
    axis = "xyz".index(through)
    for ways in (FACES, ("+x", "-y"), ("+x", "-x", "+y", "-z")):
        g = generate_junction(_stripped_block(fixture_catalog, ways, through))
        assert_closed_and_outwards(g.standard)
        assert size_errors(g) == []
        for place in itertools.product((-0.125, 0.125), repeat=2):
            first, second = (k for k in range(3) if k != axis)
            # A side that is not a way is held to the section, so every tube stands on the corners of the section.
            assert_bore_clear(g.standard, axis, place, BORE)
            rings = [v for v in g.standard.vertices if abs(math.hypot(v[first] - place[0], v[second] - place[1]) - 0.022)
                     < 1e-9 and abs(abs(v[axis]) - 0.16) < 1e-9]
            assert len(rings) == 80


def test_a_tube_that_runs_past_a_through_tube_stops_outside_it(
        assert_closed_and_outwards, assert_bore_clear, fixture_catalog):
    # The block is larger than the section on -x, which has no way: the tubes along x run on past the tubes there.
    for through in ("y", "z"):
        product = dataclasses.replace(_with_extents(_corner(fixture_catalog), **LONG, ), ways=("+x", "-y"))
        stripped = _stripped_block(fixture_catalog, ("+x", "-y"), through)
        g = generate_junction(dataclasses.replace(stripped, extent=product.extent, size=product.size))
        assert_closed_and_outwards(g.standard)
        axis = "xyz".index(through)
        for place in itertools.product((-0.125, 0.125), repeat=2):
            # The tubes along y and z stand on the section on -x, inside the face of the block.
            assert_bore_clear(g.standard, axis, place, BORE)
        assert min(x for x, _, _ in g.standard.vertices) == pytest.approx(-0.16, abs=1e-9)


@pytest.mark.parametrize("through", ["x", "y", "z"])
def test_strips_are_cut_round_each_through_tube_where_it_stands(
        assert_closed_and_outwards, assert_bore_clear, fixture_catalog, through):
    # Each way side stands out by its own amount, so the two through tubes on an axis are not alike.
    sides = dict(px=160.0, mx=175.0, py=190.0, my=165.0, pz=200.0, mz=170.0)
    product = _with_extents(_stripped_block(fixture_catalog, through=through), **sides)
    size = {a: dataclasses.replace(product.size[a], value=product.extent["+" + a].value + product.extent["-" + a].value)
            for a in "xyz"}
    g = generate_junction(dataclasses.replace(product, size=size))
    assert_closed_and_outwards(g.standard)
    assert size_errors(g) == []
    axis = "xyz".index(through)
    first, second = (k for k in "xyz" if k != through)
    # A tube stands its radius of 25 mm inside the plate of 10 mm.
    places = [[(sides["p" + k] - 35.0) / 1000, -(sides["m" + k] - 35.0) / 1000] for k in (first, second)]
    for place in itertools.product(*places):
        assert_bore_clear(g.standard, axis, place, BORE)


def test_no_tube_is_drawn_between_through_tubes_that_touch(assert_closed_and_outwards, fixture_catalog):
    # Both ways are along y, and the block is 120 mm that way: behind the plates it is two chords wide.
    product = _with_extents(_stripped_block(fixture_catalog, ("+y", "-y"), "x"), **{**CUBE, "py": 60.0, "my": 60.0})
    product = dataclasses.replace(product, size=product.size | {"y": dataclasses.replace(product.size["y"], value=120.0)})
    g = generate_junction(product)
    assert_closed_and_outwards(g.standard)
    wide = generate_junction(_stripped_block(fixture_catalog, ("+y", "-y"), "x"))
    # The four tubes along y are gone.
    assert len(_shells(wide.standard)) - len(_shells(g.standard)) == 4


def test_the_tubes_across_the_through_tubes_have_24_sides(fixture_catalog):
    g = generate_junction(_stripped_block(fixture_catalog, ("+x", "-x"), "x", deep=None))
    vertices = collections.Counter(len({i for face in faces for i in face}) for faces in _shells(g.standard))
    # Four tubes along y and four along z, each between the through tubes and on from them to both faces, which
    # stand further out than the section.
    assert vertices[48] == 24 and vertices[80] == 0 and vertices[160] == 4


def test_a_block_without_through_or_wall_keeps_closed_tubes(fixture_catalog):
    closed = generate_junction(_stripped_block(fixture_catalog, through="x", wall=False))
    lines, _ = _tube_lines(closed.standard)
    assert len(lines) == 12
    lines, _ = _tube_lines(generate_junction(_stripped_block(fixture_catalog)).standard)
    assert len(lines) == 12


@pytest.mark.parametrize("face", ["-y", "+y", "-z"])
def test_a_through_tube_stays_on_the_section_when_a_side_is_a_rounding_step_short(
        assert_closed_and_outwards, fixture_catalog, face):
    # The tubes run along x. A side across them, with a way or without, is short by no more than an extent may be off.
    def built(short):
        sides = dict(px=160.0, mx=160.0, py=160.0, my=150.0, pz=150.0, mz=150.0)
        sides[{"-y": "my", "+y": "py", "-z": "mz"}[face]] -= short
        product = _with_extents(_stripped_block(fixture_catalog, ("+x", "-x", "+y"), "x"), **sides)
        size = {a: dataclasses.replace(product.size[a], value=product.extent["+" + a].value
                                       + product.extent["-" + a].value) for a in "xyz"}
        return generate_junction(dataclasses.replace(product, size=size))

    def centres(g):
        """Where the rings of the through tubes' bores stand in the face +x."""
        found = set()
        for x, y, z in g.standard.vertices:
            for place in itertools.product((-0.125, -0.12495, -0.1248, 0.1248, 0.12495, 0.125), repeat=2):
                if abs(x - 0.16) < 1e-9 and abs(math.hypot(y - place[0], z - place[1]) - 0.022) < 1e-9:
                    found.add(place)
        return found

    on_the_section = set(itertools.product((-0.125, 0.125), repeat=2))
    level, g = built(0.0), built(0.05)
    assert centres(level) == centres(g) == centres(built(0.1)) == on_the_section
    assert_closed_and_outwards(g.standard)
    assert size_errors(g) == []
    assert len(_shells(g.standard)) == len(_shells(level.standard))
    # No stub of a tube is left between a through tube and the face.
    assert min(math.dist(g.standard.vertices[a], g.standard.vertices[b])
               for f in g.standard.faces for a, b in zip(f, f[1:] + f[:1])) > 0.0005
    # A side that is shorter still moves its tubes with it.
    assert centres(built(0.2)) != on_the_section


@pytest.mark.parametrize("deep", [25.0, 40.0], ids=["half-a-chord", "more"])
@pytest.mark.parametrize(("through", "ways", "short"), [
    ("x", ("+y", "-y", "+z"), "-z"),
    ("y", ("+x", "-x", "+z"), "-z"),
    ("z", ("+x", "-x", "+y"), "-y"),
])
def test_strips_are_cut_round_a_through_tube_that_stands_inside_the_section(
        assert_closed_and_outwards, assert_bore_clear, fixture_catalog, through, ways, short, deep):
    # The side `short` has no way and is 8 mm short of the section, so the tubes beside it reach into the parts.
    sides = dict(CUBE) | {("p" if short[0] == "+" else "m") + short[1]: 142.0}
    product = _with_extents(_stripped_block(fixture_catalog, ways, through, deep), **sides)
    size = {a: dataclasses.replace(product.size[a], value=product.extent["+" + a].value + product.extent["-" + a].value)
            for a in "xyz"}
    g = generate_junction(dataclasses.replace(product, size=size))
    assert_closed_and_outwards(g.standard)
    assert size_errors(g) == []
    assert min(math.dist(g.standard.vertices[a], g.standard.vertices[b])
               for f in g.standard.faces for a, b in zip(f, f[1:] + f[:1])) > 1e-6
    axis = "xyz".index(through)
    places = [[-0.117 if "-" + k == short else -0.125, 0.117 if "+" + k == short else 0.125]
              for k in "xyz" if k != through]
    for place in itertools.product(*places):
        assert_bore_clear(g.standard, axis, place, BORE)


def test_a_side_on_the_through_axis_a_rounding_step_short_holds_its_tubes(fixture_catalog):
    # Nothing is moved onto the section along the through tubes: the tubes across stay inside the face.
    product = _with_extents(_stripped_block(fixture_catalog, ("+x", "+y", "-y"), "x"), **{**CUBE, "mx": 149.95})
    size = dict(product.size, x=dataclasses.replace(product.size["x"], value=309.95))
    g = generate_junction(dataclasses.replace(product, size=size))
    assert min(x for x, _, _ in g.standard.vertices) == pytest.approx(-0.14995, abs=1e-9)
