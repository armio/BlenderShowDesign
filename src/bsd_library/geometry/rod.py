"""A continuous round rod bent between two parallel chords."""

import math

from .mesh import MeshData


def _path(nodes, span, chord, rod, bend, end_bend):
    """Yield (x, distance across the face, tangent angle) through successive bends.

    End nodes locate the rod axis on the near surfaces of the chords. Interior
    nodes locate the centres of circular turns, displaced so the outside of
    each bend touches the chord. Adjacent arcs share an internal tangent.
    """
    circles = []
    for i, x in enumerate(nodes):
        r = 0.0 if i == 0 or (i == len(nodes) - 1 and not end_bend) else bend
        inset = chord + rod + r if r else chord
        circles.append((x, span - inset if i % 2 else inset, r))

    previous = None
    for (x, h, r), (x1, h1, r1) in zip(circles, circles[1:]):
        dx, dh = x1 - x, h1 - h
        turn = math.copysign(1, dh)
        tangent = math.atan2(dh, dx) + turn * math.asin((r + r1) / math.hypot(dx, dh))
        if previous is None:
            yield x, h, tangent
        else:
            yield from _arc(x, h, -turn * r, previous, 0)
            yield from _arc(x, h, -turn * r, 0, tangent)
        previous = tangent
    if end_bend:
        yield from _arc(x1, h1, turn * r1, tangent, 0)
    else:
        yield x1, h1, tangent


def _arc(x, h, signed_radius, start, stop):
    """Sample both halves separately to include the point of contact at angle zero."""
    count = max(1, math.ceil(abs(stop - start) / (math.pi / 24)))
    for i in range(0 if start else 1, count + 1):
        angle = start + (stop - start) * i / count
        yield x - signed_radius * math.sin(angle), h + signed_radius * math.cos(angle), angle


def bent_rod(nodes, first, second, chord_radius, rod_radius, bend_radius, end_bend=False):
    """Sweep one rod on a face, cutting the two free ends to the chord cylinders."""
    dy, dz = second[0] - first[0], second[1] - first[1]
    span = math.hypot(dy, dz)
    u, v = dy / span, dz / span
    sides = 16
    vertices, faces, line = [], [], []
    path = list(_path(nodes, span, chord_radius, rod_radius, bend_radius, end_bend))
    for j, (x, h, tangent) in enumerate(path):
        line.append((x, first[0] + h * u))
        a = j * sides
        for i in range(sides):
            azimuth = math.tau * i / sides
            across = rod_radius * math.cos(azimuth)
            normal = rod_radius * math.sin(azimuth)
            along = h + normal * math.cos(tangent)
            axial = x - normal * math.sin(tangent)
            if j == 0 or (j == len(path) - 1 and not end_bend):
                # Intersect each generator of the straight run with the chord.
                rim = math.sqrt(chord_radius**2 - across**2)
                target = rim if h < span / 2 else span - rim
                axial += (target - along) / math.tan(tangent)
                along = target
            vertices.append((axial, first[0] + u * along + v * across, first[1] + v * along - u * across))
            if j:
                b = a - sides
                k = (i + 1) % sides
                faces.append((b + i, b + k, a + k, a + i))
    # Strips between samples with equal transverse offsets follow the saddle.
    for i in range(sides // 2):
        strip = tuple(dict.fromkeys((i, i + 1, sides - 1 - i, -i % sides)))
        faces.extend((strip[::-1], tuple(a + k for k in strip)))
    return MeshData(tuple(vertices), tuple(faces)), tuple(line)
