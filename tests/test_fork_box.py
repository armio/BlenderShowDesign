"""A fictional straight with unequal end profiles and independent plan spans."""

import math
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


@pytest.mark.parametrize("direction", ["up", "down"])
def test_open_crossings_share_one_zigzag_on_all_faces(fork_catalog, assert_closed_and_outwards, direction):
    p = _part(fork_catalog)
    series = replace(p.series, cross_tubes="crossed-ends", diagonal_faces="all", plan_brace_od=None)
    spans = ((60, 530), (530, 1000), (1000, 1470), (1470, 1940))
    p = replace(p, series=series, first_diagonal=direction, diagonal_spans=spans,
                plan_spans=(), cross_positions=None)
    g = generate(p)
    assert not size_errors(g)
    assert_closed_and_outwards(g.standard)
    assert g.simple == generate(_part(fork_catalog)).simple
    assert [end.turns for end in g.connections] == [2, 2]
    assert set(g.estimated) >= {"frame_layout", "diagonal_spans"}
    assert not {"cross_positions", "plan_spans"}.intersection(g.estimated)
    y = -.12 if direction == "up" else .12
    for (a, b), line in zip(spans, g.symbol[2:], strict=True):
        assert line == ((a / 1000, y), (b / 1000, -y))
        y = -y
    # Each transverse plane has an X, with no perimeter tube halfway along a face.
    assert "internal_frames" not in g.estimated
    middle = generate(replace(p, internal_frames=(1000,)))
    assert_closed_and_outwards(middle.standard)
    assert middle.simple == g.simple and middle.symbol == g.symbol
    assert "internal_frames" in middle.estimated
    assert not any(abs(x - 1) < .015 and abs(y) < .02 and abs(z) < .02 for x, y, z in g.standard.vertices)
    for x in (.08, 1., 1.92):
        points = [(y, z) for u, y, z in middle.standard.vertices if abs(u - x) <= .015001]
        assert any(abs(y) < .02 and abs(z) < .02 for y, z in points)
        assert not any(min(abs(y), abs(z)) < .02 and .09 < max(abs(y), abs(z)) for y, z in points)


def test_web_copes_to_the_crossing_along_the_full_edge(assert_closed_and_outwards):
    from bsd_library.geometry.fork_box import _crossed_web

    web = _crossed_web((.055, -.16, -.16), (.36, -.16, .16), .026, .025, (.075, 1.925), .013)
    assert_closed_and_outwards(web)
    # An edge can pass through the crossing even if both its vertices clear it.
    rim = web.vertices[:len(web.vertices) // 2 - 1]
    edges = zip(rim, rim[1:] + rim[:1])
    gaps = []
    for a, b in edges:
        for t in (0, .25, .5, .75):
            x, y, z = (u + t * (v - u) for u, v in zip(a, b))
            gaps.append(math.hypot(x - .075, (y - z) / math.sqrt(2)) - .013)
    assert 0 <= min(gaps) < .00001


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


def _one_cross(part, spans):
    series = replace(part.series, cross_tubes="crossed-ends", diagonal_faces="all", plan_brace_od=None)
    return replace(part, series=series, brace_panels=2, first_diagonal="crossed", diagonal_spans=spans,
                   plan_spans=(), cross_positions=None)


@pytest.mark.parametrize("offset", [0, 0.2, -0.2])
def test_coplanar_crossings_keep_their_measured_tilt(fork_catalog, assert_closed_and_outwards, offset):
    spans = ((880 + offset, 1120 - offset), (880 - offset, 1120 + offset))
    p = _one_cross(_part(fork_catalog), spans)
    assert not [e for e in validate(_with_part(fork_catalog, p)) if e.level == "error"]
    g = generate(p)
    assert_closed_and_outwards(g.standard)
    assert not size_errors(g)
    for (start, end), line, y in zip(spans, g.symbol[2:], (-.12, .12), strict=True):
        assert line == ((start / 1000, y), (end / 1000, -y))
    # Each X shares just two vertices on the normal through its centre.
    for side in (-.12, .12):
        for i, j in ((1, 2), (2, 1)):
            tips = sorted(v[i] for v in g.standard.vertices
                          if abs(v[0] - 1) < 1e-10 and abs(v[j]) < 1e-10 and v[i] * side > 0)
            assert tips == pytest.approx([side - .0125, side + .0125])


@pytest.mark.parametrize("spans,internal,reason", [
    (((880, 1120),), (), "two diagonal_spans"),
    (((880, 1120), (880, 1120)), (1000,), "no internal_frames"),
    (((880, 1120), (880, 1121)), (), "centred"),
    (((990, 1010), (880, 1120)), (), "mitre"),
])
def test_invalid_crossed_face_layouts(fork_catalog, spans, internal, reason):
    p = replace(_one_cross(_part(fork_catalog), spans), internal_frames=internal)
    assert any(reason in e.message for e in validate(_with_part(fork_catalog, p)))


@pytest.mark.parametrize(("places", "named"), [((1000,), True), ((), False)])
def test_places_of_ties_are_named_only_where_there_are_ties(fork_catalog, places, named):
    part = replace(_part(fork_catalog), cross_positions=places)
    assert ("cross_positions" in generate(part).estimated) is named
