"""Box truss with horizontal forks and full-width or individual stacking blocks."""

import math
from itertools import product as pairs

from ..model import Product, Series
from . import Connection, Generated, joint_turns, rectangle, section_outside
from .corner_foot import corner_foot
from .fork_frame import corner_frame, cross_tube
from .horizontal_fork import horizontal_chord
from .inset import _close_brace, fitted_tube
from .mesh import MeshData, merge, tube
from .stacking_block import stacking_block

_SIDES = 64


def _chords(product: Product, length: float, half: float, rise: float, simple: bool):
    series = product.series
    if not simple and product.side_hole_diameter is not None:
        start = product.side_hole_inset.value / 1000
        second = start + product.side_hole_pitch.value / 1000
        bores = (start, second, length - second, length - start)
        chord = horizontal_chord(series, length, simple, bores=bores, diameter=product.side_hole_diameter.value / 1000)
    else:
        chord = horizontal_chord(series, length, simple)
    for y, z in pairs((-half, half), (-rise, rise)):
        # Forks at the start are opposite across the section. Rotate the
        # other two chords about Z so every spotface still points upwards.
        sign = 1 if y * z < 0 else -1
        start = 0 if sign == 1 else length
        yield MeshData(tuple((start + sign * u, y + sign * v, z + w) for u, v, w in chord.vertices),
                       chord.faces)


def _gussets(series: Series, x: float, half: float, rise: float):
    """Four flat diagonal strips clipped to the centre lines of the frame rails."""
    near = math.sqrt(2) * series.gusset_setback.value / 1000
    far = near + math.sqrt(2) * series.gusset_width.value / 1000
    shape = ((half, rise - near), (half - near, rise), (half - far, rise), (half, rise - far))
    depth = series.gusset_plate.value / 2000
    faces = ((3, 2, 1, 0), (4, 5, 6, 7), (0, 1, 5, 4), (1, 2, 6, 5), (2, 3, 7, 6), (3, 0, 4, 7))
    for sy, sz in pairs((-1, 1), repeat=2):
        vertices = tuple((u, sy * y, sz * z) for u in (x - depth, x + depth) for y, z in shape)
        yield MeshData(vertices, faces if sy == sz else tuple(f[::-1] for f in faces))


def _rail(start, end, z, radius):
    """Turn the same saddle used for the ties along the axis of the lower rail."""
    mesh = cross_tube(0., (end - start) / 2, z, radius, radius, chord_sides=_SIDES)
    mid = (start + end) / 2
    return MeshData(tuple((mid + v, -u, w) for u, v, w in mesh.vertices), mesh.faces)


def _tie_cuts(edge, other, planes, dx, dz):
    """Split corresponding rim edges where the cut moves onto a different flat."""
    (x, y, z), (u, v, w) = edge
    # Distance along the brace to each exit plane varies linearly across
    # the edge. The first plane reached sets the cut, unless the chord
    # saddle is already clear of the tie.
    lines = [((d - a * x - b * z) / speed, (a * (x - u) + b * (z - w)) / speed)
             for a, b, d, speed in planes]
    if any(max(h, h + slope) <= 0 for h, slope in lines):
        yield edge[0], other[0]
        return

    cuts = {0.}
    for h, slope in lines:
        # Keep the interval where this line is positive and lowest.
        lo, hi = 0., 1.
        for c, m in [(h, slope), *((k - h, s - slope) for k, s in lines)]:
            if m > 0:
                lo = max(lo, -c / m)
            elif m < 0:
                hi = min(hi, -c / m)
            elif c < 0:
                hi = -1.
            if lo >= hi:
                break
        if lo < hi:
            cuts.update((lo, hi))

    previous = -1.
    for t in sorted(cuts):
        if t - previous < 1e-7 or 1 - t < 1e-7:
            continue
        previous = t
        shift = max(0., min(h + slope * t for h, slope in lines))
        point = (x + (u - x) * t + dx * shift, y + (v - y) * t, z + (w - z) * t + dz * shift)
        yield point, tuple(a + (b - a) * t for a, b in zip(*other))


def _side_brace(start, end, diameter, radius, ties):
    """Cut a side saddle back where a transverse tie projects past the chord."""
    mesh = fitted_tube(start, end, diameter, _SIDES, radius, chord_sides=_SIDES)
    if not ties:
        return mesh
    count = len(mesh.vertices) // 2
    rims = [mesh.vertices[:count], mesh.vertices[count:]]
    centres = []
    for i, (p, q) in enumerate(((start, end), (end, start))):
        dx, dz = q[0] - p[0], q[2] - p[2]
        centres.append((p[0] + dx / 3, p[1], p[2] + dz / 3))
        for tie in ties:
            if abs(tie - p[0]) > radius * (1 + abs(dx / dz)) + diameter * math.hypot(1, dx / dz) / 2:
                continue
            flat = radius * math.cos(math.pi / _SIDES)
            planes = []
            for k in range(_SIDES):
                angle = (k + .5) * math.tau / _SIDES
                a, b = math.cos(angle), math.sin(angle)
                speed = a * dx + b * dz
                if speed > 0 and speed / 3 + a * (p[0] - tie) >= flat:
                    planes.append((a, b, flat + a * tie + b * p[2], speed))
            here, there = rims[i], rims[1 - i]
            pairs = []
            for j in range(len(here)):
                h = (j + 1) % len(here)
                pairs.extend(_tie_cuts((here[j], here[h]), (there[j], there[h]), planes, dx, dz))
            rims[i], rims[1 - i] = zip(*pairs)
    vertices = rims[0] + rims[1]
    if vertices == mesh.vertices:
        return mesh
    # A cap strip parallel to the chord would pass through the tie.
    return _close_brace(list(vertices), len(rims[0]), centres=tuple(centres))


def _foot_plan(series, frames, half, radius, circle):
    offset = series.stack_offset.value / 1000
    width = series.stack_width.value / (1000 * math.sqrt(2))
    edge = (radius if series.stack_block_hole is not None else
            math.sqrt(radius**2 - (radius - series.stack_plate.value / 500)**2))
    a, b = 2 * offset - width - edge, 2 * offset + width - edge
    for x, direction in zip(frames, (1, -1)):
        for sy in (-1, 1):
            yield tuple((x + direction * u, sy * (half - v))
                        for u, v in ((a, edge), (b, edge), (edge, b), (edge, a), (a, edge)))
            for size in (series.stack_hole, series.stack_countersink):
                r = size.value / 2000
                yield tuple((x + direction * offset + r * du, sy * (half - offset) + r * dv)
                            for du, dv in (*circle, circle[0]))
    if series.backbone_od is not None:
        for y in (-radius, radius):
            yield ((frames[0], y), (frames[1], y))


def _plan(series, half, radius, length, frames, ties, blocks):
    reach = series.fork_reach.value / 1000
    pin, spot = series.fork_pin.value / 2000, series.fork_spotface.value / 2000
    circle = [(math.cos(i * math.pi / 12), math.sin(i * math.pi / 12)) for i in range(24)]
    for y in (-half, half):
        yield rectangle(-reach, y - radius, length + reach, y + radius)
        for x in (0., length):
            sizes = (pin, spot) if (x == 0) == (y < 0) else (pin,)
            for r in sizes:
                yield tuple((x + r * a, y + r * b) for a, b in (*circle, circle[0]))
    for x in (*frames, *ties):
        yield ((x, -half), (x, half))
    if series.stack_offset is not None:
        yield from _foot_plan(series, frames, half, radius, circle)
        return
    width = series.stack_width.value / 2000
    for x in blocks:
        yield rectangle(x - width, -half, x + width, half)
        for sign in (-1, 1):
            y = sign * series.stack_hole_pitch.value / 2000
            for size in (series.stack_hole, series.stack_countersink):
                r = size.value / 2000
                yield tuple((x + r * a, y + r * b) for a, b in (*circle, circle[0]))


def generate_stacked_box(product: Product) -> Generated:
    """Both ends accept either end of another upright section at the pin plane."""
    series = product.series
    length = product.length.value / 1000
    width, height = section_outside(series)
    radius, brace = series.chord_od.value / 2000, series.brace_od.value / 1000
    half, rise = width / 2 - radius, height / 2 - radius
    inset = series.frame_inset.value / 1000
    frames = inset, length - inset
    ties = [x / 1000 for x in product.cross_positions]
    parts = list(_chords(product, length, half, rise, False))
    simple = list(_chords(product, length, half, rise, True))
    paired = series.backbone_od is not None
    blocks = ()
    if series.stack_offset is not None:
        for x, direction in zip(frames, (1, -1)):
            for sy in (-1, 1):
                parts.append(corner_foot(series, x, direction, sy, False))
                simple.append(corner_foot(series, x, direction, sy, True))
    else:
        setback = series.stack_inset.value / 1000
        blocks = setback, length - setback
        for x in blocks:
            parts.append(stacking_block(series, x, False))
            simple.append(stacking_block(series, x, True))
    if paired:
        for x in ties:
            for z in (-rise, rise):
                parts.append(cross_tube(x, half, z, radius, radius, chord_sides=_SIDES))
        stations = [inset, *ties, length - inset]
        for a, b in zip(stations, stations[1:]):
            parts.append(_rail(a, b, -rise, radius))
        simple.append(tube((inset, 0., -rise), (length - inset, 0., -rise), 2 * radius, 16))
    for x, sign in zip(frames, (-1, 1)):
        frame, _ = corner_frame(x, half, radius, 0., _SIDES, rise=rise)
        parts.append(frame)
        centre = x + sign * (radius + series.gusset_plate.value / 2000)
        parts.extend(_gussets(series, centre, half, rise))

    # Without a centre rail the ties alternate between peaks and troughs.
    z = -rise if product.first_diagonal == "up" else rise
    for i, (a, b) in enumerate(product.diagonal_spans):
        if i and not paired:
            parts.append(cross_tube(ties[i - 1], half, z, radius, radius, chord_sides=_SIDES))
        for y in (-half, half):
            parts.append(_side_brace((a / 1000, y, z), (b / 1000, y, -z), brace, radius,
                                     ties if series.stack_offset is not None else ()))
        z = -z
    z = -rise if product.first_section_brace == "up" else rise
    for place in product.section_braces:
        x = place / 1000
        parts.append(fitted_tube((x, -half, z), (x, half, -z), brace, _SIDES, radius, chord_sides=_SIDES))
        z = -z

    reach = series.fork_reach.value / 1000
    up, turns = (0., 0., 1.), joint_turns(series)
    return Generated(
        standard=merge(parts), simple=merge(simple),
        symbol=tuple(_plan(series, half, radius, length, frames, ties, blocks)),
        connections=(Connection("end_a", (0., 0., 0.), (-1., 0., 0.), up, turns),
                     Connection("end_b", (length, 0., 0.), (1., 0., 0.), up, turns)),
        expected_lo=(-reach, -width / 2, -height / 2 - series.stack_depth.value / 1000),
        expected_hi=(length + reach, width / 2, height / 2),
        estimated=("diagonal_spans", "cross_positions") + (() if paired else ("section_braces",)),
    )
