"""The coverage page: what has been entered, checked and approved, brand by brand."""

import tomllib
from pathlib import Path

from bsd_library.model import Catalog, Product, Series

_COLUMNS = ("Rank", "Brand", "Series entered", "Approved", "Checked", "Draft")
_COUNTED = ("approved", "checked", "draft")


def load_rankings(path: Path) -> dict:
    """Read the brand order of each category.

    Raises OSError or ValueError when the file cannot be read or a table in it
    lacks a title or a list of brand names.
    """
    with path.open("rb") as stream:
        rankings = tomllib.load(stream)
    for category, table in rankings.items():
        if not (isinstance(table, dict) and isinstance(table.get("title"), str)
                and isinstance(table.get("brands"), list)
                and all(isinstance(brand, str) for brand in table["brands"])):
            raise ValueError(f"{category} needs a title and a list of brand names")
    return rankings


def render_coverage(catalog: Catalog, rankings: dict) -> str:
    """Return the coverage page as Markdown, ending in one newline."""
    blocks = ["# Coverage"]
    for category, table in rankings.items():
        entered: dict[str, list[Series]] = {}
        for series in sorted(catalog.series, key=lambda s: (s.id or "", s.file)):
            if series.category == category:
                entered.setdefault(series.brand or "", []).append(series)
        ranked = [(str(rank), brand) for rank, brand in enumerate(table["brands"], 1)]
        unranked = [("-", brand) for brand in sorted(set(entered) - set(table["brands"]))]

        rows = [_row(_COLUMNS), _row(["---"] * len(_COLUMNS))]
        details = []
        for rank, brand in ranked + unranked:
            if brand not in entered:
                rows.append(_row((rank, brand, "not started", "", "", "")))
                continue
            series = entered[brand]
            files = {one.file for one in series}
            products = sorted((p for p in catalog.products if p.series.file in files), key=lambda p: p.id)
            counts = [sum(p.status == status for p in products) for status in _COUNTED]
            rows.append(_row((rank, brand, len(series), *counts)))
            details += _details(brand, series, products)
        blocks += [f"## {_line(table['title'])}", "\n".join(rows), *details]
    return "\n\n".join(blocks) + "\n"


def _details(brand: str, series: list[Series], products: list[Product]) -> list[str]:
    """The blocks under the table for one started brand."""
    drafts = [f"- `{p.id}`: {p.status_reason or 'no reason given'}" for p in products if p.status == "draft"]
    owners = sorted([*series, *products], key=lambda owner: owner.id or "")
    unpublished = [f"- `{owner.id}`: {', '.join(owner.not_published)}" for owner in owners if owner.not_published]
    unused = [f"- `{p.id}`: {', '.join(p.not_recorded)}" for p in products if p.not_recorded]
    blocks = [f"### {_line(brand)}"]
    for title, items in (("Draft products:", drafts), ("Not published by the maker:", unpublished),
                         ("Published by the maker but not recorded:", unused)):
        blocks += [title, "\n".join(map(_line, items)) or "- none"]
    return blocks


def _line(text: str) -> str:
    return " ".join(text.splitlines())


def _row(cells) -> str:
    return "| " + " | ".join(_line(str(cell)).replace("|", "\\|") for cell in cells) + " |"
