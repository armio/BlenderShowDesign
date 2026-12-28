"""The switch between the full and the simple model of a placed piece."""

import json
import shutil
from pathlib import Path

import pytest
from helpers import NAME, place, place_appended, place_linked, register_library, select_only

from bsd_gear.library import entry_for, fetch_mesh, uses_mesh
from bsd_gear.ops_detail import BSD_OT_detail_set, set_detail
from bsd_gear.ops_refresh import BSD_OT_refresh

LINKED = ("WARNING", "Skipped 1: linked, cannot be changed.")
KEPT = ("WARNING", "Skipped 1: its material cannot be kept.")


def test_switch_to_simple_and_back(bpy, addon, registered_library, blend):
    obj = place(blend, NAME); standard = obj.data.name
    assert set_detail([obj], "simple") == [("INFO", "Set 1 to simple.")]
    assert obj.data.name == standard + ".simple" and obj["bsd_detail"] == "simple" and len(bpy.data.objects) == 1
    bpy.ops.outliner.orphans_purge(do_recursive=True)       # the unused standard mesh goes
    set_detail([obj], "standard"); bpy.context.view_layer.update()
    assert obj.data.name == standard and tuple(obj.dimensions) == pytest.approx((3.0, 0.3, 0.3), abs=0.001)
    assert obj["bsd_detail"] == "standard"


def test_operator_runs(bpy, addon, registered_library, blend):
    obj = place(blend, NAME); select_only(obj)
    assert bpy.ops.bsd.detail_set(level="SIMPLE") == {"FINISHED"} and obj.data.name.endswith(".simple")
    assert "UNDO" in BSD_OT_detail_set.bl_options and "UNDO" in BSD_OT_refresh.bl_options


def test_switch_never_hands_out_a_plainly_linked_mesh(bpy, addon, registered_library, blend):
    place_linked(blend, NAME); obj = place(blend, NAME)             # a linked and a packed mesh of one name
    set_detail([obj], "simple"); set_detail([obj], "standard")
    assert obj.data.library is None or obj.data.is_linked_packed


def test_same_detail_replaces_a_plainly_linked_mesh(bpy, addon, registered_library, blend):
    obj = place_appended(blend, NAME)
    obj.data = place_linked(blend, NAME).data
    set_detail([obj], "standard")
    assert obj.data.library is None


def test_switch_changes_only_the_given_user_of_a_shared_mesh(bpy, addon, registered_library, blend):
    a, b = place(blend, NAME), place(blend, NAME); set_detail([a], "simple")
    assert a.data.name.endswith(".simple") and not b.data.name.endswith(".simple")


def test_switch_skips_linked_and_unknown(bpy, addon, registered_library, blend):     # Review Focus 3 and 4
    stray = place(blend, NAME); stray["bsd_id"] = "gone.from.library"; mesh = stray.data.name
    reports = set_detail([place_linked(blend, NAME), stray], "simple")
    assert reports == [("INFO", "Set 0 to simple."), ("WARNING", "Skipped 1: linked, cannot be changed."),
                       ("WARNING", "Skipped 1: not found in an installed library.")]
    assert stray.data.name == mesh


def test_switch_without_any_library(bpy, addon, blend):                              # Review Focus 3
    obj = place(blend, NAME); mesh = obj.data.name
    assert set_detail([obj], "simple") == [("INFO", "Set 0 to simple."), ("WARNING", "Skipped 1: not found in an installed library.")]
    assert obj.data.name == mesh


@pytest.mark.parametrize("spoil", [Path.unlink, lambda f: f.write_bytes(b"broken")])
def test_switch_when_the_library_file_is_gone(bpy, addon, built_library, tmp_path, spoil):  # Review Focus 3
    lib = tmp_path / "lib"; shutil.copytree(built_library, lib); register_library(lib)
    obj = place(lib / "truss/test.blend", NAME); mesh = obj.data.name
    spoil(lib / "truss/test.blend")                                                  # the index is still there
    assert set_detail([obj], "simple") == [("INFO", "Set 0 to simple."), ("WARNING", "Skipped 1: library file missing.")]
    assert obj.data.name == mesh and obj["bsd_detail"] == "standard"


def test_switch_skips_a_library_override(bpy, addon, registered_library, blend):
    select_only(place_linked(blend, NAME))
    assert bpy.ops.object.make_override_library() == {"FINISHED"}
    (override,) = [o for o in bpy.context.scene.objects if o.override_library]
    mesh = override.data.name
    assert set_detail([override], "simple") == [("INFO", "Set 0 to simple."), LINKED]
    assert override.data.name == mesh and override["bsd_detail"] == "standard"


def test_switch_takes_nothing_twice_and_ignores_what_is_not_gear(bpy, addon, registered_library, blend):
    obj = place(blend, NAME)
    empty = bpy.data.objects.new("Empty", None)
    assert set_detail([], "simple") == [("INFO", "Set 0 to simple.")]
    assert set_detail(iter([obj, empty, obj]), "simple") == [("INFO", "Set 1 to simple.")]


def test_switch_skips_gear_that_has_no_mesh(bpy, addon, registered_library, blend):  # Review Focus 4
    empty = bpy.data.objects.new("Empty", None)
    curve = bpy.data.objects.new("Curve", bpy.data.curves.new("Curve", "CURVE"))
    for obj in (empty, curve):
        obj["bsd_id"], obj["bsd_rev"] = "test.box.3000", 1
    good = place(blend, NAME)
    assert set_detail([empty, curve, good], "simple") == [
        ("INFO", "Set 1 to simple."), ("WARNING", "Skipped 2: not a mesh object.")]
    assert good.data.name.endswith(".simple") and empty.data is None and "bsd_detail" not in curve


def test_switch_skips_a_piece_in_edit_mode(bpy, addon, registered_library, blend):
    obj = place_appended(blend, NAME); mesh = obj.data.name; select_only(obj)
    bpy.ops.object.mode_set(mode="EDIT")
    assert set_detail([obj], "simple") == [("INFO", "Set 0 to simple."), ("WARNING", "Skipped 1: in Edit Mode.")]
    bpy.ops.object.mode_set(mode="OBJECT")
    assert obj.data.name == mesh and obj["bsd_detail"] == "standard"


def test_many_pieces_load_the_mesh_once(bpy, addon, registered_library, blend):
    objs = [place(blend, NAME) for _ in range(3)]
    before = len(bpy.data.meshes)
    set_detail(objs, "simple")
    assert len(bpy.data.meshes) == before + 1 and len({obj.data for obj in objs}) == 1


def test_fetch_mesh_takes_a_local_mesh_before_a_packed_one(bpy, addon, registered_library, blend):
    packed = place(blend, NAME); local = place_appended(blend, NAME).data
    root, entry = entry_for(packed)
    assert packed.data.is_linked_packed and local.name == entry["mesh"]
    assert fetch_mesh(root, entry, entry["mesh"]) == local
    bpy.data.meshes.remove(local)
    assert fetch_mesh(root, entry, entry["mesh"]) == packed.data


def test_same_detail_keeps_a_packed_mesh_beside_a_local_one(bpy, addon, registered_library, blend):
    packed = place(blend, NAME); mesh = packed.data
    local = place_appended(blend, NAME)
    assert mesh.name == local.data.name and mesh.is_linked_packed
    set_detail([packed], "standard")
    assert packed.data == mesh


def test_fetch_mesh_loads_a_copy_beside_a_linked_mesh(bpy, addon, registered_library, blend):
    linked = place_linked(blend, NAME)
    root, entry = entry_for(linked)
    mesh = fetch_mesh(root, entry, entry["mesh"])
    assert mesh != linked.data and mesh.library is None and mesh.name == entry["mesh"]


@pytest.mark.parametrize("file", ["../outside.blend", "truss/../../outside.blend", "ABSOLUTE", "truss/test.blend\0x",
                                  "", "truss", "truss/none.blend"])
def test_fetch_mesh_takes_nothing_from_outside_the_library(bpy, addon, built_library, blend, tmp_path, file):
    root = tmp_path / "lib"; shutil.copytree(built_library, root)
    outside = tmp_path / "outside.blend"; shutil.copy(blend, outside)
    mesh = json.loads((root / "bsd_index.json").read_text())["products"]["test.box.3000"]["mesh"]
    entry = {"file": str(outside) if file == "ABSOLUTE" else file}
    assert fetch_mesh(root, entry, mesh) is None and not bpy.data.meshes


@pytest.mark.parametrize("name", ["nope", "", "a\0b"])
def test_fetch_mesh_without_the_mesh_says_nothing(bpy, addon, built_library, recwarn, name):
    assert fetch_mesh(built_library, {"file": "truss/test.blend"}, name) is None
    assert not recwarn and not bpy.data.meshes


@pytest.mark.parametrize("name, used", [
    ("m@1", True), ("m@1.simple", True), ("m@1.001", True), ("m@1.simple.001", True), ("m@1.12345", True),
    ("m@1.01", False), ("m@1.001x", False), ("m@2", False), ("m@1.001.simple", False),
])
def test_uses_mesh(bpy, addon, name, used):
    obj = bpy.data.objects.new("o", bpy.data.meshes.new(name))
    assert uses_mesh(obj, {"mesh": "m@1", "mesh_simple": "m@1.simple"}) is used


def test_uses_mesh_without_a_mesh(bpy, addon):
    entry = {"mesh": "m", "mesh_simple": "m.simple"}
    assert not uses_mesh(bpy.data.objects.new("o", None), entry)
    assert not uses_mesh(bpy.data.objects.new("c", bpy.data.curves.new("m", "CURVE")), entry)


def test_operator_cancels_when_nothing_changed(bpy, addon, registered_library, blend):
    obj = place(blend, NAME); select_only(obj)
    assert bpy.ops.bsd.detail_set(level="STANDARD") == {"CANCELLED"}
    assert bpy.ops.bsd.detail_set(level="SIMPLE") == {"FINISHED"}
    assert bpy.ops.bsd.detail_set(level="SIMPLE") == {"CANCELLED"}
    assert bpy.ops.bsd.detail_set(level="STANDARD") == {"FINISHED"}
    select_only(place_linked(blend, NAME))
    assert bpy.ops.bsd.detail_set(level="SIMPLE") == {"CANCELLED"}


@pytest.mark.parametrize("level", ["STANDARD", "SIMPLE"])
def test_same_detail_keeps_a_separate_copy_of_the_mesh(bpy, addon, registered_library, blend, level):
    a, b = place_appended(blend, NAME), place_appended(blend, NAME)
    if level == "SIMPLE":
        set_detail([a, b], "simple")
        b.data = b.data.copy()
    mesh = b.data
    assert mesh.name == a.data.name + ".001"
    mesh.materials.append(bpy.data.materials.new("Blue"))
    mesh.polygons[0].material_index = 1
    select_only(b)
    assert bpy.ops.bsd.detail_set(level=level) == {"CANCELLED"}
    assert b.data == mesh and b.data.polygons[0].material_index == 1
    assert len(a.data.materials) == 1


def test_operator_reports_and_takes_the_selection_only(bpy, addon, registered_library, blend, capfd):
    a, b = place(blend, NAME), place(blend, NAME)
    select_only(a, place_linked(blend, NAME))
    capfd.readouterr()
    assert bpy.ops.bsd.detail_set(level="SIMPLE") == {"FINISHED"}
    out = capfd.readouterr().out
    assert "Set 1 to simple." in out and "Skipped 1: linked, cannot be changed." in out
    assert a["bsd_detail"] == "simple" and b["bsd_detail"] == "standard"


def test_operator_needs_gear_in_the_selection(bpy, addon, blend):
    assert not bpy.ops.bsd.detail_set.poll()
    obj = place(blend, NAME)
    empty = bpy.data.objects.new("Empty", None); bpy.context.scene.collection.objects.link(empty)
    select_only(empty)
    assert not bpy.ops.bsd.detail_set.poll()
    select_only(empty, obj)
    assert bpy.ops.bsd.detail_set.poll()


def test_operator_options_and_levels(bpy, addon):
    assert BSD_OT_detail_set.bl_options == {"REGISTER", "UNDO"}
    assert BSD_OT_refresh.bl_options == {"REGISTER", "UNDO"}
    level = bpy.ops.bsd.detail_set.get_rna_type().properties["level"]
    assert [item.identifier for item in level.enum_items] == ["STANDARD", "SIMPLE"]
    scope = bpy.ops.bsd.refresh.get_rna_type().properties["scope"]
    assert [item.identifier for item in scope.enum_items] == ["SELECTED", "ALL"] and scope.default == "SELECTED"


def test_switch_skips_a_piece_whose_material_cannot_be_kept(bpy, addon, registered_library, blend):
    obj = place_appended(blend, NAME); set_detail([obj], "simple")
    materials = [bpy.data.materials.new("Red"), bpy.data.materials.new("Blue")]
    obj.data.materials.append(None)
    for slot, material in zip(obj.material_slots, materials):
        slot.link = "OBJECT"
        slot.material = material
    # The standard mesh left in the file is now a packed one, with one slot.
    packed = place(blend, NAME)
    bpy.ops.outliner.orphans_purge(do_recursive=True)
    mesh = obj.data
    assert set_detail([obj, packed], "standard") == [("INFO", "Set 1 to standard."), KEPT]
    assert obj.data == mesh and obj["bsd_detail"] == "simple"
    assert [slot.material for slot in obj.material_slots] == materials
    assert list(packed.data.materials) == [None]


def test_a_packed_mesh_takes_a_piece_with_one_material(bpy, addon, registered_library, blend):
    obj = place_appended(blend, NAME); set_detail([obj], "simple")
    red = bpy.data.materials.new("Red"); obj.active_material = red
    packed = place(blend, NAME)
    bpy.ops.outliner.orphans_purge(do_recursive=True)
    assert set_detail([obj], "standard") == [("INFO", "Set 1 to standard.")]
    assert obj.data == packed.data and obj.active_material == red and packed.active_material is None


def test_a_piece_whose_mesh_stays_keeps_its_materials_where_they_are(bpy, addon, registered_library, blend):
    obj = place_appended(blend, NAME); red = bpy.data.materials.new("Red")
    obj.material_slots[0].link = "DATA"; obj.data.materials[0] = red
    set_detail([obj], "standard")
    assert obj.material_slots[0].link == "DATA" and obj.active_material == red
