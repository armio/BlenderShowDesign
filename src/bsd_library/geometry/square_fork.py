"""Round fork fittings with square-cut tips and closed backs."""

import math
from itertools import pairwise

from .mesh import MeshData


def fitting(radius: float, pin: float, reach: float, shank: float, slot: float,
            root: float, spot: float, floor: float, thickness: float,
            shoulder: float, bend: float, simple: bool, *, fork: bool) -> MeshData:
    """Return the fork or tongue in metres, pointing along −X with a pin through Y.

    Pin and spot are radii. The slot and tongue use full widths. The
    counterbore on the +Y cheek ends at Y = floor. Root and shoulder
    measure from the pin to the centres of the respective rounds.
    """
    if not (0 < thickness < slot < 2 * floor and 0 < pin < spot < reach
            and reach < root < shank - slot / 2 and reach < shoulder < shank - bend
            and 0 < bend < radius - thickness / 2 and math.hypot(spot, floor) < radius):
        raise ValueError("The cuts must fit the stock and leave a complete spotface")

    quarter = 4 if simple else 16
    step = math.pi / (2 * quarter)
    half = slot / 2 if fork else thickness / 2
    start = root if fork else shoulder
    turn = slot / 2 if fork else bend
    seat = 0 if fork else half + bend
    split = math.acos(seat / radius)
    count = quarter if fork else min(quarter - 1, max(1, round((math.pi / 2 - split) / step)))
    vertices, faces = {}, []

    def arc(x, low, high, n):
        return [(x, radius * math.cos(a), radius * math.sin(a))
                for a in (low + (high - low) * i / n for i in range(n + 1))]

    for sy in (1, -1):
        # Match angles across the counterbore, pin and both mating flats.
        # The slot root rounds into the midplane. The tongue rounds away
        # from it, leaving a flat shoulder in front of the full shank.
        recess = fork and sy > 0
        opening = spot if recess else pin
        stations = [(-reach, half, 0, None)]
        for i in range(2 * quarter + 1):
            u, v = -math.cos(i * step), math.sin(i * step)
            stations.append((opening * u, half, opening * v, (pin * u, pin * v)))
        for i in range(quarter + 1):
            cut = seat + (half - seat) * math.cos(i * step)
            stations.append((start + turn * math.sin(i * step), cut, 0, None))

        for sz in (1, -1):
            def index(point):
                x, y, z = point
                key = round(x, 13), round(sy * y, 13), round(sz * z, 13)
                return vertices.setdefault(key, len(vertices))

            def triangle(a, b, c, reverse=False):
                i, j, k = index(a), index(b), index(c)
                faces.append((i, k, j) if (sy != sz) != reverse else (i, j, k))

            def strip(left, right, reverse=False):
                for (a, b), (c, d) in zip(pairwise(left), pairwise(right), strict=True):
                    triangle(a, b, d, reverse)
                    triangle(a, d, c, reverse)

            def fan(centre, rim, reverse=False):
                for a, b in pairwise(rim):
                    triangle(centre, a, b, reverse)

            previous = previous_bore = None
            for x, cut, z, bore in stations:
                edge = math.acos(cut / radius)
                if fork:
                    skin = arc(x, math.asin(z / radius), edge, count)
                else:
                    skin = arc(x, edge, math.pi / 2, count)
                lip = (bore[0], cut, bore[1]) if bore else (x, cut, 0)
                flat = [lip, skin[-1] if fork else skin[0]]
                if previous is None:
                    if fork:
                        fan(lip, skin, True)
                    else:
                        fan((x, 0, 0), [lip, *skin], True)
                else:
                    strip(previous, skin)
                    strip(previous_flat, flat, fork)
                if bore:
                    wall = [lip]
                    if recess:
                        wall.extend([(bore[0], floor, bore[1]), (x, floor, z)])
                    wall.append(skin[0] if fork else (x, 0, z))
                    if previous_bore is not None:
                        strip(previous_bore, wall, not fork)
                    previous_bore = wall
                previous, previous_flat = skin, flat

            if not fork:
                collar = arc(shoulder + bend, 0, split, quarter - count)
                fan((shoulder + bend, seat, 0), collar, True)
                skin = collar[:-1] + skin
            back = arc(shank, 0, math.pi / 2, quarter)
            strip(skin, back)
            fan((shank, 0, 0), back)
    return MeshData(tuple(vertices), tuple(faces))
