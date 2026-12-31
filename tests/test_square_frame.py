"""A fictional square chord frame with dissimilar rows of holes in its three bays."""

import json
from dataclasses import replace

import pytest

from bsd_library.geometry import generate, size_errors
from bsd_library.geometry.mesh import bounds
from bsd_library.props import build_props
from bsd_library.validate import validate


def _sizes(**values):
    return "\n".join(f'{k} = {{ mm = {v}, estimated = true, basis = "measured on ds p1" }}'
                      for k, v in values.items())


@pytest.fixture
def square(mutate, tmp_path):
    path = "truss/test/boxb.toml"
    sizes = _sizes(
        fork_slot=20, tongue_thickness=18, fork_reach=28, fork_root=36, fork_root_radius=10,
        fork_od=59, fork_pin=20, fork_spotface=33, fork_outer_floor=24, fork_shank=54,
        tongue_root=32, tongue_root_radius=14, frame_inset=96, cross_od=60, cross_wall=4,
        gusset_width=52, gusset_plate=28, gusset_wall=4, gusset_run=130, chord_corner=7,
        brace_wall=3, leg_inset=175, leg_radius=40, leg_plate=9, leg_height=396,
        leg_hole=11, leg_hole_pitch=210, capture_reach=43, capture_clip=12, capture_tab=7,
        bumper_width=44, bumper_height=385, bumper_depth=8, bumper_bevel=6,
        bumper_neck=26, bumper_notch=19, bumper_outer=170, bumper_inner=73, bumper_hole=5,
        bumper_recess=13, rail_hole=15, rail_pitch=50, tie_hole=16, tie_offset=98, tie_shift=2,
        post_hole=5, post_offset=124, end_hole=18, end_offset=47)
    cat = mutate(tmp_path,
                 (path, 'width  = { mm = 300.0, published = "300 mm"', 'width = { mm = 560, published = "560 mm"'),
                 (path, 'height = { mm = 300.0, published = "300 mm"', 'height = { mm = 400, published = "400 mm"'),
                 (path, '50.0, published = "50 mm"', '60.0, published = "60 mm"'),
                 (path, 'chord_wall = { mm = 3.0', 'chord_wall = { mm = 5'),
                 (path, 'diagonal_faces = "all"', 'diagonal_faces = "sides"'),
                 (path, 'not_published = ["brace_panels"]',
                  'cross_tubes = "square-sockets"\npin_layout = "horizontal"\n' + sizes),
                 (path, "rev = 1", "rev = 2"),
                 (path, 'status = "approved"', _sizes(leg_bore=64, leg_front=171, leg_rear=171) + '''
status = "draft"
status_reason = "Check the top holes."
notes = "Measured stations, hole groups and webs from ds p1."
brace_panels = 4
first_diagonal = "down"
diagonal_spans = [[150, 600], [700, 961], [1039, 1300], [1400, 1850]]
cross_positions = [650, 1350]
rail_starts = [193, 745, 1428]
rail_counts = [7, 11, 8]'''))
    part = next(p for p in cat.products if p.id == "test.boxb.2000")
    return cat, part


def _errors(cat, part):
    changed = replace(cat, series=tuple(part.series if s.id == part.series.id else s for s in cat.series),
                      products=tuple(part if p.id == part.id else p for p in cat.products))
    return [e.message for e in validate(changed) if e.level == "error"]


def test_open_base_bumpers_and_grouped_holes(square, assert_closed_and_outwards):
    cat, part = square
    assert not _errors(cat, part)
    gen = generate(part)
    assert not size_errors(gen)
    assert [(c.name, c.pos[0], c.turns) for c in gen.connections] == [("tongue", 0., 1), ("fork", 2., 1)]
    estimates = json.loads(build_props(part, gen, "0.1.0")["bsd_estimated"])
    assert {"chord_corner", "bumper_bevel", "rail_starts", "rail_counts", "diagonal_spans"} <= set(estimates)
    for mesh in (gen.standard, gen.simple):
        assert_closed_and_outwards(mesh)
        lo, hi = bounds(mesh)
        assert lo == pytest.approx((-.028, -.288, -.2))
        assert hi == pytest.approx((2.028, .288, .2))
        points = {tuple(round(v * 1000, 5) for v in point) for point in mesh.vertices}
        # Both walls are drilled. A distinct CAD station starts each run.
        for start, count in zip(part.rail_starts, part.rail_counts, strict=True):
            for i in range(count):
                for z in (140, 144, 196, 200):
                    assert (start + i * 50, 7.5, z) in points
        assert not any(abs(y) < 120 and z < 0 for x, y, z in points)
        for y in (-171, 171):
            for z in (-198, 198):
                assert (175 - 32, y, z) in points and (1825 + 32, y, z) in points
        # Only the intermediate ties have their drill pattern displaced.
        for x, shift in ((96, 0), (650, -2), (1350, -2), (1904, 0)):
            assert (x, 98 + shift + 8, 200) in points


def test_hole_groups_must_fit_their_own_bays(square):
    cat, p = square
    for change in (dict(rail_starts=()), dict(rail_counts=(7, 8)), dict(rail_counts=(7, 0, 8)),
                   dict(rail_starts=(193, 651, 1428)), dict(rail_counts=(7, 11, 11))):
        assert any("rail_" in e for e in _errors(cat, replace(p, **change)))


@pytest.mark.parametrize(("key", "value"), [
    ("leg_front", 166), ("leg_height", 411), ("capture_tab", 61), ("fork_od", 40),
    ("bumper_bevel", 15), ("bumper_outer", 163), ("bumper_hole", 3), ("rail_pitch", 73),
    ("tie_shift", 130), ("chord_corner", 29), ("gusset_run", 50), ("post_offset", 139),
])
def test_seats_holes_and_corners_have_to_fit(square, key, value):
    cat, p = square
    owner = p if key == "leg_front" else p.series
    changed = replace(owner, **{key: replace(getattr(owner, key), value=value)})
    assert _errors(cat, changed if owner is p else replace(p, series=changed))
