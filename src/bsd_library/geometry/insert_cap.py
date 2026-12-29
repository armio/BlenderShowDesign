"""A slotted insert ending flush with the outer tangent plane of a chord."""

import math
from itertools import pairwise


def slotted_cap_band(first, last, axis, radius, offset, outer, slot, point, faces):
    """Replace a strip of the chord wall. No pin or hole below the visible skin.

    Work in polar coordinates on the face. At an angle from +X, a ray
    crosses the chord facets in order, then meets the adjacent tube wall.
    Both the centre and the gap in the ring retain the original facets.
    """
    inner, opening, bevel = slot
    gap = math.radians(opening / 2)
    slope = math.tan(math.radians(bevel))
    sides = len(first)
    step = math.tau / sides
    # At a chord crease, t is distance across the face, d depth behind it.
    # The outer conical return reaches radius outer + d * slope.
    angles = {0.0, gap, math.pi / 2, math.pi}
    angles.update(gap + (math.pi - gap) * i / (sides // 2) for i in range(1, sides // 2))
    breaks = []
    for i in range(1, sides // 4 + 1):
        t = radius * math.sin(i * step)
        d = radius * (1 - math.cos(i * step))
        if t > outer + d * slope + 1e-12:
            break
        breaks.append(t)
        for r in (inner, outer + d * slope):
            if t < r - 1e-12:
                angle = math.asin(t / r)
                angles.update((angle, math.pi - angle))
    count = len(breaks) + 1
    angles = sorted(angles)
    # A crease can coincide with a gap edge or a regular angular step.
    angles = [a for a in angles if a in (0, gap) or abs(a - gap) > 1e-11]
    angles = [0.0] + [b for a, b in pairwise(angles) if b == gap or b - a > 1e-11]
    apothem = radius * math.cos(step / 2)
    shared = {}

    for side in (-1, 1):
        def face(*indices):
            loop = tuple(dict.fromkeys(indices))
            if len(loop) >= 3:
                faces.append(loop if side > 0 else loop[::-1])

        def vertex(x, t, h):
            # The two halves and the ends of consecutive sectors share vertices.
            key = (round(x, 12), round(side * t, 12), round(h, 12))
            if key not in shared:
                shared[key] = point(offset + x, math.hypot(h, t), axis * step + side * math.atan2(t, h))
            return shared[key]

        def skin(r, angle):
            t = r * math.sin(angle)
            mid = (sum(t > b for b in breaks) + .5) * step
            h = (apothem - t * math.sin(mid)) / math.cos(mid)
            return vertex(r * math.cos(angle), t, h)

        def foot(angle):
            # Solve r = outer + (radius - h) * slope on each facet.
            sine = math.sin(angle)
            for i in range(count):
                mid = (i + .5) * step
                r = (outer + slope * (radius - apothem / math.cos(mid))) / (1 - slope * sine * math.tan(mid))
                if i == len(breaks) or r * sine <= breaks[i] + 1e-12:
                    return r

        def strip(angle, a, b, creases):
            return [skin(a, angle), *(skin(t / math.sin(angle), angle) for t in creases), skin(b, angle)]

        def join(start, end):
            for (a, b), (c, d) in zip(pairwise(start), pairwise(end)):
                face(a, c, d, b)

        # The opening faces the middle of the length at either end. The
        # receiver maps increasing local X towards the middle in both cases.
        for a, b in pairwise(angles):
            mid = (a + b) / 2
            low, high = inner * math.sin(mid), foot(mid) * math.sin(mid)
            cuts = [t for t in breaks if t < low]
            join(strip(a, 0, inner, cuts), strip(b, 0, inner, cuts))
            ia, ib = skin(inner, a), skin(inner, b)
            oa, ob = skin(foot(a), a), skin(foot(b), b)
            if b <= gap:
                cuts = [t for t in breaks if low < t < high]
                start, end = strip(a, inner, foot(a), cuts), strip(b, inner, foot(b), cuts)
                join(start, end)
                if b == gap:
                    flank = end
            else:
                ta, tb = (vertex(inner * math.cos(q), inner * math.sin(q), radius) for q in (a, b))
                ua, ub = (vertex(outer * math.cos(q), outer * math.sin(q), radius) for q in (a, b))
                face(ta, tb, ub, ua)
                face(tb, ta, ia, ib)
                face(ua, ub, ob, oa)
                if a == gap:
                    face(ta, ua, *reversed(flank))

            # Fan the wall out from each arc to the corresponding facet.
            edge = (axis + side * (1 + sum(t < high for t in breaks))) % sides
            face(oa, ob, last[edge] if mid < math.pi / 2 else first[edge])

        # Close the fans at the creases and at the widest point. If a
        # crease meets the peak precisely, the fans there share one tip.
        for i in range(count):
            j, k = (axis + side * i) % sides, (axis + side * (i + 1)) % sides
            t, h = radius * math.sin(i * step), radius * math.cos(i * step)
            r = outer + (radius - h) * slope
            x = math.sqrt(max(0, r * r - t * t))
            face(vertex(-x, t, h), first[j], first[k])
            face(vertex(x, t, h), last[k], last[j])
        face(skin(foot(math.pi / 2), math.pi / 2), first[k], last[k])

    for i in range(axis + count, axis - count + sides):
        j, k = i % sides, (i + 1) % sides
        faces.append((first[j], first[k], last[k], last[j]))


def split_pin(radius, setback, offset, outer, shank, slot, point, faces):
    """Sweep an open, hollow roll pin across the chord in the receiver pin plane."""
    inner, opening, bevel = slot
    gap = math.radians(opening / 2)
    run = (shank - outer) / math.tan(math.radians(bevel))
    # Leave a little clearance beneath the saddle on the covered side.
    back = -math.sqrt(radius**2 - shank**2) + setback
    section = ((inner, radius), (outer, radius), (shank, radius - run),
               (shank, back + run), (outer, back), (inner, back))
    for i in range(49):
        a = gap + (math.tau - 2 * gap) * i / 48
        row = []
        for r, h in section:
            t = r * math.sin(a)
            row.append(point(offset + r * math.cos(a), math.hypot(h, t), math.atan2(t, h)))
        if i == 0:
            faces.append(tuple(row))
        else:
            for j in range(len(row)):
                faces.append((previous[j - 1], row[j - 1], row[j], previous[j]))
        previous = row
    faces.append(tuple(reversed(row)))
