"""Box-truss corner and junction blocks. The origin is where the centre lines of the ways meet."""

import itertools
from collections.abc import Iterator

from ..model import Product
from . import Connection, Generated, joint_turns, rectangle, section_outside
from .mesh import MeshData, Vec3, box, merge, ring, tube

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
    plates, plate_lines = [], []
    if product.series.end_plate is not None:
        width, height = section_outside(product.series)
        thickness = product.series.end_plate.value / 1000
        # In the order of the faces, so that the order of `ways` does not show.
        for way in (face for face in _FACES if face in product.ways):
            axis = "xyz".index(way[1])
            span = (reach[way] - thickness, reach[way]) if way[0] == "+" else (-reach[way], thickness - reach[way])
            plates += ring(axis, span, width, height, chord_od, lo, hi)
            if way[1] == "x":
                plate_lines.append(rectangle(span[0], -width / 2, span[1], width / 2))
            elif way[1] == "y":
                plate_lines.append(rectangle(-width / 2, span[0], width / 2, span[1]))
            else:
                plate_lines.append(rectangle(-width / 2, -height / 2, width / 2, height / 2))

    outline = rectangle(lo[0], lo[1], hi[0], hi[1])
    return Generated(
        standard=merge([*_edge_chords(lo, hi, chord_od), *plates]),
        simple=box(lo, hi),
        symbol=(outline, *plate_lines),
        connections=tuple(connections),
        expected_lo=lo,
        expected_hi=hi,
        estimated=tuple(estimated),
    )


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
