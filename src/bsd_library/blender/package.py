"""Make the two downloads: the add-on as an extension zip and the library as a zip to unpack."""

import os
import shutil
import subprocess
import sys
import tempfile
import tomllib
import zipfile
from pathlib import Path

import bpy

from ..model import Catalog
from .build import BuildReport, build_library

# The repository, which holds the add-on and the documents beside this source tree.
ROOT = Path(__file__).resolve().parents[3]
_ADDON = "addon/bsd_gear"
# Where each document of the library zip comes from in the repository, by its name in the zip.
_DOCUMENTS = {
    "NOTICE.md": "NOTICE.md",
    "LICENSES/CC0-1.0.txt": "LICENSES/CC0-1.0.txt",
    "INSTALL.txt": "docs/install.md",
}


class PackageError(Exception):
    """A download cannot be made. `path` is what it failed on."""

    def __init__(self, path: Path, message: str) -> None:
        super().__init__(f"{path}: {message}")
        self.path = path
        self.message = message


def extension_tool() -> Path:
    """The extension tool that comes with `bpy`."""
    return _found(Path(bpy.utils.resource_path("LOCAL")) / "scripts/addons_core/bl_pkg/cli/blender_ext.py")


def project_version() -> str:
    """The version of the library, as the repository gives it now."""
    project = _found(ROOT / "pyproject.toml").read_text(encoding="utf-8")
    return tomllib.loads(project)["project"]["version"]


def build_extension(out_dir: Path, library_version: str | None = None) -> Path:
    """Validate the add-on and write its extension zip to `out_dir`; return the path of the zip.

    With `library_version`, an add-on of another version raises PackageError and nothing is written.
    """
    tool = extension_tool()
    source = _found(ROOT / _ADDON)
    with tempfile.TemporaryDirectory(prefix="bsd-extension-") as scratch:
        # A copy of what belongs in the zip only, so that nothing lying beside the sources is shipped.
        clean = Path(scratch) / source.name
        _copy_addon(source, clean)
        _run_tool(tool, source, "validate", str(clean))
        manifest = tomllib.loads((clean / "blender_manifest.toml").read_text(encoding="utf-8"))
        if library_version is not None and manifest["version"] != library_version:
            raise PackageError(source / "blender_manifest.toml",
                               f"the add-on is version {manifest['version']} and the library version "
                               f"{library_version}: make them agree")
        # The tool does not create the folder.
        out_dir.mkdir(parents=True, exist_ok=True)
        _run_tool(tool, source, "build", "--source-dir", str(clean), "--output-dir", str(out_dir.absolute()))
    return out_dir / f"{manifest['id']}-{manifest['version']}.zip"


def build_library_zip(catalog: Catalog, out_dir: Path, version: str) -> Path:
    """Write the release library of `catalog`, with the documents, as a zip in `out_dir`; return its path.

    Like `build_library`, this replaces the open Blender scene and resets the preferences,
    and raises BuildError when the catalog cannot be built. A release without products
    raises PackageError. If it raises, an earlier zip of this version is left as it was.
    """
    return package_library(catalog, out_dir, version)[0]


def package_library(catalog: Catalog, out_dir: Path, version: str) -> tuple[Path, BuildReport]:
    """As `build_library_zip`, but also return the report of the build, which names what was left out."""
    documents = {name: _found(ROOT / source) for name, source in _DOCUMENTS.items()}
    with tempfile.TemporaryDirectory(prefix="bsd-package-") as scratch:
        library = Path(scratch) / "library"
        report = build_library(catalog, library, release=True, library_version=version,
                               thumb_dir=Path(scratch) / "thumbs")
        if not report.products:
            raise PackageError(catalog.folder,
                               "nothing to release: no product of the catalog is approved and can be built")
        out_dir.mkdir(parents=True, exist_ok=True)
        archive = out_dir / f"bsd-library-{version}.zip"
        # Written under another name and moved when complete, so that a failure leaves no part of a zip.
        # The folder is inside `out_dir`, so that the move stays on one file system.
        with tempfile.TemporaryDirectory(prefix=".bsd-package-", dir=out_dir) as unfinished:
            partial = Path(unfinished) / archive.name
            with zipfile.ZipFile(partial, "w", zipfile.ZIP_DEFLATED) as zipped:
                for file in report.files:
                    zipped.write(file, file.relative_to(library).as_posix())
                for name, source in documents.items():
                    zipped.write(source, name)
            os.replace(partial, archive)
    return archive, report


def _copy_addon(source: Path, clean: Path) -> None:
    """Copy the add-on's Python files and manifest, and the licence they are under, into `clean`."""
    manifest = _found(source / "blender_manifest.toml")
    licence = _found(ROOT / "LICENSE")
    for file in [manifest, *source.rglob("*.py")]:
        target = clean / file.relative_to(source)
        target.parent.mkdir(parents=True, exist_ok=True)
        shutil.copy(file, target)
    shutil.copy(licence, clean / "LICENSE")


def _found(path: Path) -> Path:
    if not path.exists():
        raise PackageError(path, "not found")
    return path


def _run_tool(tool: Path, source: Path, command: str, *arguments: str) -> None:
    """Run one command of the extension tool; raise PackageError with what it printed if it fails."""
    run = subprocess.run([sys.executable, str(tool), command, *arguments],
                         capture_output=True, text=True, errors="replace")
    if run.returncode:
        output = f"{run.stdout}{run.stderr}".strip()
        raise PackageError(source, f"the extension tool failed to {command} it:\n{output}")
