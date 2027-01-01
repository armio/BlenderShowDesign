"""Box truss. A straight runs along +X from x = 0, centred on y and z."""

import math

from ..model import Product, Quantity, effective_series
from . import (CLIPPED_CORNERS, CORNERS, Connection, Generated, frame_inset, joint_turns, panel_count, plate_bar,
               plate_mesh, rectangle, section_outside)
from .castor import assemblies
from .fork_frame import cross_tube, gusseted_frame, receiver_frame, slender_post
from .frame_plate import frame_plate
from .inset import (SETBACK_CHORD_SIDES, SLOPED_CHORD_SIDES, end_insert, fitted_tube, fitted_upright,
                    inset_ends, offset_post, open_chord)
from .mesh import MeshData, Outline, Vec3, box, corner_bands, corner_spans, merge, sleeve, tube
from .receiver import receiver_chord, simple_receiver_chord
from .rod import bent_rod
from .spacer import centre_frame

CHORD_SIDES = 12
SIMPLE_CHORD_SIDES = 4
BRACE_SIDES = 8
# The patterns of cross tubes that count from the middle of a straight, so that it needs an even number of panels.
CENTRED_PAIRS = ("paired-every-third", "paired-every-fourth", "paired-from-centre")
# Panel nodes and section stations can be rounded independently. Allow two
# microns of difference plus floating-point noise at the threshold.
CROSS_STATION_TOLERANCE_MM = 0.002 + 1e-9

Segment = tuple[Vec3, Vec3]


def _section_supports(members: list[Segment], stations: tuple[float, ...], y: float, z: float) -> list[Segment]:
    """A cross tube at every section brace, retaining other bends on this face."""
    tolerance = CROSS_STATION_TOLERANCE_MM / 1000
    positions = [mm / 1000 for mm in stations]
    bends = [x for (x, _, _), _ in members if all(abs(x - at) > tolerance for at in positions)]
    return [((x, -y, z), (x, y, z)) for x in sorted(positions + bends)]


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


def _flat_web(a, b, radius, wall, chord_radius):
    """Hollow side diagonal sawn parallel to the two inner chord tangents."""
    slope = (b[0] - a[0]) / (b[2] - a[2])
    scale = math.hypot(1, slope)
    angles = [i * math.tau / SLOPED_CHORD_SIDES for i in range(SLOPED_CHORD_SIDES)]

    def rim(r):
        return [(r * scale * math.cos(t), a[1] + r * math.sin(t)) for t in angles]

    ends = (min(a[2], b[2]) + chord_radius, max(a[2], b[2]) - chord_radius)
    web = sleeve(2, ends, rim(radius), rim(radius - wall))
    return MeshData(tuple((a[0] + x + slope * (z - a[2]), y, z) for x, y, z in web.vertices), web.faces)


def generate_straight(product: Product, drawn: list[tuple[Vec3, Vec3, float]] | None = None) -> Generated:
    """The model of a straight. `drawn` gets the centre line and diameter of each member inside the end frames,
    except from the generators of whole frames, which draw no corner parts."""
    if product.series.cross_tubes == "raised-backbone":
        from .raised_backbone import generate_raised_backbone

        return generate_raised_backbone(product)
    if product.series.cross_tubes == "square-sockets":
        from .square_frame import generate_square_frame

        return generate_square_frame(product)
    if product.series.cross_tubes in ("leg-sockets", "video-sockets"):
        from .socket_frame import generate_socket_frame

        return generate_socket_frame(product)
    if product.series.cross_tubes == "rolling-frames":
        from .rolling_frame import generate_rolling_frame

        return generate_rolling_frame(product)
    if product.series.cross_tubes == "cable-ladder":
        from .cable_ladder import generate_cable_ladder

        return generate_cable_ladder(product)
    if product.series.cross_tubes == "alternating-frames" or product.series.independent_corner_ties:
        from .corner_box import generate_corner_box

        return generate_corner_box(product)
    if (product.series.vertical_fork_frames or product.series.alternating_forks or
            product.series.backbone_od is not None or
            (product.series.stack_plate is not None and product.series.end_plate is None)):
        from .stacked_box import generate_stacked_box

        return generate_stacked_box(product)
    if product.series.fork_slot is not None:
        from .fork_box import generate_fork_box

        return generate_fork_box(product)
    series = effective_series(product)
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
    # The wider diagonals wrap farther around the supporting tubes.
    wide_brace = receivers and 2 * brace_od > chord_od
    ladder = series.cross_tubes == "ladder"
    top_ladder = series.cross_tubes == "top-ladder"
    lower_rails = ladder or series.cross_tubes == "bottom"
    if wide_brace or lower_rails or top_ladder:
        brace = (brace_od, 48)
    cross_sides = 24 if fitted else CHORD_SIDES
    cross = brace if series.cross_od is None else (series.cross_od.value / 1000, cross_sides)
    if series.section_brace_span is not None:
        # The section braces seat on the curved faces of the large horizontal tubes.
        cross = (cross[0], 48)

    # The panel grid usually starts at the middle of each frame, behind the end plate. A chord that a plate
    # covers stops at its inner face. Between four corner parts the chords run through.
    y, z = (width - chord_od) / 2, (height - chord_od) / 2
    thickness = 0.0 if series.end_plate is None else series.end_plate.value / 1000
    # A nanometre of floating-point noise, so that bars as wide as the chords cover them.
    covered = series.end_plate is not None and series.end_plate_bars != CORNERS and plate_bar(series) >= chord_od - 1e-9
    chord_inset = thickness if covered else 0.0
    frame_centre = frame_inset(series)
    frames = (frame_centre, length - frame_centre)
    single = series.centre_frame_setback is not None and product.brace_panels == 0
    if single:
        frames = (length / 2, length / 2)
    elif product.frame_centres:
        frames = (product.frame_centres[0] / 1000, product.frame_centres[1] / 1000)
    elif series.frame_inset is not None:
        offset = series.frame_inset.value / 1000
        frames = (offset, length - offset)
    elif receivers:
        # The end diagonals and the horizontal frame tubes share a plane.
        frames = (product.section_braces[0] / 1000, product.section_braces[-1] / 1000)
    inset = frames[0] if series.brace_inset is None else series.brace_inset.value / 1000
    span = frames[1] - inset if receivers and series.brace_inset is None else length - 2 * inset

    estimated = []
    if product.frame_centres:
        estimated.append("frame_centres")
    panels = panel_count(product)
    if product.brace_panels is None:
        if product.panel_nodes:
            pass  # They fix the count.
        elif series.cross_tubes in ("paired-every-second", *CENTRED_PAIRS):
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

    if receivers and not single and panels == 0 and product.section_braces:
        # Resolve the double saddle where the diagonal meets both
        # tubes at the corner of a spacer frame.
        cross = (cross[0], 96)

    if panels == 0:
        # Section braces can still cross the end frames of a short spacer.
        nodes = []
    elif product.panel_nodes:
        nodes = [mm / 1000 for mm in product.panel_nodes]
        estimated.append("panel_nodes")
    else:
        nodes = [inset + i * span / panels for i in range(panels + 1)]

    def chords(sides, start):
        return [
            tube((start, cy, cz), (length - start, cy, cz), chord_od, sides)
            for cy, cz in ((-y, -z), (y, -z), (y, z), (-y, z))
        ]

    cutback = product.frame_cutback.value / 1000 if product.frame_cutback else 0.
    end_frames, end_parts = [], []
    if single:
        end_parts.extend(centre_frame(series, length / 2, y, product.first_section_brace == "up"))
    elif exposed:
        end_parts.extend(inset_ends(product, length, y, z))
    elif series.corner_gusset_leg is not None:
        for x in frames:
            end_parts.extend(gusseted_frame(x, y, z, chord_od / 2, cross[0] / 2,
                                            series.corner_gusset_leg.value / 1000,
                                            series.corner_gusset_thickness.value / 1000, cutback))
    elif series.frame_plate_thickness is not None:
        for x in frames:
            end_parts.append(frame_plate(
                x, 2 * y, chord_od / 2, series.frame_plate_thickness.value / 1000,
                series.frame_plate_size.value / 1000, series.frame_opening_width.value / 1000,
                series.frame_opening_height.value / 1000, series.frame_corner_radius.value / 1000,
                edge_radius=series.frame_edge_radius.value / 1000 if series.frame_edge_radius else 0.0,
            ))
    elif series.frame_post_inset is not None:
        # Horizontal frame members are included with the other section supports.
        post = series.frame_post_inset.value / 1000
        for x, frame in zip((post, length - post), frames):
            end_parts.extend(offset_post(x, cy, z, brace_od / 2, chord_od / 2, frame, cross[0] / 2)
                             for cy in (-y, y))
    elif series.end_plate_recess is None:
        for x in frames:
            corners = ((x, -y, -z), (x, y, -z), (x, y, z), (x, -y, z))
            # The measured rails include both end ties on their own face.
            if top_ladder:
                corners = corners[2:] + corners[:2]
            loop = corners + corners[:1]
            if lower_rails or top_ladder:
                loop = loop[1:]
            end_frames += zip(loop, loop[1:])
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
    rotated = diagonals == "all-rotated"
    opposed = diagonals == "all-opposed" or rotated
    top_has_diagonals = opposed or diagonals in ("all", "top-bottom", "sides-and-top")
    sides_have_diagonals = opposed or diagonals in ("all", "sides", "sides-and-top")
    # Opposed faces have independent side and top directions. The two
    # other four-face layouts normally repeat the side direction on top.
    if diagonals == "all-opposed":
        descending = product.first_diagonal != "up"
        top_descending = product.first_top_diagonal == "down"
    else:
        descending = product.first_diagonal == "down"
        top_descending = (product.first_top_diagonal or product.first_diagonal) == "down"

    if product.diagonal_spans:
        estimated.append("diagonal_spans")
    if product.top_spans:
        estimated.append("top_spans")
    if product.opposite_spans:
        estimated.append("opposite_spans")

    # Some opposed patterns are staggered along the length. Keep both
    # section frames and the top face used for the plan on the original grid.
    opposite_nodes = nodes
    if product.opposed_panel_offset is not None:
        opposite_nodes = [x + product.opposed_panel_offset / 1000 for x in nodes]
        estimated.append("opposed_panel_offset")

    top_nodes, bottom_nodes = nodes, opposite_nodes
    if product.top_panel_nodes:
        top_nodes = bottom_nodes = [mm / 1000 for mm in product.top_panel_nodes]
        estimated.append("top_panel_nodes")

    every = series.frame_every
    foot = 0.0 if series.diagonal_foot is None else series.diagonal_foot.value / 1000

    def face(grid, low, high, has_diagonals, spans=product.diagonal_spans):
        return _face_braces(grid, low, high, has_diagonals, run, measured, spans, product.diagonal_directions,
                            every, foot)

    opposite = product.opposite_spans or product.diagonal_spans

    # Rotating a rising diagonal on the -Y face through a quarter turn
    # puts its low end on -Y on top. Reverse the other two faces.
    top_start = y if top_descending and (opposed or diagonals in ("all", "sides-and-top")) else -y
    bottom_start = -top_start if opposed else top_start
    left_start = z if descending else -z
    right_start = -left_start if opposed else left_start
    if top_ladder:
        # The lower diagonals follow the sides. Only the upper diagonals
        # have their own spans and starting direction between ladder rungs.
        bottom_start = y if descending else -y
    top = face(top_nodes, (top_start, z), (-top_start, z), top_has_diagonals, product.top_spans or product.diagonal_spans)
    left = face(nodes, (-y, left_start), (-y, -left_start), sides_have_diagonals)
    right = face(opposite_nodes, (y, right_start), (y, -right_start), sides_have_diagonals, opposite)
    if product.cross_positions is not None and not top_ladder:
        # A paired cross tube need not sit at a bend of the side zigzag.
        estimated.append("cross_positions")
        if not lower_rails:
            top = [((x / 1000, -y, z), (x / 1000, y, z)) for x in product.cross_positions]
        bottom = [((x / 1000, -y, -z), (x / 1000, y, -z)) for x in product.cross_positions]
    else:
        # With separate plan tubes both horizontal faces share the measured
        # top spans, independent of the side webs.
        spans = product.top_spans if series.plan_brace_od is not None else opposite
        if product.bottom_spans:
            spans = product.bottom_spans
            estimated.append("bottom_spans")
        bottom = face(bottom_nodes, (bottom_start, -z), (-bottom_start, -z), top_has_diagonals, spans)
    if series.cross_tubes == "alternating":
        # At each bend, join the chord pair where the two side diagonals meet.
        top = top[int(descending)::2]
        bottom = bottom[int(not descending)::2]
        if series.section_brace_span is not None:
            top = _section_supports(top, product.section_braces, y, z)
            bottom = _section_supports(bottom, product.section_braces, y, -z)
    elif series.cross_tubes == "paired-every-second":
        # The lists start at bend 1. Keep both tubes at bends 2, 4, ... only.
        top, bottom = top[1::2], bottom[1::2]
    elif series.cross_tubes == "paired-every-third":
        # Index zero is bend 1. Count every third bend outwards from the middle.
        first = (panels // 2 - 1) % 3
        top, bottom = top[first::3], bottom[first::3]
    elif series.cross_tubes == "paired-every-fourth":
        # Centre a four-panel gap on the midpoint, skipping the end frames.
        first = (panels // 2 - 2 - 1) % 4
        top, bottom = top[first::4], bottom[first::4]
    elif series.cross_tubes == "paired-from-centre" and panels > 2:
        # Keep the centre pair even on a two-panel straight. On longer
        # sections the additional pairs stop one bend short of each end.
        first = 1 if (panels // 2) % 2 == 0 else 2
        top, bottom = top[first:-1:2], bottom[first:-1:2]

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
    if series.plan_brace_od is not None:
        top_size = (series.plan_brace_od.value / 1000, 48)
    side_size = brace if sides_have_diagonals else cross
    frame_size = brace if lower_rails or top_ladder else cross
    bottom_size = cross if lower_rails else top_size
    groups = ((end_frames, frame_size), (top, top_size), (bottom, bottom_size), (left, side_size), (right, side_size),
              (inner_frames, cross), (top_bays, top_bay_size), (bottom_bays, bottom_bay_size))

    # On a measured face, panel boundaries can coincide with frame axes.
    # The opposite faces can start and end slightly inboard of the primary nodes.
    trim = set()
    if series.frame_inset and product.panel_nodes and series.frame_plate_thickness is None:
        trim.update((*frames, nodes[0], nodes[-1], top_nodes[0], top_nodes[-1]))
        if product.opposite_spans:
            trim.update((product.opposite_spans[0][0] / 1000, product.opposite_spans[-1][1] / 1000))

    def member(p0, p1, size):
        if fitted:
            if series.end_frame_wall:
                flat_web = product.diagonal_cut == "flat" or (series.stack_plate and series.end_plate_bars == "sides")
                if flat_web and p0[0] != p1[0] and p0[1] == p1[1] and p0[2] != p1[2]:
                    return _flat_web(p0, p1, size[0] / 2, series.brace_wall.value / 1000, chord_od / 2)
                flat = cutback if p0[0] == p1[0] and p0[2] == p1[2] else 0.
                return fitted_tube(p0, p1, size[0], SLOPED_CHORD_SIDES, chord_od / 2,
                                   chord_sides=SLOPED_CHORD_SIDES, cutback=flat)
            if series.end_frame_setback:
                if p0[0] == p1[0] and p0[2] == p1[2]:
                    return cross_tube(p0[0], y, p0[2], chord_od / 2, size[0] / 2, chord_sides=SETBACK_CHORD_SIDES)
                return fitted_tube(p0, p1, size[0], SETBACK_CHORD_SIDES, chord_od / 2,
                                   chord_sides=SETBACK_CHORD_SIDES)
            rail = series.corner_gusset_leg is not None or (lower_rails and p0[2] < 0)
            if rail and p0[0] == p1[0] and p0[2] == p1[2]:
                return cross_tube(p0[0], y, p0[2], chord_od / 2, size[0] / 2)
            # Sample the crease where the end saddle changes from chord to frame.
            if p0[0] in trim or p1[0] in trim:
                return fitted_tube(p0, p1, size[0], 64, chord_od / 2, frames=frames, frame_radius=cross[0] / 2)
            return fitted_tube(p0, p1, *size, chord_od / 2)
        return tube(p0, p1, *size)

    bent_plan = None
    if product.bend_radius is not None:
        # Only the end frames remain separate. Sweep a single continuous
        # rod per face in the direction of its first diagonal.
        braces = [member(a, b, cross) for a, b in end_frames]
        for segments in (top, bottom, left, right):
            a, b = segments[0]
            rod, plan = bent_rod(nodes, a[1:], b[1:], chord_od / 2, brace_od / 2,
                                  product.bend_radius.value / 1000, product.end_bend)
            braces.append(rod)
            if segments is top:
                bent_plan = plan
    else:
        braces = [member(p0, p1, size) for members, size in groups for p0, p1 in members]
    if top_ladder:
        # Rungs supplement the upper web and are offset from both posts.
        estimated.append("cross_positions")
        braces.extend(cross_tube(x / 1000, y, z, chord_od / 2, cross[0] / 2) for x in product.cross_positions)
    # Once the shoulder clears the entire post, only the chord cuts its end.
    tie_clears_post = series.end_frame_wall and cutback >= brace_od / 2
    if exposed and diagonals == "sides" and cross[0] == chord_od and brace_od <= chord_od and not tie_clears_post:
        # Each upright ends where a cross tube of the same diameter meets the chord.
        if series.end_frame_setback and brace_od < chord_od:
            braces.extend(slender_post(x, cy, z, brace_od / 2, chord_od / 2, SETBACK_CHORD_SIDES)
                          for (x, cy, _), _ in uprights)
        else:
            braces.extend(fitted_upright(x, cy, z, brace_od / 2, chord_od / 2) for (x, cy, _), _ in uprights)
    else:
        braces.extend(member(p0, p1, brace) for p0, p1 in uprights)

    if drawn is not None:
        drawn.extend((p0, p1, size[0]) for members, size in groups[1:] for p0, p1 in members)
        drawn.extend((p0, p1, brace[0]) for p0, p1 in uprights)

    # Internal braces alternate across the section independently of the side diagonals.
    cross_radius = cross[0] / 2
    pair = (cross_radius, cross_radius)
    alternating = fitted and series.cross_tubes == "alternating"
    top_stations = {start[0] for start, _ in top} if alternating else set()
    bottom_stations = {start[0] for start, _ in bottom} if alternating else set()
    first_side = y if product.first_section_brace == "up" else -y
    # The single frame already includes its fitted diagonal.
    for i, place in enumerate(() if single else product.section_braces):
        x, side = place / 1000, -first_side if i % 2 else first_side
        if product.section_directions:
            side = y if product.section_directions[i] == "up" else -y
        if drawn is not None:
            drawn.append(((x, side, z), (x, -side, -z), brace[0]))
        if series.section_brace_span is not None:
            # The shorter diagonal sits on both cross tubes, clear of the chords and posts.
            side = math.copysign(series.section_brace_span.value / 2000, side)
            braces.append(fitted_tube((x, side, z), (x, -side, -z), brace_od, 48, 0.0, pair))
            continue
        a, b = (x, side, z), (x, -side, -z)
        # Subtracting an inset from the length can round differently
        # from converting the same section station directly to metres.
        frame = receivers and any(math.isclose(x, at, abs_tol=1e-12) for at in frames)
        if lower_rails and frame:
            # At either end, the diagonal meets the top tie in its own
            # plane, and a larger rung or an inset rail below.
            rail = product.cross_positions[0 if i == 0 else -1] / 1000
            braces.append(fitted_tube(a, b, brace_od, 96, chord_od / 2, (brace_od / 2, cross_radius),
                                      frame_radius=brace_od / 2, cross_offsets=(0.0, rail - x)))
        elif ladder:
            # Internal mast diagonals can meet a rung or land between
            # rungs. There is no upper tie or upright at these stations.
            supported = any(abs(place - rail) <= 1e-9 for rail in product.cross_positions)
            radii = (0.0, cross_radius if supported else 0.0)
            braces.append(fitted_tube(a, b, brace_od, 96, chord_od / 2, radii))
        elif frame or x in top_stations or x in bottom_stations:
            # On an alternating layout the unsupported end stays seated
            # against the chord. Only the other end needs a second cut.
            radii = (cross_radius if frame or x in top_stations else 0.0,
                     cross_radius if frame or x in bottom_stations else 0.0)
            # A wide section brace follows both frame tubes over a longer
            # arc. Sample its saddle more closely at the two creases.
            sides = brace[1]
            if y == z and frame and brace_od >= chord_od * math.sin(math.pi / 8):
                # At a 45 degree joint the two frame tubes start to cut
                # the section saddle at the half-angle of 22.5 degrees.
                sides = 128 if wide_brace else 96
            elif 2 * brace_od >= chord_od:
                sides = 128 if y != z else 64
            braces.append(fitted_tube(a, b, brace_od, sides, chord_od / 2, radii,
                                      frame_radius=cross_radius if frame else 0.0))
        elif fitted and product.cross_positions and place in product.cross_positions:
            braces.append(fitted_tube(a, b, *brace, chord_od / 2, pair))
        else:
            braces.append(member(a, b, brace))
    if product.section_braces:
        estimated.append("section_braces")

    half_width, half_height = width / 2, height / 2
    if receivers and series.receiver_od.value > series.chord_od.value:
        # The published centre grid stays fixed. Only the receiver collars
        # extend beyond the section of the four main chords.
        outer, depth = series.receiver_od.value / 2000, series.receiver_length.value / 1000
        half_width, half_height = y + outer, z + outer
        simple = [simple_receiver_chord(series, length, cy, cz) for cy in (-y, y) for cz in (-z, z)]
        edges = []
        for cy in (-y, y):
            edges.extend((rectangle(0, cy - outer, depth, cy + outer),
                          rectangle(length - depth, cy - outer, length, cy + outer)))
            edges.extend(((depth, edge), (length - depth, edge)) for edge in (cy - chord_od / 2, cy + chord_od / 2))
    else:
        simple = chords(16 if series.stack_plate is not None else SIMPLE_CHORD_SIDES, 0.0)
        edges = [rectangle(0.0, -half_width, length, half_width)]
        edges.extend(((0.0, edge), (length, edge)) for edge in (chord_od - half_width, half_width - chord_od))
    lo, hi = (0.0, -half_width, -half_height), (length, half_width, half_height)
    if bent_plan is not None:
        top_lines = [bent_plan]
    elif top and top_has_diagonals and all(end == start for (_, end), (start, _) in zip(top, top[1:])):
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
            elif series.end_plate_bars == CLIPPED_CORNERS:
                edge = half_width - series.end_plate_inset.value / 1000
                far = math.sqrt(2) * (product.corner_plate_offset.value + series.end_plate_bar.value) / 1000
                inner = product.corner_plate_gap.value / 2000 if product.corner_plate_gap else 2 * y - edge - far
                plate_lines.extend(rectangle(x0, sign * inner, x1, sign * edge) for sign in (-1, 1))
            elif series.end_plate_bars == "sides":
                bar = plate_bar(series)
                edge = half_width - (series.end_plate_inset.value / 1000 if exposed else 0.0)
                plate_lines += [rectangle(x0, -edge, x1, bar - edge),
                                rectangle(x0, edge - bar, x1, edge)]
            else:
                span = series.end_plate_height.value / 2000 if exposed else half_width
                plate_lines.append(rectangle(x0, -span, x1, span))

    if receivers:
        slot = None
        if product.insert_cap_inner_diameter is not None:
            slot = (product.insert_cap_inner_diameter.value / 2000,
                    product.insert_cap_slot_angle, product.insert_cap_bevel_angle)
            estimated.extend(("insert_cap_slot_angle", "insert_cap_bevel_angle"))
        insert_pin = None
        if product.insert_pin_hole is not None:
            insert_pin = (product.insert_pin_hole.value / 2000, product.insert_pin_shank.value / 2000)
        main = [receiver_chord(series, length, cy, cz, product.insert_cap_layout, slot, insert_pin)
                for cy in (-y, y) for cz in (-z, z)]
        if product.insert_cap_layout:
            estimated.append("insert_cap_layout")
        estimated.append("receiver_profile")
        if single:
            top_lines.append(((length / 2, -y), (length / 2, y)))
        elif top_ladder:
            top_lines.extend(((x / 1000, -y), (x / 1000, y)) for x in product.cross_positions)
        elif series.frame_plate_thickness is not None:
            edge = series.frame_plate_size.value / 2000
            half = series.frame_plate_thickness.value / 2000
            plate_lines.extend(rectangle(x - half, -edge, x + half, edge) for x in frames)
        elif series.section_brace_span is None:
            top_lines.extend(((x, -y), (x, y)) for x in frames)
    elif exposed or open_corners:
        wall = series.chord_wall.value / 1000
        setback = series.end_insert_lip.value / 1000 if series.end_insert_lip else 0.0
        sides = SLOPED_CHORD_SIDES if series.end_frame_wall else 40
        if series.end_frame_setback:
            sides = SETBACK_CHORD_SIDES
        main = [open_chord(cy, cz, length, chord_od / 2, wall, setback, sides) for cy in (-y, y) for cz in (-z, z)]
        if setback:
            estimated.append("end_insert_profile")
            main.extend(end_insert(series, cy, cz, length, far)
                        for cy in (-y, y) for cz in (-z, z) for far in (False, True))
    else:
        main = chords(24 if end_parts else CHORD_SIDES, chord_inset)
    if product.internal_frames:
        estimated.append("internal_frames")
        for station in product.internal_frames:
            x = station / 1000
            end_parts.append(receiver_frame(x, y, z, chord_od / 2, cross[0] / 2, cutback))
            top_lines.append(((x, -y), (x, y)))

    up = (0.0, 0.0, 1.0)
    turns = joint_turns(series)
    if series.stack_plate is not None:
        from .corner_foot import corner_foot, foot_plan

        for x, direction in zip(frames, (1, -1)):
            for sy in (-1, 1):
                end_parts.append(corner_foot(series, x, direction, sy, False))
                simple.append(corner_foot(series, x, direction, sy, True))
        lo = (lo[0], lo[1], lo[2] - series.stack_depth.value / 1000)
        circle = [(math.cos(i * math.pi / 12), math.sin(i * math.pi / 12)) for i in range(24)]
        top_lines.extend(foot_plan(series, frames, y, chord_od / 2, circle))
    if product.castors:
        # Align the wheel side when joining. Only the floor moves, never
        # the centre of the chord grid or the end connections.
        turns = 1
        estimated.append("castors")
        lo = (lo[0], lo[1], hi[2] - product.rolling_height.value / 1000)
        tie_wall = product.castor_tie_wall
        if tie_wall:
            estimated.append("castor_tie_wall")
        mounts = assemblies(product.castors, product.castor_diameter.value / 1000, y, -z,
                            chord_od / 2, cross[0] / 2, cutback, tie_wall.value / 1000 if tie_wall else 0.)
        for assembly, simplified, plan in mounts:
            end_parts.append(assembly)
            simple.append(simplified)
            top_lines.extend(plan)

    return Generated(
        standard=merge(main + braces + plates + end_parts),
        simple=merge(simple),
        symbol=(*edges, *top_lines, *((start[:2], end[:2]) for start, end in top_uprights),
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
    run: float | None, measured: bool = False, spans: tuple[tuple[float, float], ...] = (),
    directions: tuple[str, ...] = (),
    every: int | None = None, foot: float = 0.0,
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
    if spans:
        # Separate centre lines allow unequal pitches and gaps at the bends.
        braces = []
        for i, (x0, x1) in enumerate(spans):
            start = int(directions[i] == "down") if directions else i % 2
            braces.append(((x0 / 1000, *chords[start]), (x1 / 1000, *chords[1 - start])))
        return braces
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
