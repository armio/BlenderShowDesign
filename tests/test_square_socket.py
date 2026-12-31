"""A synthetic socket with a chamfer, a free round corner and two flush tabs."""

import math
from dataclasses import replace

import pytest

from bsd_library.geometry.mesh import bounds
from bsd_library.geometry.square_socket import SquareSocket, square_socket


SPEC = SquareSocket(radius=.035, bore=.027, height=.310, plate=.007, seat=.040,
                    reach=.037, chamfer=.010, slot=.006, hole=.005, pitch=.176)


@pytest.mark.parametrize("simple", [True, False])
def test_socket_rims_and_drills(simple, assert_closed_and_outwards):
    mesh = square_socket(SPEC, simple)
    assert_closed_and_outwards(mesh)
    lo, hi = bounds(mesh)
    assert lo == pytest.approx((-.040, -.037, -.155))
    assert hi == pytest.approx((.037, .040, .155))
    v = mesh.vertices
    assert len(set(v)) == len(v)
    assert min(math.hypot(x, y) for x, y, _ in v) == pytest.approx(.027)
    # The barrel is open. Each transverse drill adds a passage per wall.
    assert len(v) - sum(map(len, mesh.faces)) // 2 + len(mesh.faces) == (0 if simple else -8)
    for sign in (-1, 1):
        for x, y in ((-.040, .030), (-.030, .040), (.037, 0.), (0., -.037)):
            assert any(p == pytest.approx((x, y, sign * .155)) for p in v)
        for side in (-1, 1):
            for radius in (.027, .035):
                rim = [(x, z) for x, y, z in v if y * side > 0 and abs(math.hypot(x, y) - radius) < 1e-9
                       and abs(math.hypot(x, z - sign * .088) - .005) < 1e-9]
                assert len(rim) == (0 if simple else 32)


@pytest.mark.parametrize("simple", [True, False])
def test_flush_tabs_have_parallel_edges(simple):
    mesh = square_socket(SPEC, simple)
    edges = {(i, j) for face in mesh.faces for i, j in zip(face, face[1:] + face[:1])}
    for end in (-.155, .155):
        for side in (-1, 1):
            for boundary in (-.003, .003):
                a, b = [i for i, (x, y, z) in enumerate(mesh.vertices) if z == end and side * x > 0
                        and abs((x - y) / math.sqrt(2) - boundary) < 1e-9]
                assert (a, b) in edges and (b, a) in edges
                radii = [math.hypot(*mesh.vertices[i][:2]) for i in (a, b)]
                assert sorted(radii) == pytest.approx([.027, .035])


@pytest.mark.parametrize("changes", [
    dict(bore=.038), dict(seat=.034), dict(reach=.030), dict(plate=.090),
    dict(chamfer=.033), dict(slot=.050), dict(pitch=.300), dict(hole=.028),
])
def test_impossible_socket(changes):
    with pytest.raises(ValueError):
        square_socket(replace(SPEC, **changes), False)
