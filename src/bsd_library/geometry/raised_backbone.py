"""An open longitudinal tube supported above the lower chords by paired posts."""

import math
from itertools import pairwise

from . import Connection, Generated, section_outside
from .fork_frame import open_frame
from .inset import open_chord
from .mesh import MeshData, merge, tube
from .stacked_box import _SIDES, _chords, _gussets, _plan, _side_brace


def _support(x, z, length, radius, direction):
    """A half tie (direction ±1) or the upright above the rail (direction 0).

    Work along local W. At the far end the support meets one tube.
    At the near end the upright meets both the backbone and the ties.
    Their equal-diameter saddle cuts switch at the two bisectors.
    """
    vertices, faces = {}, []

    def vertex(u, v, w):
        p = (x + u, direction * w, z - direction * v) if direction else (x + u, v, z + w)
        return vertices.setdefault(p, len(vertices))

    def face(*ids, reverse=False):
        loop = tuple(dict.fromkeys(ids))
        faces.append(loop[::-1] if reverse else loop)

    # In the first quadrant each sample and its complement give one
    # point on the rim. Reuse exact coordinates on the quadrant seams.
    quarter = _SIDES // 4
    steps = [radius * math.sin(i * math.tau / _SIDES) for i in range(quarter + 1)]
    arc = list(zip(steps, reversed(steps)))
    ring = set()
    for su in (-1, 1):
        for sv in (-1, 1):
            ring.update((su * u, sv * v) for u, v in arc)
    rim = sorted(ring, key=lambda p: math.atan2(p[1], p[0]))
    ends = [(vertex(u, v, abs(u) if direction else max(abs(u), abs(v))),
             vertex(u, v, length - abs(v))) for u, v in rim]
    for (a, b), (c, d) in pairwise([*ends, ends[0]]):
        face(a, c, d, b)

    # Cap the far saddle in strips of constant U, the near saddle
    # of a half tie in strips of constant V.
    for sign in (-1, 1):
        for (u, v), (a, b) in pairwise(arc):
            face(vertex(sign * u, -v, length - v), vertex(sign * a, -b, length - b),
                 vertex(sign * a, b, length - b), vertex(sign * u, v, length - v), reverse=sign < 0)
            if direction:
                face(vertex(-v, sign * u, v), vertex(-b, sign * a, b),
                     vertex(b, sign * a, b), vertex(v, sign * u, v), reverse=sign < 0)

    if not direction:
        # Eight triangular regions share a vertex directly above the
        # rail axis. Each strip ends at the diagonal or the circular rim.
        for su in (-1, 1):
            for sv in (-1, 1):
                for (u, v), (a, b) in pairwise(arc[:quarter // 2 + 1]):
                    face(vertex(su * u, sv * u, v), vertex(su * u, sv * v, v),
                         vertex(su * a, sv * b, b), vertex(su * a, sv * a, b), reverse=su != sv)
                    face(vertex(su * u, sv * u, v), vertex(su * v, sv * u, v),
                         vertex(su * b, sv * a, b), vertex(su * a, sv * a, b), reverse=su == sv)
    return MeshData(tuple(vertices), tuple(faces))


def generate_raised_backbone(product):
    """The first and last frames are open below the top tie."""
    s = product.series
    length = product.length.value / 1000
    width, height = section_outside(s)
    radius = s.chord_od.value / 2000
    half, rise = width / 2 - radius, height / 2 - radius
    rail = s.backbone_rise.value / 1000 - rise
    gap = s.backbone_inset.value / 1000
    inset = s.frame_inset.value / 1000
    ends = (inset, length - inset)
    ties = tuple(x / 1000 for x in product.cross_positions)
    parts = list(_chords(product, length, half, rise, False))
    simple = list(_chords(product, length, half, rise, True))
    parts.append(open_chord(0., rail, length, radius, s.backbone_wall.value / 1000, gap, _SIDES))
    simple.append(tube((gap, 0., rail), (length - gap, 0., rail), 2 * radius, 16))
    for x in (*ends, *ties):
        parts.append(open_frame(x, half, rise, radius, _SIDES))
    for x in ties:
        for sign in (-1, 1):
            parts.append(_support(x, rail, half, radius, sign))
        parts.append(_support(x, rail, rise - rail, radius, 0))
    for x, sign in zip(ends, (-1, 1)):
        centre = x + sign * (radius + s.gusset_plate.value / 2000)
        parts.extend(_gussets(s, centre, half, rise, upper_only=True))
    z = rise if product.first_diagonal == "down" else -rise
    for a, b in product.diagonal_spans:
        for y in (-half, half):
            parts.append(_side_brace((a / 1000, y, z), (b / 1000, y, -z),
                                     s.brace_od.value / 1000, radius, ()))
        z = -z
    plan = list(_plan(s, half, radius, length, ends, ties, ()))
    for y in (-radius, radius):
        plan.append(((gap, y), (length - gap, y)))
    up = (0., 0., 1.)
    reach = s.fork_reach.value / 1000
    return Generated(
        standard=merge(parts), simple=merge(simple), symbol=tuple(plan),
        connections=(Connection("end_a", (0., 0., 0.), (-1., 0., 0.), up, 1),
                     Connection("end_b", (length, 0., 0.), (1., 0., 0.), up, 1)),
        expected_lo=(-reach, -width / 2, -height / 2),
        expected_hi=(length + reach, width / 2, height / 2),
        estimated=("diagonal_spans", "cross_positions"),
    )
