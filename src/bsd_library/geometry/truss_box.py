"""Box truss. A straight runs along +X from x = 0, centred on y and z."""

import math

from ..model import Product, Quantity
from . import (CORNERS, Connection, Generated, frame_inset, joint_turns, panel_count, plate_bar, plate_mesh,
               rectangle, section_outside)
from .inset import fitted_tube, fitted_upright, inset_ends, open_chord
from .mesh import Outline, Vec3, box, corner_bands, corner_spans, merge, tube
from .receiver import receiver_chord

CHORD_SIDES = 12
SIMPLE_CHORD_SIDES = 4
BRACE_SIDES = 8

Segment = tuple[Vec3, Vec3]


def _paired_panels(span: float, pitch: float, rise: float, chord: float, brace: float, cross: float) -> int:
    """Estimate complete pairs of panels between the two end nodes."""
    pairs = math.floor(span / (2 * pitch) + 0.5)
    if cross == chord and pairs > 1:
        # Equal cylinders meet along x = ±y at the saddle. For a diagonal
        # of slope rise/run the nearest point of this curve to its axis is
        # one chord radius times sqrt(1 - rise/hypot(rise, run)) away.
        # Solve for the least run that leaves a brace radius of clearance.
        ratio = brace / chord
        if ratio >= 1:
            return 2  # No interior cross tube fits.
        min_run = rise * ratio * math.sqrt(2 - ratio**2) / (1 - ratio**2)
        pairs = min(pairs, math.floor(span / (2 * min_run)))
    return 2 * max(1, pairs)


def generate_straight(product: Product, drawn: list[tuple[Vec3, Vec3, float]] | None = None) -> Generated:
    """The model of a straight. `drawn` gets the centre line and diameter of each member inside the end frames."""
    series = product.series
    width, height = section_outside(series)
    length = product.length.value / 1000
    chord_od = series.chord_od.value / 1000
    brace_od = series.brace_od.value / 1000

    # The diagonals and uprights, and the members straight across: the cross tubes and end frames.
    exposed = series.end_plate_inset is not None
    receivers = series.receiver_rings is not None
    # Between four corner parts a chord of a known wall shows its open ends.
    open_corners = series.end_plate_bars == CORNERS and series.chord_wall is not None
    fitted = exposed or receivers or open_corners
    brace = (brace_od, 16 if fitted else BRACE_SIDES)
    cross_sides = 24 if fitted else CHORD_SIDES
    cross = brace if series.cross_od is None else (series.cross_od.value / 1000, cross_sides)

    # The panel grid usually starts at the middle of each frame, behind the end plate. A chord that a plate
    # covers stops at its inner face. Between four corner parts the chords run through.
    y, z = (width - chord_od) / 2, (height - chord_od) / 2
    thickness = 0.0 if series.end_plate is None else series.end_plate.value / 1000
    # A nanometre of floating-point noise, so that bars as wide as the chords cover them.
    covered = series.end_plate is not None and series.end_plate_bars != CORNERS and plate_bar(series) >= chord_od - 1e-9
    chord_inset = thickness if covered else 0.0
    frame_centre = frame_inset(series)
    frames = (frame_centre, length - frame_centre)
    if receivers:
        # The end diagonals and all four perimeter tubes share a plane.
        frames = (product.section_braces[0] / 1000, product.section_braces[-1] / 1000)
    inset = frames[0] if series.brace_inset is None else series.brace_inset.value / 1000
    span = frames[1] - inset if receivers and series.brace_inset is None else length - 2 * inset

    estimated = []
    panels = panel_count(product)
    if product.brace_panels is None:
        if series.cross_tubes in ("paired-every-second", "paired-every-third"):
            pitch = height if series.brace_pitch is None else series.brace_pitch.value / 1000
            panels = _paired_panels(span, pitch, 2 * z, chord_od, brace_od, cross[0])
        elif series.brace_pitch is not None and series.brace_verticals and series.diagonal_run:
            # A short straight may fit fewer complete runs than the nominal pitch suggests.
            panels = min(panels, max(1, math.floor((span + 1e-9) / (series.diagonal_run.value / 1000))))
        estimated.append("brace_panels")
    diagonals = series.diagonal_faces
    if diagonals is None:
        diagonals = "all"
        estimated.append("diagonal_faces")
    # The end frames, the pattern of the bracing and the sizes of the other members are assumed.
    estimated.append("frame_layout")

    if product.panel_nodes:
        nodes = [mm / 1000 for mm in product.panel_nodes]
        estimated.append("panel_nodes")
    else:
        nodes = [inset + i * span / panels for i in range(panels + 1)]

    def chords(sides, start):
        return [
            tube((start, cy, cz), (length - start, cy, cz), chord_od, sides)
            for cy, cz in ((-y, -z), (y, -z), (y, z), (-y, z))
        ]

    end_frames, end_parts = [], []
    if exposed:
        end_parts.extend(inset_ends(series, length, y, z))
    elif series.end_plate_recess is None:
        for x in frames:
            corners = ((x, -y, -z), (x, y, -z), (x, y, z), (x, -y, z))
            end_frames += zip(corners, corners[1:] + corners[:1])
    else:
        # The flat returns stand behind the plate, between the chords. The top
        # and bottom members bridge the opening behind the recessed ledges.
        depth = min(cross[0], length / 2 - thickness)
        inner_depth = depth if series.end_plate_return is None else series.end_plate_return.value / 1000
        half, rise = width / 2, height / 2
        inner = half - plate_bar(series)
        wall = min(thickness, chord_od / 2)
        if series.bolt_centres is not None and series.bolt_hole is not None:
            centre = series.bolt_centres.value / 2000
            radius = series.bolt_hole.value / 2000
            wall = min(wall, half - centre - radius, centre - radius - inner)
        for near in (True, False):
            x0, x1 = (thickness, thickness + depth) if near else (length - thickness - depth, length - thickness)
            in0, in1 = (x0, x0 + inner_depth) if near else (x1 - inner_depth, x1)
            end_parts.extend((
                box((x0, -half, -z), (x1, wall - half, z)),
                box((x0, half - wall, -z), (x1, half, z)),
                box((in0, -inner - wall, -z), (in1, -inner, z)),
                box((in0, inner, -z), (in1, inner + wall, z)),
                box((x0, -y, z), (x1, y, rise)),
                box((x0, -y, -rise), (x1, y, -z)),
            ))

    run = None if series.diagonal_run is None else series.diagonal_run.value / 1000
    measured = product.panel_run is not None
    if measured:
        run = product.panel_run / 1000
        estimated.append("panel_run")
    opposed = diagonals == "all-opposed"
    top_has_diagonals = opposed or diagonals in ("all", "top-bottom")
    sides_have_diagonals = opposed or diagonals in ("all", "sides")
    every = series.frame_every
    foot = 0.0 if series.diagonal_foot is None else series.diagonal_foot.value / 1000
    layout = (run, measured, every, foot)
    top = _face_braces(nodes, (-y, z), (y, z), top_has_diagonals, *layout)
    bottom_start = y if opposed else -y
    bottom = _face_braces(nodes, (bottom_start, -z), (-bottom_start, -z), top_has_diagonals, *layout)
    descending = product.first_diagonal == "down"
    start = z if descending else -z
    left_start = -start if opposed else start
    left = _face_braces(nodes, (-y, left_start), (-y, -left_start), sides_have_diagonals, *layout)
    right = _face_braces(nodes, (y, start), (y, -start), sides_have_diagonals, *layout)
    if series.cross_tubes == "alternating":
        # Only the chord pair where the two side diagonals meet gets a cross tube.
        top = top[int(descending)::2]
        bottom = bottom[int(not descending)::2]
    elif series.cross_tubes == "paired-every-second":
        # The lists start at bend 1. Keep both tubes at bends 2, 4, ... only.
        top, bottom = top[1::2], bottom[1::2]
    elif series.cross_tubes == "paired-every-third":
        # Index zero is bend 1. Count every third bend outwards from the middle.
        first = (panels // 2 - 1) % 3
        top, bottom = top[first::3], bottom[first::3]

    # With frames between the bays, a face with diagonals has a member across at each inner frame node too.
    top_frames, inner_frames = [], []
    if every is not None:
        if top_has_diagonals:
            top_frames = _uprights(nodes, (-y, z), (y, z), every)
            inner_frames += top_frames + _uprights(nodes, (-y, -z), (y, -z), every)
        if sides_have_diagonals:
            inner_frames += _uprights(nodes, (-y, -z), (-y, z), every) + _uprights(nodes, (y, -z), (y, z), every)

    def bay_members(quantity: Quantity | None, face_z: float) -> tuple[list[Segment], tuple[float, int]]:
        """The members of diameter `quantity` across the face at `face_z` inside the bays, and their size."""
        if every is None or top_has_diagonals or quantity is None:
            return [], brace
        od = quantity.value / 1000
        # A nanometre of floating-point noise, so that a member as thick as a brace has the sides of one.
        sides = cross_sides if od > brace_od + 1e-9 else brace[1]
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
              (inner_frames, cross), (top_bays, top_bay_size), (bottom_bays, bottom_bay_size))

    def member(p0, p1, size):
        if fitted:
            return fitted_tube(p0, p1, *size, chord_od / 2)
        return tube(p0, p1, *size)

    braces = [member(p0, p1, size) for members, size in groups for p0, p1 in members]
    if exposed and diagonals == "sides" and cross[0] == chord_od and brace_od <= chord_od:
        # Each upright ends where a cross tube of the same diameter meets the chord.
        braces.extend(fitted_upright(x, cy, z, brace_od / 2, chord_od / 2) for (x, cy, _), _ in uprights)
    else:
        braces.extend(member(p0, p1, brace) for p0, p1 in uprights)

    if drawn is not None:
        drawn.extend((p0, p1, size[0]) for members, size in groups[1:] for p0, p1 in members)
        drawn.extend((p0, p1, brace[0]) for p0, p1 in uprights)

    # Internal braces alternate across the section independently of the side diagonals.
    first_side = y if product.first_section_brace == "up" else -y
    for i, place in enumerate(product.section_braces):
        x, side = place / 1000, -first_side if i % 2 else first_side
        if product.section_directions:
            side = y if product.section_directions[i] == "up" else -y
        braces.append(member((x, side, z), (x, -side, -z), brace))
        if drawn is not None:
            drawn.append(((x, side, z), (x, -side, -z), brace[0]))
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
        for outer, (x0, x1) in enumerate(((0.0, thickness), (length - thickness, length))):
            # Up is z, the second of the two directions across.
            if not exposed:
                plates += plate_mesh(series, 0, (x0, x1), 1, lo, hi, outer=outer)
            if series.end_plate_bars == CORNERS:
                plate_lines += [rectangle(x0, y0, x1, y1)
                                for y0, y1 in corner_spans(width, chord_od, plate_bar(series))]
            elif series.end_plate_bars == "sides":
                bar = plate_bar(series)
                edge = half_width - (series.end_plate_inset.value / 1000 if exposed else 0.0)
                plate_lines += [rectangle(x0, -edge, x1, bar - edge),
                                rectangle(x0, edge - bar, x1, edge)]
            else:
                span = series.end_plate_height.value / 2000 if exposed else half_width
                plate_lines.append(rectangle(x0, -span, x1, span))

    if receivers:
        main = [receiver_chord(series, length, cy, cz) for cy in (-y, y) for cz in (-z, z)]
        estimated.append("receiver_profile")
        top_lines.extend(((x, -y), (x, y)) for x in frames)
    elif exposed or open_corners:
        wall = series.chord_wall.value / 1000
        main = [open_chord(cy, cz, length, chord_od / 2, wall) for cy in (-y, y) for cz in (-z, z)]
    else:
        main = chords(24 if end_parts else CHORD_SIDES, chord_inset)
    up = (0.0, 0.0, 1.0)
    turns = joint_turns(series)
    return Generated(
        standard=merge(main + braces + plates + end_parts),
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
    nodes: list[float], low: tuple[float, float], high: tuple[float, float], diagonals: bool,
    run: float | None, measured: bool, every: int | None, foot: float,
) -> list[Segment]:
    """The brace centre lines of one face, between the chords at (y, z) `low` and `high`.

    With diagonals there is one per panel, alternating direction and starting at
    `low`. It runs from node to node; in a panel longer than `run`, it runs that far
    along the truss, in the middle of the panel. A measured centre-line run
    may extend past the boundary because the chord cuts the brace back.
    With a full frame at every `every`-th node, its end at a frame node stands
    `foot` along the truss from the node. Without diagonals, there is one
    straight member across at each inner node, or with `every` at each inner
    frame node.
    """
    if not diagonals:
        return _uprights(nodes, low, high, every)
    chords = (low, high)
    braces = []
    for i, (x0, x1) in enumerate(zip(nodes, nodes[1:])):
        # A nanometre of floating-point noise, so that a panel as long as the run is filled from node to node.
        if run is not None and (measured or x1 - x0 > run + 1e-9):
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


def strip_met(product: Product) -> bool:
    """Whether a member inside a straight, as drawn, meets one of the strips behind its corner parts."""
    series = product.series
    drawn: list[tuple[Vec3, Vec3, float]] = []
    generate_straight(product, drawn)
    thickness, reach = series.end_plate.value / 1000, plate_bar(series)
    deep = thickness + series.end_plate_return.value / 1000
    length = product.length.value / 1000
    bands = corner_bands(*section_outside(series), series.chord_od.value / 1000, reach, thickness)
    return any(
        _distance(p0, p1, span, band) <= od / 2 + 1e-9
        for p0, p1, od in drawn
        for span in ((0.0, deep), (length - deep, length))
        # Most members are far from both ends.
        if min(p0[0], p1[0]) - od / 2 <= span[1] and max(p0[0], p1[0]) + od / 2 >= span[0]
        for band in bands)


def _distance(p0: Vec3, p1: Vec3, span: tuple[float, float], outline: Outline) -> float:
    """How far the segment is from the prism of `outline`, in (y, z), between the places `span` on x."""
    def at(share: float) -> float:
        x, y, z = (a + share * (b - a) for a, b in zip(p0, p1))
        beyond = max(span[0] - x, 0.0, x - span[1])
        across = 0.0
        outside = False
        nearest = math.inf
        for a, b in zip(outline, outline[1:] + outline[:1]):
            u, v, du, dv = y - a[0], z - a[1], b[0] - a[0], b[1] - a[1]
            outside = outside or du * v - dv * u < 0
            t = max(0.0, min(1.0, (u * du + v * dv) / (du * du + dv * dv)))
            nearest = min(nearest, math.hypot(u - t * du, v - t * dv))
        if outside:
            across = nearest
        return math.hypot(beyond, across)

    # The distance to a convex solid is convex along a line, so thirds close in on the least.
    low, high = 0.0, 1.0
    for _ in range(60):
        third = (high - low) / 3
        if at(low + third) < at(high - third):
            high -= third
        else:
            low += third
    return at(low)
