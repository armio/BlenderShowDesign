"""A fictional square box with complementary forks on opposite corners."""

import json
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
