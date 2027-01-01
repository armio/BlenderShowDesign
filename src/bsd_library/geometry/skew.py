"""Side diagonals whose axes depart from the plane of the two chords."""

import math
from itertools import pairwise

from .fork_frame import _CORNERS, _NORMALS, _STEP
from .inset import _close_brace
from .mesh import MeshData, Span, Vec3


def _angles(u: float, v: float, offsets: Span, radius: float, chord: float) -> list[float]:
    """Include the corners of both chord profiles in a common set of generators."""
    stops = {0.0, math.pi}
    for sign, offset in zip((1, -1), offsets):
        for m, n in _CORNERS:
            y, z = chord * m - offset, chord * n
            across = y * v - z * u
            if sign * (y * u + z * v) > 0 and abs(across) < radius:
                stops.add(round(math.acos(across / radius), 12))

    # Fill the wider gaps, then mirror the samples to close each saddle
    # with strips parallel to the chord axis.
    half = []
    for a, b in pairwise(sorted(stops)):
        count = math.ceil((b - a) / (math.pi / 24))
        half.extend(a + (b - a) * i / count for i in range(count))
    return [*half, math.pi, *(-a for a in reversed(half[1:]))]


def skew_tube(p0: Vec3, p1: Vec3, diameter: float, chord_radius: float, offsets: Span) -> MeshData:
    """Seat a round brace on two chords, given signed Y shifts at their centre planes."""
    dx = p1[0] - p0[0]
    dy = p1[1] + offsets[1] - p0[1] - offsets[0]
    dz = p1[2] - p0[2]
    span = math.hypot(dy, dz)
    u, v = dy / span, dz / span
    slope, scale = dx / span, math.hypot(dx, span) / span
    radius = diameter / 2
    flat = chord_radius * math.cos(_STEP / 2)
    angles = _angles(u, v, offsets, radius, chord_radius)
    vertices = []
    for (x, y, z), shift, sign in zip((p0, p1), offsets, (1, -1)):
        for a in angles:
            across = radius * math.cos(a)
            # In the end view a generator starts at (h, k) relative to the
            # chord and travels along ±(u, v) to the first outward facet.
            h, k = shift + across * v, -across * u
            along = sign * min((flat - h * m - k * n) / (sign * (m * u + n * v))
                               for m, n in _NORMALS if sign * (m * u + n * v) > 0)
            vertices.append((x + slope * along - scale * radius * math.sin(a),
                             y + h + along * u, z + k + along * v))
    return _close_brace(vertices, len(angles))
