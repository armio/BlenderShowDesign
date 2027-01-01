"""Rectangular sections with round frames and four diagonal corner plates."""

from dataclasses import replace

import pytest

from bsd_library.validate import validate


def _messages(catalog, width, height, *, section=1320, start=95, layout="alternating-frames", **changes):
    p = next(p for p in catalog.products if p.id == "test.boxb.2000")

    def estimate(mm):
        return replace(p.series.chord_wall, value=mm)

    def published(mm):
        return replace(p.series.width, value=mm, published=f"{mm} mm")

    # The hole axis lies 40 mm inboard of each chord axis on both faces.
    sizes = dict(end_plate=10, end_plate_bar=55, end_plate_return=25, cross_od=50, cross_wall=3,
                 brace_wall=2, bolt_hole=16, bolt_centres=width - 130, bolt_centres_vertical=height - 130)
    sizes.update(changes)
    series = replace(p.series, width=published(width), height=published(height), not_published=(),
                     diagonal_faces="sides", end_plate_bars="clipped-corners", cross_tubes=layout,
                     **{name: estimate(mm) for name, mm in sizes.items() if mm is not None})
    p = replace(p, series=series, status="draft", status_reason="Check the spacing.",
                corner_plate_offset=estimate(28), frame_cutback=estimate(15), brace_panels=4,
                diagonal_spans=((start, start + 400), (540, 940), (1060, 1460), (1505, 1905)),
                first_diagonal="up", section_braces=(section,), first_section_brace="down",
                notes="Measured in plan. Keep the thinner ties on top.")
    return [problem.message for problem in validate(replace(catalog, series=(series,), products=(p,), approved={}))]


@pytest.mark.parametrize("width,height", [(300, 450), (450, 300)])
def test_rectangular_grid_needs_matching_insets_and_clear_bolt_holes(fixture_catalog, width, height):
    assert _messages(fixture_catalog, width, height) == []
    missing = _messages(fixture_catalog, width, height, bolt_centres_vertical=None)
    assert any("bolt_centres_vertical" in e for e in missing)
    mismatch = _messages(fixture_catalog, width, height, bolt_centres_vertical=height - 132)
    assert any("equal insets" in e for e in mismatch)
    errors = _messages(fixture_catalog, width, height, bolt_centres=width - 110, bolt_centres_vertical=height - 110)
    assert any("bolt holes" in e for e in errors)


@pytest.mark.parametrize("width,height", [(280, 450), (450, 280)])
def test_plate_must_clear_the_midline_on_the_shorter_axis(fixture_catalog, width, height):
    # The plate reaches 117.38 mm past each chord axis. Only 115 mm is available.
    assert any("midline" in e for e in _messages(fixture_catalog, width, height))


@pytest.mark.parametrize("width,height", [(300, 450), (450, 300)])
def test_skew_brace_clearance_depends_on_both_chord_pitches(fixture_catalog, width, height):
    # For a 400 mm run on a 250 by 400 mm grid, the threshold is
    # 25 * sqrt(1 + (400/250)^2 + (400/400)^2) = 53.39 mm from x = 1060.
    assert _messages(fixture_catalog, width, height, section=1114) == []
    assert any("side diagonals" in e for e in _messages(fixture_catalog, width, height, section=1113))


def test_side_saddle_checks_use_vertical_pitch(fixture_catalog):
    # With a 400 mm rise the first saddle reaches the end post. With
    # the smaller rise more of the diagonal is cut away at the chord.
    assert any("frame posts" in e for e in _messages(fixture_catalog, 300, 450, start=53))
    assert _messages(fixture_catalog, 450, 300, start=53) == []


def test_vertical_pitch_does_not_enable_other_corner_layouts(fixture_catalog):
    errors = _messages(fixture_catalog, 300, 450, layout="alternating")
    assert any("square" in e for e in errors)
    assert any("bolt_centres_vertical" in e for e in errors)


def test_flat_corner_plates_on_round_tubes_do_not_need_a_return(fixture_catalog):
    assert _messages(fixture_catalog, 300, 450, end_plate_return=None) == []
