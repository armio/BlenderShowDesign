"""Straights with a slotted fork and a mating tongue on each chord."""

import math
from itertools import pairwise

from ..model import Product, Series
from . import Connection, Generated, joint_turns, section_outside
from .fork import fork, tongue
from .fork_frame import frame
from .inset import fitted_tube
from .mesh import MeshData, merge
from .skew import skew_tube


def _chord(series: Series, length: float, simple: bool) -> MeshData:
    """Bridge the two open ends directly, without internal faces at the seams."""
    dimensions = (series.chord_od.value / 2000, series.fork_pin.value / 2000, series.fork_reach.value / 1000,
                  series.fork_nose_radius.value / 1000, series.fork_root.value / 1000,
                  series.fork_root_radius.value / 1000)
    shank = series.fork_shank.value / 1000
    a = fork(*dimensions, series.fork_slot.value / 1000, series.fork_spotface.value / 2000,
             series.fork_fillet.value / 1000, series.fork_outer_floor.value / 1000,
             series.fork_inner_floor.value / 1000, shank=shank, simple=simple, cap=False)
    b = tongue(*dimensions, series.tongue_thickness.value / 1000, shank=shank, simple=simple, cap=False)

    def rim(mesh, x, offset):
        return [i for _, i in sorted((math.atan2(z, y), i + offset)
                                     for i, (u, y, z) in enumerate(mesh.vertices) if u == round(x, 13))]

    near = rim(a, shank, 0)
    far = rim(b, -shank, len(a.vertices))
    rings = list(zip(near, far, strict=True))
    barrel = tuple((i, j, k, h) for (i, h), (j, k) in pairwise([*rings, rings[0]]))
    ends = merge((a, MeshData(tuple((x + length, y, z) for x, y, z in b.vertices), b.faces)))
    return MeshData(ends.vertices, ends.faces + barrel)


def _chords(chord: MeshData, y: float, z: float):
    # Turn the negative Y pair over to put the shallower spotfaces inboard.
    for sign in (-1, 1):
        for centre in (-z, z):
            yield MeshData(tuple((x, sign * (y + v), centre + sign * w) for x, v, w in chord.vertices),
                           chord.faces)


def generate_fork_box(product: Product) -> Generated:
    """The two pin planes determine the installed pitch. Both tips project beyond them."""
    series = product.series
    length = product.length.value / 1000
    width, height = section_outside(series)
    radius = series.chord_od.value / 2000
    y, z = width / 2 - radius, height / 2 - radius
    inset = series.frame_inset.value / 1000
    ends = inset, length - inset
    frame_radius = series.cross_od.value / 2000
    side = series.brace_od.value / 1000
    plan = series.plan_brace_od.value / 1000
    reach = series.fork_reach.value / 1000
    ties = [x / 1000 for x in product.cross_positions]

    parts = list(_chords(_chord(series, length, False), y, z))
    parts.extend(frame(x, y, z, radius, frame_radius) for x in ends)
    for sign in (-1, 1):
        for x in ties:
            parts.append(fitted_tube((x, -y, sign * z), (x, y, sign * z), side, 48, radius))
        start = z if product.first_diagonal == "down" else -z
        for i, (a, b) in enumerate(product.diagonal_spans):
            p0, p1 = (a / 1000, sign * y, start), (b / 1000, sign * y, -start)
            if product.side_offsets and any(product.side_offsets[i]):
                offsets = tuple(d / 1000 for d in product.side_offsets[i])
                parts.append(skew_tube(p0, p1, side, radius, offsets))
            else:
                parts.append(fitted_tube(p0, p1, side, 48, radius, frames=ends, frame_radius=frame_radius))
            start = -start
        # Parallel top diagonals run towards +Y. The underside runs towards −Y.
        for a, b in product.plan_spans:
            parts.append(fitted_tube((a / 1000, -sign * y, sign * z), (b / 1000, sign * y, sign * z),
                                     plan, 48, radius, frames=ends, frame_radius=frame_radius))

    # Mark both prongs and the narrower tongue on each chord in plan.
    lines = []
    for centre in (-y, y):
        slot, tab = series.fork_slot.value / 2000, series.tongue_thickness.value / 2000
        root = series.fork_root.value / 1000
        outline = ((-reach, -radius), (-reach, -slot), (root, -slot), (root, slot), (-reach, slot),
                   (-reach, radius), (length - root, radius), (length - root, tab), (length + reach, tab),
                   (length + reach, -tab), (length - root, -tab), (length - root, -radius), (-reach, -radius))
        lines.append(tuple((x, centre + offset) for x, offset in outline))
    lines.extend(((x, -y), (x, y)) for x in (inset, *ties, length - inset))
    lines.extend(((a / 1000, -y), (b / 1000, y)) for a, b in product.plan_spans)
    turns = joint_turns(series)
    estimated = ("frame_layout", "diagonal_spans", "cross_positions", "plan_spans")
    if product.side_offsets:
        estimated += ("side_offsets",)
    return Generated(
        standard=merge(parts),
        simple=merge(_chords(_chord(series, length, True), y, z)),
        symbol=tuple(lines),
        connections=(Connection("fork", (0, 0, 0), (-1, 0, 0), (0, 0, 1), turns),
                     Connection("tongue", (length, 0, 0), (1, 0, 0), (0, 0, 1), turns)),
        expected_lo=(-reach, -width / 2, -height / 2),
        expected_hi=(length + reach, width / 2, height / 2),
        estimated=estimated,
    )
