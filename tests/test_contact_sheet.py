"""The contact sheet: what one page shows of a series."""

import base64
import dataclasses
import xml.etree.ElementTree as ET

import pytest

from bsd_library.cli import main
from bsd_library.contact_sheet import render_contact_sheet
from bsd_library.geometry import generate

SVG = "{http://www.w3.org/2000/svg}"
# A 1x1 PNG.
PNG = base64.b64decode(
    "iVBORw0KGgoAAAANSUhEUgAAAAEAAAABCAYAAAAfFcSJAAAADUlEQVR42mNk+M9QDwADhgGAWjR9awAAAABJRU5ErkJggg=="
)


def sheet_inputs(catalog, folder):
    """The series test.box, its products, their models and a thumbnail for each."""
    series = next(s for s in catalog.series if s.id == "test.box")
    products = [p for p in catalog.products if p.series.id == "test.box"]
    generated = {p.id: generate(p) for p in products}
    thumbs = {}
    for product in products:
        thumbs[product.id] = folder / f"{product.id}.png"
        thumbs[product.id].write_bytes(PNG)
    return series, products, generated, thumbs


def test_contact_sheet_shows_every_product(fixture_catalog, tmp_path):
    series, products, generated, thumbs = sheet_inputs(fixture_catalog, tmp_path)
    svg = render_contact_sheet(series, products, generated, thumbs)
    ET.fromstring(svg)                                   # well formed
    for text in ("test.box.3000", "3 m straight", "TB-3000", "3000", "20 kg", "44 lbs", "approved", "rev 1"):
        assert text in svg
    assert svg.count("data:image/png;base64,") == len(products) == 3
    assert "estimated" in svg and "brace_panels" in svg and "test-plate-300" in svg


def symbol(svg, ident):
    """The polylines of one product's plan symbol, each a list of (x, y)."""
    (group,) = [g for g in ET.fromstring(svg).iter(f"{SVG}g") if g.get("data-id") == ident]
    assert group.get("class") == "symbol"
    return [
        [tuple(map(float, point.split(","))) for point in line.get("points").split()]
        for line in group.findall(f"{SVG}polyline")
    ]


def extent(points, axis):
    return max(p[axis] for p in points) - min(p[axis] for p in points)


def test_symbols_share_one_scale(fixture_catalog, tmp_path):
    svg = render_contact_sheet(*sheet_inputs(fixture_catalog, tmp_path))

    def width(ident):
        return extent(symbol(svg, ident)[0], 0)

    # width = max x - min x over the first polyline in each product's <g class="symbol">
    assert width("test.box.3000") == pytest.approx(3 * width("test.box.1000"), rel=0.01)


def test_product_without_a_model_still_has_a_cell(fixture_catalog, tmp_path):
    series, products, generated, thumbs = sheet_inputs(fixture_catalog, tmp_path)
    del generated["test.box.c3"]; del thumbs["test.box.c3"]
    svg = render_contact_sheet(series, products, generated, thumbs)
    assert "test.box.c3" in svg and "no model" in svg and svg.count("data:image/png;base64,") == 2
    bare = [dataclasses.replace(p, weight=None, size={}) if p.id == "test.box.c3" else p for p in products]
    assert render_contact_sheet(series, bare, generated, thumbs).count("not published") == svg.count("not published") + 2


def texts(svg):
    """Every line of text on the sheet."""
    return [t.text for t in ET.fromstring(svg).iter(f"{SVG}text")]


def one(products, ident):
    return next(p for p in products if p.id == ident)


def test_characters_that_break_xml_are_escaped(fixture_catalog, tmp_path):
    series, products, generated, thumbs = sheet_inputs(fixture_catalog, tmp_path)
    record = one(products, "test.box.3000")
    name = 'A & B <12" \x01'
    record = dataclasses.replace(
        record, name=name, part_numbers=("<&>",),
        length=dataclasses.replace(record.length, published='12"'),
    )
    series = dataclasses.replace(series, brand='Q&"A" <co>', connection_system="a<b")
    svg = render_contact_sheet(series, [record], generated, thumbs)
    shown = "\n".join(texts(svg))
    for text in ('A & B <12" \ufffd', "<&>", 'published: 12"', 'Q&"A" <co>', "a<b"):
        assert text in shown
    assert symbol(svg, "test.box.3000")


def test_the_same_input_gives_the_same_text_in_the_order_given(fixture_catalog, tmp_path):
    series, products, generated, thumbs = sheet_inputs(fixture_catalog, tmp_path)
    svg = render_contact_sheet(series, products, generated, thumbs)
    assert render_contact_sheet(series, products, generated, thumbs) == svg
    backwards = render_contact_sheet(series, products[::-1], generated, thumbs)
    ids = [p.id for p in products]
    assert [line for line in texts(svg) if line in ids] == ids
    assert [line for line in texts(backwards) if line in ids] == ids[::-1]


def test_the_header_names_the_series_and_its_sources(fixture_catalog, tmp_path):
    svg = render_contact_sheet(*sheet_inputs(fixture_catalog, tmp_path))
    shown = "\n".join(texts(svg))
    for text in (
        "Test Brand", "Test Box 300", "test-plate-300", "Plated", "Test Box 300 data sheet", "2026-01",
        "https://example.invalid/test-box-300.pdf", "open", "2026-12-26",
    ):
        assert text in shown


def test_sizes_and_the_marked_line(fixture_catalog, tmp_path):
    series, products, generated, thumbs = sheet_inputs(fixture_catalog, tmp_path)
    svg = render_contact_sheet(series, products, generated, thumbs)
    shown = texts(svg)
    assert "size: 3000 x 300 x 300 mm" in shown and "published: 3 m, 300 mm, 300 mm" in shown
    assert "size: 320 x 310 x 300 mm" in shown and "published: 320 mm, 310 mm, 300 mm" in shown
    assert "weight: 20 kg" in shown and "published: 20 kg, 44 lbs" in shown
    marked = [t.text for t in ET.fromstring(svg).iter(f"{SVG}text") if t.get("class") == "marked"]
    joined = " ".join(marked)
    # From the record, from the generator and from not_published.
    for text in ("chord_wall", "extent", "frame_layout", "brace_panels", "Not published:"):
        assert text in joined
    assert "rev 2" in svg and "checked" in svg and "status: draft" in svg


def test_estimates_of_the_record_are_listed_without_a_model(fixture_catalog, tmp_path):
    series, products, _, _ = sheet_inputs(fixture_catalog, tmp_path)
    svg = render_contact_sheet(series, [one(products, "test.box.c3")], {}, {})
    assert "estimated: chord_wall, extent" in " ".join(texts(svg)) and "frame_layout" not in svg
    assert "<polyline" not in svg and "<image" not in svg and "no model" in svg


def test_a_missing_axis_counts_as_no_size(fixture_catalog, tmp_path):
    series, products, generated, thumbs = sheet_inputs(fixture_catalog, tmp_path)
    corner, straight = one(products, "test.box.c3"), one(products, "test.box.3000")
    two_axes = dataclasses.replace(corner, size={a: corner.size[a] for a in "xy"})
    no_height = dataclasses.replace(straight, series=dataclasses.replace(series, height=None))
    no_length = dataclasses.replace(straight, length=None)
    for record in (two_axes, no_height, no_length):
        shown = texts(render_contact_sheet(series, [record], generated, thumbs))
        assert shown.count("size: not published") == 1
        assert not any(line.startswith("size: 3") for line in shown)


def test_figures_with_many_decimals_are_shown_as_recorded(fixture_catalog, tmp_path):
    series, products, generated, thumbs = sheet_inputs(fixture_catalog, tmp_path)
    record = one(products, "test.box.3000")
    record = dataclasses.replace(
        record,
        length=dataclasses.replace(record.length, value=287.3375),
        series=dataclasses.replace(
            series,
            width=dataclasses.replace(series.width, value=0.00001),
            height=dataclasses.replace(series.height, value=3000.0),
        ),
        weight=dataclasses.replace(record.weight, value=19.9581),
    )
    shown = texts(render_contact_sheet(series, [record], generated, thumbs))
    assert "size: 287.3375 x 0.00001 x 3000 mm" in shown and "weight: 19.9581 kg" in shown


def test_a_product_with_a_model_and_no_thumbnail(fixture_catalog, tmp_path):
    series, products, generated, _ = sheet_inputs(fixture_catalog, tmp_path)
    svg = render_contact_sheet(series, products, generated, {})
    assert "<image" not in svg and "no model" not in svg and symbol(svg, "test.box.3000")


def test_centre_to_centre_figures_are_said_to_be_so(fixture_catalog, tmp_path):
    series, products, generated, thumbs = sheet_inputs(fixture_catalog, tmp_path)
    assert "chord centres" not in render_contact_sheet(series, products, generated, thumbs)
    series = dataclasses.replace(series, cross_section_reference="centres")
    straight = dataclasses.replace(one(products, "test.box.3000"), series=series)
    assert "chord centres" in render_contact_sheet(series, [straight], generated, thumbs)


def test_the_cells_lie_inside_the_sheet_and_apart(fixture_catalog, tmp_path):
    series, products, generated, thumbs = sheet_inputs(fixture_catalog, tmp_path)
    many = [dataclasses.replace(products[0], id=f"test.box.n{i}") for i in range(7)]
    generated |= {p.id: generated[products[0].id] for p in many}
    thumbs |= {p.id: thumbs[products[0].id] for p in many}
    root = ET.fromstring(render_contact_sheet(series, many, generated, thumbs))
    width, height = float(root.get("width")), float(root.get("height"))
    cells = [g for g in root.findall(f"{SVG}g") if g.get("transform")]
    assert len(cells) == 7
    boxes = []
    for cell in cells:
        left, top = map(float, cell.get("transform").removeprefix("translate(").removesuffix(")").split(","))
        frame = cell.find(f"{SVG}rect")
        right, bottom = left + float(frame.get("width")), top + float(frame.get("height"))
        assert 0 <= left < right <= width and 0 <= top < bottom <= height
        # Everything a cell draws stays inside its frame.
        assert all(0 < float(t.get("y")) < bottom - top for t in cell.iter(f"{SVG}text"))
        assert float(cell.find(f"{SVG}image").get("y")) + 256 < bottom - top
        boxes.append((left, top, right, bottom))
    for i, (left, top, right, bottom) in enumerate(boxes):
        assert not any(left < r and l < right and top < b and t < bottom for l, t, r, b in boxes[i + 1:])


def test_every_symbol_fits_its_cell(fixture_catalog, tmp_path):
    series, products, generated, thumbs = sheet_inputs(fixture_catalog, tmp_path)
    svg = render_contact_sheet(series, products, generated, thumbs)
    frames = [g.find(f"{SVG}rect") for g in ET.fromstring(svg).findall(f"{SVG}g")]
    for product, frame in zip(products, frames, strict=True):
        points = [point for line in symbol(svg, product.id) for point in line]
        assert all(0 < x < float(frame.get("width")) and 0 < y < float(frame.get("height")) for x, y in points)
    # The largest fills the width it has.
    assert extent(symbol(svg, "test.box.3000")[0], 0) > 300


def test_text_is_wrapped_without_splitting_part_numbers(fixture_catalog, tmp_path):
    series, products, generated, thumbs = sheet_inputs(fixture_catalog, tmp_path)
    # Letters either side of the hyphen, and lengths that put the hyphen near the end of a line.
    numbers = tuple(f"TB-BLACK{letter}X" for letter in "ABCDEFGH")
    record = dataclasses.replace(products[0], part_numbers=numbers)
    shown = texts(render_contact_sheet(series, [record], generated, thumbs))
    assert all(len(line) <= 80 for line in shown if "BLACK" in line)
    assert all(any(number in line for line in shown) for number in numbers)


def test_a_series_with_nothing_in_it(fixture_catalog, tmp_path):
    series = dataclasses.replace(
        fixture_catalog.series[0], sources={}, connection_system="", connection_system_published=""
    )
    svg = render_contact_sheet(series, [], {}, {})
    assert series.name in "\n".join(texts(svg))


def test_a_product_with_nothing_in_it(fixture_catalog, tmp_path):
    record = fixture_catalog.products[0]
    series = dataclasses.replace(record.series, width=None, height=None, not_published=())
    record = dataclasses.replace(
        record, series=series, kind="", name="", part_numbers=(), length=None, size={}, extent={},
        weight=None, status="draft", not_published=(),
    )
    shown = texts(render_contact_sheet(series, [record], {}, {}))
    assert "size: not published" in shown and "weight: not published" in shown
    assert "part numbers: none" in shown


def test_an_unknown_series_is_one_error_and_writes_nothing(fixtures_dir, tmp_path, capsys):
    out = tmp_path / "out"
    command = ["contact-sheet", "--catalog", str(fixtures_dir), "--out", str(out), "--series", "test.none"]
    assert main(command) == 1
    assert capsys.readouterr().out.splitlines() == [f"{fixtures_dir}: test.none: error: no series with this ID"]
    assert not out.exists()
