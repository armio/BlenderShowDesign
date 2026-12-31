"""Hollow lower end saddle and locator hardware on Tyler cable trusses."""

import math
from itertools import pairwise

from .mesh import MeshData, merge, tube


def _saddle(half, radius, cutback, bore, sides):
    """Heights and Y limits where the chord facet, shoulder or mitre changes."""
    step = math.tau / sides

    def chord(height):
        # The normal to a facet bisects the angle between its two vertices.
        if abs(height) >= radius:
            return 0.
        angle = (int(math.asin(abs(height) / radius) / step) + .5) * step
        return (radius * math.cos(step / 2) - abs(height) * math.sin(angle)) / math.cos(angle)

    # Swapping the axes of this regular polygon gives the same profile.
    stop = chord(cutback)
    mitre = radius / math.sqrt(2)
    heights = {-radius, -stop, 0., min(stop, mitre), max(cutback, mitre), radius}
    if bore:
        heights.update((-bore, bore))
    for i in range(1, sides // 4):
        h = radius * math.sin(i * step)
        if h < stop - 1e-10:
            heights.add(-h)
            if h < mitre - 1e-10:
                heights.add(h)
    return [(h, half - max(cutback, chord(h), h)) for h in sorted(heights)]


def _window(face, radius, bore):
    """One rounded access opening through only the outer wall.

    Use a separate fan for each corner so the straight sides each stay
    one strip. Local +X faces away from the truss, local +Y towards a chord.
    """
    arcs = []
    for i, (sy, sz) in enumerate(((1, 1), (-1, 1), (-1, -1), (1, -1))):
        arc = []
        for j in range(5):
            angle = (i + j / 4) * math.pi / 2
            arc.append((radius * (5.25 + sy * 1.25 + .125 * math.cos(angle)),
                        radius * (sz * .5625 + .125 * math.sin(angle))))
        arcs.append(arc)
    for x in (radius, bore):
        corners = [(x, y, z) for y, z in ((7 * radius, x), (0., x), (0., -x), (7 * radius, -x))]
        for i, arc in enumerate(arcs):
            for a, b in pairwise(arc):
                face(corners[i], (x, *b), (x, *a), reverse=x == bore)
            face(corners[i - 1], corners[i], (x, *arc[0]), (x, *arcs[i - 1][-1]), reverse=x == bore)
    rim = [point for arc in arcs for point in arc]
    for a, b in pairwise(rim + rim[:1]):
        face((radius, *a), (radius, *b), (bore, *b), (bore, *a))


def _half_rail(face, profile, radius, bore):
    """Close one side of the Y midpoint, with an open bore at the saddle."""
    if bore:
        _window(face, radius, bore)

    for r in (radius, bore) if bore else (radius,):
        inner = r == bore
        rim = [(h, extent) for h, extent in profile if abs(h) <= r]
        # The front skin joins the access panel. The back runs all the way
        # to the midpoint. Each fan spans half of the saddle depth.
        for x in (-r, r):
            start = 7 * radius if bore and x > 0 else 0.
            flip = inner != (x < 0)
            for (h, y), (k, v) in pairwise(rim):
                anchor = -r if k <= 0 else r
                face((x, start, anchor), (x, y, h), (x, v, k), reverse=flip)
            middle = next(y for h, y in rim if h == 0)
            face((x, start, -r), (x, middle, 0.), (x, start, r), reverse=flip)

        for h, y in (rim[0], rim[-1]):
            # Include the seam at the panel and both edges of the bore so
            # the three strips across the end share every boundary vertex.
            cap = [(-r, 0., h), (r, 0., h)]
            if bore:
                cap.append((r, 7 * radius, h))
            cap.append((r, y, h))
            if bore and not inner:
                cap.extend(((bore, y, h), (-bore, y, h)))
            cap.append((-r, y, h))
            face(*cap, reverse=inner != (h < 0))

    cuts = (-radius, -bore, bore, radius) if bore else (-radius, radius)
    for (h, y), (k, v) in pairwise(profile):
        for a, b in pairwise(cuts):
            if bore and a == -bore and h >= -bore and k <= bore:
                continue
            face((a, y, h), (a, v, k), (b, v, k), (b, y, h))


def _fastener(x, y, z, radius, wall):
    """Visible end of a locator bolt on the inside floor of the tube."""
    floor = z - radius + wall
    seat = floor + radius * .0625
    yield tube((x, y, floor), (x, y, seat), radius * .8125, 16)
    vertices = []
    for height, size in ((seat, .3125), (z - .375 * radius, .3125), (z - .25 * radius, .234375)):
        for i in range(6):
            angle = i * math.pi / 3
            vertices.append((x + radius * size * math.cos(angle), y + radius * size * math.sin(angle), height))
    faces = [tuple(reversed(range(6))), tuple(range(12, 18))]
    for i in range(12):
        j = i // 6 * 6 + (i + 1) % 6
        faces.append((i, j, j + 6, i + 6))
    yield MeshData(tuple(vertices), tuple(faces))
    yield tube((x, y, z - .25 * radius), (x, y, z - .125 * radius), radius * .375, 12)


def end_rail(x, sign, half, z, radius, wall, cutback, simple) -> MeshData:
    """Square end rail spanning Y. Sign is -1 at the start and +1 at the far end."""
    bore = 0. if simple else radius - wall
    profile = _saddle(half, radius, cutback, bore, 16 if simple else 64)
    indices, faces, parts = {}, [], []

    for side in (-1, 1):
        def face(*points, reverse=False):
            ids = []
            for u, v, w in points:
                point = (x + sign * u, side * v, z + w)
                ids.append(indices.setdefault(point, len(indices)))
            if reverse != (sign != side):
                ids[1:] = reversed(ids[1:])
            faces.append(tuple(ids))

        _half_rail(face, profile, radius, bore)
        if not simple:
            parts.extend(_fastener(x, side * 6.25 * radius, z, radius, wall))
    return merge((MeshData(tuple(indices), tuple(faces)), *parts))
