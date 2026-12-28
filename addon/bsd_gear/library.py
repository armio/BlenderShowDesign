"""Find the installed libraries among Blender's asset libraries."""

import os
import re
from pathlib import Path

import bpy

from .core.index import best_entry, load_index
from .core.props import INDEX_FILENAME, read_str

# A panel redraws many times a second, and an index grows with its library, so each parsed index is
# kept, by the path of its file, with the modification time and size it was read at.
_indexes: dict[Path, tuple[tuple[int, int], dict]] = {}
# What Blender adds to the name of a second copy of a data block: a dot and a number.
_COPY_ENDING = re.compile(r"\.\d{3,}\Z")


def find_indexes() -> list[tuple[Path, dict]]:
    """Every registered and enabled asset library folder that holds a readable index, with that index."""
    found = []
    for library in bpy.context.preferences.filepaths.asset_libraries:
        path = getattr(library, "path", "")
        # An empty path would mean the current folder. One that the user has switched off is left alone.
        if not path or not getattr(library, "enabled", True):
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


def fetch_mesh(
    library_root: Path, entry: dict, name: str, current: bpy.types.Mesh | None = None
) -> bpy.types.Mesh | None:
    """Get the mesh `name` of the product in `entry`. Keep the piece's own copy if it has one,
    else find one in the scene file or load it from the library.

    A plainly linked mesh is never handed out. None if the library's file cannot give the mesh,
    or if the entry names a file outside `library_root`.
    """
    file = library_root / entry["file"]
    try:
        # Windows resolves a path with a NUL in it, and Blender would load the part before the NUL.
        if "\0" in entry["file"] or not file.resolve().is_relative_to(library_root.resolve()):
            return None
    except (OSError, ValueError):
        return None
    # An appended copy can have its own UV maps and material assignments.
    if (current is not None and (current.library is None or current.is_linked_packed)
            and _original_name(current) == name):
        return current
    # By this key only a local mesh is found.
    mesh = bpy.data.meshes.get((name, None)) or next(
        (each for each in bpy.data.meshes if each.name == name and each.is_linked_packed), None)
    if mesh is not None:
        return mesh
    try:
        with bpy.data.libraries.load(str(file), link=False) as (src, dst):
            # Blender warns when it is asked for a name that the file does not hold.
            dst.meshes = [name] if name in src.meshes else []
    except OSError:
        return None
    return next(iter(dst.meshes), None)


def _original_name(mesh: bpy.types.Mesh) -> str:
    return _COPY_ENDING.sub("", mesh.name)


def uses_mesh(obj, entry: dict) -> bool:
    """Whether `obj` has one of the two meshes of `entry`, or a copy of one."""
    return obj.type == "MESH" and _original_name(obj.data) in (entry["mesh"], entry["mesh_simple"])
