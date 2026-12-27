"""Detail switch: give placed pieces the full or the simple model of their product.

The checks and reports that Refresh shares with it are here too.
"""

import math
from collections import Counter
from collections.abc import Iterable
from pathlib import Path

import bpy

from .core.props import is_gear
from .library import changeable, entry_for, fetch_mesh

# Why a piece is skipped, in the order of the reports.
LINKED = "linked, cannot be changed"
UNKNOWN = "not found in an installed library"
OUT_OF_DATE = "out of date, run Refresh first"
NEWER = "newer than the installed library"
NO_FILE = "library file missing"
NOT_MESH = "not a mesh object"
IN_EDIT_MODE = "in Edit Mode"
_REASONS = (LINKED, UNKNOWN, OUT_OF_DATE, NEWER, NO_FILE, NOT_MESH, IN_EDIT_MODE)


def set_detail(objs: Iterable[bpy.types.Object], level: str) -> list[tuple[str, str]]:
    """Give each piece of `objs` the mesh of `level`, "standard" or "simple", and return the reports."""
    return _set_detail(objs, level)[0]


def _set_detail(objs, level: str) -> tuple[list[tuple[str, str]], int]:
    """The reports of `set_detail`, and how many pieces were changed."""
    skipped: Counter = Counter()
    done = changed = 0
    for obj in dict.fromkeys(objs):
        if not is_gear(obj):
            continue
        found = installed_entry(obj)
        if isinstance(found, str):
            skipped[found] += 1
            continue
        root, entry = found
        if entry["rev"] > revision(obj):
            skipped[OUT_OF_DATE] += 1
        elif reason := mesh_is_fixed(obj):
            skipped[reason] += 1
        elif (mesh := fetch_mesh(root, entry, entry["mesh_simple" if level == "simple" else "mesh"])) is None:
            skipped[NO_FILE] += 1
        else:
            changed += obj.data != mesh or obj.get("bsd_detail") != level
            obj.data = mesh
            obj["bsd_detail"] = level
            done += 1
    return [("INFO", f"Set {done} to {level}."), *skip_reports(skipped)], changed


def installed_entry(obj) -> tuple[Path, dict] | str:
    """The library folder and entry to change `obj` by, or the reason to leave it as it is."""
    # A write to an object that cannot be changed raises nothing, but is lost or damages it.
    if not changeable(obj):
        return LINKED
    found = entry_for(obj)
    if found is None:
        return UNKNOWN
    return NEWER if found[1]["rev"] < revision(obj) else found


def revision(obj) -> float:
    """The revision of `obj`; one that is not a whole number is lower than every revision."""
    value = obj.get("bsd_rev")
    return value if type(value) is int else -math.inf


def mesh_is_fixed(obj) -> str | None:
    """Why `obj` cannot be given another mesh, or None if it can."""
    if obj.type != "MESH":
        return NOT_MESH
    # Blender ignores the new mesh in Edit Mode, and raises nothing.
    return IN_EDIT_MODE if obj.mode == "EDIT" else None


def skip_reports(skipped: Counter) -> list[tuple[str, str]]:
    return [("WARNING", f"Skipped {skipped[reason]}: {reason}.") for reason in _REASONS if skipped[reason]]


def finish(operator: bpy.types.Operator, reports: list[tuple[str, str]], changed: int) -> set[str]:
    """Report each result and return what the operator returns."""
    for level, message in reports:
        operator.report({level}, message)
    return {"FINISHED"} if changed else {"CANCELLED"}


class BSD_OT_detail_set(bpy.types.Operator):
    bl_idname = "bsd.detail_set"
    bl_label = "Set Detail"
    bl_description = "Give the selected gear its full or its simple model"
    bl_options = {"REGISTER", "UNDO"}

    level: bpy.props.EnumProperty(
        name="Detail",
        items=(("STANDARD", "Standard", "The full model"), ("SIMPLE", "Simple", "The simple model")),
    )

    @classmethod
    def poll(cls, context):
        return any(is_gear(obj) for obj in context.selected_objects)

    def execute(self, context):
        return finish(self, *_set_detail(context.selected_objects, self.level.lower()))


def register() -> None:
    bpy.utils.register_class(BSD_OT_detail_set)


def unregister() -> None:
    bpy.utils.unregister_class(BSD_OT_detail_set)
