"""Write the asset library: a .blend per category and brand, the catalog file and the index."""

import io
import json
import os
import shutil
import tempfile
import uuid
from contextlib import redirect_stdout
from dataclasses import dataclass
from pathlib import Path

import bpy

from ..geometry import Generated, generate, has_generator, size_errors
from ..geometry.mesh import MeshData, digest, merge
from ..model import Catalog, Problem, Product
from ..props import INDEX_FILENAME, INDEX_SCHEMA, build_props
from ..validate import display_name, validate
from .thumbnails import render_thumbnail, set_preview

CATALOG_NAMESPACE = uuid.UUID("b11069b6-7bad-4647-9b9c-d8add338c693")
CATALOG_FILENAME = "blender_assets.cats.txt"
AUTHOR = "BlenderShowDesign contributors"
LICENSE = "CC0-1.0"
# The start of the name of the folder the new files wait in until all are written.
STAGING_PREFIX = ".bsd-build-"
# Longer than any path that Blender keeps.
_FILLER = "_" * 4096


@dataclass(frozen=True)
class BuildReport:
    files: list[Path]
    products: list[str]
    skipped: dict[str, str]


class BuildError(Exception):
    """The catalog cannot be built. `problems` holds everything found wrong with it."""

    def __init__(self, problems: list[Problem]) -> None:
        super().__init__("\n".join(f"{p.file}: {p.id or '-'}: {p.level}: {p.message}" for p in problems))
        self.problems = problems


class _NameChanged(Exception):
    """Blender did not give a data block the name asked for."""


def catalog_uuid(path: str) -> str:
    """The ID of the asset catalog at `path`, the same in every build."""
    return str(uuid.uuid5(CATALOG_NAMESPACE, path))


def build_library(catalog: Catalog, out_dir: Path, *, release: bool, library_version: str,
                  thumb_dir: Path | None = None) -> BuildReport:
    """Build the library of `catalog` in `out_dir`; with `release`, of approved products only.

    With `thumb_dir`, each product built is rendered to `<thumb_dir>/<id>.png`,
    which becomes the preview of its asset.

    An existing .blend file is replaced only if the previous index lists it.

    This replaces the open Blender scene and resets the preferences.
    If it raises while it writes, `out_dir` is left as it was: the new files take
    the place of the previous ones only when all of them are written. A failure
    while they are moved into place loses no file, but some may be new and some
    old. Pictures already written to `thumb_dir` may stay there.
    """
    previous = _previous_blends(out_dir)
    # The generators rely on a valid catalog, so this comes first.
    problems = validate(catalog)
    if any(problem.level == "error" for problem in problems):
        raise BuildError(problems)
    if not catalog.products:
        raise BuildError([Problem("error", "catalog", None, "nothing to build: the catalog has no products")])

    models: list[tuple[Product, Generated]] = []
    skipped: dict[str, str] = {}
    errors: list[Problem] = []
    for product in catalog.products:
        reason = _skip_reason(product, release)
        if reason is not None:
            skipped[product.id] = reason
            continue
        try:
            gen = generate(product)
        except Exception as error:
            message = f"model could not be generated: {type(error).__name__}: {error}"
            errors.append(Problem("error", product.series.file, product.id, message))
            continue
        errors += [Problem("error", product.series.file, product.id, message) for message in size_errors(gen)]
        if not _stays_inside(out_dir, product):
            message = f"its file {_blend_name(product)!r} would not be inside the output folder"
            errors.append(Problem("error", product.series.file, product.id, message))
        models.append((product, gen))
    if errors:
        raise BuildError(errors)
    blends = sorted({_blend_name(product) for product, _ in models})
    _refuse_to_overwrite(out_dir, blends, previous)

    created = not out_dir.exists()
    out_dir.mkdir(parents=True, exist_ok=True)
    try:
        staging = Path(tempfile.mkdtemp(prefix=STAGING_PREFIX, dir=out_dir))
        try:
            written = _write_library(models, staging, library_version, thumb_dir)
            # Nothing of the previous build goes until every new file is in its place.
            for name in written:
                (out_dir / name).parent.mkdir(parents=True, exist_ok=True)
            # The index is the last of them, so it never names a file that is not there yet.
            for name in written:
                (staging / name).replace(out_dir / name)
            _remove_previous(out_dir, previous, written)
        finally:
            shutil.rmtree(staging, ignore_errors=True)
    finally:
        if created and not any(out_dir.iterdir()):
            out_dir.rmdir()

    return BuildReport([out_dir / name for name in written], [product.id for product, _ in models], skipped)


def _write_library(models: list[tuple[Product, Generated]], folder: Path, library_version: str,
                   thumb_dir: Path | None) -> list[str]:
    """Write every file of the library into `folder` and return their paths relative to it."""
    groups: dict[str, list[tuple[Product, Generated]]] = {}
    for product, gen in models:
        groups.setdefault(_blend_name(product), []).append((product, gen))

    written: list[str] = []
    entries: dict[str, dict] = {}
    paths: set[str] = set()
    errors: list[Problem] = []
    for file, group in sorted(groups.items()):
        bpy.ops.wm.read_factory_settings(use_empty=True)
        bpy.context.preferences.filepaths.save_version = 0
        for product, gen in group:
            path = _catalog_path(product)
            try:
                entries[product.id] = {"file": file, **_add_asset(product, gen, path, library_version)}
            except _NameChanged as error:
                errors.append(Problem("error", product.series.file, product.id, str(error)))
                continue
            if thumb_dir is not None:
                obj = bpy.context.scene.collection.objects[entries[product.id]["object"]]
                png = thumb_dir / f"{product.id}.png"
                try:
                    render_thumbnail(obj, png)
                    set_preview(obj, png)
                except Exception as error:
                    message = f"thumbnail could not be made: {type(error).__name__}: {error}"
                    errors.append(Problem("error", product.series.file, product.id, message))
            parts = path.split("/")
            paths.update("/".join(parts[:depth]) for depth in range(1, len(parts) + 1))
        (folder / file).parent.mkdir(parents=True, exist_ok=True)
        _save_blend(folder / file)
        written.append(file)
    if errors:
        raise BuildError(errors)

    lines = ["VERSION 1"] + [f"{catalog_uuid(p)}:{p}:{p.replace('/', '-')}" for p in sorted(paths)]
    index = {"schema": INDEX_SCHEMA, "library_version": library_version, "products": entries}
    for name, text in (
        (CATALOG_FILENAME, "\n".join(lines) + "\n"),
        (INDEX_FILENAME, json.dumps(index, indent=2, sort_keys=True) + "\n"),
    ):
        (folder / name).write_text(text, encoding="utf-8", newline="\n")
        written.append(name)
    return written


def _forget_paths() -> None:
    """Take the paths of this machine out of what is about to be saved."""
    fields = [(scene.render, "filepath", "//") for scene in bpy.data.scenes]
    fields += [(space.params, "directory", b"//")
               for screen in bpy.data.screens for area in screen.areas for space in area.spaces
               if space.type == "FILE_BROWSER" and space.params is not None]
    for owner, name, value in fields:
        # A shorter value leaves the end of the old one behind it in the file, so a long one goes first.
        setattr(owner, name, _FILLER if isinstance(value, str) else _FILLER.encode())
        setattr(owner, name, value)


def _save_blend(path: Path) -> None:
    _forget_paths()
    # Blender notes each save on stdout, which belongs to the caller.
    with redirect_stdout(io.StringIO()):
        bpy.ops.wm.save_as_mainfile(filepath=str(path.absolute()), compress=True)


def _skip_reason(product: Product, release: bool) -> str | None:
    """Why `product` is left out of the build, or None if it is built."""
    series = product.series
    if not has_generator(product):
        return f"no generator: {series.profile} {product.kind}"
    if release and product.status != "approved":
        return product.status
    # Validation only lets a draft lack one of these.
    if product.kind == "straight":
        needed = [("length", product.length)]
    else:
        needed = [("ways", product.ways), ("size", all(axis in product.size for axis in "xyz"))]
    needed += [(name, getattr(series, name))
               for name in ("width", "height", "chord_od", "brace_od", "cross_section_reference")]
    return next((f"draft: no {name}" for name, value in needed if not value), None)


def _previous_blends(out_dir: Path) -> list[Path] | None:
    """The .blend files inside `out_dir` that its index names, or None if it has no index.

    Raises BuildError if there is an index that cannot be read.
    """
    index = out_dir / INDEX_FILENAME
    if not index.exists():
        return None
    try:
        data = json.loads(index.read_text(encoding="utf-8"))
        products = data.get("products") if isinstance(data, dict) else None
        if not isinstance(products, dict):
            raise ValueError("it has no table of products")
        files = [entry.get("file") if isinstance(entry, dict) else None for entry in products.values()]
        if not all(isinstance(file, str) for file in files):
            raise ValueError("a product in it names no file")
        root = out_dir.resolve()
        return [out_dir / file for file in sorted(set(files))
                if file.endswith(".blend") and (out_dir / file).resolve().is_relative_to(root)]
    except (OSError, ValueError, RecursionError) as error:
        message = f"cannot read the existing index: {error}. Delete it or choose another folder."
        raise BuildError([Problem("error", str(index), None, message)]) from error


def _refuse_to_overwrite(out_dir: Path, blends: list[str], previous: list[Path] | None) -> None:
    """Refuse to replace a file that did not belong to the previous build."""
    if previous is None:
        names = [*blends, CATALOG_FILENAME, INDEX_FILENAME]
        reason = "this folder holds no library built by this tool"
    else:
        indexed = set(previous)
        names = [name for name in blends if out_dir / name not in indexed]
        reason = f"the existing {INDEX_FILENAME} does not list it"
    for name in names:
        path = out_dir / name
        if os.path.lexists(path):
            message = f"{path} exists, and {reason}: choose an empty folder"
            raise BuildError([Problem("error", str(out_dir), None, message)])


def _remove_previous(out_dir: Path, blends: list[Path] | None, written: list[str]) -> None:
    """Delete the .blend files of the previous build that the new one has not replaced."""
    new = {(out_dir / name).resolve() for name in written}
    for blend in blends or []:
        if blend.resolve() not in new:
            blend.unlink(missing_ok=True)


def _blend_name(product: Product) -> str:
    """The library file of `product`, relative to the output folder."""
    return f"{product.series.category}/{product.series.brand_id}.blend"


def _stays_inside(out_dir: Path, product: Product) -> bool:
    """Whether the file of `product` has a whole name and is inside `out_dir`."""
    if not (product.series.category and product.series.brand_id):
        return False
    return (out_dir / _blend_name(product)).resolve().is_relative_to(out_dir.resolve())


def _catalog_path(product: Product) -> str:
    series = product.series
    return f"{series.category[:1].upper()}{series.category[1:]}/{series.brand}/{series.name}"


def _add_asset(product: Product, gen: Generated, path: str, library_version: str) -> dict:
    """Add the product's meshes and asset object to the scene and return its index entry, less the file."""
    series = product.series
    mesh_name = f"{product.id}@{digest(merge([gen.standard, gen.simple]))}"
    mesh = _new_mesh(mesh_name, gen.standard)
    simple = _new_mesh(f"{mesh_name}.simple", gen.simple)
    # No object uses it, so without this it would not be saved.
    simple.use_fake_user = True

    name = display_name(product)
    obj = bpy.data.objects.new(name, mesh)
    _check_name(obj, name)
    bpy.context.scene.collection.objects.link(obj)
    props = build_props(product, gen, library_version)
    for key, value in props.items():
        obj[key] = value
    # So that a material chosen for a placed piece is that piece's, and stays when its mesh is exchanged.
    obj.material_slots[0].link = "OBJECT"

    obj.asset_mark()
    asset = obj.asset_data
    asset.catalog_id = catalog_uuid(path)
    asset.author = AUTHOR
    asset.license = LICENSE
    asset.description = f"{name} ({product.kind})"
    tags = [series.category, series.brand, series.name, product.kind, "bsd"]
    if product.status != "approved":
        tags.append(f"status:{product.status}")
    # An empty tag ends the whole process inside Blender.
    for tag in filter(None, tags):
        asset.tags.new(tag, skip_if_exists=True)
    asset.use_preferred_import_method = True
    asset.preferred_import_method = "PACK"

    return {
        "rev": product.rev,
        "object": name,
        "mesh": mesh.name,
        "mesh_simple": simple.name,
        "status": product.status,
        "props": props,
    }


def _new_mesh(name: str, data: MeshData) -> bpy.types.Mesh:
    mesh = bpy.data.meshes.new(name)
    _check_name(mesh, name)
    mesh.from_pydata(data.vertices, [], data.faces)
    mesh.update()
    # One empty slot, for the material a user gives a placed piece.
    mesh.materials.append(None)
    return mesh


def _check_name(block: bpy.types.ID, name: str) -> None:
    """Blender shortens or renumbers a name it cannot give, which would break the index."""
    if block.name != name:
        raise _NameChanged(f"Blender named {name!r} {block.name!r}")
