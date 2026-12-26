"""The command line: python -m bsd_library <command>."""

import argparse
import sys
import urllib.error
import urllib.request
from importlib.metadata import version
from pathlib import Path

from bsd_library.load import load_catalog
from bsd_library.model import Catalog, Problem
from bsd_library.validate import check_sources, validate

_CLIENT = "bsd-library-check"
_TIMEOUT_S = 30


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
    build = add("build", _build, "build the Blender asset library")
    build.add_argument("--out", type=Path, required=True, metavar="DIR", help="folder to write the library to")
    build.add_argument("--release", action="store_true", help="build approved products only")
    build.add_argument("--thumbs", type=Path, metavar="DIR", help="folder for thumbnails (default: render none)")
    return parser


def _load(root: Path) -> Catalog | None:
    """Load the catalog for a command, or report that there is no such folder and return None."""
    if not root.is_dir():
        _report([Problem("error", str(root), None, "catalog folder not found")])
        return None
    catalog = load_catalog(root)
    if not (catalog.series or catalog.products or catalog.problems):
        _report([Problem("warning", str(root), None, "no catalog files found")])
    return catalog


def _validate(args: argparse.Namespace) -> int:
    catalog = _load(args.catalog)
    if catalog is None:
        return 1
    return _report(validate(catalog))


def _check_sources(args: argparse.Namespace) -> int:
    catalog = _load(args.catalog)
    if catalog is None:
        return 1
    return _report([*catalog.problems, *check_sources(catalog, _fetch)])


def _build(args: argparse.Namespace) -> int:
    catalog = _load(args.catalog)
    if catalog is None:
        return 1
    # Imported here so that the other commands work where Blender is not installed.
    from bsd_library.blender.build import BuildError, build_library

    try:
        report = build_library(catalog, args.out, release=args.release,
                               library_version=version("bsd-library"), thumb_dir=args.thumbs)
    except BuildError as error:
        return _report(error.problems)
    for ident in report.products:
        print(f"built {ident}")
    for ident, reason in report.skipped.items():
        print(f"skipped {ident}: {reason}")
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
    """GET an address and return the status it ends at, naming only this client."""
    request = urllib.request.Request(url, headers={"User-Agent": _CLIENT})
    try:
        with urllib.request.urlopen(request, timeout=_TIMEOUT_S) as response:
            return response.status
    except urllib.error.HTTPError as error:
        with error:
            return error.code
