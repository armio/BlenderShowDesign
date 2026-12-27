"""What each way of placing a library object leaves in a scene."""

import json

import pytest
from helpers import NAME, NAME_B, NAME_OTHER, place, place_appended, place_linked, place_packed_raw, select_only


def test_pack_drag_gives_editable_objects_sharing_one_mesh(bpy, blend):
    objs = [place(blend, NAME) for _ in range(3)]
    assert len(bpy.data.objects) == 3 and all(o.is_editable and o.asset_data is None for o in objs)
    assert len(bpy.data.meshes) == 1 and objs[0].data.is_linked_packed
    assert all(o["bsd_id"] == "test.box.3000" and json.loads(o["bsd_connections"]) for o in objs)


def test_file_append_gives_one_object_and_one_mesh_each_time(bpy, blend):
    a = place_appended(blend, NAME)
    assert len(bpy.data.objects) == 1 and len(bpy.data.meshes) == 1
    b = place_appended(blend, NAME)
    assert len(bpy.data.objects) == 2 and b.data.name == a.data.name + ".001"


def test_size_and_position_in_blender(bpy, blend):
    obj = place(blend, NAME)
    assert tuple(obj.dimensions) == pytest.approx((3.0, 0.3, 0.3), abs=0.001) and tuple(obj.location) == (0, 0, 0)
    assert bpy.context.scene.unit_settings.system == "METRIC"


def test_data_survives_save_reopen_and_duplicate(bpy, blend, tmp_path):
    obj = place(blend, NAME)
    obj.location = (1, 2, 3)
    name = obj.name
    before = {key: obj[key] for key in ("bsd_id", "bsd_rev", "bsd_symbol")}
    saved = str(tmp_path / "scene.blend")
    bpy.ops.wm.save_as_mainfile(filepath=saved)
    bpy.ops.wm.open_mainfile(filepath=saved)
    obj = bpy.data.objects[name]
    for o in (obj, obj.copy()):
        assert {key: o[key] for key in before} == before
        assert tuple(o.location) == (1, 2, 3)


def test_linked_objects_keep_data_but_cannot_be_changed(bpy, blend):
    for o in (place_linked(blend, NAME), place_packed_raw(blend, NAME)):
        assert o["bsd_id"] == "test.box.3000" and not o.is_editable


def test_linked_and_packed_placements_differ(bpy, blend):
    linked = place_linked(blend, NAME)
    assert linked.library is not None and not linked.data.is_linked_packed
    assert place_packed_raw(blend, NAME).data.is_linked_packed


def test_simple_meshes_wait_in_the_library(bpy, blend):
    bpy.ops.wm.open_mainfile(filepath=str(blend))
    simple = [m for m in bpy.data.meshes if m.name.endswith(".simple")]
    assert len(simple) == 4 and all(m.use_fake_user for m in simple)
    assert not any(o.data in simple for o in bpy.data.objects)


def test_the_named_objects_are_in_the_library(bpy, built_library, blend):
    assert place(blend, NAME_B)["bsd_id"] == "test.boxb.2000"
    assert place(built_library / "truss/other.blend", NAME_OTHER)["bsd_id"] == "other.box.2000"


def test_select_only(bpy, blend):
    first, second, third = (place(blend, NAME) for _ in range(3))
    select_only(third)
    select_only(second, first)
    assert set(bpy.context.selected_objects) == {first, second}
    assert bpy.context.view_layer.objects.active == second
    select_only()
    assert not bpy.context.selected_objects


def test_registered_library(bpy, registered_library):
    # Blender may register a library of its own beside it.
    library = bpy.context.preferences.filepaths.asset_libraries["BSD Test"]
    assert library.name == "BSD Test" and library.path == str(registered_library)


def test_each_mesh_has_one_empty_slot_that_the_object_links(bpy, blend):
    bpy.ops.wm.open_mainfile(filepath=str(blend))
    assert len(bpy.data.meshes) == 8 and all(list(m.materials) == [None] for m in bpy.data.meshes)
    assert all([slot.link for slot in o.material_slots] == ["OBJECT"] for o in bpy.data.objects)


@pytest.mark.parametrize("helper", [place, place_appended])
def test_a_placed_piece_has_its_slot_linked_to_the_object(bpy, blend, helper):
    obj = helper(blend, NAME)
    assert [(slot.link, slot.material) for slot in obj.material_slots] == [("OBJECT", None)]
