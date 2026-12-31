"""Fixed fork straights with a top backbone and four leg sockets."""

import math
from itertools import pairwise, product as pairs

from ..model import Product
from . import Connection, Generated, joint_turns, rectangle, section_outside
from .fork_frame import corner_frame, open_frame
from .horizontal_fork import horizontal_chord
from .leg_socket import leg_socket
from .mesh import MeshData, merge, sleeve
from .square_socket import SquareSocket, square_socket
from .stacked_box import _gussets, _plan, _rail, _side_brace


def _seat(radius, plate, sides):
    """Distance from the tube axis to the facet at the inside of a flange."""
    flat = radius * math.cos(math.pi / sides)
    angles = ((2 * i + 1) * math.pi / sides for i in range(sides // 4))
    return min((flat - (radius - plate) * math.sin(a)) / math.cos(a) for a in angles)


def _round_ends(product, length, half, rise, radius, frames, sides, simple):
    s = product.series
    station = s.leg_inset.value / 1000
    outer = s.leg_radius.value / 1000
    plate = s.leg_plate.value / 1000
    y = half - radius - outer
    # The underside of each lip meets the curved rail and chord at this depth.
    run = station - frames[0] - _seat(radius, plate, 64)
    width = half - y - _seat(radius, plate, sides)
    for sy, place in ((-1, product.leg_front), (1, product.leg_rear)):
        barrel = leg_socket(outer, product.leg_bore.value / 2000, place.value / 1000 - y,
                            2 * (rise + radius), plate, run, width,
                            s.leg_hole.value / 2000, s.leg_hole_pitch.value / 1000, simple)
        for x, dx in ((station, 1), (length - station, -1)):
            faces = barrel.faces if sy == dx else tuple(f[::-1] for f in barrel.faces)
            yield MeshData(tuple((x + dx * u, sy * (y + v), w) for u, v, w in barrel.vertices), faces)

    for x, direction in ((frames[0], -1), (frames[-1], 1)):
        yield corner_frame(x, half, radius, 0., sides, rise=rise)[0]
        if not simple:
            centre = x + direction * (radius + s.gusset_plate.value / 2000)
            yield from _gussets(s, centre, half, rise)
    for x in frames[1:-1]:
        yield open_frame(x, half, rise, radius, sides)


def _video_gusset(s, half, rise, radius):
    """Hollow rectangular tube with one saddle against the post and one under the tie."""
    inner = s.gusset_inner.value / 2000
    span = (s.gusset_outer.value - s.gusset_inner.value) / 2000
    width = s.gusset_width.value / 1000
    depth = s.gusset_plate.value / 2000
    wall = s.gusset_wall.value / 1000
    slope = math.sqrt((span / width) ** 2 - 1)
    # Follow every facet of the round stock on both the inside and
    # outside rim. Split the opposite rim at the same fractions.
    stops = {-1., 0., 1.}
    for i in range(1, 16):
        x = radius * math.sin(i * math.tau / 64)
        for edge in (depth, depth - wall):
            if x < edge - 1e-10:
                stops.update((-x / edge, x / edge))

    def rim(inset):
        xs = [(depth - inset) * t for t in sorted(stops)]
        return [(x, inset) for x in xs] + [(x, width - inset) for x in reversed(xs)]

    def cut(x, u, end):
        tangent = _seat(radius, radius - abs(x), 64)
        start = inner + u * span / width
        if end:
            return x, start - (radius - tangent) * slope, rise - tangent
        y = half - tangent
        return x, y, rise - radius - (y - start) / slope

    shape = sleeve(2, (0., 1.), rim(0.), rim(wall))
    return MeshData(tuple(cut(*point) for point in shape.vertices), shape.faces)


def _video_ends(product, length, half, rise, radius, frames, sides, simple):
    s = product.series
    for x in frames:
        drilled = x not in (frames[0], frames[-1])
        yield open_frame(x, half, rise, radius, sides,
                         hole=s.tie_hole.value / 1000 if drilled else 0.,
                         pitch=s.tie_pitch.value / 1000 if drilled else 0.)
    if not simple:
        tube = _video_gusset(s, half, rise, radius)
        for x, sign in pairs((frames[0], frames[-1]), (-1, 1)):
            # A half turn about Z gives the matching saddle on the other post.
            yield MeshData(tuple((x + sign * u, sign * v, z) for u, v, z in tube.vertices), tube.faces)

    # The two edges of each capture meet different round members.
    # Recess the plate to touch each member at the inside face of the lip.
    inset = s.leg_inset.value / 1000
    height, plate = s.leg_height.value / 1000, s.leg_plate.value / 1000
    cut = rise + radius - height / 2 + plate
    for sy, place in ((-1, product.leg_front), (1, product.leg_rear)):
        y = place.value / 1000
        spec = SquareSocket(s.leg_radius.value / 1000, product.leg_bore.value / 2000,
                            height, plate, inset - frames[0] - _seat(radius, cut, 64),
                            s.capture_reach.value / 1000, s.capture_clip.value / 1000,
                            s.capture_tab.value / 1000, s.leg_hole.value / 2000,
                            s.leg_hole_pitch.value / 1000, half - y - _seat(radius, cut, sides))
        socket = square_socket(spec, simple)
        for x, dx in ((inset, 1), (length - inset, -1)):
            faces = socket.faces if sy == dx else tuple(f[::-1] for f in socket.faces)
            yield MeshData(tuple((x + dx * u, sy * (y + v), w) for u, v, w in socket.vertices), faces)


def _body(product, length, half, rise, radius, frames, simple):
    s = product.series
    sides = 16 if simple else 64
    chord = horizontal_chord(s, length, simple)
    for sy, z in pairs((-1, 1), (-rise, rise)):
        # Reverse X so all four tongues start at the origin. Put each
        # recess on the outside cheek for horizontal pins, on top otherwise.
        if s.pin_layout == "horizontal":
            points = ((length - u, sy * (half + w), z + sy * v) for u, v, w in chord.vertices)
        else:
            points = ((length - u, sy * half - v, z + w) for u, v, w in chord.vertices)
        yield MeshData(tuple(points), chord.faces)

    ends = _video_ends if s.cross_tubes == "video-sockets" else _round_ends
    yield from ends(product, length, half, rise, radius, frames, sides, simple)
    for a, b in pairwise(frames):
        # The tie surface uses 64 facets even on the simplified frame.
        yield _rail(a, b, rise, radius)
    if not simple:
        z = rise if product.first_diagonal == "down" else -rise
        for a, b in product.diagonal_spans:
            for side in (-half, half):
                yield _side_brace((a / 1000, side, z), (b / 1000, side, -z),
                                  s.brace_od.value / 1000, radius, ())
            z = -z


def _symbol(product, length, half, radius, frames):
    s = product.series
    if s.pin_layout == "horizontal":
        yield from _plan(s, half, radius, length, frames, (), ())
    else:
        reach = s.fork_reach.value / 1000
        for y in (-half, half):
            yield rectangle(-reach, y - radius, length + reach, y + radius)
            for x, size in ((0., s.fork_pin), (length, s.fork_pin), (length, s.fork_spotface)):
                yield _circle(x, y, size.value / 2000)
        for x in frames:
            yield ((x, -half), (x, half))
    yield ((frames[0], 0.), (frames[-1], 0.))
    if s.cross_tubes == "video-sockets":
        offset = s.tie_pitch.value / 2000
        for x, y in pairs(frames[1:-1], (-offset, offset)):
            yield _circle(x, y, s.tie_hole.value / 2000)
    inset = s.leg_inset.value / 1000
    for x, y in pairs((inset, length - inset), (-product.leg_front.value, product.leg_rear.value)):
        yield _circle(x, y / 1000, product.leg_bore.value / 2000)


def _circle(x, y, radius):
    points = tuple((x + radius * math.cos(i * math.pi / 12), y + radius * math.sin(i * math.pi / 12))
                   for i in range(24))
    return (*points, points[0])


def generate_socket_frame(product: Product) -> Generated:
    s = product.series
    width, height = section_outside(s)
    length = product.length.value / 1000
    radius = s.chord_od.value / 2000
    half, rise = width / 2 - radius, height / 2 - radius
    inset = s.frame_inset.value / 1000
    frames = (inset, *(x / 1000 for x in product.cross_positions), length - inset)
    reach = s.fork_reach.value / 1000
    turns = joint_turns(s)
    return Generated(
        standard=merge(_body(product, length, half, rise, radius, frames, False)),
        simple=merge(_body(product, length, half, rise, radius, frames, True)),
        symbol=tuple(_symbol(product, length, half, radius, frames)),
        connections=(Connection("tongue", (0., 0., 0.), (-1., 0., 0.), (0., 0., 1.), turns),
                     Connection("fork", (length, 0., 0.), (1., 0., 0.), (0., 0., 1.), turns)),
        expected_lo=(-reach, -width / 2, -height / 2),
        expected_hi=(length + reach, width / 2, height / 2),
        estimated=("cross_positions", "diagonal_spans"),
    )
