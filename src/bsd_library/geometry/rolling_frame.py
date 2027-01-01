"""Rolling fork trusses with two side panels between each pair of frames."""

import math
from itertools import product as pairs

from ..model import Product
from . import Connection, Generated, rectangle, section_outside
from .fork_frame import cross_tube
from .inset import fitted_tube
from .mesh import MeshData, merge
from .rolling_bar import _BAR_OFFSET, rolling_bars
from .round_fork import round_chord
from .stacked_box import _gussets, _plan


def _lower_rail(x, half, rise, radius, frame, drop):
    """Fit the off-centre bottom rail to both 64-sided chord surfaces."""
    step = math.tau / 64
    # At each chord vertex add the corresponding pair of generators on
    # the rail. Its two saddles then meet every flat along a straight edge.
    levels = {frame * math.sin(i * step) for i in range(-16, 17)}
    for i in range(-16, 17):
        h = radius * math.sin(i * step) + drop
        if abs(h) < frame and all(abs(h - k) > 1e-8 for k in levels):
            levels.add(h)
    indices, faces = {}, []

    def point(u, v, w):
        return indices.setdefault((x + u, v, w - rise - drop), len(indices))

    previous = None
    for h in sorted(levels):
        angle = math.asin((h - drop) / radius)
        normal = (math.floor(angle / step) + .5) * step
        cut = (radius * math.cos(step / 2) - (h - drop) * math.sin(normal)) / math.cos(normal)
        dx = math.sqrt(max(0., frame ** 2 - h ** 2))
        y = half - cut
        ring = (point(dx, -y, h), point(dx, y, h), point(-dx, y, h), point(-dx, -y, h))
        if previous is not None:
            for i in range(4):
                face = previous[i - 1], previous[i], ring[i], ring[i - 1]
                faces.append(tuple(dict.fromkeys(face)))
        previous = ring
    return MeshData(tuple(indices), tuple(faces))


def generate_rolling_frame(product: Product) -> Generated:
    s = product.series
    length = product.length.value / 1000
    width, height = section_outside(s)
    radius, frame = s.chord_od.value / 2000, s.cross_od.value / 2000
    half, rise = width / 2 - radius, height / 2 - radius
    ends = s.frame_inset.value / 1000, length - s.far_frame_inset.value / 1000
    drop = s.lower_tie_drop.value / 1000
    ties = tuple(place / 1000 for place in product.cross_positions)
    tongue = s.tongue_nose_radius.value / 1000
    reach = s.fork_reach.value / 1000

    def assembly(simple):
        chord = round_chord(s, length, simple)
        for y, z in pairs((-half, half), (-rise, rise)):
            yield MeshData(tuple((u, y + v, z + w) for u, v, w in chord.vertices), chord.faces)
        yield from rolling_bars(product, simple)
        if simple:
            return
        for x in (*ends, *ties):
            yield cross_tube(x, half, rise, radius, frame, chord_sides=64)
            yield _lower_rail(x, half, rise, radius, frame, drop)
            for y in (-half, half):
                yield fitted_tube((x, y, -rise), (x, y, rise), 2 * frame, 64, radius, chord_sides=64)
        for x, sign in zip(ends, (-1, 1)):
            centre = x + sign * (frame + s.gusset_plate.value / 2000)
            yield from _gussets(s, centre, half, rise, lower_drop=drop)
        z = -rise if product.first_diagonal == "up" else rise
        for a, b in product.diagonal_spans:
            for y in (-half, half):
                yield fitted_tube((a / 1000, y, z), (b / 1000, y, -z), s.brace_od.value / 1000,
                                  64, radius, chord_sides=64)
            z = -z
        z = -rise if product.first_section_brace == "up" else rise
        for place in product.section_braces:
            x = place / 1000
            yield fitted_tube((x, -half, z), (x, half, -z), s.section_brace_od.value / 1000,
                              64, radius, chord_sides=64)
            z = -z

    def plan():
        yield from _plan(s, half, radius, length, ends, ties, (), tongue_reach=tongue)
        side = s.castor_bar_width.value / 2000
        for x in sorted({u for u, _, _ in product.castors}):
            centre = x / 1000 + _BAR_OFFSET * .0254
            yield rectangle(centre - side, -half, centre + side, half)

    up = (0., 0., 1.)
    return Generated(
        standard=merge(assembly(False)), simple=merge(assembly(True)), symbol=tuple(plan()),
        connections=(Connection("tongue", (0., 0., 0.), (-1., 0., 0.), up, 1),
                     Connection("fork", (length, 0., 0.), (1., 0., 0.), up, 1)),
        expected_lo=(-tongue, -width / 2, height / 2 - product.rolling_height.value / 1000),
        expected_hi=(length + reach, width / 2, height / 2),
        estimated=("diagonal_spans", "cross_positions", "section_braces", "castors"),
    )
