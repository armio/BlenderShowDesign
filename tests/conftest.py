"""Shared fixtures: the invented catalog and edited copies of it."""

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
