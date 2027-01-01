"""Stacking block and its bevelled mounting plate below a pair of chords."""

import math
from itertools import pairwise

from ..model import Series
from . import section_outside
from .mesh import MeshData


def stacking_block(series: Series, x: float, simple: bool) -> MeshData:
    """Extrude one symmetric end profile, keeping the seam visible on both cut faces."""
    width, height = section_outside(series)
    radius = series.chord_od.value / 2000
    half = series.stack_width.value / 2000
    plate = series.stack_plate.value / 1000
    bevel = series.stack_bevel.value / 1000
    lip = series.stack_lip.value / 1000
    y, z = width / 2 - radius, -height / 2 + radius
    base = -height / 2 - series.stack_depth.value / 1000
    foot = base + series.stack_foot.value / 1000

    # Use the same vertices as the chord. Stop part way along a facet at
    # the outer lip and at the change of centre in the upper saddle.
    sides = 16 if simple else 64
    angles = (i * math.tau / sides for i in range(-sides // 4, sides // 4 + 1))
    arc = [(radius * math.sin(a), radius * math.cos(a)) for a in angles]

    def cut(d):
        for (u, h), (v, k) in pairwise(arc):
            if u <= d <= v:
                return h + (k - h) * (d - u) / (v - u)

    lower = [(d, h) for d, h in arc if d < lip - 1e-9]
    lower.append((lip, cut(lip)))
    # The block meets the plate one plate thickness above the bottom
    # tangent. Its two upper arcs are centred half a lip inboard and
    # a full lip outboard. Clip them where they would enter the chord.
    inset = math.sqrt(plate * (2 * radius - plate)) + lip / 2
    seam = z - radius + plate
    right = [(y - inset - bevel, seam + plate), (y - inset, seam)]
    join = lip / 4
    upper = [(d, h) for d, h in lower if d > -inset + 1e-9 and abs(d - join) > 1e-9]
    for d, h in sorted([*upper, (join, cut(join))]):
        offset = min(abs(d + lip / 2), abs(d - lip))
        right.append((y + d, z - max(h, math.sqrt(radius**2 - offset**2))))
    right.extend((y + d, foot + h) for d, h in reversed(lower))
    right.append((y - radius, base))

    profile = right + [(-u, v) for u, v in reversed(right)]
    vertices = [(end, u, v) for end in (x - half, x + half) for u, v in profile]
    n = len(profile)
    # Clockwise along the near face. Split each cap at the plate seam
    # without an internal wall between the two materials.
    faces = []
    for cap in ((n - 2, n - 1, 0, 1), tuple(range(1, n - 1))):
        faces.extend((cap, tuple(i + n for i in reversed(cap))))
    for i in range(n if simple else n - 1):
        j = (i + 1) % n
        faces.append((i, i + n, j + n, j))
    if not simple:
        _recesses(series, x, half, seam, vertices, faces)
    return MeshData(tuple(vertices), tuple(faces))


def _recesses(series, x, half, seam, vertices, faces):
    """Cut two blind countersinks in the plate. Only their floors expose the seam."""
    _, span, top = vertices[0]
    centre = series.stack_hole_pitch.value / 2000
    bore = series.stack_hole.value / 2000
    mouth = series.stack_countersink.value / 2000
    side_count = len(faces)
    index = {point: i for i, point in enumerate(vertices) if point[2] == top}
    original = set(index.values())

    def corner(u, v):
        point = (x + u, v, top)
        if point not in index:
            index[point] = len(vertices)
            vertices.append(point)
        return index[point]

    def circle(y, r, z):
        first = len(vertices)
        for i in range(32):
            a = i * math.tau / 32
            vertices.append((x + r * math.cos(a), y + r * math.sin(a), z))
        return tuple(range(first, first + 32))

    # Centre a rectangular patch on each hole. Leave a flat strip
    # between or beyond them to avoid long, narrow fans at the rims.
    far = min(span, 2 * centre)
    near = max(0, 2 * centre - span)
    d = math.tan(math.pi / 8)
    u = half * d
    for y, low, high in ((-centre, -far, -near), (centre, near, far)):
        rim = circle(y, mouth, top)
        throat = circle(y, bore, top - series.stack_sink_depth.value / 1000)
        bottom = circle(y, bore, seam)
        faces.append(bottom)
        for ring, inner in ((rim, throat), (throat, bottom)):
            for i in range(32):
                j = (i + 1) % 32
                faces.append((ring[i], ring[j], inner[j], inner[i]))

        # Pair each rectangular edge segment with two edges of the
        # opening. Start at +X and proceed counterclockwise.
        up, down = y + (high - y) * d, y + (low - y) * d
        outer = [corner(a, b) for a, b in (
            (half, y), (half, up), (half, high), (u, high), (0, high), (-u, high), (-half, high),
            (-half, up), (-half, y), (-half, down), (-half, low), (-u, low), (0, low), (u, low),
            (half, low), (half, down))]
        for i, (a, b) in enumerate(pairwise([*outer, outer[0]])):
            p, q, r = rim[2 * i], rim[2 * i + 1], rim[(2 * i + 2) % 32]
            faces.extend(((a, b, q), (a, q, p), (b, r, q)))

    for low, high in ((-span, -far), (-near, near), (far, span)):
        if high > low:
            for a, b in pairwise((-half, -u, 0, u, half)):
                p, q = corner(a, low), corner(b, low)
                r, s = corner(b, high), corner(a, high)
                faces.extend(((p, q, r), (p, r, s)))

    # Share all new boundary vertices with the caps and bevels.
    for i, face in enumerate(faces[:side_count]):
        for a, b in pairwise((*face, face[0])):
            if a not in original or b not in original:
                continue
            axis = 0 if vertices[a][0] == vertices[b][0] else 1
            edge = [j for point, j in index.items() if point[axis] == vertices[a][axis] and j not in original]
            edge.sort(key=lambda j: math.dist(vertices[a], vertices[j]))
            at = face.index(a) + 1
            faces[i] = (*face[:at], *edge, *face[at:])
            break
