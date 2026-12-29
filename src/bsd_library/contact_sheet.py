"""The contact sheet of a series: one SVG page with each product's picture, plan symbol and figures."""

import base64
import re
import textwrap
from decimal import Decimal
from pathlib import Path
from xml.sax.saxutils import escape, quoteattr

from .geometry import CORNERS, TWO_BARS, Generated
from .model import Product, Quantity, Series
# The one rule for which of a record's figures are estimates.
from .props import (BAY_SIZES, BLOCK_SIZES, CHAMFERED_END_SIZES, RECEIVER_SIZES, estimated_quantities, is_chamfered,
                    not_published_names, not_recorded_names)

_COLUMNS = 3
_MARGIN = 20
_PADDING = 10
_CELL_WIDTH = 360
_PAGE_WIDTH = 2 * _MARGIN + _COLUMNS * _CELL_WIDTH
_THUMB = 256
_SYMBOL_WIDTH, _SYMBOL_HEIGHT = _CELL_WIDTH - 2 * _PADDING, 100
_LINE = 16
_MARKED = "#a04000"
# Said on every sheet; the words for what is left out are in the guide alone.
_SIMPLIFIED = ('Every model is simplified. The guide (docs/install.md, "Every model is simplified") says what is never '
               "drawn, whatever the maker's part looks like.")
# How to read a plan symbol, as `_symbol` and the two generators draw it.
_KEY = ("Key: a straight's plan symbol, seen from above, shows its outline, the inner edges of its chords, the members "
        "of its top face between its end frames and, where one is drawn, the connection plate at each end. The end "
        "frames and the braces inside the truss are not in the symbol. A block's ways are named on the block's own "
        "axes. In its plan symbol, seen from above, +x points right and +y up the page, and +z points out of the page, "
        "towards you. A line from the centre to an edge marks a connection on that side. A diamond at the centre marks "
        "a connection on +z or -z.")
_KEY_RECEIVERS = ("Key: the plan symbol shows the outline, inner chord edges and top bracing. "
                  "The lines across the ends mark the top tubes of the end frames. "
                  "The inner diagonals and receiver details appear only in the standard model.")
# Added for a series that records a plate thickness: without one no plate is drawn.
_KEY_PLATES = (" A heavier or double outline at an edge marks a connection plate on that side. A plate on +z or -z "
               "is drawn as the outline of the section around the centre, which can fall on edges of the block and "
               "make them heavier too.")
# In its place for a series whose plate is two bars.
_KEY_PLATE_BARS = (" A connection plate is two bars. On a side of the block they are drawn at that edge as seen from "
                   "above: a short mark at each end of the edge where the bars stand upright, one long mark where they "
                   "lie across. A plate on +z or -z is drawn as its two bars, seen face on.")
# In its place for a series whose plate is four corner parts.
_KEY_PLATE_CORNERS = (" A connection plate is four corner parts, one in each corner of the section. On a side of a "
                      "block and at the end of a straight they are drawn as seen from above: two marks along that "
                      "edge, one for each corner seen there, each as long as a whole part is along the edge. The "
                      "outline of a small block can cut a mark short or leave it out. A plate on +z or -z is drawn as "
                      "its four parts, seen face on.")
# The names of the marked line in plain words; a name without them is printed as it is.
_WORDS = {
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
    "receiver_od": "outside diameter of the receiver",
    "receiver_bore": "diameter of the receiver opening",
    "pin_offset": "distance from the end to the pin centre",
    "pin_hole": "diameter of the pin hole at the entrance",
    "pin_exit": "diameter of the pin hole at the exit",
    "bolt_centres": "distance between bolt hole centres",
    "bolt_centres_inner": "distance between inner bolt hole centres",
    "bolt_hole": "bolt hole diameter",
    "cross_od": "diameter of cross tubes and end frames",
    "diagonal_run": "distance a diagonal runs along the truss",
    "bay_top_od": "diameter of the members across the top inside a bay",
    "bay_bottom_od": "diameter of the members across the bottom inside a bay",
    "diagonal_foot": "distance of a diagonal's foot from a frame",
    "brace_inset": "distance from each end to the brace panels",
    "extent": "extent (see its lines)",
    "extent_default": "centre taken as the middle where no extent is given",
    "frame_layout": "layout and member sizes of frame and bracing (simplified)",
    "section_braces": "places of the braces inside the truss",
    "side_braces": "places of the braces in the sides of the block",
    "block_frame_depth": "depth of the frames in a corner block",
    "block_frame_width": "width of a frame member in a corner block",
    "block_end_chamfer": "cut at the outer corners of the bars between the tube ends of a corner block",
}
# The words of the parts that name what is left out, where they differ: nothing of it is drawn.
_WORDS_LEFT_OUT = _WORDS | {"end_plate": "connection plate thickness (no plate is drawn)"}
# The words for a plate that is two bars, whose shape is not simplified to a ring.
_WORDS_TWO_BARS = _WORDS | {"end_plate": "connection plate thickness"}
# The words for a plate that is four corner parts.
_WORDS_CORNERS = _WORDS_TWO_BARS | {
    "end_plate_bar": "reach of a corner part of the connection plate",
    "end_plate_return": "depth of the strips behind the corner parts",
}
_WORDS_HORIZONTAL = _WORDS_TWO_BARS | {
    "end_plate_inset": "inset of the horizontal bars",
    "end_plate_height": "span of the horizontal bars",
    "end_plate_chamfer": "cut at the outer corners of the horizontal bars",
    "end_plate_return": "depth of the returns on the horizontal bars",
}
# The words for a block with chamfered plates, whose bars stand on its sides and may lie on its top and bottom.
_WORDS_CUT_BLOCK = _WORDS_TWO_BARS | {
    "end_plate_inset": "inset of the plate bars",
    "end_plate_height": "length of the plate bars",
    "end_plate_chamfer": "cut at the outer corners of the plate bars",
    "end_plate_return": "depth of the legs behind the plate bars",
    "end_frame_depth": "depth of the frames",
    "end_frame_width": "width of a frame member",
    "end_frame_alignment": "alignment of the frames",
}
# Characters XML cannot hold, escaped or not.
_UNWRITABLE = re.compile("[^\t\n\r\x20-\ud7ff\ue000-\ufffd\U00010000-\U0010ffff]")


def render_contact_sheet(series: Series, products: list[Product], generated: dict[str, Generated],
                         thumbs: dict[str, Path]) -> str:
    """The sheet of `products`, in the order given, as a self-contained SVG.

    `generated` and `thumbs` are keyed by product ID; a product may be absent from either.
    """
    page: list[str] = []
    y = _MARGIN
    for text, size, is_marked in _header(series):
        for line in _wrap(text, (_PAGE_WIDTH - 2 * _MARGIN) // 8, break_long_words=False):
            y += size + 6
            page.append(_text(_MARGIN, y, line, size, *_style(is_marked)))
    y += _PADDING

    scale = _symbol_scale([generated[p.id] for p in products if p.id in generated])
    cells = [_cell(p, generated.get(p.id), thumbs.get(p.id), scale) for p in products]
    for first in range(0, len(cells), _COLUMNS):
        row = cells[first:first + _COLUMNS]
        height = max(height for _, height in row)
        for column, (parts, _) in enumerate(row):
            x = _MARGIN + column * _CELL_WIDTH
            page.append(f'<g transform="translate({x},{y})">')
            page.append(f'<rect width="{_CELL_WIDTH}" height="{height}" fill="none" stroke="#bbbbbb"/>')
            page += parts
            page.append("</g>")
        y += height

    height = y + _MARGIN
    return "\n".join([
        f'<svg xmlns="http://www.w3.org/2000/svg" width="{_PAGE_WIDTH}" height="{height}" '
        f'viewBox="0 0 {_PAGE_WIDTH} {height}" font-family="sans-serif">',
        f'<rect width="{_PAGE_WIDTH}" height="{height}" fill="#ffffff"/>',
        *page,
        "</svg>\n",
    ])


def _header(series: Series) -> list[tuple[str, int, bool]]:
    """The lines above the cells, each with its font size and whether it is marked."""
    system = series.connection_system or "none"
    if series.connection_system_published:
        system += f" (maker's name: {series.connection_system_published})"
    identity = f"brand_id: {series.brand_id}, category: {series.category}, profile: {series.profile}"
    lines = [(f"{series.brand} {series.name}", 20, False), (identity, 13, False),
             (f"connection system: {system}", 13, False), ("sources:", 13, False)]
    lines += [
        (f"[{s.key}] {s.title}, edition {s.edition}, {s.url} ({s.access}, retrieved {s.retrieved})", 12, False)
        for s in series.sources.values()
    ]
    lines += [(text, 12, is_marked) for text, is_marked in _series_facts(series)]
    if series.end_plate_bars == CORNERS:
        plates = _KEY_PLATE_CORNERS
    elif series.end_plate_bars in TWO_BARS:
        plates = _KEY_PLATE_BARS
    else:
        plates = _KEY_PLATES
    if series.end_plate is None:
        plates = ""
    key = _KEY_RECEIVERS if series.receiver_rings else _KEY + plates
    return lines + [(_SIMPLIFIED, 12, False), (key, 12, False)]


def _series_facts(series: Series) -> list[tuple[str, bool]]:
    """What the record says of the series, a line each, and whether the line is marked as an estimate."""
    facts = []
    if series.cross_section_reference:
        facts.append((f"cross_section_reference: {series.cross_section_reference}", False))
    for name in ("width", "height", "chord_od", "chord_wall", "brace_od", "brace_wall", "brace_pitch", "end_plate",
                 "end_plate_bar", "end_plate_recess", *CHAMFERED_END_SIZES, *BLOCK_SIZES, "bolt_centres",
                 "bolt_centres_inner", "bolt_hole", *RECEIVER_SIZES, "cross_od", "diagonal_run", "brace_inset", *BAY_SIZES):
        quantity = getattr(series, name)
        if quantity is not None:
            facts.append((f"{name}: {_figure(quantity)}", quantity.estimated))
    for name, value in (("diagonal_faces", series.diagonal_faces),
                        ("cross_tubes", series.cross_tubes),
                        ("brace_verticals", "yes" if series.brace_verticals else ""),
                        ("frame_every", series.frame_every),
                        ("end_plate_bars", series.end_plate_bars),
                        ("end_frame_alignment", series.end_frame_alignment),
                        ("receiver_rings", series.receiver_rings),
                        ("joint_hardware", series.joint_hardware),
                        ("finishes", ", ".join(series.finishes))):
        if value:
            facts.append((f"{name}: {value}", False))
    # A pointer to the maker's document only: no load value is ever shown.
    source = series.sources.get(series.load_source)
    if source is not None:
        page = f", page {series.load_page}" if series.load_page else ""
        facts.append((f"load tables: {source.title}, {source.edition}{page}", False))
    return facts


def _figure(quantity: Quantity) -> str:
    """One figure with its unit, how the maker prints it or why it is estimated, and where it is from."""
    text = f"{_number(quantity.value)} {quantity.unit}"
    published = ", ".join(figure for figure in (quantity.published, quantity.published_alt) if figure)
    if published:
        text += f" ({published})"
    if quantity.estimated:
        text += f", estimated, basis: {quantity.basis}"
    if quantity.source:
        page = f" p. {quantity.page}" if quantity.page else ""
        text += f" [{quantity.source}{page}]"
    return text


def _symbol_scale(models: list[Generated]) -> float:
    """Pixels per metre at which the largest plan symbol of all fits its place."""
    scales = []
    for gen in models:
        for axis, room in enumerate((_SYMBOL_WIDTH, _SYMBOL_HEIGHT)):
            values = [point[axis] for line in gen.symbol for point in line]
            if values and max(values) > min(values):
                scales.append(room / (max(values) - min(values)))
    return min(scales, default=1.0)


def _cell(product: Product, gen: Generated | None, thumb: Path | None, scale: float) -> tuple[list[str], int]:
    """The elements of one product's cell, placed from its top left corner, and its height."""
    parts: list[str] = []
    if thumb is not None:
        data = base64.b64encode(thumb.read_bytes()).decode("ascii")
        parts.append(f'<image x="{(_CELL_WIDTH - _THUMB) // 2}" y="{_PADDING}" width="{_THUMB}" '
                     f'height="{_THUMB}" href="data:image/png;base64,{data}"/>')
    y = _PADDING + _THUMB + _PADDING
    if gen is None:
        parts.append(_text(_PADDING, y + _SYMBOL_HEIGHT // 2, "no model", 16, _MARKED))
    else:
        parts += _symbol(product.id, gen, y, scale)
    y += _SYMBOL_HEIGHT + _PADDING

    wrap = (_CELL_WIDTH - 2 * _PADDING) // 7
    lines = _facts(product)
    marked = _marked(product, gen)
    if marked:
        lines.append((marked, True))
    for text, is_marked in lines:
        for line in _wrap(text, wrap):
            y += _LINE
            parts.append(_text(_PADDING, y, line, 12, *_style(is_marked)))
    return parts, y + _PADDING


def _symbol(ident: str, gen: Generated, top: int, scale: float) -> list[str]:
    """The plan symbol seen from above, with +y up the page, in the middle of its place."""
    points = [point for line in gen.symbol for point in line]
    if not points:
        return []
    xs, ys = [x for x, _ in points], [y for _, y in points]
    left = _PADDING + (_SYMBOL_WIDTH - (max(xs) - min(xs)) * scale) / 2 - min(xs) * scale
    middle = top + _SYMBOL_HEIGHT / 2 + (max(ys) + min(ys)) / 2 * scale
    lines = [
        '<polyline fill="none" stroke="#000000" points="'
        + " ".join(f"{left + x * scale:.2f},{middle - y * scale:.2f}" for x, y in line)
        + '"/>'
        for line in gen.symbol
    ]
    return [f'<g class="symbol" data-id={_attribute(ident)}>', *lines, "</g>"]


def _facts(product: Product) -> list[tuple[str, bool]]:
    """What the record says of the product, a line each, and whether the line is marked as an estimate."""
    lines = [product.name, product.id]
    if product.kind:
        lines.append(f"kind: {product.kind}")
    lines.append(f"part numbers: {', '.join(product.part_numbers) or 'none'}")
    if product.kind == "junction" and product.ways:
        lines.append(f"ways: {', '.join(product.ways)}")
    if product.kind == "junction" and product.through:
        lines.append(f"through: {product.through}")

    lines = [(line, False) for line in lines]
    lines += _dimensions(product)
    lines += [(f"extent {face}: {_figure(q)}", q.estimated) for face, q in product.extent.items()]
    if product.brace_panels is not None:
        lines.append((f"brace_panels: {product.brace_panels}", False))
    if product.panel_nodes:
        places = ", ".join(f"{place:g} mm" for place in product.panel_nodes)
        lines.append((f"panel_nodes: {places} from the start end", False))
    if product.panel_run is not None:
        lines.append((f"panel_run: {_number(product.panel_run)} mm", False))
    if product.first_diagonal:
        lines.append((f"first_diagonal: {product.first_diagonal}", False))
    if product.section_braces:
        places = ", ".join(f"{place:g} mm" for place in product.section_braces)
        lines.append((f"section_braces: {places} from the start end", False))
    if product.first_section_brace:
        lines.append((f"first_section_brace: {product.first_section_brace}", False))
    if product.section_directions:
        lines.append((f"section_directions: {', '.join(product.section_directions)}", False))
    for brace in product.side_braces:
        lines.append((f"side_braces: {brace.side} from {brace.low:g} mm on {product.through} at the lower tube to "
                      f"{brace.high:g} mm at the upper one", False))

    lines.append(_line("weight", product.weight, _missing(product, "weight")))
    if product.power is not None:
        lines.append(_line("power", product.power, _missing(product, "power")))

    after = [f"status: {product.status}, rev {product.rev}"]
    if product.status_reason:
        after.append(f"reason: {product.status_reason}")
    if product.discontinued:
        after.append("discontinued")
    if product.notes:
        after.append(f"notes: {product.notes}")
    return lines + [(line, False) for line in after]


def _dimensions(product: Product) -> list[tuple[str, bool]]:
    """A line for each dimension of the product, and whether it is marked as an estimate."""
    if product.kind != "straight":
        if not product.size:
            return [(f"size: {_missing(product, 'size')}", False)]
        return [_line(axis, product.size.get(axis), _missing(product, "size")) for axis in "xyz"]
    series = product.series
    section = (series.width, series.height)
    width, height = ("not published" if q is None else _number(q.value) for q in section)
    lines = [_line("length", product.length, _missing(product, "length")),
             (f"section: {width} x {height} mm (see the series)", any(q and q.estimated for q in section))]
    if series.cross_section_reference == "centres" and any(section):
        lines.append(("width and height are between chord centres", False))
    return lines


def _missing(product: Product, fact: str) -> str:
    """What the sheet says in the place of an absent figure of the fact."""
    return "not recorded (see notes)" if fact in not_recorded_names(product) else "not published"


def _line(name: str, quantity: Quantity | None, missing: str) -> tuple[str, bool]:
    """The line of one figure of a product, and whether it is marked as an estimate."""
    if quantity is None:
        return f"{name}: {missing}", False
    return f"{name}: {_figure(quantity)}", quantity.estimated


def _marked(product: Product, gen: Generated | None) -> str:
    """The line of what is not published, not recorded or estimated, or "" if there is nothing."""
    estimated = sorted(estimated_quantities(product) | set(gen.estimated if gen else ()))
    bars = product.series.end_plate_bars
    if product.kind == "junction" and is_chamfered(product.series):
        estimated_words = _WORDS_CUT_BLOCK
    elif bars == CORNERS:
        estimated_words = _WORDS_CORNERS
    elif bars == "top-bottom":
        estimated_words = _WORDS_HORIZONTAL
    else:
        estimated_words = _WORDS_TWO_BARS if bars in TWO_BARS else _WORDS
    notes = [f"{label}: {', '.join(words.get(name, name) for name in names)}"
             for label, names, words in (("Not published", not_published_names(product), _WORDS_LEFT_OUT),
                                         ("published but not recorded", not_recorded_names(product), _WORDS_LEFT_OUT),
                                         ("estimated", estimated, estimated_words))
             if names]
    return f"! {'; '.join(notes)}" if notes else ""


def _number(value: float) -> str:
    """The value as recorded, every digit of it, without trailing zeros or an exponent."""
    # repr is the shortest text that reads back as the same number.
    text = format(Decimal(repr(value)), "f")
    return text.rstrip("0").rstrip(".") if "." in text else text


def _wrap(text: str, width: int, break_long_words: bool = True) -> list[str]:
    """SVG does not wrap text, so this does; an ID or a part number is not broken at its hyphens."""
    return textwrap.wrap(text, width, break_long_words=break_long_words, break_on_hyphens=False)


def _style(is_marked: bool) -> tuple[str, str]:
    """The fill and class of a line of text."""
    return (_MARKED, "marked") if is_marked else ("#000000", "")


def _text(x: int, y: int, text: str, size: int, fill: str = "#000000", kind: str = "") -> str:
    named = f" class={_attribute(kind)}" if kind else ""
    return f'<text x="{x}" y="{y}" font-size="{size}" fill="{fill}"{named}>{escape(_clean(text))}</text>'


def _attribute(value: str) -> str:
    return quoteattr(_clean(value))


def _clean(text: str) -> str:
    return _UNWRITABLE.sub("\ufffd", text)
