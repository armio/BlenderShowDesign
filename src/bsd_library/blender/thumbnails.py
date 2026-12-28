"""Render the picture of an asset and make it the asset's preview."""

import os
import shutil
import sys
import tempfile
from contextlib import contextmanager
from pathlib import Path

import bpy
from mathutils import Vector

SAMPLES = 16
# Where the camera and the sun stand, seen from the object.
_TO_CAMERA = Vector((1.0, -1.0, 0.8)).normalized()
_TO_SUN = Vector((0.4, -0.7, 1.0)).normalized()
_SUN_STRENGTH = 3.0
# The picture's side over the object's largest extent in it.
_MARGIN = 1.08
# The PNG chunks of text, where Blender notes the date, the render time, the file and so on.
_TEXT_CHUNKS = (b"tEXt", b"zTXt", b"iTXt")


def render_thumbnail(obj: bpy.types.Object, png: Path, size: int = 256) -> None:
    """Render `obj` alone, from three quarters on a transparent background, to `png`.

    The object is one of the current scene, which is left as it was found.
    The folder of `png` is created when it does not exist.
    The same object gives the same file, byte for byte.
    Raises if there is no new image at `png` afterwards.
    """
    png = png.absolute()
    # So that a picture from before cannot pass for this one.
    png.unlink(missing_ok=True)
    # Blender reads {...} in the path it renders to as a template, so it is given a plain one.
    folder = Path(tempfile.mkdtemp(prefix="bsd-thumb-"))
    try:
        rendered = folder / "thumbnail.png"
        _photograph(obj, rendered, size)
        if not rendered.is_file():
            raise RuntimeError(f"the render wrote no image to {png}")
        _strip_text(rendered)
        png.parent.mkdir(parents=True, exist_ok=True)
        shutil.move(rendered, png)
    finally:
        shutil.rmtree(folder, ignore_errors=True)


def _photograph(obj: bpy.types.Object, png: Path, size: int) -> None:
    """Render the object to `png`, a path without braces, and put the scene back as it was."""
    scene = bpy.context.scene
    render, image = scene.render, scene.render.image_settings
    hidden = [(other, other.hide_render) for other in scene.objects]
    images = set(bpy.data.images)
    camera = bpy.data.objects.new("bsd camera", bpy.data.cameras.new("bsd camera"))
    sun = bpy.data.objects.new("bsd sun", bpy.data.lights.new("bsd sun", "SUN"))
    try:
        for added in (camera, sun):
            scene.collection.objects.link(added)
        for other, _ in hidden:
            other.hide_render = other != obj
        obj.hide_render = False
        _frame(camera, obj)
        sun.rotation_euler = _TO_SUN.to_track_quat("Z", "Y").to_euler()
        sun.data.energy = _SUN_STRENGTH
        # A shadow of one member across another reads as a band that the model does not have.
        sun.data.use_shadow = False
        bpy.context.view_layer.update()
        # The order counts: each image setting limits what the next one accepts.
        with _changed([
            (render, "engine", "CYCLES"),
            (scene.cycles, "samples", SAMPLES),
            (scene.cycles, "device", "CPU"),
            (render, "resolution_x", size),
            (render, "resolution_y", size),
            (render, "resolution_percentage", 100),
            (render, "use_border", False),
            (render, "film_transparent", True),
            (render, "filepath", str(png)),
            (render, "use_file_extension", False),
            (image, "media_type", "IMAGE"),
            (image, "file_format", "PNG"),
            (image, "color_mode", "RGBA"),
            (image, "color_depth", "8"),
            (scene, "camera", camera),
            # A world would light the object, and differently from scene to scene.
            (scene, "world", None),
        ]):
            _render()
    finally:
        for other, was_hidden in hidden:
            other.hide_render = was_hidden
        for added, datas in ((camera, bpy.data.cameras), (sun, bpy.data.lights)):
            data = added.data
            bpy.data.objects.remove(added)
            datas.remove(data)
        for made in set(bpy.data.images) - images:
            bpy.data.images.remove(made)


def _strip_text(png: Path) -> None:
    """Take the text chunks out of the PNG at `png`, leaving the picture as it is."""
    data = png.read_bytes()
    # After the signature, each chunk is its length, type, data and checksum.
    kept, start = [data[:8]], 8
    while start < len(data):
        end = start + 12 + int.from_bytes(data[start:start + 4])
        if data[start + 4:start + 8] not in _TEXT_CHUNKS:
            kept.append(data[start:end])
        start = end
    png.write_bytes(b"".join(kept))


def set_preview(obj: bpy.types.Object, png: Path) -> None:
    """Make the image at `png` the preview of the asset `obj`."""
    with bpy.context.temp_override(id=obj):
        bpy.ops.ed.lib_id_load_custom_preview(filepath=str(png.absolute()))
    # Blender takes a file it cannot read without complaint.
    if 0 in obj.preview.image_size:
        raise RuntimeError(f"cannot read the image {png}")


def _frame(camera: bpy.types.Object, obj: bpy.types.Object) -> None:
    """Point the camera at the middle of the object, just wide enough to hold all of it."""
    bpy.context.view_layer.update()
    corners = [obj.matrix_world @ Vector(corner) for corner in obj.bound_box]
    middle = sum(corners, Vector()) / len(corners)
    offsets = [corner - middle for corner in corners]
    rotation = _TO_CAMERA.to_track_quat("Z", "Y")
    across, up = rotation @ Vector((1.0, 0.0, 0.0)), rotation @ Vector((0.0, 1.0, 0.0))
    radius = max(offset.length for offset in offsets)
    camera.data.type = "ORTHO"
    camera.data.ortho_scale = 2 * _MARGIN * max(abs(offset.dot(axis)) for offset in offsets for axis in (across, up))
    # Without perspective the distance only has to clear the object.
    distance = radius + 1.0
    camera.location = middle + _TO_CAMERA * distance
    camera.rotation_euler = rotation.to_euler()
    camera.data.clip_end = distance + radius + 1.0


@contextmanager
def _changed(settings: list[tuple[object, str, object]]):
    """Give each (owner, name, value) for as long as the block lasts, then put the old values back."""
    old = [(owner, name, getattr(owner, name)) for owner, name, _ in settings]
    try:
        for owner, name, value in settings:
            setattr(owner, name, value)
        yield
    finally:
        for owner, name, value in old:
            setattr(owner, name, value)


def _render() -> None:
    """Render the still, keeping Blender's notes off stdout, which belongs to the caller."""
    # Blender writes them to the file descriptor itself, past sys.stdout.
    sys.stdout.flush()
    saved = os.dup(1)
    try:
        with open(os.devnull, "wb") as null:
            os.dup2(null.fileno(), 1)
        bpy.ops.render.render(write_still=True)
    finally:
        os.dup2(saved, 1)
        os.close(saved)
