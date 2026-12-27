"""Find the installed libraries among Blender's asset libraries."""

import os
from pathlib import Path

import bpy

from .core.index import best_entry, load_index
from .core.props import INDEX_FILENAME, read_str

# A panel redraws many times a second, and an index grows with its library, so each parsed index is
# kept, by the path of its file, with the modification time and size it was read at.
_indexes: dict[Path, tuple[tuple[int, int], dict]] = {}


def find_indexes() -> list[tuple[Path, dict]]:
    """Every registered asset library folder that holds a readable index, with that index."""
    found = []
    for library in bpy.context.preferences.filepaths.asset_libraries:
        path = getattr(library, "path", "")
        # An empty path would mean the current folder.
        if not path:
            continue
        index = _read_index(Path(path) / INDEX_FILENAME)
        if index is not None:
            found.append((Path(path), index))
    return found


def clear_cache() -> None:
    """Forget every index that was read."""
    _indexes.clear()


def _read_index(file: Path) -> dict | None:
    """The index in `file`, parsed again only if the file has changed; None if it cannot be read."""
    try:
        stat = file.stat()
    except OSError:
        stat = None
    # A file that may no longer be opened keeps its time and size.
    if stat is not None and os.access(file, os.R_OK):
        state = (stat.st_mtime_ns, stat.st_size)
        kept = _indexes.get(file)
        if kept is not None and kept[0] == state:
            return kept[1]
        index = load_index(file)
        if index is not None:
            _indexes[file] = (state, index)
            return index
    _indexes.pop(file, None)
    return None


def changeable(obj) -> bool:
    """Whether what the add-on writes to `obj` is kept."""
    # An override is editable, but Blender does not save a change to its custom properties.
    return obj.is_editable and getattr(obj, "override_library", None) is None


def entry_for(obj) -> tuple[Path, dict] | None:
    """The library folder and entry for `obj`, or None if it is not gear or no library has it."""
    product_id = read_str(obj, "bsd_id")
    return best_entry(find_indexes(), product_id) if product_id else None
