"""The command line: exit codes, output lines and its own fetch."""

import io
import json
import subprocess
import sys
import threading
import urllib.error
import urllib.request

import pytest

from bsd_library import cli
from bsd_library.approval import fingerprint
from bsd_library.cli import main
from bsd_library.load import load_catalog

BOX = "truss/test/box.toml"
DUPLICATE = (BOX, 'id = "test.box.1000"', 'id = "test.box.3000"')


def test_validate_passes_the_fixture(fixtures_dir):
    assert main(["validate", "--catalog", str(fixtures_dir)]) == 0


def test_validate_reports_a_duplicated_id(mutate, tmp_path, capsys):
    mutate(tmp_path, DUPLICATE)
    assert main(["validate", "--catalog", str(tmp_path)]) == 1
    out = capsys.readouterr().out
    assert "truss/test/box.toml: test.box.3000: error: " in out


def test_validate_passes_with_only_a_warning(mutate, tmp_path, capsys):
    # No longer approved, and at a new revision: an approved record may not change.
    mutate(tmp_path, (BOX, '"44 lbs"', '"45 lbs"'), (BOX, "rev = 1", "rev = 2"),
           (BOX, 'status = "approved"', 'status = "checked"'))
    assert main(["validate", "--catalog", str(tmp_path)]) == 0
    assert "test.box.3000: warning: " in capsys.readouterr().out


def test_catalog_defaults_to_the_catalog_folder(mutate, tmp_path, monkeypatch):
    mutate(tmp_path / "catalog", DUPLICATE)
    monkeypatch.chdir(tmp_path)
    assert main(["validate"]) == 1


def test_check_sources_command(fixtures_dir, monkeypatch, capsys):
    monkeypatch.setattr(cli, "_fetch", lambda url: 404)
    assert main(["check-sources", "--catalog", str(fixtures_dir)]) == 1
    lines = capsys.readouterr().out.splitlines()
    assert len(lines) == 3 and all(": error: " in line and "404" in line for line in lines)


COMMANDS = ["validate", "check-sources"]


def _no_fetch(url):
    raise AssertionError(f"fetched {url}")


@pytest.mark.parametrize("command", COMMANDS)
@pytest.mark.parametrize("name", ["absent", "a-file"])
def test_a_catalog_path_that_is_not_a_folder_is_an_error(command, name, tmp_path, monkeypatch, capsys):
    (tmp_path / "a-file").write_text("", encoding="utf-8")
    monkeypatch.setattr(cli, "_fetch", _no_fetch)
    path = tmp_path / name
    assert main([command, "--catalog", str(path)]) == 1
    assert capsys.readouterr().out == f"{path}: -: error: catalog folder not found\n"


@pytest.mark.parametrize("command", ["build", "contact-sheet", "coverage"])
@pytest.mark.parametrize("name", ["out", "sub/out"])
def test_a_file_in_the_output_path_is_reported_before_any_work(command, name, tmp_path, fixtures_dir, capsys):
    taken = tmp_path / "taken"
    taken.write_text("mine", encoding="utf-8")
    out = taken / name
    assert main([command, "--catalog", str(fixtures_dir), "--out", str(out)]) == 1
    assert capsys.readouterr().out == f"{out}: -: error: --out needs a folder at {taken}, which is a file\n"
    assert taken.read_text(encoding="utf-8") == "mine"


@pytest.mark.parametrize("command", COMMANDS)
def test_a_folder_without_catalog_files_is_a_warning(command, tmp_path, monkeypatch, capsys):
    monkeypatch.setattr(cli, "_fetch", _no_fetch)
    assert main([command, "--catalog", str(tmp_path)]) == 0
    assert capsys.readouterr().out == f"{tmp_path}: -: warning: no catalog files found\n"


@pytest.mark.parametrize("command", COMMANDS)
def test_a_path_one_level_too_deep_names_the_files_not_loaded(command, fixtures_dir, monkeypatch, capsys):
    monkeypatch.setattr(cli, "_fetch", _no_fetch)
    path = fixtures_dir / "truss"
    assert main([command, "--catalog", str(path)]) == 1
    message = "not loaded: a series file belongs at <category>/<brand_id>/<name>.toml"
    assert capsys.readouterr().out.splitlines() == [
        f"{name}: -: error: {message}" for name in ("other/box.toml", "test/box.toml", "test/boxb.toml")]


def test_check_sources_reports_a_file_it_could_not_read(mutate, tmp_path, monkeypatch, capsys):
    mutate(tmp_path, ("truss/test/boxb.toml", "schema = 1", "schema = 1\n[[["))
    monkeypatch.setattr(cli, "_fetch", lambda url: 200)
    assert main(["check-sources", "--catalog", str(tmp_path)]) == 1
    lines = capsys.readouterr().out.splitlines()
    assert len(lines) == 1
    assert lines[0].startswith("truss/test/boxb.toml: -: error: cannot read the file")


def test_a_character_the_output_cannot_encode_is_escaped(mutate, tmp_path, monkeypatch):
    mutate(tmp_path, ("truss/test/boxb.toml", 'published = "2 m"', 'published = "2\u2034"'))
    written = io.BytesIO()
    stream = io.TextIOWrapper(written, encoding="cp1252")
    monkeypatch.setattr(sys, "stdout", stream)
    assert main(["validate", "--catalog", str(tmp_path)]) == 1
    stream.flush()
    line = b"truss/test/boxb.toml: test.boxb.2000: error: length: cannot read the figure '2\\u2034'"
    assert line in written.getvalue().splitlines()


class _Response:
    status = 200

    def __enter__(self):
        return self

    def __exit__(self, *exc):
        return False


def test_fetch_sends_a_get_naming_only_the_client(monkeypatch):
    sent = []

    def urlopen(request, timeout):
        sent.append(request)
        return _Response()

    monkeypatch.setattr(urllib.request, "urlopen", urlopen)
    assert cli._fetch("https://example.invalid/a.pdf") == 200
    assert sent[0].get_method() == "GET"
    assert sent[0].header_items() == [("User-agent", "bsd-library-check")]


def test_fetch_returns_the_code_of_an_http_error(monkeypatch):
    def urlopen(request, timeout):
        raise urllib.error.HTTPError(request.full_url, 403, "Forbidden", None, None)

    monkeypatch.setattr(urllib.request, "urlopen", urlopen)
    assert cli._fetch("https://example.invalid/a.pdf") == 403


def test_importing_the_command_line_does_not_import_blender():
    code = "import sys, bsd_library.cli; assert not {'bpy', 'bsd_library.blender'} & set(sys.modules)"
    subprocess.run([sys.executable, "-c", code], check=True)


BOXB = "truss/test/boxb.toml"
WARNING = (f"{BOXB}: test.boxb: warning: "
           "no load_document recorded and load_document is not listed in not_published")


def _warned(mutate, root, *edits):
    """A copy of the fixture with one warning, whose approved products count as approved."""
    catalog = mutate(root, (BOXB, 'load_document = { source = "ds", page = "2" }', ""), *edits)
    entries = {p.id: {"rev": p.rev, "fingerprint": fingerprint(p)} for p in catalog.products
               if p.status == "approved"}
    (root / "approved.json").write_text(json.dumps(entries), encoding="utf-8")
    return load_catalog(root)


@pytest.mark.parametrize("command,more", [
    ("validate", []), ("check-sources", []), ("approve", []), ("coverage", ["--out", "page.md"]),
])
def test_a_command_prints_the_warnings_and_goes_on(mutate, tmp_path, monkeypatch, capsys, command, more):
    _warned(mutate, tmp_path / "cat")
    monkeypatch.chdir(tmp_path)
    monkeypatch.setattr(cli, "_fetch", lambda url: 200)
    assert main([command, "--catalog", str(tmp_path / "cat"), *more]) == 0
    lines = capsys.readouterr().out.splitlines()
    assert lines[0] == WARNING and sum("warning:" in line for line in lines) == 1


@pytest.mark.parametrize("command,more", [("approve", []), ("coverage", ["--out", "page.md"])])
def test_the_warnings_are_printed_once_beside_the_errors(mutate, tmp_path, monkeypatch, capsys, command, more):
    _warned(mutate, tmp_path / "cat", (BOXB, "rev = 1", "rev = 0"))
    monkeypatch.chdir(tmp_path)
    assert main([command, "--catalog", str(tmp_path / "cat"), *more]) == 1
    lines = capsys.readouterr().out.splitlines()
    assert lines.count(WARNING) == 1 and f"{BOXB}: test.boxb.2000: error: rev is below 1" in lines


@pytest.mark.parametrize("check", [[], ["--check"]])
def test_a_series_whose_category_has_no_table_stops_the_coverage_page(mutate, tmp_path, capsys, check):
    mutate(tmp_path / "cat")
    (tmp_path / "cat" / "rankings.toml").write_text('[staging]\ntitle = "Staging"\nbrands = []\n', encoding="utf-8")
    out = tmp_path / "coverage.md"
    out.write_text("as it was", encoding="utf-8")
    assert main(["coverage", "--catalog", str(tmp_path / "cat"), "--out", str(out), *check]) == 1
    message = "category 'truss' has no table in rankings.toml, so the series would be left off the page"
    assert capsys.readouterr().out.splitlines() == [
        f"truss/{file}.toml: {ident}: error: {message}"
        for file, ident in (("other/box", "other.box"), ("test/box", "test.box"), ("test/boxb", "test.boxb"))]
    assert out.read_text(encoding="utf-8") == "as it was"


def test_fetch_gives_up_on_a_request_that_takes_too_long(monkeypatch):
    assert cli._DEADLINE_S == 60
    release = threading.Event()

    def urlopen(request, timeout):
        release.wait(10)
        return _Response()

    monkeypatch.setattr(urllib.request, "urlopen", urlopen)
    monkeypatch.setattr(cli, "_DEADLINE_S", 0.05)
    try:
        with pytest.raises(TimeoutError, match="no answer within 0.05 s"):
            cli._fetch("https://example.invalid/a.pdf")
    finally:
        release.set()


def test_a_source_that_takes_too_long_is_its_own_error(mutate, tmp_path, monkeypatch, capsys):
    mutate(tmp_path)
    release = threading.Event()

    def urlopen(request, timeout):
        if request.full_url.endswith("test-box-b.pdf"):
            release.wait(10)
        return _Response()

    monkeypatch.setattr(urllib.request, "urlopen", urlopen)
    monkeypatch.setattr(cli, "_DEADLINE_S", 0.2)
    try:
        assert main(["check-sources", "--catalog", str(tmp_path)]) == 1
    finally:
        release.set()
    assert capsys.readouterr().out == (f"{BOXB}: test.boxb: error: cannot fetch "
                                       "https://example.invalid/test-box-b.pdf: no answer within 0.2 s\n")


@pytest.mark.parametrize("access,status,level,message", [
    ("registration", 401, "warning", "answers 401: behind a registration, not checked"),
    ("registration", 403, "warning", "answers 403: behind a registration, not checked"),
    ("registration", 404, "error", "status 404 from https://example.invalid/test-box-b.pdf"),
    ("open", 401, "error", "status 401 from https://example.invalid/test-box-b.pdf"),
    ("open", 403, "error", "status 403 from https://example.invalid/test-box-b.pdf"),
])
def test_a_source_behind_a_registration(mutate, tmp_path, monkeypatch, capsys, access, status, level, message):
    mutate(tmp_path, (BOXB, 'access = "open"', f'access = "{access}"'))
    monkeypatch.setattr(cli, "_fetch", lambda url: status if url.endswith("test-box-b.pdf") else 200)
    assert main(["check-sources", "--catalog", str(tmp_path)]) == (level == "error")
    assert capsys.readouterr().out == f"{BOXB}: test.boxb: {level}: {message}\n"


@pytest.mark.parametrize("status", [401, 403])
@pytest.mark.parametrize("registered,public,ident", [(BOX, BOXB, "test.boxb"), (BOXB, BOX, "test.box")])
def test_a_shared_source_must_answer_if_either_series_lists_it_as_open(
    mutate, tmp_path, monkeypatch, capsys, status, registered, public, ident
):
    mutate(tmp_path, (BOXB, "test-box-b.pdf", "test-box-300.pdf"),
           (registered, 'access = "open"', 'access = "registration"'))
    shared = "https://example.invalid/test-box-300.pdf"
    seen = []

    def fetch(url):
        seen.append(url)
        return status if url == shared else 200

    monkeypatch.setattr(cli, "_fetch", fetch)
    assert main(["check-sources", "--catalog", str(tmp_path)]) == 1
    assert capsys.readouterr().out == f"{public}: {ident}: error: status {status} from {shared}\n"
    assert seen.count(shared) == 1
