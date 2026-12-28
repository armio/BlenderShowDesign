"""Read the index of an installed library, and compare a placed piece with its entry.

The index is a file on someone's disk, so nothing in it is taken on trust.
"""

import json
import math
from pathlib import Path

from .props import INDEX_SCHEMA, KEYS, USER_KEYS, read_float, read_str
from .text import is_text

_TEXT_FIELDS = ("file", "object", "mesh", "mesh_simple")
# Blender refuses a longer property name, in bytes, and a whole number outside 32 bits.
_NAME_LIMIT = 63
_WHOLE_NUMBERS = range(-2**31, 2**31)


def load_index(path: Path) -> dict | None:
    """The index at `path`, or None if there is no readable index of the known schema there."""
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, ValueError, RecursionError):
        return None
    if not isinstance(data, dict):
        return None
    schema = data.get("schema")
    # `True == 1` in Python, so the type is checked too.
    if type(schema) is not int or schema != INDEX_SCHEMA or not isinstance(data.get("products"), dict):
        return None
    return data


def best_entry(indexes: list[tuple[Path, dict]], product_id: str) -> tuple[Path, dict] | None:
    """The library folder and entry with the highest revision of the product; the first wins a tie.

    An entry that is not well formed, or whose properties disagree with it, is passed over.
    """
    found = [(folder, index["products"].get(product_id)) for folder, index in indexes]
    entries = (pair for pair in found if _is_entry(pair[1], product_id))
    return max(entries, key=lambda pair: pair[1]["rev"], default=None)


def _is_entry(entry, product_id: str) -> bool:
    return (isinstance(entry, dict)
            and type(entry.get("rev")) is int
            and all(is_text(entry.get(name)) for name in _TEXT_FIELDS)
            and isinstance(entry.get("props"), dict)
            # Refresh copies these onto a piece, which must stay this product, at this revision.
            and entry["props"].get("bsd_id") == product_id
            and type(entry["props"].get("bsd_rev")) is int
            and entry["props"]["bsd_rev"] == entry["rev"])


def differs(obj, props: dict) -> bool:
    """Whether the data of the piece `obj` is not that of `props`, the properties of a library entry.

    The user's choices are not compared, nor the version of the library, which every release changes.
    """
    if any(key in obj and key not in props for key in KEYS if key not in USER_KEYS):
        return True
    return any(
        not _holds(obj, key, value)
        for key, value in props.items()
        # What Refresh would not write is not held against a piece: it could never be put right.
        if key not in USER_KEYS and key != "bsd_library_version" and is_property(key, value)
    )


def _holds(obj, key: str, value) -> bool:
    """Whether the property `key` of `obj` is `value`, which is a text or a number."""
    return (read_str if isinstance(value, str) else read_float)(obj, key) == value


def is_property(key: str, value) -> bool:
    """Whether `key` and `value`, read from an index, make a property of the library."""
    if not (key.startswith("bsd_") and is_text(key) and len(key.encode()) <= _NAME_LIMIT):
        return False
    # The type itself: a boolean is an int to Python, but not a number here.
    if type(value) is int:
        return value in _WHOLE_NUMBERS
    if type(value) is float:
        return math.isfinite(value)
    return is_text(value)
