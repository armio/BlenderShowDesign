"""Thumbnails: the picture of each asset, and what rendering it leaves behind."""

import contextlib
import json
import os
import time
import xml.etree.ElementTree as ET
from pathlib import Path
from types import SimpleNamespace

import pytest
from helpers import only

from bsd_library.blender import build as build_module
from bsd_library.blender import thumbnails
from bsd_library.blender.build import BuildError, build_library
from bsd_library.blender.thumbnails import render_thumbnail, set_preview
from bsd_library.cli import main


def test_thumbnails_become_previews_and_leave_nothing_behind(bpy, tmp_path, fixture_catalog):
    two = tuple(p for p in fixture_catalog.products if p.id in ("test.box.3000", "test.box.1000"))
    build_library(only(fixture_catalog, *two), tmp_path / "lib", release=False,
                  library_version="0.1.0", thumb_dir=tmp_path / "t")
    assert (tmp_path / "t/test.box.3000.png").stat().st_size > 1000
    bpy.ops.wm.open_mainfile(filepath=str(tmp_path / "lib/truss/test.blend"))
    assert sorted(o.type for o in bpy.data.objects) == ["MESH", "MESH"]
    assert len(bpy.data.images) == len(bpy.data.cameras) == len(bpy.data.lights) == 0
    for obj in bpy.data.objects:
        assert tuple(obj.preview.image_size) == (256, 256) and obj.preview.is_image_custom


def add_box(bpy, name, size=(1.0, 0.2, 0.2), location=(0.0, 0.0, 0.0)):
    """A box mesh object in the scene."""
    x, y, z = (side / 2 for side in size)
    corners = [(i, j, k) for i in (-x, x) for j in (-y, y) for k in (-z, z)]
    faces = [(0, 1, 3, 2), (4, 6, 7, 5), (0, 4, 5, 1), (2, 3, 7, 6), (0, 2, 6, 4), (1, 5, 7, 3)]
    mesh = bpy.data.meshes.new(name)
    mesh.from_pydata(corners, [], faces)
    obj = bpy.data.objects.new(name, mesh)
    obj.location = location
    bpy.context.scene.collection.objects.link(obj)
    return obj


def alpha(bpy, png):
    """The size of the image and the (column, row) of every pixel that is not fully transparent."""
    image = bpy.data.images.load(str(png))
    width, height = image.size
    values = list(image.pixels)[3::4]
    bpy.data.images.remove(image)
    return (width, height), {(i % width, i // width) for i, value in enumerate(values) if value > 0.5}


def scene_state(bpy):
    scene = bpy.context.scene
    render = scene.render
    return {
        "engine": render.engine,
        "resolution": (render.resolution_x, render.resolution_y, render.resolution_percentage),
        "border": render.use_border,
        "film_transparent": render.film_transparent,
        "filepath": render.filepath,
        "extension": render.use_file_extension,
        "format": (render.image_settings.media_type, render.image_settings.file_format,
                   render.image_settings.color_mode),
        "cycles": (scene.cycles.samples, scene.cycles.device),
        "camera": scene.camera,
        "world": scene.world,
        "hidden": {o.name: o.hide_render for o in bpy.data.objects},
        "data": (sorted(o.name for o in bpy.data.objects), len(bpy.data.cameras), len(bpy.data.lights),
                 len(bpy.data.images), len(bpy.data.worlds)),
    }


def own_settings(bpy):
    """Give the scene values of its own, none of them what a thumbnail needs."""
    scene = bpy.context.scene
    render = scene.render
    render.engine = "BLENDER_WORKBENCH"
    render.resolution_x, render.resolution_y, render.resolution_percentage = 640, 360, 50
    render.use_border = True
    render.film_transparent = False
    render.filepath = "/nowhere/frame"
    render.use_file_extension = True
    render.image_settings.file_format = "JPEG"
    scene.cycles.samples, scene.cycles.device = 7, "GPU"
    scene.world = bpy.data.worlds.new("mine")
    camera = bpy.data.objects.new("my camera", bpy.data.cameras.new("my camera"))
    scene.collection.objects.link(camera)
    scene.camera = camera


def test_every_setting_and_visibility_is_put_back(bpy, tmp_path):
    own_settings(bpy)
    obj, other = add_box(bpy, "piece"), add_box(bpy, "other")
    obj.hide_render = True
    other.hide_render = False
    before = scene_state(bpy)
    render_thumbnail(obj, tmp_path / "a.png", size=64)
    assert scene_state(bpy) == before
    assert alpha(bpy, tmp_path / "a.png")[0] == (64, 64)


@pytest.mark.parametrize("media, file_format, depth", [("VIDEO", "FFMPEG", "8"), ("IMAGE", "OPEN_EXR", "32")])
def test_other_kinds_of_output_are_put_back(bpy, tmp_path, media, file_format, depth):
    image = bpy.context.scene.render.image_settings
    image.media_type = media
    image.file_format = file_format
    image.color_depth = depth
    obj = add_box(bpy, "piece")
    render_thumbnail(obj, tmp_path / "a.png", size=32)
    assert (image.media_type, image.file_format, image.color_depth) == (media, file_format, depth)
    assert (tmp_path / "a.png").read_bytes()[:4] == b"\x89PNG"


def test_a_picture_that_cannot_be_read_is_an_error(bpy, tmp_path):
    obj = add_box(bpy, "piece")
    obj.asset_mark()
    (tmp_path / "a.png").write_bytes(b"not a picture")
    with pytest.raises(RuntimeError, match="cannot read the image"):
        set_preview(obj, tmp_path / "a.png")


def test_a_failed_render_puts_everything_back(bpy, tmp_path, monkeypatch):
    own_settings(bpy)
    obj = add_box(bpy, "piece")
    add_box(bpy, "other")
    before = scene_state(bpy)

    def fail():
        raise RuntimeError("no memory")

    monkeypatch.setattr(thumbnails, "_render", fail)
    with pytest.raises(RuntimeError, match="no memory"):
        render_thumbnail(obj, tmp_path / "a.png")
    assert scene_state(bpy) == before


def test_a_render_that_writes_nothing_is_an_error_and_no_old_picture_stays(bpy, tmp_path, monkeypatch):
    obj = add_box(bpy, "piece")
    png = tmp_path / "a.png"
    png.write_bytes(b"old")
    monkeypatch.setattr(thumbnails, "_render", lambda: None)
    with pytest.raises(RuntimeError, match="wrote no image"):
        render_thumbnail(obj, png)
    assert not png.exists()


def test_the_render_is_cycles_on_the_cpu_with_one_sun(bpy, tmp_path, monkeypatch):
    obj = add_box(bpy, "piece")
    add_box(bpy, "other")
    lamp = bpy.data.objects.new("lamp", bpy.data.lights.new("lamp", "SUN"))
    bpy.context.scene.collection.objects.link(lamp)
    bpy.context.scene.cycles.device = "GPU"
    bpy.context.scene.world = bpy.data.worlds.new("mine")
    seen = {}

    def look(scene, *_):
        seen["render"] = (scene.render.engine, scene.cycles.device, scene.cycles.samples,
                          scene.render.film_transparent)
        seen["visible"] = sorted((o.type, o.data.type if o.type == "LIGHT" else "")
                                 for o in scene.objects if not o.hide_render)
        seen["towards_camera"] = tuple(scene.camera.matrix_world.to_3x3().col[2])
        seen["world"], seen["filepath"] = scene.world, scene.render.filepath

    monkeypatch.chdir(tmp_path)
    bpy.app.handlers.render_pre.append(look)
    try:
        render_thumbnail(obj, Path("a.png"))
    finally:
        bpy.app.handlers.render_pre.remove(look)
    assert seen["render"] == ("CYCLES", "CPU", 16, True)
    assert seen["world"] is None
    # A plain name in a temporary folder, not the path asked for.
    assert Path(seen["filepath"]).is_absolute() and Path(seen["filepath"]).name == "thumbnail.png"
    assert (tmp_path / "a.png").is_file()
    assert seen["visible"] == [("CAMERA", ""), ("LIGHT", "SUN"), ("MESH", "")]
    # Three quarters: from the +x end, the -y side and above, all at once.
    x, y, z = seen["towards_camera"]
    assert x > 0.3 and y < -0.3 and z > 0.3


@pytest.mark.parametrize("size, location", [((3.0, 0.3, 0.3), (0.0, 0.0, 0.0)), ((0.05, 0.05, 0.4), (40.0, -7.0, 3.0))])
def test_the_object_fills_the_picture_on_a_transparent_background(bpy, tmp_path, size, location):
    obj = add_box(bpy, "piece", size, location)
    render_thumbnail(obj, tmp_path / "a.png")
    image_size, solid = alpha(bpy, tmp_path / "a.png")
    assert image_size == (256, 256)
    columns, rows = [c for c, _ in solid], [r for _, r in solid]
    assert 0 < min(columns) and max(columns) < 255 and 0 < min(rows) and max(rows) < 255
    assert max(max(columns) - min(columns), max(rows) - min(rows)) > 200


def test_the_same_object_gives_the_same_file(bpy, tmp_path):
    obj = add_box(bpy, "piece")
    render_thumbnail(obj, tmp_path / "first.png", size=64)
    # Past the next second, so that a date in the file would differ.
    time.sleep(1.1)
    render_thumbnail(obj, tmp_path / "second.png", size=64)
    assert (tmp_path / "first.png").read_bytes() == (tmp_path / "second.png").read_bytes()


def test_a_render_border_of_the_scene_does_not_crop(bpy, tmp_path):
    obj = add_box(bpy, "piece")
    render_thumbnail(obj, tmp_path / "whole.png", size=64)
    render = bpy.context.scene.render
    render.use_border = render.use_crop_to_border = True
    render.border_max_x = render.border_max_y = 0.5
    render_thumbnail(obj, tmp_path / "bordered.png", size=64)
    assert alpha(bpy, tmp_path / "bordered.png") == alpha(bpy, tmp_path / "whole.png")


def test_nothing_else_is_in_the_picture(bpy, tmp_path):
    obj = add_box(bpy, "piece")
    render_thumbnail(obj, tmp_path / "alone.png", size=64)
    add_box(bpy, "wall", (20.0, 20.0, 20.0))
    render_thumbnail(obj, tmp_path / "with.png", size=64)
    assert alpha(bpy, tmp_path / "with.png") == alpha(bpy, tmp_path / "alone.png")


def test_relative_paths(bpy, tmp_path, monkeypatch):
    monkeypatch.chdir(tmp_path)
    obj = add_box(bpy, "piece")
    obj.asset_mark()
    render_thumbnail(obj, Path("a.png"), size=64)
    set_preview(obj, Path("a.png"))
    assert (tmp_path / "a.png").is_file() and tuple(obj.preview.image_size) == (64, 64)
    assert len(bpy.data.images) == 0


def test_the_preview_is_loaded_by_an_absolute_path(tmp_path, monkeypatch):
    given = []
    fake = SimpleNamespace(
        context=SimpleNamespace(temp_override=lambda id: contextlib.nullcontext()),
        ops=SimpleNamespace(ed=SimpleNamespace(lib_id_load_custom_preview=lambda filepath: given.append(filepath))),
    )
    monkeypatch.setattr(thumbnails, "bpy", fake)
    monkeypatch.chdir(tmp_path)
    set_preview(SimpleNamespace(preview=SimpleNamespace(image_size=(1, 1))), Path("a.png"))
    assert given == [str(tmp_path / "a.png")]


def test_a_render_failure_is_an_error_of_its_product(tmp_path, fixture_catalog, monkeypatch):
    out = tmp_path / "lib"
    build_library(fixture_catalog, out, release=False, library_version="0.1.0")
    before = {p: p.read_bytes() for p in out.rglob("*") if p.is_file()}
    tried = []

    def fail(obj, png, size=256):
        tried.append(png.name)
        if png.name in ("test.box.1000.png", "other.box.2000.png"):
            raise RuntimeError("no memory")
        render_thumbnail(obj, png, size=32)

    monkeypatch.setattr(build_module, "render_thumbnail", fail)
    with pytest.raises(BuildError) as raised:
        build_library(fixture_catalog, out, release=False, library_version="0.2.0", thumb_dir=tmp_path / "t")
    message = "thumbnail could not be made: RuntimeError: no memory"
    assert sorted((p.level, p.file, p.id, p.message) for p in raised.value.problems) == [
        ("error", "truss/other/box.toml", "other.box.2000", message),
        ("error", "truss/test/box.toml", "test.box.1000", message),
    ]
    assert len(tried) == len(fixture_catalog.products)
    assert {p: p.read_bytes() for p in out.rglob("*") if p.is_file()} == before


@pytest.mark.parametrize("command, option", [("contact-sheet", "--out"), ("build", "--out"), ("build", "--thumbs")])
def test_an_output_folder_that_is_a_file_is_refused_before_building(
        command, option, tmp_path, fixtures_dir, monkeypatch, capsys):
    def never(*args, **kwargs):
        raise AssertionError("built")

    monkeypatch.setattr(build_module, "build_library", never)
    taken = tmp_path / "taken"
    taken.write_text("mine", encoding="utf-8")
    folders = {"--out": str(tmp_path / "out")} | {option: str(taken)}
    assert main([command, "--catalog", str(fixtures_dir), *(word for pair in folders.items() for word in pair)]) == 1
    assert capsys.readouterr().out.splitlines() == [f"{taken}: -: error: {option} is a file, not a folder"]
    assert os.listdir(tmp_path) == ["taken"] and taken.read_text(encoding="utf-8") == "mine"


def sheets(folder):
    return sorted(p.relative_to(folder).as_posix() for p in folder.rglob("*") if p.is_file())


def pictures(svg):
    return svg.read_text(encoding="utf-8").count("data:image/png;base64,")


def test_contact_sheet_command(fixtures_dir, tmp_path, monkeypatch, capfd):
    scratch = tmp_path / "scratch"
    scratch.mkdir()
    monkeypatch.setattr("tempfile.tempdir", str(scratch))
    out = tmp_path / "sheets"
    assert main(["contact-sheet", "--catalog", str(fixtures_dir), "--out", str(out)]) == 0
    names = ["truss/other/box.svg", "truss/test/box.svg", "truss/test/boxb.svg"]
    assert sheets(out) == names
    assert [pictures(out / name) for name in names] == [1, 3, 1]
    for name in names:
        ET.parse(out / name)
    # Blender writes to the process's own stdout too, so the file descriptor is read.
    printed = capfd.readouterr()
    assert printed.out.splitlines() == [f"wrote {out / name}" for name in names] and printed.err == ""
    assert os.listdir(scratch) == []


def test_contact_sheet_of_one_series(fixtures_dir, tmp_path, monkeypatch):
    rendered = []

    def note(obj, png, size=256):
        rendered.append(png.name)
        render_thumbnail(obj, png, size=32)

    monkeypatch.setattr(build_module, "render_thumbnail", note)
    out = tmp_path / "sheets"
    assert main(["contact-sheet", "--catalog", str(fixtures_dir), "--out", str(out), "--series", "test.boxb"]) == 0
    assert sheets(out) == ["truss/test/boxb.svg"]
    assert rendered == ["test.boxb.2000.png"]


def test_contact_sheet_of_a_product_without_a_model(mutate, tmp_path):
    mutate(tmp_path / "cat", ("truss/test/box.toml", "size = { x =", "#size = { x ="),
           ("truss/test/box.toml", 'status_reason = "waiting for the second check"',
            'status_reason = "size not printed"\nnot_published = ["size"]'))
    out = tmp_path / "sheets"
    command = ["contact-sheet", "--catalog", str(tmp_path / "cat"), "--out", str(out), "--series", "test.box"]
    assert main(command) == 0
    text = (out / "truss/test/box.svg").read_text(encoding="utf-8")
    assert "no model" in text and pictures(out / "truss/test/box.svg") == 2


def test_contact_sheet_command_prints_each_problem(mutate, tmp_path, capsys):
    mutate(tmp_path / "cat", ("truss/test/box.toml", "rev = 3", "rev = 0"))
    out = tmp_path / "sheets"
    assert main(["contact-sheet", "--catalog", str(tmp_path / "cat"), "--out", str(out)]) == 1
    assert capsys.readouterr().out.splitlines() == ["truss/test/box.toml: test.box.c3: error: rev is below 1"]
    assert not out.exists()


def test_contact_sheet_command_without_a_catalog_folder(tmp_path, capsys):
    assert main(["contact-sheet", "--catalog", str(tmp_path / "absent"), "--out", str(tmp_path / "out")]) == 1
    assert "catalog folder not found" in capsys.readouterr().out
    assert not (tmp_path / "out").exists()


def test_each_product_has_its_own_picture(bpy, tmp_path, fixture_catalog):
    # Built in the order of their names, so that no product's own picture is the first of those written so far.
    two = sorted((p for p in fixture_catalog.products if p.id in ("test.box.3000", "test.box.1000")),
                 key=lambda p: p.id)
    thumbs = tmp_path / "any name at all"
    build_library(only(fixture_catalog, *two), tmp_path / "lib", release=False,
                  library_version="0.1.0", thumb_dir=thumbs)
    pngs = [thumbs / f"{p.id}.png" for p in two]
    assert pngs[0].read_bytes() != pngs[1].read_bytes()
    bpy.ops.wm.open_mainfile(filepath=str(tmp_path / "lib/truss/test.blend"))
    first, second = (list(obj.preview.image_pixels_float) for obj in bpy.data.objects)
    assert first != second
    for png in pngs:
        image = bpy.data.images.load(str(png))
        values = set(list(image.pixels)[3::4])
        bpy.data.images.remove(image)
        # Some of it is background and some of it is the object.
        assert {0.0, 1.0} <= values


def test_braces_in_the_folder_name_are_no_template(bpy, tmp_path, fixture_catalog):
    two = tuple(p for p in fixture_catalog.products if p.id in ("test.box.3000", "test.box.1000"))
    thumbs = tmp_path / "t{y}" / "{blend_name}"
    build_library(only(fixture_catalog, *two), tmp_path / "lib", release=False,
                  library_version="0.1.0", thumb_dir=thumbs)
    assert sorted(os.listdir(thumbs)) == ["test.box.1000.png", "test.box.3000.png"]


@pytest.mark.parametrize("fails", [False, True])
def test_the_temporary_render_folder_is_removed(bpy, tmp_path, monkeypatch, fails):
    scratch = tmp_path / "scratch"
    scratch.mkdir()
    monkeypatch.setattr("tempfile.tempdir", str(scratch))
    obj = add_box(bpy, "piece")
    during = []
    render = thumbnails._render

    def look():
        during.extend(os.listdir(scratch))
        if fails:
            raise RuntimeError("no memory")
        render()

    monkeypatch.setattr(thumbnails, "_render", look)
    with pytest.raises(RuntimeError, match="no memory") if fails else contextlib.nullcontext():
        render_thumbnail(obj, tmp_path / "a.png", size=32)
    assert len(during) == 1 and os.listdir(scratch) == []
    assert (tmp_path / "a.png").is_file() != fails


def without_products(folder, mutate):
    """The fixture catalog in `folder`, with no product in the series test.boxb and none recorded."""
    mutate(folder)
    record = folder / "approved.json"
    entries = json.loads(record.read_text(encoding="utf-8"))
    del entries["test.boxb.2000"]
    record.write_text(json.dumps(entries), encoding="utf-8")
    path = folder / "truss/test/boxb.toml"
    path.write_text(path.read_text(encoding="utf-8").partition("[[product]]")[0], encoding="utf-8")


@pytest.mark.parametrize("choice", [["--series", "test.boxb"], []])
def test_a_series_without_products_gets_a_sheet_of_its_header(mutate, tmp_path, choice, capsys):
    without_products(tmp_path / "cat", mutate)
    out = tmp_path / "sheets"
    assert main(["contact-sheet", "--catalog", str(tmp_path / "cat"), "--out", str(out), *choice]) == 0
    sheet = out / "truss/test/boxb.svg"
    text = sheet.read_text(encoding="utf-8")
    assert "Test Box B" in text and "<g" not in text and ET.fromstring(text) is not None
    assert f"wrote {sheet}" in capsys.readouterr().out.splitlines()


def test_series_without_products_are_still_checked(mutate, tmp_path, capsys):
    without_products(tmp_path / "cat", mutate)
    path = tmp_path / "cat/truss/test/boxb.toml"
    path.write_text(path.read_text(encoding="utf-8").replace('profile = "box"', 'profile = "cube"'), encoding="utf-8")
    out = tmp_path / "sheets"
    command = ["contact-sheet", "--catalog", str(tmp_path / "cat"), "--out", str(out), "--series", "test.boxb"]
    assert main(command) == 1
    (line,) = capsys.readouterr().out.splitlines()
    assert line.startswith("truss/test/boxb.toml: test.boxb: error: profile 'cube'")
    assert not out.exists()


@pytest.mark.parametrize("choice", [["--series", "test.box"], []])
def test_contact_sheet_says_why_a_product_has_no_model(mutate, tmp_path, choice, capsys):
    mutate(tmp_path / "cat", ("truss/test/box.toml", "size = { x =", "#size = { x ="),
           ("truss/test/box.toml", 'status_reason = "waiting for the second check"',
            'status_reason = "size not printed"\nnot_published = ["size"]'))
    out = tmp_path / "sheets"
    assert main(["contact-sheet", "--catalog", str(tmp_path / "cat"), "--out", str(out), *choice]) == 0
    printed = capsys.readouterr().out.splitlines()
    assert [line for line in printed if not line.startswith("wrote ")] == ["skipped test.box.c3: draft: no size"]


def test_contact_sheet_of_one_series_says_nothing_of_the_others(mutate, tmp_path, capsys):
    mutate(tmp_path / "cat", ("truss/other/box.toml", 'profile = "box"', 'profile = "triangle"'))
    out = tmp_path / "sheets"
    command = ["contact-sheet", "--catalog", str(tmp_path / "cat"), "--out", str(out), "--series", "test.boxb"]
    assert main(command) == 0
    assert capsys.readouterr().out.splitlines() == [f"wrote {out / 'truss/test/boxb.svg'}"]


def test_a_series_file_in_the_wrong_folder_writes_no_sheet(mutate, tmp_path, capsys):
    mutate(tmp_path / "cat")
    (tmp_path / "cat/truss/wrong").mkdir()
    (tmp_path / "cat/truss/other/box.toml").rename(tmp_path / "cat/truss/wrong/box.toml")
    out = tmp_path / "sheets"
    assert main(["contact-sheet", "--catalog", str(tmp_path / "cat"), "--out", str(out)]) == 1
    assert capsys.readouterr().out.splitlines() == [
        "truss/wrong/box.toml: other.box: error: file must be in the folder truss/other/"
    ]
    assert not out.exists()


@pytest.mark.parametrize("series", ["test.boxb", "other.box"])
def test_contact_sheet_of_one_series_still_reports_a_missing_approved_id(mutate, tmp_path, capsys, series):
    mutate(tmp_path / "cat", ("truss/test/boxb.toml", 'id = "test.boxb.2000"', 'id = "test.boxb.2001"'))
    out = tmp_path / "sheets"
    command = ["contact-sheet", "--catalog", str(tmp_path / "cat"), "--out", str(out), "--series", series]
    assert main(command) == 1
    assert "approved.json: test.boxb.2000: error: recorded as approved but missing" in capsys.readouterr().out
    assert not out.exists()


def inside_the_outline(bpy, png):
    """The brightest channel, from 0 to 255, of every opaque pixel of the image."""
    image = bpy.data.images.load(str(png))
    values = list(image.pixels)
    bpy.data.images.remove(image)
    return [max(values[i:i + 3]) * 255 for i in range(0, len(values), 4) if values[i + 3] > 0.99]


def test_no_member_casts_a_shadow_on_another(bpy, tmp_path, fixture_catalog):
    """A shadow across a tube reads as a band round it, which the model does not have."""
    two = tuple(p for p in fixture_catalog.products if p.id in ("test.box.1000", "test.box.c3"))
    build_library(only(fixture_catalog, *two), tmp_path / "lib", release=False,
                  library_version="0.1.0", thumb_dir=tmp_path / "t")
    for product in two:
        shades = sorted(inside_the_outline(bpy, tmp_path / "t" / f"{product.id}.png"))
        # The share of near-black pixels: below 48 of 255.
        dark = sum(shade < 48 for shade in shades) / len(shades)
        assert dark < 0.005, f"{product.id}: {dark:.2%} of the object is near black"
        # The angle of the light still shades it.
        assert shades[len(shades) * 95 // 100] - shades[len(shades) // 20] > 40
