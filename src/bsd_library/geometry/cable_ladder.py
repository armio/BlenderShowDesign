"""Open-top cable ladder with mixed fork ends and two swivel pairs."""

import math
from itertools import pairwise

from ..model import Product
from . import Connection, Generated, section_outside
from .cable_castor import cable_castor
from .cable_rail import end_rail
from .inset import fitted_tube
from .mesh import MeshData, merge
from .stacked_box import _chords, _plan


def _extrude(x, width, outline):
    """Extrude a simple YZ outline along X, allowing mirrored parts."""
    n = len(outline)
    perimeter = [*outline, outline[0]]
    if sum(y * v - z * u for (y, z), (u, v) in pairwise(perimeter)) < 0:
        outline = outline[::-1]
    vertices = tuple((u, y, z) for u in (x - width / 2, x + width / 2) for y, z in outline)
    faces = [(i, j, j + n, i + n) for i, j in pairwise([*range(n), 0])]
    faces.extend((tuple(reversed(range(n))), tuple(range(n, 2 * n))))
    return MeshData(vertices, tuple(faces))


def _arc(y, z, r, start, stop, count):
    for i in range(count + 1):
        a = start + (stop - start) * i / count
        yield y + r * math.cos(a), z + r * math.sin(a)


def _saddle(r, a, b, sides=64):
    """Chord skin between two angular limits, including the cut facets."""
    step = math.tau / sides

    def cut(angle):
        mid = (math.floor(angle / step) + .5) * step
        along = r * math.cos(step / 2) / math.cos(mid - angle)
        return along * math.cos(angle), along * math.sin(angle)

    return [cut(a), *(cut(i * step) for i in range(math.floor(a / step) + 1, math.ceil(b / step))
                      if a + 1e-10 < i * step < b - 1e-10), cut(b)]


def _tie(x, width, half, z, radius, cutback, simple):
    """Square or rectangular cross rail with both ends fitted to the chords."""
    angle = math.acos(cutback / radius)
    arc = _saddle(radius, -angle, angle, 16 if simple else 64)
    side = [(half - cutback, z - radius), *((half - y, z + h) for y, h in arc),
            (half - cutback, z + radius)]
    return _extrude(x, width, side + [(-y, h) for y, h in reversed(side)])


def _post(x, y, rise, radius, cutback):
    tube = fitted_tube((x, y, -rise), (x, y, rise), 2 * radius, 64, radius,
                       chord_sides=64, cutback=cutback)
    # The inner half of the lower saddle meets the mitre on the end rail.
    vertices = tuple((u, v, max(w, -rise + abs(y) - abs(v))) for u, v, w in tube.vertices)
    return MeshData(vertices, tube.faces)


def _support(x, y, rise, radius, run, width, thickness):
    """Angle support, cut flat at the rail and saddled at the upper chord."""
    height = 2 * rise - radius
    slope = math.atan2(height, run)
    spread = math.asin(thickness / (2 * radius))
    delta = thickness / (2 * math.sin(slope))
    bottom = [(run + delta, -height), (run - delta, -height)]
    arc = _saddle(radius, -slope - spread, -slope + spread)
    sign = 1 if y > 0 else -1
    return _extrude(x, width, [(y - sign * u, rise + v) for u, v in bottom + arc])


def _gusset(x, y, rise, r, thickness):
    """Rounded lug on the outer face of the post, relieved around the top chord."""
    side = 1 if y > 0 else -1
    outline = [(0., -3.25 * r), (1.375 * r, -1.4375 * r), (1.4375 * r, -1.125 * r)]
    outline += list(_arc(.9375 * r, .5 * r, .5 * r, 0, math.pi / 2, 8))
    outline.append((.5 * r, r))
    outline += _saddle(r, -math.pi / 2, math.pi / 3)[::-1]
    return _extrude(x, thickness, [(y - side * u, rise + v) for u, v in outline])


def _locator(x, half, top, r, s, simple):
    """Stepped locator with concave shoulders and small lower corner rounds."""
    depth, radius = s.locator_drop.value / 1000, s.locator_radius.value / 1000
    lip = .5 * r
    foot = half - radius - r / 16
    right = [(half, top)]
    right += list(_arc(half, top - lip - radius, radius, math.pi / 2, math.pi, 2 if simple else 12))
    right += list(_arc(foot - r / 8, top - depth + r / 8, r / 8, 0., -math.pi / 2, 1 if simple else 4))
    return _extrude(x, s.locator_width.value / 1000, right + [(-y, z) for y, z in reversed(right)])


def generate_cable_ladder(product: Product) -> Generated:
    """Keep the origin on the first pin plane, centred on the bare section."""
    s = product.series
    length = product.length.value / 1000
    width, height = section_outside(s)
    radius = s.chord_od.value / 2000
    half, rise = width / 2 - radius, height / 2 - radius
    cut = product.frame_cutback.value / 1000
    inset = s.frame_inset.value / 1000
    plate = s.gusset_plate.value / 1000
    reach = s.fork_reach.value / 1000
    rolling = product.rolling_height.value / 1000
    frames = inset, length - inset
    bars = sorted({x / 1000 for x, _, _ in product.castors})
    rails = tuple(x / 1000 for x in product.cross_positions)

    def assembly(simple):
        yield from _chords(product, length, half, rise, simple)
        for x, sign in zip(frames, (-1, 1)):
            yield end_rail(x, sign, half, -rise, radius, s.cross_wall.value / 1000, cut, simple)
            yield _locator(x, half, -height / 2, radius, s, simple)
            if not simple:
                for y in (-half, half):
                    yield _post(x, y, rise, radius, cut)
                    yield _gusset(x + sign * (radius + plate / 2), y, rise, radius, plate)
        for x in bars:
            yield _tie(x, s.castor_bar_width.value / 1000, half, -rise, radius, cut, simple)
        for x, y, yaw in product.castors:
            yield cable_castor(x / 1000, y / 1000, -height / 2, product.castor_diameter.value / 1000,
                               rolling - height, 2 * radius, simple, yaw=yaw,
                               stud_height=product.castor_stud_height.value / 1000)
        if simple:
            return
        for x in rails:
            yield _tie(x, 2 * radius, half, -rise, radius, cut, False)
        for place in product.internal_frames:
            for y in (-half, half):
                yield _support(place / 1000, y, rise, radius, s.support_run.value / 1000,
                               s.support_width.value / 1000, s.support_thickness.value / 1000)
        z = -rise if product.first_diagonal == "up" else rise
        for a, b in product.diagonal_spans:
            for y in (-half, half):
                yield fitted_tube((a / 1000, y, z), (b / 1000, y, -z), s.brace_od.value / 1000, 32,
                                  radius, chord_sides=64)
            z = -z

    up = (0., 0., 1.)
    return Generated(
        standard=merge(assembly(False)), simple=merge(assembly(True)),
        symbol=tuple(_plan(s, half, radius, length, frames, sorted((*rails, *bars)), ())),
        connections=(Connection("end_a", (0., 0., 0.), (-1., 0., 0.), up, 1),
                     Connection("end_b", (length, 0., 0.), (1., 0., 0.), up, 1)),
        expected_lo=(-reach, -width / 2, height / 2 - rolling),
        expected_hi=(length + reach, width / 2, height / 2),
        estimated=("diagonal_spans", "cross_positions", "castors", "internal_frames"),
    )
