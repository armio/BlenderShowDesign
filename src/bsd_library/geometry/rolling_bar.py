"""Tyler 24 × 36 castor bars. Work in inches relative to the bar underside.

Fit the end saddles to the chord facets, keeping the small offsets of the
plate, slots and bolt grid. Model each castor trailing towards negative X.
"""

import math
from itertools import pairwise

from ..model import Product
from .cable_castor import _loft, _turned
from .mesh import MeshData, box, merge, sleeve, tube

_MM = 25.4
_PLATE = .157549
_BOLT_X = (-1.1875, 1.1875)
_BAR_OFFSET = .0065
_QUADRANTS = ((1, 1), (-1, 1), (-1, -1), (1, -1))


def _drilled(levels, columns, rows, radius, *, slot=0., corner=0., steps=5):
    """One closed solid with through holes along Z.

    Each level gives Z, half width, near Y and far Y. A cell surrounds
    each hole. Its four corners fan around the bore or follow the quarter
    rounds on the plate. Split the outside walls at the same cell edges.
    """
    vertices, faces = {}, []

    def face(*points, reverse=False):
        indices = tuple(dict.fromkeys(vertices.setdefault(tuple(round(c, 10) for c in p), len(vertices))
                                      for p in points))
        if len(indices) > 2:
            faces.append(indices[::-1] if reverse else indices)

    def limits(seq, lo, hi):
        return [lo, *((a + b) / 2 for a, b in pairwise(seq)), hi]

    previous, starts = {}, {}
    for z, half, lo, hi in levels:
        top = z == levels[-1][0]
        bottom = z == levels[0][0]
        xs, ys = limits(columns, -half, half), limits(rows, lo, hi)
        for i, x in enumerate(columns):
            for j, y in enumerate(rows):
                outside, inside = [], []
                for q, (sx, sy) in enumerate(_QUADRANTS):
                    right, back = i + (sx > 0), j + (sy > 0)
                    outer_x, outer_y = xs[right], ys[back]
                    r = corner if right in (0, len(columns)) and back in (0, len(rows)) else 0.
                    for k in range(steps + 1):
                        angle = math.pi / 2 * (q + k / steps)
                        u, v = math.cos(angle), math.sin(angle)
                        outside.append((outer_x + r * (u - sx), outer_y + r * (v - sy), z))
                        if top or bottom:
                            inside.append((x + radius * u, y + slot * sy + radius * v, z))

                key = i, j
                if key in previous:
                    lower = previous[key]
                    # Keep only the exterior edges of the cells.
                    for q, edge in enumerate((j + 1 == len(rows), i == 0, j == 0, i + 1 == len(columns))):
                        end = (q + 1) * (steps + 1) - 1
                        for k in range(end - steps, end + int(edge)):
                            h = (k + 1) % len(outside)
                            if outside[k] != outside[h]:
                                face(lower[k], lower[h], outside[h], outside[k])
                previous[key] = outside
                if bottom:
                    starts[key] = inside
                if top or bottom:
                    for k in range(len(inside)):
                        face(outside[k - 1], outside[k], inside[k], inside[k - 1], reverse=bottom)
                        if top:
                            start = starts[key]
                            face(start[k], start[k - 1], inside[k - 1], inside[k])
    return MeshData(tuple(vertices), tuple(faces))


def _offsets(y):
    # The plate slots are centred on the pivot. The 3.125 in bolt
    # rectangle is displaced .0235 in outboard at both ends of a bar.
    return (-1.586, 1.539) if y < 0 else (-1.539, 1.586)


def _bar(width, height, half, radius, pivots, simple):
    # Linear interpolation between chord vertices gives the exact saddle
    # on each facet. The two end lands are offset 1/32 in from centre.
    quarter = 4 if simple else 16
    step = math.pi / (2 * quarter)
    fillet = .125
    levels = {0., height}
    divisions = 1 if simple else 6
    for i in range(divisions + 1):
        h = fillet * (1 - math.cos(i * math.pi / (2 * divisions)))
        levels.update((h, height - h))

    def depth(h):
        angle = (int(math.asin(abs(h) / radius) / step) + .5) * step
        return (radius * math.cos(step / 2) - abs(h) * math.sin(angle)) / math.cos(angle)

    for land in (.71875, .65625):
        levels.add(radius - depth(land))
    for i in range(1 - quarter, quarter):
        z = radius * (1 + math.sin(i * step))
        if 0 < z < height and depth(z - radius) > .65625:
            levels.add(z)

    profile = []
    for z in sorted(levels):
        d = max(0., fillet - min(z, height - z))
        extent = width / 2 - fillet + math.sqrt(fillet**2 - d**2)
        cut = depth(z - radius)
        profile.append((z, extent, -half + max(cut, .71875), half - max(cut, .65625)))
    rows = sorted(y + dy for y in pivots for dy in _offsets(y))
    return _drilled(profile, _BOLT_X, rows, .17, steps=2 if simple else 5)


def _plate(simple):
    # 80 by 105 mm plate with four oblong holes. The slots have a
    # slightly narrower pitch than the bar. Preserve their own centre.
    half, reach = 40 / _MM, 52.5 / _MM
    return _drilled([(-_PLATE, half, -reach, reach), (0., half, -reach, reach)],
                    (-1.181, 1.181), (-1.5405, 1.5405), .177,
                    slot=.0455, corner=10 / _MM, steps=3 if simple else 6)


def _fasteners(x, y, height, simple):
    def circle(radius, n):
        return [(x + radius * math.cos(math.tau * i / n), y + radius * math.sin(math.tau * i / n))
                for i in range(n)]

    # A half-inch across flats. Separate the nut from its washer,
    # and omit the hidden threads through the nut.
    hexagon = circle(.5 / math.sqrt(3), 6)
    for a, b in ((-.376299, -_PLATE), (height + .0635, height + .3961)):
        yield _loft([[(u, v, z) for u, v in hexagon] for z in (a, b)])
    n = 8 if simple else 16
    yield tube((x, y, -_PLATE), (x, y, height + .0635), .3125, n)
    yield sleeve(2, (height, height + .0635), circle(.3515, n), circle(.1745, n))
    yield tube((x, y, height + .3961), (x, y, height + .592451), .24033, n)


def _roller(trail, axle, radius, simple):
    """Local U follows the axle and V follows the trail."""
    if simple:
        yield tube((-.7935, trail, axle), (.7935, trail, axle), 2 * radius, 12)
    else:
        # Dished hub, shoulder and crowned tread. Omit the tread texture.
        # End the hub at the cheek. The bearing inside the fork is concealed.
        profile = [(-.7935, .585), (-.13, .672), (-.105, .701),
                   (-.105, .942), (-.13, .971), (-.653, 1.119), (-.675, 1.148),
                   (-.675, 1.563), (-.6723, 1.575), (-.6723, 1.596),
                   (-.6662, 1.629), (-.6418, 1.85), (-.5777, 1.9553),
                   (-.2913, 1.9777), (-.005, radius)]
        yield _turned(profile + [(-u, r) for u, r in reversed(profile)], 40, axle=(trail, axle))
    for sign in (-1, 1):
        ends = sorted((sign * .9313, sign * 1.12815))
        yield _turned([(u, .341) for u in ends], 6, axle=(trail, axle))


def _yoke(trail, axle, simple):
    # Race under the plate, pressed crown and tapering cheeks. Preserve
    # the wheel width between cheek flats and extend the hub up to them.
    if simple:
        yield tube((0., 0., -.604), (0., 0., -_PLATE), 3., 12)
    else:
        yield _turned([(-.604, 1.34), (-.5156, 1.374), (-.4271, 1.374),
                       (-.3865, 1.509), (-.335, 1.509), (-.29, 1.531),
                       (-.224, 1.531), (-.224, 1.547), (-_PLATE, 1.547)], 32)
    yield box((-1.1201, -1.10, -.78), (1.1201, 1.84, -.604))
    for sign in (-1, 1):
        rings = []
        for z, start, end, width in (
            (axle - .598, trail - .519, trail + .313, .7935),
            (axle - .561, trail - .54, trail + .451, .7935),
            (axle - .46, trail - .596, trail + .552, .7935),
            (axle - .287, trail - .691, trail + .586, .7935),
            (axle + .45, trail - 1.026, trail + .492, .7935),
            (-2.314, .30, 2.027, .9823),
            (-1.594, -.29, 1.935, .9823),
            (-.78, -.98, 1.838, .9823),
        ):
            section = ((width, end), (width, start), (width + .1378, start), (width + .1378, end))
            rings.append([(sign * u, v, z) for u, v in section[::sign]])
        yield _loft(rings, twisted=True)
        if not simple:
            # The hinge pin is visible on either side of the brake arm.
            for a, b in ((1.1201, 1.155), (1.33, 1.445)):
                yield tube((sign * a, .1547, -1.594), (sign * b, .1547, -1.594), .205, 12)
            lever = [(-.62, -1.495), (.04, -1.818), (.265, -1.818),
                     (.39, -1.64), (.39, -1.432), (-.62, -1.436)]
            yield _loft([[(u, v, z) for v, z in lever] for u in sorted((sign * 1.155, sign * 1.33))])
    if not simple:
        # The pedal pitches away from the axle, clear of the tread.
        outline = [(-1.4264, -1.111), (-.62, -1.495), (-.62, -1.436), (-1.398, -1.0593)]
        yield _loft([[(u, v, z) for v, z in outline] for u in (-1.33, 1.33)])


def rolling_bars(product: Product, simple: bool):
    """Yield both saddled bars and the four plate-mounted castors, in metres."""
    s = product.series
    r = s.chord_od.value / (2 * _MM)
    half = s.width.value / (2 * _MM) - r
    bottom = -s.height.value / (2 * _MM)
    height = s.castor_bar_height.value / _MM
    width = s.castor_bar_width.value / _MM
    radius = product.castor_diameter.value / (2 * _MM)
    trail = product.castor_trail.value / _MM
    axle = radius - product.rolling_height.value / _MM - 2 * bottom

    def place(part, x, y):
        return MeshData(tuple(((x + u) * .0254, (y + v) * .0254, (bottom + z) * .0254)
                              for u, v, z in part.vertices), part.faces)

    for x in sorted({x for x, _, _ in product.castors}):
        pivots = [y / _MM for station, y, _ in product.castors if station == x]
        bar = _bar(width, height, half, r, pivots, simple)
        yield place(bar, x / _MM + _BAR_OFFSET, 0.)

    assembly = merge((*_yoke(trail, axle, simple), *_roller(trail, axle, radius, simple)))
    wheel = MeshData(tuple((-v, u, w) for u, v, w in assembly.vertices), assembly.faces)
    plate = _plate(simple)
    for x, y, yaw in product.castors:
        if yaw != 180:
            raise ValueError("Rolling bar castors must trail towards negative X")
        parts = [plate, wheel]
        for u in _BOLT_X:
            for v in _offsets(y):
                parts.extend(_fasteners(u + _BAR_OFFSET, v, height, simple))
        yield place(merge(parts), x / _MM, y / _MM)
