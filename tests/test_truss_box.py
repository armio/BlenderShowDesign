import dataclasses

import pytest

from bsd_library.geometry import size_errors
from bsd_library.geometry.mesh import bounds, digest
from bsd_library.geometry.truss_box import generate_straight


def _product(catalog):
    return next(p for p in catalog.products if p.id == "test.box.3000")


def test_straight_matches_record(fixture_catalog):
    product = _product(fixture_catalog)
    g = generate_straight(product)
    assert size_errors(g) == []
    assert g.expected_lo == pytest.approx((0, -0.15, -0.15), abs=1e-9) and g.expected_hi == pytest.approx((3, 0.15, 0.15), abs=1e-9)
    for i in (0, 1):
        assert bounds(g.simple)[i] == pytest.approx(g.expected_lo if i == 0 else g.expected_hi, abs=1e-9)
        assert bounds(g.standard)[i] == pytest.approx(bounds(g.simple)[i], abs=1e-9)
    assert len(g.simple.faces) < len(g.standard.faces) / 4


def test_centre_line_sizes_grow_the_box_by_one_chord(fixture_catalog):
    product = _product(fixture_catalog)
    centres = dataclasses.replace(product, series=dataclasses.replace(product.series, cross_section_reference="centres"))
    g = generate_straight(centres)
    assert size_errors(g) == [] and g.expected_hi == pytest.approx((3, 0.175, 0.175), abs=1e-9)


def test_straight_connections_and_symbol(fixture_catalog):
    product = _product(fixture_catalog)
    g = generate_straight(product)
    assert [(c.name, c.pos, c.dir, c.up) for c in g.connections] == [
        ("end_a", (0.0, 0.0, 0.0), (-1.0, 0.0, 0.0), (0.0, 0.0, 1.0)),
        ("end_b", (3.0, 0.0, 0.0), (1.0, 0.0, 0.0), (0.0, 0.0, 1.0))]
    assert [c for point in g.symbol[0] for c in point] == pytest.approx([0, -0.15, 3, -0.15, 3, 0.15, 0, 0.15, 0, -0.15], abs=1e-9)


def test_estimates_are_named(fixture_catalog):
    product = _product(fixture_catalog)
    assert generate_straight(product).estimated == ("brace_panels",)
    assert generate_straight(dataclasses.replace(product, brace_panels=6)).estimated == ()
    unknown = dataclasses.replace(product, series=dataclasses.replace(product.series, diagonal_faces=None))
    assert generate_straight(unknown).estimated == ("brace_panels", "diagonal_faces")


def test_diagonals_only_on_the_side_faces(fixture_catalog):        # 10 panels, so 9 straight members on top
    product = _product(fixture_catalog)
    sides = dataclasses.replace(product, series=dataclasses.replace(product.series, diagonal_faces="sides"))
    g, full = generate_straight(sides), generate_straight(product)
    assert size_errors(g) == [] and len(g.standard.faces) < len(full.standard.faces) and len(full.symbol) == 4
    assert len(g.symbol) == 3 + 9 and all(len(line) == 2 and line[0][0] == line[1][0] for line in g.symbol[3:])


def test_same_record_same_mesh(fixture_catalog):
    product = _product(fixture_catalog)
    assert digest(generate_straight(product).standard) == digest(generate_straight(product).standard)


def test_size_errors_catches_two_millimetres(fixture_catalog):
    product = _product(fixture_catalog)
    g = generate_straight(product)
    bad = dataclasses.replace(g, expected_hi=(g.expected_hi[0] + 0.002, g.expected_hi[1], g.expected_hi[2]))
    assert size_errors(bad) != []
