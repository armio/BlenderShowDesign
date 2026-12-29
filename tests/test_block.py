"""Corner blocks with chamfered plates, and braces in the sides of a block."""

import collections
import dataclasses
import math

import pytest

from bsd_library.geometry import generate, size_errors
from bsd_library.geometry.junction import braces_meeting_strips
from bsd_library.geometry.mesh import MeshData, bounds, box, corner_bands
from bsd_library.model import SideBrace

# Chords of 50 mm on a square of 300 mm, so their centre lines are 125 mm from the middle. A bar spans 47 to 132 mm
# from the middle and 132 mm up and down, and its leg 47 to 57 mm.
PLATES = dict(end_plate=10.0, end_plate_bar=85.0, end_plate_inset=18.0, end_plate_height=264.0,
              end_plate_chamfer=58.0, end_plate_return=25.0, end_frame_depth=50.0, end_frame_width=25.0,
              bolt_centres=170.0, bolt_hole=16.0)
WAYS = {
    "ends": ("+t", "-t"),
    "sides": ("+s", "-s"),
    "one of each": ("+t", "+s"),
    "top and bottom": ("+z", "-z"),
    "all": ("+t", "-t", "+s", "-s", "+z", "-z"),
}


def _quantity(series, mm):
    return None if mm is None else dataclasses.replace(series.chord_od, value=float(mm))


def _series(series, reference="outside", alignment="outside", **figures):
    figures = PLATES | figures
    changes = {name: _quantity(series, mm) for name, mm in figures.items()}
    if reference == "centres":
        changes |= {"width": _quantity(series, 250), "height": _quantity(series, 250)}
    return dataclasses.replace(series, cross_section_reference=reference, end_plate_bars="sides",
                               end_frame_alignment=alignment, **changes)


def _named(way, through):
    """A way given on the axes t (along the through tubes), s (across them) and z, as a face of the block."""
    axis = {"t": through, "s": "y" if through == "x" else "x", "z": "z"}[way[1]]
    return way[0] + axis


def _block(catalog, ways=WAYS["ends"], through="x", sizes=None, extent=None, braces=(), section=(300, 300), **series):
    """A block on a section of 300 mm, its sides along the tubes on the section and each plate 10 mm outside it.

    Its ends are 160 mm from the middle. `ways` are named on the axes t, s and z.
    """
    corner = next(p for p in catalog.products if p.id == "test.box.c3")
    wide, high = section
    chamfered = _series(corner.series, **{"width": wide, "height": high} | series)
    faces = tuple(_named(way, through) for way in ways)
    half = {face: high / 2 if face[1] == "z" else wide / 2 for face in ("+x", "-x", "+y", "-y", "+z", "-z")}
    reach = {face: 160.0 if face[1] == through else mm + 10 * (face in faces) for face, mm in half.items()}
    reach |= extent or {}
    size = {axis: _quantity(chamfered, reach[f"+{axis}"] + reach[f"-{axis}"]) for axis in "xyz"}
    return dataclasses.replace(
        corner, series=chamfered, ways=faces, through=through, size=sizes or size, side_braces=braces,
        extent={face: _quantity(chamfered, mm) for face, mm in reach.items()})


def _shells(mesh):
    """The separate closed parts of `mesh`, each as the set of its vertices' numbers."""
    part = list(range(len(mesh.vertices)))

    def root(i):
        while part[i] != i:
            i = part[i]
        return i

    for face in mesh.faces:
        for i in face[1:]:
            part[root(i)] = root(face[0])
    shells = collections.defaultdict(set)
    for face in mesh.faces:
        shells[root(face[0])].update(face)
    return list(shells.values())


def _volume(mesh, shell):
    """The signed volume of the part of `mesh` with the vertices `shell`."""
    volume = 0.0
    for face in mesh.faces:
        if face[0] in shell:
            p0 = mesh.vertices[face[0]]
            for i, j in zip(face[1:], face[2:]):
                a, b = mesh.vertices[i], mesh.vertices[j]
                cross = (a[1] * b[2] - a[2] * b[1], a[2] * b[0] - a[0] * b[2], a[0] * b[1] - a[1] * b[0])
                volume += math.sumprod(p0, cross) / 6
    return volume


@pytest.fixture
def assert_closed_and_outwards(assert_closed_and_outwards):
    """As the shared check, and every part by itself is wound outwards too."""
    def check(mesh):
        assert_closed_and_outwards(mesh)
        assert all(_volume(mesh, shell) > 0 for shell in _shells(mesh))

    return check


def _local(point, through):
    """A point as (along the through tubes, across them, up)."""
    return point if through == "x" else (point[1], point[0], point[2])


def _boxes(mesh, through):
    """The bounding box of every part, in mm on t, s and z, each as ((t0, t1), (s0, s1), (z0, z1))."""
    boxes = []
    for shell in _shells(mesh):
        points = [_local(mesh.vertices[i], through) for i in shell]
        boxes.append(tuple((round(min(axis) * 1000, 2), round(max(axis) * 1000, 2)) for axis in zip(*points)))
    return sorted(boxes)


def _both(low, high):
    return (low, high), (-high, -low)


def _expected(ways, depth=50.0, width=25.0, alignment="outside"):
    """Every part of a block of `_block`, as `_boxes` gives them."""
    parts = []
    # Four tubes from end to end; along each axis across, a tube lies from 100 to 150 mm from the middle.
    reach = {way: way in ways for way in ("+s", "-s", "+z", "-z")}
    parts += [((-160.0, 160.0), s, z) for s in _both(100.0, 150.0) for z in _both(100.0, 150.0)]
    # A frame at each end, its outer face 10 mm inside the tube ends.
    if alignment == "outside":
        across, along, leg_rise = (150.0 - width, 150.0), 125.0, 150.0 - width
    else:
        across = (125.0 - width / 2, 125.0 + width / 2)
        along = round(125.0 - math.sqrt(25.0**2 - (width / 2)**2), 2)
        leg_rise = 125.0 - width / 2
    for t in _both(150.0 - depth, 150.0):
        parts += [(t, (-along, along), z) for z in _both(*across)]
        parts += [(t, s, (-along, along)) for s in _both(*across)]
    rise = min(132.0, leg_rise)
    for end, t in zip(("+t", "-t"), _both(150.0, 160.0)):
        if end not in ways:
            continue
        parts += [(t, s, z) for s in _both(47.0, 132.0) for z in _both(0.0, 132.0)]
        leg = (125.0, 150.0) if end == "+t" else (-150.0, -125.0)
        parts += [(leg, s, (-rise, rise)) for s in _both(47.0, 57.0)]
    # On a side along the tubes the legs run from the plate at 150 mm to 25 mm in, the depth of a tube's axis.
    for way, plate, leg in (("+s", (150.0, 160.0), (125.0, 150.0)), ("-s", (-160.0, -150.0), (-150.0, -125.0))):
        if reach[way]:
            parts += [(t, plate, z) for t in _both(47.0, 132.0) for z in _both(0.0, 132.0)]
            parts += [(t, leg, (-125.0, 125.0)) for t in _both(47.0, 57.0)]
    for way, plate, leg in (("+z", (150.0, 160.0), (125.0, 150.0)), ("-z", (-160.0, -150.0), (-150.0, -125.0))):
        if reach[way]:
            parts += [(t, s, plate) for t in _both(47.0, 132.0) for s in _both(0.0, 132.0)]
            parts += [(t, (-125.0, 125.0), leg) for t in _both(47.0, 57.0)]
    return sorted(parts)


@pytest.mark.parametrize("reference", ["outside", "centres"])
@pytest.mark.parametrize("through", ["x", "y"])
@pytest.mark.parametrize("ways", WAYS)
def test_every_part_of_a_block_has_its_place_and_size(
        fixture_catalog, assert_closed_and_outwards, ways, through, reference):
    product = _block(fixture_catalog, WAYS[ways], through, reference=reference)
    g = generate(product)
    assert _boxes(g.standard, through) == _expected(WAYS[ways])
    assert size_errors(g) == []
    assert_closed_and_outwards(g.standard)
    assert g.simple == box(g.expected_lo, g.expected_hi)
    lo, hi = bounds(g.standard)
    assert all(a >= b - 1e-9 for a, b in zip(lo, g.expected_lo))
    assert all(a <= b + 1e-9 for a, b in zip(hi, g.expected_hi))


def test_the_order_of_ways_does_not_change_a_block(fixture_catalog):
    product = _block(fixture_catalog, WAYS["all"])
    turned = dataclasses.replace(product, ways=product.ways[::-1])
    assert generate(turned).standard == generate(product).standard
    assert generate(turned).symbol[-9:] == generate(product).symbol[-9:]


@pytest.mark.parametrize("through", ["x", "y"])
def test_a_frame_centred_on_the_chords_moves_in_and_its_legs_with_it(
        fixture_catalog, assert_closed_and_outwards, through):
    g = generate(_block(fixture_catalog, WAYS["all"], through, alignment="centres"))
    assert _boxes(g.standard, through) == _expected(WAYS["all"], alignment="centres")
    assert_closed_and_outwards(g.standard)


def _has(mesh, through, t, s, z):
    return any(all(abs(a * 1000 - b) < 1e-6 for a, b in zip(_local(v, through), (t, s, z))) for v in mesh.vertices)


@pytest.mark.parametrize("through", ["x", "y"])
def test_a_block_has_its_own_frame_and_end_cut_where_the_series_gives_them(
        fixture_catalog, assert_closed_and_outwards, through):
    plain = generate(_block(fixture_catalog, WAYS["all"], through)).standard
    product = _block(fixture_catalog, WAYS["all"], through, block_frame_depth=40, block_frame_width=20,
                     block_end_chamfer=50)
    g = generate(product).standard
    assert _boxes(g, through) == _expected(WAYS["all"], depth=40.0, width=20.0)
    assert_closed_and_outwards(g)
    # The cut of the bars between the tube ends, at the face of the block.
    assert _has(g, through, 160, 132, 82) and _has(g, through, 160, 82, 132)
    assert _has(plain, through, 160, 132, 74) and not _has(g, through, 160, 132, 74)
    # The bars on the other sides keep the straights' cut.
    for mesh in (plain, g):
        assert _has(mesh, through, 132, 160, 74) and _has(mesh, through, 74, 160, 132)
        assert _has(mesh, through, 132, 74, 160) and _has(mesh, through, 74, 132, 160)


def _from_tubes(point):
    """How far a point (t, s, z) is from the centre line of the nearest through tube, in mm."""
    return min(math.hypot(point[1] * 1000 - s, point[2] * 1000 - z) for s in (-125, 125) for z in (-125, 125))


@pytest.mark.parametrize("through", ["x", "y"])
@pytest.mark.parametrize(("deep", "depth"), [(10.0, 50.0), (25.0, 50.0), (40.0, 50.0), (60.0, 70.0)])
def test_the_legs_of_the_side_plates_are_cut_to_the_tubes_and_stay_out_of_them(
        fixture_catalog, assert_closed_and_outwards, through, deep, depth):
    product = _block(fixture_catalog, ("+s", "-s", "+z", "-z"), through, end_plate_return=deep, end_frame_depth=depth)
    g = generate(product).standard
    assert_closed_and_outwards(g)
    legs = 0
    for shell in _shells(g):
        points = [_local(g.vertices[i], through) for i in shell]
        width = max(p[0] for p in points) - min(p[0] for p in points)
        reach = max(max(abs(p[1]), abs(p[2])) for p in points)
        if abs(width - 0.01) > 1e-9 or reach > 0.1501:
            continue
        legs += 1
        edges = {(face[i - 1], face[i]) for face in g.faces if face[0] in shell for i in range(len(face))}
        middles = [_local(tuple((a + b) / 2 for a, b in zip(g.vertices[i], g.vertices[j])), through)
                   for i, j in edges]
        distances = [_from_tubes(p) for p in (*points, *middles)]
        # Within the rounding of the tube's flat sides, nothing is inside the tube, and the leg touches it.
        assert min(distances) >= 25 - 0.1
        assert min(distances) <= 25 + 0.1
    assert legs == 8


@pytest.mark.parametrize("through", ["x", "y"])
def test_the_holes_of_the_bars_are_open_from_both_faces(fixture_catalog, assert_bore_clear, through):
    g = generate(_block(fixture_catalog, WAYS["all"], through)).standard
    turned = MeshData(tuple(_local(v, through) for v in g.vertices), g.faces)
    for axis in range(3):
        for a in (-0.085, 0.085):
            for b in (-0.085, 0.085):
                assert_bore_clear(turned, axis, (a, b), 0.0079)


@pytest.mark.parametrize(("through", "up"), [("x", (0.0, 1.0, 0.0)), ("y", (1.0, 0.0, 0.0))])
def test_the_bars_of_a_truss_on_the_top_or_bottom_run_across_the_tubes(fixture_catalog, through, up):
    g = generate(_block(fixture_catalog, ("+t", "+z", "-z"), through))
    assert [c.up for c in g.connections] == [(0.0, 0.0, 1.0), up, up]
    assert [c.turns for c in g.connections] == [2, 2, 2]


@pytest.mark.parametrize("end_cut", [None, 40], ids=["one cut", "a cut for the ends"])
def test_the_plan_symbol_shows_the_bars_from_above(fixture_catalog, end_cut):
    # The bars on the top and bottom have the cut of those on the sides, whatever the ends have.
    g = generate(_block(fixture_catalog, ("+t", "+s", "+z", "-z"), block_end_chamfer=end_cut))
    lines = [[c * 1000 for point in line for c in point] for line in g.symbol[4:]]
    face_on = [[sign * 47, -132, sign * 74, -132, sign * 132, -74, sign * 132, 74, sign * 74, 132, sign * 47, 132,
                sign * 47, -132] for sign in (-1, 1)]
    edge_on = [
        [150, -132, 160, -132, 160, -47, 150, -47, 150, -132],
        [150, 47, 160, 47, 160, 132, 150, 132, 150, 47],
        [-132, 150, -47, 150, -47, 160, -132, 160, -132, 150],
        [47, 150, 132, 150, 132, 160, 47, 160, 47, 150],
    ]
    assert lines == [pytest.approx(line, abs=1e-6) for line in (*edge_on, *face_on)]
    turned = generate(_block(fixture_catalog, ("+t", "+s", "+z", "-z"), "y"))
    xs, ys = zip(*turned.symbol[4])
    assert [min(xs), max(xs), min(ys), max(ys)] == pytest.approx([0.15, 0.16, -0.132, -0.047], abs=1e-9)


@pytest.mark.parametrize("through", ["x", "y"])
def test_a_side_a_rounded_size_leaves_wider_than_the_section_is_built(
        fixture_catalog, assert_closed_and_outwards, through):
    across = "y" if through == "x" else "x"
    g = generate(_block(fixture_catalog, ("+t", "-s"), through, extent={f"+{across}": 150.124}))
    assert size_errors(g) == []
    assert_closed_and_outwards(g.standard)
    tubes = [b for b in _boxes(g.standard, through) if b[0] == (-160.0, 160.0)]
    assert sorted(b[1] for b in tubes) == [(-150.0, -100.0)] * 2 + [(100.12, 150.12)] * 2
    # Both sides longer than the section do not move the bars out.
    wider = {f"+{across}": 150.124, f"-{across}": 150.124}
    g = generate(_block(fixture_catalog, ("+t",), through, extent=wider))
    assert {b[1] for b in _boxes(g.standard, through) if b[0] == (150.0, 160.0)} == {*_both(47.0, 132.0)}
    lo, hi = bounds(g.standard)
    assert all(a >= b - 1e-9 for a, b in zip(lo, g.expected_lo))
    assert all(a <= b + 1e-9 for a, b in zip(hi, g.expected_hi))


@pytest.mark.parametrize("reference", ["outside", "centres"])
@pytest.mark.parametrize("face", ["+s", "-s", "+z", "-z"])
def test_the_bars_and_legs_of_an_end_go_with_the_tubes_of_a_short_side(
        fixture_catalog, assert_closed_and_outwards, face, reference):
    product = _block(fixture_catalog, ("+t",), extent={_named(face, "x"): 149.75}, reference=reference)
    g = generate(product).standard
    assert_closed_and_outwards(g)
    in_by, down_by = (0.25, 0.0) if face[1] == "s" else (0.0, 0.25)
    top = 132.0 - down_by
    bars = [b for b in _boxes(g, "x") if b[0] == (150.0, 160.0)]
    assert sorted((b[1], b[2]) for b in bars) == sorted(
        (s, z) for s in _both(47.0 - in_by, 132.0 - in_by) for z in _both(0.0, top))
    # The legs run to the members across, which stand with the tubes about their own middle.
    middle = 0.0 if face[1] == "s" else (-0.125 if face == "+z" else 0.125)
    rise = 125.0 - down_by / 2
    legs = [b for b in _boxes(g, "x") if b[0] == (125.0, 150.0) and abs(b[1][0]) < 60]
    assert sorted((b[1], b[2]) for b in legs) == sorted(
        (s, (max(-top, middle - rise), min(top, middle + rise))) for s in _both(47.0 - in_by, 57.0 - in_by))


def test_a_block_estimates_its_frame(fixture_catalog):
    assert generate(_block(fixture_catalog)).estimated == ("frame_layout",)


# Braces in the sides of a block.

BRACES = [(side, low, high) for side in ("+", "-") for low, high in ((60.0, -60.0), (-60.0, 60.0))]


def _cornered(catalog, through="x", braces=(), ways=("+t", "-t"), deep=None):
    """A block with four corner parts on each way, with a strip of `deep` behind each part if given."""
    product = _block(catalog, ways, through, braces=braces)
    none = dict.fromkeys(("end_plate_inset", "end_plate_height", "end_plate_chamfer", "end_frame_depth",
                          "end_frame_width", "end_plate_return"))
    series = dataclasses.replace(product.series, end_plate_bars="corners", end_frame_alignment=None,
                                 end_plate_bar=_quantity(product.series, 140),
                                 **none | {"end_plate_return": _quantity(product.series, deep)})
    return dataclasses.replace(product, series=series)


@pytest.mark.parametrize("cut", [True, False], ids=["cut plates", "corner parts"])
@pytest.mark.parametrize("through", ["x", "y"])
@pytest.mark.parametrize(("sign", "low", "high"), BRACES)
def test_a_brace_stands_between_the_two_tubes_of_its_side(
        fixture_catalog, assert_closed_and_outwards, assert_bore_clear, cut, through, sign, low, high):
    across = "y" if through == "x" else "x"
    braces = (SideBrace(sign + across, low, high),)
    make = _block if cut else _cornered
    plain = generate(make(fixture_catalog, through=through))
    g = generate(make(fixture_catalog, through=through, braces=braces))
    assert_closed_and_outwards(g.standard)
    assert g.estimated == (*plain.estimated, "side_braces")
    assert g.symbol == plain.symbol and g.simple == plain.simple
    assert len(g.standard.faces) > len(plain.standard.faces)
    added = [v for v in g.standard.vertices[len(plain.standard.vertices):]]
    points = [tuple(c * 1000 for c in _local(v, through)) for v in added]
    assert len(points) == 48
    side = 125 if sign == "+" else -125
    # The axis runs from (low, side, -125) to (high, side, 125): every point is 12.5 mm from it.
    run, rise = high - low, 250.0
    length = math.hypot(run, rise)
    for t, s, z in points:
        off = ((t - low) * rise - (z + 125) * run) / length
        assert math.hypot(off, s - side) == pytest.approx(12.5, abs=1e-6)
        assert _from_tubes((t / 1000, s / 1000, z / 1000)) >= 25 - 1e-6
    # Its two ends are on the two tubes, the lower one at `low` along them.
    for place, height in ((low, -125), (high, 125)):
        end = [p for p in points if abs(p[2] - height) < 40]
        assert len(end) == 24
        assert sum(p[0] for p in end) / 24 == pytest.approx(place, abs=30)
    # The brace alone: the check reads the concave ends of the frame members as covering the bore.
    first = len(plain.standard.vertices)
    turned = MeshData(tuple(_local(v, through) for v in added),
                      tuple(tuple(i - first for i in face) for face in g.standard.faces[len(plain.standard.faces):]))
    for z in (-0.125, 0.125):
        assert_bore_clear(turned, 0, (side / 1000, z), 0.0215)


def test_the_order_of_braces_does_not_change_the_block(fixture_catalog):
    braces = (SideBrace("+y", 60.0, -60.0), SideBrace("-y", -60.0, 60.0))
    product = _block(fixture_catalog, braces=braces)
    assert generate(dataclasses.replace(product, side_braces=braces[::-1])) == generate(product)


# A section that is not square, and figures that show which of two is used.


def _leg_parts(mesh, through):
    """The legs on the sides along the tubes, as their boxes: 10 mm along the tubes."""
    return [b for b in _boxes(mesh, through) if b[0] in ((47.0, 57.0), (-57.0, -47.0))]


@pytest.mark.parametrize("through", ["x", "y"])
def test_on_a_section_that_is_not_square_the_legs_run_between_the_tubes_of_their_own_side(
        fixture_catalog, assert_closed_and_outwards, through):
    g = generate(_block(fixture_catalog, ("+s", "+z"), through, section=(300, 360), end_plate_height=340)).standard
    assert_closed_and_outwards(g)
    boxes = _leg_parts(g, through)
    # On +s the leg runs up to the tubes 155 mm from the middle, but no higher than the bars; on +z it runs across
    # to the tubes 125 mm from it.
    assert sorted((b[1], b[2]) for b in boxes) == sorted(
        [((125.0, 150.0), (-155.0, 155.0)), ((-125.0, 125.0), (155.0, 180.0))] * 2)


@pytest.mark.parametrize("through", ["x", "y"])
def test_a_leg_is_no_higher_than_its_bar(fixture_catalog, assert_closed_and_outwards, through):
    g = generate(_block(fixture_catalog, ("+t", "+s"), through, end_plate_height=230)).standard
    assert_closed_and_outwards(g)
    assert {b[2] for b in _leg_parts(g, through)} == {(-115.0, 115.0)}
    assert {b[2] for b in _boxes(g, through) if b[0] == (125.0, 150.0) and b[1][0] in (47.0, -57.0)} == {
        (-115.0, 115.0)}


def test_a_low_leg_follows_tubes_that_a_rounded_size_moved_in(fixture_catalog):
    short = {"+z": 149.75, "-z": 149.75}
    g = generate(_block(fixture_catalog, ("+t", "+s"), end_plate_height=230, extent=short)).standard
    assert {b[2] for b in _leg_parts(g, "x")} == {(-114.75, 114.75)}


@pytest.mark.parametrize("through", ["x", "y"])
def test_the_frames_follow_the_tubes_off_the_middle(fixture_catalog, assert_closed_and_outwards, through):
    across = "y" if through == "x" else "x"
    g = generate(_block(fixture_catalog, ("+t", "-t"), through, extent={f"+{across}": 150.2, "+z": 150.2})).standard
    assert_closed_and_outwards(g)
    members = [b for b in _boxes(g, through) if b[0] in ((100.0, 150.0), (-150.0, -100.0))]
    assert len(members) == 8
    for axis in (1, 2):
        assert (min(b[axis][0] for b in members), max(b[axis][1] for b in members)) == (-150.0, 150.2)


@pytest.mark.parametrize("through", ["x", "y"])
def test_a_side_a_rounded_size_leaves_narrower_keeps_the_bars_inside(
        fixture_catalog, assert_closed_and_outwards, through):
    across = "y" if through == "x" else "x"
    short = {f"-{across}": 149.75, "+z": 149.75, "-z": 149.75}
    product = _block(fixture_catalog, ("+t", "+s"), through, extent=short, end_plate_height=300,
                     block_end_chamfer=67.5, end_plate_chamfer=68)
    g = generate(product)
    assert_closed_and_outwards(g.standard)
    lo, hi = bounds(g.standard)
    assert all(a >= b - 1e-9 for a, b in zip(lo, g.expected_lo))
    assert all(a <= b + 1e-9 for a, b in zip(hi, g.expected_hi))
    # The corner cut of an end bar stays clear of the tube, whose axis has moved in with the short side.
    for shell in _shells(g.standard):
        points = [_local(g.standard.vertices[i], through) for i in shell]
        if min(p[0] for p in points) < 0.1499:
            continue
        for side, up in ((1, 1), (1, -1), (-1, 1), (-1, -1)):
            if all(p[1] * side > 0 and p[2] * up > 0 for p in points if abs(p[2]) > 0.001):
                reach = max(p[1] * side + p[2] * up for p in points) * 1000
                axis_y, axis_z = (125.0 if side > 0 else 124.75), 124.75
                assert (axis_y + axis_z - reach) / math.sqrt(2) >= 25 - 1e-6


def test_only_a_block_with_cut_plates_turns_the_bars_on_top(fixture_catalog):
    for through in ("x", "y"):
        product = _cornered(fixture_catalog, through, ways=("+t", "+z"))
        assert [c.up for c in generate(product).connections] == [(0.0, 0.0, 1.0), (1.0, 0.0, 0.0)]


# A brace in a side with a way whose corner parts have strips behind them.


def _in_mesh(point, vertices, faces):
    """Whether `point` is inside the closed mesh of `faces`: an odd number of them lie along a ray from it."""
    ray = (0.5377, 0.6143, 0.5773)
    crossings = 0
    for face in faces:
        a = vertices[face[0]]
        for i, j in zip(face[1:], face[2:]):
            e1 = [q - p for p, q in zip(a, vertices[i])]
            e2 = [q - p for p, q in zip(a, vertices[j])]
            h = (ray[1] * e2[2] - ray[2] * e2[1], ray[2] * e2[0] - ray[0] * e2[2], ray[0] * e2[1] - ray[1] * e2[0])
            det = math.sumprod(e1, h)
            if abs(det) < 1e-15:
                continue
            s = [p - q for p, q in zip(point, a)]
            u = math.sumprod(s, h) / det
            q = (s[1] * e1[2] - s[2] * e1[1], s[2] * e1[0] - s[0] * e1[2], s[0] * e1[1] - s[1] * e1[0])
            v = math.sumprod(ray, q) / det
            if u >= 0 and v >= 0 and u + v <= 1 and math.sumprod(e2, q) / det > 0:
                crossings += 1
    return crossings % 2 == 1


def _strip_points(deep, plate=10.0, reach=140.0, back=150.0, side=1):
    """Points (t, s, z) in metres inside the strips behind the corner parts of a side whose plate has its back at
    `back` mm from the middle, on the side `side` of it."""
    band = corner_bands(0.3, 0.3, 0.05, reach / 1000, plate / 1000)
    for outline in band:
        centre = [sum(c[k] for c in outline) / len(outline) for k in (0, 1)]
        for a, b in zip(outline, outline[1:] + outline[:1]):
            for share in (0.02, 0.15, 0.3, 0.45, 0.6, 0.75, 0.9):
                for inward in (0.04, 0.2, 0.45, 0.7):
                    t, z = (p + share * (q - p) + inward * (c - p - share * (q - p)) for p, q, c in zip(a, b, centre))
                    for fraction in (0.03, 0.3, 0.55, 0.8, 0.97):
                        yield t, side * (back - fraction * deep) / 1000, z


@pytest.mark.parametrize("through", ["x", "y"])
@pytest.mark.parametrize("deep", [15.0, 25.0, 30.0, 42.0])
@pytest.mark.parametrize(("low", "high"), [(60.0, -60.0), (-60.0, 60.0)])
@pytest.mark.parametrize("side", [1, -1], ids=["plus", "minus"])
def test_a_brace_ends_on_the_strips_of_its_side(
        fixture_catalog, assert_closed_and_outwards, through, deep, low, high, side):
    across = "y" if through == "x" else "x"
    # The two sides differ: -s is 15 mm further from the middle than +s.
    ways, extent = ("+t", "-t", "+s", "-s"), {f"-{across}": 175.0}
    back = 150.0 if side > 0 else 165.0
    axis = (back - 25.0) / 1000 * side
    brace = (SideBrace(("+" if side > 0 else "-") + across, low, high),)

    def drawn(deep, braces=()):
        product = _cornered(fixture_catalog, through, braces, ways=ways, deep=deep)
        size = dict(product.size) | {across: _quantity(product.series, 335)}
        faces = dict(product.extent) | {face: _quantity(product.series, mm) for face, mm in extent.items()}
        return generate(dataclasses.replace(product, size=size, extent=faces)).standard

    def braced(deep):
        plain, mesh = drawn(deep), drawn(deep, brace)
        return ([_local(v, through) for v in mesh.vertices], [f for f in mesh.faces if f[0] >= len(plain.vertices)],
                mesh, len(plain.vertices))

    vertices, faces, mesh, first = braced(deep)
    assert_closed_and_outwards(mesh)
    assert not [p for p in _strip_points(deep, back=back, side=side) if _in_mesh(p, vertices, faces)]
    # Deeper than the strips, nothing is taken from the brace: what of a brace without strips is there is here.
    whole, whole_faces, _, _ = braced(None)
    edge = back - deep
    reaching = 0
    for height in (-0.097, -0.09, -0.08, 0.0, 0.08, 0.09, 0.097):
        middle = low + (high - low) * (height + 0.125) / 0.25
        for off in (-11.0, -6.0, 0.0, 6.0, 11.0):
            for s in (edge - 0.5, edge - 4.0, back - 34.0):
                point = ((middle + off) / 1000 + 1e-5, side * s / 1000, height + 1e-5)
                if s < edge and _in_mesh(point, whole, whole_faces):
                    reaching += 1
                    assert _in_mesh(point, vertices, faces)
    assert reaching or deep > 37
    # It still reaches the two tubes of its side.
    for height in (-0.125, 0.125):
        near = [v for v in vertices[first:] if abs(v[2] - height) < 0.03 and side * (v[1] - axis) <= 1e-9]
        assert min(abs(math.hypot(v[1] - axis, v[2] - height) - 0.025) for v in near) < 1e-6
    # The brace is otherwise the same: a point of its axis at mid height is in it.
    middle = (low + high) / 2000
    for s in (axis - 0.0001, axis + 0.0001):
        assert _in_mesh((middle + 0.0003, s, 0.0002), vertices, faces)


# A block whose -z is far beyond the section: the strips of a side end clear of its lower tube.
@pytest.mark.parametrize("through", ["x", "y"])
def test_a_brace_that_would_run_into_the_end_of_a_strip_is_found(fixture_catalog, through):
    across = "y" if through == "x" else "x"
    brace = (SideBrace(f"+{across}", -32.0, 48.0),)
    product = _cornered(fixture_catalog, through, brace, ways=("+t", "-t", "+s", "-z"), deep=30.0)
    assert braces_meeting_strips(product) == []
    low = dict(product.extent) | {"-z": _quantity(product.series, 200)}
    assert braces_meeting_strips(dataclasses.replace(product, extent=low)) == [(f"+{across}", f"+{across}")]


def test_a_brace_clear_of_every_strip_is_one_part(fixture_catalog, assert_closed_and_outwards):
    ways = ("+t", "-t", "+s")
    brace = (SideBrace("-y", 60.0, -60.0),)
    plain = generate(_cornered(fixture_catalog, ways=ways, deep=25.0)).standard
    g = generate(_cornered(fixture_catalog, braces=brace, ways=ways, deep=25.0)).standard
    assert len(_shells(g)) == len(_shells(plain)) + 1
    assert len(g.vertices) == len(plain.vertices) + 48


@pytest.mark.parametrize("through", ["x", "y"])
def test_the_plan_symbol_of_a_way_on_a_minus_side_lies_on_that_side(fixture_catalog, through):
    g = generate(_block(fixture_catalog, ("-t", "-s"), through))
    seen = []
    for line in g.symbol[-4:]:
        t, s = zip(*(_local((x, y, 0.0), through)[:2] for x, y in line))
        seen.append(tuple(round(c * 1000, 6) for c in (min(t), max(t), min(s), max(s))))
    assert sorted(seen) == [(-160.0, -150.0, -132.0, -47.0), (-160.0, -150.0, 47.0, 132.0),
                            (-132.0, -47.0, -160.0, -150.0), (47.0, 132.0, -160.0, -150.0)]


@pytest.mark.parametrize("face", ["+s", "-s", "+z"])
def test_a_brace_between_corner_parts_stands_on_the_tubes_not_on_a_face_beyond_the_section(fixture_catalog, face):
    # The tubes stand on the section of the trusses, 25 mm inside the side of the block that reaches further.
    sign = -1 if face == "-s" else 1
    braces = (SideBrace("-y" if sign < 0 else "+y", 60.0, -60.0),)
    product = _cornered(fixture_catalog, braces=braces)
    size = dict(product.size) | {_named(face, "x")[1]: _quantity(product.series, 325)}
    extent = dict(product.extent) | {_named(face, "x"): _quantity(product.series, 175)}
    product = dataclasses.replace(product, size=size, extent=extent)
    plain = generate(dataclasses.replace(product, side_braces=())).standard
    added = generate(product).standard.vertices[len(plain.vertices):]
    assert len(added) == 48
    for t, s, z in ((c * 1000 for c in v) for v in added):
        off = ((t - 60.0) * 250.0 + (z + 125) * 120.0) / math.hypot(120.0, 250.0)
        assert math.hypot(off, s - sign * 125) == pytest.approx(12.5, abs=1e-6)


@pytest.mark.parametrize("deep", [15.0, 25.0, 42.0])
@pytest.mark.parametrize("sign", ["+", "-"])
def test_a_brace_that_misses_the_strips_of_its_side_stays_one_part(fixture_catalog, sign, deep):
    ways = ("+t", "-t", "+s", "-s")
    braces = (SideBrace(sign + "y", 0.0, 20.0),)
    plain = generate(_cornered(fixture_catalog, ways=ways, deep=deep)).standard
    g = generate(_cornered(fixture_catalog, braces=braces, ways=ways, deep=deep)).standard
    assert len(_shells(g)) == len(_shells(plain)) + 1
    assert len(g.vertices) == len(plain.vertices) + 48


@pytest.mark.parametrize("through", ["x", "y"])
@pytest.mark.parametrize("sign", [1, -1], ids=["plus end", "minus end"])
def test_a_brace_less_than_a_millimetre_into_a_strip_of_another_face_is_found(fixture_catalog, through, sign):
    # At 109 mm from the middle the brace is between 0.2 and 1 mm into a strip behind the corner parts of that end.
    across = "y" if through == "x" else "x"
    for place, met in ((108.0, False), (109.0, True)):
        brace = (SideBrace(f"+{across}", sign * place - 20, sign * place + 20),)
        product = _cornered(fixture_catalog, through, brace, deep=25.0)
        way = ("+" if sign > 0 else "-") + through
        assert braces_meeting_strips(product) == ([(f"+{across}", way)] if met else [])
