"""Diagonal stacking foot under a chord and its perpendicular frame tube."""

import math
from itertools import pairwise

from ..model import Series
from . import section_outside
from .mesh import MeshData


def _profile(radius, plate, depth, lip, foot, sides):
    """Offset from either tube axis and height relative to the lower chords."""
    top = 2 * plate - radius
    seam = plate - radius
    edge = math.sqrt(radius**2 - top**2)
    seat = math.sqrt(radius**2 - seam**2)
    base = -radius - depth
    lower = base + foot
    yield edge, top
    yield edge, seam
    yield seat, seam

    # Follow the same angular stations as the chord on both saddles.
    # Keep the exact intersections at the seam and the outboard lip.
    arc = [(radius * math.sin(a), radius * math.cos(a))
           for a in (i * math.tau / sides for i in range(-sides // 4, sides // 4 + 1))]
    for offset, h in reversed(arc):
        if -lip + 1e-10 < offset < seat - 1e-10:
            yield offset, -h
    h = math.sqrt(radius**2 - lip**2)
    yield -lip, -h
    yield -lip, lower + h
    for offset, h in arc:
        if offset > -lip + 1e-10:
            yield offset, lower + h
    yield radius, base


def _short_profile(radius, plate, depth, drop, sides):
    """The plate rests at axis height. Both saddle arcs end on the flat base or the waist."""
    base = -radius - depth
    yield radius, plate
    angles = [i * math.tau / sides for i in range(sides // 4 + 1)]
    for a in angles:
        yield radius * math.cos(a), -radius * math.sin(a)
    for a in angles:
        if radius * math.cos(a) > drop + 1e-10:
            yield radius * math.sin(a), base - drop + radius * math.cos(a)
    yield math.sqrt(radius**2 - drop**2), base


def _cap(corners, rim):
    """Fill the flat between a trapezoid and the circular opening, facing up."""
    # The outward normals are at -135, -90, 45 and 180 degrees.
    # Join each to the corresponding point on the bore, then fill the
    # intervening arc from the corner common to the two supporting lines.
    eighth = len(rim) // 8
    normals = (angle * eighth for angle in (-3, -2, 1, 4, 5))
    for (a, b), (i, j) in zip(pairwise((*corners, corners[0])), pairwise(normals), strict=True):
        yield a, b, rim[i]
        for k in range(i, j):
            yield b, rim[k + 1], rim[k]


def corner_foot(series: Series, x: float, direction: int, sy: int, simple: bool) -> MeshData:
    """One closed plate and foot. X locates the frame, direction points into the span."""
    width, height = section_outside(series)
    radius = series.chord_od.value / 2000
    offset = series.stack_offset.value / 1000
    half = series.stack_width.value / (1000 * math.sqrt(2))
    plate, depth = series.stack_plate.value / 1000, series.stack_depth.value / 1000
    sides = 16 if simple else 64
    if series.stack_block_hole is not None:
        profile = list(_short_profile(radius, plate, depth, series.stack_saddle_drop.value / 1000, sides))
    else:
        profile = list(_profile(radius, plate, depth, series.stack_lip.value / 1000,
                                series.stack_foot.value / 1000, sides))
    vertices, faces = [], []

    def point(u, v, z):
        vertices.append((x + direction * u, sy * (width / 2 - radius - v), z + radius - height / 2))
        return len(vertices) - 1

    # Inward distances u and v from the frame and chord axes have
    # constant sum on each long side of the diagonal strip. Clip both
    # ends of that strip to the same height-dependent saddle profile.
    near, far = 2 * offset - half, 2 * offset + half
    rows = [(point(d, near - d, z), point(near - d, d, z),
             point(far - d, d, z), point(d, far - d, z)) for d, z in profile]
    for upper, lower in pairwise(rows):
        for i, j in ((1, 2), (3, 0)):
            faces.append((upper[i], lower[i], lower[j], upper[j]))
    # Keep the joint visible on both sides without burying a cap inside.
    for side in (rows[:2], rows[1:]):
        for i, j in ((0, 1), (2, 3)):
            faces.append(tuple(row[i] for row in side) + tuple(row[j] for row in reversed(side)))

    if simple:
        faces.extend((rows[0], rows[-1][::-1]))
    else:
        top, base = profile[0][1], profile[-1][1]
        bore = series.stack_hole.value / 2000
        if series.stack_block_hole is not None:
            # The through hole in the block is wider than the plate bore.
            shoulder, counterbore = 0., series.stack_block_hole.value / 2000
        else:
            shoulder = base + series.stack_counterbore_depth.value / 1000
            counterbore = series.stack_counterbore.value / 2000
        levels = ((top, series.stack_countersink.value / 2000),
                  (top - series.stack_sink_depth.value / 1000, bore),
                  (shoulder, bore), (shoulder, counterbore), (base, counterbore))
        circle = [(math.cos(i * math.tau / 64), math.sin(i * math.tau / 64)) for i in range(64)]
        rings = [tuple(point(offset + r * a, offset + r * b, z) for a, b in circle) for z, r in levels]
        faces.extend(_cap(rows[0], rings[0]))
        faces.extend(face[::-1] for face in _cap(rows[-1], rings[-1]))
        for upper, lower in pairwise(rings):
            for i in range(64):
                j = (i + 1) % 64
                faces.append((upper[i], upper[j], lower[j], lower[i]))

    if direction == sy:
        faces = [face[::-1] for face in faces]
    return MeshData(tuple(vertices), tuple(faces))
