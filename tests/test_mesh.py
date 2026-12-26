import pytest

from bsd_library.geometry.mesh import bounds, digest, tube


def test_tube_along_x_has_exact_bounds():
    lo, hi = bounds(tube((0, 0, 0), (2, 0, 0), 0.05, 12))
    assert lo == pytest.approx((0, -0.025, -0.025), abs=1e-9) and hi == pytest.approx((2, 0.025, 0.025), abs=1e-9)


def test_tube_rejects_sides_not_multiple_of_four():
    with pytest.raises(ValueError): tube((0, 0, 0), (1, 0, 0), 0.05, 6)


def test_digest_is_stable_and_sensitive():
    a = tube((0, 0, 0), (1, 0, 0), 0.05, 8)
    assert digest(a) == digest(tube((0, 0, 0), (1, 0, 0), 0.05, 8)) and len(digest(a)) == 8
    assert digest(a) != digest(tube((0, 0, 0), (1.001, 0, 0), 0.05, 8))
