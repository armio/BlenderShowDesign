"""A welded end frame with four rails and a coplanar X between the chords."""

import math
from itertools import pairwise

from .mesh import MeshData

# Match the corners and flats of the chord at the fork shank.
_STEP = math.tau / 64
_CORNERS = tuple((math.cos(i * _STEP), math.sin(i * _STEP)) for i in range(64))
_NORMALS = tuple((math.cos((i + .5) * _STEP), math.sin((i + .5) * _STEP)) for i in range(64))


def _strips(y, z, chord, radius, direction, side, neighbour):
    """Follow one side of a tube from its chord to a symmetry plane.

    In the positive quadrant a generator runs inwards from the chord
    along (-u, -v). Its transverse offset d is measured towards the next
    tube. At fixed depth in x all the tubes have the same half-width d.
    """
    u, v = direction
    a, b = side * v, -side * u
    flat = chord * math.cos(_STEP / 2)
    meet = math.inf
    if neighbour:
        # Two equal cylinders meet on their angle bisector. Find where
        # this line leaves the chord so the cut changes on a mesh edge.
        du, dv = neighbour
        scale = abs(u * dv - v * du)
        by, bz = (u + du) / scale, (v + dv) / scale
        meet = flat / max(by * m + bz * n for m, n in _NORMALS)

    # Stop at every chord vertex crossed by this saddle. Between stops
    # the cut follows a single facet of the chord, including at the X.
    steps = {0.0, radius}
    if meet < radius:
        steps.add(meet)
    for m, n in _CORNERS:
        d = chord * (a * m + b * n)
        if m * u + n * v < 0 and 1e-12 < d < min(meet, radius) - 1e-12:
            steps.add(d)
    for i in range(1, 16):
        d = radius * math.sin(i * _STEP)
        if all(abs(d - stop) > 1e-7 for stop in steps):
            steps.add(d)

    for d in sorted(steps):
        if d >= meet:
            start = y - d * by, z - d * bz
        else:
            # The first facet hit on the way towards the chord limits
            # the length of the tube along this generator.
            cut = min((flat + d * (a * m + b * n)) / (u * m + v * n)
                      for m, n in _NORMALS if u * m + v * n > 0)
            start = y - cut * u + d * a, z - cut * v + d * b
        if not v:
            stop = 0.0, z + d * b
        elif not u:
            stop = y + d * a, 0.0
        elif side > 0:
            stop = d / v, 0.0
        else:
            stop = 0.0, d / u
        yield math.sqrt(max(0, radius**2 - d**2)), start, stop, d < meet


def frame(x: float, y: float, z: float, chord_radius: float, frame_radius: float) -> MeshData:
    """One closed square and X at x, with notches on chords at (±y, ±z)."""
    length = math.hypot(y, z)
    diagonal = y / length, z / length
    horizontal, vertical = (1, 0), (0, 1)
    parts = ((horizontal, -1, None), (horizontal, 1, diagonal),
             (diagonal, -1, horizontal), (diagonal, 1, vertical),
             (vertical, -1, diagonal), (vertical, 1, None))
    vertices, faces = {}, []
    for direction, side, neighbour in parts:
        strips = list(_strips(y, z, chord_radius, frame_radius, direction, side, neighbour))
        for sy, sz in ((1, 1), (-1, 1), (-1, -1), (1, -1)):
            def index(dx, point):
                vertex = (x + dx, sy * point[0], sz * point[1])
                return vertices.setdefault(vertex, len(vertices))

            def face(*ids):
                # The last saddle strip narrows to a triangle at dx = 0.
                loop = tuple(dict.fromkeys(ids))
                faces.append(loop if side * sy * sz > 0 else loop[::-1])

            for (w, p, q, saddle), (r, a, b, _) in pairwise(strips):
                face(index(w, p), index(w, q), index(r, b), index(r, a))
                face(index(-w, p), index(-r, a), index(-r, b), index(-w, q))
                if saddle:
                    face(index(w, p), index(r, a), index(-r, a), index(-w, p))
    return MeshData(tuple(vertices), tuple(faces))
