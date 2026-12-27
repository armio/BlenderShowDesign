"""Refresh: bring placed pieces up to the newest installed revision, where they stand."""

from collections import Counter
from collections.abc import Iterable

import bpy

from .core.props import KEYS, USER_KEYS, is_gear, read_str
from .core.text import is_text
from .library import fetch_mesh, uses_mesh
from .ops_connect import finish
from .ops_detail import (MATERIAL_LOST, NO_FILE, can_keep_materials, exchange_mesh, installed_entry, mesh_is_fixed,
                         revision, skip_reports)

# Blender refuses a longer property name, in bytes, and a whole number outside 32 bits.
_NAME_LIMIT = 63
_WHOLE_NUMBERS = range(-2**31, 2**31)


def refresh_objects(objs: Iterable[bpy.types.Object]) -> list[tuple[str, str]]:
    """Give each piece of `objs` the data and mesh of the newest revision, and return the reports."""
    return _refresh(objs)[0]


def _refresh(objs) -> tuple[list[tuple[str, str]], int]:
    """The reports of `refresh_objects`, and how many pieces were changed."""
    skipped: Counter = Counter()
    refreshed = up_to_date = 0
    for obj in dict.fromkeys(objs):
        if not is_gear(obj):
            continue
        found = installed_entry(obj)
        if isinstance(found, str):
            skipped[found] += 1
            continue
        root, entry = found
        if revision(obj) == entry["rev"] and uses_mesh(obj, entry):
            up_to_date += 1
        elif reason := mesh_is_fixed(obj):
            skipped[reason] += 1
        else:
            # What can fail is found out before anything is written, so that a piece is refreshed whole or not at all.
            name = entry["mesh_simple" if read_str(obj, "bsd_detail") == "simple" else "mesh"]
            mesh = fetch_mesh(root, entry, name)
            if mesh is None:
                skipped[NO_FILE] += 1
            elif not can_keep_materials(obj, mesh):
                skipped[MATERIAL_LOST] += 1
            else:
                _copy_properties(obj, entry["props"])
                exchange_mesh(obj, mesh)
                refreshed += 1
    return [("INFO", f"Refreshed {refreshed}, {up_to_date} already up to date."), *skip_reports(skipped)], refreshed


def _copy_properties(obj, props: dict) -> None:
    """Make the properties of `obj` those of `props`. `props` is not changed.

    A choice of the user is never removed or replaced: it is only given to a piece that has none.
    """
    for key in KEYS:
        if key not in USER_KEYS and key not in props and key in obj:
            del obj[key]
    for key, value in props.items():
        if _is_property(key, value) and not (key in USER_KEYS and key in obj):
            obj[key] = value


def _is_property(key: str, value) -> bool:
    """Whether `key` and `value`, read from an index, make a property of the library."""
    if not (key.startswith("bsd_") and is_text(key) and len(key.encode()) <= _NAME_LIMIT):
        return False
    # The type itself: a boolean is an int to Python, but not a number here.
    if type(value) is int:
        return value in _WHOLE_NUMBERS
    return type(value) is float or is_text(value)


class BSD_OT_refresh(bpy.types.Operator):
    bl_idname = "bsd.refresh"
    bl_label = "Refresh"
    bl_description = "Bring gear up to the newest revision in the installed libraries, without moving it"
    bl_options = {"REGISTER", "UNDO"}

    scope: bpy.props.EnumProperty(
        name="Scope",
        items=(("SELECTED", "Selected", "The selected gear"), ("ALL", "All", "All gear in the scene")),
        default="SELECTED",
    )

    # No poll: one cannot see the scope, and All is always allowed.

    def execute(self, context):
        objs = context.scene.objects if self.scope == "ALL" else context.selected_objects
        return finish(self, *_refresh(objs))


def register() -> None:
    bpy.utils.register_class(BSD_OT_refresh)


def unregister() -> None:
    bpy.utils.unregister_class(BSD_OT_refresh)
