"""Chords with a horizontal slot, a rounded tongue and vertical pin bores."""

import math
from itertools import pairwise

from ..model import Series
from .fork import bridge, tongue
from .mesh import MeshData


def horizontal_chord(series: Series, length: float, simple: bool, *,
                     bores: tuple[float, ...] = (), diameter: float = 0., sleeve_bore: float = 0.) -> MeshData:
    """One closed chord with the fork at X = 0 and the tongue at X = length.

    Standard may have transverse bores along Y at the given X positions.
    """
    radius = series.chord_od.value / 2000
    pin = series.fork_pin.value / 2000
    reach = series.fork_reach.value / 1000
    shank = series.fork_shank.value / 1000
    fork = _fork(radius, pin, reach, shank, series.fork_slot.value / 2000,
                 series.fork_nose_radius.value / 1000, series.fork_root.value / 1000,
                 series.fork_root_radius.value / 1000, series.fork_spotface.value / 2000,
                 series.fork_outer_floor.value / 1000, simple)
    tab = tongue(radius, pin, reach, series.tongue_nose_radius.value / 1000,
                 series.tongue_root.value / 1000, series.tongue_root_radius.value / 1000,
                 series.tongue_thickness.value / 1000, shank=shank, simple=simple, cap=False)
    if series.pin_layout == "horizontal-mixed":
        # Keep both the joint pin and the retaining pins on Y. Turning
        # only the fork brings the outer recess to the positive Y face.
        upright = MeshData(tuple((x, z, -y) for x, y, z in fork.vertices), fork.faces)
        return bridge(upright, tab, shank, length, bores=bores, diameter=diameter, sleeve_bore=sleeve_bore)
    # Turn the tab about X to align its bore with the upright pin.
    upright = MeshData(tuple((x, -z, y) for x, y, z in tab.vertices), tab.faces)
    return bridge(fork, upright, shank, length, bores=() if simple else bores, diameter=diameter)


def _fork(radius, pin, reach, shank, half, nose, root, bend, spot, floor, simple):
    """Build the two cheeks, with a sharp-edged spotface on the upper cheek only."""
    quarter = 4 if simple else 16
    step = math.pi / (2 * quarter)
    vertices, faces = {}, []
    base = root + bend
    gap = round(half - bend, 13)
    # At a semicircular root the two halves meet directly. A smaller
    # radius leaves a flat between them at the back of the slot.
    split = math.acos(gap / radius)
    count = quarter if gap == 0 else min(quarter - 1, max(1, round(split / step)))

    def arc(x, r, start, stop, n):
        return [(x, r * math.sin(a), r * math.cos(a))
                for a in (start + (stop - start) * i / n for i in range(n + 1))]

    for sz in (1, -1):
        # The upper skin meets the counterbore. The lower skin meets the
        # through bore. Follow each circle at the same angles as the pin.
        opening = spot if sz > 0 else pin
        # X, outside radius, half-gap, skin opening and optional pin point.
        # Rotate the outer nose around X. The matching inner round is
        # cylindrical along Y, so the slot also widens towards the tip.
        stations = []
        for i in range(quarter, -1, -1):
            x = nose - reach - nose * math.sin(i * step)
            inset = nose * (1 - math.cos(i * step))
            stations.append((x, radius - inset, half + inset, 0, None))
        for i in range(2 * quarter + 1):
            dx, dy = -math.cos(i * step), math.sin(i * step)
            stations.append((opening * dx, radius, half, opening * dy, (pin * dx, pin * dy)))
        for i in range(quarter + 1):
            x = root + bend * math.sin(i * step)
            stations.append((x, radius, gap + bend * math.cos(i * step), 0, None))

        for sy in (1, -1):
            def index(point):
                x, y, z = point
                key = (round(x, 13), round(sy * y, 13), round(sz * z, 13))
                return vertices.setdefault(key, len(vertices))

            def triangle(a, b, c):
                i, j, k = index(a), index(b), index(c)
                faces.append((i, j, k) if sy == sz else (i, k, j))

            def strip(left, right):
                for (a, b), (c, d) in zip(pairwise(left), pairwise(right), strict=True):
                    triangle(a, c, d)
                    triangle(a, d, b)

            previous = previous_wall = None
            for x, r, cut, y, bore in stations:
                skin = arc(x, r, math.asin(y / r), math.acos(cut / r), count)
                slot = [skin[-1], (*bore, cut) if bore else (x, 0, cut)]
                if previous is None:
                    for a, b in pairwise(skin):
                        triangle(slot[-1], a, b)
                else:
                    strip(previous, skin)
                    strip(previous_slot, slot)
                if bore:
                    wall = [slot[-1]]
                    if sz > 0:
                        wall.extend([(*bore, floor), (x, y, floor)])
                    wall.append(skin[0])
                    if previous_wall is not None:
                        strip(previous_wall, wall)
                    previous_wall = wall
                previous, previous_slot = skin, slot

            if gap:
                web = arc(base, radius, split, math.pi / 2, quarter - count)
                for a, b in pairwise([slot[-1], *web]):
                    triangle((base, 0, 0), a, b)
                skin.extend(web[1:])
            strip(skin, arc(shank, radius, 0, math.pi / 2, quarter))
    return MeshData(tuple(vertices), tuple(faces))
