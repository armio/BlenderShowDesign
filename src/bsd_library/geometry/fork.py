"""Round clevis ends in metres. The pin passes through the origin along Y.

With cap=False the back is a regular 64-sided open ring (16 sides with
simple=True). Its first quadrant starts on +Y and ends on +Z.
"""

import math
from itertools import pairwise

from .mesh import MeshData, merge


def fork(radius: float, pin_radius: float, reach: float, nose_radius: float,
         root: float, root_radius: float, slot: float, spot_radius: float,
         fillet: float, outside_floor: float, inside_floor: float, *, shank: float,
         simple: bool = False, cap: bool = True) -> MeshData:
    """A slotted end pointing along −X. The chord meets its back at X = shank.

    The spotface floors are positive distances from the chord axis. The
    outside cheek is on +Y, the inside on −Y. Slot is the full clear width.
    Root locates the start of the cut radius, measured back from the pin.
    """
    return _end(radius, pin_radius, reach, nose_radius, root, root_radius, slot / 2, shank, simple, cap,
                spot_radius, fillet, (outside_floor, inside_floor))


def tongue(radius: float, pin_radius: float, reach: float, nose_radius: float,
           root: float, root_radius: float, thickness: float, *, shank: float,
           simple: bool = False, cap: bool = True, round_tip: bool = False) -> MeshData:
    """A tab pointing along +X, with a plain through bore. The back is at X = −shank."""
    return _end(radius, pin_radius, reach, nose_radius, root, root_radius, thickness / 2, shank, simple, cap, round_tip=round_tip)


def bridge(a: MeshData, b: MeshData, shank: float, length: float, *,
           bores: tuple[float, ...] = (), diameter: float = 0., sleeve_bore: float = 0.) -> MeshData:
    """Join the open ends along their regular rings and put the second pin at X = length."""
    def rim(mesh, x, offset):
        # A rotated end can put -0.0 opposite +0.0 on the negative Y
        # axis. Sort both at +pi so the barrel has no one-facet twist.
        return [i for _, i in sorted((math.atan2(z or 0., y), i + offset)
                                     for i, (u, y, z) in enumerate(mesh.vertices) if u == round(x, 13))]

    near = rim(a, shank, 0)
    far = rim(b, -shank, len(a.vertices))
    ends = merge((a, MeshData(tuple((x + length, y, z) for x, y, z in b.vertices), b.faces)))
    vertices, faces = list(ends.vertices), list(ends.faces)

    def ring(x):
        start = len(vertices)
        vertices.extend((x, *vertices[i][1:]) for i in near)
        return range(start, start + len(near))

    def span(left, right):
        rings = list(zip(left, right, strict=True))
        faces.extend((i, j, k, h) for (i, h), (j, k) in pairwise([*rings, rings[0]]))

    # Keep the fans around a hole local, even on a long chord.
    left = near
    # Match the precision of the shank rings at an exact tangency.
    r = round(diameter / 2, 13)
    for i, x in enumerate(bores):
        lo = shank if i == 0 else (bores[i - 1] + x) / 2
        hi = length - shank if i + 1 == len(bores) else (bores[i + 1] + x) / 2
        extent = min(x - lo, hi - x)
        if not 0 < r < min(extent, max(vertices[j][2] for j in near)):
            raise ValueError("Transverse holes must clear the shanks, each other and the top of the chord")
        half = min(2 * r, (r + extent) / 2)
        start, stop = ring(x - half), ring(x + half)
        span(left, start)
        _drill(vertices, faces, start, stop, x, r, sleeve_bore / 2)
        left = stop
    span(left, far)
    return MeshData(tuple(vertices), tuple(faces))


def _drill(vertices, faces, start, stop, centre, radius, inside):
    """Join two barrel rings around a Y bore, keeping every original facet planar."""
    rim = {}

    def point(x, y, z):
        key = round(x, 13), round(y, 13), round(z, 13)
        if key not in rim:
            rim[key] = len(vertices)
            vertices.append(key)
        return rim[key]

    # Place the flat end of a hollow retaining pin just inside every
    # facet of the barrel. The annulus and its bore share the lip vertices.
    if inside:
        flat = max(vertices[i][1] for i in start) * math.cos(math.pi / len(start))
        depth = math.sqrt(flat * flat - radius * radius)

    def passage(index):
        x, y, z = vertices[index]
        if not inside:
            return [index, point(x, -y, z)]
        dx, dz = (x - centre) * inside / radius, z * inside / radius
        return [index, point(x, depth, z), point(centre + dx, depth, dz),
                point(centre + dx, -depth, dz), point(x, -depth, z), point(x, -y, z)]

    rings = list(zip(start, stop, strict=True))
    for (a, d), (b, c) in pairwise([*rings, rings[0]]):
        # Work from the equator towards either pole. Reverse the winding
        # wherever this reverses the order of the original ring.
        reverse = abs(vertices[a][2]) > abs(vertices[b][2])
        if reverse:
            a, b, c, d = b, a, d, c

        def face(*indices):
            faces.append(indices[::-1] if reverse else indices)

        _, y0, z0 = vertices[a]
        _, y1, z1 = vertices[b]
        low, high = abs(z0), abs(z1)
        if low > radius:
            face(a, b, c, d)
            continue
        if low == radius:
            # A tangency on the shared edge splits this facet too.
            tip = point(centre, y0, z0)
            face(a, b, tip)
            face(b, c, tip)
            face(c, d, tip)
            continue

        # Split the circular lip at the facet boundaries and interpolate
        # Y on the flat, so the outer surface still fits the saddles.
        alpha = math.asin(low / radius)
        beta = math.asin(min(1., high / radius))
        count = math.ceil((beta - alpha) * len(start) / math.tau)
        for side, pivot, corner in ((-1, b, a), (1, c, d)):
            previous = corner
            for i in range(count + 1):
                angle = alpha + (beta - alpha) * i / count
                x = centre if angle == math.pi / 2 else centre + side * radius * math.cos(angle)
                z = math.copysign(radius * math.sin(angle), z1)
                y = y0 + (y1 - y0) * (z - z0) / (z1 - z0)
                current = point(x, y, z)
                u, v = (previous, current) if side > 0 else (current, previous)
                face(pivot, u, v)
                if i and y > 0:
                    # Join opposing lips once, from the positive Y side.
                    for (a0, b0), (a1, b1) in pairwise(zip(passage(u), passage(v), strict=True)):
                        face(b0, a0, a1, b1)
                previous = current
        if high > radius:
            face(b, c, current)


def _angles(spot, fillet, floor, radius, turn, quarter, step):
    """Split the recess at the start of the nose and every skin intersection."""
    angles = [i * step for i in range(2 * quarter + 1)]
    if turn < spot:
        angles.append(math.acos(turn / spot))
    # At a deep spotface the cylinder can cut off part of the wall,
    # the round, and even the flat. Include both ends of each such cut.
    for i in range(quarter + 1):
        p = spot - fillet + fillet * math.sin(i * step)
        y = floor + fillet * (1 - math.cos(i * step))
        z = math.sqrt(radius**2 - y**2)
        if z < p:
            a = math.asin(z / p)
            angles.extend((a, math.pi - a))
    return sorted(set(angles))


def _recess(angle, pin, spot, fillet, floor, skin, quarter, step):
    """A radial section from the bore to the outside of one cheek."""
    du, dz = math.cos(angle), math.sin(angle)

    def point(p, y):
        return p * du, y, p * dz

    def round_edge(a):
        return point(spot - fillet + fillet * math.sin(a), floor + fillet * (1 - math.cos(a)))

    def excess(vertex):
        u, y, z = vertex
        return math.hypot(y, z) - skin(u)

    # Solve for the last point on the flat or the quarter-round when
    # the recess breaks out at the cylindrical edge of the cheek.
    def intersection(curve, lo, hi):
        for _ in range(48):
            mid = (lo + hi) / 2
            if excess(curve(mid)) > 0:
                hi = mid
            else:
                lo = mid
        return curve(lo)

    row = [point(pin, floor)]
    for i in range(quarter + 1):
        v = round_edge(i * step)
        if excess(v) > 1e-13:
            if i == 0:
                end = intersection(lambda p: point(p, floor), pin, spot - fillet)
            else:
                end = intersection(round_edge, (i - 1) * step, i * step)
            return row + [end] * (quarter + 2 - i)
        row.append(v)
    u, _, z = row[-1]
    row.append((u, math.sqrt(skin(u)**2 - z**2), z))
    return row


def _end(radius, pin, reach, nose, root, bend, half, shank, simple, cap, spot=None, fillet=None, floors=None, round_tip=False):
    # Work in (u,y,z) with u pointing out of the chord towards the nose.
    # Mirror the upper half of each cheek about Z = 0. The two cheeks can
    # have different recess depths even when the fork slot is symmetric.
    clevis = floors is not None
    quarter = 4 if simple else 16
    step = math.pi / (2 * quarter)
    direction = -1 if clevis else 1
    turn = reach - nose
    base = root + bend
    seat = half + direction * bend
    window = spot if clevis else min(turn, root)
    fits = pin < window if round_tip else reach < root
    if not (0 < pin < turn < reach and fits
            and root < base < shank and 0 < seat < radius
            and 0 < half < radius - nose):
        raise ValueError("The end cuts must fit between the shank and the nose")

    def skin(u):
        return radius - nose + math.sqrt(max(0, nose**2 - max(0, u - turn)**2))

    if clevis and not (0 < fillet < spot - pin and spot < reach and math.hypot(spot, half) < radius
                       and half < min(floors) and max(floors) + fillet < skin(spot)
                       and math.hypot(pin, max(floors)) < radius):
        raise ValueError("The spotfaces must clear the slot, bore and nose")

    vertices, faces = {}, []
    for sy, floor in zip((1, -1), floors or (None, None)):
        angles = (_angles(spot, fillet, floor, radius, turn, quarter, step) if clevis
                  else [i * step for i in range(2 * quarter + 1)])
        recess = [_recess(a, pin, spot, fillet, floor, skin, quarter, step) for a in angles] if clevis else []
        # In cross section the chord circle splits at the edge of the cut.
        # Its two arcs together give 16 intervals in each quadrant.
        split = max(1, min(quarter - 1, round(math.acos(seat / radius) / step)))
        for sz in (1, -1):
            def index(point):
                u, y, z = point
                # Weld common endpoints evaluated by different trigonometric paths.
                key = (round(direction * u, 13), round(sy * y, 13), round(sz * z, 13))
                return vertices.setdefault(key, len(vertices))

            def triangle(a, b, c, reverse=False):
                i, j, k = index(a), index(b), index(c)
                if i != j and j != k and k != i:
                    flip = (direction * sy * sz < 0) != reverse
                    faces.append((i, k, j) if flip else (i, j, k))

            def strip(left, right, reverse=False):
                for (a, b), (c, d) in zip(pairwise(left), pairwise(right), strict=True):
                    triangle(a, b, d, reverse)
                    triangle(a, d, c, reverse)

            def arc(u, start, stop, n):
                r = skin(u)
                return [(u, r * math.cos(a), r * math.sin(a))
                        for a in (start + (stop - start) * i / n for i in range(n + 1))]

            def fan(pivot, points, reverse=False):
                for a, b in pairwise(points):
                    triangle(pivot, a, b, reverse)

            # Close the shaft and bridge the regular chord ring to the two
            # arcs at the back of the recess. The cut ends in a flat web.
            seam = arc(-shank, 0, math.pi / 2, quarter)
            if cap:
                fan((-shank, 0, 0), seam, True)
            boundary = math.acos(seat / radius)
            side = arc(-base, 0, boundary, split)
            middle = arc(-base, boundary, math.pi / 2, quarter - split)
            strip(seam, side + middle[1:])
            shoulder = (-base, seat, 0)
            if clevis:
                fan((-base, 0, 0), [shoulder, *middle])
            else:
                fan(shoulder, side)

            # Stations at the root follow the tangential quarter-circles.
            # Across the pin, use the actual rim of the clipped spotface.
            stations = [(-root - bend * math.sin(i * step), seat - direction * bend * math.cos(i * step), 0)
                        for i in range(quarter, -1, -1)]
            if clevis:
                stations.extend((row[-1][0], half, row[-1][2]) for row in reversed(recess))
            else:
                if root > window:
                    stations.append((-window, half, 0))
                stations.append((window, half, 0))
            for i in range(quarter + 1):
                u = turn + nose * math.sin(i * step)
                if u > window + 1e-12:
                    # A round-ended tab is also relieved across its thickness.
                    # Its two flats meet on the centre plane at the very tip.
                    width = half
                    if round_tip and u > reach - half:
                        width = math.sqrt(max(0., half**2 - (u - reach + half)**2)) if i < quarter else 0.
                    stations.append((u, width, 0))

            previous = None
            flat = []
            for u, cut, z in stations:
                edge = math.acos(cut / skin(u))
                if clevis:
                    ring = arc(u, math.asin(z / skin(u)), edge, split)
                else:
                    ring = arc(u, edge, math.pi / 2, quarter - split)
                wall = [(u, cut, 0), ring[-1] if clevis else ring[0]]
                if previous is not None:
                    strip(previous, ring)
                    if u <= -window + 1e-12 or u > window + 1e-12:
                        strip(previous_wall, wall, clevis)
                if -window - 1e-12 <= u <= window + 1e-12:
                    flat.append(wall[1])
                previous, previous_wall = ring, wall

            # The tip is a reduced flat disc, split by the slot or tab.
            if clevis:
                fan((reach, half, 0), ring)
            elif not round_tip:
                # The rounded tab closes where its two sides meet.
                fan((reach, 0, 0), [(reach, half, 0), *ring])

            # Triangulate the flat around the pin. Advance the next edge
            # whose angular midpoint comes first to avoid narrow fans.
            bore = [(pin * math.cos(a), half, pin * math.sin(a)) for a in angles]
            border = [(window, half, 0), *reversed(flat), (-window, half, 0)]
            edge_angles = [math.atan2(z, u) for u, _, z in border]
            i = j = 0
            while i + 1 < len(bore) or j + 1 < len(border):
                if j + 1 == len(border) or (i + 1 < len(bore) and
                        angles[i] + angles[i + 1] < edge_angles[j] + edge_angles[j + 1]):
                    triangle(bore[i], bore[i + 1], border[j], clevis)
                    i += 1
                else:
                    triangle(bore[i], border[j + 1], border[j], clevis)
                    j += 1
            if clevis:
                strip(bore, [row[0] for row in recess])
                for a, b in pairwise(zip(*recess)):
                    strip(a, b)
            else:
                strip([(u, 0, z) for u, _, z in bore], bore)
    return MeshData(tuple(vertices), tuple(faces))
