"""Captured leg socket, including both captures and the flush tabs at each end."""

import math
from dataclasses import dataclass
from itertools import pairwise

from .mesh import MeshData


@dataclass(frozen=True)
class SquareSocket:
    """Metres. Bore and hole are radii. Slot is the full width of a tab."""

    radius: float
    bore: float
    height: float
    plate: float
    seat: float     # distance from centre to each frame contact
    reach: float    # radius of the free corner and distance to the two free edges
    chamfer: float
    slot: float
    hole: float
    pitch: float
    chord_seat: float | None = None

    @property
    def side(self) -> float:
        """Plate reach to the chord can differ from its reach to the end tie."""
        return self.seat if self.chord_seat is None else self.chord_seat


def _quarter(s, radius, sx, sy, simple):
    """From the X axis to the Y axis, stopping at each change in geometry."""
    if sx == sy:
        # The two radial boundaries are parallel to the diagonal. Compute
        # different angular spans on the two cylinders to match the flats.
        a = math.pi / 4 - math.asin(s.slot / (2 * radius))
    elif sx < 0:
        a = math.atan2(s.side - s.chamfer, s.seat)
    else:
        a = math.pi / 5
    end = math.pi / 2 if simple else math.acos(s.hole / radius)
    b = math.atan2(s.side, s.seat - s.chamfer) if sx < 0 < sy else math.pi / 2 - a
    if not 0 < a < math.pi / 4 < b < end:
        raise ValueError("The capture corners, tabs and transverse drill must be separate")
    count, middle = (2, 1) if simple else (12, 3)
    angles = (0., a, math.pi / 4, b, end)
    for (lo, hi), steps in zip(pairwise(angles), (count, middle, middle, count)):
        for i in range(steps):
            t = lo + (hi - lo) * i / steps
            x, y = radius * math.cos(t), radius * math.sin(t)
            if t == math.pi / 4:
                y = x
            yield sx * x, sy * y, 0.
    if not simple:
        # Both walls share X and Z at every sample on the transverse drill.
        for i in range(8):
            t = math.pi * i / 16
            x = s.hole * math.cos(t)
            yield sx * x, sy * math.sqrt(radius**2 - x**2), s.hole * math.sin(t)
    yield 0., sy * radius, 0. if simple else s.hole


def _capture(s, x, y):
    if x >= 0 and y <= 0:
        return x * s.reach / s.radius, y * s.reach / s.radius
    if x <= 0 and y >= 0:
        # Cut back the corner where the chord meets the end tie.
        scale = min(s.seat / -x if x else math.inf, s.side / y if y else math.inf,
                    (s.seat + s.side - s.chamfer) / (y - x))
        return x * scale, y * scale
    size = max(abs(x), abs(y))
    return (s.reach if x > 0 else s.seat) * x / size, (s.reach if y < 0 else s.side) * y / size


def _ring(s, simple):
    for sx, sy in ((1, 1), (-1, 1), (-1, -1), (1, -1)):
        outer = _quarter(s, s.radius, sx, sy, simple)
        inner = _quarter(s, s.bore, sx, sy, simple)
        rows = list(zip(outer, inner, strict=True))
        if sx != sy:
            rows.reverse()
        for (x, y, h), (u, v, _) in rows[:-1]:
            yield (x, y), (u, v), _capture(s, x, y), h


def square_socket(spec: SquareSocket, simple: bool) -> MeshData:
    """Centre the barrel at the origin, +X to midspan, +Y to the chord."""
    s = spec
    half, offset = s.height / 2, s.pitch / 2
    lip = half - s.plate
    if not (0 < s.hole < s.bore < s.radius < min(s.seat, s.side, s.reach)
            and 0 < s.slot < 2 * s.bore and abs(s.seat - s.side) < s.chamfer < min(s.seat, s.side)
            and s.seat + s.side - s.chamfer > math.sqrt(2) * s.radius
            and s.hole < offset < lip - s.hole and lip < half):
        raise ValueError("Invalid socket dimensions")
    vertices, faces = {}, []

    def face(*points, flip=False):
        ids = tuple(vertices.setdefault(p, len(vertices)) for p in points)
        faces.append(ids[::-1] if flip else ids)

    def levels(h):
        if simple:
            return (-lip, lip)
        return (-lip, -offset - h, -offset + h, offset - h, offset + h, lip)

    ring = list(_ring(s, simple))
    for (a, b, c, h), (d, e, f, k) in pairwise([*ring, ring[0]]):
        p, q = levels(h), levels(k)
        for i in range(0, len(p), 2):
            j = i + 1
            face((*a, p[i]), (*d, q[i]), (*d, q[j]), (*a, p[j]))
            face((*b, p[i]), (*e, q[i]), (*e, q[j]), (*b, p[j]), flip=True)
        if h or k:
            for i in range(1, 5):
                face((*a, p[i]), (*d, q[i]), (*e, q[i]), (*b, p[i]), flip=i % 2 == 0)
        for z, top in ((-lip, -half), (lip, half)):
            # Keep the flush tab faces separate from the surrounding plate.
            face((*a, top), (*d, top), (*e, top), (*b, top), flip=z < 0)
            face((*c, top), (*f, top), (*d, top), (*a, top), flip=z < 0)
            face((*c, z), (*f, z), (*d, z), (*a, z), flip=z > 0)
            face((*c, z), (*f, z), (*f, top), (*c, top), flip=z < 0)
            face((*b, z), (*e, z), (*e, top), (*b, top), flip=z > 0)
    return MeshData(tuple(vertices), tuple(faces))
