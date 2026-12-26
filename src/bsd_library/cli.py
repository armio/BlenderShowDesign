"""The command line: python -m bsd_library <command>."""

import argparse
import urllib.error
import urllib.request
from pathlib import Path

from bsd_library.load import load_catalog
from bsd_library.model import Problem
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
    return parser


def _validate(args: argparse.Namespace) -> int:
    return _report(validate(load_catalog(args.catalog)))


def _check_sources(args: argparse.Namespace) -> int:
    return _report(check_sources(load_catalog(args.catalog), _fetch))


def _report(problems: list[Problem]) -> int:
    """Print one line per problem and return 1 if any of them is an error."""
    for problem in problems:
        print(f"{problem.file}: {problem.id or '-'}: {problem.level}: {problem.message}")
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
