"""The command line: exit codes, output lines and its own fetch."""

import io
import subprocess
import sys
import urllib.error
import urllib.request

import pytest

from bsd_library import cli
from bsd_library.cli import main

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


@pytest.mark.parametrize("command", COMMANDS)
def test_a_folder_without_catalog_files_is_a_warning(command, tmp_path, monkeypatch, capsys):
    monkeypatch.setattr(cli, "_fetch", _no_fetch)
    assert main([command, "--catalog", str(tmp_path)]) == 0
    assert capsys.readouterr().out == f"{tmp_path}: -: warning: no catalog files found\n"


@pytest.mark.parametrize("command", COMMANDS)
def test_a_path_one_level_too_deep_is_a_warning(command, fixtures_dir, monkeypatch, capsys):
    monkeypatch.setattr(cli, "_fetch", _no_fetch)
    path = fixtures_dir / "truss"
    assert main([command, "--catalog", str(path)]) == 0
    assert capsys.readouterr().out == f"{path}: -: warning: no catalog files found\n"


def test_check_sources_reports_a_file_it_could_not_read(mutate, tmp_path, monkeypatch, capsys):
    mutate(tmp_path, ("truss/test/boxb.toml", "schema = 1", "schema = 1\n[[["))
    monkeypatch.setattr(cli, "_fetch", lambda url: 200)
    assert main(["check-sources", "--catalog", str(tmp_path)]) == 1
    lines = capsys.readouterr().out.splitlines()
    assert len(lines) == 1
    assert lines[0].startswith("truss/test/boxb.toml: -: error: cannot read the file")


def test_a_character_the_output_cannot_encode_is_escaped(mutate, tmp_path, monkeypatch):
    mutate(tmp_path, ("truss/test/boxb.toml", 'published = "2 m"', 'published = "2\u2033"'))
    written = io.BytesIO()
    stream = io.TextIOWrapper(written, encoding="cp1252")
    monkeypatch.setattr(sys, "stdout", stream)
    assert main(["validate", "--catalog", str(tmp_path)]) == 1
    stream.flush()
    line = b"truss/test/boxb.toml: test.boxb.2000: error: length: cannot read the figure '2\\u2033'"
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
