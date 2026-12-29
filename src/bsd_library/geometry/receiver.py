"""Hollow chords with welded conical receivers. No loose connector or pin."""

import math

from ..model import Series
from .insert_cap import slotted_cap_band, split_pin
from .mesh import MeshData

CHORD_SIDES = 48
INSERT_MARGIN_MM = 0.35
INSERT_SETBACK_MM = 0.15
_STEP = math.tau / CHORD_SIDES
_QUARTER = CHORD_SIDES // 4


def _pin_radius(radius, angle, outer, large, small, outside):
    """Intersect a conical pin with a cylindrical wall at one angle around the pin.

    At distance s along the radial pin axis, the pin radius p = mid + slope*s.
    On the wall, s² + (p*sin(angle))² = radius². The two roots select the
    outward entry and the exit facing the centre of the section.
    """
    mid = (large + small) / 2
    slope = (large - small) / (2 * outer)
    sine = math.sin(angle)
    a = 1 + (slope * sine) ** 2
    delta = slope * math.sqrt(a * radius ** 2 - (mid * sine) ** 2)
    return (mid + (delta if outside else -delta)) / a


def simple_receiver_chord(series: Series, length: float, y: float, z: float) -> MeshData:
    """Solid four-sided chord with both full-size collars and no internal caps."""
    depth = series.receiver_length.value / 1000
    outer, radius = series.receiver_od.value / 2000, series.chord_od.value / 2000
    profile = ((0, outer), (depth, outer), (depth, radius), (length - depth, radius),
               (length - depth, outer), (length, outer))
    vertices = tuple((x, y + dy, z + dz) for x, r in profile for dy, dz in ((r, 0), (0, r), (-r, 0), (0, -r)))
    faces = [(3, 2, 1, 0)]
    for start in range(0, len(vertices) - 4, 4):
        for i in range(4):
            a, b = start + i, start + (i + 1) % 4
            faces.append((a, b, b + 4, a + 4))
    faces.append(tuple(range(len(vertices) - 4, len(vertices))))
    return MeshData(vertices, tuple(faces))


def _cap_band(first, last, axis, radius, offset, cap, point, faces):
    """Join two chord rings around a circular insert cap in the outer tangent plane.

    The cap and tube share both tips on the line of tangency. Split the
    circular sides at every chord facet so the tube keeps its original flats.
    """
    def vertex(x, along, across):
        return point(x, math.hypot(along, across), axis * _STEP + math.atan2(across, along))

    left = vertex(offset - cap, radius, 0)
    right = vertex(offset + cap, radius, 0)
    # Work from the centre of the cap towards each side. At a given
    # transverse position the tube lies on the plane of a single facet.
    samples = [cap * math.sin(i * _STEP) for i in range(1, _QUARTER)]
    count = 1 + math.floor(math.asin(cap / radius) / _STEP + 1e-10)
    for side in (-1, 1):
        def face(*indices):
            loop = tuple(dict.fromkeys(indices))
            if len(loop) >= 3:
                faces.append(loop if side > 0 else loop[::-1])

        a, b, c, d = left, right, left, right
        for i in range(count):
            j = (axis + side * i) % CHORD_SIDES
            k = (j + side) % CHORD_SIDES
            lo = radius * math.sin(i * _STEP)
            hi = min(cap, radius * math.sin((i + 1) * _STEP))
            if cap - hi < 1e-12:
                hi = cap
            # Each fan starts at the outer edge of the facet. This keeps
            # the triangles outside the circle even near the tangent.
            face(first[j], first[k], a)
            face(b, last[k], last[j])
            mid = (i + .5) * _STEP
            stops = [t for t in samples if lo + 1e-9 < t < hi - 1e-9]
            if hi > lo + 1e-12:
                stops.append(hi)
            for t in stops:
                h = (radius * math.cos(_STEP / 2) - t * math.sin(mid)) / math.cos(mid)
                dx = math.sqrt(max(0, cap * cap - t * t))
                u = vertex(offset - dx, h, side * t)
                v = vertex(offset + dx, h, side * t) if dx else u
                w = vertex(offset - dx, radius, side * t)
                r = vertex(offset + dx, radius, side * t) if dx else w
                face(a, first[k], u)
                face(b, v, last[k])
                face(a, u, w, c)
                face(d, r, v, b)
                face(c, w, r, d)
                a, b, c, d = u, v, w, r
        face(a, first[k], last[k])

    for i in range(axis + count, axis - count + CHORD_SIDES):
        j, k = i % CHORD_SIDES, (i + 1) % CHORD_SIDES
        faces.append((first[j], first[k], last[k], last[j]))


def receiver_chord(series: Series, length: float, y: float, z: float, cap_layout: str | None = None,
                   slot: tuple[float, float, float] | None = None,
                   insert_pin: tuple[float, float] | None = None) -> MeshData:
    """One continuous hollow wall with the larger pin opening facing outwards."""
    radius = series.chord_od.value / 2000
    inside = radius - series.chord_wall.value / 1000
    outer = series.receiver_od.value / 2000
    mouth = series.receiver_bore.value / 2000
    depth = series.receiver_length.value / 1000
    centre = series.pin_offset.value / 1000
    large, small = series.pin_hole.value / 2000, series.pin_exit.value / 2000
    outside_profile = [(x / 1000, r / 1000) for x, r in series.receiver_outer_profile]
    inside_profile = [(x / 1000, r / 1000) for x, r in series.receiver_inner_profile]
    if series.pin_layout == "top-vertical" and z > 0:
        phase = math.pi / 2
    elif series.pin_layout in ("top-vertical", "horizontal"):
        phase = 0 if y > 0 else math.pi
    elif series.pin_layout == "upper-diagonal":
        # The wide opening faces up and out on both levels.
        phase = math.atan2(1, math.copysign(1, y))
    else:
        phase = math.atan2(math.copysign(1, z), math.copysign(1, y))
    vertices, faces = [], []

    def bridge(first, second):
        for i in range(len(first)):
            j = (i + 1) % len(first)
            faces.append((first[i], first[j], second[j], second[i]))

    # Without measured profiles, estimate the identification bands and weld bevel.
    # Limit the relief to the available wall.
    relief = min(outer / 75, (outer - mouth) / 4)
    bevel = min(depth / 20, (outer - mouth) / 2, radius - inside, (length - 2 * depth) / 4)
    neck = max(outer - bevel, min(inside, outer - relief))
    pin_band = outer - relief if series.receiver_rings == 2 else outer
    margin = min(depth / 80, (centre - large - 0.35 * depth) / 2, (0.9 * depth - centre - large) / 2)
    if outside_profile:
        # The flat land at the pin can be wider than the bore behind a step.
        pin_band = outer
        pin_bore = next(r for x, r in inside_profile if x >= centre)
        margin = depth / 200
    start, stop = centre - large - margin, centre + large + margin

    def bore(x):
        if outside_profile:
            return pin_bore
        # The hidden taper is estimated. Its throat is five sixths of the mouth.
        return mouth * (1 - x / (6 * depth))

    def end(sign):
        def point(x, r, angle):
            a = phase + angle
            vertices.append((x if sign == 1 else length - x, y + r * math.cos(a), z + r * math.sin(a)))
            return len(vertices) - 1

        def ring(x, r):
            return [point(x, r, i * _STEP) for i in range(CHORD_SIDES)]

        def chord_wall(start_ring):
            if cap_layout is None:
                return start_ring
            offset = series.insert_cap_offset.value / 1000
            cap = series.insert_cap_diameter.value / 2000
            vertical = ((cap_layout == "negative-y-vertical" and y < 0)
                        or (cap_layout == "top-vertical" and z > 0))
            angle = math.copysign(math.pi / 2, z) if vertical else (0 if y > 0 else math.pi)
            axis = round((angle - phase) / _STEP)
            end_ring = ring(min(offset + 2 * cap, (offset + cap + length / 2) / 2), radius)
            if slot:
                slotted_cap_band(start_ring, end_ring, axis, radius, offset, cap, slot, point, faces)
            else:
                _cap_band(start_ring, end_ring, axis, radius, offset, cap, point, faces)
            return end_ring

        def profile(*places):
            rings = [ring(x, r) for x, r in places]
            for a, b in zip(rings, rings[1:]):
                bridge(a, b)
            return rings[0], rings[-1]

        def pierced_surface(size, start, stop, centre, large, small, tapered):
            """Replace two patches of cylinder (or cone) with annuli around the pin."""
            # Divide the band at the pin axis. The two holes face opposite ways.
            half = _QUARTER // 2
            # The centres of the windows are empty. Only make vertices on the sides.
            middle = {i % CHORD_SIDES: point(centre, size(centre), i * _STEP)
                      for lo in (half, half + 2 * _QUARTER) for i in range(lo, lo + _QUARTER + 1)}
            rows = [ring(start, size(start)), middle, ring(stop, size(stop))]
            holes = []
            for axis, nominal in ((0, large), (2 * _QUARTER, small)):
                lo, hi = axis - half, axis + half
                for a, b in zip(rows, rows[1:]):
                    for i in range(hi, hi + _QUARTER):
                        j = (i + 1) % CHORD_SIDES
                        faces.append((a[i], a[j], b[j], b[i]))

                # Travel around a 90 degree window, then around the same pin
                # circle on the curved wall. Its tangential coordinate is r sin(theta).
                border = [(start, i) for i in range(lo, hi + 1)] + [(centre, hi)]
                border += [(stop, i) for i in range(hi, lo - 1, -1)] + [(centre, lo)]
                grid = {start: rows[0], centre: middle, stop: rows[2]}
                window = [grid[x][i % CHORD_SIDES] for x, i in border]
                # Subdivide in angle as well as x. A single flat span from
                # the corners to the hole would cut deep into the cylinder.
                targets = []
                for i in range(len(window)):
                    a = math.tau * (i - half) / len(window)
                    hole = nominal
                    if tapered:
                        hole = _pin_radius(size(centre), a, outer, large, small, axis == 0)
                    target = centre - hole * math.cos(a)
                    targets.append((target, math.asin(hole * math.sin(a) / size(target))))
                for step in range(1, half + 1):
                    t = step / half
                    rim = []
                    for (x0, index), (target, angle) in zip(border, targets):
                        x = x0 + t * (target - x0)
                        theta = (1 - t) * index * _STEP + t * (axis * _STEP + angle)
                        rim.append(point(x, size(x), theta))
                    bridge(window, rim)
                    window = rim
                holes.append(window)
            return rows[0], rows[-1], holes

        def pierced_band(od_radius, inner_radius, *window):
            first, last, entries = pierced_surface(lambda x: od_radius, *window)
            cut = len(faces)
            front, rear, exits = pierced_surface(inner_radius, *window)
            faces[cut:] = [face[::-1] for face in faces[cut:]]
            for entry, exit_rim in zip(entries, exits):
                bridge(entry, exit_rim)
            return first, last, front, rear

        outer_start, outer_stop, inner_start, inner_stop = pierced_band(
            pin_band, bore, start, stop, centre, large, small, bool(outside_profile))

        if outside_profile:
            # Walk the inner surface towards the face, across the rim and
            # along the outside. The two pin windows interrupt both paths.
            front = [(x, r) for x, r in reversed(inside_profile) if x < start]
            front += [(x, r) for x, r in outside_profile if x < start]
            rim, edge = profile(*front)
            bridge(inner_start, rim)
            bridge(edge, outer_start)
            step, outside = profile(*[(x, r) for x, r in outside_profile if x > stop], (depth, radius))
            bridge(outer_stop, step)
            # Follow the bore through the insert to its back face. The
            # buried shank and chord share one wall.
            back = [(x, r) for x, r in reversed(inside_profile) if x > stop]
            if insert_pin:
                # The roll pin crosses both walls and the insert's straight rear passage.
                hole, shank = insert_pin
                offset = series.insert_cap_offset.value / 1000
                margin = hole + INSERT_MARGIN_MM / 1000
                first, last, front, rear = pierced_band(
                    radius, lambda x: back[0][1], offset - margin, offset + margin, offset, hole, hole, False)
                bridge(outside, first)
                inside_edge, passage = profile((back[0][0], inside), back[0])
                bridge(passage, rear)
                for x, r in back[1:]:
                    next_ring = ring(x, r)
                    bridge(front, next_ring)
                    front = next_ring
                bridge(front, inner_stop)
                split_pin(radius, INSERT_SETBACK_MM / 1000, offset, series.insert_cap_diameter.value / 2000,
                          shank, slot, point, faces)
                return last, inside_edge
            inside_edge, throat = profile((back[0][0], inside), *back)
            bridge(throat, inner_stop)
            return chord_wall(outside), inside_edge

        # From the bore across the end face, over the rim and into the band.
        lip, land = depth / 16, 5 * depth / 16
        rim, edge = profile((0.0, mouth), (0.0, outer), (lip, outer), (lip, outer - relief),
                            (land, outer - relief), (land, outer))
        bridge(inner_start, rim)
        if series.receiver_rings == 2:
            shoulder = ring(start, outer)
            bridge(edge, shoulder)
            edge = shoulder
        bridge(edge, outer_start)
        edge = outer_stop
        if series.receiver_rings == 2:
            edge = ring(stop, outer)
            bridge(outer_stop, edge)
        step, outside = profile((depth - bevel, outer), (depth, neck), (depth, radius))
        bridge(edge, step)
        # Set the inner shoulder back from the weld. Even a thin chord wall
        # must clear the return from the neck to the outside of the chord.
        inside_edge, throat = profile((depth + bevel, inside), (depth, bore(depth)))
        bridge(throat, inner_stop)
        return chord_wall(outside), inside_edge

    first, first_inner = end(1)
    cut = len(faces)
    last, last_inner = end(-1)
    faces[cut:] = [face[::-1] for face in faces[cut:]]
    bridge(first, last)
    bridge(last_inner, first_inner)
    return MeshData(tuple(vertices), tuple(faces))
