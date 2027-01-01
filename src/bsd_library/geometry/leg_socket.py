"""An open leg tube, its two capture plates and the transverse pin holes."""

import math
from itertools import pairwise

from .mesh import MeshData


def _section(radius, hole, steps):
    """Sample half a cylinder from -X to +X, with matching X on both drilled walls."""
    # Stop at each quadrant, including the two tangencies of the drill.
    edge = math.asin(hole / radius)
    half = [(radius, 0., 0.)]
    for i in range(1, steps):
        # Include 45 degrees exactly for the square corners of the flanges.
        a = (math.pi / 4 * (2 * i / steps) if i <= steps // 2 else
             math.pi / 4 + (math.pi / 4 - edge) * (2 * i / steps - 1))
        x = radius * math.cos(a)
        half.append((x, x if i == steps // 2 else radius * math.sin(a), 0.))
    if hole:
        half.append((hole, math.sqrt(radius**2 - hole**2), 0.))
        for i in range(1, 8):
            a = i * math.pi / 16
            x = hole * math.cos(a)
            half.append((x, math.sqrt(radius**2 - x**2), hole * math.sin(a)))
    return [*((-x, y, h) for x, y, h in half), (0., radius, hole), *reversed(half)]


def _flange(x, y, radius, length, width):
    """Leave the exposed quadrant round. Extend the other three to the tube seats."""
    if x >= 0 and y <= 0:
        return x, y
    a, b = (radius if x >= 0 else length), (radius if y <= 0 else width)
    # Project each quadrant onto its two flats. The halfway sample must
    # land on the corner so each edge follows only one of those flats.
    scale = max(abs(x), abs(y))
    return a * x / scale, b * y / scale


def leg_socket(radius, bore, offset, height, plate, length, width, hole, pitch, simple):
    """In local coordinates +X points to midspan and +Y to the nearest chord.

    The bore may be eccentric. Both transverse drills pass through the two
    walls, on either side of the clear vertical opening.
    """
    vertices, faces = {}, []

    def face(*points, reverse=False):
        ids = tuple(dict.fromkeys(vertices.setdefault(p, len(vertices)) for p in points))
        if len(ids) > 2:
            faces.append(ids[::-1] if reverse else ids)

    half = height / 2
    lip = half - plate
    steps = 6 if simple else 16
    drill = 0. if simple else hole
    outside = _section(radius, drill, steps)
    inside = _section(bore, drill, steps)
    for side in (-1, 1):
        # Advance along X on both walls. The drill opening splits each
        # into three bands which meet again at the sides of the hole.
        rows = []
        for (x, y, h), (u, v, _) in zip(outside, inside):
            outer = x, side * y
            inner = u, offset + side * v
            rim = _flange(*outer, radius, length, width)
            levels = (-lip, -pitch / 2 - h, -pitch / 2 + h, pitch / 2 - h, pitch / 2 + h, lip)
            rows.append((outer, inner, rim, levels))

        for (a, b, c, start), (d, e, f, end) in pairwise(rows):
            for i in (0, 2, 4):
                for p, q, normal in ((a, d, side), (b, e, -side)):
                    face((*p, start[i]), (*q, end[i]), (*q, end[i+1]), (*p, start[i+1]),
                         reverse=normal > 0)
            if start[2] > start[1] or end[2] > end[1]:
                for i in (1, 2, 3, 4):
                    face((*a, start[i]), (*d, end[i]), (*e, end[i]), (*b, start[i]),
                         reverse=(i % 2 == 1) == (side > 0))
            for sign in (-1, 1):
                z, top = sign * lip, sign * half
                flip = sign * side > 0
                face((*c, top), (*f, top), (*e, top), (*b, top), reverse=flip)
                face((*c, z), (*f, z), (*d, z), (*a, z), reverse=not flip)
                face((*c, z), (*f, z), (*f, top), (*c, top), reverse=flip)
                face((*b, z), (*e, z), (*e, top), (*b, top), reverse=not flip)
    return MeshData(tuple(vertices), tuple(faces))
