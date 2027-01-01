"""Box-truss corner and junction blocks. The origin is where the centre lines of the ways meet."""

import itertools
import math
from collections.abc import Iterator

from ..model import Product, Series, SideBrace
from . import (CORNERS, TWO_BARS, Connection, Generated, bars_along, joint_turns, plate_bar, plate_mesh, rectangle,
               section_outside)
from .inset import Strip, coped_brace, fitted_tube, framed_block, open_chord, side_brace
from .mesh import (MeshData, Vec3, box, clip_outline, corner_bands, corner_parts, corner_spans, merge, plate_bars,
                   tube)

CHORD_SIDES = 12
# Of a tube cut to fit an open one.
CROSS_SIDES = 24

_FACES = ("+x", "-x", "+y", "-y", "+z", "-z")

# How far the sides of a block may be off its size: a rounding step of the published figures.
EXTENT_TOLERANCE_MM = 0.1


def generate_junction(product: Product) -> Generated:
    extent = product.extent
    reach = _reach(product)
    # Chamfered plates make a block of its own kind, with its through tubes along x or y.
    framed = product.series.end_plate_inset is not None and product.through in ("x", "y")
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
        # A truss's bars run along its own up, and on the top and bottom they run across the tubes.
        if way[1] == "z" and framed and product.through == "x":
            up = (0.0, 1.0, 0.0)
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
    if product.series.end_plate is not None and not framed:
        thickness = product.series.end_plate.value / 1000
        back_lo, back_hi = _backs(product, lo, hi)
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

    if framed:
        order = _turned(product.through)
        parts = [_turn(mesh, product.through) for mesh in framed_block(
            product.series, [(lo[k], hi[k]) for k in order],
            {(order.index("xyz".index(way[1])), 1 if way[0] == "+" else -1) for way in product.ways})]
        plate_lines = _framed_lines(product, lo, hi)
    else:
        parts = [*_edge_chords((run_lo, run_hi), (stand_lo, stand_hi), chord_od, through, wall, step), *plates]
    if product.side_braces and product.through in ("x", "y"):
        parts += _side_braces(product)
        estimated.append("side_braces")

    outline = rectangle(lo[0], lo[1], hi[0], hi[1])
    # The centre lines of the ways: they show in plan which sides connect.
    centre_lines = [((0.0, 0.0), c.pos[:2]) for c in connections if c.name[1] != "z"]
    if any(way[1] == "z" for way in product.ways):
        # No further from the origin than the block reaches, so that it stays inside the outline.
        r = min(width / 4, height / 4, *(reach[face] for face in ("+x", "-x", "+y", "-y")))
        if r > 0:
            centre_lines.append(((r, 0.0), (0.0, r), (-r, 0.0), (0.0, -r), (r, 0.0)))
    return Generated(
        standard=merge(parts),
        simple=box(lo, hi),
        symbol=(outline, *centre_lines, *plate_lines),
        connections=tuple(connections),
        expected_lo=lo,
        expected_hi=hi,
        estimated=tuple(estimated),
    )


def _reach(product: Product) -> dict[str, float]:
    """Metres from the origin to each face of a block; a face not given is half the size away."""
    return {
        face: (product.extent[face].value if face in product.extent else product.size[face[1]].value / 2) / 1000
        for face in _FACES
    }


def _backs(product: Product, lo: Vec3, hi: Vec3) -> tuple[Vec3, Vec3]:
    """The box of the block, moved in behind the plate of each way."""
    thickness = product.series.end_plate.value / 1000
    return (tuple(c + thickness * (f"-{axis}" in product.ways) for axis, c in zip("xyz", lo)),
            tuple(c - thickness * (f"+{axis}" in product.ways) for axis, c in zip("xyz", hi)))


def _turned(through: str) -> tuple[int, int, int]:
    """The axes of a block in the order: along the through tubes, across them, up. The same order turns them back."""
    return (1, 0, 2) if through == "y" else (0, 1, 2)


def _turn(mesh: MeshData, through: str) -> MeshData:
    """A mesh built with its through tubes along x, with them along `through`, which is x or y."""
    if through == "x":
        return mesh
    # Changing two axes over mirrors the mesh, so its faces are turned the other way round to stay outwards.
    return MeshData(tuple((y, x, z) for x, y, z in mesh.vertices), tuple(face[::-1] for face in mesh.faces))


def _tube_places(product: Product) -> tuple[Vec3, Vec3, float, float]:
    """For a block with through tubes: the box that its tubes stand in, and between which places on the through axis
    a brace in a side has room. All in metres."""
    series = product.series
    reach = _reach(product)
    lo = tuple(-reach[f"-{axis}"] for axis in "xyz")
    hi = tuple(reach[f"+{axis}"] for axis in "xyz")
    back_lo, back_hi = _backs(product, lo, hi)
    through = "xyz".index(product.through)
    if series.end_plate_inset is not None:
        # Between the two frames behind the tube ends.
        deep = (series.end_plate.value + (series.block_frame_depth or series.end_frame_depth).value) / 1000
        return back_lo, back_hi, lo[through] + deep, hi[through] - deep
    stand_lo, stand_hi = _stand_box(product.ways, back_lo, back_hi, section_outside(series), product.through,
                                    EXTENT_TOLERANCE_MM / 1000)
    # Between the two tubes across.
    od = series.chord_od.value / 1000
    return stand_lo, stand_hi, stand_lo[through] + od, stand_hi[through] - od


def brace_room(product: Product) -> tuple[float, float, float]:
    """For the braces in the sides of a block: the nearest and the furthest place on the through axis that a brace
    may reach, and how far apart the centre lines of a side's two tubes are. All in metres."""
    stand_lo, stand_hi, near, far = _tube_places(product)
    return near, far, stand_hi[2] - stand_lo[2] - product.series.chord_od.value / 1000


def _side_braces(product: Product) -> list[MeshData]:
    parts = []
    # By side, so that their order in the record does not show.
    for brace in sorted(product.side_braces, key=lambda brace: brace.side):
        parts += _coped(product, brace)
    return parts


def _coped(product: Product, brace: SideBrace) -> list[MeshData]:
    """One brace as it is drawn, ended on the strips of its side."""
    side = 1 if brace.side[0] == "+" else -1
    return [_turn(part, product.through)
            for part in coped_brace(_brace(product, brace), _strips(product, brace.side), side)]


def _brace(product: Product, brace: SideBrace) -> MeshData:
    """One brace, not yet ended on any strip, built with its through tubes along x."""
    stand_lo, stand_hi, *_ = _tube_places(product)
    radius = product.series.chord_od.value / 2000
    across = "xyz".index("y" if product.through == "x" else "x")
    place = stand_hi[across] - radius if brace.side[0] == "+" else stand_lo[across] + radius
    return side_brace(product.series, brace.low / 1000, brace.high / 1000, place,
                      (stand_lo[2] + radius, stand_hi[2] - radius))


def _strip_prisms(product: Product, way: str) -> list[tuple]:
    """The strips behind the corner parts of `way`: each as the axis it runs along, between which places on it, and
    its outline on the two other axes. In metres, on the axes of the block."""
    series = product.series
    if series.end_plate_bars != CORNERS or series.end_plate_return is None or way not in product.ways:
        return []
    axis, reach = "xyz".index(way[1]), _reach(product)[way]
    thickness, back = series.end_plate.value / 1000, series.end_plate_return.value / 1000
    span = (reach - thickness - back, reach - thickness)
    if way[0] == "-":
        span = (-span[1], -span[0])
    bands = corner_bands(*section_outside(series), series.chord_od.value / 1000, plate_bar(series), thickness)
    return [(axis, span, band) for band in bands if band]


def _strips(product: Product, side: str) -> list[Strip]:
    """The strips behind the corner parts of a long side, built with the through tubes along x."""
    # Across a side the two other axes are the one along the through tubes and z, in that order.
    return [(band, span) for _, span, band in _strip_prisms(product, side)]


def braces_meeting_strips(product: Product) -> list[tuple[str, str]]:
    """The braces that, as drawn, would run into a strip behind the corner parts: each as the side of the brace and
    the way of the strip.

    A brace ends on the strips of its own side along the lines it is made of. Between two lines it can still cut into
    the end of a strip that stands clear of the tube, so the faces of the drawn brace are judged, not the lines.
    """
    met = []
    for brace in product.side_braces:
        parts = _coped(product, brace)
        for way in (face for face in _FACES if face in product.ways):
            if any(_enters(part, axis, span, band) for axis, span, band in _strip_prisms(product, way)
                   for part in parts):
                met.append((brace.side, way))
    return list(dict.fromkeys(met))


def _enters(mesh: MeshData, axis: int, span: tuple[float, float], band: tuple) -> bool:
    """Whether a face of `mesh` goes deeper than the tolerance into the prism that runs along `axis` between `span`,
    of the outline `band`. A face that only touches the prism does not."""
    deep = EXTENT_TOLERANCE_MM / 1000
    first, second = (k for k in range(3) if k != axis)
    # The prism, moved in by the tolerance, as the half spaces that a point inside it lies in: each a normal and how
    # far along it the point is at least.
    sides = []
    for sign, place in ((1, span[0]), (-1, span[1])):
        sides.append((tuple(sign * (k == axis) for k in range(3)), sign * place + deep))
    for (u, v), (w, t) in zip(band, band[1:] + band[:1]):
        length = math.hypot(w - u, t - v)
        if length:
            normal = [0.0, 0.0, 0.0]
            normal[first], normal[second] = (v - t) / length, (w - u) / length
            sides.append((tuple(normal), normal[first] * u + normal[second] * v + deep))
    for face in mesh.faces:
        for i, j in zip(face[1:], face[2:]):
            piece = [mesh.vertices[face[0]], mesh.vertices[i], mesh.vertices[j]]
            for normal, least in sides:
                piece = _beyond(piece, normal, least)
                if not piece:
                    break
            if piece:
                return True
    return False


def _beyond(polygon: list[Vec3], normal: Vec3, least: float) -> list[Vec3]:
    """What of a polygon lies further than `least` along `normal`."""
    kept = []
    for p, q in zip(polygon, polygon[1:] + polygon[:1]):
        a, b = math.sumprod(normal, p) - least, math.sumprod(normal, q) - least
        if a > 0:
            kept.append(p)
        if (a > 0) != (b > 0):
            kept.append(tuple(c + a / (a - b) * (d - c) for c, d in zip(p, q)))
    return kept


def _framed_lines(product: Product, lo: Vec3, hi: Vec3) -> list[tuple]:
    """The plan symbol of the bars of a block with chamfered plates: edge on at the upright sides, and face on,
    with their cuts, at the top and bottom."""
    series = product.series
    thickness, width = series.end_plate.value / 1000, section_outside(series)[0]
    outer = width / 2 - series.end_plate_inset.value / 1000
    inner = outer - series.end_plate_bar.value / 1000
    top, cut = series.end_plate_height.value / 2000, series.end_plate_chamfer.value / 1000
    order = _turned(product.through)
    lines = []
    for way in (face for face in _FACES if face in product.ways):
        axis = order.index("xyz".index(way[1]))
        for side in (-1, 1):
            if axis == 2:
                corners = ((inner, -top), (outer - cut, -top), (outer, cut - top), (outer, top - cut),
                           (outer - cut, top), (inner, top))
                line = tuple((side * u, v) for u, v in corners)
            else:
                face = (hi if way[0] == "+" else lo)["xyz".index(way[1])]
                depth = sorted((face, face - thickness if way[0] == "+" else face + thickness))
                bar = sorted((side * inner, side * outer))
                # In (along the tubes, across them): the bars stand side by side across the direction they face.
                plan = (depth, bar) if axis == 0 else (bar, depth)
                line = rectangle(plan[0][0], plan[1][0], plan[0][1], plan[1][1])[:-1]
            if product.through == "y":
                line = tuple((y, x) for x, y in line)
            lines.append((*line, line[0]))
    # Those of the top lie on those of the bottom.
    return list(dict.fromkeys(lines))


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
        part = fitted_tube(*points, od, CROSS_SIDES, od / 2, cut=cut)
        yield MeshData(tuple(tuple(v[order.index(k)] for k in range(3)) for v in part.vertices), part.faces)
