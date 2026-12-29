"""An invented straight with vertical pins and a spotface on the top cheek."""

import math
from dataclasses import replace

import pytest

from bsd_library.geometry.horizontal_fork import horizontal_chord
from bsd_library.geometry.mesh import bounds


def _chord(catalog, simple=False, bend=11, **kwargs):
    sizes = dict(chord_od=66, fork_pin=20, fork_slot=22, fork_reach=29, fork_shank=55,
                 fork_nose_radius=6, fork_root=38, fork_root_radius=bend,
                 fork_spotface=32, fork_outer_floor=26, tongue_thickness=19,
                 tongue_root=35, tongue_root_radius=12, tongue_nose_radius=8)
    base = next(s for s in catalog.series if s.id == "test.box")
    series = replace(base, **{k: replace(base.chord_od, value=v) for k, v in sizes.items()})
    return horizontal_chord(series, 2.333, simple, **kwargs)


def test_transverse_bores_follow_the_chord_facets(fixture_catalog, assert_closed_and_outwards):
    positions = (.143, .162, 2.171, 2.190)
    mesh = _chord(fixture_catalog, bores=positions, diameter=.014)
    assert_closed_and_outwards(mesh)
    v = mesh.vertices
    assert len(set(v)) == len(v)
    assert len(v) - sum(map(len, mesh.faces)) // 2 + len(mesh.faces) == -4 - 2 * len(positions)

    # Both lips of each through hole terminate on the original flat facets.
    step = math.tau / 64
    for centre in positions:
        lips = [(x, y, z) for x, y, z in v if abs(math.hypot(x - centre, z) - .007) < 1e-10]
        assert len(lips) >= 128
        assert set(lips) == {(x, -y, z) for x, y, z in lips}
        for _, y, z in lips:
            angle = math.atan2(z, y) % step - step / 2
            assert math.hypot(y, z) * math.cos(angle) == pytest.approx(.033 * math.cos(step / 2))
        assert min(x for x, _, _ in lips) == pytest.approx(centre - .007)
        assert max(z for _, _, z in lips) == pytest.approx(.007)
    assert _chord(fixture_catalog, True, bores=positions, diameter=.014) == _chord(fixture_catalog, True)


def test_bore_tangent_to_a_facet_edge_has_one_vertex_at_the_tip(fixture_catalog, assert_closed_and_outwards):
    # A radius that puts the top of the bore exactly on the second edge
    # of the regular chord ring must not leave a sliver at that edge.
    r = .033 * math.sin(2 * math.tau / 64)
    mesh = _chord(fixture_catalog, bores=(.22,), diameter=2 * r)
    assert_closed_and_outwards(mesh)
    tips = [x for x, y, z in mesh.vertices if y > 0 and abs(z - r) < 1e-10 and abs(x - .22) < .001]
    assert tips == pytest.approx([.22])


@pytest.mark.parametrize("simple,count", [(False, 64), (True, 16)])
@pytest.mark.parametrize("bend", [11, 8])
def test_one_closed_chord_with_three_pin_passages(fixture_catalog, simple, count, bend, assert_closed_and_outwards):
    mesh = _chord(fixture_catalog, simple, bend)
    assert_closed_and_outwards(mesh)
    v = mesh.vertices
    assert len(set(v)) == len(v)
    assert len(v) - sum(map(len, mesh.faces)) // 2 + len(mesh.faces) == -4
    lo, hi = bounds(mesh)
    assert lo == pytest.approx((-.029, -.033, -.033))
    assert hi == pytest.approx((2.362, .033, .033))
    # The two rings must line up without twisting the barrel.
    barrel = [face for face in mesh.faces if len(face) == 4]
    assert len(barrel) == count
    for a, b, c, d in barrel:
        assert v[a][1:] == v[d][1:] and v[b][1:] == v[c][1:]
    for x in (.055, 2.278):
        rim = [(y, z) for u, y, z in v if abs(u - x) < 1e-10]
        assert len(rim) == count
        for y, z in rim:
            assert math.hypot(y, z) == pytest.approx(.033)
            turn = math.atan2(z, y) * count / math.tau
            assert turn == pytest.approx(round(turn), abs=1e-9)


def test_mating_bores_match_and_only_the_upper_cheek_has_a_recess(fixture_catalog):
    vertices = _chord(fixture_catalog).vertices
    fork = [(x, y, z) for x, y, z in vertices if x < .03]
    tab = [(x - 2.333, y, z) for x, y, z in vertices if x > 2.303]
    assert min(abs(z) for x, y, z in fork) == pytest.approx(.011)
    assert max(abs(z) for x, y, z in tab) == pytest.approx(.0095)

    def bore(points, level):
        assert min(math.hypot(x, y) for x, y, z in points) == pytest.approx(.010)
        return {(round(x, 10), round(y, 10)) for x, y, z in points
                if abs(z - level) < 1e-10 and abs(math.hypot(x, y) - .010) < 1e-10}

    rim = bore(tab, .0095)
    assert len(rim) == 64
    assert rim == bore(tab, -.0095) == bore(fork, .011) == bore(fork, -.011) == bore(fork, .026)
    assert len([1 for x, y, z in fork if abs(z - .026) < 1e-10 and
                abs(math.hypot(x, y) - .016) < 1e-10]) == 64
    underside = [(y, z) for x, y, z in fork if z < -.011 - 1e-10 and abs(math.hypot(x, y) - .010) < 1e-10]
    assert len(underside) == 64
    for y, z in underside:
        assert math.hypot(y, z) == pytest.approx(.033)


def test_curved_slot_mouth_round_root_and_two_different_noses(fixture_catalog):
    vertices = _chord(fixture_catalog).vertices
    for x, y, z in vertices:
        if x < -.023:
            # At the centre of the slot width we see both the round
            # outside and the separate relief on the underside of the cheek.
            radius = math.hypot(y, z)
            if radius <= .017:
                assert math.hypot(x + .023, abs(z) - .017) == pytest.approx(.006)
            else:
                assert math.hypot(x + .023, radius - .027) == pytest.approx(.006)
        if .038 < x <= .049 and y == 0 and abs(z) < .011:
            assert math.hypot(x - .038, z) == pytest.approx(.011)
        if x > 2.354 and y != 0:
            assert math.hypot(x - 2.354, math.hypot(y, z) - .025) == pytest.approx(.008)
    assert (.049, 0, 0) in vertices
