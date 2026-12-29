"""Box straights with a separate bolted plate on each open chord."""

import math
from itertools import product as pairs

from . import Connection, Generated, joint_turns, rectangle, section_outside
from .fork_frame import corner_frame
from .inset import fitted_tube, open_chord
from .mesh import MeshData, merge, tube

# A multiple of eight keeps the section brace's 45 degree projection
# aligned with the chord facets.
_SIDES = 120


def _plate(x, direction, sy, sz, half, offset, width, thick, rounding, centre, radius, seat):
    """A drilled plate with a return following both round frame members.

    In plate coordinates d and e measure inwards from a chord centre.
    The two long edges run along d + e = constant.
    """
    vertices, faces = [], []
    near = offset * math.sqrt(2)
    far = (offset + width) * math.sqrt(2)
    lip = far - thick * math.sqrt(2)

    def point(depth, d, e):
        vertices.append((x + direction * depth, sy * (half - d), sz * (half - e)))
        return len(vertices) - 1

    def face(*loop, reverse=False):
        faces.append(loop[::-1] if (direction * sy * sz < 0) != reverse else loop)

    def outline(depth, inset):
        a, b = near + inset * math.sqrt(2), far - inset * math.sqrt(2)
        return (point(depth, a, 0), point(depth, b, 0), point(depth, 0, b), point(depth, 0, a))

    def join(a, b):
        for i in range(len(a)):
            face(a[i - 1], a[i], b[i], b[i - 1])

    def cap(border, hole, front):
        # Walk the four outward edge normals. Between successive normals
        # the triangles of the bolt rim all share one corner.
        previous = -24
        for i, end in enumerate((-16, 8, 32, 40)):
            face(border[i], border[(i + 1) % 4], hole[end], reverse=front)
            for j in range(previous, end):
                face(border[i], hole[j + 1], hole[j], reverse=front)
            previous = end

    def bore(depth):
        return tuple(point(depth, centre + radius * math.cos(t), centre + radius * math.sin(t))
                     for t in (i * math.tau / 64 for i in range(64)))

    front = row = outline(0, rounding)
    if rounding:
        for i in range(1, 13):
            a = i * math.pi / 24
            next_row = outline(rounding * (1 - math.cos(a)), rounding * (1 - math.sin(a)))
            join(row, next_row)
            row = next_row

    # The rear face stops at the inside of the lip. Share the two
    # vertices where its edge meets the return on the frame.
    a, b, c, d = outline(thick, 0.)
    u, v = point(thick, lip, 0), point(thick, 0, lip)
    face(row[0], row[1], b, u, a)
    face(row[1], row[2], c, b)
    face(row[2], row[3], d, v, c)
    face(row[3], row[0], a, d)
    first, last = bore(0), bore(thick)
    cap(front, first, True)
    cap((a, u, v, d), last, False)
    join(last, first)

    row = (u, b, c, v)
    for depth, cut in seat[1:]:
        next_row = (point(thick + depth, lip - cut, cut), point(thick + depth, far - cut, cut),
                    point(thick + depth, cut, far - cut), point(thick + depth, cut, lip - cut))
        join(row, next_row)
        row = next_row
    face(*row)
    return MeshData(tuple(vertices), tuple(faces))


def generate_corner_box(product):
    """Complete frames at even stations, a light upper tube at each odd one."""
    series = product.series
    width, height = section_outside(series)
    length = product.length.value / 1000
    radius = series.chord_od.value / 2000
    half = width / 2 - radius
    wall = series.chord_wall.value / 1000
    brace = series.brace_od.value / 1000
    thick = series.end_plate.value / 1000
    inset = thick + series.end_plate_return.value / 1000
    offset = product.corner_plate_offset.value / 1000
    edge = product.corner_plate_radius
    rounding = edge.value / 1000 if edge else 0.
    plate_width = series.end_plate_bar.value / 1000
    bolt = half - series.bolt_centres.value / 2000
    bore = series.bolt_hole.value / 2000
    flat = product.frame_cutback.value / 1000
    parts, simple = [], []
    plan = [rectangle(0., -width / 2, length, width / 2)]
    for y, z in pairs((-half, half), repeat=2):
        parts.append(open_chord(y, z, length, radius, wall, sides=_SIDES))
        simple.append(tube((0., y, z), (length, y, z), 2 * radius, 4))
    for y in (-half + radius, half - radius):
        plan.append(((0., y), (length, y)))

    def web(start, end, diameter=brace, cut=0.):
        parts.append(fitted_tube(start, end, diameter, _SIDES, radius, chord_sides=_SIDES, cutback=cut))

    pitch = (length - 2 * inset) / product.brace_panels
    for i in range(product.brace_panels + 1):
        x = inset + i * pitch
        plan.append(((x, -half), (x, half)))
        if i % 2:
            web((x, -half, half), (x, half, half))
            web((x, -half, -half), (x, half, -half), 2 * radius, flat)
        else:
            frame, seat = corner_frame(x, half, radius, flat, _SIDES)
            parts.append(frame)

    for x, direction in ((0., 1), (length, -1)):
        for sy, sz in pairs((-1, 1), repeat=2):
            parts.append(_plate(x, direction, sy, sz, half, offset, plate_width, thick, rounding, bolt, bore, seat))
        for sy in (-1, 1):
            inside = sy * (half - math.sqrt(2) * (offset + plate_width))
            plan.append(rectangle(x, inside, x + direction * thick, sy * half))

    # Side webs alternate along X, internal diagonals independently across Y.
    z = -half if product.first_diagonal == "up" else half
    for a, b in product.diagonal_spans:
        for y in (-half, half):
            web((a / 1000, y, z), (b / 1000, y, -z))
        z = -z
    z = -half if product.first_section_brace == "up" else half
    for place in product.section_braces:
        x = place / 1000
        web((x, -half, z), (x, half, -z))
        z = -z

    turns = joint_turns(series)
    up = (0., 0., 1.)
    return Generated(
        standard=merge(parts), simple=merge(simple), symbol=tuple(plan),
        connections=(Connection("end_a", (0., 0., 0.), (-1., 0., 0.), up, turns),
                     Connection("end_b", (length, 0., 0.), (1., 0., 0.), up, turns)),
        expected_lo=(0., -width / 2, -height / 2), expected_hi=(length, width / 2, height / 2),
        estimated=("diagonal_spans", "section_braces", "frame_centres"),
    )
