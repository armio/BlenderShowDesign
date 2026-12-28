"""The coverage page and the command that writes it."""

import dataclasses
import tomllib
from pathlib import Path

import pytest

from bsd_library.cli import main
from bsd_library.coverage import load_rankings, render_coverage
from bsd_library.load import load_catalog
from bsd_library.model import Catalog

RANK = {"truss": {"title": "Truss", "brands": ["Test Brand", "Third Brand"]}}
ROOT = Path(__file__).parent.parent


def test_coverage_counts(fixture_catalog):
    md = render_coverage(fixture_catalog, RANK)
    assert "| 1 | Test Brand | 2 | 2 | 1 | 1 |" in md and "| 2 | Third Brand | not started |" in md
    assert "| - | Other Brand | 1 | 1 | 0 | 0 |" in md
    assert "test.box.c3" in md and "waiting for the second check" in md and "brace_panels" in md


def test_check_mode(tmp_path, fixtures_dir):
    out = str(tmp_path / "coverage.md"); args = ["coverage", "--catalog", str(fixtures_dir), "--out", out]
    assert main(args) == 0 and main(args + ["--check"]) == 0
    (tmp_path / "coverage.md").write_text("edited")
    assert main(args + ["--check"]) == 1 and (tmp_path / "coverage.md").read_text() == "edited"


def _with_series(catalog, ident, **changes):
    """The catalog with one series, and the series of its products, changed."""
    series = {s.id: dataclasses.replace(s, **changes) if s.id == ident else s for s in catalog.series}
    products = tuple(dataclasses.replace(p, series=series[p.series.id]) for p in catalog.products)
    return dataclasses.replace(catalog, series=tuple(series.values()), products=products)


def test_fixture_rankings_are_the_ones_tested_with(fixtures_dir):
    assert load_rankings(fixtures_dir / "rankings.toml") == RANK


def test_real_rankings():
    rankings = load_rankings(ROOT / "catalog" / "rankings.toml")
    assert list(rankings) == ["truss", "hoists", "staging", "lighting", "led", "loudspeakers"]
    spec = (ROOT / "docs/superpowers/specs/2026-12-26-gear-library-design.md").read_text(encoding="utf-8")
    for table in rankings.values():
        row = next(line for line in spec.splitlines() if line.startswith(f"| {table['title']} |"))
        cell = row.split("|")[2].strip()
        for note in (" (Lodestar, Prostar)", " (with High End Systems)"):
            cell = cell.replace(note, "")
        assert table["brands"] == cell.split(", ")


def test_categories_in_rankings_order_and_brands_counted_per_category(fixture_catalog):
    rankings = {"staging": {"title": "Staging decks", "brands": ["Test Brand"]}, **RANK}
    md = render_coverage(fixture_catalog, rankings)
    staging, truss = md.split("## Truss")
    assert "## Staging decks" in staging
    assert "| 1 | Test Brand | not started |" in staging and "Other Brand" not in staging
    assert "| 1 | Test Brand | 2 | 2 | 1 | 1 |" in truss


def test_lists_sit_under_their_brand_with_products_by_id(fixture_catalog):
    products = tuple(dataclasses.replace(p, status="draft", status_reason=None,
                                         not_published=("power",) if p.id == "test.box.1000" else ())
                     for p in reversed(fixture_catalog.products))
    md = render_coverage(dataclasses.replace(fixture_catalog, products=products), RANK)
    assert "### Third Brand" not in md
    test_brand, other_brand = md.split("### Test Brand")[1].split("### Other Brand")
    drafts, unpublished = test_brand.split("Not published by the maker:")
    unpublished, unused = unpublished.split("Published by the maker but not recorded:")
    assert unused.strip() == "- none"
    found = [line for line in drafts.splitlines() if line.startswith("- ")]
    assert found == [f"- `{ident}`: no reason given"
                     for ident in ("test.box.1000", "test.box.3000", "test.box.c3", "test.boxb.2000")]
    assert [line for line in unpublished.splitlines() if line.startswith("- ")] == [
        "- `test.box`: brace_panels", "- `test.box.1000`: power", "- `test.boxb`: brace_panels"]
    assert "other." not in test_brand and "`other.box`: brace_panels" in other_brand


def test_what_is_printed_but_not_recorded_has_a_block_of_its_own(fixture_catalog):
    listed = {"test.box.c3": ("size",), "test.box.1000": ("power", "weight")}
    products = tuple(dataclasses.replace(p, not_recorded=listed.get(p.id, ())) for p in fixture_catalog.products[::-1])
    md = render_coverage(dataclasses.replace(fixture_catalog, products=products), RANK)
    test_brand, other_brand = md.split("### Test Brand")[1].split("### Other Brand")
    before, block = test_brand.split("Published by the maker but not recorded:")
    assert block.split("\n## ")[0].strip() == "- `test.box.1000`: power, weight\n- `test.box.c3`: size"
    unpublished = before.split("Not published by the maker:")[1]
    assert "size" not in unpublished and "test.box.c3" not in unpublished
    assert other_brand.strip().endswith("Published by the maker but not recorded:\n\n- none")


def test_a_started_brand_with_nothing_to_list_says_none(fixture_catalog):
    md = render_coverage(fixture_catalog, RANK)
    assert "Draft products:\n\n- none" in md.split("### Other Brand")[1]


def test_unranked_brands_follow_by_name(fixture_catalog):
    catalog = _with_series(fixture_catalog, "test.boxb", brand="Another Brand")
    md = render_coverage(catalog, {"truss": {"title": "Truss", "brands": ["Third Brand"]}})
    rows = [line.split("|")[2].strip() for line in md.splitlines() if line.startswith(("| - ", "| 1 "))]
    assert rows == ["Third Brand", "Another Brand", "Other Brand", "Test Brand"]


def test_table_text_is_escaped_and_kept_on_one_line(fixture_catalog):
    catalog = _with_series(fixture_catalog, "other.box", brand="Pipe|\nBrand")
    products = tuple(dataclasses.replace(p, status_reason="first\r\nsecond") for p in catalog.products)
    md = render_coverage(dataclasses.replace(catalog, products=products), RANK)
    assert "| - | Pipe\\| Brand | 1 | 1 | 0 | 0 |" in md
    assert "first second" in md


def test_page_does_not_depend_on_load_order_and_ends_with_one_newline(fixture_catalog):
    md = render_coverage(fixture_catalog, RANK)
    turned = dataclasses.replace(fixture_catalog, series=fixture_catalog.series[::-1],
                                 products=fixture_catalog.products[::-1])
    assert render_coverage(turned, RANK) == md
    assert md.endswith("\n") and not md.endswith("\n\n")


def test_nothing_and_none_do_not_raise(fixture_catalog):
    empty = Catalog((), (), (), {})
    assert "| 1 | Test Brand | not started |" in render_coverage(empty, RANK)
    assert render_coverage(empty, {}).endswith("\n")
    damaged = _with_series(fixture_catalog, "test.box", id=None, brand=None, not_published=None)
    damaged = _with_series(damaged, "other.box", category=None)
    products = tuple(dataclasses.replace(p, status=None, status_reason=None, not_published=None, not_recorded=None)
                     for p in damaged.products)
    md = render_coverage(dataclasses.replace(damaged, products=products), RANK)
    assert "| 1 | Test Brand | 1 | 0 | 0 | 0 |" in md and "Other Brand" not in md


def _args(catalog, out, *more):
    return ["coverage", "--catalog", str(catalog), "--out", str(out), *more]


def test_a_complete_draft_with_a_blank_reason_is_listed_without_one(mutate, tmp_path):
    catalog = tmp_path / "catalog"
    mutate(catalog, ("truss/test/box.toml", 'status_reason = "waiting for the second check"', 'status_reason = "   "'))
    out = tmp_path / "coverage.md"
    assert main(_args(catalog, out)) == 0
    assert "- `test.box.c3`: no reason given" in out.read_text(encoding="utf-8").splitlines()


def test_writes_utf8_with_newlines_and_accepts_windows_endings(tmp_path, fixtures_dir):
    out = tmp_path / "new" / "coverage.md"
    assert main(_args(fixtures_dir, out)) == 0
    written = out.read_bytes()
    page = render_coverage(load_catalog(fixtures_dir), load_rankings(fixtures_dir / "rankings.toml"))
    assert written == page.encode("utf-8") and b"\r" not in written
    out.write_bytes(written.replace(b"\n", b"\r\n"))
    assert main(_args(fixtures_dir, out, "--check")) == 0


def test_check_says_what_differs(tmp_path, fixtures_dir, capsys):
    out = tmp_path / "coverage.md"
    assert main(_args(fixtures_dir, out, "--check")) == 1
    assert capsys.readouterr().out == f"{out}: -: error: no such file, so it differs from the generated page\n"
    assert not out.exists()
    out.write_bytes(b"\xff")
    assert main(_args(fixtures_dir, out, "--check")) == 1
    assert capsys.readouterr().out == f"{out}: -: error: differs from the generated page\n"
    main(_args(fixtures_dir, out))
    capsys.readouterr()
    assert main(_args(fixtures_dir, out, "--check")) == 0
    assert capsys.readouterr().out == ""


@pytest.mark.parametrize("content", [
    None,
    b"[truss",
    b"\xff",
    b"truss = 1",
    b"[truss]\nbrands = []",
    b"[truss]\ntitle = 'Truss'",
    b"[truss]\ntitle = 'Truss'\nbrands = 'Test Brand'",
    b"[truss]\ntitle = 'Truss'\nbrands = [1]",
])
def test_bad_rankings_are_one_error_line(tmp_path, fixtures_dir, mutate, capsys, content):
    catalog = tmp_path / "catalog"
    mutate(catalog)
    rankings = catalog / "rankings.toml"
    rankings.unlink()
    if content is not None:
        rankings.write_bytes(content)
    out = tmp_path / "coverage.md"
    assert main(_args(catalog, out)) == 1
    lines = capsys.readouterr().out.splitlines()
    assert len(lines) == 1 and lines[0].startswith(f"{rankings}: -: error: cannot read the rankings: ")
    assert not out.exists()


def test_out_that_is_a_folder_is_refused_first(tmp_path, capsys):
    assert main(_args(tmp_path / "absent", tmp_path)) == 1
    assert capsys.readouterr().out == f"{tmp_path}: -: error: --out is a folder, not a file\n"


def test_missing_catalog_folder_writes_nothing(tmp_path):
    out = tmp_path / "coverage.md"
    assert main(_args(tmp_path / "absent", out)) == 1 and not out.exists()


@pytest.mark.parametrize("old, new, said", [
    ("schema = 1", "schema = = 1", "cannot read the file"),
    ('status = "approved"', 'status = "aproved"', "status 'aproved' is not one of"),
    ('status = "approved"', "status = 1", "status"),
    ('not_published = ["brace_panels"]', 'not_published = "brace_panels"', "not_published"),
])
@pytest.mark.parametrize("check", [(), ("--check",)])
def test_a_catalog_with_errors_is_reported_and_no_page_is_made(tmp_path, mutate, capsys, old, new, said, check):
    catalog = tmp_path / "catalog"
    mutate(catalog, ("truss/other/box.toml", old, new))
    out = tmp_path / "coverage.md"
    out.write_text("as it was")
    assert main(_args(catalog, out, *check)) == 1
    printed = capsys.readouterr().out
    assert ": error: " in printed and said in printed and "wrote" not in printed
    assert "differs" not in printed and out.read_text() == "as it was"
