"""Square box with staggered ties, underside blocks and mixed horizontal fork ends."""

import math
from itertools import product as pairs

from ..model import Product, Series
from . import Connection, Generated, joint_turns, rectangle, section_outside
from .fork_frame import corner_frame, cross_tube
from .horizontal_fork import horizontal_chord
from .inset import fitted_tube
from .mesh import MeshData, merge
from .stacking_block import stacking_block

_SIDES = 64


def _chords(series: Series, length: float, half: float, simple: bool):
    chord = horizontal_chord(series, length, simple)
    for y, z in pairs((-half, half), repeat=2):
        # Forks at the start are opposite across the section. Rotate the
        # other two chords about Z so every spotface still points upwards.
        sign = 1 if y * z < 0 else -1
        start = 0 if sign == 1 else length
        yield MeshData(tuple((start + sign * u, y + sign * v, z + w) for u, v, w in chord.vertices),
                       chord.faces)


def _gussets(series: Series, x: float, half: float):
    """Four flat diagonal strips clipped to the centre lines of the frame rails."""
    near = math.sqrt(2) * series.gusset_setback.value / 1000
    far = near + math.sqrt(2) * series.gusset_width.value / 1000
    shape = ((half, half - near), (half - near, half), (half - far, half), (half, half - far))
    depth = series.gusset_plate.value / 2000
    faces = ((3, 2, 1, 0), (4, 5, 6, 7), (0, 1, 5, 4), (1, 2, 6, 5), (2, 3, 7, 6), (3, 0, 4, 7))
    for sy, sz in pairs((-1, 1), repeat=2):
        vertices = tuple((u, sy * y, sz * z) for u in (x - depth, x + depth) for y, z in shape)
        yield MeshData(vertices, faces if sy == sz else tuple(f[::-1] for f in faces))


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
    width, _ = section_outside(series)
    radius, brace = series.chord_od.value / 2000, series.brace_od.value / 1000
    half = width / 2 - radius
    inset = series.frame_inset.value / 1000
    frames = inset, length - inset
    setback = series.stack_inset.value / 1000
    blocks = setback, length - setback
    ties = [x / 1000 for x in product.cross_positions]
    parts = list(_chords(series, length, half, False))
    simple = list(_chords(series, length, half, True))
    for x in blocks:
        parts.append(stacking_block(series, x, False))
        simple.append(stacking_block(series, x, True))
    for x, sign in zip(frames, (-1, 1)):
        frame, _ = corner_frame(x, half, radius, 0., _SIDES)
        parts.append(frame)
        centre = x + sign * (radius + series.gusset_plate.value / 2000)
        parts.extend(_gussets(series, centre, half))

    # A single tie at every interior peak or trough, on that face only.
    z = -half if product.first_diagonal == "up" else half
    for i, (a, b) in enumerate(product.diagonal_spans):
        if i:
            parts.append(cross_tube(ties[i - 1], half, z, radius, radius, chord_sides=_SIDES))
        for y in (-half, half):
            parts.append(fitted_tube((a / 1000, y, z), (b / 1000, y, -z), brace, _SIDES, radius,
                                     chord_sides=_SIDES))
        z = -z
    z = -half if product.first_section_brace == "up" else half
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
        expected_lo=(-reach, -width / 2, -width / 2 - series.stack_depth.value / 1000),
        expected_hi=(length + reach, width / 2, width / 2),
        estimated=("diagonal_spans", "cross_positions", "section_braces"),
    )
