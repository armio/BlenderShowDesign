"""Box-truss corner and junction blocks. The origin is where the centre lines of the ways meet."""

import itertools
from collections.abc import Iterator

from ..model import Product, Series
from . import (CORNERS, TWO_BARS, Connection, Generated, bars_along, joint_turns, plate_bar, plate_mesh, rectangle,
               section_outside)
from .inset import fitted_tube, open_chord
from .mesh import MeshData, Vec3, box, clip_outline, corner_parts, corner_spans, merge, plate_bars, tube

CHORD_SIDES = 12
# Of a tube cut to fit an open one.
CROSS_SIDES = 24

_FACES = ("+x", "-x", "+y", "-y", "+z", "-z")

# How far the sides of a block may be off its size: a rounding step of the published figures.
EXTENT_TOLERANCE_MM = 0.1


def generate_junction(product: Product) -> Generated:
    size, extent = product.size, product.extent
    # Metres from the origin to each face of the block; a face not given is half the size away.
    reach = {
        face: (extent[face].value if face in extent else size[face[1]].value / 2) / 1000
        for face in _FACES
    }
    lo = tuple(-reach[f"-{axis}"] for axis in "xyz")
    hi = tuple(reach[f"+{axis}"] for axis in "xyz")

    estimated = ["frame_layout"]
    if any(face not in extent for face in _FACES):
        estimated.append("extent_default")

    connections = []
    turns = joint_turns(product.series)
    for way in product.ways:
        sign, axis = (1.0 if way[0] == "+" else -1.0), "xyz".index(way[1])
        pos, direction = [0.0, 0.0, 0.0], [0.0, 0.0, 0.0]
        pos[axis], direction[axis] = sign * reach[way], sign
        up = (1.0, 0.0, 0.0) if way[1] == "z" else (0.0, 0.0, 1.0)
        connections.append(Connection(way, tuple(pos), tuple(direction), up, turns))

    chord_od = product.series.chord_od.value / 1000
    width, height = section_outside(product.series)
    plates, plate_lines = [], []
    # The frame: a tube runs along its axis from one side of the run box to the other, and its centre line stands half
    # a chord inside the stand box on the other two axes. Across the tubes that run through, a tube ends on their
    # centre line instead, where the two boxes meet.
    run_lo, run_hi = stand_lo, stand_hi = lo, hi
    through = wall = None
    # How far short of the section a side may be and keep the through tubes on the section's line.
    step = 0.0
    if product.series.end_plate is not None:
        thickness = product.series.end_plate.value / 1000
        back_lo = tuple(c + thickness * (f"-{axis}" in product.ways) for axis, c in zip("xyz", lo))
        back_hi = tuple(c - thickness * (f"+{axis}" in product.ways) for axis, c in zip("xyz", hi))
        # Between four corner parts, the tubes that run through reach the faces of the block.
        through = product.through if product.series.end_plate_bars == CORNERS else None
        if through is not None and product.series.chord_wall is not None:
            wall = product.series.chord_wall.value / 1000
            # An open tube moved that little would leave slivers of its end lying on the plates beside it.
            step = EXTENT_TOLERANCE_MM / 1000
        stand_lo, stand_hi = _stand_box(product.ways, back_lo, back_hi, (width, height), through, step)
        run_lo = tuple(face if axis == through else back for axis, face, back in zip("xyz", lo, back_lo))
        run_hi = tuple(face if axis == through else back for axis, face, back in zip("xyz", hi, back_hi))
        # In the order of the faces, so that the order of `ways` does not show.
        for way in (face for face in _FACES if face in product.ways):
            axis = "xyz".index(way[1])
            span = (reach[way] - thickness, reach[way]) if way[0] == "+" else (-reach[way], thickness - reach[way])
            # A way's up is x on z and z else: the first or the second of the two directions across.
            up = 0 if way[1] == "z" else 1
            tube = None
            if wall is not None and through != way[1]:
                # The plate's strips reach the through tubes that lie along it, which are open.
                across = [k for k in range(3) if k != axis]
                index = 1 - across.index("xyz".index(through))
                k = across[index]
                tube = (index, (stand_lo[k] + chord_od / 2, stand_hi[k] - chord_od / 2), chord_od / 2)
            plates += plate_mesh(product.series, axis, span, up, lo, hi, outer=int(way[0] == "+"), tube=tube)
            if product.series.end_plate_bars == CORNERS:
                plate_lines += _corner_lines(product.series, axis, span, lo, hi)
                continue
            first, second = (k for k in range(3) if k != axis)
            along = bars_along(product.series.end_plate_bars, up)
            # A ring is drawn as its whole outline; two bars each as their own.
            outlines = (((-width / 2, width / 2), (-height / 2, height / 2)),) if along is None else plate_bars(
                width, height, plate_bar(product.series), along)
            for across, upwards in outlines:
                ends = {axis: span, first: across, second: upwards}
                plate_lines += _clipped((ends[0][0], ends[1][0], ends[0][1], ends[1][1]), lo, hi)
        if product.series.end_plate_bars in (*TWO_BARS, CORNERS):
            # Bars or parts that fall on each other in plan are drawn once.
            plate_lines = list(dict.fromkeys(plate_lines))

    outline = rectangle(lo[0], lo[1], hi[0], hi[1])
    # The centre lines of the ways: they show in plan which sides connect.
    centre_lines = [((0.0, 0.0), c.pos[:2]) for c in connections if c.name[1] != "z"]
    if any(way[1] == "z" for way in product.ways):
        # No further from the origin than the block reaches, so that it stays inside the outline.
        r = min(width / 4, height / 4, *(reach[face] for face in ("+x", "-x", "+y", "-y")))
        if r > 0:
            centre_lines.append(((r, 0.0), (0.0, r), (-r, 0.0), (0.0, -r), (r, 0.0)))
    return Generated(
        standard=merge([*_edge_chords((run_lo, run_hi), (stand_lo, stand_hi), chord_od, through, wall, step), *plates]),
        simple=box(lo, hi),
        symbol=(outline, *centre_lines, *plate_lines),
        connections=tuple(connections),
        expected_lo=lo,
        expected_hi=hi,
        estimated=tuple(estimated),
    )


def _clipped(plan: tuple[float, float, float, float], lo: Vec3, hi: Vec3) -> list[tuple]:
    """The polyline around what of the rectangle `plan` (x0, y0, x1, y1) is inside the block in plan.

    A list of one, or of none if nothing with an area is left.
    """
    x0, y0 = max(plan[0], lo[0]), max(plan[1], lo[1])
    x1, y1 = min(plan[2], hi[0]), min(plan[3], hi[1])
    # More than the noise of the arithmetic, as for the boxes of the mesh.
    return [rectangle(x0, y0, x1, y1)] if x1 - x0 > 1e-9 and y1 - y0 > 1e-9 else []


def _corner_lines(series: Series, axis: int, span: tuple[float, float], lo: Vec3, hi: Vec3) -> list[tuple]:
    """The plan symbol of the plate of four corner parts across `axis`, between the places `span` on it."""
    width, height = section_outside(series)
    od, reach = series.chord_od.value / 1000, plate_bar(series)
    if axis == 2:
        # Seen face on.
        seen = (clip_outline(outline, ((lo[0], hi[0]), (lo[1], hi[1])))
                for outline in corner_parts(width, height, od, reach))
        return [(*outline, outline[0]) for outline in seen if outline]
    lines = []
    # Seen edge on: the spans of whole parts, along the first of the two directions across the way.
    for across in corner_spans(width, od, reach):
        ends = {axis: span, 1 - axis: across}
        lines += _clipped((ends[0][0], ends[1][0], ends[0][1], ends[1][1]), lo, hi)
    return lines


def _stand_box(
    ways: tuple[str, ...], back_lo: Vec3, back_hi: Vec3, section: tuple[float, float], through: str | None, step: float
) -> tuple[Vec3, Vec3]:
    """The box moved in behind the plates, with each side that is not a way held to the section of the trusses
    that join across it.

    Such a side of the box is the face of the block. `section` is the outside width and height of a truss.
    A side across the axis `through` that is short of the section by no more than `step` is put on the section.
    """
    lo, hi = list(back_lo), list(back_hi)
    for axis, name in enumerate("xyz"):
        half = half_across(ways, name, section)
        if half is None:
            continue
        # A block that reaches no further than the section, but for noise of the arithmetic, keeps its face.
        if f"-{name}" not in ways and -lo[axis] > half + 1e-9:
            lo[axis] = -half
        if f"+{name}" not in ways and hi[axis] > half + 1e-9:
            hi[axis] = half
        if name != through and step:
            if 1e-9 < half + lo[axis] <= step + 1e-9:
                lo[axis] = -half
            if 1e-9 < half - hi[axis] <= step + 1e-9:
                hi[axis] = half
    return tuple(lo), tuple(hi)


def half_across(ways: tuple[str, ...], name: str, section: tuple[float, float]) -> float | None:
    """Half the section, along the axis `name`, of the trusses that join across it, or None if none does.

    `section` is the outside width and height of a truss.
    """
    # A truss on a way has the width along the first of the two directions across the way, as its plate does.
    return max((section[[k for k in "xyz" if k != way[1]].index(name)] / 2 for way in ways if way[1] != name),
               default=None)


def _edge_chords(
    run: tuple[Vec3, Vec3], stand: tuple[Vec3, Vec3], od: float, through: str | None = None,
    wall: float | None = None, step: float = 0.0,
) -> Iterator[MeshData]:
    """A tube along each of the twelve edges of a frame, its centre line half its diameter inside the `stand` box.

    Each runs the length of the `run` box. With `through`, the axis along which the tubes run through, only the
    tubes along that axis do so for certain: an end of any other tube is on the centre line of the through tubes it
    meets where the `run` box and the `stand` box stand at the same place on that side, or the `stand` box no more
    than `step` further out, and at the `run` box where they do not. A tube across whose ends would then be no further apart than noise, or would have passed each
    other, is left out.

    With `wall` as well as `through`, the through tubes are open from end to end, and every other tube is cut to
    their outside: one that runs on past a through tube stops on it and starts again on its other side.
    """
    inner = [(low + od / 2, high - od / 2) for low, high in zip(*stand)]
    for axis in range(3):
        first, second = (k for k in range(3) if k != axis)
        ends = [run[0][axis], run[1][axis]]
        if through is not None and "xyz"[axis] != through:
            for side in (0, 1):
                out = (run[side][axis] - stand[side][axis]) * (-1 if side else 1)
                # More than the noise of the arithmetic.
                if -1e-9 <= out <= step + 1e-9:
                    ends[side] = inner[axis][side]
            if ends[1] - ends[0] <= 1e-9:
                continue
        for a, b in itertools.product(inner[first], inner[second]):
            start = [0.0, 0.0, 0.0]
            start[first], start[second] = a, b
            end = list(start)
            start[axis], end[axis] = ends
            if wall is None:
                yield tube(tuple(start), tuple(end), od, CHORD_SIDES)
            elif "xyz"[axis] == through:
                yield open_chord(a, b, ends[1], od / 2, wall, start=ends[0], axis=axis)
            else:
                yield from _across_tubes(start, axis, "xyz".index(through), ends, inner[axis], od)


def _across_tubes(
    start: list[float], axis: int, along: int, ends: list[float], inner: tuple[float, float], od: float
) -> Iterator[MeshData]:
    """The pieces of a tube along `axis` from `ends[0]` to `ends[1]`, outside the open tubes along `along`.

    Those stand at the two places `inner` on `axis`. `start` is a point on the tube's centre line.
    """
    # Between the two through tubes, if they leave room, and from each on to an end that lies beyond it.
    pieces = [(inner, (True, True))] if inner[1] - inner[0] > od + 1e-9 else []
    if inner[0] - ends[0] > 1e-9:
        pieces.append(((ends[0], inner[0]), (False, True)))
    if ends[1] - inner[1] > 1e-9:
        pieces.append(((inner[1], ends[1]), (True, False)))
    # `fitted_tube` takes the chords along x. Turning the axes round keeps the mesh the right way out.
    order = [(along + k) % 3 for k in range(3)]
    for places, cut in pieces:
        points = []
        for place in places:
            point = list(start)
            point[axis] = place
            points.append(tuple(point[k] for k in order))
        part = fitted_tube(*points, od, CROSS_SIDES, od / 2, cut)
        yield MeshData(tuple(tuple(v[order.index(k)] for k in range(3)) for v in part.vertices), part.faces)
