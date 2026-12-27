"""Box-truss corner and junction blocks. The origin is where the centre lines of the ways meet."""

import itertools
from collections.abc import Iterator

from ..model import Product
from . import (TWO_BARS, Connection, Generated, bars_along, joint_turns, plate_bar, plate_mesh, rectangle,
               section_outside)
from .mesh import MeshData, Vec3, box, merge, plate_bars, tube

CHORD_SIDES = 12

_FACES = ("+x", "-x", "+y", "-y", "+z", "-z")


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
    # The block in which the frame is built: behind the plate of each way.
    frame_lo, frame_hi = lo, hi
    if product.series.end_plate is not None:
        thickness = product.series.end_plate.value / 1000
        frame_lo = tuple(c + thickness * (f"-{axis}" in product.ways) for axis, c in zip("xyz", lo))
        frame_hi = tuple(c - thickness * (f"+{axis}" in product.ways) for axis, c in zip("xyz", hi))
        # In the order of the faces, so that the order of `ways` does not show.
        for way in (face for face in _FACES if face in product.ways):
            axis = "xyz".index(way[1])
            span = (reach[way] - thickness, reach[way]) if way[0] == "+" else (-reach[way], thickness - reach[way])
            # A way's up is x on z and z else: the first or the second of the two directions across.
            up = 0 if way[1] == "z" else 1
            plates += plate_mesh(product.series, axis, span, up, lo, hi)
            first, second = (k for k in range(3) if k != axis)
            along = bars_along(product.series.end_plate_bars, up)
            # A ring is drawn as its whole outline; two bars each as their own.
            outlines = (((-width / 2, width / 2), (-height / 2, height / 2)),) if along is None else plate_bars(
                width, height, plate_bar(product.series), along)
            for across, upwards in outlines:
                ends = {axis: span, first: across, second: upwards}
                plate_lines += _clipped((ends[0][0], ends[1][0], ends[0][1], ends[1][1]), lo, hi)
        if product.series.end_plate_bars in TWO_BARS:
            # Two bars that fall on each other in plan are drawn once.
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
        standard=merge([*_edge_chords(frame_lo, frame_hi, chord_od), *plates]),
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


def _edge_chords(lo: Vec3, hi: Vec3, od: float) -> Iterator[MeshData]:
    """A tube along each of the twelve edges of the box, set in so that the frame stays inside it."""
    inner = [(low + od / 2, high - od / 2) for low, high in zip(lo, hi)]
    for axis in range(3):
        first, second = (k for k in range(3) if k != axis)
        for a, b in itertools.product(inner[first], inner[second]):
            start = [0.0, 0.0, 0.0]
            start[first], start[second] = a, b
            end = list(start)
            start[axis], end[axis] = lo[axis], hi[axis]
            yield tube(tuple(start), tuple(end), od, CHORD_SIDES)
