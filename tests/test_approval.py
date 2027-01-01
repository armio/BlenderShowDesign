"""The record of what was approved, and the rules that hold an approved record still."""

import dataclasses
import hashlib
import json
import os

import pytest

from bsd_library.approval import ApprovalError, fingerprint, record
from bsd_library.cli import main
from bsd_library.geometry import generate
from bsd_library.load import load_catalog
from bsd_library.model import Catalog, Product, Quantity, Series, Source
from bsd_library.props import build_props
from bsd_library.validate import validate

BOX = "truss/test/box.toml"
NEW_WEIGHT = (BOX, 'kg = 20.0, published = "20 kg", published_alt = "44 lbs"', 'kg = 21.0, published = "21 kg"')


@pytest.fixture
def product(fixture_catalog):
    return next(p for p in fixture_catalog.products if p.id == "test.box.3000")


def test_fixture_record_matches(fixture_catalog):
    assert sorted(fixture_catalog.approved) == ["other.box.2000", "test.box.3000", "test.boxb.2000"]
    assert [p for p in validate(fixture_catalog) if p.level == "error"] == []

def test_fingerprint_follows_facts_not_status(product, mutate, tmp_path):        # product is test.box.3000
    assert fingerprint(dataclasses.replace(product, status="draft")) == fingerprint(product)
    assert fingerprint(dataclasses.replace(product, weight=None)) != fingerprint(product)
    extra = '[[source]]\nkey = "web"\nurl = "https://example.invalid/page"\ntitle = "Page"\nedition = "2026"\nretrieved = "2026-12-26"\naccess = "open"\n\n[[source]]\nkey = "ds"'
    cat = mutate(tmp_path, (BOX, '[[source]]\nkey = "ds"', extra))                         # a source nothing cites
    assert fingerprint(next(p for p in cat.products if p.id == "test.box.3000")) == fingerprint(product)

def test_a_weight_per_length_is_part_of_the_fingerprint_only_where_there_is_one(product):
    def with_(per_length):
        return dataclasses.replace(product, weight=dataclasses.replace(product.weight, per_length=per_length))

    assert fingerprint(with_(None)) == fingerprint(product)
    assert fingerprint(with_("7 kg/m")) != fingerprint(product)
    assert fingerprint(with_("7 kg/m")) != fingerprint(with_("8 kg/m"))

def test_edit_after_approval_is_an_error(mutate, tmp_path):
    cat = mutate(tmp_path, NEW_WEIGHT)
    assert any("changed since it was approved at revision 1" in p.message and p.id == "test.box.3000" for p in validate(cat))

def test_new_revision_back_in_draft_is_accepted(mutate, tmp_path):
    cat = mutate(tmp_path, NEW_WEIGHT, (BOX, "rev = 1", "rev = 2"),
                 (BOX, 'status = "approved"', 'status = "draft"\nstatus_reason = "weight corrected"'))
    assert [p for p in validate(cat) if p.level == "error"] == []

def test_approved_without_record_is_an_error_until_recorded(mutate, tmp_path):
    cat = mutate(tmp_path, (BOX, 'status = "checked"', 'status = "approved"'))
    assert any("approved but not recorded" in p.message for p in validate(cat))
    assert record(cat, tmp_path) == ["test.box.1000"]
    assert [p for p in validate(load_catalog(tmp_path)) if p.level == "error"] == []

def test_record_refuses_to_overwrite(mutate, tmp_path):
    with pytest.raises(ApprovalError): record(mutate(tmp_path, NEW_WEIGHT), tmp_path)

def test_damaged_record_is_a_problem(mutate, tmp_path):
    mutate(tmp_path); (tmp_path / "approved.json").write_text("{broken")
    cat = load_catalog(tmp_path)
    assert cat.approved == {} and any(p.file == "approved.json" and p.level == "error" for p in cat.problems)


# The fingerprint.

def _box(cat):
    return next(p for p in cat.products if p.id == "test.box.3000")


FACTS = [  # one edit of box.toml that must change the fingerprint of test.box.3000
    ('name = "3 m straight"', 'name = "3 m straight"\ncross_positions = []'),  # explicitly no cross tubes
    ('name = "3 m straight"', 'name = "3 m straight"\ncross_faces = ["top"]'),
    ('part_numbers = ["TB-3000"]', 'part_numbers = ["TB-3001"]'),                      # a product fact
    ('joint_hardware = "4 bolt sets per joint"', 'joint_hardware = "pins"'),           # a series fact
    ('published = "20 kg"', 'published = "20.0 kg"'),                                  # a published figure
    ('edition = "2026-01"', 'edition = "2026-02"'),                                    # of a cited source
    ('finishes = ["natural aluminium", "black"]', 'finishes = ["black", "natural aluminium"]'),
    ('load_document = { source = "ds", page = "2" }', 'load_document = { source = "ds", page = "3" }'),
    ('rev = 1', 'rev = 1\ndiscontinued = true'),
]


@pytest.mark.parametrize("old,new", FACTS)
def test_a_changed_fact_changes_the_fingerprint(product, mutate, tmp_path, old, new):
    assert fingerprint(_box(mutate(tmp_path, (BOX, old, new)))) != fingerprint(product)


NOT_FACTS = [
    ('status = "approved"                           # draft', 'status = "approved"\nstatus_reason = "seen"  # draft'),
    ('rev = 1', 'rev = 1\nmax_load = 500'),                                            # an unknown key
    ('kind = "straight"                             # straight | junction\nname = "3 m straight"',
     'name = "3 m straight"\nkind = "straight"'),                                      # the order of keys
]


@pytest.mark.parametrize("old,new", NOT_FACTS)
def test_what_is_no_fact_leaves_the_fingerprint(product, mutate, tmp_path, old, new):
    assert fingerprint(_box(mutate(tmp_path, (BOX, old, new)))) == fingerprint(product)


def test_the_file_path_is_no_fact(product):
    moved = dataclasses.replace(product, series=dataclasses.replace(product.series, file="elsewhere.toml"))
    assert fingerprint(moved) == fingerprint(product)


WEB = '[[source]]\nkey = "web"\nurl = "https://example.invalid/page"\ntitle = "Page"\nedition = "2026"\n'
DS_END = 'access = "open"                               # open | registration\n'


@pytest.mark.parametrize("cites_web", [
    (BOX, 'published = "20 kg", published_alt = "44 lbs", source = "ds"',
     'published = "20 kg", published_alt = "44 lbs", source = "web"'),
    (BOX, 'load_document = { source = "ds"', 'load_document = { source = "web"'),
    (BOX, 'brace_od   = { mm = 25.0, published = "25 mm", source = "ds"',
     'brace_od   = { mm = 25.0, published = "25 mm", source = "web"'),
])
def test_cited_sources_count_and_their_order_does_not(mutate, tmp_path, cites_web):
    after = (BOX, DS_END, f"{DS_END}\n{WEB}")
    before = (BOX, '[[source]]\nkey = "ds"', f'{WEB}\n[[source]]\nkey = "ds"')
    first = fingerprint(_box(mutate(tmp_path / "first", before, cites_web)))
    last = fingerprint(_box(mutate(tmp_path / "last", after, cites_web)))
    assert first == last
    newer = (BOX, 'edition = "2026"\n', 'edition = "2027"\n')
    assert fingerprint(_box(mutate(tmp_path / "newer", after, cites_web, newer))) != last


def test_a_source_that_nothing_cites_moves_the_asset_and_not_the_fingerprint(fixture_catalog):
    added = Source("aaa", "https://example.invalid/new", "New", "2026", "2026-12-26", "open")

    def both(product, sources):
        product = dataclasses.replace(product, series=dataclasses.replace(product.series, sources=sources))
        return build_props(product, generate(product), "0.1.0"), fingerprint(product)

    assert fixture_catalog.products
    for product in fixture_catalog.products:
        sources = product.series.sources
        props, mark = both(product, sources)
        entries = json.loads(props["bsd_sources"])
        newer = dataclasses.replace(added, title="Newer")
        for source, uncited in ((added, {**sources, "aaa": added}), (added, {"aaa": added, **sources}),
                                (newer, {**sources, "aaa": newer})):
            entry = {name: getattr(source, name) for name in ("title", "edition", "url", "access", "retrieved")}
            now, same = both(product, uncited)
            assert json.loads(now["bsd_sources"]) == [entry, *entries], product.id
            assert {**now, "bsd_sources": props["bsd_sources"]} == props and same == mark, product.id
        changed = {**sources, "ds": dataclasses.replace(sources["ds"], edition="2027-01")}
        now, other = both(product, changed)
        assert now["bsd_sources"] != props["bsd_sources"] and other != mark, product.id

    product = next(p for p in fixture_catalog.products if p.id == "test.box.3000")
    _, mark = both(product, {**product.series.sources, "aaa": added})
    assert mark == fixture_catalog.approved["test.box.3000"]["fingerprint"]


def test_only_an_explicit_end_bend_changes_the_old_fingerprint(product, fixture_catalog):
    old = fixture_catalog.approved[product.id]["fingerprint"]
    assert fingerprint(dataclasses.replace(product, end_bend=False)) == old
    assert fingerprint(dataclasses.replace(product, end_bend=True)) != old


def test_end_fitting_figures_profiles_and_their_sources_affect_only_this_product(product):
    source = Source("fit", "https://example.invalid/fitting", "Fitting", "1", "2026-12-26", "open")
    series = dataclasses.replace(product.series, sources={**product.series.sources, "fit": source})
    plain = dataclasses.replace(product, series=series)
    assert fingerprint(plain) == fingerprint(product)
    fitting = {"pin_hole": dataclasses.replace(series.chord_wall, source="fit"),
               "receiver_inner_profile": ((0, 17), (95, 13))}
    fitted = dataclasses.replace(plain, end_fitting=fitting)
    newer = dataclasses.replace(series, sources={**series.sources, "fit": dataclasses.replace(source, edition="2")})
    assert fingerprint(fitted) != fingerprint(plain)
    assert fingerprint(fitted) != fingerprint(dataclasses.replace(fitted, series=newer))
    assert fingerprint(plain) == fingerprint(dataclasses.replace(plain, series=newer))
    for change in ({"receiver_inner_profile": ((0, 17), (96, 13))},
                   {"pin_hole": dataclasses.replace(fitting["pin_hole"], value=6)}):
        assert fingerprint(fitted) != fingerprint(dataclasses.replace(fitted, end_fitting=fitting | change))


def test_the_order_of_size_tables_does_not_count(product):
    a, b = product.weight, product.length
    one = dataclasses.replace(product, size={"x": a, "y": b})
    other = dataclasses.replace(product, size={"y": b, "x": a})
    assert fingerprint(one) == fingerprint(other) != fingerprint(product)


def test_the_fingerprint_is_the_sha256_of_canonical_json():
    """Pins the form, so that it is the same on every machine: empty values left out, keys sorted, ASCII."""
    sources = {"d": Source("d", "u", "", "", "", ""), "other": Source("other", "v", "", "", "", "")}
    series = Series("s", "", "", "Série", "", "", "", "", "", (), "",
                    Quantity(1.0, "mm", "1 mm", None, "d", None, False, None),
                    None, None, None, None, None, None, None, (), sources, "f.toml")
    product = Product("p", series, "", "", (), None, {}, {}, (), None, None, None, "approved", "why", 1,
                      False, (), None)
    text = ('{"product":{"discontinued":false,"id":"p","rev":1},'
            '"series":{"id":"s","name":"S\\u00e9rie","width":{"estimated":false,"published":"1 mm",'
            '"source":"d","unit":"mm","value":1.0}},'
            '"sources":{"d":{"key":"d","url":"u"}}}')
    assert fingerprint(product) == hashlib.sha256(text.encode("utf-8")).hexdigest()


def test_what_is_listed_as_not_recorded_is_part_of_the_fingerprint(product):
    listed = dataclasses.replace(product, not_recorded=("power",))
    assert fingerprint(listed) != fingerprint(product)


def test_a_product_with_fields_that_could_not_be_read_has_a_fingerprint(product):
    series = dataclasses.replace(product.series, finishes=None, width=None, load_source=None)
    damaged = dataclasses.replace(product, series=series, size=None, extent=None, weight=None, rev=None, name=None)
    assert len(fingerprint(damaged)) == 64


# Reading the record.

def _loaded(tmp_path, content: bytes):
    (tmp_path / "approved.json").write_bytes(content)
    return load_catalog(tmp_path)


def test_no_record_file_is_an_empty_record(tmp_path):
    cat = load_catalog(tmp_path)
    assert cat.approved == {} and cat.problems == ()


def test_a_well_formed_record_is_read_as_it_is(tmp_path):
    cat = _loaded(tmp_path, b'{"test.a.1": {"rev": 1, "fingerprint": "x"}}')
    assert cat.approved == {"test.a.1": {"rev": 1, "fingerprint": "x"}} and cat.problems == ()


def test_a_catalog_made_without_a_record_has_its_own_empty_one():
    one, other = Catalog((), (), (), {}), Catalog((), (), (), {})
    assert one.approved == {} and one.approved is not other.approved


GOOD = '"test.a.1": {"rev": 1, "fingerprint": "x"}'
BAD_RECORDS = [
    b"", b"\xff\xfe", b"[]", b"null", b'"text"', b"[" * 100000,
    *(f'{{{GOOD}, "test.a.2": {entry}}}'.encode() for entry in (
        "1", "null", "[]", "{}", '{"rev": 1}', '{"fingerprint": "x"}',
        '{"rev": true, "fingerprint": "x"}', '{"rev": false, "fingerprint": "x"}',
        '{"rev": 0, "fingerprint": "x"}', '{"rev": -1, "fingerprint": "x"}',
        '{"rev": 1.0, "fingerprint": "x"}', '{"rev": "1", "fingerprint": "x"}',
        '{"rev": 1, "fingerprint": 5}', '{"rev": 1, "fingerprint": null}',
        '{"rev": 1, "fingerprint": "x", "note": "y"}',
    )),
]


@pytest.mark.parametrize("content", BAD_RECORDS, ids=range(len(BAD_RECORDS)))
def test_a_record_of_another_shape_is_one_error_and_empty(tmp_path, content):
    cat = _loaded(tmp_path, content)
    assert cat.approved == {}
    assert [(p.level, p.file, p.id) for p in cat.problems] == [("error", "approved.json", None)]


@pytest.mark.parametrize("content", [
    f'{{{GOOD}, "test.a.2": {{"rev": 1, "fingerprint": "y"}}, {GOOD}}}',
    f'{{{GOOD}, "test.a.1": {{"rev": 2, "fingerprint": "y"}}}}',
])
def test_an_id_that_is_there_twice_is_an_error_that_names_it(tmp_path, content):
    cat = _loaded(tmp_path, content.encode())
    assert cat.approved == {}
    [problem] = cat.problems
    assert (problem.level, problem.file, problem.id) == ("error", "approved.json", None)
    assert "'test.a.1'" in problem.message and "test.a.2" not in problem.message


def test_a_record_that_cannot_be_opened_is_an_error(tmp_path):
    (tmp_path / "approved.json").mkdir()
    cat = load_catalog(tmp_path)
    assert cat.approved == {} and [p.file for p in cat.problems] == ["approved.json"]


# The rules.

NOT_RECORDED = 'approved but not recorded: run "python -m bsd_library approve" after the owner\'s review'
CHANGED = "changed since it was approved at revision {}: raise rev and set status to draft"
LOWER = "revision is lower than the approved revision {}"


def _errors(catalog, **options):
    return [(p.id, p.message) for p in validate(catalog, **options) if p.level == "error"]


def _with_entry(catalog, ident, **entry):
    return dataclasses.replace(catalog, approved={**catalog.approved, ident: {**catalog.approved[ident], **entry}})


def test_an_entry_at_a_lower_revision_is_not_recorded(fixture_catalog, mutate, tmp_path):
    cat = mutate(tmp_path, NEW_WEIGHT, (BOX, "rev = 1", "rev = 2"))
    assert _errors(cat) == [("test.box.3000", NOT_RECORDED)]
    assert _errors(cat, require_record=False) == []


@pytest.mark.parametrize("status", ["draft", "checked"])
def test_a_change_at_the_same_revision_is_an_error_whatever_the_status(mutate, tmp_path, status):
    cat = mutate(tmp_path, NEW_WEIGHT,
                 (BOX, 'status = "approved"', f'status = "{status}"\nstatus_reason = "weight corrected"'))
    assert _errors(cat) == [("test.box.3000", CHANGED.format(1))]


def test_a_change_is_reported_when_the_record_is_not_required(mutate, tmp_path):
    assert _errors(mutate(tmp_path, NEW_WEIGHT), require_record=False) == [("test.box.3000", CHANGED.format(1))]


def test_a_revision_below_the_approved_one_is_an_error(fixture_catalog):
    cat = _with_entry(fixture_catalog, "test.box.3000", rev=4)
    assert _errors(cat, require_record=False) == [("test.box.3000", LOWER.format(4))]
    assert _errors(cat) == [("test.box.3000", LOWER.format(4))]


MISSING = ("recorded as approved but missing from the catalog: an approved ID is never renamed or removed; "
           "restore it and mark it discontinued")


def test_a_broken_file_does_not_make_its_approved_products_missing(mutate, tmp_path):
    catalog = mutate(tmp_path, (BOX, "[series]", "[series"))
    assert "test.box.3000" in catalog.approved
    problem, = validate(catalog)
    assert (problem.level, problem.file, problem.id) == ("error", BOX, None)
    assert problem.message.startswith("cannot read the file")


def test_a_broken_file_does_not_hide_a_removal_from_another_series(mutate, tmp_path):
    mutate(tmp_path, (BOX, "[series]", "[series"))
    (tmp_path / "truss/test/boxb.toml").unlink()
    broken, missing = validate(load_catalog(tmp_path))
    assert broken.file == BOX and broken.message.startswith("cannot read the file")
    assert (missing.file, missing.id, missing.message) == ("approved.json", "test.boxb.2000", MISSING)


def test_an_entry_for_no_product_is_an_error_on_its_id(fixture_catalog):
    approved = {**fixture_catalog.approved, "test.gone.1": {"rev": 9, "fingerprint": "x"}}
    catalog = dataclasses.replace(fixture_catalog, approved=approved)
    for require_record in (True, False):
        problems = validate(catalog, require_record=require_record)
        assert [(p.level, p.file, p.id, p.message) for p in problems] == [
            ("error", "approved.json", "test.gone.1", MISSING)]


def test_a_renamed_approved_product_is_reported(mutate, tmp_path):
    cat = mutate(tmp_path, (BOX, 'id = "test.box.3000"', 'id = "test.box.3001"'))
    assert ("test.box.3000", MISSING) in _errors(cat)


def test_the_rules_do_not_raise_on_a_revision_that_could_not_be_read(mutate, tmp_path):
    cat = mutate(tmp_path, (BOX, "rev = 1", 'rev = "one"'))
    assert _errors(cat) == [("test.box.3000", "rev has the wrong type")]


# Writing the record.

def _approve_1000(mutate, root, *edits):
    return mutate(root, (BOX, 'status = "checked"', 'status = "approved"'), *edits)


def _text(root):
    return (root / "approved.json").read_bytes()


def test_record_writes_sorted_keys_and_one_newline_and_nothing_else(mutate, tmp_path, fixture_catalog):
    cat = _approve_1000(mutate, tmp_path)
    before = sorted(path.name for path in tmp_path.iterdir())
    assert record(cat, tmp_path) == ["test.box.1000"]
    entry = {"rev": 2, "fingerprint": fingerprint(next(p for p in cat.products if p.id == "test.box.1000"))}
    entries = {**fixture_catalog.approved, "test.box.1000": entry}
    assert _text(tmp_path) == (json.dumps(entries, indent=2, sort_keys=True) + "\n").encode()
    assert list(json.loads(_text(tmp_path))) == sorted(entries)
    assert sorted(path.name for path in tmp_path.iterdir()) == before


def test_record_writes_a_missing_file_and_returns_sorted_ids(mutate, tmp_path):
    cat = mutate(tmp_path)
    (tmp_path / "approved.json").unlink()
    cat = dataclasses.replace(cat, products=cat.products[::-1])
    assert record(cat, tmp_path) == ["other.box.2000", "test.box.3000", "test.boxb.2000"]
    assert _errors(load_catalog(tmp_path)) == []


def test_record_raises_a_lower_revision_to_the_new_one(mutate, tmp_path):
    cat = mutate(tmp_path, NEW_WEIGHT, (BOX, "rev = 1", "rev = 2"))
    assert record(cat, tmp_path) == ["test.box.3000"]
    assert load_catalog(tmp_path).approved["test.box.3000"] == {"rev": 2, "fingerprint": fingerprint(_box(cat))}


def test_record_leaves_an_entry_at_a_higher_revision(mutate, tmp_path):
    mutate(tmp_path)
    entries = json.loads(_text(tmp_path))
    entries["test.box.3000"] = {"rev": 5, "fingerprint": "x"}
    (tmp_path / "approved.json").write_text(json.dumps(entries))
    before = _text(tmp_path)
    assert record(load_catalog(tmp_path), tmp_path) == []
    assert _text(tmp_path) == before


def test_record_with_nothing_to_record_does_not_touch_the_file(mutate, tmp_path):
    mutate(tmp_path)
    path = tmp_path / "approved.json"
    path.write_text(json.dumps(json.loads(path.read_text())))  # not the form record writes
    before = _text(tmp_path)
    assert record(load_catalog(tmp_path), tmp_path) == []
    assert _text(tmp_path) == before
    path.unlink()
    assert record(Catalog((), (), (), {}), tmp_path) == [] and not path.exists()


def test_a_refusal_writes_no_entry_at_all(mutate, tmp_path):
    cat = _approve_1000(mutate, tmp_path, (BOX, 'published = "3 m"', 'published = "3.0 m"'))
    before = _text(tmp_path)
    with pytest.raises(ApprovalError, match="changed since it was approved at revision 1"):
        record(cat, tmp_path)
    assert _text(tmp_path) == before


def test_record_leaves_a_damaged_file_as_it_is(mutate, tmp_path):
    mutate(tmp_path)
    (tmp_path / "approved.json").write_text("{broken")
    with pytest.raises(ApprovalError):
        record(load_catalog(tmp_path), tmp_path)
    assert _text(tmp_path) == b"{broken"


@pytest.mark.parametrize("rev", [None, 0, -1])
def test_record_refuses_a_revision_the_record_cannot_hold(product, tmp_path, rev):
    cat = Catalog((), (dataclasses.replace(product, rev=rev),), (), {})
    with pytest.raises(ApprovalError):
        record(cat, tmp_path)
    assert not (tmp_path / "approved.json").exists()


def test_an_interrupted_write_keeps_the_old_file(mutate, tmp_path, monkeypatch):
    cat = _approve_1000(mutate, tmp_path)
    before, names = _text(tmp_path), sorted(os.listdir(tmp_path))

    def fail(source, target):
        raise OSError("interrupted")

    monkeypatch.setattr(os, "replace", fail)
    with pytest.raises(OSError):
        record(cat, tmp_path)
    assert _text(tmp_path) == before and sorted(os.listdir(tmp_path)) == names


# The command.

def _approve(root):
    return main(["approve", "--catalog", str(root)])


def test_approve_records_and_says_what(mutate, tmp_path, capsys):
    _approve_1000(mutate, tmp_path)
    assert _approve(tmp_path) == 0
    assert capsys.readouterr().out == "recorded test.box.1000 at revision 2\n"
    assert _errors(load_catalog(tmp_path)) == []
    assert _approve(tmp_path) == 0
    assert capsys.readouterr().out == "nothing to record\n"


@pytest.mark.parametrize("edit,said", [
    (NEW_WEIGHT, CHANGED.format(1)),
    ((BOX, 'access = "open"', 'access = "secret"'), "access"),
])
def test_approve_writes_nothing_for_a_catalog_with_errors(mutate, tmp_path, capsys, edit, said):
    _approve_1000(mutate, tmp_path, edit)
    before = _text(tmp_path)
    assert _approve(tmp_path) == 1
    out = capsys.readouterr().out
    assert said in out and "not recorded" not in out and "recorded test" not in out
    assert _text(tmp_path) == before


def test_approve_leaves_a_damaged_record(mutate, tmp_path, capsys):
    mutate(tmp_path)
    (tmp_path / "approved.json").write_text("{broken")
    assert _approve(tmp_path) == 1
    assert "approved.json: -: error: " in capsys.readouterr().out
    assert _text(tmp_path) == b"{broken"


def test_approve_prints_a_refusal_as_one_line(mutate, tmp_path, monkeypatch, capsys):
    mutate(tmp_path)

    def refuse(catalog, root):
        raise ApprovalError("test.box.3000", "no")

    monkeypatch.setattr("bsd_library.cli.record", refuse)
    assert _approve(tmp_path) == 1
    assert capsys.readouterr().out == f"{tmp_path / 'approved.json'}: test.box.3000: error: no\n"


@pytest.mark.parametrize("error,reason", [
    (PermissionError(13, "Permission denied"), "Permission denied"),
    (OSError("disk full"), "disk full"),
])
def test_approve_reports_a_failed_write_as_one_line(mutate, tmp_path, monkeypatch, capsys, error, reason):
    _approve_1000(mutate, tmp_path)
    before = _text(tmp_path)

    def fail(source, target):
        raise error

    monkeypatch.setattr(os, "replace", fail)
    assert _approve(tmp_path) == 1
    out = capsys.readouterr().out
    assert out == f"{tmp_path / 'approved.json'}: -: error: cannot write the file: {reason}\n"
    assert _text(tmp_path) == before


def test_approve_of_an_absent_folder(tmp_path, capsys):
    assert _approve(tmp_path / "absent") == 1
    assert "catalog folder not found" in capsys.readouterr().out


def test_the_real_record_loads(fixtures_dir):
    catalog = load_catalog(fixtures_dir.parents[2] / "catalog")
    assert [p for p in catalog.problems if p.file == "approved.json"] == []


def test_brace_verticals_counts_only_when_true(product, mutate, tmp_path):
    line = 'diagonal_faces = "all"'
    absent = fingerprint(product)
    false = mutate(tmp_path / "false", (BOX, line, f"{line}\nbrace_verticals = false"))
    true = mutate(tmp_path / "true", (BOX, line, f"{line}\nbrace_verticals = true"))
    assert fingerprint(_box(false)) == absent != fingerprint(_box(true))


def test_a_diagonal_run_of_the_series_is_part_of_the_fingerprint(product):
    def marked(value):
        quantity = dataclasses.replace(product.series.brace_od, value=value)
        return fingerprint(dataclasses.replace(product, series=dataclasses.replace(product.series,
                                                                                  diagonal_run=quantity)))

    assert len({fingerprint(product), marked(250.0), marked(260.0)}) == 3


def test_the_places_of_braces_inside_the_truss_are_part_of_the_fingerprint(product):
    marks = [fingerprint(dataclasses.replace(product, section_braces=places))
             for places in ((), (1000.0,), (1000.5,), (1000.0, 2000.0))]
    assert marks[0] == fingerprint(product) and len(set(marks)) == 4


def test_a_record_without_bays_keeps_its_fingerprint(product):
    defaults = {field.name: field.default for field in dataclasses.fields(Series)}
    assert [defaults[name] for name in ("frame_every", "bay_top_od", "bay_bottom_od", "diagonal_foot")] == [None] * 4
    assert fingerprint(product) == "2cdccdad7b9953cc1203562fbb91a86c72b9cec26f4417efec2a35f09b950b96"


def test_the_facts_of_bays_are_part_of_the_fingerprint(product):
    def marked(**changes):
        return fingerprint(dataclasses.replace(product, series=dataclasses.replace(product.series, **changes)))

    marks = [fingerprint(product), marked(frame_every=2), marked(frame_every=3)]
    marks += [marked(**{name: product.series.brace_od})
              for name in ("bay_top_od", "bay_bottom_od", "diagonal_foot")]
    assert len(set(marks)) == 6


def test_a_record_without_inner_holes_keeps_its_fingerprint(product, fixture_catalog):
    assert {field.name: field.default for field in dataclasses.fields(Series)}["bolt_centres_inner"] is None
    corner = next(p for p in fixture_catalog.products if p.id == "test.box.c3")
    assert fingerprint(product) == "2cdccdad7b9953cc1203562fbb91a86c72b9cec26f4417efec2a35f09b950b96"
    assert fingerprint(corner) == "e5b063b89c8abbd440666f52e3a4a3aa42ade4af559bd1d76c335a81a86b2685"


def test_the_inner_holes_are_part_of_the_fingerprint(product):
    series = dataclasses.replace(product.series, bolt_centres_inner=product.series.brace_od)
    assert fingerprint(dataclasses.replace(product, series=series)) != fingerprint(product)


def test_the_through_axis_is_part_of_the_fingerprint(fixture_catalog):
    assert {field.name: field.default for field in dataclasses.fields(Product)}["through"] is None
    corner = next(p for p in fixture_catalog.products if p.id == "test.box.c3")
    marks = [fingerprint(corner)] + [fingerprint(dataclasses.replace(corner, through=axis)) for axis in "xyz"]
    assert len(set(marks)) == 4
    assert marks[0] == "e5b063b89c8abbd440666f52e3a4a3aa42ade4af559bd1d76c335a81a86b2685"


def test_only_recorded_top_spans_change_the_fingerprint(product):
    marks = [fingerprint(dataclasses.replace(product, top_spans=spans))
             for spans in ((), ((120.0, 970.0),), ((120.5, 970.0),))]
    assert marks[0] == fingerprint(product) and len(set(marks)) == 3


def test_only_recorded_castor_and_frame_details_change_the_fingerprint(product, fixture_catalog):
    original = fixture_catalog.approved[product.id]["fingerprint"]
    assert fingerprint(product) == original
    for name, value in (("castors", ((276, -85.5, 11),)), ("internal_frames", (948,)),
                        ("bottom_spans", ((338, 652),)), ("rolling_height", product.series.height),
                        ("castor_diameter", product.series.chord_wall), ("castor_tie_wall", product.series.chord_wall),
                        ("frame_cutback", product.series.chord_wall)):
        assert fingerprint(dataclasses.replace(product, **{name: value})) != original


def test_only_recorded_fork_sizes_and_plan_spans_change_the_fingerprint(product, fixture_catalog):
    from bsd_library.props import FORK_SIZES, PLAN_BRACE_SIZES, STACK_SIZES

    original = fixture_catalog.approved[product.id]["fingerprint"]
    sizes = (*FORK_SIZES, *STACK_SIZES, *PLAN_BRACE_SIZES)
    empty = dataclasses.replace(product.series, **dict.fromkeys(sizes))
    assert fingerprint(dataclasses.replace(product, series=empty, plan_spans=())) == original
    for name in sizes:
        series = dataclasses.replace(empty, **{name: product.series.chord_wall})
        assert fingerprint(dataclasses.replace(product, series=series)) != original
    assert fingerprint(dataclasses.replace(product, plan_spans=((173.5, 633),))) != original


def test_each_frame_cut_and_plate_radius_changes_the_fingerprint_only_when_present(product, fixture_catalog):
    original = fixture_catalog.approved[product.id]["fingerprint"]
    assert fingerprint(product) == original
    for name in ("end_frame_wall", "end_frame_cut"):
        series = dataclasses.replace(product.series, **{name: product.series.chord_wall})
        assert fingerprint(dataclasses.replace(product, series=series)) != original
    for name in ("plate_corner_cut", "plate_edge_radius", "bolt_edge_radius",
                  "bolt_edge_bevel", "plate_return_radius", "corner_plate_offset", "corner_plate_radius", "corner_plate_gap"):
        assert fingerprint(dataclasses.replace(product, **{name: product.series.chord_wall})) != original
