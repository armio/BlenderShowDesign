"""Fictional box trusses with complementary forks on opposite corners."""

import json
import math
from dataclasses import replace

import pytest

from bsd_library.approval import fingerprint
from bsd_library.geometry import generate, size_errors
from bsd_library.geometry.mesh import bounds
from bsd_library.props import build_props
from bsd_library.validate import validate


@pytest.fixture
def stacked(mutate, tmp_path):
    sizes = dict(fork_slot=20, tongue_thickness=18, fork_reach=28, fork_nose_radius=5.5,
                 fork_root=36, fork_root_radius=10, fork_pin=20, fork_spotface=33,
                 fork_outer_floor=24, fork_shank=54, tongue_root=32, tongue_root_radius=14,
                 tongue_nose_radius=9.5, frame_inset=96, cross_od=60, cross_wall=4,
                 gusset_setback=30, gusset_width=52, gusset_plate=7,
                 stack_width=56, stack_depth=51, stack_plate=7, stack_lip=2, stack_foot=18,
                 stack_bevel=8, stack_inset=160, stack_hole_pitch=150, stack_hole=10, stack_countersink=20,
                 stack_sink_depth=6)
    dimensions = "\n".join(f'{k} = {{ mm = {v}, estimated = true, basis = "measured on ds p1" }}'
                           for k, v in sizes.items())
    path = "truss/test/boxb.toml"
    return mutate(tmp_path,
                  (path, "rev = 1", "rev = 2"),
                  (path, '50.0, published = "50 mm"', '60.0, published = "60 mm"'),
                  (path, 'diagonal_faces = "all"', 'diagonal_faces = "sides"'),
                  (path, 'not_published = ["brace_panels"]', dimensions),
                  (path, 'status = "approved"', '''status = "draft"
status_reason = "check the saddles and pins"
notes = "Estimate stations from ds p1. Keep the blocks below."
brace_panels = 4
first_diagonal = "up"
diagonal_spans = [[155, 530], [570, 980], [1020, 1430], [1470, 1845]]
cross_positions = [550, 1000, 1450]
section_braces = [720, 1190]
first_section_brace = "down"'''))


def _part(cat):
    return next(p for p in cat.products if p.id == "test.boxb.2000")


def _errors(cat, part):
    changed = replace(cat, series=tuple(part.series if s.id == part.series.id else s for s in cat.series),
                      products=tuple(part if p.id == part.id else p for p in cat.products))
    return [e.message for e in validate(changed) if e.level == "error"]


@pytest.fixture
def paired(stacked):
    part = _part(stacked)
    def mm(v):
        return replace(part.series.chord_od, value=v, published=f"{v} mm")

    series = replace(part.series, width=mm(460), height=mm(460), stack_inset=None, stack_hole_pitch=None,
                     stack_bevel=None, stack_offset=mm(54), stack_counterbore=mm(34),
                     stack_counterbore_depth=mm(36), backbone_od=mm(60), backbone_wall=mm(4))
    part = replace(part, series=series, first_diagonal="down", first_section_brace=None,
                   section_braces=(), cross_positions=(584., 1428.))
    return part


@pytest.fixture
def bolted_rail(paired):
    s = paired.series

    def mm(value):
        return replace(s.chord_od, value=value, published=f"{value} mm")

    s = replace(s, fork_slot=None, tongue_thickness=None, fork_reach=None, fork_nose_radius=None,
                fork_root=None, fork_root_radius=None, fork_pin=None, fork_spotface=None,
                fork_outer_floor=None, fork_shank=None, tongue_root=None, tongue_root_radius=None,
                tongue_nose_radius=None, frame_inset=None, gusset_setback=None, gusset_width=None,
                gusset_plate=None, brace_wall=mm(3), height=mm(570), end_plate=mm(11), end_plate_bars="clipped-corners",
                end_plate_bar=mm(82), bolt_centres=mm(290), bolt_centres_vertical=mm(400), bolt_hole=mm(18))
    return replace(paired, series=s, corner_plate_offset=replace(s.stack_width, value=35))


def test_bolted_rail_uses_the_plates_as_joining_planes(stacked, bolted_rail, assert_closed_and_outwards):
    assert _errors(stacked, bolted_rail) == []
    gen = generate(bolted_rail)
    assert not size_errors(gen)
    for mesh in (gen.standard, gen.simple):
        assert_closed_and_outwards(mesh)
        lo, hi = bounds(mesh)
        assert lo == pytest.approx((0., -.23, -.336))
        assert hi == pytest.approx((2., .23, .285))
    assert [(c.name, c.turns) for c in gen.connections] == [("end_a", 1), ("end_b", 1)]
    # All four bores traverse the whole plate at each end.
    for x in (0., .011, 1.989, 2.):
        for y in (-.145, .145):
            for z in (-.2, .2):
                ring = [(v, w) for u, v, w in gen.standard.vertices if abs(u - x) < 1e-8
                        and abs(math.hypot(v - y, w - z) - .009) < 1e-8]
                assert len(ring) >= 16
    for sign in (-1, 1):
        assert any(len(line) == 2 and line[0] == pytest.approx((.041, sign * .03)) and
                   line[1] == pytest.approx((1.959, sign * .03)) for line in gen.symbol)


def test_bolted_rail_requires_plain_plates_and_equal_hole_insets(stacked, bolted_rail):
    s = bolted_rail.series
    for changes in (dict(end_plate_return=s.chord_od), dict(bolt_centres_vertical=s.bolt_centres),
                    dict(backbone_wall=None), dict(cross_tubes="alternating"), dict(end_plate_bars="sides")):
        assert _errors(stacked, replace(bolted_rail, series=replace(s, **changes)))



def test_backbone_runs_between_lower_ties_and_all_four_feet_keep_their_pitch(
        stacked, paired, assert_closed_and_outwards):
    assert _errors(stacked, paired) == []
    gen = generate(paired)
    assert not size_errors(gen)
    for mesh in (gen.standard, gen.simple):
        assert_closed_and_outwards(mesh)
        lo, hi = bounds(mesh)
        assert lo == pytest.approx((-.028, -.23, -.281))
        assert hi == pytest.approx((2.028, .23, .23))
    # Paired ties at both levels, independent of the stagger of the web.
    vertices = set(tuple(round(d, 7) for d in point) for point in gen.standard.vertices)
    for x in paired.cross_positions:
        for z in (-.20, .20):
            assert (round(x / 1000 + .03, 7), 0., z) in vertices
    for x in (.15, 1.85):
        for y in (-.146, .146):
            assert any(line[0] == pytest.approx((x + .005, y)) and line[0] == line[-1] for line in gen.symbol)
    assert ((.096, -.03), (1.904, -.03)) in gen.symbol
    assert "section_braces" not in gen.estimated
    assert build_props(paired, gen, "test")["bsd_height_mm"] == 511
    assert all(c.turns == 1 for c in gen.connections)
    shifted = generate(replace(paired, cross_positions=(630., 1330.)))
    assert shifted.standard != gen.standard and shifted.simple == gen.simple


@pytest.mark.parametrize("name,value", [
    ("stack_offset", 33), ("stack_offset", 70), ("stack_offset", None), ("stack_counterbore", 9),
    ("stack_counterbore_depth", 60), ("stack_counterbore", 45), ("backbone_od", 56),
    ("backbone_wall", 32), ("backbone_wall", None), ("stack_inset", 145),
    ("stack_hole_pitch", 144), ("stack_bevel", 16),
])
def test_corner_feet_fit_the_hole_and_stay_clear_of_the_rail(stacked, paired, name, value):
    q = None if value is None else replace(paired.series.chord_od, value=value)
    series = replace(paired.series, **{name: q})
    assert any(name in e for e in _errors(stacked, replace(paired, series=series)))


@pytest.mark.parametrize("name,value", [
    ("cross_positions", ()), ("cross_positions", (210, 1450)), ("cross_positions", (620, 669)),
    ("section_braces", (690,)), ("plan_spans", ((340, 770),)), ("side_offsets", ((2, 1),)),
])
def test_lower_rail_uses_independent_pairs_of_ties(stacked, paired, name, value):
    assert any(name in e for e in _errors(stacked, replace(paired, **{name: value})))


def test_side_brace_clears_both_the_chord_and_a_nearby_perpendicular_tie(assert_closed_and_outwards):
    from bsd_library.geometry.stacked_box import _side_brace

    radius = .03
    tie = .420
    start, end = (.12, -.16, .16), (.43, -.16, -.16)
    plain = _side_brace(start, end, .027, radius, [])
    cut = _side_brace(start, end, .027, radius, [tie])
    assert cut != plain
    assert_closed_and_outwards(cut)
    # A rim crossing two supports follows both sets of flats through
    # their intersections, without bridging a corner or leaving a gap.
    flat = radius * math.cos(math.pi / 64)
    def clearance(u, v):
        return max(u * math.cos(angle) + v * math.sin(angle)
                   for angle in ((i + .5) * math.tau / 64 for i in range(64))) - flat

    for x, y, z in cut.vertices[:-2]:
        chord = clearance(y + .16, abs(z) - .16)
        transverse = clearance(x - tie, z + .16)
        assert min(abs(chord), abs(transverse)) < 1e-10
    # Even the midpoints of the edges must stay outside the faceted tie.
    for face in cut.faces:
        for i, j in zip(face, (*face[1:], face[0])):
            a, b = cut.vertices[i], cut.vertices[j]
            for point in (a, tuple((u + v) / 2 for u, v in zip(a, b))):
                x, _, z = point
                assert math.hypot(x - tie, z + .16) >= radius * math.cos(math.pi / 64) - 1e-10


def test_only_marked_lengths_get_two_pairs_of_transverse_holes(stacked, paired):
    def mm(v):
        return replace(paired.series.chord_wall, value=v)
    drilled = replace(paired, side_hole_diameter=mm(12), side_hole_inset=mm(234), side_hole_pitch=mm(30))
    assert _errors(stacked, drilled) == []
    plain, detail = generate(paired), generate(drilled)
    assert plain.standard != detail.standard and plain.simple == detail.simple
    assert any("side_hole_pitch" in e for e in _errors(stacked, replace(drilled, side_hole_pitch=None)))
    assert any("side_hole_diameter" in e for e in _errors(stacked, replace(drilled, side_hole_pitch=mm(10))))
    assert any("side_hole_inset" in e for e in _errors(stacked, replace(drilled, side_hole_inset=mm(64))))


def test_upright_connection_uses_pin_pitch_but_properties_include_tips_and_blocks(stacked, assert_closed_and_outwards):
    part = _part(stacked)
    assert _errors(stacked, part) == []
    gen = generate(part)
    assert not size_errors(gen)
    assert len(gen.standard.faces) > len(gen.simple.faces)
    for mesh in gen.standard, gen.simple:
        assert_closed_and_outwards(mesh)
        lo, hi = bounds(mesh)
        assert lo == pytest.approx((-.028, -.15, -.201))
        assert hi == pytest.approx((2.028, .15, .15))
    props = build_props(part, gen, "test")
    assert props["bsd_length_mm"] == pytest.approx(2056)
    assert props["bsd_height_mm"] == pytest.approx(351)
    a, b = json.loads(props["bsd_connections"])
    assert a["pos"] == [0, 0, 0] and b["pos"] == [2, 0, 0]
    assert a["turns"] == b["turns"] == 1
    assert a["name"] == "end_a" and b["name"] == "end_b"
    assert {"cross_positions", "section_braces", "diagonal_spans"} <= set(gen.estimated)
    # Two concentric outlines per recess in the stacking plates.
    for x in (.16, 1.84):
        for y in (-.075, .075):
            for r in (.005, .010):
                assert any(line[0] == pytest.approx((x + r, y)) and line[0] == line[-1] for line in gen.symbol)
    xs = [x for line in gen.symbol for x, _ in line]
    assert (min(xs), max(xs)) == pytest.approx((-.028, 2.028))


def test_staggered_ties_and_section_diagonals_follow_separate_stations(stacked):
    part = _part(stacked)
    gen = generate(part)
    vertices = set(tuple(round(d, 7) for d in point) for point in gen.standard.vertices)
    # Tie generators meet in the centre plane. Only the second one is below.
    for x, z in ((.55, .12), (1., -.12), (1.45, .12)):
        assert (round(x + .03, 7), 0., z) in vertices
        assert (round(x + .03, 7), 0., -z) not in vertices
    for field, value in (("section_braces", (690, 1190)), ("first_section_brace", "up"),
                         ("cross_positions", (549, 1000, 1450))):
        changed = generate(replace(part, **{field: value}))
        assert changed.standard != gen.standard and changed.simple == gen.simple
    moved = replace(part.series, stack_inset=replace(part.series.stack_inset, value=165))
    assert fingerprint(replace(part, series=moved)) != fingerprint(part)


@pytest.mark.parametrize("name,value", [
    ("stack_width", None), ("stack_depth", 15), ("stack_inset", 135), ("stack_foot", 48),
    ("stack_hole_pitch", 190), ("stack_hole", 24), ("stack_countersink", 60), ("stack_sink_depth", 7),
    ("stack_lip", 32), ("stack_bevel", 105), ("stack_plate", None), ("gusset_setback", 27),
    ("gusset_width", 96), ("gusset_plate", 43), ("cross_wall", 32), ("cross_od", 48),
    ("fork_slot", 15), ("fork_pin", 39), ("fork_root_radius", 11), ("fork_outer_floor", 28),
    ("fork_nose_radius", 11), ("fork_shank", 43), ("fork_spotface", 18), ("tongue_root", 19),
    ("tongue_nose_radius", 20), ("tongue_root_radius", 22), ("tongue_thickness", None),
])
def test_stacked_sizes_and_machining_clearances(stacked, name, value):
    part = _part(stacked)
    q = getattr(part.series, name)
    s = replace(part.series, **{name: None if value is None else replace(q, value=value)})
    assert any(name in e for e in _errors(stacked, replace(part, series=s)))


@pytest.mark.parametrize("name,value", [
    ("cross_positions", (540,)), ("cross_positions", (350, 1100, 1330)),
    ("section_braces", (540,)), ("section_braces", (980,)), ("section_braces", ()),
    ("first_section_brace", None), ("first_diagonal", None), ("diagonal_spans", ()),
    ("plan_spans", ((120, 820), (1250, 1810))), ("side_offsets", ((1, 1),)),
])
def test_mixed_fork_layout_requires_separate_stations(stacked, name, value):
    part = replace(_part(stacked), **{name: value})
    assert any(name in e for e in _errors(stacked, part))


@pytest.fixture
def short_feet(stacked):
    part = _part(stacked)
    def mm(value):
        return replace(part.series.chord_od, value=value, published=f"{value} mm")

    series = replace(part.series, width=mm(460), height=mm(460), stack_inset=None, stack_hole_pitch=None,
                     stack_bevel=None, stack_foot=None, stack_lip=None, stack_offset=mm(54),
                     stack_depth=mm(33), stack_block_hole=replace(part.series.stack_hole, value=12),
                     stack_saddle_drop=mm(8))
    return replace(part, series=series)


def test_four_feet_on_a_box_with_staggered_ties_and_no_lower_rail(stacked, short_feet, assert_closed_and_outwards):
    assert _errors(stacked, short_feet) == []
    gen = generate(short_feet)
    assert not size_errors(gen)
    assert "section_braces" in gen.estimated
    for mesh in (gen.standard, gen.simple):
        assert_closed_and_outwards(mesh)
        lo, hi = bounds(mesh)
        assert lo == pytest.approx((-.028, -.23, -.263))
        assert hi == pytest.approx((2.028, .23, .23))
    assert ((.096, -.03), (1.904, -.03)) not in gen.symbol
    for x in (.15, 1.85):
        for y in (-.146, .146):
            assert any(line[0] == pytest.approx((x + .005, y)) and line[0] == line[-1] for line in gen.symbol)
    vertices = set(tuple(round(d, 7) for d in point) for point in gen.standard.vertices)
    for x, z in ((.55, .20), (1., -.20), (1.45, .20)):
        assert (round(x + .03, 7), 0., z) in vertices
        assert (round(x + .03, 7), 0., -z) not in vertices
    assert "stack_block_hole" in build_props(short_feet, gen, "test")["bsd_estimated"]


@pytest.mark.parametrize("name,value", [
    ("stack_block_hole", 9), ("stack_block_hole", 50), ("stack_block_hole", None),
    ("stack_saddle_drop", 30), ("stack_saddle_drop", None), ("stack_depth", 20),
    ("stack_offset", 45), ("stack_offset", 90), ("stack_offset", None),
    ("stack_foot", 12), ("stack_lip", 2), ("backbone_od", 60),
    ("stack_counterbore", 28), ("stack_inset", 167), ("stack_sink_depth", 8),
    ("stack_countersink", 50), ("stack_countersink", 9),
])
def test_short_feet_need_openings_and_room_for_both_saddles(stacked, short_feet, name, value):
    quantity = None if value is None else replace(short_feet.series.stack_plate, value=value)
    series = replace(short_feet.series, **{name: quantity})
    assert any(name in e for e in _errors(stacked, replace(short_feet, series=series)))


def test_end_feet_clear_ties_and_transverse_braces(stacked, short_feet):
    for key, stations in (("cross_positions", (220, 1000, 1450)), ("section_braces", (225, 1190))):
        part = replace(short_feet, **{key: stations})
        assert any(key in e for e in _errors(stacked, part))


def test_rectangular_frame_uses_the_vertical_pitch_for_both_rails_and_chords(
        stacked, paired, assert_closed_and_outwards):
    tall = replace(paired.series, height=replace(paired.series.height, value=580, published="580 mm"))
    part = replace(paired, series=tall)
    assert _errors(stacked, part) == []
    gen = generate(part)
    assert not size_errors(gen)
    for mesh in (gen.standard, gen.simple):
        assert_closed_and_outwards(mesh)
        lo, hi = bounds(mesh)
        assert lo == pytest.approx((-.028, -.23, -.341))
        assert hi == pytest.approx((2.028, .23, .29))
        # Each fork has an upward-facing spotface on the same diagonal pair.
        vertices = {tuple(round(d, 8) for d in p) for p in mesh.vertices}
        for y in (-.20, .20):
            for z in (-.26, .26):
                x = 0 if y * z < 0 else 2
                assert (x, round(y + .010, 8), round(z + .024, 8)) in vertices
    vertices = {tuple(round(d, 8) for d in p) for p in gen.standard.vertices}
    for x in (.096, .584, 1.428, 1.904):
        for z in (-.26, .26):
            assert (round(x + .030, 8), 0., z) in vertices
    # The end plates land on the outer tangents of the frame rails.
    for x in (.066, 1.934):
        for sy in (-1, 1):
            for sz in (-1, 1):
                assert (x, sy * .2, round(sz * (.26 - .03 * math.sqrt(2)), 8)) in vertices
                assert (x, round(sy * (.2 - .082 * math.sqrt(2)), 8), sz * .26) in vertices
    square = generate(paired)
    assert gen.symbol == square.symbol
    assert gen.connections == square.connections
    assert build_props(part, gen, "test")["bsd_height_mm"] == 631


def test_rectangular_clearances_use_the_correct_axis(stacked, paired):
    def resize(height):
        return replace(paired.series, height=replace(paired.series.height, value=height, published=f"{height} mm"))

    # The extra height brings the first saddle into the end post.
    spans = ((119, 530), *paired.diagonal_spans[1:])
    part = replace(paired, diagonal_spans=spans)
    assert _errors(stacked, part) == []
    assert any("end posts" in e for e in _errors(stacked, replace(part, series=resize(580))))
    assert any("gusset_width" in e for e in _errors(stacked, replace(paired, series=resize(260))))
    assert any("height" in e for e in _errors(stacked, replace(paired, series=resize(110))))


def test_staggered_ties_still_require_a_square(stacked, short_feet):
    for part in (_part(stacked), short_feet):
        series = replace(part.series, height=replace(part.series.height, value=520, published="520 mm"))
        assert any("square" in e for e in _errors(stacked, replace(part, series=series)))


@pytest.fixture
def framed_fork(stacked):
    original = _part(stacked)
    tall = replace(original.series.height, value=520, published="520 mm")
    series = replace(original.series, height=tall, cross_tubes="paired-frames")
    return replace(original, series=series, frame_cutback=replace(series.stack_lip, value=17),
                   diagonal_spans=((155, 530), (570, 940), (1060, 1430), (1470, 1845)))


def test_paired_frames_put_posts_on_even_stations_and_two_ties_on_odd_ones(
        stacked, framed_fork, assert_closed_and_outwards):
    assert _errors(stacked, framed_fork) == []
    gen = generate(framed_fork)
    assert not size_errors(gen)
    for mesh in (gen.standard, gen.simple):
        assert_closed_and_outwards(mesh)
        lo, hi = bounds(mesh)
        assert lo == pytest.approx((-.028, -.15, -.311))
        assert hi == pytest.approx((2.028, .15, .26))
    vertices = {tuple(round(d, 7) for d in p) for p in gen.standard.vertices}
    for x in (.096, .55, 1., 1.45, 1.904):
        # The unbroken ties span the centre without a vertex there.
        y = -.09 if x in (.55, 1.45) else 0.
        for z in (-.23, .23):
            assert (round(x + .03, 7), y, z) in vertices
        for y in (-.12, .12):
            assert ((round(x + .03, 7), y, 0.) in vertices) == (x not in (.55, 1.45))
    assert [c.turns for c in gen.connections] == [1, 1]
    assert build_props(framed_fork, gen, "test")["bsd_height_mm"] == 571
    # Five frame lines in plan, with each upper/lower pair drawn just once.
    for x in (.096, .55, 1., 1.45, 1.904):
        assert gen.symbol.count(((x, -.12), (x, .12))) == 1


def test_paired_frame_sheet_describes_the_two_tie_levels(framed_fork):
    from xml.etree.ElementTree import fromstring

    from bsd_library.contact_sheet import render_contact_sheet

    gen = generate(framed_fork)
    svg = render_contact_sheet(framed_fork.series, [framed_fork], {framed_fork.id: gen}, {})
    text = " ".join(" ".join(fromstring(svg).itertext()).split())
    assert "paired upper and lower ties" in text
    assert "every second" in text
    assert "alternating upper and lower ties" not in text


def _turned(part):
    return replace(part, series=replace(part.series, width=part.series.height, height=part.series.width))


def test_section_brace_clearance_uses_both_chord_pitches(stacked, framed_fork):
    # The 370 mm web starts at 1060. On a 240 by 460 mm grid the
    # separation must exceed 25 * sqrt(1 + (370/240)^2 + (370/460)^2).
    for part in (framed_fork, _turned(framed_fork)):
        assert _errors(stacked, replace(part, section_braces=(1111,))) == []
        errors = _errors(stacked, replace(part, section_braces=(1110,)))
        assert any("side diagonals" in e for e in errors)


@pytest.mark.parametrize("post", [957, 1043])
def test_both_adjacent_saddles_must_clear_the_measured_post(stacked, framed_fork, post):
    # With less rise, the chord cuts more of the saddle away.
    part = replace(framed_fork, cross_positions=(550, post, 1450))
    assert any("frame posts" in e for e in _errors(stacked, part))
    assert _errors(stacked, _turned(part)) == []


def test_odd_stations_have_ties_but_no_post(stacked, framed_fork):
    spans = ((155, 549), (551, 940), *framed_fork.diagonal_spans[2:])
    assert _errors(stacked, replace(framed_fork, diagonal_spans=spans)) == []


def test_saddles_near_the_chord_flats_still_need_post_clearance(stacked, framed_fork):
    # Between the inscribed diameters of a 48-sided and a 64-sided chord.
    s = framed_fork.series
    series = replace(s, brace_od=replace(s.brace_od, value=59.9, published="59.9 mm"))
    errors = _errors(stacked, replace(framed_fork, series=series))
    assert any("frame posts" in e for e in errors)


def test_paired_frames_end_on_an_even_station(stacked, framed_fork):
    part = replace(framed_fork, brace_panels=3, diagonal_spans=framed_fork.diagonal_spans[:3],
                   cross_positions=(550, 1000))
    assert any("even" in e for e in _errors(stacked, part))


@pytest.mark.parametrize("name,value", [
    ("frame_cutback", None), ("brace_panels", 3), ("cross_positions", (550, 1450)),
    ("cross_positions", (550, 940, 1450)), ("section_braces", (551,)),
    ("first_diagonal", None), ("first_section_brace", None),
])
def test_paired_frame_layout_requirements(stacked, framed_fork, name, value):
    assert any(name in e for e in _errors(stacked, replace(framed_fork, **{name: value})))


def test_paired_frames_need_full_width_fork_blocks(stacked, short_feet, fixture_catalog):
    for cat, part in ((stacked, short_feet), (fixture_catalog, _part(fixture_catalog))):
        series = replace(part.series, cross_tubes="paired-frames", diagonal_faces="sides")
        assert any("stack_inset" in e for e in _errors(cat, replace(part, series=series)))


def test_paired_frames_retain_tube_limits_and_exclude_other_patterns(stacked, framed_fork):
    s = framed_fork.series
    for name, value in (("cross_od", replace(s.cross_od, value=55)), ("brace_od", s.chord_od),
                        ("cross_tubes", "alternating-frames")):
        part = replace(framed_fork, series=replace(s, **{name: value}))
        assert any(name in e for e in _errors(stacked, part))


@pytest.fixture
def vertical_fork(framed_fork):
    from bsd_library.props import FORK_FRAME_SIZES, STACK_SIZES

    s = framed_fork.series
    remove = {k: None for k in STACK_SIZES if k not in FORK_FRAME_SIZES}
    series = replace(s, pin_layout="horizontal", lower_tie_od=replace(s.cross_od, value=30),
                     section_brace_od=replace(s.cross_od, value=20), **remove)
    return replace(framed_fork, series=series, first_diagonal="down")


def test_vertical_forks_keep_the_small_ties_below(stacked, vertical_fork, assert_closed_and_outwards):
    assert _errors(stacked, vertical_fork) == []
    gen = generate(vertical_fork)
    assert not size_errors(gen)
    assert [(c.name, c.pos[0], c.turns) for c in gen.connections] == [("tongue", 0., 1), ("fork", 2., 1)]
    for mesh in (gen.standard, gen.simple):
        assert_closed_and_outwards(mesh)
        lo, hi = bounds(mesh)
        assert lo == pytest.approx((-.028, -.15, -.26))
        assert hi == pytest.approx((2.028, .15, .26))
        # The 18 mm tab enters a 20 mm slot with a 5.5 mm mouth round on each side.
        for x, extent, expected in ((-.028, max, .009), (2.0225, min, .010), (2.028, min, .0155)):
            offsets = [abs(abs(v) - .12) for u, v, w in mesh.vertices if abs(u - x) < 1e-8]
            assert extent(offsets) == pytest.approx(expected)
    pts = {tuple(round(c, 7) for c in p) for p in gen.standard.vertices}
    for sign in (-1, 1):
        for z in (-.23, .23):
            # A single 33 mm counterbore, on the outside of each fork.
            assert (2.0165, sign * .144, z) in pts
            assert (2.0165, sign * .096, z) not in pts
        for x in (.126, .133, 1.867, 1.874):
            assert (x, sign * .12, round(.23 - .03 * math.sqrt(2), 7)) in pts
    for x in (.55, 1.45):
        assert (round(x + .03, 7), -.09, .23) in pts
        assert (round(x + .015, 7), -.09, -.23) in pts
        assert (round(x + .03, 7), -.09, -.23) not in pts
    assert any(math.isclose(x, .73) for x, y, z in pts)
    for line in gen.symbol[:2]:
        assert min(x for x, _ in line) == pytest.approx(-.028)
        assert max(x for x, _ in line) == pytest.approx(2.028)
        assert line[0] == line[-1]
    props = build_props(vertical_fork, gen, "test")
    assert props["bsd_height_mm"] == 520
    assert {"section_brace_od", "lower_tie_od"} <= set(json.loads(props["bsd_estimated"]))


def test_vertical_fork_sheet_marks_internal_diameter_and_end_order(vertical_fork):
    from xml.etree.ElementTree import fromstring

    from bsd_library.contact_sheet import render_contact_sheet

    gen = generate(vertical_fork)
    svg = render_contact_sheet(vertical_fork.series, [vertical_fork], {vertical_fork.id: gen}, {})
    text = " ".join(" ".join(fromstring(svg).itertext()).split())
    assert "four tongues at the start" in text and "horizontal pin axes" in text
    assert "stacking blocks" not in text
    assert "diameter of the internal diagonals" in text
    assert "lower_tie_od: 30 mm" in text


@pytest.mark.parametrize("field,value", [
    ("lower_tie_od", None), ("lower_tie_od", 8), ("lower_tie_od", 55),
    ("section_brace_od", 61), ("stack_inset", 222), ("fork_shank", 67),
])
def test_vertical_fork_sizes(stacked, vertical_fork, field, value):
    s = vertical_fork.series
    q = None if value is None else replace(s.cross_od, value=value)
    part = replace(vertical_fork, series=replace(s, **{field: q}))
    assert any(field in e for e in _errors(stacked, part))


def test_inboard_gussets_and_distinct_internal_diameters(stacked, vertical_fork):
    part = replace(vertical_fork, diagonal_spans=((125, 530), *vertical_fork.diagonal_spans[1:]))
    assert any("frame posts" in e for e in _errors(stacked, part))
    part = replace(vertical_fork, section_braces=(1107.,))
    assert _errors(stacked, part) == []
    larger = replace(part.series, section_brace_od=None)
    assert any("side diagonals" in e for e in _errors(stacked, replace(part, series=larger)))


@pytest.fixture
def full_frames(vertical_fork):
    series = replace(vertical_fork.series, cross_tubes="full-frames", lower_tie_od=None)
    return replace(vertical_fork, series=series, diagonal_spans=((155, 500), (600, 940), (1060, 1400), (1500, 1845)))


def test_every_station_has_posts_and_full_diameter_ties(stacked, full_frames, assert_closed_and_outwards):
    assert _errors(stacked, full_frames) == []
    gen = generate(full_frames)
    assert not size_errors(gen)
    assert_closed_and_outwards(gen.standard)
    assert_closed_and_outwards(gen.simple)
    pts = {tuple(round(c, 7) for c in p) for p in gen.standard.vertices}
    for x in (.096, .55, 1., 1.45, 1.904):
        for y in (-.12, .12):
            assert (round(x + .03, 7), y, 0.) in pts
        for z in (-.23, .23):
            assert (round(x + .03, 7), 0., z) in pts
        assert gen.symbol.count(((x, -.12), (x, .12))) == 1
    assert [(c.name, c.turns) for c in gen.connections] == [("tongue", 1), ("fork", 1)]


def test_narrow_posts_keep_full_ties_and_allow_bare_ends(stacked, full_frames, assert_closed_and_outwards):
    s = full_frames.series
    series = replace(s, intermediate_post_od=replace(s.cross_od, value=26))
    part = replace(full_frames, series=series, frame_cutback=None)
    bare = replace(part, omit_gussets=True, notes="The short assembly omits all eight corner strips.")
    assert _errors(stacked, part) == _errors(stacked, bare) == []
    plated, gen = generate(part), generate(bare)
    assert not size_errors(gen)
    assert_closed_and_outwards(gen.standard)
    assert_closed_and_outwards(gen.simple)
    assert gen.simple == plated.simple
    assert len(plated.standard.vertices) - len(gen.standard.vertices) == 8 * 8
    pts = {tuple(round(c, 7) for c in p) for p in gen.standard.vertices}
    for x in (.096, .55, 1., 1.45, 1.904):
        for sign in (-1, 1):
            assert (round(x + .03, 7), 0., sign * .23) in pts
            if x in (.096, 1.904):
                assert (round(x + .03, 7), sign * .12, 0.) in pts
            else:
                # Both rims of each 26 mm post meet a 60 mm chord.
                for z in (-.2, .2):
                    assert (round(x + .013, 7), sign * .12, z) in pts
    estimates = json.loads(build_props(bare, gen, "test")["bsd_estimated"])
    assert "intermediate_post_od" in estimates
    assert not {"gusset_width", "gusset_setback", "gusset_plate"}.intersection(estimates)


def test_narrow_posts_and_bare_ends_need_full_frames(stacked, vertical_fork, full_frames):
    round_frames = replace(full_frames, frame_cutback=None)
    for part, size in ((round_frames, 8), (round_frames, 60), (vertical_fork, 26)):
        series = replace(part.series, intermediate_post_od=replace(part.series.cross_od, value=size))
        assert any("intermediate_post_od" in e for e in _errors(stacked, replace(part, series=series)))
    for part in (vertical_fork, replace(full_frames, notes=None)):
        assert any("omit_gussets" in e for e in _errors(stacked, replace(part, omit_gussets=True)))


@pytest.mark.parametrize("lengths", [
    ((155, 530), (600, 940)), ((155, 500), (570, 940)),
])
def test_side_web_must_clear_each_side_of_an_odd_post(stacked, full_frames, lengths):
    part = replace(full_frames, diagonal_spans=(*lengths, *full_frames.diagonal_spans[2:]))
    assert any("both frame posts" in e for e in _errors(stacked, part))


def test_section_braces_clear_the_ends_of_finite_side_tubes(stacked, full_frames):
    # The ends at 900 and 1100 leave room on either side of the frame.
    # The two section braces are near the extended side axes but each
    # tube lies entirely outside the X extent of the adjacent web.
    spans = ((155., 500.), (600., 900.), (1100., 1400.), (1500., 1845.))
    part = replace(full_frames, diagonal_spans=spans, section_braces=(930., 1070.))
    assert _errors(stacked, part) == []
    for station in (890., 1110.):
        errors = _errors(stacked, replace(part, section_braces=(station,)))
        assert any("side diagonals" in e for e in errors)


def test_internal_braces_are_length_specific_on_full_frames(stacked, full_frames):
    from xml.etree.ElementTree import fromstring

    from bsd_library.contact_sheet import render_contact_sheet

    bare = replace(full_frames, section_braces=(), first_section_brace=None)
    one = replace(full_frames, section_braces=(720.,))
    for part in (bare, one):
        assert _errors(stacked, part) == []
    for part in (replace(bare, first_section_brace="up"), replace(one, first_section_brace=None)):
        assert any("first_section_brace" in e for e in _errors(stacked, part))
    a, b, c = map(generate, (bare, one, full_frames))
    assert a.simple == b.simple == c.simple
    assert len(a.standard.vertices) < len(b.standard.vertices) < len(c.standard.vertices)
    for part, gen in ((bare, a), (one, b)):
        estimated = json.loads(build_props(part, gen, "test")["bsd_estimated"])
        assert ("section_brace_od" in estimated) == bool(part.section_braces)
        svg = render_contact_sheet(part.series, [part], {part.id: gen}, {})
        text = " ".join(" ".join(fromstring(svg).itertext()).split())
        assert ("none in the model" in text) == (part is bare)
        assert "two posts and two rails" in text
        assert "smaller ties" not in text


def test_full_frames_exclude_lower_tie_overrides_and_vertical_pins(stacked, full_frames):
    for name, value in (("lower_tie_od", full_frames.series.cross_od), ("pin_layout", "top-vertical")):
        part = replace(full_frames, series=replace(full_frames.series, **{name: value}))
        assert any(name in e for e in _errors(stacked, part))


def test_vertical_forks_with_small_upper_ties(stacked, vertical_fork, assert_closed_and_outwards):
    from xml.etree.ElementTree import fromstring

    from bsd_library.contact_sheet import render_contact_sheet

    s = vertical_fork.series
    series = replace(s, upper_tie_od=s.lower_tie_od, lower_tie_od=None)
    part = replace(vertical_fork, series=series, first_diagonal="up")
    assert _errors(stacked, part) == []
    gen = generate(part)
    assert not size_errors(gen)
    assert_closed_and_outwards(gen.standard)
    assert [(c.name, c.turns) for c in gen.connections] == [("tongue", 1), ("fork", 1)]
    pts = {tuple(round(c, 7) for c in p) for p in gen.standard.vertices}
    for x in (.55, 1.45):
        assert (round(x + .03, 7), -.09, -.23) in pts
        assert (round(x + .015, 7), -.09, .23) in pts
        assert (round(x + .03, 7), -.09, .23) not in pts
    props = build_props(part, gen, "test")
    assert "upper_tie_od" in json.loads(props["bsd_estimated"])
    svg = render_contact_sheet(series, [part], {part.id: gen}, {})
    text = " ".join(" ".join(fromstring(svg).itertext()).split())
    assert "upper ties are smaller" in text and "keeps the smaller ties above" in text
    assert "upper_tie_od: 30 mm" in text and "lower_tie_od" not in text


def test_upper_tie_needs_a_single_clear_side(stacked, vertical_fork, full_frames):
    s = vertical_fork.series
    for series in (replace(s, upper_tie_od=s.lower_tie_od),
                   replace(full_frames.series, upper_tie_od=s.lower_tie_od),
                   replace(s, lower_tie_od=None, upper_tie_od=replace(s.cross_od, value=8)),
                   replace(s, lower_tie_od=None, upper_tie_od=replace(s.cross_od, value=55))):
        assert any("upper_tie_od" in e for e in _errors(stacked, replace(vertical_fork, series=series)))


@pytest.fixture
def raised_backbone(vertical_fork):
    s = vertical_fork.series

    def mm(value):
        return replace(s.frame_inset, value=value)

    series = replace(s, cross_tubes="raised-backbone", pin_layout="horizontal-mixed",
                     width=replace(s.width, value=380, published="380 mm"), lower_tie_od=None, section_brace_od=None,
                     backbone_od=s.chord_od, backbone_wall=mm(4), backbone_rise=mm(100), backbone_inset=mm(5))
    return replace(vertical_fork, series=series, first_section_brace=None, frame_cutback=None,
                   section_braces=(), cross_positions=(550., 1000., 1450.),
                   diagonal_spans=((155., 500.), (600., 940.), (1060., 1400.), (1500., 1845.)))


def test_raised_rail_is_open_and_supported_at_the_interior_frames(
        stacked, raised_backbone, assert_closed_and_outwards):
    part = raised_backbone
    assert _errors(stacked, part) == []
    gen = generate(part)
    assert not size_errors(gen)
    for mesh in (gen.standard, gen.simple):
        assert_closed_and_outwards(mesh)
    assert [(c.name, c.turns) for c in gen.connections] == [("end_a", 1), ("end_b", 1)]
    pts = {tuple(round(v, 7) for v in p) for p in gen.standard.vertices}
    # The 60 mm rail sits 100 mm above the lower chord axes at -230 mm.
    for x in (.005, 1.995):
        assert (x, .03, -.13) in pts and (x, .026, -.13) in pts
    for x in (.55, 1., 1.45):
        assert (x, .03, -.1) in pts
        assert (x, -.03, -.1) in pts
        assert (x, .03, .2) in pts
    assert ((.005, .03), (1.995, .03)) in gen.symbol


def test_raised_rail_needs_space_for_the_supports(stacked, raised_backbone):
    p = raised_backbone
    s = p.series
    for changes in (dict(backbone_rise=s.chord_od), dict(backbone_inset=s.frame_inset),
                    dict(backbone_od=s.brace_od), dict(backbone_wall=None), dict(pin_layout="horizontal"),
                    dict(cross_tubes="full-frames"), dict(stack_plate=s.frame_inset)):
        assert _errors(stacked, replace(p, series=replace(s, **changes)))
    for ties in ((), (140.,), (550., 600.), (550., 860.)):
        assert _errors(stacked, replace(p, cross_positions=ties))


@pytest.fixture
def mixed_forks(vertical_fork):
    s = vertical_fork.series
    series = replace(s, pin_layout="horizontal-mixed", lower_tie_od=None, upper_tie_od=s.lower_tie_od)

    def mm(value):
        return replace(s.frame_inset, value=value)

    return replace(vertical_fork, series=series, first_diagonal="up", side_hole_diameter=mm(12),
                   side_hole_inset=mm(102), side_hole_pitch=mm(40), side_hole_last_pitch=mm(25),
                   side_hole_bore=mm(6))


def test_opposite_forks_and_hollow_retaining_pins(stacked, mixed_forks, assert_closed_and_outwards):
    from xml.etree.ElementTree import fromstring

    from bsd_library.contact_sheet import render_contact_sheet

    p = mixed_forks
    assert not _errors(stacked, p)
    gen = generate(p)
    assert not size_errors(gen)
    assert [(c.name, c.turns) for c in gen.connections] == [("end_a", 1), ("end_b", 1)]
    for mesh in (gen.simple, gen.standard):
        assert_closed_and_outwards(mesh)
    pts = {tuple(round(c, 7) for c in v) for v in gen.standard.vertices}
    for sy in (-1, 1):
        for sz in (-1, 1):
            # Only the outside cheek has a recess, at opposite corners at each end.
            x = .0165 if sy != sz else 1.9835
            assert (x, sy * .144, sz * .23) in pts
            assert (round(2 - x, 7), sy * .144, sz * .23) not in pts
            assert (x, sy * .096, sz * .23) not in pts
            for x in (.059, .066, 1.934, 1.941):
                assert (x, sy * .12, round(sz * (.23 - .03 * math.sqrt(2)), 7)) in pts
            for x in (.102, .142, .167, 1.833, 1.858, 1.898):
                depth = math.sqrt((.03 * math.cos(math.pi / 64)) ** 2 - .006 ** 2)
                for side in (-1, 1):
                    y = round(sy * .12 + side * depth, 7)
                    for radius in (.003, .006):
                        assert (round(x + radius, 7), y, sz * .23) in pts
    # The long barrel faces must join corresponding angular stations
    # even when the two end profiles carry opposite signs of zero.
    # Sample between the outer gusset face at 1.941 and the shank at 1.946.
    for mesh, sides in ((gen.simple, 16), (gen.standard, 64)):
        count = 0
        for face in mesh.faces:
            verts = [mesh.vertices[i] for i in face]
            if min(x for x, _, _ in verts) < 1.944 < max(x for x, _, _ in verts):
                assert len({(round(y, 8), round(z, 8)) for x, y, z in verts}) == 2
                count += 1
        assert count == 4 * sides
    assert not any(abs(u - .105) < 1e-6 for u, _, _ in gen.simple.vertices)
    assert any(p == pytest.approx((-.028, -.15)) for p in gen.symbol[0])
    assert any(p == pytest.approx((-.028, .111)) for p in gen.symbol[1])
    props = build_props(p, gen, "test")
    assert {"side_hole_last_pitch", "side_hole_bore"} <= set(json.loads(props["bsd_estimated"]))
    sheet = render_contact_sheet(p.series, [p], {p.id: gen}, {})
    text = " ".join(" ".join(fromstring(sheet).itertext()).split())
    assert "two forks and two tongues at each end" in text and "face outwards" in text
    assert "side_hole_last_pitch: 25 mm" in text


@pytest.mark.parametrize("field,value", [
    ("side_hole_last_pitch", None), ("side_hole_last_pitch", 12),
    ("side_hole_bore", None), ("side_hole_bore", 12), ("side_hole_inset", 59),
])
def test_mixed_pin_limits(stacked, mixed_forks, field, value):
    q = None if value is None else replace(mixed_forks.side_hole_diameter, value=value)
    assert any(field in e for e in _errors(stacked, replace(mixed_forks, **{field: q})))


def test_mixed_gussets_need_room_outside_the_frame(stacked, mixed_forks):
    s = mixed_forks.series
    too_close = replace(s, fork_shank=replace(s.fork_shank, value=60))
    assert any("gusset_plate" in e for e in _errors(stacked, replace(mixed_forks, series=too_close)))


@pytest.fixture
def cable_ladder(vertical_fork):
    s = vertical_fork.series

    def mm(v):
        return replace(s.chord_od, value=v, published=f"{v} mm")

    def fit(v):
        return replace(s.frame_inset, value=v)

    series = replace(s, cross_tubes="cable-ladder", pin_layout="horizontal-mixed",
                     width=mm(620), height=mm(360), lower_tie_od=None, section_brace_od=None,
                     gusset_width=None, gusset_setback=None, castor_bar_width=mm(90),
                     support_width=mm(60), support_thickness=mm(30), support_run=fit(180),
                     locator_width=fit(45), locator_drop=fit(60), locator_radius=fit(32))
    return replace(vertical_fork, series=series, section_braces=(), first_section_brace=None,
                   diagonal_spans=((175, 475), (550, 850), (1150, 1450), (1525, 1825)),
                   cross_positions=(600., 1000., 1400.), internal_frames=(275., 1000., 1725.),
                   castors=((275., -182., 90.), (275., 182., -90.), (1725., -182., 90.), (1725., 182., -90.)),
                   castor_diameter=mm(120), castor_tie_wall=mm(4), castor_stud_height=fit(7.5),
                   rolling_height=mm(515))


def test_cable_ladder_envelope_and_open_top(stacked, cable_ladder, assert_closed_and_outwards):
    from xml.etree.ElementTree import fromstring

    from bsd_library.contact_sheet import render_contact_sheet

    p = cable_ladder
    assert not _errors(stacked, p)
    gen = generate(p)
    assert not size_errors(gen)
    assert [(c.name, c.turns, c.pos[2]) for c in gen.connections] == [("end_a", 1, 0.), ("end_b", 1, 0.)]
    for mesh in (gen.simple, gen.standard):
        assert_closed_and_outwards(mesh)
        lo, hi = bounds(mesh)
        assert lo == pytest.approx((-.028, -.31, -.335))
        assert hi == pytest.approx((2.028, .31, .18))
        assert all(abs(y) > .2 for x, y, z in mesh.vertices if z > .125)
        floor = [(x, y) for x, y, z in mesh.vertices if abs(z + .335) < 1e-7]
        for pivot, offset, yaw in p.castors:
            contact = [x for x, y in floor if abs(x - pivot / 1000) < .03 and y * offset > 0]
            assert (min(contact) + max(contact)) / 2 == pytest.approx(pivot / 1000)
        assert {round(abs(y), 6) for x, y in floor} == {.135125}
    assert len(gen.symbol) == 2 + 2 + 2 + len(p.cross_positions)
    props = build_props(p, gen, "test")
    assert props["bsd_height_mm"] == 515
    assert {"castor_stud_height", "locator_width", "support_run", "castors"} <= set(json.loads(props["bsd_estimated"]))
    svg = render_contact_sheet(p.series, [p], {p.id: gen}, {})
    text = " ".join(" ".join(fromstring(svg).itertext()).split())
    assert "top is open" in text and "Rolling height includes the wheels" in text
    assert "locator_radius: 32 mm" in text and "castor_stud_height: 7.5 mm" in text


@pytest.mark.parametrize("field", ["support_run", "support_width", "locator_width", "locator_radius", "castor_bar_width"])
def test_cable_ladder_needs_each_profile(stacked, cable_ladder, field):
    part = replace(cable_ladder, series=replace(cable_ladder.series, **{field: None}))
    assert any(field in e for e in _errors(stacked, part))


def test_cable_ladder_rejects_unsupported_members_and_collisions(stacked, cable_ladder):
    p = cable_ladder
    for values, message in [
        (dict(series=replace(p.series, width=replace(p.series.width, value=540, published="540 mm"))),
         "access panels"),
        (dict(series=replace(p.series, cross_wall=replace(p.series.cross_wall, value=10, published="10 mm"))),
         "access openings"),
        (dict(internal_frames=(275., 875., 1725.)), "internal_frames"),
        (dict(castors=p.castors[1:]), "castors"),
        (dict(castors=((275., -182., 0.), *p.castors[1:])), "castors"),
        (dict(cross_positions=(270., 1000., 1400.)), "cross_positions"),
        (dict(rolling_height=replace(p.rolling_height, value=390, published="390 mm")), "rolling_height"),
        (dict(castor_stud_height=None), "castor_stud_height"),
        (dict(frame_cutback=None), "frame_cutback"),
        (dict(section_braces=(800.,)), "transverse"),
    ]:
        assert any(message in e for e in _errors(stacked, replace(p, **values)))


@pytest.fixture
def rolling_fork(vertical_fork):
    s = vertical_fork.series

    def mm(v):
        return replace(s.chord_od, value=v, published=f"{v} mm")

    def fit(v):
        return replace(s.frame_inset, value=v)

    series = replace(s, cross_tubes="rolling-frames", width=mm(630), height=mm(760), lower_tie_od=None,
                     chord_od=mm(76.2), cross_od=fit(44), brace_od=fit(32), section_brace_od=fit(36),
                     castor_bar_width=mm(76.2), castor_bar_height=mm(50.8),
                     far_frame_inset=fit(99), lower_tie_drop=fit(2), gusset_setback=fit(38.1),
                     tongue_root=fit(33), tongue_root_radius=fit(6), tongue_nose_radius=fit(38.1),
                     fork_crown_offset=fit(5), fork_reach=fit(32), fork_nose_radius=fit(11),
                     fork_slot=fit(28), fork_root_radius=fit(14), fork_pin=fit(22), tongue_thickness=fit(23),
                     fork_spotface=fit(40), fork_outer_floor=fit(34), fork_inner_floor=fit(34))
    return replace(vertical_fork, series=series, first_diagonal="up", frame_cutback=None,
                   diagonal_spans=((152, 535), (570, 932), (1050, 1420), (1460, 1840)),
                   cross_positions=(996.,), section_braces=(740., 1250.),
                   castors=((290., -171., 180.), (290., 173., 180.), (1700., -171., 180.), (1700., 173., 180.)),
                   castor_diameter=mm(101.6), castor_trail=fit(40), rolling_height=fit(891))


def test_rolling_frame_unequal_tips_wheel_trail_and_lower_rails(stacked, rolling_fork, assert_closed_and_outwards):
    p = rolling_fork
    assert _errors(stacked, p) == []
    gen = generate(p)
    assert not size_errors(gen)
    assert [(c.name, c.pos[0], c.turns) for c in gen.connections] == [("tongue", 0., 1), ("fork", 2., 1)]
    assert len(gen.symbol) == 7
    assert sorted(row[0][0] for row in gen.symbol if len(row) == 2) == pytest.approx([.096, .996, 1.901])
    for mesh in (gen.simple, gen.standard):
        assert_closed_and_outwards(mesh)
        lo, hi = bounds(mesh)
        assert lo == pytest.approx((-.0381, -.315, -.511))
        assert hi == pytest.approx((2.032, .315, .38))
        wheels = {(round(x, 5), y > 0) for x, y, z in mesh.vertices if abs(z + .511) < 1e-7}
        assert wheels == {(.25, False), (.25, True), (1.66, False), (1.66, True)}
    for station in (.096, .996, 1.901):
        rail = [z for x, y, z in gen.standard.vertices if abs(x - station) < 1e-7 and .22 < abs(y) < .25 and z < -.3]
        assert (min(rail), max(rail)) == pytest.approx((-.3659, -.3219))
    props = build_props(p, gen, "test")
    assert props["bsd_height_mm"] == pytest.approx(891)
    assert {"fork_crown_offset", "castor_trail", "lower_tie_drop", "far_frame_inset",
            "rolling_height"} <= set(json.loads(props["bsd_estimated"]))


@pytest.mark.parametrize(("name", "value", "message"), [
    ("fork_crown_offset", 14, "fork_crown_offset"),
    ("tongue_root", 9, "tongue_root"),
    ("tongue_nose_radius", 38.100000001, "tongue_nose_radius"),
    ("fork_inner_floor", 31, "recess floor"),
    ("fork_slot", 24, "semicircular"),
    ("lower_tie_drop", 10, "lower_tie_drop"),
    ("far_frame_inset", 70, "frame_inset"),
    ("castor_bar_height", 54, "castor bars"),
])
def test_rolling_frame_requires_compatible_profiles(stacked, rolling_fork, name, value, message):
    s = rolling_fork.series
    part = replace(rolling_fork, series=replace(s, **{name: replace(s.frame_inset, value=value)}))
    assert any(message in e for e in _errors(stacked, part))


def test_rolling_frame_needs_clear_saddles_and_paired_swivels(stacked, rolling_fork):
    p = rolling_fork
    for values, message in [
        (dict(cross_positions=(520.,)), "diagonal_spans"),
        (dict(section_braces=(996.,)), "section_braces"),
        (dict(castors=p.castors[1:]), "castors"),
        (dict(castors=((290., -171., 90.), *p.castors[1:])), "trail towards"),
        (dict(castor_trail=None), "castor_trail"),
        (dict(rolling_height=replace(p.rolling_height, value=780)), "rolling_height"),
    ]:
        assert any(message in e for e in _errors(stacked, replace(p, **values)))


@pytest.fixture
def alternating_fork(stacked):
    from bsd_library.props import FORK_FRAME_SIZES, STACK_SIZES

    p = _part(stacked)
    remove = {k: None for k in STACK_SIZES if k not in FORK_FRAME_SIZES}
    s = replace(p.series, cross_tubes="alternating", **remove)
    return replace(p, series=s, section_braces=(), first_section_brace=None)


def test_horizontal_forks_without_stacking_hardware(stacked, alternating_fork, assert_closed_and_outwards):
    from xml.etree.ElementTree import fromstring

    from bsd_library.contact_sheet import render_contact_sheet

    p = alternating_fork
    assert not _errors(stacked, p)
    gen = generate(p)
    assert not size_errors(gen)
    for mesh in (gen.standard, gen.simple):
        assert_closed_and_outwards(mesh)
        lo, hi = bounds(mesh)
        assert lo == pytest.approx((-.028, -.15, -.15))
        assert hi == pytest.approx((2.028, .15, .15))
    assert [(c.name, c.turns) for c in gen.connections] == [("end_a", 1), ("end_b", 1)]
    assert len(gen.symbol) == 2 + 4 + 2 + 2 + len(p.cross_positions)
    assert gen.estimated == ("diagonal_spans", "cross_positions")
    for i, x in enumerate(p.cross_positions):
        z = [w for u, y, w in gen.standard.vertices if abs(u - x / 1000) < 1e-7 and abs(y) < .1]
        assert (min(z) + max(z)) / 2 == pytest.approx(.12 if i % 2 == 0 else -.12)
    sheet = render_contact_sheet(p.series, [p], {p.id: gen}, {})
    text = " ".join(" ".join(fromstring(sheet).itertext()).split())
    assert "two horizontal forks" in text and "Single ties alternate" in text
    assert "stacking blocks" not in text


def test_alternating_forks_keep_clear_of_the_posts(stacked, alternating_fork):
    p = alternating_fork
    for values, message in [
        (dict(section_braces=(800.,), first_section_brace="up"), "section_braces"),
        (dict(cross_positions=(120., 1000., 1450.)), "cross_positions"),
        (dict(diagonal_spans=((96., 530.), *p.diagonal_spans[1:])), "end posts"),
        (dict(series=replace(p.series, stack_width=p.series.cross_wall)), "stack_width"),
    ]:
        assert any(message in e for e in _errors(stacked, replace(p, **values)))


@pytest.fixture
def sockets(vertical_fork):
    s = vertical_fork.series

    def fit(value):
        return replace(s.frame_inset, value=value)

    series = replace(s, width=replace(s.width, value=580, published="580 mm"), lower_tie_od=None,
                     section_brace_od=None, cross_tubes="leg-sockets", leg_radius=fit(40),
                     leg_inset=fit(175), leg_plate=fit(7), leg_hole=fit(12), leg_hole_pitch=fit(270))
    return replace(vertical_fork, series=series, section_braces=(), first_section_brace=None,
                   cross_positions=(1000.,), frame_cutback=None,
                   leg_bore=fit(64), leg_front=fit(190), leg_rear=fit(194))


@pytest.mark.parametrize("pins", ["horizontal", "vertical"])
def test_leg_sockets_keep_the_top_rail_and_independent_bore_axes(stacked, sockets, pins, assert_closed_and_outwards):
    part = replace(sockets, series=replace(sockets.series, pin_layout=pins))
    assert not _errors(stacked, part)
    gen = generate(part)
    assert not size_errors(gen)
    assert [(c.name, c.pos[0], c.turns) for c in gen.connections] == [("tongue", 0., 1), ("fork", 2., 1)]
    props = build_props(part, gen, "0.1.0")
    assert {"leg_front", "leg_rear", "leg_bore", "leg_hole_pitch", "cross_positions"} <= set(
        json.loads(props["bsd_estimated"]))
    for mesh in (gen.standard, gen.simple):
        assert_closed_and_outwards(mesh)
        points = {tuple(round(v * 1000, 5) for v in point) for point in mesh.vertices}
        for x in (175, 1825):
            for y in (-190, 194):
                for z in (-260, 260):
                    assert (x + 32, y, z) in points and (x - 32, y, z) in points
                # The cross drill connects both sides of the eccentric through-bore.
                for side in (-1, 1):
                    for centre in (-135, 135):
                        assert ((x, y + side * 32, centre + 6) in points) == (mesh is gen.standard)
        assert (1030, 0, 230) in points
        assert (1030, 0, -230) not in points
        # At the fork pin plane the broad recess faces out or up, never both.
        assert ((2000, 284, 246.5) in points) == (pins == "horizontal")
        assert ((2000, 276.5, 254) in points) == (pins == "vertical")


@pytest.mark.parametrize("field,value", [
    ("leg_plate", 30), ("leg_hole_pitch", 12), ("leg_inset", 155), ("leg_radius", 66),
    ("leg_hole", 52), ("leg_rear", 199), ("leg_bore", 78), ("leg_front", 181),
])
def test_socket_seats_and_drills_must_fit(stacked, sockets, field, value):
    owner = sockets if field in ("leg_rear", "leg_front", "leg_bore") else sockets.series
    for q in (None, replace(getattr(owner, field), value=value)):
        part = replace(owner, **{field: q})
        if owner is sockets.series:
            part = replace(sockets, series=part)
        assert any(field in e for e in _errors(stacked, part))


def test_socket_frames_need_clear_braced_bays(stacked, sockets):
    for change in (dict(cross_positions=(310., 1000.)), dict(cross_positions=(950.,)),
                   dict(cross_positions=None), dict(first_diagonal=None), dict(section_braces=(510.,)),
                   dict(series=replace(sockets.series, pin_layout=None))):
        assert _errors(stacked, replace(sockets, **change))


@pytest.fixture
def video(sockets):
    s = sockets.series

    def fit(value):
        return replace(s.frame_inset, value=value)

    series = replace(s, cross_tubes="video-sockets", gusset_setback=None, gusset_plate=fit(28),
                     gusset_wall=fit(4), gusset_inner=fit(238), gusset_outer=fit(358),
                     tie_hole=fit(14), tie_pitch=fit(184), leg_height=fit(516),
                     capture_reach=fit(43), capture_clip=fit(14), capture_tab=fit(6))
    return replace(sockets, series=series, leg_rear=fit(190))


@pytest.mark.parametrize("pins", ["horizontal", "vertical"])
def test_video_frame_has_saddle_cut_gussets_and_an_open_bottom(stacked, video, pins, assert_closed_and_outwards):
    part = replace(video, series=replace(video.series, pin_layout=pins))
    assert not _errors(stacked, part)
    gen = generate(part)
    assert not size_errors(gen)
    assert [(c.name, c.turns) for c in gen.connections] == [("tongue", 1), ("fork", 1)]
    for mesh in (gen.standard, gen.simple):
        assert_closed_and_outwards(mesh)
        points = {tuple(round(v * 1000, 5) for v in point) for point in mesh.vertices}
        assert not any(abs(y) < 100 and z < 0 for x, y, z in points)
        for sign in (-1, 1):
            # Two drilled rims through the middle tie, no holes in the end ties.
            for z in (200, 260):
                assert (1000, sign * 99, z) in points
                assert (96, sign * 99, z) not in points
            for x in (96, 1904):
                for y in (119, 179):
                    assert ((x, sign * y, 200) in points) == (mesh is gen.standard)
            for z in (-258, 258):
                assert (143, 190 * sign, z) in points
                assert (1857, 190 * sign, z) in points


@pytest.mark.parametrize(("key", "value"), [
    ("leg_front", 188), ("leg_height", 550), ("capture_tab", 61), ("capture_clip", 3),
    ("tie_pitch", 39), ("tie_hole", 62), ("gusset_inner", 260), ("gusset_outer", 469),
    ("gusset_wall", 15), ("gusset_plate", 65),
])
def test_video_members_must_clear_their_neighbours(stacked, video, key, value):
    owner = video if key == "leg_front" else video.series
    changed = replace(owner, **{key: replace(getattr(owner, key), value=value)})
    assert _errors(stacked, changed if owner is video else replace(video, series=changed))


@pytest.fixture
def rounded_spigot(full_frames):
    s = full_frames.series

    def mm(value):
        return replace(s.fork_reach, value=value)

    s = replace(s, intermediate_post_od=mm(28), gusset_plate=None, gusset_width=None,
                gusset_setback=None, fork_slot=mm(22), fork_outer_radius=mm(15),
                fork_root_radius=mm(11), fork_root=mm(26), fork_outer_floor=mm(25.5),
                tongue_reach=mm(35), tongue_root=mm(20), tongue_root_radius=mm(9.5),
                tongue_nose_radius=mm(15))
    return replace(full_frames, series=s, cross_positions=(1000.,), omit_gussets=True, frame_cutback=None,
                   notes="Two panels on either side of the centre frame. No end gussets.")


def test_rounded_spigot_has_two_panels_per_bay(stacked, rounded_spigot, assert_closed_and_outwards):
    part = rounded_spigot
    assert _errors(stacked, part) == []
    gen = generate(part)
    assert not size_errors(gen)
    for mesh in (gen.standard, gen.simple):
        assert_closed_and_outwards(mesh)
        lo, hi = bounds(mesh)
        assert lo[0] == pytest.approx(-.035)
        assert hi[0] == pytest.approx(2.028)
        tip = [abs(y) for x, y, _ in mesh.vertices if x == lo[0]]
        assert tip and all(v == pytest.approx(.12) for v in tip)
        cheeks = {round(abs(y), 6) for x, y, _ in mesh.vertices if x == hi[0]}
        assert cheeks == {.1035, .1365}
    assert gen.symbol.count(((1., -.12), (1., .12))) == 1
    assert min(x for line in gen.symbol for x, y in line) == pytest.approx(-.035)
    estimates = json.loads(build_props(part, gen, "test")["bsd_estimated"])
    assert {"tongue_reach", "fork_outer_radius"} <= set(estimates)


def test_rounded_spigots_reject_interference(stacked, rounded_spigot):
    p = rounded_spigot
    for key, value in (("tongue_reach", 40), ("fork_outer_radius", 11), ("fork_outer_floor", 29),
                       ("tongue_root", 16), ("fork_root_radius", 10), ("tongue_nose_radius", 6)):
        series = replace(p.series, **{key: replace(p.series.fork_reach, value=value)})
        assert _errors(stacked, replace(p, series=series)), key
    for changes in (dict(cross_positions=(550., 1000., 1450.)), dict(omit_gussets=False),
                    dict(cross_positions=(925.,)), dict(diagonal_spans=((155, 625), *p.diagonal_spans[1:]))):
        assert _errors(stacked, replace(p, **changes)), changes


@pytest.mark.parametrize(("places", "named"), [((1000.,), True), ((), False)])
def test_a_straight_without_inner_frames_names_no_places_or_posts(stacked, full_frames, places, named):
    s = full_frames.series
    series = replace(s, intermediate_post_od=replace(s.cross_od, value=26))
    part = replace(full_frames, series=series, frame_cutback=None, section_braces=(), cross_positions=places,
                   diagonal_spans=((155, 1845),) if not places else ((155, 970), (1030, 1845)))
    gen = generate(part)
    assert ("cross_positions" in gen.estimated) is named
    estimates = json.loads(build_props(part, gen, "test")["bsd_estimated"])
    assert ("cross_positions" in estimates, "intermediate_post_od" in estimates) == (named, named)
