"""The rows the inspector shows for a piece of gear.

A property may have been edited by hand or damaged, so each is checked as it is read.
"""

from dataclasses import dataclass

from .compat import read_connections
from .index import differs
from .props import read_json, read_str
from .summary import format_number, format_power, format_weight, read_positive, read_texts
from .text import is_text

_UNREADABLE = "unreadable"
_SIZE_KEYS = ("bsd_length_mm", "bsd_width_mm", "bsd_height_mm")


@dataclass(frozen=True)
class Row:
    label: str
    value: str
    alert: bool = False
    url: str | None = None


def inspector_rows(obj, entry: dict | None, editable: bool) -> list[Row]:
    """The rows for `obj`, whose entry in the installed library is `entry`."""
    rows = [
        *_text(obj, "Name", "bsd_name"),
        *_text(obj, "Brand", "bsd_brand"),
        *_text(obj, "Series", "bsd_series"),
        *_text(obj, "ID", "bsd_id"),
        *_revision(obj),
        *_status(obj),
        *_list(obj, "Part numbers", "bsd_part_numbers"),
        *_size(obj),
        *_weight(obj),
        *_quantity(obj, "Power", "bsd_power_w", format_power),
        *_finish(obj),
        *_connection(obj),
        *_connections(obj),
        *_text(obj, "Joint hardware", "bsd_joint_hardware"),
        *_list(obj, "Estimated", "bsd_estimated"),
        *_list(obj, "Not published", "bsd_not_published"),
        *_list(obj, "Not recorded", "bsd_not_recorded"),
        *_sources(obj),
        *_load_document(obj),
    ]
    return rows + _notices(obj, entry, editable)


def _present(obj, key: str) -> bool:
    """Whether there is a property `key` that is not an empty text."""
    value = obj.get(key)
    return value is not None and not (isinstance(value, str) and not value)


def _unreadable(label: str) -> list[Row]:
    return [Row(label, _UNREADABLE, True)]


def _text(obj, label: str, key: str) -> list[Row]:
    if not _present(obj, key):
        return []
    value = read_str(obj, key)
    return [Row(label, value)] if is_text(value) else _unreadable(label)


def _revision(obj) -> list[Row]:
    if not _present(obj, "bsd_rev"):
        return []
    rev = _read_rev(obj)
    return _unreadable("Revision") if rev is None else [Row("Revision", str(rev))]


def _read_rev(obj) -> int | None:
    rev = obj.get("bsd_rev")
    # A boolean is an int to Python, but not a revision.
    return rev if type(rev) is int else None


def _status(obj) -> list[Row]:
    return [Row(row.label, row.value, row.value != "approved") for row in _text(obj, "Record status", "bsd_status")]


def _quantity(obj, label: str, key: str, write) -> list[Row]:
    if not _present(obj, key):
        return []
    number = read_positive(obj, key)
    return _unreadable(label) if number is None else [Row(label, write(number))]


def _weight(obj) -> list[Row]:
    rows = _quantity(obj, "Weight", "bsd_weight_kg", format_weight)
    # A list that cannot be read is already flagged in the Estimated row.
    if not rows or rows[0].alert or "weight" not in (read_texts(obj, "bsd_estimated") or ()):
        return rows
    return [Row("Weight", f"{rows[0].value}, estimated")]


def _size(obj) -> list[Row]:
    if not any(_present(obj, key) for key in _SIZE_KEYS):
        return []
    sides = [read_positive(obj, key) for key in _SIZE_KEYS]
    if None in sides:
        return _unreadable("Size")
    return [Row("Size", " × ".join(format_number(side, 1) for side in sides) + " mm")]


def _list(obj, label: str, key: str) -> list[Row]:
    if not _present(obj, key):
        return []
    items = read_texts(obj, key)
    if items is None:
        return _unreadable(label)
    return [Row(label, ", ".join(items))] if items else []


def _finish(obj) -> list[Row]:
    if _present(obj, "bsd_finishes") and read_texts(obj, "bsd_finishes") is None:
        return _unreadable("Finish")
    return _text(obj, "Finish", "bsd_finish")


def _connection(obj) -> list[Row]:
    keys = ("bsd_connection_maker", "bsd_connection_system")
    if any(_present(obj, key) and not is_text(read_str(obj, key)) for key in keys):
        return _unreadable("Connection")
    if not all(_present(obj, key) for key in keys):
        return []
    return [Row("Connection", " / ".join(read_str(obj, key) for key in keys))]


def _connections(obj) -> list[Row]:
    if not _present(obj, "bsd_connections"):
        return []
    points = read_connections(obj)
    if points is not None:
        return [Row("Connections", ", ".join(point["name"] for point in points))]
    default = []
    # An empty list is read all right: there is just no point to name.
    held = read_json(obj, "bsd_connections", default)
    return [] if held is not default and not held else _unreadable("Connections")


def _sources(obj) -> list[Row]:
    if not _present(obj, "bsd_sources"):
        return []
    default = []
    sources = read_json(obj, "bsd_sources", default)
    rows = [_document("Source", source) for source in sources]
    if sources is default or None in rows:
        return _unreadable("Source")
    return rows


def _load_document(obj) -> list[Row]:
    if not _present(obj, "bsd_load_doc"):
        return []
    default = {}
    document = read_json(obj, "bsd_load_doc", default)
    row = None
    if document is not default and is_text(document.get("page", "")):
        page = document.get("page")
        row = _document("Load document", document, f"page {page}" if page else "")
    return _unreadable("Load document") if row is None else [row]


def _document(label: str, document, page: str = "") -> Row | None:
    """The row of a document, or None if it is not an object with a title and an edition."""
    if not isinstance(document, dict):
        return None
    title, edition, url = (document.get(name) for name in ("title", "edition", "url"))
    if not is_text(title) or not is_text(edition):
        return None
    # Only a web address is offered to be opened.
    if not (is_text(url) and url.startswith(("https://", "http://"))):
        url = None
    return Row(label, ", ".join(filter(None, (title, edition, page))), url=url)


def _notices(obj, entry: dict | None, editable: bool) -> list[Row]:
    notices = []
    if not editable:
        notices.append("Linked: cannot be changed")
    if entry is None:
        notices.append("Not found in an installed library")
    else:
        rev = _read_rev(obj)
        # Without a revision of its own, the object counts as older than any library.
        if rev is None or entry["rev"] > rev:
            notices.append(f"Library has revision {entry['rev']}: run Refresh")
        elif entry["rev"] < rev:
            notices.append(f"Installed library is older (revision {entry['rev']})")
        # An entry of an installed library always has its properties.
        elif "props" in entry and differs(obj, entry["props"]):
            notices.append("Differs from the installed library: run Refresh")
    return [Row("Notice", notice, True) for notice in notices]
