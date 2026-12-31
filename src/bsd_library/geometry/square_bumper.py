"""Tapered GTS side pad with necks at the chords and four stepped fastener holes."""

import math
from itertools import pairwise

from .mesh import MeshData


def bumper(width, height, depth, bevel, neck, neck_height, outer_z, inner_z, drill, counter, simple):
    """Centre X and Z on the post. Y runs outwards from the base. All sizes in metres."""
    w, h, n = width / 2, height / 2, neck / 2
    a, b = outer_z - neck_height / 2, outer_z + neck_height / 2
    shoulder = depth - bevel / math.sqrt(3)
    if not (0 < shoulder < depth and 0 < drill < counter < min(neck, neck_height)
            and n < w - bevel and counter / 2 < inner_z < a - counter / 2
            and b < h - bevel):
        raise ValueError("Bumper holes, necks and bevels must clear one another")
    vertices, faces = {}, []

    def face(*points, flip=False):
        ids = tuple(vertices.setdefault(p, len(vertices)) for p in points)
        faces.append(ids[::-1] if flip else ids)

    def outline(x, z):
        if simple:
            return ((x, -z), (x, z), (-x, z), (-x, -z))
        # Split both ends at the neck width to match the end faces.
        right = ((x, a), (n, a), (n, b), (x, b), (x, z), (n, z))
        top = ((x, 0.),) + right + tuple((-u, v) for u, v in reversed(right))
        return top + tuple((-u, -v) for u, v in top)

    # A short straight base before the four outside edges taper. Only the
    # outer dimensions change here. The two necks keep parallel walls.
    base = outline(w, h)
    front = outline(w - bevel, h - bevel)
    for low, bottom, high, top in ((0., base, shoulder, base), (shoulder, base, depth, front)):
        for (p, q), (r, s) in pairwise(zip((*bottom, bottom[0]), (*top, top[0]))):
            face((p[0], low, p[1]), (q[0], high, q[1]), (s[0], high, s[1]), (r[0], low, r[1]))
    if simple:
        face(*((x, 0., z) for x, z in base))
        face(*((x, depth, z) for x, z in front), flip=True)
        return MeshData(tuple(vertices), tuple(faces))

    # Four cells fill the middle strip. Fan each quadrant of a drill rim
    # to the corresponding corner so the adjoining edges stay unsplit.
    for lo, centre, hi in ((-b, -outer_z, -a), (-a, -inner_z, 0.), (0., inner_z, a), (a, outer_z, b)):
        def ring(y, diameter):
            return [(diameter / 2 * math.cos(i * math.pi / 12), y,
                     centre + diameter / 2 * math.sin(i * math.pi / 12)) for i in range(24)]

        # The drawing gives the concentric outlines only. Estimate half depth.
        throat, step = ring(0., drill), ring(depth / 2, drill)
        shelf, mouth = ring(depth / 2, counter), ring(depth, counter)
        for y, rim in ((0., throat), (depth, mouth)):
            corners = ((n, y, hi), (-n, y, hi), (-n, y, lo), (n, y, lo))
            for i, p in enumerate(rim):
                corner = i // 6
                if i % 6 == 0:
                    face(corners[corner - 1], corners[corner], p, flip=y > 0)
                face(corners[corner], rim[(i + 1) % 24], p, flip=y > 0)
        for row, following in pairwise((throat, step, shelf, mouth)):
            for i in range(24):
                face(row[i-1], row[i], following[i], following[i-1])

    for y, x, z in ((0., w, h), (depth, w - bevel, h - bevel)):
        for sign in (-1, 1):
            # Fill each end beyond the narrow band, then its two shoulders.
            face((n, y, sign*b), (n, y, sign*z), (-n, y, sign*z), (-n, y, sign*b),
                 flip=(sign < 0) != (y > 0))
            for side in (-1, 1):
                u, v = side * n, side * x
                face((u, y, 0.), (v, y, 0.), (v, y, sign*a), (u, y, sign*a),
                     flip=(sign * side < 0) != (y > 0))
                face((u, y, sign*b), (v, y, sign*b), (v, y, sign*z), (u, y, sign*z),
                     flip=(sign * side < 0) != (y > 0))
    return MeshData(tuple(vertices), tuple(faces))
