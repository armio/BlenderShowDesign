"""Straights with a slotted fork and a mating tongue on each chord."""

import math
from bisect import bisect_right

from ..model import Product, Series
from . import Connection, Generated, joint_turns, section_outside
from .fork import bridge, fork, tongue
from .fork_frame import crossed_end, frame
from .inset import _close_brace, fitted_tube
from .mesh import MeshData, merge
from .skew import skew_tube


def _chord(series: Series, length: float, simple: bool) -> MeshData:
    """Bridge the two open ends directly, without internal faces at the seams."""
    dimensions = (series.chord_od.value / 2000, series.fork_pin.value / 2000, series.fork_reach.value / 1000,
                  series.fork_nose_radius.value / 1000, series.fork_root.value / 1000,
                  series.fork_root_radius.value / 1000)
    shank = series.fork_shank.value / 1000
    a = fork(*dimensions, series.fork_slot.value / 1000, series.fork_spotface.value / 2000,
             series.fork_fillet.value / 1000, series.fork_outer_floor.value / 1000,
             series.fork_inner_floor.value / 1000, shank=shank, simple=simple, cap=False)
    b = tongue(*dimensions, series.tongue_thickness.value / 1000, shank=shank, simple=simple, cap=False)

    return bridge(a, b, shank, length)


def _chords(chord: MeshData, y: float, z: float):
    # Turn the negative Y pair over to put the shallower spotfaces inboard.
    for sign in (-1, 1):
        for centre in (-z, z):
            yield MeshData(tuple((x, sign * (y + v), centre + sign * w) for x, v, w in chord.vertices),
                           chord.faces)


def _trim_crossing(rim, opposite, axis, frame, sign, radius, centre):
    """Cope one web rim to the X without letting an edge cut through the tube."""
    # Project along the crossed tube. In this plane the tube is a circle,
    # and the two coordinates are the distance along the truss and the
    # distance from the diagonal of its square section.
    face = 1 if axis[1] == 0 else -1
    slope = abs(axis[0])
    rise = math.sqrt(.5)

    def project(point):
        x, y, z = point
        return sign * (x - frame), face * (abs(y) - abs(z)) * rise

    # Each rim segment, its closing triangle and both generators stay on
    # one side of a common tangent. Allow one micron for float storage.
    radius += .000001
    cx, cy = project(centre)
    planes = []
    # Concentrate tangents near grazing incidence, where a small change
    # in angle moves the end cut farthest along the tube.
    start = -math.atan2(rise, slope)
    for j in range(1, 193):
        angle = start + (math.pi / 2 - start) * (j / 192) ** 2
        u, v = math.sin(angle), math.cos(angle)
        speed = u * slope + v * rise
        if speed > 0 and u * cx + v * cy >= radius:
            planes.append((u, v, speed))

    def cut(p, q):
        x, y = project(p)
        a, b = project(q)
        return min((((radius - u * x - v * y) / speed, (radius - u * a - v * b) / speed)
                    for u, v, speed in planes), key=max)

    def gap(p, shift):
        if shift <= 0:
            return 0.
        x, y = project(p)
        # At grazing incidence the tube touches just beyond the rim.
        shift = max(shift, -(x * slope + y * rise) / (slope**2 + rise**2))
        return math.hypot(x + slope * shift, y + rise * shift) - radius

    # Near grazing contact the cut advances rapidly. Split just those
    # edges, keeping the matching generators at the opposite saddle.
    cuts = [0.] * len(rim)
    i = 0
    while i < len(rim):
        a, b = cut(rim[i - 1], rim[i])
        if (max(gap(rim[i - 1], a), gap(rim[i], b)) > .00001
                and math.dist(rim[i - 1], rim[i]) > .00001):
            for ring in (rim, opposite):
                ring.insert(i, tuple((x + y) / 2 for x, y in zip(ring[i - 1], ring[i])))
            cuts.insert(i, 0.)
            continue
        cuts[i - 1] = max(cuts[i - 1], a)
        cuts[i] = max(cuts[i], b)
        i += 1
    for j, (point, shift) in enumerate(zip(rim, cuts)):
        rim[j] = tuple(a + shift * d for a, d in zip(point, axis))


def _crossed_web(p0, p1, diameter, radius, ends, frame_radius):
    """Fit to the chord facets first, then clear the X at either end."""
    sides = 256 if p0[0] < ends[0] or p1[0] > ends[1] else 64
    mesh = fitted_tube(p0, p1, diameter, sides, radius, chord_sides=64)
    count = len(mesh.vertices) // 2
    rings = [list(mesh.vertices[:count]), list(mesh.vertices[count:])]
    span = math.dist(p0[1:], p1[1:])
    centres = []
    for i, (start, stop) in enumerate(((p0, p1), (p1, p0))):
        axis = tuple((b - a) / span for a, b in zip(start, stop))
        centre = tuple(a + d * span / 3 for a, d in zip(start, axis))
        centres.append(centre)
        sign = 1 if i == 0 else -1
        if any(sign * (p[0] - ends[i]) < frame_radius for p in rings[i]):
            _trim_crossing(rings[i], rings[1 - i], axis, ends[i], sign, frame_radius, centre)
    return _close_brace(rings[0] + rings[1], len(rings[0]), centres=tuple(centres))


def generate_fork_box(product: Product) -> Generated:
    """The two pin planes determine the installed pitch. Both tips project beyond them."""
    series = product.series
    length = product.length.value / 1000
    width, height = section_outside(series)
    radius = series.chord_od.value / 2000
    y, z = width / 2 - radius, height / 2 - radius
    inset = series.frame_inset.value / 1000
    ends = inset, length - inset
    frame_radius = series.cross_od.value / 2000
    side = series.brace_od.value / 1000
    crossed = series.cross_tubes == "crossed-ends"
    reach = series.fork_reach.value / 1000
    ties = [x / 1000 for x in product.cross_positions or ()]

    parts = list(_chords(_chord(series, length, False), y, z))
    if crossed:
        interior = [x / 1000 for x in product.internal_frames]
        stations = (inset, *interior, length - inset)
        parts.extend(crossed_end(x, y, radius, frame_radius) for x in stations)
    else:
        parts.extend(frame(x, y, z, radius, frame_radius) for x in ends)
    top = []
    for sign in (-1, 1):
        for x in ties:
            parts.append(fitted_tube((x, -y, sign * z), (x, y, sign * z), side, 48, radius))
        start = z if product.first_diagonal == "down" else -z
        for i, (a, b) in enumerate(product.diagonal_spans):
            p0, p1 = (a / 1000, sign * y, start), (b / 1000, sign * y, -start)
            if crossed:
                # An internal X is at a shared web node. Each saddle
                # faces the nearest crossing on its side of the bay.
                bay = bisect_right(interior, (p0[0] + p1[0]) / 2)
                limits = stations[bay:bay + 2]
                parts.append(_crossed_web(p0, p1, side, radius, limits, frame_radius))
                a0, a1 = (p0[0], start, sign * z), (p1[0], -start, sign * z)
                parts.append(_crossed_web(a0, a1, side, radius, limits, frame_radius))
                if sign == 1:
                    top.append((a0[:2], a1[:2]))
            elif product.side_offsets and any(product.side_offsets[i]):
                offsets = tuple(d / 1000 for d in product.side_offsets[i])
                parts.append(skew_tube(p0, p1, side, radius, offsets))
            else:
                parts.append(fitted_tube(p0, p1, side, 48, radius, frames=ends, frame_radius=frame_radius))
            start = -start
        # Parallel top diagonals run towards +Y. The underside runs towards −Y.
        for a, b in product.plan_spans:
            plan = series.plan_brace_od.value / 1000
            parts.append(fitted_tube((a / 1000, -sign * y, sign * z), (b / 1000, sign * y, sign * z),
                                     plan, 48, radius, frames=ends, frame_radius=frame_radius))

    # Mark both prongs and the narrower tongue on each chord in plan.
    lines = []
    for centre in (-y, y):
        slot, tab = series.fork_slot.value / 2000, series.tongue_thickness.value / 2000
        root = series.fork_root.value / 1000
        outline = ((-reach, -radius), (-reach, -slot), (root, -slot), (root, slot), (-reach, slot),
                   (-reach, radius), (length - root, radius), (length - root, tab), (length + reach, tab),
                   (length + reach, -tab), (length - root, -tab), (length - root, -radius), (-reach, -radius))
        lines.append(tuple((x, centre + offset) for x, offset in outline))
    if crossed:
        lines.extend(top)
    else:
        lines.extend(((x, -y), (x, y)) for x in (inset, *ties, length - inset))
        lines.extend(((a / 1000, -y), (b / 1000, y)) for a, b in product.plan_spans)
    turns = joint_turns(series)
    estimated = ("frame_layout", "diagonal_spans")
    if not crossed:
        estimated += ("cross_positions", "plan_spans")
    if product.internal_frames:
        estimated += ("internal_frames",)
    if product.side_offsets:
        estimated += ("side_offsets",)
    return Generated(
        standard=merge(parts),
        simple=merge(_chords(_chord(series, length, True), y, z)),
        symbol=tuple(lines),
        connections=(Connection("fork", (0, 0, 0), (-1, 0, 0), (0, 0, 1), turns),
                     Connection("tongue", (length, 0, 0), (1, 0, 0), (0, 0, 1), turns)),
        expected_lo=(-reach, -width / 2, -height / 2),
        expected_hi=(length + reach, width / 2, height / 2),
        estimated=estimated,
    )
