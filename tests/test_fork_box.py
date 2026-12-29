"""A fictional straight with unequal end profiles and independent plan spans."""

from dataclasses import replace

import pytest

from bsd_library.geometry import generate, size_errors
from bsd_library.geometry.mesh import bounds
from bsd_library.props import build_props
from bsd_library.validate import validate


@pytest.fixture
def fork_catalog(mutate, tmp_path):
    sizes = dict(fork_slot=21.875, tongue_thickness=19.875, fork_reach=31.25, fork_nose_radius=15,
                 fork_root=32.5, fork_root_radius=7.5, fork_pin=19.8125, fork_spotface=35, fork_fillet=1.875,
                 fork_outer_floor=21.875, fork_inner_floor=26.0625, fork_shank=50, plan_brace_od=28,
                 frame_inset=80, cross_od=30)
    dimensions = "\n".join(f'{k} = {{ mm = {v}, estimated = true, basis = "measured on ds p1" }}'
                           for k, v in sizes.items())
    path = "truss/test/boxb.toml"
    return mutate(tmp_path,
                  (path, "rev = 1", "rev = 2"),
                  (path, '50.0, published = "50 mm"', '60.0, published = "60 mm"'),
                  (path, 'diagonal_faces = "all"', 'diagonal_faces = "sides"'),
                  (path, 'not_published = ["brace_panels"]', dimensions),
                  (path, 'status = "approved"', '''status = "draft"
status_reason = "needs measurement check"
notes = "Centre lines from ds p1."
brace_panels = 4
first_diagonal = "down"
diagonal_spans = [[110, 510], [540, 980], [1020, 1460], [1490, 1890]]
plan_spans = [[100, 965], [1035, 1900]]
cross_positions = [1000]'''))


def _part(cat):
    return next(p for p in cat.products if p.id == "test.boxb.2000")


def _with_part(cat, part):
    return replace(cat, series=tuple(part.series if s.id == part.series.id else s for s in cat.series),
                   products=tuple(part if p.id == part.id else p for p in cat.products))


def test_pin_planes_differ_from_mesh_and_plan_extents(fork_catalog, assert_closed_and_outwards):
    assert not [e for e in validate(fork_catalog) if e.level == "error"]
    part = _part(fork_catalog)
    gen = generate(part)
    assert not size_errors(gen)
    for mesh in (gen.standard, gen.simple):
        assert_closed_and_outwards(mesh)
        lo, hi = bounds(mesh)
        assert lo == pytest.approx((-.03125, -.15, -.15))
        assert hi == pytest.approx((2.03125, .15, .15))
    assert len(gen.simple.faces) < len(gen.standard.faces)
    xs = [x for line in gen.symbol for x, _ in line]
    assert (min(xs), max(xs)) == pytest.approx((-.03125, 2.03125))
    a, b = gen.connections
    assert (a.name, b.name) == ("fork", "tongue")
    assert (a.pos, b.pos) == ((0, 0, 0), (2, 0, 0))
    assert (a.dir, b.dir) == ((-1, 0, 0), (1, 0, 0))
    assert a.turns == b.turns == 2
    assert build_props(part, gen, "test")["bsd_length_mm"] == 2062.5
    assert {"plan_spans", "diagonal_spans", "cross_positions"} <= set(gen.estimated)


def test_plan_spans_are_parallel_and_independent_of_side_spacing(fork_catalog):
    part = _part(fork_catalog)
    gen = generate(part)
    for start, end in part.plan_spans:
        assert ((start / 1000, -.12), (end / 1000, .12)) in gen.symbol
    assert ((1, -.12), (1, .12)) in gen.symbol
    other = generate(replace(part, diagonal_spans=((140, 490), *part.diagonal_spans[1:])))
    assert other.symbol == gen.symbol
    assert other.standard != gen.standard


@pytest.mark.parametrize("name,value", [
    ("fork_slot", None), ("tongue_thickness", 23), ("fork_nose_radius", 20),
    ("fork_reach", 36), ("fork_root_radius", 12), ("fork_shank", 38),
    ("fork_outer_floor", 9), ("fork_inner_floor", 29), ("fork_fillet", 8),
    ("fork_pin", 33), ("plan_brace_od", 70), ("cross_od", None), ("frame_inset", 52),
])
def test_fork_requires_complete_sizes_and_clearances(fork_catalog, name, value):
    part = _part(fork_catalog)
    original = getattr(part.series, name)
    s = replace(part.series, **{name: None if value is None else replace(original, value=value)})
    cat = _with_part(fork_catalog, replace(part, series=s))
    assert any(e.level == "error" and name in e.message for e in validate(cat))


@pytest.mark.parametrize("name,value", [
    ("plan_spans", ()), ("plan_spans", ((60, 950), (1050, 1900))),
    ("plan_spans", ((100, 960), (1050, 920))), ("cross_positions", ()),
    ("cross_positions", (1100,)), ("diagonal_spans", ()), ("first_diagonal", None),
])
def test_fork_requires_a_span_in_each_bay(fork_catalog, name, value):
    part = replace(_part(fork_catalog), **{name: value})
    cat = _with_part(fork_catalog, part)
    assert any(e.level == "error" and name in e.message for e in validate(cat))


def test_side_offsets_move_the_web_on_both_sides_without_moving_the_chords(fork_catalog, assert_closed_and_outwards):
    part = _part(fork_catalog)
    changed = replace(part, side_offsets=((0, -2.5), (0, 0), (0, 0), (-2.5, 0)))
    gen = generate(changed)
    assert gen.standard != generate(part).standard
    assert gen.simple == generate(part).simple
    assert_closed_and_outwards(gen.standard)
    assert "side_offsets" in gen.estimated
    assert not [e for e in validate(_with_part(fork_catalog, changed)) if e.level == "error"]


@pytest.mark.parametrize("offsets", [((0, 0),), ((18, 0),) * 4, ((0, float("nan")),) * 4])
def test_offsets_need_one_pair_per_side_span_and_must_leave_a_saddle(fork_catalog, offsets):
    part = replace(_part(fork_catalog), side_offsets=offsets)
    errors = [e.message for e in validate(_with_part(fork_catalog, part)) if e.level == "error"]
    assert any("side_offsets" in m for m in errors)
