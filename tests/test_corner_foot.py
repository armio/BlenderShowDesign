"""Corner feet on a fictional rectangular truss with a diagonal plate."""

import math
from dataclasses import replace
from itertools import product

import pytest

from bsd_library.geometry import generate, size_errors
from bsd_library.geometry.corner_foot import corner_foot
from bsd_library.validate import validate


@pytest.fixture
def seat(fixture_catalog):
    base = next(s for s in fixture_catalog.series if s.id == "test.boxb")
    sizes = dict(width=410, height=390, chord_od=60, stack_width=58, stack_depth=51,
                 stack_plate=7, stack_lip=2, stack_foot=17, stack_offset=55,
                 stack_countersink=20, stack_sink_depth=5.2, stack_hole=11,
                 stack_counterbore=31, stack_counterbore_depth=42)
    return replace(base, **{k: replace(base.width, value=v) for k, v in sizes.items()})


@pytest.mark.parametrize("simple", [False, True])
def test_one_outward_shell_in_each_corner(seat, simple, assert_closed_and_outwards):
    start = .114
    reference = None
    for direction, sy in product((-1, 1), repeat=2):
        mesh = corner_foot(seat, start, direction, sy, simple)
        assert_closed_and_outwards(mesh)
        assert len(set(mesh.vertices)) == len(mesh.vertices)
        edges = sum(map(len, mesh.faces)) // 2
        assert len(mesh.vertices) - edges + len(mesh.faces) == (2 if simple else 0)
        local = {(round(direction * (x - start), 10), round(.175 - sy * y, 10), z)
                 for x, y, z in mesh.vertices}
        if reference is None:
            reference = local
        assert local == reference
        assert min(min(u, v) for u, v, z in local) == pytest.approx(-.002)
        assert max(max(u, v) for u, v, z in local) == pytest.approx(.112 + .058 / math.sqrt(2))
        assert min(z for u, v, z in local) == pytest.approx(-.246)
        assert max(z for u, v, z in local) == pytest.approx(-.181)


def test_plate_ledge_curved_seats_and_short_flat(seat):
    mesh = corner_foot(seat, .114, 1, -1, False)
    near, far = .110 - .058 / math.sqrt(2), .110 + .058 / math.sqrt(2)
    local = [(x - .114, y + .175, z) for x, y, z in mesh.vertices]
    profile = [(u, v, z) for u, v, z in local if min(abs(u + v - t) for t in (near, far)) < 1e-10]
    for t in (near, far):
        for level, edge in ((-.181, math.sqrt(.030**2 - .016**2)),
                            (-.188, math.sqrt(.030**2 - .016**2)),
                            (-.188, math.sqrt(.030**2 - .023**2)),
                            (-.246, .030)):
            for u, v in ((edge, t - edge), (t - edge, edge)):
                assert any(p == pytest.approx((u, v, level)) for p in profile)
    for centre, low, high in ((-.165, -.196, -.188), (-.229, -.229, -.198)):
        saddle = [(min(u, v), z) for u, v, z in profile if low <= z <= high and min(u, v) <= .021]
        assert len(saddle) >= 24
        for offset, z in saddle:
            assert math.hypot(offset, z - centre) == pytest.approx(.030)


def test_top_countersink_and_lower_counterbore_are_coaxial(seat):
    mesh = corner_foot(seat, .114, 1, -1, False)
    rings = [(-.181, .010), (-.1862, .0055), (-.204, .0055), (-.204, .0155), (-.246, .0155)]
    for level, radius in rings:
        points = [(x, y) for x, y, z in mesh.vertices if math.isclose(z, level)
                  and math.isclose(math.hypot(x - .169, y + .12), radius)]
        assert len(points) == 64
    for face in mesh.faces:
        points = [mesh.vertices[i] for i in face]
        if all(math.isclose(z, -.188) for _, _, z in points):
            # Only the exposed ledges at the ends of the plate lie on the seam.
            assert all(min(x - .114, y + .175) < .026 for x, y, _ in points)
        if all(math.isclose(z, -.181) or math.isclose(z, -.246) for _, _, z in points):
            a, b, c = points
            area2 = (b[0] - a[0]) * (c[1] - a[1]) - (b[1] - a[1]) * (c[0] - a[0])
            assert area2 > 0 if math.isclose(a[2], -.181) else area2 < 0


@pytest.mark.parametrize("simple", [False, True])
def test_foot_with_plate_at_axis_level_and_through_bore(seat, simple, assert_closed_and_outwards):
    series = replace(seat, stack_lip=None, stack_foot=None, stack_counterbore=None,
                     stack_counterbore_depth=None, stack_depth=replace(seat.stack_depth, value=35),
                     stack_saddle_drop=replace(seat.stack_depth, value=8),
                     stack_block_hole=replace(seat.stack_hole, value=12))
    mesh = corner_foot(series, .114, 1, -1, simple)
    assert_closed_and_outwards(mesh)
    assert len(set(mesh.vertices)) == len(mesh.vertices)
    assert len(mesh.vertices) - sum(map(len, mesh.faces)) // 2 + len(mesh.faces) == (2 if simple else 0)
    # The plate sits above the axes. The lower arcs stop on the base
    # before reaching the centre of the chord of the stacked truss.
    local = [(x - .114, y + .175, z + .165) for x, y, z in mesh.vertices]
    span = .110 + .058 / math.sqrt(2)
    for level, cut in ((.007, .030), (0, .030), (-.030, 0), (-.043, 0),
                       (-.065, math.sqrt(.030**2 - .008**2))):
        for a, b in ((cut, span - cut), (span - cut, cut)):
            assert any(q == pytest.approx((a, b, level)) for q in local)
    for level, radius in ((.007, .010), (.0018, .0055), (0, .0055), (0, .006), (-.065, .006)):
        rim = [1 for u, v, z in local if abs(z - level) < 1e-10 and
               math.isclose(math.hypot(u - .055, v - .055), radius)]
        assert len(rim) == (0 if simple else 64)
    for u, v, z in local:
        if min(u, v) < .030 - 1e-10:
            centre = 0 if z > -.035 else -.073
            assert math.hypot(min(u, v), z - centre) == pytest.approx(.030)


@pytest.fixture
def bolted(mutate, tmp_path):
    sizes = dict(end_plate=10, end_plate_bar=85, bolt_centres=170, bolt_hole=16,
                 end_plate_inset=18, end_plate_height=264, end_plate_chamfer=58, end_plate_return=25,
                 end_frame_depth=50, end_frame_width=25, end_frame_wall=3, end_frame_cut=11,
                 cross_od=50, cross_wall=3, brace_wall=3, stack_width=48, stack_depth=44, stack_plate=6,
                 stack_lip=2, stack_foot=16, stack_offset=47, stack_countersink=20,
                 stack_sink_depth=5, stack_hole=10, stack_counterbore=28, stack_counterbore_depth=37)
    dimensions = "\n".join(f'{k} = {{ mm = {v}, estimated = true, basis = "from ds p1" }}'
                           for k, v in sizes.items())
    path = "truss/test/boxb.toml"
    return mutate(tmp_path, (path, "rev = 1", "rev = 2"),
                  (path, 'diagonal_faces = "all"', '''diagonal_faces = "sides"
end_plate_bars = "sides"
end_frame_alignment = "outside"'''),
                  (path, 'not_published = ["brace_panels"]', dimensions),
                  (path, 'status = "approved"', '''status = "draft"
status_reason = "check stations"
notes = "Read stations from ds p1."
brace_panels = 4
first_diagonal = "up"
frame_cutback = { mm = 14, estimated = true, basis = "from ds p1" }
diagonal_spans = [[155, 405], [600, 850], [1150, 1400], [1595, 1845]]
cross_positions = [1000]'''))


def test_bolted_frame_and_four_flat_lipped_feet(bolted, assert_closed_and_outwards):
    part = next(p for p in bolted.products if p.id == "test.boxb.2000")
    assert [e.message for e in validate(bolted) if e.level == "error"] == []
    gen = generate(part)
    assert not size_errors(gen)
    assert gen.expected_lo == pytest.approx((0., -.15, -.194))
    assert all(c.turns == 1 for c in gen.connections)
    clip = .125 - (.094 + .048 / math.sqrt(2) - .025)
    for mesh in (gen.standard, gen.simple):
        assert_closed_and_outwards(mesh)
        pts = {tuple(round(a, 8) for a in p) for p in mesh.vertices}
        for x, sign in ((0, 1), (2, -1)):
            for sy in (-1, 1):
                for z in (-.15, -.153):
                    assert (round(x + sign * .033, 8), round(sy * clip, 8), z) in pts
                assert (round(x + sign * .060, 8), round(sy * clip, 8), -.138) in pts
                assert ((round(x + sign * .092, 8), sy * .078, -.138) in pts) == (mesh is gen.standard)
    # 45 degree side tubes have elliptical open ends at the chord tangents.
    for x, z in ((.18, -.10), (.38, .10), (.625, .10), (.825, -.10)):
        rim = [(u, v) for u, v, w in gen.standard.vertices if abs(w - z) < 1e-9 and
               abs(u - x) < .02 and abs(v - .125) < .013]
        radii = {round(math.hypot((u - x) / math.sqrt(2), v - .125), 7) for u, v in rim}
        assert radii == {.0125, .0095}
    assert any((.060, clip) == pytest.approx(p) for line in gen.symbol for p in line)


@pytest.mark.parametrize("field", ["stack_counterbore", "end_frame_cut", "cross_wall", "brace_wall"])
def test_bolted_stacking_requires_the_full_hardware(bolted, field):
    series = tuple(replace(s, **{field: None}) if s.id == "test.boxb" else s for s in bolted.series)
    assert any(field in e.message for e in validate(replace(bolted, series=series)))


def test_bolted_stacking_feet_on_sloped_frames_need_frame_cutback(bolted):
    parts = tuple(replace(p, frame_cutback=None) for p in bolted.products)
    assert "the bolted frame needs frame_cutback" in [e.message for e in validate(replace(bolted, products=parts))]


def test_bolted_ties_clear_the_lips(bolted):
    parts = tuple(replace(p, cross_positions=(173,)) if p.id == "test.boxb.2000" else p for p in bolted.products)
    assert any("cross_positions" in e.message for e in validate(replace(bolted, products=parts)))


@pytest.mark.parametrize("left, right, clear", [(386, 636, False), (391, 641, True)])
def test_bolted_diagonals_clear_one_another_at_the_flat_ends(bolted, left, right, clear):
    # For each 45-degree tube, subtract 25 mm from the centre-line run
    # at each end and add back a projected radius of 12.5 * sqrt(2) mm.
    def resized(p):
        return replace(p, diagonal_spans=(p.diagonal_spans[0], (left, right), *p.diagonal_spans[2:]))

    parts = tuple(resized(p) if p.id == "test.boxb.2000" else p for p in bolted.products)
    errors = [e.message for e in validate(replace(bolted, products=parts)) if e.level == "error"]
    if clear:
        assert errors == []
    else:
        assert any("diagonal_spans" in e for e in errors)


def test_bolted_sloped_members_observe_the_flat_shoulder(bolted):
    from bsd_library.geometry.inset import inset_ends

    part = next(p for p in bolted.products if p.id == "test.boxb.2000")
    part = replace(part, frame_cutback=replace(part.frame_cutback, value=18.))
    first = next(inset_ends(part, 2., .125, .125))
    outer = [abs(y) for x, y, z in first.vertices if abs(abs(z) - .150) < 1e-9]
    assert max(outer) == pytest.approx(.125 - .018)


@pytest.fixture
def alternating_feet(bolted):
    def corners(s):
        return replace(s, end_plate_bars="clipped-corners", cross_tubes="alternating", end_plate_height=None,
                       end_plate_chamfer=None, end_plate_bar=replace(s.end_plate_bar, value=50))

    series = tuple(corners(s) if s.id == "test.boxb" else s for s in bolted.series)
    box = next(s for s in series if s.id == "test.boxb")
    parts = tuple(replace(p, series=box, diagonal_spans=(), cross_positions=None,
                          panel_nodes=(60, 530, 1000, 1470, 1940), panel_run=250,
                          corner_plate_offset=replace(box.end_plate, value=28))
                  if p.id == "test.boxb.2000" else p for p in bolted.products)
    return replace(bolted, series=series, products=parts)


@pytest.mark.parametrize("flat", [False, True])
def test_alternating_feet_use_measured_panels(alternating_feet, flat, assert_closed_and_outwards):
    cat = alternating_feet
    assert [e.message for e in validate(cat) if e.level == "error"] == []
    part = next(p for p in cat.products if p.id == "test.boxb.2000")
    if flat:
        part = replace(part, diagonal_cut="flat")
    gen = generate(part)
    assert not size_errors(gen)
    assert all(c.turns == 1 for c in gen.connections)
    for mesh in (gen.standard, gen.simple):
        assert_closed_and_outwards(mesh)
    # Only the middle tie sits on the foot side.
    for station, sign in ((.53, 1), (1., -1), (1.47, 1)):
        assert {1 if z > 0 else -1 for x, y, z in gen.standard.vertices
                if abs(x - station) < .026 and abs(y) < .1111} == {sign}
    # First axis rises from x = 170. A flat web has a hollow elliptical
    # opening at z = -100. A saddle wraps farther around the chord.
    rim = [(x, y, z) for x, y, z in gen.standard.vertices
           if abs(x - .195) < .021 and abs(y - .125) < .013 and -.11 < z < -.09]
    assert rim and (min(z for x, y, z in rim) < -.1001) != flat
    if flat:
        assert {round(math.hypot((x - .195) / math.sqrt(2), y - .125), 7)
                for x, y, z in rim} == {.0125, .0095}


@pytest.mark.parametrize("fields,error", [
    (dict(panel_run=None), "panel_run"),
    (dict(panel_nodes=(60, 100, 175, 1470, 1940)), "feet"),
    (dict(panel_nodes=(60, 530, 620, 690, 1940)), "diagonals"),
    (dict(diagonal_cut="blunt"), "diagonal_cut"),
    (dict(cross_positions=(500,)), "cross_positions"),
])
def test_alternating_feet_reject_invalid_layout(alternating_feet, fields, error):
    cat = alternating_feet
    parts = tuple(replace(p, **fields) if p.id == "test.boxb.2000" else p for p in cat.products)
    assert any(error in e.message for e in validate(replace(cat, products=parts)) if e.level == "error")


def test_shifted_hole_keeps_the_lower_recess_clear_of_the_frame(bolted):
    def errors(shift):
        series = tuple(replace(s, stack_hole_shift=replace(s.stack_offset, value=shift))
                       if s.id == "test.boxb" else s for s in bolted.series)
        return [e.message for e in validate(replace(bolted, series=series)) if e.level == "error"]

    assert errors(7) == []
    assert any("stack_hole_shift" in error for error in errors(8))
