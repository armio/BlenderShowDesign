"""Write the asset library: a .blend per category and brand, the catalog file and the index."""

import io
import json
import uuid
from contextlib import redirect_stdout
from dataclasses import dataclass
from pathlib import Path

import bpy

from ..geometry import Generated, generate, has_generator, size_errors
from ..geometry.mesh import MeshData, digest, merge
from ..model import Catalog, Problem, Product
from ..props import INDEX_FILENAME, INDEX_SCHEMA, build_props
from ..validate import validate

CATALOG_NAMESPACE = uuid.UUID("b11069b6-7bad-4647-9b9c-d8add338c693")
CATALOG_FILENAME = "blender_assets.cats.txt"
AUTHOR = "BlenderShowDesign contributors"
LICENSE = "CC0-1.0"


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


def catalog_uuid(path: str) -> str:
    """The ID of the asset catalog at `path`, the same in every build."""
    return str(uuid.uuid5(CATALOG_NAMESPACE, path))


def build_library(catalog: Catalog, out_dir: Path, *, release: bool, library_version: str,
                  thumb_dir: Path | None = None) -> BuildReport:
    """Build the library of `catalog` in `out_dir`; with `release`, of approved products only.

    This replaces the open Blender scene and resets the preferences.
    Nothing is written if the catalog or any model has a problem.
    """
    # The generators rely on a valid catalog, so this comes first.
    problems = validate(catalog)
    if any(problem.level == "error" for problem in problems):
        raise BuildError(problems)

    models: list[tuple[Product, Generated]] = []
    skipped: dict[str, str] = {}
    errors: list[Problem] = []
    for product in catalog.products:
        reason = _skip_reason(product, release)
        if reason is not None:
            skipped[product.id] = reason
            continue
        gen = generate(product)
        errors += [Problem("error", product.series.file, product.id, message) for message in size_errors(gen)]
        models.append((product, gen))
    if errors:
        raise BuildError(errors)

    out_dir.mkdir(parents=True, exist_ok=True)
    _remove_previous(out_dir)

    groups: dict[str, list[tuple[Product, Generated]]] = {}
    for product, gen in models:
        file = f"{product.series.category}/{product.series.brand_id}.blend"
        groups.setdefault(file, []).append((product, gen))

    files: list[Path] = []
    entries: dict[str, dict] = {}
    paths: set[str] = set()
    for file, group in sorted(groups.items()):
        bpy.ops.wm.read_factory_settings(use_empty=True)
        bpy.context.preferences.filepaths.save_version = 0
        for product, gen in group:
            path = _catalog_path(product)
            entries[product.id] = {"file": file, **_add_asset(product, gen, path, library_version)}
            parts = path.split("/")
            paths.update("/".join(parts[:depth]) for depth in range(1, len(parts) + 1))
        target = out_dir / file
        target.parent.mkdir(parents=True, exist_ok=True)
        # Blender notes each save on stdout, which belongs to the caller.
        with redirect_stdout(io.StringIO()):
            bpy.ops.wm.save_as_mainfile(filepath=str(target.absolute()), compress=True)
        files.append(target)

    lines = ["VERSION 1"] + [f"{catalog_uuid(p)}:{p}:{p.replace('/', '-')}" for p in sorted(paths)]
    index = {"schema": INDEX_SCHEMA, "library_version": library_version, "products": entries}
    for name, text in (
        (CATALOG_FILENAME, "\n".join(lines) + "\n"),
        (INDEX_FILENAME, json.dumps(index, indent=2, sort_keys=True) + "\n"),
    ):
        (out_dir / name).write_text(text, encoding="utf-8", newline="\n")
        files.append(out_dir / name)

    return BuildReport(files, [product.id for product, _ in models], skipped)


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
    needed += [(name, getattr(series, name)) for name in ("width", "height", "chord_od", "brace_od")]
    return next((f"draft: no {name}" for name, value in needed if not value), None)


def _remove_previous(out_dir: Path) -> None:
    """Delete the files of the build whose index is in `out_dir`, and nothing outside it."""
    index = out_dir / INDEX_FILENAME
    if not index.is_file():
        return
    products = json.loads(index.read_text(encoding="utf-8"))["products"]
    for file in {entry["file"] for entry in products.values()}:
        if file.endswith(".blend") and (out_dir / file).resolve().is_relative_to(out_dir.resolve()):
            (out_dir / file).unlink(missing_ok=True)
    index.unlink()
    (out_dir / CATALOG_FILENAME).unlink(missing_ok=True)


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

    name = f"{series.brand} {series.name} {product.name}"
    obj = bpy.data.objects.new(name, mesh)
    _check_name(obj, name)
    bpy.context.scene.collection.objects.link(obj)
    props = build_props(product, gen, library_version)
    for key, value in props.items():
        obj[key] = value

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
    return mesh


def _check_name(block: bpy.types.ID, name: str) -> None:
    """Blender shortens or renumbers a name it cannot give, which would break the index."""
    if block.name != name:
        raise RuntimeError(f"Blender named {name!r} {block.name!r}")
