"""Gusseted fork frames with paired ties or stacking blocks."""

import math
from itertools import product as pairs

from ..model import Product, Series
from . import Connection, Generated, joint_turns, rectangle, section_outside
from .corner_foot import corner_foot, foot_plan
from .fork_frame import corner_frame, cross_tube, slender_post
from .horizontal_fork import horizontal_chord
from .inset import _close_brace, fitted_tube, open_chord
from .mesh import MeshData, merge, tube
from .stacking_block import stacking_block

_SIDES = 64


def _chords(product: Product, length: float, half: float, rise: float, simple: bool):
    series = product.series
    if not simple and product.side_hole_diameter is not None:
        start = product.side_hole_inset.value / 1000
        second = start + product.side_hole_pitch.value / 1000
        near = (start, second)
        bore = 0.
        if product.side_hole_last_pitch is not None:
            near += (second + product.side_hole_last_pitch.value / 1000,)
            bore = product.side_hole_bore.value / 1000
        bores = near + tuple(length - x for x in reversed(near))
        chord = horizontal_chord(series, length, simple, bores=bores,
                                 diameter=product.side_hole_diameter.value / 1000, sleeve_bore=bore)
    else:
        chord = horizontal_chord(series, length, simple)
    for y, z in pairs((-half, half), (-rise, rise)):
        if series.pin_layout == "horizontal-mixed":
            # Diagonally opposite forks. Keep every recess on the outside
            # and reverse both X and Z when swapping the end fittings.
            sign = 1 if y * z < 0 else -1
            side = 1 if y > 0 else -1
            start = 0 if sign == 1 else length
            yield MeshData(tuple((start + sign * u, y + side * v, z + sign * side * w)
                                 for u, v, w in chord.vertices), chord.faces)
            continue
        if series.vertical_fork_frames:
            # Put every tongue at zero. Swapping Y and Z while reversing X
            # preserves the winding. Both outer cheeks face away from centre.
            side = 1 if y > 0 else -1
            yield MeshData(tuple((length - u, y + side * w, z + side * v) for u, v, w in chord.vertices),
                           chord.faces)
            continue
        # Forks at the start are opposite across the section. Rotate the
        # other two chords about Z so every spotface still points upwards.
        sign = 1 if y * z < 0 else -1
        start = 0 if sign == 1 else length
        yield MeshData(tuple((start + sign * u, y + sign * v, z + w) for u, v, w in chord.vertices),
                       chord.faces)


def _gussets(series: Series, x: float, half: float, rise: float, *, lower_drop=0., upper_only=False):
    """Four flat diagonal strips clipped to the centre lines of the frame rails."""
    near = math.sqrt(2) * series.gusset_setback.value / 1000
    far = near + math.sqrt(2) * series.gusset_width.value / 1000
    depth = series.gusset_plate.value / 2000
    faces = ((3, 2, 1, 0), (4, 5, 6, 7), (0, 1, 5, 4), (1, 2, 6, 5), (2, 3, 7, 6), (3, 0, 4, 7))
    for sy, sz in pairs((-1, 1), repeat=2):
        if upper_only and sz < 0:
            continue
        # Extend the 45 degree edges to the actual rail centre line.
        drop = lower_drop if sz < 0 else 0.
        shape = ((half, rise - near), (half - near - drop, rise + drop),
                 (half - far - drop, rise + drop), (half, rise - far))
        vertices = tuple((u, sy * y, sz * z) for u in (x - depth, x + depth) for y, z in shape)
        yield MeshData(vertices, faces if sy == sz else tuple(f[::-1] for f in faces))


def _rail(start, end, z, radius):
    """Turn the same saddle used for the ties along the axis of the longitudinal rail."""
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


def _side_brace(start, end, diameter, radius, ties, *, small_tie_z=None):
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
        if p[2] == small_tie_z:
            # The smaller ties end on the chord before reaching
            # the web. The full frames are already clear of the saddles.
            continue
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


def _plan(series, half, radius, length, frames, ties, blocks, *, tongue_reach=None):
    reach = series.fork_reach.value / 1000
    if series.vertical_fork_frames or (series.cross_tubes in ("leg-sockets", "square-sockets", "video-sockets") and series.pin_layout == "horizontal"):
        # Horizontal pins are hidden in plan. Show the two prongs and tab.
        tab, gap = series.tongue_thickness.value / 2000, series.fork_slot.value / 2000
        shoulder = series.tongue_root.value / 1000
        root = length - series.fork_root.value / 1000
        tip = length + reach
        start = -(tongue_reach if tongue_reach is not None else reach)
        for y in (-half, half):
            outline = ((start, y - tab), (shoulder, y - tab), (shoulder, y - radius), (tip, y - radius),
                       (tip, y - gap), (root, y - gap), (root, y + gap), (tip, y + gap), (tip, y + radius),
                       (shoulder, y + radius), (shoulder, y + tab), (start, y + tab), (start, y - tab))
            if series.pin_layout == "horizontal-mixed" and y < 0:
                outline = tuple((length - x, v) for x, v in reversed(outline))
            yield outline
        for x in (*frames, *ties):
            yield ((x, -half), (x, half))
        return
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
    if series.alternating_forks:
        return
    if series.stack_offset is not None:
        yield from foot_plan(series, frames, half, radius, circle)
        return
    width = series.stack_width.value / 2000
    for x in blocks:
        yield rectangle(x - width, -half, x + width, half)
        for sign in (-1, 1):
            y = sign * series.stack_hole_pitch.value / 2000
            for size in (series.stack_hole, series.stack_countersink):
                r = size.value / 2000
                yield tuple((x + r * a, y + r * b) for a, b in (*circle, circle[0]))


def _bolted_plan(product, half, radius, length, frames, ties):
    series = product.series
    plate = series.end_plate.value / 1000
    reach = math.sqrt(2) * (product.corner_plate_offset.value + series.end_plate_bar.value) / 1000
    for sign in (-1, 1):
        y = sign * half
        yield rectangle(0., y - radius, length, y + radius)
        for x in (0., length - plate):
            yield rectangle(x, y - sign * reach, x + plate, y)
    for x in (*frames, *ties):
        yield ((x, -half), (x, half))
    circle = [(math.cos(i * math.pi / 12), math.sin(i * math.pi / 12)) for i in range(24)]
    yield from foot_plan(series, frames, half, radius, circle)


def generate_stacked_box(product: Product) -> Generated:
    """Join at the plate faces or pin planes. Only the forks project past the joint."""
    series = product.series
    length = product.length.value / 1000
    width, height = section_outside(series)
    radius, brace = series.chord_od.value / 2000, series.brace_od.value / 1000
    half, rise = width / 2 - radius, height / 2 - radius
    bolted = series.end_plate is not None
    ties = [x / 1000 for x in product.cross_positions]
    if bolted:
        from .corner_box import corner_plates

        inset = series.end_plate.value / 1000 + radius
        wall = series.chord_wall.value / 1000
        parts, simple = [], []
        for y, z in pairs((-half, half), (-rise, rise)):
            parts.append(open_chord(y, z, length, radius, wall, sides=_SIDES))
            simple.append(tube((0., y, z), (length, y, z), 2 * radius, 16))
        for x, direction in ((0., 1), (length, -1)):
            parts.extend(corner_plates(product, x, direction, half, None, rise=rise))
    else:
        inset = series.frame_inset.value / 1000
        parts = list(_chords(product, length, half, rise, False))
        simple = list(_chords(product, length, half, rise, True))
    frames = inset, length - inset
    backbone = series.backbone_od is not None
    full = series.cross_tubes == "full-frames"
    framed = full or series.cross_tubes == "paired-frames"
    vertical = series.vertical_fork_frames
    uniform_ends = vertical and series.pin_layout != "horizontal-mixed"
    blocks = ()
    if series.stack_offset is not None:
        for x, direction in zip(frames, (1, -1)):
            for sy in (-1, 1):
                parts.append(corner_foot(series, x, direction, sy, False))
                simple.append(corner_foot(series, x, direction, sy, True))
    elif not vertical and not series.alternating_forks:
        setback = series.stack_inset.value / 1000
        blocks = setback, length - setback
        for x in blocks:
            parts.append(stacking_block(series, x, False))
            simple.append(stacking_block(series, x, True))
    cutback = product.frame_cutback.value / 1000 if framed and product.frame_cutback is not None else 0.
    small_tie_z = None
    if framed:
        if series.lower_tie_od is not None:
            small_tie_z = -rise
        elif series.upper_tie_od is not None:
            small_tie_z = rise
        # Only the paired layout omits the posts at odd stations.
        for i, x in enumerate(ties, 1):
            if series.intermediate_post_od is not None:
                post = series.intermediate_post_od.value / 2000
                for y in (-half, half):
                    parts.append(slender_post(x, y, rise, post, radius, _SIDES))
                for z in (-rise, rise):
                    parts.append(cross_tube(x, half, z, radius, radius, chord_sides=_SIDES))
            elif not full and i % 2:
                for z, size in ((-rise, series.lower_tie_od), (rise, series.upper_tie_od)):
                    diameter = size.value / 1000 if size is not None else 2 * radius
                    parts.append(fitted_tube((x, -half, z), (x, half, z), diameter, _SIDES,
                                             radius, chord_sides=_SIDES, cutback=cutback))
            else:
                frame, _ = corner_frame(x, half, radius, cutback, _SIDES, rise=rise)
                parts.append(frame)
    if backbone:
        for x in ties:
            for z in (-rise, rise):
                parts.append(cross_tube(x, half, z, radius, radius, chord_sides=_SIDES))
        stations = [inset, *ties, length - inset]
        for a, b in zip(stations, stations[1:]):
            parts.append(_rail(a, b, -rise, radius))
        simple.append(tube((inset, 0., -rise), (length - inset, 0., -rise), 2 * radius, 16))
    for x, sign in zip(frames, (-1, 1)):
        frame, _ = corner_frame(x, half, radius, cutback, _SIDES, rise=rise)
        parts.append(frame)
        if bolted or product.omit_gussets:
            continue
        # Frames with all tongues at one end carry the strips inside.
        centre = x + (-sign if uniform_ends else sign) * (radius + series.gusset_plate.value / 2000)
        parts.extend(_gussets(series, centre, half, rise))

    # Single ties follow the peaks and troughs of the side webs.
    z = -rise if product.first_diagonal == "up" else rise
    # Full frames are clear of the side saddles at both ends of each bay.
    trim = series.cross_tubes == "paired-frames" or series.stack_offset is not None or series.alternating_forks
    cuts = ties if trim else ()
    for i, (a, b) in enumerate(product.diagonal_spans):
        if i and not (backbone or framed):
            parts.append(cross_tube(ties[i - 1], half, z, radius, radius, chord_sides=_SIDES))
        for y in (-half, half):
            parts.append(_side_brace((a / 1000, y, z), (b / 1000, y, -z), brace, radius,
                                     cuts, small_tie_z=small_tie_z))
        z = -z
    z = -rise if product.first_section_brace == "up" else rise
    internal = series.section_brace_od.value / 1000 if series.section_brace_od is not None else brace
    for place in product.section_braces:
        x = place / 1000
        parts.append(fitted_tube((x, -half, z), (x, half, -z), internal, _SIDES, radius, chord_sides=_SIDES))
        z = -z

    reach = 0. if bolted else series.fork_reach.value / 1000
    up, turns = (0., 0., 1.), joint_turns(series)
    start, end = ("tongue", "fork") if uniform_ends else ("end_a", "end_b")
    tongue = series.tongue_reach.value / 1000 if series.tongue_reach is not None else reach
    depth = 0. if vertical or series.alternating_forks else series.stack_depth.value / 1000
    return Generated(
        standard=merge(parts), simple=merge(simple),
        symbol=(tuple(_bolted_plan(product, half, radius, length, frames, ties)) if bolted else
                tuple(_plan(series, half, radius, length, frames, ties, blocks, tongue_reach=tongue))),
        connections=(Connection(start, (0., 0., 0.), (-1., 0., 0.), up, turns),
                     Connection(end, (length, 0., 0.), (1., 0., 0.), up, turns)),
        expected_lo=(-tongue, -width / 2, -height / 2 - depth),
        expected_hi=(length + reach, width / 2, height / 2),
        estimated=(("diagonal_spans", "cross_positions")
                   + (() if backbone or series.alternating_forks else ("section_braces",))
                   + (("omit_gussets",) if product.omit_gussets else ())),
    )
