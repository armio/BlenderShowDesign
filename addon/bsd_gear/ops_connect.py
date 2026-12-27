"""Connect: move each selected piece onto the nearest open connection point of another.

Every position and direction here is in world space.
"""

import math
from collections.abc import Iterable

import bpy
from mathutils import Matrix, Vector

from .core.compat import describe, matches, read_connections, unit
from .core.props import is_gear
from .library import changeable

# A point with another piece's point this close, in metres, is taken.
_TAKEN_M = 0.001
# A scale this close to 1 is float noise.
_SCALE_NOISE = 0.0001
# An axis shorter than this has been scaled away.
_NO_AXIS = 1e-6


def connect_objects(
    moving: Iterable[bpy.types.Object], others: Iterable[bpy.types.Object], allow_mismatch: bool
) -> list[tuple[str, str]]:
    """Move each piece of `moving` onto an open point of `others`, and return the reports."""
    return _connect(moving, others, allow_mismatch)[0]


def _connect(moving, others, allow_mismatch: bool) -> tuple[list[tuple[str, str]], int]:
    """The reports of `connect_objects`, and how many pieces were moved."""
    bpy.context.view_layer.update()
    moving = dict.fromkeys(moving)
    others = [obj for obj in dict.fromkeys(others) if obj not in moving]
    points = {obj: found for obj in (*moving, *others) if is_gear(obj) and (found := read_connections(obj))}

    results = {}
    moved = linked = unreadable = 0
    # A move takes the children along, so a parent is moved before them or it would drag them off again.
    for obj in _parents_first(moving):
        if not is_gear(obj):
            continue
        # A write to an object that cannot be changed raises nothing, but is lost or damages it.
        if not changeable(obj):
            linked += 1
        elif obj not in points:
            unreadable += 1
        else:
            report, has_moved = _connect_one(obj, others, points, allow_mismatch)
            moved += has_moved
            results[obj] = [report] if report else []
            if any(abs(scale - 1) > _SCALE_NOISE for scale in obj.matrix_world.to_scale()):
                results[obj].append(("WARNING", f"{obj.name} is scaled, so its size no longer matches its record."))
    reports = [report for obj in moving for report in results.get(obj, ())]
    if linked:
        reports.append(("WARNING", f"Skipped {linked}: linked, cannot be changed."))
    if unreadable:
        reports.append(("WARNING", f"Skipped {unreadable}: connection data unreadable."))
    return reports, moved


def _parents(obj):
    """The parent of `obj`, its parent, and so on."""
    while obj := obj.parent:
        yield obj


def _parents_first(moving: dict) -> dict:
    """The objects of `moving` in their order, except that each comes after those of them that are its parents."""
    return dict.fromkeys(
        each for obj in moving for each in (*reversed([p for p in _parents(obj) if p in moving]), obj)
    )


def _connect_one(obj, others, points, allow_mismatch: bool) -> tuple[tuple[str, str] | None, bool]:
    """Move `obj` if there is a point for it; return its report, if it has one, and whether it moved."""
    own = [(frame, point) for point in points[obj] if (frame := _frame(obj.matrix_world, point))]
    # With none of its own points left by its scale, the scale warning says all there is to say.
    if not own:
        return None, False
    open_points = [
        (target, frame)
        # What is parented to the moving object moves along with it, so the two could never meet.
        for target in others if target in points and obj not in _parents(target)
        for point in points[target]
        if (frame := _frame(target.matrix_world, point)) and _is_open(frame.translation, (obj, target), points)
    ]

    candidates = [(target, frame) for target, frame in open_points if allow_mismatch or matches(obj, target)]
    nearest = _nearest(own, candidates)
    if nearest is None:
        refused = _nearest(own, open_points)
        if refused is None:
            return ("WARNING", "No open end found."), False
        return ("WARNING", f"No matching open end. The nearest open end is {describe(refused[1])}. "
                           "Turn on Allow mismatch to snap to it anyway."), False

    (start, point), target, goal = nearest
    # The same up, and the opposite direction: half a turn about up.
    if not _move(obj, goal @ Matrix.Rotation(math.pi, 4, "Z") @ start.inverted()):
        return None, False
    # Under an unevenly scaled parent, turning with the scale kept can carry the point off: bring it back.
    _move(obj, Matrix.Translation(goal.translation - obj.matrix_world @ Vector(point["pos"])))
    if matches(obj, target):
        return ("INFO", f"Connected {obj.name} to {target.name}."), True
    return ("WARNING", f"Snapped {describe(obj)} to {describe(target)}. "
                       "These do not match and are not shown as compatible."), True


def _frame(matrix: Matrix, point: dict) -> Matrix | None:
    """The connection point `point` of an object at `matrix`, or None if the scale leaves it no direction.

    The frame is rigid: its X axis is the direction of the point and its Z axis the up.
    """
    axes = matrix.to_3x3()
    direction = axes @ Vector(unit(point["dir"]))
    if direction.length < _NO_AXIS:
        return None
    direction.normalize()
    up = axes @ Vector(unit(point["up"]))
    up -= up.dot(direction) * direction
    if up.length < _NO_AXIS:
        return None
    up.normalize()
    frame = Matrix((direction, up.cross(direction), up)).transposed().to_4x4()
    frame.translation = matrix @ Vector(point["pos"])
    return frame


def _is_open(position: Vector, own: tuple, points: dict) -> bool:
    """Whether no piece but the two of `own` has a point at `position`."""
    return not any(
        math.dist(position, other.matrix_world @ Vector(point["pos"])) <= _TAKEN_M
        for other, found in points.items() if other not in own
        for point in found
    )


def _nearest(own: list[tuple], targets: list) -> tuple | None:
    """The nearest pair, as ((own frame, its point), target, its frame); of equally near pairs, the first."""
    best, distance = None, math.inf
    for start, point in own:
        for target, goal in targets:
            apart = math.dist(start.translation, goal.translation)
            # Never true of a distance that is infinite or not a number.
            if apart < distance:
                best, distance = ((start, point), target, goal), apart
    return best


def _move(obj, movement: Matrix) -> bool:
    """Apply the rigid world-space `movement` to `obj`, keeping its scale; False if it cannot be moved."""
    scale = obj.scale.copy()
    # A matrix with a zero scale has lost the rotation, so the move is made at a scale of 1.
    obj.scale = (1, 1, 1)
    bpy.context.view_layer.update()
    # Now only the scale of a parent can flatten the matrix, and then no local transform gives the move.
    possible = abs(obj.matrix_world.to_3x3().normalized().determinant()) > _NO_AXIS
    if possible:
        obj.matrix_world = movement @ obj.matrix_world
    obj.scale = scale
    bpy.context.view_layer.update()
    return possible


class BSD_OT_connect(bpy.types.Operator):
    bl_idname = "bsd.connect"
    bl_label = "Connect"
    bl_description = "Move each selected piece onto the nearest open end of another"
    bl_options = {"REGISTER", "UNDO"}

    allow_mismatch: bpy.props.BoolProperty(name="Allow mismatch", default=False)

    @classmethod
    def poll(cls, context):
        return any(is_gear(obj) for obj in context.selected_objects)

    def execute(self, context):
        others = [obj for obj in context.visible_objects if not obj.select_get()]
        reports, moved = _connect(context.selected_objects, others, self.allow_mismatch)
        for level, message in reports:
            self.report({level}, message)
        return {"FINISHED"} if moved else {"CANCELLED"}


def register() -> None:
    bpy.utils.register_class(BSD_OT_connect)
    # On the window manager, which is not saved with the scene: a file never opens with it on.
    bpy.types.WindowManager.bsd_allow_mismatch = bpy.props.BoolProperty(name="Allow mismatch", default=False)


def unregister() -> None:
    del bpy.types.WindowManager.bsd_allow_mismatch
    bpy.utils.unregister_class(BSD_OT_connect)
