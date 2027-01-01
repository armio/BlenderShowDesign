"""The sidebar tab: the inspector, the selection summary and the buttons of the tools.

Each panel only lays out what `core` returns. The drawing is in a function of
its own, so that the tests can call it without a screen.
"""

import bpy

from .core.inspector import inspector_rows
from .core.props import is_gear, read_json
from .core.summary import RIGGING_NOTE, format_power, format_weight, summarise
from .core.text import is_text
from .library import changeable, entry_for
from .ops_connect import BSD_OT_connect
from .ops_detail import BSD_OT_detail_set
from .ops_refresh import BSD_OT_refresh


class BSD_OT_finish_set(bpy.types.Operator):
    bl_idname = "bsd.finish_set"
    bl_label = "Set Finish"
    bl_description = "Set the finish of the selected gear that is made in it"
    bl_options = {"REGISTER", "UNDO"}

    finish: bpy.props.StringProperty(name="Finish")

    @classmethod
    def poll(cls, context):
        return any(is_gear(obj) for obj in context.selected_objects)

    def execute(self, context):
        changed = 0
        for obj in context.selected_objects:
            # A write to an object that cannot be changed raises nothing, but is lost or damages it.
            if not (is_gear(obj) and changeable(obj) and self.finish in read_json(obj, "bsd_finishes", [])):
                continue
            if obj.get("bsd_finish") != self.finish:
                obj["bsd_finish"] = self.finish
                changed += 1
        if not changed:
            self.report({"WARNING"}, f"No selected gear was changed to the finish '{self.finish}'")
            return {"CANCELLED"}
        return {"FINISHED"}


def draw_inspector(layout, context) -> None:
    _draw_active(layout, context)
    _draw_connect(layout, context)
    _draw_detail(layout)
    _draw_refresh(layout, context)


def _draw_active(layout, context) -> None:
    obj = context.active_object
    if obj is None or not is_gear(obj):
        layout.label(text="No gear selected")
        return

    found = entry_for(obj)
    for row in inspector_rows(obj, None if found is None else found[1], changeable(obj)):
        line = layout.row()
        line.alert = row.alert
        line.label(text=f"{row.label}: {row.value}")
        if row.url:
            line.operator("wm.url_open", text="", icon="URL").url = row.url

    for finish in read_json(obj, "bsd_finishes", []):
        if is_text(finish):
            layout.operator(BSD_OT_finish_set.bl_idname, text=finish).finish = finish


def _draw_connect(layout, context) -> None:
    # Whatever the active object is: Connect works on the selection.
    manager = context.window_manager
    layout.operator(BSD_OT_connect.bl_idname).allow_mismatch = manager.bsd_allow_mismatch
    layout.prop(manager, "bsd_allow_mismatch")


def _draw_detail(layout) -> None:
    line = layout.row(align=True)
    for level, text in (("STANDARD", "Standard"), ("SIMPLE", "Simple")):
        line.operator(BSD_OT_detail_set.bl_idname, text=text).level = level


def _draw_refresh(layout, context) -> None:
    line = layout.row(align=True)
    # The operator has no poll, which could not tell the two buttons apart.
    selected = line.row(align=True)
    selected.enabled = any(is_gear(obj) for obj in context.selected_objects)
    selected.operator(BSD_OT_refresh.bl_idname, text="Refresh Selected").scope = "SELECTED"
    line.operator(BSD_OT_refresh.bl_idname, text="Refresh All").scope = "ALL"


def draw_summary(layout, context) -> None:
    summary = summarise(context.selected_objects)
    layout.label(text=f"Gear: {summary.count}")
    # A total of no weights is not a weight of nothing.
    none_recorded = summary.count and summary.without_weight == summary.count
    layout.label(text=f"Weight: {'none recorded' if none_recorded else format_weight(summary.weight_kg)}")
    layout.label(text=f"Power: {format_power(summary.power_w)}")
    if summary.without_weight:
        line = layout.row()
        line.alert = True
        line.label(text=f"{summary.without_weight} without weight")
    if summary.estimated_weight:
        line = layout.row()
        line.alert = True
        line.label(text=f"{summary.estimated_weight} with estimated weight")
    if summary.other:
        layout.label(text=f"{summary.other} other objects not counted")
    if summary.uncounted:
        line = layout.row()
        line.alert = True
        line.label(text=f"{summary.uncounted} repeated by a modifier or an instance: weight may be incomplete")
    if summary.scaled:
        line = layout.row()
        line.alert = True
        line.label(text=f"{summary.scaled} scaled: weight may not match the record")
    # A label does not wrap, and the whole note must be seen: one label for each sentence.
    first, second = RIGGING_NOTE.split(". ")
    note = layout.column()
    note.label(text=f"{first}.")
    note.label(text=second)


class _SidebarPanel:
    bl_space_type = "VIEW_3D"
    bl_region_type = "UI"
    bl_category = "Show Design"


class BSD_PT_inspector(_SidebarPanel, bpy.types.Panel):
    bl_label = "Inspector"

    def draw(self, context):
        draw_inspector(self.layout, context)


class BSD_PT_summary(_SidebarPanel, bpy.types.Panel):
    bl_label = "Selection Summary"

    def draw(self, context):
        draw_summary(self.layout, context)


_CLASSES = (BSD_OT_finish_set, BSD_PT_inspector, BSD_PT_summary)


def register() -> None:
    for cls in _CLASSES:
        bpy.utils.register_class(cls)


def unregister() -> None:
    for cls in reversed(_CLASSES):
        bpy.utils.unregister_class(cls)
