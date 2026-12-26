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
