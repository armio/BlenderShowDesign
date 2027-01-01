"""Short flats on the opposing ends of a fictional set of corner plates."""

import math
from dataclasses import replace
from itertools import combinations

import pytest

from bsd_library.geometry.corner_box import corner_plates


@pytest.mark.parametrize("start,direction", [(0., 1), (2., -1)])
def test_clipped_plates_keep_the_gap_and_the_return_at_the_rail(start, direction, fixture_catalog,
                                                              assert_closed_and_outwards):
    p = next(p for p in fixture_catalog.products if p.id == "test.box.3000")

    def mm(n):
        return replace(p.series.width, value=n)

    # 48 and 132 mm intercepts on the rail axis. The outer 10 mm of
    # the plate sits over the rail and ends at the 16 mm centre gap.
    series = replace(p.series, end_plate=mm(12), end_plate_bar=mm(84 / math.sqrt(2)),
                     bolt_centres=mm(180), bolt_hole=mm(14))
    p = replace(p, series=series, corner_plate_offset=mm(48 / math.sqrt(2)), corner_plate_gap=mm(16))
    plates = list(corner_plates(p, start, direction, .14, ((0., 0.), (.022, 0.)), .01))
    assert len(plates) == 4
    for mesh in plates:
        assert_closed_and_outwards(mesh)
        assert len(set(mesh.vertices)) == len(mesh.vertices)
        for face in mesh.faces:
            for i, j, k in combinations(face, 3):
                a, b, c = (mesh.vertices[h] for h in (i, j, k))
                short, middle, long = sorted((math.dist(a, b), math.dist(b, c), math.dist(c, a)))
                assert short + middle > long + 1e-10

        points = [(round(direction * (x - start), 9), round(abs(y), 9), round(abs(z), 9))
                  for x, y, z in mesh.vertices]
        assert min(min(y, z) for x, y, z in points) == .008
        border = {(.082, .15), (.008, .15), (.008, .14), (.14, .008), (.15, .008), (.15, .082)}
        for x in (0., .012):
            section = {(y, z) for depth, y, z in points if depth == x}
            bore = {(y, z) for y, z in section if math.isclose(math.hypot(y - .09, z - .09), .007, abs_tol=1e-9)}
            assert len(bore) == 64
            assert border <= section - bore
            if x == 0.:
                assert section - bore == border
        lip = round(.008 + .012 * math.sqrt(2), 9)
        assert {(y, z) for x, y, z in points if x == .034} == {
            (.008, .14), (lip, .14), (.14, .008), (.14, lip)}
