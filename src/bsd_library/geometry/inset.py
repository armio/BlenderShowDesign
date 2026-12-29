"""Open chords, rectangular end frames and chamfered plates for box truss."""

import math
from collections.abc import Iterator

from ..model import Series
from .mesh import MeshData, Span, Vec3, box, clip_outline, plate_part, sleeve

# The flat sides of an open chord.
OPEN_SIDES = 40
# Of a brace in the side of a block, cut to fit the chords.
BRACE_SIDES = 24


def open_chord(
    u: float, v: float, end: float, radius: float, wall: float, *, start: float = 0.0, axis: int = 0
) -> MeshData:
    """A chord along `axis` from `start` to `end`, its centre line at `u` and `v` on the other two axes.

    The wall runs all the way through the chord, including the two exposed rims.
    """
    def circle(r):
        return [(u + r * math.cos(i * math.tau / OPEN_SIDES), v + r * math.sin(i * math.tau / OPEN_SIDES))
                for i in range(OPEN_SIDES)]

    return sleeve(axis, (start, end), circle(radius), circle(radius - wall))


def fitted_tube(
    p0: Vec3, p1: Vec3, diameter: float, sides: int, radius: float, cut: tuple[bool, bool] = (True, True)
) -> MeshData:
    """A brace between two chord axes. Cut both ends to the chords so the bore stays open.

    The chords run along x. An end that `cut` leaves out is flat, at its point.
    """
    dx, dy, dz = (b - a for a, b in zip(p0, p1))
    span = math.hypot(dy, dz)
    # In the end view (u, v) points along the brace and (v, -u) across it.
    u, v = dy / span, dz / span
    slope, scale = dx / span, math.dist(p0, p1) / span
    vertices = []
    for (x, y, z), sign, fitted in ((p0, 1, cut[0]), (p1, -1, cut[1])):
        for i in range(sides):
            angle = math.tau * i / sides
            across = diameter / 2 * math.cos(angle)
            along = sign * math.sqrt(max(0.0, radius**2 - across**2)) if fitted else 0.0
            vertices.append((x + slope * along - scale * diameter / 2 * math.sin(angle),
                             y + along * u + across * v, z + along * v - across * u))

    faces = []
    for i in range(sides):
        j = (i + 1) % sides
        faces.append((i, j, j + sides, i + sides))
    # Opposite samples with the same 'across' lie on one line parallel to X.
    # Close the saddle with strips along those lines, not a flat cap across the bore.
    for i in range(sides // 2):
        indices = (i, i + 1, sides - i - 1, -i % sides)
        strip = tuple(dict.fromkeys(indices))
        faces.extend((strip[::-1], tuple(k + sides for k in strip)))
    return MeshData(tuple(vertices), tuple(faces))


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
              centre: float, radius: float, sy: int, sz: int, axis: int = 0) -> MeshData:
    """One half of a vertical plate, from the midline to the chamfer, with one bolt hole.

    The plate is across `axis`. `inner`, `outer` and `sy` are along the first of the other two axes, `height` and `sz`
    along the second.
    """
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
    return sleeve(axis, span, edge, bore)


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
    holes = series.bolt_centres.value / 2000, series.bolt_hole.value / 2000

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
