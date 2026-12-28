"""The command line: python -m bsd_library <command>."""

import argparse
import dataclasses
import queue
import sys
import tempfile
import threading
import urllib.error
import urllib.request
from importlib.metadata import version
from pathlib import Path

from bsd_library.approval import ApprovalError, record
from bsd_library.contact_sheet import render_contact_sheet
from bsd_library.coverage import load_rankings, render_coverage
from bsd_library.geometry import generate
from bsd_library.load import APPROVED_FILENAME, RANKINGS_FILENAME, load_catalog
from bsd_library.model import Catalog, Problem
from bsd_library.validate import check_sources, validate

_CLIENT = "bsd-library-check"
# How long one read of an answer may take, and how long the whole request.
_TIMEOUT_S = 30
_DEADLINE_S = 60


def main(argv: list[str]) -> int:
    """Run one command and return its exit code."""
    args = _parser().parse_args(argv)
    return args.handler(args)


def _parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(prog="bsd_library")
    commands = parser.add_subparsers(required=True, metavar="command")
    catalog = argparse.ArgumentParser(add_help=False)
    catalog.add_argument("--catalog", type=Path, default=Path("catalog"), metavar="DIR",
                         help="catalog folder (default: %(default)s)")

    def add(name: str, handler, summary: str) -> argparse.ArgumentParser:
        command = commands.add_parser(name, parents=[catalog], help=summary)
        command.set_defaults(handler=handler)
        return command

    add("validate", _validate, "check every catalog entry")
    add("check-sources", _check_sources, "check that every source address still answers")
    add("approve", _approve, "record what the owner has approved")
    build = add("build", _build, "build the Blender asset library")
    build.add_argument("--out", type=Path, required=True, metavar="DIR", help="folder to write the library to")
    build.add_argument("--release", action="store_true", help="build approved products only")
    build.add_argument("--thumbs", type=Path, metavar="DIR", help="folder for thumbnails (default: render none)")
    sheet = add("contact-sheet", _contact_sheet, "draw a page of every product of each series, to check them")
    sheet.add_argument("--out", type=Path, required=True, metavar="DIR", help="folder to write the pages to")
    sheet.add_argument("--series", metavar="ID", help="draw this series only")
    coverage = add("coverage", _coverage, "write the page of what each brand has and lacks")
    coverage.add_argument("--out", type=Path, required=True, metavar="FILE", help="Markdown file to write")
    coverage.add_argument("--check", action="store_true", help="write nothing; fail if the file is out of date")
    package = add("package", _package, "zip the add-on and the release library for download")
    package.add_argument("--out", type=Path, required=True, metavar="DIR", help="folder to write the zips to")
    return parser


def _load(root: Path) -> Catalog | None:
    """Load the catalog for a command and print its warnings; a command then reports only errors.

    If there is no such folder, report that and return None.
    """
    if not root.is_dir():
        _report([Problem("error", str(root), None, "catalog folder not found")])
        return None
    catalog = load_catalog(root)
    if not (catalog.series or catalog.products or catalog.problems):
        _report([Problem("warning", str(root), None, "no catalog files found")])
    _report([problem for problem in validate(catalog) if problem.level == "warning"])
    return catalog


def _errors(problems: list[Problem]) -> list[Problem]:
    return [problem for problem in problems if problem.level == "error"]


def _validate(args: argparse.Namespace) -> int:
    catalog = _load(args.catalog)
    if catalog is None:
        return 1
    return _report(_errors(validate(catalog)))


def _check_sources(args: argparse.Namespace) -> int:
    catalog = _load(args.catalog)
    if catalog is None:
        return 1
    return _report([*catalog.problems, *check_sources(catalog, _fetch)])


def _approve(args: argparse.Namespace) -> int:
    catalog = _load(args.catalog)
    if catalog is None:
        return 1
    # An approved product that is not recorded yet is what this command is for.
    errors = _errors(validate(catalog, require_record=False))
    if errors:
        return _report(errors)
    path = str(args.catalog / APPROVED_FILENAME)
    try:
        recorded = record(catalog, args.catalog)
    except ApprovalError as error:
        return _report([Problem("error", path, error.id, error.message)])
    except OSError as error:
        return _report([Problem("error", path, None, f"cannot write the file: {error.strerror or error}")])
    revs = {product.id: product.rev for product in catalog.products}
    for ident in recorded:
        print(f"recorded {ident} at revision {revs[ident]}")
    if not recorded:
        print("nothing to record")
    return 0


def _file_as_folder(option: str, path: Path | None) -> Problem | None:
    """The error of an output folder that is a file, so that it is found before any work is done."""
    if path is None or not path.exists() or path.is_dir():
        return None
    return Problem("error", str(path), None, f"{option} is a file, not a folder")


def _check_out(path: Path, *, folder: bool) -> Problem | None:
    """Check --out before loading the catalog or starting Blender."""
    if not folder and path.is_dir():
        return Problem("error", str(path), None, "--out is a folder, not a file")
    # Missing parents can be created if the first existing one is a folder.
    for parent in path.parents:
        if parent.is_dir():
            break
        if parent.exists():
            return Problem("error", str(path), None, f"--out needs a folder at {parent}, which is a file")
    return _file_as_folder("--out", path) if folder else None


def _build(args: argparse.Namespace) -> int:
    taken = [_check_out(args.out, folder=True), _file_as_folder("--thumbs", args.thumbs)]
    if any(taken):
        return _report([problem for problem in taken if problem])
    catalog = _load(args.catalog)
    if catalog is None:
        return 1
    # Imported here so that the other commands work where Blender is not installed.
    from bsd_library.blender.build import BuildError, build_library

    try:
        report = build_library(catalog, args.out, release=args.release,
                               library_version=version("bsd-library"), thumb_dir=args.thumbs)
    except BuildError as error:
        return _report(_errors(error.problems))
    for ident in report.products:
        print(f"built {ident}")
    _print_skipped(report.skipped)
    return 0


def _print_skipped(skipped: dict[str, str]) -> None:
    for ident, reason in skipped.items():
        print(f"skipped {ident}: {reason}")


def _contact_sheet(args: argparse.Namespace) -> int:
    taken = _check_out(args.out, folder=True)
    if taken:
        return _report([taken])
    catalog = _load(args.catalog)
    if catalog is None:
        return 1
    series = [s for s in catalog.series if args.series is None or s.id == args.series]
    if args.series is not None:
        if not series:
            return _report([Problem("error", str(args.catalog), args.series, "no series with this ID")])
        products = tuple(p for p in catalog.products if p.series.id == args.series)
        # The record is narrowed with them: the other series' products are not missing from the catalog.
        others = {p.id for p in catalog.products if p.series.id != args.series}
        approved = {ident: entry for ident, entry in catalog.approved.items() if ident not in others}
        catalog = dataclasses.replace(catalog, products=products, approved=approved)
    # Imported here so that the other commands work where Blender is not installed.
    from bsd_library.blender.build import BuildError, build_library

    with tempfile.TemporaryDirectory(prefix="bsd-sheet-") as scratch:
        thumb_dir = Path(scratch) / "thumbs"
        built: list[str] = []
        # A series without products gets a sheet of its header, but the build refuses to build nothing.
        if catalog.products or not series:
            # The library is of no use here; building it is what checks the catalog and renders.
            try:
                report = build_library(catalog, Path(scratch) / "library", release=False,
                                       library_version=version("bsd-library"), thumb_dir=thumb_dir)
            except BuildError as error:
                return _report(_errors(error.problems))
            built = report.products
            _print_skipped(report.skipped)
        else:
            errors = _errors(validate(catalog))
            if errors:
                return _report(errors)
        generated = {p.id: generate(p) for p in catalog.products if p.id in built}
        thumbs = {ident: thumb_dir / f"{ident}.png" for ident in built}
        for one in series:
            products = [p for p in catalog.products if p.series.file == one.file]
            path = args.out / one.category / one.brand_id / f"{Path(one.file).stem}.svg"
            path.parent.mkdir(parents=True, exist_ok=True)
            text = render_contact_sheet(one, products, generated, thumbs)
            path.write_text(text, encoding="utf-8", newline="\n")
            print(f"wrote {path}")
    return 0


def _coverage(args: argparse.Namespace) -> int:
    if taken := _check_out(args.out, folder=False):
        return _report([taken])
    catalog = _load(args.catalog)
    if catalog is None:
        return 1
    # A file or a field that could not be read would leave the page short without saying so.
    errors = _errors(validate(catalog))
    if errors:
        return _report(errors)
    path = args.catalog / RANKINGS_FILENAME
    try:
        rankings = load_rankings(path)
    except (OSError, ValueError, RecursionError) as error:
        return _report([Problem("error", str(path), None, f"cannot read the rankings: {error}")])
    unplaced = [
        Problem("error", series.file, series.id, f"category {series.category!r} has no table in "
                f"{RANKINGS_FILENAME}, so the series would be left off the page")
        for series in catalog.series if series.category not in rankings
    ]
    if unplaced:
        return _report(unplaced)
    page = render_coverage(catalog, rankings)
    if not args.check:
        args.out.parent.mkdir(parents=True, exist_ok=True)
        args.out.write_text(page, encoding="utf-8", newline="\n")
        print(f"wrote {args.out}")
        return 0
    if not args.out.exists():
        message = "no such file, so it differs from the generated page"
    # Universal newlines: a checkout that turned the line endings into \r\n still matches.
    elif args.out.read_text(encoding="utf-8", errors="replace") != page:
        message = "differs from the generated page"
    else:
        return 0
    return _report([Problem("error", str(args.out), None, message)])


def _package(args: argparse.Namespace) -> int:
    taken = _file_as_folder("--out", args.out)
    if taken:
        return _report([taken])
    catalog = _load(args.catalog)
    if catalog is None:
        return 1
    # Imported here so that the other commands work where Blender is not installed.
    from bsd_library.blender.build import BuildError
    from bsd_library.blender.package import PackageError, build_extension, package_library, project_version

    try:
        library_version = project_version()
        print(f"wrote {build_extension(args.out, library_version)}")
        library, report = package_library(catalog, args.out, library_version)
        _print_skipped(report.skipped)
        print(f"wrote {library}")
    except BuildError as error:
        return _report(_errors(error.problems))
    except PackageError as error:
        return _report([Problem("error", str(error.path), None, line) for line in error.message.splitlines()])
    except OSError as error:
        return _report([Problem("error", str(args.out), None, f"cannot write the zips: {error.strerror or error}")])
    return 0


def _report(problems: list[Problem]) -> int:
    """Print one line per problem and return 1 if any of them is an error.

    A character that the output's encoding lacks is written escaped.
    """
    encoding = sys.stdout.encoding or "utf-8"
    for problem in problems:
        line = f"{problem.file}: {problem.id or '-'}: {problem.level}: {problem.message}"
        print(line.encode(encoding, "backslashreplace").decode(encoding))
    return int(any(problem.level == "error" for problem in problems))


def _fetch(url: str) -> int:
    """GET an address and return the status it ends at, giving up on the whole request in the end.

    The socket's own limit is on each read, so an answer that comes in drips would never reach it.
    """
    outcome: queue.SimpleQueue = queue.SimpleQueue()

    def ask() -> None:
        try:
            outcome.put((_status(url), None))
        except Exception as error:
            outcome.put((None, error))

    # A daemon, so that a request given up on does not keep the command from ending.
    threading.Thread(target=ask, daemon=True).start()
    try:
        status, error = outcome.get(timeout=_DEADLINE_S)
    except queue.Empty:
        raise TimeoutError(f"no answer within {_DEADLINE_S} s") from None
    if error is not None:
        raise error
    return status


def _status(url: str) -> int:
    """GET an address and return the status it ends at, naming only this client."""
    request = urllib.request.Request(url, headers={"User-Agent": _CLIENT})
    try:
        with urllib.request.urlopen(request, timeout=_TIMEOUT_S) as response:
            return response.status
    except urllib.error.HTTPError as error:
        with error:
            return error.code
