"""Plain mesh primitives. All lengths are in metres."""

import collections
import hashlib
import math
from collections.abc import Callable, Iterable, Iterator, Sequence
from dataclasses import dataclass

Vec3 = tuple[float, float, float]


@dataclass(frozen=True)
class MeshData:
    vertices: tuple[Vec3, ...]
    faces: tuple[tuple[int, ...], ...]


def tube(p0: Vec3, p1: Vec3, od: float, sides: int) -> MeshData:
    """A closed prism from `p0` to `p1` with its vertices on the circle of diameter `od`.

    `sides` is a multiple of 4, so a tube along a main axis has vertices on both
    other main axes and its bounding box across is exactly `od`.
    """
    if sides < 4 or sides % 4:
        raise ValueError(f"sides must be a multiple of 4, not {sides}")
    length = math.dist(p0, p1)
    d = tuple((b - a) / length for a, b in zip(p0, p1))
    # The first ring direction is the main axis least aligned with the tube, made square to it.
    axis = min(range(3), key=lambda k: abs(d[k]))
    u = [(k == axis) - d[axis] * d[k] for k in range(3)]
    norm = math.hypot(*u)
    u = [c / norm for c in u]
    v = (d[1] * u[2] - d[2] * u[1], d[2] * u[0] - d[0] * u[2], d[0] * u[1] - d[1] * u[0])
    radius = od / 2
    ring = []
    for i in range(sides):
        angle = 2 * math.pi * i / sides
        cos, sin = math.cos(angle), math.sin(angle)
        ring.append(tuple(radius * (cos * u[k] + sin * v[k]) for k in range(3)))
    vertices = tuple(tuple(c + o for c, o in zip(end, offset)) for end in (p0, p1) for offset in ring)
    # Every face winds so that its normal points outwards.
    walls = tuple((i, (i + 1) % sides, (i + 1) % sides + sides, i + sides) for i in range(sides))
    caps = (tuple(reversed(range(sides))), tuple(range(sides, 2 * sides)))
    return MeshData(vertices, walls + caps)


def box(lo: Vec3, hi: Vec3) -> MeshData:
    """A closed box between the corners `lo` and `hi`."""
    # Vertex index bits: 1 is the high x, 2 the high y, 4 the high z.
    vertices = tuple((x, y, z) for z in (lo[2], hi[2]) for y in (lo[1], hi[1]) for x in (lo[0], hi[0]))
    faces = (
        (0, 4, 6, 2), (1, 3, 7, 5),  # -x, +x
        (0, 1, 5, 4), (2, 6, 7, 3),  # -y, +y
        (0, 2, 3, 1), (4, 5, 7, 6),  # -z, +z
    )
    return MeshData(vertices, faces)


Span = tuple[float, float]
# A rectangle across a plate: where it lies on the first axis, and on the second.
Rect = tuple[Span, Span]

Point = tuple[float, float]
# A flat convex shape across a plate: its corners in order, from the first direction towards the second.
Outline = tuple[Point, ...]

HOLE_SIDES = 8


def plate_bars(width: float, height: float, bar: float, along: int | None = None) -> tuple[Rect, ...]:
    """The bars of a flat plate of outline `width` by `height`, centred, each bar `bar` wide.

    With `along` None they are a ring: two uprights and two crossbars between them.
    Else there are two, at opposite edges, each running the whole outline along the
    first direction (0, the width) or the second (1, the height).
    """
    w, h = width / 2, height / 2
    if along == 0:
        return (((-w, w), (-h, bar - h)), ((-w, w), (h - bar, h)))
    uprights = (((-w, bar - w), (-h, h)), ((w - bar, w), (-h, h)))
    if along == 1:
        return uprights
    return (*uprights, ((bar - w, w - bar), (-h, bar - h)), ((bar - w, w - bar), (h - bar, h)))


def bolt_places(centres: float) -> tuple[tuple[float, float], ...]:
    """Where the four bolt holes of a plate are, from the centre of the section."""
    half = centres / 2
    return ((-half, -half), (half, -half), (half, half), (-half, half))


def hole_fits(place: tuple[float, float], diameter: float, rect: Rect) -> bool:
    """Whether the whole circle of a hole at `place` lies inside `rect` and touches no edge of it."""
    radius = diameter / 2
    # More than the noise of the arithmetic, so that a hole that touches does not count.
    return all(low + 1e-9 < c - radius and c + radius < high - 1e-9 for c, (low, high) in zip(place, rect))


def ring(
    axis: int, span: Span, width: float, height: float, bar: float, lo: Vec3, hi: Vec3,
    along: int | None = None, bolts: tuple[float, float] | None = None,
    *, round_holes: bool = False,
) -> Iterator[MeshData]:
    """The bars of a flat plate across the main axis `axis`, between the two places `span` on it.

    Its outline is `width` by `height`, in the order of the other two axes, and centred
    on the axis; its bars are those of `plate_bars`, one mesh for each in their order.
    Each is one closed solid, cut off at the box from `lo` to `hi`; one left empty is
    left out. `bolts` is the distance between the
    centres of the holes and their diameter; a hole that does not fit a bar as cut off
    is left out.
    """
    first, second = (k for k in range(3) if k != axis)
    for across, up in plate_bars(width, height, bar, along):
        ends = {axis: span, first: across, second: up}
        low = tuple(max(ends[k][0], lo[k]) for k in range(3))
        high = tuple(min(ends[k][1], hi[k]) for k in range(3))
        # More than the noise of the arithmetic above, so that no sliver is made.
        if not all(b - a > 1e-9 for a, b in zip(low, high)):
            continue
        rect = ((low[first], high[first]), (low[second], high[second]))
        holes = [] if bolts is None else [p for p in bolt_places(bolts[0]) if hole_fits(p, bolts[1], rect)]
        if holes:
            yield _holed_bar(axis, (low[axis], high[axis]), rect, holes, bolts[1], round_holes)
        else:
            yield box(low, high)


def recessed_bars(
    axis: int, span: Span, width: float, height: float, bar: float, lo: Vec3, hi: Vec3,
    up: int, bolts: tuple[float, float] | None, radius: float, recess: float,
) -> Iterator[MeshData]:
    """Side plates with a circular shoulder at each chord and a lower ledge towards the opening."""
    # Keep the holes in the straight part of each bar. On a vertical way the first
    # axis across the plate points up, so the bar runs along the section's width.
    dims = [width, height]
    half, edge = dims[up] / 2, dims[1 - up] / 2
    dims[up] -= 2 * radius
    yield from ring(axis, span, *dims, bar, lo, hi, up, bolts, round_holes=True)

    vertical = [k for k in range(3) if k != axis][up]
    across = 3 - axis - vertical
    depth = max(span[0], lo[axis]), min(span[1], hi[axis])
    if depth[1] - depth[0] <= 1e-9:
        return
    for side in (-1, 1):
        # Coordinates of a shoulder start at the outer edge and the chord centre line.
        # A block can cut it short on either axis. A straight has the full section.
        start = max(0.0, edge - (hi[across] if side > 0 else -lo[across]))
        for sign in (-1, 1):
            rise = (hi[vertical] if sign > 0 else -lo[vertical]) - (half - radius)
            if start >= bar - 1e-9 or rise <= 1e-9:
                continue
            profile = _shoulder(radius, recess, bar, start, min(rise, radius))
            vertices = []
            for x in depth:
                for u, v in profile:
                    p = [0.0, 0.0, 0.0]
                    p[axis], p[across], p[vertical] = x, side * (edge - u), sign * (half - radius + v)
                    vertices.append(tuple(p))
            n = len(profile)
            cap = tuple(range(n))
            faces = [cap[::-1], tuple(range(n, 2 * n))]
            faces.extend((i, j, j + n, i + n) for i, j in zip(cap, cap[1:] + cap[:1]))
            # A reflection of either axis reverses the winding. So does a left-handed basis.
            if (side != sign) != ((axis + 1) % 3 != across):
                faces = [face[::-1] for face in faces]
            yield MeshData(tuple(vertices), tuple(faces))


def _shoulder(radius: float, recess: float, bar: float, start: float, rise: float) -> list[Span]:
    """Clockwise profile, clipped to the sides of the block. The arc meets the ledge at its exact height."""
    ledge = radius - recess
    stop = radius + math.sqrt(radius**2 - ledge**2)
    # Sample at 15 degree intervals and include both intersections with a clipped top.
    cut = math.sqrt(radius**2 - rise**2)
    samples = [radius * (1 - math.cos(i * math.pi / 12)) for i in range(1, 12)]
    points = [(start, 0.0)]
    for u in sorted([start, *samples, radius - cut, radius + cut, stop]):
        if start <= u <= stop:
            v = min(rise, math.sqrt(max(0.0, radius**2 - (u - radius)**2)))
            if math.dist(points[-1], (u, v)) > 1e-9:
                points.append((u, v))
    if start > stop:
        points.append((start, min(ledge, rise)))
    points.extend([(bar, min(ledge, rise)), (bar, 0.0)])
    return points


def _holed_bar(
    axis: int, span: Span, rect: Rect, holes: list[tuple[float, float]], diameter: float, round_holes: bool
) -> MeshData:
    """A bar with its holes, as one solid.

    It is built as one cell for each hole, cut half way between neighbouring holes, and the cells are welded. The
    holes of a bar are every pairing of their places on the two axes, so the cells fill it.
    """
    places, cuts = [], []
    for k, (low, high) in enumerate(rect):
        places.append(sorted({hole[k] for hole in holes}))
        cuts.append([low, *((a + b) / 2 for a, b in zip(places[k], places[k][1:])), high])
    return weld(
        _cell(axis, span, (u_span, v_span), (u, v), diameter, round_holes)
        for u, u_span in zip(places[0], zip(cuts[0], cuts[0][1:]))
        for v, v_span in zip(places[1], zip(cuts[1], cuts[1][1:])))


def _cell(
    axis: int, span: Span, rect: Rect, centre: tuple[float, float], diameter: float, round_holes: bool
) -> MeshData:
    """A closed part filling `rect` between the places `span` on `axis`, with a round hole through it."""
    (u0, u1), (v0, v1) = rect
    cu, cv = centre
    # Eight points round the rectangle, and eight round the hole, both from the first axis towards the second.
    outer = ((u1, cv), (u1, v1), (cu, v1), (u0, v1), (u0, cv), (u0, v0), (cu, v0), (u1, v0))
    if round_holes:
        outer = tuple(point for a, b in zip(outer, outer[1:] + outer[:1])
                      for point in (a, ((a[0] + b[0]) / 2, (a[1] + b[1]) / 2)))
    radius = diameter / 2
    n = len(outer)
    angles = [2 * math.pi * i / n for i in range(n)]
    inner = [(cu + radius * math.cos(a), cv + radius * math.sin(a)) for a in angles]
    return sleeve(axis, span, outer, inner)


def sleeve(axis: int, span: Span, outer: Sequence[Span], inner: Sequence[Span]) -> MeshData:
    """Extrude paired outer and inner loops, both counterclockwise, leaving the centre open."""
    n = len(outer)
    first, second = (k for k in range(3) if k != axis)
    vertices = []
    for place in span:
        for u, v in (*outer, *inner):
            vertex = [0.0, 0.0, 0.0]
            vertex[axis], vertex[first], vertex[second] = place, u, v
            vertices.append(tuple(vertex))
    top = 2 * n
    faces = []
    for i in range(n):
        j = (i + 1) % n
        faces += (
            (top + i, top + j, top + n + j, top + n + i),  # the face at the end of the span
            (i, n + i, n + j, j),  # the face at its start
            (i, j, top + j, top + i),  # the outer wall
            (n + j, n + i, top + n + i, top + n + j),  # the wall of the hole
        )
    # The winding above is outwards where (first, second, axis) is right-handed: not across y.
    if axis == 1:
        faces = [face[::-1] for face in faces]
    return MeshData(tuple(vertices), tuple(faces))


def corner_parts(width: float, height: float, od: float, reach: float) -> tuple[Outline, ...]:
    """The outlines of a plate of four corner parts on a section of `width` by `height`, in the order of `bolt_places`.

    A part is a right triangle whose short edges lie on the centre lines of the chords, of diameter `od`, and
    reach `reach` in from the outer faces of the section. Its right-angle corner is cut off so that the cut just
    touches the chord.
    """
    chord = od / 2
    cut = chord * (1 + math.sqrt(2))
    # Each corner as how far in from the two outer faces at its own corner of the section it is.
    inwards = ((cut, chord), (reach, chord), (chord, reach), (chord, cut))
    parts = []
    for x, y in CORNERS_OF_SECTION:
        outline = tuple((x * (width / 2 - u), y * (height / 2 - v)) for u, v in inwards)
        # Mirrored once, the corners run the other way round.
        parts.append(outline if x == y else outline[::-1])
    return tuple(parts)


def corner_bands(width: float, height: float, od: float, reach: float, thickness: float) -> tuple[Outline, ...]:
    """What of each corner part lies within `thickness` of its long edge: the cross-sections of the strips."""
    return tuple(
        _beside(outline, lambda point: thickness - long_edge_depth(point, corner, width, height, od, reach))
        for outline, corner in zip(corner_parts(width, height, od, reach), CORNERS_OF_SECTION))


def corner_spans(width: float, od: float, reach: float) -> tuple[Span, Span]:
    """Where the corner parts lie along a side of length `width`, from its middle."""
    half, chord = width / 2, od / 2
    return ((chord - half, reach - half), (half - reach, half - chord))


def corner_holes(up: int, centres: float, inner: float | None = None) -> tuple[tuple[Point, ...], ...]:
    """The holes of each corner part, in the order of `corner_parts`: the outer one, then with `inner` the inner one.

    The two stand side by side along the direction that is not `up`, `centres` and `inner` apart from the holes of
    the parts beside them.
    """
    holes = []
    for outer in bolt_places(centres):
        if inner is None:
            holes.append((outer,))
            continue
        second = list(outer)
        second[1 - up] = math.copysign(inner / 2, outer[1 - up])
        holes.append((outer, tuple(second)))
    return tuple(holes)


def hole_inside(place: Point, diameter: float, outline: Outline) -> bool:
    """Whether the whole circle of a hole at `place` lies inside `outline` and touches no edge of it.

    An outline with an edge of no length, two equal points next to each other, holds no hole.
    """
    # More than the noise of the arithmetic, so that a hole that touches does not count. The distance to an edge
    # is compared times its length, so that nothing is divided by the length of an edge that has none.
    return bool(outline) and all(
        (x1 - x0) * (place[1] - y0) - (y1 - y0) * (place[0] - x0)
        > (diameter / 2 + 1e-9) * math.hypot(x1 - x0, y1 - y0)
        for (x0, y0), (x1, y1) in zip(outline, outline[1:] + outline[:1]))


def clip_outline(outline: Outline, rect: Rect) -> Outline:
    """What of `outline` lies inside `rect`, or () if nothing with an area does."""
    points = list(outline)
    for k, (low, high) in enumerate(rect):
        for limit, sign in ((low, 1), (high, -1)):
            kept = []
            for a, b in zip(points[-1:] + points[:-1], points):
                before, after = sign * (a[k] - limit), sign * (b[k] - limit)
                if (before < 0) != (after < 0):
                    t = before / (before - after)
                    kept.append(tuple(p + t * (q - p) for p, q in zip(a, b)))
                if after >= 0:
                    kept.append(b)
            points = kept
    apart = _apart(points)
    if len(apart) < 3 or any(max(values) - min(values) <= 1e-9 for values in zip(*apart)):
        return ()
    return apart


def _apart(points: Sequence[Point]) -> Outline:
    """`points` without those that fall on the one before them."""
    # A cut through a corner, or next to it but for noise of the arithmetic, gives the same point twice.
    apart: list[Point] = []
    for point in points:
        if not apart or math.dist(point, apart[-1]) > 1e-9:
            apart.append(point)
    while len(apart) > 1 and math.dist(apart[-1], apart[0]) <= 1e-9:
        apart.pop()
    return tuple(apart)


def _beside(outline: Outline, value: Callable[[Point], float]) -> Outline:
    """What of `outline` lies where `value`, which is linear, is not below zero, or () if nothing with an area does."""
    kept = []
    for a, b in zip(outline[-1:] + outline[:-1], outline):
        before, after = value(a), value(b)
        if (before < 0) != (after < 0):
            t = before / (before - after)
            kept.append(tuple(p + t * (q - p) for p, q in zip(a, b)))
        if after >= 0:
            kept.append(b)
    apart = _apart(kept)
    # More than the noise of the arithmetic: an outline cut at its edge leaves a line, which has no area.
    area = sum(x0 * y1 - x1 * y0 for (x0, y0), (x1, y1) in zip(apart, apart[1:] + apart[:1])) / 2
    return apart if len(apart) >= 3 and area > 1e-12 else ()


# Which corner of the section each of the four parts is in, in the order of `bolt_places`.
CORNERS_OF_SECTION = ((-1, -1), (1, -1), (1, 1), (-1, 1))


def long_edge_depth(
    point: Point, corner: tuple[int, int], width: float, height: float, od: float, reach: float
) -> float:
    """How far `point` is inside the long edge of the part in `corner`, square to that edge; the sizes are those
    of `corner_parts`."""
    inwards = width / 2 - corner[0] * point[0] + height / 2 - corner[1] * point[1]
    return (reach + od / 2 - inwards) / math.sqrt(2)


def plate_part(axis: int, span: Span, outline: Outline, hole: tuple[Point, float] | None = None) -> MeshData:
    """A closed part of the shape of `outline` between the places `span` on `axis`.

    `hole` is the place and diameter of a round hole through it; the caller guarantees that it is `hole_inside`.
    """
    if hole is None:
        outer, inner, rays = list(outline), [], []
    else:
        outer, inner, rays = _rays(outline, *hole)
    first, second = (k for k in range(3) if k != axis)
    vertices = []
    for place in span:
        for u, v in (*outer, *inner):
            vertex = [0.0, 0.0, 0.0]
            vertex[axis], vertex[first], vertex[second] = place, u, v
            vertices.append(tuple(vertex))
    m, n = len(outer), len(inner)
    top = m + n
    faces = [(i, (i + 1) % m, top + (i + 1) % m, top + i) for i in range(m)]  # the outer wall
    if hole is None:
        # The faces at the end of the span and at its start.
        faces += (tuple(range(top, top + m)), tuple(range(m - 1, -1, -1)))
    for i in range(n):
        j = (i + 1) % n
        # The stretch of the outline from one ray to the next.
        stretch = [(rays[i] + step) % m for step in range((rays[j] - rays[i]) % m + 1)]
        faces += (
            (*(top + k for k in stretch), top + m + j, top + m + i),  # the face at the end of the span
            (m + i, m + j, *reversed(stretch)),  # the face at its start
            (m + j, m + i, top + m + i, top + m + j),  # the wall of the hole
        )
    # As in `_cell`, the winding above is not outwards across y.
    if axis == 1:
        faces = [face[::-1] for face in faces]
    return MeshData(tuple(vertices), tuple(faces))


def _rays(outline: Outline, centre: Point, diameter: float) -> tuple[list[Point], list[Point], list[int]]:
    """The points round a holed part and round its hole, both from the first direction towards the second.

    A ray from the centre of the hole through each of its vertices meets the outline. The points round the part are
    its corners and where the rays meet it; the third list says which of them each ray meets.
    """
    edges = list(zip(outline, outline[1:] + outline[:1]))
    inner, hits = [], []
    for i in range(HOLE_SIDES):
        angle = 2 * math.pi * i / HOLE_SIDES
        ray = (math.cos(angle), math.sin(angle))
        inner.append(tuple(c + diameter / 2 * d for c, d in zip(centre, ray)))
        # The ray leaves a convex outline by the nearest of the edges that it goes out towards.
        reaches = []
        for k, ((x0, y0), (x1, y1)) in enumerate(edges):
            outwards = ray[0] * (y1 - y0) - ray[1] * (x1 - x0)
            if outwards > 0:
                reaches.append((((x0 - centre[0]) * (y1 - y0) - (y0 - centre[1]) * (x1 - x0)) / outwards, k))
        distance, k = min(reaches)
        hits.append((k, tuple(c + distance * d for c, d in zip(centre, ray))))
    outer: list[Point] = []
    rays = [0] * HOLE_SIDES
    for k, (start, end) in enumerate(edges):
        between = []
        for i, (edge, point) in enumerate(hits):
            # A ray through a corner makes no second point there.
            if math.dist(point, start) <= 1e-9:
                rays[i] = len(outer)
            elif edge == k and math.dist(point, end) > 1e-9:
                between.append((math.dist(point, start), i, point))
        outer.append(start)
        for _, i, point in sorted(between):
            rays[i] = len(outer)
            outer.append(point)
    return outer, inner, rays


def corner_plate(
    axis: int, span: Span, width: float, height: float, od: float, reach: float, lo: Vec3, hi: Vec3,
    up: int, bolts: tuple[float, float] | None = None, inner: float | None = None,
    *, back: float = 0.0, outer: int = 0, tube: tuple[int, Span, float] | None = None,
) -> Iterator[MeshData]:
    """The four corner parts of a flat plate across the main axis `axis`, between the two places `span` on it.

    The section is `width` by `height`, in the order of the other two axes, and centred on the axis; `od`, `reach`
    and the parts are those of `corner_parts`, cut off at the box from `lo` to `hi`. `up` is which of those two
    directions is up. `bolts` is the distance between the centres of the outer holes and the diameter of a hole,
    and `inner` the distance between those of the inner ones, as for `corner_holes`. With both, a part that keeps
    its two holes is built from two cells, one for each hole; every part is given as one solid. A hole that does not
    fit its cell as cut off is left out. There is one mesh for each part of which something is left, in the order of
    `corner_parts`.

    With `back`, a strip stands behind the long edge of each part, part and strip being one solid. It is the band
    of the part within one plate thickness of that edge, and runs `back` beyond the plate's inner face; `outer` is
    which end of `span` is the plate's outer face. `tube` is an open tube that the strips must not stand in: which
    of the two directions across the plate (0 or 1) leads to it from the middle, where on that direction its
    centre line is on the low and the high side, and its radius. It lies along the other of the two directions,
    its centre line one radius behind the plate, and the strips are cut off round its outside.
    """
    first, second = (k for k in range(3) if k != axis)
    thickness = span[1] - span[0]
    face, inwards = span[outer], -1 if outer else 1
    # How far behind the outer face the strips end, cut off at the box.
    deep = min(thickness + back, hi[axis] - face if inwards > 0 else face - lo[axis]) if back else 0.0
    ends = (max(span[0], lo[axis]), min(span[1], hi[axis]))
    # More than the noise of the arithmetic, so that no sliver is made.
    if not ends[1] - ends[0] > 1e-9:
        return
    level = 1 - up
    holes = ((None,),) * 4 if bolts is None else corner_holes(up, bolts[0], inner)
    for outline, corner, places in zip(corner_parts(width, height, od, reach), CORNERS_OF_SECTION, holes):
        inside = [(lo[first], hi[first]), (lo[second], hi[second])]
        if len(places) == 1:
            cells = [(places[0], inside)]
        else:
            # Cut square to level half way between the two holes; the cell of the outer one comes first.
            side = math.copysign(1.0, places[0][level])
            cut = side * (bolts[0] + inner) / 4
            low, high = inside[level]
            halves = [(low, min(high, cut)), (max(low, cut), high)]
            if side > 0:
                halves.reverse()
            cells = []
            for place, kept in zip(places, halves):
                rect = list(inside)
                rect[level] = kept
                cells.append((place, rect))
        def behind(point: Point) -> float:
            return long_edge_depth(point, corner, width, height, od, reach) - thickness

        band: Outline = ()
        if deep > thickness + 1e-9:
            band = _beside(outline, lambda point: -behind(point))
            band = clip_outline(band, tuple(inside)) if band else ()

        def plain(rect: Sequence[Span]) -> Outline:
            shape = clip_outline(outline, tuple(rect))
            # The strip's cell takes the band.
            return _beside(shape, behind) if band and shape else shape

        shapes = [(place, plain(rect)) for place, rect in cells]
        shapes = [(place, shape) for place, shape in shapes if shape]
        if not shapes and not band:
            continue
        fitting = [(place, bolts[1]) for place, shape in shapes
                   if place is not None and hole_inside(place, bolts[1], shape)]
        if len(fitting) == 2:
            parts = [plate_part(axis, ends, shape, hole) for (_, shape), hole in zip(shapes, fitting)]
        elif shapes:
            # No cut is made where no second hole needs one.
            shape = shapes[0][1] if len(shapes) == 1 else plain(inside)
            parts = [plate_part(axis, ends, shape, fitting[0] if fitting else None)]
        else:
            parts = []
        if not band:
            yield parts[0] if len(parts) == 1 else weld(parts)
            continue
        # The points of the holed cells on the line that they share with the strip's cell.
        points = [(v[first], v[second]) for part in parts for v in part.vertices]
        shared = [point for point in points if abs(behind(point)) <= 1e-9]
        cut = None
        if tube is not None:
            across, at, radius = tube
            cut = (across, abs(at[corner[across] > 0]), radius)
        levels = _strip_levels(thickness, deep, None if cut is None else cut[2])
        outlines = [_strip_outline(band, shared, behind, corner, cut, depth - thickness) for depth in levels]
        places = [face + inwards * depth for depth in levels]
        if inwards < 0:
            places, outlines = places[::-1], outlines[::-1]
        yield weld([*parts, _loft(axis, places, outlines)])


def _strip_levels(thickness: float, deep: float, radius: float | None) -> list[float]:
    """The depths behind the plate's outer face at which a strip has a cross-section, from that face to `deep`.

    With `radius`, the strip is cut round a tube of it that lies against the plate, sampled every 15 degrees.
    """
    levels = [0.0, thickness]
    if radius is not None:
        for step in range(1, 12):
            depth = thickness + radius * (1 - math.cos(step * math.pi / 12))
            if depth >= deep - 1e-9:
                break
            levels.append(depth)
    return [*levels, deep]


def _strip_outline(
    band: Outline, shared: list[Point], behind: Callable[[Point], float], corner: tuple[int, int],
    cut: tuple[int, float, float] | None, past: float,
) -> Outline:
    """The cross-section of a strip `past` metres behind the plate's inner face, the same number of points for each.

    `band` is its outline at the plate. The edge of it that the holed cells share gets their points in `shared`,
    each at the same share of the way along the edge. `cut` is which direction across leads to an open tube, how
    far from the middle the tube's centre line is that way, and its radius. Only the ends of the part, on the centre
    lines of the chords, reach into the tube.
    """
    def moved(point: Point) -> Point:
        if cut is None or past <= 0:
            return point
        across, at, radius = cut
        # Half the tube's width at this depth: nothing at the plate, its radius at its centre line.
        half = math.sqrt(max(0.0, radius**2 - (radius - past)**2))
        shift = max(0.0, corner[across] * point[across] - (at - half))
        # Along the long edge, which keeps the point on its two faces.
        new = list(point)
        new[across] -= corner[across] * shift
        new[1 - across] += corner[1 - across] * shift
        return tuple(new)

    outline = []
    for a, b in zip(band, band[1:] + band[:1]):
        outline.append(moved(a))
        if abs(behind(a)) > 1e-9 or abs(behind(b)) > 1e-9:
            continue
        length = math.dist(a, b)
        # Two cells that meet on the line have their own copies of a point there, often a rounding step apart.
        shares: list[float] = []
        along = 0.0
        for distance in sorted(math.dist(a, p) for p in shared
                               if 1e-9 < math.dist(a, p) < length - 1e-9):
            if distance - along > 1e-9:
                shares.append(distance / length)
                along = distance
        start, stop = moved(a), moved(b)
        outline.extend(tuple(p + share * (q - p) for p, q in zip(start, stop)) for share in shares)
    return tuple(outline)


def _loft(axis: int, places: list[float], outlines: list[Outline]) -> MeshData:
    """A closed part through the outlines across `axis` at the places on it, which rise.

    The outlines have the same number of points, counterclockwise from the first direction towards the second.
    """
    first, second = (k for k in range(3) if k != axis)
    vertices = []
    for place, outline in zip(places, outlines):
        for u, v in outline:
            vertex = [0.0, 0.0, 0.0]
            vertex[axis], vertex[first], vertex[second] = place, u, v
            vertices.append(tuple(vertex))
    n = len(outlines[0])
    faces = [(a + i, a + (i + 1) % n, a + n + (i + 1) % n, a + n + i)
             for a in range(0, n * (len(places) - 1), n) for i in range(n)]
    faces += (tuple(range(n - 1, -1, -1)), tuple(range(len(vertices) - n, len(vertices))))
    # As in `_cell`, the winding above is not outwards across y.
    if axis == 1:
        faces = [face[::-1] for face in faces]
    return MeshData(tuple(vertices), tuple(faces))


def weld(cells: Iterable[MeshData]) -> MeshData:
    """The cells as one mesh: vertices that lie on each other are one, and two faces that lie on each other go.

    The caller guarantees that two cells meet on whole faces or not at all.
    """
    vertices: list[Vec3] = []
    faces: list[tuple[int, tuple[int, ...]]] = []  # each face with the number of its cell
    for number, cell in enumerate(cells):
        # Vertices of one cell are never joined to each other: only those kept from earlier cells are looked at.
        earlier = len(vertices)
        index = []
        for vertex in cell.vertices:
            found = next((i for i in range(earlier) if math.dist(vertices[i], vertex) <= 1e-9), None)
            if found is None:
                found = len(vertices)
                vertices.append(vertex)
            index.append(found)
        faces += ((number, tuple(index[i] for i in face)) for face in cell.faces)
    cells_of = collections.defaultdict(set)
    for number, face in faces:
        cells_of[frozenset(face)].add(number)
    kept = [face for _, face in faces if len(cells_of[frozenset(face)]) == 1]
    renumbered = {old: new for new, old in enumerate(sorted({i for face in kept for i in face}))}
    return MeshData(tuple(vertices[i] for i in renumbered),
                    tuple(tuple(renumbered[i] for i in face) for face in kept))


def merge(parts: Iterable[MeshData]) -> MeshData:
    vertices: list[Vec3] = []
    faces: list[tuple[int, ...]] = []
    for part in parts:
        offset = len(vertices)
        vertices.extend(part.vertices)
        faces.extend(tuple(i + offset for i in face) for face in part.faces)
    return MeshData(tuple(vertices), tuple(faces))


def bounds(mesh: MeshData) -> tuple[Vec3, Vec3]:
    axes = tuple(zip(*mesh.vertices))
    return tuple(min(a) for a in axes), tuple(max(a) for a in axes)


def digest(mesh: MeshData) -> str:
    """8 hex characters that change when the shape changes."""
    # Adding 0.0 turns -0.0 into 0.0, which would otherwise read differently.
    vertices = tuple(tuple(round(c, 6) + 0.0 for c in vertex) for vertex in mesh.vertices)
    return hashlib.sha256(repr((vertices, mesh.faces)).encode("ascii")).hexdigest()[:8]
