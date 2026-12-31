"""The record of what the owner approved, and the fingerprint that holds it still."""

import hashlib
import json
import os
from dataclasses import fields, is_dataclass
from pathlib import Path

from bsd_library.load import APPROVED_FILENAME, read_approved
from bsd_library.model import Catalog, Product, Series
from bsd_library.props import cited_sources

# What a fingerprint does not cover: where the product stands, and where its series was read from.
# The series and its sources are taken up on their own.
_NOT_PRODUCT_FACTS = ("series", "status", "status_reason")
_NOT_SERIES_FACTS = ("sources", "file")


class ApprovalError(Exception):
    """The record cannot be written for the product `id`, or at all if that is None."""

    def __init__(self, ident: str | None, message: str) -> None:
        super().__init__(ident, message)
        self.id = ident
        self.message = message


def fingerprint(product: Product) -> str:
    """The SHA-256 of the facts of the product, its series and the sources those facts cite."""
    series = product.series
    cited = cited_sources(product)
    # False flags have the same meaning as a record without those fields.
    omitted = tuple(name for name in ("end_bend", "omit_gussets") if not getattr(product, name))
    facts = _plain({
        "product": _record(product, (*_NOT_PRODUCT_FACTS, *omitted)),
        "series": _record(series, _NOT_SERIES_FACTS if series.brace_verticals
                          else (*_NOT_SERIES_FACTS, "brace_verticals")),
        "sources": {key: source for key, source in series.sources.items() if key in cited},
    })
    # The empty list rules out cross tubes that the default pattern would add.
    if product.cross_positions == ():
        facts["product"]["cross_positions"] = []
    text = json.dumps(facts, sort_keys=True, separators=(",", ":"), ensure_ascii=True)
    return hashlib.sha256(text.encode("utf-8")).hexdigest()


def record(catalog: Catalog, root: Path) -> list[str]:
    """Enter in <root>/approved.json every approved product that is new or at a higher revision.

    Return their IDs. Nothing is written if any approved product is refused.
    """
    entries, problem = read_approved(root)
    if problem is not None:
        raise ApprovalError(None, problem)
    new: dict[str, dict] = {}
    for product in catalog.products:
        if product.status != "approved":
            continue
        if product.rev is None or product.rev < 1:
            raise ApprovalError(product.id, "has no revision that can be recorded")
        entry = entries.get(product.id)
        if entry is None or entry["rev"] < product.rev:
            new[product.id] = {"rev": product.rev, "fingerprint": fingerprint(product)}
        elif entry["rev"] == product.rev and entry["fingerprint"] != fingerprint(product):
            raise ApprovalError(product.id, changed_message(product.rev))
    if new:
        _write(root / APPROVED_FILENAME, {**entries, **new})
    return sorted(new)


def changed_message(rev: int) -> str:
    return f"changed since it was approved at revision {rev}: raise rev and set status to draft"


def _record(owner: Series | Product, left_out: tuple[str, ...]) -> dict:
    return {field.name: getattr(owner, field.name) for field in fields(owner) if field.name not in left_out}


def _plain(value):
    """`value` as JSON can hold it, without anything that is None or empty."""
    if is_dataclass(value):
        value = _record(value, ())
    if isinstance(value, dict):
        plain = {key: _plain(item) for key, item in value.items()}
        return {key: item for key, item in plain.items() if item not in (None, "", [], {})}
    if isinstance(value, tuple):
        return [_plain(item) for item in value]
    return value


def _write(path: Path, entries: dict[str, dict]) -> None:
    """Replace the file in one step, so that an interrupted run leaves the old one whole."""
    temporary = path.with_name(f"{path.name}.tmp")
    try:
        temporary.write_text(json.dumps(entries, indent=2, sort_keys=True) + "\n", encoding="utf-8", newline="\n")
        os.replace(temporary, path)
    finally:
        temporary.unlink(missing_ok=True)
