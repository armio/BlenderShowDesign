"""Box straights with round frames at alternate stations and open chords."""

import math
from itertools import product as pairs

from . import Connection, Generated, joint_turns, rectangle, section_outside
from .fork_frame import corner_frame
from .inset import fitted_tube, horizontal_bars, open_chord
from .mesh import MeshData, merge, tube

# A multiple of eight keeps the section brace's 45 degree projection
# aligned with the chord facets.
_SIDES = 120


def _plate(x, direction, sy, sz, half, rise, offset, width, thick, rounding, centre, radius, seat, overhang, gap):
    """A drilled plate with an optional return following both frame members.

    In plate coordinates d and e measure inwards from a chord centre.
    The two long edges run along d + e = constant.
    """
    vertices, faces = [], []
    near = offset * math.sqrt(2)
    far = half - gap / 2 if gap else (offset + width) * math.sqrt(2)
    lip = far - thick * math.sqrt(2)

    def point(depth, d, e):
        vertices.append((x + direction * depth, sy * (half - d), sz * (rise - e)))
        return len(vertices) - 1

    def face(*loop, reverse=False):
        faces.append(loop[::-1] if (direction * sy * sz < 0) != reverse else loop)

    def outline(depth, inset, extra=overhang):
        a = near + inset * math.sqrt(2) + extra
        b = far if gap else far - inset * math.sqrt(2) + extra
        return (point(depth, a, -extra), point(depth, b, -extra),
                point(depth, -extra, b), point(depth, -extra, a))

    def join(a, b):
        for i in range(len(a)):
            face(a[i - 1], a[i], b[i], b[i - 1])

    def cap(border, hole, front):
        # Walk the outward edge normals. Between successive normals
        # the triangles of the bolt rim all share one corner.
        previous = -24
        normals = (-16, 0, 8, 16, 32, 40) if len(border) == 6 else (-16, 8, 32, 40)
        for i, end in enumerate(normals):
            face(border[i], border[(i + 1) % len(border)], hole[end], reverse=front)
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

    if seat is None:
        # A plain plate sits against both rails with a flat rear face.
        back = outline(thick, 0.)
        join(row, back)
        first, last = bore(0), bore(thick)
        cap(front, first, True)
        cap(back, last, False)
        join(last, first)
        return MeshData(tuple(vertices), tuple(faces))

    # The rear face stops at the inside of the lip. Share the two
    # vertices where its edge meets the return on the frame.
    a, b, c, d = outline(thick, 0., 0.)
    u, v = point(thick, lip, 0), point(thick, 0, lip)
    if overhang:
        # The plate overlaps the rectangular rails but its return fits
        # between their inner flats. Close the two strips over the rails.
        p, q, r, s = outline(thick, 0.)
        face(row[0], row[1], q, p)
        if gap:
            # The long diagonal stops at the rail axes. Two short flats
            # continue to the outer edges without narrowing the centre gap.
            t, w = point(0., far, 0.), point(0., 0., far)
            front = (row[0], row[1], t, w, row[2], row[3])
            face(row[1], t, b, q)
            face(t, w, c, b)
            face(w, row[2], r, c)
        else:
            # Split at the rail edges so triangulation never takes three
            # collinear points along the back of the plate.
            face(row[1], row[2], c, b)
            face(row[1], b, q)
            face(row[2], r, c)
        face(row[2], row[3], s, r)
        face(row[3], row[0], a, d)
        face(row[0], p, a)
        face(row[3], d, s)
        face(p, q, b, u)
        face(p, u, a)
        face(c, r, v)
        face(r, s, d, v)
    else:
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


def corner_plates(product, x, direction, half, seat, overhang=0., *, rise=None):
    """Four individual plates on either a round or a rectangular frame."""
    series = product.series
    offset = product.corner_plate_offset.value / 1000
    edge = product.corner_plate_radius
    rounding = edge.value / 1000 if edge else 0.
    gap = product.corner_plate_gap.value / 1000 if product.corner_plate_gap else 0.
    width = series.end_plate_bar.value / 1000
    thick = series.end_plate.value / 1000
    # Each hole has the same inset from its two adjacent chord axes.
    rise = half if rise is None else rise
    bolt = half - series.bolt_centres.value / 2000
    bore = series.bolt_hole.value / 2000
    for sy, sz in pairs((-1, 1), repeat=2):
        yield _plate(x, direction, sy, sz, half, rise, offset, width, thick, rounding, bolt, bore, seat, overhang, gap)


def generate_corner_box(product):
    """Round frames with alternating posts or independently placed full-size ties."""
    series = product.series
    width, height = section_outside(series)
    length = product.length.value / 1000
    radius = series.chord_od.value / 2000
    half, rise = width / 2 - radius, height / 2 - radius
    wall = series.chord_wall.value / 1000
    brace = series.brace_od.value / 1000
    thick = series.end_plate.value / 1000
    inset = thick + radius
    bars = series.end_plate_bars == "top-bottom"
    flat = product.frame_cutback.value / 1000
    parts, simple = [], []
    plan = [rectangle(0., -width / 2, length, width / 2)]
    for y, z in pairs((-half, half), (-rise, rise)):
        parts.append(open_chord(y, z, length, radius, wall, sides=_SIDES))
        simple.append(tube((0., y, z), (length, y, z), 2 * radius, 4))
    for y in (-half + radius, half - radius):
        plan.append(((0., y), (length, y)))

    def web(start, end, diameter=brace, cut=0.):
        parts.append(fitted_tube(start, end, diameter, _SIDES, radius, chord_sides=_SIDES, cutback=cut))

    independent = series.independent_corner_ties
    estimated = ("diagonal_spans", "section_braces")
    if not independent:
        estimated += ("frame_centres",)
    if product.cross_positions is None:
        pitch = (length - 2 * inset) / product.brace_panels
        stations = [inset + i * pitch for i in range(product.brace_panels + 1)]
    else:
        stations = [inset, *(x / 1000 for x in product.cross_positions), length - inset]
        estimated += ("cross_positions",)
    for i, x in enumerate(stations):
        framed = i in (0, len(stations) - 1) if independent else i % 2 == 0
        face = product.cross_faces[i - 1] if product.cross_faces and not framed else "both"
        if face != "bottom":
            plan.append(((x, -half), (x, half)))
        if framed:
            frame, seat = corner_frame(x, half, radius, flat, _SIDES, rise=rise)
            parts.append(frame)
        else:
            if not independent and series.upper_tie_od is None:
                web((x, -half, rise), (x, half, rise))
            elif face != "bottom":
                diameter = 2 * radius if independent else series.upper_tie_od.value / 1000
                web((x, -half, rise), (x, half, rise), diameter, flat)
            if face != "top":
                web((x, -half, -rise), (x, half, -rise), 2 * radius, flat)

    if bars:
        parts.extend(horizontal_bars(series, length, half, rise))
        edge = series.end_plate_height.value / 2000
        for x in (0., length - thick):
            plan.append(rectangle(x, -edge, x + thick, edge))
    else:
        offset = product.corner_plate_offset.value / 1000
        plate_width = series.end_plate_bar.value / 1000
        if series.end_plate_return is None:
            seat = None
        for x, direction in ((0., 1), (length, -1)):
            parts.extend(corner_plates(product, x, direction, half, seat, rise=rise))
            for sy in (-1, 1):
                inside = sy * (half - math.sqrt(2) * (offset + plate_width))
                plan.append(rectangle(x, inside, x + direction * thick, sy * half))

    # Side webs alternate along X, internal diagonals independently across Y.
    z = -rise if product.first_diagonal == "up" else rise
    for a, b in product.diagonal_spans:
        for y in (-half, half):
            web((a / 1000, y, z), (b / 1000, y, -z))
        z = -z
    z = -rise if product.first_section_brace == "up" else rise
    for i, place in enumerate(product.section_braces):
        x = place / 1000
        second = product.second_section_brace_od
        diameter = second.value / 1000 if i == 1 and second is not None else brace
        web((x, -half, z), (x, half, -z), diameter)
        z = -z

    turns = joint_turns(series)
    up = (0., 0., 1.)
    if product.cross_faces:
        estimated += ("cross_faces",)
    return Generated(
        standard=merge(parts), simple=merge(simple), symbol=tuple(plan),
        connections=(Connection("end_a", (0., 0., 0.), (-1., 0., 0.), up, turns),
                     Connection("end_b", (length, 0., 0.), (1., 0., 0.), up, turns)),
        expected_lo=(0., -width / 2, -height / 2), expected_hi=(length, width / 2, height / 2),
        estimated=estimated,
    )
