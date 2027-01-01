"""The contact sheet: what one page shows of a series."""

import base64
import dataclasses
import re
import struct
import xml.etree.ElementTree as ET
import zlib

import pytest

from bsd_library import contact_sheet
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


def test_an_empty_list_of_cross_positions_shows_no_pairs(fixture_catalog, tmp_path):
    series, products, _, _ = sheet_inputs(fixture_catalog, tmp_path)
    straight = one(products, "test.box.3000")
    record = dataclasses.replace(straight, cross_positions=())
    assert "cross_positions: none" in texts(render_contact_sheet(series, [record], {}, {}))
    assert "cross_positions: none" not in texts(render_contact_sheet(series, [straight], {}, {}))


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
    fork = dict(fork_slot=19, tongue_thickness=16, fork_reach=28, fork_nose_radius=14, fork_root=33,
                fork_root_radius=7, fork_pin=13, fork_spotface=31, fork_fillet=1.75, fork_outer_floor=19.75,
                fork_inner_floor=22.75, fork_shank=45, plan_brace_od=27, plan_brace_wall=2.5,
                tongue_root=34, tongue_root_radius=12, tongue_nose_radius=9,
                gusset_setback=26, gusset_width=39, gusset_plate=7, stack_inset=138,
                stack_width=49, stack_depth=48, stack_plate=6, stack_bevel=9, stack_lip=2, stack_foot=14,
                stack_hole_pitch=130, stack_hole=8, stack_countersink=16, stack_sink_depth=4.5,
                backbone_od=55, backbone_wall=4, backbone_rise=88, backbone_inset=3, stack_offset=48, stack_counterbore=32, stack_counterbore_depth=38,
                stack_saddle_drop=7, stack_block_hole=9, stack_hole_shift=2,
                fork_od=52, chord_corner=6, leg_height=341, capture_reach=42, capture_clip=15,
                capture_tab=7, gusset_wall=3, gusset_run=138, bumper_width=40, bumper_height=339,
                bumper_depth=8, bumper_bevel=6, bumper_neck=20, bumper_notch=18, bumper_outer=155,
                bumper_inner=79, bumper_hole=6, bumper_recess=11, rail_hole=14, rail_pitch=51,
                tie_hole=13, tie_offset=94, tie_shift=1, post_hole=5, post_offset=110,
                end_hole=17, end_offset=39, gusset_inner=231, gusset_outer=352, tie_pitch=179)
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
         'end_plate_return_height = { mm = 232.0, estimated = true, basis = "walk" }\n'
         'end_frame_depth = { mm = 50.0, estimated = true, basis = "walk" }\n'
         'end_frame_width = { mm = 25.0, estimated = true, basis = "walk" }\n'
         'end_frame_setback = { mm = 1.25, estimated = true, basis = "walk" }\n'
         'end_frame_wall = { mm = 3, estimated = true, basis = "walk" }\n'
         'end_frame_cut = { mm = 11, estimated = true, basis = "walk" }\n'
         'end_frame_alignment = "outside"\n'
         'end_insert_bore = { mm = 31.0, estimated = true, basis = "walk" }\n'
         'end_insert_depth = { mm = 73.0, estimated = true, basis = "walk" }\n'
         'end_insert_lip = { mm = 5.0, estimated = true, basis = "walk" }\n'
         'end_insert_clearance = { mm = 2.5, estimated = true, basis = "walk" }\n'
         'receiver_rings = 2\n'
         'pin_layout = "top-vertical"\n'
         'receiver_outer_profile = [[0, 23], [68, 23], [80, 21.5]]\n'
         'receiver_inner_profile = [[0, 18], [20, 14], [106, 14]]\n'
         'receiver_length = { mm = 80, estimated = true, basis = "walk" }\n'
         'receiver_bore = { mm = 36, estimated = true, basis = "walk" }\n'
         'pin_offset = { mm = 48, estimated = true, basis = "walk" }\n'
         'pin_hole = { mm = 9, estimated = true, basis = "walk" }\n'
         'receiver_od = { mm = 46, estimated = true, basis = "walk" }\n'
         'pin_exit = { mm = 7, estimated = true, basis = "walk" }\n'
         'insert_cap_offset = { mm = 154, estimated = true, basis = "walk" }\n'
         'insert_cap_diameter = { mm = 16, estimated = true, basis = "walk" }\n'
         'bolt_centres = { mm = 181.0, estimated = true, basis = "walk" }\n'
         'bolt_centres_vertical = { mm = 147.0, estimated = true, basis = "walk" }\n'
         'bolt_centres_inner = { mm = 81.0, estimated = true, basis = "walk" }\n'
         'bolt_hole = { mm = 17.0, estimated = true, basis = "walk" }\n'
         'cross_od = { mm = 41.0, estimated = true, basis = "walk" }\n'
         'lower_tie_od = { mm = 23, estimated = true, basis = "walk" }\n'
         'upper_tie_od = { mm = 23, estimated = true, basis = "walk" }\n'
         'castor_bar_height = { mm = 25, estimated = true, basis = "walk" }\n'
         'far_frame_inset = { mm = 25, estimated = true, basis = "walk" }\n'
         'leg_inset = { mm = 25, estimated = true, basis = "walk" }\n'
         'leg_radius = { mm = 25, estimated = true, basis = "walk" }\n'
         'leg_plate = { mm = 25, estimated = true, basis = "walk" }\n'
         'leg_hole = { mm = 25, estimated = true, basis = "walk" }\n'
         'leg_hole_pitch = { mm = 25, estimated = true, basis = "walk" }\n'
         'lower_tie_drop = { mm = 25, estimated = true, basis = "walk" }\n'
         'fork_outer_radius = { mm = 25, estimated = true, basis = "walk" }\n'
         'tongue_reach = { mm = 25, estimated = true, basis = "walk" }\n'
         'fork_crown_offset = { mm = 25, estimated = true, basis = "walk" }\n'
         'castor_bar_width = { mm = 25, estimated = true, basis = "walk" }\n'
         'support_width = { mm = 25, estimated = true, basis = "walk" }\n'
         'support_thickness = { mm = 25, estimated = true, basis = "walk" }\n'
         'support_run = { mm = 25, estimated = true, basis = "walk" }\n'
         'locator_width = { mm = 25, estimated = true, basis = "walk" }\n'
         'locator_drop = { mm = 25, estimated = true, basis = "walk" }\n'
         'locator_radius = { mm = 25, estimated = true, basis = "walk" }\n'
         'intermediate_post_od = { mm = 24, estimated = true, basis = "walk" }\n'
         'section_brace_od = { mm = 32, estimated = true, basis = "walk" }\n'
         'diagonal_run = { mm = 251.0, estimated = true, basis = "walk" }\n'
         'frame_every = 3\n'
         'bay_top_od = { mm = 21.0, estimated = true, basis = "walk" }\n'
         'bay_bottom_od = { mm = 42.0, estimated = true, basis = "walk" }\n'
         'diagonal_foot = { mm = 61.0, estimated = true, basis = "walk" }\n'
         'brace_inset = { mm = 62.0, estimated = true, basis = "walk" }\n'
         'block_frame_depth = { mm = 43.0, estimated = true, basis = "walk" }\n'
         'block_frame_width = { mm = 23.0, estimated = true, basis = "walk" }\n'
         'block_end_chamfer = { mm = 53.0, estimated = true, basis = "walk" }\n'
         'frame_post_inset = { mm = 88, estimated = true, basis = "walk" }\n'
         'section_brace_span = { mm = 186, estimated = true, basis = "walk" }\n'
         'cross_wall = { mm = 3, estimated = true, basis = "walk" }\n'
         'centre_frame_setback = { mm = 11, estimated = true, basis = "walk" }\n'
         'section_brace_rise = { mm = 218, estimated = true, basis = "walk" }\n'
         'chord_pitch = { mm = 249, estimated = true, basis = "walk" }\n'
         'corner_gusset_leg = { mm = 45, estimated = true, basis = "walk" }\n'
         'corner_gusset_thickness = { mm = 4, estimated = true, basis = "walk" }\n'
         'frame_plate_thickness = { mm = 5, estimated = true, basis = "walk" }\n'
         'frame_plate_size = { mm = 191, estimated = true, basis = "walk" }\n'
         'frame_opening_width = { mm = 145, estimated = true, basis = "walk" }\n'
         'frame_opening_height = { mm = 145.134, estimated = true, basis = "walk" }\n'
         'frame_corner_radius = { mm = 30.5, estimated = true, basis = "walk" }\n'
         'frame_edge_radius = { mm = 3, estimated = true, basis = "walk" }\n'
         'frame_inset = { mm = 119, estimated = true, basis = "walk" }'
         + ''.join(f'\n{name} = {{ mm = {mm}, estimated = true, basis = "walk" }}' for name, mm in fork.items())),
        (box, 'not_published = ["brace_panels"]', 'not_published = ["walk_series_fact"]'),
        (box, 'name = "3 way corner"',
         'name = "3 way corner"\nthrough = "x"\nside_braces = [{ side = "-y", low = 71.5, high = -72.0 }]'),
        (box, 'name = "3 m straight"', 'name = "3 m straight"\nfinish = "black"\nbrace_panels = 7\ndiagonal_cut = "flat"\nfirst_diagonal = "down"\n'
         'panel_nodes = [25, 411, 834, 1280, 1720, 2166, 2589, 2974.5]\n'
         'top_panel_nodes = [31, 411, 834, 1280, 1720, 2166, 2589, 2969]\n'
         'first_top_diagonal = "up"\n'
         'insert_cap_layout = "negative-y-vertical"\n'
         'insert_cap_offset = { mm = 164, estimated = true, basis = "walk" }\n'
         'insert_cap_diameter = { mm = 12, estimated = true, basis = "walk" }\n'
         'insert_cap_inner_diameter = { mm = 6.5, estimated = true, basis = "walk" }\n'
         'insert_cap_slot_angle = 12.5\n'
         'insert_cap_bevel_angle = 18\n'
         'side_hole_diameter = { mm = 12, estimated = true, basis = "walk" }\n'
         'side_hole_inset = { mm = 234, estimated = true, basis = "walk" }\n'
         'side_hole_pitch = { mm = 30, estimated = true, basis = "walk" }\n'
         'side_hole_last_pitch = { mm = 22, estimated = true, basis = "walk" }\n'
         'side_hole_bore = { mm = 5, estimated = true, basis = "walk" }\n'
         'insert_pin_hole = { mm = 14.5, estimated = true, basis = "walk" }\n'
         'insert_pin_shank = { mm = 14, estimated = true, basis = "walk" }\n'
         'panel_run = 381.2\nsection_directions = ["down"]\n'
         'frame_centres = [48.1728, 2951.8272]\n'
         'opposed_panel_offset = -8.5\n'
         'opposite_spans = [[152.5, 490], [482, 813]]\n'
         'diagonal_directions = ["down", "down"]\n'
         'diagonal_spans = [[151, 487.5], [470, 815]]\n'
         'top_spans = [[148.5, 476], [482, 801]]\n'
         'bottom_spans = [[152, 461], [510, 812]]\n'
         'internal_frames = [651.125, 1826]\n'
         'castors = [[326, -92.7, -4.625], [825, 93, 174]]\n'
         'omit_gussets = true\n'
         'frame_cutback = { mm = 14, estimated = true, basis = "walk" }\n'
         'second_section_brace_od = { mm = 17, estimated = true, basis = "walk" }\n'
         'plate_corner_cut = { mm = 56, estimated = true, basis = "walk" }\n'
         'plate_edge_radius = { mm = 2, estimated = true, basis = "walk" }\n'
         'bolt_edge_radius = { mm = 1, estimated = true, basis = "walk" }\n'
         'bolt_edge_bevel = { mm = 2, estimated = true, basis = "walk" }\n'
         'plate_return_radius = { mm = 3, estimated = true, basis = "walk" }\n'
         'corner_plate_offset = { mm = 28, estimated = true, basis = "walk" }\n'
         'corner_plate_radius = { mm = 4, estimated = true, basis = "walk" }\n'
         'corner_plate_gap = { mm = 8, estimated = true, basis = "walk" }\n'
         'castor_diameter = { mm = 73, estimated = true, basis = "walk" }\n'
         'castor_tie_wall = { mm = 3.6, estimated = true, basis = "walk" }\n'
         'rail_starts = [133, 719]\nrail_counts = [5, 6]\n'
         'leg_bore = { mm = 6, estimated = true, basis = "walk" }\n'
         'leg_front = { mm = 6, estimated = true, basis = "walk" }\n'
         'leg_rear = { mm = 6, estimated = true, basis = "walk" }\n'
         'castor_trail = { mm = 6, estimated = true, basis = "walk" }\n'
         'castor_stud_height = { mm = 6, estimated = true, basis = "walk" }\n'
         'rolling_height = { mm = 388, published = "388 mm", source = "ds", page = "3" }\n'
         'side_offsets = [[2.5, 0], [0, -2.5]]\n'
         'plan_spans = [[173.5, 633], [715, 1082]]\n'
         'cross_positions = [313, 2050.5]\n'
         'cross_faces = ["top", "bottom"]\n'
         'end_fitting.pin_offset = { mm = 39, estimated = true, basis = "detail", source = "ds" }\n'
         'bend_radius = { mm = 19.4, estimated = true, basis = "detail" }\n'
         'end_bend = true\n'
         'end_fitting.receiver_inner_profile = [[0, 17.5], [14, 13], [92, 13]]\n'
         'end_fitting.receiver_outer_profile = [[0, 24], [62, 24], [72, 21]]\n'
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
        "Series.bolt_centres_vertical": "bolt_centres_vertical: 147 mm",
        "Series.bolt_centres_inner": "bolt_centres_inner: 81 mm",
        "Series.end_plate_recess": "end_plate_recess: 9 mm, estimated, basis: walk",
        "Series.end_plate_inset": "end_plate_inset: 18 mm, estimated, basis: walk",
        "Series.end_plate_height": "end_plate_height: 264 mm, estimated, basis: walk",
        "Series.end_plate_chamfer": "end_plate_chamfer: 58 mm, estimated, basis: walk",
        "Series.end_plate_return": "end_plate_return: 25 mm, estimated, basis: walk",
        "Series.end_plate_return_height": "end_plate_return_height: 232 mm, estimated, basis: walk",
        "Series.end_frame_depth": "end_frame_depth: 50 mm, estimated, basis: walk",
        "Series.end_frame_width": "end_frame_width: 25 mm, estimated, basis: walk",
        "Series.end_frame_setback": "end_frame_setback: 1.25 mm, estimated, basis: walk",
        "Series.end_frame_wall": "end_frame_wall: 3 mm, estimated, basis: walk",
        "Series.end_frame_cut": "end_frame_cut: 11 mm, estimated, basis: walk",
        "Series.end_frame_alignment": "end_frame_alignment: outside",
        "Series.end_insert_bore": "end_insert_bore: 31 mm, estimated, basis: walk",
        "Series.end_insert_depth": "end_insert_depth: 73 mm, estimated, basis: walk",
        "Series.end_insert_lip": "end_insert_lip: 5 mm, estimated, basis: walk",
        "Series.end_insert_clearance": "end_insert_clearance: 2.5 mm, estimated, basis: walk",
        "Series.receiver_rings": "receiver_rings: 2",
        "Series.pin_layout": "pin_layout: top-vertical",
        "Series.insert_cap_offset": "insert_cap_offset: 154 mm, estimated, basis: walk",
        "Series.insert_cap_diameter": "insert_cap_diameter: 16 mm, estimated, basis: walk",
        "Series.receiver_outer_profile": "receiver_outer_profile: (0, 23), (68, 23), (80, 21.5)",
        "Series.receiver_inner_profile": "receiver_inner_profile: (0, 18), (20, 14), (106, 14)",
        "Series.receiver_length": "receiver_length: 80 mm, estimated, basis: walk",
        "Series.receiver_bore": "receiver_bore: 36 mm, estimated, basis: walk",
        "Series.pin_offset": "pin_offset: 48 mm, estimated, basis: walk",
        "Series.pin_hole": "pin_hole: 9 mm, estimated, basis: walk",
        "Series.receiver_od": "receiver_od: 46 mm, estimated, basis: walk",
        "Series.pin_exit": "pin_exit: 7 mm, estimated, basis: walk",
        "Series.bolt_hole": "bolt_hole: 17 mm", "Series.cross_od": "cross_od: 41 mm",
        "Series.lower_tie_od": "lower_tie_od: 23 mm, estimated, basis: walk",
        "Series.upper_tie_od": "upper_tie_od: 23 mm, estimated, basis: walk",
        "Series.castor_bar_height": "castor_bar_height: 25 mm, estimated, basis: walk",
        "Series.far_frame_inset": "far_frame_inset: 25 mm, estimated, basis: walk",
        "Series.leg_inset": "leg_inset: 25 mm, estimated, basis: walk",
        "Series.leg_radius": "leg_radius: 25 mm, estimated, basis: walk",
        "Series.leg_plate": "leg_plate: 25 mm, estimated, basis: walk",
        "Series.leg_hole": "leg_hole: 25 mm, estimated, basis: walk",
        "Series.leg_hole_pitch": "leg_hole_pitch: 25 mm, estimated, basis: walk",
        "Series.lower_tie_drop": "lower_tie_drop: 25 mm, estimated, basis: walk",
        "Series.fork_outer_radius": "fork_outer_radius: 25 mm, estimated, basis: walk",
        "Series.tongue_reach": "tongue_reach: 25 mm, estimated, basis: walk",
        "Series.fork_crown_offset": "fork_crown_offset: 25 mm, estimated, basis: walk",
        "Series.castor_bar_width": "castor_bar_width: 25 mm, estimated, basis: walk",
        "Series.support_width": "support_width: 25 mm, estimated, basis: walk",
        "Series.support_thickness": "support_thickness: 25 mm, estimated, basis: walk",
        "Series.support_run": "support_run: 25 mm, estimated, basis: walk",
        "Series.locator_width": "locator_width: 25 mm, estimated, basis: walk",
        "Series.locator_drop": "locator_drop: 25 mm, estimated, basis: walk",
        "Series.locator_radius": "locator_radius: 25 mm, estimated, basis: walk",
        "Series.intermediate_post_od": "intermediate_post_od: 24 mm, estimated, basis: walk",
        "Series.section_brace_od": "section_brace_od: 32 mm, estimated, basis: walk",
        "Series.diagonal_run": "diagonal_run: 251 mm",
        "Series.brace_inset": "brace_inset: 62 mm, estimated, basis: walk",
        "Series.frame_every": "frame_every: 3",
        "Series.bay_top_od": "bay_top_od: 21 mm", "Series.bay_bottom_od": "bay_bottom_od: 42 mm",
        "Series.diagonal_foot": "diagonal_foot: 61 mm",
        "Series.corner_gusset_leg": "corner_gusset_leg: 45 mm, estimated, basis: walk",
        "Series.corner_gusset_thickness": "corner_gusset_thickness: 4 mm, estimated, basis: walk",
        "Series.frame_plate_thickness": "frame_plate_thickness: 5 mm, estimated, basis: walk",
        "Series.frame_plate_size": "frame_plate_size: 191 mm, estimated, basis: walk",
        "Series.frame_opening_width": "frame_opening_width: 145 mm, estimated, basis: walk",
        "Series.frame_opening_height": "frame_opening_height: 145.134 mm, estimated, basis: walk",
        "Series.frame_corner_radius": "frame_corner_radius: 30.5 mm, estimated, basis: walk",
        "Series.frame_edge_radius": "frame_edge_radius: 3 mm, estimated, basis: walk",
        **{f"Series.{name}": f"{name}: {mm} mm, estimated, basis: walk" for name, mm in fork.items()},
        "Series.frame_inset": "frame_inset: 119 mm, estimated, basis: walk",
        "Series.chord_pitch": "chord_pitch: 249 mm, estimated, basis: walk",
        "Series.frame_post_inset": "frame_post_inset: 88 mm, estimated, basis: walk",
        "Series.section_brace_span": "section_brace_span: 186 mm, estimated, basis: walk",
        "Series.cross_wall": "cross_wall: 3 mm, estimated, basis: walk",
        "Series.centre_frame_setback": "centre_frame_setback: 11 mm, estimated, basis: walk",
        "Series.section_brace_rise": "section_brace_rise: 218 mm, estimated, basis: walk",
        "Series.diagonal_faces": "diagonal_faces: all", "Series.load_source": "load tables: Test Box 300 data sheet",
        "Series.load_page": "2026-01, page 2", "Series.not_published": "walk_series_fact",
        "Series.sources": "[ds] Test Box 300 data sheet, edition 2026-01",
        "Product.id": "test.box.3000", "Product.kind": "kind: straight", "Product.name": "3 m straight",
        "Product.finish": "finish: black",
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
        "Product.diagonal_cut": "diagonal_cut: flat",
        "Product.first_top_diagonal": "first_top_diagonal: up",
        "Product.top_panel_nodes": "top_panel_nodes: 31 mm, 411 mm, 834 mm, 1280 mm, 1720 mm, 2166 mm, 2589 mm, "
                                   "2969 mm from the start end",
        "Product.frame_centres": "frame_centres: 48.1728 mm, 2951.8272 mm from the start end",
        "Product.panel_run": "panel_run: 381.2 mm",
        "Product.opposed_panel_offset": "opposed_panel_offset: -8.5 mm",
        "Product.side_offsets": "side_offsets: (2.5, 0), (0, -2.5) mm along y",
        "Product.plan_spans": "plan_spans: 173.5–633 mm, 715–1082 mm from the start end",
        "Product.opposite_spans": "opposite_spans: 152.5–490 mm, 482–813 mm from the start end",
        "Product.diagonal_directions": "diagonal_directions: down, down",
        "Product.diagonal_spans": "diagonal_spans: 151–487.5 mm, 470–815 mm from the start end",
        "Product.top_spans": "top_spans: 148.5–476 mm, 482–801 mm from the start end",
        "Product.bottom_spans": "bottom_spans: 152–461 mm, 510–812 mm from the start end",
        "Product.internal_frames": "internal_frames: 651.125 mm, 1826 mm from the start end",
        "Product.castors": "castors: (326 mm, -92.7 mm, -4.625°), (825 mm, 93 mm, 174°)",
        "Product.omit_gussets": "omit_gussets: no end gussets on this length",
        "Product.frame_cutback": "frame_cutback: 14 mm, estimated, basis: walk",
        "Product.second_section_brace_od": "second_section_brace_od: 17 mm, estimated, basis: walk",
        "Product.plate_corner_cut": "plate_corner_cut: 56 mm, estimated, basis: walk",
        "Product.plate_edge_radius": "plate_edge_radius: 2 mm, estimated, basis: walk",
        "Product.bolt_edge_radius": "bolt_edge_radius: 1 mm, estimated, basis: walk",
        "Product.bolt_edge_bevel": "bolt_edge_bevel: 2 mm, estimated, basis: walk",
        "Product.plate_return_radius": "plate_return_radius: 3 mm, estimated, basis: walk",
        "Product.corner_plate_offset": "corner_plate_offset: 28 mm, estimated, basis: walk",
        "Product.corner_plate_radius": "corner_plate_radius: 4 mm, estimated, basis: walk",
        "Product.corner_plate_gap": "corner_plate_gap: 8 mm, estimated, basis: walk",
        "Product.castor_diameter": "castor_diameter: 73 mm, estimated, basis: walk",
        "Product.castor_tie_wall": "castor_tie_wall: 3.6 mm, estimated, basis: walk",
        "Product.rail_starts": "rail_starts: 133, 719 mm from the start pin plane",
        "Product.rail_counts": "rail_counts: 5, 6",
        "Product.leg_bore": "leg_bore: 6 mm, estimated, basis: walk",
        "Product.leg_front": "leg_front: 6 mm, estimated, basis: walk",
        "Product.leg_rear": "leg_rear: 6 mm, estimated, basis: walk",
        "Product.castor_trail": "castor_trail: 6 mm, estimated, basis: walk",
        "Product.castor_stud_height": "castor_stud_height: 6 mm, estimated, basis: walk",
        "Product.rolling_height": "rolling_height: 388 mm",
        "Product.cross_positions": "cross_positions: 313 mm, 2050.5 mm from the start end",
        "Product.cross_faces": "cross_faces: top, bottom",
        "Product.end_fitting": "end_fitting.pin_offset: 39 mm, estimated, basis: detail [ds]",
        "Product.insert_cap_layout": "insert_cap_layout: negative-y-vertical",
        "Product.insert_cap_offset": "insert_cap_offset: 164 mm, estimated, basis: walk",
        "Product.insert_cap_diameter": "insert_cap_diameter: 12 mm, estimated, basis: walk",
        "Product.insert_cap_inner_diameter": "insert_cap_inner_diameter: 6.5 mm, estimated, basis: walk",
        "Product.insert_cap_slot_angle": "insert_cap_slot_angle: 12.5°",
        "Product.insert_cap_bevel_angle": "insert_cap_bevel_angle: 18°",
        "Product.side_hole_diameter": "side_hole_diameter: 12 mm, estimated, basis: walk",
        "Product.side_hole_inset": "side_hole_inset: 234 mm, estimated, basis: walk",
        "Product.side_hole_pitch": "side_hole_pitch: 30 mm, estimated, basis: walk",
        "Product.side_hole_last_pitch": "side_hole_last_pitch: 22 mm, estimated, basis: walk",
        "Product.side_hole_bore": "side_hole_bore: 5 mm, estimated, basis: walk",
        "Product.insert_pin_hole": "insert_pin_hole: 14.5 mm, estimated, basis: walk",
        "Product.insert_pin_shank": "insert_pin_shank: 14 mm, estimated, basis: walk",
        "Product.bend_radius": "bend_radius: 19.4 mm, estimated, basis: detail",
        "Product.end_bend": "end_bend: yes",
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
    svg = render_contact_sheet(series, products, {}, {})
    shown = " ".join(texts(svg))
    for name in ("Series.receiver_outer_profile", "Series.receiver_inner_profile"):
        assert f"{expected[name]} (distance from the end, radius) in mm, estimated" in marked(svg)
    assert expected["Product.end_fitting"] in marked(svg)
    for name, text in expected.items():
        if ".insert_cap_" in name:
            assert text in marked(svg)
    assert expected["Product.bend_radius"] in marked(svg)
    assert expected["Product.opposed_panel_offset"] in marked(svg)
    assert expected["Product.side_offsets"] in marked(svg)
    assert expected["Product.plan_spans"] in marked(svg)
    assert expected["Product.top_spans"] in marked(svg)
    for field in ("bottom_spans", "internal_frames", "castors", "castor_diameter", "castor_tie_wall", "castor_stud_height", "castor_trail", "frame_cutback", "omit_gussets",
                  "leg_bore", "leg_front", "leg_rear", "rail_starts", "rail_counts",
                  "plate_corner_cut", "plate_edge_radius", "bolt_edge_radius",
                  "bolt_edge_bevel", "plate_return_radius", "corner_plate_offset", "corner_plate_radius", "corner_plate_gap"):
        assert expected[f"Product.{field}"] in marked(svg)
    assert "rolling_height:" not in marked(svg)
    assert shown.count("end_bend:") == 1
    assert "end_fitting.receiver_inner_profile: (0, 17.5), (14, 13), (92, 13)" in marked(svg)
    assert "end_fitting.receiver_outer_profile: (0, 24), (62, 24), (72, 21)" in marked(svg)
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
        "top_panel_nodes": "positions of the top and bottom panel boundaries",
        "panel_run": "distance each panel diagonal runs along the truss",
        "opposed_panel_offset": "shift of the bottom and +y face diagonals along x",
        "opposite_spans": "start and end positions of the bottom and +y face diagonals",
        "diagonal_directions": "directions of individual face diagonals",
        "diagonal_spans": "start and end positions of the diagonals",
        "top_spans": "start and end positions of the top diagonals",
        "bottom_spans": "start and end positions of the bottom diagonals",
        "internal_frames": "positions of the internal frames",
        "castors": "castor positions, directions, mounting details and single joining orientation",
        "omit_gussets": "absence of end gussets",
        "frame_cutback": "distance from each chord axis to the frame tube cut",
        "plate_corner_cut": "corner cut on this straight",
        "plate_edge_radius": "radius around the front edge of the plate",
        "bolt_edge_radius": "radius at the mouth of each bolt hole",
        "bolt_edge_bevel": "width of the 45 degree bevel at each bolt mouth",
        "plate_return_radius": "radius on the free edge of each plate return",
        "corner_plate_offset": "distance from the chord axis to the nearer diagonal edge of the corner plate",
        "corner_plate_radius": "radius on the two diagonal edges of each corner plate",
        "corner_plate_gap": "clear gap between the flats of adjacent corner plates",
        "castor_diameter": "wheel diameter",
        "castor_tie_wall": "wall thickness of the full-width castor tie",
        "leg_bore": "inside diameter of each leg socket",
        "leg_front": "distance to the socket bore towards negative Y",
        "leg_rear": "distance to the socket bore towards positive Y",
        "castor_trail": "distance along the truss from swivel axis to wheel axle",
        "castor_stud_height": "fastener height above the castor bar",
        "rolling_height": "overall height including castors",
        "tongue_root": "distance from the pin to the start of the tongue shoulder",
        "tongue_root_radius": "radius at the tongue shoulder",
        "tongue_nose_radius": "radius of the rounded tongue tip",
        "gusset_setback": "perpendicular distance from the chord axis to the near edge of the diagonal gusset",
        "gusset_width": "width across the diagonal gusset",
        "gusset_plate": "thickness of the diagonal gusset",
        "stack_inset": "distance from the pin to the stacking block centre",
        "stack_width": "length of the stacking block along the truss",
        "stack_depth": "projection of the stacking block below the chords",
        "stack_plate": "thickness of the seat above the stacking block",
        "stack_bevel": "horizontal run of the bevel on each side of the seat",
        "stack_lip": "projection of the lip beyond the chord axis",
        "stack_foot": "height of the straight side below the lower round",
        "stack_hole_pitch": "distance between the stacking plate hole centres",
        "stack_hole": "diameter of each stacking plate hole",
        "stack_countersink": "outside diameter of the stacking plate countersink",
        "stack_sink_depth": "depth of the stacking plate countersink",
        "backbone_od": "outside diameter of the lower centre rail",
        "backbone_rise": "height of the centre rail axis above the lower chord axes",
        "backbone_inset": "distance from the pin plane to each open rail end",
        "backbone_wall": "wall thickness of the lower centre rail",
        "stack_offset": "inward distance to the foot centre from each corner tube axis",
        "stack_hole_shift": "bore shift towards the end and the centre plane on each axis",
        "stack_counterbore": "diameter of the lower recess in each foot",
        "stack_counterbore_depth": "depth of the recess from the underside of each foot",
        "stack_block_hole": "diameter of the through bore in each foot",
        "stack_saddle_drop": "distance from the base to the lower saddle axis below it",
        "fork_slot": "clear width of the fork slot",
        "tongue_thickness": "thickness of the tongue",
        "fork_reach": "distance from the pin centre to the fitting tip",
        "fork_nose_radius": "radius of the rounded fitting tip",
        "fork_root": "distance from the pin centre to the start of the root curve",
        "fork_root_radius": "radius at the root of the fork and tongue",
        "fork_pin": "diameter of the pin holes in the fork and tongue",
        "fork_spotface": "diameter of the flat recess around each fork pin hole",
        "fork_fillet": "fillet radius at the bottom of each recess",
        "fork_outer_floor": "distance from the chord axis to the outer recess floor",
        "fork_inner_floor": "distance from the chord axis to the inner recess floor",
        "fork_shank": "distance from the pin centre to the chord joint",
        "plan_brace_od": "diameter of the top and bottom diagonals",
        "plan_brace_wall": "wall thickness of the top and bottom diagonals",
        "side_offsets": "lateral offsets of the side diagonals",
        "plan_spans": "start and end positions of the top and bottom diagonals",
        "cross_positions": "positions of the cross tube pairs",
        "cross_faces": "faces carrying the cross tubes at each position",
        "corner_gusset_leg": "length of each equal leg of the triangular corner gussets",
        "corner_gusset_thickness": "thickness of the corner gussets along the truss",
        "frame_plate_thickness": "thickness of each end frame plate",
        "frame_plate_size": "side length of the square frame plate before cutting the chord notches",
        "frame_opening_width": "width of the opening in the frame plate",
        "frame_opening_height": "height of the opening in the frame plate",
        "frame_corner_radius": "corner radius of the opening in the frame plate",
        "frame_edge_radius": "radius of the rolled outer edge of the frame plate",
        "frame_centres": "positions of the two end frames",
        "frame_inset": "distance from each end to the centre of the end frame",
        "chord_pitch": "distance between adjacent chord centres in the model",
        "frame_post_inset": "distance from each end to the vertical frame posts",
        "section_brace_span": "width across the section between the brace intersections with the cross tube axes",
        "cross_wall": "wall thickness of the frame tubes",
        "centre_frame_setback": "distance from a chord axis to the flat cut on each frame member",
        "section_brace_rise": "vertical distance between the section brace intersections with the post axes",
        "section_directions": "directions of the braces inside the truss",
        "brace_pitch": "brace panel spacing",
        "brace_wall": "brace wall",
        "brace_od": "brace diameter",
        "chord_od": "chord diameter",
        "chord_wall": "chord wall",
        "diagonal_faces": "faces with diagonals",
        "first_diagonal": "direction of the first diagonal",
        "diagonal_cut": "cut at the ends of the side diagonals",
        "first_top_diagonal": "direction of the first diagonal on top and underneath",
        "cross_tubes": "arrangement of cross tubes",
        "end_plate": "connection plate thickness and shape (drawn as a plain ring)",
        "end_plate_bar": "width of the connection plate's bars",
        "end_plate_recess": "recess at the ends of the side bars",
        "end_plate_inset": "inset of the side bars",
        "end_plate_height": "height of the side bars",
        "end_plate_chamfer": "cut at the outer corners of the side bars",
        "end_plate_return": "depth of the returns on the side bars",
        "end_plate_return_height": "height of the returns on the side bars",
        "end_frame_depth": "depth of the end frame",
        "end_frame_width": "width of an end frame member",
        "end_frame_setback": "inward offset of the frame members from the outside of the section",
        "end_frame_wall": "wall thickness of the end frame tube",
        "end_frame_cut": "change in length across each end of a frame tube",
        "end_frame_alignment": "alignment of the end frame",
        "end_insert_bore": "inside diameter of the chord insert",
        "end_insert_depth": "depth of the chord insert",
        "end_insert_lip": "exposed length of the chord insert",
        "end_insert_clearance": "radial gap between the insert and the chord",
        "end_insert_profile": "shape of the chord insert and its bevels",
        "receiver_rings": "number of identification rings on the receiver",
        "pin_layout": "orientation of the receiver pin holes",
        "insert_cap_offset": "distance from each end to the insert cap centres",
        "insert_cap_diameter": "diameter of the insert caps",
        "insert_cap_layout": "orientation of the insert caps",
        "insert_cap_inner_diameter": "inside diameter of the slotted insert caps",
        "insert_cap_slot_angle": "opening angle of the insert cap slots",
        "insert_cap_bevel_angle": "bevel angle of the insert caps",
        "side_hole_diameter": "diameter of the transverse chord holes",
        "side_hole_inset": "distance from the pin plane to the first transverse hole",
        "side_hole_pitch": "spacing between the two transverse holes",
        "side_hole_last_pitch": "spacing from the second to the third retaining pin",
        "side_hole_bore": "inside diameter of the retaining pins",
        "insert_pin_hole": "diameter of the insert pin holes",
        "insert_pin_shank": "shank diameter of the insert pins",
        "receiver_profile": "shape of the receiver and its identification rings",
        "end_fitting": "plate or receiver and end frame dimensions",
        "bend_radius": "bend radius of the diagonal braces",
        "receiver_outer_profile": "outer profile of the receiver",
        "receiver_inner_profile": "inner profile of the receiver",
        "receiver_length": "length of the receiver",
        "receiver_bore": "diameter of the receiver opening",
        "pin_offset": "distance from the end to the pin centre",
        "receiver_od": "outside diameter of the receiver",
        "pin_hole": "diameter of the pin hole at the entrance",
        "pin_exit": "diameter of the pin hole at the exit",
        "bolt_centres": "distance between bolt hole centres",
        "bolt_centres_vertical": "vertical distance between bolt hole centres",
        "bolt_centres_inner": "horizontal distance between inner bolt hole centres",
        "bolt_hole": "bolt hole diameter",
        "cross_od": "diameter of cross tubes and end frames",
        "lower_tie_od": "diameter of the lower ties between frames",
        "upper_tie_od": "diameter of the upper ties between frames",
        "castor_bar_height": "height of the rectangular castor bars",
        "far_frame_inset": "distance from the fork pins to the far frame",
        "fork_od": "turned diameter of the cylindrical fork and tongue blanks",
        "chord_corner": "outside corner radius of the square chords",
        "leg_height": "overall height of a barrel including both captures",
        "capture_reach": "distance from the socket axis to each free edge of its capture",
        "capture_clip": "setback of the diagonal cut on both edges touching the frame",
        "capture_tab": "width of the two opposed flush tabs at each receiver end",
        "gusset_wall": "wall of the rectangular upper gusset tubes",
        "gusset_run": "distance across the tie from the post face to the inner tip of the gusset",
        "bumper_width": "full bumper width along X",
        "bumper_height": "full bumper height",
        "bumper_depth": "projection of each bumper beyond the chord face",
        "bumper_bevel": "edge setback on the outer bumper face",
        "bumper_neck": "width across the bumper at the outer mounting holes",
        "bumper_notch": "height of each narrow section of a bumper",
        "bumper_outer": "vertical distance from centre to the outer mounting holes",
        "bumper_inner": "vertical distance from centre to the inner mounting holes",
        "bumper_hole": "diameter of each bumper mounting hole",
        "bumper_recess": "diameter of the recess at each bumper mounting hole",
        "rail_hole": "diameter of each vertical hole along the upper centre rail",
        "rail_pitch": "spacing of successive holes in each length of centre rail",
        "tie_hole": "diameter of the tie holes and any matching post holes",
        "tie_offset": "distance to each vertical hole from the centre of its tie pattern",
        "tie_shift": "shift of the intermediate tie pattern towards negative Y",
        "post_hole": "diameter of the small holes through the posts",
        "post_offset": "vertical distance from centre to each small axial hole in a post",
        "end_hole": "diameter of the larger axial holes in the end posts and ties",
        "end_offset": "vertical distance from centre to the larger axial holes in an end post",
        "rail_starts": "first hole positions along the upper centre rail",
        "rail_counts": "hole counts along each centre rail section",
        "gusset_inner": "clear gap between the inner gusset edges at the upper tie",
        "gusset_outer": "span over the outer gusset edges at the upper tie",
        "tie_pitch": "distance between the two holes in an intermediate tie",
        "leg_inset": "distance from pin plane to socket axis",
        "leg_radius": "outside radius of each leg socket",
        "leg_plate": "thickness of each socket flange",
        "leg_hole": "diameter of each transverse socket hole",
        "leg_hole_pitch": "vertical spacing of the socket holes",
        "lower_tie_drop": "distance below the lower chord axes to the lower rails",
        "fork_outer_radius": "outside rounding radius of each fork cheek",
        "tongue_reach": "distance from the pin to the rounded tongue tip",
        "fork_crown_offset": "distance from the pin to the centre of the fork tip arc",
        "castor_bar_width": "width along x of the castor bars",
        "support_width": "width along x of each inclined support",
        "support_thickness": "outside depth across each inclined support",
        "support_run": "inward run of the inclined support to the bar top",
        "locator_width": "width along x of each stacking locator",
        "locator_drop": "height of the locator under the end rail",
        "locator_radius": "radius of the recess on each locator end",
        "intermediate_post_od": "diameter of the intermediate posts",
        "section_brace_od": "diameter of the internal diagonals",
        "extent": "extent (see its lines)",
        "extent_default": "centre taken as the middle where no extent is given",
        "frame_layout": "layout and member sizes of frame and bracing (simplified)",
        "weight": "weight",
    }
    # Of no kind, so that every name applies; chord wall is estimated in the record.
    record = dataclasses.replace(one(products, "test.box.3000"), kind="", not_published=tuple(words))
    series = dataclasses.replace(series, not_published=())
    record = dataclasses.replace(record, series=series)
    left_out = words | {"end_plate": "connection plate thickness (no plate is drawn)",
                        "bolt_centres_inner": "distance between inner bolt hole centres"}
    assert cell_marks(series, record, {}) == (
        f"! Not published: {', '.join(left_out.values())}; estimated: chord wall")
    model = dataclasses.replace(generate(one(products, "test.box.3000")), estimated=tuple(words))
    record = dataclasses.replace(record, not_published=())
    assert cell_marks(series, record, {record.id: model}) == (
        f"! estimated: {', '.join(words[name] for name in sorted(words))}")


def test_frame_centres_describe_the_type_of_end_frame(fixture_catalog, tmp_path):
    series, products, _, _ = sheet_inputs(fixture_catalog, tmp_path)
    p = one(products, "test.box.3000")
    model = dataclasses.replace(generate(p), estimated=("frame_centres",))
    p = dataclasses.replace(p, frame_centres=(105, 2896))
    assert "positions of the two end frame plates" not in cell_marks(series, p, {p.id: model})
    series = dataclasses.replace(series, frame_plate_thickness=series.chord_wall)
    p = dataclasses.replace(p, series=series)
    assert "positions of the two end frame plates" in cell_marks(series, p, {p.id: model})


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


@pytest.mark.parametrize("rings", [0, 1])
def test_receiver_key_names_the_two_end_tubes(fixture_catalog, tmp_path, rings):
    series, products, _, _ = sheet_inputs(fixture_catalog, tmp_path)
    series = dataclasses.replace(series, receiver_rings=rings)
    record = dataclasses.replace(one(products, "test.box.3000"), series=series)
    svg = render_contact_sheet(series, [record], {}, {})
    assert f"receiver_rings: {rings}" in texts(svg)
    shown = key(svg)
    assert "top tubes of the end frames" in shown
    assert "receiver details" in shown
    if rings == 0:
        model = dataclasses.replace(generate(one(products, "test.box.3000")), estimated=("receiver_profile",))
        assert "identification rings" not in cell_marks(series, record, {record.id: model})


def test_plan_brace_sheet_links_the_horizontal_faces_and_separates_the_sides(fixture_catalog, tmp_path):
    series, products, _, _ = sheet_inputs(fixture_catalog, tmp_path)
    p = one(products, "test.box.3000")
    series = dataclasses.replace(series, receiver_rings=1, plan_brace_od=dataclasses.replace(series.chord_wall, value=20),
                                 plan_brace_wall=series.chord_wall, corner_gusset_leg=series.chord_wall)
    record = dataclasses.replace(p, series=series, diagonal_spans=((166, 2834),), top_spans=((152, 2848),))
    estimates = ("diagonal_spans", "top_spans", "first_diagonal", "first_top_diagonal")
    models = {record.id: dataclasses.replace(generate(p), estimated=estimates)}
    svg = render_contact_sheet(series, [record], models, {})
    assert "bottom diagonals follow the same spans" in key(svg)
    assert "triangular corner gussets" in key(svg)
    assert "diagonal_spans: 166–2834 mm" in marked(svg)
    assert "top_spans: 152–2848 mm" in marked(svg)
    words = cell_marks(series, record, models)
    for noun in ("positions", "diameter", "wall thickness"):
        assert f"{noun} of the top and bottom diagonals" in words
    assert "positions of the side diagonals" in words
    assert "direction of the first side diagonal" in words


def test_castor_sheet_distinguishes_the_two_heights_and_the_lower_web(fixture_catalog, tmp_path):
    series, products, _, _ = sheet_inputs(fixture_catalog, tmp_path)
    p = one(products, "test.box.3000")
    series = dataclasses.replace(series, receiver_rings=1, plan_brace_od=series.chord_wall)
    record = dataclasses.replace(p, series=series, castors=((210.4, -87, -9.125), (2750, 87, 173.25)),
                                 rolling_height=dataclasses.replace(series.height, value=392),
                                 castor_diameter=dataclasses.replace(series.chord_wall, value=74),
                                 top_spans=((171, 2829),), bottom_spans=((225, 2775),), internal_frames=(1480,))
    model = dataclasses.replace(generate(p), estimated=("castors", "top_spans", "bottom_spans", "internal_frames"))
    svg = render_contact_sheet(series, [record], {record.id: model}, {})
    assert "bottom diagonals follow the same spans" not in key(svg)
    assert "projected treads" in key(svg) and "rolling_height" in key(svg)
    assert "castors: (210.4 mm, -87 mm, -9.125°), (2750 mm, 87 mm, 173.25°)" in marked(svg)
    words = cell_marks(series, record, {record.id: model})
    for item in ("top diagonals", "bottom diagonals", "internal frames"):
        assert f"positions of the {item}" in words


def test_bottom_rails_are_distinct_from_top_bracing_in_the_plan_key_and_estimates(fixture_catalog, tmp_path):
    series, products, _, _ = sheet_inputs(fixture_catalog, tmp_path)
    p = one(products, "test.box.3000")
    series = dataclasses.replace(series, receiver_rings=2, cross_tubes="bottom", diagonal_faces="sides-and-top")
    record = dataclasses.replace(p, series=series, diagonal_spans=((151, 2849),), top_spans=((144, 2856),),
                                 cross_positions=(132, 2868))
    estimates = ("diagonal_spans", "top_spans", "cross_positions", "cross_od", "first_top_diagonal")
    models = {record.id: dataclasses.replace(generate(p), estimated=estimates)}
    svg = render_contact_sheet(series, [record], models, {})
    assert "top diagonals and top tubes of the end frames" in key(svg)
    assert "bottom rails, inner diagonals and receiver details appear only in the standard model" in key(svg)
    assert "diagonal_spans: 151–2849 mm" in marked(svg)
    assert "cross_positions: 132 mm, 2868 mm" in marked(svg)
    words = cell_marks(series, record, models)
    for phrase in ("positions of the bottom rails", "diameter of the bottom rails", "positions of the side diagonals",
                   "positions of the top diagonals", "direction of the first diagonal on top"):
        assert phrase in words
    assert "pairs" not in words and "underneath" not in words


def test_ladder_sheet_distinguishes_rung_sizes_and_preserves_section_stations(fixture_catalog, tmp_path):
    series, products, _, _ = sheet_inputs(fixture_catalog, tmp_path)
    p = one(products, "test.box.3000")
    series = dataclasses.replace(series, receiver_rings=2, cross_tubes="ladder", diagonal_faces="sides-and-top",
                                 cross_wall=series.chord_wall)
    stations = (95, 1234.567891, 2905)
    record = dataclasses.replace(p, series=series, section_braces=stations, cross_positions=stations)
    model = dataclasses.replace(generate(p), estimated=("cross_od", "cross_positions"))
    svg = render_contact_sheet(series, [record], {record.id: model}, {})
    assert "ladder rungs, inner diagonals and receiver details appear only in the standard model" in key(svg)
    assert "cross_positions: 95 mm, 1234.567891 mm" in marked(svg)
    assert "section_braces: 95 mm, 1234.567891 mm" in marked(svg)
    words = cell_marks(series, record, {record.id: model})
    for noun in ("positions", "diameter", "wall thickness"):
        assert f"{noun} of the ladder rungs" in words
    assert "wall thickness of the frame tubes" not in words


def test_top_ladder_sheet_names_the_visible_rungs_and_the_three_matching_faces(fixture_catalog, tmp_path):
    series, products, _, _ = sheet_inputs(fixture_catalog, tmp_path)
    p = one(products, "test.box.3000")
    series = dataclasses.replace(series, receiver_rings=0, cross_tubes="top-ladder", diagonal_faces="all")
    record = dataclasses.replace(p, series=series, diagonal_spans=((151, 2849),), top_spans=((165, 2835),),
                                 cross_positions=(132, 2868))
    estimates = ("diagonal_spans", "top_spans", "cross_positions", "cross_od", "cross_wall", "first_top_diagonal")
    models = {record.id: dataclasses.replace(generate(p), estimated=estimates)}
    svg = render_contact_sheet(series, [record], models, {})
    assert "top diagonals and ladder rungs" in key(svg)
    assert "side and bottom diagonals, posts, lower end tubes" in key(svg)
    assert "diagonal_spans: 151–2849 mm" in marked(svg)
    assert "cross_positions: 132 mm, 2868 mm" in marked(svg)
    words = cell_marks(series, record, models)
    for noun in ("positions", "diameter", "wall thickness"):
        assert f"{noun} of the top ladder rungs" in words
    assert "positions of the side and bottom diagonals" in words
    assert "positions of the top diagonals" in words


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


@pytest.mark.parametrize("changes", [
    {"cross_tubes": "raised-backbone"}, {"cross_tubes": "full-frames"}, {"pin_layout": "horizontal-mixed"},
    {"stack_offset": 1, "end_plate": 1}])
def test_the_words_for_one_series_do_not_change_those_of_the_next(fixture_catalog, tmp_path, changes):
    series, products, _, _ = sheet_inputs(fixture_catalog, tmp_path)
    before = dict(contact_sheet._WORDS), dict(contact_sheet._WORDS_TWO_BARS)
    figures = {name: series.chord_wall if value == 1 else value for name, value in changes.items()}
    changed = dataclasses.replace(series, **figures)
    cell_marks(changed, dataclasses.replace(one(products, "test.box.3000"), series=changed), {})
    assert (contact_sheet._WORDS, contact_sheet._WORDS_TWO_BARS) == before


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


def test_fork_lengths_are_measured_between_pin_planes(fixture_catalog):
    series = next(s for s in fixture_catalog.series if s.id == "test.box")
    series = dataclasses.replace(series, fork_reach=series.chord_wall)
    assert "between the fork and tongue pin centres" in key(render_contact_sheet(series, [], {}, {}))


def test_stacked_forks_use_the_start_pin_plane_and_staggered_ties(fixture_catalog):
    series = next(s for s in fixture_catalog.series if s.id == "test.box")
    series = dataclasses.replace(series, fork_reach=series.chord_od, stack_inset=series.chord_od)
    legend = key(render_contact_sheet(series, [], {}, {}))
    assert "two forks and two tongues" in legend
    assert "start pin plane" in legend
    assert "alternate" in legend


def test_corner_feet_get_a_key_for_paired_ties_and_the_lower_rail(fixture_catalog):
    series = next(s for s in fixture_catalog.series if s.id == "test.box")
    series = dataclasses.replace(series, stack_offset=series.chord_od, stack_plate=series.chord_wall)
    legend = key(render_contact_sheet(series, [], {}, {}))
    assert "four feet" in legend and "lower centre rail" in legend


def test_through_drilled_feet_have_alternating_ties_and_no_centre_rail(fixture_catalog):
    series = next(s for s in fixture_catalog.series if s.id == "test.box")
    series = dataclasses.replace(series, stack_offset=series.chord_od, stack_plate=series.chord_wall,
                                 stack_block_hole=series.chord_wall)
    legend = key(render_contact_sheet(series, [], {}, {}))
    assert "four feet" in legend and "alternate" in legend and "centre rail" not in legend


def test_key_identifies_triangular_gussets_in_the_standard_model(fixture_catalog, tmp_path):
    series, products, generated, thumbs = sheet_inputs(fixture_catalog, tmp_path)
    series = dataclasses.replace(series, corner_gusset_leg=series.chord_od, corner_gusset_thickness=series.chord_wall)
    svg = render_contact_sheet(series, products, generated, thumbs)
    assert "triangular corner gussets" in svg


def test_corner_plate_sheet_marks_the_stations_and_joint_orientation(fixture_catalog, tmp_path):
    series, products, _, _ = sheet_inputs(fixture_catalog, tmp_path)
    p = one(products, "test.box.3000")
    series = dataclasses.replace(series, end_plate_bars="clipped-corners", cross_tubes="alternating-frames",
                                 diagonal_faces="sides", end_plate_return=series.chord_wall)
    record = dataclasses.replace(p, series=series, section_braces=(825.123456,), diagonal_spans=((100, 610),))
    model = dataclasses.replace(generate(p), estimated=("frame_centres", "diagonal_spans", "section_braces"))
    svg = render_contact_sheet(series, [record], {record.id: model}, {})
    assert "corner plates, frames and ties" in key(svg)
    assert "section_braces: 825.123456 mm" in marked(svg)
    assert "diagonal_spans: 100–610 mm" in marked(svg)
    words = cell_marks(series, record, {record.id: model})
    assert "depth of the returns on the corner plates" in words
    assert "frame and tie positions and single joining orientation" in words


def test_corner_plate_sheet_with_independent_ties(fixture_catalog, tmp_path):
    series, products, _, _ = sheet_inputs(fixture_catalog, tmp_path)
    p = one(products, "test.box.3000")
    series = dataclasses.replace(series, end_plate_bars="clipped-corners", diagonal_faces="sides")
    record = dataclasses.replace(p, series=series, section_braces=(825.123456,),
                                 cross_positions=(1000.5,), diagonal_spans=((100, 610),))
    model = dataclasses.replace(generate(p), estimated=("cross_positions", "diagonal_spans", "section_braces"))
    svg = render_contact_sheet(series, [record], {record.id: model}, {})
    assert "pair of upper and lower ties" in key(svg)
    assert "section_braces: 825.123456 mm" in marked(svg)
    assert "diagonal_spans: 100–610 mm" in marked(svg)
    assert "cross_positions: 1000.5 mm" in marked(svg)
    without = dataclasses.replace(record, cross_positions=())
    svg = render_contact_sheet(series, [without], {record.id: model}, {})
    assert "cross_positions: none" in texts(svg) and "cross_positions: none" not in marked(svg)
    assert "single joining orientation" not in cell_marks(series, record, {record.id: model})
    staggered = dataclasses.replace(record, cross_positions=(410, 1000.5, 1730),
                                   cross_faces=("top", "both", "bottom"))
    model = dataclasses.replace(model, estimated=(*model.estimated, "cross_faces"))
    svg = render_contact_sheet(series, [staggered], {record.id: model}, {})
    assert "end frames and upper ties" in key(svg)
    assert "cross_faces: top, both, bottom" in marked(svg)
    words = cell_marks(series, staggered, {record.id: model})
    assert "faces carrying the cross tubes" in words and "cross tube pairs" not in words


def test_bolted_feet_get_their_own_plan_key(fixture_catalog):
    box = next(s for s in fixture_catalog.series if s.id == "test.box")
    series = dataclasses.replace(box, stack_offset=box.chord_od, stack_plate=box.chord_wall,
                                 end_plate=box.chord_wall, end_plate_bars="sides")
    legend = key(render_contact_sheet(series, [], {}, {}))
    assert "four feet" in legend and "paired ties" in legend and "plate faces" in legend
    corners = dataclasses.replace(series, cross_tubes="alternating", end_plate_bars="clipped-corners")
    assert "upper ties of the alternating layout and four feet" in key(render_contact_sheet(corners, [], {}, {}))
    assert "fork" not in legend and "centre rail" not in legend


def test_a_weight_worked_out_from_the_weight_per_length_says_so(fixture_catalog, tmp_path):
    series, products, generated, thumbs = sheet_inputs(fixture_catalog, tmp_path)
    straight = one(products, "test.box.3000")
    weight = dataclasses.replace(straight.weight, value=21.0, published=None, published_alt=None, estimated=True,
                                 basis="worked out", per_length="7 kg/m")
    record = dataclasses.replace(straight, weight=weight)
    cell = cells(render_contact_sheet(series, [record], generated, thumbs))[record.id]
    shown = " ".join(t.text for t in cell.findall(f"{SVG}text"))
    line = "weight: 21 kg, estimated, worked out from 7 kg/m, basis: worked out [ds p. 1]"
    assert line in shown
    marked = " ".join(t.text for t in cell.findall(f"{SVG}text") if t.get("class") == "marked")
    assert line in marked
    # The line of the estimates names the weight too.
    summary = shown[shown.index("! "):]
    assert "weight" in summary[summary.index("estimated:"):]
