"""Refresh: bring a placed piece up to the newest installed revision without moving it."""

import json
import shutil

import pytest
from helpers import NAME, NAME_OTHER, place, place_appended, place_linked, register_library, select_only

from bsd_gear.core.inspector import inspector_rows
from bsd_gear.library import entry_for
from bsd_gear.ops_detail import set_detail
from bsd_gear.ops_refresh import refresh_objects

LINKED = ("WARNING", "Skipped 1: linked, cannot be changed.")
UNKNOWN = ("WARNING", "Skipped 1: not found in an installed library.")
KEPT = ("WARNING", "Skipped 1: its material cannot be kept.")


@pytest.fixture
def rev2_blend(library_rev2):
    return library_rev2 / "truss/test.blend"


def refreshed(count, up_to_date):
    return ("INFO", f"Refreshed {count}, {up_to_date} already up to date.")


def properties(obj):
    return {key: obj[key] for key in obj.keys()}


def edited_library(library, folder, edit):
    """A copy of `library` in `folder` with `edit` applied to the index entry of the 3 m straight; registered."""
    shutil.copytree(library, folder)
    index = folder / "bsd_index.json"
    data = json.loads(index.read_text(encoding="utf-8"))
    edit(data["products"]["test.box.3000"])
    index.write_text(json.dumps(data), encoding="utf-8")
    register_library(folder, "BSD Edited")


def test_refresh_updates_data_and_mesh_and_keeps_user_choices(bpy, addon, registered_library, library_rev2, blend):
    obj = place(blend, NAME); obj["bsd_finish"] = "black"; obj.location = (4, 5, 6)
    register_library(library_rev2, "BSD Test 2")
    assert refresh_objects([obj]) == [("INFO", "Refreshed 1, 0 already up to date.")]
    bpy.context.view_layer.update()
    assert obj["bsd_rev"] == 2 and obj["bsd_weight_kg"] == 21.0 and obj["bsd_status"] == "checked" and obj["bsd_finish"] == "black"
    assert tuple(obj.dimensions) == pytest.approx((3.1, 0.3, 0.3), abs=0.001) and tuple(obj.location) == (4, 5, 6)


def test_refresh_keeps_simple_detail(bpy, addon, registered_library, library_rev2, blend, rev2_blend):
    obj = place(blend, NAME); set_detail([obj], "simple"); old = obj.data.name
    register_library(library_rev2, "BSD Test 2")
    assert refresh_objects([obj]) == [refreshed(1, 0)]
    new = place(rev2_blend, NAME)
    assert obj.data.name == new.data.name + ".simple" and obj.data.name != old
    assert obj["bsd_detail"] == "simple" and obj["bsd_rev"] == 2


@pytest.mark.parametrize("detail", ["fancy", 3, None])
def test_refresh_takes_any_other_detail_as_standard(bpy, addon, registered_library, library_rev2, blend, detail):
    obj = place(blend, NAME)
    if detail is None:
        del obj["bsd_detail"]
    else:
        obj["bsd_detail"] = detail
    register_library(library_rev2, "BSD Test 2")
    assert refresh_objects([obj]) == [refreshed(1, 0)]
    assert not obj.data.name.endswith(".simple")


def test_refresh_leaves_up_to_date_objects(bpy, addon, registered_library, blend):
    obj = place(blend, NAME); obj["bsd_finish"] = "black"; obj["bsd_mine"] = 1; mesh = obj.data; before = properties(obj)
    assert refresh_objects([obj]) == [("INFO", "Refreshed 0, 1 already up to date.")]
    assert obj.data == mesh and properties(obj) == before


def test_refresh_replaces_a_mesh_that_is_not_the_librarys(bpy, addon, registered_library, blend):
    obj = place(blend, NAME); mesh = obj.data.name; obj.data = bpy.data.meshes.new("mine")
    assert refresh_objects([obj]) == [refreshed(1, 0)] and obj.data.name == mesh


def test_refresh_scope(bpy, addon, registered_library, library_rev2, blend):
    a, b = place(blend, NAME), place(blend, NAME)
    register_library(library_rev2, "BSD Test 2")
    select_only(a)
    assert bpy.ops.bsd.refresh() == {"FINISHED"}
    assert (a["bsd_rev"], b["bsd_rev"]) == (2, 1)
    assert bpy.ops.bsd.refresh(scope="SELECTED") == {"CANCELLED"}
    assert b["bsd_rev"] == 1
    assert bpy.ops.bsd.refresh(scope="ALL") == {"FINISHED"}
    assert b["bsd_rev"] == 2
    assert bpy.ops.bsd.refresh(scope="ALL") == {"CANCELLED"}


def test_refresh_all_needs_no_selection_and_no_gear(bpy, addon, registered_library, library_rev2, blend):
    assert bpy.ops.bsd.refresh.poll()
    assert bpy.ops.bsd.refresh(scope="ALL") == {"CANCELLED"}
    obj = place(blend, NAME); register_library(library_rev2, "BSD Test 2"); select_only()
    assert bpy.ops.bsd.refresh(scope="ALL") == {"FINISHED"} and obj["bsd_rev"] == 2


def test_refresh_operator_reports_each_result(bpy, addon, registered_library, library_rev2, blend, capfd):
    select_only(place(blend, NAME), place_linked(blend, NAME))
    register_library(library_rev2, "BSD Test 2")
    capfd.readouterr()
    assert bpy.ops.bsd.refresh() == {"FINISHED"}
    out = capfd.readouterr().out
    assert "Refreshed 1, 0 already up to date." in out and "Skipped 1: linked, cannot be changed." in out


def test_refresh_leaves_rotation_scale_and_parent(bpy, addon, registered_library, library_rev2, blend):
    parent = bpy.data.objects.new("Parent", None); bpy.context.scene.collection.objects.link(parent)
    obj = place(blend, NAME); obj.parent = parent; obj.rotation_euler = (0.1, 0.2, 0.3); obj.scale = (2, 1, 1)
    bpy.context.view_layer.update()
    before = (obj.parent, tuple(obj.rotation_euler), tuple(obj.scale), obj.matrix_world.copy())
    register_library(library_rev2, "BSD Test 2")
    refresh_objects([obj]); bpy.context.view_layer.update()
    assert (obj.parent, tuple(obj.rotation_euler), tuple(obj.scale), obj.matrix_world) == before


def test_appended_copies_count_as_up_to_date(bpy, addon, registered_library, blend):
    a, b = place_appended(blend, NAME), place_appended(blend, NAME)                  # b's mesh name ends ".001"
    assert refresh_objects([a, b]) == [("INFO", "Refreshed 0, 2 already up to date.")]


def test_refresh_keeps_an_appended_mesh_until_it_changes(bpy, addon, registered_library, blend, library_rev2):
    a, b = place_appended(blend, NAME), place_appended(blend, NAME)
    mesh = b.data
    mesh.uv_layers.new(name="Custom UV")
    del b["bsd_weight_kg"]
    assert refresh_objects([a, b]) == [refreshed(1, 1)]
    assert b["bsd_weight_kg"] == a["bsd_weight_kg"]
    assert b.data == mesh and "Custom UV" in b.data.uv_layers and b.data != a.data

    register_library(library_rev2, "BSD Test 2")
    assert refresh_objects([b]) == [refreshed(1, 0)]
    assert b.data != mesh and b["bsd_rev"] == 2


def test_refresh_checks_the_path_even_with_a_matching_copy(bpy, addon, built_library, blend, tmp_path):
    edited_library(built_library, tmp_path / "lib", lambda entry: entry.update(file="../outside.blend"))
    a, b = place_appended(blend, NAME), place_appended(blend, NAME)
    del b["bsd_weight_kg"]
    assert refresh_objects([b]) == [refreshed(0, 0), ("WARNING", "Skipped 1: library file missing.")]
    assert "bsd_weight_kg" not in b and b.data != a.data


def test_detail_refuses_out_of_date(bpy, addon, registered_library, library_rev2, blend):
    obj = place(blend, NAME); register_library(library_rev2, "BSD Test 2")
    mesh = obj.data
    assert set_detail([obj], "simple") == [("INFO", "Set 0 to simple."), ("WARNING", "Skipped 1: out of date, run Refresh first.")]
    assert obj.data == mesh and obj["bsd_detail"] == "standard"


def test_an_older_library_never_lowers_a_revision(bpy, addon, registered_library, library_rev2):   # Review Focus 3
    obj = place(library_rev2 / "truss/test.blend", NAME); mesh = obj.data.name       # rev 2 object, rev 1 library installed
    newer = ("WARNING", "Skipped 1: newer than the installed library.")
    assert refresh_objects([obj]) == [("INFO", "Refreshed 0, 0 already up to date."), newer]
    assert set_detail([obj], "simple") == [("INFO", "Set 0 to simple."), newer]
    assert obj["bsd_rev"] == 2 and obj["bsd_weight_kg"] == 21.0 and obj.data.name == mesh


def test_refresh_skips_linked_and_unknown(bpy, addon, registered_library, blend):    # Review Focus 3 and 4
    stray = place(blend, NAME); stray["bsd_id"] = "gone.from.library"
    assert refresh_objects([place_linked(blend, NAME), stray]) == [("INFO", "Refreshed 0, 0 already up to date."),
        ("WARNING", "Skipped 1: linked, cannot be changed."), ("WARNING", "Skipped 1: not found in an installed library.")]


def test_refresh_skips_a_library_override(bpy, addon, registered_library, library_rev2, blend):
    select_only(place_linked(blend, NAME))
    assert bpy.ops.object.make_override_library() == {"FINISHED"}
    (override,) = [o for o in bpy.context.scene.objects if o.override_library]
    register_library(library_rev2, "BSD Test 2")
    before = properties(override)
    assert refresh_objects([override]) == [refreshed(0, 0), LINKED]
    assert properties(override) == before


def test_refresh_when_the_library_file_is_gone(bpy, addon, registered_library, library_rev2, blend, tmp_path):   # Review Focus 3
    lib2 = tmp_path / "lib2"; shutil.copytree(library_rev2, lib2); (lib2 / "truss/test.blend").unlink(); register_library(lib2, "BSD Test 2")
    obj = place(blend, NAME)
    assert refresh_objects([obj]) == [("INFO", "Refreshed 0, 0 already up to date."), ("WARNING", "Skipped 1: library file missing.")]
    assert obj["bsd_rev"] == 1 and obj["bsd_weight_kg"] == 20.0


def test_damaged_revision_is_refreshed(bpy, addon, registered_library, blend):       # Review Focus 4
    obj = place(blend, NAME); obj["bsd_rev"] = "one"
    assert refresh_objects([obj]) == [("INFO", "Refreshed 1, 0 already up to date.")] and obj["bsd_rev"] == 1


@pytest.mark.parametrize("rev", [None, 1.0, 5.0, True, 0, -3, [2]])
def test_what_is_not_a_whole_number_or_is_low_is_refreshed(bpy, addon, registered_library, blend, rev):
    obj = place(blend, NAME)
    if rev is None:
        del obj["bsd_rev"]
    else:
        obj["bsd_rev"] = rev
    assert set_detail([obj], "simple")[1:] == [("WARNING", "Skipped 1: out of date, run Refresh first.")]
    assert refresh_objects([obj]) == [refreshed(1, 0)] and obj["bsd_rev"] == 1


def test_refresh_takes_nothing_twice_and_ignores_what_is_not_gear(bpy, addon, registered_library, blend):
    obj = place(blend, NAME); empty = bpy.data.objects.new("Empty", None)
    assert refresh_objects([]) == [refreshed(0, 0)]
    assert refresh_objects(iter([obj, empty, obj])) == [refreshed(0, 1)]


def test_refresh_removes_what_the_entry_no_longer_has(bpy, addon, built_library, library_rev2, blend, tmp_path):
    obj = place(blend, NAME); obj["bsd_mine"] = "kept"; obj["note"] = "kept"; obj["bsd_finish"] = "black"
    assert "bsd_weight_kg" in obj

    def edit(entry):
        del entry["props"]["bsd_weight_kg"]
        entry["props"]["bsd_detail"] = "simple"

    edited_library(library_rev2, tmp_path / "lib", edit)
    assert refresh_objects([obj]) == [refreshed(1, 0)]
    assert "bsd_weight_kg" not in obj and (obj["bsd_mine"], obj["note"]) == ("kept", "kept")
    # The user's choices are never taken from the entry.
    assert (obj["bsd_finish"], obj["bsd_detail"]) == ("black", "standard")


def test_refresh_passes_over_what_cannot_be_a_property(bpy, addon, built_library, library_rev2, blend, tmp_path):
    spoiled = {
        "bsd_weight_kg": True, "bsd_power_w": [1], "bsd_name": {"a": 1}, "bsd_brand": None, "bsd_series": "\ud83d",
        "bsd_length_mm": 2**31, "bsd_width_mm": -2**31 - 1, "name": "not ours", "bsd_" + "x" * 60: 1,
        "bsd_\ud83d": 1,
    }
    extra = {"bsd_new": 2.5, "bsd_" + "y" * 59: -2**31, "bsd_top": 2**31 - 1}
    obj = place(blend, NAME); obj["bsd_power_w"] = 7
    before = properties(obj)
    edited_library(library_rev2, tmp_path / "lib", lambda entry: entry["props"].update(spoiled | extra))
    assert refresh_objects([obj]) == [refreshed(1, 0)]
    for key in ("bsd_weight_kg", "bsd_power_w", "bsd_name", "bsd_brand", "bsd_series", "bsd_length_mm",
                "bsd_width_mm"):
        assert obj[key] == before[key]
    assert "name" not in obj and {key: obj[key] for key in extra} == extra and obj["bsd_rev"] == 2


def test_refresh_does_not_change_the_index_in_memory(bpy, addon, registered_library, library_rev2, blend):
    register_library(library_rev2, "BSD Test 2")
    first, second = place(blend, NAME), place(blend, NAME)
    refresh_objects([first])
    assert refresh_objects([second]) == [refreshed(1, 0)] and properties(second) == properties(first)


def test_refresh_handles_each_product_of_a_mixed_set(bpy, addon, registered_library, library_rev2, blend):
    other = place(registered_library / "truss/test.blend", NAME)
    stray = place(blend, NAME); stray["bsd_id"] = "gone.from.library"
    register_library(library_rev2, "BSD Test 2")
    assert refresh_objects([stray, other]) == [refreshed(1, 0), UNKNOWN]


def test_refresh_skips_gear_that_has_no_mesh(bpy, addon, registered_library, library_rev2):   # Review Focus 4
    register_library(library_rev2, "BSD Test 2")
    empty = bpy.data.objects.new("Empty", None); empty["bsd_id"], empty["bsd_rev"] = "test.box.3000", 1
    assert refresh_objects([empty]) == [refreshed(0, 0), ("WARNING", "Skipped 1: not a mesh object.")]
    assert properties(empty) == {"bsd_id": "test.box.3000", "bsd_rev": 1}


def test_refresh_skips_a_piece_in_edit_mode(bpy, addon, registered_library, library_rev2, blend):
    obj = place_appended(blend, NAME); select_only(obj)
    register_library(library_rev2, "BSD Test 2")
    mesh, before = obj.data.name, properties(obj)
    bpy.ops.object.mode_set(mode="EDIT")
    assert refresh_objects([obj]) == [refreshed(0, 0), ("WARNING", "Skipped 1: in Edit Mode.")]
    bpy.ops.object.mode_set(mode="OBJECT")
    assert obj.data.name == mesh and properties(obj) == before


def test_placements_after_a_library_update_never_reuse_the_old_mesh(bpy, addon, built_library, library_rev2, tmp_path):
    lib = tmp_path / "lib"; shutil.copytree(built_library, lib)
    old = place(lib / "truss/test.blend", NAME)
    shutil.copytree(library_rev2, lib, dirs_exist_ok=True)                           # the library is updated in place
    new = place(lib / "truss/test.blend", NAME); bpy.context.view_layer.update()
    assert old.data.name != new.data.name and new["bsd_rev"] == 2
    assert tuple(new.dimensions)[0] == pytest.approx(3.1, abs=0.001) and tuple(old.dimensions)[0] == pytest.approx(3.0, abs=0.001)


@pytest.mark.parametrize("props", [
    lambda props: props | {"bsd_rev": 1},
    lambda props: {},
    lambda props: props | {"bsd_rev": 3, "bsd_id": "test.boxb.2000"},
], ids=["lower-revision", "no-properties", "another-product"])
def test_refresh_takes_no_entry_whose_properties_disagree_with_it(bpy, addon, library_rev2, rev2_blend, tmp_path, props):
    obj = place(rev2_blend, NAME); mesh, before = obj.data, properties(obj)

    def edit(entry):
        entry["rev"] = 3
        entry["props"] = props(entry["props"])

    edited_library(library_rev2, tmp_path / "lib", edit)
    assert refresh_objects([obj]) == [refreshed(0, 0), UNKNOWN]
    assert obj.data == mesh and properties(obj) == before


def test_refresh_never_removes_the_users_choices(bpy, addon, registered_library, library_rev2, blend, tmp_path):
    obj = place(blend, NAME); obj["bsd_finish"] = "black"; set_detail([obj], "simple")

    def edit(entry):
        del entry["props"]["bsd_finish"], entry["props"]["bsd_detail"]

    edited_library(library_rev2, tmp_path / "lib", edit)
    assert refresh_objects([obj]) == [refreshed(1, 0)]
    assert (obj["bsd_finish"], obj["bsd_detail"]) == ("black", "simple")
    assert obj.data.name.endswith(".simple")


def test_refresh_gives_a_choice_the_piece_has_none_of(bpy, addon, registered_library, library_rev2, blend):
    obj = place(blend, NAME); del obj["bsd_finish"], obj["bsd_detail"]
    register_library(library_rev2, "BSD Test 2")
    assert refresh_objects([obj]) == [refreshed(1, 0)]
    assert (obj["bsd_finish"], obj["bsd_detail"]) == ("natural aluminium", "standard")


def shown(obj):
    return [slot.material for slot in obj.material_slots]


def on_the_object(obj, material):
    obj.material_slots[0].link = "OBJECT"
    obj.material_slots[0].material = material


def on_the_mesh(obj, material):
    obj.material_slots[0].link = "DATA"
    obj.data.materials[0] = material


def as_active(obj, material):
    obj.active_material = material


@pytest.mark.parametrize("give", [on_the_object, on_the_mesh, as_active])
@pytest.mark.parametrize("helper", [place, place_appended])
def test_a_material_stays_on_the_piece(bpy, addon, registered_library, library_rev2, blend, helper, give):
    obj, plain = helper(blend, NAME), helper(blend, NAME)
    red = bpy.data.materials.new("Red")
    give(obj, red)
    # On a packed piece a material on the mesh is on every piece that shares it.
    plain_before = shown(plain)
    assert shown(obj) == [red] and (plain_before == [None] or (give is on_the_mesh and helper is place))
    set_detail([obj, plain], "simple")
    assert shown(obj) == [red] and shown(plain) == plain_before
    set_detail([obj, plain], "standard")
    assert shown(obj) == [red] and shown(plain) == plain_before
    register_library(library_rev2, "BSD Test 2")
    assert refresh_objects([obj, plain]) == [refreshed(2, 0)]
    assert shown(obj) == [red] and shown(plain) == plain_before
    assert obj.material_slots[0].link == "OBJECT"


def test_a_piece_without_a_material_gains_none_from_a_shared_mesh(bpy, addon, registered_library, blend):
    painted, plain = place_appended(blend, NAME), place(blend, NAME)
    on_the_mesh(painted, bpy.data.materials.new("Red"))
    plain.material_slots[0].link = "DATA"
    set_detail([plain], "simple"); set_detail([plain], "standard")
    assert plain.data == painted.data and shown(plain) == [None]


def two_materials(bpy, obj):
    """Give `obj`, which has a local mesh, two slots with a material each: on the object, and on the mesh."""
    red, blue = bpy.data.materials.new("Red"), bpy.data.materials.new("Blue")
    obj.data.materials.append(None)
    on_the_object(obj, red)
    obj.data.materials[1] = blue
    assert shown(obj) == [red, blue]
    return [red, blue]


def test_two_materials_are_both_kept(bpy, addon, registered_library, library_rev2, blend):
    obj, other = place_appended(blend, NAME), place(blend, NAME)
    materials = two_materials(bpy, obj)
    # So that the simple mesh the first piece gets is one that another piece uses.
    set_detail([other], "simple")
    green = bpy.data.materials.new("Green")
    on_the_object(other, green)
    set_detail([obj], "simple")
    assert shown(obj) == materials and obj.data == other.data and shown(other) == [green, None]
    set_detail([obj], "standard")
    assert shown(obj) == materials
    register_library(library_rev2, "BSD Test 2")
    assert refresh_objects([obj]) == [refreshed(1, 0)]
    assert shown(obj) == materials and [slot.link for slot in obj.material_slots] == ["OBJECT", "OBJECT"]


def test_refresh_skips_a_piece_whose_material_cannot_be_kept(bpy, addon, registered_library, library_rev2, rev2_blend,
                                                             blend):
    obj = place_appended(blend, NAME)
    materials = two_materials(bpy, obj)
    # The mesh of revision 2 that is in the file is now a packed one, with one slot.
    packed = place(rev2_blend, NAME).data
    register_library(library_rev2, "BSD Test 2")
    mesh, before = obj.data, properties(obj)
    linked = place_linked(blend, NAME)
    assert refresh_objects([obj, linked]) == [refreshed(0, 0), LINKED, KEPT]
    assert obj.data == mesh and properties(obj) == before and shown(obj) == materials
    assert list(packed.materials) == [None]


DIFFERS = "Differs from the installed library: run Refresh"


def notices(obj):
    return [row.value for row in inspector_rows(obj, entry_for(obj)[1], True) if row.label == "Notice"]


def test_a_freshly_placed_piece_is_up_to_date(bpy, addon, registered_library, blend):
    pieces = [place(blend, NAME), place_appended(blend, NAME), place(registered_library / "truss/other.blend", NAME_OTHER)]
    assert refresh_objects(pieces) == [refreshed(0, 3)]
    assert [notices(obj) for obj in pieces] == [[], [], []]


def _edit_weight(obj):
    obj["bsd_weight_kg"] = 2.0


def _damage_weight(obj):
    obj["bsd_weight_kg"] = "heavy"


def _lose_connections(obj):
    del obj["bsd_connections"]


def _old_status(obj):
    obj["bsd_status"] = "draft"


def _gain_a_key(obj):
    obj["bsd_power_w"] = 500.0


@pytest.mark.parametrize("change", [_edit_weight, _damage_weight, _lose_connections, _old_status, _gain_a_key])
def test_a_piece_that_differs_at_the_same_revision_is_refreshed(bpy, addon, registered_library, blend, change):
    obj = place(blend, NAME); before = properties(obj); mesh = obj.data
    obj["bsd_finish"] = "black"; obj["bsd_mine"] = "kept"
    change(obj)
    assert notices(obj) == [DIFFERS]
    select_only(obj)
    assert bpy.ops.bsd.refresh() == {"FINISHED"}
    assert properties(obj) == before | {"bsd_finish": "black", "bsd_mine": "kept"} and obj.data == mesh
    assert refresh_objects([obj]) == [refreshed(0, 1)] and notices(obj) == []


@pytest.mark.parametrize("props", [{"bsd_status": "checked"}, {"bsd_new": 2.5}], ids=["status", "new-property"])
def test_a_library_that_differs_at_the_same_revision_is_taken(bpy, addon, built_library, blend, tmp_path, props):
    obj = place(blend, NAME)
    edited_library(built_library, tmp_path / "lib", lambda entry: entry["props"].update(props))
    assert notices(obj) == [DIFFERS]
    assert refresh_objects([obj]) == [refreshed(1, 0)]
    assert {key: obj[key] for key in props} == props
    assert refresh_objects([obj]) == [refreshed(0, 1)] and notices(obj) == []


def test_a_newer_library_version_alone_is_no_difference(bpy, addon, built_library, blend, tmp_path):
    obj = place(blend, NAME); before = properties(obj)
    edited_library(built_library, tmp_path / "lib",
                   lambda entry: entry["props"].update(bsd_library_version="9.0.0"))
    assert refresh_objects([obj]) == [refreshed(0, 1)]
    assert properties(obj) == before and notices(obj) == []


def test_a_whole_number_held_otherwise_equals_the_entrys(bpy, addon, registered_library, blend):
    obj = place(blend, NAME)
    obj["bsd_length_mm"] = 3000
    assert refresh_objects([obj]) == [refreshed(0, 1)] and notices(obj) == []
