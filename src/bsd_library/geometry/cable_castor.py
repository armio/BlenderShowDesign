"""Tyler cable truss castor, with the wheel trailing across the truss.

Profiles are estimates from the end, side and plan projections. Local
coordinates use the drawing's four-inch wheel as scale. The mounting
face is Z = 0 and the finished floor fixes the axle height.
"""

import math

from .mesh import MeshData, box, merge, tube


def _loft(rings, *, twisted=False):
    """Close a series of equal-sized rings, CCW looking back along the axis."""
    vertices = tuple(point for ring in rings for point in ring)
    n = len(rings[0])
    faces = [tuple(reversed(range(n)))]
    for start in range(0, len(vertices) - n, n):
        for i in range(n):
            a, b = start + i, start + (i + 1) % n
            if twisted:
                faces.extend(((a, b, b + n), (a, b + n, a + n)))
            else:
                faces.append((a, b, b + n, a + n))
    faces.append(tuple(range(len(vertices) - n, len(vertices))))
    return MeshData(vertices, tuple(faces))


def _turned(profile, sides, *, axle=None):
    """Turn (station, radius) samples about Z or the axle parallel to X."""
    circle = [(math.cos(math.tau * i / sides), math.sin(math.tau * i / sides)) for i in range(sides)]
    rings = []
    for station, radius in profile:
        if axle is None:
            rings.append([(u * radius, v * radius, station) for u, v in circle])
        else:
            y, z = axle
            rings.append([(station, y + u * radius, z + v * radius) for u, v in circle])
    return _loft(rings)


def _mount(height, stud_height, simple):
    # The shorter truss shows studs beyond the upper nuts. On the other
    # two lengths the longer ends project below the mounting plate.
    plate, lower = (.125, .3125) if stud_height > .3125 else (.1875, .375)
    half, reach = 1.59375, 2.
    if simple:
        yield box((-half, -reach, -plate), (half, reach, 0.))
    else:
        outline = []
        for i, (sx, sy) in enumerate(((1, 1), (-1, 1), (-1, -1), (1, -1))):
            for j in range(4):
                angle = math.pi / 2 * (i + j / 3)
                outline.append((sx * (half - .375) + .375 * math.cos(angle),
                                sy * (reach - .375) + .375 * math.sin(angle)))
        yield _loft([[(x, y, z) for x, y in outline] for z in (-plate, 0.)])

    for x in (-1.1875, 1.1875):
        for y in (-1.5625, 1.5625):
            if simple:
                top = height + stud_height
                yield box((x - .25, y - .25, height), (x + .25, y + .25, top))
                continue
            for sign, base, stack in ((1, height, stud_height), (-1, -plate, lower)):
                washer = base + sign * .0625
                nut = base + sign * min(stack, .3125)
                yield tube((x, y, base), (x, y, washer), .75, 12)
                yield _loft([[(x + .29 * math.cos(i * math.pi / 3),
                               y + .29 * math.sin(i * math.pi / 3), z) for i in range(6)]
                             for z in sorted((washer, nut))])
                if stack > .3125:
                    yield tube((x, y, nut), (x, y, base + sign * stack), .3125, 12)

    # The race and its rolled lip sit between the plate and fork crown.
    if simple:
        yield tube((0., 0., -.625), (0., 0., -plate), 2.875, 8)
    else:
        yield _turned([(-.625, 1.375), (-.5625, 1.4375), (-.5, 1.4375),
                       (-.5, 1.375), (-.4375, 1.375), (-.4375, 1.5),
                       (-.375, 1.5625), (-plate, 1.5625)], 24)


def _fork(simple):
    # Horizontal sections of the pressed cheeks, bottom up. The leading
    # edge flares away from the wheel and the opposite edge rounds the axle.
    yield box((-1.4375, -1.125, -.875), (1.4375, 1.75, -.625))
    if not simple:
        # Rolled web below the rear of the crown, clear of the tread.
        web = ((-1.25, -1.6875), (-1.25, -1.5), (-1., -1.1875), (-.625, -1.),
               (-.25, -.875), (.25, -.875), (.625, -1.), (1., -1.1875),
               (1.25, -1.5), (1.25, -1.6875))
        yield _loft([[(x, y, z) for x, z in web] for y in (-1.125, -1.)])
    for sign in (-1, 1):
        rings = []
        for z, back, front, flare in (
            (-3.75, .875, 1.875, 1.125),
            (-3.6875, .6875, 2.0625, 1.25),
            (-3.5625, .625, 2.15625, 1.3125),
            (-3.4375, .5625, 2.1875, 1.3125),
            (-2.75, .125, 2.0625, 1.4375),
            (-2.375, -.0625, 2.0625, 1.4375),
            (-2., -.25, 2., 1.4375),
            (-.875, -1., 1.75, 1.375),
        ):
            if simple:
                if z not in (-3.75, -3.4375, -.875):
                    continue
                section = ((.65625, front), (.65625, back), (1., back), (1., front))
            else:
                section = ((.8125, front), (.8125, back + .375), (flare - .125, back),
                           (flare, back + .0625), (.9375, back + .4375), (.9375, front))
            rings.append([(sign * x, y, z) for x, y in section[::sign]])
        yield _loft(rings, twisted=not simple)


def _wheel(y, z, simple):
    if simple:
        yield tube((-.65625, y, z), (.65625, y, z), 4., 12)
        for sign in (-1, 1):
            yield tube((sign, y, z), (sign * 1.25, y, z), .625, 4)
        return

    # Raised axle boss, dished hub, tyre shoulder and crowned tread.
    profile = [(-.8125, .3125), (-.625, .3125), (-.625, .5),
               (-.375, .6875), (-.375, 1.125), (-.5625, 1.25),
               (-.5625, 1.5625), (-.65625, 1.5625), (-.65625, 1.875),
               (-.5625, 1.96875)]
    other = [(-x, radius) for x, radius in reversed(profile)]
    yield _turned(profile + [(0., 2.)] + other, 32, axle=(y, z))
    for sign in (-1, 1):
        ends = sorted((sign * .9375, sign * 1.1875))
        yield _turned([(end, .34375) for end in ends], 6, axle=(y, z))
    yield tube((1.1875, y, z), (1.3125, y, z), .375, 12)


def cable_castor(x, y, z, diameter, drop, bar_height, simple, *, stud_height, yaw=90) -> MeshData:
    """One plate-mounted wheel at a bar underside, with lengths in metres.

    Yaw is +90 for trail towards +Y and -90 towards -Y. A half turn also
    swaps the two axle ends. The mounting bolts stay on their original grid.
    Stud height includes the upper nut and washer above the bar.
    """
    if yaw not in (-90, 90):
        raise ValueError("Cable castors must trail along Y")
    unit = diameter / 4
    direction = 1 if yaw == 90 else -1
    parts = merge((*_mount(bar_height / unit, stud_height / unit, simple), *_fork(simple),
                   *_wheel(1.5625, 2. - drop / unit, simple)))
    vertices = tuple((x + direction * u * unit, y + direction * v * unit, z + w * unit)
                     for u, v, w in parts.vertices)
    return MeshData(vertices, parts.faces)
