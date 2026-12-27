"""Find the installed libraries among Blender's asset libraries."""

from pathlib import Path

import bpy

from .core.index import best_entry, load_index
from .core.props import INDEX_FILENAME, read_str


def find_indexes() -> list[tuple[Path, dict]]:
    """Every registered asset library folder that holds a readable index, with that index."""
    found = []
    for library in bpy.context.preferences.filepaths.asset_libraries:
        path = getattr(library, "path", "")
        # An empty path would mean the current folder.
        if not path:
            continue
        index = load_index(Path(path) / INDEX_FILENAME)
        if index is not None:
            found.append((Path(path), index))
    return found


def entry_for(obj) -> tuple[Path, dict] | None:
    """The library folder and entry for `obj`, or None if it is not gear or no library has it."""
    product_id = read_str(obj, "bsd_id")
    return best_entry(find_indexes(), product_id) if product_id else None
