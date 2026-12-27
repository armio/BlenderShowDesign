"""The package and the add-on carry the same version."""

import tomllib
from pathlib import Path

ROOT = Path(__file__).parents[1]


def _toml(name):
    return tomllib.loads((ROOT / name).read_text(encoding="utf-8"))


def test_versions_agree():
    assert _toml("pyproject.toml")["project"]["version"] == "0.1.0"
    assert _toml("addon/bsd_gear/blender_manifest.toml")["version"] == "0.1.0"
