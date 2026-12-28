"""Plain mesh primitives. All lengths are in metres."""

import hashlib
import math
from collections.abc import Iterable, Iterator, Sequence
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
    on the axis; its bars are those of `plate_bars`. Each is cut off at the box from
    `lo` to `hi`; one left empty is left out. `bolts` is the distance between the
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
            yield from _holed_bar(axis, (low[axis], high[axis]), rect, holes, bolts[1], round_holes)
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
) -> Iterator[MeshData]:
    """A bar cut across into one cell for each hole, half way between neighbouring holes.

    The holes of a bar are every pairing of their places on the two axes, so the cells fill it.
    """
    places, cuts = [], []
    for k, (low, high) in enumerate(rect):
        places.append(sorted({hole[k] for hole in holes}))
        cuts.append([low, *((a + b) / 2 for a, b in zip(places[k], places[k][1:])), high])
    for u, u_span in zip(places[0], zip(cuts[0], cuts[0][1:])):
        for v, v_span in zip(places[1], zip(cuts[1], cuts[1][1:])):
            yield _cell(axis, span, (u_span, v_span), (u, v), diameter, round_holes)


def _cell(axis: int, span: Span, rect: Rect, centre: tuple[float, float], diameter: float, round_holes: bool) -> MeshData:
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
