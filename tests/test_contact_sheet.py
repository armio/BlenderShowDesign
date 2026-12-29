"""The contact sheet: what one page shows of a series."""

import base64
import dataclasses
import re
import struct
import xml.etree.ElementTree as ET
import zlib

import pytest

from bsd_library.cli import main
from bsd_library.contact_sheet import render_contact_sheet
from bsd_library.geometry import generate
from bsd_library.model import Product, Series, SideBrace

SVG = "{http://www.w3.org/2000/svg}"

def png(grey):
    """A 1x1 PNG of one shade of grey."""

    def chunk(kind, data):
        return struct.pack(">I", len(data)) + kind + data + struct.pack(">I", zlib.crc32(kind + data))

    header = struct.pack(">IIBBBBB", 1, 1, 8, 0, 0, 0, 0)
    pixels = zlib.compress(bytes([0, grey]))
    return b"\x89PNG\r\n\x1a\n" + chunk(b"IHDR", header) + chunk(b"IDAT", pixels) + chunk(b"IEND", b"")


def sheet_inputs(catalog, folder):
    """The series test.box, its products, their models and a thumbnail for each."""
    series = next(s for s in catalog.series if s.id == "test.box")
    products = [p for p in catalog.products if p.series.id == "test.box"]
    generated = {p.id: generate(p) for p in products}
    thumbs = {}
    for number, product in enumerate(products):
        thumbs[product.id] = folder / f"{product.id}.png"
        thumbs[product.id].write_bytes(png(number * 40))
    return series, products, generated, thumbs


def test_contact_sheet_shows_every_product(fixture_catalog, tmp_path):
    series, products, generated, thumbs = sheet_inputs(fixture_catalog, tmp_path)
    svg = render_contact_sheet(series, products, generated, thumbs)
    ET.fromstring(svg)                                   # well formed
    for text in ("test.box.3000", "3 m straight", "TB-3000", "3000", "20 kg", "44 lbs", "approved", "rev 1"):
        assert text in svg
    assert svg.count("data:image/png;base64,") == len(products) == 3
    assert "estimated" in svg and "number of brace panels" in " ".join(texts(svg)) and "test-plate-300" in svg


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
    for text in ('A & B <12" \ufffd', "<&>", 'length: 3000 mm (12")', 'Q&"A" <co>', "a<b"):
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
    assert "length: 3000 mm (3 m) [ds p. 1]" in shown and "section: 300 x 300 mm (see the series)" in shown
    for line in ("x: 320 mm (320 mm) [ds p. 1]", "y: 310 mm (310 mm) [ds p. 1]", "z: 300 mm (300 mm) [ds p. 1]"):
        assert line in shown
    assert "weight: 20 kg (20 kg, 44 lbs) [ds p. 1]" in shown
    marked = [t.text for t in ET.fromstring(svg).iter(f"{SVG}text") if t.get("class") == "marked"]
    joined = " ".join(marked)
    # From the record, from the generator and from not_published.
    for text in ("chord wall", "centre taken as the middle where no extent is given", "layout and member sizes of frame and bracing (simplified)",
                 "number of brace panels", "Not published:"):
        assert text in joined
    assert "rev 2" in svg and "checked" in svg and "status: draft" in svg


def test_estimates_of_the_record_are_listed_without_a_model(fixture_catalog, tmp_path):
    series, products, _, _ = sheet_inputs(fixture_catalog, tmp_path)
    svg = render_contact_sheet(series, [one(products, "test.box.c3")], {}, {})
    assert "estimated: chord wall, extent (see its lines)" in " ".join(texts(svg)) and "frame_layout" not in svg
    assert "layout and member sizes" not in svg
    assert "<polyline" not in svg and "<image" not in svg and "no model" in svg


def test_a_missing_axis_leaves_the_others(fixture_catalog, tmp_path):
    series, products, generated, thumbs = sheet_inputs(fixture_catalog, tmp_path)
    corner, straight = one(products, "test.box.c3"), one(products, "test.box.3000")
    two_axes = dataclasses.replace(corner, size={a: corner.size[a] for a in "xy"})
    no_height = dataclasses.replace(straight, series=dataclasses.replace(series, height=None))
    no_length = dataclasses.replace(straight, length=None)
    for record, expected in (
        (two_axes, ["x: 320 mm (320 mm) [ds p. 1]", "y: 310 mm (310 mm) [ds p. 1]", "z: not published"]),
        (no_height, ["length: 3000 mm (3 m) [ds p. 1]", "section: 300 x not published mm (see the series)"]),
        (no_length, ["length: not published", "section: 300 x 300 mm (see the series)"]),
    ):
        lines = lines_of(cells(render_contact_sheet(series, [record], generated, thumbs))[record.id])
        first = lines.index(expected[0])
        assert lines[first:first + len(expected)] == expected
        assert "size: not published" not in lines
    none = dataclasses.replace(corner, size={})
    lines = texts(render_contact_sheet(series, [none], generated, thumbs))
    assert "size: not published" in lines and not any(line.startswith(("x:", "y:", "z:")) for line in lines)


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
    assert "length: 287.3375 mm (3 m) [ds p. 1]" in shown
    assert "section: 0.00001 x 3000 mm (see the series)" in shown
    assert "weight: 19.9581 kg (20 kg, 44 lbs) [ds p. 1]" in shown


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


def cells(svg):
    """Each cell of the sheet, by the product ID written in it."""
    found = {}
    for group in ET.fromstring(svg).findall(f"{SVG}g"):
        lines = [t.text for t in group.findall(f"{SVG}text")]
        (ident,) = [line for line in lines if line.startswith("test.box.")]
        found[ident] = group
    return found


def lines_of(cell):
    return [t.text for t in cell.findall(f"{SVG}text")]


def marked(svg):
    """The text of every marked line, joined."""
    return " ".join(t.text for t in ET.fromstring(svg).iter(f"{SVG}text") if t.get("class") == "marked")


def header(svg):
    """The lines above the cells."""
    return [t.text for t in ET.fromstring(svg).findall(f"{SVG}text")]


def test_each_cell_shows_its_own_picture(fixture_catalog, tmp_path):
    series, products, generated, thumbs = sheet_inputs(fixture_catalog, tmp_path)
    assert len({path.read_bytes() for path in thumbs.values()}) == len(products)
    shown = cells(render_contact_sheet(series, products, generated, thumbs))
    assert sorted(shown) == sorted(thumbs)
    for ident, cell in shown.items():
        (image,) = cell.findall(f"{SVG}image")
        data = image.get("href").removeprefix("data:image/png;base64,")
        assert base64.b64decode(data) == thumbs[ident].read_bytes()


def test_the_header_gives_every_recorded_series_fact(fixture_catalog, tmp_path):
    series, products, generated, thumbs = sheet_inputs(fixture_catalog, tmp_path)
    svg = render_contact_sheet(series, products, generated, thumbs)
    shown = header(svg)
    expected = [
        "cross_section_reference: outside",
        "width: 300 mm (300 mm) [ds p. 1]",
        "height: 300 mm (300 mm) [ds p. 1]",
        "chord_od: 50 mm (50 mm) [ds p. 1]",
        "chord_wall: 3 mm, estimated, basis: scaled from the end view, ds p1",
        "brace_od: 25 mm (25 mm) [ds p. 1]",
        "diagonal_faces: all",
        "joint_hardware: 4 bolt sets per joint",
        "finishes: natural aluminium, black",
        "load tables: Test Box 300 data sheet, 2026-01, page 2",
    ]
    # After the lines there were already, in this order; the note on simplification and the key come last of all.
    end = next(i for i, line in enumerate(shown) if line.startswith("Every model "))
    assert shown[end - len(expected):end] == expected
    assert shown[end - len(expected) - 1].startswith("[ds] Test Box 300 data sheet")
    estimated = [t.text for t in ET.fromstring(svg).findall(f"{SVG}text") if t.get("class") == "marked"]
    assert estimated == ["chord_wall: 3 mm, estimated, basis: scaled from the end view, ds p1"]


def test_a_series_fact_shows_both_published_figures_and_an_absent_one_has_no_line(fixture_catalog, tmp_path):
    series, *_ = sheet_inputs(fixture_catalog, tmp_path)
    series = dataclasses.replace(
        series, width=dataclasses.replace(series.width, published_alt="11.8 in", page=None),
        height=None, chord_od=None, chord_wall=None, brace_od=None, cross_section_reference="",
        diagonal_faces=None, joint_hardware="", finishes=(), load_source=None, load_page=None,
    )
    shown = header(render_contact_sheet(series, [], {}, {}))
    shown = shown[:next(i for i, line in enumerate(shown) if line.startswith("Every model "))]
    assert shown[-1] == "width: 300 mm (300 mm, 11.8 in) [ds]"
    assert shown[-2].startswith("[ds] ")


def test_the_load_document_is_a_pointer_without_a_page_if_none_is_recorded(fixture_catalog, tmp_path):
    series, *_ = sheet_inputs(fixture_catalog, tmp_path)
    series = dataclasses.replace(series, load_page=None)
    shown = header(render_contact_sheet(series, [], {}, {}))
    end = next(i for i, line in enumerate(shown) if line.startswith("Every model "))
    assert shown[end - 1] == "load tables: Test Box 300 data sheet, 2026-01"


def test_each_figure_has_its_own_source_and_page(fixture_catalog, tmp_path):
    series, products, generated, thumbs = sheet_inputs(fixture_catalog, tmp_path)
    record = one(products, "test.box.3000")
    lines = lines_of(cells(render_contact_sheet(series, [record], generated, thumbs))[record.id])
    assert "length: 3000 mm (3 m) [ds p. 1]" in lines and "weight: 20 kg (20 kg, 44 lbs) [ds p. 1]" in lines
    # No line of figures or of sources on its own.
    assert not any(line.startswith(("published:", "[")) for line in lines)
    record = dataclasses.replace(
        record, length=dataclasses.replace(record.length, page="4"),
        weight=dataclasses.replace(record.weight, source="cat", page="7"),
    )
    lines = lines_of(cells(render_contact_sheet(series, [record], generated, thumbs))[record.id])
    assert "length: 3000 mm (3 m) [ds p. 4]" in lines and "weight: 20 kg (20 kg, 44 lbs) [cat p. 7]" in lines


def test_an_estimated_dimension_gives_its_basis_on_a_marked_line(fixture_catalog, tmp_path):
    series, products, generated, thumbs = sheet_inputs(fixture_catalog, tmp_path)
    corner, straight = one(products, "test.box.c3"), one(products, "test.box.3000")

    def guessed(quantity):
        return dataclasses.replace(quantity, estimated=True, basis="drawn", published=None, published_alt=None,
                                   source=None, page=None)

    def marked_lines(record):
        cell = cells(render_contact_sheet(series, [record], generated, thumbs))[record.id]
        texts_of = cell.findall(f"{SVG}text")
        # The "!" line and what it wraps onto come last.
        end = next((i for i, t in enumerate(texts_of) if t.text.startswith("! ")), len(texts_of))
        return [t.text for t in texts_of[:end] if t.get("class") == "marked"]

    measured = dataclasses.replace(straight, length=guessed(straight.length), weight=guessed(straight.weight))
    assert marked_lines(measured) == ["length: 3000 mm, estimated, basis: drawn",
                                      "weight: 20 kg, estimated, basis: drawn"]
    for name in ("width", "height"):
        wider = dataclasses.replace(series, **{name: guessed(getattr(series, name))})
        assert marked_lines(dataclasses.replace(straight, series=wider)) == ["section: 300 x 300 mm (see the series)"]
    block = dataclasses.replace(corner, size={**corner.size, "y": guessed(corner.size["y"])}, extent={})
    assert marked_lines(block) == ["y: 310 mm, estimated, basis: drawn"]
    assert marked_lines(straight) == []


def test_a_cell_gives_ways_reason_discontinued_and_notes_where_there_are_any(fixture_catalog, tmp_path):
    series, products, generated, thumbs = sheet_inputs(fixture_catalog, tmp_path)
    shown = cells(render_contact_sheet(series, products, generated, thumbs))
    corner, straight = lines_of(shown["test.box.c3"]), lines_of(shown["test.box.3000"])
    assert "ways: +x, -x, +y" in corner
    assert corner[corner.index("status: draft, rev 3") + 1] == "reason: waiting for the second check"
    for word in ("ways:", "reason:", "discontinued", "notes:"):
        assert not any(line.startswith(word) for line in straight)
    record = dataclasses.replace(one(products, "test.box.3000"), discontinued=True, notes="Sold as a pair.")
    lines = lines_of(cells(render_contact_sheet(series, [record], generated, thumbs))[record.id])
    assert "discontinued" in lines and "notes: Sold as a pair." in lines


def test_a_long_note_wraps_and_the_cell_grows(fixture_catalog, tmp_path):
    series, products, generated, thumbs = sheet_inputs(fixture_catalog, tmp_path)
    record = one(products, "test.box.3000")
    note = " ".join(f"word{i}" for i in range(80))

    def cell(notes):
        product = dataclasses.replace(record, notes=notes)
        return cells(render_contact_sheet(series, [product], generated, thumbs))[record.id]

    def height(group):
        return float(group.find(f"{SVG}rect").get("height"))

    long, without = cell(note), cell(None)
    lines = lines_of(long)
    # The notes come last but for the marked line.
    start = next(i for i, line in enumerate(lines) if line.startswith("notes: "))
    wrapped = lines[start:next(i for i, line in enumerate(lines) if line.startswith("! "))]
    assert len(wrapped) > 5 and all(len(line) <= 48 for line in wrapped)
    assert " ".join(wrapped) == f"notes: {note}"
    assert height(long) >= height(without) + 16 * (len(wrapped) - 1)
    assert all(float(t.get("y")) < height(long) for t in long.findall(f"{SVG}text"))


def test_extent_power_and_brace_panels_are_shown(fixture_catalog, tmp_path):
    series, products, generated, thumbs = sheet_inputs(fixture_catalog, tmp_path)
    corner, straight = one(products, "test.box.c3"), one(products, "test.box.3000")
    power = dataclasses.replace(straight.weight, value=150.0, unit="W", published="150 W", published_alt=None)
    measured = dataclasses.replace(power, value=170.0, unit="mm", published="170 mm", page="3")
    corner = dataclasses.replace(corner, extent={**corner.extent, "+x": measured})
    straight = dataclasses.replace(straight, power=power, brace_panels=7)
    svg = render_contact_sheet(series, [straight, corner], generated, thumbs)
    shown = cells(svg)
    lines = lines_of(shown[straight.id])
    assert "power: 150 W (150 W) [ds p. 1]" in lines and "brace_panels: 7" in lines
    assert "kind: straight" in lines and not any(line.startswith("extent") for line in lines)
    lines = " ".join(lines_of(shown[corner.id]))
    for text in ("extent +x: 170 mm (170 mm) [ds p. 3]", "extent -x: 160 mm, estimated, basis: same",
                 "extent +y: 160 mm, estimated, basis: plate on +y only",
                 "extent -y: 150 mm, estimated, basis: no plate", "kind: junction"):
        assert text in lines
    assert "power:" not in lines and "brace_panels: " not in lines
    # An estimate is marked, a published figure is not.
    assert "extent -x" in marked(svg) and "extent +x" not in marked(svg)


# Fields that no line of the sheet is for, and why.
NOT_SHOWN = {
    "Series.id": "every product ID on the sheet begins with it",
    "Series.file": "where the record was read from; the sheet's own name is made of it",
    "Product.series": "the header shows it, and its fields are walked on their own",
}


def test_every_field_of_the_record_is_on_the_sheet(mutate, tmp_path):
    """A field added to Series or Product later fails here until it is shown or named above."""
    box = "truss/test/box.toml"
    power = 'power = { w = 150.0, published = "150 W", source = "ds", page = "6" }'
    catalog = mutate(
        tmp_path / "cat",
        (box, 'brand = "Test Brand"', 'brand = "Walk Brand"'),
        (box, 'diagonal_faces = "all"', 'diagonal_faces = "all"\nbrace_verticals = true\n'
         'cross_tubes = "alternating"\n'
         'brace_wall = { mm = 2.0, estimated = true, basis = "walk" }\n'
         'brace_pitch = { mm = 500.0, estimated = true, basis = "walk" }\n'
         'end_plate = { mm = 12.0, estimated = true, basis = "walk" }\n'
         'end_plate_bars = "sides"\n'
         'end_plate_bar = { mm = 81.0, estimated = true, basis = "walk" }\n'
         'end_plate_recess = { mm = 9.0, estimated = true, basis = "walk" }\n'
         'end_plate_inset = { mm = 18.0, estimated = true, basis = "walk" }\n'
         'end_plate_height = { mm = 264.0, estimated = true, basis = "walk" }\n'
         'end_plate_chamfer = { mm = 58.0, estimated = true, basis = "walk" }\n'
         'end_plate_return = { mm = 25.0, estimated = true, basis = "walk" }\n'
         'end_frame_depth = { mm = 50.0, estimated = true, basis = "walk" }\n'
         'end_frame_width = { mm = 25.0, estimated = true, basis = "walk" }\n'
         'end_frame_alignment = "outside"\n'
         'receiver_rings = 2\n'
         'receiver_length = { mm = 80, estimated = true, basis = "walk" }\n'
         'receiver_bore = { mm = 36, estimated = true, basis = "walk" }\n'
         'pin_offset = { mm = 48, estimated = true, basis = "walk" }\n'
         'pin_hole = { mm = 9, estimated = true, basis = "walk" }\n'
         'receiver_od = { mm = 46, estimated = true, basis = "walk" }\n'
         'pin_exit = { mm = 7, estimated = true, basis = "walk" }\n'
         'bolt_centres = { mm = 181.0, estimated = true, basis = "walk" }\n'
         'bolt_centres_inner = { mm = 141.0, estimated = true, basis = "walk" }\n'
         'bolt_hole = { mm = 17.0, estimated = true, basis = "walk" }\n'
         'cross_od = { mm = 41.0, estimated = true, basis = "walk" }\n'
         'diagonal_run = { mm = 251.0, estimated = true, basis = "walk" }\n'
         'frame_every = 3\n'
         'bay_top_od = { mm = 21.0, estimated = true, basis = "walk" }\n'
         'bay_bottom_od = { mm = 42.0, estimated = true, basis = "walk" }\n'
         'diagonal_foot = { mm = 61.0, estimated = true, basis = "walk" }\n'
         'brace_inset = { mm = 62.0, estimated = true, basis = "walk" }\n'
         'block_frame_depth = { mm = 43.0, estimated = true, basis = "walk" }\n'
         'block_frame_width = { mm = 23.0, estimated = true, basis = "walk" }\n'
         'block_end_chamfer = { mm = 53.0, estimated = true, basis = "walk" }'),
        (box, 'not_published = ["brace_panels"]', 'not_published = ["walk_series_fact"]'),
        (box, 'name = "3 way corner"',
         'name = "3 way corner"\nthrough = "x"\nside_braces = [{ side = "-y", low = 71.5, high = -72.0 }]'),
        (box, 'name = "3 m straight"', 'name = "3 m straight"\nbrace_panels = 7\nfirst_diagonal = "down"\n'
         'panel_nodes = [25, 411, 834, 1280, 1720, 2166, 2589, 2974.5]\n'
         'panel_run = 381.2\nsection_directions = ["down"]\n'
         'section_braces = [957]\nfirst_section_brace = "up"\n' + power
         + '\nstatus_reason = "walk reason"\ndiscontinued = true\nnot_published = ["walk_product_fact"]'
         + '\nnotes = "walk note"\nnot_recorded = ["walk_unused_fact"]'),
    )
    series = next(s for s in catalog.series if s.id == "test.box")
    products = [p for p in catalog.products if p.series.id == "test.box"]
    expected = {
        "Series.brand": "Walk Brand", "Series.brand_id": "brand_id: test", "Series.name": "Test Box 300",
        "Series.category": "category: truss", "Series.profile": "profile: box",
        "Series.connection_system": "connection system: test-plate-300",
        "Series.connection_system_published": "(maker's name: Plated)",
        "Series.joint_hardware": "joint_hardware: 4 bolt sets per joint",
        "Series.finishes": "finishes: natural aluminium, black",
        "Series.cross_section_reference": "cross_section_reference: outside",
        "Series.width": "width: 300 mm", "Series.height": "height: 300 mm", "Series.chord_od": "chord_od: 50 mm",
        "Series.chord_wall": "chord_wall: 3 mm", "Series.brace_od": "brace_od: 25 mm",
        "Series.brace_wall": "brace_wall: 2 mm", "Series.brace_pitch": "brace_pitch: 500 mm",
        "Series.brace_verticals": "brace_verticals: yes",
        "Series.cross_tubes": "cross_tubes: alternating",
        "Series.end_plate": "end_plate: 12 mm", "Series.end_plate_bars": "end_plate_bars: sides",
        "Series.end_plate_bar": "end_plate_bar: 81 mm", "Series.bolt_centres": "bolt_centres: 181 mm",
        "Series.end_plate_recess": "end_plate_recess: 9 mm, estimated, basis: walk",
        "Series.end_plate_inset": "end_plate_inset: 18 mm, estimated, basis: walk",
        "Series.end_plate_height": "end_plate_height: 264 mm, estimated, basis: walk",
        "Series.end_plate_chamfer": "end_plate_chamfer: 58 mm, estimated, basis: walk",
        "Series.end_plate_return": "end_plate_return: 25 mm, estimated, basis: walk",
        "Series.end_frame_depth": "end_frame_depth: 50 mm, estimated, basis: walk",
        "Series.end_frame_width": "end_frame_width: 25 mm, estimated, basis: walk",
        "Series.end_frame_alignment": "end_frame_alignment: outside",
        "Series.receiver_rings": "receiver_rings: 2",
        "Series.receiver_length": "receiver_length: 80 mm, estimated, basis: walk",
        "Series.receiver_bore": "receiver_bore: 36 mm, estimated, basis: walk",
        "Series.pin_offset": "pin_offset: 48 mm, estimated, basis: walk",
        "Series.pin_hole": "pin_hole: 9 mm, estimated, basis: walk",
        "Series.receiver_od": "receiver_od: 46 mm, estimated, basis: walk",
        "Series.pin_exit": "pin_exit: 7 mm, estimated, basis: walk",
        "Series.bolt_centres_inner": "bolt_centres_inner: 141 mm",
        "Series.bolt_hole": "bolt_hole: 17 mm", "Series.cross_od": "cross_od: 41 mm",
        "Series.diagonal_run": "diagonal_run: 251 mm",
        "Series.brace_inset": "brace_inset: 62 mm, estimated, basis: walk",
        "Series.frame_every": "frame_every: 3",
        "Series.bay_top_od": "bay_top_od: 21 mm", "Series.bay_bottom_od": "bay_bottom_od: 42 mm",
        "Series.diagonal_foot": "diagonal_foot: 61 mm",
        "Series.diagonal_faces": "diagonal_faces: all", "Series.load_source": "load tables: Test Box 300 data sheet",
        "Series.load_page": "2026-01, page 2", "Series.not_published": "walk_series_fact",
        "Series.sources": "[ds] Test Box 300 data sheet, edition 2026-01",
        "Product.id": "test.box.3000", "Product.kind": "kind: straight", "Product.name": "3 m straight",
        "Product.part_numbers": "part numbers: TB-3000", "Product.length": "length: 3000 mm",
        "Product.size": "x: 320 mm", "Product.extent": "extent +x: 160 mm",
        "Product.ways": "ways: +x, -x, +y", "Product.through": "through: x",
        "Product.side_braces": "side_braces: -y from 71.5 mm on x at the lower tube to -72 mm at the upper one",
        "Series.block_frame_depth": "block_frame_depth: 43 mm, estimated, basis: walk",
        "Series.block_frame_width": "block_frame_width: 23 mm, estimated, basis: walk",
        "Series.block_end_chamfer": "block_end_chamfer: 53 mm, estimated, basis: walk",
        "Product.brace_panels": "brace_panels: 7",
        "Product.panel_nodes": "panel_nodes: 25 mm, 411 mm, 834 mm, 1280 mm, 1720 mm, 2166 mm, 2589 mm, "
                               "2974.5 mm from the start end",
        "Product.first_diagonal": "first_diagonal: down",
        "Product.panel_run": "panel_run: 381.2 mm",
        "Product.section_directions": "section_directions: down",
        "Product.section_braces": "section_braces: 957 mm from the start end",
        "Product.first_section_brace": "first_section_brace: up",
        "Product.weight": "weight: 20 kg", "Product.power": "power: 150 W", "Product.status": "status: approved",
        "Product.status_reason": "reason: walk reason", "Product.rev": "rev 1",
        "Product.discontinued": "discontinued", "Product.not_published": "walk_product_fact",
        "Product.notes": "notes: walk note",
        "Product.not_recorded": "published but not recorded: walk_unused_fact",
    }
    names = {f"{record.__name__}.{field.name}" for record in (Series, Product) for field in dataclasses.fields(record)}
    assert set(expected) | set(NOT_SHOWN) == names and not set(expected) & set(NOT_SHOWN)
    for name in expected:
        kind, field = name.split(".")
        records = [series] if kind == "Series" else products
        assert any(getattr(record, field) not in (None, "", (), {}, False) for record in records), f"{name} is empty"
    shown = " ".join(texts(render_contact_sheet(series, products, {}, {})))
    assert [name for name, text in expected.items() if text not in shown] == []


def test_the_header_gives_the_bracing_facts_in_order(fixture_catalog):
    record = next(s for s in fixture_catalog.series if s.id == "test.box")
    guess = dataclasses.replace(record.chord_wall, value=40.0, basis="drawn")
    series = dataclasses.replace(record, brace_wall=guess, brace_pitch=guess, end_plate=guess,
                                 end_plate_bar=guess, bolt_centres=guess, bolt_hole=guess,
                                 cross_od=guess, brace_verticals=True, end_plate_bars="sides")
    shown = texts(render_contact_sheet(series, [], {}, {}))
    first = shown.index("brace_od: 25 mm (25 mm) [ds p. 1]")
    assert shown[first + 1:first + 11] == [
        "brace_wall: 40 mm, estimated, basis: drawn", "brace_pitch: 40 mm, estimated, basis: drawn",
        "end_plate: 40 mm, estimated, basis: drawn", "end_plate_bar: 40 mm, estimated, basis: drawn",
        "bolt_centres: 40 mm, estimated, basis: drawn", "bolt_hole: 40 mm, estimated, basis: drawn",
        "cross_od: 40 mm, estimated, basis: drawn",
        "diagonal_faces: all", "brace_verticals: yes", "end_plate_bars: sides"]
    assert not any("brace_verticals" in text for text in texts(render_contact_sheet(record, [], {}, {})))


def cell_marks(series, record, generated):
    """The marked line of one product's cell that begins with "!", unwrapped."""
    lines = lines_of(cells(render_contact_sheet(series, [record], generated, {}))[record.id])
    return " ".join(lines[next(i for i, line in enumerate(lines) if line.startswith("! ")):])


def test_the_marked_line_prints_each_name_in_plain_words(fixture_catalog, tmp_path):
    series, products, _, _ = sheet_inputs(fixture_catalog, tmp_path)
    words = {
        "brace_panels": "number of brace panels",
        "panel_nodes": "positions of the brace panel boundaries",
        "panel_run": "distance each panel diagonal runs along the truss",
        "section_directions": "directions of the braces inside the truss",
        "brace_pitch": "brace panel spacing",
        "brace_wall": "brace wall",
        "brace_od": "brace diameter",
        "chord_od": "chord diameter",
        "chord_wall": "chord wall",
        "diagonal_faces": "faces with diagonals",
        "first_diagonal": "direction of the first diagonal",
        "cross_tubes": "arrangement of cross tubes",
        "end_plate": "connection plate thickness and shape (drawn as a plain ring)",
        "end_plate_bar": "width of the connection plate's bars",
        "end_plate_recess": "recess at the ends of the side bars",
        "end_plate_inset": "inset of the side bars",
        "end_plate_height": "height of the side bars",
        "end_plate_chamfer": "cut at the outer corners of the side bars",
        "end_plate_return": "depth of the returns on the side bars",
        "end_frame_depth": "depth of the end frame",
        "end_frame_width": "width of an end frame member",
        "end_frame_alignment": "alignment of the end frame",
        "receiver_rings": "number of identification rings on the receiver",
        "receiver_profile": "shape of the receiver and its identification rings",
        "receiver_length": "length of the receiver",
        "receiver_bore": "diameter of the receiver opening",
        "pin_offset": "distance from the end to the pin centre",
        "receiver_od": "outside diameter of the receiver",
        "pin_hole": "diameter of the pin hole at the entrance",
        "pin_exit": "diameter of the pin hole at the exit",
        "bolt_centres": "distance between bolt hole centres",
        "bolt_hole": "bolt hole diameter",
        "cross_od": "diameter of cross tubes and end frames",
        "extent": "extent (see its lines)",
        "extent_default": "centre taken as the middle where no extent is given",
        "frame_layout": "layout and member sizes of frame and bracing (simplified)",
        "weight": "weight",
    }
    # Of no kind, so that every name applies; chord wall is estimated in the record.
    record = dataclasses.replace(one(products, "test.box.3000"), kind="", not_published=tuple(words))
    series = dataclasses.replace(series, not_published=())
    record = dataclasses.replace(record, series=series)
    left_out = words | {"end_plate": "connection plate thickness (no plate is drawn)"}
    assert cell_marks(series, record, {}) == (
        f"! Not published: {', '.join(left_out.values())}; estimated: chord wall")
    model = dataclasses.replace(generate(one(products, "test.box.3000")), estimated=tuple(words))
    record = dataclasses.replace(record, not_published=())
    assert cell_marks(series, record, {record.id: model}) == (
        f"! estimated: {', '.join(words[name] for name in sorted(words))}")


def test_a_plate_that_is_not_published_is_not_called_drawn(fixture_catalog, tmp_path):
    series, products, generated, thumbs = sheet_inputs(fixture_catalog, tmp_path)
    series = dataclasses.replace(series, end_plate=None, not_published=("end_plate",))
    products = [dataclasses.replace(p, series=series) for p in products]
    svg = render_contact_sheet(series, products, generated, thumbs)
    for record in products:
        line = cell_marks(series, record, generated)
        assert line.startswith("! Not published: connection plate thickness (no plate is drawn)")
    assert "plain ring" not in svg


def test_a_plate_that_is_printed_but_not_recorded_is_not_called_drawn(fixture_catalog, tmp_path):
    series, products, _, _ = sheet_inputs(fixture_catalog, tmp_path)
    record = dataclasses.replace(one(products, "test.box.3000"), not_recorded=("end_plate",))
    assert "published but not recorded: connection plate thickness (no plate is drawn)" in (
        cell_marks(series, record, {}))


def test_an_estimated_plate_is_said_to_be_drawn_as_a_ring(fixture_catalog, tmp_path):
    series, products, _, _ = sheet_inputs(fixture_catalog, tmp_path)
    series = dataclasses.replace(series, end_plate=dataclasses.replace(series.chord_wall, value=12.0))
    record = dataclasses.replace(one(products, "test.box.3000"), series=series)
    assert cell_marks(series, record, {}).endswith(
        "estimated: chord wall, connection plate thickness and shape (drawn as a plain ring)")


def test_a_figure_that_is_printed_but_not_recorded_says_so(fixture_catalog, tmp_path):
    series, products, _, _ = sheet_inputs(fixture_catalog, tmp_path)
    notes = "the page prints one size for every block"
    corner = dataclasses.replace(one(products, "test.box.c3"), size={}, extent={}, weight=None,
                                 not_recorded=("size", "weight"), notes=notes)
    lines = lines_of(cells(render_contact_sheet(series, [corner], {}, {}))[corner.id])
    assert "size: not recorded (see notes)" in lines and "weight: not recorded (see notes)" in lines
    assert not any(line.endswith(": not published") for line in lines)
    straight = dataclasses.replace(one(products, "test.box.3000"), length=None, not_recorded=("length",))
    assert "length: not recorded (see notes)" in texts(render_contact_sheet(series, [straight], {}, {}))


def test_an_axis_that_is_printed_but_not_recorded_says_so(fixture_catalog, tmp_path):
    series, products, _, _ = sheet_inputs(fixture_catalog, tmp_path)
    corner = one(products, "test.box.c3")
    corner = dataclasses.replace(corner, size={a: corner.size[a] for a in "xy"}, not_recorded=("size",))
    shown = texts(render_contact_sheet(series, [corner], {}, {}))
    assert "z: not recorded (see notes)" in shown and "x: 320 mm (320 mm) [ds p. 1]" in shown


def test_the_marked_line_has_a_part_for_what_is_printed_but_not_recorded(fixture_catalog, tmp_path):
    series, products, _, _ = sheet_inputs(fixture_catalog, tmp_path)
    listed = dataclasses.replace(one(products, "test.box.3000"), not_recorded=("size", "extent"))
    assert cell_marks(series, listed, {}) == (
        "! Not published: number of brace panels; published but not recorded: size, extent (see its lines); "
        "estimated: chord wall")
    series = dataclasses.replace(series, not_published=(), chord_wall=None)
    alone = dataclasses.replace(listed, series=series, not_recorded=("power",))
    assert cell_marks(series, alone, {}) == "! published but not recorded: power"


def test_a_name_that_cannot_apply_to_the_product_is_not_marked(fixture_catalog, tmp_path):
    series, products, _, _ = sheet_inputs(fixture_catalog, tmp_path)
    series = dataclasses.replace(series, chord_wall=None, not_published=("brace_panels", "chord_wall"))
    corner, straight = (dataclasses.replace(one(products, ident), series=series, extent={})
                        for ident in ("test.box.c3", "test.box.3000"))
    assert cell_marks(series, corner, {}) == "! Not published: chord wall"
    assert cell_marks(series, straight, {}) == "! Not published: number of brace panels, chord wall"


@pytest.mark.parametrize("with_models", [True, False])
def test_an_estimated_brace_pitch_marks_a_straight_and_no_junction(fixture_catalog, tmp_path, with_models):
    series, products, _, _ = sheet_inputs(fixture_catalog, tmp_path)
    series = dataclasses.replace(series, brace_pitch=dataclasses.replace(series.chord_wall, value=500.0))
    corner, straight = (dataclasses.replace(one(products, ident), series=series)
                        for ident in ("test.box.c3", "test.box.3000"))
    for record, named in ((straight, True), (corner, False)):
        models = {record.id: generate(record)} if with_models else {}
        line = cell_marks(series, record, models)
        assert ("brace panel spacing" in line) is named and "chord wall" in line


def test_a_not_published_brace_pitch_marks_a_straight_and_no_junction(fixture_catalog, tmp_path):
    series, products, _, _ = sheet_inputs(fixture_catalog, tmp_path)
    series = dataclasses.replace(series, not_published=("brace_pitch",))
    corner, straight = (dataclasses.replace(one(products, ident), series=series)
                        for ident in ("test.box.c3", "test.box.3000"))
    assert "brace panel spacing" in cell_marks(series, straight, {})
    assert "brace panel spacing" not in cell_marks(series, corner, {})


def key(svg):
    """The key to the symbols, unwrapped, or "" if the header has none; it is the last of the header."""
    lines = header(svg)
    start = next((i for i, line in enumerate(lines) if line.startswith("Key: ")), None)
    return "" if start is None else " ".join(lines[start:])


def block_sheet(catalog, folder, ways, end_plate=False):
    """The sheet of one invented block with these ways, and the block's ID."""
    series, products, _, _ = sheet_inputs(catalog, folder)
    if end_plate:
        series = dataclasses.replace(series, end_plate=dataclasses.replace(series.chord_wall, value=12.0))
    block = dataclasses.replace(one(products, "test.box.c3"), series=series, ways=ways, extent={})
    return render_contact_sheet(series, [block], {block.id: generate(block)}, {}), block.id


@pytest.mark.parametrize("way", ["+x", "+y"])
def test_a_way_is_drawn_to_the_side_the_key_names_for_it(fixture_catalog, tmp_path, way):
    svg, ident = block_sheet(fixture_catalog, tmp_path, (way,))
    side = re.search(rf"{re.escape(way)} (?:points )?(right|left|up|down)\b", key(svg)).group(1)
    outline, centre_line = symbol(svg, ident)
    (x0, y0), (x1, y1) = centre_line
    # y grows down the page.
    moves = {"right": (x1 - x0, 0), "left": (x0 - x1, 0), "up": (0, y0 - y1), "down": (0, y1 - y0)}
    along, _ = sorted(moves[side], reverse=True)
    assert along > 0 and (y1 == y0 if side in ("right", "left") else x1 == x0)
    # From the middle of the block to the edge on that side.
    xs, ys = [x for x, _ in outline], [y for _, y in outline]
    assert (x0, y0) == pytest.approx(((min(xs) + max(xs)) / 2, (min(ys) + max(ys)) / 2), abs=0.01)
    edge = {"right": (max(xs), y0), "left": (min(xs), y0), "up": (x0, min(ys)), "down": (x0, max(ys))}
    assert (x1, y1) == pytest.approx(edge[side], abs=0.01)


def test_the_key_explains_the_symbol_of_a_block(fixture_catalog, tmp_path):
    svg, _ = block_sheet(fixture_catalog, tmp_path, ("+x", "+z"), end_plate=True)
    assert key(svg) == (
        "Key: a straight's plan symbol, seen from above, shows its outline, the inner edges of its chords, the "
        "members of its top face between its end frames and, where one is drawn, the connection plate at each end. "
        "The end frames and the braces inside the truss are not in the symbol. A block's ways are named on the "
        "block's own axes. In its plan symbol, seen from above, +x points "
        "right and +y up the page, and +z points out of the page, towards you. A line from the centre to an edge "
        "marks a connection on that side. A diamond at the centre marks a connection on +z or -z. A heavier or "
        "double outline at an edge marks a connection plate on that side. A plate on +z or -z is drawn as the outline "
        "of the section around the centre, which can fall on edges of the block and make them heavier too."
    )
    lines = header(svg)
    start = next(i for i, line in enumerate(lines) if line.startswith("Key: "))
    assert len(lines) - start > 1 and all(len(line) <= 135 for line in lines[start:])
    assert "Key: " not in marked(svg)


def test_the_key_says_nothing_of_plates_where_none_is_drawn(fixture_catalog, tmp_path):
    shown = key(block_sheet(fixture_catalog, tmp_path, ("+x",))[0])
    assert shown.endswith("A diamond at the centre marks a connection on +z or -z.")
    # The first sentence, on a straight's symbol, speaks of a plate where one is drawn.
    assert "plate" not in shown.partition("A block's ways")[2] and "heavier" not in shown


def test_a_sheet_of_straights_alone_has_the_key(fixture_catalog, tmp_path):
    series, products, generated, thumbs = sheet_inputs(fixture_catalog, tmp_path)
    straights = [p for p in products if p.kind == "straight"]
    assert straights and key(render_contact_sheet(series, straights, generated, thumbs)).startswith(
        "Key: a straight's plan symbol")
    assert key(render_contact_sheet(series, products, generated, thumbs)).startswith("Key: ")


@pytest.mark.parametrize("kinds", [{"straight"}, {"straight", "junction"}], ids=str)
def test_the_key_begins_with_what_a_straights_symbol_shows(fixture_catalog, tmp_path, kinds):
    series, products, generated, thumbs = sheet_inputs(fixture_catalog, tmp_path)
    shown = [p for p in products if p.kind in kinds]
    assert {p.kind for p in shown} == kinds
    assert key(render_contact_sheet(series, shown, generated, thumbs)).startswith(
        "Key: a straight's plan symbol, seen from above, shows its outline, the inner edges of its chords, the members "
        "of its top face between its end frames and, where one is drawn, the connection plate at each end. The end "
        "frames and the braces inside the truss are not in the symbol. A block's ways are named on the block's own "
        "axes. In its plan symbol, seen from above, +x points right and +y up the page, and +z points out of the page, "
        "towards you. A line from the centre to an edge marks a connection on that side. A diamond at the centre marks "
        "a connection on +z or -z.")


def test_receiver_key_names_the_two_end_tubes(fixture_catalog, tmp_path):
    series, products, _, _ = sheet_inputs(fixture_catalog, tmp_path)
    series = dataclasses.replace(series, receiver_rings=1)
    record = dataclasses.replace(one(products, "test.box.3000"), series=series)
    shown = key(render_contact_sheet(series, [record], {}, {}))
    assert "top tubes of the end frames" in shown
    assert "receiver details" in shown


def test_a_block_without_a_model_still_brings_the_key(fixture_catalog, tmp_path):
    series, products, _, _ = sheet_inputs(fixture_catalog, tmp_path)
    assert key(render_contact_sheet(series, [one(products, "test.box.c3")], {}, {}))


@pytest.mark.parametrize(("bars", "words"), [
    ("sides", "connection plate thickness"),
    ("top-bottom", "connection plate thickness"),
    ("all", "connection plate thickness and shape (drawn as a plain ring)"),
    (None, "connection plate thickness and shape (drawn as a plain ring)"),
])
def test_the_lines_and_words_of_a_plate_follow_its_bars(fixture_catalog, tmp_path, bars, words):
    series, products, _, _ = sheet_inputs(fixture_catalog, tmp_path)
    guess = dataclasses.replace(series.chord_wall, value=12.0, basis="drawn")
    series = dataclasses.replace(series, end_plate=guess, end_plate_bars=bars, end_plate_bar=guess,
                                 bolt_centres=guess, bolt_hole=guess)
    record = dataclasses.replace(one(products, "test.box.3000"), series=series)
    shown = texts(render_contact_sheet(series, [record], {}, {}))
    assert ("end_plate_bars: " + str(bars) in shown) is (bars is not None)
    assert cell_marks(series, record, {}).endswith(
        f"estimated: distance between bolt hole centres, bolt hole diameter, chord wall, {words}, "
        "width of the connection plate's bars")
    gone = dataclasses.replace(series, end_plate=None, not_published=("end_plate", "bolt_hole"))
    record = dataclasses.replace(record, series=gone)
    assert cell_marks(gone, record, {}).startswith(
        "! Not published: connection plate thickness (no plate is drawn), bolt hole diameter;")


@pytest.mark.parametrize("bars", ["sides", "top-bottom", "all", None])
def test_the_key_tells_of_two_bars_where_the_plate_is_two_bars(fixture_catalog, tmp_path, bars):
    series, products, _, _ = sheet_inputs(fixture_catalog, tmp_path)
    series = dataclasses.replace(series, end_plate=series.chord_wall, end_plate_bars=bars)
    shown = key(render_contact_sheet(series, products, {}, {}))
    two = ("A diamond at the centre marks a connection on +z or -z. A connection plate is two bars. On a side of the "
           "block they are drawn at that edge as seen from above: a short mark at each end of the edge where the bars "
           "stand upright, one long mark where they lie across. A plate on +z or -z is drawn as its two bars, seen "
           "face on.")
    ring = "A heavier or double outline at an edge marks a connection plate on that side."
    assert shown.endswith(two) is (bars in ("sides", "top-bottom"))
    assert (ring in shown) is (bars in ("all", None))
    series = dataclasses.replace(series, end_plate=None)
    assert "plate" not in key(render_contact_sheet(series, products, {}, {})).partition("A block's ways")[2]


def test_an_estimated_cross_od_marks_a_straight_and_no_junction(fixture_catalog, tmp_path):
    series, products, _, _ = sheet_inputs(fixture_catalog, tmp_path)
    series = dataclasses.replace(series, cross_od=dataclasses.replace(series.chord_wall, value=40.0))
    corner, straight = (dataclasses.replace(one(products, ident), series=series)
                        for ident in ("test.box.c3", "test.box.3000"))
    assert "diameter of cross tubes and end frames" in cell_marks(series, straight, {})
    assert "cross tubes" not in cell_marks(series, corner, {})


def test_a_diagonal_run_has_its_line_after_cross_od_and_marks_a_straight(fixture_catalog, tmp_path):
    series, products, _, _ = sheet_inputs(fixture_catalog, tmp_path)
    guess = dataclasses.replace(series.chord_wall, value=250.0, basis="drawn")
    series = dataclasses.replace(series, cross_od=guess, diagonal_run=guess, brace_inset=guess)
    shown = texts(render_contact_sheet(series, [], {}, {}))
    at = shown.index("cross_od: 250 mm, estimated, basis: drawn")
    assert shown[at + 1] == "diagonal_run: 250 mm, estimated, basis: drawn"
    assert shown[at + 2] == "brace_inset: 250 mm, estimated, basis: drawn"
    corner, straight = (dataclasses.replace(one(products, ident), series=series)
                        for ident in ("test.box.c3", "test.box.3000"))
    assert "distance a diagonal runs along the truss" in cell_marks(series, straight, {})
    assert "diagonal runs" not in cell_marks(series, corner, {})
    assert "distance from each end to the brace panels" in cell_marks(series, straight, {})
    assert "distance from each end to the brace panels" not in cell_marks(series, corner, {})


def test_the_braces_inside_the_truss_have_their_line_and_their_words(fixture_catalog, tmp_path):
    series, products, _, _ = sheet_inputs(fixture_catalog, tmp_path)
    record = dataclasses.replace(one(products, "test.box.3000"), brace_panels=7, section_braces=(956.0, 2091.5))
    line = "section_braces: 956 mm, 2091.5 mm from the start end"
    # A cell wraps its lines, so they are read unwrapped.
    shown = " ".join(lines_of(cells(render_contact_sheet(series, [record], {}, {}))[record.id]))
    assert f"brace_panels: 7 {line} weight: " in shown
    alone = dataclasses.replace(record, brace_panels=None)
    shown = " ".join(lines_of(cells(render_contact_sheet(series, [alone], {}, {}))[record.id]))
    assert f"(see the series) {line} weight: " in shown
    assert "places of the braces inside the truss" in cell_marks(series, record, {record.id: generate(record)})
    without = dataclasses.replace(record, section_braces=())
    shown = " ".join(texts(render_contact_sheet(series, [without], {without.id: generate(without)}, {})))
    # The key says of every series that such braces are not in a symbol.
    shown = shown.replace("The end frames and the braces inside the truss are not in the symbol.", "")
    assert "section_braces" not in shown and "braces inside" not in shown


SIMPLIFIED = ('Every model is simplified. The guide (docs/install.md, "Every model is simplified") says what is never '
              "drawn, whatever the maker's part looks like.")


@pytest.mark.parametrize("kinds", [{"straight"}, {"junction"}, {"straight", "junction"}, set()], ids=str)
def test_every_sheet_says_that_models_are_simplified_straight_before_the_key(fixture_catalog, tmp_path, kinds):
    series, products, _, _ = sheet_inputs(fixture_catalog, tmp_path)
    svg = render_contact_sheet(series, [p for p in products if p.kind in kinds], {}, {})
    lines = header(svg)
    start = next(i for i, line in enumerate(lines) if line.startswith("Key: "))
    assert " ".join(lines[:start]).endswith(f" {SIMPLIFIED}")
    assert key(svg).startswith(
        "Key: a straight's plan symbol, seen from above, shows its outline, the inner edges of its chords, the "
        "members of its top face between its end frames and, where one is drawn, the connection plate at each end. "
        "The end frames and the braces inside the truss are not in the symbol. A block's ways are ")
    sizes = {t.get("font-size") for t in ET.fromstring(svg).findall(f"{SVG}text")
             if t.text.startswith(("Every model", "Key: "))}
    assert sizes == {"12"} and "Every model" not in marked(svg)


BAY_SIZES = ("bay_top_od", "bay_bottom_od", "diagonal_foot")


def test_the_facts_of_bays_have_their_lines_in_order(fixture_catalog):
    record = next(s for s in fixture_catalog.series if s.id == "test.box")
    guess = dataclasses.replace(record.chord_wall, value=40.0, basis="drawn")
    series = dataclasses.replace(record, cross_od=guess, diagonal_run=guess, frame_every=2, brace_verticals=True,
                                 end_plate_bars="sides", **{name: guess for name in BAY_SIZES})
    shown = texts(render_contact_sheet(series, [], {}, {}))
    at = shown.index("diagonal_run: 40 mm, estimated, basis: drawn")
    assert shown[at + 1:at + 8] == [
        "bay_top_od: 40 mm, estimated, basis: drawn", "bay_bottom_od: 40 mm, estimated, basis: drawn",
        "diagonal_foot: 40 mm, estimated, basis: drawn",
        "diagonal_faces: all", "brace_verticals: yes", "frame_every: 2", "end_plate_bars: sides"]
    assert not any(text.startswith("frame_every") for text in texts(render_contact_sheet(record, [], {}, {})))


def test_the_estimated_sizes_of_a_bay_mark_a_straight_in_plain_words(fixture_catalog, tmp_path):
    plain, products, _, _ = sheet_inputs(fixture_catalog, tmp_path)
    series = dataclasses.replace(plain, diagonal_faces="sides", frame_every=2,
                                 **{name: dataclasses.replace(plain.chord_wall, value=40.0) for name in BAY_SIZES})
    corner, straight = (dataclasses.replace(one(products, ident), series=series)
                        for ident in ("test.box.c3", "test.box.3000"))
    assert cell_marks(series, straight, {}) == (
        "! Not published: number of brace panels; estimated: diameter of the members across the bottom inside a bay, "
        "diameter of the members across the top inside a bay, chord wall, distance of a diagonal's foot from a frame")
    assert cell_marks(series, corner, {}) == "! estimated: chord wall, extent (see its lines)"
    assert key(render_contact_sheet(series, products, {}, {})) == key(render_contact_sheet(plain, products, {}, {}))


def test_the_through_axis_is_printed_after_the_ways(fixture_catalog, tmp_path):
    series, products, _, _ = sheet_inputs(fixture_catalog, tmp_path)
    corner, straight = (one(products, ident) for ident in ("test.box.c3", "test.box.3000"))

    def shown(record):
        return lines_of(cells(render_contact_sheet(series, [record], {}, {}))[record.id])

    plain = shown(corner)
    marked_lines = shown(dataclasses.replace(corner, through="x"))
    at = marked_lines.index("ways: +x, -x, +y")
    assert marked_lines[at + 1] == "through: x"
    assert marked_lines[:at + 1] + marked_lines[at + 2:] == plain
    assert not any(line.startswith("through") for line in plain + shown(straight))


def test_a_through_axis_is_printed_for_a_block_alone_and_not_marked(fixture_catalog, tmp_path):
    series, products, _, _ = sheet_inputs(fixture_catalog, tmp_path)
    straight = dataclasses.replace(one(products, "test.box.3000"), through="x")
    corner = dataclasses.replace(one(products, "test.box.c3"), through="x")
    svg = render_contact_sheet(series, [straight, corner], {}, {})
    assert texts(svg).count("through: x") == 1 and "through" not in marked(svg)


def test_inner_holes_that_are_not_published_are_named_in_words(fixture_catalog, tmp_path):
    series, products, _, _ = sheet_inputs(fixture_catalog, tmp_path)
    series = dataclasses.replace(series, not_published=("bolt_centres_inner",))
    record = dataclasses.replace(one(products, "test.box.3000"), series=series)
    assert cell_marks(series, record, {}).startswith("! Not published: distance between inner bolt hole centres;")


def test_the_lines_and_words_of_a_plate_of_corner_parts(fixture_catalog, tmp_path):
    series, products, _, _ = sheet_inputs(fixture_catalog, tmp_path)
    guess = dataclasses.replace(series.chord_wall, value=12.0, basis="drawn")
    series = dataclasses.replace(series, end_plate=guess, end_plate_bar=guess, bolt_centres=guess,
                                 bolt_centres_inner=guess, bolt_hole=guess, end_plate_bars="corners")
    shown = texts(render_contact_sheet(series, [], {}, {}))
    at = shown.index("bolt_centres: 12 mm, estimated, basis: drawn")
    assert shown[at + 1:at + 3] == ["bolt_centres_inner: 12 mm, estimated, basis: drawn",
                                    "bolt_hole: 12 mm, estimated, basis: drawn"]
    assert "end_plate_bars: corners" in shown
    straight, corner = (dataclasses.replace(one(products, ident), series=series)
                        for ident in ("test.box.3000", "test.box.c3"))
    plate = ("distance between bolt hole centres, distance between inner bolt hole centres, bolt hole diameter, "
             "chord wall, connection plate thickness, reach of a corner part of the connection plate")
    assert cell_marks(series, straight, {}) == f"! Not published: number of brace panels; estimated: {plate}"
    assert cell_marks(series, corner, {}) == f"! estimated: {plate}, extent (see its lines)"
    # The strips behind the corner parts are a fact of blocks as well.
    series = dataclasses.replace(series, end_plate_return=guess)
    for ident in ("test.box.3000", "test.box.c3"):
        marked = cell_marks(series, dataclasses.replace(one(products, ident), series=series), {})
        assert "depth of the strips behind the corner parts" in marked and "returns" not in marked


KEY_PLATE_CORNERS = (" A connection plate is four corner parts, one in each corner of the section. On a side of a block "
                     "and at the end of a straight they are drawn as seen from above: two marks along that edge, one for "
                     "each corner seen there, each as long as a whole part is along the edge. The outline of a small "
                     "block can cut a mark short or leave it out. A plate on +z or -z is drawn as its four parts, seen "
                     "face on.")


def test_the_key_tells_of_corner_parts(fixture_catalog, tmp_path):
    series, products, _, _ = sheet_inputs(fixture_catalog, tmp_path)
    series = dataclasses.replace(series, end_plate=series.chord_wall, end_plate_bars="corners")
    shown = key(render_contact_sheet(series, products, {}, {}))
    diamond = "A diamond at the centre marks a connection on +z or -z."
    assert shown.endswith(diamond + KEY_PLATE_CORNERS)
    assert "A connection plate is two bars" not in shown and "A heavier or double outline" not in shown
    series = dataclasses.replace(series, end_plate=None)
    assert key(render_contact_sheet(series, products, {}, {})).endswith(diamond)


def test_horizontal_plate_estimates_describe_the_bar_span(fixture_catalog, tmp_path):
    series, products, _, _ = sheet_inputs(fixture_catalog, tmp_path)
    guess = dataclasses.replace(series.chord_wall, estimated=True, basis="drawing")
    series = dataclasses.replace(series, end_plate_bars="top-bottom", end_plate_height=guess,
                                 end_plate_inset=guess, end_plate_chamfer=guess)
    p = dataclasses.replace(one(products, "test.box.3000"), series=series)
    marked = cell_marks(series, p, {})
    assert "span of the horizontal bars" in marked
    assert "side bars" not in marked


def test_a_brace_is_placed_on_the_through_axis_of_its_block(fixture_catalog):
    record = one(fixture_catalog.products, "test.box.c3")
    record = dataclasses.replace(record, through="y", side_braces=(SideBrace("-x", 71.5, -72.0),))
    shown = " ".join(texts(render_contact_sheet(record.series, [record], {}, {})))
    assert "side_braces: -x from 71.5 mm on y at the lower tube to -72 mm at the upper one" in shown


def test_a_block_has_its_own_words_for_the_frames_of_the_straights(fixture_catalog):
    record = one(fixture_catalog.products, "test.box.c3")
    guess = dataclasses.replace(record.series.chord_wall, value=40.0)
    series = dataclasses.replace(record.series, end_plate_bars="sides", end_plate_inset=guess, end_frame_depth=guess,
                                 end_frame_width=guess)
    record = dataclasses.replace(record, series=series)
    marked = cell_marks(series, record, {})
    assert "depth of the frames" in marked and "width of a frame member" in marked
    assert "end frame" not in marked


def test_a_block_with_cut_plates_says_in_words_what_is_estimated(fixture_catalog):
    record = one(fixture_catalog.products, "test.box.c3")
    guess = dataclasses.replace(record.series.chord_wall, value=40.0)
    names = ("end_plate_inset", "end_plate_height", "end_plate_chamfer", "end_plate_return", "block_frame_depth",
             "block_frame_width", "block_end_chamfer")
    series = dataclasses.replace(record.series, end_plate_bars="sides", **dict.fromkeys(names, guess))
    record = dataclasses.replace(record, series=series)
    shown = " ".join(texts(render_contact_sheet(series, [record], {}, {})))
    for words in ("inset of the plate bars", "length of the plate bars", "cut at the outer corners of the plate bars",
                  "depth of the legs behind the plate bars", "depth of the frames in a corner block",
                  "width of a frame member in a corner block",
                  "cut at the outer corners of the bars between the tube ends of a corner block"):
        assert words in shown
    assert "side bars" not in shown
