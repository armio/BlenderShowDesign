"""Plain mesh primitives. All lengths are in metres."""

import hashlib
import math
from collections.abc import Iterable, Iterator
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


def ring(
    axis: int, span: tuple[float, float], width: float, height: float, bar: float, lo: Vec3, hi: Vec3
) -> Iterator[MeshData]:
    """A flat rectangular ring across the main axis `axis`, between the two places `span` on it.

    Its outline is `width` by `height`, in the order of the other two axes, and centred
    on the axis; its bars are `bar` wide. It is built as two uprights and two crossbars
    between them, each cut off at the box from `lo` to `hi`; one left empty is left out.
    """
    first, second = (k for k in range(3) if k != axis)
    w, h = width / 2, height / 2
    bars = (
        ((-w, bar - w), (-h, h)), ((w - bar, w), (-h, h)),
        ((bar - w, w - bar), (-h, bar - h)), ((bar - w, w - bar), (h - bar, h)),
    )
    for across, up in bars:
        ends = {axis: span, first: across, second: up}
        low = tuple(max(ends[k][0], lo[k]) for k in range(3))
        high = tuple(min(ends[k][1], hi[k]) for k in range(3))
        # More than the noise of the arithmetic above, so that no sliver is made.
        if all(b - a > 1e-9 for a, b in zip(low, high)):
            yield box(low, high)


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
