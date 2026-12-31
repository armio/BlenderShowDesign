"""Welded end frames with a coplanar X or triangular corner gussets."""

import math
from itertools import pairwise

from .mesh import MeshData
from .receiver import CHORD_SIDES


def _profile(sides):
    """Match the chord facets exactly along the saddle."""
    step = math.tau / sides
    corners = tuple((math.cos(i * step), math.sin(i * step)) for i in range(sides))
    normals = tuple((math.cos((i + .5) * step), math.sin((i + .5) * step)) for i in range(sides))
    return math.cos(step / 2), corners, normals


_FORK = _profile(64)
_RECEIVER = _profile(CHORD_SIDES)
_STEP = math.tau / 64
_, _CORNERS, _NORMALS = _FORK
_QUADRANTS = ((1, 1), (-1, 1), (-1, -1), (1, -1))


def _strips(y, z, chord, radius, direction, side, neighbour, profile, cutback):
    """Follow one side of a tube from its chord to a symmetry plane.

    In the positive quadrant a generator runs inwards from the chord
    along (-u, -v). Its transverse offset d is measured towards the next
    tube. At fixed depth in x all the tubes have the same half-width d.
    """
    u, v = direction
    a, b = side * v, -side * u
    scale_to_flat, corners, normals = profile
    flat = chord * scale_to_flat
    meet = math.inf
    if neighbour:
        # Two equal cylinders meet on their angle bisector. Find where
        # this line leaves the chord so the cut changes on a mesh edge.
        du, dv = neighbour
        scale = abs(u * dv - v * du)
        by, bz = (u + du) / scale, (v + dv) / scale
        meet = max(cutback, flat / max(by * m + bz * n for m, n in normals))

    # Stop at every chord vertex crossed by this saddle. Between stops
    # the cut follows a single facet of the chord, including at the X.
    steps = {0.0, radius}
    if meet < radius:
        steps.add(meet)
    if cutback:
        # At this depth the saddle reaches the plane of the trimmed
        # end. Preserve the flat between that crease and the mitre.
        change = min((flat - cutback * (u * m + v * n)) / -(a * m + b * n)
                     for m, n in normals if a * m + b * n < 0 and u * m + v * n > 0)
        if change < min(meet, radius) - 1e-12:
            steps.add(change)
    for m, n in corners:
        d = chord * (a * m + b * n)
        if m * u + n * v < 0 and 1e-12 < d < min(meet, radius) - 1e-12:
            if all(abs(d - stop) > 1e-12 for stop in steps):
                steps.add(d)
    for i in range(1, 16):
        d = radius * math.sin(i * _STEP)
        if all(abs(d - stop) > 1e-7 for stop in steps):
            steps.add(d)

    for d in sorted(steps):
        if d >= meet:
            start = y - d * by, z - d * bz
        else:
            # The first facet hit on the way towards the chord limits
            # the length of the tube along this generator.
            cut = min((flat + d * (a * m + b * n)) / (u * m + v * n)
                      for m, n in normals if u * m + v * n > 0)
            cut = max(cutback, cut)
            start = y - cut * u + d * a, z - cut * v + d * b
        if not v:
            stop = 0.0, z + d * b
        elif not u:
            stop = y + d * a, 0.0
        elif side > 0:
            stop = d / v, 0.0
        else:
            stop = 0.0, d / u
        yield math.sqrt(max(0, radius**2 - d**2)), start, stop, d < meet


def frame(x: float, y: float, z: float, chord_radius: float, frame_radius: float) -> MeshData:
    """One closed square and X at x, with notches on chords at (±y, ±z)."""
    length = math.hypot(y, z)
    diagonal = y / length, z / length
    horizontal, vertical = (1, 0), (0, 1)
    parts = ((horizontal, -1, None), (horizontal, 1, diagonal),
             (diagonal, -1, horizontal), (diagonal, 1, vertical),
             (vertical, -1, diagonal), (vertical, 1, None))
    return _rails(x, y, z, chord_radius, frame_radius, parts, _FORK)


def crossed_end(x: float, half: float, chord_radius: float, frame_radius: float) -> MeshData:
    """A welded X with both outer edges of each diagonal seated on the chord."""
    diagonal = (math.sqrt(.5), math.sqrt(.5))
    parts = ((diagonal, -1, None), (diagonal, 1, None))
    return _rails(x, half, half, chord_radius, frame_radius, parts, _FORK)


_HORIZONTAL, _VERTICAL = (1, 0), (0, 1)
_FRAME_RAILS = ((_HORIZONTAL, -1, None), (_HORIZONTAL, 1, _VERTICAL),
                (_VERTICAL, -1, _HORIZONTAL), (_VERTICAL, 1, None))


def receiver_frame(x, y, z, chord_radius, frame_radius, cutback=0.):
    """Join the four rails on the chord facets, with an optional flat at each seat."""
    return _rails(x, y, z, chord_radius, frame_radius, _FRAME_RAILS, _RECEIVER, cutback=cutback)


def gusseted_frame(x, y, z, chord_radius, frame_radius, leg, thickness, cutback=0.):
    """Seat the corner plates on the inner tangents of the rails."""
    yield receiver_frame(x, y, z, chord_radius, frame_radius, cutback)
    a, b = y - frame_radius, z - frame_radius
    triangle = ((a, b), (a - leg, b), (a, b - leg))
    faces = ((2, 1, 0), (3, 4, 5), (0, 1, 4, 3), (1, 2, 5, 4), (2, 0, 3, 5))
    for sy, sz in _QUADRANTS:
        vertices = tuple((u, sy * v, sz * w) for u in (x - thickness / 2, x + thickness / 2) for v, w in triangle)
        yield MeshData(vertices, faces if sy == sz else tuple(f[::-1] for f in faces))


def corner_frame(x, half, radius, cutback, sides, *, rise=None):
    """The welded frame and its profile under the two ends of a plate return."""
    rise = half if rise is None else rise
    profile = _profile(sides)
    mesh = _rails(x, half, rise, radius, radius, _FRAME_RAILS, profile, cutback=cutback)
    strips = _strips(half, rise, radius, radius, _HORIZONTAL, 1, _VERTICAL, profile, cutback)
    seat = [(radius - dx, rise - stop[1]) for dx, _, stop, _ in strips]
    return mesh, seat


def cross_tube(x, y, z, chord_radius, radius, *, chord_sides=CHORD_SIDES):
    """A single rail at height z, saddled on both chords without adjacent posts."""
    parts = (((1, 0), -1, None), ((1, 0), 1, None))
    profile = _RECEIVER if chord_sides == CHORD_SIDES else _profile(chord_sides)
    return _rails(x, y, z, chord_radius, radius, parts, profile, ((1, 1), (-1, 1)))


def _rails(x, y, z, chord_radius, frame_radius, parts, profile, quadrants=_QUADRANTS, cutback=0., extra=()):
    vertices, faces = {}, []
    groups = ((parts, quadrants), *extra)
    for (direction, side, neighbour), corners in ((part, q) for rails, q in groups for part in rails):
        strips = list(_strips(y, z, chord_radius, frame_radius, direction, side, neighbour, profile, cutback))
        for sy, sz in corners:
            def index(dx, point):
                vertex = (x + dx, sy * point[0], sz * point[1])
                if extra and vertex[2] == 0.:
                    # The top mitre and the plain lower saddle can reach
                    # the same point via sin and cos of complementary angles.
                    vertex = tuple(round(c, 13) for c in vertex)
                return vertices.setdefault(vertex, len(vertices))

            def face(*ids):
                # The last saddle strip narrows to a triangle at dx = 0.
                loop = tuple(dict.fromkeys(ids))
                faces.append(loop if side * sy * sz > 0 else loop[::-1])

            for (w, p, q, saddle), (r, a, b, _) in pairwise(strips):
                face(index(w, p), index(w, q), index(r, b), index(r, a))
                face(index(-w, p), index(-r, a), index(-r, b), index(-w, q))
                if saddle:
                    face(index(w, p), index(r, a), index(-r, a), index(-w, p))
    return MeshData(tuple(vertices), tuple(faces))


def _drill_top(mesh, x, rise, hole, pitch):
    """Split the top rail's longitudinal faces along two vertical drills."""
    radius = hole / 2
    eps = radius * 1e-9
    # Keep every X where a bore crosses a facet. Top and underside can
    # have different facets, so use the same union of stops for both.
    points = mesh.vertices
    # Complementary angles can place two matching stops a few ulps apart.
    stops = []
    for u in sorted(u for u, y, _ in points if y == 0 and abs(u - x) < radius - eps):
        if not stops or u - stops[-1] > eps:
            stops.append(u)
    angles = [0., *(math.acos((x - u) / radius) for u in stops), math.pi]
    samples = []
    for a, (lo, hi) in zip([x - radius, *stops], pairwise(angles), strict=True):
        steps = math.ceil((hi - lo) / (math.pi / 16))
        for i in range(steps):
            t = lo + (hi - lo) * i / steps
            samples.append((a if i == 0 else x - radius * math.cos(t), radius * math.sin(t)))
    samples.append((x + radius, 0.))

    vertices = {p: i for i, p in enumerate(points)}
    faces, rims = [], {}
    for loop in mesh.faces:
        # Only the longitudinal rail faces run from Y=0 to the saddle.
        near = [i for i in loop if points[i][1] == 0.]
        if len(near) != 2:
            faces.append(loop)
            continue
        b, c = sorted(near, key=lambda i: abs(points[i][0] - x), reverse=True)
        w, _, z = points[b]
        r, _, end = points[c]
        if abs(r - x) > radius + eps:
            faces.append(loop)
            continue
        a, d = sorted((i for i in loop if i not in near), key=lambda i: abs(points[i][0] - x), reverse=True)
        forward = loop[(loop.index(a) + 1) % 4] == b

        def triangle(i, j, k):
            faces.append((i, j, k) if forward else (k, j, i))

        # Walk from the outside of the bore to the X symmetry plane.
        # Each arc can be fanned to its own far corner without touching
        # either the mitre or the neighbouring undrilled facets.
        side = math.copysign(1, points[a][1])
        arcs = ([], [])
        for u, dy in (reversed(samples) if w > x else samples):
            if not min(w, r) - eps <= u <= max(w, r) + eps:
                continue
            if abs(w - u) < eps:
                level = z
            elif abs(r - u) < eps:
                level = end
            else:
                level = z + (end - z) * (u - w) / (r - w)
            for arc, shift in zip(arcs, (-dy, dy)):
                y = side * (pitch / 2 + shift)
                idx = vertices.setdefault((u, y, level), len(vertices))
                rims[u, y, level > rise] = idx
                arc.append(idx)
        low, high = arcs
        if abs(w - x) > radius + eps:
            triangle(a, b, low[0])
        triangle(b, c, low[-1])
        triangle(a, high[-1], d)
        for first, second in pairwise(low):
            triangle(b, second, first)
        for first, second in pairwise(high):
            triangle(a, first, second)

    # Connect matching points on the two rail surfaces around each opening.
    for centre in (-pitch / 2, pitch / 2):
        ring = [(u, centre - dy) for u, dy in samples]
        ring.extend((u, centre + dy) for u, dy in reversed(samples[1:-1]))
        for p, q in pairwise([*ring, ring[0]]):
            faces.append((rims[*p, True], rims[*q, True], rims[*q, False], rims[*p, False]))
    return MeshData(tuple(vertices), tuple(faces))


def open_frame(x, half, rise, radius, sides, *, hole=0., pitch=0.):
    """Two posts and the top rail. The lower saddles sit on the chords alone."""
    top = ((1, 1), (-1, 1))
    bottom = ((1, -1), (-1, -1))
    posts = ((_VERTICAL, -1, None), (_VERTICAL, 1, None))
    if (hole or pitch) and not (0 < hole < min(2 * radius, pitch) and pitch + hole < 2 * (half - radius)):
        raise ValueError("Top rail holes must clear each other and the saddles")
    mesh = _rails(x, half, rise, radius, radius, _FRAME_RAILS, _profile(sides), top,
                  extra=((posts, bottom),))
    return _drill_top(mesh, x, rise, hole, pitch) if hole else mesh


def slender_post(x, y, rise, radius, stock, sides):
    """Seat both rims of a narrow post against the chord and the transverse tie.

    In local coordinates v points inward along the tie. The chord limits
    the rim on the outside and where v < |u|. Elsewhere the tie does.
    Split the caps on these bisectors and at every change of stock facet.
    """
    step = math.tau / sides
    diagonal = radius / math.sqrt(2)
    stops = {0., diagonal, radius}
    for i in range(1, sides // 4):
        for size in (radius, stock):
            t = size * math.sin(i * step)
            if t < radius and all(abs(t - a) > 1e-10 for a in stops):
                stops.add(t)
    vertices, faces, rim = {}, [], set()
    sign = 1 if y < 0 else -1

    def vertex(u, v, height):
        p = (x + sign * u, y + sign * v, height)
        return vertices.setdefault(p, len(vertices))

    def strips(direction, section):
        # One half of each planar cap patch. Successive strips share
        # an edge except at the two tips, where it collapses to a point.
        previous = None
        for t in sorted(stops):
            if section != "outside" and t > diagonal:
                break
            extent = math.sqrt(max(0., radius ** 2 - t ** 2)) if t != diagonal else t
            a = (math.floor(math.asin(t / stock) / step) + .5) * step
            height = rise - (stock * math.cos(step / 2) - t * math.sin(a)) / math.cos(a)
            if section == "outside":
                start, end = (0., -t), (direction * extent, -t)
            elif section == "chord":
                start, end = (direction * t, t), (direction * extent, t)
            else:
                start, end = (direction * t, t), (direction * t, extent)
            # Always traverse a strip in the same sense about +Z.
            rim.add((*end, height))
            row = [(vertex(*start, z), vertex(*end, z)) for z in (-height, height)]
            if previous:
                for top, ((u, v), (w, h)) in enumerate(zip(previous, row)):
                    face = tuple(dict.fromkeys((u, v, h, w)))
                    forward = (direction > 0) == (section == "chord")
                    faces.append(face if forward == bool(top) else face[::-1])
            previous = row

    for direction in (-1, 1):
        for section in ("outside", "chord", "tie"):
            strips(direction, section)
    loop = sorted(rim, key=lambda p: math.atan2(p[1], p[0]))
    for (u, v, a), (w, t, b) in pairwise([*loop, loop[0]]):
        faces.append((vertex(u, v, -a), vertex(w, t, -b), vertex(w, t, b), vertex(u, v, a)))
    return MeshData(tuple(vertices), tuple(faces))
