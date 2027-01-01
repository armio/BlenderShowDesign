"""Hollow square stock along X, drilled independently on each face."""

import math
from itertools import pairwise

from .mesh import MeshData


def square_tube(start: float, stop: float, size: float, wall: float, simple: bool, *,
                y_pos=(), y_neg=(), z_pos=(), z_neg=(), corner: float = 0.,
                inner_corner: float = 0.) -> MeshData:
    """A closed wall mesh in metres, open at both ends around the tube axis.

    Each face takes (X, diameter) pairs on its centre line. Supply both
    opposite faces for a through hole. X is absolute, measured in the
    same local coordinates as start and stop. Both corner sizes are radii.
    """
    steps = 3 if simple else 6
    step = math.pi / (2 * steps)
    outer, inner = size / 2, size / 2 - wall
    # The inner and outer corner facets are closest halfway round a
    # quadrant if the outside radius is larger than the inside radius.
    if not (start < stop and 0 < wall < outer and 0 <= corner < outer
            and 0 <= inner_corner < inner
            and wall > (corner - inner_corner) * (1 - math.cos(step / 2) / math.sqrt(2))):
        raise ValueError("The tube needs positive length, flats and wall thickness")

    # Share the breaks between holes around the whole tube. A different
    # pattern on the next face can split the edge of a cell but must not
    # split its bore, even if the two patterns overlap in projection.
    breaks = {start, stop}
    rows = []
    for holes in (y_pos, z_pos, y_neg, z_neg):
        row = sorted((x, d / 2) for x, d in holes)
        limit = start
        cuts = [start]
        for x, r in row:
            if not (limit < x - r and x + r < stop and 0 < r < min(outer - corner, inner - inner_corner)):
                raise ValueError("Each drill must clear its neighbours, the ends and the corner radii")
            if limit > start:
                cuts.append((limit + x - r) / 2)
            limit = x + r
        cuts.append(stop)
        rows.append((row, cuts))
        breaks.update(cuts)
    xs = sorted(breaks)
    vertices, faces = {}, []

    for side, (row, cuts) in enumerate(rows):
        # Rotate the +Y wall in quarter turns. Both the outer and inner
        # surfaces run from the negative to the positive transverse edge.
        def point(x, y, z):
            y, z = ((y, z), (-z, y), (-y, -z), (z, -y))[side]
            key = round(x, 13), round(y, 13), round(z, 13)
            return vertices.setdefault(key, len(vertices))

        def face(*indices, reverse=False):
            # A zero corner radius collapses the arc to one vertex.
            indices = tuple(dict.fromkeys(indices))
            if len(indices) >= 3:
                faces.append(indices[::-1] if reverse else indices)

        def profile(x, half, radius):
            flat = half - radius
            return [point(x, half, -flat)] + [
                point(x, flat + radius * math.cos(i * step), flat + radius * math.sin(i * step))
                for i in range(steps + 1)
            ]

        for end in (start, stop):
            a = profile(end, outer, corner)
            b = profile(end, inner, inner_corner)
            for (i, j), (k, h) in pairwise(zip(a, b)):
                face(i, k, h, j, reverse=end == start)

        rims = []
        for half, radius in ((outer, corner), (inner, inner_corner)):
            inside = half == inner
            flat = half - radius
            for lo, hi in pairwise(xs):
                a = profile(lo, half, radius)
                b = profile(hi, half, radius)
                for j in range(1 if row else 0, steps + 1):
                    face(a[j], a[j + 1], b[j + 1], b[j], reverse=inside)

            for (x, r), (lo, hi) in zip(row, pairwise(cuts)):
                ring = [point(x + r * math.cos(i * step), half, r * math.sin(i * step))
                        for i in range(4 * steps)]
                # Fan each quarter of the opening to its rectangle corner.
                # Fan extra edge divisions back to the tangent point.
                edges = [[point(u, half, z) for u in xs if lo <= u <= hi]
                         for z in (flat, -flat)]
                top, bottom = edges
                for q, edge in enumerate((top[::-1], [top[0], bottom[0]], bottom, [bottom[-1], top[-1]])):
                    for i in range(q * steps, (q + 1) * steps):
                        face(edge[0], ring[i], ring[(i + 1) % len(ring)], reverse=inside)
                    tangent = ring[(q + 1) * steps % len(ring)]
                    for a, b in pairwise(edge):
                        face(tangent, b, a, reverse=inside)
                if inside:
                    outside = rims.pop(0)
                    for (a, b), (c, d) in pairwise(zip(outside + outside[:1], ring + ring[:1])):
                        face(a, b, d, c)
                else:
                    rims.append(ring)

    return MeshData(tuple(vertices), tuple(faces))
