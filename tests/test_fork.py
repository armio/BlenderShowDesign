"""A pair of invented clevis ends with unequal spotfaces."""

import math

import pytest

from bsd_library.geometry.fork import fork, tongue


def _ends(**options):
    args = (.028, .0092, .029, .014, .031, .007)
    return (fork(*args, .020, .0165, .00175, .02025, .02425, shank=.047, **options),
            tongue(*args, .018, shank=.047, **options))


def test_fork_and_tongue_are_closed_and_have_the_expected_pin_passages(assert_closed_and_outwards):
    for mesh, sign, holes in zip(_ends(), (-1, 1), (2, 1)):
        assert_closed_and_outwards(mesh)
        v = mesh.vertices
        assert len(set(v)) == len(v)
        assert len(mesh.faces) == 2 * len(v) + 4 * (holes - 1)
        assert all(len(set(f)) == len(f) == 3 for f in mesh.faces)
        assert min(x * sign for x, y, z in v) == pytest.approx(-.047)
        assert max(x * sign for x, y, z in v) == pytest.approx(.029)
        assert min(math.hypot(x, z) for x, y, z in v) == pytest.approx(.0092)
        rim = [(y, z) for x, y, z in v if abs(x * sign + .047) < 1e-10 and y * y + z * z > 0]
        assert len(rim) == 64
        for y, z in rim:
            assert math.hypot(y, z) == pytest.approx(.028)
            index = math.atan2(z, y) * 64 / math.tau
            assert index == pytest.approx(round(index), abs=1e-10)


def test_toroidal_noses_and_quarter_circle_roots():
    for mesh, sign, half in zip(_ends(), (-1, 1), (.010, .009)):
        roots, noses = set(), set()
        for x, y, z in mesh.vertices:
            u, radial = sign * x, math.hypot(y, z)
            if -.038 < u < -.031 and abs(abs(y) - half) <= .007:
                if radial < .028 - 1e-10:
                    assert math.hypot(u + .031, abs(y) - (half + sign * .007)) == pytest.approx(.007)
                    roots.add(u)
            if .015 < u < .029 and radial > .014 and math.hypot(x, z) > .0165 + 1e-10:
                if abs(abs(y) - half) > 1e-10 or z:
                    assert math.hypot(u - .015, radial - .014) == pytest.approx(.014)
                    noses.add(u)
        assert len(roots) >= 7 and len(noses) >= 7


def test_each_fork_spotface_is_rounded_and_clipped_to_the_tube():
    clevis, tab = _ends()
    for sign, floor in ((1, .02025), (-1, .02425)):
        arc = set()
        wall = []
        for x, y, z in clevis.vertices:
            p = math.hypot(x, z)
            assert math.hypot(y, z) <= .028 + 1e-12
            if p < .0165 - 1e-10 and sign * y > .010 + 1e-10:
                expected = floor + .00175 - math.sqrt(.00175**2 - max(0, p - .01475)**2)
                surface = math.sqrt(.028**2 - z**2)
                assert sign * y == pytest.approx(min(surface, expected))
                if expected < surface:
                    arc.add(round(sign * y, 10))
            if abs(p - .0165) < 1e-10 and sign * y > floor + .00175 + 1e-9:
                wall.append(abs(z))
        assert len(arc) >= 7
        assert wall and (max(wall) > .016 if sign == 1 else max(wall) < .011)
    assert max(abs(y) for x, y, z in tab.vertices if x > -.031) == pytest.approx(.009)
    assert min(abs(y) for x, y, z in clevis.vertices if x < .031) == pytest.approx(.010)


@pytest.mark.parametrize("simple,count", [(False, 64), (True, 16)])
def test_uncapped_ends_leave_only_the_shared_chord_ring(simple, count, assert_closed_and_outwards):
    closed = _ends(simple=simple)
    for sealed, mesh in zip(closed, _ends(simple=simple, cap=False)):
        assert_closed_and_outwards(sealed)
        assert len(mesh.vertices) + 1 == len(sealed.vertices)
        assert len(mesh.faces) + count == len(sealed.faces)
        ring = {i for i, (x, y, z) in enumerate(mesh.vertices) if abs(abs(x) - .047) < 1e-10}
        assert len(ring) == count
        edges = [(a, b) for face in mesh.faces for a, b in zip(face, face[1:] + face[:1])]
        assert len(set(edges)) == len(edges)
        edges = set(edges)
        boundary = [(a, b) for a, b in edges if (b, a) not in edges]
        assert len(boundary) == count
        assert {i for pair in boundary for i in pair} == ring


@pytest.mark.parametrize("spot,inner", [(.0295, .02425), (.024, .02425), (.0165, .0262)])
def test_spotface_must_leave_the_pin_and_nose_intact(spot, inner):
    with pytest.raises(ValueError, match="spotface"):
        fork(.028, .0092, .029, .014, .031, .007, .020, spot, .00175, .02025, inner, shank=.047)
