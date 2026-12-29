"""Shared fixtures: the invented catalog and edited copies of it."""

import collections
import math
import shutil
from pathlib import Path

import pytest

from bsd_library.load import load_catalog


@pytest.fixture(scope="session")
def fixtures_dir():
    return Path(__file__).parent / "fixtures" / "catalog"


@pytest.fixture(scope="session")
def fixture_catalog(fixtures_dir):
    return load_catalog(fixtures_dir)


@pytest.fixture(scope="session")
def mutate(fixtures_dir):
    """Copy the fixture catalog into `dest`, edit it and load the copy."""

    def mutate(dest, *edits):
        shutil.copytree(fixtures_dir, dest, dirs_exist_ok=True)
        for file, old, new in edits:
            path = dest / file
            text = path.read_text(encoding="utf-8")
            assert text.count(old) == 1, f"{file}: {old!r} must occur exactly once"
            path.write_text(text.replace(old, new), encoding="utf-8")
        return load_catalog(dest)

    return mutate


@pytest.fixture(scope="session")
def assert_closed_and_outwards():
    """The check that a mesh is closed and wound outwards."""

    def check(mesh):
        """Every directed edge is used once and met by its reverse, and the signed volume is positive."""
        edges = collections.Counter((a, b) for face in mesh.faces for a, b in zip(face, face[1:] + face[:1]))
        assert set(edges.values()) == {1}
        assert all((b, a) in edges for a, b in edges)
        volume = 0.0
        for face in mesh.faces:
            p0 = mesh.vertices[face[0]]
            for i, j in zip(face[1:], face[2:]):
                p1, p2 = mesh.vertices[i], mesh.vertices[j]
                cross = (p1[1] * p2[2] - p1[2] * p2[1], p1[2] * p2[0] - p1[0] * p2[2], p1[0] * p2[1] - p1[1] * p2[0])
                volume += math.sumprod(p0, cross) / 6
        assert volume > 0

    return check


def _to_triangle(point, a, b, c):
    """How far `point` is from the triangle `a`, `b`, `c`, all in a plane."""
    turns = [(q[0] - p[0]) * (point[1] - p[1]) - (q[1] - p[1]) * (point[0] - p[0]) for p, q in ((a, b), (b, c), (c, a))]
    area = (b[0] - a[0]) * (c[1] - a[1]) - (b[1] - a[1]) * (c[0] - a[0])
    if abs(area) > 1e-12 and (min(turns) >= 0 or max(turns) <= 0):
        return 0.0
    distances = []
    for p, q in ((a, b), (b, c), (c, a)):
        along = (q[0] - p[0], q[1] - p[1])
        squared = math.sumprod(along, along)
        t = 0.0 if squared == 0 else max(0.0, min(1.0, math.sumprod((point[0] - p[0], point[1] - p[1]), along) / squared))
        distances.append(math.dist(point, (p[0] + t * along[0], p[1] + t * along[1])))
    return min(distances)


@pytest.fixture(scope="session")
def assert_bore_clear():
    """The check that, seen along `axis`, nothing of a mesh stands within `radius` of `place` on the other two axes."""

    def check(mesh, axis, place, radius):
        first, second = (k for k in range(3) if k != axis)
        nearest = min(
            _to_triangle(place, *((mesh.vertices[i][first], mesh.vertices[i][second]) for i in (face[0], a, b)))
            for face in mesh.faces for a, b in zip(face[1:], face[2:]))
        assert nearest >= radius - 1e-9, f"something stands {nearest * 1000:.2f} mm from the middle of the bore"

    return check
