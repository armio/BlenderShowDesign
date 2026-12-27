import collections
import dataclasses
import itertools
import math

import pytest

from bsd_library.geometry import generate, has_generator, size_errors
from bsd_library.geometry.junction import generate_junction
from bsd_library.geometry.mesh import bounds, box, digest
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
    assert (turned.standard, turned.simple, turned.symbol) == (g.standard, g.simple, g.symbol)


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
    assert len(g.symbol) == 1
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


def test_two_and_three_way_blocks_differ_only_with_a_plate(fixture_catalog):
    corner = _corner(fixture_catalog)
    two = dataclasses.replace(corner, ways=("+x", "-x"))
    assert generate_junction(two).standard == generate_junction(corner).standard
    assert generate_junction(two).symbol == generate_junction(corner).symbol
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
    assert len(_part_boxes(g.standard)) == 4 * len(ways) and len(g.symbol) == 1 + len(ways)
    assert (g.simple, g.estimated, g.connections, g.expected_lo, g.expected_hi) == (
        plain.simple, plain.estimated, plain.connections, plain.expected_lo, plain.expected_hi)
    assert_closed_and_outwards(g.standard)


def test_the_symbol_of_a_plated_block_shows_each_way(fixture_catalog):
    product = _with_extents(_corner(fixture_catalog), **SIX)
    height = dataclasses.replace(product.series.height, value=260.0)
    product = dataclasses.replace(_plated(product, height=height), ways=("+x", "-y", "-z"))
    g = generate_junction(product)
    assert [[c for point in line for c in point] for line in g.symbol[1:]] == [
        pytest.approx([0.2, -0.15, 0.21, -0.15, 0.21, 0.15, 0.2, 0.15, 0.2, -0.15], abs=1e-9),
        pytest.approx([-0.15, -0.17, 0.15, -0.17, 0.15, -0.16, -0.15, -0.16, -0.15, -0.17], abs=1e-9),
        pytest.approx([-0.15, -0.13, 0.15, -0.13, 0.15, 0.13, -0.15, 0.13, -0.15, -0.13], abs=1e-9)]


def test_the_order_of_ways_does_not_change_the_plates(fixture_catalog):
    corner = _plated(_corner(fixture_catalog))
    turned = generate_junction(dataclasses.replace(corner, ways=("+y", "-x", "+x")))
    g = generate_junction(corner)
    assert (turned.standard, turned.symbol) == (g.standard, g.symbol)
