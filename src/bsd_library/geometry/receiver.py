"""Hollow chords with welded conical receivers. No loose connector or pin."""

import math

from ..model import Series
from .mesh import MeshData

_SIDES = 48
_STEP = math.tau / _SIDES
_QUARTER = _SIDES // 4


def receiver_chord(series: Series, length: float, y: float, z: float) -> MeshData:
    """One continuous wall. At each end the pin runs inwards along the section diagonal."""
    radius = series.chord_od.value / 2000
    inside = radius - series.chord_wall.value / 1000
    outer = series.receiver_od.value / 2000
    mouth = series.receiver_bore.value / 2000
    depth = series.receiver_length.value / 1000
    centre = series.pin_offset.value / 1000
    large, small = series.pin_hole.value / 2000, series.pin_exit.value / 2000
    phase = math.atan2(math.copysign(1, z), math.copysign(1, y))
    vertices, faces = [], []

    def bridge(first, second):
        for i in range(len(first)):
            j = (i + 1) % len(first)
            faces.append((first[i], first[j], second[j], second[i]))

    # The photo shows shallow identification bands and a bevel at the weld.
    # Only the number of bands is specified. Limit all relief to the available wall.
    relief = min(outer / 75, (outer - mouth) / 4)
    bevel = min(depth / 20, (outer - mouth) / 2, radius - inside, (length - 2 * depth) / 4)
    neck = max(outer - bevel, min(inside, outer - relief))
    pin_band = outer - relief if series.receiver_rings == 2 else outer
    margin = min(depth / 80, (centre - large - 0.35 * depth) / 2, (0.9 * depth - centre - large) / 2)
    start, stop = centre - large - margin, centre + large + margin

    def bore(x):
        # The hidden taper is estimated. Its throat is five sixths of the mouth.
        return mouth * (1 - x / (6 * depth))

    def end(sign):
        def point(x, r, angle):
            a = phase + angle
            vertices.append((x if sign == 1 else length - x, y + r * math.cos(a), z + r * math.sin(a)))
            return len(vertices) - 1

        def ring(x, r):
            return [point(x, r, i * _STEP) for i in range(_SIDES)]

        def profile(*places):
            rings = [ring(x, r) for x, r in places]
            for a, b in zip(rings, rings[1:]):
                bridge(a, b)
            return rings[0], rings[-1]

        def pierced_surface(inner):
            """Replace two patches of cylinder (or cone) with annuli around the pin."""
            def size(x):
                return bore(x) if inner else pin_band

            # Divide the band at the pin axis. The two holes face opposite ways.
            half = _QUARTER // 2
            # The centres of the windows are empty. Only make vertices on the sides.
            middle = {i % _SIDES: point(centre, size(centre), i * _STEP)
                      for lo in (half, half + 2 * _QUARTER) for i in range(lo, lo + _QUARTER + 1)}
            rows = [ring(start, size(start)), middle, ring(stop, size(stop))]
            holes = []
            for axis, hole in ((0, large), (2 * _QUARTER, small)):
                lo, hi = axis - half, axis + half
                for a, b in zip(rows, rows[1:]):
                    for i in range(hi, hi + _QUARTER):
                        j = (i + 1) % _SIDES
                        faces.append((a[i], a[j], b[j], b[i]))

                # Travel around a 90 degree window, then around the same pin
                # circle on the curved wall. Its tangential coordinate is r sin(theta).
                border = [(start, i) for i in range(lo, hi + 1)] + [(centre, hi)]
                border += [(stop, i) for i in range(hi, lo - 1, -1)] + [(centre, lo)]
                grid = {start: rows[0], centre: middle, stop: rows[2]}
                window = [grid[x][i % _SIDES] for x, i in border]
                # Subdivide in angle as well as x. A single flat span from
                # the corners to the hole would cut deep into the cylinder.
                for step in range(1, half + 1):
                    t = step / half
                    rim = []
                    for i, (x0, index) in enumerate(border):
                        a = math.tau * (i - half) / len(window)
                        target = centre - hole * math.cos(a)
                        angle = math.asin(hole * math.sin(a) / size(target))
                        x = x0 + t * (target - x0)
                        theta = (1 - t) * index * _STEP + t * (axis * _STEP + angle)
                        rim.append(point(x, size(x), theta))
                    bridge(window, rim)
                    window = rim
                holes.append(window)
            return rows[0], rows[-1], holes

        outer_start, outer_stop, entries = pierced_surface(False)
        cut = len(faces)
        inner_start, inner_stop, exits = pierced_surface(True)
        faces[cut:] = [face[::-1] for face in faces[cut:]]
        for entry, exit_rim in zip(entries, exits):
            bridge(entry, exit_rim)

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
        return outside, inside_edge

    first, first_inner = end(1)
    cut = len(faces)
    last, last_inner = end(-1)
    faces[cut:] = [face[::-1] for face in faces[cut:]]
    bridge(first, last)
    bridge(last_inner, first_inner)
    return MeshData(tuple(vertices), tuple(faces))
