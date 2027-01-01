"""Full-radius tongue and crown-limited fork for Tyler's three-inch chords.

Each quarter is swept along u, measured outwards from the joint pin. The
exposed edges of the two transverse cylinders are shared with the curved
chord skin. All dimensions are in metres.
"""

import math
from itertools import pairwise

from ..model import Series
from .fork import bridge
from .mesh import MeshData


def _height(radius, distance):
    """Half chord of a circle, including the tangent and points beyond it."""
    return math.sqrt(radius**2 - distance**2) if abs(distance) < radius - 1e-12 else 0.


class _End:
    def __init__(self, direction, quarter):
        self.direction = direction
        self.step = math.pi / (2 * quarter)
        self.quarter = quarter
        self.vertices = {}
        self.faces = []

    def point(self, u, y, z):
        key = (round(self.direction * u, 13), round(self.sy * y, 13), round(self.sz * z, 13))
        return self.vertices.setdefault(key, len(self.vertices))

    def triangle(self, a, b, c):
        # A strip may run to a point at a tangency.
        if a != b and b != c and c != a:
            flip = self.direction * self.sy * self.sz < 0
            self.faces.append((a, c, b) if flip else (a, b, c))

    def strip(self, first, second):
        """Join sections in order of increasing angle about the chord axis."""
        for (a, b), (c, d) in zip(pairwise(first), pairwise(second), strict=True):
            self.triangle(a, b, d)
            self.triangle(a, d, c)

    def arc(self, u, radius, start, stop, count):
        return [self.point(u, radius * math.cos(a), radius * math.sin(a))
                for a in (start + (stop - start) * i / count for i in range(count + 1))]

    def ring(self, shank, radius):
        return self.arc(-shank, radius, 0., math.pi / 2, self.quarter)

    def mesh(self):
        return MeshData(tuple(self.vertices), tuple(self.faces))


def _bore(pin, step, quarter):
    return [-pin * math.cos(i * step) for i in range(2 * quarter + 1)]


def _tongue(radius, pin, shank, half, root, bend, reach, quarter):
    """The two equal-radius cylinders intersect along y = u on each side."""
    end = _End(-1, quarter)
    step = end.step
    seat = half + bend
    split = math.acos(seat / radius)
    count = min(quarter - 1, max(1, round(split / step)))
    stations = [(-root - bend * math.sin(i * step), seat - bend * math.cos(i * step))
                for i in range(quarter, -1, -1)]
    cuts = _bore(pin, step, quarter)
    cuts.append(half)
    cuts.extend(reach * math.sin(i * step) for i in range(1, quarter + 1))
    stations.extend((u, half) for u in sorted(set(cuts)))

    for end.sy in (1, -1):
        for end.sz in (1, -1):
            # The shoulder is a flat annular segment around the fillet.
            side = end.arc(-root - bend, radius, 0., split, count)
            pivot = end.point(-root - bend, seat, 0.)
            for a, b in pairwise(side):
                end.triangle(pivot, a, b)

            previous = None
            for u, cut in stations:
                height = _height(pin, u)
                crown = _height(reach, max(u, 0.))
                if u >= cut:
                    skin = [end.point(u, cut, crown)] * (quarter - count + 1)
                else:
                    skin = end.arc(u, radius, math.acos(cut / radius),
                                   math.acos(max(u, 0.) / radius), quarter - count)
                bore = end.point(u, 0., height) if abs(u) <= pin else None
                section = [bore, end.point(u, cut, height),
                           *skin, end.point(u, 0., crown)]
                if previous is None:
                    end.strip(end.ring(shank, radius), side[:-1] + skin)
                else:
                    # Across the bore there is a tunnel instead of a mirror seam.
                    start = 0 if height or last_height else 1
                    end.strip(previous[start:], section[start:])
                last_height, previous = height, section
    return end.mesh()


def _fork(radius, pin, shank, half, root, bend, reach, nose, offset, spot, floors, quarter):
    end = _End(1, quarter)
    step = end.step
    turn = reach - nose
    for end.sy, floor in zip((1, -1), floors, strict=True):
        # The spotface breaks out of the circular skin before reaching
        # its full radius. The arcs meet two straight edges on the floor.
        clip = _height(radius, floor)
        limit = _height(spot, clip)
        cuts = _bore(pin, step, quarter)
        cuts.extend((-limit, limit, half - offset))
        cuts.extend(u for u in _bore(spot, step, quarter) if abs(u) > pin)
        # Follow the round nose in plan and the crown in side elevation.
        cuts.extend(radius * math.sin(i * step) - offset for i in range(quarter + 1)
                    if turn < radius * math.sin(i * step) - offset < reach)
        cuts.extend(turn + nose * math.sin(i * step) for i in range(quarter + 1))
        stations = [(-root - bend * math.sin(i * step), bend * math.cos(i * step))
                    for i in range(quarter, -1, -1)]
        stations.extend((u, half if u <= turn else half + nose - _height(nose, u - turn))
                        for u in sorted(set(cuts)))

        for end.sz in (1, -1):
            previous = None
            for u, cut in stations:
                height = _height(pin, u)
                recess = min(clip, _height(spot, u))
                # From the outer lip, follow the stock until the transverse
                # crown takes over. Then traverse its flat generator to the slot.
                corner = max(cut, u + offset)
                skin = end.arc(u, radius, math.asin(recess / radius),
                               math.acos(corner / radius), quarter)
                slot = end.point(u, cut, height)
                top = end.point(u, cut, _height(radius, corner))
                shelf = ([end.point(u, floor, height), end.point(u, floor, recess)]
                         if abs(u) <= spot else [None, None])
                section = [slot, *shelf, *skin, top, slot]
                if previous is None:
                    end.strip(end.ring(shank, radius), skin)
                else:
                    # Omit internal faces on the symmetry plane. The recess
                    # and pin open at different distances from the pin centre.
                    start = 0 if height or last_height else 1 if recess or last_recess else 3
                    end.strip(previous[start:], section[start:])
                last_height, last_recess, previous = height, recess, section

            # A narrow flat remains beyond the round on each cheek.
            for a, b in pairwise([*skin, top]):
                end.triangle(slot, a, b)
    return end.mesh()


def round_chord(series: Series, length: float, simple: bool) -> MeshData:
    """One closed chord with the tongue at zero and the fork at length."""
    radius = series.chord_od.value / 2000
    pin = series.fork_pin.value / 2000
    shank = series.fork_shank.value / 1000
    quarter = 4 if simple else 16
    tab = _tongue(radius, pin, shank, series.tongue_thickness.value / 2000,
                  series.tongue_root.value / 1000, series.tongue_root_radius.value / 1000,
                  series.tongue_nose_radius.value / 1000, quarter)
    fork = _fork(radius, pin, shank, series.fork_slot.value / 2000,
                 series.fork_root.value / 1000, series.fork_root_radius.value / 1000,
                 series.fork_reach.value / 1000, series.fork_nose_radius.value / 1000,
                 series.fork_crown_offset.value / 1000, series.fork_spotface.value / 2000,
                 (series.fork_outer_floor.value / 1000, series.fork_inner_floor.value / 1000), quarter)
    return bridge(tab, fork, shank, length)
