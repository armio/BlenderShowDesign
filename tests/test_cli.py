"""The command line: exit codes, output lines and its own fetch."""

import urllib.error
import urllib.request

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
    mutate(tmp_path, (BOX, '"44 lbs"', '"45 lbs"'))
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
