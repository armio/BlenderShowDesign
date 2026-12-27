"""Shared set-up for the tests that need Blender."""

import atexit
import os
import shutil
import tempfile

import pytest

# Blender reads this when it is imported, so it is set first: preferences and
# installed extensions then stay in a folder that lasts as long as the session.
_user_resources = tempfile.mkdtemp(prefix="bsd-blender-")
atexit.register(shutil.rmtree, _user_resources, ignore_errors=True)
os.environ["BLENDER_USER_RESOURCES"] = _user_resources

try:
    import bpy as _bpy
except ImportError:
    if os.environ.get("BSD_REQUIRE_BPY") == "1":
        raise
    collect_ignore_glob = ["*"]


@pytest.fixture(scope="session")
def bpy():
    return _bpy


@pytest.fixture(scope="session")
def addon(bpy):
    """The add-on, registered once: registered classes outlive a scene reset."""
    import bsd_gear

    bsd_gear.register()
    return bsd_gear


@pytest.fixture(autouse=True)
def clean_scene(bpy):
    bpy.ops.wm.read_factory_settings(use_empty=True)


@pytest.fixture(scope="session")
def built_library(fixture_catalog, tmp_path_factory):
    """The fixture catalog built once, with every status and no thumbnails."""
    from bsd_library.blender.build import build_library

    out = tmp_path_factory.mktemp("library")
    build_library(fixture_catalog, out, release=False, library_version="0.1.0")
    return out


@pytest.fixture(scope="session")
def blend(built_library):
    return built_library / "truss/test.blend"


@pytest.fixture
def registered_library(clean_scene, built_library):
    """The built library, registered as an asset library after the scene reset."""
    from helpers import register_library

    register_library(built_library)
    return built_library
