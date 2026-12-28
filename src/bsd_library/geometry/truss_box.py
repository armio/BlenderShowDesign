"""Box truss. A straight runs along +X from x = 0, centred on y and z."""

import math

from ..model import Product
from . import Connection, Generated, joint_turns, plate_bar, plate_mesh, rectangle, section_outside
from .mesh import Vec3, box, merge, tube

CHORD_SIDES = 12
SIMPLE_CHORD_SIDES = 4
BRACE_SIDES = 8

Segment = tuple[Vec3, Vec3]


def generate_straight(product: Product) -> Generated:
    series = product.series
    width, height = section_outside(series)
    length = product.length.value / 1000
    chord_od = series.chord_od.value / 1000
    brace_od = series.brace_od.value / 1000

    estimated = []
    panels = product.brace_panels
    if panels is None:
        if series.brace_pitch is None:
            panels = max(1, round(length / height))
        else:
            # Halves go up, which round() would not do.
            panels = max(1, math.floor(product.length.value / series.brace_pitch.value + 0.5))
        estimated.append("brace_panels")
    diagonals = series.diagonal_faces
    if diagonals is None:
        diagonals = "all"
        estimated.append("diagonal_faces")
    # The end frames, the pattern of the bracing and the sizes of the other members are assumed.
    estimated.append("frame_layout")

    # The diagonals and uprights, and the members straight across: the cross tubes and end frames.
    brace = (brace_od, BRACE_SIDES)
    cross = brace if series.cross_od is None else (series.cross_od.value / 1000, CHORD_SIDES)

    # Chord centre lines sit at +-y and +-z. The frame stands behind the plates: the brace nodes start half a
    # cross tube in from their inner faces, and a chord that a plate covers stops there.
    y, z = (width - chord_od) / 2, (height - chord_od) / 2
    thickness = 0.0 if series.end_plate is None else series.end_plate.value / 1000
    # A nanometre of floating-point noise, so that bars as wide as the chords cover them.
    covered = series.end_plate is not None and plate_bar(series) >= chord_od - 1e-9
    chord_inset = thickness if covered else 0.0
    inset = thickness + cross[0] / 2
    nodes = [inset + i * (length - 2 * inset) / panels for i in range(panels + 1)]

    def chords(sides, start):
        return [
            tube((start, cy, cz), (length - start, cy, cz), chord_od, sides)
            for cy, cz in ((-y, -z), (y, -z), (y, z), (-y, z))
        ]

    end_frames, returns = [], []
    if series.end_plate_recess is None:
        for x in (inset, length - inset):
            corners = ((x, -y, -z), (x, y, -z), (x, y, z), (x, -y, z))
            end_frames += zip(corners, corners[1:] + corners[:1])
    else:
        # The flat returns stand behind the plate, between the chords. The top
        # and bottom members bridge the opening behind the recessed ledges.
        depth = min(cross[0], length / 2 - thickness)
        half, rise = width / 2, height / 2
        inner = half - plate_bar(series)
        wall = min(thickness, chord_od / 2)
        if series.bolt_centres is not None and series.bolt_hole is not None:
            centre = series.bolt_centres.value / 2000
            radius = series.bolt_hole.value / 2000
            wall = min(wall, half - centre - radius, centre - radius - inner)
        for x0, x1 in ((thickness, thickness + depth), (length - thickness - depth, length - thickness)):
            returns.extend((
                box((x0, -half, -z), (x1, wall - half, z)),
                box((x0, half - wall, -z), (x1, half, z)),
                box((x0, -inner - wall, -z), (x1, -inner, z)),
                box((x0, inner, -z), (x1, inner + wall, z)),
                box((x0, -y, z), (x1, y, rise)),
                box((x0, -y, -rise), (x1, y, -z)),
            ))

    run = None if series.diagonal_run is None else series.diagonal_run.value / 1000
    top_has_diagonals = diagonals in ("all", "top-bottom")
    sides_have_diagonals = diagonals in ("all", "sides")
    top = _face_braces(nodes, (-y, z), (y, z), top_has_diagonals, run)
    bottom = _face_braces(nodes, (-y, -z), (y, -z), top_has_diagonals, run)
    descending = product.first_diagonal == "down"
    start = z if descending else -z
    left = _face_braces(nodes, (-y, start), (-y, -start), sides_have_diagonals, run)
    right = _face_braces(nodes, (y, start), (y, -start), sides_have_diagonals, run)
    if series.cross_tubes == "alternating":
        # Only the chord pair where the two side diagonals meet gets a cross tube.
        top = top[int(descending)::2]
        bottom = bottom[int(not descending)::2]

    # A face without diagonals has its uprights already.
    top_uprights, uprights = [], []
    if series.brace_verticals:
        if top_has_diagonals:
            top_uprights = _uprights(nodes, (-y, z), (y, z))
            uprights += top_uprights + _uprights(nodes, (-y, -z), (y, -z))
        if sides_have_diagonals:
            uprights += _uprights(nodes, (-y, -z), (-y, z)) + _uprights(nodes, (y, -z), (y, z))

    # A face without diagonals is made of cross tubes.
    top_size = brace if top_has_diagonals else cross
    side_size = brace if sides_have_diagonals else cross
    groups = ((end_frames, cross), (top, top_size), (bottom, top_size), (left, side_size), (right, side_size),
              (uprights, brace))
    braces = [tube(p0, p1, *size) for members, size in groups for p0, p1 in members]

    # The braces inside the truss, square to its length, from a chord to the one diagonally opposite: the odd
    # ones of the list from (-y, +z), the even ones from (+y, +z).
    for i, place in enumerate(product.section_braces):
        x, side = place / 1000, y if i % 2 else -y
        braces.append(tube((x, side, z), (x, -side, -z), *brace))
    if product.section_braces:
        estimated.append("section_braces")

    half_width, half_height = width / 2, height / 2
    lo, hi = (0.0, -half_width, -half_height), (length, half_width, half_height)
    outline = rectangle(0.0, -half_width, length, half_width)
    inner_edges = [((0.0, edge), (length, edge)) for edge in (chord_od - half_width, half_width - chord_od)]
    if top_has_diagonals and all(end == start for (_, end), (start, _) in zip(top, top[1:])):
        # The diagonals join end to end, so they draw as one zigzag.
        top_lines = [tuple(p[:2] for p in (top[0][0], *(end for _, end in top)))]
    else:
        top_lines = [(start[:2], end[:2]) for start, end in top]

    plates, plate_lines = [], []
    if series.end_plate is not None:
        for x0, x1 in ((0.0, thickness), (length - thickness, length)):
            # Up is z, the second of the two directions across.
            plates += plate_mesh(series, 0, (x0, x1), 1, lo, hi)
            if series.end_plate_bars == "sides":
                bar = plate_bar(series)
                plate_lines += [rectangle(x0, -half_width, x1, bar - half_width),
                                rectangle(x0, half_width - bar, x1, half_width)]
            else:
                plate_lines.append(rectangle(x0, -half_width, x1, half_width))

    up = (0.0, 0.0, 1.0)
    turns = joint_turns(series)
    return Generated(
        standard=merge(chords(24 if returns else CHORD_SIDES, chord_inset) + braces + plates + returns),
        simple=merge(chords(SIMPLE_CHORD_SIDES, 0.0)),
        symbol=(outline, *inner_edges, *top_lines, *((start[:2], end[:2]) for start, end in top_uprights),
                *plate_lines),
        connections=(
            Connection("end_a", (0.0, 0.0, 0.0), (-1.0, 0.0, 0.0), up, turns),
            Connection("end_b", (length, 0.0, 0.0), (1.0, 0.0, 0.0), up, turns),
        ),
        expected_lo=lo,
        expected_hi=hi,
        estimated=tuple(estimated),
    )


def _face_braces(
    nodes: list[float], low: tuple[float, float], high: tuple[float, float], diagonals: bool, run: float | None
) -> list[Segment]:
    """The brace centre lines of one face, between the chords at (y, z) `low` and `high`.

    With diagonals there is one per panel, alternating direction and starting at
    `low`. It runs from node to node; in a panel longer than `run`, it runs that far
    along the truss, in the middle of the panel. Without diagonals, there is one
    straight member across at each inner node.
    """
    if not diagonals:
        return _uprights(nodes, low, high)
    chords = (low, high)
    braces = []
    for i, (x0, x1) in enumerate(zip(nodes, nodes[1:])):
        # A nanometre of floating-point noise, so that a panel as long as the run is filled from node to node.
        if run is not None and x1 - x0 > run + 1e-9:
            middle = (x0 + x1) / 2
            x0, x1 = middle - run / 2, middle + run / 2
        braces.append(((x0, *chords[i % 2]), (x1, *chords[(i + 1) % 2])))
    return braces


def _uprights(nodes: list[float], low: tuple[float, float], high: tuple[float, float]) -> list[Segment]:
    """One straight member across a face at each inner node."""
    return [((x, *low), (x, *high)) for x in nodes[1:-1]]
