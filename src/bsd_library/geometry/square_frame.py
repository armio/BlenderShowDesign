"""Square chord video truss with open lower face and a drilled upper rail."""

import math
from itertools import pairwise, product as pairs

from ..model import Product
from . import Connection, Generated, joint_turns, rectangle, section_outside
from .mesh import MeshData, merge, sleeve
from .socket_frame import _symbol
from .square_bumper import bumper
from .square_fork import fitting
from .square_socket import SquareSocket, square_socket
from .square_tube import square_tube
from .truss_box import _flat_web


def _place(mesh, x=0., y=0., z=0., dx=1, dy=1):
    """Mirror an end detail across the pin or side plane without flipping normals."""
    faces = mesh.faces if dx == dy else tuple(face[::-1] for face in mesh.faces)
    return MeshData(tuple((x + dx * u, y + dy * v, z + w) for u, v, w in mesh.vertices), faces)


def _gusset(s, side, top):
    """Cut the upper end horizontal and the lower end flush to the post."""
    run = s.gusset_run.value / 1000
    half = s.gusset_plate.value / 2000
    width = s.gusset_width.value / 1000
    wall = s.gusset_wall.value / 1000
    outer = rectangle(-half, 0., half, width)[:-1]
    inner = rectangle(wall - half, wall, half - wall, width - wall)[:-1]
    tube = sleeve(2, (0., 1.), outer, inner)
    # Project a section normal to the 30 degree slope onto each cut.
    root = math.sqrt(3)
    return MeshData(tuple((x, side - run + 2 * u / root, top) if end else
                          (x, side, top - run * root + 2 * u)
                          for x, u, end in tube.vertices), tube.faces)


def _both(offset, diameter, shift=0.):
    return ((-offset + shift, diameter), (offset + shift, diameter))


def _frame(s, x, half, rise, end, simple):
    size = s.cross_od.value / 1000
    wall = s.cross_wall.value / 1000
    corner = s.chord_corner.value / 1000
    side, top = half - size / 2, rise - size / 2
    small = s.post_hole.value / 1000
    large = s.end_hole.value / 1000
    drill = s.tie_hole.value / 1000
    offset = s.bumper_inner.value / 1000

    # Run local X up the post. The two small bumper pilots are on the
    # outside wall only. The other drills pass through both walls.
    axial = _both(s.post_offset.value / 1000, small)
    if end:
        axial += _both(s.end_offset.value / 1000, large)
    transverse = () if end else tuple((n * s.rail_pitch.value / 1000, drill) for n in range(-2, 3))
    post = square_tube(-top, top, size, wall, simple,
                       y_pos=transverse + _both(offset, small), y_neg=transverse,
                       z_pos=axial, z_neg=axial, inner_corner=s.gusset_wall.value / 1000 if end else corner)
    upright = MeshData(tuple((-w, v, u) for u, v, w in post.vertices), post.faces)
    for sy in (-1, 1):
        yield _place(upright, x, sy * half, dy=sy)

    # Rotate the tie around Z so that local X runs across the section.
    axial = _both(offset, large) if end else ()
    shift = 0. if end else -s.tie_shift.value / 1000
    holes = _both(s.tie_offset.value / 1000, drill, shift)
    tie = square_tube(-side, side, size, wall, simple,
                      y_pos=axial, y_neg=axial, z_pos=holes, z_neg=holes, inner_corner=corner)
    yield MeshData(tuple((x - v, u, rise + w) for u, v, w in tie.vertices), tie.faces)
    if end and not simple:
        gusset = _gusset(s, side, top)
        for sy in (-1, 1):
            yield _place(gusset, x, dy=sy)


def _chords(s, length, half, rise, simple):
    shank = s.fork_shank.value / 1000
    stock = square_tube(shank, length - shank, s.chord_od.value / 1000,
                        s.chord_wall.value / 1000, simple, corner=s.chord_corner.value / 1000)

    def end(fork):
        return fitting(s.fork_od.value / 2000, s.fork_pin.value / 2000,
                       s.fork_reach.value / 1000, shank, s.fork_slot.value / 1000,
                       s.fork_root.value / 1000, s.fork_spotface.value / 2000,
                       s.fork_outer_floor.value / 1000, s.tongue_thickness.value / 1000,
                       s.tongue_root.value / 1000, s.tongue_root_radius.value / 1000,
                       simple, fork=fork)

    fork, tongue = end(True), end(False)
    for sy, z in pairs((-1, 1), (-rise, rise)):
        y = sy * half
        yield _place(stock, y=y, z=z)
        yield _place(tongue, y=y, z=z, dy=sy)
        yield _place(fork, length, y, z, dx=-1, dy=sy)


def _pads(s, frames, outside, simple):
    pad = bumper(s.bumper_width.value / 1000, s.bumper_height.value / 1000,
                 s.bumper_depth.value / 1000, s.bumper_bevel.value / 1000,
                 s.bumper_neck.value / 1000, s.bumper_notch.value / 1000,
                 s.bumper_outer.value / 1000, s.bumper_inner.value / 1000,
                 s.bumper_hole.value / 1000, s.bumper_recess.value / 1000, simple)
    for x, sy in pairs(frames, (-1, 1)):
        yield _place(pad, x, sy * outside, dy=sy)


def _body(product, length, half, rise, radius, frames, pads, simple):
    s = product.series
    yield from _chords(s, length, half, rise, simple)
    yield from _pads(s, pads, half + radius, simple)
    for x in frames:
        yield from _frame(s, x, half, rise, x in (frames[0], frames[-1]), simple)
    for (a, b), first, count in zip(pairwise(frames), product.rail_starts, product.rail_counts, strict=True):
        holes = tuple(((first + n * s.rail_pitch.value) / 1000, s.rail_hole.value / 1000)
                      for n in range(count))
        inside = s.cross_wall if a == frames[0] or b == frames[-1] else s.chord_corner
        rail = square_tube(a + radius, b - radius, 2 * radius, s.cross_wall.value / 1000,
                           simple, z_pos=holes, z_neg=holes, inner_corner=inside.value / 1000)
        yield _place(rail, z=rise)

    inset = s.leg_inset.value / 1000
    spec = SquareSocket(s.leg_radius.value / 1000, product.leg_bore.value / 2000,
                        s.leg_height.value / 1000, s.leg_plate.value / 1000,
                        inset - frames[0] - radius, s.capture_reach.value / 1000,
                        s.capture_clip.value / 1000, s.capture_tab.value / 1000,
                        s.leg_hole.value / 2000, s.leg_hole_pitch.value / 1000)
    socket = square_socket(spec, simple)
    for sy, place in ((-1, product.leg_front), (1, product.leg_rear)):
        y = sy * place.value / 1000
        yield _place(socket, inset, y, dy=sy)
        yield _place(socket, length - inset, y, dx=-1, dy=sy)
    if not simple:
        z = rise if product.first_diagonal == "down" else -rise
        for a, b in product.diagonal_spans:
            for side in (-half, half):
                yield _flat_web((a / 1000, side, z), (b / 1000, side, -z),
                                s.brace_od.value / 2000, s.brace_wall.value / 1000, radius)
            z = -z


def generate_square_frame(product: Product) -> Generated:
    s = product.series
    width, height = section_outside(s)
    length, radius = product.length.value / 1000, s.chord_od.value / 2000
    half, rise = width / 2 - radius, height / 2 - radius
    inset = s.frame_inset.value / 1000
    frames = (inset, *(x / 1000 for x in product.cross_positions), length - inset)
    middle = len(frames) // 2
    pads = (frames[0], frames[middle - 1], frames[middle], frames[-1])
    reach, turns = s.fork_reach.value / 1000, joint_turns(s)
    pad_half = s.bumper_width.value / 2000
    edge = width / 2 + s.bumper_depth.value / 1000
    outlines = tuple(rectangle(x - pad_half, sy * width / 2, x + pad_half, sy * edge)
                     for x, sy in pairs(pads, (-1, 1)))
    args = product, length, half, rise, radius, frames, pads
    return Generated(
        standard=merge(_body(*args, False)),
        simple=merge(_body(*args, True)),
        symbol=(*_symbol(product, length, half, radius, frames), *outlines),
        connections=(Connection("tongue", (0., 0., 0.), (-1., 0., 0.), (0., 0., 1.), turns),
                     Connection("fork", (length, 0., 0.), (1., 0., 0.), (0., 0., 1.), turns)),
        expected_lo=(-reach, -edge, -height / 2),
        expected_hi=(length + reach, edge, height / 2),
        estimated=("cross_positions", "diagonal_spans", "rail_starts", "rail_counts"),
    )
