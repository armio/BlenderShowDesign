"""Connect: move each selected piece onto the nearest open connection point of another.

Every position and direction here is in world space.
"""

import math
from collections.abc import Iterable

import bpy
from mathutils import Matrix, Vector

from .core.compat import describe, ends_fit, matches, read_connections, shared_turns, unit
from .core.props import is_gear
from .core.summary import is_scaled
from .library import changeable

# A point with another piece's point this close, in metres, is taken.
_TAKEN_M = 0.001
# An axis shorter than this has been scaled away.
_NO_AXIS = 1e-6
# A point that ends up this close to its goal, in metres and in each axis's angle, has landed.
_LANDED_M = 0.001
_LANDED_RAD = math.radians(0.5)
# Positions of a joint this close in how well they keep the world's vertical are equal in that: float noise.
# It is also how close the traces of their turning matrices are to turn a piece equally far.
_TIE = 1e-5
# An end whose direction is within this of the vertical stands upright: 20 degrees from the vertical.
_UPRIGHT_RAD = math.radians(20)


def connect_objects(
    moving: Iterable[bpy.types.Object], others: Iterable[bpy.types.Object], allow_mismatch: bool
) -> list[tuple[str, str]]:
    """Move each piece of `moving` onto an open point of `others`, and return the reports.

    The other gear of the scene is no target, but takes the ends that it is on.
    """
    return _connect(moving, others, allow_mismatch)[0]


def _connect(moving, others, allow_mismatch: bool) -> tuple[list[tuple[str, str]], int]:
    """The reports of `connect_objects`, and how many pieces were moved."""
    bpy.context.view_layer.update()
    moving = dict.fromkeys(moving)
    others = [obj for obj in dict.fromkeys(others) if obj not in moving]
    # A hidden piece is still there, so every piece of the scene can take an end.
    in_scene = dict.fromkeys((*moving, *others, *bpy.context.scene.objects))
    points = {obj: found for obj in in_scene if is_gear(obj) and (found := read_connections(obj))}
    # What is parented to a moving piece moves along with it, so it is no target for any piece.
    targets = [obj for obj in others if obj in points and not any(p in moving for p in _parents(obj))]
    where = _Points(points, targets)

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
            report, has_moved = _connect_one(obj, points[obj], where, allow_mismatch)
            if has_moved:
                where.follow(obj)
            moved += has_moved
            results[obj] = [report]
            if is_scaled(obj):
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


def _connect_one(obj, own_points: list, where, allow_mismatch: bool) -> tuple[tuple[str, str], bool]:
    """Move `obj` if there is a point for it; return its report and whether it moved."""
    own = [(frame, point) for point in own_points if (frame := _frame(obj.matrix_world, point))]
    if not own:
        return ("WARNING", f"Could not connect {obj.name}: its scale leaves its connection points no direction."), False
    open_points = where.open_targets(obj)

    candidates = [each for each in open_points if allow_mismatch or matches(obj, each[0])]
    nearest = _nearest(own, candidates)
    if nearest is None:
        refused = _nearest(own, open_points)
        if refused is None:
            if _nearest(own, open_points, require_fit=False) is not None:
                return ("WARNING", "A fork can only join a tongue."), False
            return ("WARNING", "No open end found."), False
        return ("WARNING", f"No matching open end. The nearest open end is {describe(refused[1])}. "
                           "Turn on Allow mismatch to snap to it anyway."), False

    (start, point), target, goal, target_point = nearest
    positions = shared_turns(point, target_point)
    _, movement = _least_turn(start, goal, positions)
    was = _own_transform(obj)
    if _move(obj, movement):
        # Under an unevenly scaled parent, turning with the scale kept can carry the point off: bring it back.
        _move(obj, Matrix.Translation(goal.translation - obj.matrix_world @ Vector(point["pos"])))
    # A constraint can move the target too. Check the joint where its end is now.
    current = where.current_frame(target, target_point)
    landed = False
    if current is not None:
        wanted, _ = _least_turn(start, current, positions)
        landed = _landed(obj, point, wanted)
    if not landed:
        for name, value in was:
            setattr(obj, name, value)
        bpy.context.view_layer.update()
        return ("WARNING", f"Could not connect {obj.name} to {target.name}: it did not reach the point. "
                           "Check its constraints and its parent's scale."), False
    if matches(obj, target):
        return ("INFO", f"Connected {obj.name} to {target.name}."), True
    return ("WARNING", f"Snapped {describe(obj)} to {describe(target)}. "
                       "These do not match and are not shown as compatible."), True


def _least_turn(start: Matrix, goal: Matrix, positions: int) -> tuple[Matrix, Matrix]:
    """The position of the joint the piece is to take, as (goal frame, movement).

    `goal` is turned about its direction to each of the `positions`; in the first the two ups are the same.
    If the end's direction before the move, or that of the target end, stands upright, no side of the
    piece is up: the position that turns it least is taken, and of equal ones that which keeps the
    world's vertical best. Otherwise the one that keeps the vertical best is taken, and of equal ones
    that which turns the piece least. Of positions equal in both, the first is taken.
    """
    found = []
    for step in range(positions):
        turned = goal @ Matrix.Rotation(step * math.tau / positions, 4, "X")
        # The opposite direction: half a turn about up.
        found.append((turned, turned @ Matrix.Rotation(math.pi, 4, "Z") @ start.inverted()))

    def vertical(each):
        """How far the world's up still points up after the movement."""
        return each[1][2][2]

    def little(each):
        """The trace of the movement: the smaller the angle a rotation turns through, the larger it is."""
        return sum(each[1][axis][axis] for axis in range(3))

    # The X axis of a frame is its direction.
    upright = any(abs(frame[2][0]) > math.cos(_UPRIGHT_RAD) for frame in (start, goal))
    for measure in (little, vertical) if upright else (vertical, little):
        most = max(map(measure, found))
        found = [each for each in found if measure(each) >= most - _TIE]
    return found[0]


def _own_transform(obj) -> list[tuple[str, tuple]]:
    """The location, rotation and scale of `obj` itself, the rotation in the mode it uses."""
    rotation = {"QUATERNION": "rotation_quaternion", "AXIS_ANGLE": "rotation_axis_angle"}.get(
        obj.rotation_mode, "rotation_euler")
    return [(name, tuple(getattr(obj, name))) for name in ("location", rotation, "scale")]


def _landed(obj, point: dict, goal: Matrix) -> bool:
    """Whether `point` of `obj` is on the point framed by `goal`, facing it, with the up of `goal`."""
    frame = _frame(obj.matrix_world, point)
    if frame is None or math.dist(frame.translation, goal.translation) > _LANDED_M:
        return False
    axes, wanted = frame.to_3x3(), goal.to_3x3()
    return (-axes.col[0]).angle(wanted.col[0]) <= _LANDED_RAD and axes.col[2].angle(wanted.col[2]) <= _LANDED_RAD


class _Points:
    """Where the connection points are, worked out once and again only for what a move takes along.

    The positions are kept in a grid of cells as wide as the taken distance, so that whether a point
    is taken is found in the cells around it and not by walking the scene.
    """

    def __init__(self, points: dict, targets: list):
        self._depsgraph = bpy.context.evaluated_depsgraph_get()
        self._points = points
        self._frames = dict.fromkeys(targets)
        self._cells: dict[tuple, list] = {}
        self._held: dict = {}
        self._under: dict = {}
        # A constraint can make a piece follow another that is not its parent.
        self._constrained = [obj for obj in points if any(each.constraints for each in (obj, *_parents(obj)))]
        for obj in points:
            for parent in _parents(obj):
                self._under.setdefault(parent, []).append(obj)
            self._place(obj)

    def follow(self, obj) -> None:
        """Take note that `obj` has been moved."""
        for each in dict.fromkeys((obj, *self._under.get(obj, ()), *self._constrained)):
            self._place(each)

    def current_frame(self, target, point: dict) -> Matrix | None:
        """The target point's frame after a move, before the move is kept or undone."""
        return _frame(_world(target, self._depsgraph), point)

    def open_targets(self, moving) -> list[tuple]:
        """The open points `moving` could go to, as (target, frame, point), in the order of the targets."""
        return [
            (target, frame, point)
            for target, frames in self._frames.items()
            for frame, point in frames
            if self._is_open(frame.translation, (moving, target))
        ]

    def _place(self, obj) -> None:
        """Put the points of `obj` where they now are, in place of where they were."""
        for cell in self._held.pop(obj, ()):
            self._cells[cell] = [entry for entry in self._cells[cell] if entry[0] != obj]
        matrix = _world(obj, self._depsgraph)
        held = self._held[obj] = []
        for point in self._points[obj]:
            position = matrix @ Vector(point["pos"])
            # A number too large for a matrix is infinitely far from everything, and has no cell.
            if all(map(math.isfinite, position)):
                cell = _cell(position)
                self._cells.setdefault(cell, []).append((obj, position))
                held.append(cell)
        if obj in self._frames:
            self._frames[obj] = [(frame, point) for point in self._points[obj] if (frame := _frame(matrix, point))]

    def _is_open(self, position: Vector, own: tuple) -> bool:
        """Whether no piece but the two of `own` has a point at `position`."""
        if not all(map(math.isfinite, position)):
            return True
        x, y, z = _cell(position)
        return not any(
            math.dist(position, there) <= _TAKEN_M and other not in own
            for dx in (-1, 0, 1) for dy in (-1, 0, 1) for dz in (-1, 0, 1)
            for other, there in self._cells.get((x + dx, y + dy, z + dz), ())
        )


def _world(obj, depsgraph) -> Matrix:
    """Where `obj` is. Blender does not work out `matrix_world` for what is switched off in the view.

    For such an object it is made of its own transform and its parents'; constraints are not followed.
    """
    if obj.evaluated_get(depsgraph).is_evaluated:
        return obj.matrix_world
    local = obj.matrix_basis
    return local if obj.parent is None else _world(obj.parent, depsgraph) @ obj.matrix_parent_inverse @ local


def _cell(position: Vector) -> tuple[int, int, int]:
    return tuple(math.floor(number / _TAKEN_M) for number in position)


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


def _nearest(own: list[tuple], targets: list, *, require_fit: bool = True) -> tuple | None:
    """The nearest pair, as ((own frame, its point), target, its frame, its point); of equal pairs, the first."""
    best, distance = None, math.inf
    for start, point in own:
        for target, goal, target_point in targets:
            # Allow mismatch relaxes the maker and system, never the shape of the ends.
            if require_fit and not ends_fit(point, target_point):
                continue
            apart = math.dist(start.translation, goal.translation)
            # Never true of a distance that is infinite or not a number.
            if apart < distance:
                best, distance = ((start, point), target, goal, target_point), apart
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


def finish(operator: bpy.types.Operator, reports: list[tuple[str, str]], changed: int) -> set[str]:
    """Report each result and return what an operator that changed `changed` pieces returns."""
    for level, message in reports:
        operator.report({level}, message)
    return {"FINISHED"} if changed else {"CANCELLED"}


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
        return finish(self, *_connect(context.selected_objects, others, self.allow_mismatch))


def register() -> None:
    bpy.utils.register_class(BSD_OT_connect)
    # On the window manager, which is not saved with the scene: a file never opens with it on.
    bpy.types.WindowManager.bsd_allow_mismatch = bpy.props.BoolProperty(name="Allow mismatch", default=False)


def unregister() -> None:
    del bpy.types.WindowManager.bsd_allow_mismatch
    bpy.utils.unregister_class(BSD_OT_connect)
