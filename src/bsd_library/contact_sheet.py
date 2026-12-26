"""The contact sheet of a series: one SVG page with each product's picture, plan symbol and figures."""

import base64
import re
import textwrap
from decimal import Decimal
from pathlib import Path
from xml.sax.saxutils import escape, quoteattr

from .geometry import Generated
from .model import Product, Quantity, Series
# The one rule for which of a record's figures are estimates.
from .props import _estimated_quantities

_COLUMNS = 3
_MARGIN = 20
_PADDING = 10
_CELL_WIDTH = 360
_PAGE_WIDTH = 2 * _MARGIN + _COLUMNS * _CELL_WIDTH
_THUMB = 256
_SYMBOL_WIDTH, _SYMBOL_HEIGHT = _CELL_WIDTH - 2 * _PADDING, 100
_LINE = 16
_MARKED = "#a04000"
# Characters XML cannot hold, escaped or not.
_UNWRITABLE = re.compile("[^\t\n\r\x20-\ud7ff\ue000-\ufffd\U00010000-\U0010ffff]")


def render_contact_sheet(series: Series, products: list[Product], generated: dict[str, Generated],
                         thumbs: dict[str, Path]) -> str:
    """The sheet of `products`, in the order given, as a self-contained SVG.

    `generated` and `thumbs` are keyed by product ID; a product may be absent from either.
    """
    page: list[str] = []
    y = _MARGIN
    for text, size in _header(series):
        for line in _wrap(text, (_PAGE_WIDTH - 2 * _MARGIN) // 8, break_long_words=False):
            y += size + 6
            page.append(_text(_MARGIN, y, line, size))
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


def _header(series: Series) -> list[tuple[str, int]]:
    """The lines above the cells, each with its font size."""
    system = series.connection_system or "none"
    if series.connection_system_published:
        system += f" (maker's name: {series.connection_system_published})"
    lines = [(f"{series.brand} {series.name}", 20), (f"connection system: {system}", 13), ("sources:", 13)]
    lines += [
        (f"[{s.key}] {s.title}, edition {s.edition}, {s.url} ({s.access}, retrieved {s.retrieved})", 12)
        for s in series.sources.values()
    ]
    return lines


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
    lines = [(line, False) for line in _facts(product)]
    marked = _marked(product, gen)
    if marked:
        lines.append((marked, True))
    for text, is_marked in lines:
        for line in _wrap(text, wrap):
            y += _LINE
            attributes = (_MARKED, "marked") if is_marked else ()
            parts.append(_text(_PADDING, y, line, 12, *attributes))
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


def _facts(product: Product) -> list[str]:
    """What the record says of the product, a line each."""
    lines = [product.name, product.id, f"part numbers: {', '.join(product.part_numbers) or 'none'}"]

    series = product.series
    if product.kind == "straight":
        size = [product.length, series.width, series.height]
    else:
        size = [product.size.get(axis) for axis in "xyz"]
    if any(quantity is None for quantity in size):
        lines.append("size: not published")
    else:
        lines.append(f"size: {' x '.join(_number(q.value) for q in size)} mm")
        lines += _published(size)
        if product.kind == "straight" and series.cross_section_reference == "centres":
            lines.append("width and height are between chord centres")

    if product.weight is None:
        lines.append("weight: not published")
    else:
        lines.append(f"weight: {_number(product.weight.value)} kg")
        lines += _published([product.weight])

    lines.append(f"status: {product.status}, rev {product.rev}")
    return lines


def _published(quantities: list[Quantity]) -> list[str]:
    """The line of the figures as their maker prints them, if there are any."""
    figures = [text for q in quantities for text in (q.published, q.published_alt) if text]
    return [f"published: {', '.join(figures)}"] if figures else []


def _marked(product: Product, gen: Generated | None) -> str:
    """The line of what is not published or estimated, or "" if there is nothing."""
    estimated = sorted(_estimated_quantities(product) | set(gen.estimated if gen else ()))
    missing = list(dict.fromkeys(product.series.not_published + product.not_published))
    notes = [f"{label}: {', '.join(names)}" for label, names in (("Not published", missing), ("estimated", estimated))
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


def _text(x: int, y: int, text: str, size: int, fill: str = "#000000", kind: str = "") -> str:
    named = f" class={_attribute(kind)}" if kind else ""
    return f'<text x="{x}" y="{y}" font-size="{size}" fill="{fill}"{named}>{escape(_clean(text))}</text>'


def _attribute(value: str) -> str:
    return quoteattr(_clean(value))


def _clean(text: str) -> str:
    return _UNWRITABLE.sub("\ufffd", text)
