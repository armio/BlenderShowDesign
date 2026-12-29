"""Packaging: the extension zip, the library zip, the command and the installation guide."""

import json
import os
import shutil
import subprocess
import sys
import tomllib
import zipfile
from pathlib import Path

import pytest

from bsd_gear.core.summary import RIGGING_NOTE
from bsd_library.blender import package
from bsd_library.blender.package import PackageError, build_extension, build_library_zip, extension_tool
from bsd_library.cli import main

ROOT = Path(__file__).parents[2]
VERSION = tomllib.loads((ROOT / "pyproject.toml").read_text(encoding="utf-8"))["project"]["version"]
ADDON_ZIP, LIBRARY_ZIP = f"bsd_gear-{VERSION}.zip", f"bsd-library-{VERSION}.zip"
# What the packaging takes from the repository.
INPUTS = ("addon/bsd_gear", "LICENSE", "NOTICE.md", "LICENSES/CC0-1.0.txt", "docs/install.md")


@pytest.fixture
def repository(tmp_path, monkeypatch):
    """A copy of what the packaging takes from the repository, which a test may damage."""
    root = tmp_path / "repository"
    for name in INPUTS:
        (root / name).parent.mkdir(parents=True, exist_ok=True)
        if (ROOT / name).is_dir():
            shutil.copytree(ROOT / name, root / name)
        else:
            shutil.copy(ROOT / name, root / name)
    shutil.copy(ROOT / "pyproject.toml", root / "pyproject.toml")  # which the command reads the version from
    monkeypatch.setattr(package, "ROOT", root)
    return root


def test_extension_builds_and_validates(bpy, tmp_path):
    z = build_extension(tmp_path / "dist")            # a folder that does not exist yet
    names = zipfile.ZipFile(z).namelist()
    assert z.name == ADDON_ZIP and "blender_manifest.toml" in names and "core/props.py" in names
    assert not any("__pycache__" in n for n in names)


def test_extension_installs_and_enables(tmp_path):
    # Runs in a child Python process with its own BLENDER_USER_RESOURCES, so the session's add-on is not disturbed.
    child = """
import sys
import bpy
result = bpy.ops.extensions.package_install_files(filepath=sys.argv[1], repo="user_default", enable_on_install=True)
assert result == {"FINISHED"}, result
assert "bl_ext.user_default.bsd_gear" in bpy.context.preferences.addons.keys()
assert hasattr(bpy.types, "BSD_PT_inspector")
"""
    z = build_extension(tmp_path / "dist")
    env = {**os.environ, "BLENDER_USER_RESOURCES": str(tmp_path / "resources")}
    run = subprocess.run([sys.executable, "-I", "-c", child, str(z)], env=env, capture_output=True, text=True)
    assert run.returncode == 0, run.stdout + run.stderr


def test_library_zip_holds_only_approved(bpy, tmp_path, fixture_catalog):
    z = zipfile.ZipFile(build_library_zip(fixture_catalog, tmp_path, "0.1.0"))
    assert {"bsd_index.json", "blender_assets.cats.txt", "truss/test.blend", "NOTICE.md", "LICENSES/CC0-1.0.txt", "INSTALL.txt"} <= set(z.namelist())
    assert sorted(json.loads(z.read("bsd_index.json"))["products"]) == ["other.box.2000", "test.box.3000", "test.boxb.2000"]
    assert z.read("INSTALL.txt") == Path("docs/install.md").read_bytes()


def test_library_zip_holds_the_library_and_three_documents_only(bpy, tmp_path, fixture_catalog):
    out = tmp_path / "not" / "there"
    path = build_library_zip(fixture_catalog, out, "7.8.9")
    assert path == out / "bsd-library-7.8.9.zip" and list(out.iterdir()) == [path]
    with zipfile.ZipFile(path) as z:
        assert sorted(z.namelist()) == ["INSTALL.txt", "LICENSES/CC0-1.0.txt", "NOTICE.md", "blender_assets.cats.txt",
                                        "bsd_index.json", "truss/other.blend", "truss/test.blend"]
        assert z.read("NOTICE.md") == (ROOT / "NOTICE.md").read_bytes()
        assert z.read("LICENSES/CC0-1.0.txt") == (ROOT / "LICENSES/CC0-1.0.txt").read_bytes()
        assert json.loads(z.read("bsd_index.json"))["library_version"] == "7.8.9"
        z.extract("truss/test.blend", tmp_path / "unpacked")


def test_library_zip_assets_have_their_thumbnails(bpy, tmp_path, fixture_catalog):
    with zipfile.ZipFile(build_library_zip(fixture_catalog, tmp_path, "0.1.0")) as z:
        z.extract("truss/test.blend", tmp_path / "unpacked")
    with bpy.data.libraries.load(str(tmp_path / "unpacked/truss/test.blend")) as (src, dst):
        dst.objects = list(src.objects)
    assert dst.objects and all(obj.preview and 0 not in obj.preview.image_size for obj in dst.objects)


def test_extension_leaves_out_compiled_files_and_touches_nothing(bpy, tmp_path, repository):
    addon = repository / "addon/bsd_gear"
    (addon / "__pycache__").mkdir(exist_ok=True)
    (addon / "__pycache__/panel.txt").write_text("stray", encoding="utf-8")
    (addon / "core/stray.pyc").write_bytes(b"stray")
    before = sorted(addon.rglob("*"))
    names = zipfile.ZipFile(build_extension(tmp_path / "dist")).namelist()
    assert not any("__pycache__" in n or n.endswith(".pyc") for n in names)
    assert sorted(addon.rglob("*")) == before


def test_extension_holds_the_sources_the_manifest_and_the_licence_only(bpy, tmp_path, repository):
    addon = repository / "addon/bsd_gear"
    shutil.rmtree(addon)
    shutil.copytree(ROOT / "addon/bsd_gear", addon, ignore=shutil.ignore_patterns("__pycache__"))
    sources = [path.relative_to(addon).as_posix() for path in addon.rglob("*.py")]
    for stray in ("panel.py~", "panel.py.orig", ".DS_Store", "notes.txt", "core/notes.txt"):
        (addon / stray).write_text("stray", encoding="utf-8")
    (addon / "__pycache__").mkdir()
    (addon / "__pycache__/panel.cpython-313.pyc").write_bytes(b"stray")
    with zipfile.ZipFile(build_extension(tmp_path / "dist")) as z:
        assert sorted(z.namelist()) == sorted([*sources, "blender_manifest.toml", "LICENSE"])
        assert z.read("LICENSE") == (ROOT / "LICENSE").read_bytes()


def test_a_missing_manifest_is_named(bpy, tmp_path, repository):
    manifest = repository / "addon/bsd_gear/blender_manifest.toml"
    manifest.unlink()
    with pytest.raises(PackageError) as error:
        build_extension(tmp_path / "dist")
    assert error.value.path == manifest


def test_a_failed_library_zip_leaves_the_earlier_one(bpy, tmp_path, fixture_catalog, monkeypatch):
    earlier = tmp_path / "dist" / LIBRARY_ZIP
    earlier.parent.mkdir()
    earlier.write_bytes(b"the earlier zip")
    write = zipfile.ZipFile.write

    def fail_partway(self, filename, arcname=None, *args, **kwargs):
        if arcname == "INSTALL.txt":
            raise OSError("the document cannot be read")
        write(self, filename, arcname, *args, **kwargs)

    monkeypatch.setattr(zipfile.ZipFile, "write", fail_partway)
    with pytest.raises(OSError, match="the document cannot be read"):
        build_library_zip(fixture_catalog, earlier.parent, VERSION)
    assert earlier.read_bytes() == b"the earlier zip"
    assert list(earlier.parent.iterdir()) == [earlier]


def test_a_refused_extension_carries_the_tool_output(bpy, tmp_path, repository):
    manifest = repository / "addon/bsd_gear/blender_manifest.toml"
    manifest.write_text('schema_version = "1.0.0"\n', encoding="utf-8")
    with pytest.raises(PackageError, match='missing "tagline"'):
        build_extension(tmp_path / "dist")
    assert not (tmp_path / "dist").exists()


def test_a_failed_extension_build_carries_the_tool_output(bpy, tmp_path, monkeypatch):
    tool = tmp_path / "tool.py"
    tool.write_text("import sys\nif sys.argv[1] == 'build':\n    sys.exit('the disk is full')\n", encoding="utf-8")
    monkeypatch.setattr(package, "extension_tool", lambda: tool)
    with pytest.raises(PackageError, match="the disk is full"):
        build_extension(tmp_path / "dist")


def test_extension_tool_is_the_one_of_bpy(bpy, tmp_path, monkeypatch):
    assert extension_tool().name == "blender_ext.py" and extension_tool().is_file()
    assert Path(bpy.__file__).parents[2] in extension_tool().parents
    monkeypatch.setattr(bpy.utils, "resource_path", lambda kind: str(tmp_path))
    with pytest.raises(PackageError) as error:
        extension_tool()
    assert str(tmp_path / "scripts/addons_core/bl_pkg/cli/blender_ext.py") in str(error.value)


@pytest.mark.parametrize("name", INPUTS)
def test_a_missing_input_is_named(bpy, tmp_path, repository, fixture_catalog, name):
    path = repository / name
    shutil.rmtree(path) if path.is_dir() else path.unlink()
    with pytest.raises(PackageError) as error:
        if name in ("addon/bsd_gear", "LICENSE"):
            build_extension(tmp_path / "dist")
        else:
            build_library_zip(fixture_catalog, tmp_path / "dist", "0.1.0")
    assert str(path) in str(error.value)
    assert not (tmp_path / "dist").exists()


def test_package_command_builds_both(bpy, tmp_path, fixtures_dir, capfd):
    out = tmp_path / "dist"
    assert main(["package", "--out", str(out), "--catalog", str(fixtures_dir)]) == 0
    zips = [out / ADDON_ZIP, out / LIBRARY_ZIP]
    assert capfd.readouterr().out.splitlines() == [
        f"wrote {zips[0]}",
        "skipped test.box.1000: checked",
        "skipped test.box.c3: draft",
        f"wrote {zips[1]}",
    ]
    assert sorted(out.iterdir()) == sorted(zips)


def test_package_command_refuses_a_release_without_products(bpy, tmp_path, mutate, capsys):
    catalog = tmp_path / "catalog"
    mutate(catalog, *((file, 'status = "approved"', 'status = "checked"')
                      for file in ("truss/other/box.toml", "truss/test/box.toml", "truss/test/boxb.toml")))
    out = tmp_path / "dist"
    assert main(["package", "--out", str(out), "--catalog", str(catalog)]) == 1
    assert capsys.readouterr().out.splitlines() == [
        f"wrote {out / ADDON_ZIP}",
        f"{catalog}: -: error: nothing to release: no product of the catalog is approved and can be built",
    ]
    assert list(out.iterdir()) == [out / ADDON_ZIP]


def test_package_command_with_nothing_to_build_still_writes_the_addon(bpy, tmp_path, capsys):
    (tmp_path / "catalog").mkdir()
    out = tmp_path / "dist"
    assert main(["package", "--out", str(out), "--catalog", str(tmp_path / "catalog")]) == 1
    lines = capsys.readouterr().out.splitlines()
    assert f"wrote {out / ADDON_ZIP}" in lines
    assert lines[-1] == "catalog: -: error: nothing to build: the catalog has no products"
    assert list(out.iterdir()) == [out / ADDON_ZIP]


def set_version(path, version):
    text = path.read_text(encoding="utf-8")
    assert text.count(f'\nversion = "{VERSION}"\n') == 1
    path.write_text(text.replace(f'\nversion = "{VERSION}"\n', f'\nversion = "{version}"\n'), encoding="utf-8")


def test_package_command_takes_the_version_from_the_repository(bpy, tmp_path, fixtures_dir, repository):
    # Not the version of the installed package, which is out of date until it is installed again.
    for name in ("pyproject.toml", "addon/bsd_gear/blender_manifest.toml"):
        set_version(repository / name, "7.8.9")
    out = tmp_path / "dist"
    assert main(["package", "--out", str(out), "--catalog", str(fixtures_dir)]) == 0
    assert sorted(path.name for path in out.iterdir()) == ["bsd-library-7.8.9.zip", "bsd_gear-7.8.9.zip"]
    with zipfile.ZipFile(out / "bsd-library-7.8.9.zip") as z:
        assert json.loads(z.read("bsd_index.json"))["library_version"] == "7.8.9"


@pytest.mark.parametrize("name", ["pyproject.toml", "addon/bsd_gear/blender_manifest.toml"])
def test_package_command_refuses_two_versions(bpy, tmp_path, fixtures_dir, repository, capsys, name):
    set_version(repository / name, "7.8.9")
    addon, library = ("7.8.9", VERSION) if name.startswith("addon") else (VERSION, "7.8.9")
    out = tmp_path / "dist"
    assert main(["package", "--out", str(out), "--catalog", str(fixtures_dir)]) == 1
    assert capsys.readouterr().out.splitlines() == [
        f"{repository / 'addon/bsd_gear/blender_manifest.toml'}: -: error: "
        f"the add-on is version {addon} and the library version {library}: make them agree"
    ]
    assert not out.exists()


def test_package_command_names_a_missing_project_file(bpy, tmp_path, fixtures_dir, repository, capsys):
    (repository / "pyproject.toml").unlink()
    assert main(["package", "--out", str(tmp_path / "dist"), "--catalog", str(fixtures_dir)]) == 1
    assert capsys.readouterr().out.splitlines() == [f"{repository / 'pyproject.toml'}: -: error: not found"]
    assert not (tmp_path / "dist").exists()


def test_package_command_prints_a_package_error_line_by_line(bpy, tmp_path, fixtures_dir, repository, capsys):
    addon = repository / "addon/bsd_gear"
    (addon / "blender_manifest.toml").write_text('schema_version = "1.0.0"\n', encoding="utf-8")
    assert main(["package", "--out", str(tmp_path / "dist"), "--catalog", str(fixtures_dir)]) == 1
    lines = capsys.readouterr().out.splitlines()
    assert len(lines) > 1 and all(line.startswith(f"{addon}: -: error: ") for line in lines)


def test_package_command_reports_a_folder_it_cannot_write_in_one_line(bpy, tmp_path, fixtures_dir, capsys):
    (tmp_path / "a-file").write_text("", encoding="utf-8")
    out = tmp_path / "a-file" / "sub"
    assert main(["package", "--out", str(out), "--catalog", str(fixtures_dir)]) == 1
    # The system words the reason, each in its own way.
    [line] = capsys.readouterr().out.splitlines()
    assert line.startswith(f"{out}: -: error: cannot write the zips: ")


@pytest.mark.parametrize("out, catalog, message", [
    ("a-file", "catalog", "--out is a file, not a folder"),
    ("dist", "absent", "catalog folder not found"),
])
def test_package_command_refuses_bad_folders_before_any_work(tmp_path, capsys, out, catalog, message):
    (tmp_path / "a-file").write_text("", encoding="utf-8")
    (tmp_path / "catalog").mkdir()
    assert main(["package", "--out", str(tmp_path / out), "--catalog", str(tmp_path / catalog)]) == 1
    printed = capsys.readouterr().out
    assert message in printed and "wrote" not in printed
    assert not (tmp_path / "dist").exists()


def test_install_guide_carries_the_rigging_note_word_for_word():
    assert RIGGING_NOTE in (ROOT / "docs/install.md").read_text(encoding="utf-8")


def test_the_guide_says_what_the_model_does_with_tube_ends():
    guide = " ".join((ROOT / "docs/install.md").read_text(encoding="utf-8").split())
    for words in ("On straights with inset, chamfered plates the four chords are open at both ends.",
                  "The standard mesh uses the recorded chord wall thickness.",
                  "All other tubes are solid with closed ends, also where the maker's part shows an open one.",
                  "The simple mesh of a straight always uses solid chords.",
                  "so tube ends show on the sides without a plate",
                  "Where the record says it, every other tube ends at the through tubes it meets, on their outside where "
                  "they are open and inside them where they are closed, as a maker welds "
                  "it to their sides, and no end of it shows; only on a side without a connection where the block is "
                  "larger than the section of the truss that joins it do the tubes along that direction still run on "
                  "to the face.",
                  "The panel boundaries can start further in than the end frames",
                  "as twelve round tubes of the chord diameter",
                  "Where plates are drawn and a block is larger on a side without a connection than the section of "
                  "the truss that joins it, the tubes across on that side stand in line with the chords of that "
                  "truss."):
        assert words in guide


def test_the_guide_says_what_a_model_with_frames_draws():
    guide = " ".join((ROOT / "docs/install.md").read_text(encoding="utf-8").split())
    for words in ("Where the record divides a straight into bays, a full frame stands at every bay boundary, and the "
                  "bays are all equally long.",
                  "A full frame inside the straight is always made of round tubes of the cross tube diameter, or of "
                  "the brace diameter where the record gives none, whatever shape the maker's are.",
                  "It is like the end frames only where those are round.",
                  "The members across the top and the bottom inside a bay are drawn only where the record gives their "
                  "diameters, at those diameters.",
                  "Where the record says how far a diagonal's foot stands from a frame, it stands that far from it at "
                  "every frame, instead of in the corner of its panel."):
        assert words in guide


def test_the_guide_says_what_a_plate_of_corner_parts_draws():
    guide = " ".join((ROOT / "docs/install.md").read_text(encoding="utf-8").split())
    for words in ("Where the record says that the plate is four corner parts, the plate is drawn as four flat parts, "
                  "one in each corner of the section, each with its corner cut clear of the chord, and with the bolt "
                  "holes where the record gives their centres and size.",
                  "Where the record gives a depth for them, a strip that deep stands behind the long edge of each "
                  "part, as thick as the plate and one solid with it.",
                  "Its ends run into the frame tubes, and are cut round them only where such a tube is open.",
                  "The two holes of a corner part are drawn side by side, in a level row on every upright face and in "
                  "a row along y on +z and -z, whichever way the maker turns them.",
                  "The chords of a straight run on to its end between the four corner parts, as round tubes, open "
                  "where the record gives a chord wall and closed where it does not.",
                  "In a corner block the tubes stop behind such a plate as behind any other, unless the record says "
                  "along which direction the tubes of the block run through.",
                  "Then those are drawn on to the face at both ends, between the parts where there is a plate, as "
                  "round tubes whose ends show, open or closed in the same way.",
                  "Which tubes of a maker's block run through, and which stop between them, is drawn only at a plate "
                  "of four corner parts or of inset, chamfered bars, and only where the record says it."):
        assert words in guide
