"""Open chords, rectangular end frames and chamfered plates for box truss."""

import math
from collections.abc import Iterator

from ..model import Series
from .mesh import MeshData, Span, Vec3, box, sleeve


def open_chord(y: float, z: float, length: float, radius: float, wall: float, setback: float = 0.0) -> MeshData:
    """A full tube wall with open rims, shortened at each end when an insert is fitted."""
    def circle(r):
        return [(y + r * math.cos(i * math.tau / 40), z + r * math.sin(i * math.tau / 40)) for i in range(40)]

    return sleeve(0, (setback, length - setback), circle(radius), circle(radius - wall))


def end_insert(series: Series, y: float, z: float, length: float, far: bool) -> MeshData:
    """Revolve a hollow insert with a stepped shank, leaving the clearance inside the chord."""
    outer = series.chord_od.value / 2000
    bore = series.end_insert_bore.value / 2000
    lip = series.end_insert_lip.value / 1000
    depth = series.end_insert_depth.value / 1000
    shank = outer - (series.chord_wall.value + series.end_insert_clearance.value) / 1000
    # A nominal 1 mm bevel at the two mouth edges and the back of the shank.
    bevel = min(0.001, (shank - bore) / 2, lip / 2, (depth - lip) / 2)
    profile = ((0, bore + bevel), (0, outer - bevel), (bevel, outer), (lip, outer),
               (lip, shank), (depth - bevel, shank), (depth, shank - bevel), (depth, bore), (bevel, bore))
    sides = 40
    vertices, faces = [], []
    for j, (x, r) in enumerate(profile):
        a, b = j * sides, (j + 1) % len(profile) * sides
        for i in range(sides):
            ang = math.tau * i / sides
            vertices.append((length - x if far else x, y + r * math.cos(ang), z + r * math.sin(ang)))
            k = (i + 1) % sides
            face = (a + i, a + k, b + k, b + i)
            faces.append(face[::-1] if far else face)
    return MeshData(tuple(vertices), tuple(faces))


def fitted_tube(p0: Vec3, p1: Vec3, diameter: float, sides: int, radius: float,
                cross_radii: tuple[float, float] = (0.0, 0.0),
                frames: Span | None = None, frame_radius: float = 0.0,
                cross_offsets: tuple[float, float] = (0.0, 0.0)) -> MeshData:
    """Saddle a brace on chords, cross tubes or both. Use radius zero for cross tubes alone."""
    dx, dy, dz = (b - a for a, b in zip(p0, p1))
    span = math.hypot(dy, dz)
    # In the end view (u, v) points along the brace and (v, -u) across it.
    u, v = dy / span, dz / span
    slope, scale = dx / span, math.dist(p0, p1) / span
    frame_cut = False
    vertices = []
    for (x, y, z), sign, cross_radius in ((p0, 1, cross_radii[0]), (p1, -1, cross_radii[1])):
        for i in range(sides):
            angle = math.tau * i / sides
            across = diameter / 2 * math.cos(angle)
            along = sign * math.sqrt(max(0.0, radius**2 - across**2))
            if frames and slope > 0 and abs(across) <= frame_radius:
                # The outer diagonal can meet the end frame before reaching
                # the chord. Move each rim point along its generator until it
                # also clears the frame cylinder at this transverse offset.
                frame = frames[0] if sign > 0 else frames[1]
                offset = diameter / 2 * math.sin(angle)
                gap = math.sqrt(frame_radius**2 - across**2)
                limit = (gap + sign * (frame - x + scale * offset)) / slope
                along = sign * max(sign * along, limit)
            if cross_radius:
                original = along
                # Either end of a section diagonal may meet a cross tube.
                # Follow the brace until it clears both the chord and the
                # tube running along Y. Here dx = 0 and v is negative.
                offset = diameter / 2 * math.sin(angle)
                # The rail can be inset along X while the post stays in
                # the section plane. The sampled generator is at x - offset.
                gap = offset + cross_offsets[0 if sign > 0 else 1]
                if abs(gap) <= cross_radius:
                    rim = math.sqrt(cross_radius**2 - gap**2)
                    along = sign * max(sign * along, (rim - sign * across * u) / -v)
                if frame_radius and abs(offset) <= frame_radius:
                    # At a complete end frame the vertical tube also cuts
                    # the saddle. Its axis is parallel to Z, so solve in Y.
                    rim = math.sqrt(frame_radius**2 - offset**2)
                    limit = (rim - sign * across * v * math.copysign(1, u)) / abs(u)
                    along = sign * max(sign * along, limit)
                if frame_radius and along != original:
                    frame_cut = True
            vertices.append((x + slope * along - scale * diameter / 2 * math.sin(angle),
                             y + along * u + across * v, z + along * v - across * u))

    if cross_radii[0] != cross_radii[1] or frame_cut:
        # A strip spanning a cut across multiple cylinders can pass
        # back through a frame tube. Close each rim towards a
        # point inside the brace, leaving the outside cylinder unchanged.
        inset = min(radius + diameter / 2, span / 3)
        centres = ((p0[0], p0[1] + inset * u, p0[2] + inset * v),
                   (p1[0], p1[1] - inset * u, p1[2] - inset * v))
        return _close_brace(vertices, sides, centres=centres)

    # When the cross tube sets the centre of the saddle, turn the strips from X to Y.
    cross_radius = cross_radii[0]
    rotate = sides // 4 if cross_radius >= radius * abs(v) and cross_radius else 0
    return _close_brace(vertices, sides, rotate=rotate)


def _close_brace(vertices: list[Vec3], sides: int, *, rotate: int = 0,
                 centres: tuple[Vec3, Vec3] | None = None) -> MeshData:
    """Join two saddle rims and cap the ends along their supports or towards inset points."""
    faces = []
    for i in range(sides):
        j = (i + 1) % sides
        faces.append((i, j, j + sides, i + sides))
    if centres is not None:
        for point, start in zip(centres, (0, sides)):
            centre = len(vertices)
            vertices.append(point)
            for i in range(sides):
                a, b = start + i, start + (i + 1) % sides
                faces.append((b, a, centre) if start == 0 else (a, b, centre))
        return MeshData(tuple(vertices), tuple(faces))

    # Close the saddle with strips parallel to the cylinder it rests on.
    # Opposite samples share the same transverse coordinate.
    for i in range(sides // 2):
        indices = (i, i + 1, sides - i - 1, -i % sides)
        strip = tuple((k + rotate) % sides for k in dict.fromkeys(indices))
        faces.extend((strip[::-1], tuple(k + sides for k in strip)))
    return MeshData(tuple(vertices), tuple(faces))


def offset_post(x: float, y: float, z: float, radius: float, chord_radius: float,
                cross_x: float, cross_radius: float) -> MeshData:
    """A vertical end post set just outside the plane of the horizontal frame tubes."""
    sides = 48
    vertices = []
    for sign in (-1, 1):
        for i in range(sides):
            angle = i * math.tau / sides
            dx, dy = radius * math.cos(angle), radius * math.sin(angle)
            cut = math.sqrt(max(0.0, chord_radius**2 - dy**2))
            if y * dy < 0:
                # Only the inner half of the post can meet a cross tube.
                rim = math.sqrt(max(0.0, cross_radius**2 - (x + dx - cross_x)**2))
                cut = max(cut, rim)
            vertices.append((x + dx, y + dy, sign * (z - cut)))
    # A straight strip across this asymmetric saddle would run inside the joint.
    inset = min(chord_radius + radius, 2 * z / 3)
    return _close_brace(vertices, sides, centres=((x, y, inset - z), (x, y, z - inset)))


def fitted_upright(x: float, y: float, z: float, radius: float, tube_radius: float) -> MeshData:
    """Fit a vertical between chords where equal-diameter cross tubes meet them.

    The outer half follows the chord alone. On the inner half, the 45°
    points reach between the two tubes. Use a tangent to keep both short
    edges leading to each tip clear of the cylinders.
    """
    t = radius * math.sin(math.pi / 8)
    # Slope of the second tangent from (t, tube_radius) to the circular profile.
    slope = 2 * t * tube_radius / (tube_radius**2 - t**2)
    tip = tube_radius - slope * (radius / math.sqrt(2) - t)
    inward = -1 if y > 0 else 1
    vertices = []
    for sign in (-1, 1):
        for i in range(16):
            angle = i * math.tau / 16
            dx, dy = inward * radius * math.cos(angle), inward * radius * math.sin(angle)
            if i > 8:
                inset = math.sqrt(tube_radius**2 - dy**2)
            else:
                inset = tip if i in (2, 6) else tube_radius
            vertices.append((x + dx, y + dy, sign * (z - inset)))

    faces = []
    for i in range(16):
        j = (i + 1) % 16
        faces.append((i, j, j + 16, i + 16))
    # Two triangular tips and a flat on the inside, then four strips along the chord.
    caps = [(1, 2, 3), (5, 6, 7), (0, 1, 3, 4, 5, 7, 8),
            (8, 9, 15, 0), (9, 10, 14, 15), (10, 11, 13, 14), (11, 12, 13)]
    for face in caps:
        faces.extend((face[::-1], tuple(i + 16 for i in face)))
    return MeshData(tuple(vertices), tuple(faces))


def _bar_half(span: Span, inner: float, outer: float, height: float, cut: float,
              centre: float, radius: float, sy: int, sz: int) -> MeshData:
    """One half of a vertical plate, from the midline to the chamfer, with one bolt hole."""
    outline = ((inner, 0), (outer, 0), (outer, height - cut), (outer - cut, height), (inner, height))
    # Join each corner to the bore along a radius. Split the intervening arcs so
    # no edge of the hole spans more than 15 degrees, even on narrow plates.
    edge, bore = [], []
    for a, b in zip(outline, outline[1:] + outline[:1]):
        start = math.atan2(a[1] - centre, a[0] - centre)
        stop = math.atan2(b[1] - centre, b[0] - centre)
        sweep = (stop - start) % math.tau
        count = math.ceil(sweep / (math.tau / 24))
        for i in range(count):
            angle = start + sweep * i / count
            du, dv = math.cos(angle), math.sin(angle)
            # Intersection of the ray with this straight edge.
            dy, dz = b[0] - a[0], b[1] - a[1]
            scale = ((a[0] - centre) * dz - (a[1] - centre) * dy) / (du * dz - dv * dy)
            edge.append((sy * (centre + scale * du), sz * (centre + scale * dv)))
            bore.append((sy * (centre + radius * du), sz * (centre + radius * dv)))
    if sy != sz:
        edge.reverse()
        bore.reverse()
    return sleeve(0, span, edge, bore)


def _member(span: Span, half: float, axis: float, radius: float, width: float,
            outside: bool, side: int, vertical: bool) -> MeshData:
    """A rectangular frame member across a pair of chords, trimmed around each chord."""
    high = radius if outside else width / 2
    profile = []
    for i in range(9):
        d = high - width * i / 8
        along = half - math.sqrt(max(0.0, radius**2 - d**2))
        profile.append((along, side * (axis + d)))
    profile += [(-a, b) for a, b in reversed(profile)]
    if vertical:
        profile = [(b, a) for a, b in profile]
    if (side > 0) != vertical:
        profile.reverse()
    vertices = tuple((x, y, z) for x in span for y, z in profile)
    n = len(profile)
    faces = [tuple(reversed(range(n))), tuple(range(n, 2 * n))]
    for i in range(n):
        j = (i + 1) % n
        faces.append((i, j, j + n, i + n))
    return MeshData(vertices, tuple(faces))


def inset_ends(series: Series, length: float, y: float, z: float) -> Iterator[MeshData]:
    """Build the end in bar-local coordinates, then orient it about the truss axis."""
    if series.end_plate_bars == "top-bottom":
        for part in _vertical_ends(series, length, z, y):
            yield MeshData(tuple((x, -v, u) for x, u, v in part.vertices), part.faces)
    else:
        yield from _vertical_ends(series, length, y, z)


def _vertical_ends(series: Series, length: float, y: float, z: float) -> Iterator[MeshData]:
    """Two inset bars, optional rear flanges and four frame members at each end."""
    radius = series.chord_od.value / 2000
    depth = series.end_frame_depth.value / 1000
    width = series.end_frame_width.value / 1000
    outside = series.end_frame_alignment == "outside"
    thick = series.end_plate.value / 1000
    outer = y + radius - series.end_plate_inset.value / 1000
    inner = outer - series.end_plate_bar.value / 1000
    height = series.end_plate_height.value / 2000
    cut = series.end_plate_chamfer.value / 1000
    reach = series.end_plate_return.value / 1000 if series.end_plate_return else 0.0
    rise = min(height, z + radius - width if outside else z - width / 2)
    for start, end in ((0.0, thick), (length - thick, length)):
        frame = (end, end + depth) if start == 0 else (start - depth, start)
        x0, x1 = (end, end + reach) if start == 0 else (start - reach, start)
        for side in (-1, 1):
            yield _member(frame, y, z, radius, width, outside, side, False)
            yield _member(frame, z, y, radius, width, outside, side, True)
            if reach:
                lo, hi = sorted((side * inner, side * (inner + thick)))
                yield box((x0, lo, -rise), (x1, hi, rise))
            for sign in (-1, 1):
                yield _bar_half((start, end), inner, outer, height, cut,
                                series.bolt_centres.value / 2000, series.bolt_hole.value / 2000, side, sign)
