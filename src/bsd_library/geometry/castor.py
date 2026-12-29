"""Swivel castors on transverse supports, placed on the lower chord grid.

The measured profile is in wheel diameters, with the pivot on the arm
centreline. Positive local X points along the trail. The source solid
joins the tread and cheeks, and shows different axle ends on the two sides.
"""

import math
from itertools import pairwise

from .mesh import MeshData
from .receiver import CHORD_SIDES

AXLE_DROP = 1.0715
TRAIL = .41
TURNTABLE_RADIUS = .419
BOSS_RADIUS = .2
STEM_RADIUS = .1096966
BOSS_TOP = .2915
STEM_TOP = .4406
OVERHANG = .5
REACH = math.hypot(TRAIL + .5, .222)


def _loop(ring):
    return zip(ring, ring[1:] + ring[:1])


class _Shell:
    """Share vertices where castor surfaces intersect and at the rail saddles."""

    def __init__(self, simple):
        self.sides = 12 if simple else 96
        self.chord_sides = 4 if simple else CHORD_SIDES
        self.simple = simple
        self.vertices = []
        self.indices = {}
        self.faces = []

    def point(self, x, y, z):
        key = round(x, 11), round(y, 11), round(z, 11)
        if key not in self.indices:
            self.indices[key] = len(self.vertices)
            self.vertices.append((x, y, z))
        return self.indices[key]

    def face(self, *indices, reverse=False):
        # Clipped strips close to a triangle at either end.
        face = tuple(dict.fromkeys(indices))
        if len(face) >= 3:
            self.faces.append(face[::-1] if reverse else face)

    def join(self, first, last, reverse=False):
        for (a, b), (c, d) in zip(_loop(first), _loop(last), strict=True):
            self.face(a, b, d, c, reverse=reverse)

    def surround(self, outer, hole, axes, reverse=False, yaw=0.0):
        """Fill a convex face around a smaller convex hole, both CCW.

        Advance in order of outward edge normals. Each edge gets a triangle
        to the supporting vertex on the other loop in that direction.
        """
        u, v = axes
        c, s = math.cos(yaw), math.sin(yaw)

        def edges(ring):
            result = []
            for a, b in _loop(ring):
                p, q = self.vertices[a], self.vertices[b]
                du = c * (p[u] - q[u]) + s * (p[1] - q[1])
                normal = math.atan2(du, q[v] - p[v])
                result.append((normal, a, b))
            start = min(range(len(ring)), key=lambda i: result[i][0])
            return result[start:] + result[:start]

        outside, inside = edges(outer), edges(hole)
        i, j = 0, 0
        while i < len(outer) or j < len(hole):
            if j == len(hole) or (i < len(outer) and outside[i][0] < inside[j][0]):
                _, a, b = outside[i]
                self.face(a, b, inside[j - 1][2], reverse=reverse)
                i += 1
            else:
                _, a, b = inside[j]
                self.face(b, a, outside[i - 1][2], reverse=reverse)
                j += 1


def _arc(start, end, sides):
    # Include the exact intersections and every intervening quadrant extremum.
    step = math.tau / sides
    return [start, *(i * step for i in range(math.floor(start / step) + 1, math.ceil(end / step))), end]


def _tread_angle(x, z, dx, dz):
    """Intersect a sloping cheek with the unit-diameter tread."""
    a = dx * dx + dz * dz
    b = (x - TRAIL) * dx + z * dz
    c = (x - TRAIL)**2 + z * z - .25
    t = (-b + math.sqrt(b * b - a * c)) / a
    return math.atan2(z + t * dz, x + t * dx - TRAIL)


def _rotate(angle):
    c, s = math.cos(angle), math.sin(angle)
    return lambda u, v: (c * u - s * v, s * u + c * v)


def _roller(shell, pivot, angle, boss):
    """Build the fork, wheel, projecting axle and swivel as a single exterior."""
    swivel, cheek, width = .375, .255, .222
    top, floor = .59, -.1105
    left, right, nose = .352177326, .553360603, .447419776
    slope = -.946788321
    rotate = _rotate(angle)

    def point(u, v, h):
        x, y = rotate(u, v)
        return shell.point(x, pivot + y, h - AXLE_DROP)

    # The rear cylinder ends on the inclined underside of the fork.
    cut = math.asin(cheek / swivel)
    rim, edge = [], []
    for t in _arc(cut, math.tau - cut, shell.sides):
        x, y = swivel * math.cos(t), swivel * math.sin(t)
        rim.append(point(x, y, top))
        edge.append(point(x, y, floor + slope * (x - left)))
    for (a, b), (c, d) in zip(pairwise(edge), pairwise(rim)):
        shell.face(a, b, d, c)

    # The turntable overhangs the rear of the fork. Its front arc cuts
    # across the cheek tops, short of the flat nose.
    cut = math.asin(cheek / TURNTABLE_RADIUS)
    back, front = [], []
    for arc, ring in ((_arc(cut, math.tau - cut, shell.sides), back), (_arc(-cut, cut, shell.sides), front)):
        for t in arc:
            ring.append(point(TURNTABLE_RADIUS * math.cos(t), TURNTABLE_RADIUS * math.sin(t), top))
    tips = [point(nose, side * cheek, top) for side in (1, -1)]
    shell.face(*reversed(back), *rim)
    shell.face(*reversed(front), tips[1], tips[0])
    base = back[:-1] + front[:-1]
    upper = [shell.point(x, y, -BOSS_TOP) for x, y, _ in (shell.vertices[i] for i in base)]
    shell.join(base, upper)
    shell.surround(upper, boss, (0, 1))

    # Remove the hidden part of the wheel inside the two sloping planes.
    start = _tread_angle(left, floor, -1, -slope)
    stop = _tread_angle(right, floor, nose - right, top - floor) + math.tau
    rings = [[point(TRAIL + .5 * math.cos(t), side * width, .5 * math.sin(t))
              for t in _arc(start, stop, shell.sides)] for side in (1, -1)]
    for (a, b), (c, d) in zip(pairwise(rings[0]), pairwise(rings[1])):
        shell.face(c, a, b, d)

    def foot(side):
        return (point(left, side * cheek, floor), point(left, side * width, floor),
                point(right, side * width, floor), point(right, side * cheek, floor))

    p, q = foot(1), foot(-1)
    shell.face(*reversed(p))
    shell.face(*q)
    shell.face(*rings[1], q[2], q[1])
    shell.face(p[1], p[2], *reversed(rings[0]))
    shell.face(*reversed(edge), p[0], p[1], rings[0][0], rings[1][0], q[1], q[0])
    shell.face(tips[0], tips[1], q[3], q[2], rings[1][-1], rings[0][-1], p[2], p[3])

    # Cut the cheek around the axle in local coordinates, even when the
    # entire assembly is yawed relative to the transverse support.
    for side, index, corners, extent in ((1, 0, p, .303), (-1, -1, q, -.35)):
        outline = [edge[index], corners[0], corners[3], tips[index], back[index], rim[index]]
        if shell.simple:
            shell.face(*outline, reverse=side > 0)
            continue
        axle = []
        for v in (side * cheek, extent):
            axle.append([point(TRAIL + .08 * math.cos(t), v, .08 * math.sin(t))
                         for t in (i * math.tau / 48 for i in range(48))])
        shell.surround(outline, axle[0], (0, 2), reverse=side > 0, yaw=angle)
        shell.join(*axle, reverse=side > 0)
        shell.face(*axle[1], reverse=side > 0)


# Where the boss flat meets the arm, in wheel diameters.
BOSS_FLAT = .1915


def _arm_samples(shell, radius, chord, cutback):
    """Sample both cylinders and include every transition at the saddle.

    Slice across the arm from its centre outwards. Each x gives one
    positive tube height, and on the boss it gives one transverse offset.
    """
    step = math.tau / shell.chord_sides
    cuts = {0., radius, BOSS_RADIUS, math.sqrt(radius**2 - BOSS_FLAT**2)}
    for i in range(shell.chord_sides // 4):
        a = (i + .5) * step
        start, stop = chord * math.sin(i * step), chord * math.sin((i + 1) * step)
        if start >= radius:
            break
        # Where the plane through a chord facet meets the shoulder.
        h = (chord * math.cos(step / 2) - cutback * math.cos(a)) / math.sin(a)
        if start < h < min(stop, radius):
            cuts.add(math.sqrt(radius**2 - h**2))
        if start and chord * math.cos(i * step) > cutback:
            cuts.add(math.sqrt(radius**2 - start**2))
    for r in (radius, BOSS_RADIUS):
        for i in range(1, shell.sides // 4):
            x = r * math.sin(i * math.tau / shell.sides)
            if all(abs(x - cut) > 1e-5 for cut in cuts):
                cuts.add(x)
    return sorted(cuts)


def _saddle(shell, chord, height, cutback):
    """Distance inwards from the chord axis to the notched end of the arm."""
    step = math.tau / shell.chord_sides
    mid = (int(math.asin(height / chord) / step) + .5) * step
    reach = (chord * math.cos(step / 2) - height * math.sin(mid)) / math.cos(mid)
    return max(cutback, reach)


def _width(radius, x):
    return math.sqrt(max(0., radius**2 - x**2))


def _tie_profiles(shell, samples, radius, bore, chord, cutback):
    """Match the two saddle profiles by height so each rim strip lies on
    one chord facet or the flat shoulder. Include the stem tangencies.
    """
    inside = set(_arm_samples(shell, bore, chord, cutback))
    inside.update(STEM_RADIUS * math.sin(i * math.tau / shell.sides)
                  for i in range(1, shell.sides // 4))
    inside.add(STEM_RADIUS)
    # Preserve the original abscissae at both boss and stem tangencies.
    outer = {round(_width(radius, x), 12): x for x in samples}
    inner = {round(_width(bore, x), 12): x for x in inside}
    for h, x in list(inner.items()):
        outer.setdefault(h, _width(radius, _width(bore, x)))
    for h, x in outer.items():
        if h < bore:
            inner.setdefault(h, _width(bore, _width(radius, x)))
    return sorted(outer.values()), sorted(inner.values())


def _inside(shell, samples, pivots, half_pitch, bore, chord, cutback):
    """Line the shared tie around both through stems and their boss flats."""
    point = shell.point
    grid = [-x for x in reversed(samples[1:])] + samples

    def row(x, sign):
        h = _width(bore, x)
        limit = half_pitch - _saddle(shell, chord, h, cutback)
        t, s = _width(BOSS_RADIUS, x), _width(STEM_RADIUS, x)
        flat = min(h, BOSS_FLAT)
        cuts = [point(x, -limit, sign * h)]
        for y in pivots:
            cuts.extend(point(x, y + offset, sign * level) for offset, level in (
                (-t, h), (-t, flat), (-s, flat), (s, flat), (t, flat), (t, h)))
        cuts.append(point(x, limit, sign * h))
        return cuts

    for a, b in pairwise(grid):
        for sign in (-1, 1):
            first, last = row(a, sign), row(b, sign)
            for i, (u, v) in enumerate(pairwise(first)):
                # Walk the bore, boss step and flat, skipping the stem.
                if i % 6 != 3:
                    shell.face(u, last[i], last[i + 1], v, reverse=sign > 0)
        if abs((a + b) / 2) < STEM_RADIUS:
            for y in pivots:
                for side in (-1, 1):
                    def edge(x):
                        z = min(_width(bore, x), BOSS_FLAT)
                        offset = y + side * _width(STEM_RADIUS, x)
                        return point(x, offset, -z), point(x, offset, z)

                    low, high = edge(a)
                    bottom, top = edge(b)
                    shell.face(low, bottom, top, high, reverse=side > 0)


def _support(shell, pivots, half_pitch, chord, radius, cutback, bore):
    """Saddle either a stub or a continuous cross tube with two pivots.

    Cut the upper and lower walls at each boss. Outside the intersection
    with the arm, a small part of the boss's flat underside is visible.
    """
    centres = tuple(pivots)
    samples = _arm_samples(shell, radius, chord, cutback)
    if bore:
        samples, inside = _tie_profiles(shell, samples, radius, bore, chord, cutback)
        _inside(shell, inside, pivots, half_pitch, bore, chord, cutback)
    first_rim = len(samples) - len(inside) if bore else len(samples)
    grid = [-x for x in reversed(samples[1:])] + samples
    point = shell.point

    def height(x):
        return math.sqrt(max(0., radius**2 - x**2))

    def limits(x):
        y = half_pitch - _saddle(shell, chord, height(x), cutback)
        low = -y if min(pivots) < 0 else min(pivots) - OVERHANG
        high = y if max(pivots) > 0 else max(pivots) + OVERHANG
        return low, high

    def half_boss(x):
        return math.sqrt(max(0., BOSS_RADIUS**2 - x**2))

    for sign in (-1, 1):
        def row(x):
            low, high = limits(x)
            t = half_boss(x)
            cuts = [low, *(place for y in pivots for place in (y - t, y + t)), high]
            return [point(x, y, sign * height(x)) for y in cuts]

        for a, b in pairwise(grid):
            first, last = row(a), row(b)
            for i, (u, v) in enumerate(pairwise(first)):
                # Odd intervals lie within the width of a boss.
                if i % 2:
                    if height((a + b) / 2) > BOSS_FLAT:
                        continue
                    if abs((a + b) / 2) < BOSS_RADIUS:
                        y = centres[i // 2]
                        s, t = half_boss(a), half_boss(b)
                        z = sign * BOSS_FLAT
                        shell.face(point(a, y - s, z), point(b, y - t, z),
                                   point(b, y + t, z), point(a, y + s, z), reverse=sign > 0)
                shell.face(u, last[i], last[i + 1], v, reverse=sign < 0)

        for i, (a, b) in enumerate(pairwise(samples)):
            for side, (ya, yb) in zip((-1, 1), zip(limits(a), limits(b))):
                ha, hb = sign * height(a), sign * height(b)
                if i < first_rim:
                    # Split the edge at the crown of the opening.
                    crown = [point(0., yb, hb)] if i + 1 == first_rim else []
                    shell.face(point(-a, ya, ha), point(a, ya, ha), point(b, yb, hb), *crown,
                               point(-b, yb, hb), reverse=sign != side)
                else:
                    u, v = inside[i - first_rim:i - first_rim + 2]
                    for left, right, end, start in ((-a, -u, -v, -b), (u, a, b, v)):
                        shell.face(point(left, ya, ha), point(right, ya, ha), point(end, yb, hb),
                                   point(start, yb, hb), reverse=sign != side)

    # Walk counterclockwise about each vertical pivot, starting at -X.
    xs = [x for x in grid if abs(x) <= BOSS_RADIUS]
    loop = [(x, -half_boss(x)) for x in xs] + [(x, half_boss(x)) for x in reversed(xs[1:-1])]
    for pivot, yaw in pivots.items():
        for sign in (-1, 1):
            rim = [point(x, pivot + y, sign * max(height(x), BOSS_FLAT)) for x, y in loop]
            end = [point(x, pivot + y, sign * BOSS_TOP) for x, y in loop]
            shell.join(rim, end, reverse=sign < 0)
            if sign < 0:
                _roller(shell, pivot, yaw, end)
            elif shell.simple:
                shell.face(*end)
            else:
                for r, h in ((.12, BOSS_TOP), (.12, .3165), (STEM_RADIUS, .3165), (STEM_RADIUS, STEM_TOP)):
                    ring = [point(r * x / BOSS_RADIUS, pivot + r * y / BOSS_RADIUS, h) for x, y in loop]
                    shell.join(end, ring)
                    end = ring
                shell.face(*end)


def assemblies(placements, diameter, y, z, chord, arm, cutback, wall=0.):
    """Yield the standard mesh, simple parts and plan lines for each support.

    Work in wheel diameters until the final placement in metres. A pair
    of opposite wheels at the same station shares one full-width tie.
    """
    stations = {}
    for x_mm, y_mm, yaw in sorted(placements):
        stations.setdefault(x_mm / 1000, {})[y_mm / (1000 * diameter)] = math.radians(yaw)
    for x, pivots in stations.items():
        def build(simple):
            shell = _Shell(simple)
            bore = (arm - wall) / diameter if wall and len(pivots) == 2 and not simple else 0.
            _support(shell, pivots, y / diameter, chord / diameter, arm / diameter, cutback / diameter, bore)
            return MeshData(tuple((x + u * diameter, v * diameter, z + h * diameter)
                                  for u, v, h in shell.vertices), tuple(shell.faces))

        low = -y if min(pivots) < 0 else (min(pivots) - OVERHANG) * diameter
        high = y if max(pivots) > 0 else (max(pivots) + OVERHANG) * diameter
        lines = [((x, low), (x, high))]
        for pivot, yaw in pivots.items():
            rotate = _rotate(yaw)
            a, b = TRAIL - .5, TRAIL + .5
            outline = ((a, -.222), (b, -.222), (b, .222), (a, .222), (a, -.222))
            lines.append(tuple((x + diameter * dx, diameter * (pivot + dy))
                               for dx, dy in (rotate(u, v) for u, v in outline)))
        yield build(False), build(True), lines
