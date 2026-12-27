"""The add-on inside Blender: registration, the installed library, the panels and the finish."""

from types import SimpleNamespace

import pytest
from helpers import NAME, place, place_linked, register_library, select_only

from bsd_gear.core.inspector import inspector_rows
from bsd_gear.core.summary import RIGGING_NOTE, summarise
from bsd_gear.library import entry_for, find_indexes
from bsd_gear.panel import BSD_OT_finish_set, BSD_PT_inspector, BSD_PT_summary, draw_inspector, draw_summary


def test_registers(bpy, addon):
    assert hasattr(bpy.types, "BSD_PT_inspector") and hasattr(bpy.types, "BSD_PT_summary")
    assert "UNDO" in BSD_OT_finish_set.bl_options


def test_entry_for_finds_the_library(bpy, addon, registered_library, blend):
    root, entry = entry_for(place(blend, NAME))
    assert root == registered_library and entry["rev"] == 1


def test_no_library_is_not_an_error(bpy, addon, blend):                # Review Focus 3: library not registered
    obj = place(blend, NAME)
    assert entry_for(obj) is None and inspector_rows(obj, None, obj.is_editable)


def test_summary_counts_linked_gear_and_ignores_others(bpy, addon, blend):   # Review Focus 1 and 4
    # one placed and one linked truss plus a camera, a light and an empty, all selected
    others = [bpy.data.objects.new("Camera", bpy.data.cameras.new("Camera")),
              bpy.data.objects.new("Light", bpy.data.lights.new("Light", "POINT")),
              bpy.data.objects.new("Empty", None)]
    for obj in others:
        bpy.context.scene.collection.objects.link(obj)
    select_only(place(blend, NAME), place_linked(blend, NAME), *others)
    s = summarise(bpy.context.selected_objects)
    assert (s.count, s.other, s.weight_kg, s.uncounted) == (2, 3, 40.0, 0)


def test_summary_flags_arrays_and_instances(bpy, addon, blend):       # Review Focus 2
    a = place(blend, NAME); a.modifiers.new("Array", "ARRAY")                          # the menu's Array (Legacy)
    b = place(blend, NAME); b.modifiers.new("Array", "NODES").node_group = bpy.data.node_groups.new("Array", "GeometryNodeTree")
    coll = bpy.data.collections.new("Rig"); child = bpy.data.collections.new("Rig truss"); coll.children.link(child)
    inside = place(blend, NAME); bpy.context.scene.collection.objects.unlink(inside); child.objects.link(inside)
    empty = bpy.data.objects.new("Rig", None); empty.instance_type = "COLLECTION"; empty.instance_collection = coll
    s = summarise([a, b, empty])
    assert (s.count, s.other, s.weight_kg, s.uncounted) == (2, 1, 40.0, 3)


def test_finish_set(bpy, addon, blend):
    a = place(blend, NAME); linked = place_linked(blend, NAME); select_only(a, linked)
    assert bpy.ops.bsd.finish_set(finish="black") == {"FINISHED"}
    assert a["bsd_finish"] == "black" and linked["bsd_finish"] == "natural aluminium"
    assert bpy.ops.bsd.finish_set(finish="pink") == {"CANCELLED"} and a["bsd_finish"] == "black"


def test_finish_set_needs_a_change(bpy, addon, blend):
    a = place(blend, NAME); select_only(a)
    assert bpy.ops.bsd.finish_set(finish="natural aluminium") == {"CANCELLED"}
    select_only(place_linked(blend, NAME))
    assert bpy.ops.bsd.finish_set(finish="black") == {"CANCELLED"}


def test_finish_set_leaves_what_is_not_selected_and_does_not_list_it(bpy, addon, blend):
    a, b, c = (place(blend, NAME) for _ in range(3))
    b["bsd_finishes"] = '["natural aluminium"]'
    select_only(a, b)
    assert bpy.ops.bsd.finish_set(finish="black") == {"FINISHED"}
    assert [o["bsd_finish"] for o in (a, b, c)] == ["black", "natural aluminium", "natural aluminium"]


@pytest.mark.parametrize("value", [5, 1.5, ["a"], {"a": 1}])
def test_finish_set_replaces_a_damaged_finish(bpy, addon, blend, value):
    a = place(blend, NAME); a["bsd_finish"] = value; select_only(a)
    assert bpy.ops.bsd.finish_set(finish="black") == {"FINISHED"} and a["bsd_finish"] == "black"


def test_finish_set_skips_damaged_finishes(bpy, addon, blend):
    a, b = place(blend, NAME), place(blend, NAME)
    a["bsd_finishes"] = "{broken"
    b["bsd_finishes"] = 3
    select_only(a, b)
    assert bpy.ops.bsd.finish_set(finish="black") == {"CANCELLED"}


def test_finish_set_needs_gear_in_the_selection(bpy, addon, blend):
    assert not bpy.ops.bsd.finish_set.poll()
    a = place(blend, NAME)
    empty = bpy.data.objects.new("Empty", None); bpy.context.scene.collection.objects.link(empty)
    select_only(empty)
    assert not bpy.ops.bsd.finish_set.poll()
    select_only(empty, a)
    assert bpy.ops.bsd.finish_set.poll()


def test_register_again_after_unregister(bpy, addon):
    addon.unregister()
    try:
        assert not hasattr(bpy.types, "BSD_PT_inspector") and not hasattr(bpy.types, "BSD_PT_summary")
        assert not hasattr(bpy.types, "BSD_OT_finish_set")
    finally:
        addon.register()
    assert hasattr(bpy.types, "BSD_PT_inspector") and hasattr(bpy.types, "BSD_OT_finish_set")


def test_panels_are_in_the_sidebar(bpy, addon):
    for panel in (BSD_PT_inspector, BSD_PT_summary):
        assert (panel.bl_space_type, panel.bl_region_type, panel.bl_category) == ("VIEW_3D", "UI", "Show Design")


def test_find_indexes_skips_what_has_none(bpy, addon, registered_library, tmp_path):
    (tmp_path / "broken").mkdir()
    (tmp_path / "broken" / "bsd_index.json").write_text("{broken")
    (tmp_path / "empty").mkdir()
    for name in ("broken", "empty", "gone"):
        register_library(tmp_path / name, name)
    bpy.context.preferences.filepaths.asset_libraries.new(name="no folder")
    assert [root for root, _ in find_indexes()] == [registered_library]


def test_find_indexes_does_not_read_the_current_folder(bpy, addon, built_library, monkeypatch):
    monkeypatch.chdir(built_library)
    bpy.context.preferences.filepaths.asset_libraries.new(name="no folder")
    assert find_indexes() == []


def test_entry_for_what_is_not_gear(bpy, addon, registered_library):
    assert entry_for({}) is None and entry_for({"bsd_id": 5}) is None and entry_for({"bsd_id": ""}) is None
    assert entry_for({"bsd_id": "test.box.none"}) is None


class Layout:
    """A stand-in for a panel's layout, which records what is put in it."""

    def __init__(self, log=None):
        self.log = [] if log is None else log
        self.alert = False

    def label(self, text="", **_):
        self.log.append(("label", text, self.alert))

    def operator(self, idname, **options):
        button = SimpleNamespace()
        self.log.append(("operator", idname, options.get("text"), button))
        return button

    def row(self, **_):
        child = Layout(self.log)
        child.alert = self.alert
        return child

    column = box = row

    def separator(self, **_):
        pass

    def labels(self):
        return [entry[1] for entry in self.log if entry[0] == "label"]

    def buttons(self, idname):
        return [entry[3] for entry in self.log if entry[0] == "operator" and entry[1] == idname]


def draw(function, bpy):
    layout = Layout()
    function(layout, bpy.context)
    return layout


def test_panels_with_nothing_selected(bpy, addon):
    assert draw(draw_inspector, bpy).labels() == ["No gear selected"]
    labels = draw(draw_summary, bpy).labels()
    assert labels[:3] == ["Gear: 0", "Weight: 0 kg (0.0 lb)", "Power: 0 W"]
    assert " ".join(labels[3:]) == RIGGING_NOTE


def test_panels_with_placed_gear(bpy, addon, registered_library, blend):
    select_only(place(blend, NAME))
    inspector = draw(draw_inspector, bpy)
    assert "Weight: 20 kg (44.1 lb)" in inspector.labels() and "ID: test.box.3000" in inspector.labels()
    assert not any(text.startswith("Notice") for text in inspector.labels())
    assert [b.finish for b in inspector.buttons("bsd.finish_set")] == ["natural aluminium", "black"]
    assert [b.url for b in inspector.buttons("wm.url_open")] == ["https://example.invalid/test-box-300.pdf"] * 2
    assert "Gear: 1" in draw(draw_summary, bpy).labels()


def test_panels_with_linked_gear(bpy, addon, blend):
    select_only(place_linked(blend, NAME))
    log = draw(draw_inspector, bpy).log
    assert ("label", "Notice: Linked: cannot be changed", True) in log
    assert ("label", "Notice: Not found in an installed library", True) in log
    assert "Gear: 1" in draw(draw_summary, bpy).labels()


def test_panels_with_damaged_gear(bpy, addon, registered_library, blend):
    obj = place(blend, NAME)
    obj["bsd_weight_kg"] = "heavy"
    obj["bsd_sources"] = "[1]"
    obj["bsd_finishes"] = '["black", 3]'
    obj["bsd_rev"] = [1, 2]
    select_only(obj)
    inspector = draw(draw_inspector, bpy)
    for label in ("Weight", "Source", "Finish", "Revision"):
        assert ("label", f"{label}: unreadable", True) in inspector.log
    assert [b.finish for b in inspector.buttons("bsd.finish_set")] == ["black"]
    assert "1 without weight" in draw(draw_summary, bpy).labels()
    obj["bsd_finishes"] = "[3]"
    assert draw(draw_inspector, bpy).buttons("bsd.finish_set") == []


def test_panels_with_an_object_that_is_not_gear(bpy, addon):
    empty = bpy.data.objects.new("Empty", None); bpy.context.scene.collection.objects.link(empty)
    select_only(empty)
    assert draw(draw_inspector, bpy).labels() == ["No gear selected"]
    assert "1 other objects not counted" in draw(draw_summary, bpy).labels()


def test_summary_panel_shows_what_may_be_incomplete(bpy, addon, blend):
    a = place(blend, NAME); a.modifiers.new("Array", "ARRAY"); select_only(a)
    log = draw(draw_summary, bpy).log
    assert ("label", "1 arrayed or instanced: weight may be incomplete", True) in log
    assert not any("without weight" in entry[1] or "not counted" in entry[1] for entry in log)


def test_panel_draw_methods_use_the_draw_functions(bpy, addon):
    for panel, function in ((BSD_PT_inspector, draw_inspector), (BSD_PT_summary, draw_summary)):
        layout = Layout()
        panel.draw(SimpleNamespace(layout=layout), bpy.context)
        assert layout.log == draw(function, bpy).log
