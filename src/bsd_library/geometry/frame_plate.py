"""A square plate fitted around four chords, with a rounded rectangular opening."""

import math
from itertools import pairwise

from .mesh import MeshData
from .receiver import _QUARTER, _STEP


def _lip(centre: float, radius: float, edge: float) -> list[tuple[float, float]]:
    """Continue the notch past the chord centre up to the straight edge of the plate."""
    points = []
    y, z = centre, centre - radius
    for i in range(1, _QUARTER // 2 + 1):
        u, v = centre + radius * math.sin(i * _STEP), centre - radius * math.cos(i * _STEP)
        if u >= edge - 1e-12:
            # Cut the last facet itself so its contact with the chord has no step.
            if edge > y + 1e-12:
                points.append((edge, z + (v - z) * (edge - y) / (u - y)))
            break
        points.append((u, v))
        y, z = u, v
    return points


def frame_plate(x: float, pitch: float, chord_radius: float, thickness: float, size: float,
                opening_width: float, opening_height: float, corner_radius: float) -> MeshData:
    """One closed plate centred at x. Pitch is the distance between adjacent chord axes."""
    centre, edge, r = pitch / 2, size / 2, corner_radius
    w, h = opening_width / 2, opening_height / 2
    # In the +Y,+Z quadrant, walk from the right edge to the top. The
    # concave notch turns clockwise while the opening turns counterclockwise.
    lip = _lip(centre, chord_radius, edge)
    angles = [i * _STEP for i in range(_QUARTER + 1)]
    notch = [(centre - chord_radius * math.sin(a), centre - chord_radius * math.cos(a)) for a in angles]
    corner = [(w - r + r * math.cos(a), h - r + r * math.sin(a)) for a in angles]
    outer = [(edge, 0.0), *reversed(lip), *notch, *((z, y) for y, z in lip), (0.0, edge)]
    inner = [(w, 0.0), *corner, (0.0, h)]

    # Triangulate the two short overhangs from the midpoints of the sides.
    # This leaves one outer facet per inner facet around the rounded corner.
    cap = []
    for i in range(1, len(lip) + 1):
        cap.append((outer[0], outer[i], outer[i + 1]))
        cap.append((outer[-1], outer[-2 - i], outer[-1 - i]))
    strip = [outer[0], *notch, outer[-1]]
    for (a, b), (c, d) in zip(pairwise(strip), pairwise(inner)):
        cap.extend(((a, b, d), (a, d, c)))

    # Mirror the quadrant, sharing all vertices where the four pieces meet.
    vertices, faces = {}, []
    for sy, sz in ((1, 1), (-1, 1), (-1, -1), (1, -1)):
        def index(side, point):
            y, z = point
            vertex = (x + side * thickness / 2, sy * y, sz * z)
            return vertices.setdefault(vertex, len(vertices))

        def triangle(a, b, c):
            faces.append((a, b, c) if sy == sz else (a, c, b))

        for a, b, c in cap:
            triangle(index(1, a), index(1, b), index(1, c))
            triangle(index(-1, a), index(-1, c), index(-1, b))
        for loop in (outer, reversed(inner)):
            for a, b in pairwise(loop):
                triangle(index(-1, a), index(-1, b), index(1, b))
                triangle(index(-1, a), index(1, b), index(1, a))
    return MeshData(tuple(vertices), tuple(faces))
