"""Box truss. A straight runs along +X from x = 0, centred on y and z."""

from ..model import Product, Quantity
from . import (CORNERS, Connection, Generated, frame_inset, joint_turns, panel_count, plate_bar, plate_mesh,
               rectangle, section_outside)
from .mesh import Vec3, corner_spans, merge, tube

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
    panels = panel_count(product)
    if product.brace_panels is None:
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
    # cross tube in from their inner faces, and a chord that a plate covers stops there. Between four corner
    # parts the chords run through.
    y, z = (width - chord_od) / 2, (height - chord_od) / 2
    thickness = 0.0 if series.end_plate is None else series.end_plate.value / 1000
    # A nanometre of floating-point noise, so that bars as wide as the chords cover them.
    covered = series.end_plate is not None and series.end_plate_bars != CORNERS and plate_bar(series) >= chord_od - 1e-9
    chord_inset = thickness if covered else 0.0
    inset = frame_inset(series)
    nodes = [inset + i * (length - 2 * inset) / panels for i in range(panels + 1)]

    def chords(sides, start):
        return [
            tube((start, cy, cz), (length - start, cy, cz), chord_od, sides)
            for cy, cz in ((-y, -z), (y, -z), (y, z), (-y, z))
        ]

    end_frames = []
    for x in (inset, length - inset):
        corners = ((x, -y, -z), (x, y, -z), (x, y, z), (x, -y, z))
        end_frames += zip(corners, corners[1:] + corners[:1])

    run = None if series.diagonal_run is None else series.diagonal_run.value / 1000
    top_has_diagonals = diagonals in ("all", "top-bottom")
    sides_have_diagonals = diagonals in ("all", "sides")
    every = series.frame_every
    foot = 0.0 if series.diagonal_foot is None else series.diagonal_foot.value / 1000
    top = _face_braces(nodes, (-y, z), (y, z), top_has_diagonals, run, every, foot)
    bottom = _face_braces(nodes, (-y, -z), (y, -z), top_has_diagonals, run, every, foot)
    left = _face_braces(nodes, (-y, -z), (-y, z), sides_have_diagonals, run, every, foot)
    right = _face_braces(nodes, (y, -z), (y, z), sides_have_diagonals, run, every, foot)

    # With frames between the bays, a face with diagonals has a member across at each inner frame node too.
    top_frames, frames = [], []
    if every is not None:
        if top_has_diagonals:
            top_frames = _uprights(nodes, (-y, z), (y, z), every)
            frames += top_frames + _uprights(nodes, (-y, -z), (y, -z), every)
        if sides_have_diagonals:
            frames += _uprights(nodes, (-y, -z), (-y, z), every) + _uprights(nodes, (y, -z), (y, z), every)

    def bay_members(quantity: Quantity | None, face_z: float) -> tuple[list[Segment], tuple[float, int]]:
        """The members of diameter `quantity` across the face at `face_z` inside the bays, and their size."""
        if every is None or top_has_diagonals or quantity is None:
            return [], brace
        od = quantity.value / 1000
        # A nanometre of floating-point noise, so that a member as thick as a brace has the sides of one.
        sides = CHORD_SIDES if od > brace_od + 1e-9 else BRACE_SIDES
        return _bay_members(nodes, (-y, face_z), (y, face_z), every), (od, sides)

    top_bays, top_bay_size = bay_members(series.bay_top_od, z)
    bottom_bays, bottom_bay_size = bay_members(series.bay_bottom_od, -z)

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
              (frames, cross), (top_bays, top_bay_size), (bottom_bays, bottom_bay_size), (uprights, brace))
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
        top_lines += [(start[:2], end[:2]) for start, end in top_frames]
    else:
        # Without diagonals the members inside the bays take their places among the frames, node by node.
        if top_has_diagonals:
            members = top + top_frames
        else:
            members = _uprights(nodes, (-y, z), (y, z)) if top_bays else top
        top_lines = [(start[:2], end[:2]) for start, end in members]

    plates, plate_lines = [], []
    if series.end_plate is not None:
        for x0, x1 in ((0.0, thickness), (length - thickness, length)):
            # Up is z, the second of the two directions across.
            plates += plate_mesh(series, 0, (x0, x1), 1, lo, hi)
            if series.end_plate_bars == CORNERS:
                plate_lines += [rectangle(x0, y0, x1, y1)
                                for y0, y1 in corner_spans(width, chord_od, plate_bar(series))]
            elif series.end_plate_bars == "sides":
                bar = plate_bar(series)
                plate_lines += [rectangle(x0, -half_width, x1, bar - half_width),
                                rectangle(x0, half_width - bar, x1, half_width)]
            else:
                plate_lines.append(rectangle(x0, -half_width, x1, half_width))

    up = (0.0, 0.0, 1.0)
    turns = joint_turns(series)
    return Generated(
        standard=merge(chords(CHORD_SIDES, chord_inset) + braces + plates),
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
    nodes: list[float], low: tuple[float, float], high: tuple[float, float], diagonals: bool, run: float | None,
    every: int | None, foot: float,
) -> list[Segment]:
    """The brace centre lines of one face, between the chords at (y, z) `low` and `high`.

    With diagonals there is one per panel, alternating direction and starting at
    `low`. It runs from node to node; in a panel longer than `run`, it runs that far
    along the truss, in the middle of the panel. With a full frame at every
    `every`-th node, its end at a frame node stands `foot` along the truss from the
    node. Without diagonals, there is one straight member across at each inner
    node, or with `every` at each inner frame node.
    """
    if not diagonals:
        return _uprights(nodes, low, high, every)
    chords = (low, high)
    braces = []
    for i, (x0, x1) in enumerate(zip(nodes, nodes[1:])):
        # A nanometre of floating-point noise, so that a panel as long as the run is filled from node to node.
        if run is not None and x1 - x0 > run + 1e-9:
            middle = (x0 + x1) / 2
            x0, x1 = middle - run / 2, middle + run / 2
        if every is not None:
            if i % every == 0:
                x0 += foot
            if (i + 1) % every == 0:
                x1 -= foot
        braces.append(((x0, *chords[i % 2]), (x1, *chords[(i + 1) % 2])))
    return braces


def _uprights(
    nodes: list[float], low: tuple[float, float], high: tuple[float, float], every: int | None = None
) -> list[Segment]:
    """One straight member across a face at each inner node, or with `every` at each inner frame node."""
    return [((x, *low), (x, *high)) for i, x in enumerate(nodes[1:-1], 1) if every is None or i % every == 0]


def _bay_members(
    nodes: list[float], low: tuple[float, float], high: tuple[float, float], every: int
) -> list[Segment]:
    """One straight member across a face at each node inside a bay."""
    return [((x, *low), (x, *high)) for i, x in enumerate(nodes[1:-1], 1) if i % every]
