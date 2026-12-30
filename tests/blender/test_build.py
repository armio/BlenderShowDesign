"""The library build: what it writes, what it skips and when it refuses."""

import dataclasses
import json
import os
import re
import subprocess
import sys
import uuid
from importlib.metadata import version
from pathlib import Path

import pytest
from helpers import NAME, only

from bsd_library.approval import fingerprint
from bsd_library.blender import build as build_module
from bsd_library.blender.build import BuildError, build_library, catalog_uuid
from bsd_library.cli import main
from bsd_library.geometry import generate
from bsd_library.geometry.mesh import digest, merge
from bsd_library.props import build_props

BOX = "truss/test/box.toml"


def build(cat, out, release=False):
    return build_library(cat, out, release=release, library_version="0.1.0")


def files_in(folder):
    return sorted(p.relative_to(folder).as_posix() for p in folder.rglob("*") if p.is_file())


def product(catalog, ident):
    return next(p for p in catalog.products if p.id == ident)


def none_built(catalog):
    """A catalog with a product and nothing to build: its shape has no generator."""
    record = product(catalog, "test.box.1000")
    return only(catalog, dataclasses.replace(record, series=dataclasses.replace(record.series, profile="triangle")))


WRITTEN = ["blender_assets.cats.txt", "bsd_index.json", "truss/other.blend", "truss/test.blend"]


def test_build_writes_library(built_library):
    assert (built_library / "truss/test.blend").exists() and (built_library / "truss/other.blend").exists()
    index = json.loads((built_library / "bsd_index.json").read_text())
    assert index["schema"] == 1 and len(index["products"]) == 5
    e = index["products"]["test.box.3000"]
    assert e["file"] == "truss/test.blend" and e["object"] == NAME
    assert re.fullmatch(r"test\.box\.3000@[0-9a-f]{8}", e["mesh"]) and e["mesh_simple"] == e["mesh"] + ".simple"
    assert e["props"]["bsd_weight_kg"] == 20.0


def test_catalog_file(built_library):
    lines = (built_library / "blender_assets.cats.txt").read_text().splitlines()
    assert lines[0] == "VERSION 1"
    assert f"{catalog_uuid('Truss/Test Brand/Test Box 300')}:Truss/Test Brand/Test Box 300:Truss-Test Brand-Test Box 300" in lines


def test_release_holds_only_approved(tmp_path, fixture_catalog):
    report = build(fixture_catalog, tmp_path, release=True)
    assert sorted(report.products) == ["other.box.2000", "test.box.3000", "test.boxb.2000"]
    assert report.skipped == {"test.box.1000": "checked", "test.box.c3": "draft"}


def test_build_is_repeatable(tmp_path, fixture_catalog):
    build(fixture_catalog, tmp_path / "a"); build(fixture_catalog, tmp_path / "b")
    assert (tmp_path / "a/bsd_index.json").read_bytes() == (tmp_path / "b/bsd_index.json").read_bytes()


def test_rebuild_removes_files_it_no_longer_writes(tmp_path, fixture_catalog):
    build(fixture_catalog, tmp_path)
    other = tuple(p for p in fixture_catalog.products if p.series.brand_id == "other")
    build(only(fixture_catalog, *other), tmp_path)
    assert not (tmp_path / "truss/test.blend").exists() and (tmp_path / "truss/other.blend").exists()
    assert not list(tmp_path.rglob("*.blend1"))


def test_build_refuses_invalid_catalog(mutate, tmp_path):          # Review Focus 5
    cat = mutate(tmp_path / "cat", (BOX, 'id = "test.box.1000"', 'id = "test.box.3000"'))
    with pytest.raises(BuildError, match="used twice"): build(cat, tmp_path / "out")
    assert not (tmp_path / "out").exists() or not any((tmp_path / "out").iterdir())


def test_draft_without_size_is_skipped_not_fatal(mutate, tmp_path):
    cat = mutate(tmp_path / "cat", (BOX, "size = { x =", "#size = { x ="),
                 (BOX, 'status_reason = "waiting for the second check"', 'status_reason = "size not printed"\nnot_published = ["size"]'))
    report = build(cat, tmp_path / "out")
    assert report.skipped == {"test.box.c3": "draft: no size"} and len(report.products) == 4


def test_draft_whose_printed_size_is_not_recorded_is_skipped_not_fatal(mutate, tmp_path):
    cat = mutate(tmp_path / "cat", (BOX, "size = { x =", "#size = { x ="),
                 (BOX, 'status_reason = "waiting for the second check"', 'status_reason = "size not usable"\n'
                  'not_recorded = ["size"]\nnotes = "the page prints one size for every block"'))
    report = build(cat, tmp_path / "out")
    assert report.skipped == {"test.box.c3": "draft: no size"} and len(report.products) == 4


def test_shape_without_a_generator_is_skipped(tmp_path, fixture_catalog):      # test.box.1000 is checked, so no approval rule applies
    p = next(p for p in fixture_catalog.products if p.id == "test.box.1000")
    tri = dataclasses.replace(p, series=dataclasses.replace(p.series, profile="triangle", chord_od=None))
    report = build(only(fixture_catalog, tri), tmp_path)
    assert report.products == [] and report.skipped == {"test.box.1000": "no generator: triangle straight"}
    assert not (tmp_path / "truss/test.blend").exists()


def test_asset_metadata(bpy, blend):
    bpy.ops.wm.open_mainfile(filepath=str(blend))
    obj = bpy.data.objects[NAME]; ad = obj.asset_data
    assert ad.use_preferred_import_method and ad.preferred_import_method == "PACK"
    assert ad.catalog_id == catalog_uuid("Truss/Test Brand/Test Box 300") and ad.license == "CC0-1.0"
    assert ad.author == "BlenderShowDesign contributors" and {"truss", "bsd"} <= {t.name for t in ad.tags}
    assert tuple(obj.location) == (0, 0, 0)
    corner = bpy.data.objects["3 way corner, Test Brand Test Box 300"].asset_data
    assert "status:draft" in {t.name for t in corner.tags}


def test_catalog_uuid_is_uuid5_of_the_namespace():
    namespace = uuid.UUID("b11069b6-7bad-4647-9b9c-d8add338c693")
    assert build_module.CATALOG_NAMESPACE == namespace
    assert catalog_uuid("Truss/x") == str(uuid.uuid5(namespace, "Truss/x"))


def test_catalog_file_lists_every_path_and_parent_sorted(built_library):
    paths = [
        "Truss",
        "Truss/Other Brand",
        "Truss/Other Brand/Other Box",
        "Truss/Test Brand",
        "Truss/Test Brand/Test Box 300",
        "Truss/Test Brand/Test Box B",
    ]
    expected = "VERSION 1\n" + "".join(f"{catalog_uuid(p)}:{p}:{p.replace('/', '-')}\n" for p in paths)
    assert (built_library / "blender_assets.cats.txt").read_bytes() == expected.encode()


def test_index_text_is_sorted_and_holds_the_whole_entry(built_library, fixture_catalog):
    text = (built_library / "bsd_index.json").read_text(encoding="utf-8")
    index = json.loads(text)
    assert text == json.dumps(index, indent=2, sort_keys=True) + "\n"
    assert set(index) == {"schema", "library_version", "products"} and index["library_version"] == "0.1.0"
    entry = index["products"]["test.box.1000"]
    assert set(entry) == {"rev", "file", "object", "mesh", "mesh_simple", "status", "props"}
    assert entry["rev"] == 2 and entry["status"] == "checked"
    record = product(fixture_catalog, "test.box.1000")
    assert entry["props"] == json.loads(json.dumps(build_props(record, generate(record), "0.1.0")))


def test_report_lists_the_files_written(tmp_path, fixture_catalog):
    report = build(fixture_catalog, tmp_path)
    assert sorted(report.files) == [tmp_path / name for name in WRITTEN]
    assert files_in(tmp_path) == WRITTEN


def test_blend_files_are_compressed_and_keep_no_backup(tmp_path, fixture_catalog):
    build(fixture_catalog, tmp_path)
    assert (tmp_path / "truss/test.blend").read_bytes()[:4] == b"\x28\xb5\x2f\xfd"  # Zstandard
    # The files of the first build are still there when the second one takes their place.
    build(fixture_catalog, tmp_path)
    assert files_in(tmp_path) == WRITTEN


def test_rebuild_leaves_other_files_alone(tmp_path, fixture_catalog):
    build(fixture_catalog, tmp_path)
    for name in ("notes.txt", "truss/mine.blend"):
        (tmp_path / name).write_text("mine", encoding="utf-8")
    build(none_built(fixture_catalog), tmp_path)
    assert files_in(tmp_path) == ["blender_assets.cats.txt", "bsd_index.json", "notes.txt", "truss/mine.blend"]


def test_one_file_per_category_and_brand(bpy, tmp_path, fixture_catalog):
    other = product(fixture_catalog, "other.box.2000")
    # No longer approved, and at a new revision: an approved record may not change.
    lamp = dataclasses.replace(other, status="checked", rev=2,
                               series=dataclasses.replace(other.series, category="lighting"))
    build(only(fixture_catalog, lamp, product(fixture_catalog, "test.box.3000")), tmp_path)
    assert files_in(tmp_path)[2:] == ["lighting/other.blend", "truss/test.blend"]
    assert "Lighting/Other Brand/Other Box" in (tmp_path / "blender_assets.cats.txt").read_text()


def test_each_product_is_one_object_on_its_standard_mesh(bpy, built_library, blend, fixture_catalog):
    entry = json.loads((built_library / "bsd_index.json").read_text())["products"]["test.box.3000"]
    gen = generate(product(fixture_catalog, "test.box.3000"))
    assert entry["mesh"] == f"test.box.3000@{digest(merge([gen.standard, gen.simple]))}"
    bpy.ops.wm.open_mainfile(filepath=str(blend))
    assert len(bpy.data.objects) == 4 and len(bpy.data.meshes) == 8
    obj = bpy.context.scene.collection.objects[NAME]
    assert obj.data.name == entry["mesh"]
    for mesh, data in ((gen.standard, obj.data), (gen.simple, bpy.data.meshes[entry["mesh_simple"]])):
        assert len(data.vertices) == len(mesh.vertices) and len(data.polygons) == len(mesh.faces)
    assert dict(obj) == entry["props"]


def test_tags_and_description(bpy, blend):
    bpy.ops.wm.open_mainfile(filepath=str(blend))
    ad = bpy.data.objects[NAME].asset_data
    assert {t.name for t in ad.tags} == {"truss", "Test Brand", "Test Box 300", "straight", "bsd"}
    assert ad.description and "\n" not in ad.description
    checked = bpy.data.objects["1 m straight, Test Brand Test Box 300"].asset_data
    assert "status:checked" in {t.name for t in checked.tags}


@pytest.mark.parametrize(
    "ident, product_changes, series_changes, field",
    [
        ("test.box.1000", {"length": None}, {"width": None}, "length"),
        ("test.box.c3", {"ways": ()}, {"width": None}, "ways"),
        ("test.box.c3", {"size": {}}, {"width": None}, "size"),
        ("test.box.1000", {}, {"width": None, "height": None}, "width"),
        ("test.box.1000", {}, {"height": None, "chord_od": None}, "height"),
        ("test.box.1000", {}, {"chord_od": None, "brace_od": None}, "chord_od"),
        ("test.box.c3", {}, {"brace_od": None}, "brace_od"),
    ],
)
def test_draft_lacking_a_fact_is_skipped_by_its_first_name(
    tmp_path, fixture_catalog, ident, product_changes, series_changes, field
):
    record = product(fixture_catalog, ident)
    # Each level lists the facts it was made to lack: a fact that is recorded may not be listed.
    record = dataclasses.replace(
        record, **product_changes, status="draft", status_reason="not printed",
        not_published=tuple(product_changes),
        series=dataclasses.replace(record.series, **series_changes, not_published=tuple(series_changes)),
    )
    report = build(only(fixture_catalog, record), tmp_path)
    assert report.products == [] and report.skipped == {ident: f"draft: no {field}"}


def test_product_without_a_weight_is_built(tmp_path, fixture_catalog):
    record = dataclasses.replace(
        product(fixture_catalog, "test.box.c3"), weight=None, not_published=("weight",)
    )
    report = build(only(fixture_catalog, record), tmp_path)
    assert report.products == ["test.box.c3"] and report.skipped == {}
    props = json.loads((tmp_path / "bsd_index.json").read_text())["products"]["test.box.c3"]["props"]
    assert "bsd_weight_kg" not in props


def test_a_missing_generator_is_reported_before_the_status(tmp_path, fixture_catalog):
    record = product(fixture_catalog, "test.box.1000")
    record = dataclasses.replace(record, series=dataclasses.replace(record.series, profile="triangle"))
    report = build(only(fixture_catalog, record), tmp_path, release=True)
    assert report.skipped == {"test.box.1000": "no generator: triangle straight"}


def test_validation_comes_before_any_model(mutate, tmp_path, monkeypatch):
    # One straight gets the bad count, so the series no longer lists the panels and the other straight does.
    cat = mutate(tmp_path / "cat", (BOX, "rev = 2", "rev = 2\nbrace_panels = 0"),
                 (BOX, 'not_published = ["brace_panels"]', "not_published = []"),
                 (BOX, 'name = "3 m straight"', 'name = "3 m straight"\nnot_published = ["brace_panels"]'))
    cat = dataclasses.replace(cat, approved={
        p.id: {"rev": p.rev, "fingerprint": fingerprint(p)} for p in cat.products if p.status == "approved"})
    monkeypatch.setattr(build_module, "generate", lambda product: pytest.fail("a model was generated"))
    with pytest.raises(BuildError) as raised:
        build(cat, tmp_path / "out")
    assert [(p.id, p.message) for p in raised.value.problems] == [("test.box.1000", "brace_panels is below 1")]
    assert not (tmp_path / "out").exists()


def test_wrong_sizes_are_all_listed_and_nothing_is_touched(tmp_path, fixture_catalog, monkeypatch):
    build(fixture_catalog, tmp_path)
    before = {name: (tmp_path / name).read_bytes() for name in files_in(tmp_path)}

    def too_long(record):
        gen = generate(record)
        if record.series.brand_id == "other" or record.id == "test.box.1000":
            x, y, z = gen.expected_hi
            gen = dataclasses.replace(gen, expected_hi=(x + 0.002, y, z))
        return gen

    monkeypatch.setattr(build_module, "generate", too_long)
    with pytest.raises(BuildError) as raised:
        build(fixture_catalog, tmp_path)
    assert {(p.level, p.file, p.id) for p in raised.value.problems} == {
        ("error", "truss/other/box.toml", "other.box.2000"),
        ("error", "truss/test/box.toml", "test.box.1000"),
    }
    assert "x max" in str(raised.value) and "other.box.2000" in str(raised.value)
    assert {name: (tmp_path / name).read_bytes() for name in files_in(tmp_path)} == before


def test_a_name_blender_does_not_keep_stops_the_build(tmp_path, fixture_catalog):
    # Within the validator's 120 characters, but more bytes than Blender keeps in a name.
    record = dataclasses.replace(product(fixture_catalog, "test.box.3000"), name="\u4e2d" * 90)
    with pytest.raises(BuildError, match="test.box.3000|Test Brand"):
        build(only(fixture_catalog, record), tmp_path)


def test_build_command(mutate, fixtures_dir, tmp_path, capsys):
    assert main(["build", "--catalog", str(fixtures_dir), "--out", str(tmp_path)]) == 0
    lines = capsys.readouterr().out.splitlines()
    assert sorted(lines) == [  # nothing else, Blender's own "Saved" notes included
        "built other.box.2000", "built test.box.1000", "built test.box.3000", "built test.box.c3",
        "built test.boxb.2000",
    ]
    assert json.loads((tmp_path / "bsd_index.json").read_text())["library_version"] == version("bsd-library")


def test_build_command_for_a_release(fixtures_dir, tmp_path, capsys):
    assert main(["build", "--catalog", str(fixtures_dir), "--out", str(tmp_path), "--release"]) == 0
    out = capsys.readouterr().out
    assert "skipped test.box.1000: checked\n" in out and "skipped test.box.c3: draft\n" in out
    assert "built test.box.1000" not in out


def test_build_command_prints_each_problem(mutate, tmp_path, capsys):
    mutate(tmp_path / "cat", (BOX, 'id = "test.box.1000"', 'id = "test.box.3000"'),
           (BOX, "rev = 3", "rev = 0"))
    assert main(["build", "--catalog", str(tmp_path / "cat"), "--out", str(tmp_path / "out")]) == 1
    lines = capsys.readouterr().out.splitlines()
    assert any(line.startswith(f"{BOX}: test.box.3000: error: ID is used twice") for line in lines)
    assert f"{BOX}: test.box.c3: error: rev is below 1" in lines
    assert not (tmp_path / "out").exists()


def test_build_command_without_a_catalog_folder(tmp_path, capsys):
    assert main(["build", "--catalog", str(tmp_path / "absent"), "--out", str(tmp_path / "out")]) == 1
    assert "catalog folder not found" in capsys.readouterr().out
    assert not (tmp_path / "out").exists()


def contents(folder):
    return {name: (folder / name).read_bytes() for name in files_in(folder)}


# Blender can end the whole process on a bad name, so these builds run in one of their own.
@pytest.mark.parametrize(
    "line", ['brand = "Test Brand"\n', 'name = "Test Box 300"\n', 'category = "truss"\n']
)
def test_build_refuses_a_series_without_a_name_and_keeps_the_old_library(
    mutate, fixture_catalog, tmp_path, line
):
    out = tmp_path / "out"
    build(fixture_catalog, out)
    before = contents(out)
    mutate(tmp_path / "cat", (BOX, line, ""))
    command = [sys.executable, "-m", "bsd_library", "build", "--catalog", str(tmp_path / "cat"), "--out", str(out)]
    run = subprocess.run(command, capture_output=True, text=True)
    assert run.returncode == 1, run.stderr
    assert f"{BOX}: test.box: error: {line.split()[0]} is missing" in run.stdout.splitlines()
    assert contents(out) == before


def test_an_empty_tag_is_never_given_to_blender(fixtures_dir, tmp_path):
    script = """
import dataclasses, sys
from pathlib import Path
from bsd_library.blender import build
from bsd_library.load import load_catalog

build.validate = lambda catalog: []
catalog = load_catalog(Path(sys.argv[1]))
record = next(p for p in catalog.products if p.id == "test.box.3000")
series = dataclasses.replace(record.series, brand="", name="")
catalog = dataclasses.replace(catalog, products=(dataclasses.replace(record, series=series),))
build.build_library(catalog, Path(sys.argv[2]), release=False, library_version="0.1.0")
"""
    command = [sys.executable, "-c", script, str(fixtures_dir), str(tmp_path)]
    run = subprocess.run(command, capture_output=True, text=True)
    assert run.returncode == 0, run.stderr


def test_no_built_file_holds_a_path_of_the_building_machine(fixtures_dir, tmp_path):
    zstandard = pytest.importorskip("zstandard")  # comes with bpy
    home, temp = tmp_path / "bsd-home-marker", tmp_path / "bsd-temp-marker"
    home.mkdir()
    temp.mkdir()
    # In a process of its own, so that Blender reads both folders when it is imported.
    script = """
import sys
from pathlib import Path
from bsd_library.blender import build
from bsd_library.load import load_catalog

temp = Path(sys.argv[2])
build.build_library(load_catalog(Path(sys.argv[1])), temp / "library", release=False,
                    library_version="0.1.0", thumb_dir=temp / "thumbs")
"""
    env = {**os.environ, "HOME": str(home), "TMPDIR": str(temp), "BLENDER_USER_RESOURCES": str(home / "resources")}
    run = subprocess.run([sys.executable, "-c", script, str(fixtures_dir), str(temp)], env=env,
                         capture_output=True, text=True)
    assert run.returncode == 0, run.stderr
    blends = sorted((temp / "library").rglob("*.blend"))
    assert len(blends) == 2
    # The last two are the end of a thumbnail's temporary path, which a shorter value leaves behind it.
    for mark in (b"bsd-home-marker", b"bsd-temp-marker", b"bsd-thumb-", b"thumbnail.png"):
        for blend in blends:
            with blend.open("rb") as file, zstandard.ZstdDecompressor().stream_reader(
                    file, read_across_frames=True) as reader:
                data = reader.read()
            assert data.startswith(b"BLENDER") and mark not in data, f"{blend.name} holds {mark}"


@pytest.mark.parametrize(
    "changes", [{"category": ""}, {"brand_id": ""}, {"category": ".."}],
    ids=["empty-category", "empty-brand-id", "parent-category"],
)
def test_build_writes_no_file_outside_the_folder(tmp_path, fixture_catalog, monkeypatch, changes):
    record = product(fixture_catalog, "test.box.3000")
    record = dataclasses.replace(record, series=dataclasses.replace(record.series, **changes))
    monkeypatch.setattr(build_module, "validate", lambda catalog: [])
    # A save is where a file would appear, and an empty category would put it at the root of the file system.
    monkeypatch.setattr(build_module, "_save_blend", lambda path: pytest.fail(f"saved {path}"))
    with pytest.raises(BuildError) as raised:
        build(only(fixture_catalog, record), tmp_path / "out")
    (problem,) = raised.value.problems
    assert (problem.level, problem.file, problem.id) == ("error", "truss/test/box.toml", "test.box.3000")
    assert "would not be inside the output folder" in problem.message
    assert not (tmp_path / "out").exists() and files_in(tmp_path) == []


@pytest.mark.parametrize("mine, first", [
    (["blender_assets.cats.txt"], "blender_assets.cats.txt"),
    (["truss/test.blend"], "truss/test.blend"),
    (["blender_assets.cats.txt", "truss/test.blend", "truss/other.blend"], "truss/other.blend"),
], ids=["catalog-file", "blend", "all"])
def test_a_library_of_someone_else_is_not_overwritten(tmp_path, fixture_catalog, mine, first):
    for name in [*mine, "notes.txt"]:
        (tmp_path / name).parent.mkdir(exist_ok=True)
        (tmp_path / name).write_bytes(f"mine: {name}".encode())
    before = contents(tmp_path)
    with pytest.raises(BuildError) as raised:
        build(fixture_catalog, tmp_path)
    (problem,) = raised.value.problems
    assert (problem.level, problem.file, problem.id) == ("error", str(tmp_path), None)
    assert problem.message == (f"{tmp_path / first} exists, and this folder holds no library built by this tool: "
                               "choose an empty folder")
    assert contents(tmp_path) == before


def test_a_folder_of_other_files_takes_a_library(tmp_path, fixture_catalog):
    (tmp_path / "truss").mkdir()
    (tmp_path / "truss/mine.blend").write_bytes(b"mine")
    build(fixture_catalog, tmp_path)
    assert files_in(tmp_path) == sorted([*WRITTEN, "truss/mine.blend"])
    assert (tmp_path / "truss/mine.blend").read_bytes() == b"mine"


def test_a_new_brand_cannot_replace_a_blend_outside_the_previous_index(tmp_path, fixture_catalog):
    mine = tmp_path / "truss/test.blend"
    mine.parent.mkdir()
    mine.write_bytes(b"mine")
    build(only(fixture_catalog, product(fixture_catalog, "other.box.2000")), tmp_path)
    before = contents(tmp_path)

    with pytest.raises(BuildError) as raised:
        build(fixture_catalog, tmp_path)
    assert str(mine) in str(raised.value) and "bsd_index.json" in str(raised.value)
    assert contents(tmp_path) == before


def test_a_rebuild_can_add_a_brand(tmp_path, fixture_catalog):
    build(only(fixture_catalog, product(fixture_catalog, "other.box.2000")), tmp_path)
    build(fixture_catalog, tmp_path)
    assert files_in(tmp_path) == WRITTEN
    index = json.loads((tmp_path / "bsd_index.json").read_text())
    assert index["products"]["test.box.3000"]["file"] == "truss/test.blend"


# The new build writes truss/other.blend, the catalog file and the index, and not truss/test.blend.
@pytest.mark.parametrize("failing", [1, 2, 3])
def test_a_build_that_fails_while_moving_files_loses_none(tmp_path, fixture_catalog, monkeypatch, failing):
    build(fixture_catalog, tmp_path)
    before = contents(tmp_path)
    moved = []
    replace = Path.replace

    def fail(self, target):
        if len(moved) + 1 == failing:
            raise OSError("the disk is full")
        moved.append(Path(target).relative_to(tmp_path).as_posix())
        return replace(self, target)

    monkeypatch.setattr(Path, "replace", fail)
    other = product(fixture_catalog, "other.box.2000")
    with pytest.raises(OSError, match="the disk is full"):
        build_library(only(fixture_catalog, other), tmp_path, release=False, library_version="0.2.0")
    after = contents(tmp_path)
    assert sorted(after) == WRITTEN and "bsd_index.json" not in moved
    assert {name: after[name] for name in WRITTEN if name not in moved} == {
        name: before[name] for name in WRITTEN if name not in moved}


def test_a_folder_that_cannot_be_made_keeps_the_old_library(tmp_path, fixture_catalog):
    build(fixture_catalog, tmp_path)
    (tmp_path / "lighting").write_bytes(b"a file where the new build wants a folder")
    before = contents(tmp_path)
    other = product(fixture_catalog, "other.box.2000")
    # No longer approved, and at a new revision: an approved record may not change.
    lamp = dataclasses.replace(other, status="checked", rev=2,
                               series=dataclasses.replace(other.series, category="lighting"))
    with pytest.raises(FileExistsError):
        build(only(fixture_catalog, lamp), tmp_path)
    assert contents(tmp_path) == before


def test_build_refuses_a_brand_id_that_leaves_the_folder(mutate, tmp_path):
    cat = mutate(tmp_path / "cat", (BOX, 'brand_id = "test"', 'brand_id = "../../mine"'))
    (tmp_path / "mine.blend").write_text("mine", encoding="utf-8")
    with pytest.raises(BuildError, match="brand_id"):
        build(cat, tmp_path / "out")
    assert (tmp_path / "mine.blend").read_text(encoding="utf-8") == "mine"
    assert not (tmp_path / "out").exists()


@pytest.mark.parametrize("absolute", [False, True])
def test_rebuild_deletes_nothing_outside_the_folder(tmp_path, fixture_catalog, absolute):
    out = tmp_path / "out"
    build(fixture_catalog, out)
    mine = tmp_path / "mine.blend"
    mine.write_text("mine", encoding="utf-8")
    index = json.loads((out / "bsd_index.json").read_text())
    index["products"]["test.box.3000"]["file"] = str(mine) if absolute else "../mine.blend"
    (out / "bsd_index.json").write_text(json.dumps(index), encoding="utf-8")
    build(none_built(fixture_catalog), out)
    assert mine.read_text(encoding="utf-8") == "mine"
    assert files_in(out) == ["blender_assets.cats.txt", "bsd_index.json"]


def folders_in(folder):
    return sorted(p.relative_to(folder).as_posix() for p in folder.rglob("*") if p.is_dir())


def failing_on_the_second_save(monkeypatch):
    saved = []
    save = build_module._save_blend

    def fail(path):
        saved.append(path)
        if len(saved) == 2:
            raise RuntimeError("disk full")
        save(path)

    monkeypatch.setattr(build_module, "_save_blend", fail)


def test_a_build_that_fails_part_way_keeps_the_old_library(tmp_path, fixture_catalog, monkeypatch):
    build(fixture_catalog, tmp_path)
    before = contents(tmp_path)
    failing_on_the_second_save(monkeypatch)
    with pytest.raises(RuntimeError, match="disk full"):
        build_library(fixture_catalog, tmp_path, release=False, library_version="0.2.0")
    assert contents(tmp_path) == before
    assert folders_in(tmp_path) == ["truss"]


@pytest.mark.parametrize("existing", [False, True])
def test_a_build_that_fails_part_way_leaves_no_new_folder(tmp_path, fixture_catalog, monkeypatch, existing):
    out = tmp_path / "out"
    if existing:
        out.mkdir()
    failing_on_the_second_save(monkeypatch)
    with pytest.raises(RuntimeError, match="disk full"):
        build(fixture_catalog, out)
    assert out.exists() == existing
    assert folders_in(tmp_path) == (["out"] if existing else [])
    assert files_in(tmp_path) == []


def test_a_rebuild_leaves_no_temporary_folder(tmp_path, fixture_catalog, monkeypatch):
    build(fixture_catalog, tmp_path)
    saved = []
    save = build_module._save_blend
    monkeypatch.setattr(build_module, "_save_blend", lambda path: (saved.append(path), save(path)))
    report = build(fixture_catalog, tmp_path)
    for path in saved:  # written aside first, inside the output folder
        part = path.relative_to(tmp_path).parts[0]
        assert part.startswith(".bsd-build-")
    assert len(saved) == 2
    assert folders_in(tmp_path) == ["truss"] and files_in(tmp_path) == WRITTEN
    assert sorted(report.files) == [tmp_path / name for name in WRITTEN]


def test_every_model_that_cannot_be_generated_is_listed(tmp_path, fixture_catalog, monkeypatch):
    generated = []

    def crash(record):
        generated.append(record.id)
        if record.id in ("test.box.1000", "other.box.2000"):
            raise ZeroDivisionError("float division by zero")
        return generate(record)

    monkeypatch.setattr(build_module, "generate", crash)
    with pytest.raises(BuildError) as raised:
        build(fixture_catalog, tmp_path / "out")
    message = "model could not be generated: ZeroDivisionError: float division by zero"
    assert sorted((p.level, p.file, p.id, p.message) for p in raised.value.problems) == [
        ("error", "truss/other/box.toml", "other.box.2000", message),
        ("error", "truss/test/box.toml", "test.box.1000", message),
    ]
    assert len(generated) == len(fixture_catalog.products)
    assert not (tmp_path / "out").exists()


def test_every_name_blender_changes_is_an_error_of_its_product(tmp_path, fixture_catalog, monkeypatch):
    build(fixture_catalog, tmp_path)
    before = contents(tmp_path)
    monkeypatch.setattr(build_module, "validate", lambda catalog: [])
    long = [dataclasses.replace(product(fixture_catalog, ident), name="\u4e2d" * 90)
            for ident in ("test.box.3000", "other.box.2000")]
    with pytest.raises(BuildError) as raised:
        build(only(fixture_catalog, *long), tmp_path)
    assert sorted((p.level, p.file, p.id) for p in raised.value.problems) == [
        ("error", "truss/other/box.toml", "other.box.2000"),
        ("error", "truss/test/box.toml", "test.box.3000"),
    ]
    assert all(p.message.startswith("Blender named ") for p in raised.value.problems)
    assert contents(tmp_path) == before and folders_in(tmp_path) == ["truss"]


DAMAGED = ["", '{"products": {', "[]", "{}", '{"products": {"test.box.3000": {}}}']


@pytest.mark.parametrize("text", DAMAGED, ids=["empty", "cut-off", "list", "no-products", "no-file"])
def test_a_damaged_index_stops_the_build_and_changes_nothing(tmp_path, fixture_catalog, monkeypatch, text):
    build(fixture_catalog, tmp_path)
    index = tmp_path / "bsd_index.json"
    index.write_text(text, encoding="utf-8")
    before = contents(tmp_path)
    monkeypatch.setattr(build_module, "generate", lambda record: pytest.fail("a model was generated"))
    with pytest.raises(BuildError) as raised:
        build(fixture_catalog, tmp_path)
    (problem,) = raised.value.problems
    assert (problem.level, problem.file, problem.id) == ("error", str(index), None)
    assert re.fullmatch(r"cannot read the existing index: .+\. Delete it or choose another folder\.",
                        problem.message)
    assert contents(tmp_path) == before and folders_in(tmp_path) == ["truss"]


def test_a_catalog_without_products_is_not_built(tmp_path, fixture_catalog):
    build(fixture_catalog, tmp_path / "old")
    before = contents(tmp_path / "old")
    for out in (tmp_path / "old", tmp_path / "new"):
        with pytest.raises(BuildError) as raised:
            build(only(fixture_catalog), out)
        assert [(p.level, p.message) for p in raised.value.problems] == [
            ("error", "nothing to build: the catalog has no products")
        ]
    assert contents(tmp_path / "old") == before and not (tmp_path / "new").exists()


def test_build_command_on_an_empty_catalog_keeps_the_old_library(fixture_catalog, tmp_path, capsys):
    out = tmp_path / "out"
    build(fixture_catalog, out)
    before = contents(out)
    (tmp_path / "cat").mkdir()
    assert main(["build", "--catalog", str(tmp_path / "cat"), "--out", str(out)]) == 1
    assert "error: nothing to build: the catalog has no products" in capsys.readouterr().out
    assert contents(out) == before


def test_a_draft_without_a_cross_section_reference_is_skipped(mutate, tmp_path):
    reference = 'cross_section_reference = "outside"           # outside | centres: what width and height measure\n'
    cat = mutate(
        tmp_path / "cat", (BOX, reference, ""),
        (BOX, 'not_published = ["brace_panels"]', 'not_published = ["cross_section_reference"]'),
        *((BOX, f'status = "{status}"', 'status = "draft"\nstatus_reason = "reference not printed"')
          for status in ("approved", "checked")),
        (BOX, "rev = 1", "rev = 2"),  # an approved record may not change
    )
    report = build(cat, tmp_path / "out")
    assert report.skipped == {
        ident: "draft: no cross_section_reference" for ident in ("test.box.3000", "test.box.1000", "test.box.c3")
    }
    assert sorted(report.products) == ["other.box.2000", "test.boxb.2000"]


NO_LOAD = "no load_document recorded and load_document is not listed in not_published"


@pytest.mark.parametrize("command", ["build", "contact-sheet", "package"])
def test_a_command_that_builds_prints_the_warnings_and_goes_on(mutate, tmp_path, capsys, command):
    # test.boxb.2000 is checked, so that the change to its series needs no record.
    boxb = "truss/test/boxb.toml"
    mutate(tmp_path / "cat", (boxb, 'load_document = { source = "ds", page = "2" }', ""),
           (boxb, "rev = 1", "rev = 2"), (boxb, 'status = "approved"', 'status = "checked"'))
    assert main([command, "--catalog", str(tmp_path / "cat"), "--out", str(tmp_path / "out")]) == 0
    lines = capsys.readouterr().out.splitlines()
    assert lines[0] == f"{boxb}: test.boxb: warning: {NO_LOAD}"
    assert sum("warning:" in line for line in lines) == 1


def test_a_series_with_connection_plates_builds(tmp_path, mutate, fixture_catalog):
    brace = 'brace_od   = { mm = 25.0, published = "25 mm", source = "ds", page = "1" }'
    plate = 'end_plate = { mm = 10.0, estimated = true, basis = "drawn" }'
    # The plate changes an approved record, so that product takes a higher revision.
    catalog = mutate(tmp_path / "cat", (BOX, brace, f"{brace}\n{plate}"), (BOX, "rev = 1", "rev = 2"),
                     (BOX, 'status = "approved"', 'status = "checked"'))
    report = build(catalog, tmp_path / "out")
    assert {"test.box.3000", "test.box.c3"} <= set(report.products) and report.skipped == {}
    entries = json.loads((tmp_path / "out" / "bsd_index.json").read_text())["products"]
    for ident in ("test.box.3000", "test.box.c3"):
        with_plates, without = (generate(product(source, ident)) for source in (catalog, fixture_catalog))
        assert entries[ident]["mesh"] == f"{ident}@{digest(merge([with_plates.standard, with_plates.simple]))}"
        assert with_plates.standard != without.standard
        assert "end_plate" in json.loads(entries[ident]["props"]["bsd_estimated"])


def test_the_assets_name_a_brace_pitch_that_is_not_published_on_a_straight_only(bpy, tmp_path, fixture_catalog):
    records = [product(fixture_catalog, ident) for ident in ("test.box.3000", "test.box.c3")]
    series = dataclasses.replace(records[0].series, brace_pitch=None, not_published=("brace_panels", "brace_pitch"))
    # As drafts of a new revision: the change to the series voids their approval.
    changed = (dataclasses.replace(r, series=series, rev=r.rev + 1, status="draft", status_reason="changed") for r in records)
    build(only(fixture_catalog, *changed), tmp_path)
    index = json.loads((tmp_path / "bsd_index.json").read_text())["products"]
    names = [index[record.id]["object"] for record in records]
    with bpy.data.libraries.load(str(tmp_path / "truss/test.blend")) as (_, dst):
        dst.objects = list(names)
    assert ["brace_pitch" in json.loads(obj["bsd_not_published"]) for obj in dst.objects] == [True, False]
