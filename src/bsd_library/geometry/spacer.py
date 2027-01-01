"""A single mitred spacer frame with a diagonal that seats on both members at each corner."""

import math
from collections.abc import Callable

from ..model import Series
from .mesh import MeshData, Vec3


def _radii(outer: float, wall: float) -> tuple[float, ...]:
    # Additional rings across the cut edge follow the support's curvature.
    return tuple(outer - wall * i / 4 for i in range(5))


def _hollow(outer: float, wall: float, angles: set[float],
            rim: Callable[[int, float, float], Vec3]) -> MeshData:
    """Join the two cut ends of a hollow cylinder, including the exposed edges."""
    samples = sorted({round(i * math.tau / 96, 12) for i in range(96)}
                     | {round(a % math.tau, 12) for a in angles})
    count = len(samples)
    radii = _radii(outer, wall)
    rows = [(-1, outer), *((1, r) for r in radii), *((-1, r) for r in radii[:0:-1])]
    vertices = tuple(rim(end, radius * math.cos(a), radius * math.sin(a))
                     for end, radius in rows
                     for a in samples)
    faces = []
    for row in range(len(rows)):
        start, stop = row * count, ((row + 1) % len(rows)) * count
        for i in range(count):
            j = (i + 1) % count
            faces.append((start + i, start + j, stop + j, stop + i))
    return MeshData(vertices, tuple(faces))


def _member(x: float, half: float, side: int, vertical: bool, radius: float,
            wall: float, flat: float) -> MeshData:
    # Include both corners of the mitre and the flat-to-saddle transition.
    angles = set()
    for r in _radii(radius, wall):
        for offset in (radius / math.sqrt(2), math.sqrt(radius**2 - flat**2)):
            if offset < r:
                a = math.asin(offset / r)
                angles.update((a, -a, math.pi - a, math.pi + a))

    def rim(end, w, across):
        # Distance towards the opening, measured from this member's axis.
        d = side * (-across if vertical else across)
        cut = max(flat, math.sqrt(max(0.0, radius**2 - d**2)), d)
        along, fixed = end * (half - cut), side * (half - d)
        return (x + w, fixed, along) if vertical else (x + w, along, fixed)

    return _hollow(radius, wall, angles, rim)


def _diagonal(x: float, half: float, rise: float, frame: float, outer: float,
              wall: float, up: bool) -> MeshData:
    # The axis intersects each vertical post below or above the corner.
    length = math.hypot(half, rise)
    u, v = half / length, rise / length

    def rim(end, w, across):
        depth = math.sqrt(frame**2 - w**2)
        to_post = (depth + end * across * v) / u
        to_rail = (depth - (half - rise) - end * across * u) / v
        distance = length - max(to_post, to_rail)
        y = end * distance * u + across * v
        z = end * distance * v - across * u
        return x + w, y, z if up else -z

    # Sample the crease where the two cuts meet. At the crease y = z
    # and the transverse offset is (u - v) times the distance from the
    # centre to the inside of the post at the given depth.
    angles = set()
    for r in _radii(outer, wall):
        low, high = 0.0, r
        if (u - v) * (half - frame) >= r:
            continue
        for _ in range(40):
            h = (low + high) / 2
            depth = math.sqrt(frame**2 - r**2 + h**2)
            if h < (u - v) * (half - depth):
                low = h
            else:
                high = h
        a = math.asin(high / r)
        angles.update((a, -a, math.pi - a, math.pi + a))

    mesh = _hollow(outer, wall, angles, rim)
    if up:
        return mesh
    return MeshData(mesh.vertices, tuple(face[::-1] for face in mesh.faces))


def centre_frame(series: Series, x: float, half: float, up: bool) -> list[MeshData]:
    """Four equal tubes with mitred corners and one offset section diagonal."""
    radius, wall = series.cross_od.value / 2000, series.cross_wall.value / 1000
    flat = series.centre_frame_setback.value / 1000
    frame = [_member(x, half, side, vertical, radius, wall, flat)
             for vertical in (False, True) for side in (-1, 1)]
    frame.append(_diagonal(x, half, series.section_brace_rise.value / 2000, radius,
                           series.brace_od.value / 2000, series.brace_wall.value / 1000, up))
    return frame
