"""Connect: the pieces it moves, where it puts them and what it says."""

import json
from math import atan2, cos, degrees, radians, sin
from pathlib import Path
from time import perf_counter

import pytest
from helpers import NAME, NAME_B, NAME_BLOCK, NAME_OTHER, place, place_linked, select_only, world_conn
from mathutils import Matrix, Vector

from bsd_gear.ops_connect import BSD_OT_connect, connect_objects


def joined(a, a_end, b, b_end):
    (pa, da, ua), (pb, db, ub) = world_conn(a, a_end), world_conn(b, b_end)
    return pb == pytest.approx(pa, abs=1e-5) and db == pytest.approx(tuple(-x for x in da), abs=1e-5) and ub == pytest.approx(ua, abs=1e-5)


def test_snaps_to_nearest_open_end(bpy, addon, blend):
    a = place(blend, NAME); b = place(blend, NAME); b.location = (3.4, 0.5, 0.2)
    assert connect_objects([b], [a], False) == [("INFO", f"Connected {b.name} to {a.name}.")]
    assert joined(a, "end_b", b, "end_a") and tuple(b.location) == pytest.approx((3, 0, 0), abs=1e-5)


def test_operator_moves_the_selection(bpy, addon, blend):
    a = place(blend, NAME); b = place(blend, NAME); b.location = (3.4, 0.5, 0.2); select_only(b)
    assert bpy.ops.bsd.connect() == {"FINISHED"} and joined(a, "end_b", b, "end_a")
    assert "UNDO" in BSD_OT_connect.bl_options
    assert BSD_OT_connect.bl_options == {"REGISTER", "UNDO"}


def test_target_may_be_rotated_and_parented(bpy, addon, blend):        # Review Focus 1
    rig = bpy.data.objects.new("Rig", None); bpy.context.scene.collection.objects.link(rig)
    rig.location = (5, 2, 1); rig.rotation_euler = (0, radians(20), radians(30))          # XYZ order
    a = place(blend, NAME); a.parent = rig
    b = place(blend, NAME); b.location = (7.8, 3.6, 0.1)
    for _ in range(2):                                                  # the move leaves float noise in the scale: no warning for it
        assert connect_objects([b], [a], False) == [("INFO", f"Connected {b.name} to {a.name}.")]
    assert joined(a, "end_b", b, "end_a") and world_conn(a, "end_b")[0] == pytest.approx((7.441, 3.410, -0.026), abs=0.001)


def test_moving_object_may_be_parented(bpy, addon, blend):             # Review Focus 1
    rig = bpy.data.objects.new("Rig", None); bpy.context.scene.collection.objects.link(rig)
    rig.location = (3, 1, 0); rig.rotation_euler = (0, 0, radians(45))
    a = place(blend, NAME); b = place(blend, NAME); b.parent = rig; b.location = (0.5, 0, 0)
    for _ in range(2):
        assert connect_objects([b], [a], False) == [("INFO", f"Connected {b.name} to {a.name}.")]
    assert joined(a, "end_b", b, "end_a") and world_conn(b, "end_b")[0] == pytest.approx((6, 0, 0), abs=1e-5)


def test_taken_end_is_not_open(bpy, addon, blend):
    a = place(blend, NAME); b = place(blend, NAME); b.location = (3, 0, 0)       # b.end_a already sits on a.end_b
    c = place(blend, NAME); c.location = (3.1, 0.2, 0)                           # nearest to that taken joint
    assert connect_objects([c], [a, b], False) == [("INFO", f"Connected {c.name} to {b.name}.")]
    assert joined(b, "end_b", c, "end_b") and world_conn(c, "end_a")[0] == pytest.approx((9, 0, 0), abs=1e-5)


def test_end_taken_earlier_in_the_same_call_is_not_open(bpy, addon, blend):
    a = place(blend, NAME); b = place(blend, NAME); b.location = (3.2, 0.1, 0)
    c = place(blend, NAME); c.location = (3.3, -0.2, 0)
    assert connect_objects([b, c], [a], False) == [("INFO", f"Connected {b.name} to {a.name}."), ("INFO", f"Connected {c.name} to {a.name}.")]
    assert joined(a, "end_b", b, "end_a") and joined(a, "end_a", c, "end_a")


# Seconds. Ten times what the call takes, and well below the 4 to 5 s it took when every point was
# compared with every other.
LARGE_SCENE_S = 1.5

REFUSED = "No matching open end. The nearest open end is test / test-plate-300. Turn on Allow mismatch to snap to it anyway."


def test_other_system_is_refused_by_default(bpy, addon, blend):
    a = place(blend, NAME); p = place(blend, NAME_B); p.location = (3.2, 0, 0)
    bpy.context.view_layer.update(); before = p.matrix_world.copy()
    assert connect_objects([p], [a], False) == [("WARNING", REFUSED)] and p.matrix_world == before


def test_other_brand_same_system_is_refused_by_default(bpy, addon, blend, built_library):
    a = place(blend, NAME); o = place(built_library / "truss/other.blend", NAME_OTHER); o.location = (3.2, 0, 0)
    bpy.context.view_layer.update(); before = o.matrix_world.copy()
    assert connect_objects([o], [a], False) == [("WARNING", REFUSED)] and o.matrix_world == before


def test_allow_mismatch_snaps_and_warns(bpy, addon, blend):
    a = place(blend, NAME); p = place(blend, NAME_B); p.location = (3.2, 0, 0)
    assert connect_objects([p], [a], True) == [("WARNING", "Snapped test / test-pin-300 to test / test-plate-300. These do not match and are not shown as compatible.")]
    assert joined(a, "end_b", p, "end_a")


def test_skips_linked_but_moves_the_rest(bpy, addon, blend):           # Review Focus 4
    linked = place_linked(blend, NAME)                                  # stays at the origin
    a = place(blend, NAME); a.location = (0, 5, 0); b = place(blend, NAME); b.location = (3.4, 5.5, 0.2)
    assert connect_objects([linked, b], [a], False) == [("INFO", f"Connected {b.name} to {a.name}."), ("WARNING", "Skipped 1: linked, cannot be changed.")]


@pytest.mark.parametrize("damage", ["[{broken", '[{"name": "end_a"}]'])
def test_skips_damaged_connection_data(bpy, addon, blend, damage):     # Review Focus 4
    a = place(blend, NAME); b = place(blend, NAME); b.location = (3.4, 0.5, 0.2); b["bsd_connections"] = damage
    assert connect_objects([b], [a], False) == [("WARNING", "Skipped 1: connection data unreadable.")]
    b2 = place(blend, NAME); b2.location = (3.4, 0.5, 0.2); a["bsd_connections"] = damage      # a damaged target is no target
    assert connect_objects([b2], [a], False) == [("WARNING", "No open end found.")]


def linked_to_scene(bpy, name, data=None):
    obj = bpy.data.objects.new(name, data)
    bpy.context.scene.collection.objects.link(obj)
    return obj


def test_ignores_other_objects_and_warns_on_scale(bpy, addon, blend):  # Review Focus 1
    camera = linked_to_scene(bpy, "Camera", bpy.data.cameras.new("Camera"))
    light = linked_to_scene(bpy, "Light", bpy.data.lights.new("Light", "POINT"))
    empty = linked_to_scene(bpy, "Empty")
    a = place(blend, NAME); b = place(blend, NAME); b.location = (3.4, 0.5, 0.2); b.scale = (2, 2, 2)
    reports = connect_objects([camera, empty, b], [a, light], False)
    assert reports == [("INFO", f"Connected {b.name} to {a.name}."), ("WARNING", f"{b.name} is scaled, so its size no longer matches its record.")]
    assert tuple(b.scale) == pytest.approx((2, 2, 2)) and joined(a, "end_b", b, "end_a")


def test_no_open_end(bpy, addon, blend):
    assert connect_objects([place(blend, NAME)], [], False) == [("WARNING", "No open end found.")]


def test_no_report_claims_safety():
    for path in Path("addon/bsd_gear").rglob("*.py"):
        src = path.read_text(encoding="utf-8").lower()
        # The one use of such a word: the record's status is compared with it, and nothing of this is shown.
        if path.name == "inspector.py":
            src = src.replace('row.value != "approved"', "", 1)
        assert not any(word in src for word in ("safe", "approved", "certified")), path


def connected(obj, target):
    return ("INFO", f"Connected {obj.name} to {target.name}.")


def scaled(obj):
    return ("WARNING", f"{obj.name} is scaled, so its size no longer matches its record.")


def pose(bpy, obj):
    bpy.context.view_layer.update()
    return obj.matrix_world.copy()


def test_nothing_to_do(bpy, addon, blend):
    assert connect_objects([], [], False) == []
    assert connect_objects([], [place(blend, NAME)], True) == []
    assert connect_objects([linked_to_scene(bpy, "Empty")], [], False) == []


def test_takes_any_iterable(bpy, addon, blend):
    a = place(blend, NAME); b = place(blend, NAME); b.location = (3.4, 0.5, 0.2)
    assert connect_objects(iter([b]), iter([a]), False) == [connected(b, a)]


def test_an_object_in_both_is_moving_only(bpy, addon, blend):
    a = place(blend, NAME); b = place(blend, NAME); b.location = (3.4, 0.5, 0.2)
    assert connect_objects([b, b], [b, a, a], False) == [connected(b, a)]
    assert connect_objects([b], [b], False) == [("WARNING", "No open end found.")]


def test_an_end_within_a_millimetre_is_taken(bpy, addon, blend):
    a = place(blend, NAME)
    beside = place(blend, NAME); beside.location = (3, 0.0009, 0)
    c = place(blend, NAME); c.location = (3.1, -0.2, 0)                 # nearer to a's end than to the one beside it
    assert connect_objects([c], [a, beside], False) == [connected(c, beside)]
    assert joined(beside, "end_b", c, "end_b")
    beside.location = (3, 0.002, 0); c.location = (3.1, -0.2, 0); c.rotation_euler = (0, 0, 0)
    assert connect_objects([c], [a, beside], False) == [connected(c, a)]
    assert joined(a, "end_b", c, "end_a")


def test_an_object_still_to_be_moved_closes_an_end(bpy, addon, blend):
    a = place(blend, NAME)
    b = place(blend, NAME); b.location = (3.2, 0.5, 0)
    on_a = place(blend, NAME); on_a.location = (3, 0, 0)               # moved after b
    reports = connect_objects([b, on_a], [a], False)
    assert reports[0] == connected(b, a)
    assert world_conn(b, "end_a")[0] == pytest.approx((0, 0, 0), abs=1e-5)


def test_a_matching_end_wins_over_a_nearer_one_that_does_not_match(bpy, addon, blend):
    pin = place(blend, NAME_B); pin.location = (10, 0, 0)
    plate = place(blend, NAME); plate.location = (0, 8, 0)
    b = place(blend, NAME); b.location = (12.1, 0, 0)
    assert connect_objects([b], [pin, plate], False) == [connected(b, plate)]
    b.location = (12.1, 0, 0); b.rotation_euler = (0, 0, 0)
    assert connect_objects([b], [plate, pin], True)[0][1].startswith("Snapped test / test-plate-300 to test / test-pin-300.")
    assert world_conn(b, "end_a")[0] == pytest.approx((12, 0, 0), abs=1e-5)


def test_allow_mismatch_says_nothing_of_it_when_the_ends_match(bpy, addon, blend):
    a = place(blend, NAME); b = place(blend, NAME); b.location = (3.4, 0.5, 0.2)
    assert connect_objects([b], [a], True) == [connected(b, a)]


def test_the_refusal_names_the_nearest_open_end(bpy, addon, blend):
    far = place(blend, NAME); far.location = (0, 50, 0)
    near = place(blend, NAME_B)
    other = place(blend, NAME); other.location = (2.1, 0, 0)
    other["bsd_connection_system"] = "test-none"
    near["bsd_connection_system"] = "test-near"
    far["bsd_connection_system"] = "test-far"
    assert connect_objects([other], [far, near], False) == [
        ("WARNING", "No matching open end. The nearest open end is test / test-near. Turn on Allow mismatch to snap to it anyway.")
    ]


@pytest.mark.parametrize("order", [1, -1])
def test_of_equally_near_ends_the_first_wins(bpy, addon, blend, order):
    targets = [place(blend, NAME), place(blend, NAME)]
    targets[0].location = (0, 1, 0); targets[1].location = (0, -1, 0)
    b = place(blend, NAME)
    ordered = targets[::order]
    assert connect_objects([b], ordered, False) == [connected(b, ordered[0])]
    # The first stored point of the moving object is the one that moves.
    assert joined(ordered[0], "end_a", b, "end_a")


@pytest.mark.parametrize("which", ["moving", "target"])
def test_a_zero_scale_on_one_side_axis(bpy, addon, blend, which):
    a = place(blend, NAME); b = place(blend, NAME); b.location = (3.4, 0.5, 0.2)
    (b if which == "moving" else a).scale = (1, 0, 1)
    expected = [connected(b, a)] + ([scaled(b)] if which == "moving" else [])
    assert connect_objects([b], [a], False) == expected
    assert joined(a, "end_b", b, "end_a")
    assert tuple((b if which == "moving" else a).scale) == (1, 0, 1)


def test_a_zero_scale_keeps_the_rotation_that_the_move_needs(bpy, addon, blend):
    a = place(blend, NAME); a.rotation_euler = (0, 0, radians(90))
    b = place(blend, NAME); b.location = (0.4, 3.5, 0.2); b.scale = (1, 0, 1)
    assert connect_objects([b], [a], False) == [connected(b, a), scaled(b)]
    assert joined(a, "end_b", b, "end_a") and tuple(b.scale) == (1, 0, 1)


def test_a_zero_scale_along_the_ends_leaves_the_object(bpy, addon, blend):
    a = place(blend, NAME); b = place(blend, NAME); b.location = (3.4, 0.5, 0.2); b.scale = (0, 1, 1)
    before = pose(bpy, b)
    assert connect_objects([b], [a], False) == [no_direction(b), scaled(b)]
    assert pose(bpy, b) == before


def test_a_target_without_a_direction_is_no_target(bpy, addon, blend):
    a = place(blend, NAME); a.scale = (0, 0, 0)
    b = place(blend, NAME); b.location = (3.4, 0.5, 0.2)
    assert connect_objects([b], [a], False) == [("WARNING", "No open end found.")]


@pytest.mark.parametrize("scale", [(0, 1, 1), (1, 0, 1), (1, 1, 0), (0, 0, 0)])
def test_a_parent_with_a_zero_scale_leaves_the_object(bpy, addon, blend, scale):
    rig = linked_to_scene(bpy, "Rig"); rig.scale = scale; rig.rotation_euler = (0, 0, radians(30))
    a = place(blend, NAME)
    b = place(blend, NAME); b.parent = rig; b.location = (3.4, 0.5, 0.2); b.rotation_euler = (0.3, 0.2, 0.1)
    before = pose(bpy, b)
    # Flat on all three axes, no point keeps a direction; flat on one, they do, but no move can be made.
    result = no_direction(b) if scale == (0, 0, 0) else missed(b, a)
    assert connect_objects([b], [a], False) == [result, scaled(b)]
    assert pose(bpy, b) == before and tuple(b.scale) == (1, 1, 1)


def test_the_scale_of_a_parent_counts_and_is_followed(bpy, addon, blend):
    rig = linked_to_scene(bpy, "Rig"); rig.scale = (2, 2, 2); rig.rotation_euler = (0, 0, radians(30))
    a = place(blend, NAME); b = place(blend, NAME); b.parent = rig; b.location = (2, 0.5, 0.2)
    assert connect_objects([b], [a], False) == [connected(b, a), scaled(b)]
    assert joined(a, "end_b", b, "end_a") and tuple(b.scale) == (1, 1, 1)


def test_the_point_lands_under_an_unevenly_scaled_parent(bpy, addon, blend):
    rig = linked_to_scene(bpy, "Rig"); rig.scale = (1, 2, 1)
    a = place(blend, NAME)
    b = place(blend, NAME); b.parent = rig; b.location = (-0.2, -2.95, 0); b.rotation_euler = (0, 0, radians(90))
    assert connect_objects([b], [a], False) == [connected(b, a), scaled(b)]
    assert world_conn(b, "end_b")[0] == pytest.approx((0, 0, 0), abs=1e-5) and tuple(b.scale) == (1, 1, 1)


def test_a_mirrored_object_keeps_its_scale(bpy, addon, blend):
    a = place(blend, NAME); b = place(blend, NAME); b.location = (6.4, 0.5, 0.2); b.scale = (-1, 1, 1)
    assert connect_objects([b], [a], False) == [connected(b, a), scaled(b)]
    # Mirrored, its end_b is the one towards the target.
    assert tuple(b.scale) == (-1, 1, 1) and joined(a, "end_b", b, "end_b")


@pytest.mark.parametrize("factor, warned", [(1.00005, False), (1.001, True), (0.999, True)])
def test_the_scale_tolerance(bpy, addon, blend, factor, warned):
    b = place(blend, NAME); b.scale = (1, factor, 1)
    assert connect_objects([b], [], False) == [("WARNING", "No open end found.")] + [scaled(b)] * warned


def test_numbers_too_large_for_a_matrix_are_no_target(bpy, addon, blend):
    a = place(blend, NAME); b = place(blend, NAME); b.location = (3.4, 0.5, 0.2)
    a["bsd_connections"] = '[{"name": "end_b", "pos": [1e300, 0, 0], "dir": [1, 0, 0], "up": [0, 0, 1]}]'
    assert connect_objects([b], [a], False) == [("WARNING", "No open end found.")]


def test_long_and_leaning_axes_are_used_as_directions(bpy, addon, blend):
    a = place(blend, NAME); b = place(blend, NAME); b.location = (3.4, 0.5, 0.2)
    b["bsd_connections"] = '[{"name": "end_a", "pos": [0, 0, 0], "dir": [-1e300, 0, 0], "up": [-1, 0, 1]}]'
    assert connect_objects([b], [a], False) == [connected(b, a)]
    assert tuple(b.location) == pytest.approx((3, 0, 0), abs=1e-5)
    assert tuple(b.rotation_euler) == pytest.approx((0, 0, 0), abs=1e-5)


def test_up_is_matched_at_the_nearest_quarter_turn(bpy, addon, blend):
    a = place(blend, NAME)
    b = place(blend, NAME); b.location = (3.4, 0.5, 0.2); b.rotation_euler = (radians(70), radians(10), radians(-40))
    assert connect_objects([b], [a], False) == [connected(b, a)]
    (at, out, _), (pos, direction, up) = world_conn(a, "end_b"), world_conn(b, "end_a")
    assert pos == pytest.approx(at, abs=1e-5) and direction == pytest.approx(tuple(-x for x in out), abs=1e-5)
    # A quarter turn about the joint from a's up (0, 0, 1): 44 degrees from how b lay, against 83 for a's up.
    assert up == pytest.approx((0, -1, 0), abs=1e-5)


def test_only_gear_is_a_target(bpy, addon, blend):
    a = place(blend, NAME); del a["bsd_id"]
    b = place(blend, NAME); b.location = (3.4, 0.5, 0.2)
    assert connect_objects([b], [a], False) == [("WARNING", "No open end found.")]


def test_reports_are_in_order(bpy, addon, blend):
    a = place(blend, NAME)
    linked = place_linked(blend, NAME); linked.location = (0, 20, 0)
    damaged = place(blend, NAME); damaged["bsd_connections"] = "[]"; damaged.scale = (2, 2, 2)
    b = place(blend, NAME); b.location = (3.4, 0.5, 0.2); b.scale = (2, 2, 2)
    c = place(blend, NAME); c.location = (-3.4, 0.5, 0.2)
    assert connect_objects([damaged, linked, b, c], [a], False) == [
        connected(b, a), scaled(b), connected(c, a),
        ("WARNING", "Skipped 1: linked, cannot be changed."),
        ("WARNING", "Skipped 1: connection data unreadable."),
    ]


def test_a_library_override_is_skipped(bpy, addon, blend):
    select_only(place_linked(blend, NAME))
    assert bpy.ops.object.make_override_library() == {"FINISHED"}
    (override,) = [o for o in bpy.context.scene.objects if o.override_library]
    a = place(blend, NAME); a.location = (0, 5, 0)
    assert connect_objects([override], [a], False) == [("WARNING", "Skipped 1: linked, cannot be changed.")]
    assert tuple(override.location) == (0, 0, 0)


def test_operator_cancels_when_nothing_moved(bpy, addon, blend):
    a = place(blend, NAME); select_only(a)
    assert bpy.ops.bsd.connect() == {"CANCELLED"}


def test_operator_takes_allow_mismatch(bpy, addon, blend):
    a = place(blend, NAME); p = place(blend, NAME_B); p.location = (3.2, 0, 0); select_only(p)
    bpy.context.window_manager.bsd_allow_mismatch = True                # the toggle is the panel's alone
    assert bpy.ops.bsd.connect() == {"CANCELLED"}
    assert bpy.ops.bsd.connect(allow_mismatch=True) == {"FINISHED"} and joined(a, "end_b", p, "end_a")


def test_operator_does_not_snap_to_what_is_hidden(bpy, addon, blend):
    a = place(blend, NAME); b = place(blend, NAME); b.location = (3.4, 0.5, 0.2); select_only(b)
    a.hide_set(True)
    assert bpy.ops.bsd.connect() == {"CANCELLED"} and tuple(b.location) == pytest.approx((3.4, 0.5, 0.2))


def test_operator_needs_gear_in_the_selection(bpy, addon, blend):
    assert not bpy.ops.bsd.connect.poll()
    a = place(blend, NAME)
    empty = linked_to_scene(bpy, "Empty")
    select_only(empty)
    assert not bpy.ops.bsd.connect.poll()
    select_only(empty, a)
    assert bpy.ops.bsd.connect.poll()


def test_operator_reports_each_result(bpy, addon, blend, capfd):
    a = place(blend, NAME); b = place(blend, NAME); b.location = (3.4, 0.5, 0.2); b.scale = (2, 2, 2); select_only(b)
    assert bpy.ops.bsd.connect() == {"FINISHED"}
    out = capfd.readouterr().out
    assert f"Info: Connected {b.name} to {a.name}." in out
    assert f"Warning: {b.name} is scaled, so its size no longer matches its record." in out


def child_of(bpy, parent, child, location):
    """Parent `child` to `parent`, leaving `child` at `location` in the world."""
    child.parent = parent
    bpy.context.view_layer.update()
    child.matrix_world = Matrix.Translation(location)
    bpy.context.view_layer.update()


@pytest.mark.parametrize("between", [False, True])
def test_what_moves_along_is_no_target(bpy, addon, blend, between):    # Review Focus 1
    b = place(blend, NAME); c = place(blend, NAME)
    parent = b
    if between:
        parent = linked_to_scene(bpy, "Rig"); parent.parent = b
    child_of(bpy, parent, c, (4, 0.5, 0))
    before = pose(bpy, b)
    assert connect_objects([b], [c], False) == [("WARNING", "No open end found.")]
    assert pose(bpy, b) == before
    free = place(blend, NAME); free.location = (-9, 0, 0)
    assert connect_objects([b], [c, free], False) == [connected(b, free)]
    assert joined(free, "end_b", b, "end_a")


def test_what_moves_along_still_closes_an_end(bpy, addon, blend):
    a = place(blend, NAME)
    b = place(blend, NAME); b.location = (3.2, 2, 0)
    c = place(blend, NAME); child_of(bpy, b, c, (3, 0, 0))             # c.end_a sits on a.end_b
    assert connect_objects([b], [a, c], False) == [connected(b, a)]
    assert joined(a, "end_a", b, "end_a")


@pytest.mark.parametrize("between", [False, True])
def test_a_parent_moves_before_its_child(bpy, addon, blend, between):  # Review Focus 1
    a = place(blend, NAME)
    child = place(blend, NAME); par = place(blend, NAME); par.location = (-3.5, 0.4, 0)
    parent = par
    if between:
        parent = linked_to_scene(bpy, "Rig"); parent.parent = par
    child_of(bpy, parent, child, (3.2, 0.1, 0))
    child.scale = (1, 1, 2)
    assert connect_objects([child, par], [a], False) == [connected(child, a), scaled(child), connected(par, a)]
    assert joined(a, "end_b", child, "end_a") and joined(a, "end_a", par, "end_b")


def missed(obj, target):
    return ("WARNING", f"Could not connect {obj.name} to {target.name}: it did not reach the point. "
                       "Check its constraints and its parent's scale.")


def no_direction(obj):
    return ("WARNING", f"Could not connect {obj.name}: its scale leaves its connection points no direction.")


def own_transform(obj):
    return (tuple(obj.location), tuple(obj.rotation_euler), tuple(obj.rotation_quaternion),
            tuple(obj.rotation_axis_angle), tuple(obj.scale))


def limit_location(bpy, obj):
    """Hold `obj` where it is."""
    limit = obj.constraints.new("LIMIT_LOCATION")
    for axis, value in zip("xyz", obj.location):
        for end in ("min", "max"):
            setattr(limit, f"use_{end}_{axis}", True)
            setattr(limit, f"{end}_{axis}", value)


def copy_location(bpy, obj):
    holder = linked_to_scene(bpy, "Holder"); holder.location = obj.location
    obj.constraints.new("COPY_LOCATION").target = holder


@pytest.mark.parametrize("mode", ["XYZ", "ZXY", "QUATERNION", "AXIS_ANGLE"])
@pytest.mark.parametrize("hold", [limit_location, copy_location])
def test_a_constraint_that_holds_the_object(bpy, addon, blend, hold, mode):
    a = place(blend, NAME)
    b = place(blend, NAME); b.location = (3.4, 0.5, 0.2); b.rotation_mode = mode
    hold(bpy, b)
    before, was = pose(bpy, b), own_transform(b)
    assert connect_objects([b], [a], False) == [missed(b, a)]
    assert own_transform(b) == was and pose(bpy, b) == before
    select_only(b)
    assert bpy.ops.bsd.connect() == {"CANCELLED"} and own_transform(b) == was


def test_an_object_held_back_keeps_its_scale_warning_and_the_rest_move(bpy, addon, blend):
    a = place(blend, NAME)
    b = place(blend, NAME); b.location = (3.4, 0.5, 0.2); b.scale = (1, 1, 2); limit_location(bpy, b)
    c = place(blend, NAME); c.location = (-3.4, 0.5, 0.2); select_only(b, c)
    assert connect_objects([b, c], [a], False) == [missed(b, a), scaled(b), connected(c, a)]


def test_a_mismatched_snap_that_does_not_land(bpy, addon, blend):
    a = place(blend, NAME); p = place(blend, NAME_B); p.location = (3.2, 0, 0); limit_location(bpy, p)
    assert connect_objects([p], [a], True) == [missed(p, a)]


def test_a_direction_that_is_off_is_not_connected(bpy, addon, blend):
    rig = linked_to_scene(bpy, "Rig"); rig.scale = (1, 2, 1)
    a = place(blend, NAME); a.rotation_euler = (0, 0, radians(30))
    b = place(blend, NAME); b.parent = rig; b.location = (3.4, 0.5, 0.2); b.rotation_euler = (0, 0, radians(30))
    before, was = pose(bpy, b), own_transform(b)
    assert connect_objects([b], [a], False) == [missed(b, a), scaled(b)]
    assert own_transform(b) == was and pose(bpy, b) == before


def test_an_up_that_is_off_is_not_connected(bpy, addon, blend):
    rig = linked_to_scene(bpy, "Rig"); rig.scale = (1, 2, 1)
    a = place(blend, NAME); a.rotation_euler = (radians(30), 0, 0)         # rolled: the ends stay along X
    b = place(blend, NAME); b.parent = rig; b.location = (3.4, 0.25, 0.2)
    assert connect_objects([b], [a], False) == [missed(b, a), scaled(b)]


def test_a_child_of_constraint_that_lands(bpy, addon, blend):
    holder = linked_to_scene(bpy, "Holder"); holder.location = (2, 1, 0); holder.rotation_euler = (0, 0, 1)
    a = place(blend, NAME); b = place(blend, NAME); b.location = (3.4, 0.5, 0.2)
    child = b.constraints.new("CHILD_OF"); child.target = holder
    child.inverse_matrix = pose(bpy, holder).inverted()                  # as Set Inverse leaves it
    assert connect_objects([b], [a], False) == [connected(b, a)]
    assert joined(a, "end_b", b, "end_a")


@pytest.mark.parametrize("origin,offset", [(0, (3.4, 0.5, 0.2)), (50000, (3.004, 0, 0))])
def test_a_target_that_moves_away_during_the_snap(bpy, addon, blend, origin, offset):
    # Far from the origin Blender can consider two matrices equal even with a gap over 1 mm.
    a = place(blend, NAME); a.location.x = origin
    b = place(blend, NAME); b.location = a.location + Vector(offset)
    child = a.constraints.new("CHILD_OF"); child.target = b
    child.use_rotation_x = child.use_rotation_y = child.use_rotation_z = False
    child.inverse_matrix = pose(bpy, b).inverted()
    before = pose(bpy, a), pose(bpy, b)
    assert connect_objects([b], [a], False) == [missed(b, a)]
    assert (pose(bpy, a), pose(bpy, b)) == before
    select_only(b)
    assert bpy.ops.bsd.connect() == {"CANCELLED"}
    assert (pose(bpy, a), pose(bpy, b)) == before


def test_a_target_that_rolls_away_during_the_snap(bpy, addon, blend):
    a = place(blend, NAME); b = place(blend, NAME); b.location = (3.4, 0.5, 0.2)
    b.rotation_euler.x = radians(15)
    # The points meet, but the target rolls from -15 to +15 as the piece rolls from +15 to -15.
    follow = a.constraints.new("COPY_ROTATION"); follow.target = b; follow.invert_x = True
    before = pose(bpy, a), pose(bpy, b)
    assert connect_objects([b], [a], False) == [missed(b, a)]
    assert (pose(bpy, a), pose(bpy, b)) == before


@pytest.mark.parametrize("turns", [2, 4])
def test_a_target_that_rolls_a_quarter_turn_during_the_snap(bpy, addon, blend, turns):
    a = place(blend, NAME); b = place(blend, NAME); b.location = (3.4, 0.5, 0.2)
    with_turns(b, turns)
    # Roll the target 90 degrees as the piece moves from y = 0.5 to y = 0.
    roll = a.constraints.new("TRANSFORM"); roll.target = b
    roll.map_to = "ROTATION"; roll.map_to_x_from = "Y"
    roll.from_max_y = 0.5; roll.to_min_x_rot = radians(90)
    before = pose(bpy, a), pose(bpy, b)
    if turns == 4:
        assert connect_objects([b], [a], False) == [connected(b, a)]
        (at, out, up), (pos, direction, own_up) = world_conn(a, "end_b"), world_conn(b, "end_a")
        assert pos == pytest.approx(at, abs=1e-5) and direction == pytest.approx(tuple(-x for x in out), abs=1e-5)
        assert up == pytest.approx((0, -1, 0), abs=1e-5) and own_up == pytest.approx((0, 0, 1), abs=1e-5)
    else:
        assert connect_objects([b], [a], False) == [missed(b, a)]
        assert (pose(bpy, a), pose(bpy, b)) == before


def test_a_target_that_another_selected_piece_carries(bpy, addon, blend):   # Review Focus 1
    a = place(blend, NAME)
    free = place(blend, NAME); free.location = (-9, 20, 0)
    m1 = place(blend, NAME); m1.location = (1, 20, 0)
    m2 = place(blend, NAME); m2.location = (3.4, 0.5, 0.2)
    d = place(blend, NAME); child_of(bpy, m2, d, (-2.4, 20, 0))            # its end_b is 0.4 from m1
    assert connect_objects([m1, m2], [a, d, free], False) == [connected(m1, free), connected(m2, a)]
    assert joined(free, "end_b", m1, "end_a") and joined(a, "end_b", m2, "end_a")


@pytest.mark.parametrize("offset", [(-0.0009, 0, 0), (0, -0.0009, 0), (0, 0, -0.0009), (-0.0005, -0.0005, -0.0005)])
def test_a_taken_end_is_found_on_any_side(bpy, addon, blend, offset):
    a = place(blend, NAME)
    beside = place(blend, NAME); beside.location = (3 + offset[0], offset[1], offset[2])
    c = place(blend, NAME); c.location = (3.1, -0.2, 0)
    assert connect_objects([c], [a, beside], False) == [connected(c, beside)]


def test_an_end_that_a_piece_has_left_is_open_again(bpy, addon, blend):
    t = place(blend, NAME)
    u = place(blend, NAME_B); u.location = (20, 0, 0)
    m = place(blend, NAME_B); m.location = (3, 0, 0)                        # sits on t, which it does not match
    n = place(blend, NAME); n.location = (3.1, 0.2, 0)
    assert connect_objects([m, n], [t, u], False) == [connected(m, u), connected(n, t)]
    assert joined(t, "end_b", n, "end_a")


def test_what_is_carried_along_closes_the_end_it_arrives_at(bpy, addon, blend):
    a = place(blend, NAME)
    far = place(blend, NAME); far.location = (-3, 1, 0)                     # its end_b is at (0, 1, 0)
    m = place(blend, NAME); m.location = (3.2, 5, 0)
    carried = place(blend, NAME); child_of(bpy, m, carried, (0.2, 6, 0))    # arrives at (0, 1, 0) with m
    n = place(blend, NAME); n.location = (0.1, 1.2, 0)
    reports = connect_objects([m, n], [a, carried, far], False)
    assert reports[0] == connected(m, a)
    assert world_conn(carried, "end_a")[0] == pytest.approx((0, 1, 0), abs=1e-5)
    assert world_conn(n, "end_a")[0] != pytest.approx((0, 1, 0), abs=0.01)


def test_connecting_in_a_large_scene_is_quick(bpy, addon, blend):
    first = place(blend, NAME)
    pieces = [first] + [first.copy() for _ in range(299)]
    for i, piece in enumerate(pieces):
        if i:
            bpy.context.scene.collection.objects.link(piece)
        piece.location = (10 * (i % 20), 3 * (i // 20), 0)
    moving, others = pieces[:20], pieces[20:]
    for piece, target in zip(moving, others):
        x, y, z = target.location
        piece.location = (x + 3.4, y + 0.3, z)
    started = perf_counter()
    reports = connect_objects(moving, others, False)
    taken = perf_counter() - started
    assert reports == [connected(piece, target) for piece, target in zip(moving, others)]
    assert taken < LARGE_SCENE_S


def test_a_target_that_follows_through_a_constraint_is_found_where_it_went(bpy, addon, blend):
    a = place(blend, NAME)
    m = place(blend, NAME); m.location = (3.2, 5, 0)
    holder = linked_to_scene(bpy, "Holder")
    follower = place(blend, NAME); follower.location = (20, 0, 0)
    follow = follower.constraints.new("CHILD_OF"); follow.target = m
    follow.inverse_matrix = pose(bpy, m).inverted()                      # goes 5 down when m does
    n = place(blend, NAME); n.location = (23.1, -4.8, 0)
    assert connect_objects([m, n], [a, follower, holder], False) == [connected(m, a), connected(n, follower)]
    assert joined(follower, "end_b", n, "end_a")


def _by_eye(bpy, obj):
    obj.hide_set(True)


def _by_monitor(bpy, obj):
    obj.hide_viewport = True


def _by_exclusion(bpy, obj):
    aside = bpy.data.collections.new("Aside")
    bpy.context.scene.collection.children.link(aside)
    bpy.context.scene.collection.objects.unlink(obj)
    aside.objects.link(obj)
    bpy.context.view_layer.layer_collection.children["Aside"].exclude = True


@pytest.mark.parametrize("parented", [False, True], ids=["free", "parented"])
@pytest.mark.parametrize("hide", [_by_eye, _by_monitor, _by_exclusion])
def test_a_hidden_piece_takes_an_end(bpy, addon, blend, hide, parented):
    a = place(blend, NAME)
    b = place(blend, NAME)
    c = place(blend, NAME); c.location = (3.1, 0.2, 0)
    hide(bpy, b)
    bpy.context.view_layer.update()
    # Put on the end only now: Blender no longer works out the world matrix of what is switched off.
    if parented:
        rig = linked_to_scene(bpy, "Rig"); rig.location = (3, 0, 0); b.parent = rig
    else:
        b.location = (3, 0, 0)
    select_only(c)
    assert bpy.ops.bsd.connect() == {"FINISHED"}
    assert joined(a, "end_a", c, "end_a") and world_conn(c, "end_b")[0] == pytest.approx((-3, 0, 0), abs=1e-5)


def test_a_hidden_piece_is_no_target_and_is_not_moved(bpy, addon, blend):
    a = place(blend, NAME); b = place(blend, NAME); b.location = (10, 0, 0)
    c = place(blend, NAME); c.location = (13.2, 0.1, 0)
    select_only(b, c); b.hide_set(True)
    assert bpy.ops.bsd.connect() == {"FINISHED"}
    assert joined(a, "end_b", c, "end_a") and tuple(b.location) == (10, 0, 0)


def test_the_scenes_gear_takes_ends_in_a_call_from_a_script(bpy, addon, blend):
    a = place(blend, NAME); b = place(blend, NAME); b.location = (3, 0, 0)
    c = place(blend, NAME); c.location = (3.1, 0.2, 0)
    assert connect_objects([c], [a], False) == [("INFO", f"Connected {c.name} to {a.name}.")]
    assert joined(a, "end_a", c, "end_a")


DOWN, UP_Z = (0, 0, -1), (0, 0, 1)


def standing_block(blend):
    """The 3 way block on a leg: its +y way points down, its -x and +x ways stay level, its up lies sideways."""
    block = place(blend, NAME_BLOCK)
    block.rotation_euler = (radians(-90), 0, 0)
    assert world_conn(block, "+y")[1] == pytest.approx(DOWN, abs=1e-6)
    return block


def test_a_beam_keeps_its_up_beside_a_standing_block(bpy, addon, blend):
    block = standing_block(blend)
    beam = place(blend, NAME); beam.location = (0.5, 0.2, 0.1)
    assert connect_objects([beam], [block], False) == [connected(beam, block)]
    (at, out, _), (pos, direction, up) = world_conn(block, "+x"), world_conn(beam, "end_a")
    assert pos == pytest.approx(at, abs=1e-5) and direction == pytest.approx(tuple(-x for x in out), abs=1e-5)
    assert up == pytest.approx(UP_Z, abs=1e-5)


def test_a_standing_block_keeps_its_way_down_on_a_beam(bpy, addon, blend):
    beam = place(blend, NAME)
    block = standing_block(blend); block.location = (3.5, 0.2, 0.1)
    assert connect_objects([block], [beam], False) == [connected(block, beam)]
    (at, out, _), (pos, direction, _) = world_conn(beam, "end_b"), world_conn(block, "-x")
    assert pos == pytest.approx(at, abs=1e-5) and direction == pytest.approx(tuple(-x for x in out), abs=1e-5)
    assert world_conn(block, "+y")[1] == pytest.approx(DOWN, abs=1e-5)


def with_turns(obj, turns):
    """Give every point of `obj` `turns`, or take the key away for None."""
    points = json.loads(obj["bsd_connections"])
    for point in points:
        del point["turns"]
        if turns is not None:
            point["turns"] = turns
    obj["bsd_connections"] = json.dumps(points)


def rolled_end(bpy, blend, roll, moving=4, target=4):
    """The roll, in degrees, that a beam rolled by `roll` has once it is connected to a level one."""
    a = place(blend, NAME); b = place(blend, NAME); b.location = (3.4, 0.5, 0.2); b.rotation_euler = (radians(roll), 0, 0)
    with_turns(a, target); with_turns(b, moving)
    assert connect_objects([b], [a], False) == [connected(b, a)]
    (at, out, up), (pos, direction, own_up) = world_conn(a, "end_b"), world_conn(b, "end_a")
    assert pos == pytest.approx(at, abs=1e-5) and direction == pytest.approx(tuple(-x for x in out), abs=1e-5)
    return degrees(atan2(Vector(up).cross(Vector(own_up)).dot(Vector(out)), Vector(up).dot(Vector(own_up))))


@pytest.mark.parametrize("roll, ends", [(80, 90), (30, 0), (-80, -90), (100, 90), (170, 180)])
def test_a_rolled_beam_takes_the_nearest_quarter_turn(bpy, addon, blend, roll, ends):
    # The difference, taken the short way round: half a turn may read as 180 or -180.
    assert (rolled_end(bpy, blend, roll) - ends + 180) % 360 - 180 == pytest.approx(0, abs=0.01)


@pytest.mark.parametrize("roll, ends", [(45, 0), (-45, 0), (135, 90), (-135, -180)])
def test_of_two_positions_as_near_the_first_is_taken(bpy, addon, blend, roll, ends):
    # Counted from the matching up: 0, 90, 180 and 270 degrees, so -135 is between 180 and 270.
    assert abs(rolled_end(bpy, blend, roll)) == pytest.approx(abs(ends), abs=0.01)


@pytest.mark.parametrize("moving, target, roll, ends", [
    (4, 2, 80, 0), (2, 4, 100, 180), (2, 2, 100, 180),          # half turns
    (4, 3, 100, 0), (None, 4, 80, 0), (4, None, 80, 0), (None, None, 170, 0), (0, 4, 80, 0),     # one way only
])
def test_the_positions_of_a_joint_are_those_both_points_share(bpy, addon, blend, moving, target, roll, ends):
    assert abs(rolled_end(bpy, blend, roll, moving, target)) == pytest.approx(ends, abs=0.01)


def test_an_end_that_has_to_turn_round_is_turned_about_the_vertical(bpy, addon, blend):
    # Every position is then half a turn away: the one that keeps the vertical is taken, not the target's up.
    a = place(blend, NAME); a.rotation_euler = (radians(90), 0, 0)
    b = place(blend, NAME); b.location = (0.2, 0.1, 0)          # its ends lie the same way round as those of a
    assert connect_objects([b], [a], False) == [connected(b, a)]
    (at, out, _), (pos, direction, up) = world_conn(a, "end_a"), world_conn(b, "end_a")
    assert pos == pytest.approx(at, abs=1e-5) and direction == pytest.approx(tuple(-x for x in out), abs=1e-5)
    assert up == pytest.approx(UP_Z, abs=1e-5)


def test_a_beam_that_turns_end_for_end_on_a_standing_block_stays_level(bpy, addon, blend):
    block = standing_block(blend); block.location = (2.6, 0.2, 0.1)
    beam = place(blend, NAME)                       # its far end is the nearest, and lies the way of the +x way
    assert connect_objects([beam], [block], False) == [connected(beam, block)]
    (at, out, _), (pos, direction, up) = world_conn(block, "+x"), world_conn(beam, "end_b")
    assert pos == pytest.approx(at, abs=1e-5) and direction == pytest.approx(tuple(-x for x in out), abs=1e-5)
    assert up == pytest.approx(UP_Z, abs=1e-5)


def test_a_standing_block_that_turns_end_for_end_keeps_its_way_down(bpy, addon, blend):
    beam = place(blend, NAME)
    block = standing_block(blend); block.location = (0.3, 0.2, 0.1)     # its -x way lies the way of the beam's end_a
    assert connect_objects([block], [beam], False) == [connected(block, beam)]
    (at, out, _), (pos, direction, _) = world_conn(beam, "end_a"), world_conn(block, "-x")
    assert pos == pytest.approx(at, abs=1e-5) and direction == pytest.approx(tuple(-x for x in out), abs=1e-5)
    assert world_conn(block, "+y")[1] == pytest.approx(DOWN, abs=1e-5)


def test_an_upright_piece_that_turns_end_for_end_takes_the_first_position(bpy, addon, blend):
    # No position keeps the vertical better than another, so the up of the target is taken.
    a = place(blend, NAME); a.rotation_euler = (0, radians(-90), 0)
    b = place(blend, NAME); b.rotation_euler = (0, radians(-90), radians(90)); b.location = (0.2, 0.1, 0)
    assert world_conn(b, "end_a")[1] == pytest.approx(DOWN, abs=1e-6)
    assert connect_objects([b], [a], False) == [connected(b, a)]
    assert joined(a, "end_a", b, "end_a")


def turned_round_onto(moving, end, target, target_end):
    """Connect `moving` and check that its `end` is on the point, facing it; return the end's up."""
    assert connect_objects([moving], [target], False) == [connected(moving, target)]
    (at, out, _), (pos, direction, up) = world_conn(target, target_end), world_conn(moving, end)
    assert pos == pytest.approx(at, abs=1e-5) and direction == pytest.approx(tuple(-x for x in out), abs=1e-5)
    return up


@pytest.mark.parametrize("pitch", [2, -2, 10])
def test_a_pitched_beam_that_turns_round_stays_the_right_way_up(bpy, addon, blend, pitch):
    a = place(blend, NAME)
    b = place(blend, NAME); b.location = (0.2, 0.1, 0); b.rotation_euler = (0, radians(pitch), 0)
    assert turned_round_onto(b, "end_a", a, "end_a")[2] > 0.9


def test_a_pitched_standing_block_that_turns_round_keeps_its_way_down(bpy, addon, blend):
    beam = place(blend, NAME)
    block = standing_block(blend); block.location = (0.3, 0.2, 0.1)
    block.rotation_euler = (radians(-90), radians(2), 0)            # pitched about the level axis across the beam
    turned_round_onto(block, "-x", beam, "end_a")
    assert world_conn(block, "+y")[1][2] < -0.9


@pytest.mark.parametrize("rake", [45, -45])
def test_a_level_beam_that_turns_round_onto_a_raked_end_stays_the_right_way_up(bpy, addon, blend, rake):
    a = place(blend, NAME); a.rotation_euler = (0, radians(rake), 0)
    b = place(blend, NAME); b.location = (0.2, 0.1, 0)
    assert turned_round_onto(b, "end_a", a, "end_a")[2] > 0


@pytest.mark.parametrize("yaw, ends", [(80, 90), (-80, -90), (30, 0)])
def test_on_an_upright_end_the_position_that_turns_least_is_taken(bpy, addon, blend, yaw, ends):
    # Every position keeps the vertical: the roll of the beam about it says which turns it least.
    a = place(blend, NAME); a.rotation_euler = (0, radians(-90), 0)
    b = place(blend, NAME); b.rotation_euler = (0, radians(-90), radians(yaw)); b.location = (0.2, 0.1, 3.3)
    assert connect_objects([b], [a], False) == [connected(b, a)]
    assert joined(a, "end_b", b, "end_a") is (ends == 0)
    up = Vector(world_conn(b, "end_a")[2])
    assert degrees(Vector(world_conn(a, "end_b")[2]).angle(up)) == pytest.approx(abs(ends), abs=0.01)
    assert up.y == pytest.approx(-ends / 90, abs=1e-5)


def lean(obj, angle, axis="Y", stand=True):
    """Stand `obj` up, its far end on top (or leave it level), and then lean it `angle` degrees about the world `axis`."""
    base = Matrix.Rotation(radians(-90 if stand else 0), 4, "Y")
    obj.rotation_euler = (Matrix.Rotation(radians(angle), 4, axis) @ base).to_euler()


def orientation(bpy, obj):
    bpy.context.view_layer.update()
    return obj.matrix_world.to_quaternion()


def angle_between(first, second):
    """The angle, in degrees, of the rotation from the orientation `first` to `second`."""
    angle = degrees(first.rotation_difference(second).angle)
    return min(angle, 360 - angle)


@pytest.mark.parametrize("target, piece, axis, most", [
    (-0.5, 0.5, "Y", 5), (-2, 2, "Y", 10), (-10, 10, "Y", 25), (5, 1, "X", 10),
    (-19, 19, "Y", 40),                             # just inside the 20 degrees of a standing end
])
def test_a_standing_piece_is_not_spun_about_its_length_on_a_leaning_way(bpy, addon, blend, target, piece, axis, most):
    a = place(blend, NAME); lean(a, target)
    b = place(blend, NAME); lean(b, piece, axis); b.location = (0.2, 0.1, 3.3)
    before = orientation(bpy, b)
    turned_round_onto(b, "end_a", a, "end_b")
    assert angle_between(before, orientation(bpy, b)) < most


@pytest.mark.parametrize("angle, axis", [(10, "X"), (-10, "X"), (10, "Y"), (-10, "Y")])
def test_a_level_beam_stood_up_on_a_leaning_way_takes_the_position_it_takes_on_a_plumb_one(bpy, addon, blend, angle, axis):
    a = place(blend, NAME); lean(a, 0)
    b = place(blend, NAME); b.location = (0.2, 0.1, 3.3)
    turned_round_onto(b, "end_a", a, "end_b")
    plumb = orientation(bpy, b)
    lean(a, angle, axis); b.location = (0.2, 0.1, 3.3); b.rotation_euler = (0, 0, 0)
    turned_round_onto(b, "end_a", a, "end_b")
    assert angle_between(plumb, orientation(bpy, b)) < 15


@pytest.mark.parametrize("angle, axis", [(1, "X"), (-1, "X"), (1, "Y"), (-1, "Y")])
def test_a_leaning_piece_laid_onto_a_level_end_takes_the_position_it_takes_when_plumb(bpy, addon, blend, angle, axis):
    # Only the piece's own end stands upright here: the end it goes to is level.
    a = place(blend, NAME)
    b = place(blend, NAME)

    def laid(by):
        lean(b, by, axis); b.location = (3.2, 0.1, 0.1)
        turned_round_onto(b, "end_a", a, "end_b")
        return orientation(bpy, b)

    assert angle_between(laid(0), laid(angle)) < 5


def rafter_copy(blend, pitch, off, swing):
    """Connect a rafter rising towards +x at `pitch` + `off` to the free way at an apex, and return its up.

    The way lies `swing` degrees round the vertical from the rafter's own side and comes up to the apex at `pitch`.
    """
    way = Matrix.Rotation(radians(swing - 180), 4, "Z") @ Vector((cos(radians(pitch)), 0, -sin(radians(pitch))))
    a = place(blend, NAME); a.rotation_euler = (0, radians(pitch), radians(swing - 180)); a.location = -3 * way
    own = radians(pitch + off)
    b = place(blend, NAME); b.rotation_euler = (0, -own, 0)
    b.location = (0.2 - 3 * cos(own), 0.1, -3 * sin(own))      # its upper end a little off the apex
    return turned_round_onto(b, "end_b", a, "end_b")


@pytest.mark.parametrize("pitch, off", [(45, 0), (45, 1), (45, -1), (30, 0), (60, 0), (69, 0)])
def test_a_rafter_copied_to_the_other_side_of_a_roof_stays_the_right_way_up(bpy, addon, blend, pitch, off):
    up = rafter_copy(blend, pitch, off, 180)
    assert up == pytest.approx((sin(radians(pitch)), 0, cos(radians(pitch))), abs=1e-5)


@pytest.mark.parametrize("pitch", [45, 60])
def test_a_rafter_copied_to_the_next_side_of_a_pyramid_roof_stays_the_right_way_up(bpy, addon, blend, pitch):
    assert rafter_copy(blend, pitch, 0, 90)[2] == pytest.approx(cos(radians(pitch)), abs=1e-5)


def connected_by_operator(bpy, blend, moving_roll, target_roll):
    """Connect a level straight rolled by `moving_roll` degrees to a level end rolled by `target_roll`.

    The angles are about the world's X, which both pieces lie along. Returns the up of the end that joined.
    """
    a = place(blend, NAME); a.rotation_euler = (radians(target_roll), 0, 0)
    b = place(blend, NAME); b.location = (3.4, 0.5, 0.2); b.rotation_euler = (radians(moving_roll), 0, 0)
    select_only(b)
    assert bpy.ops.bsd.connect() == {"FINISHED"}
    (at, out, _), (pos, direction, up) = world_conn(a, "end_b"), world_conn(b, "end_a")
    assert pos == pytest.approx(at, abs=1e-5) and direction == pytest.approx(tuple(-x for x in out), abs=1e-5)
    return up


def test_an_upright_piece_takes_the_most_upright_position_on_a_rolled_end(bpy, addon, blend):
    up = connected_by_operator(bpy, blend, 0, 30)
    assert degrees(Vector(up).angle(Vector(UP_Z))) == pytest.approx(30, abs=0.01)


def test_a_piece_laid_on_its_side_stays_on_its_side(bpy, addon, blend):
    assert connected_by_operator(bpy, blend, 90, 0)[2] == pytest.approx(0, abs=1e-5)


def test_known_limit_a_piece_rolled_the_other_way_ends_a_quarter_turn_out(bpy, addon, blend):
    """A limit of following the placement, not an aim: the guide tells the user to turn such a piece first.

    A position 30 degrees from the vertical is free, but the one 60 degrees from it tips the piece less.
    """
    up = connected_by_operator(bpy, blend, 30, -30)
    assert degrees(Vector(up).angle(Vector(UP_Z))) == pytest.approx(60, abs=0.01)


@pytest.fixture(scope="module")
def tall_blend(mutate, tmp_path_factory):
    """A library in which the section of `test.box` is 300 by 400: its joints have two positions, not four."""
    from bsd_library.blender.build import build_library

    edits = (('height = { mm = 300.0, published = "300 mm"', 'height = { mm = 400.0, published = "400 mm"'),
             # The record of the 3 m straight was approved, so a change to it is a new, unapproved revision.
             ("rev = 1", "rev = 2"), ('status = "approved"', 'status = "checked"'))
    catalog = mutate(tmp_path_factory.mktemp("catalog-tall"), *(("truss/test/box.toml", *edit) for edit in edits))
    out = tmp_path_factory.mktemp("library-tall")
    build_library(catalog, out, release=False, library_version="0.1.0")
    return out / "truss/test.blend"


@pytest.mark.parametrize("roll, ends", [(80, 0), (100, 180)])
def test_a_section_with_two_positions_sits_the_way_up_of_its_end_or_the_other(bpy, addon, tall_blend, roll, ends):
    up = connected_by_operator(bpy, tall_blend, roll, 0)
    assert degrees(Vector(up).angle(Vector(UP_Z))) == pytest.approx(ends, abs=0.01)


def fork_piece(blend, only=None):
    """An invented straight with unlike ends and two possible rolls."""
    obj = place(blend, NAME)
    points = json.loads(obj["bsd_connections"])
    for point, name in zip(points, ("fork", "tongue"), strict=True):
        point.update(name=name, turns=2)
    obj["bsd_connections"] = json.dumps([p for p in points if only is None or p["name"] == only])
    return obj


@pytest.mark.parametrize("offset,own,target,roll,up", [
    (0.1, "fork", "tongue", 80, 1), (-0.1, "tongue", "fork", 100, -1),
])
def test_nearer_like_ends_are_skipped_for_a_fork_and_tongue(bpy, addon, blend, offset, own, target, roll, up):
    fixed, moving = fork_piece(blend), fork_piece(blend)
    moving.location.x = offset
    moving.rotation_euler.x = radians(roll)
    assert connect_objects([moving], [fixed], False) == [connected(moving, fixed)]
    position, out, _ = world_conn(fixed, target)
    at, direction, vertical = world_conn(moving, own)
    assert at == pytest.approx(position, abs=1e-5)
    assert direction == pytest.approx(tuple(-x for x in out), abs=1e-5)
    assert vertical == pytest.approx((0, 0, up), abs=1e-5)


@pytest.mark.parametrize("name", ["fork", "tongue"])
@pytest.mark.parametrize("allow_mismatch", [False, True])
def test_like_ends_cannot_connect_or_take_an_open_end(bpy, addon, blend, name, allow_mismatch):
    fixed, wrong = fork_piece(blend, name), fork_piece(blend, name)
    wrong.location.x = 0.1
    before = pose(bpy, wrong)
    assert connect_objects([wrong], [fixed], allow_mismatch) == [("WARNING", "A fork can only join a tongue.")]
    assert wrong.matrix_world == before
    other = "fork" if name == "tongue" else "tongue"
    right, extra = fork_piece(blend, other), fork_piece(blend, other)
    right.location.x = 5
    extra.location.x = 6
    assert connect_objects([right, extra], [fixed], False) == [
        connected(right, fixed), ("WARNING", "No open end found.")]
    assert joined(fixed, name, right, other)


def test_fork_still_checks_the_system_of_the_complementary_end(bpy, addon, blend):
    fixed, moving = fork_piece(blend), fork_piece(blend, "fork")
    moving.location.x = 0.1
    moving["bsd_connection_system"] = "test-other"
    assert connect_objects([moving], [fixed], False) == [("WARNING", REFUSED)]
    warning, message = connect_objects([moving], [fixed], True)[0]
    assert warning == "WARNING" and message.startswith("Snapped ")
    assert joined(fixed, "tongue", moving, "fork")
