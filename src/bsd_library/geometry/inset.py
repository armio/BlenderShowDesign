"""Open chords, rectangular end frames and chamfered plates for box truss."""

import math
from collections.abc import Iterator

from ..model import Product, Series, effective_series
from . import CLIPPED_CORNERS
from .mesh import MeshData, Span, Vec3, box, clip_outline, plate_part, sleeve

# The flat sides of an open chord.
OPEN_SIDES = 40
# Of a brace in the side of a block, cut to fit the chords.
BRACE_SIDES = 24


SLOPED_CHORD_SIDES = 120
SETBACK_CHORD_SIDES = 64


def open_chord(
    u: float, v: float, end: float, radius: float, wall: float, setback: float = 0.0,
    sides: int = OPEN_SIDES, *, start: float = 0.0, axis: int = 0
) -> MeshData:
    """A chord along `axis` from `start` to `end`, its centre line at `u` and `v` on the other two axes.

    The wall runs all the way through the chord, including the two exposed rims. Each end stops `setback` short
    where an insert is fitted.
    """
    def circle(r):
        return [(u + r * math.cos(i * math.tau / sides), v + r * math.sin(i * math.tau / sides)) for i in range(sides)]

    return sleeve(axis, (start + setback, end - setback), circle(radius), circle(radius - wall))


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


def _facet_angles(sides, chord_sides, ratio, shoulder, phase):
    """Include every chord vertex crossed by the rim, on both halves of the brace."""
    half = [i * math.tau / sides for i in range(sides // 2 + 1)]
    if phase:
        # A section diagonal can be oblique to the polygon. Include the
        # projections for both rims, which see opposite halves of the chord.
        offsets = [math.cos(i * math.tau / chord_sides + phase) * ratio for i in range(chord_sides)]
    else:
        offsets = [math.cos(i * math.tau / chord_sides) * ratio for i in range(1, chord_sides // 2)]
    if shoulder:
        # Where the flat intersects the two chord facets, in chord radii.
        step = math.tau / chord_sides
        mid = (int(math.asin(shoulder) / step) + .5) * step
        edge = (math.cos(step / 2) - shoulder * math.sin(mid)) / math.cos(mid)
        offsets.extend((-edge * ratio, edge * ratio))
    for offset in offsets:
        if abs(offset) < 1 - 1e-12:
            angle = math.acos(offset)
            if all(abs(angle - cut) > 1e-8 for cut in half):
                half.append(angle)
    half.sort()
    return half + [math.tau - a for a in reversed(half[1:-1])]


def fitted_tube(p0: Vec3, p1: Vec3, diameter: float, sides: int, radius: float,
                cross_radii: tuple[float, float] = (0.0, 0.0),
                frames: Span | None = None, frame_radius: float = 0.0,
                cross_offsets: tuple[float, float] = (0.0, 0.0), chord_sides: int = 0,
                cutback: float = 0., *, cut: tuple[bool, bool] = (True, True)) -> MeshData:
    """Saddle a brace on chords, cross tubes or both. Use radius zero for cross tubes alone.

    An end that `cut` leaves out is flat, at its point.
    """
    dx, dy, dz = (b - a for a, b in zip(p0, p1))
    span = math.hypot(dy, dz)
    # In the end view (u, v) points along the brace and (v, -u) across it.
    u, v = dy / span, dz / span
    slope, scale = dx / span, math.dist(p0, p1) / span
    frame_cut = False
    vertices = []
    if chord_sides:
        step = math.tau / chord_sides
        # Angle of the first chord vertex in the (across, along) basis.
        phase = math.remainder(math.atan2(u, v), step)
        if abs(phase) < 1e-12:
            phase = 0.
        angles = _facet_angles(sides, chord_sides, 2 * radius / diameter, cutback / radius, phase)
        sides = len(angles)
    for (x, y, z), sign, cross_radius, fitted in ((p0, 1, cross_radii[0], cut[0]), (p1, -1, cross_radii[1], cut[1])):
        for i in range(sides):
            angle = angles[i] if chord_sides else math.tau * i / sides
            across = diameter / 2 * math.cos(angle)
            if not fitted:
                along = 0.0
            elif chord_sides:
                # Intersect the generator with a flat chord facet.
                normal = math.acos(max(-1., min(1., across / radius)))
                shift = sign * phase
                mid = (math.floor((normal - shift) / step) + .5) * step + shift
                reach = (radius * math.cos(step / 2) - across * math.cos(mid)) / math.sin(mid)
                along = sign * max(cutback, reach)
            else:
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


def bar_hole_centre(series: Series) -> tuple[float, float]:
    """Upper right bore in mm, across and along the bar before rotating a horizontal pair."""
    y = series.bolt_centres.value / 2
    z = (series.bolt_centres_vertical or series.bolt_centres).value / 2
    return (z, y) if series.end_plate_bars == "top-bottom" else (y, z)


def _bar_half(span: Span, inner: float, outer: float, height: float, cut: float,
              centre: tuple[float, float], radius: float, sy: int, sz: int, axis: int = 0) -> MeshData:
    """One half of a vertical plate, from the midline to the chamfer, with one bolt hole.

    The plate is across `axis`. `inner`, `outer` and `sy` are along the first of the other two axes, `height` and `sz`
    along the second.
    """
    outline = ((inner, 0), (outer, 0), (outer, height - cut), (outer - cut, height), (inner, height))
    # Join each corner to the bore along a radius. Split the intervening arcs so
    # no edge of the hole spans more than 15 degrees, even on narrow plates.
    cy, cz = centre
    edge, bore = [], []
    for a, b in zip(outline, outline[1:] + outline[:1]):
        start = math.atan2(a[1] - cz, a[0] - cy)
        stop = math.atan2(b[1] - cz, b[0] - cy)
        sweep = (stop - start) % math.tau
        count = math.ceil(sweep / (math.tau / 24))
        for i in range(count):
            angle = start + sweep * i / count
            du, dv = math.cos(angle), math.sin(angle)
            # Intersection of the ray with this straight edge.
            dy, dz = b[0] - a[0], b[1] - a[1]
            scale = ((a[0] - cy) * dz - (a[1] - cz) * dy) / (du * dz - dv * dy)
            edge.append((sy * (cy + scale * du), sz * (cz + scale * dv)))
            bore.append((sy * (cy + radius * du), sz * (cz + radius * dv)))
    if sy != sz:
        edge.reverse()
        bore.reverse()
    return sleeve(axis, span, edge, bore)


def _four_hole_bar(span, inner, outer, height, cut, centre, offset, radius, side, *, reach=0., opening=0.):
    """One continuous four-hole bar, optionally turned back along its inside edge."""
    cy, cz = centre
    split = (cz + offset) / 2
    vertices, faces = {}, []

    def face(*points):
        indices = tuple(vertices.setdefault((x, side * u, v), len(vertices)) for x, (u, v) in points)
        faces.append(indices if side > 0 else indices[::-1])

    start, end = span
    if reach:
        # Leave a strip one plate thickness wide for the bent lip. The
        # return stops at the inner tangents of the two vertical posts.
        edge = inner
        inner += end - start
        root = end if reach > 0 else start
        for depth, length, v in ((start, end, height), (*sorted((root, root + reach)), opening)):
            for sign in (-1, 1):
                corners = [(x, (u, sign * v)) for x, u in
                           ((depth, edge), (length, edge), (length, inner), (depth, inner))]
                face(*corners[::sign])

    for sign in (-1, 1):
        for lo, hi, axis in ((0., split, offset), (split, height, cz)):
            # In the bar plane, each hole sees all corners of its convex cell.
            shoulder = height - cut
            corners = [(inner, lo), (outer - max(0., lo - shoulder), lo)]
            if lo < shoulder < hi:
                corners.append((outer, shoulder))
            corners.extend(((outer - max(0., hi - shoulder), hi), (inner, hi)))
            if reach and lo < opening < hi:
                corners.append((inner, opening))
            corners = [(u, sign * v) for u, v in corners][::sign]
            axis *= sign
            arcs = []
            for a, b in zip(corners, corners[1:] + corners[:1]):
                # Omit the common edges at the midline and between the two pitches.
                if reach and a[0] == b[0] == inner:
                    # Follow the section around the lip instead of closing
                    # the bar and adding a second solid against its back.
                    path = [(start, inner), (start, edge), (end, edge), (end, inner)]
                    if max(abs(a[1]), abs(b[1])) <= opening:
                        tip = [(root + reach, edge), (root + reach, inner)]
                        if reach > 0:
                            path[-1:-1] = tip
                        else:
                            path[1:1] = tip[::-1]
                    for (x, u), (y, v) in zip(path, path[1:]):
                        face((x, (u, a[1])), (x, (u, b[1])), (y, (v, b[1])), (y, (v, a[1])))
                elif a[1] != b[1] or abs(a[1]) == height:
                    face((start, a), (start, b), (end, b), (end, a))
                angle = math.atan2(a[1] - axis, a[0] - cy)
                sweep = (math.atan2(b[1] - axis, b[0] - cy) - angle) % math.tau
                steps = math.ceil(sweep / (math.tau / 64))
                for i in range(steps):
                    t = angle + sweep * i / steps
                    u, v = math.cos(t), math.sin(t)
                    # Fan each arc to the corner farther along its radius. A fan
                    # spanning the entire edge can fold back across the opening.
                    toward_b = (b[0] - a[0]) * u + (b[1] - a[1]) * v > 0
                    corner = b if i and toward_b else a
                    arcs.append((corner, (cy + radius * u, axis + radius * v)))
            for (a, p), (b, q) in zip(arcs, arcs[1:] + arcs[:1]):
                face((start, p), (end, p), (end, q), (start, q))
                cap = (a, b, q, p) if a != b else (a, q, p)
                face(*((end, pt) for pt in cap))
                face(*((start, pt) for pt in reversed(cap)))
    return MeshData(tuple(vertices), tuple(faces))


def horizontal_bars(series: Series, length: float, half_width: float, rise: float) -> Iterator[MeshData]:
    """Two four-hole bars per end on a fully round frame."""
    thick = series.end_plate.value / 1000
    outer = rise + series.chord_od.value / 2000 - series.end_plate_inset.value / 1000
    inner = outer - series.end_plate_bar.value / 1000
    half = series.end_plate_height.value / 2000
    cut = series.end_plate_chamfer.value / 1000
    centre = tuple(mm / 1000 for mm in bar_hole_centre(series))
    offset = series.bolt_centres_inner.value / 2000
    radius = series.bolt_hole.value / 2000
    opening = half_width - series.cross_od.value / 2000
    reach = series.end_plate_return.value / 1000 if series.end_plate_return else 0.
    for span, depth in (((0., thick), reach), ((length - thick, length), -reach)):
        for side in (-1, 1):
            part = _four_hole_bar(span, inner, outer, half, cut, centre, offset, radius, side,
                                  reach=depth, opening=opening)
            yield MeshData(tuple((x, -v, u) for x, u, v in part.vertices), part.faces)


def _member(span: Span, half: float, axis: float, radius: float, width: float,
            outside: bool, side: int, vertical: bool, setback: float = 0.) -> MeshData:
    """A rectangular frame member across a pair of chords, trimmed around each chord."""
    high = radius - setback if outside else width / 2
    profile = []
    if setback:
        # The two lips can meet the chord partway along different flats.
        # Split at every intervening vertex to keep the entire seat on
        # the polygon, including the steep cuts near the outer lip.
        step = math.tau / SETBACK_CHORD_SIDES
        stops = [radius * math.cos(i * step) for i in range(1, SETBACK_CHORD_SIDES // 2)]
        for d in [high, *(t for t in stops if high - width + 1e-12 < t < high - 1e-12), high - width]:
            angle = (math.floor(math.acos(d / radius) / step) + .5) * step
            reach = (radius * math.cos(step / 2) - d * math.cos(angle)) / math.sin(angle)
            profile.append((half - reach, side * (axis + d)))
    else:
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


def _sloped_member(span, half, axis, width, wall, cut, side, vertical, *, cutback=0.):
    """Keep both sloped ends clear of the chords and respect the measured outside cut."""
    slope = cut / width
    # The support line along - slope * across touches a vertex of the
    # open chord. Use that same plane for both the rim and the bore.
    reach = max(width * (math.cos(a) + slope * math.sin(a))
                for a in (i * math.tau / SLOPED_CHORD_SIDES for i in range(SLOPED_CHORD_SIDES // 4 + 1)))

    reach = max(reach, cut + cutback)

    def rectangle(inset):
        a, b = span[0] + inset, span[1] - inset
        return ((a, inset), (b, inset), (b, width - inset), (a, width - inset))

    tube = sleeve(1, (-half, half), rectangle(0.), rectangle(wall))
    vertices = []
    for x, end, offset in tube.vertices:
        along = math.copysign(half - reach + slope * offset, end)
        across = side * (axis + offset)
        vertices.append((x, across, along) if vertical else (x, along, across))
    faces = tube.faces
    if (side < 0) != vertical:
        faces = tuple(face[::-1] for face in faces)
    return MeshData(tuple(vertices), faces)


def _rolled_bar(span, inner, outer, height, cut, centre, radius, side, edge, mouth, *, bevel=False):
    """One bar with two bolt holes. Only the mating face has rounded edges."""
    vertices, faces, indices = [], [], {}
    front, back = span if span[0] == 0 else span[::-1]
    direction = 1 if front == 0 else -1
    sides = 64
    eighth = sides // 8

    def point(depth, y, z):
        pos = front + direction * depth, side * y, sign * z
        # Join the halves at z = 0 without an internal face.
        if pos not in indices:
            indices[pos] = len(vertices)
            vertices.append(pos)
        return indices[pos]

    def face(*loop, reverse=False):
        faces.append(loop[::-1] if (direction * side * sign < 0) != reverse else loop)

    def outline(x, d):
        # Parallel offsets of the four straight edges and the 45 degree cut.
        offset = (math.sqrt(2) - 1) * d
        return (point(x, inner + d, 0), point(x, outer - d, 0),
                point(x, outer - d, height - cut - offset),
                point(x, outer - cut - offset, height - d), point(x, inner + d, height - d))

    def bore(x, d):
        return tuple(point(x, centre[0] + (radius + d) * math.cos(a), centre[1] + (radius + d) * math.sin(a))
                     for a in (i * math.tau / sides for i in range(sides)))

    def cap(border, hole, front_face):
        # At each edge's outward normal the matching point on the bore
        # makes one triangle. Fan each remaining arc to the common corner.
        previous = -4 * eighth
        for i, normal in enumerate((-2, 0, 1, 2, 4)):
            end = normal * eighth
            face(border[i], border[(i + 1) % 5], hole[end], reverse=front_face)
            for j in range(previous, end):
                face(border[i], hole[j + 1], hole[j], reverse=front_face)
            previous = end

    def skin(profile, r, inward):
        last = profile(abs(back - front), 0.)
        base = last
        # A 45 degree countersink runs straight between the two tangent rings.
        steps = 1 if inward and bevel else 12
        for i in range(steps + 1):
            a = i * math.pi / (2 * steps)
            ring = profile(r * (1 - math.sin(a)), r * (1 - math.cos(a)))
            # The edge at z = 0 lies inside the complete bar.
            for j in range(0 if inward else 1, len(last)):
                k = (j + 1) % len(last)
                face(last[j], ring[j], ring[k], last[k], reverse=inward)
            last = ring
        return base, last

    for sign in (-1, 1):
        rear, rim = skin(outline, edge, False)
        through, lip = skin(bore, mouth, True)
        cap(rear, through, False)
        cap(rim, lip, True)
    return MeshData(tuple(vertices), tuple(faces))


def _rounded_return(root, tip, lo, hi, rise, radius):
    """Extrude the return with two quarter rounds meeting at a flat or a half circle."""
    sign = 1 if tip > root else -1
    centre = tip - sign * radius
    profile = [(root, lo)]
    for side, y in ((-1, lo + radius), (1, hi - radius)):
        start = 1 if side > 0 and math.isclose(hi - lo, 2 * radius) else 0
        for i in range(start, 13):
            angle = (i - 12 if side < 0 else i) * math.pi / 24
            profile.append((centre + sign * radius * math.cos(angle), y + radius * math.sin(angle)))
    profile.append((root, hi))
    if sign < 0:
        profile.reverse()
    n = len(profile)
    vertices = tuple((x, y, z) for z in (-rise, rise) for x, y in profile)
    faces = [tuple(reversed(range(n))), tuple(range(n, 2 * n))]
    for i in range(n):
        j = (i + 1) % n
        faces.append((i, j, j + n, i + n))
    return MeshData(vertices, tuple(faces))


def inset_ends(product: Product, length: float, y: float, z: float) -> Iterator[MeshData]:
    """Build the end in bar-local coordinates, then orient it about the truss axis."""
    series = effective_series(product)
    if series.end_plate_bars == CLIPPED_CORNERS:
        from .corner_box import corner_plates

        thick = series.end_plate.value / 1000
        depth = series.end_frame_depth.value / 1000
        width = series.end_frame_width.value / 1000
        wall = series.end_frame_wall.value / 1000
        cut = series.end_frame_cut.value / 1000
        overhang = width - series.end_plate_inset.value / 1000
        seat = ((0., 0.), (series.end_plate_return.value / 1000, 0.))
        for x, direction in ((0., 1), (length, -1)):
            frame = (thick, thick + depth) if x == 0 else (x - thick - depth, x - thick)
            for side in (-1, 1):
                for vertical in (False, True):
                    yield _sloped_member(frame, y, z, width, wall, cut, side, vertical)
            yield from corner_plates(product, x, direction, y, seat, overhang)
    elif series.end_plate_bars == "top-bottom":
        for part in _vertical_ends(product, length, z, y):
            yield MeshData(tuple((x, -v, u) for x, u, v in part.vertices), part.faces)
    else:
        yield from _vertical_ends(product, length, y, z)


def _vertical_ends(product: Product, length: float, y: float, z: float) -> Iterator[MeshData]:
    """Two inset bars, optional rear flanges and four frame members at each end."""
    series = effective_series(product)
    radius = series.chord_od.value / 2000
    depth = series.end_frame_depth.value / 1000
    width = series.end_frame_width.value / 1000
    outside = series.end_frame_alignment == "outside"
    setback = series.end_frame_setback.value / 1000 if series.end_frame_setback else 0.
    thick = series.end_plate.value / 1000
    outer = y + radius - series.end_plate_inset.value / 1000
    inner = outer - series.end_plate_bar.value / 1000
    height = series.end_plate_height.value / 2000
    cut = (product.plate_corner_cut or series.end_plate_chamfer).value / 1000
    cy, cz = bar_hole_centre(series)
    centre = cy / 1000, cz / 1000
    hole = series.bolt_hole.value / 2000
    reach = series.end_plate_return.value / 1000 if series.end_plate_return else 0.0
    rise = min(height, z + radius - width if outside else z - width / 2)
    if series.end_plate_return_height is not None:
        rise = series.end_plate_return_height.value / 2000
    for start, end in ((0.0, thick), (length - thick, length)):
        frame = (end, end + depth) if start == 0 else (start - depth, start)
        x0, x1 = (end, end + reach) if start == 0 else (start - reach, start)
        for side in (-1, 1):
            for half, axis, vertical in ((y, z, False), (z, y, True)):
                if series.end_frame_wall:
                    yield _sloped_member(frame, half, axis, width, series.end_frame_wall.value / 1000,
                                         series.end_frame_cut.value / 1000, side, vertical,
                                         cutback=product.frame_cutback.value / 1000 if series.stack_plate else 0.)
                else:
                    yield _member(frame, half, axis, radius, width, outside, side, vertical, setback)
            if reach:
                lo, hi = sorted((side * inner, side * (inner + thick)))
                if product.plate_return_radius:
                    root, tip = (x0, x1) if start == 0 else (x1, x0)
                    yield _rounded_return(root, tip, lo, hi, rise, product.plate_return_radius.value / 1000)
                else:
                    yield box((x0, lo, -rise), (x1, hi, rise))
            if series.bolt_centres_inner:
                yield _four_hole_bar((start, end), inner, outer, height, cut, centre,
                                     series.bolt_centres_inner.value / 2000, hole, side)
            elif product.plate_edge_radius:
                mouth = product.bolt_edge_bevel or product.bolt_edge_radius
                yield _rolled_bar((start, end), inner, outer, height, cut, centre, hole, side,
                                  product.plate_edge_radius.value / 1000, mouth.value / 1000,
                                  bevel=product.bolt_edge_bevel is not None)
            else:
                for sign in (-1, 1):
                    yield _bar_half((start, end), inner, outer, height, cut, centre, hole, side, sign)


def framed_block(series: Series, reach: list[Span], ways: set[tuple[int, int]]) -> Iterator[MeshData]:
    """A block with chamfered plates, its through tubes along x.

    `reach` is where the block begins and ends on each axis, and `ways` holds the axis and the side, -1 or 1, of
    each way. Four open tubes run along x; a frame stands behind each of their ends. A way has two upright bars,
    side by side along x on a side of the block along the tubes, each with a leg behind its inner edge.
    """
    radius = series.chord_od.value / 2000
    wall = series.chord_wall.value / 1000
    thick = series.end_plate.value / 1000
    depth = (series.block_frame_depth or series.end_frame_depth).value / 1000
    width = (series.block_frame_width or series.end_frame_width).value / 1000
    outside = series.end_frame_alignment == "outside"
    outer = series.width.value / 2000 - series.end_plate_inset.value / 1000
    if series.cross_section_reference == "centres":
        outer += radius
    inner = outer - series.end_plate_bar.value / 1000
    height = series.end_plate_height.value / 2000
    end_cut = (series.block_end_chamfer or series.end_plate_chamfer).value / 1000
    side_cut = series.end_plate_chamfer.value / 1000
    back = series.end_plate_return.value / 1000
    centre = series.bolt_centres.value / 2000
    holes = (centre, centre), series.bolt_hole.value / 2000

    # The boxes of the tubes on y and z: behind the plate of a way, and at the face of a side without one.
    stand = {a: (reach[a][0] + thick * ((a, -1) in ways), reach[a][1] - thick * ((a, 1) in ways)) for a in (1, 2)}
    centres = {a: (low + radius, high - radius) for a, (low, high) in stand.items()}
    for u in centres[1]:
        for v in centres[2]:
            yield open_chord(u, v, reach[0][1], radius, wall, start=reach[0][0])

    # A side that a rounded size leaves a little short of the section moves its tubes in, and the bars go with them.
    section = {1: series.width.value, 2: series.height.value}
    short = {}
    for a, figure in section.items():
        half = figure / 2000 + (radius if series.cross_section_reference == "centres" else 0.0)
        by = half - min(-stand[a][0], stand[a][1])
        # More than the noise of the arithmetic.
        short[a] = by if by > 1e-9 else 0.0

    middle = (0.0, sum(centres[1]) / 2, sum(centres[2]) / 2)
    half_y, half_z = ((high - low) / 2 for low, high in (centres[1], centres[2]))
    # How far from the middle of the tubes a leg on an end side reaches: to the members across.
    rise = half_z + radius - width if outside else half_z - width / 2
    for end in (-1, 1):
        face = reach[0][end > 0]
        behind = face - end * thick
        frame = tuple(sorted((behind, behind - end * depth)))
        for side in (-1, 1):
            for member in (_member(frame, half_y, half_z, radius, width, outside, side, False),
                           _member(frame, half_z, half_y, radius, width, outside, side, True)):
                yield MeshData(tuple(tuple(c + o for c, o in zip(v, middle)) for v in member.vertices), member.faces)
        if (0, end) not in ways:
            continue
        x0, x1 = sorted((behind, behind - end * back))
        top = height - short[2]
        for side in (-1, 1):
            y0, y1 = sorted((side * (inner - short[1]), side * (inner - short[1] + thick)))
            yield box((x0, y0, max(-top, middle[2] - rise)), (x1, y1, min(top, middle[2] + rise)))
            for sign in (-1, 1):
                yield _bar_half(tuple(sorted((behind, face))), inner - short[1], outer - short[1], top, end_cut,
                                *holes, side, sign)

    for axis in (1, 2):
        for end in (-1, 1):
            if (axis, end) not in ways:
                continue
            behind = stand[axis][end > 0]
            span = tuple(sorted((behind, reach[axis][end > 0])))
            # The bars' height runs along the other axis across.
            top = height - short[3 - axis]
            for side in (-1, 1):
                for sign in (-1, 1):
                    yield _bar_half(span, inner, outer, top, side_cut, *holes, side, sign, axis)
                lip = tuple(sorted((side * inner, side * (inner + thick))))
                yield _cut_leg(axis, lip, behind, end, back, radius, centres[3 - axis], top)


def _cut_leg(
    axis: int, span: Span, behind: float, end: int, deep: float, radius: float, tubes: Span, height: float
) -> MeshData:
    """The leg behind a bar across `axis` (1 or 2), between the places `span` on x.

    It runs from the plate's back at `behind`, on the side `end` of the block, `deep` into the block. On the other
    axis it runs between the two open chords whose centres are at `tubes`, up to `height` from the middle at most.
    Its ends are cut to the flat sides of the chords, so that the two touch.
    """
    step = math.tau / OPEN_SIDES

    def half(depth: float) -> float:
        """Half the width of a chord's section, `depth` from its centre towards the plate."""
        if abs(depth) >= radius:
            return 0.0
        i = int(math.acos(depth / radius) / step)
        near, far = radius * math.cos(i * step), radius * math.cos((i + 1) * step)
        share = (near - depth) / (near - far)
        return radius * (math.sin(i * step) + share * (math.sin((i + 1) * step) - math.sin(i * step)))

    last = radius - deep
    corners = (radius * math.cos(i * step) for i in range(OPEN_SIDES // 2 + 1))
    depths = [*(d for d in corners if d > last + 1e-9), last]
    centre = behind - end * radius
    profile = [(centre + end * d, tubes[0] + half(d)) for d in depths]
    profile += [(centre + end * d, tubes[1] - half(d)) for d in reversed(depths)]
    profile = clip_outline(tuple(profile), ((-math.inf, math.inf), (-height, height)))
    # The outline of a part across x is in (y, z), counterclockwise.
    if axis == 2:
        profile = tuple((v, n) for n, v in profile)
    if sum(a[0] * b[1] - b[0] * a[1] for a, b in zip(profile, profile[1:] + profile[:1])) < 0:
        profile = profile[::-1]
    return plate_part(0, span, profile)


# A convex prism that a brace ends on: its outline in (x, z), counterclockwise, and where it stands on y.
Strip = tuple[tuple[tuple[float, float], ...], Span]


def side_brace(series: Series, low: float, high: float, across: float, tubes: Span) -> MeshData:
    """A brace in a long side of a block whose through tubes, along x, stand at `across` on y and at `tubes` on z.

    Its centre line meets the lower tube's at `low` on x and the upper one's at `high`, both in metres. Both ends are
    cut to the outside of the tubes.
    """
    return fitted_tube((low, across, tubes[0]), (high, across, tubes[1]), series.brace_od.value / 1000, BRACE_SIDES,
                       series.chord_od.value / 2000)


def inside_stretch(p: Vec3, q: Vec3, outline: tuple[tuple[float, float], ...]) -> tuple[float, float] | None:
    """The shares of the way from `p` to `q` between which a line is inside `outline`, in (x, z), or None.

    The outline is convex and counterclockwise.
    """
    low, high = -math.inf, math.inf
    for (u, v), (w, t) in zip(outline, outline[1:] + outline[:1]):
        # How far inside this edge the line is at `p`, and how that changes on the way, both times the edge's length.
        inside = (w - u) * (p[2] - v) - (t - v) * (p[0] - u)
        gain = (w - u) * (q[2] - p[2]) - (t - v) * (q[0] - p[0])
        if abs(gain) < 1e-12:
            if inside <= 0:
                return None
        elif gain > 0:
            low = max(low, -inside / gain)
        else:
            high = min(high, -inside / gain)
    low, high = max(low, 0.0), min(high, 1.0)
    return (low, high) if high - low > 1e-9 else None


def brace_lines(part: MeshData) -> list[tuple[Vec3, Vec3]]:
    """The lines along a brace as `side_brace` makes it, from its lower end to its upper one."""
    return list(zip(part.vertices[:BRACE_SIDES], part.vertices[BRACE_SIDES:]))


def coped_brace(part: MeshData, strips: list[Strip], side: int) -> list[MeshData]:
    """The brace `part` of the side `side`, -1 or 1 on y, ending on the strips that reach into it from that side.

    The strips stand from the plate of the side in to one depth, `edge`. What of the brace is deeper than that
    still reaches the tubes. What is between `edge` and the plate ends on the strips instead, at its lower end on
    one that lies in the lower half of its way and at its upper end on one in the upper half; what of it lies
    between a strip and a tube is left out. A brace that no strip meets is left as it is.
    """
    if not strips:
        return [part]
    edge = min(span[0] for _, span in strips) if side > 0 else max(span[1] for _, span in strips)
    lines = brace_lines(part)
    # The lines in pairs at the same y, from the one nearest +y to the one furthest from it.
    levels = [(lines[i], lines[-i % BRACE_SIDES]) for i in range(BRACE_SIDES // 2 + 1)]
    ys = [level[0][0][1] for level in levels]
    if not any(side * (y - edge) > 1e-9 for y in ys):
        return [part]
    if not any(inside_stretch(p, q, outline) for level in levels for p, q in level
               if side * (p[1] - edge) > -1e-9 for outline, _ in strips):
        return [part]
    # Split the section at `edge`, on a pair of lines that are there or on new ones between two pairs.
    above = [level for level, y in zip(levels, ys) if y > edge + 1e-9]
    below = [level for level, y in zip(levels, ys) if y < edge - 1e-9]
    cut = [level for level, y in zip(levels, ys) if abs(y - edge) <= 1e-9]
    if not cut and above and below:
        share = (above[-1][0][0][1] - edge) / (above[-1][0][0][1] - below[0][0][0][1])
        cut = [tuple(tuple(tuple(a + share * (b - a) for a, b in zip(one[end], two[end])) for end in (0, 1))
                     for one, two in zip(above[-1], below[0]))]
    halves = ((above + cut, side > 0), (cut + below, side < 0))
    return [_half_brace(half, strips if coped else []) for half, coped in halves if len(half) > 1]


def _half_brace(levels: list, strips: list[Strip]) -> MeshData:
    """A closed part of the lines of `levels`, each pair at one y, ending on `strips`."""
    def ended(p: Vec3, q: Vec3) -> tuple[Vec3, Vec3]:
        start, stop = 0.0, 1.0
        for outline, _ in strips:
            stretch = inside_stretch(p, q, outline)
            if stretch is None:
                continue
            if sum(stretch) < 1:
                start = max(start, stretch[1])
            else:
                stop = min(stop, stretch[0])
        return tuple(tuple(a + share * (b - a) for a, b in zip(p, q)) for share in (start, stop))

    # Once round: along one side of the section and back along the other. A pair that is one line counts once.
    single = [math.dist(first[0], second[0]) < 1e-9 for first, second in levels]
    ring = [ended(*first) for first, _ in levels]
    back = [None] * len(levels)
    for j in reversed(range(len(levels))):
        if single[j]:
            back[j] = j
        else:
            back[j] = len(ring)
            ring.append(ended(*levels[j][1]))
    n = len(ring)
    vertices = tuple(p for p, _ in ring) + tuple(q for _, q in ring)
    faces = [(i, (i + 1) % n, (i + 1) % n + n, i + n) for i in range(n)]
    for j in range(len(levels) - 1):
        strip = tuple(dict.fromkeys((j, j + 1, back[j + 1], back[j])))
        faces.extend((strip[::-1], tuple(k + n for k in strip)))
    return MeshData(vertices, tuple(faces))
