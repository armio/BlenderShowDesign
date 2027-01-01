"""The add-on inside Blender: registration, the installed library, the panels and the finish."""

import os
from pathlib import Path
from types import SimpleNamespace

import pytest
from helpers import NAME, NAME_BLOCK, place, place_linked, register_library, select_only

from bsd_gear import library
from bsd_gear.core.index import load_index
from bsd_gear.core.inspector import inspector_rows
from bsd_gear.core.summary import RIGGING_NOTE, summarise
from bsd_gear.library import changeable, entry_for, find_indexes
from bsd_gear.ops_detail import set_detail
from bsd_gear.ops_refresh import refresh_objects
from bsd_gear.panel import BSD_OT_finish_set, BSD_PT_inspector, BSD_PT_summary, draw_inspector, draw_summary


def test_registers(bpy, addon):
    assert hasattr(bpy.types, "BSD_PT_inspector") and hasattr(bpy.types, "BSD_PT_summary")
    assert "UNDO" in BSD_OT_finish_set.bl_options
    assert BSD_OT_finish_set.bl_options == {"REGISTER", "UNDO"}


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


def test_a_library_override_cannot_be_changed(bpy, addon, blend):
    select_only(place_linked(blend, NAME))
    assert bpy.ops.object.make_override_library() == {"FINISHED"}
    (override,) = [o for o in bpy.context.scene.objects if o.override_library]
    select_only(override)
    assert override.is_editable and not changeable(override)
    assert bpy.ops.bsd.finish_set(finish="black") == {"CANCELLED"}
    assert override["bsd_finish"] == "natural aluminium"
    assert ("label", "Notice: Linked: cannot be changed", True) in draw(draw_inspector, bpy).log


def test_changeable(bpy, addon, blend):
    assert changeable(place(blend, NAME)) and not changeable(place_linked(blend, NAME))
    assert changeable(SimpleNamespace(is_editable=True))
    assert not changeable(SimpleNamespace(is_editable=False))
    assert not changeable(SimpleNamespace(is_editable=True, override_library=object()))


def test_summary_flags_nested_instances(bpy, addon, blend):
    rig, venue = bpy.data.collections.new("Rig"), bpy.data.collections.new("Venue")
    inside = place(blend, NAME); bpy.context.scene.collection.objects.unlink(inside); rig.objects.link(inside)
    inner = bpy.data.objects.new("Rig", None); inner.instance_type = "COLLECTION"; inner.instance_collection = rig
    venue.objects.link(inner)
    outer = bpy.data.objects.new("Venue", None); outer.instance_type = "COLLECTION"; outer.instance_collection = venue
    bpy.context.scene.collection.objects.link(outer)
    s = summarise([outer])
    assert (s.count, s.other, s.uncounted) == (0, 1, 1)


def _library_with_index(built_library, folder):
    """A registered library in `folder` with a copy of the built index; return the index file."""
    index = folder / "bsd_index.json"
    index.write_bytes((built_library / "bsd_index.json").read_bytes())
    register_library(folder)
    return index


def test_an_unchanged_index_is_parsed_once(bpy, addon, built_library, tmp_path, monkeypatch):
    index = _library_with_index(built_library, tmp_path)
    parsed = []
    monkeypatch.setattr(library, "load_index", lambda path: parsed.append(path) or load_index(path))
    assert find_indexes() == find_indexes() == [(tmp_path, load_index(index))]
    assert parsed == [index]


def test_a_rewritten_index_is_read_again(bpy, addon, built_library, tmp_path):
    index = _library_with_index(built_library, tmp_path)
    find_indexes()
    # Another size at the same time.
    read_at = index.stat()
    index.write_text('{"schema": 1, "products": {}}')
    os.utime(index, ns=(read_at.st_atime_ns, read_at.st_mtime_ns))
    assert find_indexes() == [(tmp_path, {"schema": 1, "products": {}})]
    # The same size at another time.
    before = index.stat()
    index.write_text('{"schema": 1, "products": []}')
    os.utime(index, ns=(before.st_atime_ns, before.st_mtime_ns + 10**9))
    assert find_indexes() == []


@pytest.mark.parametrize("lose", ["delete", "damage", "forbid"])
def test_an_index_that_is_lost_is_dropped(bpy, addon, built_library, tmp_path, monkeypatch, lose):
    index = _library_with_index(built_library, tmp_path)
    assert len(find_indexes()) == 1
    if lose == "delete":
        index.unlink()
    elif lose == "damage":
        index.write_text("{broken")
    else:
        # The tests may run as a user who can read any file.
        monkeypatch.setattr(os, "access", lambda path, mode: Path(path) != index)
    assert find_indexes() == [] and index not in library._indexes


def test_unregister_empties_the_index_cache(bpy, addon, registered_library):
    find_indexes()
    assert library._indexes
    addon.unregister()
    try:
        assert not library._indexes
    finally:
        addon.register()


def test_panel_draws_a_finish_that_blender_cannot_show(bpy, addon, blend):
    obj = place(blend, NAME)
    obj["bsd_finishes"] = '["black", "\\ud83d"]'
    select_only(obj)
    inspector = draw(draw_inspector, bpy)
    assert ("label", "Finish: unreadable", True) in inspector.log
    assert [b.finish for b in inspector.buttons("bsd.finish_set")] == ["black"]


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
        assert not hasattr(bpy.types, "BSD_OT_finish_set") and not hasattr(bpy.types, "BSD_OT_connect")
        assert not hasattr(bpy.types, "BSD_OT_detail_set") and not hasattr(bpy.types, "BSD_OT_refresh")
        assert "bsd_allow_mismatch" not in bpy.types.WindowManager.bl_rna.properties
    finally:
        addon.register()
    assert hasattr(bpy.types, "BSD_PT_inspector") and hasattr(bpy.types, "BSD_OT_finish_set")
    assert hasattr(bpy.types, "BSD_OT_connect")
    assert hasattr(bpy.types, "BSD_OT_detail_set") and hasattr(bpy.types, "BSD_OT_refresh")
    assert "bsd_allow_mismatch" in bpy.types.WindowManager.bl_rna.properties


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
        self.enabled = True

    def label(self, text="", **_):
        text.encode()
        self.log.append(("label", text, self.alert))

    def operator(self, idname, **options):
        options.get("text", "").encode()
        button = SimpleNamespace(enabled=self.enabled)
        self.log.append(("operator", idname, options.get("text"), button))
        return button

    def prop(self, data, name, **options):
        # Blender draws nothing, and says so only on the console, for a property that is not there.
        assert name in data.bl_rna.properties
        self.log.append(("prop", name, getattr(data, name)))

    def row(self, **_):
        child = Layout(self.log)
        child.alert = self.alert
        child.enabled = self.enabled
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
    assert ("label", "1 repeated by a modifier or an instance: weight may be incomplete", True) in log
    assert not any("without weight" in entry[1] or "not counted" in entry[1] for entry in log)


def test_panel_draw_methods_use_the_draw_functions(bpy, addon):
    for panel, function in ((BSD_PT_inspector, draw_inspector), (BSD_PT_summary, draw_summary)):
        layout = Layout()
        panel.draw(SimpleNamespace(layout=layout), bpy.context)
        assert layout.log == draw(function, bpy).log


@pytest.mark.parametrize("selected", [False, True])
def test_panel_has_connect_and_its_toggle(bpy, addon, blend, selected):
    if selected:
        select_only(place(blend, NAME))
    assert bpy.context.window_manager.bsd_allow_mismatch is False
    for allow in (False, True):
        bpy.context.window_manager.bsd_allow_mismatch = allow
        inspector = draw(draw_inspector, bpy)
        assert ("prop", "bsd_allow_mismatch", allow) in inspector.log
        assert [b.allow_mismatch for b in inspector.buttons("bsd.connect")] == [allow]
    bpy.context.window_manager.bsd_allow_mismatch = False


@pytest.mark.parametrize("selected", [False, True])
def test_panel_has_the_detail_and_refresh_buttons(bpy, addon, blend, selected):
    if selected:
        select_only(place(blend, NAME))
    inspector = draw(draw_inspector, bpy)
    assert [b.level for b in inspector.buttons("bsd.detail_set")] == ["STANDARD", "SIMPLE"]
    assert [b.scope for b in inspector.buttons("bsd.refresh")] == ["SELECTED", "ALL"]


@pytest.mark.parametrize("selected, live", [("nothing", False), ("other", False), ("gear", True)])
def test_refresh_selected_is_live_only_with_gear_selected(bpy, addon, blend, selected, live):
    gear = place(blend, NAME)
    empty = bpy.data.objects.new("Empty", None); bpy.context.scene.collection.objects.link(empty)
    select_only(*{"nothing": (), "other": (empty,), "gear": (empty, gear)}[selected])
    buttons = draw(draw_inspector, bpy).buttons("bsd.refresh")
    assert [(b.scope, b.enabled) for b in buttons] == [("SELECTED", live), ("ALL", True)]


def test_the_toggle_is_not_on_the_scene(bpy, addon):
    assert "bsd_allow_mismatch" not in bpy.types.Scene.bl_rna.properties
    toggle = bpy.types.WindowManager.bl_rna.properties["bsd_allow_mismatch"]
    assert toggle.name == "Allow mismatch" and toggle.default is False


def test_summary_flags_a_mirrored_and_an_instanced_piece(bpy, addon, blend):
    mirrored = place(blend, NAME); mirrored.modifiers.new("Mirror", "MIRROR")
    pieces = [mirrored]
    for instance_type in ("VERTS", "FACES"):
        parent = bpy.data.objects.new(instance_type, bpy.data.meshes.new(instance_type))
        bpy.context.scene.collection.objects.link(parent)
        parent.instance_type = instance_type
        child = place(blend, NAME); child.parent = parent; pieces.append(child)
    select_only(*pieces)
    assert summarise(bpy.context.selected_objects).uncounted == 3
    assert ("label", "3 repeated by a modifier or an instance: weight may be incomplete", True) in draw(draw_summary, bpy).log


def test_summary_counts_scaled_gear_in_world_space(bpy, addon, blend):
    rig = bpy.data.objects.new("Rig", None); bpy.context.scene.collection.objects.link(rig); rig.scale = (2, 2, 2)
    own = place(blend, NAME); own.scale = (2, 1, 1)
    carried = place(blend, NAME); carried.parent = rig
    plain = place(blend, NAME); plain.rotation_euler = (0.3, 0.4, 0.5); plain.location = (100, 200, 300)
    select_only(own, carried, plain)
    bpy.context.view_layer.update()
    s = summarise(bpy.context.selected_objects)
    assert (s.count, s.scaled, s.weight_kg) == (3, 2, 60.0)
    assert ("label", "2 scaled: weight may not match the record", True) in draw(draw_summary, bpy).log
    select_only(plain)
    assert not any("scaled" in str(line) for line in draw(draw_summary, bpy).log)


def test_a_library_that_is_switched_off_is_not_used(bpy, addon, registered_library, blend):
    obj = place(blend, NAME)
    (registered,) = [l for l in bpy.context.preferences.filepaths.asset_libraries if l.name == "BSD Test"]
    registered.enabled = False
    assert find_indexes() == [] and entry_for(obj) is None
    assert set_detail([obj], "simple")[1:] == [("WARNING", "Skipped 1: not found in an installed library.")]
    assert refresh_objects([obj])[1:] == [("WARNING", "Skipped 1: not found in an installed library.")]
    select_only(obj)
    assert ("label", "Notice: Not found in an installed library", True) in draw(draw_inspector, bpy).log
    registered.enabled = True
    assert entry_for(obj) is not None


@pytest.mark.parametrize("weight", [None, "heavy", 0.0])
def test_summary_panel_says_that_no_weight_is_recorded(bpy, addon, blend, weight):
    pieces = [place(blend, NAME), place(blend, NAME)]
    for obj in pieces:
        if weight is None:
            del obj["bsd_weight_kg"]
        else:
            obj["bsd_weight_kg"] = weight
    select_only(*pieces)
    log = draw(draw_summary, bpy).log
    assert ("label", "Weight: none recorded", False) in log
    assert ("label", "2 without weight", True) in log
    assert not any("kg" in entry[1] for entry in log)


def test_summary_panel_rounds_halves_up_after_adding_the_pieces(bpy, addon, blend):
    pieces = [place(blend, NAME) for _ in range(3)]
    for obj in pieces:
        obj["bsd_weight_kg"] = 2.105
        obj["bsd_power_w"] = 1.15
    select_only(*pieces)
    labels = draw(draw_summary, bpy).labels()
    assert "Weight: 6.32 kg (13.9 lb)" in labels
    assert "Power: 3.5 W" in labels


def test_summary_panel_totals_what_has_a_weight_and_alerts_for_the_rest(bpy, addon, blend):
    weighed, unweighed = place(blend, NAME), place(blend, NAME)
    del unweighed["bsd_weight_kg"]
    select_only(weighed, unweighed)
    log = draw(draw_summary, bpy).log
    assert ("label", "Weight: 20 kg (44.1 lb)", False) in log
    assert ("label", "1 without weight", True) in log
    # The lines after it are not drawn as alerts.
    assert ("label", "Gear: 2", False) in log and ("label", "Power: 0 W", False) in log


def test_panels_say_that_a_weight_is_estimated(bpy, addon, blend):
    estimated, unweighed = place(blend, NAME), place(blend, NAME)
    estimated["bsd_estimated"] = '["weight"]'
    del unweighed["bsd_weight_kg"]
    select_only(estimated, unweighed)
    bpy.context.view_layer.objects.active = estimated
    assert ("label", "Weight: 20 kg (44.1 lb), estimated", False) in draw(draw_inspector, bpy).log
    log = draw(draw_summary, bpy).log
    assert log.index(("label", "1 with estimated weight", True)) == log.index(("label", "1 without weight", True)) + 1
    # The lines after it are not drawn as alerts.
    assert ("label", "Gear: 2", False) in log and ("label", "Power: 0 W", False) in log
    select_only(unweighed)
    assert not any("estimated" in str(line) for line in draw(draw_summary, bpy).log)


def test_inspector_lists_the_ways_of_a_placed_block(bpy, addon, blend):
    select_only(place(blend, NAME_BLOCK))
    assert "Connections: +x, -x, +y" in draw(draw_inspector, bpy).labels()
