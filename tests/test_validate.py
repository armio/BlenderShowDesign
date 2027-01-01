"""The rules that guard every catalog entry, and the source check."""

import dataclasses
import json

import pytest

from bsd_library.approval import fingerprint
from bsd_library.geometry import generate
from bsd_library.load import load_catalog
from bsd_library.model import effective_series
from bsd_library.validate import check_sources, display_name, validate

BOX, BOXB = "truss/test/box.toml", "truss/test/boxb.toml"


@pytest.fixture
def mutate(mutate):
    """The shared `mutate`, then the copy's record made anew.

    These tests edit approved products to test other rules, so what they edit counts as approved.
    """
    def recorded(dest, *edits):
        entries = {p.id: {"rev": p.rev, "fingerprint": fingerprint(p)} for p in mutate(dest, *edits).products
                   if p.status == "approved" and p.rev and p.rev >= 1}
        (dest / "approved.json").write_text(json.dumps(entries), encoding="utf-8")
        return load_catalog(dest)

    return recorded


def test_fixture_is_clean(fixture_catalog):
    assert [p for p in validate(fixture_catalog) if p.level == "error"] == []

def test_a_display_name_starts_with_the_pieces_own_name(fixture_catalog):
    """Blender cuts long asset names in the middle, so what tells pieces of a series apart comes first."""
    product = next(p for p in fixture_catalog.products if p.id == "test.boxb.2000")
    assert display_name(product) == "2 m straight, Test Brand Test Box B"


CASES = [  # file, old, new, fragment expected in an error message
    (BOX, 'id = "test.box.1000"', 'id = "test.box.3000"', "used twice"),
    (BOX, 'id = "test.box.1000"', 'id = "Test.Box.1000"', "lowercase"),
    (BOX, "mm = 3000.0, published", "mm = 3048.0, published", "does not match the published figure"),
    (BOX, 'published = "3 m"', 'published = "three metres"', "cannot read"),
    (BOX, 'published_alt = "44 lbs"', 'published_alt = "50 lbs"', "second published figure"),
    (BOX, 'status = "checked"', 'status = "done"', "status"),
    (BOX, "[[source]]", "max_load = 500\n[[source]]", "unknown key"),
    (BOX, 'source = "ds", page = "2" }', 'source = "nope", page = "2" }', "source"),
    (BOXB, "weight =", "#weight =", "weight"),
    (BOXB, "brace_od ", "#brace_od ", "brace_od"),
    (BOX, '"-y" = { mm = 150.0', '"-y" = { mm = 140.0', "extent"),
    (BOX, "https://example.invalid", "http://example.invalid", "https"),
    (BOXB, "schema = 1", "schema = 1\n[[[", "truss/test/boxb.toml"),
]
@pytest.mark.parametrize("file,old,new,fragment", CASES)
def test_rule(mutate, tmp_path, file, old, new, fragment):
    errors = [p for p in validate(mutate(tmp_path, (file, old, new))) if p.level == "error"]
    assert any(fragment in p.message or fragment == p.file for p in errors)
    assert all(p.file.endswith(".toml") for p in errors)

def test_all_problems_reported_in_one_run(mutate, tmp_path):      # Review Focus 5
    cat = mutate(tmp_path, *(CASES[i][:3] for i in (0, 2, 4, 6)))
    errors = [p for p in validate(cat) if p.level == "error"]
    for fragment in ("used twice", "does not match the published figure", "second published figure", "unknown key"):
        assert any(fragment in p.message for p in errors)
    assert {p.id for p in errors} >= {"test.box.3000"}

def test_alt_figure_within_one_unit_is_a_warning(mutate, tmp_path):   # 20 kg with "45 lbs": 0.41 kg off, resolution 0.45
    problems = validate(mutate(tmp_path, (BOX, '"44 lbs"', '"45 lbs"')))
    assert [p.level for p in problems if "second published figure" in p.message] == ["warning"]

NO_WEIGHT = (BOX, 'weight = { kg = 9.0, published = "9 kg", source = "ds", page = "1" }', 'not_published = ["weight"]')
def test_missing_fact_is_allowed_on_an_explained_draft(mutate, tmp_path):          # test.box.1000
    cat = mutate(tmp_path, NO_WEIGHT, (BOX, 'status = "checked"', 'status = "draft"\nstatus_reason = "weight not printed"'))
    assert [p for p in validate(cat) if p.level == "error"] == []

@pytest.mark.parametrize("reason", ["", 'status_reason = ""', 'status_reason = "  \\t "'])
def test_missing_fact_without_a_reason_is_an_error(mutate, tmp_path, reason):
    cat = mutate(tmp_path, NO_WEIGHT, (BOX, 'status = "checked"', f'status = "draft"\n{reason}'))
    assert any("weight" in p.message and p.id == "test.box.1000" for p in validate(cat) if p.level == "error")

def test_check_sources(fixture_catalog):
    seen = []
    def not_found(url): seen.append(url); return 404
    problems = check_sources(fixture_catalog, fetch=not_found)
    assert len(seen) == len(set(seen)) == 3
    assert len(problems) == 3 and all(p.level == "error" and "404" in p.message for p in problems)
    def broken(url): raise OSError("no route")
    problems = check_sources(fixture_catalog, fetch=broken)
    assert len(problems) == 3 and all(p.level == "error" and "no route" in p.message for p in problems)


def test_check_sources_passes_a_200_and_fetches_a_shared_url_once(mutate, tmp_path):
    cat = mutate(tmp_path, (BOXB, "test-box-b.pdf", "test-box-300.pdf"))
    seen = []
    def found(url): seen.append(url); return 200
    assert check_sources(cat, fetch=found) == []
    assert len(seen) == len(set(seen)) == 2


LONG = "n" * 120
CENTRES = (BOXB, 'cross_section_reference = "outside"', 'cross_section_reference = "centres"')
ESTIMATED_CHORD = (BOXB, 'chord_od   = { mm = 50.0, published = "50 mm", source = "ds", page = "1" }',
                   'chord_od = { mm = 50.0, estimated = true, basis = "scaled" }')
MORE_CASES = [  # edits, then a fragment expected in an error message
    ([(BOXB, 'id = "test.boxb.2000"', 'id = "test.boxb.' + "2" * 31 + '"')], "longer than 40"),
    ([(BOXB, 'id = "test.boxb.2000"', 'id = "test.box.2000"')], "series ID"),
    ([(BOXB, '"2 m straight"', f'"{LONG}"')], "longer than 120"),
    ([(BOX, '"1 m straight"', '"3 m straight"')], "display name"),
    ([(BOXB, 'profile = "box"', 'profile = "round"')], "profile"),
    ([(BOXB, 'cross_section_reference = "outside"', 'cross_section_reference = "inside"')], "cross_section_reference"),
    ([(BOXB, 'diagonal_faces = "all"', 'diagonal_faces = "none"')], "diagonal_faces"),
    ([(BOXB, 'kind = "straight"', 'kind = "curve"')], "kind"),
    ([(BOXB, 'access = "open"', 'access = "secret"')], "access"),
    ([(BOXB, "rev = 1", "rev = 0")], "rev"),
    ([(BOX, 'ways = ["+x", "-x", "+y"]', 'ways = ["+x", "-x", "+w"]')], "'+w'"),
    ([(BOX, 'ways = ["+x", "-x", "+y"]', 'ways = ["+x", "+x"]')], "2 to 6"),
    ([(BOX, 'ways = ["+x", "-x", "+y"]', 'ways = []')], "ways is missing"),
    ([(BOXB, "length =", "#length =")], "length is missing"),
    ([(BOX, ', z = { mm = 300.0, published = "300 mm", source = "ds", page = "1" }', "")], "size.z is missing"),
    ([(BOXB, 'profile = "box"', "")], "profile is missing"),
    ([(BOXB, "connection_system_published =", "#connection_system_published =")], "connection_system_published is missing"),
    ([(BOXB, 'published = "2 m", ', "")], "length lacks published"),
    ([(BOXB, 'source = "ds", page = "1" }\nweight', 'source = "ds" }\nweight')], "length lacks page"),
    ([(BOXB, 'basis = "scaled from the end view, ds p1"', 'published = "3 mm"')], "lacks basis"),
    ([(BOXB, 'basis = "scaled from the end view, ds p1"', 'basis = "seen", published = "3 mm"')], "has a published figure"),
    ([(BOXB, 'published = "14 kg", source = "ds", page = "1"', 'estimated = true, basis = "guess"')],
     "may be estimated only from the maker's weight per length"),
    ([CENTRES, ESTIMATED_CHORD], "may not be estimated"),
    ([(BOXB, 'published = "2 m"', 'published = "2 kg"')], "kind of unit"),
    ([(BOXB, 'published = "14 kg"', 'published = "14 kg", published_alt = "about 31 lbs"')], "cannot read"),
    ([(BOXB, 'published = "2 m"', f'published = "{"9" * 400} ft"')], "does not match"),
    ([(BOXB, 'published = "2 m"', f'published = "{"9" * 400} 1/2 m"')], "cannot read"),
    ([(BOXB, "mm = 2000.0", "mm = nan")], "finite number above zero"),
    ([(BOXB, 'retrieved = "2026-12-26"', 'retrieved = "26.12.2026"')], "retrieved"),
]
@pytest.mark.parametrize("edits,fragment", MORE_CASES)
def test_more_rules(mutate, tmp_path, edits, fragment):
    errors = [p for p in validate(mutate(tmp_path, *edits)) if p.level == "error"]
    assert any(fragment in p.message for p in errors), [p.message for p in errors]


def test_an_id_of_40_characters_and_a_name_of_120_are_allowed(mutate, tmp_path):
    ident = "test.boxb." + "2" * 30
    name = "n" * (120 - len(", Test Brand Test Box B"))
    cat = mutate(tmp_path, (BOXB, "test.boxb.2000", ident), (BOXB, "2 m straight", name))
    assert [p for p in validate(cat) if p.level == "error"] == []


def test_estimated_chord_is_allowed_on_an_outside_measurement(mutate, tmp_path):
    assert [p for p in validate(mutate(tmp_path, ESTIMATED_CHORD)) if p.level == "error"] == []


def test_missing_series_fact_is_reported_on_each_unexplained_product(mutate, tmp_path):
    cat = mutate(
        tmp_path,
        (BOX, "brace_od   =", "#brace_od ="),
        (BOX, 'not_published = ["brace_panels"]', 'not_published = ["brace_od"]'),
    )
    errors = [p for p in validate(cat) if "brace_od is missing" in p.message]
    # test.box.c3 is a draft with a reason, so the series' list excuses it.
    assert [p.id for p in errors] == ["test.box.3000", "test.box.1000"]


def test_wrong_types_do_not_stop_the_validator(mutate, tmp_path):
    cat = mutate(
        tmp_path,
        (BOX, 'id = "test.box"\n', "id = 7\n"),
        (BOX, 'brand = "Test Brand"', "brand = 1"),
        (BOX, 'profile = "box"', "profile = []"),
        (BOX, 'finishes = ["natural aluminium", "black"]', "finishes = 3"),
        (BOX, 'not_published = ["brace_panels"]', "not_published = 4"),
        (BOX, 'url = "https://example.invalid/test-box-300.pdf"', "url = 5"),
        (BOX, 'retrieved = "2026-12-26"', "retrieved = 2026-12-26"),
        (BOX, 'access = "open"', "access = false"),
        (BOX, 'name = "3 m straight"', "name = 3"),
        (BOX, 'part_numbers = ["TB-3000"]', 'part_numbers = "TB-3000"'),
        (BOX, 'length = { mm = 3000.0, published = "3 m", source = "ds", page = "1" }', "length = 3000"),
        (BOX, 'published = "20 kg"', "published = 20"),
        (BOX, 'status = "approved"', "status = 1"),
        (BOX, "rev = 1", 'rev = "one"'),
        (BOX, 'ways = ["+x", "-x", "+y"]', 'ways = "+x"'),
        (BOX, 'size = { x = { mm = 320.0, published = "320 mm", source = "ds", page = "1" }, y = { mm = 310.0, published = "310 mm", source = "ds", page = "1" }, z = { mm = 300.0, published = "300 mm", source = "ds", page = "1" } }', "size = 5"),
        (BOX, 'extent = { "+x" = { mm = 160.0, estimated = true, basis = "plates on both x faces, ds p1 drawing" }, "-x" = { mm = 160.0, estimated = true, basis = "same" }, "+y" = { mm = 160.0, estimated = true, basis = "plate on +y only" }, "-y" = { mm = 150.0, estimated = true, basis = "no plate" } }', "extent = 5"),
    )
    assert cat.problems
    problems = validate(cat)
    assert problems[: len(cat.problems)] == list(cat.problems)
    assert len(problems) > len(cat.problems)


CHORD_WALL = 'chord_wall = { mm = 3.0, estimated = true'
BAD_VALUES = [  # file, old, new, field
    *((BOXB, CHORD_WALL, CHORD_WALL.replace("3.0", value), "chord_wall") for value in ("nan", "inf", "0", "-3")),
    (BOXB, "mm = 2000.0", "mm = nan", "length"),
    (BOXB, "kg = 14.0", "kg = 0.0", "weight"),
    (BOX, "mm = 320.0", "mm = -320.0", "size.x"),
    (BOX, '"-y" = { mm = 150.0', '"-y" = { mm = -3.0', "extent.-y"),
]
@pytest.mark.parametrize("file,old,new,field", BAD_VALUES)
def test_a_value_must_be_a_finite_number_above_zero(mutate, tmp_path, file, old, new, field):
    messages = [p.message for p in validate(mutate(tmp_path, (file, old, new))) if p.level == "error"]
    assert f"{field} must be a finite number above zero" in messages
    # The published figure is not compared with a value that is no size at all.
    assert not any("published figure" in message for message in messages)


def _errors(catalog):
    return [p for p in validate(catalog) if p.level == "error"]


def test_an_id_used_in_two_files_names_both(mutate, tmp_path):
    cat = mutate(tmp_path, (BOXB, 'id = "test.boxb.2000"', 'id = "test.box.3000"'))
    messages = [p.message for p in _errors(cat) if "used twice" in p.message]
    assert len(messages) == 1 and BOX in messages[0] and BOXB in messages[0]


WIDTH = 'width  = { mm = 300.0, published = "300 mm", source = "ds", page = "1" }'
HEIGHT = 'height = { mm = 300.0, published = "300 mm", source = "ds", page = "1" }'
GUESSED = 'estimated = true, basis = "scaled"'
RULE_CASES = [  # file, old, new, the whole message expected
    (BOXB, 'source = "ds", page = "1" }\nweight', 'source = "nope", page = "1" }\nweight',
     "length names a source that does not exist: 'nope'"),
    (BOXB, 'published = "2 m", source = "ds", ', 'published = "2 m", ', "length lacks source"),
    (BOXB, 'published = "2 m", source = "ds", page = "1"', GUESSED, "length may not be estimated"),
    (BOXB, WIDTH, f"width = {{ mm = 300.0, {GUESSED} }}", "width may not be estimated"),
    (BOXB, HEIGHT, f"height = {{ mm = 300.0, {GUESSED} }}", "height may not be estimated"),
    (BOX, 'x = { mm = 320.0, published = "320 mm", source = "ds", page = "1" }',
     f"x = {{ mm = 320.0, {GUESSED} }}", "size.x may not be estimated"),
    (BOXB, "chord_od   =", "#chord_od =", "chord_od is missing"),
]
@pytest.mark.parametrize("file,old,new,message", RULE_CASES)
def test_rule_message(mutate, tmp_path, file, old, new, message):
    assert message in [p.message for p in _errors(mutate(tmp_path, (file, old, new)))]


def test_a_checked_product_may_not_leave_a_required_fact_out(mutate, tmp_path):
    cat = mutate(tmp_path, NO_WEIGHT,
                 (BOX, 'status = "checked"', 'status = "checked"\nstatus_reason = "weight not printed"'))
    assert [(p.id, p.message) for p in _errors(cat)] == [("test.box.1000", "weight is missing")]


def _length(mm):
    return (BOXB, "mm = 2000.0", f"mm = {mm}")


def _weight(kg):
    return (BOXB, "kg = 14.0", f"kg = {kg}")


def _power(w):
    line = f'power = {{ w = {w}, published = "100 W", source = "ds", page = "1" }}'
    return (BOXB, 'status = "approved"', f'{line}\nstatus = "approved"')


def _extent(mm):  # size.y is 310 and the +y extent is 160
    return (BOX, '"-y" = { mm = 150.0', f'"-y" = {{ mm = {mm}')


EDGES = [  # an edit just inside the allowed step, one just outside, the message outside
    (_length(2000.04), _length(2000.06), "does not match"),
    (_length(1999.96), _length(1999.94), "does not match"),
    (_weight(14.004), _weight(14.006), "does not match"),
    (_weight(13.996), _weight(13.994), "does not match"),
    (_power(100.4), _power(100.6), "does not match"),
    (_power(99.6), _power(99.4), "does not match"),
    (_extent(150.09), _extent(150.11), "extent on y"),
    (_extent(149.91), _extent(149.89), "extent on y"),
]
@pytest.mark.parametrize("inside,outside,fragment", EDGES)
def test_tolerance_edges(mutate, tmp_path, inside, outside, fragment):
    assert _errors(mutate(tmp_path / "inside", inside)) == []
    errors = _errors(mutate(tmp_path / "outside", outside))
    assert len(errors) == 1 and fragment in errors[0].message


@pytest.mark.parametrize("status", [204, 301, 500])
def test_every_status_but_200_is_an_error_naming_it(fixture_catalog, status):
    problems = check_sources(fixture_catalog, fetch=lambda url: status)
    assert len(problems) == 3
    assert all(p.level == "error" and f"status {status} " in p.message for p in problems)


def _panels(count):  # on test.box.3000, whose series then no longer lists them as not published
    return [(BOX, 'name = "3 m straight"', f'name = "3 m straight"\nbrace_panels = {count}'),
            (BOX, 'not_published = ["brace_panels"]', "not_published = []")]


@pytest.mark.parametrize("count", [0, -3])
def test_brace_panels_below_one_is_an_error_naming_the_file_and_id(mutate, tmp_path, count):
    errors = _errors(mutate(tmp_path, *_panels(count)))
    assert [(p.file, p.id, p.message) for p in errors] == [(BOX, "test.box.3000", "brace_panels is below 1")]


def test_one_brace_panel_is_allowed(mutate, tmp_path):
    assert _errors(mutate(tmp_path, *_panels(1))) == []


BRAND = 'brand = "Test Brand"'
BRAND_ID = 'brand_id = "test"'
SERIES_NAME = 'name = "Test Box B"'
CATEGORY = 'category = "truss"'
NAMING_CASES = [  # line of boxb.toml, what replaces it, the field, a fragment of the error
    *[(line, new, field, f"{field} is missing")
      for field, line in (("brand", BRAND), ("brand_id", BRAND_ID), ("name", SERIES_NAME), ("category", CATEGORY))
      for new in ("", f'{field} = ""', f'{field} = "  "')],
    *[(line, f'{field} = "{value}"', field, "lowercase letters, digits and hyphens")
      for field, line in (("brand_id", BRAND_ID), ("category", CATEGORY))
      for value in ("../../mine", "a/b", "..", "Truss", "two words", "a\\n")],
    *[(line, f'{field} = "{value}"', field, "a '/', a ':' or a control character")
      for field, line in (("brand", BRAND), ("name", SERIES_NAME))
      for value in ("Other: A", "A/B", "A\\nB", "A\\tB", "A\\u007fB")],
]


@pytest.mark.parametrize("line,new,field,fragment", NAMING_CASES)
def test_series_fields_that_become_paths_and_tags(mutate, tmp_path, line, new, field, fragment):
    errors = [p for p in validate(mutate(tmp_path, (BOXB, line, new))) if p.level == "error"]
    assert any(p.file == BOXB and p.id == "test.boxb" and p.message.startswith(field) and fragment in p.message
               for p in errors)


# boxb.toml is loaded after box.toml, which says brand "Test Brand" and brand_id "test".
@pytest.mark.parametrize("brand", ["Test Brand", "Test brand", "TEST BRAND"])
def test_a_brand_has_one_brand_id(mutate, tmp_path, brand):
    errors = _errors(mutate(tmp_path, (BOXB, BRAND, f'brand = "{brand}"'), (BOXB, BRAND_ID, 'brand_id = "testb"'),
                            (BOXB, 'id = "test.boxb"', 'id = "testb.boxb"'),
                            (BOXB, 'id = "test.boxb.2000"', 'id = "testb.boxb.2000"')))
    # The later file is named in the error, and it names the other. The folder is a fault of the edit.
    assert [(p.file, p.id, p.message) for p in errors if "folder" not in p.message] == [
        (BOXB, "testb.boxb",
         f"brand {brand!r} has brand_id 'testb', but {BOX} gives brand 'Test Brand' the brand_id 'test'")]


@pytest.mark.parametrize("brand", ["Test brand", "Third Brand"])
def test_a_brand_id_has_one_brand_name(mutate, tmp_path, brand):
    errors = _errors(mutate(tmp_path, (BOXB, BRAND, f'brand = "{brand}"')))
    assert [(p.file, p.id, p.message) for p in errors] == [
        (BOXB, "test.boxb",
         f"brand_id 'test' has brand {brand!r}, but {BOX} gives brand_id 'test' the brand 'Test Brand'")]


def _more_of_boxb(dest, path, *edits):
    """A further series made of boxb.toml, at `path` in the copy, then the copy loaded again."""
    text = (dest / BOXB).read_text(encoding="utf-8")
    series = path.rsplit("/", 1)[1].removesuffix(".toml")
    for old, new in (("test.boxb", f"test.{series}"), ('name = "Test Box B"', f'name = "Test {series}"'), *edits):
        assert old in text
        text = text.replace(old, new)
    (dest / path).parent.mkdir(parents=True, exist_ok=True)
    (dest / path).write_text(text, encoding="utf-8")
    return load_catalog(dest)


def test_the_brand_rule_holds_across_categories(mutate, tmp_path):
    mutate(tmp_path)
    deck = "staging/test/deck.toml"  # loaded before the truss files, so it sets the pair
    catalog = _more_of_boxb(tmp_path, deck, (CATEGORY, 'category = "staging"'), (BRAND, 'brand = "Third Brand"'))
    assert [(p.file, p.message) for p in _errors(catalog) if p.message.startswith("brand")] == [
        (file, f"brand_id 'test' has brand 'Test Brand', but {deck} gives brand_id 'test' the brand 'Third Brand'")
        for file in (BOX, BOXB)]


def test_a_third_file_is_held_against_the_first(mutate, tmp_path):
    mutate(tmp_path, (BOXB, BRAND, 'brand = "Second Brand"'))
    boxc = "truss/test/boxc.toml"
    catalog = _more_of_boxb(tmp_path, boxc, ('brand = "Second Brand"', 'brand = "Third Brand"'))
    assert [(p.file, p.message) for p in _errors(catalog) if p.message.startswith("brand")] == [
        (file, f"brand_id 'test' has brand {brand!r}, but {BOX} gives brand_id 'test' the brand 'Test Brand'")
        for file, brand in ((BOXB, "Second Brand"), (boxc, "Third Brand"))]


def test_one_brand_has_one_brand_id_across_categories(mutate, tmp_path):
    mutate(tmp_path)
    deck = "staging/testb/deck.toml"  # loaded before the truss files, so it sets the pair
    catalog = _more_of_boxb(tmp_path, deck, (CATEGORY, 'category = "staging"'), (BRAND_ID, 'brand_id = "testb"'),
                            ("test.deck", "testb.deck"))
    assert [(p.file, p.message) for p in _errors(catalog) if p.message.startswith("brand")] == [
        (file, f"brand 'Test Brand' has brand_id 'test', but {deck} gives brand 'Test Brand' the brand_id 'testb'")
        for file in (BOX, BOXB)]


def test_a_third_brand_id_is_held_against_the_first_file(mutate, tmp_path):
    mutate(tmp_path, (BOXB, BRAND_ID, 'brand_id = "testb"'))
    boxc = "truss/testc/boxc.toml"
    catalog = _more_of_boxb(tmp_path, boxc, ('brand_id = "testb"', 'brand_id = "testc"'))
    assert [(p.file, p.message) for p in _errors(catalog) if p.message.startswith("brand ")] == [
        (file, f"brand 'Test Brand' has brand_id {brand_id!r}, but {BOX} gives brand 'Test Brand' the brand_id 'test'")
        for file, brand_id in ((BOXB, "testb"), (boxc, "testc"))]


def test_a_brand_id_that_cannot_be_a_folder_is_not_held_against_the_brand(mutate, tmp_path):
    errors = _errors(mutate(tmp_path, (BOXB, BRAND_ID, 'brand_id = "Two Words"')))
    assert any(p.message.startswith("brand_id 'Two Words'") for p in errors)
    assert [p.message for p in errors if "gives" in p.message] == []


def test_a_blank_brand_is_only_reported_as_missing(mutate, tmp_path):
    errors = _errors(mutate(tmp_path, (BOX, BRAND, 'brand = "  "'), (BOXB, BRAND, 'brand = "  "'),
                            (BOXB, BRAND_ID, 'brand_id = "testb"')))
    assert [p.file for p in errors if p.message == "brand is missing"] == [BOX, BOXB]
    assert [p.message for p in errors if "gives" in p.message] == []


@pytest.mark.parametrize("new", ["", 'name = ""', 'name = "  "'])
def test_product_without_a_name(mutate, tmp_path, new):
    errors = [p for p in validate(mutate(tmp_path, (BOXB, 'name = "2 m straight"', new))) if p.level == "error"]
    assert [(p.id, p.message) for p in errors] == [("test.boxb.2000", "name is missing")]


def test_a_series_field_of_the_wrong_type_is_reported_once(mutate, tmp_path):
    errors = [p for p in validate(mutate(tmp_path, (BOXB, BRAND_ID, "brand_id = 3"))) if p.level == "error"]
    assert [p.message for p in errors] == ["brand_id has the wrong type"]


def _section(width=300.0, height=300.0, chord=50.0):  # of boxb.toml
    def figure(field, mm):
        return f'{field} = {{ mm = {mm}, published = "{mm:g} mm", source = "ds", page = "1" }}'

    return [(BOXB, WIDTH, figure("width ", width)), (BOXB, HEIGHT, figure("height", height)),
            (BOXB, 'chord_od   = { mm = 50.0, published = "50 mm", source = "ds", page = "1" }',
             figure("chord_od  ", chord))]


@pytest.mark.parametrize("edits,field", [
    (_section(chord=300.0), "width"),
    (_section(chord=300.0), "height"),
    (_section(width=99.0), "width"),
    (_section(height=99.0), "height"),
    ([*_section(width=49.0), CENTRES], "width"),
])
def test_a_section_narrower_than_two_chords_is_an_error(mutate, tmp_path, edits, field):
    errors = _errors(mutate(tmp_path, *edits))
    assert any(p.id == "test.boxb" and p.message.startswith(f"outside {field} ")
               and "chords would overlap" in p.message for p in errors), [p.message for p in errors]


@pytest.mark.parametrize("edits", [
    _section(width=100.0, height=100.0),
    [*_section(width=50.0, height=50.0), CENTRES],
])
def test_a_section_of_exactly_two_chords_is_allowed(mutate, tmp_path, edits):
    assert _errors(mutate(tmp_path, *edits)) == []


def test_the_overlap_rule_is_quiet_without_its_figures(mutate, tmp_path):
    errors = _errors(mutate(tmp_path, (BOXB, "chord_od   =", "#chord_od =")))
    assert [p.message for p in errors] == ["chord_od is missing"]


def test_the_overlap_rule_is_quiet_without_a_cross_section_reference(mutate, tmp_path):
    # Figures that fit as centres only: without the reference nothing says which they are.
    cat = mutate(
        tmp_path,
        *_section(width=60.0, height=60.0),
        (BOXB, "cross_section_reference =", "#cross_section_reference ="),
        (BOXB, 'not_published = ["brace_panels"]', 'not_published = ["cross_section_reference"]'),
        (BOXB, 'status = "approved"', 'status = "draft"\nstatus_reason = "the reference is not published"'),
    )
    assert _errors(cat) == []


def _size_z(mm):  # of the junction, which has no extent on z
    return (BOX, 'z = { mm = 300.0, published = "300 mm"', f'z = {{ mm = {mm}, published = "{mm:g} mm"')


def test_a_junction_axis_narrower_than_two_chords_is_an_error(mutate, tmp_path):
    errors = _errors(mutate(tmp_path, _size_z(99.0)))
    assert [(p.id, p.message) for p in errors] == [
        ("test.box.c3", "size.z 99 mm is less than twice chord_od 50 mm: the chords would overlap")
    ]


def test_a_junction_axis_of_exactly_two_chords_is_allowed(mutate, tmp_path):
    assert _errors(mutate(tmp_path, _size_z(100.0))) == []


def _rev(rev):
    return (BOXB, "rev = 1", f"rev = {rev}")


def test_a_rev_that_does_not_fit_32_bits_is_an_error(mutate, tmp_path):
    errors = _errors(mutate(tmp_path, _rev(2147483648)))
    assert [(p.id, p.message) for p in errors] == [("test.boxb.2000", "rev is above 2147483647")]


def test_the_largest_32_bit_rev_is_allowed(mutate, tmp_path):
    assert _errors(mutate(tmp_path, _rev(2147483647))) == []


def _product_name(name):  # before ", Test Brand Test Box B", which is 23 bytes
    return (BOXB, '"2 m straight"', f'"{name}"')


def test_a_display_name_of_255_bytes_is_allowed(mutate, tmp_path):
    assert _errors(mutate(tmp_path, _product_name("\u4e2d" * 77 + "a"))) == []


def test_a_display_name_of_256_bytes_is_an_error(mutate, tmp_path):
    errors = _errors(mutate(tmp_path, _product_name("\u4e2d" * 77 + "ab")))
    assert [(p.id, p.message) for p in errors] == [("test.boxb.2000", "display name is longer than 255 bytes")]


@pytest.mark.parametrize("length,too_long", [(239, False), (240, True)])
def test_an_id_must_leave_room_for_the_simple_mesh_name(mutate, tmp_path, length, too_long):
    ident = "test.boxb." + "2" * (length - len("test.boxb."))
    messages = [p.message for p in _errors(mutate(tmp_path, (BOXB, "test.boxb.2000", ident)))]
    assert ("ID is too long for the name of its simple mesh" in messages) == too_long


@pytest.mark.parametrize("folder", ["truss/wrong", "lighting/other"])
def test_a_series_file_outside_its_folder_is_an_error(mutate, tmp_path, folder):
    mutate(tmp_path)
    (tmp_path / folder).mkdir(parents=True)
    (tmp_path / "truss/other/box.toml").rename(tmp_path / folder / "box.toml")
    problems = validate(load_catalog(tmp_path))
    assert [(p.level, p.file, p.id, p.message) for p in problems] == [
        ("error", f"{folder}/box.toml", "other.box", "file must be in the folder truss/other/")
    ]


def _said(catalog, level="error"):
    return [(p.id, p.message) for p in validate(catalog) if p.level == level]


DS_TITLE = 'title = "Test Box B data sheet"'
DS_EDITION = 'edition = "2026-01"'
LOAD = 'load_document = { source = "ds", page = "2" }'


@pytest.mark.parametrize("old,new,message", [
    (DS_TITLE, "", "source 'ds': title is missing"),
    (DS_TITLE, 'title = "  "', "source 'ds': title is missing"),
    (DS_EDITION, "", "source 'ds': edition is missing"),
    (DS_EDITION, 'edition = ""', "source 'ds': edition is missing"),
    (LOAD, 'load_document = { page = "2" }', "load_document lacks source"),
    (LOAD, 'load_document = { source = " ", page = "2" }', "load_document lacks source"),
    (LOAD, 'load_document = { source = "ds" }', "load_document lacks page"),
    (LOAD, 'load_document = { source = "ds", page = " " }', "load_document lacks page"),
    (LOAD, 'load_document = { source = "nope", page = "2" }', "load_document names a missing source 'nope'"),
])
def test_an_incomplete_source_is_an_error(mutate, tmp_path, old, new, message):
    assert ("test.boxb", message) in _said(mutate(tmp_path, (BOXB, old, new)))


def test_an_undated_source_is_allowed(mutate, tmp_path):
    assert _said(mutate(tmp_path, (BOXB, DS_EDITION, 'edition = "undated"'))) == []


NO_LOAD = "no load_document recorded and load_document is not listed in not_published"
PANELS = 'not_published = ["brace_panels"]'


def test_a_series_without_a_load_document_is_warned_of(mutate, tmp_path):
    catalog = mutate(tmp_path, (BOXB, LOAD, ""))
    assert _said(catalog) == [] and _said(catalog, "warning") == [("test.boxb", NO_LOAD)]


def test_a_load_document_listed_as_not_published_is_no_warning(mutate, tmp_path):
    catalog = mutate(tmp_path, (BOXB, LOAD, ""), (BOXB, PANELS, 'not_published = ["brace_panels", "load_document"]'))
    assert _said(catalog) == [] and _said(catalog, "warning") == []


def test_the_fixture_has_no_warnings(fixture_catalog):
    assert validate(fixture_catalog) == []


STATUS_B = 'status = "approved"'


def _listed_on_boxb_product(names):
    return (BOXB, STATUS_B, f'{STATUS_B}\nnot_published = {names}')


@pytest.mark.parametrize("name", ["wieght", "width", "status", "name", "rev", "size.x", ""])
def test_a_product_may_list_only_its_own_facts(mutate, tmp_path, name):
    catalog = mutate(tmp_path, _listed_on_boxb_product(f'["{name}"]'))
    assert _said(catalog) == [("test.boxb.2000", f"not_published names an unknown fact: {name}")]


@pytest.mark.parametrize("name", ["brace_pannels", "brand", "id", "category", "file", "sources"])
def test_a_series_may_list_only_facts(mutate, tmp_path, name):
    catalog = mutate(tmp_path, (BOXB, PANELS, f'not_published = ["brace_panels", "{name}"]'))
    assert _said(catalog) == [("test.boxb", f"not_published names an unknown fact: {name}")]


SERIES_FACTS = ["profile", "connection_system", "connection_system_published", "joint_hardware", "finishes",
                "cross_section_reference", "width", "height", "chord_od", "chord_wall", "brace_od",
                "diagonal_faces", "load_document"]


@pytest.mark.parametrize("name", [*SERIES_FACTS, "length", "weight"])
def test_a_series_fact_that_is_listed_and_recorded_is_an_error(mutate, tmp_path, name):
    catalog = mutate(tmp_path, (BOXB, PANELS, f'not_published = ["brace_panels", "{name}"]'))
    assert _said(catalog) == [("test.boxb", f"{name} is recorded and also listed in not_published")]


@pytest.mark.parametrize("name", ["part_numbers", "size", "extent", "ways", "brace_panels", "power"])
def test_a_series_may_list_a_product_fact_that_none_records(mutate, tmp_path, name):
    listed = '["brace_panels"]' if name == "brace_panels" else f'["brace_panels", "{name}"]'
    catalog = mutate(tmp_path, (BOXB, PANELS, f"not_published = {listed}"))
    assert _said(catalog) == []


def test_a_series_entry_for_a_product_fact_is_an_error_when_any_product_records_it(mutate, tmp_path):
    catalog = mutate(tmp_path, (BOX, 'name = "1 m straight"', 'name = "1 m straight"\nbrace_panels = 2'))
    assert _said(catalog) == [("test.box", "brace_panels is recorded and also listed in not_published")]


@pytest.mark.parametrize("name", ["weight", "length"])
def test_a_product_fact_that_is_listed_and_recorded_is_an_error(mutate, tmp_path, name):
    catalog = mutate(tmp_path, _listed_on_boxb_product(f'["{name}"]'))
    assert _said(catalog) == [("test.boxb.2000", f"{name} is recorded and also listed in not_published")]


def _drafted(*listed):
    """test.box.c3 is a draft with a reason already."""
    return (BOX, 'status_reason = "waiting for the second check"',
            f'status_reason = "size not printed"\nnot_published = {list(listed)}'.replace("'", '"'))


SIZE_Z = (BOX, ', z = { mm = 300.0, published = "300 mm", source = "ds", page = "1" }', "")


def test_a_size_with_an_axis_missing_may_be_listed(mutate, tmp_path):
    assert _said(mutate(tmp_path, SIZE_Z, _drafted("size"))) == []


def test_a_size_with_every_axis_may_not_be_listed(mutate, tmp_path):
    assert _said(mutate(tmp_path, _drafted("size"))) == [
        ("test.box.c3", "size is recorded and also listed in not_published")]


def _unrecorded(name):
    return f"{name} is not recorded and not listed in not_published"


@pytest.mark.parametrize("name,line", [
    ("chord_wall", 'chord_wall = { mm = 3.0, estimated = true, basis = "scaled from the end view, ds p1" }'),
    ("diagonal_faces", 'diagonal_faces = "all"'),
])
def test_an_absent_series_fact_the_generator_reads_is_warned_of(mutate, tmp_path, name, line):
    catalog = mutate(tmp_path, (BOXB, line, ""))
    assert _said(catalog) == [] and _said(catalog, "warning") == [("test.boxb", _unrecorded(name))]


def test_absent_brace_panels_are_warned_of_on_each_straight_only(mutate, tmp_path):
    catalog = mutate(tmp_path, (BOX, PANELS, "not_published = []"))
    assert _said(catalog, "warning") == [
        ("test.box.3000", _unrecorded("brace_panels")), ("test.box.1000", _unrecorded("brace_panels"))]


def test_brace_panels_listed_on_the_product_are_no_warning(mutate, tmp_path):
    catalog = mutate(tmp_path, (BOXB, PANELS, "not_published = []"), _listed_on_boxb_product('["brace_panels"]'))
    assert _said(catalog) == [] and _said(catalog, "warning") == []


def test_a_missing_fact_reported_as_an_error_is_not_warned_of_too(mutate, tmp_path):
    catalog = mutate(tmp_path, (BOXB, "brace_od   =", "#brace_od ="), (BOXB, "weight =", "#weight ="),
                     (BOXB, "length =", "#length ="))
    assert _said(catalog, "warning") == []
    assert sorted(message for _, message in _said(catalog)) == [
        "brace_od is missing", "length is missing", "weight is missing"]


def test_a_profile_without_a_generator_reads_no_facts(mutate, tmp_path):
    catalog = mutate(tmp_path, (BOXB, 'profile = "box"', 'profile = "ladder"'),
                     (BOXB, 'diagonal_faces = "all"', ""), (BOXB, PANELS, "not_published = []"))
    assert _said(catalog, "warning") == []


NAME_2M = 'name = "2 m straight"'
FIGURE = '{ mm = 100.0, published = "100 mm", source = "ds", page = "1" }'
NAME_C3 = 'name = "3 way corner"'


@pytest.mark.parametrize("file,anchor,line,field,kind", [
    (BOXB, NAME_2M, 'ways = ["+x", "-x"]', "ways", "straight"),
    (BOXB, NAME_2M, f"size = {{ x = {FIGURE} }}", "size", "straight"),
    (BOXB, NAME_2M, f'extent = {{ "+x" = {FIGURE} }}', "extent", "straight"),
    (BOX, NAME_C3, f"length = {FIGURE}", "length", "junction"),
    (BOX, NAME_C3, "brace_panels = 2", "brace_panels", "junction"),
    (BOXB, NAME_2M, 'through = "x"', "through", "straight"),
    (BOX, NAME_C3, "frame_centres = [48, 212]", "frame_centres", "junction"),
    (BOX, NAME_C3, "panel_nodes = [10, 150]", "panel_nodes", "junction"),
    (BOX, NAME_C3, "top_panel_nodes = [10, 150]", "top_panel_nodes", "junction"),
    (BOX, NAME_C3, "panel_run = 80", "panel_run", "junction"),
    (BOX, NAME_C3, "opposed_panel_offset = 0", "opposed_panel_offset", "junction"),
    (BOX, NAME_C3, "opposite_spans = [[15, 60]]", "opposite_spans", "junction"),
    (BOX, NAME_C3, "diagonal_spans = [[15, 60]]", "diagonal_spans", "junction"),
    (BOX, NAME_C3, "top_spans = [[15, 60]]", "top_spans", "junction"),
    (BOX, NAME_C3, "bottom_spans = [[15, 60]]", "bottom_spans", "junction"),
    (BOX, NAME_C3, "internal_frames = [91]", "internal_frames", "junction"),
    (BOX, NAME_C3, 'frame_cutback = { mm = 18, estimated = true, basis = "drawing" }', "frame_cutback", "junction"),
    (BOX, NAME_C3, f"plate_corner_cut = {FIGURE}", "plate_corner_cut", "junction"),
    (BOX, NAME_C3, f"plate_edge_radius = {FIGURE}", "plate_edge_radius", "junction"),
    (BOX, NAME_C3, f"bolt_edge_radius = {FIGURE}", "bolt_edge_radius", "junction"),
    (BOX, NAME_C3, f"corner_plate_offset = {FIGURE}", "corner_plate_offset", "junction"),
    (BOX, NAME_C3, f"corner_plate_radius = {FIGURE}", "corner_plate_radius", "junction"),
    (BOX, NAME_C3, f"corner_plate_gap = {FIGURE}", "corner_plate_gap", "junction"),
    (BOX, NAME_C3, "castors = [[81, -74, 13]]", "castors", "junction"),
    (BOX, NAME_C3, 'castor_diameter = { mm = 76, estimated = true, basis = "drawing" }', "castor_diameter", "junction"),
    (BOX, NAME_C3, 'castor_tie_wall = { mm = 3.6, estimated = true, basis = "cut" }', "castor_tie_wall", "junction"),
    (BOX, NAME_C3, 'rolling_height = { mm = 395, published = "395 mm", source = "ds", page = "3" }',
     "rolling_height", "junction"),
    (BOX, NAME_C3, "cross_positions = [40]", "cross_positions", "junction"),
    (BOX, NAME_C3, "cross_positions = []", "cross_positions", "junction"),
    (BOX, NAME_C3, 'cross_faces = ["top"]', "cross_faces", "junction"),
    (BOX, NAME_C3, 'section_directions = ["up"]', "section_directions", "junction"),
    (BOX, NAME_C3, 'first_diagonal = "up"', "first_diagonal", "junction"),
    (BOX, NAME_C3, 'first_top_diagonal = "up"', "first_top_diagonal", "junction"),
    (BOX, NAME_C3, 'insert_pin_hole = { mm = 14, estimated = true, basis = "drawing" }', "insert_pin_hole", "junction"),
    (BOX, NAME_C3, 'insert_pin_shank = { mm = 13, estimated = true, basis = "drawing" }', "insert_pin_shank", "junction"),
])
def test_a_field_of_the_other_kind_is_an_error(mutate, tmp_path, file, anchor, line, field, kind):
    edits = [(file, anchor, f"{anchor}\n{line}")]
    if field == "brace_panels":
        edits.append((file, PANELS, "not_published = []"))
    assert f"unknown key {field!r} for a {kind}" in [m for _, m in _said(mutate(tmp_path, *edits))]


ESTIMATE = 'basis = "scaled from the end view, ds p1"'


@pytest.mark.parametrize("new,message", [
    (f'{ESTIMATE}, source = "nope"', "chord_wall names a source that does not exist: 'nope'"),
    (f'{ESTIMATE}, published_alt = "3 mm"', "chord_wall is estimated and has a published figure"),
    (f'{ESTIMATE}, published = "3 mm"', "chord_wall is estimated and has a published figure"),
    ('basis = "   "', "chord_wall is estimated and lacks basis"),
])
def test_the_rules_for_an_estimate(mutate, tmp_path, new, message):
    assert _said(mutate(tmp_path, (BOXB, ESTIMATE, new))) == [("test.boxb", message)]


def test_an_estimate_may_name_a_source_that_exists(mutate, tmp_path):
    assert _said(mutate(tmp_path, (BOXB, ESTIMATE, f'{ESTIMATE}, source = "ds", page = "1"'))) == []


def test_a_series_id_used_by_two_files_is_an_error_in_each(mutate, tmp_path):
    catalog = mutate(tmp_path, (BOXB, 'id = "test.boxb"\n', 'id = "test.box"\n'),
                     (BOXB, 'id = "test.boxb.2000"', 'id = "test.box.2000"'))
    message = f"series ID is used by more than one file: {BOX}, {BOXB}"
    assert [(p.file, p.id, p.message) for p in validate(catalog) if p.level == "error"] == [
        (BOX, "test.box", message), (BOXB, "test.box", message)]


@pytest.mark.parametrize("value", ["test-plate-300 ", "Plate 300", "test_plate"])
def test_a_connection_system_must_be_a_slug(mutate, tmp_path, value):
    catalog = mutate(tmp_path, (BOXB, 'connection_system = "test-pin-300"', f'connection_system = "{value}"'))
    assert _said(catalog) == [
        ("test.boxb", f"connection_system {value!r} is not lowercase letters, digits and hyphens")]


@pytest.mark.parametrize("ident", ["acme.box", "testbox", "tes.box"])
def test_a_series_id_starts_with_its_brand_id(mutate, tmp_path, ident):
    catalog = mutate(tmp_path, (BOXB, 'id = "test.boxb"\n', f'id = "{ident}"\n'),
                     (BOXB, 'id = "test.boxb.2000"', f'id = "{ident}.2000"'))
    assert (ident, "series ID does not start with its brand_id 'test'") in _said(catalog)


@pytest.mark.parametrize("ident", ["test.", "test.Box", "test.box.2", "test.box_2", "test.box 2"])
def test_a_series_id_is_checked_even_without_products(mutate, fixtures_dir, tmp_path, ident):
    text = (fixtures_dir / BOXB).read_text(encoding="utf-8")
    header = text.partition("[[product]]")[0].replace('id = "test.boxb"', f'id = "{ident}"')
    catalog = mutate(tmp_path, (BOXB, text, header))
    assert _said(catalog) == [(ident, "series ID is not brand.series in lowercase letters, digits and hyphens")]


@pytest.mark.parametrize("field,line", [
    ("chord_wall", 'chord_wall = { mm = 3.0, estimated = true, basis = "scaled from the end view, ds p1" }'),
    ("diagonal_faces", 'diagonal_faces = "all"'),
    ("load_document", LOAD),
])
def test_an_unreadable_fact_is_not_warned_of_as_unrecorded(mutate, tmp_path, field, line):
    catalog = mutate(tmp_path, (BOXB, line, f"{field} = 3"))
    assert _said(catalog) == [("test.boxb", f"{field} has the wrong type")] and _said(catalog, "warning") == []


# The optional facts of the bracing and the connection plates.

BRACE_LINE = 'brace_od   = { mm = 25.0, published = "25 mm", source = "ds", page = "1" }'
NEW_SIZES = ["brace_pitch", "brace_wall", "end_plate", "end_plate_bar", "bolt_centres", "bolt_hole", "cross_od",
             "diagonal_run", "brace_inset", "diagonal_foot", "bolt_centres_inner"]
# What a series must record beside a fact, so that the fact alone is not refused.
PLATE = 'end_plate = { mm = 10.0, estimated = true, basis = "scaled" }'
COMPANIONS = {
    "end_plate_bar": [PLATE], "bolt_centres": [PLATE],
    # 40 mm holes 250 mm apart lie in the 50 mm bars of a 300 mm plate.
    "bolt_hole": [PLATE, 'bolt_centres = { mm = 250.0, estimated = true, basis = "scaled" }'],
    "diagonal_foot": ["frame_every = 2"],
    "bolt_centres_inner": [PLATE, 'end_plate_bars = "corners"',
                           'end_plate_bar = { mm = 140.0, estimated = true, basis = "scaled" }',
                           'bolt_centres = { mm = 180.0, estimated = true, basis = "scaled" }'],
}


@pytest.mark.parametrize("finish", ["black", "natural aluminium", "Black", " ", "red"])
def test_finish_belongs_to_the_series(mutate, tmp_path, finish):
    cat = mutate(tmp_path, (BOXB, NAME_2M, f'{NAME_2M}\nfinish = "{finish}"'))
    product = next(p for p in cat.products if p.id == "test.boxb.2000")
    assert product.finish == finish
    if finish in product.series.finishes:
        assert validate(cat) == []
    else:
        assert _said(cat) == [(product.id, "finish must name one of the series finishes")]


def _added(*lines):
    """The edit of boxb.toml that adds lines to its series."""
    return (BOXB, BRACE_LINE, "\n".join([BRACE_LINE, *lines]))


def _series_b(catalog):
    return next(s for s in catalog.series if s.id == "test.boxb")


@pytest.mark.parametrize("name", NEW_SIZES)
@pytest.mark.parametrize("figure", ['mm = 40.0, published = "40 mm", source = "ds", page = "1"',
                                    'mm = 40.0, estimated = true, basis = "scaled"'], ids=["cited", "estimated"])
def test_a_new_size_is_loaded_and_valid_cited_or_estimated(mutate, tmp_path, name, figure):
    catalog = mutate(tmp_path, _added(*COMPANIONS.get(name, []), f"{name} = {{ {figure} }}"))
    assert getattr(_series_b(catalog), name).value == 40.0 and _said(catalog) == []


@pytest.mark.parametrize("name", NEW_SIZES)
@pytest.mark.parametrize(("figure", "message"), [
    ('mm = 0.0, estimated = true, basis = "scaled"', "{} must be a finite number above zero"),
    ("mm = 40.0, estimated = true", "{} is estimated and lacks basis"),
    ("mm = 40.0", "{} lacks published"),
])
def test_a_new_size_is_held_to_the_rules_for_a_figure(mutate, tmp_path, name, figure, message):
    catalog = mutate(tmp_path, _added(f"{name} = {{ {figure} }}"))
    assert ("test.boxb", message.format(name)) in _said(catalog)


@pytest.mark.parametrize("name", NEW_SIZES)
def test_a_new_size_may_be_listed_as_not_published_unless_it_is_recorded(mutate, tmp_path, name):
    listed = (BOXB, PANELS, f'not_published = ["brace_panels", "{name}"]')
    assert _said(mutate(tmp_path / "listed", listed)) == []
    line = f'{name} = {{ mm = 40.0, estimated = true, basis = "scaled" }}'
    both = mutate(tmp_path / "both", listed, _added(*COMPANIONS.get(name, []), line))
    assert _said(both) == [("test.boxb", f"{name} is recorded and also listed in not_published")]


def test_brace_verticals_is_false_unless_the_series_says_true(mutate, tmp_path):
    assert _series_b(mutate(tmp_path / "absent")).brace_verticals is False
    for text, value in (("true", True), ("false", False)):
        catalog = mutate(tmp_path / text, _added(f"brace_verticals = {text}"))
        assert _series_b(catalog).brace_verticals is value and _said(catalog) == []


@pytest.mark.parametrize("value", ['"yes"', "1", "[true]"])
def test_brace_verticals_of_another_type_is_an_error(mutate, tmp_path, value):
    catalog = mutate(tmp_path, _added(f"brace_verticals = {value}"))
    assert _said(catalog) == [("test.boxb", "brace_verticals has the wrong type")]


SIDES = (BOXB, 'diagonal_faces = "all"', 'diagonal_faces = "sides"')
ALTERNATING = 'cross_tubes = "alternating"'
EVERY_THIRD = 'cross_tubes = "paired-every-third"'
EVERY_FOURTH = 'cross_tubes = "paired-every-fourth"'
FROM_CENTRE = 'cross_tubes = "paired-from-centre"'


def _first_diagonal(value):
    return (BOXB, NAME_2M, f"{NAME_2M}\nfirst_diagonal = {value}")


@pytest.mark.parametrize("first", ['"up"', '"down"'])
def test_first_diagonal_with_each_cross_tube_arrangement(mutate, tmp_path, first):
    edits = [SIDES, _first_diagonal(first)]
    assert _said(mutate(tmp_path / "paired", *edits)) == []
    assert _said(mutate(tmp_path / "alternating", *edits, _added(ALTERNATING))) == []
    assert _said(mutate(tmp_path / "every-second", *edits, _added('cross_tubes = "paired-every-second"'))) == []
    assert _said(mutate(tmp_path / "every-third", *edits, _added(EVERY_THIRD))) == []
    assert _said(mutate(tmp_path / "every-fourth", *edits, _added(EVERY_FOURTH))) == []
    assert _said(mutate(tmp_path / "from-centre", *edits, _added(FROM_CENTRE))) == []


@pytest.mark.parametrize("layout", ["paired-every-fourth", "paired-from-centre"])
def test_symmetric_cross_pairs_need_even_panels(mutate, tmp_path, layout):
    odd = mutate(tmp_path, SIDES, _added(f'cross_tubes = "{layout}"'), (BOXB, PANELS, ""),
                 (BOXB, NAME_2M, NAME_2M + "\nbrace_panels = 7"))
    assert _said(odd) == [("test.boxb.2000", f"{layout} needs an even brace_panels count")]


def test_alternating_tube_wall_needs_a_larger_outside_diameter(mutate, tmp_path):
    wall = 'cross_wall = { mm = 2, published = "2 mm", source = "ds", page = "1" }'
    od = 'cross_od = { mm = 34, published = "34 mm", source = "ds", page = "1" }'
    assert _said(mutate(tmp_path / "good", SIDES, _added(ALTERNATING, od, wall))) == []
    for path, fields in (("missing", []), ("small", [od.replace("34", "4")])):
        problems = _said(mutate(tmp_path / path, SIDES, _added(ALTERNATING, wall, *fields)))
        assert any("cross_wall" in msg for _, msg in problems)


def test_centre_cross_pair_needs_even_panels_and_allows_short_diagonals(mutate, tmp_path):
    layout = _added(EVERY_THIRD, f"diagonal_run = {FIGURE}")
    assert _said(mutate(tmp_path / "estimated", SIDES, layout)) == []
    count = (BOXB, PANELS, "")
    assert _said(mutate(tmp_path / "even", SIDES, layout, count,
                        (BOXB, NAME_2M, NAME_2M + "\nbrace_panels = 8"))) == []
    odd = mutate(tmp_path / "odd", SIDES, layout, count, (BOXB, NAME_2M, NAME_2M + "\nbrace_panels = 7"))
    assert _said(odd) == [("test.boxb.2000", "paired-every-third needs an even brace_panels count")]


@pytest.mark.parametrize("faces", ['diagonal_faces = "all"', 'diagonal_faces = "all-opposed"',
                                   'diagonal_faces = "top-bottom"', ""])
@pytest.mark.parametrize("layout", [ALTERNATING, 'cross_tubes = "paired-every-second"', EVERY_THIRD, EVERY_FOURTH,
                                    FROM_CENTRE])
def test_cross_tubes_and_first_diagonal_reject_other_faces(mutate, tmp_path, faces, layout):
    catalog = mutate(tmp_path, (BOXB, 'diagonal_faces = "all"', faces), _added(layout), _first_diagonal('"up"'))
    expected = [("test.boxb", 'cross_tubes needs diagonal_faces = "sides"')]
    if faces == 'diagonal_faces = "all-opposed"':
        expected.append(("test.boxb.2000", "first_diagonal needs panel_nodes on opposed faces"))
    elif faces != 'diagonal_faces = "all"':
        expected.append(("test.boxb.2000", 'first_diagonal needs diagonal_faces = "sides", "sides-and-top", "all", '
                                          '"all-rotated" or "all-opposed"'))
    assert _said(catalog) == expected


def test_all_faces_can_start_down(mutate, tmp_path):
    assert _said(mutate(tmp_path, _first_diagonal('"down"'))) == []


@pytest.mark.parametrize("edit,ident,message", [
    (_added("cross_tubes = true"), "test.boxb", "cross_tubes has the wrong type"),
    (_added('cross_tubes = "paired"'), "test.boxb", "cross_tubes 'paired' is not one of: alternating, "
                                                     "alternating-frames, paired-every-second, paired-every-third, "
                                                     "paired-every-fourth, paired-from-centre, "
                                                     "paired-frames, full-frames, raised-backbone, cable-ladder, rolling-frames, leg-sockets, square-sockets, video-sockets, bottom, ladder, top-ladder, crossed-ends"),
    (_first_diagonal("1"), "test.boxb.2000", "first_diagonal has the wrong type"),
    (_first_diagonal('"left"'), "test.boxb.2000", "first_diagonal 'left' is not one of: up, down"),
    (_added(EVERY_THIRD, "brace_verticals = true"), "test.boxb", "cross_tubes cannot be used with brace_verticals"),
    (_added(ALTERNATING, "brace_verticals = true"), "test.boxb", "cross_tubes cannot be used with brace_verticals"),
    (_added(ALTERNATING, f"diagonal_run = {FIGURE}"), "test.boxb", "cross_tubes cannot be used with diagonal_run"),
])
def test_invalid_cross_tubes_or_first_diagonal(mutate, tmp_path, edit, ident, message):
    assert _said(mutate(tmp_path, SIDES, edit)) == [(ident, message)]


@pytest.mark.parametrize("name,edit", [
    ("cross_tubes", _added(ALTERNATING)), ("first_diagonal", _first_diagonal('"up"')),
])
def test_cross_tubes_or_first_diagonal_may_be_listed_unless_recorded(mutate, tmp_path, name, edit):
    listed = (BOXB, PANELS, f'not_published = ["brace_panels", "{name}"]')
    assert _said(mutate(tmp_path / "listed", SIDES, listed)) == []
    assert _said(mutate(tmp_path / "both", SIDES, listed, edit)) == [
        ("test.boxb", f"{name} is recorded and also listed in not_published")]


THICKER = "end_plate is thicker than half the product"


def _plate(file, anchor, mm):
    line = f'end_plate = {{ mm = {mm}, estimated = true, basis = "scaled" }}'
    return (file, anchor, f"{anchor}\n{line}")


@pytest.mark.parametrize(("mm", "refused"), [(499.0, []), (500.0, ["test.box.1000"]), (501.0, ["test.box.1000"])])
def test_a_straight_must_be_longer_than_its_two_plates(mutate, tmp_path, mm, refused):
    # test.box has straights of 1 m and 3 m; test.box.c3 is 320 x 310 x 300 mm.
    catalog = mutate(tmp_path, _plate(BOX, BRACE_LINE, mm))
    assert [p.id for p in _errors(catalog) if p.message == THICKER and p.id != "test.box.c3"] == refused


@pytest.mark.parametrize(("ways", "mm", "refused"), [
    ('["+x", "-x", "+y"]', 154.0, False), ('["+x", "-x", "+y"]', 155.0, True),     # y is 310 mm
    ('["+x", "-x"]', 159.0, False), ('["+x", "-x"]', 160.0, True),                 # x is 320 mm
    ('["+x", "+z"]', 149.0, False), ('["+x", "-z"]', 150.0, True),                 # z is 300 mm
])
def test_a_junction_must_be_longer_than_two_plates_on_the_axis_of_each_way(mutate, tmp_path, ways, mm, refused):
    catalog = mutate(tmp_path, _plate(BOX, BRACE_LINE, mm), (BOX, 'ways = ["+x", "-x", "+y"]', f"ways = {ways}"))
    said = [p.message for p in _errors(catalog) if p.id == "test.box.c3"]
    # Two plates of 154 mm or more leave the two ways on x less than two chords between them.
    behind = [_less("x", left) for plate, left in ((154.0, 12), (155.0, 10), (159.0, 2), (160.0, 0)) if plate == mm]
    assert said == behind + ([THICKER] if refused else [])


# not_recorded: the maker prints a figure, and the record leaves it out.

NOTES = 'notes = "the page prints one size for every block"'


def _unused(listed, *, notes=True):
    """test.box.c3, a draft with a reason already, with `listed` as its not_recorded."""
    return (BOX, 'status_reason = "waiting for the second check"',
            f'status_reason = "size not usable"\nnot_recorded = {listed}' + (f"\n{NOTES}" if notes else ""))


NO_SIZE = (BOX, "size = { x =", "#size = { x =")
NO_C3_WEIGHT = (BOX, 'weight = { kg = 8.0, published = "8 kg", source = "ds", page = "1" }', "")


def test_not_recorded_is_read_as_not_published_is(mutate, tmp_path):
    catalog = mutate(tmp_path, NO_SIZE, _unused('["size"]'))
    held = {p.id: p.not_recorded for p in catalog.products}
    assert held["test.box.c3"] == ("size",) and held["test.box.3000"] == ()


def test_a_not_recorded_that_is_no_list_of_names_is_reported(mutate, tmp_path):
    catalog = mutate(tmp_path, _unused("4"))
    assert _said(catalog) == [("test.box.c3", "not_recorded has the wrong type")]


def test_a_series_has_no_not_recorded(mutate, tmp_path):
    catalog = mutate(tmp_path, (BOXB, PANELS, f'{PANELS}\nnot_recorded = ["width"]'))
    assert _said(catalog) == [("test.boxb", "unknown key 'not_recorded'")]


def test_an_explained_draft_junction_may_leave_a_printed_size_out(mutate, tmp_path):
    catalog = mutate(tmp_path, NO_SIZE, _unused('["size"]'))
    assert _said(catalog) == [] and _said(catalog, "warning") == []


@pytest.mark.parametrize("name, edit", [
    ("weight", NO_C3_WEIGHT),
    ("ways", (BOX, 'ways = ["+x", "-x", "+y"]', "")),
])
def test_a_required_fact_in_not_recorded_is_excused_on_an_explained_draft(mutate, tmp_path, name, edit):
    catalog = mutate(tmp_path, edit, _unused(f'["{name}"]'))
    assert _said(catalog) == [] and _said(catalog, "warning") == []


def test_not_recorded_excuses_no_missing_fact_on_a_product_that_is_no_draft(mutate, tmp_path):
    catalog = mutate(tmp_path, (BOXB, 'weight = {', '#weight = {'),
                     (BOXB, STATUS_B, f'{STATUS_B}\nnot_recorded = ["weight"]\n{NOTES}'))
    assert ("test.boxb.2000", "weight is missing") in _said(catalog)
    assert _said(catalog, "warning") == []


@pytest.mark.parametrize("name", ["wieght", "width", "load_document", "notes", "size.x", ""])
def test_not_recorded_names_only_facts_of_a_product(mutate, tmp_path, name):
    catalog = mutate(tmp_path, _unused(f'["{name}"]'))
    assert _said(catalog) == [("test.box.c3", f"not_recorded names an unknown fact: {name}")]


@pytest.mark.parametrize("name", ["weight", "size", "ways"])
def test_a_fact_that_is_recorded_may_not_be_in_not_recorded(mutate, tmp_path, name):
    catalog = mutate(tmp_path, _unused(f'["{name}"]'))
    assert _said(catalog) == [("test.box.c3", f"{name} is recorded and also listed in not_recorded")]


def test_a_size_with_an_axis_missing_may_be_in_not_recorded(mutate, tmp_path):
    assert _said(mutate(tmp_path, SIZE_Z, _unused('["size"]'))) == []


@pytest.mark.parametrize("edits", [
    (NO_SIZE, _unused('["size"]\nnot_published = ["size"]')),
    # The series' list speaks for each of its products, so it may not say the opposite either.
    (NO_C3_WEIGHT, (BOX, 'not_published = ["brace_panels"]', 'not_published = ["brace_panels", "power"]'),
     _unused('["power", "weight"]\nnot_published = ["weight"]')),
])
def test_a_fact_may_not_be_in_both_lists(mutate, tmp_path, edits):
    catalog = mutate(tmp_path, *edits)
    names = ["size"] if len(edits) == 2 else ["power", "weight"]
    assert _said(catalog) == [
        ("test.box.c3", f"{name} is listed in both not_published and not_recorded") for name in names]


@pytest.mark.parametrize("notes", ["", 'notes = "  "'])
def test_not_recorded_needs_notes(mutate, tmp_path, notes):
    catalog = mutate(tmp_path, NO_SIZE, _unused(f'["size"]\n{notes}', notes=False))
    assert _said(catalog) == [
        ("test.box.c3", "not_recorded needs notes that say what the maker prints and why it is not used")]


def test_an_empty_not_recorded_needs_no_notes(mutate, tmp_path):
    assert _said(mutate(tmp_path, _unused("[]", notes=False))) == []


# The bars of a connection plate and its bolt holes. boxb is 300 mm square with 50 mm chords.

def _figures(**mm):
    """An estimated line for each name, of so many millimetres."""
    return [f'{name} = {{ mm = {value}, estimated = true, basis = "scaled" }}' for name, value in mm.items()]


def _bars(value):
    return [] if value is None else [f'end_plate_bars = "{value}"']


def _plate_said(mutate, folder, *lines):
    return _said(mutate(folder, _added(*lines)))


def test_the_bars_of_a_plate_are_one_of_five(mutate, tmp_path):
    for value in ("all", "sides", "top-bottom"):
        assert _plate_said(mutate, tmp_path / value, PLATE, *_bars(value)) == []
    assert _plate_said(mutate, tmp_path / "both", PLATE, *_bars("both")) == [
        ("test.boxb", "end_plate_bars 'both' is not one of: all, sides, top-bottom, corners, clipped-corners")]


@pytest.mark.parametrize(("name", "lines"), [
    ("end_plate_bars", _bars("sides")),
    ("end_plate_bar", _figures(end_plate_bar=80.0)),
    ("end_plate_recess", _figures(end_plate_recess=10.0)),
    ("bolt_centres", _figures(bolt_centres=180.0)),
    ("bolt_hole", _figures(bolt_hole=16.0)),
])
def test_a_fact_of_a_plate_needs_the_plate(mutate, tmp_path, name, lines):
    said = _plate_said(mutate, tmp_path / "without", *lines)
    assert [message for _, message in said if message.endswith("needs end_plate")] == [f"{name} needs end_plate"]
    assert not any("end_plate" in m and m.endswith("needs end_plate") for _, m in
                   _plate_said(mutate, tmp_path / "with", PLATE, *lines))


def test_a_bolt_hole_needs_its_centres(mutate, tmp_path):
    assert _plate_said(mutate, tmp_path / "hole", PLATE, *_figures(bolt_hole=16.0)) == [
        ("test.boxb", "bolt_hole needs bolt_centres")]
    assert _plate_said(mutate, tmp_path / "centres", PLATE, *_figures(bolt_centres=180.0)) == []


WIDE = "end_plate_bar is wider than half the section"


@pytest.mark.parametrize("bars", ["sides", "top-bottom", "all", None])
def test_a_bar_is_no_wider_than_half_the_section(mutate, tmp_path, bars):
    assert _plate_said(mutate, tmp_path / "most", PLATE, *_bars(bars), *_figures(end_plate_bar=150.0)) == []
    assert _plate_said(mutate, tmp_path / "over", PLATE, *_bars(bars), *_figures(end_plate_bar=151.0)) == [
        ("test.boxb", WIDE)]


@pytest.mark.parametrize(("bars", "refused"), [("sides", False), ("top-bottom", True), ("all", True), (None, True)])
def test_the_side_of_the_section_across_the_bars_counts(mutate, tmp_path, bars, refused):
    # 300 mm wide and 200 mm high: a bar of 101 mm is too wide only across the height.
    height = (BOXB, 'height = { mm = 300.0, published = "300 mm"', 'height = { mm = 200.0, published = "200 mm"')
    catalog = mutate(tmp_path, height, _added(PLATE, *_bars(bars), *_figures(end_plate_bar=101.0)))
    assert _said(catalog) == ([("test.boxb", WIDE)] if refused else [])


def test_the_section_of_chord_centres_is_grown_before_a_bar_is_held_to_it(mutate, tmp_path):
    centres = (BOXB, 'cross_section_reference = "outside"', 'cross_section_reference = "centres"')
    for mm, refused in ((175.0, []), (176.0, [("test.boxb", WIDE)])):
        catalog = mutate(tmp_path / str(mm), centres, _added(PLATE, *_figures(end_plate_bar=mm)))
        assert _said(catalog) == refused


MISS = "the bolt holes do not lie in the bars of the plate"


@pytest.mark.parametrize(("bars", "sizes", "refused"), [
    ("sides", {"bolt_centres": 180.0}, True),                             # bars 50 mm, as the chords
    ("sides", {"bolt_centres": 180.0, "end_plate_bar": 80.0}, False),
    ("all", {"bolt_centres": 180.0, "end_plate_bar": 80.0}, False),
    ("sides", {"bolt_centres": 290.0, "end_plate_bar": 80.0}, True),
    ("top-bottom", {"bolt_centres": 180.0, "end_plate_bar": 80.0}, False),
    ("top-bottom", {"bolt_centres": 180.0}, True),
    (None, {"bolt_centres": 250.0}, False),
    (None, {"bolt_centres": 180.0}, True),
    ("sides", {"bolt_centres": 156.0, "end_plate_bar": 80.0}, True),      # touches the inner edge
])
def test_the_bolt_holes_lie_in_the_bars(mutate, tmp_path, bars, sizes, refused):
    said = _plate_said(mutate, tmp_path, PLATE, *_bars(bars), *_figures(**sizes, bolt_hole=16.0))
    assert said == ([("test.boxb", MISS)] if refused else [])


@pytest.mark.parametrize("bars", [None, "all", "top-bottom"])
def test_a_recess_needs_side_bars(mutate, tmp_path, bars):
    said = _plate_said(mutate, tmp_path, PLATE, *_bars(bars), *_figures(end_plate_recess=10.0))
    assert said == [("test.boxb", 'end_plate_recess needs end_plate_bars = "sides"')]


def test_a_recess_needs_a_chord_even_on_an_explained_draft(mutate, tmp_path):
    catalog = mutate(tmp_path, _added(PLATE, *_bars("sides"), *_figures(end_plate_recess=10.0)),
                     (BOXB, "chord_od   =", "#chord_od ="),
                     (BOXB, PANELS, 'not_published = ["brace_panels", "chord_od"]'),
                     (BOXB, STATUS_B, 'status = "draft"\nstatus_reason = "no chord diameter"'))
    assert _said(catalog) == [("test.boxb", "end_plate_recess needs chord_od")]


@pytest.mark.parametrize("mm", [0, -1, "nan", "inf"])
def test_a_recess_is_a_positive_size(mutate, tmp_path, mm):
    said = _plate_said(mutate, tmp_path, PLATE, *_bars("sides"), *_figures(end_plate_recess=mm))
    assert said == [("test.boxb", "end_plate_recess must be a finite number above zero")]


@pytest.mark.parametrize("line,message", [
    ("end_plate_recess = 5", "end_plate_recess has the wrong type"),
    ("end_plate_recess = { mm = 5, estimated = true }", "end_plate_recess is estimated and lacks basis"),
])
def test_a_recess_needs_a_quantity_and_an_estimate_needs_a_basis(mutate, tmp_path, line, message):
    assert _plate_said(mutate, tmp_path, PLATE, *_bars("sides"), line) == [("test.boxb", message)]


def test_a_recess_may_be_listed_only_when_absent(mutate, tmp_path):
    listed = (BOXB, PANELS, 'not_published = ["brace_panels", "end_plate_recess"]')
    assert _said(mutate(tmp_path / "listed", listed)) == []
    line = _added(PLATE, *_bars("sides"), *_figures(end_plate_recess=10.0))
    assert _said(mutate(tmp_path / "both", listed, line)) == [
        ("test.boxb", "end_plate_recess is recorded and also listed in not_published")]


@pytest.mark.parametrize("bar,recess,message", [
    (50, 24.9, None),
    (49, 10, "end_plate_bar is narrower than chord_od for a recessed plate"),
    (50, 25, "end_plate_recess must be less than half of chord_od"),
    (80, 26, "end_plate_recess must be less than half of chord_od"),
])
def test_a_recess_fits_the_rounded_end(mutate, tmp_path, bar, recess, message):
    figures = _figures(end_plate_bar=bar, end_plate_recess=recess)
    said = _plate_said(mutate, tmp_path, PLATE, *_bars("sides"), *figures)
    assert said == ([("test.boxb", message)] if message else [])


@pytest.mark.parametrize("deep,message", [
    (20, None),
    (0, "end_plate_return must be a finite number above zero"),
    (990, "end_plate and end_plate_return together must be less than half the length"),
])
def test_a_recessed_bar_can_have_a_return_of_its_own_depth(mutate, tmp_path, deep, message):
    said = _plate_said(mutate, tmp_path, PLATE, *_bars("sides"), *_figures(end_plate_recess=10, end_plate_return=deep))
    assert {text for _, text in said} == ({message} if message else set())


def test_a_return_without_a_recess_belongs_to_a_chamfered_plate(mutate, tmp_path):
    said = _plate_said(mutate, tmp_path, PLATE, *_bars("sides"), *_figures(end_plate_return=20))
    assert "chamfered end plates need end_plate_inset" in [text for _, text in said]


@pytest.mark.parametrize("reference,clear_height", [([], 250), ([CENTRES], 300)])
@pytest.mark.parametrize("offset", [-1, 0, 1])
def test_bolt_holes_must_clear_the_rounded_ends(mutate, tmp_path, reference, clear_height, offset):
    # Without a bar width the bar is as wide as the chord. A hole touching an end does not fit.
    holes = _figures(bolt_centres=clear_height - 16 + offset, bolt_hole=16)
    flat = [PLATE, *_bars("sides"), *holes]
    assert _said(mutate(tmp_path / "flat", *reference, _added(*flat))) == []
    rounded = _added(*flat, *_figures(end_plate_recess=10))
    assert _said(mutate(tmp_path / "rounded", *reference, rounded)) == (
        [] if offset < 0 else [("test.boxb", MISS)])


# On a 300 mm square the right bar spans 47 to 132 mm. Its inner return extends to 57 mm.
END_SIZES = dict(end_plate_inset=18, end_plate_height=264, end_plate_chamfer=58, end_plate_return=25,
                 end_frame_depth=50, end_frame_width=25)


def _chamfered(alignment="outside", bars="sides", **changes):
    sizes = dict(end_plate=10, end_plate_bar=85, bolt_centres=170, bolt_hole=16) | END_SIZES | changes
    lines = _bars(bars) + _figures(**{name: mm for name, mm in sizes.items() if mm is not None})
    if alignment is not None:
        lines.append(f'end_frame_alignment = "{alignment}"')
    return lines


PLATE_EDGES = dict(plate_corner_cut=56, plate_edge_radius=2, bolt_edge_radius=1)


def test_side_bar_return_height_is_independent_of_the_bar_height(mutate, tmp_path):
    cat = mutate(tmp_path, _added(*_chamfered(end_plate_return_height=232)))
    assert validate(cat) == []
    height = next(s for s in cat.series if s.id == "test.boxb").end_plate_return_height
    assert (height.value, height.unit, height.estimated) == (232, "mm", True)


@pytest.mark.parametrize("changes,why", [
    ({"end_plate_return_height": 0}, "above zero"),
    ({"end_plate_return_height": 251}, "frame"),
    ({"end_plate_return_height": 246, "end_plate_height": 244, "end_plate_chamfer": 50}, "bar"),
    ({"end_plate_return_height": 200, "bars": "top-bottom"}, "sides"),
    ({"end_plate_return_height": 200, "end_plate_return": None}, "needs end_plate_return"),
    ({"end_plate_return_height": 200, "end_plate_recess": 10, "alignment": None, "end_plate_inset": None,
      "end_plate_height": None, "end_plate_chamfer": None, "end_frame_depth": None, "end_frame_width": None},
     "chamfered"),
])
def test_return_height_needs_a_side_flange_and_room_behind_the_bar(mutate, tmp_path, changes, why):
    said = _plate_said(mutate, tmp_path, *_chamfered(**changes))
    assert any("end_plate_return_height" in msg and why in msg for _, msg in said)


def _rounded(**changes):
    sizes = PLATE_EDGES | changes
    lines = _figures(**{name: mm for name, mm in sizes.items() if mm is not None})
    return BOXB, NAME_2M, "\n".join([NAME_2M, *lines])


@pytest.mark.parametrize("bars", ["sides", "top-bottom"])
def test_rounded_plate_edges_apply_to_one_straight_only(mutate, tmp_path, bars):
    cat = mutate(tmp_path, _added(*_chamfered(bars=bars, end_frame_wall=3, end_frame_cut=11)), _rounded())
    assert validate(cat) == []
    p = next(p for p in cat.products if p.id == "test.boxb.2000")
    assert p.series.end_plate_chamfer.value == 58
    assert p.series.end_frame_wall.value == 3 and p.series.end_frame_cut.value == 11
    for name, mm in PLATE_EDGES.items():
        q = getattr(p, name)
        assert (q.value, q.unit, q.estimated) == (mm, "mm", True)


def test_plate_fitting_overrides_both_bar_inset_and_hole_diameter(mutate, tmp_path):
    change = _rounded(bolt_edge_radius=None, bolt_edge_bevel=2, plate_return_radius=5,
                      **{"end_fitting.end_plate_inset": 17, "end_fitting.bolt_hole": 18})
    cat = mutate(tmp_path, _added(*_chamfered()), change)
    assert validate(cat) == []
    piece = next(p for p in cat.products if p.id == "test.boxb.2000")
    assert (piece.series.end_plate_inset.value, piece.series.bolt_hole.value) == (18, 16)
    assert (effective_series(piece).end_plate_inset.value, effective_series(piece).bolt_hole.value) == (17, 18)


@pytest.mark.parametrize("changes,why", [
    ({"bolt_edge_bevel": 2}, "only one"),
    ({"bolt_edge_radius": None, "bolt_edge_bevel": 10}, "less than end_plate"),
    ({"plate_return_radius": 6}, "half"),
    ({"end_fitting.bolt_hole": 18}, "end_fitting needs end_plate_inset"),
    ({"end_fitting.bolt_hole": 70, "end_fitting.end_plate_inset": 17}, "bolt holes"),
    ({"end_fitting.bolt_hole": 18, "end_fitting.end_plate_inset": 17, "end_fitting.pin_hole": 12}, "receiver"),
])
def test_plate_fitting_checks_mouth_return_and_through_clearance(mutate, tmp_path, changes, why):
    cat = mutate(tmp_path, _added(*_chamfered()), _rounded(**changes))
    assert any(ident == "test.boxb.2000" and why in msg for ident, msg in _said(cat))


@pytest.mark.parametrize("name", PLATE_EDGES)
def test_rounded_plate_sizes_need_all_three_estimates(mutate, tmp_path, name):
    plates = _added(*_chamfered())
    cat = mutate(tmp_path, plates, _rounded(**{name: None}))
    assert any("must be given together" in msg for _, msg in _said(cat))
    cat = mutate(tmp_path, plates, _rounded(**{name: "nan"}))
    assert ("test.boxb.2000", f"{name} must be a finite number above zero") in _said(cat)


@pytest.mark.parametrize("name,mm", [*PLATE_EDGES.items(), ("end_frame_cut", 11)])
def test_rounded_plate_sizes_and_end_cut_must_be_estimated(mutate, tmp_path, name, mm):
    plates = _added(*_chamfered(end_frame_cut=11, end_frame_wall=3))
    published = f'{name} = {{ mm = {mm}, published = "{mm} mm", source = "ds", page = "1" }}'
    edit = (BOXB, _figures(**{name: mm})[0], published)
    cat = mutate(tmp_path, plates, _rounded(), edit)
    assert any(msg == f"{name} must be estimated" for _, msg in _said(cat))


@pytest.mark.parametrize("width, fits", [(102, False), (105, True)])
def test_sloped_frame_cuts_leave_space_between_opposite_ends(mutate, tmp_path, width, fits):
    narrow = (BOXB, 'width  = { mm = 300.0, published = "300 mm"',
              f'width  = {{ mm = {width}, published = "{width} mm"')
    lines = _chamfered(end_frame_cut=11, end_frame_wall=2, end_plate=3, end_plate_bar=25,
                       end_plate_height=198, end_plate_chamfer=19, bolt_centres=37, bolt_hole=6)
    said = _said(mutate(tmp_path, narrow, _added(*lines)))
    assert said == ([] if fits else [("test.boxb", "opposite end frame cuts must leave room between them")])


def test_sloped_frame_accepts_a_published_tube_wall(mutate, tmp_path):
    lines = _chamfered(end_frame_cut=11)
    lines.append('end_frame_wall = { mm = 3, published = "3 mm", source = "ds", page = "1" }')
    assert _plate_said(mutate, tmp_path, *lines) == []


def test_rounded_plate_edges_need_chamfered_plates(mutate, tmp_path):
    assert any("need chamfered end plates" in msg for _, msg in _said(mutate(tmp_path, _rounded())))


@pytest.mark.parametrize("plate,edges,why", [
    ({}, {"plate_corner_cut": 48}, "chord ends"),
    ({}, {"plate_corner_cut": 83}, "bolt holes"),
    ({}, {"plate_edge_radius": 10}, "plate_edge_radius"),
    ({}, {"bolt_edge_radius": 10}, "bolt_edge_radius"),
    ({"bolt_centres": 155}, {"plate_corner_cut": 84}, "perimeter"),
    ({}, {"plate_corner_cut": 80}, "bolt mouths"),
    ({"bolt_centres": 132}, {"plate_edge_radius": 9, "bolt_edge_radius": 2}, "bolt mouths"),
])
def test_plate_rounding_must_leave_room_for_the_bolt_mouth_and_perimeter(mutate, tmp_path, plate, edges, why):
    cat = mutate(tmp_path, _added(*_chamfered(**plate)), _rounded(**edges))
    assert any(ident == "test.boxb.2000" and why in msg for ident, msg in _said(cat))


@pytest.mark.parametrize("changes,why", [
    ({"end_frame_wall": None}, "must be given together"),
    ({"end_frame_cut": None}, "must be given together"),
    ({"alignment": "centres"}, "outside"),
    ({"end_frame_width": 24}, "chord_od"),
    ({"end_frame_wall": 12.5}, "end_frame_wall"),
    ({"end_frame_depth": 6}, "end_frame_wall"),
    ({"end_frame_cut": 25}, "end_frame_cut"),
    ({"end_frame_cut": 0}, "finite number above zero"),
])
def test_sloped_frame_tube_needs_wall_and_end_cut_that_fit(mutate, tmp_path, changes, why):
    sizes = dict(end_frame_wall=3, end_frame_cut=11) | changes
    said = _plate_said(mutate, tmp_path, *_chamfered(**sizes))
    assert any(ident == "test.boxb" and why in msg for ident, msg in said)


@pytest.mark.parametrize("alignment", ["centres", "outside"])
def test_chamfered_plates_are_read_and_fit_a_rectangular_section(mutate, tmp_path, alignment):
    taller = (BOXB, 'height = { mm = 300.0, published = "300 mm"', 'height = { mm = 330.0, published = "330 mm"')
    catalog = mutate(tmp_path, taller, _added(*_chamfered(alignment)))
    series = _series_b(catalog)
    assert _said(catalog) == [] and series.end_frame_alignment == alignment
    for name, mm in END_SIZES.items():
        figure = getattr(series, name)
        assert (figure.value, figure.unit, figure.estimated) == (mm, "mm", True)


def test_chamfered_plates_use_the_outside_size_for_measurements_between_chords(mutate, tmp_path):
    lines = _chamfered(end_plate_height=314, bolt_centres=220)
    assert _said(mutate(tmp_path, CENTRES, _added(*lines))) == []


@pytest.mark.parametrize("name", [*END_SIZES, "end_frame_alignment", "end_plate", "end_plate_bar",
                                  "bolt_centres", "bolt_hole", "chord_od", "chord_wall"])
def test_chamfered_plates_need_the_whole_group(mutate, tmp_path, name):
    edits = []
    if name in ("chord_od", "chord_wall"):
        edits.append((BOXB, name + " ", "#" + name + " "))
    lines = [line for line in _chamfered() if not line.startswith(name + " =")]
    assert ("test.boxb", f"chamfered end plates need {name}") in _said(mutate(tmp_path, *edits, _added(*lines)))


@pytest.mark.parametrize("name", [*END_SIZES, "bolt_centres_vertical"])
def test_chamfered_end_sizes_must_be_positive_and_finite(mutate, tmp_path, name):
    assert _plate_said(mutate, tmp_path, *_chamfered(**{name: "nan"})) == [
        ("test.boxb", f"{name} must be a finite number above zero")]


@pytest.mark.parametrize("line,name", [("end_plate_height = 10", "end_plate_height"),
                                       ("end_frame_alignment = true", "end_frame_alignment")])
def test_badly_typed_chamfered_end_fields_are_reported(mutate, tmp_path, line, name):
    assert _plate_said(mutate, tmp_path, line) == [("test.boxb", f"{name} has the wrong type")]


@pytest.mark.parametrize("changes,fragment", [
    ({"bars": "all"}, 'end_plate_bars = "sides"'),
    ({"alignment": "top"}, "end_frame_alignment"),
    ({"end_plate_recess": 10}, "end_plate_recess"),
    ({"end_plate_height": 301}, "end_plate_height"),
    ({"end_plate_bar": 132}, "end_plate_bar"),
    ({"end_plate_chamfer": 85}, "end_plate_chamfer"),
    ({"end_plate_chamfer": 48}, "chord ends"),
    ({"end_frame_width": 51}, "end_frame_width"),
    ({"end_frame_width": 15}, "does not reach the end frame"),
    ({"bolt_centres": 130}, "bolt holes"),  # tangent to the inner return
    ({"bolt_centres": 195}, "bolt holes"),  # crosses the chamfer
    ({"end_frame_depth": 990}, "length"),
    ({"end_plate_return": 990}, "length"),
])
def test_chamfered_plates_and_the_frame_have_to_fit(mutate, tmp_path, changes, fragment):
    said = _plate_said(mutate, tmp_path, *_chamfered(**changes))
    assert any(fragment in message and "unknown key" not in message for _, message in said)


def test_chamfered_plate_holes_must_clear_the_frame_behind_them(mutate, tmp_path):
    # The hole reaches 104.5 mm, just touching a frame centred on the chords.
    sizes = dict(end_frame_width=41, bolt_centres=193)
    assert _plate_said(mutate, tmp_path / "flush", *_chamfered(**sizes)) == []
    said = _plate_said(mutate, tmp_path / "centred", *_chamfered("centres", **sizes))
    assert len(said) == 1 and "bolt holes" in said[0][1]


@pytest.mark.parametrize("bars", ["top-bottom", "sides"])
@pytest.mark.parametrize("offset", [1.27, 12.5])
def test_flat_bar_frame_setback_can_reach_the_chord_centres(mutate, tmp_path, offset, bars):
    lines = _chamfered(bars=bars, end_plate_return=None, end_frame_setback=offset)
    cat = mutate(tmp_path, _added(*lines))
    assert validate(cat) == []
    setback = next(s for s in cat.series if s.id == "test.boxb").end_frame_setback
    assert (setback.value, setback.unit, setback.estimated) == (offset, "mm", True)


@pytest.mark.parametrize("changes, why", [
    ({"end_frame_setback": 0}, "above zero"),
    ({"end_frame_setback": 12.51}, "chord centre"),
    ({"bars": "all"}, "two chamfered bars"),
    ({"alignment": "centres"}, "outside"),
    ({"end_plate_chamfer": None}, "chamfered"),
    ({"end_plate_return": 10}, "returns"),
    ({"end_frame_wall": 2, "end_frame_cut": 12}, "sloped"),
])
def test_end_frame_setback_needs_two_flat_bars(mutate, tmp_path, changes, why):
    sizes = dict(bars="top-bottom", end_plate_return=None, end_frame_setback=1.27) | changes
    said = _plate_said(mutate, tmp_path, *_chamfered(**sizes))
    assert any("end_frame_setback" in msg and why in msg for _, msg in said)


def test_end_frame_setback_must_be_estimated(mutate, tmp_path):
    lines = _chamfered(bars="top-bottom", end_plate_return=None)
    lines.append('end_frame_setback = { mm = 1.27, published = "1.27 mm", source = "ds", page = "1" }')
    said = _plate_said(mutate, tmp_path, *lines)
    assert any("end_frame_setback must be estimated" in msg for _, msg in said)


def test_end_frame_setback_leaves_the_bolt_openings_clear(mutate, tmp_path):
    # The bolt edges at 104.5 mm touch the inner frame face when moved in by 4.5 mm.
    sizes = dict(bars="top-bottom", end_plate_return=None, end_frame_width=41, bolt_centres=193)
    assert not _plate_said(mutate, tmp_path / "clear", *_chamfered(**sizes, end_frame_setback=4.49))
    said = _plate_said(mutate, tmp_path / "touch", *_chamfered(**sizes, end_frame_setback=4.5))
    assert len(said) == 1 and "bolt holes" in said[0][1]


def test_chamfered_plate_holes_can_move_inwards_with_the_plate(mutate, tmp_path):
    # The hole starts half a millimetre outside the return, within the inset plate.
    assert _plate_said(mutate, tmp_path, *_chamfered(bolt_centres=131)) == []


def test_chamfered_plate_return_must_fit_behind_the_plate(mutate, tmp_path):
    # At the top of the return, 125 mm up, the chamfer leaves room for a return out to 81 mm.
    fits = _chamfered(end_plate_bar=61, bolt_centres=188)
    assert _plate_said(mutate, tmp_path / "fits", *fits) == []
    over = _chamfered(end_plate_bar=60, bolt_centres=188)
    assert _plate_said(mutate, tmp_path / "over", *over) == [
        ("test.boxb", "the return extends beyond end_plate_chamfer")]


def test_chamfered_plates_need_hollow_chords(mutate, tmp_path):
    catalog = mutate(tmp_path, (BOXB, CHORD_WALL, CHORD_WALL.replace("3.0", "25.0")), _added(*_chamfered()))
    assert _said(catalog) == [("test.boxb", "chord_wall must be less than half of chord_od")]


NEEDS_THROUGH = 'a block with chamfered end plates needs through = "x" or "y"'


def _cut_block(mutate, folder, *lines, through="x", bars="sides", alignment="outside", edits=(), **changes):
    """What is said of the block of box.toml in a series with chamfered plates, with `lines` added to its record.

    Its sides are on the section of 300 mm: its ends are 160 mm from the middle, +y has a way and -y none.
    """
    series = 'diagonal_faces = "all"'
    edits = [(BOX, series, "\n".join([series, *_chamfered(alignment, bars, **changes)])), *edits]
    record = [*([] if through is None else [f'through = "{through}"']), *lines]
    if record:
        edits.append((BOX, NAME_C3, "\n".join([NAME_C3, *record])))
    return _said(mutate(folder, *edits))


def _size(axis, old, new):
    return (BOX, f'{axis} = {{ mm = {old}.0, published = "{old} mm"', f'{axis} = {{ mm = {new}, published = "{new} mm"')


def _extent(face, old, new):
    return (BOX, f'"{face}" = {{ mm = {old}.0', f'"{face}" = {{ mm = {new}')


def test_a_block_may_have_chamfered_plates(mutate, tmp_path):
    assert _cut_block(mutate, tmp_path) == []


@pytest.mark.parametrize("name", [
    "bolt_centres_vertical", "end_plate_return_height", "end_frame_setback", "end_frame_wall", "end_frame_cut",
    "end_insert_bore", "end_insert_depth", "end_insert_lip", "end_insert_clearance"])
def test_a_block_with_chamfered_plates_refuses_the_sizes_it_does_not_draw(mutate, tmp_path, name):
    edit = (BOX, 'diagonal_faces = "all"', "\n".join(['diagonal_faces = "all"', *_figures(**{name: 3.0})]))
    said = [message for _, message in _cut_block(mutate, tmp_path, edits=(edit,))]
    assert f"a block with chamfered end plates cannot have {name} yet" in said


def test_a_block_with_chamfered_plates_needs_through_and_side_bars(mutate, tmp_path):
    for through in (None, "z"):
        said = _cut_block(mutate, tmp_path / str(through), through=through)
        assert said == [("test.box.c3", NEEDS_THROUGH)]
    # Without a size too, as of a draft.
    draft = [(BOX, "size = {", "#size = {"), (BOX, 'status = "draft"\n', 'status = "draft"\nnot_published = ["size"]\n')]
    assert ("test.box.c3", NEEDS_THROUGH) in _cut_block(mutate, tmp_path / "draft", through=None, edits=draft)
    assert _cut_block(mutate, tmp_path / "draft through", edits=draft) == []
    said = _cut_block(mutate, tmp_path / "flat", bars="top-bottom")
    assert ("test.box.c3", 'a block cannot have end_plate_bars = "top-bottom" yet') in said


@pytest.mark.parametrize("name", ["block_frame_depth", "block_frame_width", "block_end_chamfer"])
def test_a_block_figure_needs_chamfered_plates(mutate, tmp_path, name):
    assert _plate_said(mutate, tmp_path, PLATE, *_figures(**{name: 20})) == [
        ("test.boxb", f"{name} needs chamfered end plates")]
    assert _plate_said(mutate, tmp_path / "nan", *_chamfered(), *_figures(**{name: "nan"})) == [
        ("test.boxb", f"{name} must be a finite number above zero")]
    assert _plate_said(mutate, tmp_path / "cut", *_chamfered(), *_figures(**{name: 40})) == []


def test_a_block_frame_is_no_wider_than_a_chord(mutate, tmp_path):
    assert _plate_said(mutate, tmp_path, *_chamfered(), *_figures(block_frame_width=51)) == [
        ("test.boxb", "block_frame_width is larger than chord_od")]


@pytest.mark.parametrize(("edits", "face", "side"), [
    ([_size("y", 310, 310.25), _extent("+y", 160, 160.25)], "+y", None),
    ([_size("y", 310, 310.5), _extent("+y", 160, 160.5)], "+y", "150.5"),
    ([_size("y", 310, 309.5), _extent("-y", 150, 149.5)], "-y", "149.5"),
    ([_size("z", 300, 301.0)], "+z", "150.5"),
])
def test_the_sides_along_the_tubes_of_a_block_are_on_the_section(mutate, tmp_path, edits, face, side):
    said = [message for ident, message in _cut_block(mutate, tmp_path, edits=edits) if ident == "test.box.c3"]
    if side is None:
        assert said == []
    else:
        assert (f"side {face} of the block, less its plate, is {side} mm from the middle: half the section there is "
                "150 mm, and the two differ by no more than 0.25 mm") in said


def test_plates_on_both_sides_of_an_axis_count_in_how_far_short_a_side_is(mutate, tmp_path):
    # Ways on +y and -y: the plates are not part of the section, so 319.6 mm across is 0.2 mm short of it each side.
    ways = (BOX, 'ways = ["+x", "-x", "+y"]', 'ways = ["+x", "-x", "+y", "-y"]')
    changes = dict(end_plate_bar=90, bolt_hole=14, end_plate_chamfer=84)
    for y, said in ((320.0, False), (319.6, True)):
        edits = [ways, _size("y", 310, y), _extent("+y", 160, y / 2), _extent("-y", 150, y / 2)]
        assert _cut_block(mutate, tmp_path / str(y), edits=edits, **changes) == ([(
            "test.box.c3", "the bolt holes must clear the plate edges, returns and end frame (with the 0.2 mm by which "
                           "a side of the block is short of the section)")] if said else [])


@pytest.mark.parametrize(("reach", "said"), [(160.0, False), (159.75, False), (159.5, True), (200.0, False)])
def test_the_ends_of_a_block_are_no_narrower_than_a_truss(mutate, tmp_path, reach, said):
    edits = [_size("x", 320, 160 + reach), _extent("-x", 160, reach)]
    expected = [("test.box.c3", "side -x of the block, less one plate thickness, is 149.5 mm from the middle: it is "
                                "no nearer than 149.75 mm, half the width of the trusses on the sides along the tubes")]
    assert _cut_block(mutate, tmp_path, edits=edits) == (expected if said else [])


def test_the_end_of_a_block_is_judged_with_its_own_frame_and_cut(mutate, tmp_path):
    # The straights fit; only the block's figures do not.
    for name, value, message in (
            ("block_end_chamfer", 45, "block_end_chamfer does not clear the chord ends"),
            ("block_frame_width", 15, "the plate does not reach the end frame")):
        series = 'diagonal_faces = "all"'
        edits = [(BOX, series, "\n".join([series, *_chamfered(), *_figures(**{name: value})])),
                 (BOX, NAME_C3, f'{NAME_C3}\nthrough = "x"')]
        assert _said(mutate(tmp_path / name, *edits)) == [("test.box.c3", message)]


UPRIGHTS = ("the bolt holes of the bars on the sides along the tubes reach {} mm from the middle: they do not stand "
            "clear of the uprights at the ends of the block, which start {} mm from it")


def test_the_holes_on_a_side_stand_clear_of_the_uprights(mutate, tmp_path):
    # The uprights start 160 - 10 - depth mm from the middle, and the holes reach 93 mm.
    assert _cut_block(mutate, tmp_path / "clear", end_frame_depth=56) == []
    assert _cut_block(mutate, tmp_path / "touch", end_frame_depth=57) == [("test.box.c3", UPRIGHTS.format(93, 93))]


def test_the_legs_on_a_side_stand_clear_of_the_legs_at_the_ends(mutate, tmp_path):
    # A leg deeper than the frame: the legs at the ends reach to 150 - 93 = 57 mm from the middle, where the legs
    # on a side stand.
    assert _cut_block(mutate, tmp_path / "clear", end_plate_return=93, end_frame_depth=40) == []
    assert _cut_block(mutate, tmp_path / "deep", end_plate_return=95, end_frame_depth=40) == [("test.box.c3", (
        "the legs behind the bars on the sides along the tubes reach 57 mm from the middle: they do not stand clear "
        "of the ends of the block, where there is room to 55 mm"))]


def _of_c3(said):
    return [message for ident, message in said if ident == "test.box.c3"]


LESS = " (with the 0.2 mm by which a side of the block is short of the section)"


def test_the_holes_of_an_end_are_judged_where_a_short_side_puts_the_bars(mutate, tmp_path):
    # The outer edge of a bar is 100 mm from the middle and its holes reach 99.95 mm. -y, 0.2 mm short of the
    # section, moves the bars in that far.
    figures = dict(end_plate_inset=50, end_plate_chamfer=30, bolt_centres=183.9, end_frame_depth=40)
    short = [_size("y", 310, 309.8), _extent("-y", 150, 149.8)]
    assert _cut_block(mutate, tmp_path / "full", **figures) == []
    assert _of_c3(_cut_block(mutate, tmp_path / "short", edits=short, **figures)) == [
        "the bolt holes must clear the plate edges, returns and end frame" + LESS]


ENDS_ONLY = [(BOX, 'ways = ["+x", "-x", "+y"]', 'ways = ["+x", "-x"]'), _size("y", 310, 300.0),
             (BOX, '"+y" = { mm = 160.0', '"+y" = { mm = 150.0')]


def test_the_cut_of_an_end_is_judged_on_the_bars_a_short_side_lowers(mutate, tmp_path):
    # Bars 140 mm high with a cut of 69.9 mm. Top and bottom 0.2 mm short, the bars are lowered that far.
    figures = dict(end_plate_bar=115, end_plate_height=140, end_plate_chamfer=69.9, bolt_centres=100)
    assert _cut_block(mutate, tmp_path / "full", edits=ENDS_ONLY, **figures) == []
    said = _of_c3(_cut_block(mutate, tmp_path / "short", edits=[*ENDS_ONLY, _size("z", 300, 299.6)], **figures))
    assert said == ["end_plate_chamfer must be less than the bar width and half the plate height" + LESS]


def test_the_bars_of_a_side_are_judged_as_low_as_a_short_side_draws_them(mutate, tmp_path):
    # The cut of the side bars passes 0.1 mm outside their holes; the ends have their own, smaller cut.
    figures = dict(end_plate_bar=90, bolt_hole=14, end_plate_chamfer=84)
    lines = ['through = "x"']
    series = 'diagonal_faces = "all"'
    edits = [(BOX, series, "\n".join([series, *_chamfered(**figures), *_figures(block_end_chamfer=58)])),
             (BOX, NAME_C3, "\n".join([NAME_C3, *lines]))]
    assert _said(mutate(tmp_path / "full", *edits)) == []
    assert _of_c3(_said(mutate(tmp_path / "short", *edits, _size("z", 300, 299.6)))) == [
        "the bars on +y are drawn 0.2 mm lower than end_plate_height says, as a side of the block is that much short "
        "of the section: their bolt holes and corner cut do not fit"]


# Each end of a block is judged with its own leg.


def test_the_room_at_each_end_of_a_block_counts_the_leg_of_that_end_alone(mutate, tmp_path):
    # +x has a way and is 200 mm from the middle, -x is open and 160 mm from it. A leg of 95 mm leaves 95 mm at
    # +x, and the frame of 40 mm leaves 110 mm at -x.
    edits = [(BOX, 'ways = ["+x", "-x", "+y"]', 'ways = ["+x", "+y"]'), _size("x", 320, 360.0),
             (BOX, '"+x" = { mm = 160.0', '"+x" = { mm = 200.0')]
    assert _cut_block(mutate, tmp_path, edits=edits, end_plate_return=95, end_frame_depth=40) == []
    # The same with the way at the nearer end: there is room to 55 mm there.
    near = [(BOX, 'ways = ["+x", "-x", "+y"]', 'ways = ["-x", "+y"]'), *edits[1:]]
    assert _of_c3(_cut_block(mutate, tmp_path / "near", edits=near, end_plate_return=95, end_frame_depth=40)) == [
        "the legs behind the bars on the sides along the tubes reach 57 mm from the middle: they do not stand clear "
        "of the ends of the block, where there is room to 55 mm"]


def test_the_length_of_a_block_counts_the_leg_of_an_end_with_a_way_alone(mutate, tmp_path):
    # +x, with a way: 10 mm of plate and the leg. -x, open: 10 + 50 mm of plate and frame. The block is 360 mm long.
    edits = [(BOX, 'ways = ["+x", "-x", "+y"]', 'ways = ["+x", "+y"]'), _size("x", 320, 360.0),
             (BOX, '"+x" = { mm = 160.0', '"+x" = { mm = 200.0')]

    def said(folder, leg):
        return [m for m in _of_c3(_cut_block(mutate, tmp_path / folder, edits=edits, end_plate_return=leg))
                if "no room between them" in m]

    assert said("fits", 280) == []
    assert said("over", 290) == [
        "the frames, plates and legs of the two ends of the block leave no room between them: they are 300 and "
        "60 mm deep, and the block 360 mm long"]


def test_the_two_ends_of_a_block_leave_room_between_them(mutate, tmp_path):
    said = _cut_block(mutate, tmp_path, end_frame_depth=150)
    assert ("test.box.c3", "the frames, plates and legs of the two ends of the block leave no room between them: each "
                           "is 160 mm deep, and the block 320 mm long") in said


def test_the_legs_of_two_neighbouring_sides_do_not_cross(mutate, tmp_path):
    ways = (BOX, 'ways = ["+x", "-x", "+y"]', 'ways = ["+x", "-x", "+y", "+z"]')
    size = [_size("z", 300, 310.0), (BOX, 'extent = { ', 'extent = { "+z" = { mm = 160.0, estimated = true, '
                                                        'basis = "plate" }, "-z" = { mm = 150.0, estimated = true, '
                                                        'basis = "none" }, ')]
    assert _cut_block(mutate, tmp_path / "fits", edits=[ways, *size], end_plate_return=42) == []
    said = _cut_block(mutate, tmp_path / "cross", edits=[ways, *size], end_plate_return=43)
    assert said == [("test.box.c3", "end_plate_return is more than 0.84 x chord_od: the legs behind two neighbouring "
                                    "sides of a block would run through each other")]


BRACE = 'side_braces = [{{ side = "{}", low = {}, high = {} }}]'


def _braced(mutate, folder, side="-y", low=50.0, high=-50.0, **options):
    return _cut_block(mutate, folder, BRACE.format(side, low, high), **options)


def test_a_block_may_have_braces_in_a_side(mutate, tmp_path):
    assert _braced(mutate, tmp_path) == []
    assert _braced(mutate, tmp_path / "other lean", low=-50.0, high=50.0) == []


def test_a_brace_stands_in_a_long_side_once(mutate, tmp_path):
    for side in ("+x", "+z", "y"):
        assert _braced(mutate, tmp_path / side, side=side) == [("test.box.c3", (
            f'side_braces: {side!r} is not a long side: with through = "x" those are +y and -y'))]
    twice = 'side_braces = [{ side = "-y", low = 50, high = -50 }, { side = "-y", low = -50, high = 50 }]'
    assert _cut_block(mutate, tmp_path / "twice", twice) == [("test.box.c3", "side_braces has -y more than once")]


@pytest.mark.parametrize(("low", "high", "message"), [
    ("nan", -50, "side_braces -y: low and high must be finite numbers"),
    (50, "inf", "side_braces -y: low and high must be finite numbers"),
    (50, 50, "side_braces -y: low and high are the same place"),
])
def test_a_brace_has_two_places(mutate, tmp_path, low, high, message):
    assert _braced(mutate, tmp_path, low=low, high=high) == [("test.box.c3", message)]


@pytest.mark.parametrize(("entry", "message"), [
    ('{ side = "-y", low = 50 }', "side_braces[1].high is missing"),
    ('{ low = 50, high = -50 }', "side_braces[1].side is missing"),
    ('{ side = "-y", low = "a", high = -50 }', "side_braces[1].low has the wrong type"),
    ('{ side = "-y", low = 50, high = -50, od = 3 }', "unknown key 'side_braces[1].od'"),
    ('3', "side_braces entry 1 is not a table"),
])
def test_a_brace_is_read_from_a_table_of_three_keys(mutate, tmp_path, entry, message):
    assert _cut_block(mutate, tmp_path, f"side_braces = [{entry}]") == [("test.box.c3", message)]


def _reaches(side, low, high, near, far):
    return ("test.box.c3", f"side_braces {side}: the brace reaches from {low} to {high} mm on x and runs into the "
                           f"frame at an end of the block: there is room from {near} to {far} mm")


def test_the_leg_of_an_end_without_a_way_is_not_there_to_meet_a_brace(mutate, tmp_path):
    # The block of the test above with feet at 135 mm, its way at -x turned into one at +y.
    changes = dict(end_plate_bar=29, end_plate_height=304, end_plate_chamfer=20, bolt_centres=238, bolt_hole=8,
                   end_plate_return=60)
    figure = 'height = {{ mm = {0}.0, published = "{0} mm"'
    series = 'diagonal_faces = "all"'
    edits = [(BOX, series, "\n".join([series, *_chamfered(**changes)])),
             (BOX, NAME_C3, f'{NAME_C3}\n{BRACE.format("-y", 135.0, -135.0)}'),
             (BOX, NAME_C3, f'{NAME_C3}\nthrough = "x"'), (BOX, figure.format(300), figure.format(400)),
             _size("z", 300, 400.0), _size("x", 320, 400), (BOX, '"+x" = { mm = 160.0', '"+x" = { mm = 200.0'),
             _extent("-x", 160, 200.0), (BOX, 'ways = ["+x", "-x", "+y"]', 'ways = ["+x", "+y"]')]
    assert [m for ident, m in _said(mutate(tmp_path, *edits)) if ident == "test.box.c3"] == [
        "side_braces -y: the brace would run into the leg behind the bars of +x"]


def test_a_brace_stops_at_the_frames(mutate, tmp_path):
    # The frames' inner faces are 100 mm from the middle. A brace of 25 mm with feet at +-f on tube axes 250 mm
    # apart meets the surface of a tube of 50 mm at +-0.8 f, and shows 12.5 * hypot(250, 2 f) / 250 mm wide there.
    assert _braced(mutate, tmp_path / "clear", low=104.0, high=-104.0) == []
    assert _braced(mutate, tmp_path / "in", low=105.0, high=-105.0) == [_reaches("-y", -100.3, 100.3, -100, 100)]
    for low, high in ((120, 0), (0, 120), (-120, 0), (0, -120)):
        assert len(_braced(mutate, tmp_path / f"{low}{high}", low=low, high=high)) == 1


def test_a_brace_stops_at_the_frames_of_the_block_not_of_the_straights(mutate, tmp_path):
    # A frame of 55 mm leaves 95 mm, and one of 40 mm 110 mm.
    assert _braced(mutate, tmp_path / "deep", low=104.0, high=-104.0, block_frame_depth=55) == [
        _reaches("-y", -99.5, 99.5, -95, 95)]
    assert _braced(mutate, tmp_path / "shallow", low=115.0, high=-115.0, block_frame_depth=40) == []


@pytest.mark.parametrize(("foot", "reach"), [(104.0, None), (105.0, "100.3")])
def test_a_brace_between_corner_parts_stops_at_the_tubes_across(mutate, tmp_path, foot, reach):
    # The tubes across stand behind the plates, 150 to 100 mm from the middle of the x axis.
    line = 'through = "x"\n' + BRACE.format("-y", foot, -foot)
    said = _box_said(mutate, tmp_path, line)
    assert said == ([] if reach is None else [_reaches("-y", f"-{reach}", reach, -100, 100)])


LEGS = "side_braces {}: the side has a way, and the brace would run into the legs behind its bars"


def test_a_brace_in_a_side_with_a_way_passes_only_between_its_legs(mutate, tmp_path):
    # The legs' inner faces are 47 mm from the middle; a brace with feet at +-40 reaches 45.1, at +-43 48.6.
    assert _braced(mutate, tmp_path / "between", side="+y", low=40.0, high=-40.0) == []
    assert _braced(mutate, tmp_path / "deep", side="+y", low=43.0, high=-43.0) == [("test.box.c3", LEGS.format("+y"))]
    assert _braced(mutate, tmp_path / "shallow", side="+y", end_plate_return=12) == []


def _on_top(mutate, folder, **options):
    """The block of `_cut_block` with a way on +z too."""
    ways = (BOX, 'ways = ["+x", "-x", "+y"]', 'ways = ["+x", "-x", "+y", "+z"]')
    size = [_size("z", 300, 310.0), (BOX, 'extent = { ', 'extent = { "+z" = { mm = 160.0, estimated = true, '
                                                        'basis = "plate" }, "-z" = { mm = 150.0, estimated = true, '
                                                        'basis = "none" }, ')]
    return _braced(mutate, folder, edits=[ways, *size], **options)


@pytest.mark.parametrize("face", ["+z", "-z"])
def test_a_brace_stays_clear_of_the_legs_of_a_neighbouring_side(mutate, tmp_path, face):
    # A brace of 25 mm in the plane of chords of 50 mm is met by legs more than 25 + sqrt(625 - 156.25) deep.
    message = [("test.box.c3", f"side_braces -y: the brace would run into the legs behind the bars of {face}")]
    ways = (BOX, 'ways = ["+x", "-x", "+y"]', f'ways = ["+x", "-x", "+y", "{face}"]')
    above, below = (160.0, 150.0) if face == "+z" else (150.0, 160.0)
    size = [_size("z", 300, 310.0), (BOX, 'extent = { ', f'extent = {{ "+z" = {{ mm = {above}, estimated = true, '
                                                        f'basis = "a" }}, "-z" = {{ mm = {below}, estimated = true, '
                                                        'basis = "a" }, ')]
    assert _braced(mutate, tmp_path / "shallow", edits=[ways, *size], end_plate_return=42) == []
    thin = (BOX, 'brace_od   = { mm = 25.0, published = "25 mm"', 'brace_od = { mm = 48.0, published = "48 mm"')
    assert _braced(mutate, tmp_path / "thick", edits=[thin, ways, *size], end_plate_return=32) == []
    assert _braced(mutate, tmp_path / "met", edits=[thin, ways, *size], end_plate_return=33) == message
    # Between the legs it is clear of them however deep they are.
    assert _braced(mutate, tmp_path / "between", low=25.0, high=-25.0, edits=[thin, ways, *size],
                   end_plate_return=33) == []


BAD_WAYS = ['["+x", "-x", "y"]', '["+x", "-x", "+q"]', '"+x"', '["+x", 3]']


@pytest.mark.parametrize("ways", BAD_WAYS)
@pytest.mark.parametrize("plates", ["corners", "cut"])
def test_braces_beside_ways_that_cannot_be_read_give_errors(mutate, tmp_path, ways, plates):
    edit = (BOX, 'ways = ["+x", "-x", "+y"]', f"ways = {ways}")
    line = 'through = "x"\n' + BRACE.format("-y", 50, -50)
    if plates == "cut":
        said = _cut_block(mutate, tmp_path, BRACE.format("-y", 50, -50), edits=[edit])
    else:
        catalog = mutate(tmp_path, edit, (BOX, NAME_C3, f"{NAME_C3}\n{line}"),
                         (BOX, BRACE_LINE, "\n".join([BRACE_LINE, *_corner_lines()])))
        said = _said(catalog)
    assert any("ways" in message for _, message in said)


HOLES = ("the bolt holes of the bars on {} reach {} mm from the middle: they do not stand clear of the through tubes "
         "there, whose inner edge is {} mm from it")
FLOAT = ("end_plate_height is {} mm: the bars on {} do not reach the through tubes there, whose inner edge is {} mm "
         "from the middle")


def _sized(mutate, folder, width=300, height=300, way="+y", longer=(0.0, 0.0), **changes):
    """What is said of the block with a section of `width` by `height` and ways +x, -x and `way`. `longer` is added
    to the two sides of the other axis across: z for a way on y, y for one on z."""
    figure = 'width  = {{ mm = {0}.0, published = "{0} mm"'
    edits = [(BOX, figure.format(300), figure.format(width)),
             (BOX, figure.format(300).replace("width ", "height"), figure.format(height).replace("width ", "height"))]
    y = (width / 2 + 10 * (way == "+y"), width / 2 + 10 * (way == "-y"))
    z = (height / 2 + 10 * (way == "+z"), height / 2 + 10 * (way == "-z"))
    if way[1] == "y":
        z = (z[0] + longer[0], z[1] + longer[1])
    else:
        y = (y[0] + longer[0], y[1] + longer[1])
    # Long enough that the ends are no matter here.
    edits += [_size("x", 320, 400), (BOX, '"+x" = { mm = 160.0', '"+x" = { mm = 200.0'), _extent("-x", 160, 200.0),
              _size("y", 310, sum(y)), _size("z", 300, sum(z)),
              (BOX, 'ways = ["+x", "-x", "+y"]', f'ways = ["+x", "-x", "{way}"]'),
              (BOX, '"+y" = { mm = 160.0', f'"+y" = {{ mm = {y[0]}'), _extent("-y", 150, y[1]),
              (BOX, 'extent = { ', f'extent = {{ "+z" = {{ mm = {z[0]}, estimated = true, basis = "a" }}, "-z" = '
                                   f'{{ mm = {z[1]}, estimated = true, basis = "a" }}, ')]
    return [message for ident, message in _cut_block(mutate, folder, edits=edits, **changes) if ident == "test.box.c3"]


@pytest.mark.parametrize(("way", "width", "height", "said"), [
    ("+y", 300, 340, None), ("+y", 340, 300, HOLES.format("+y", 103, 100)),
    ("+z", 340, 300, None), ("+z", 300, 340, HOLES.format("+z", 103, 100)),
])
def test_the_bolt_holes_stand_clear_of_the_through_tubes(mutate, tmp_path, way, width, height, said):
    assert _sized(mutate, tmp_path, width, height, way, bolt_centres=190) == ([] if said is None else [said])


@pytest.mark.parametrize("way", ["+y", "+z"])
def test_the_holes_are_judged_where_longer_sides_put_the_tubes(mutate, tmp_path, way):
    # Both sides 0.2 mm longer than the section draw both tubes that far out, so holes to 100.1 mm are clear.
    assert _sized(mutate, tmp_path / "both", way=way, longer=(0.2, 0.2), bolt_centres=184.2) == []
    # The nearer of the two tubes counts: with one side longer the other tube stays where it was.
    assert _sized(mutate, tmp_path / "one", way=way, longer=(0.2, 0.0), bolt_centres=184.2) == [
        HOLES.format(way, 100.1, 100)]


@pytest.mark.parametrize(("height", "said"), [(202, None), (200, FLOAT.format(200, "+y", 100))])
def test_the_bars_of_a_long_side_reach_its_tubes(mutate, tmp_path, height, said):
    changes = dict(end_plate_height=height, end_plate_chamfer=30, bolt_centres=150)
    assert _sized(mutate, tmp_path, **changes) == ([] if said is None else [said])


def _one_side(mutate, folder, leg, way="+y"):
    """A block 800 mm long on its section of 300 mm, with one side along the tubes that has a way."""
    size = [_size("x", 320, 800), (BOX, '"+x" = { mm = 160.0', '"+x" = { mm = 400.0'), _extent("-x", 160, 400.0)]
    if way == "+z":
        size += [(BOX, 'ways = ["+x", "-x", "+y"]', 'ways = ["+x", "-x", "+z"]'), _size("y", 310, 300.0),
                 (BOX, '"+y" = { mm = 160.0', '"+y" = { mm = 150.0'), _size("z", 300, 310.0),
                 (BOX, 'extent = { ', 'extent = { "+z" = { mm = 160.0, estimated = true, basis = "a" }, "-z" = '
                                      '{ mm = 150.0, estimated = true, basis = "a" }, ')]
    return [message for ident, message in _cut_block(mutate, folder, edits=size, end_plate_return=leg)
            if ident == "test.box.c3"]


@pytest.mark.parametrize("way", ["+y", "+z"])
def test_the_legs_of_a_side_stay_clear_of_the_tubes_opposite(mutate, tmp_path, way):
    # From the plate to the tubes of the opposite side there are 250 mm.
    assert _one_side(mutate, tmp_path / "clear", 250, way) == []
    assert _one_side(mutate, tmp_path / "in", 251, way) == [
        f"the legs behind the bars on {way} run 251 mm in from the plate: there are 250 mm to the tubes of the "
        "opposite side"]


def test_the_two_sides_leave_room_between_their_plates_and_legs(mutate, tmp_path):
    ways = (BOX, 'ways = ["+x", "-x", "+y"]', 'ways = ["+x", "-x", "+y", "-y"]')
    size = [_size("x", 320, 800), (BOX, '"+x" = { mm = 160.0', '"+x" = { mm = 400.0'), _extent("-x", 160, 400.0),
            _size("y", 310, 320.0), _extent("-y", 150, 160.0), ways]
    said = [message for _, message in _cut_block(mutate, tmp_path, edits=size, end_plate_return=150)]
    assert ("the plates and legs of the two sides on y leave no room between them: each is 160 mm deep, and the "
            "block 320 mm across") in said
    # With a way on both, that rule alone speaks of it, however deep the legs.
    said = [message for _, message in _cut_block(mutate, tmp_path / "deeper", edits=size, end_plate_return=265)]
    assert not [message for message in said if "to the tubes of the opposite side" in message]


def test_a_leg_deeper_than_the_frame_counts_between_the_ends(mutate, tmp_path):
    said = _cut_block(mutate, tmp_path, end_plate_return=150)
    assert ("test.box.c3", "the frames, plates and legs of the two ends of the block leave no room between them: each "
                           "is 160 mm deep, and the block 320 mm long") in said


def test_the_uprights_are_those_of_the_block_at_its_nearer_end(mutate, tmp_path):
    # The holes reach 93 mm. The uprights start 90 mm from the origin at the end 160 mm away, 100 mm at the other.
    longer = [_size("x", 320, 330.0), (BOX, '"+x" = { mm = 160.0', '"+x" = { mm = 170.0')]
    assert _cut_block(mutate, tmp_path / "near", edits=longer, end_frame_depth=60) == [
        ("test.box.c3", UPRIGHTS.format(93, 90))]
    assert _cut_block(mutate, tmp_path / "own", block_frame_depth=57) == [("test.box.c3", UPRIGHTS.format(93, 93))]


def test_the_leg_of_a_side_clears_the_corner_cut(mutate, tmp_path):
    # With the frames centred on the chords, the legs at the ends stop lower than those on the sides, which run up
    # to the tube 125 mm from the middle. There the cut leaves room out to 81 mm: a bar of 61 puts the leg at it.
    changes = dict(bolt_centres=182, alignment="centres")
    assert _sized(mutate, tmp_path / "fits", end_plate_bar=61, **changes) == []
    assert _sized(mutate, tmp_path / "over", end_plate_bar=60, **changes) == [
        "the return extends beyond end_plate_chamfer"]


def test_the_leg_of_a_side_runs_no_higher_than_its_bar(mutate, tmp_path):
    # Bars 115 mm up and down, lower than the tube at 125 mm: the leg stops with them, where the cut leaves room.
    changes = dict(end_plate_height=230, end_plate_chamfer=70, bolt_centres=160)
    assert _cut_block(mutate, tmp_path, **changes) == []


def test_bars_on_a_side_may_be_longer_than_the_block_is_wide(mutate, tmp_path):
    # Only those on the top or bottom run across it.
    assert _sized(mutate, tmp_path, 300, 360, "+y", end_plate_height=340) == []


def test_the_leg_under_a_top_bar_runs_up_to_the_tubes_across_the_width(mutate, tmp_path):
    # The section is 340 mm wide and 300 high. The tubes that a leg under a top bar runs between are 145 mm from
    # the middle, further than the bars are high, so the cut leaves it room out to 94 mm: the leg is at 98.
    changes = dict(end_plate_bar=64, bolt_centres=212, bolt_hole=8, alignment="centres")
    assert _sized(mutate, tmp_path, 340, 300, "+z", **changes) == ["the return extends beyond end_plate_chamfer"]


def test_the_bars_on_top_are_no_longer_than_the_block_is_wide(mutate, tmp_path):
    assert ("end_plate_height is 302 mm: on the top or bottom of a block the bars run across it, which is 300 mm "
            "wide") in _sized(mutate, tmp_path, 300, 340, "+z", end_plate_height=302)


def test_a_series_may_list_the_block_figures_as_not_published(mutate, tmp_path):
    edit = (BOXB, 'not_published = ["', 'not_published = ["block_frame_depth", "block_frame_width", '
                                        '"block_end_chamfer", "')
    assert _said(mutate(tmp_path, edit)) == []


def test_a_product_may_list_braces_as_not_recorded(mutate, tmp_path):
    line = 'not_recorded = ["side_braces"]\nnotes = "The picture shows one."'
    assert _box_said(mutate, tmp_path, line) == []


def test_a_brace_is_cut_to_an_open_chord(mutate, tmp_path):
    thick = (BOX, 'brace_od   = { mm = 25.0, published = "25 mm"', 'brace_od = { mm = 51.0, published = "51 mm"')
    said = _braced(mutate, tmp_path, edits=[thick])
    assert ("test.box.c3", "brace_od is larger than chord_od: a brace cannot be cut to fit the chord") in said


def test_braces_need_through_and_a_chord_wall(mutate, tmp_path):
    line = BRACE.format("-y", 50, -50)
    assert _box_said(mutate, tmp_path / "corners", f'through = "x"\n{line}') == []
    for number, through in enumerate(("", 'through = "z"\n')):
        said = _box_said(mutate, tmp_path / str(number), through + line)
        assert ("test.box.c3", 'side_braces needs through = "x" or "y"') in said
    catalog = mutate(tmp_path / "solid", (BOX, "chord_wall", "#chord_wall"),
                     (BOX, NAME_C3, f'{NAME_C3}\nthrough = "x"\n{line}'),
                     (BOX, BRACE_LINE, "\n".join([BRACE_LINE, *_corner_lines()])))
    assert ("test.box.c3", "side_braces needs chord_wall") in _said(catalog)


INSERT = dict(end_insert_bore=31, end_insert_depth=73, end_insert_lip=5, end_insert_clearance=2.5)


def test_chamfered_plates_can_have_inserts_inside_the_open_chords(mutate, tmp_path):
    catalog = mutate(tmp_path, _added(*_chamfered(**INSERT)))
    assert validate(catalog) == []
    for name, mm in INSERT.items():
        figure = getattr(_series_b(catalog), name)
        assert (figure.value, figure.unit, figure.estimated) == (mm, "mm", True)


def test_end_inserts_need_chamfered_plates(mutate, tmp_path):
    assert _plate_said(mutate, tmp_path, *_figures(**INSERT)) == [
        ("test.boxb", "end inserts need chamfered end plates")]


@pytest.mark.parametrize("name", INSERT)
@pytest.mark.parametrize("value", [None, 0, "inf"])
def test_end_insert_sizes_are_required_together_and_positive(mutate, tmp_path, name, value):
    sizes = INSERT | {name: value}
    said = _plate_said(mutate, tmp_path, *_chamfered(**sizes))
    assert len(said) == 1 and name in said[0][1]


@pytest.mark.parametrize("name,value", [("end_insert_bore", 44), ("end_insert_bore", 45),
                                         ("end_insert_clearance", 6.5), ("end_insert_clearance", 7),
                                         ("end_insert_depth", 1000), ("end_insert_depth", 1001),
                                         ("end_insert_lip", 73), ("end_insert_lip", 74)])
def test_end_insert_fits_the_bore_and_leaves_space_between_ends(mutate, tmp_path, name, value):
    sizes = INSERT | {name: value}
    said = _plate_said(mutate, tmp_path, *_chamfered(**sizes))
    assert len(said) == 1 and said[0][1].startswith(name)


def test_roundoff_cannot_leave_an_insert_with_zero_wall(mutate, tmp_path):
    # The 44 mm inside diameter equals the bore plus twice the gap.
    sizes = INSERT | dict(end_insert_bore=32.9, end_insert_clearance=5.55)
    assert _plate_said(mutate, tmp_path, *_chamfered(**sizes)) == [
        ("test.boxb", "end_insert_clearance must leave a wall around the insert bore")]


def test_chamfered_end_facts_may_be_listed_unless_recorded(mutate, tmp_path):
    names = [*END_SIZES, "end_frame_alignment", *INSERT]
    listed = (BOXB, PANELS, "not_published = " + json.dumps(["brace_panels", *names]))
    assert _said(mutate(tmp_path / "listed", listed)) == []
    assert _said(mutate(tmp_path / "both", listed, _added(*_chamfered(**INSERT)))) == [
        ("test.boxb", f"{name} is recorded and also listed in not_published") for name in names]


@pytest.mark.parametrize("name", ["end_plate_bar", "bolt_centres", "bolt_hole", "cross_od", "diagonal_run"])
def test_a_figure_of_a_plate_estimated_without_a_basis(mutate, tmp_path, name):
    lines = [PLATE, *(_figures(bolt_centres=250.0) if name == "bolt_hole" else []), f"{name} = {{ mm = 40.0, estimated = true }}"]
    assert _plate_said(mutate, tmp_path, *lines) == [("test.boxb", f"{name} is estimated and lacks basis")]


@pytest.mark.parametrize("sizes", [
    {"end_plate_bar": 0.0}, {"end_plate_bar": -200.0}, {"bolt_centres": 0.0}, {"bolt_hole": -16.0},
    {"end_plate_bar": "nan"},
])
def test_a_rule_of_a_plate_says_nothing_of_a_value_that_is_no_size(mutate, tmp_path, sizes):
    figures = {"end_plate_bar": 80.0, "bolt_centres": 180.0, "bolt_hole": 16.0} | sizes
    (name,) = sizes
    assert _plate_said(mutate, tmp_path, PLATE, *_figures(**figures)) == [
        ("test.boxb", f"{name} must be a finite number above zero")]


@pytest.mark.parametrize("edit", [
    (BOXB, 'width  = {', '#width = {'),
    (BOXB, 'height = {', '#height = {'),
    (BOXB, 'cross_section_reference = "outside"', 'cross_section_reference = "inside"'),
])
def test_a_rule_of_a_plate_says_nothing_without_the_section(mutate, tmp_path, edit):
    catalog = mutate(tmp_path, edit, _added(PLATE, *_figures(end_plate_bar=200.0, bolt_centres=999.0, bolt_hole=16.0)))
    assert not {WIDE, MISS} & {message for _, message in _said(catalog)}


def test_a_rule_of_the_size_of_a_plate_says_nothing_of_bars_it_does_not_know(mutate, tmp_path):
    said = _plate_said(mutate, tmp_path, PLATE, *_bars("both"),
                       *_figures(end_plate_bar=200.0, bolt_centres=999.0, bolt_hole=16.0))
    assert [message.split()[0] for _, message in said] == ["end_plate_bars"]


THICK_CROSS = "cross_od is larger than chord_od"


def test_a_cross_tube_is_no_thicker_than_a_chord(mutate, tmp_path):
    assert _plate_said(mutate, tmp_path / "most", *_figures(cross_od=50.0)) == []
    assert _plate_said(mutate, tmp_path / "over", *_figures(cross_od=51.0)) == [("test.boxb", THICK_CROSS)]


@pytest.mark.parametrize("edit", [(BOXB, "chord_od   =", "#chord_od ="), (BOXB, "mm = 50.0, published", "mm = 0.0, published")])
def test_the_cross_tube_rule_says_nothing_without_a_chord_size(mutate, tmp_path, edit):
    catalog = mutate(tmp_path, edit, _added(*_figures(cross_od=51.0)))
    assert THICK_CROSS not in [message for _, message in _said(catalog)]


@pytest.mark.parametrize("value", [0.0, "inf"])
def test_the_cross_tube_rule_says_nothing_of_a_value_that_is_no_size(mutate, tmp_path, value):
    assert _plate_said(mutate, tmp_path, *_figures(cross_od=value)) == [
        ("test.boxb", "cross_od must be a finite number above zero")]


def test_the_holes_are_held_to_the_bars_the_plate_has_and_not_to_a_ring(mutate, tmp_path):
    # 300 x 200 mm: a hole 70 mm from the centre lies across the seam of a ring of 80 mm bars, but inside one
    # bar that runs the whole width.
    height = (BOXB, 'height = { mm = 300.0, published = "300 mm"', 'height = { mm = 200.0, published = "200 mm"')
    sizes = _figures(end_plate_bar=80.0, bolt_centres=140.0, bolt_hole=16.0)
    for bars, refused in (("top-bottom", []), ("all", [("test.boxb", MISS)])):
        catalog = mutate(tmp_path / bars, height, _added(PLATE, *_bars(bars), *sizes))
        assert _said(catalog) == refused


# The frame of a block behind its plates.

def _plated_box(mm):
    """The edit of box.toml that gives its series a plate of `mm`."""
    return _plate(BOX, 'diagonal_faces = "all"', mm)


def _less(axis, mm, chord=50):
    return f"size.{axis} less its plates {mm} mm is less than twice chord_od {chord} mm: the chords would overlap"


def test_the_frame_of_a_block_must_have_room_between_its_plates(mutate, tmp_path):
    # test.box.c3 is 320 x 310 x 300 mm with two ways on x, one on y and none on z.
    assert _said(mutate(tmp_path / "over", _plated_box(111.0))) == [("test.box.c3", _less("x", 98))]
    assert _said(mutate(tmp_path / "most", _plated_box(110.0))) == []


def test_the_room_behind_the_plates_is_checked_beside_the_whole_size(mutate, tmp_path):
    catalog = mutate(tmp_path, _plated_box(10.0), (BOX, "z = { mm = 300.0, published = \"300 mm\"",
                                                   "z = { mm = 90.0, published = \"90 mm\""),
                     (BOX, "y = { mm = 310.0, published = \"310 mm\"", "y = { mm = 105.0, published = \"105 mm\""),
                     (BOX, '"+y" = { mm = 160.0', '"+y" = { mm = 55.0'), (BOX, '"-y" = { mm = 150.0', '"-y" = { mm = 50.0'))
    message = "size.{} mm is less than twice chord_od 50 mm: the chords would overlap"
    assert [m for i, m in _said(catalog) if i == "test.box.c3"] == [
        message.format("z 90"), _less("y", 95), _less("z", 90)]


@pytest.mark.parametrize("edits", [
    [_plate(BOX, 'diagonal_faces = "all"', 0.0)],
    [_plated_box(111.0), (BOX, "chord_od   =", "#chord_od =")],
    [_plated_box(111.0), (BOX, "x = { mm = 320.0", "x = { mm = 0.0")],
])
def test_the_room_behind_the_plates_says_nothing_without_the_sizes(mutate, tmp_path, edits):
    assert not any("less its plates" in message for _, message in _said(mutate(tmp_path, *edits)))


def test_a_series_without_a_plate_has_no_room_behind_it_to_check(mutate, tmp_path):
    catalog = mutate(tmp_path, (BOX, "x = { mm = 320.0", "x = { mm = 90.0"))
    assert not any("less its plates" in message for _, message in _said(catalog))


RECEIVER = dict(receiver_length=80, receiver_od=46, receiver_bore=36, pin_offset=48, pin_hole=9, pin_exit=7)
FRAMES = (BOXB, NAME_2M, f"{NAME_2M}\nsection_braces = [92.5, 1907.5]")


def _receivers(rings=1, **changes):
    return [f"receiver_rings = {rings}", *_figures(**(RECEIVER | changes))]


# At 24 mm, a 9 mm pin hole with 1% of the 80 mm length on each side needs the band 18.7 to 29.3.
OUTER_PROFILE = "receiver_outer_profile = [[0, 22], [18.7, 23], [29.3, 23], [80, 21]]"
INNER_PROFILE = "receiver_inner_profile = [[0, 18], [18.7, 14], [29.3, 14], [106, 14]]"


MEASURED = _added(*_receivers(0, pin_offset=24, frame_inset=130), OUTER_PROFILE, INNER_PROFILE)
FITTING = [*_figures(frame_inset=102, chord_wall=2.4, receiver_length=72, receiver_od=48, receiver_bore=35,
                     pin_offset=39, pin_hole=11, pin_exit=8),
           "receiver_outer_profile = [[0, 24], [62, 24], [72, 21]]",
           "receiver_inner_profile = [[0, 17.5], [14, 13], [92, 13]]"]


def test_measured_pitch_is_distinct_from_the_published_outside_dimension(mutate, tmp_path):
    def series(pitch):
        return _added(*_receivers(frame_inset=110), *_figures(chord_pitch=pitch))

    cat = mutate(tmp_path / "valid", series(249))
    assert validate(cat) == []
    assert _series_b(cat).chord_pitch.estimated and _series_b(cat).chord_pitch.value == 249
    for i, edits in enumerate([
        [_added(*_figures(chord_pitch=249))],
        [series(249), (BOXB, 'cross_section_reference = "outside"', 'cross_section_reference = "centres"')],
        [series(249), (BOXB, 'height = { mm = 300.0', 'height = { mm = 290.0')],
    ]):
        cat = mutate(tmp_path / str(i), *edits)
        assert any(msg.startswith("chord_pitch needs") for _, msg in _said(cat))
    close = mutate(tmp_path / "close", series(49))
    assert any("chords would overlap" in msg for _, msg in _said(close))


def _fitting(lines=FITTING):
    return (BOXB, NAME_2M, "\n".join([NAME_2M, *("end_fitting." + line for line in lines)]))


def _post_frame(post=98, span=180, cross=40, middle=1000):
    sizes = dict(cross_od=cross, frame_post_inset=post)
    if span is not None:
        sizes["section_brace_span"] = span
    line = (f"{NAME_2M}\nbrace_panels = 2\npanel_nodes = [140, 1000, 1860]\n"
            f'section_braces = [104, {middle}, 1896]\nnotes = "Scaled the layout from ds page 1."')
    return (SIDES, (BOXB, PANELS, ""), _added(*_receivers(), ALTERNATING, *_figures(**sizes)),
            (BOXB, NAME_2M, line))


@pytest.mark.parametrize("middle", [1000, 1000.002])
def test_split_frame_accepts_section_braces_at_alternating_cross_tubes(mutate, tmp_path, middle):
    catalog = mutate(tmp_path, *_post_frame(middle=middle))
    assert validate(catalog) == []
    series = next(s for s in catalog.series if s.id == "test.boxb")
    assert series.frame_post_inset.value == 98 and series.section_brace_span.value == 180


@pytest.mark.parametrize("changes,reason", [
    (dict(span=None), "must be given together"), (dict(cross=24), "greater than brace_od"),
    (dict(post=90), "must clear the receiver"), (dict(post=93), "within the depth"),
    (dict(post=108), "within the depth"), (dict(span=201), "leave a brace diameter"),
    (dict(middle=980), "leave room for each pair"), (dict(middle=999.997), "leave room for each pair"),
])
def test_split_frame_keeps_room_for_posts_and_cross_tubes(mutate, tmp_path, changes, reason):
    assert any(reason in message for _, message in _said(mutate(tmp_path, *_post_frame(**changes))))


def test_smooth_receivers_and_the_product_fitting_use_the_measured_profiles(mutate, tmp_path):
    assert validate(mutate(tmp_path / "plain", MEASURED)) == []
    # These places clear the product's frames but would cross the series' frames.
    braces = (BOXB, "rev = 1", "rev = 1\nsection_braces = [102, 1898]")
    assert validate(mutate(tmp_path / "fitted", MEASURED, _fitting(), braces)) == []
    for path, edits in [("absent", []), ("unmeasured", [_added(*_receivers(frame_inset=130))])]:
        assert ("test.boxb.2000", "end_fitting needs measured receiver profiles on the series") in _said(
            mutate(tmp_path / path, *edits, _fitting()))


@pytest.mark.parametrize("missing", [line.split()[0] for line in FITTING])
def test_end_fitting_needs_every_size_and_both_profiles(mutate, tmp_path, missing):
    edit = _fitting(line for line in FITTING if not line.startswith(missing + " ="))
    assert ("test.boxb.2000", f"end_fitting needs {missing}") in _said(mutate(tmp_path, MEASURED, edit))


@pytest.mark.parametrize("old,new,message", [
    ("mm = 102", "mm = 81", "frame_inset must leave room"),
    ("mm = 102", "mm = nan", "end_fitting.frame_inset must be a finite number"),
    ("mm = 2.4", "mm = 9", "receiver_bore exceeds"),
    ("mm = 39", 'mm = 39, source = "missing"', "end_fitting.pin_offset names a source"),
    ("mm = 8", "mm = 13", "pin_exit exceeds"),
    ("[62, 24]", "[31, 24]", "receiver_outer_profile needs a flat band"),
    ("[92, 13]", "[1000, 13]", "receiver_inner_profile must end before half"),
    ("[14, 13]", "[14, 19]", "receiver_inner_profile radii"),
])
def test_end_fitting_checks_the_facts_and_fit_on_the_product(mutate, tmp_path, old, new, message):
    edit = _fitting(line.replace(old, new) for line in FITTING)
    assert any(ident == "test.boxb.2000" and text.startswith(message)
               for ident, text in _said(mutate(tmp_path, MEASURED, edit)))


def test_end_fitting_is_a_straight_fact_and_cannot_be_listed_as_missing_when_given(mutate, tmp_path):
    block = (BOX, 'name = "3 way corner"', 'name = "3 way corner"\nend_fitting = {}')
    assert ("test.box.c3", "unknown key 'end_fitting' for a junction") in _said(mutate(tmp_path / "block", block))
    for key in ("not_published", "not_recorded"):
        listed = (BOXB, "rev = 1", f'rev = 1\n{key} = ["end_fitting"]\nnotes = "drawing"')
        assert _said(mutate(tmp_path / key, MEASURED, _fitting(), listed)) == [
            ("test.boxb.2000", f"end_fitting is recorded and also listed in {key}")]


def test_receiver_profiles_locate_the_pin_instead_of_the_default_bands(mutate, tmp_path):
    lines = _receivers(pin_offset=24)
    assert validate(mutate(tmp_path / "given", FRAMES, _added(*lines, OUTER_PROFILE, INNER_PROFILE))) == []
    plain = mutate(tmp_path / "plain", FRAMES, _added(*lines))
    assert any(message.startswith("pin_offset ") for _, message in _said(plain))


def test_receiver_profiles_need_each_other_and_the_receivers(mutate, tmp_path):
    bare = mutate(tmp_path / "bare", _added(OUTER_PROFILE, INNER_PROFILE))
    assert _said(bare) == [("test.boxb", "receiver profiles need receivers")]
    for line in (OUTER_PROFILE, INNER_PROFILE):
        only = mutate(tmp_path / line.split()[0], FRAMES, _added(*_receivers(), line))
        assert _said(only) == [
            ("test.boxb", "receiver_outer_profile and receiver_inner_profile must be given together")]


@pytest.mark.parametrize("name", ["receiver_outer_profile", "receiver_inner_profile"])
@pytest.mark.parametrize("old,new", [
    ("0,", "1,"), ("18.7", "0"), ("29.3", "18.6"), ("29.3", "inf"),
    ("18.7", "18.71"), ("29.3", "29.29"), ("18.7,", "18.7, nan,"),
])
def test_receiver_profiles_start_at_zero_advance_and_cover_the_pin(mutate, tmp_path, name, old, new):
    lines = [s.replace(old, new) if s.startswith(name) else s for s in (OUTER_PROFILE, INNER_PROFILE)]
    cat = mutate(tmp_path, FRAMES, _added(*_receivers(pin_offset=24), *lines))
    assert any(message.startswith(name + " ") for _, message in _said(cat))


@pytest.mark.parametrize("outer,inner,changes,field", [
    ("[[0, 23]]", None, {}, "receiver_outer_profile"),
    ("[[0, nan], [10, 23], [80, 23]]", None, {}, "receiver_outer_profile"),
    (None, "[[0, 18], [10, 0], [106, 0]]", {}, "receiver_inner_profile"),
    (None, "[[0, 18]]", {}, "receiver_inner_profile"),
    ("[[0, 23], [79, 23]]", None, {}, "receiver_outer_profile"),
    ("[[0, 18], [5, 23], [80, 23]]", None, {}, "receiver_outer_profile"),
    ("[[0, 24], [5, 23], [80, 23]]", None, {}, "receiver_outer_profile"),
    ("[[0, 22], [80, 22]]", None, {}, "receiver_outer_profile"),
    ("[[0, 25], [80, 25]]", None, {"receiver_od": 50}, "receiver_outer_profile"),
    (None, "[[0, 17], [106, 17]]", {}, "receiver_inner_profile"),
    (None, "[[0, 18], [10, 19], [106, 19]]", {}, "receiver_inner_profile"),
    (None, "[[0, 18], [10, 6], [106, 6]]", {}, "receiver_inner_profile"),
    (None, "[[0, 18], [80, 18]]", {}, "receiver_inner_profile"),
    (None, "[[0, 18], [1000, 18]]", {}, "receiver_inner_profile"),
    (None, "[[0, 18], [50, 18], [106, 13]]", {}, "receiver_inner_profile"),
    ("[[0, 23], [80, 23]]", "[[0, 22], [106, 22]]", {"receiver_bore": 44}, "receiver_inner_profile"),
])
def test_receiver_profiles_fit_the_chord_and_clear_the_bore(mutate, tmp_path, outer, inner, changes, field):
    outside = OUTER_PROFILE if outer is None else f"receiver_outer_profile = {outer}"
    inside = INNER_PROFILE if inner is None else f"receiver_inner_profile = {inner}"
    catalog = mutate(tmp_path, FRAMES, _added(*_receivers(pin_offset=24, **changes), outside, inside))
    assert any(message.startswith(field + " ") for _, message in _said(catalog))


def test_opposed_diagonals_and_receivers_can_be_recorded_separately_or_together(mutate, tmp_path):
    faces = (BOXB, 'diagonal_faces = "all"', 'diagonal_faces = "all-opposed"')
    # The 50 mm chord has a 3 mm wall. A 25 mm frame tube can touch the receiver.
    receivers = _added(*_receivers(2, receiver_bore=44, receiver_od=50, pin_hole=22, pin_exit=22, brace_inset=92.5))
    assert validate(mutate(tmp_path / "faces", faces)) == []
    assert validate(mutate(tmp_path / "ends", receivers, FRAMES)) == []
    assert validate(mutate(tmp_path / "both", faces, receivers, FRAMES)) == []


@pytest.mark.parametrize("name", ["receiver_rings", *RECEIVER, "chord_od", "chord_wall", "brace_od"])
def test_receivers_need_the_whole_group(mutate, tmp_path, name):
    edits = [FRAMES, _added(*(line for line in _receivers() if not line.startswith(name + " =")))]
    if name in ("chord_od", "chord_wall", "brace_od"):
        edits.append((BOXB, name + " ", "#" + name + " "))
    assert ("test.boxb", f"receivers need {name}") in _said(mutate(tmp_path, *edits))


@pytest.mark.parametrize("rings,message", [
    ("true", "has the wrong type"), ("1.0", "has the wrong type"), ('"2"', "has the wrong type"),
    (0, "must be 1 or 2"), (3, "must be 1 or 2"),
])
def test_receiver_rings_are_a_count_of_one_or_two(mutate, tmp_path, rings, message):
    catalog = mutate(tmp_path, FRAMES, _added(*_receivers(rings)))
    assert ("test.boxb", f"receiver_rings {message}") in _said(catalog)


@pytest.mark.parametrize("name", RECEIVER)
def test_receiver_sizes_must_be_positive_and_finite(mutate, tmp_path, name):
    catalog = mutate(tmp_path, FRAMES, _added(*_receivers(**{name: "nan"})))
    assert _said(catalog) == [("test.boxb", f"{name} must be a finite number above zero")]


@pytest.mark.parametrize("changes,field", [
    ({"receiver_bore": 44.1}, "receiver_bore"),
    ({"receiver_od": 36}, "receiver_od"),
    ({"receiver_od": 50.1}, "receiver_od"),
    ({"receiver_bore": 17.9}, "pin_hole"),
    ({"pin_exit": 9.1}, "pin_exit"),
    ({"pin_offset": 32.5}, "pin_offset"),  # the near edge touches 35% of the length
    ({"pin_offset": 67.5}, "pin_offset"),  # the far edge touches 90% of the length
])
def test_receiver_bore_and_pin_holes_fit(mutate, tmp_path, changes, field):
    catalog = mutate(tmp_path, FRAMES, _added(*_receivers(**changes)))
    assert any(ident == "test.boxb" and message.startswith(field) for ident, message in _said(catalog))


def _gussets(**changes):
    sizes = dict(cross_od=40, frame_inset=130, corner_gusset_leg=93, corner_gusset_thickness=3.5)
    sizes.update(changes)
    return _added(*_receivers(), 'pin_layout = "horizontal"',
                  *_figures(**{k: v for k, v in sizes.items() if v is not None}))


def test_gussets_and_horizontal_pins_on_tubular_frames(mutate, tmp_path):
    cat = mutate(tmp_path, _gussets())
    assert validate(cat) == []
    series = next(s for s in cat.series if s.id == "test.boxb")
    assert series.pin_layout == "horizontal"
    assert series.corner_gusset_leg.value == 93
    assert series.corner_gusset_thickness.value == 3.5


@pytest.mark.parametrize(("change", "reason"), [
    (dict(corner_gusset_leg=None), "must be given together"),
    (dict(corner_gusset_thickness=None), "must be given together"),
    (dict(frame_inset=None), "frame_inset and cross_od"),
    (dict(cross_od=None), "frame_inset and cross_od"),
    (dict(cross_od=35), "chord_od below sqrt(2)"),
    (dict(corner_gusset_leg=105), "gap between adjacent gussets"),
    (dict(corner_gusset_thickness=40), "less than cross_od"),
    (dict(frame_plate_thickness=5), "cannot be used with frame_plate_thickness"),
    (dict(frame_post_inset=5), "cannot be used with frame_post_inset"),
    (dict(centre_frame_setback=5), "cannot be used with centre_frame_setback"),
])
def test_gussets_need_two_fitted_frame_tubes_and_room(mutate, tmp_path, change, reason):
    result = _said(mutate(tmp_path, _gussets(**change)))
    assert any(reason in message for _, message in result)


def test_gussets_exclude_section_diagonals(mutate, tmp_path):
    result = _said(mutate(tmp_path, _gussets(), FRAMES))
    assert any("corner gussets cannot be used with section_braces" in message for _, message in result)


PIN_LAYOUT = 'pin_layout = "top-vertical"'


def test_upper_diagonal_pins_on_measured_receivers(mutate, tmp_path):
    cat = mutate(tmp_path, MEASURED, _added('pin_layout = "upper-diagonal"'))
    assert validate(cat) == []


def _caps(offset=154, diameter=16):
    return _added(*_figures(insert_cap_offset=offset, insert_cap_diameter=diameter))


def _cap_layout(layout="horizontal"):
    return (BOXB, NAME_2M, f'{NAME_2M}\ninsert_cap_layout = "{layout}"')


@pytest.mark.parametrize("layout", ["horizontal", "negative-y-vertical"])
def test_common_insert_cap_sizes_and_individual_layouts(mutate, tmp_path, layout):
    cat = mutate(tmp_path, MEASURED, _caps(), _cap_layout(layout))
    assert validate(cat) == []
    record = next(p for p in cat.products if p.id == "test.boxb.2000")
    assert record.insert_cap_layout == layout
    assert record.series.insert_cap_diameter.value == 16 and record.series.insert_cap_offset.value == 154
    assert record.series.insert_cap_diameter.unit == record.series.insert_cap_offset.unit == "mm"


@pytest.mark.parametrize("edits,reason", [
    ([_caps(), _cap_layout()], "insert caps need a box with receivers"),
    ([MEASURED, _caps(), _cap_layout(), (BOXB, 'profile = "box"', 'profile = "ladder"')], "need a box"),
    ([MEASURED, _added(*_figures(insert_cap_offset=154))], "must be given together"),
    ([MEASURED, _added(*_figures(insert_cap_diameter=16))], "must be given together"),
    ([MEASURED, _cap_layout()], "insert_cap_layout needs"),
    ([MEASURED, _caps()], "need insert_cap_layout"),
    ([MEASURED, _caps(), _cap_layout("vertical")], "is not one of"),
    ([MEASURED, _caps(), _cap_layout(), _fitting()], "cannot be used with end_fitting"),
    ([MEASURED, _caps(diameter=0), _cap_layout()], "insert_cap_diameter must be a finite number"),
    ([MEASURED, _caps(offset=-1), _cap_layout()], "insert_cap_offset must be a finite number"),
    ([MEASURED, _caps(diameter=50 / 2**0.5), _cap_layout()], "insert_cap_diameter must be less"),
    ([MEASURED, _caps(offset=88), _cap_layout()], "beyond receiver_length"),
    ([MEASURED, _caps(offset=992), _cap_layout()], "before half the length"),
])
def test_insert_caps_need_complete_dimensions_and_room_on_the_chord(mutate, tmp_path, edits, reason):
    assert any(reason in message for _, message in _said(mutate(tmp_path, *edits)))


def _piece_caps(offset=164, diameter=12, inner=None, slot=None, bevel=None):
    sizes = dict(insert_cap_offset=offset, insert_cap_diameter=diameter, insert_cap_inner_diameter=inner)
    lines = _figures(**{key: value for key, value in sizes.items() if value is not None})
    if slot is not None:
        lines.append(f"insert_cap_slot_angle = {slot}")
    if bevel is not None:
        lines.append(f"insert_cap_bevel_angle = {bevel}")
    return (BOXB, NAME_2M, "\n".join([NAME_2M, *lines]))


@pytest.mark.parametrize("slotted", [True, False])
def test_individual_insert_cap_sizes_resolve_on_the_straight_only(mutate, tmp_path, slotted):
    caps = _piece_caps(inner=6.5, slot=12.5, bevel=18) if slotted else _piece_caps()
    cat = mutate(tmp_path, MEASURED, caps, _cap_layout())
    assert validate(cat) == []
    record = next(p for p in cat.products if p.id == "test.boxb.2000")
    series = effective_series(record)
    assert record.series.insert_cap_offset is record.series.insert_cap_diameter is None
    assert series.insert_cap_offset.value == 164 and series.insert_cap_diameter.value == 12
    assert record.insert_cap_offset.unit == record.insert_cap_diameter.unit == "mm"
    if slotted:
        assert record.insert_cap_inner_diameter.value == 6.5 and record.insert_cap_inner_diameter.unit == "mm"
        assert record.insert_cap_slot_angle == 12.5 and record.insert_cap_bevel_angle == 18


@pytest.mark.parametrize("edits,reason", [
    ([_piece_caps(), _caps(), _cap_layout()], "either the series or the straight"),
    ([_piece_caps(offset=None)], "must be given together"),
    ([_piece_caps(diameter=None)], "must be given together"),
    ([_piece_caps()], "need insert_cap_layout"),
    ([_piece_caps(offset=86), _cap_layout()], "beyond receiver_length"),
    ([_piece_caps(offset=994), _cap_layout()], "before half the length"),
    ([_piece_caps(), _cap_layout(), _fitting()], "cannot be used with end_fitting"),
    ([_piece_caps(None, None, 6, 12, 18)], "slotted caps need"),
    ([_piece_caps(slot=12, bevel=18), _cap_layout()], "give insert_cap_inner_diameter"),
    ([_piece_caps(inner=6, slot=12), _cap_layout()], "give insert_cap_inner_diameter"),
    ([_piece_caps(inner=6, bevel=18), _cap_layout()], "give insert_cap_inner_diameter"),
])
def test_individual_caps_need_the_correct_dimensions_and_layout(mutate, tmp_path, edits, reason):
    assert any(reason in message for _, message in _said(mutate(tmp_path, MEASURED, *edits)))


@pytest.mark.parametrize("change,reason", [
    (dict(inner=0), "insert_cap_inner_diameter must be a finite number"),
    (dict(inner=12), "insert_cap_inner_diameter must be less"),
    (dict(slot=0), "insert_cap_slot_angle must be above"),
    (dict(slot=90), "insert_cap_slot_angle must be above"),
    (dict(slot="nan"), "insert_cap_slot_angle must be above"),
    (dict(bevel=0), "insert_cap_bevel_angle must be above"),
    (dict(bevel=45), "insert_cap_bevel_angle must be above"),
    (dict(bevel="inf"), "insert_cap_bevel_angle must be above"),
    # A flat 31 mm cap fits the 50 mm chord, but its bevel crosses the 45 degree limit.
    (dict(diameter=31), "bevel must stay within 45 degrees"),
])
def test_slotted_insert_caps_fit_the_chord(mutate, tmp_path, change, reason):
    caps = _piece_caps(**(dict(inner=6, slot=12, bevel=18) | change))
    assert any(reason in message for _, message in _said(mutate(tmp_path, MEASURED, caps, _cap_layout())))


def test_insert_cap_sizes_cannot_be_listed_as_missing_at_either_level(mutate, tmp_path):
    common = (BOXB, '["brace_panels"]', '["brace_panels", "insert_cap_offset"]')
    own = (BOXB, "rev = 1", 'rev = 1\nnot_recorded = ["insert_cap_diameter"]\nnotes = "drawing"')
    assert _said(mutate(tmp_path / "series", MEASURED, _piece_caps(), _cap_layout(), common)) == [
        ("test.boxb", "insert_cap_offset is recorded and also listed in not_published")]
    assert _said(mutate(tmp_path / "piece", MEASURED, _caps(), _cap_layout(), own)) == [
        ("test.boxb.2000", "insert_cap_diameter is recorded and also listed in not_recorded")]


def test_pin_layout_needs_receivers_including_those_with_no_rings(mutate, tmp_path):
    assert validate(mutate(tmp_path / "smooth", MEASURED, _added(PIN_LAYOUT))) == []
    assert _said(mutate(tmp_path / "bare", _added(PIN_LAYOUT))) == [("test.boxb", "pin_layout needs receivers")]
    for index, value in enumerate(('"other"', '""', "true")):
        cat = mutate(tmp_path / str(index), FRAMES, _added(*_receivers(), f"pin_layout = {value}"))
        assert any(message.startswith("pin_layout ") for _, message in _said(cat))


@pytest.mark.parametrize("axis", ["width", "height"])
def test_a_wider_receiver_must_fit_both_chord_centre_spans(mutate, tmp_path, axis):
    ends = _added(*_receivers(receiver_od=62))
    assert validate(mutate(tmp_path / "touch", CENTRES, FRAMES, ends, *_section(**{axis: 62}))) == []
    overlap = mutate(tmp_path / "overlap", CENTRES, FRAMES, ends, *_section(**{axis: 61.9}))
    assert _said(overlap) == [("test.boxb", f"receiver_od exceeds the {axis} between chord centres")]


def test_wide_mouth_needs_a_measured_collar_and_a_narrower_throat(mutate, tmp_path):
    sizes = _receivers(receiver_od=64, receiver_bore=49)
    outer = "receiver_outer_profile = [[0, 32], [62, 32], [74, 23.5], [80, 21]]"
    inner = "receiver_inner_profile = [[0, 24.5], [17, 16], [108, 16]]"
    assert validate(mutate(tmp_path / "clear", CENTRES, FRAMES, _added(*sizes, outer, inner))) == []
    for name, lines in (("plain", sizes), ("narrow", [*_receivers(receiver_od=50, receiver_bore=49),
                                                       outer.replace("32", "25"), inner])):
        cat = mutate(tmp_path / name, CENTRES, FRAMES, _added(*lines))
        assert ("test.boxb", "receiver_bore exceeds the inside diameter of the chord") in _said(cat)

    # At 77 mm the linearly tapered outside has radius 22.25 mm. Check both paths' corners.
    touch = inner.replace("[108, 16]", "[65, 16], [77, 22.25], [80, 16], [108, 16]")
    for name, outside, inside in (("inner", outer, touch), ("outer", outer.replace("23.5", "16"), inner)):
        cat = mutate(tmp_path / name, CENTRES, FRAMES, _added(*sizes, outside, inside))
        assert any(message.startswith("receiver_outer_profile") for _, message in _said(cat))


def test_a_wide_mouth_cannot_reopen_through_the_chord_behind_the_collar(mutate, tmp_path):
    sizes = _receivers(receiver_od=64, receiver_bore=54)
    outer = "receiver_outer_profile = [[0, 32], [62, 32], [80, 21]]"
    inner = "receiver_inner_profile = [[0, 27], [17, 16], [80, 16], [94, 25], [108, 16]]"
    cat = mutate(tmp_path, CENTRES, FRAMES, _added(*sizes, outer, inner))
    assert any(message.startswith("receiver_inner_profile") for _, message in _said(cat))


def test_receiver_ends_need_hollow_chords_wide_enough_for_the_braces(mutate, tmp_path):
    wall = (BOXB, CHORD_WALL, CHORD_WALL.replace("3.0", "25.0"))
    brace = (BOXB, BRACE_LINE, BRACE_LINE.replace("25", "51"))
    assert _said(mutate(tmp_path / "wall", FRAMES, _added(*_receivers()), wall)) == [
        ("test.boxb", "chord_wall must be less than half of chord_od")]
    assert _said(mutate(tmp_path / "brace", FRAMES, _added(*_receivers(cross_od=25)), brace)) == [
        ("test.boxb", "brace_od is larger than chord_od")]


def test_receivers_are_for_straights_without_plates(mutate, tmp_path):
    plated = mutate(tmp_path / "plate", FRAMES, _added(*_receivers(), PLATE))
    assert _said(plated) == [("test.boxb", "receivers cannot be used with end_plate")]
    block = mutate(tmp_path / "block", (BOX, BRACE_LINE, "\n".join([BRACE_LINE, *_receivers()])))
    assert ("test.box.c3", "receivers are only for straights") in _said(block)


@pytest.mark.parametrize("places,changes,field", [
    (None, {}, "section_braces"), ([100], {}, "section_braces"),
    ([100, 300, 290, 1800], {}, "section_braces"), ([100, 100], {}, "section_braces"),
    ([986, 1011], {}, "section_braces"),
    ([92, 1500], {}, "section_braces"), ([500, 1908], {}, "section_braces"),
    ([99, 1900], {"cross_od": 40}, "section_braces"),
    ([98, 1890], {"brace_inset": 109}, "brace_inset"),
])
def test_receiver_frames_are_ordered_and_clear_the_ends(mutate, tmp_path, places, changes, field):
    line = f"{NAME_2M}\nsection_braces = {places}" if places else NAME_2M
    catalog = mutate(tmp_path, (BOXB, NAME_2M, line), _added(*_receivers(**changes)))
    assert any(ident == "test.boxb.2000" and message.startswith(field) for ident, message in _said(catalog))


def test_receiver_facts_may_be_listed_unless_recorded(mutate, tmp_path):
    names = ["receiver_rings", *RECEIVER, "pin_layout"]
    listed = (BOXB, PANELS, "not_published = " + json.dumps(["brace_panels", *names]))
    assert validate(mutate(tmp_path / "listed", listed)) == []
    assert _said(mutate(tmp_path / "both", listed, FRAMES, _added(*_receivers(), PIN_LAYOUT))) == [
        ("test.boxb", f"{name} is recorded and also listed in not_published") for name in names]


NODES = 'panel_nodes = [25, 760, 1974.5]'
NODE_NOTES = 'notes = "Scaled the panel boundaries from the side view, ds p. 1"'
NODE_FIELDS = f'{NAME_2M}\nbrace_panels = 2\n{NODES}\n{NODE_NOTES}'


ROTATED = (BOXB, 'diagonal_faces = "all"', 'diagonal_faces = "all-rotated"')
SPANS = "diagonal_spans = [[110, 720], [705, 1300], [1400, 1890]]"
SPAN_FIELDS = f"{NAME_2M}\nbrace_panels = 3\n{SPANS}\n{NODE_NOTES}"


def _bottom_rails():
    # The upper frame, with 25 mm tubes, clears the 80 mm receivers at
    # 95 mm. The lower rails are the full 50 mm chord diameter.
    series = _added(*_receivers(frame_inset=95, cross_od=50), 'cross_tubes = "bottom"')
    fields = (f'{SPAN_FIELDS}\nfirst_diagonal = "up"\nfirst_top_diagonal = "down"\n'
              'top_spans = [[102, 698], [710, 1320], [1310, 1898]]\n'
              'cross_positions = [113, 702, 1328, 1887]\n'
              'section_braces = [95, 1905]\nsection_directions = ["up", "up"]')
    return (series, (BOXB, 'diagonal_faces = "all"', 'diagonal_faces = "sides-and-top"'),
            (BOXB, PANELS, ""), (BOXB, NAME_2M, fields))


def test_bottom_rails_have_independent_side_and_top_spans(mutate, tmp_path):
    assert validate(mutate(tmp_path, *_bottom_rails())) == []


@pytest.mark.parametrize("old,new,why", [
    ('cross_tubes = "bottom"', "", "together"),
    ('diagonal_faces = "sides-and-top"', 'diagonal_faces = "sides"', "together"),
    ('profile = "box"', 'profile = "ladder"', "box with receivers"),
    ("frame_inset =", "#frame_inset =", "frame_inset"),
    ("receiver_rings =", "#receiver_rings =", "box with receivers"),
    ("cross_od =", "#cross_od =", "cross_od equal to chord_od"),
    ("cross_od = { mm = 50", "cross_od = { mm = 45", "cross_od equal to chord_od"),
    ("brace_od   = { mm = 25.0", "brace_od   = { mm = 36.0", "upper frame tubes"),
    ('cross_tubes = "bottom"', 'cross_tubes = "bottom"\nbrace_verticals = true', "brace_verticals"),
    ('first_diagonal = "up"', "", "first_diagonal and first_top_diagonal"),
    ('first_top_diagonal = "down"', "", "first_diagonal and first_top_diagonal"),
    ("diagonal_spans =", "#diagonal_spans =", "diagonal_spans and top_spans"),
    ("top_spans =", "#top_spans =", "diagonal_spans and top_spans"),
    ("[102, 698], ", "", "top_spans must have as many pairs"),
    ("102, 698", "102, inf", "finite positive positions"),
    ("102, 698", "94, 698", "top_spans must lie between"),
    ("710, 1320", "90, 1320", "top_spans must have strictly increasing"),
    ("710, 1320", "110, 705", "top_spans needs one diagonal"),
    ("cross_positions =", "#cross_positions =", "one more cross_positions"),
    ("113, 702, ", "", "one more cross_positions"),
    ("113, 702", "113, 155", "room for each bottom rail"),
    ("113, 702", "104, 702", "clear of the receivers"),
    ("113, 702", "112, 702", "clear of the frame posts"),
    ("1328, 1887", "1328, 1888", "clear of the frame posts"),
    ("section_directions =", "#section_directions =", "section_directions for both"),
    ("95, 1905", "96, 1905", "section_braces at the two end frames"),
    ("top_spans =", 'top_panel_nodes = [101, 701, 1300, 1899]\ntop_spans =', "top_panel_nodes needs"),
    (NODE_NOTES, "", "needs notes"),
])
def test_bottom_rails_need_clear_end_frames_and_measured_bays(mutate, tmp_path, old, new, why):
    cat = mutate(tmp_path, *_bottom_rails(), (BOXB, old, new))
    assert any(why in message for _, message in _said(cat))


def _ladder(rungs=(95, 1000, 1905)):
    # The same three zigzags as the full-size bottom rails, with a
    # different number of rungs and one internal section diagonal.
    _, faces, panels, _ = _bottom_rails()
    series = _added(*_receivers(frame_inset=95, cross_od=30, cross_wall=3, brace_wall=3), 'cross_tubes = "ladder"')
    fields = (f'{SPAN_FIELDS}\nfirst_diagonal = "down"\nfirst_top_diagonal = "down"\n'
              'top_spans = [[102, 698], [710, 1320], [1310, 1898]]\n'
              f'cross_positions = {list(rungs)}\n'
              'section_braces = [95, 1000, 1905]\nsection_directions = ["up", "down", "up"]')
    return (series, faces, panels, (BOXB, NAME_2M, fields))


@pytest.mark.parametrize("rungs", [(95, 1905), (95, 1000, 1905), (95, 625, 972.5, 1400, 1750, 1905)])
def test_ladder_rungs_can_meet_or_clear_an_internal_section_brace(mutate, tmp_path, rungs):
    assert validate(mutate(tmp_path, *_ladder(rungs))) == []


@pytest.mark.parametrize("old,new,why", [
    ('diagonal_faces = "sides-and-top"', 'diagonal_faces = "sides"', "together"),
    ("cross_od =", "#cross_od =", "ladder rungs need cross_od"),
    ("cross_wall =", "#cross_wall =", "ladder rungs need cross_wall"),
    ("brace_wall =", "#brace_wall =", "ladder rungs need brace_wall"),
    ("cross_wall = { mm = 3", "cross_wall = { mm = 15", "cross_wall must be less than half"),
    ("brace_wall = { mm = 3", "brace_wall = { mm = 12.5", "brace_wall must be less than half"),
    ("cross_od = { mm = 30", "cross_od = { mm = 44", "ladder rungs clear the posts"),
    ("cross_positions =", "#cross_positions =", "including both end rungs"),
    ("cross_positions = [95, 1000, 1905]", "cross_positions = [95]", "including both end rungs"),
    ("cross_positions = [95,", "cross_positions = [96,", "start and end at the frame centres"),
    ("cross_positions = [95,", "cross_positions = [95, 119,", "room for each bottom rail"),
    ("1000, 1905]\nsection_braces", "1000, 1904]\nsection_braces", "start and end at the frame centres"),
    ("section_braces = [95,", "section_braces = [96,", "section_braces at the two end frames"),
    ("1000, 1905]\nsection_directions", "1000, 1904]\nsection_directions", "section_braces at the two end frames"),
    ("section_braces = [95, 1000", "section_braces = [95, 118", "room for each brace"),
    ("section_braces = [95, 1000", "section_braces = [95, 1000.001", "coincide with a ladder rung"),
    ("section_braces = [95, 1000", "section_braces = [95, 1027.4", "coincide with a ladder rung"),
    ('["up", "down", "up"]', '["up", "up"]', "one direction per section_braces"),
])
def test_ladder_needs_measured_sizes_and_clear_stations(mutate, tmp_path, old, new, why):
    cat = mutate(tmp_path, *_ladder(), (BOXB, old, new))
    assert any(why in message for _, message in _said(cat))


def _top_ladder(offset=104):
    series = _added(*_receivers(0, pin_offset=24, frame_inset=130, cross_od=30, cross_wall=3, brace_wall=3),
                    OUTER_PROFILE, INNER_PROFILE, 'cross_tubes = "top-ladder"', 'pin_layout = "top-vertical"')
    fields = (f'{NAME_2M}\n{NODE_NOTES}\nbrace_panels = 2\nfirst_diagonal = "down"\nfirst_top_diagonal = "down"\n'
              'diagonal_spans = [[162, 965], [1035, 1838]]\ntop_spans = [[180, 950], [1050, 1820]]\n'
              'cross_positions = [140, 1000, 1860]\n'
              'insert_cap_inner_diameter = { mm = 6, estimated = true, basis = "end" }\n'
              'insert_cap_slot_angle = 14.4\ninsert_cap_bevel_angle = 15')
    return (series, (BOXB, PANELS, ""), (BOXB, NAME_2M, fields), _caps(offset, 10), _cap_layout("top-vertical"))


def test_top_ladder_can_keep_the_same_slotted_caps_with_different_end_fittings(mutate, tmp_path):
    assert validate(mutate(tmp_path / "common", *_top_ladder())) == []
    assert validate(mutate(tmp_path / "replacement", *_top_ladder(), _fitting())) == []
    # The cap rim at 89 mm clears the common 80 mm receiver but not its 90 mm replacement.
    longer = [line.replace("mm = 72", "mm = 90").replace("[72, 21]", "[90, 21]") for line in FITTING]
    cat = mutate(tmp_path / "overlap", *_top_ladder(offset=94), _fitting(longer))
    assert any("whole cap beyond receiver_length" in message for _, message in _said(cat))


def _insert_pin():
    sizes = _figures(insert_pin_hole=13, insert_pin_shank=12)
    return (*_top_ladder(offset=94), (BOXB, NAME_2M, "\n".join([NAME_2M, *sizes])))


def test_insert_pin_fits_a_straight_rear_passage(mutate, tmp_path):
    cat = mutate(tmp_path, *_insert_pin())
    assert validate(cat) == []
    product = next(p for p in cat.products if p.id == "test.boxb.2000")
    assert product.insert_pin_hole.value == 13 and product.insert_pin_shank.value == 12
    assert product.insert_pin_hole.unit == product.insert_pin_shank.unit == "mm"
    assert product.insert_pin_hole.estimated and product.insert_pin_shank.estimated


@pytest.mark.parametrize("old,new,why", [
    ("insert_pin_hole =", "#insert_pin_hole =", "insert_pin_hole and insert_pin_shank together"),
    ("insert_pin_shank =", "#insert_pin_shank =", "insert_pin_hole and insert_pin_shank together"),
    ('insert_pin_hole = { mm = 13, estimated = true, basis = "scaled" }',
     'insert_pin_hole = { mm = 13, published = "13 mm", source = "ds", page = "1" }', "must be estimated"),
    ('pin_layout = "top-vertical"', 'pin_layout = "horizontal"', "matching pin_layout"),
    ("insert_cap_slot_angle =", "#insert_cap_slot_angle =", "needs slotted caps"),
    (INNER_PROFILE, "", "measured profiles"),
    ("[106, 14]", "[106, 12]", "constant-radius"),
    ("insert_pin_shank = { mm = 12", "insert_pin_shank = { mm = 10", "must exceed insert_cap_diameter"),
    ("insert_pin_shank = { mm = 12", "insert_pin_shank = { mm = 13", "smaller than insert_pin_hole"),
    ("insert_pin_shank = { mm = 12", "insert_pin_shank = { mm = 12.95", "clear the flat sides"),
    ("insert_pin_hole = { mm = 13", "insert_pin_hole = { mm = 19.6", "less than 70%"),
    ("insert_pin_hole = { mm = 13", "insert_pin_hole = { mm = 0", "must be a finite number"),
    ("[106, 14]", "[100.8, 14]", "hole and its margins"),
    ("insert_cap_offset = { mm = 94", "insert_cap_offset = { mm = 86.8", "hole and its margins"),
    ("insert_cap_bevel_angle = 15", "insert_cap_bevel_angle = 5.6", "bevel must end outside"),
])
def test_insert_pin_needs_clearance_at_the_chord_and_bore(mutate, tmp_path, old, new, why):
    cat = mutate(tmp_path, *_insert_pin(), (BOXB, old, new))
    assert any(why in message for _, message in _said(cat))


@pytest.mark.parametrize("old,new,why", [
    ('diagonal_faces = "all"', 'diagonal_faces = "sides"', "top-ladder needs diagonal_faces"),
    ("cross_positions =", "#cross_positions =", "one more cross_positions"),
    ("140, 1000, 1860", "140, 1860", "one more cross_positions"),
    ("140, 1000, 1860", "129, 1000, 1860", "between the end frames"),
    ("162, 965", "162, 1001", "diagonal_spans needs one span"),
    ("1050, 1820", "999, 1820", "top_spans needs one span"),
    ("180, 950", "141, 190", "saddles clear of the top rungs"),
    ("top_spans =", "section_braces = [130, 1870]\ntop_spans =", "cannot be used with section_braces"),
    ("top_spans =", "top_panel_nodes = [140, 1000, 1860]\ntop_spans =", "instead of top_panel_nodes"),
    ("first_top_diagonal =", "#first_top_diagonal =", "first_diagonal and first_top_diagonal"),
])
def test_top_ladder_needs_clear_rungs_and_one_diagonal_per_bay(mutate, tmp_path, old, new, why):
    cat = mutate(tmp_path, *_top_ladder(), (BOXB, old, new))
    assert any(why in message for _, message in _said(cat))


def _plan_braces():
    lines = (f'{NAME_2M}\n{NODE_NOTES}\nbrace_panels = 2\nfirst_diagonal = "up"\nfirst_top_diagonal = "down"\n'
             'diagonal_spans = [[175, 978], [1022, 1825]]\ntop_spans = [[168, 964], [1036, 1832]]')
    return (_gussets(plan_brace_od=21, plan_brace_wall=2), (BOXB, PANELS, ""), (BOXB, NAME_2M, lines))


def test_plan_braces_allow_matching_horizontal_faces_on_a_gusseted_receiver(mutate, tmp_path):
    cat = mutate(tmp_path / "wall", *_plan_braces())
    assert validate(cat) == []
    series = _series_b(cat)
    assert series.plan_brace_od.value == 21 and series.plan_brace_wall.value == 2
    assert series.brace_od.value == 25 and series.cross_od.value == 40
    # A solid outline may establish the diameter alone.
    unknown = (BOXB, "plan_brace_wall =", "#plan_brace_wall =")
    assert validate(mutate(tmp_path / "unknown", *_plan_braces(), unknown)) == []


@pytest.mark.parametrize("old,new,why", [
    ("plan_brace_od =", "#plan_brace_od =", "plan_brace_wall needs plan_brace_od"),
    ("plan_brace_od = { mm = 21", "plan_brace_od = { mm = 44", "perpendicular diagonals"),
    ("plan_brace_wall = { mm = 2", "plan_brace_wall = { mm = 10.5", "plan_brace_wall must be less"),
    ("receiver_rings =", "#receiver_rings =", "plan_brace_od needs a box with receivers"),
    ('diagonal_faces = "all"', 'diagonal_faces = "sides"', "plan_brace_od with receivers needs"),
    ("plan_brace_od =", 'cross_tubes = "top-ladder"\nplan_brace_od =', "cannot be used with cross_tubes"),
    ("diagonal_spans =", "#diagonal_spans =", "diagonal_spans and top_spans"),
    ("top_spans =", "#top_spans =", "diagonal_spans and top_spans"),
    ("first_top_diagonal =", "#first_top_diagonal =", "first_diagonal and first_top_diagonal"),
    ("top_spans =", "section_braces = [130, 1870]\ntop_spans =", "cannot be used with section_braces"),
    ("top_spans =", "top_panel_nodes = [130, 930, 1870]\ntop_spans =", "instead of top_panel_nodes"),
    ("[168, 964], ", "", "top_spans must have as many pairs"),
    ("168, 964", "132, 160", "top_spans must keep the diagonal saddles clear"),
    ("175, 978", "135, 171", "diagonal_spans must keep the diagonal saddles clear"),
    ("175, 978", "175, 1200", "diagonal_spans must keep the diagonal saddles clear"),
])
def test_plan_braces_need_fitted_diagonals_without_ladder_tubes(mutate, tmp_path, old, new, why):
    cat = mutate(tmp_path, *_plan_braces(), (BOXB, old, new))
    assert any(why in message for _, message in _said(cat))


def test_frame_cutback_is_optional_on_a_gusseted_end_frame(mutate, tmp_path):
    field = (BOXB, NAME_2M, f'{NAME_2M}\nframe_cutback = {{ mm = 16.5, estimated = true, basis = "cut" }}')
    assert validate(mutate(tmp_path / "gussets", _gussets(), field)) == []
    plain = mutate(tmp_path / "plain", field)
    assert any("frame_cutback needs corner gussets" in message for _, message in _said(plain))


@pytest.mark.parametrize("field", ["internal_frames = [931]", "bottom_spans = [[165, 870], [1025, 1789]]"])
def test_internal_frames_and_bottom_spans_require_castors(mutate, tmp_path, field):
    cat = mutate(tmp_path, *_plan_braces(), (BOXB, NAME_2M, f'{NAME_2M}\n{field}'))
    assert any("need castors" in message for _, message in _said(cat))


def _wheeled(middle=""):
    width = (BOXB, 'width  = { mm = 300.0, published = "300 mm"', 'width  = { mm = 430.0, published = "430 mm"')
    data = (f'{NAME_2M}\ncastor_diameter = {{ mm = 76, estimated = true, basis = "profile" }}\n'
            'frame_cutback = { mm = 18.125, estimated = true, basis = "cut" }\n'
            'rolling_height = { mm = 394.4, published = "394.4 mm", source = "ds", page = "3" }\n'
            'castors = [[323, -86, 7.625], [729, 86, -2.95], [1271, 86, 175], [1677, -86, -159]]')
    if middle == "tie":
        data = data.replace("[1271,", "[993, -84, 162], [993, 84, -14], [1271,")
        data += "\nbottom_spans = [[168, 929], [1073, 1832]]"
    elif middle == "frame":
        data += "\ninternal_frames = [997]"
    return (*_plan_braces(), width, (BOXB, NAME_2M, data))


@pytest.mark.parametrize("middle", ["", "frame", "tie"])
def test_castors_on_short_arms_or_a_shared_bottom_tie(mutate, tmp_path, middle):
    cat = mutate(tmp_path, *_wheeled(middle))
    assert validate(cat) == []
    p = next(p for p in cat.products if p.id == "test.boxb.2000")
    assert p.rolling_height.value == 394.4 and not p.rolling_height.estimated
    assert p.castor_diameter.value == 76 and p.castor_diameter.estimated
    assert p.frame_cutback.value == 18.125 and p.frame_cutback.estimated
    assert p.castors[0] == (323, -86, 7.625) and len(p.castors) == (6 if middle == "tie" else 4)
    assert p.internal_frames == ((997,) if middle == "frame" else ())
    assert bool(p.bottom_spans) == (middle == "tie")


def _tie_wall():
    field = 'castor_tie_wall = { mm = 3.6, estimated = true, basis = "section view" }'
    return BOXB, NAME_2M, f'{NAME_2M}\n{field}'


def test_castor_tie_wall_opens_the_shared_tube(mutate, tmp_path):
    cat = mutate(tmp_path, *_wheeled("tie"), _tie_wall(), (BOXB, "mm = 18.125", "mm = 19.5"))
    assert validate(cat) == []
    p = next(p for p in cat.products if p.id == "test.boxb.2000")
    assert p.castor_tie_wall.value == 3.6 and p.castor_tie_wall.estimated


@pytest.mark.parametrize("changes", [_plan_braces(), _wheeled(), _wheeled("frame")])
def test_castor_tie_wall_needs_a_pair_on_one_tube(mutate, tmp_path, changes):
    cat = mutate(tmp_path, *changes, _tie_wall())
    assert any("castor_tie_wall needs opposite castors at the same x" in m for _, m in _said(cat))


@pytest.mark.parametrize("old,new,why", [
    ("mm = 3.6", "mm = 0", "must be a finite"),
    ("mm = 3.6", "mm = nan", "must be a finite"),
    ('estimated = true, basis = "section view"', 'published = "3.6 mm", source = "ds", page = "3"',
     "must be estimated"),
    ("mm = 3.6", "mm = 4.8", "must leave room for the mounting boss"),
    ("mm = 3.6", "mm = 2.9", "must leave room for the mounting boss"),
    ("mm = 19.5", "mm = 18.125", "must leave an opening at the chord"),
    ("mm = 19.5", "mm = 18.875", "must leave an opening at the chord"),
])
def test_castor_tie_wall_must_fit_the_boss_and_chord(mutate, tmp_path, old, new, why):
    cat = mutate(tmp_path, *_wheeled("tie"), _tie_wall(), (BOXB, "mm = 18.125", "mm = 19.5"), (BOXB, old, new))
    assert any(f"castor_tie_wall {why}" in m for _, m in _said(cat))


@pytest.mark.parametrize("old,new,why", [
    ("castor_diameter =", "#castor_diameter =", "give castors, castor_diameter and rolling_height together"),
    ("rolling_height =", "#rolling_height =", "give castors, castor_diameter and rolling_height together"),
    ("castors =", "#castors =", "give castors, castor_diameter and rolling_height together"),
    ("frame_cutback =", "#frame_cutback =", "castors need frame_cutback"),
    ("mm = 18.125", "mm = 0", "frame_cutback must be a finite"),
    ("mm = 18.125", "mm = 20", "frame_cutback must be less"),
    ('estimated = true, basis = "cut"', 'published = "18.125 mm", source = "ds", page = "3"', "must be estimated"),
    ('estimated = true, basis = "profile"', 'published = "76 mm", source = "ds", page = "3"', "must be estimated"),
    ('published = "394.4 mm", source = "ds", page = "3"', 'estimated = true, basis = "view"', "may not be estimated"),
    ("mm = 394.4", "mm = 392.9", "rolling_height must agree"),
    ("mm = 76,", "mm = 67,", "mounting boss"),
    ("mm = 76,", "mm = 107,", "mounting boss"),
    ("corner_gusset_leg =", "#corner_gusset_leg =", "castors need a gusseted"),
    ("plan_brace_od =", "#plan_brace_od =", "castors need a gusseted"),
    ("7.625", "nan", "finite castor"),
    ("7.625", "181", "yaw"),
    ("323, -86", "inf, -86", "finite castor"),
    ("323, -86", "323, 0", "clear the chords"),
    ("323, -86", "323, -155", "clear the chords"),
    ("323, -86", "122, -86", "between the end frames"),
    ("323, -86", "178, -86", "side diagonals"),
    ("323, -86", "323, 86", "bottom diagonals"),
    ("729, 86", "427, -86", "castors must clear each other"),
    ("729, 86", "323, -86", "matching opposite pivots"),
    ("729, 86", "323, 85", "matching opposite pivots"),
    ("castors =", "internal_frames = [523]\ncastors =", "saddles clear"),
    ("castors =", "internal_frames = [931, 929]\ncastors =", "strictly increasing"),
    ("castors =", "internal_frames = [101]\ncastors =", "between the end frames"),
    ("castors =", "internal_frames = [998, 1004]\ncastors =", "room for each frame"),
    ("castors =", "bottom_spans = [[192, 725]]\ncastors =", "bottom_spans must have as many"),
    ("castors =", "bottom_spans = [[168, 964], [1036, 1832]]\ncastors =", "omit bottom_spans"),
])
def test_castor_positions_need_room_for_the_wheels_frames_and_braces(mutate, tmp_path, old, new, why):
    cat = mutate(tmp_path, *_wheeled(), (BOXB, old, new))
    assert any(why in message for _, message in _said(cat))


def test_a_bottom_tie_must_clear_the_lower_spans_and_other_frames(mutate, tmp_path):
    tie = _wheeled("tie")
    for i, (old, new, why) in enumerate([
        ("168, 929", "168, 1023", "bottom_spans must keep the diagonal saddles clear"),
        ("castors =", "internal_frames = [997]\ncastors =", "castor supports must clear"),
    ]):
        cat = mutate(tmp_path / str(i), *tie, (BOXB, old, new))
        assert any(why in message for _, message in _said(cat))


@pytest.mark.parametrize("mm,valid", [(395.4, True), (395.5, False)])
def test_castor_height_uses_the_project_size_tolerance(mutate, tmp_path, mm, valid):
    # The section on these wheels measures 394.434 mm high.
    line = 'mm = 394.4, published = "394.4 mm"'
    cat = mutate(tmp_path, *_wheeled(), (BOXB, line, line.replace("394.4", str(mm))))
    if valid:
        assert validate(cat) == []
    else:
        assert _said(cat) == [
            ("test.boxb.2000", "rolling_height must agree with the overall height including the wheels within 1 mm")]


@pytest.mark.parametrize("collar,height,reason", [
    (64, 401.4, None),
    (64, 394.4, "rolling_height must agree"),
    (242, 490.4, "clear the floor"),
])
def test_castors_measure_overall_height_to_the_top_of_an_enlarged_collar(mutate, tmp_path, collar, height, reason):
    # Same 380 by 250 mm grid as the outside-dimension case.
    measured = 'mm = 394.4, published = "394.4 mm"'
    cat = mutate(tmp_path, *_wheeled(),
                 (BOXB, 'cross_section_reference = "outside"', 'cross_section_reference = "centres"'),
                 (BOXB, 'mm = 430.0, published = "430 mm"', 'mm = 380.0, published = "380 mm"'),
                 (BOXB, 'mm = 300.0, published = "300 mm"', 'mm = 250.0, published = "250 mm"'),
                 (BOXB, 'receiver_od = { mm = 46', f'receiver_od = {{ mm = {collar}'),
                 (BOXB, measured, measured.replace("394.4", str(height))))
    if reason is None:
        assert validate(cat) == []
    else:
        assert any(reason in message for _, message in _said(cat))


@pytest.mark.parametrize("pivot,clear", [(-145, True), (-149, False)])
def test_castor_turntable_must_clear_the_lower_chord(mutate, tmp_path, pivot, clear):
    # A 69 mm wheel places the turntable 20.1135 mm below the 25 mm radius
    # chord axis. The boss clears at both pivots but the wider swivel needs
    # over 43 mm between axes at that depth.
    measured = 'mm = 394.4, published = "394.4 mm"'
    cat = mutate(tmp_path, *_wheeled(), (BOXB, "mm = 76,", "mm = 69,"),
                 (BOXB, measured, measured.replace("394.4", "383.4")),
                 (BOXB, "323, -86", f"323, {pivot}"))
    if clear:
        assert validate(cat) == []
    else:
        assert any("turntable" in message for _, message in _said(cat))


def test_top_spans_require_an_independent_horizontal_schedule(mutate, tmp_path):
    line = (BOXB, NAME_2M, f"{NAME_2M}\ntop_spans = [[130, 1840]]")
    assert _said(mutate(tmp_path, line)) == [
        ("test.boxb.2000", "top_spans needs bottom rails, a ladder or plan_brace_od with receivers")]


@pytest.mark.parametrize("radius,middle,reason", [
    # A 25 mm rod in the 200 mm gap between chords, with the last bend at 1870 mm.
    (12.5, 950, "bend_radius must exceed the rod radius"),
    (87.5, 950, "bend_radius must leave space between bends on opposite chords"),
    (23, 1824, "panel_nodes must be more than two bend radii apart"),
    (23, 1823.9, None), (87.4, 950, None), (12.6, 950, None),
])
def test_bend_radius_leaves_room_for_the_rod_and_neighbouring_bends(mutate, tmp_path, radius, middle, reason):
    line = NODE_FIELDS.replace(NODES, f"panel_nodes = [130, {middle}, 1870]")
    line += "\nend_bend = true\n" + _figures(bend_radius=radius)[0]
    cat = mutate(tmp_path, MEASURED, (BOXB, PANELS, ""), (BOXB, NAME_2M, line))
    assert _said(cat) == ([("test.boxb.2000", reason)] if reason else [])


BEND = _figures(bend_radius=23)[0]


# On boxb the pitch is 250 mm and the clear gap between chords is 200 mm.
FRAME_PLATES = dict(frame_plate_thickness=5, frame_plate_size=256, frame_opening_width=145,
                    frame_opening_height=145.134, frame_corner_radius=30.5)
PLATED_NODES = NODE_FIELDS.replace(NODES, "panel_nodes = [180, 1000, 1820]")


def _frame_plate_messages(mutate, folder, *, sizes=FRAME_PLATES, web=PLATED_NODES, fittings=None,
                          extra=(), edits=(ROTATED,)):
    if fittings is None:
        fittings = _receivers(frame_inset=100)
    catalog = mutate(folder, *edits, _added(*fittings, *_figures(**sizes), *extra),
                     (BOXB, PANELS, ""), (BOXB, NAME_2M, web))
    return [message for _, message in _said(catalog)]


@pytest.mark.parametrize("changes,reason", [
    ({}, None),
    (dict(frame_plate_size=256), None),  # Face edges exactly on the chord axes.
    (dict(frame_plate_size=255.9), "frame_plate_size"),
    (dict(frame_edge_radius=2.9), "frame_edge_radius"),
    (dict(frame_edge_radius=3.1), "frame_edge_radius"),
    (dict(frame_edge_radius=0), "frame_edge_radius"),
    (dict(frame_opening_width=215), "frame_opening_width"),
    (dict(frame_opening_height=215), "frame_opening_height"),
    (dict(frame_corner_radius=4), "frame_corner_radius"),
])
def test_rolled_frame_plate_limits(mutate, tmp_path, changes, reason):
    # The 210 mm opening is wider than the 200 mm gap. The 30 mm corners
    # leave its straight portions well inside the gap between chords.
    sizes = dict(frame_plate_thickness=6, frame_plate_size=262, frame_edge_radius=3,
                 frame_opening_width=210, frame_opening_height=208, frame_corner_radius=30)
    messages = _frame_plate_messages(mutate, tmp_path, sizes=sizes | changes)
    if reason:
        assert any(reason in m for m in messages)
    else:
        assert not messages


def test_frame_edge_radius_needs_frame_plates(mutate, tmp_path):
    messages = _frame_plate_messages(mutate, tmp_path, sizes=dict(frame_edge_radius=3))
    assert "frame_edge_radius needs frame plates" in messages


@pytest.mark.parametrize("name", FRAME_PLATES)
def test_frame_plate_dimensions_are_recorded_together(mutate, tmp_path, name):
    sizes = {k: v for k, v in FRAME_PLATES.items() if k != name}
    assert f"frame plates need {name}" in _frame_plate_messages(mutate, tmp_path, sizes=sizes)


@pytest.mark.parametrize("name,value", [
    ("frame_plate_thickness", 0), ("frame_plate_size", 249.9), ("frame_plate_size", 285.36),
    ("frame_opening_width", 200), ("frame_opening_height", 200), ("frame_corner_radius", 72.5),
])
def test_frame_plate_limits(mutate, tmp_path, name, value):
    messages = _frame_plate_messages(mutate, tmp_path, sizes=FRAME_PLATES | {name: value})
    assert any(name in m for m in messages)


@pytest.mark.parametrize("options,reason", [
    (dict(fittings=_figures(frame_inset=100)), "frame plates need receivers and frame_inset"),
    (dict(fittings=_receivers()), "frame plates need receivers and frame_inset"),
    (dict(edits=()), 'frame plates need diagonal_faces = "all-rotated"'),
    (dict(edits=(ROTATED, (BOXB, "height = { mm = 300.0", "height = { mm = 310.0"))),
     "frame plates need a square box with space between the chords"),
    (dict(extra=_figures(frame_post_inset=100)), "frame plates cannot be used with frame_post_inset"),
    (dict(web=PLATED_NODES.replace("panel_nodes = [180, 1000, 1820]", "")), "frame plates need panel_nodes"),
    (dict(web=PLATED_NODES + "\nsection_braces = [100, 1900]"), "frame plates cannot be used with section_braces"),
])
def test_frame_plate_layout_needs_rotated_faces_and_measured_panels(mutate, tmp_path, options, reason):
    assert reason in _frame_plate_messages(mutate, tmp_path, **options)


def test_frame_plate_clearance_waits_for_the_section_dimensions(mutate, tmp_path):
    messages = _frame_plate_messages(mutate, tmp_path, edits=(ROTATED, (BOXB, HEIGHT, "")),
                                     web=PLATED_NODES + "\n" + BEND)
    assert any("height" in m for m in messages)


@pytest.mark.parametrize("centres", ["[100]", "[100, 110, 1900]", "[100, nan]", "[-inf, 1900]",
                                      "[101, 100]", "[100, 100]"])
def test_frame_centres_are_two_ordered_finite_positions(mutate, tmp_path, centres):
    messages = _frame_plate_messages(mutate, tmp_path, web=PLATED_NODES + f"\nframe_centres = {centres}")
    assert "frame_centres needs two strictly increasing finite positions" in messages


@pytest.mark.parametrize("panels,nodes", [(0, []), (1, [112, 214]), (2, [110, 162, 212])])
def test_tubular_frame_centres_override_both_series_insets(mutate, tmp_path, panels, nodes):
    # The nominal 155 mm inset leaves no gap on this 320 mm piece.
    short = (BOXB, 'mm = 2000.0, published = "2 m"', 'mm = 320, published = "320 mm"')
    web = f'{NAME_2M}\nbrace_panels = {panels}\nframe_centres = [96.125, 222.75]\n{NODE_NOTES}'
    if nodes:
        web += f"\npanel_nodes = {nodes}"
    assert not _frame_plate_messages(mutate, tmp_path, sizes={}, web=web, fittings=_receivers(frame_inset=155),
                                     edits=(ROTATED, short))


@pytest.mark.parametrize("sizes", [FRAME_PLATES, {}])
def test_frame_centres_need_notes(mutate, tmp_path, sizes):
    web = PLATED_NODES.replace(NODE_NOTES, "") + "\nframe_centres = [100, 1900]"
    messages = _frame_plate_messages(mutate, tmp_path, sizes=sizes, web=web)
    assert "frame_centres needs notes that explain the measured positions" in messages


@pytest.mark.parametrize("centres,reason", [
    ("[96]", "two strictly increasing finite positions"),
    ("[1900, 96]", "two strictly increasing finite positions"),
    ("[96, inf]", "two strictly increasing finite positions"),
    ("[92, 1900]", "half the frame tube diameter"),
    ("[100, 1908]", "half the frame tube diameter"),
    ("[120, 145]", "a gap between the end frames"),
    ("[181, 1900]", "panel_nodes must lie between the end frames"),
    ("[100, 1819]", "panel_nodes must lie between the end frames"),
])
def test_tubular_frame_centres_clear_receivers_and_contain_the_web(mutate, tmp_path, centres, reason):
    web = PLATED_NODES + f"\nframe_centres = {centres}"
    assert any(reason in m for m in _frame_plate_messages(mutate, tmp_path, sizes={}, web=web))


@pytest.mark.parametrize("options,extra,reason", [
    (dict(edits=()), "", "all-rotated"),
    (dict(fittings=_receivers()), "", "frame_inset"),
    (dict(fittings=_figures(frame_inset=110)), "", "receivers"),
    (dict(extra=["brace_verticals = true"]), "", "brace_verticals"),
    ({}, "section_braces = [100, 1900]", "section_braces"),
    ({}, BEND, "bend_radius"),
    ({}, "panel_run = 360", "panel_run"),
])
def test_tubular_frame_centres_need_plain_rotated_frames(mutate, tmp_path, options, extra, reason):
    web = PLATED_NODES + f"\nframe_centres = [100, 1900]\n{extra}"
    messages = _frame_plate_messages(mutate, tmp_path, sizes={}, web=web, **options)
    assert any("frame_centres" in m and reason in m for m in messages)


def test_tubular_frame_centres_need_measured_panels_unless_unbraced(mutate, tmp_path):
    web = f"{NAME_2M}\nbrace_panels = 2\n{NODE_NOTES}\nframe_centres = [100, 1900]"
    assert "frame_centres needs panel_nodes" in _frame_plate_messages(mutate, tmp_path, sizes={}, web=web)


@pytest.mark.parametrize("centres,reason", [
    ("[82.5, 1900]", "frame_centres must leave both frame plates clear of the receivers"),
    ("[100, 1917.5]", "frame_centres must leave both frame plates clear of the receivers"),
    ("[995, 1000]", "frame_centres must leave a gap between the end frames"),
])
def test_frame_centres_clear_both_shoulders_and_each_other(mutate, tmp_path, centres, reason):
    assert reason in _frame_plate_messages(mutate, tmp_path, web=PLATED_NODES + f"\nframe_centres = {centres}")


def test_frame_centres_override_the_inset_and_use_the_actual_plate_thickness(mutate, tmp_path):
    fittings = _receivers(frame_inset=82.5)
    messages = _frame_plate_messages(mutate, tmp_path / "touch", fittings=fittings)
    assert "frame_inset must leave both frame plates clear of the receivers" in messages
    web = PLATED_NODES + "\nframe_centres = [84.1728, 1916]"
    assert not _frame_plate_messages(mutate, tmp_path / "offset", fittings=fittings, web=web)


@pytest.mark.parametrize("start,end,extra,valid", [
    (180, 1820, "", True), (115, 1820, "", False), (180, 1885, "", False),
    (180, 1820, BEND, True), (140, 1820, BEND, False), (180, 1890, BEND, False),
    (180, 1890, BEND + "\nend_bend = true", True),
])
def test_frame_plates_clear_the_end_cuts_of_the_web(mutate, tmp_path, start, end, extra, valid):
    web = NODE_FIELDS.replace(NODES, f"panel_nodes = [{start}, 1000, {end}]") + "\n" + extra
    messages = _frame_plate_messages(mutate, tmp_path, web=web, sizes=FRAME_PLATES | dict(frame_plate_size=250))
    assert messages == ([] if valid else ["panel_nodes must leave the end cuts clear of both frame plates"])


@pytest.mark.parametrize("edits,extra,reason", [
    ([MEASURED], "end_bend = true", "end_bend needs bend_radius"),
    ([], BEND, "bend_radius needs frame_inset"),
    ([MEASURED, SIDES], BEND, "bend_radius needs diagonals on all four faces"),
    ([MEASURED], BEND + "\npanel_run = 230", "bend_radius cannot be used"),
    ([MEASURED, _added(*_figures(diagonal_run=230))], BEND, "bend_radius cannot be used"),
    ([MEASURED, _added("brace_verticals = true")], BEND, "bend_radius cannot be used"),
    ([MEASURED, ROTATED], BEND + "\ndiagonal_spans = [[130, 990], [990, 1870]]", "bend_radius cannot be used"),
])
def test_bend_radius_needs_a_continuous_rod_on_every_face(mutate, tmp_path, edits, extra, reason):
    line = NODE_FIELDS.replace(NODES, "panel_nodes = [130, 990, 1870]") + "\n" + extra
    cat = mutate(tmp_path, *edits, (BOXB, PANELS, ""), (BOXB, NAME_2M, line))
    assert any(ident == "test.boxb.2000" and message.startswith(reason) for ident, message in _said(cat))


def test_bend_radius_needs_a_bend_between_panels(mutate, tmp_path):
    line = f"{NAME_2M}\nbrace_panels = 1\npanel_nodes = [130, 1870]\n{NODE_NOTES}\n{BEND}"
    cat = mutate(tmp_path, MEASURED, (BOXB, PANELS, ""), (BOXB, NAME_2M, line))
    assert _said(cat) == [("test.boxb.2000", "bend_radius needs panel_nodes with at least two panels")]


@pytest.mark.parametrize("values,extra,valid", [
    ('"down", "up", "up"', "", True),
    ('"down", "up"', "", False),
    ('"up", "up", "flat"', "", False),
    ('"up", "up", "down"', 'first_diagonal = "up"', False),
])
def test_each_individual_span_can_have_its_own_direction(mutate, tmp_path, values, extra, valid):
    line = f"{SPAN_FIELDS}\ndiagonal_directions = [{values}]\n{extra}"
    cat = mutate(tmp_path, ROTATED, (BOXB, PANELS, ""), (BOXB, NAME_2M, line))
    if valid:
        assert validate(cat) == []
    else:
        assert any(msg.startswith("diagonal_directions") for _, msg in _said(cat))


@pytest.mark.parametrize("first", ["up", "down"])
def test_rotated_diagonal_spans_can_overlap_or_leave_gaps(mutate, tmp_path, first):
    line = f'{SPAN_FIELDS}\nfirst_diagonal = "{first}"'
    edits = [ROTATED, (BOXB, PANELS, ""), (BOXB, NAME_2M, line)]
    assert validate(mutate(tmp_path / "plain", *edits)) == []
    assert validate(mutate(tmp_path / "ends", *edits, _added(*_receivers(frame_inset=110)))) == []


@pytest.mark.parametrize("old,new", [
    ("brace_panels = 3", ""), ("brace_panels = 3", "brace_panels = 2"), (NODE_NOTES, 'notes = " "'),
    ("110", "0"), ("110", "nan"), ("720", "inf"), ("1890", "2001"),
    ("720", "110"), ("720", "109"), ("705", "110"), ("705", "109"),
    ("1300", "720"), ("1300", "710"), (SPANS, SPANS + "\npanel_nodes = [100, 700, 1350, 1900]"),
])
def test_diagonal_spans_record_one_ordered_interval_per_panel(mutate, tmp_path, old, new):
    line = SPAN_FIELDS.replace(old, new)
    catalog = mutate(tmp_path, ROTATED, (BOXB, PANELS, ""), (BOXB, NAME_2M, line))
    assert any(message.startswith("diagonal_spans ") for _, message in _said(catalog))


@pytest.mark.parametrize("edit", [SIDES, _added(*_figures(diagonal_run=512)),
                                  _added(*_figures(brace_inset=100)), _added("brace_verticals = true")])
def test_diagonal_spans_reject_conflicting_layouts_and_sides_without_cross_positions(mutate, tmp_path, edit):
    edits = [edit] if edit == SIDES else [ROTATED, edit]
    catalog = mutate(tmp_path, *edits, (BOXB, PANELS, ""), (BOXB, NAME_2M, SPAN_FIELDS))
    assert any(message.startswith("diagonal_spans ") for _, message in _said(catalog))


def _crossed_ends(mutate, folder, *edits):
    sizes = _figures(fork_slot=18, tongue_thickness=16, fork_reach=25, fork_nose_radius=12,
                     fork_root=27, fork_root_radius=6, fork_pin=16, fork_spotface=28, fork_fillet=1.5,
                     fork_outer_floor=17, fork_inner_floor=21, fork_shank=40, frame_inset=70, cross_od=26)
    line = (f'{NAME_2M}\nbrace_panels = 4\nfirst_diagonal = "up"\n{NODE_NOTES}\n'
            'diagonal_spans = [[46, 523], [523, 1000], [999, 1477], [1477, 1954]]')
    return mutate(folder, _added('cross_tubes = "crossed-ends"', *sizes),
                  (BOXB, PANELS, ""), (BOXB, NAME_2M, line), *edits)


@pytest.mark.parametrize("first", ["up", "down"])
def test_matching_fork_webs_extend_past_the_end_crossings(mutate, tmp_path, first):
    # Both projected ends lie outside the X centres at 70 and 1930 mm.
    cat = _crossed_ends(mutate, tmp_path, (BOXB, 'first_diagonal = "up"', f'first_diagonal = "{first}"'))
    assert _said(cat) == []


@pytest.mark.parametrize("old,new,reason", [
    ('diagonal_faces = "all"', 'diagonal_faces = "sides"', "diagonal_faces"),
    ('fork_slot =', '#fork_slot =', "fork_slot"),
    ('25.0, published = "25 mm"', '36.0, published = "36 mm"', "perpendicular diagonals"),
    ('frame_inset = { mm = 70', 'frame_inset = { mm = 53', "frame_inset"),
    ('frame_inset = { mm = 70', 'frame_inset = { mm = 987', "between fork frames"),
    ('cross_od =', '#cross_od =', "cross_od"),
    ('cross_od =', _figures(plan_brace_od=25)[0] + '\ncross_od =', "plan_brace_od"),
    ('first_diagonal = "up"', '', "first_diagonal"),
    ('diagonal_spans =', '#diagonal_spans =', "diagonal_spans"),
    ('[46, 523]', '[39, 523]', "fork_shank"),
    ('[1477, 1954]', '[1477, 1961]', "fork_shank"),
    (NODE_NOTES, NODE_NOTES + '\nside_offsets = [[0, 1], [0, 0], [0, 0], [1, 0]]', "side_offsets"),
    (NODE_NOTES, NODE_NOTES + '\nplan_spans = [[100, 1900]]', "plan_spans"),
    (NODE_NOTES, NODE_NOTES + '\ncross_positions = []', "cross_positions"),
    (NODE_NOTES, NODE_NOTES + '\nsection_braces = [1000]', "section_braces"),
])
def test_crossed_ends_require_clear_forks_and_one_shared_schedule(mutate, tmp_path, old, new, reason):
    cat = _crossed_ends(mutate, tmp_path, (BOXB, old, new))
    assert any(reason in message for _, message in _said(cat))


def test_internal_crossing_at_a_shared_web_node(mutate, tmp_path):
    cat = _crossed_ends(mutate, tmp_path, (BOXB, NODE_NOTES, NODE_NOTES + '\ninternal_frames = [523, 1477]'))
    assert _said(cat) == []


@pytest.mark.parametrize("places,reason", [
    ("1477, 523", "increase"), ("523, 523", "increase"), ("70", "clear each X"),
    ("999", "shared"), ("1000", "shared"), ("1450", "shared"),
])
def test_internal_crossings_need_clearance_and_matching_endpoints(mutate, tmp_path, places, reason):
    cat = _crossed_ends(mutate, tmp_path, (BOXB, NODE_NOTES, NODE_NOTES + f'\ninternal_frames = [{places}]'))
    assert any(reason in message for _, message in _said(cat))


def test_crossed_ends_need_fork_dimensions_even_if_all_are_missing(mutate, tmp_path):
    assert any("fork_slot" in message for _, message in _plate_said(mutate, tmp_path, 'cross_tubes = "crossed-ends"'))


OPPOSITE = "opposite_spans = [[131, 721], [712, 1200], [1203, 1869]]"
OPPOSITE_NODES = "panel_nodes = [130, 720, 1200, 1870]"
OPPOSITE_FIELDS = f"{NAME_2M}\nbrace_panels = 3\n{OPPOSITE_NODES}\n{OPPOSITE}\n{NODE_NOTES}"


TOP_NODES = "top_panel_nodes = [136, 720, 1200, 1870]"
TOP_FIRST = 'first_top_diagonal = "down"'


@pytest.mark.parametrize("top", [TOP_FIRST, TOP_NODES, f"{TOP_FIRST}\n{TOP_NODES}"])
def test_horizontal_faces_can_have_their_own_nodes_or_first_direction(mutate, tmp_path, top):
    line = (BOXB, NAME_2M, OPPOSITE_FIELDS.replace(OPPOSITE, top))
    assert validate(mutate(tmp_path, MEASURED, (BOXB, PANELS, ""), line)) == []


@pytest.mark.parametrize("top", [TOP_FIRST, TOP_NODES])
def test_horizontal_overrides_need_explicit_side_nodes(mutate, tmp_path, top):
    fields = OPPOSITE_FIELDS.replace(OPPOSITE, top).replace(OPPOSITE_NODES, "")
    problems = _said(mutate(tmp_path, MEASURED, (BOXB, PANELS, ""), (BOXB, NAME_2M, fields)))
    assert len(problems) == 1 and "needs panel_nodes" in problems[0][1]


@pytest.mark.parametrize("old,new,why", [
    (", 1200, 1870]", ", 1870]", "as many places"),
    ("136", "129", "end frames"), ("1870", "1871", "end frames"), ("136", "0", "outside the length"),
    ("720", "nan", "outside the length"), ("720", "136", "increasing"), ("720", "135", "increasing"),
])
def test_horizontal_boundaries_match_the_side_count_and_fit_the_frames(mutate, tmp_path, old, new, why):
    fields = OPPOSITE_FIELDS.replace(OPPOSITE, TOP_NODES.replace(old, new))
    problems = _said(mutate(tmp_path, MEASURED, (BOXB, PANELS, ""), (BOXB, NAME_2M, fields)))
    assert any(msg.startswith("top_panel_nodes ") and why in msg for _, msg in problems)


@pytest.mark.parametrize("top", [TOP_FIRST, TOP_NODES])
@pytest.mark.parametrize("edits,extra,why", [
    ([ROTATED], "", "diagonal_faces"), ([SIDES], "", "diagonal_faces"), ([], OPPOSITE, "opposite_spans"),
    ([], "panel_run = 230", "panel_run"), ([], BEND, "bend_radius"),
    ([_added(*_figures(diagonal_run=230))], "", "diagonal_run"),
    ([_added("brace_verticals = true")], "", "brace_verticals"),
])
def test_separate_horizontal_panels_require_matching_opposite_faces(mutate, tmp_path, top, edits, extra, why):
    line = (BOXB, NAME_2M, OPPOSITE_FIELDS.replace(OPPOSITE, f"{top}\n{extra}"))
    problems = _said(mutate(tmp_path, MEASURED, *edits, (BOXB, PANELS, ""), line))
    assert len(problems) == 1 and why in problems[0][1]


@pytest.mark.parametrize("value,why", [('"left"', "not one of"), ("1", "wrong type")])
def test_first_top_diagonal_must_name_a_direction(mutate, tmp_path, value, why):
    line = (BOXB, NAME_2M, f"{NODE_FIELDS}\nfirst_top_diagonal = {value}")
    problems = _said(mutate(tmp_path, (BOXB, PANELS, ""), line))
    assert len(problems) == 1 and why in problems[0][1]


@pytest.mark.parametrize("panels", [PANELS, "brace_panels = 3"])
@pytest.mark.parametrize("edits", [(), (ROTATED,)])
def test_opposite_spans_follow_each_panel_with_gaps_or_overlaps(mutate, tmp_path, panels, edits):
    line = (BOXB, NAME_2M, OPPOSITE_FIELDS.replace("brace_panels = 3", panels))
    assert validate(mutate(tmp_path, MEASURED, *edits, (BOXB, PANELS, ""), line)) == []


@pytest.mark.parametrize("old,new,why", [
    (OPPOSITE_NODES, "", "panel_nodes"), (NODE_NOTES, "", "notes"), (", [1203, 1869]", "", "panel"),
    ("131", "129", "end frames"), ("1869", "1871", "end frames"), ("131", "nan", "finite"),
    ("721", "131", "start before"), ("712", "131", "increasing"), ("1869", "1200", "start before"),
    ("712, 1200", "712, 721", "increasing"),
])
def test_opposite_spans_are_ordered_and_fit_between_the_frames(mutate, tmp_path, old, new, why):
    line = (BOXB, NAME_2M, OPPOSITE_FIELDS.replace(old, new))
    problems = _said(mutate(tmp_path, MEASURED, (BOXB, PANELS, ""), line))
    assert len(problems) == 1 and why in problems[0][1]


@pytest.mark.parametrize("edits,extra,why", [
    ([], "", "frame_inset"), ([MEASURED, SIDES], "", "diagonal_faces"),
    ([MEASURED], "panel_run = 230", "panel_run"), ([MEASURED], BEND, "bend_radius"),
    ([MEASURED, _added(*_figures(diagonal_run=230))], "", "diagonal_run"),
    ([MEASURED, _added("brace_verticals = true")], "", "brace_verticals"),
])
def test_opposite_spans_require_individual_diagonals_on_matching_faces(mutate, tmp_path, edits, extra, why):
    line = (BOXB, NAME_2M, f"{OPPOSITE_FIELDS}\n{extra}")
    problems = _said(mutate(tmp_path, *edits, (BOXB, PANELS, ""), line))
    assert len(problems) == 1 and why in problems[0][1]


@pytest.mark.parametrize("positions", ["[]", "[296, 911.5, 1731]"])
def test_cross_positions_can_be_independent_of_the_side_diagonals(mutate, tmp_path, positions):
    line = f"cross_positions = {positions}"
    spans = (BOXB, NAME_2M, f"{SPAN_FIELDS}\n{line}")
    assert validate(mutate(tmp_path / "spans", SIDES, (BOXB, PANELS, ""), spans)) == []
    plain = (BOXB, NAME_2M, f"{NAME_2M}\n{NODE_NOTES}\n{line}")
    assert validate(mutate(tmp_path / "plain", SIDES, plain)) == []


@pytest.mark.parametrize("positions", ["[-1]", "[0]", "[2000]", "[2001]", "[nan]", "[inf]", "[89, 89]", "[89, 88]"])
def test_cross_positions_are_strictly_increasing_inside_the_length(mutate, tmp_path, positions):
    line = (BOXB, NAME_2M, f"{NAME_2M}\n{NODE_NOTES}\ncross_positions = {positions}")
    said = _said(mutate(tmp_path, SIDES, line))
    assert len(said) == 1 and said[0][1].startswith("cross_positions ")


@pytest.mark.parametrize("positions", ["[]", "[111]"])
@pytest.mark.parametrize("edits,reason", [([ROTATED], "diagonal_faces"), ([SIDES, _added(ALTERNATING)], "cross_tubes"),
                                          ([SIDES, _added("brace_verticals = true")], "brace_verticals"),
                                          ([SIDES], "notes")])
def test_cross_positions_need_notes_and_a_compatible_layout(mutate, tmp_path, positions, edits, reason):
    note = NODE_NOTES if reason != "notes" else 'notes = " "'
    line = (BOXB, NAME_2M, f"{NAME_2M}\n{note}\ncross_positions = {positions}")
    said = _said(mutate(tmp_path, *edits, line))
    assert len(said) == 1 and said[0][1].startswith("cross_positions ") and reason in said[0][1]


@pytest.mark.parametrize("key", ["not_recorded", "not_published"])
def test_empty_cross_positions_are_a_recorded_fact(mutate, tmp_path, key):
    fields = f'{NAME_2M}\n{NODE_NOTES}\n{key} = ["cross_positions"]'
    assert _said(mutate(tmp_path / "listed", SIDES, (BOXB, NAME_2M, fields))) == []
    both = (BOXB, NAME_2M, f"{fields}\ncross_positions = []")
    assert _said(mutate(tmp_path / "both", SIDES, both)) == [
        ("test.boxb.2000", f"cross_positions is recorded and also listed in {key}")]


UNBRACED = f'{NAME_2M}\nbrace_panels = 0\nnotes = "Only two end frames in the drawing, ds p. 1"'


def test_zero_panels_need_receivers_with_a_frame_inset_and_notes(mutate, tmp_path):
    short = (BOXB, 'mm = 2000.0, published = "2 m"', 'mm = 320, published = "320 mm"')
    edits = [short, (BOXB, PANELS, "")]
    line = (BOXB, NAME_2M, UNBRACED)
    assert validate(mutate(tmp_path / "ok", *edits, MEASURED, line)) == []
    blank = (BOXB, NAME_2M, f'{NAME_2M}\nbrace_panels = 0\nnotes = " "')
    assert any("notes" in msg for _, msg in _said(mutate(tmp_path / "blank", *edits, MEASURED, blank)))
    missing = mutate(tmp_path / "missing", *edits, _added(*_receivers()), line)
    assert any("needs frame_inset" in msg for _, msg in _said(missing))
    negative = (BOXB, NAME_2M, UNBRACED.replace("panels = 0", "panels = -1"))
    assert _said(mutate(tmp_path / "negative", *edits, MEASURED, negative)) == [
        ("test.boxb.2000", "brace_panels is below 1")]


@pytest.mark.parametrize("field,value", [
    ("first_diagonal", '"up"'), ("panel_nodes", "[1000]"), ("diagonal_spans", "[[130, 1870]]"),
    ("section_braces", "[1000]"), ("cross_positions", "[1000]"),
])
def test_zero_panels_exclude_other_bracing(mutate, tmp_path, field, value):
    faces = SIDES if field == "cross_positions" else ROTATED
    line = (BOXB, NAME_2M, f"{UNBRACED}\n{field} = {value}")
    catalog = mutate(tmp_path, faces, MEASURED, (BOXB, PANELS, ""), line)
    assert any(field in msg for _, msg in _said(catalog))


def test_zero_panels_allow_diagonals_across_the_end_frames(mutate, tmp_path):
    line = (BOXB, NAME_2M, f'{UNBRACED}\nsection_braces = [130, 1870]\nfirst_section_brace = "up"')
    assert validate(mutate(tmp_path, MEASURED, (BOXB, PANELS, ""), line)) == []


def test_frame_inset_requires_receivers_and_clearance_on_every_straight(mutate, tmp_path):
    plain = mutate(tmp_path / "plain", _added(*_figures(frame_inset=125)))
    assert _said(plain) == [("test.boxb", "frame_inset needs receivers")]
    for value in ("nan", 0, 92.4, 987.5):
        cat = mutate(tmp_path / str(value), _added(*_receivers(frame_inset=value)))
        assert any(message.startswith("frame_inset ") for _, message in _said(cat))


@pytest.mark.parametrize("extra,field", [
    ("section_braces = [650]", None), ("section_braces = [100, 1800]", "section_braces"),
    ("section_braces = [500, 1900]", "section_braces"), (SPANS, None),
    (SPANS.replace("110", "109"), "diagonal_spans"), (SPANS.replace("1890", "1891"), "diagonal_spans"),
    ("panel_nodes = [110, 800, 1890]\npanel_run = 700", "panel_run"),
])
def test_frame_inset_locates_the_frames_independently_of_the_bracing(mutate, tmp_path, extra, field):
    fields = SPAN_FIELDS if "diagonal_spans" in extra else NODE_FIELDS
    line = fields.replace(SPANS if fields == SPAN_FIELDS else NODES, extra)
    catalog = mutate(tmp_path, ROTATED, _added(*_receivers(frame_inset=110)),
                     (BOXB, PANELS, ""), (BOXB, NAME_2M, line))
    if field:
        assert any(message.startswith(field + " ") for _, message in _said(catalog))
    else:
        assert validate(catalog) == []


def test_diagonal_spans_also_respect_frames_located_by_section_braces(mutate, tmp_path):
    line = SPAN_FIELDS + "\nsection_braces = [120, 1900]"
    cat = mutate(tmp_path, ROTATED, _added(*_receivers()), (BOXB, PANELS, ""), (BOXB, NAME_2M, line))
    assert _said(cat) == [("test.boxb.2000", "diagonal_spans must lie between the end frames")]


@pytest.mark.parametrize("first,last,run,field", [
    (100, 1900, 900, None), (110, 1890, 898, None),  # A diagonal may run past its panel.
    (99, 1890, 800, "panel_nodes"), (110, 1901, 800, "panel_nodes"),
    (110, 1880, 911, "panel_run"), (120, 1890, 911, "panel_run"),
])
def test_the_bracing_stands_between_the_receiver_frames(mutate, tmp_path, first, last, run, field):
    line = NODE_FIELDS.replace(NODES, f"panel_nodes = [{first}, 1000, {last}]")
    line += f"\nsection_braces = [100, 1900]\npanel_run = {run}"
    catalog = mutate(tmp_path, _added(*_receivers()), (BOXB, PANELS, ""), (BOXB, NAME_2M, line))
    assert _said(catalog) == ([("test.boxb.2000", f"{field} must lie between the end frames")] if field else [])


@pytest.mark.parametrize("value", ["0", "-2", "nan", "inf", "true", '"400"'])
def test_a_panel_run_is_a_positive_finite_number(mutate, tmp_path, value):
    line = f"{NODE_FIELDS}\npanel_run = {value}"
    catalog = mutate(tmp_path, (BOXB, PANELS, ""), (BOXB, NAME_2M, line))
    assert any(message.startswith("panel_run ") for _, message in _said(catalog))


def test_panel_run_needs_nodes_and_excludes_a_series_run(mutate, tmp_path):
    run = "\npanel_run = 425"
    alone = mutate(tmp_path / "alone", (BOXB, NAME_2M, NAME_2M + run))
    assert _said(alone) == [("test.boxb.2000", "panel_run needs panel_nodes")]
    both = mutate(tmp_path / "both", (BOXB, PANELS, ""), (BOXB, NAME_2M, NODE_FIELDS + run),
                  _added(*_figures(diagonal_run=415)))
    assert _said(both) == [("test.boxb.2000", "panel_run cannot be used with diagonal_run")]


def test_a_panel_run_cannot_reach_past_the_end_of_a_straight(mutate, tmp_path):
    line = NODE_FIELDS + "\npanel_run = 790"
    catalog = mutate(tmp_path, (BOXB, PANELS, ""), (BOXB, NAME_2M, line))
    assert _said(catalog) == [("test.boxb.2000", "panel_run extends past the end of the straight")]


OPPOSED = (BOXB, 'diagonal_faces = "all"', 'diagonal_faces = "all-opposed"')
OPPOSED_FIELDS = NODE_FIELDS.replace(NODES, "panel_nodes = [150, 1000, 1850]") + "\npanel_run = 800"


@pytest.mark.parametrize("field", ["first_diagonal", "first_top_diagonal"])
def test_opposed_directions_need_a_shared_grid_without_measured_runs(mutate, tmp_path, field):
    def check(name, fields, extra=""):
        line = (BOXB, NAME_2M, f'{fields}\n{field} = "up"\n{extra}')
        return _said(mutate(tmp_path / name, OPPOSED, (BOXB, PANELS, ""), line))

    assert check("single", NODE_FIELDS) == []
    missing = check("missing", f"{NAME_2M}\nbrace_panels = 2")
    assert missing == [("test.boxb.2000", f"{field} needs panel_nodes on opposed faces")]
    for name, extra in (("run", ""), ("offset", "opposed_panel_offset = 0")):
        errors = check(name, OPPOSED_FIELDS, extra)
        assert errors == [("test.boxb.2000", f"{field} cannot be used with panel_run or opposed_panel_offset on opposed faces")]


def test_opposed_directions_do_not_allow_a_separate_top_grid(mutate, tmp_path):
    fields = f'{NODE_FIELDS}\nfirst_diagonal = "up"\n{TOP_FIRST}'
    assert _said(mutate(tmp_path / "both", OPPOSED, (BOXB, PANELS, ""), (BOXB, NAME_2M, fields))) == []
    line = (BOXB, NAME_2M, f"{fields}\n{TOP_NODES}")
    assert _said(mutate(tmp_path / "extra", OPPOSED, (BOXB, PANELS, ""), line)) == [
        ("test.boxb.2000", 'top_panel_nodes needs diagonal_faces = "all"')]


@pytest.mark.parametrize("sign", [-1, 1])
@pytest.mark.parametrize("frames,limit", [(True, 45), (False, 175)])
def test_opposed_panel_offset_keeps_both_pairs_of_faces_inside_the_ends(mutate, tmp_path, sign, frames, limit):
    # The centred axes reach 175 and 1825 mm. The measured frames sit 130 mm from each end.
    edits = [OPPOSED, (BOXB, PANELS, "")]
    if frames:
        edits.append(MEASURED)
    for step in (0, .1):
        line = f"{OPPOSED_FIELDS}\nopposed_panel_offset = {sign * (limit + step)}"
        cat = mutate(tmp_path / str(step), *edits, (BOXB, NAME_2M, line))
        if step:
            reason = "must lie between the end frames" if frames else "extends past the end of the straight"
            assert any(reason in message for _, message in _said(cat))
        else:
            assert validate(cat) == []


def test_opposed_panel_offset_cannot_move_the_original_pair_clear_of_a_frame(mutate, tmp_path):
    # The first axis starts at 125 mm on top but at 135 mm underneath. The frame is at 130 mm.
    line = OPPOSED_FIELDS.replace("1000", "900") + "\nopposed_panel_offset = 10"
    cat = mutate(tmp_path, OPPOSED, MEASURED, (BOXB, PANELS, ""), (BOXB, NAME_2M, line))
    assert _said(cat) == [("test.boxb.2000", "panel_run with opposed_panel_offset must lie between the end frames")]


@pytest.mark.parametrize("value,run,opposed,reason", [
    ("nan", True, True, "must be a finite number"), ("-inf", True, True, "must be a finite number"),
    ("true", True, True, "has the wrong type"), ('"5"', True, True, "has the wrong type"),
    (0, False, True, "needs panel_run"), (0, True, False, 'needs diagonal_faces = "all-opposed"'),
])
def test_opposed_panel_offset_needs_a_measured_run_on_opposite_faces(
        mutate, tmp_path, value, run, opposed, reason):
    line = f"{OPPOSED_FIELDS if run else NODE_FIELDS}\nopposed_panel_offset = {value}"
    edits = [OPPOSED] if opposed else []
    cat = mutate(tmp_path, *edits, (BOXB, PANELS, ""), (BOXB, NAME_2M, line))
    assert _said(cat) == [("test.boxb.2000", f"opposed_panel_offset {reason}")]


@pytest.mark.parametrize("value,extra,valid", [
    ('["up", "up"]', "", True), ('["down", "up"]', "", True),
    ('["up", "up"]', '\nfirst_section_brace = "up"', False),
    ('["up"]', "", False), ('["up", "left"]', "", False), ('["up", 1]', "", False), ("[]", "", False),
])
def test_section_directions_give_one_direction_per_brace(mutate, tmp_path, value, extra, valid):
    line = f"{FRAMES[2]}\nsection_directions = {value}{extra}"
    catalog = mutate(tmp_path, (BOXB, NAME_2M, line))
    if valid:
        assert validate(catalog) == []
    else:
        assert any(message.startswith("section_directions ") for _, message in _said(catalog))


@pytest.mark.parametrize("old,new,message", [
    ("brace_panels = 2", "", "panel_nodes needs brace_panels"),
    ("brace_panels = 2", "brace_panels = 1", "panel_nodes needs one more place than brace_panels"),
    ("brace_panels = 2", "brace_panels = 3", "panel_nodes needs one more place than brace_panels"),
    ("25,", "0,", "panel_nodes holds a place outside the length"),
    ("1974.5", "2000", "panel_nodes holds a place outside the length"),
    ("760", "nan", "panel_nodes holds a place outside the length"),
    ("760", "25", "panel_nodes must be strictly increasing"),
    ("760", "20", "panel_nodes must be strictly increasing"),
    (NODE_NOTES, "", "panel_nodes needs notes that say how the positions were estimated"),
    (NODE_NOTES, 'notes = "  "', "panel_nodes needs notes that say how the positions were estimated"),
])
def test_panel_nodes_bound_each_panel_inside_the_length(mutate, tmp_path, old, new, message):
    line = NODE_FIELDS.replace(old, new)
    catalog = mutate(tmp_path, (BOXB, PANELS, ""), (BOXB, NAME_2M, line))
    assert _said(catalog) == [("test.boxb.2000", message)]


def test_estimated_nodes_need_an_explicitly_unpublished_count_and_two_boundaries(mutate, tmp_path):
    line = NODE_FIELDS.replace("brace_panels = 2", PANELS)
    cat = mutate(tmp_path / "estimated", (BOXB, PANELS, ""), (BOXB, NAME_2M, line))
    assert _said(cat) == []
    short = line.replace(NODES, "panel_nodes = [760]")
    cat = mutate(tmp_path / "short", (BOXB, PANELS, ""), (BOXB, NAME_2M, short))
    assert _said(cat) == [("test.boxb.2000", "panel_nodes needs at least two places to estimate a count")]


def test_measured_panel_nodes_must_match_the_series_inset_at_each_end(mutate, tmp_path):
    product = (BOXB, NAME_2M, NODE_FIELDS)
    assert validate(mutate(tmp_path / "alone", (BOXB, PANELS, ""), product)) == []
    inset = 'brace_inset = { mm = 25, estimated = true, basis = "scaled" }'
    for end, nodes in [("start", "[24, 760, 1975]"), ("end", "[25, 760, 1974.5]"), ("both", "[25, 760, 1975]")]:
        fields = NODE_FIELDS.replace(NODES, "panel_nodes = " + nodes)
        catalog = mutate(tmp_path / end, (BOXB, PANELS, inset), (BOXB, NAME_2M, fields))
        expected = [] if end == "both" else [("test.boxb.2000", "panel_nodes must agree with brace_inset at both ends")]
        assert _said(catalog) == expected


@pytest.mark.parametrize("key", ["not_published", "not_recorded"])
@pytest.mark.parametrize("fields,fact", [(NODE_FIELDS, NODES), (OPPOSED_FIELDS, "opposed_panel_offset = 0")])
def test_panel_measurements_can_be_listed_only_when_absent(mutate, tmp_path, key, fields, fact):
    field = fact.split()[0]
    listed = fields.replace(fact, "") + f'\n{key} = ["{field}"]'
    for name, line in (("absent", listed), ("given", listed + "\n" + fact)):
        catalog = mutate(tmp_path / name, OPPOSED, (BOXB, PANELS, ""), (BOXB, NAME_2M, line))
        error = ("test.boxb.2000", f"{field} is recorded and also listed in {key}")
        assert _said(catalog) == ([] if name == "absent" else [error])


OUTSIDE = "section_braces holds a place outside the length"


@pytest.mark.parametrize("inset,refused", [(499.9, False), (500, True), (501, True)])
def test_brace_inset_leaves_room_for_panels_on_each_straight(mutate, tmp_path, inset, refused):
    line = 'diagonal_faces = "all"'
    extra = f'brace_inset = {{ mm = {inset}, estimated = true, basis = "scaled" }}'
    catalog = mutate(tmp_path, (BOX, line, f"{line}\n{extra}"))
    # The series also has a 3 m straight and a junction.
    expected = [("test.box.1000", "brace_inset must be less than half the length")]
    assert _said(catalog) == (expected if refused else [])


@pytest.mark.parametrize("direction,places,message", [
    ('"down"', True, None),
    ('"up"', True, None),
    ('"up"', False, "first_section_brace needs section_braces"),
    ('"left"', True, "first_section_brace 'left' is not one of: up, down"),
    ("1", True, "first_section_brace has the wrong type"),
])
def test_first_section_brace_needs_a_direction_and_a_brace(mutate, tmp_path, direction, places, message):
    line = f"{NAME_2M}\nfirst_section_brace = {direction}"
    if places:
        line += "\nsection_braces = [100.0]"
    catalog = mutate(tmp_path, (BOXB, NAME_2M, line))
    assert _said(catalog) == ([("test.boxb.2000", message)] if message else [])


def test_a_junction_cannot_give_a_first_section_brace(mutate, tmp_path):
    catalog = mutate(tmp_path, (BOX, NAME_C3, f'{NAME_C3}\nfirst_section_brace = "down"'))
    assert _said(catalog) == [("test.box.c3", "unknown key 'first_section_brace' for a junction")]


@pytest.mark.parametrize(("places", "refused"), [
    ("[0.0]", True), ("[3000.0]", True), ("[-5.0]", True), ("[nan]", True), ("[0.5, 2999.5]", False),
    ("[0.0, 3000.0]", True), ("[1500.0, 3000.5]", True),
])
def test_a_brace_inside_the_truss_lies_within_the_length(mutate, tmp_path, places, refused):
    catalog = mutate(tmp_path, (BOX, 'name = "3 m straight"', f'name = "3 m straight"\nsection_braces = {places}'))
    assert _said(catalog) == ([("test.box.3000", OUTSIDE)] if refused else [])


@pytest.mark.parametrize("edit", [
    (BOX, "length = { mm = 3000.0,", "#length = { mm = 3000.0,"),
    (BOX, "length = { mm = 3000.0,", "length = { mm = 0.0,"),
])
def test_the_places_of_braces_are_not_judged_without_a_length(mutate, tmp_path, edit):
    catalog = mutate(tmp_path, edit, (BOX, 'name = "3 m straight"', 'name = "3 m straight"\nsection_braces = [5.0]'))
    assert OUTSIDE not in [message for _, message in _said(catalog)]


def test_a_block_may_not_record_braces_inside_a_truss(mutate, tmp_path):
    catalog = mutate(tmp_path, (BOX, NAME_C3, f"{NAME_C3}\nsection_braces = [100.0]"))
    assert _said(catalog) == [("test.box.c3", "unknown key 'section_braces' for a junction")]


@pytest.mark.parametrize("name", ["section_braces", "first_section_brace"])
def test_braces_inside_the_truss_are_a_fact_of_a_product(mutate, tmp_path, name):
    listed = (BOXB, PANELS, f'not_published = ["brace_panels", "{name}"]')
    catalog = mutate(tmp_path / "listed", listed)
    assert _said(catalog) == [] and _said(catalog, "warning") == []
    line = f'{NAME_2M}\nsection_braces = [100.0]\nfirst_section_brace = "up"'
    both = mutate(tmp_path / "both", listed, (BOXB, NAME_2M, line))
    assert _said(both) == [("test.boxb", f"{name} is recorded and also listed in not_published")]


# Bays between full frames.

BAY_SIZES = ("bay_top_od", "bay_bottom_od", "diagonal_foot")
NO_DIAGONAL_LEFT = "diagonal_foot leaves no diagonal in a panel"


def _bays_said(mutate, folder, *lines, every=2, sides=True, panels=None, edits=()):
    """The error messages for boxb.toml with these lines in its series, and then these edits."""
    lines = [*([] if every is None else [f"frame_every = {every}"]), *lines]
    changes = [_added(*lines)]
    if sides:
        changes.append((BOXB, 'diagonal_faces = "all"', 'diagonal_faces = "sides"'))
    if panels is not None:
        changes += [(BOXB, NAME_2M, f"{NAME_2M}\nbrace_panels = {panels}"), (BOXB, PANELS, "not_published = []")]
    return [message for _, message in _said(mutate(folder, *changes, *edits))]


def _without(start):
    """The edit of boxb.toml that comments out the line that starts so."""
    return (BOXB, start, f"#{start}")


NO_DIAGONALS = _without("diagonal_faces =")


def test_a_series_with_bays_is_valid(mutate, tmp_path):
    sizes = _figures(bay_top_od=20.0, bay_bottom_od=40.0, diagonal_foot=60.0)
    assert _bays_said(mutate, tmp_path, *sizes, panels=4) == []


@pytest.mark.parametrize("every", [1, 0, -2])
def test_a_frame_stands_at_every_second_node_at_most(mutate, tmp_path, every):
    said = _bays_said(mutate, tmp_path, *_figures(diagonal_foot=600.0), every=every, panels=5)
    assert said == ["frame_every is below 2"]


def test_uprights_and_diagonal_run_are_not_used_with_frames(mutate, tmp_path):
    assert _bays_said(mutate, tmp_path / "up", "brace_verticals = true") == [
        "brace_verticals is not used with frame_every"]
    assert _bays_said(mutate, tmp_path / "none", "brace_verticals = false") == []
    assert _bays_said(mutate, tmp_path / "run", *_figures(diagonal_run=250.0)) == [
        "diagonal_run is not used with frame_every"]
    lines = ["brace_verticals = true", *_figures(diagonal_run=250.0, bay_top_od=51.0)]
    said = _bays_said(mutate, tmp_path / "all", *lines, every=1, sides=False)
    assert len(said) == 5 and set(said) == {
        "bay_top_od is larger than chord_od", "frame_every is below 2",
        "brace_verticals is not used with frame_every", "diagonal_run is not used with frame_every",
        'bay_top_od needs diagonal_faces = "sides"'}


def test_other_layouts_of_the_bracing_are_not_used_with_frames(mutate, tmp_path):
    assert _bays_said(mutate, tmp_path / "tubes", 'cross_tubes = "alternating"') == [
        "cross_tubes is not used with frame_every"]
    assert "receiver_rings is not used with frame_every" in _bays_said(mutate, tmp_path / "rings", "receiver_rings = 2")
    nodes = (BOXB, "brace_panels = 2", 'brace_panels = 2\npanel_nodes = [25, 760, 1975]\nnotes = "Measured."')
    assert _bays_said(mutate, tmp_path / "nodes", panels=2, edits=(nodes,)) == [
        "panel_nodes is not used with frame_every"]


def test_a_brace_inset_is_not_used_with_frames(mutate, tmp_path):
    assert _bays_said(mutate, tmp_path, *_figures(brace_inset=100.0), panels=4) == [
        "brace_inset is not used with frame_every"]


def test_a_panel_run_is_not_used_with_frames(mutate, tmp_path):
    run = (BOXB, NAME_2M, f"{NAME_2M}\npanel_run = 300")
    assert _bays_said(mutate, tmp_path / "alone", edits=(run,)) == ["panel_run is not used with frame_every"]
    nodes = (BOXB, "brace_panels = 2",
             'brace_panels = 2\npanel_nodes = [25, 760, 1975]\npanel_run = 300\nnotes = "Measured."')
    assert _bays_said(mutate, tmp_path / "nodes", panels=2, edits=(nodes,)) == [
        "panel_nodes is not used with frame_every", "panel_run is not used with frame_every"]


IN_THE_END_FRAME = "a member inside a bay runs into the end frame"


def test_a_member_inside_a_bay_stands_clear_of_a_deep_end_frame(mutate, tmp_path):
    # An end frame 90 mm deep behind 10 mm plates, so the first node is 55 mm in and a panel is 1890 / panels.
    deep = _chamfered(end_frame_depth=90)

    def said(folder, panels, **members):
        return _bays_said(mutate, tmp_path / folder, *deep, *_figures(**members), panels=panels)

    for name in BAY_SIZES[:2]:
        # 1890 / 34 = 55.6 mm clears (90 + 15) / 2 = 52.5 mm; 1890 / 36 is just that, so the two touch.
        assert said(f"{name}-34", 34, **{name: 15.0}) == []
        assert said(f"{name}-36", 36, **{name: 15.0}) == [IN_THE_END_FRAME]
    # The thicker of the two members decides: (90 + 25) / 2 = 57.5 mm.
    assert said("two", 34, bay_top_od=15.0, bay_bottom_od=25.0) == [IN_THE_END_FRAME]
    # Without a member inside a bay nothing stands there.
    assert said("none", 36) == []


def test_a_member_inside_a_bay_stands_clear_of_a_thinner_cross_tube(mutate, tmp_path):
    # The cross tube is the 25 mm of the brace; the member is 40 mm: (25 + 40) / 2 = 32.5 mm.
    member = _figures(bay_top_od=40.0)
    assert _bays_said(mutate, tmp_path / "clear", *member, panels=60) == []                  # 32.9 mm
    assert _bays_said(mutate, tmp_path / "over", *member, panels=62) == [IN_THE_END_FRAME]   # 31.9 mm


def _framed(mutate, folder, panels, alignment="outside", depth=90, width=25, every=2, **figures):
    """What is said for chamfered ends on boxb.toml. An outside frame narrower than half the 50 mm chord stands
    wholly above the axis of a member across the top."""
    ends = _chamfered(alignment, end_plate_inset=8, end_plate_chamfer=62, end_frame_depth=depth,
                      end_frame_width=width)
    return _bays_said(mutate, folder, *ends, *_figures(**figures), panels=panels, every=every)


def test_a_narrow_outside_end_frame_is_cleared_by_a_thin_member(mutate, tmp_path):
    # A frame 12 mm wide reaches down to 25 - 12 = 13 mm above the axis: a member of 20 mm stays under it, although
    # its panel of 1890 / 36 = 52.5 mm is below (90 + 20) / 2 = 55 mm. Centred on the chords the two meet.
    member = dict(width=12, bay_top_od=20.0)
    assert _framed(mutate, tmp_path / "outside", 36, **member) == []
    assert _framed(mutate, tmp_path / "centres", 36, "centres", **member) == [IN_THE_END_FRAME]


def test_only_the_flank_of_a_member_faces_a_narrow_outside_end_frame(mutate, tmp_path):
    # 20 mm wide, so 5 mm above the axis, where a member of 30 mm is sqrt(15**2 - 5**2) = 14.1 mm thick each way:
    # 89 / 2 + 14.1 = 58.6 mm. Its panel of 1891 / 32 = 59.1 mm is clear; 1891 / 34 = 55.6 mm is not.
    member = dict(depth=89, width=20, bay_top_od=30.0)
    assert _framed(mutate, tmp_path / "clear", 32, **member) == []
    assert _framed(mutate, tmp_path / "over", 34, **member) == [IN_THE_END_FRAME]


FRAME_IN_THE_END_FRAME = "a full frame runs into the end frame"


def test_a_full_frame_stands_clear_of_a_deep_end_frame(mutate, tmp_path):
    # An end frame 150 mm deep and cross tubes of 15 mm: the first full frame, two panels in, must be more than
    # (150 + 15) / 2 = 82.5 mm from the centre of the end frame. 2 * 1830 / 44 = 83.2 mm; 2 * 1830 / 46 = 79.6 mm.
    frame = dict(depth=150, cross_od=15.0)
    assert _framed(mutate, tmp_path / "clear", 44, **frame) == []
    assert _framed(mutate, tmp_path / "over", 46, **frame) == [FRAME_IN_THE_END_FRAME]
    # One bay has no full frame inside it, also where an end frame is so deep that one two panels in would meet it.
    assert _framed(mutate, tmp_path / "one-bay", 2, depth=1350, cross_od=15.0) == [
        "end_plate and end_frame_depth together must be less than half the length"]
    # A narrow outside frame stands above a tube as thin as this.
    assert _framed(mutate, tmp_path / "narrow", 46, width=12, **frame) == []


def test_a_tube_that_just_touches_a_narrow_outside_end_frame_is_refused(mutate, tmp_path):
    # 15 mm wide, so 10 mm above the axis: a tube of 20 mm touches the lower edge of the frame along a line.
    def said(folder, panels, **figures):
        return _framed(mutate, tmp_path / folder, panels, width=15, **figures)

    assert said("touch", 46, bay_top_od=20.0) == [IN_THE_END_FRAME]
    assert said("over", 46, bay_top_od=20.02) == [IN_THE_END_FRAME]
    assert said("under", 46, bay_top_od=19.98) == []
    assert said("far", 40, bay_top_od=20.0) == []                       # 1890 / 40 = 47.25 mm, past the frame.
    # A full frame: 2 * 1830 / 80 = 45.75 mm from the centre of an end frame 150 mm deep.
    assert said("frame", 80, depth=150, cross_od=20.0) == [FRAME_IN_THE_END_FRAME]


def test_a_thin_member_passes_under_a_narrow_outside_end_frame(mutate, tmp_path):
    # 12 mm wide, so 13 mm above the axis: the panel of 1890 / 46 = 41.1 mm is under half the frame's depth.
    assert _framed(mutate, tmp_path, 46, width=12, bay_top_od=20.0) == []


def test_an_end_frame_wider_than_half_a_chord_reaches_the_axis(mutate, tmp_path):
    assert _framed(mutate, tmp_path, 36, width=40, bay_top_od=20.0) == [IN_THE_END_FRAME]


def test_a_member_in_a_single_bay_has_no_full_frame_to_clear(mutate, tmp_path):
    # One bay of two panels of (92.8 - 2 * 15) / 2 = 31.4 mm: past (10 + 48) / 2 = 29 mm at the end frame, and
    # under the 31.5 mm that a full frame would need.
    short = (BOXB, 'mm = 2000.0, published = "2 m"', 'mm = 92.8, published = "92.8 mm"')
    ends = _chamfered(end_plate_inset=8, end_plate_chamfer=62, end_frame_depth=10, end_frame_width=25)
    sizes = _figures(cross_od=15.0, bay_top_od=48.0)
    assert _bays_said(mutate, tmp_path, *ends, *sizes, panels=2, edits=(short,)) == []


def test_an_unusable_end_frame_depth_is_said_once_with_frames(mutate, tmp_path):
    said = _framed(mutate, tmp_path, 36, depth="inf", bay_top_od=20.0)
    assert said == ["end_frame_depth must be a finite number above zero"]


def test_a_missing_end_frame_depth_is_said_once_with_frames(mutate, tmp_path):
    # One bay of two panels of (92.8 - 2 * 17.5) / 2 = 28.9 mm, where a cross tube of 15 mm is taken for the depth:
    # the member of 48 mm would then run into the end frame, being within (15 + 48) / 2 = 31.5 mm of its centre.
    short = (BOXB, 'mm = 2000.0, published = "2 m"', 'mm = 92.8, published = "92.8 mm"')
    ends = _chamfered(end_plate_inset=8, end_plate_chamfer=62, end_frame_depth=None, end_frame_width=25)
    sizes = _figures(cross_od=15.0, bay_top_od=48.0)
    said = _bays_said(mutate, tmp_path, *ends, *sizes, panels=2, edits=(short,))
    assert said == ["chamfered end plates need end_frame_depth"]


@pytest.mark.parametrize(("alignment", "width", "edits", "said"), [
    ("outside", None, (), ["chamfered end plates need end_frame_width"]),
    ("outside", "inf", (), ["end_frame_width must be a finite number above zero"]),
    (None, 12, (), ["chamfered end plates need end_frame_alignment"]),
    ("middle", 12, (), ["end_frame_alignment 'middle' is not one of: outside, centres"]),
    ("outside", 12, (_without("chord_od   ="),), ["chamfered end plates need chord_od", "chord_od is missing"]),
    ("outside", 12, ((BOXB, 'chord_od   = { mm = 50.0, published = "50 mm"',
                      'chord_od   = { mm = inf, published = "50 mm"'),),
     ["chord_od must be a finite number above zero"]),
], ids=["no-width", "bad-width", "no-alignment", "bad-alignment", "no-chord", "bad-chord"])
def test_an_unknown_reach_of_an_end_frame_is_said_once_with_frames(mutate, tmp_path, alignment, width, edits, said):
    # 12 mm wide and outside, the frame stays clear of this member, but not if it reaches down to the axis.
    ends = _chamfered(alignment, end_plate_inset=8, end_plate_chamfer=62, end_frame_depth=90, end_frame_width=width)
    # A missing chord_od is named twice, by two rules: the end plates need it, and the series lacks a required
    # fact. Only the first is said of a draft product that is excused from the fact.
    assert _bays_said(mutate, tmp_path, *ends, *_figures(bay_top_od=20.0), panels=36, edits=edits) == said


TWO_MEMBERS = "a member inside a bay runs into the next one"


def test_two_members_inside_a_bay_stand_clear_of_each_other(mutate, tmp_path):
    # Members of 40 mm and panels of 1975 / 48 = 41.1 mm and 1975 / 51 = 38.7 mm.
    member = _figures(bay_top_od=40.0)
    assert _bays_said(mutate, tmp_path / "clear", *member, every=3, panels=48) == []
    # The thicker of the two members decides.
    two = _figures(bay_top_od=40.0, bay_bottom_od=20.0)
    assert _bays_said(mutate, tmp_path / "over", *two, every=3, panels=51) == [TWO_MEMBERS]
    swapped = _figures(bay_top_od=20.0, bay_bottom_od=40.0)
    assert _bays_said(mutate, tmp_path / "swapped", *swapped, every=3, panels=51) == [TWO_MEMBERS]
    # A bay of two panels holds one member.
    assert _bays_said(mutate, tmp_path / "one", *member, panels=52) == []


IN_A_FULL_FRAME = "a member inside a bay runs into a full frame"


def test_a_member_inside_a_bay_stands_clear_of_a_full_frame(mutate, tmp_path):
    # The end frame is only 10 mm deep, the cross tube 15 mm and the member 48 mm: the end frame needs panels above
    # (10 + 48) / 2 = 29 mm, a full frame inside the straight above (15 + 48) / 2 = 31.5 mm.
    sizes = dict(depth=10, cross_od=15.0, bay_top_od=48.0)
    assert _framed(mutate, tmp_path / "clear", 62, **sizes) == []                          # 1970 / 62 = 31.8 mm
    # 30.8 mm; the thicker of the two members decides.
    assert _framed(mutate, tmp_path / "over", 64, bay_bottom_od=15.0, **sizes) == [IN_A_FULL_FRAME]
    swapped = sizes | dict(bay_top_od=15.0, bay_bottom_od=48.0)
    assert _framed(mutate, tmp_path / "swapped", 64, **swapped) == [IN_A_FULL_FRAME]


def test_the_other_clearances_are_judged_where_an_end_frame_cannot_be(mutate, tmp_path):
    # Without its width, how far the end frame reaches is unknown; a full frame and the next member are not.
    unknown = "chamfered end plates need end_frame_width"
    said = _framed(mutate, tmp_path / "frame", 64, width=None, depth=10, cross_od=15.0, bay_top_od=48.0)
    assert said == [unknown, IN_A_FULL_FRAME]
    # Members of 40 mm and panels of 1890 / 51 = 37.1 mm.
    said = _framed(mutate, tmp_path / "member", 51, width=None, every=3, bay_top_od=40.0)
    assert said == [unknown, TWO_MEMBERS]


def test_a_panel_thinner_than_a_cross_tube_is_said_once_with_a_member(mutate, tmp_path):
    # 1975 / 80 = 24.7 mm, under the 25 mm of the cross tube and into the end frame and the next node too.
    said = _bays_said(mutate, tmp_path, *_figures(bay_top_od=40.0), every=4, panels=80)
    assert said == [THIN_PANEL]



@pytest.mark.parametrize("name", ["fork_slot", "stack_plate", "backbone_od"])
def test_bays_refuse_forks_stacking_feet_and_a_centre_rail(mutate, tmp_path, name):
    assert f"{name} is not used with frame_every" in _bays_said(mutate, tmp_path, *_figures(**{name: 10.0}), panels=4)


def test_a_lowered_end_frame_is_nearer_a_member_inside_a_bay(mutate, tmp_path):
    # A frame 20 mm wide starts 25 - 20 = 5 mm above the axis: 80 / 2 + sqrt(8.5**2 - 5**2) = 46.9 mm, under a
    # panel of 1900 / 40 = 47.5 mm. Set back by 4 mm it starts 1 mm above: 40 + sqrt(8.5**2 - 1) = 48.4 mm.
    def said(folder, **setback):
        ends = _chamfered(bars="top-bottom", end_plate_return=None, end_frame_depth=80, end_frame_width=20,
                          **setback)
        return _bays_said(mutate, tmp_path / folder, *ends, *_figures(bay_top_od=17.0), panels=40)

    assert said("flush") == []
    assert said("lowered", end_frame_setback=4) == [IN_THE_END_FRAME]


@pytest.mark.parametrize(("name", "line"), [
    ("diagonal_spans", "diagonal_spans = [[100, 500], [500, 900], [1100, 1500], [1500, 1900]]"),
    ("cross_positions", "cross_positions = [500, 1500]"),
    ("cross_positions", "cross_positions = []"),
    ("frame_centres", "frame_centres = [100, 1900]"),
    ("internal_frames", "internal_frames = [500, 1500]"),
])
def test_bays_refuse_places_of_single_members(mutate, tmp_path, name, line):
    said = _bays_said(mutate, tmp_path, panels=4, edits=((BOXB, NAME_2M, f"{NAME_2M}\n{line}"),))
    assert f"{name} is not used with frame_every" in said


@pytest.mark.parametrize("name", BAY_SIZES)
def test_a_fact_of_a_bay_needs_frame_every(mutate, tmp_path, name):
    assert _bays_said(mutate, tmp_path, *_figures(**{name: 40.0}), every=None) == [f"{name} needs frame_every"]


@pytest.mark.parametrize("name", BAY_SIZES[:2])
@pytest.mark.parametrize("edits", [
    (),
    ((BOXB, 'diagonal_faces = "all"', 'diagonal_faces = "top-bottom"'),),
    (NO_DIAGONALS,),
], ids=["all", "top-bottom", "absent"])
def test_a_bay_member_needs_a_top_and_bottom_without_diagonals(mutate, tmp_path, name, edits):
    said = _bays_said(mutate, tmp_path, *_figures(**{name: 40.0}), sides=False, edits=edits)
    assert said == [f'{name} needs diagonal_faces = "sides"']


@pytest.mark.parametrize("edits", [
    (),
    ((BOXB, 'diagonal_faces = "all"', 'diagonal_faces = "top-bottom"'),),
    (NO_DIAGONALS,),
], ids=["all", "top-bottom", "absent"])
def test_a_bay_member_that_is_not_drawn_runs_into_nothing(mutate, tmp_path, edits):
    # Panels of 31.9 mm, where a drawn member of 40 mm would reach the end frame.
    said = _bays_said(mutate, tmp_path, *_figures(bay_top_od=40.0), sides=False, panels=62, edits=edits)
    assert said == ['bay_top_od needs diagonal_faces = "sides"']


@pytest.mark.parametrize("name", BAY_SIZES[:2])
def test_a_bay_member_is_no_thicker_than_a_chord(mutate, tmp_path, name):
    assert _bays_said(mutate, tmp_path / "most", *_figures(**{name: 50.0})) == []
    assert _bays_said(mutate, tmp_path / "over", *_figures(**{name: 51.0})) == [f"{name} is larger than chord_od"]
    for folder, edit in (("absent", (BOXB, "chord_od   =", "#chord_od =")),
                         ("zero", (BOXB, "mm = 50.0, published", "mm = 0.0, published"))):
        said = _bays_said(mutate, tmp_path / folder, *_figures(**{name: 51.0}), edits=(edit,))
        assert not any(message.endswith("is larger than chord_od") for message in said)


@pytest.mark.parametrize("name", BAY_SIZES[:2])
def test_a_bay_member_is_held_to_the_rules_for_a_figure(mutate, tmp_path, name):
    assert _bays_said(mutate, tmp_path / "zero", *_figures(**{name: 0.0})) == [
        f"{name} must be a finite number above zero"]
    assert _bays_said(mutate, tmp_path / "basis", f"{name} = {{ mm = 40.0, estimated = true }}") == [
        f"{name} is estimated and lacks basis"]


def test_the_panels_of_a_straight_fill_whole_bays(mutate, tmp_path):
    def said(every, panels, *lines):
        return _bays_said(mutate, tmp_path / f"{every}_{panels}_{len(lines)}", *lines, every=every, panels=panels)

    assert said(2, 4) == said(3, 6) == said(2, None) == []
    for every, panels in ((2, 5), (3, 4), (3, 2)):
        assert said(every, panels) == ["brace_panels is not a multiple of frame_every"]
    for panels in (0, -1):
        assert said(2, panels) == said(2, panels, *_figures(diagonal_foot=60.0)) == ["brace_panels is below 1"]


def _foot_said(mutate, folder, foot, *lines, **options):
    return _bays_said(mutate, folder / str(foot), *lines, *_figures(diagonal_foot=foot), **options)


def test_a_foot_leaves_a_diagonal_in_its_panel(mutate, tmp_path):
    # (2000 - 2 * 12.5) / 4 = 493.75 mm.
    assert _foot_said(mutate, tmp_path / "bare", 493.7, panels=4) == []
    for foot in (493.75, 600.0):
        assert _foot_said(mutate, tmp_path / "bare", foot, panels=4) == [NO_DIAGONAL_LEFT]
    # (2000 - 2 * 30) / 4 = 485 mm.
    plated = (PLATE, *_figures(cross_od=40.0))
    assert _foot_said(mutate, tmp_path / "plated", 484.9, *plated, panels=4) == []
    assert _foot_said(mutate, tmp_path / "plated", 485.0, *plated, panels=4) == [NO_DIAGONAL_LEFT]


THIN_PANEL = "a panel is no longer than a cross tube is thick"


def test_a_panel_is_longer_than_a_cross_tube_is_thick(mutate, tmp_path):
    def said(folder, *lines, **options):
        return _bays_said(mutate, tmp_path / folder, *lines, **options)

    # (2000 - 2 * 12.5) / 78 = 25.32 mm, / 80 = 24.69 mm, and / 79 is the 25 mm of the brace itself.
    assert said("78", panels=78) == []
    assert said("80", panels=80) == [THIN_PANEL]
    assert said("79", every=79, panels=79) == [THIN_PANEL]
    # Without brace_panels, 1000 panels of 1.975 mm and 8 of 246.875 mm.
    assert said("spacing", every=1000) == [THIN_PANEL]
    assert said("estimate") == []
    assert said("foot", *_figures(diagonal_foot=60.0), panels=80) == [THIN_PANEL, NO_DIAGONAL_LEFT]
    # (2000 - 2 * 20) / 48 = 40.83 mm, / 50 = 39.2 mm.
    cross = _figures(cross_od=40.0)
    assert said("cross-48", *cross, panels=48) == []
    assert said("cross-50", *cross, panels=50) == [THIN_PANEL]
    assert said("no-length", edits=(NO_LENGTH,), panels=80) == ["length is missing"]
    assert said("no-brace", edits=(NO_BRACE,), panels=80) == ["brace_od is missing"]


def test_a_foot_leaves_a_diagonal_in_an_estimated_panel(mutate, tmp_path):
    def check(folder, fits, refused, *lines, **options):
        assert _foot_said(mutate, tmp_path / folder, fits, *lines, **options) == []
        for foot in refused:
            assert _foot_said(mutate, tmp_path / folder, foot, *lines, **options) == [NO_DIAGONAL_LEFT]

    check("height", 246.8, (246.875, 600.0))                                 # 8 panels
    check("pitch", 493.7, (493.75,), *_figures(brace_pitch=400.0))           # 4 panels
    check("plated", 242.4, (242.5,), PLATE, *_figures(cross_od=40.0))        # 8 panels
    check("centres", 329.1, (329.2,), every=3, edits=(CENTRES,))             # 6 panels


@pytest.mark.parametrize(("every", "pitch", "panels", "panel"), [
    (2, None, 8, 246.875), (3, None, 6, 329.166667), (7, None, 7, 282.142857), (2, 400.0, 4, 493.75),
    (3, 700.0, 3, 658.333333),
])
def test_the_foot_rule_counts_the_panels_that_the_straight_is_drawn_with(
        mutate, tmp_path, fixture_catalog, every, pitch, panels, panel):
    product = next(p for p in fixture_catalog.products if p.id == "test.boxb.2000")
    spacing = None if pitch is None else dataclasses.replace(product.series.brace_od, value=pitch)
    series = dataclasses.replace(product.series, frame_every=every, brace_pitch=spacing)
    zigzag = generate(dataclasses.replace(product, series=series)).symbol[3]
    assert len(zigzag) == panels + 1
    drawn = (zigzag[1][0] - zigzag[0][0]) * 1000
    assert drawn == pytest.approx(panel, abs=1e-6)
    lines = [] if pitch is None else _figures(brace_pitch=pitch)
    for folder, foot, said in (("fits", drawn - 0.01, []), ("over", drawn + 0.01, [NO_DIAGONAL_LEFT])):
        assert _bays_said(mutate, tmp_path / folder, *lines, *_figures(diagonal_foot=foot), every=every,
                          sides=False) == said


NO_LENGTH, NO_WIDTH, NO_HEIGHT = _without("length ="), _without("width  ="), _without("height =")
NO_CHORD, NO_BRACE = _without("chord_od   ="), _without("brace_od   =")
NO_REFERENCE = _without("cross_section_reference =")
NO_BRACE_SIZE = (BOXB, "mm = 25.0, published", "mm = 0.0, published")
NO_HEIGHT_SIZE = (BOXB, 'height = { mm = 300.0', 'height = { mm = 0.0')


def test_the_foot_rule_says_nothing_without_its_sizes(mutate, tmp_path):
    def said(folder, *lines, foot=600.0, edits=(), panels=None):
        return _bays_said(mutate, tmp_path / folder, *_figures(diagonal_foot=foot), *lines, edits=edits,
                          panels=panels)

    for folder, lines, edits in (("length", (), (NO_LENGTH,)), ("cross", _figures(cross_od=0.0), ()),
                                 ("plate", _figures(end_plate=0.0), ())):
        assert NO_DIAGONAL_LEFT not in said(folder, *lines, edits=edits, panels=4)
    assert said("no-brace", edits=(NO_BRACE,), panels=4) == ["brace_od is missing"]
    assert said("zero-brace", edits=(NO_BRACE_SIZE,), panels=4) == ["brace_od must be a finite number above zero"]

    for name, edits in (("length", (NO_LENGTH,)), ("width", (NO_WIDTH,)), ("height", (NO_HEIGHT,)),
                        ("brace_od", (NO_BRACE,)), ("chord_od", (CENTRES, NO_CHORD))):
        assert said(f"est-{name}", edits=edits) == [f"{name} is missing"]
    for name, lines, edits in (("height", (), (NO_HEIGHT_SIZE,)), ("brace_pitch", _figures(brace_pitch=0.0), ()),
                               ("cross_od", _figures(cross_od=0.0), ()),
                               ("end_plate", _figures(end_plate=0.0), ())):
        assert said(f"est-zero-{name}", *lines, edits=edits) == [f"{name} must be a finite number above zero"]

    # A size that the estimate does not read does not silence the rule.
    assert said("pitched", *_figures(brace_pitch=400.0), edits=(NO_HEIGHT,)) == [NO_DIAGONAL_LEFT, "height is missing"]
    assert said("outside", edits=(NO_CHORD,)) == [NO_DIAGONAL_LEFT, "chord_od is missing"]
    assert said("unsaid", edits=(NO_REFERENCE,)) == [NO_DIAGONAL_LEFT, "cross_section_reference is missing"]
    inside = (BOXB, 'cross_section_reference = "outside"', 'cross_section_reference = "inside"')
    assert said("inside", edits=(inside,)) == [
        "cross_section_reference 'inside' is not one of: outside, centres", NO_DIAGONAL_LEFT]

    # The cross tube's size is cross_od where recorded, so a brace_od left out does not silence the rule.
    assert said("cross-given", *_figures(cross_od=40.0), edits=(NO_BRACE,), panels=4) == [
        NO_DIAGONAL_LEFT, "brace_od is missing"]
    assert said("given-height", edits=(NO_HEIGHT,), panels=4) == [NO_DIAGONAL_LEFT, "height is missing"]
    assert said("given-pitch", *_figures(brace_pitch=0.0), panels=4) == [
        "brace_pitch must be a finite number above zero", NO_DIAGONAL_LEFT]
    for foot in (0.0, "nan"):
        assert said(f"foot-{foot}", foot=foot, panels=4) == ["diagonal_foot must be a finite number above zero"]


@pytest.mark.parametrize("name", BAY_SIZES)
def test_the_sizes_of_a_bay_may_be_listed_as_not_published(mutate, tmp_path, name):
    listed = (BOXB, PANELS, f'not_published = ["brace_panels", "{name}"]')
    assert _bays_said(mutate, tmp_path / "listed", edits=(listed,)) == []
    assert _bays_said(mutate, tmp_path / "both", *_figures(**{name: 40.0}), edits=(listed,)) == [
        f"{name} is recorded and also listed in not_published"]
    every = (BOXB, PANELS, 'not_published = ["brace_panels", "frame_every"]')
    assert _bays_said(mutate, tmp_path / "every", edits=(every,)) == [
        "not_published names an unknown fact: frame_every"]


def test_the_rules_of_the_diagonals_and_of_the_foot_without_frame_every(mutate, tmp_path):
    # Each rule stands alone: a member inside a bay needs both frames and a top without diagonals.
    assert _bays_said(mutate, tmp_path / "faces", *_figures(bay_top_od=40.0), every=None, sides=False) == [
        "bay_top_od needs frame_every", 'bay_top_od needs diagonal_faces = "sides"']
    # A foot as long as this is said to leave no diagonal only where there are frames.
    assert _bays_said(mutate, tmp_path / "foot", *_figures(diagonal_foot=600.0), every=None, panels=4) == [
        "diagonal_foot needs frame_every"]


# A plate of four corner parts, on boxb: 300 mm square with 50 mm chords.

GOOD_PLATE = {"end_plate": 10.0, "end_plate_bars": "corners", "end_plate_bar": 140.0, "bolt_centres": 180.0,
              "bolt_centres_inner": 140.0, "bolt_hole": 16.0}
NO_HOLES = {"bolt_centres": None, "bolt_centres_inner": None, "bolt_hole": None}


def _corner_lines(**changes):
    """The lines of the good plate with these changes; None leaves a line out."""
    values = GOOD_PLATE | changes
    lines = []
    for name, value in values.items():
        if value is None:
            continue
        if name == "end_plate":
            lines.append(PLATE if value == 10.0 else _figures(end_plate=value)[0])
        elif name == "end_plate_bars":
            lines += _bars(value)
        else:
            lines += _figures(**{name: value})
    return lines


def _corner_said(mutate, folder, **changes):
    return [message for _, message in _plate_said(mutate, folder, *_corner_lines(**changes))]


def test_a_plate_of_corner_parts_is_valid(mutate, tmp_path):
    for number, changes in enumerate(({}, NO_HOLES, {"bolt_centres_inner": None}, {"bolt_hole": None})):
        assert _corner_said(mutate, tmp_path / str(number), **changes) == []


INNER_NEEDS = ('bolt_centres_inner needs end_plate_bars = "corners", or chamfered top and bottom bars '
               'with returns only on round frames')


def test_what_a_plate_of_corner_parts_needs(mutate, tmp_path):
    names = ["end_plate_bars", "end_plate_bar", "bolt_centres", "bolt_centres_inner", "bolt_hole"]
    assert _corner_said(mutate, tmp_path / "plate", end_plate=None) == [f"{name} needs end_plate" for name in names]
    assert _corner_said(mutate, tmp_path / "bar", end_plate_bar=None) == [
        'end_plate_bars = "corners" needs end_plate_bar']
    for bars in ("sides", "top-bottom", "all", None):
        assert _corner_said(mutate, tmp_path / str(bars), end_plate_bar=80.0, end_plate_bars=bars) == [
            INNER_NEEDS]
    assert _corner_said(mutate, tmp_path / "centres", bolt_centres=None) == [
        "bolt_hole needs bolt_centres", "bolt_centres_inner needs bolt_centres"]
    assert _corner_said(mutate, tmp_path / "neither", bolt_centres=None, bolt_hole=None) == [
        "bolt_centres_inner needs bolt_centres"]


@pytest.mark.parametrize("bars", ["sides", "top-bottom"])  # with returns, which these have
def test_inner_bolt_holes_are_refused_with_a_chamfered_plate(mutate, tmp_path, bars):
    lines = [*_chamfered(bars=bars), *_figures(bolt_centres_inner=140.0)]
    assert _plate_said(mutate, tmp_path, *lines) == [
        ("test.boxb", INNER_NEEDS), ("test.boxb", "bolt_centres_inner must keep adjacent bolt holes clear of each other")]


NOT_SMALLER = "bolt_centres_inner is not smaller than bolt_centres"
TOUCH = "the two bolt holes of a corner part touch each other"


@pytest.mark.parametrize(("changes", "message"), [
    ({"bolt_centres_inner": 180.0}, NOT_SMALLER),
    ({"bolt_centres_inner": 181.0}, NOT_SMALLER),
    ({"bolt_centres_inner": 180.0, "bolt_hole": None}, NOT_SMALLER),
    ({"bolt_centres_inner": 179.9}, TOUCH),
    ({"bolt_centres_inner": 148.0}, TOUCH),
    ({"bolt_centres_inner": 147.9}, None),
])
def test_the_inner_holes_stand_nearer_the_middle_and_apart(mutate, tmp_path, changes, message):
    assert _corner_said(mutate, tmp_path, **changes) == ([] if message is None else [message])


TOO_SHORT = "end_plate_bar is too short for a corner part"


def test_a_corner_part_is_long_enough_and_no_longer_than_half_the_section(mutate, tmp_path):
    assert _corner_said(mutate, tmp_path / "short", end_plate_bar=60.3, **NO_HOLES) == [TOO_SHORT]
    assert _corner_said(mutate, tmp_path / "long enough", end_plate_bar=60.4, **NO_HOLES) == []
    assert _corner_said(mutate, tmp_path / "holes", end_plate_bar=60.3) == [TOO_SHORT]
    assert _corner_said(mutate, tmp_path / "half", end_plate_bar=150.0) == []
    assert _corner_said(mutate, tmp_path / "over", end_plate_bar=151.0) == [WIDE]
    for width, height in ((200.0, 300.0), (300.0, 200.0)):
        for reach, said in ((100.0, []), (101.0, [("test.boxb", WIDE)])):
            catalog = mutate(tmp_path / f"{width}-{reach}", *_section(width=width, height=height),
                             _added(*_corner_lines(end_plate_bar=reach, **NO_HOLES)))
            assert _said(catalog) == said


NOT_IN_PARTS = "the bolt holes do not lie in the corner parts of the plate"


@pytest.mark.parametrize(("changes", "refused"), [
    ({"bolt_centres": 203.0, "bolt_centres_inner": None}, False),
    ({"bolt_centres": 147.0, "bolt_centres_inner": None}, False),
    ({"bolt_centres": 204.0, "bolt_centres_inner": None}, True),
    ({"bolt_centres": 146.0, "bolt_centres_inner": None}, True),
    ({"bolt_hole": 48.9, "bolt_centres_inner": None}, False),
    ({"bolt_hole": 49.0, "bolt_centres_inner": None}, True),
    ({"bolt_centres_inner": 113.0}, False),
    ({"bolt_centres_inner": 112.0}, True),
])
def test_every_hole_lies_in_its_corner_part(mutate, tmp_path, changes, refused):
    assert _corner_said(mutate, tmp_path, **changes) == ([NOT_IN_PARTS] if refused else [])


def test_the_hole_rule_uses_the_outside_width_and_height(mutate, tmp_path):
    # An outer hole of 16 mm stands u in from the side and v in from the top or bottom. It clears the two short
    # edges of its part above 25 + 8 = 33, and the cut and the long edge while u + v is between
    # 60.36 + 25 + 8 * sqrt(2) = 96.67 and reach + 25 - 8 * sqrt(2).
    def said(folder, section, reach, centres):
        lines = _corner_lines(end_plate_bar=reach, bolt_centres=centres, bolt_centres_inner=None)
        return _said(mutate(tmp_path / folder, *section, _added(*lines)))

    refused = [("test.boxb", NOT_IN_PARTS)]
    # 300 wide and 260 high, reach 120: u = 150 - centres / 2, v = 130 - centres / 2 and u + v at most 133.69.
    # 156 gives u = 72, v = 52 and u + v = 124. 194 gives u = 53, v = 33 and u + v = 86, under the cut.
    assert said("low-156", _section(height=260.0), 120.0, 156.0) == []
    assert said("low-194", _section(height=260.0), 120.0, 194.0) == refused
    # 250 by 250 between the centres of 50 mm chords is 300 by 300 outside. Reach 140: u = v = 150 - centres / 2
    # and u + v at most 153.69. 180 gives u + v = 120. 140 gives u + v = 160, over the long edge.
    between = [*_section(width=250.0, height=250.0), CENTRES]
    assert said("centres-180", between, 140.0, 180.0) == []
    assert said("centres-140", between, 140.0, 140.0) == refused


@pytest.mark.parametrize("name", ["end_plate_bar", "bolt_centres", "bolt_centres_inner", "bolt_hole"])
@pytest.mark.parametrize("value", [0.0, -5.0, "nan"])
def test_the_rules_of_a_corner_part_say_nothing_of_a_value_that_is_no_size(mutate, tmp_path, name, value):
    assert _corner_said(mutate, tmp_path, **{name: value}) == [f"{name} must be a finite number above zero"]


def test_the_rules_of_a_corner_part_say_nothing_without_the_chord(mutate, tmp_path):
    catalog = mutate(tmp_path, (BOXB, "chord_od   =", "#chord_od ="), _added(*_corner_lines(end_plate_bar=60.3)))
    assert {message for _, message in _said(catalog)} == {"chord_od is missing"}


NO_CHORD_OD = (BOXB, "chord_od   =", "#chord_od =")


def test_a_chord_pitch_without_the_chord_is_said_by_the_plate_rules(mutate, tmp_path):
    said = _said(mutate(tmp_path, NO_CHORD_OD, _added(*_figures(chord_pitch=249))))
    assert "chord_od is missing" in [message for _, message in said]


def test_a_chord_pitch_without_the_chord_is_said_where_the_panels_are_estimated(mutate, tmp_path):
    said = _bays_said(mutate, tmp_path, *_figures(chord_pitch=249), edits=(NO_CHORD_OD,))
    assert "chord_od is missing" in said


@pytest.mark.parametrize("pitch", ["nan", 0, -50])
def test_a_chord_pitch_of_no_size_is_said_where_the_panels_are_estimated(mutate, tmp_path, pitch):
    said = _bays_said(mutate, tmp_path, *_figures(chord_pitch=pitch))
    assert "chord_pitch must be a finite number above zero" in said


def test_an_absurd_section_gets_messages_and_no_traceback(mutate, tmp_path):
    # So wide that the corners of a part round to one point.
    said = _said(mutate(tmp_path, *_section(width=1e20), _added(*_corner_lines())))
    assert ("test.boxb", NOT_IN_PARTS) in said


NAME_3M = 'name = "3 m straight"'


def _box_said(mutate, folder, line, name=NAME_C3, bars="corners", plate=True):
    """What is said of box.toml with a line after one product's name, and a plate with these bars."""
    changes = {} if bars == "corners" else {"end_plate_bars": bars, "end_plate_bar": 80.0, "bolt_centres_inner": None}
    edits = [(BOX, name, f"{name}\n{line}")]
    if plate:
        edits.append((BOX, BRACE_LINE, "\n".join([BRACE_LINE, *_corner_lines(**changes)])))
    return _said(mutate(folder, *edits))


def test_the_through_axis_is_one_of_three(mutate, tmp_path):
    for axis in ("x", "y", "z"):
        assert _box_said(mutate, tmp_path / axis, f'through = "{axis}"') == []
    for number, value in enumerate(("w", "X", "+x", "")):
        assert _box_said(mutate, tmp_path / str(number), f'through = "{value}"') == [
            ("test.box.c3", f"through {value!r} is not one of: x, y, z")]


def test_through_is_a_fact_of_a_block_alone(mutate, tmp_path):
    assert _box_said(mutate, tmp_path / "straight", 'through = "x"', name=NAME_3M) == [
        ("test.box.3000", "unknown key 'through' for a straight")]
    assert _box_said(mutate, tmp_path / "block", 'through = "x"') == []
    assert _box_said(mutate, tmp_path / "listed", 'not_published = ["through"]') == [
        ("test.box.c3", "not_published names an unknown fact: through")]


NEEDS_CORNERS = 'through needs end_plate_bars = "corners" or chamfered end plates'


def test_through_needs_corner_parts(mutate, tmp_path):
    for bars in ("sides", "top-bottom", "all", None):
        assert _box_said(mutate, tmp_path / str(bars), 'through = "x"', bars=bars) == [("test.box.c3", NEEDS_CORNERS)]
    assert _box_said(mutate, tmp_path / "bare", 'through = "x"', plate=False) == [("test.box.c3", NEEDS_CORNERS)]
    assert _box_said(mutate, tmp_path / "corners", 'through = "x"') == []
    assert _box_said(mutate, tmp_path / "all three", 'through = "w"', name=NAME_3M, plate=False) == [
        ("test.box.3000", message) for message in
        ("through 'w' is not one of: x, y, z", "unknown key 'through' for a straight", NEEDS_CORNERS)]


@pytest.mark.parametrize("name", ["bolt_centres", "bolt_hole", "bolt_centres_inner"])
def test_the_hole_rules_of_a_corner_part_skip_a_value_left_out_or_no_size(mutate, tmp_path, name):
    # Holes that would miss their parts and touch, so that either rule would speak if it were reached.
    sizes = {"bolt_centres": 210.0, "bolt_centres_inner": 208.0}
    assert set(_corner_said(mutate, tmp_path / "all", **sizes)) == {NOT_IN_PARTS, TOUCH}
    said = _corner_said(mutate, tmp_path / "none", **sizes | {name: 0.0})
    assert not {NOT_IN_PARTS, TOUCH} & set(said)


def test_holes_are_not_checked_without_the_plate(mutate, tmp_path):
    said = _corner_said(mutate, tmp_path, end_plate=None, bolt_centres=210.0, bolt_centres_inner=208.0)
    assert said and all(message.endswith("needs end_plate") for message in said)


def test_horizontal_chamfered_bars_fit_across_the_width_and_need_no_return(mutate, tmp_path):
    wide = (BOXB, 'width  = { mm = 300.0, published = "300 mm"', 'width  = { mm = 330.0, published = "330 mm"')
    bars = _chamfered(bars="top-bottom", end_plate_height=312, end_plate_chamfer=60, end_plate_return=None)
    assert _said(mutate(tmp_path / "wide", wide, _added(*bars))) == []
    assert any("end_plate_height" in message for _, message in _plate_said(mutate, tmp_path / "square", *bars))


def test_horizontal_plate_holes_clear_the_inner_edge_without_a_flange(mutate, tmp_path):
    flat = dict(bars="top-bottom", end_plate_return=None)
    assert _plate_said(mutate, tmp_path / "fits", *_chamfered(**flat, bolt_centres=111)) == []
    said = _plate_said(mutate, tmp_path / "touch", *_chamfered(**flat, bolt_centres=110))
    assert len(said) == 1 and "bolt holes" in said[0][1]


# The strips behind corner parts, and the open tubes between them. On boxb, whose chords have a wall of 3 mm.

NOT_CLEAR = "the bolt holes do not stand clear of the strips behind the corner parts"
DEEPER = "end_plate_return is deeper than the end frame's tube is thick"
MET = "a member inside the truss meets a strip behind the corner parts"


def test_a_plate_of_corner_parts_may_have_strips(mutate, tmp_path):
    assert _corner_said(mutate, tmp_path / "alone", end_plate_return=25.0, **NO_HOLES) == []
    assert _corner_said(mutate, tmp_path / "holes", end_plate_return=25.0, bolt_hole=14.0) == []
    assert _corner_said(mutate, tmp_path / "bare", end_plate_return=25.0, end_plate=None, **NO_HOLES) == [
        f"{name} needs end_plate" for name in ("end_plate_bars", "end_plate_bar", "end_plate_return")]
    assert _corner_said(mutate, tmp_path / "zero", end_plate_return=0.0, **NO_HOLES) == [
        "end_plate_return must be a finite number above zero"]


def test_the_bolt_holes_stand_clear_of_the_strips(mutate, tmp_path):
    # The inner holes are 7.7 mm inside the strip's side, and 8 mm in radius.
    assert _corner_said(mutate, tmp_path / "over", end_plate_return=25.0) == [NOT_CLEAR]
    assert _corner_said(mutate, tmp_path / "smaller", end_plate_return=25.0, bolt_hole=15.0) == []
    assert _corner_said(mutate, tmp_path / "flat") == []


def test_a_strip_ends_no_deeper_than_the_end_frame(mutate, tmp_path):
    # The end frame is of braces, 25 mm thick, then of cross tubes of 40 mm.
    assert _corner_said(mutate, tmp_path / "most", end_plate_return=25.0, **NO_HOLES) == []
    assert _corner_said(mutate, tmp_path / "over", end_plate_return=25.1, **NO_HOLES) == [DEEPER]
    assert _corner_said(mutate, tmp_path / "cross", end_plate_return=40.0, cross_od=40.0, **NO_HOLES) == []
    assert _corner_said(mutate, tmp_path / "over cross", end_plate_return=40.1, cross_od=40.0, **NO_HOLES) == [DEEPER]


def test_a_plate_and_its_strips_leave_room_in_every_product(mutate, tmp_path):
    lines = _corner_lines(end_plate_return=25.0, **NO_HOLES)
    edits = [(BOXB, "length = { mm = 2000.0, published = \"2 m\"", "length = { mm = 70.0, published = \"70 mm\""),
             _added(*lines)]
    assert ("test.boxb.2000", "end_plate and end_plate_return together must be less than half the length") in _said(
        mutate(tmp_path, *edits))
    block = (BOX, 'size = { x = { mm = 320.0, published = "320 mm"', 'size = { x = { mm = 120.0, published = "120 mm"')

    def said(folder, deep):
        lines = "\n".join([BRACE_LINE, *_corner_lines(end_plate=40.0, end_plate_return=deep, **NO_HOLES)])
        extent = (BOX, '"+x" = { mm = 160.0', '"+x" = { mm = 60.0')
        other = (BOX, '"-x" = { mm = 160.0', '"-x" = { mm = 60.0')
        return [m for p, m in _said(mutate(folder, block, extent, other, (BOX, BRACE_LINE, lines)))
                if p == "test.box.c3" and "half the block" in m]

    assert said(tmp_path / "under", 19.0) == []
    assert said(tmp_path / "half", 20.0) == ["end_plate and end_plate_return together must be less than half the block"]


def _short_block(mutate, folder, *faces, through=None, deep=None, plate=10.0):
    """What is said of test.box.c3 with corner parts and each of `faces`, as (face, mm), that much short.

    As recorded, every side of the block less its plate of 10 mm is just half of the 300 mm section.
    """
    lines = "\n".join([BRACE_LINE, *_corner_lines(end_plate=plate, end_plate_return=deep, **NO_HOLES)])
    edits = [(BOX, BRACE_LINE, lines)]
    if through is not None:
        edits.append((BOX, WAYS, f'{WAYS}\nthrough = "{through}"'))
    for face, short in faces:
        axis, size = face[1], {"x": 320.0, "y": 310.0}[face[1]]
        side = 150.0 if face == "-y" else 160.0
        edits += [(BOX, f'{axis} = {{ mm = {size}, published = "{size:g} mm"',
                   f'{axis} = {{ mm = {size - short:g}, published = "{size - short:g} mm"'),
                  (BOX, f'"{face}" = {{ mm = {side}', f'"{face}" = {{ mm = {side - short:g}')]
    return [m for p, m in _said(mutate(folder, *edits)) if p == "test.box.c3"]


WAYS = 'ways = ["+x", "-x", "+y"]'


def _short(face, side, least):
    return (f"side {face} of the block, less its plate, is {side} mm from the middle: with corner parts it is no "
            f"nearer than {least} mm, as the trusses that join across it reach 150 mm")


# Half a chord's diameter of 50 mm, less the cut corner of a part: 25 x (the square root of 2, less 1) is 10.355.
@pytest.mark.parametrize("through", [None, "z"])
def test_a_block_with_corner_parts_is_hardly_smaller_than_the_section(mutate, tmp_path, through):
    def said(folder, *faces, deep=None):
        return _short_block(mutate, tmp_path / folder, *faces, through=through, deep=deep)

    assert said("level") == said("strips", deep=25.0) == []
    assert said("open", ("-y", 10.3)) == said("way", ("+x", 10.3), deep=25.0) == []
    assert said("open over", ("-y", 11.0)) == [_short("-y", "139", "139.645")]
    assert said("way over", ("+x", 11.0), deep=25.0) == [_short("+x", "139", "139.645")]


def test_across_the_through_tubes_of_a_way_a_block_is_short_by_a_rounding_step_at_most(mutate, tmp_path):
    # The way +x lies along x, so the parts of its plate stand round the tubes that run through.
    def said(folder, *faces):
        return _short_block(mutate, tmp_path / folder, *faces, through="x")

    assert said("step", ("-y", 0.1)) == said("way step", ("+y", 0.1)) == []
    assert said("open", ("-y", 0.2)) == [_short("-y", "149.8", "149.9")]
    assert said("way", ("+y", 0.2)) == [_short("+y", "149.8", "149.9")]
    # Along the through tubes, not across them.
    assert said("on the axis", ("+x", 5.0)) == []


def test_a_plated_side_exactly_a_rounding_step_short_is_allowed(mutate, tmp_path):
    # A side of 160.2 mm less a plate of 10.3 mm is 149.9 mm, which the arithmetic puts a hair under.
    assert _short_block(mutate, tmp_path, ("+y", -0.2), through="x", plate=10.3) == []


def test_on_the_through_axis_a_block_may_be_as_short_as_without_through_tubes(mutate, tmp_path):
    # The way +y lies along y.
    assert _short_block(mutate, tmp_path / "axis", ("-y", 5.0), through="y") == []
    assert _short_block(mutate, tmp_path / "across", ("+x", 5.0), through="y") == [_short("+x", "145", "149.9")]


def test_a_block_with_corner_parts_and_no_chord_od_is_only_told_so(mutate, tmp_path):
    # Given by centres, the section needs chord_od to be measured.
    lines = "\n".join([BRACE_LINE, *_corner_lines(**NO_HOLES)])
    catalog = mutate(tmp_path, (BOX, BRACE_LINE, lines), (BOX, 'reference = "outside"', 'reference = "centres"'),
                     (BOX, 'chord_od   = { mm = 50.0, published = "50 mm", source = "ds", page = "1" }\n', ""))
    assert {message for _, message in _said(catalog)} == {"chord_od is missing"}


def test_a_block_may_be_smaller_than_the_section_where_no_truss_joins_across(mutate, tmp_path):
    # Both ways are along y, so nothing joins across y: the faces there stand where the block puts them.
    lines = "\n".join([BRACE_LINE, *_corner_lines(**NO_HOLES)])
    edits = [(BOX, BRACE_LINE, lines), (BOX, WAYS, 'ways = ["+y", "-y"]'),
             (BOX, 'y = { mm = 310.0, published = "310 mm"', 'y = { mm = 120.0, published = "120 mm"'),
             (BOX, '"+y" = { mm = 160.0', '"+y" = { mm = 60.0'), (BOX, '"-y" = { mm = 150.0', '"-y" = { mm = 60.0')]
    assert [m for p, m in _said(mutate(tmp_path, *edits)) if p == "test.box.c3"] == []


def test_the_strips_of_neighbouring_faces_of_a_block_stay_apart(mutate, tmp_path):
    def said(folder, deep):
        lines = "\n".join([BRACE_LINE, *_corner_lines(end_plate_return=deep, **NO_HOLES)])
        return [m for p, m in _said(mutate(folder, (BOX, BRACE_LINE, lines))) if p == "test.box.c3"]

    # 0.84 times a chord of 50 mm is 42.
    assert said(tmp_path / "most", 42.0) == []
    assert said(tmp_path / "over", 42.1) == [
        "end_plate_return is more than 0.84 x chord_od: the strips behind two neighbouring faces of a block would "
        "run through each other"]


@pytest.mark.parametrize(("place", "refused"), [(30.0, True), (50.0, False), (1970.0, True)])
def test_no_member_inside_the_truss_meets_a_strip(mutate, tmp_path, place, refused):
    # A brace from corner to corner of the section runs through two strips, and has a radius of 12.5 mm.
    lines = _corner_lines(end_plate_return=25.0, **NO_HOLES)
    edits = [_added(*lines), (BOXB, NAME_2M, f"{NAME_2M}\nsection_braces = [{place}]")]
    assert _said(mutate(tmp_path, *edits)) == ([("test.boxb.2000", MET)] if refused else [])


@pytest.mark.parametrize(("place", "refused"), [(45.0, True), (48.0, False)])
def test_the_thickness_of_a_member_counts_when_it_is_held_clear(mutate, tmp_path, place, refused):
    # The strips end 35 mm deep. A brace across the section has its centre line at `place` and a radius of 12.5 mm.
    lines = _corner_lines(end_plate_return=25.0, **NO_HOLES)
    edits = [_added(*lines), (BOXB, NAME_2M, f"{NAME_2M}\nsection_braces = [{place}]")]
    assert _said(mutate(tmp_path, *edits)) == ([("test.boxb.2000", MET)] if refused else [])


def test_the_strips_are_judged_only_where_nothing_else_is_wrong(mutate, tmp_path):
    lines = _corner_lines(end_plate_return=25.0, **NO_HOLES)
    edits = [_added(*lines), (BOXB, NAME_2M, f"{NAME_2M}\nsection_braces = [30.0]\nbrace_panels = 0"),
             (BOXB, 'not_published = ["brace_panels"]', "")]
    assert _said(mutate(tmp_path, *edits)) == [("test.boxb.2000", "brace_panels is below 1")]


def test_the_members_of_the_faces_are_held_clear_of_the_strips_too(mutate, tmp_path):
    # Diagonals that end at the frames run near the strips only where a part reaches close to the chord.
    lines = _corner_lines(end_plate_return=25.0, end_plate_bar=61.0, **NO_HOLES)
    edits = [_added(*lines), (BOXB, NAME_2M, f"{NAME_2M}\nbrace_panels = 40"),
             (BOXB, 'not_published = ["brace_panels"]', "")]
    assert ("test.boxb.2000", MET) in _said(mutate(tmp_path, *edits))


def test_open_chords_between_corner_parts_need_a_wall_and_thin_members(mutate, tmp_path):
    wall = (BOXB, "chord_wall = { mm = 3.0", "chord_wall = { mm = 25.0")
    brace = (BOXB, 'brace_od   = { mm = 25.0, published = "25 mm"', 'brace_od   = { mm = 51.0, published = "51 mm"')
    lines = "\n".join(_corner_lines(**NO_HOLES))
    assert _said(mutate(tmp_path / "wall", wall, _added(lines))) == [
        ("test.boxb", "chord_wall must be less than half of chord_od")]
    thick = (BOXB, brace[1], brace[2] + ', source = "ds", page = "1" }\n' + lines + "\n#")
    assert _said(mutate(tmp_path / "brace", thick)) == [
        ("test.boxb", "brace_od is larger than chord_od: a brace cannot be cut to fit the chord")]
    # As thick as a chord is not too thick.
    as_thick = (BOXB, brace[1], thick[2].replace("51", "50"))
    assert _said(mutate(tmp_path / "as thick", as_thick)) == []
    closed = (BOXB, "chord_wall =", "#chord_wall =")
    assert _said(mutate(tmp_path / "closed", closed, thick)) == []
    assert _said(mutate(tmp_path / "bars", wall, _added(PLATE))) == []


def _strip_said(mutate, folder, side, low, high, ways='["+x", "-x", "+y"]', edits=(), **plate):
    """What is said of a brace in the block of box.toml with corner parts that have a strip behind them."""
    lines = _corner_lines(**NO_HOLES | plate)
    edits = [(BOX, 'ways = ["+x", "-x", "+y"]', f"ways = {ways}"),
             (BOX, NAME_C3, f'{NAME_C3}\nthrough = "x"\n{BRACE.format(side, low, high)}'),
             (BOX, BRACE_LINE, "\n".join([BRACE_LINE, *lines])), *edits]
    return [message for ident, message in _said(mutate(folder, *edits)) if ident == "test.box.c3"]


@pytest.mark.parametrize(("low", "high"), [(60.0, -60.0), (-60.0, 60.0), (104.0, -104.0)])
def test_a_brace_may_end_on_the_strips_of_its_own_side(mutate, tmp_path, low, high):
    assert _strip_said(mutate, tmp_path, "+y", low, high, end_plate_return=25) == []


def test_a_brace_may_stand_opposite_a_way_with_strips(mutate, tmp_path):
    assert _strip_said(mutate, tmp_path, "-y", 60.0, -60.0, end_plate_return=25) == []


def test_a_brace_may_end_on_the_strips_of_a_minus_side(mutate, tmp_path):
    edits = [_size("y", 310, 320.0), (BOX, '"-y" = { mm = 150.0', '"-y" = { mm = 160.0')]
    ways = '["+x", "-x", "-y"]'
    assert _strip_said(mutate, tmp_path, "-y", 60.0, -60.0, ways, edits, end_plate_return=25) == []


def test_a_brace_stays_clear_of_the_strips_of_other_faces(mutate, tmp_path):
    edits = [(BOX, 'brace_od   = { mm = 25.0, published = "25 mm"', 'brace_od = { mm = 50.0, published = "50 mm"'),
             _size("y", 310, 300.0), (BOX, '"+y" = { mm = 160.0', '"+y" = { mm = 150.0'), _size("z", 300, 320.0),
             (BOX, 'extent = { ', 'extent = { "+z" = { mm = 160.0, estimated = true, basis = "a" }, "-z" = '
                                  '{ mm = 160.0, estimated = true, basis = "a" }, ')]
    ways = '["+x", "-x", "+z", "-z"]'
    assert _strip_said(mutate, tmp_path / "clear", "-y", -80, 40, ways, edits, end_plate_return=25) == []
    assert _strip_said(mutate, tmp_path / "met", "-y", -80, 40, ways, edits, end_plate_return=42) == [
        "side_braces -y: the brace would run into a strip behind the corner parts of +z"]


def test_a_brace_stays_clear_of_a_deep_leg_at_an_end_where_the_bars_reach_its_side(mutate, tmp_path):
    # A tall section, on whose ends the narrow bars stand out at the sides. Frames 50 mm deep leave a brace 140 mm
    # either way, and legs of 60 mm leave it 130.
    changes = dict(end_plate_bar=29, end_plate_height=304, end_plate_chamfer=20, bolt_centres=238, bolt_hole=8,
                   end_plate_return=60)
    line = BRACE.format
    for name, foot, said in (("clear", 133.0, []), ("met", 135.0, ["the brace would run into the leg behind the bars "
                                                                   "of -x", "the brace would run into the leg behind "
                                                                            "the bars of +x"])):
        edits = [(BOX, NAME_C3, f'{NAME_C3}\n{line("-y", foot, -foot)}')]
        figure = 'height = {{ mm = {0}.0, published = "{0} mm"'
        edits += [(BOX, figure.format(300), figure.format(400)), _size("z", 300, 400.0), _size("x", 320, 400),
                  (BOX, '"+x" = { mm = 160.0', '"+x" = { mm = 200.0'), _extent("-x", 160, 200.0)]
        series = 'diagonal_faces = "all"'
        edits.insert(0, (BOX, series, "\n".join([series, *_chamfered(**changes)])))
        edits.append((BOX, NAME_C3, f'{NAME_C3}\nthrough = "x"'))
        messages = [m for ident, m in _said(mutate(tmp_path / name, *edits)) if ident == "test.box.c3"]
        assert messages == [f"side_braces -y: {text}" for text in said]


@pytest.mark.parametrize(("old", "new", "message"), [
    ("extent = {", "extent = 5 #", "extent has the wrong type"),
    ("size = {", "size = 5 #", "size has the wrong type"),
    ('ways = ["+x", "-x", "+y"]', "ways = 5", "ways has the wrong type"),
])
@pytest.mark.parametrize("plates", ["corners", "cut"])
def test_a_braced_block_with_a_field_of_the_wrong_type_is_told_so(mutate, tmp_path, old, new, message, plates):
    line = 'through = "x"\n' + BRACE.format("-y", 50, -50)
    if plates == "cut":
        said = _cut_block(mutate, tmp_path, BRACE.format("-y", 50, -50), edits=[(BOX, old, new)])
    else:
        catalog = mutate(tmp_path, (BOX, old, new), (BOX, NAME_C3, f"{NAME_C3}\n{line}"),
                         (BOX, BRACE_LINE, "\n".join([BRACE_LINE, *_corner_lines()])))
        said = _said(catalog)
    assert ("test.box.c3", message) in said


# The block of `_cut_block` with ways +y and -y alone, and so no way at either end of its tubes.
SIDES_ONLY = [(BOX, 'ways = ["+x", "-x", "+y"]', 'ways = ["+y", "-y"]'), _size("y", 310, 320.0),
              _extent("-y", 150, 160.0)]


@pytest.mark.parametrize(("z", "inner"), [(300.0, None), (299.5, "99.75")])
def test_the_holes_on_a_side_clear_the_tubes_where_a_short_side_draws_them(mutate, tmp_path, z, inner):
    # The holes reach 99.95 mm from the middle, and the tubes of the section leave 100 mm.
    figures = dict(end_plate_bar=110, end_plate_inset=20, bolt_centres=183.9)
    said = _of_c3(_cut_block(mutate, tmp_path, edits=[*SIDES_ONLY, _size("z", 300, z)], **figures))
    assert said == ([] if inner is None else [HOLES.format(face, "99.95", inner) for face in ("+y", "-y")])


@pytest.mark.parametrize("figures", [
    dict(block_end_chamfer=45),  # does not clear the chord ends
    dict(block_frame_width=15),  # no bar would reach the frame
], ids=["cut", "frame"])
def test_a_block_without_a_way_at_an_end_has_no_end_bars_to_judge(mutate, tmp_path, figures):
    series = 'diagonal_faces = "all"'
    lines = [series, *_chamfered(), *_figures(**figures)]
    edits = [(BOX, series, "\n".join(lines)), (BOX, NAME_C3, f'{NAME_C3}\nthrough = "x"')]
    assert _said(mutate(tmp_path / "none", *edits, *SIDES_ONLY)) == []
    # One end with a way is enough for them.
    one = [(BOX, 'ways = ["+x", "-x", "+y"]', 'ways = ["+x", "+y"]')]
    assert len(_of_c3(_said(mutate(tmp_path / "one", *edits, *one)))) == 1


def test_a_leg_of_an_end_that_stays_clear_of_the_side_is_not_met_by_a_brace(mutate, tmp_path):
    # A leg 20 mm deeper than the frame, on bars that do not reach the tubes of the side: the brace passes beside it.
    assert _braced(mutate, tmp_path, low=104.0, high=-104.0, end_plate_return=70) == []


SHORT_Y = [ENDS_ONLY[0], _size("y", 310, 299.6), _extent("+y", 160, 149.8), _extent("-y", 150, 149.8)]
SHORT_Z = [*ENDS_ONLY, _size("z", 300, 299.6)]


@pytest.mark.parametrize("short", [SHORT_Y, SHORT_Z], ids=["across", "up"])
def test_the_cut_past_the_holes_of_an_end_is_judged_on_the_bars_of_a_short_side(mutate, tmp_path, short):
    # The cut passes 0.1 mm outside the holes. Either short side moves it 0.2 mm closer.
    figures = dict(end_plate_bar=90, bolt_hole=14, end_plate_chamfer=84)
    assert _cut_block(mutate, tmp_path / "full", edits=ENDS_ONLY, **figures) == []
    assert _of_c3(_cut_block(mutate, tmp_path / "short", edits=short, **figures)) == [
        "the bolt holes must clear the plate edges, returns and end frame" + LESS]


def test_the_holes_of_an_end_clear_the_frame_above_them_on_the_bars_a_short_side_lowers(mutate, tmp_path):
    # Bars 200 mm high, whose holes reach 99.95 mm up.
    figures = dict(end_plate_height=200, end_plate_chamfer=30, bolt_centres=183.9)
    assert _cut_block(mutate, tmp_path / "full", edits=ENDS_ONLY, **figures) == []
    assert _of_c3(_cut_block(mutate, tmp_path / "short", edits=SHORT_Z, **figures)) == [
        "the bolt holes must clear the plate edges, returns and end frame" + LESS]


def test_the_bars_of_an_end_leave_a_gap_where_a_short_side_moves_them_in(mutate, tmp_path):
    # 0.1 mm from the middle to each bar; the side 0.2 mm short moves them in by that.
    assert _cut_block(mutate, tmp_path / "full", edits=ENDS_ONLY, end_plate_bar=131.9) == []
    assert _of_c3(_cut_block(mutate, tmp_path / "short", edits=SHORT_Y, end_plate_bar=131.9)) == [
        "end_plate_inset and end_plate_bar must leave a gap between the bars" + LESS]


def test_a_side_longer_than_the_section_does_not_move_the_bars_of_an_end(mutate, tmp_path):
    # The holes start 0.1 mm outside the legs, which bars moved out would take with them.
    longer = [(BOX, 'ways = ["+x", "-x", "+y"]', 'ways = ["+x", "-x"]'), _size("y", 310, 300.4),
              _extent("+y", 160, 150.2), _extent("-y", 150, 150.2)]
    assert _cut_block(mutate, tmp_path, edits=longer, bolt_centres=130.2) == []


@pytest.mark.parametrize(("z", "short"), [(360.0, False), (359.6, True)])
def test_how_short_the_top_of_a_block_is_goes_by_the_height_of_the_section(mutate, tmp_path, z, short):
    figures = dict(end_plate_bar=115, end_plate_height=140, end_plate_chamfer=69.9, bolt_centres=100)
    taller = (BOX, 'height = { mm = 300.0, published = "300 mm"', 'height = { mm = 360.0, published = "360 mm"')
    said = _cut_block(mutate, tmp_path, edits=[*ENDS_ONLY, taller, _size("z", 300, z)], **figures)
    assert _of_c3(said) == (["end_plate_chamfer must be less than the bar width and half the plate height" + LESS]
                            if short else [])


@pytest.mark.parametrize("radius", [13, 5])
def test_receiver_inner_profile_can_step_down_behind_the_pin(mutate, tmp_path, radius):
    inner = f"receiver_inner_profile = [[0, 18], [18.7, 14], [29.3, 14], [29.3, {radius}], [106, {radius}]]"
    cat = mutate(tmp_path, FRAMES, _added(*_receivers(pin_offset=24), OUTER_PROFILE, inner))
    assert validate(cat) == []


@pytest.mark.parametrize("tail", [
    "[29.29, 14], [29.29, 13], [106, 13]",  # inside the pin clearance
    "[45, 13], [45, 12], [106, 12]",  # sloping wall at the pin
    "[45, 14], [45, 0], [106, 0]",  # closed tail
    "[45, 14], [45, -1], [106, -1]",  # negative radius
    "[45, 14], [45, 14], [106, 14]",  # duplicate point
    "[45, 14], [45, 15], [106, 15]",  # step outwards
    "[45, 14], [45, 13], [106, 12]",  # sloping tail
    "[45, 14], [45, 13], [65, 13], [65, 12], [106, 12]",  # two steps
])
def test_receiver_inner_profile_needs_one_step_and_a_flat_tail(mutate, tmp_path, tail):
    inner = f"receiver_inner_profile = [[0, 18], [18.7, 14], {tail}]"
    cat = mutate(tmp_path, FRAMES, _added(*_receivers(pin_offset=24), OUTER_PROFILE, inner))
    assert any(message.startswith("receiver_inner_profile ") for _, message in _said(cat))


def test_receiver_outer_profile_cannot_repeat_a_distance_after_the_pin(mutate, tmp_path):
    outer = "receiver_outer_profile = [[0, 23], [50, 23], [50, 21], [80, 21]]"
    cat = mutate(tmp_path, FRAMES, _added(*_receivers(pin_offset=24), outer, INNER_PROFILE))
    assert any(message.startswith("receiver_outer_profile ") for _, message in _said(cat))


def _centre_frame(**changes):
    sizes = dict(centre_frame_setback=11, cross_od=50, cross_wall=3, section_brace_rise=228, brace_wall=3)
    return _added(*_receivers(**(sizes | changes)))


def _centre_line(place=1000):
    return (BOXB, NAME_2M, f'{UNBRACED}\nsection_braces = [{place}]\nfirst_section_brace = "up"')


def test_centre_frame_is_a_single_section_at_half_length(mutate, tmp_path):
    base = (BOXB, PANELS, "")
    assert validate(mutate(tmp_path / "ok", base, _centre_frame(), _centre_line())) == []
    offset = mutate(tmp_path / "offset", base, _centre_frame(), _centre_line(990))
    assert any("at half the length" in msg for _, msg in _said(offset))
    short = (BOXB, 'mm = 2000.0, published = "2 m"', 'mm = 200, published = "200 mm"')
    tight = mutate(tmp_path / "short", base, _centre_frame(), _centre_line(100), short)
    assert any("fit between the receivers" in msg for _, msg in _said(tight))


@pytest.mark.parametrize("change, wording", [
    (dict(frame_inset=125), "cannot use frame_inset"),
    (dict(cross_od=25), "equal to chord_od"),
    (dict(cross_wall=25), "less than the corresponding radius"),
    (dict(centre_frame_setback=25), "twice centre_frame_setback"),
    (dict(section_brace_rise=252), "must reach the posts"),
])
def test_centre_frame_sizes(mutate, tmp_path, change, wording):
    catalog = mutate(tmp_path, (BOXB, PANELS, ""), _centre_frame(**change), _centre_line())
    assert any(wording in msg for _, msg in _said(catalog))


@pytest.mark.parametrize("cross", [48, 50])
def test_alternating_shoulder_needs_equal_diameters(mutate, tmp_path, cross):
    lines = _chamfered(end_frame_cut=11, end_frame_wall=2, cross_od=cross)
    flat = (BOXB, NAME_2M, f'{NAME_2M}\nframe_cutback = {{ mm = 15, estimated = true, basis = "plan" }}')
    said = _said(mutate(tmp_path, SIDES, _added(*lines, ALTERNATING), flat))
    if cross == 50:
        assert said == []
    else:
        assert any("frame_cutback" in msg for _, msg in said)


def _corner_record(mutate, folder, *, series=None, product=None, edits=(), **sizes):
    # 250 mm between axes, first and last frame centres at 35 and 1965 mm.
    dimensions = dict(end_plate=10, end_plate_bar=55, end_plate_return=25,
                      bolt_centres=170, bolt_hole=16, cross_od=50, cross_wall=3, brace_wall=2)
    fields = dict(end_plate_bars='"clipped-corners"', cross_tubes='"alternating-frames"') | (series or {})
    quantities = dict(corner_plate_offset=28, corner_plate_radius=4, frame_cutback=15) | sizes
    layout = dict(brace_panels=4, first_diagonal='"up"', first_section_brace='"down"',
                  diagonal_spans="[[95,495],[540,940],[1060,1460],[1505,1905]]",
                  section_braces="[1320]", notes='"Measured in plan. Align the upper ties at a joint."') | (product or {})

    def lines(options):
        for name, value in options.items():
            if value is None:
                continue
            if name in dimensions or name in quantities or name == "brace_pitch":
                yield from _figures(**{name: value})
            else:
                yield f"{name} = {value}"

    return mutate(folder, SIDES, (BOXB, PANELS, ""), _added(*lines(dimensions | fields)),
                  (BOXB, NAME_2M, "\n".join([NAME_2M, *lines(layout | quantities)])), *edits)


def _paired_corner_record(mutate, folder, *, series=None, product=None, **sizes):
    return _corner_record(
        mutate, folder, series={"cross_tubes": None, "bolt_centres": 210} | (series or {}),
        product={"cross_positions": "[990]"} | (product or {}),
        edits=((BOXB, 'cross_section_reference = "outside"', 'cross_section_reference = "centres"'),),
        **sizes)


def test_paired_corner_ties_use_the_chord_centres(mutate, tmp_path):
    # A 300 mm pitch allows a wider plate than a 300 mm outside size.
    cat = _paired_corner_record(mutate, tmp_path, series=dict(end_plate_bar=72))
    assert validate(cat) == []


@pytest.mark.parametrize("changes, message", [
    (dict(product=dict(cross_positions=None)), "cross_positions"),
    (dict(product=dict(cross_positions="[80]")), "end frames"),
    (dict(product=dict(cross_positions="[965, 1010]")), "adjacent ties"),
    (dict(product=dict(cross_positions="[125]"), frame_cutback=10), "side saddles"),
    (dict(product=dict(first_diagonal=None)), "first_diagonal"),
    (dict(product=dict(diagonal_spans=None)), "diagonal_spans"),
    (dict(product=dict(section_braces=None)), "section_braces"),
    (dict(product=dict(first_section_brace=None)), "first_section_brace"),
    (dict(product=dict(section_braces="[970]")), "frames and ties"),
    (dict(product=dict(section_braces="[55]")), "frames and ties"),
    (dict(product=dict(section_braces="[1320, 1300]")), "section_braces"),
    (dict(product=dict(section_braces="[540]")), "side diagonals"),
    (dict(product=dict(diagonal_spans="[[36,495],[540,940],[1060,1460],[1505,1905]]")), "end posts"),
    (dict(product=dict(diagonal_spans="[[95,590],[510,940],[1060,1460],[1505,1905]]")), "adjacent saddles"),
    (dict(frame_cutback=None), "frame_cutback"),
    (dict(series=dict(cross_od=48)), "cross_od"),
    (dict(series=dict(end_plate_bar=80)), "midline"),
])
def test_paired_corner_ties_reject_conflicts(mutate, tmp_path, changes, message):
    cat = _paired_corner_record(mutate, tmp_path, **changes)
    assert any(message in msg for _, msg in _said(cat))


@pytest.mark.parametrize("faces, accepted", [
    ('["top", "bottom"]', True),
    ('["top", "top"]', False),
    ('["both", "bottom"]', False),
    ('["bottom", "both"]', False),
])
def test_staggered_ties_check_spacing_on_each_face(mutate, tmp_path, faces, accepted):
    cat = _paired_corner_record(mutate, tmp_path, product=dict(cross_positions="[965, 1010]", cross_faces=faces))
    errors = _said(cat)
    if accepted:
        assert not errors
    else:
        assert any("adjacent ties" in msg for _, msg in errors)


@pytest.mark.parametrize("place, start, blocked", [
    (125, "up", "bottom"), (465, "up", "top"), (570, "up", "top"), (910, "up", "bottom"),
    (125, "down", "top"), (910, "down", "top"),
])
def test_only_the_tie_on_the_same_chord_can_hit_a_side_saddle(mutate, tmp_path, place, start, blocked):
    # The first two spans are [95, 495] and [540, 940]. Probe one
    # saddle at a time and keep every other station clear.
    for face in ("top", "bottom", "both"):
        product = dict(cross_positions=f"[{place}]", cross_faces=f'["{face}"]', first_diagonal=f'"{start}"')
        cat = _paired_corner_record(mutate, tmp_path / face, product=product, frame_cutback=10)
        errors = _said(cat)
        if face in (blocked, "both"):
            assert any("side saddles" in msg for _, msg in errors)
        else:
            assert not errors


@pytest.mark.parametrize("faces, message", [
    ('["left"]', "only"), ('["bottom", "top"]', "one face"), ('[]', "wrong type"), ('"top"', "wrong type"),
])
def test_cross_faces_need_one_valid_face_per_position(mutate, tmp_path, faces, message):
    cat = _paired_corner_record(mutate, tmp_path, product=dict(cross_faces=faces))
    assert any("cross_faces" in msg and message in msg for _, msg in _said(cat))


def test_cross_faces_need_round_end_frames_with_corner_plates(mutate, tmp_path):
    cat = mutate(tmp_path, SIDES, (BOXB, NAME_2M, f'{NAME_2M}\ncross_faces = ["top"]'))
    assert any("cross_faces" in msg and "corner plates" in msg for _, msg in _said(cat))


@pytest.mark.parametrize("radius", [None, 4])
def test_alternating_frames_with_corner_plates(mutate, tmp_path, radius):
    catalog = _corner_record(mutate, tmp_path, corner_plate_radius=radius)
    assert validate(catalog) == []
    product = next(p for p in catalog.products if p.id == "test.boxb.2000")
    assert product.corner_plate_offset.value == 28 and product.corner_plate_offset.estimated
    if radius is not None:
        assert product.corner_plate_radius.value == radius and product.corner_plate_radius.estimated
    else:
        assert product.corner_plate_radius is None


@pytest.mark.parametrize("changes, message", [
    (dict(series=dict(end_plate_bars='"sides"')), "alternating-frames"),
    (dict(edits=((BOXB, 'diagonal_faces = "sides"', 'diagonal_faces = "all"'),)), "diagonal_faces"),
    (dict(edits=((BOXB, 'height = { mm = 300.0, published = "300 mm"',
                  'height = { mm = 301.0, published = "301 mm"'),)), "square"),
    (dict(series=dict(cross_tubes='"alternating"')), "alternating-frames"),
    (dict(series=dict(cross_od=48)), "cross_od"),
    (dict(series=dict(cross_wall=25)), "cross_wall"),
    (dict(series=dict(brace_pitch=300)), "brace_pitch"),
    (dict(series=dict(brace_wall=13)), "brace_wall"),
    (dict(series=dict(brace_wall=None)), "brace_wall"),
    (dict(series=dict(end_plate_return=20)), "end_plate_return"),
    (dict(series=dict(end_plate=None)), "end_plate"),
    (dict(series=dict(end_plate_bar=61)), "midline"),
    (dict(series=dict(bolt_centres=190)), "bolt holes"),
    (dict(series=dict(bolt_centres=156)), "bolt holes"),
    (dict(series=dict(bolt_hole=None)), "bolt_hole"),
    (dict(corner_plate_offset=None), "corner_plate_offset"),
    (dict(corner_plate_offset=25), "corner_plate_offset"),
    (dict(corner_plate_offset="nan"), "corner_plate_offset"),
    (dict(corner_plate_radius=10), "corner_plate_radius"),
    (dict(frame_cutback=None), "frame_cutback"),
    (dict(frame_cutback=25), "frame_cutback"),
    (dict(product=dict(brace_panels=3)), "even"),
    (dict(product=dict(diagonal_spans=None)), "diagonal_spans"),
    (dict(product=dict(first_diagonal=None)), "first_diagonal"),
    (dict(product=dict(section_braces=None)), "section_braces"),
    (dict(product=dict(first_section_brace=None)), "first_section_brace"),
    (dict(product=dict(notes='""')), "joining orientation"),
    (dict(product=dict(section_braces="[985]")), "section_braces"),
    (dict(product=dict(section_braces="[1055]")), "side diagonals"),
    (dict(product=dict(section_braces="[510]")), "section_braces"),
    (dict(product=dict(section_braces="[1320, 1300]")), "section_braces"),
    (dict(product=dict(cross_positions="[320]")), "cross_positions"),
    (dict(product=dict(diagonal_spans="[[95,530],[540,940],[1060,1460],[1505,1905]]")), "interval"),
    (dict(product=dict(diagonal_spans="[[36,192],[540,940],[1060,1460],[1505,1905]]")), "posts"),
])
def test_corner_plate_fit_and_alternating_frame_layout(mutate, tmp_path, changes, message):
    cat = _corner_record(mutate, tmp_path, **changes)
    assert any(message in msg for _, msg in _said(cat))


@pytest.mark.parametrize("name", ["corner_plate_offset", "corner_plate_radius", "corner_plate_gap"])
def test_corner_plate_estimates_need_corner_plates(mutate, tmp_path, name):
    cat = mutate(tmp_path, (BOXB, NAME_2M, f"{NAME_2M}\n{_figures(**{name: 3})[0]}"))
    assert any(name in msg and "clipped-corners" in msg for _, msg in _said(cat))


@pytest.mark.parametrize("name, value", [("corner_plate_offset", 28), ("corner_plate_radius", 4)])
def test_corner_plate_dimensions_must_be_estimated(mutate, tmp_path, name, value):
    actual = f'{name} = {{ mm = {value}, published = "{value} mm", source = "ds", page = "1" }}'
    edit = (BOXB, _figures(**{name: value})[0], actual)
    cat = _corner_record(mutate, tmp_path, edits=(edit,))
    assert any(f"{name} must be estimated" in msg for _, msg in _said(cat))


@pytest.mark.parametrize("changes, problem", [
    ({}, None),
    ({"end_plate_inset": None}, "end_plate_inset"),
    ({"end_plate_inset": 25}, "resting"),
    ({"end_plate_inset": 10}, "midline"),
    ({"end_plate_bar": 55}, "midline"),
    ({"end_plate_return": 51}, "end_frame_depth"),
    ({"end_plate_return": None}, "end_plate_return"),
    ({"end_frame_width": None}, "end_frame_width"),
    ({"end_frame_cut": None}, "end_frame_cut"),
    ({"end_frame_wall": 13}, "end_frame_wall"),
    ({"end_plate_chamfer": 14}, "end_plate_chamfer"),
    ({"alignment": "centres"}, "end_frame_alignment"),
])
def test_corner_plates_on_rectangular_frames(mutate, tmp_path, changes, problem):
    # The plate extends 10 mm beyond each chord axis, leaving 4.69 mm to the midline.
    sizes = dict(end_plate_height=None, end_plate_chamfer=None, end_plate_bar=50, end_plate_inset=15,
                 end_frame_wall=3, end_frame_cut=12, cross_od=50, cross_wall=3, brace_wall=2) | changes
    lines = _chamfered(bars="clipped-corners", **sizes)
    plate = _figures(corner_plate_offset=28, corner_plate_radius=4, frame_cutback=15)
    catalog = mutate(tmp_path, SIDES, _added(*lines, ALTERNATING),
                     (BOXB, NAME_2M, "\n".join([NAME_2M, *plate])))
    if problem is None:
        assert _said(catalog) == []
    else:
        assert any(problem in msg for _, msg in _said(catalog))


@pytest.mark.parametrize("changes, problem", [
    ({}, None),
    ({"corner_plate_gap": 0}, "above zero"),
    ({"corner_plate_gap": 12}, "frame axis"),
    ({"corner_plate_radius": 2}, "corner_plate_radius"),
    ({"corner_plate_offset": 26}, "frame axis"),
])
def test_corner_plate_flats_end_at_the_inner_frame_face(mutate, tmp_path, changes, problem):
    # The far edge intercepts each axis 120 mm from the chord on a 250 mm pitch.
    lines = _chamfered(bars="clipped-corners", end_plate_height=None, end_plate_chamfer=None,
                       end_plate_bar=56.85281374, end_plate_inset=15, end_frame_wall=3,
                       end_frame_cut=12, cross_od=50, cross_wall=3, brace_wall=2)
    plate = _figures(**(dict(corner_plate_offset=28, corner_plate_gap=10, frame_cutback=15) | changes))
    cat = mutate(tmp_path, SIDES, _added(*lines, ALTERNATING),
                 (BOXB, NAME_2M, "\n".join([NAME_2M, *plate])))
    if problem is None:
        assert _said(cat) == []
        p = next(p for p in cat.products if p.id == "test.boxb.2000")
        assert p.corner_plate_gap.estimated and p.corner_plate_gap.value == 10
    else:
        assert any(problem in msg for _, msg in _said(cat))


def test_clipped_corner_plates_need_rectangular_tubes(mutate, tmp_path):
    cat = _corner_record(mutate, tmp_path, corner_plate_radius=None, corner_plate_gap=8)
    assert any("rectangular" in msg for _, msg in _said(cat))


@pytest.mark.parametrize("bars,across,up,fits", [
    ("sides", 200, 124, True),
    ("sides", 200, 200, False),
    ("sides", 176, 16, False),
    ("top-bottom", 124, 200, True),
    ("top-bottom", 200, 200, False),
    ("top-bottom", 16, 176, False),
])
def test_unequal_bolt_pitches_clear_the_bar_and_cut(mutate, tmp_path, bars, across, up, fits):
    lines = _chamfered(bars=bars, bolt_centres=across, bolt_centres_vertical=up)
    problems = _plate_said(mutate, tmp_path, *lines)
    if fits:
        assert problems == []
    else:
        assert any("bolt holes" in msg for _, msg in problems)


@pytest.mark.parametrize("across, vertical, fits", [
    (150, 233.9, True), (150, 234, False),  # top frame
    (234, 150, False), (130, 150, False),   # side frame and inner return
    (170, 219, True), (170, 220, False),    # 45 degree cut
    (170, 16, False),                       # the two holes meet
])
def test_rectangular_hole_pattern_must_clear_edges_and_frame(mutate, tmp_path, across, vertical, fits):
    said = _plate_said(mutate, tmp_path, *_chamfered(bolt_centres=across, bolt_centres_vertical=vertical))
    assert said == ([] if fits else [
        ("test.boxb", "the bolt holes must clear the plate edges, returns and end frame")])


def test_vertical_bolt_centres_are_independent_on_wide_side_plates(mutate, tmp_path):
    wider = (BOXB, 'width  = { mm = 300.0, published = "300 mm"', 'width  = { mm = 440.0, published = "440 mm"')
    catalog = mutate(tmp_path, wider, _added(*_chamfered(bolt_centres=310, bolt_centres_vertical=174)))
    assert _said(catalog) == []
    pitch = _series_b(catalog).bolt_centres_vertical
    assert (pitch.value, pitch.unit, pitch.estimated) == (174, "mm", True)


def test_vertical_bolt_pitch_requires_a_chamfered_plate(mutate, tmp_path):
    lines = [PLATE, *_figures(bolt_centres=180, bolt_centres_vertical=200, bolt_hole=14)]
    assert any("bolt_centres_vertical needs" in msg for _, msg in _plate_said(mutate, tmp_path, *lines))


@pytest.mark.parametrize("wall, reason", [(3, None), (25, "cross_wall")])
def test_sloped_frames_with_vertical_posts_and_flat_side_webs(mutate, tmp_path, wall, reason):
    sizes = _chamfered(end_frame_wall=3, end_frame_cut=11, cross_od=50, cross_wall=wall,
                       brace_wall=3, diagonal_run=250, brace_inset=52)
    cat = mutate(tmp_path, _added(*sizes, "brace_verticals = true"),
                 (BOXB, 'diagonal_faces = "all"', 'diagonal_faces = "sides"'),
                 (BOXB, "rev = 1", 'rev = 1\ndiagonal_cut = "flat"\n'
                                    'frame_cutback = { mm = 16, estimated = true, basis = "fit" }'))
    if reason:
        assert any(reason in msg for _, msg in _said(cat))
    else:
        assert _said(cat) == []


@pytest.mark.parametrize("cross, wall, problem", [
    (50, 3, None), (48, 3, "frame_cutback"), (50, 25, "cross_wall"),
])
def test_sloped_side_bars_allow_paired_ties_without_posts(mutate, tmp_path, cross, wall, problem):
    lines = _chamfered(end_frame_cut=11, end_frame_wall=2, cross_od=cross, cross_wall=wall)
    shoulders = (BOXB, NAME_2M, f'{NAME_2M}\ncross_positions = [500, 1000, 1500]\n'
                 'notes = "Paired tubes measured from the first plate."\n'
                 'frame_cutback = { mm = 15, estimated = true, basis = "tie shoulder in plan" }')
    said = _said(mutate(tmp_path, SIDES, _added(*lines), shoulders))
    if problem:
        assert any(problem in message for _, message in said)
    else:
        assert said == []


@pytest.mark.parametrize("inner, problem", [
    (20, None), (16, "adjacent bolt holes"), (92, "adjacent bolt holes"),
    (128, "adjacent bolt holes"), (80, None),
])
def test_four_holes_per_bar_need_clear_spacing(mutate, tmp_path, inner, problem):
    lines = _chamfered(bars="top-bottom", end_plate_return=None, bolt_centres=124,
                       bolt_centres_vertical=200, bolt_centres_inner=inner)
    problems = _plate_said(mutate, tmp_path, *lines)
    if problem:
        assert any(problem in msg for _, msg in problems)
    else:
        assert problems == []


def test_second_horizontal_pitch_rejects_side_plates(mutate, tmp_path):
    lines = _chamfered(bolt_centres_inner=70)
    assert any("bolt_centres_inner needs" in msg for _, msg in _plate_said(mutate, tmp_path, *lines))


@pytest.mark.parametrize("changes, problem", [
    ({}, None), (dict(end_plate_return=None), None), (dict(end_plate_return=26), "round frame axis"),
    (dict(end_plate_inset=27), "resting on the round frame"), (dict(end_plate_height=200), "span the opening"),
    (dict(end_plate_chamfer=66), "return thickness"), (dict(end_frame_depth=50), "end_frame_depth"),
    (dict(bolt_centres_inner=None), "bolt_centres_inner"), (dict(cross_od=40), "equal to chord_od"),
    (dict(upper_tie_od=50), None), (dict(upper_tie_od=47), "upper_tie_od"),
    (dict(lower_tie_od=50), "lower_tie_od"),
    (dict(cross_positions=[510, 1000, 1490]), None),
    (dict(cross_positions=[510, 1490]), "every intermediate station"),
    (dict(cross_positions=[510, 1000, 1450]), "one diagonal inside"),
    (dict(cross_positions=[510, 1000, 1340]), "section_braces"),
    (dict(second_section_brace_od=18), "two section braces"),
    (dict(second_section_brace_od=18, section_braces=[320, 1320]), None),
    (dict(second_section_brace_od=25, section_braces=[320, 1320]), "smaller than brace_od"),
    (dict(second_section_brace_od=3, brace_wall=2, section_braces=[320, 1320]), "half second_section_brace_od"),
    (dict(cross_positions=[510, 1000, 1030]), "room for each frame"),
])
def test_two_pitches_and_a_return_on_round_frames(mutate, tmp_path, changes, problem):
    sizes = dict(end_plate=10, end_plate_bar=75, end_plate_return=25, end_plate_inset=25,
                 end_plate_height=250, end_plate_chamfer=40, bolt_centres=170,
                 bolt_centres_inner=100, bolt_hole=16, cross_od=50) | changes
    second = sizes.pop("second_section_brace_od", None)
    sections = sizes.pop("section_braces", [1320])
    positions = sizes.pop("cross_positions", None)
    bars = _bars("top-bottom") + _figures(**{k: v for k, v in sizes.items() if v is not None})
    layout = ['brace_panels = 4', 'first_diagonal = "up"', 'first_section_brace = "down"',
              'diagonal_spans = [[95,495],[540,940],[1060,1460],[1505,1905]]',
              f'section_braces = {sections}', 'notes = "Scaled in plan. Keep lighter ties on top."',
              *_figures(frame_cutback=15)]
    if second is not None:
        layout.extend(_figures(second_section_brace_od=second))
    if positions is not None:
        layout.append(f"cross_positions = {positions}")
    cat = mutate(tmp_path, SIDES, (BOXB, PANELS, ""), _added(*bars, 'cross_tubes = "alternating-frames"'),
                 (BOXB, NAME_2M, "\n".join([NAME_2M, *layout])))
    if problem:
        assert any(problem in msg for _, msg in _said(cat))
    else:
        assert _said(cat) == []


# A weight worked out from an invented weight per length: 7 kg/m times 2 m is 14 kg.
PRINTED_WEIGHT = 'weight = { kg = 14.0, published = "14 kg", source = "ds", page = "1" }'
WORKED_OUT = ('weight = { kg = 14.0, estimated = true, per_length = "7 kg/m", source = "ds", page = "1", '
              'basis = "7 kg/m times 2 m" }')


def _worked_out(old="", new=""):
    assert old in WORKED_OUT
    return (BOXB, PRINTED_WEIGHT, WORKED_OUT.replace(old, new) if old else WORKED_OUT)


def test_an_approved_straight_may_carry_a_worked_out_weight(mutate, tmp_path, fixture_catalog):
    cat = mutate(tmp_path, _worked_out())
    assert next(p for p in cat.products if p.id == "test.boxb.2000").status == "approved"
    assert validate(cat) == validate(fixture_catalog)


@pytest.mark.parametrize("kg", ["14.004", "13.996"])
def test_a_worked_out_weight_has_the_step_of_a_published_one(mutate, tmp_path, kg):
    assert _errors(mutate(tmp_path, _worked_out("kg = 14.0", f"kg = {kg}"))) == []


def test_a_worked_out_weight_in_pounds_per_foot(mutate, tmp_path):
    # 10 lb/ft times 2000 mm is 29.7633 kg.
    edit = _worked_out('kg = 14.0, estimated = true, per_length = "7 kg/m"',
                       'kg = 29.763, estimated = true, per_length = "10 lbs/ft"')
    assert _errors(mutate(tmp_path, edit)) == []


ONLY_FROM = "weight may be estimated only from the maker's weight per length, given as per_length"
WORKED_OUT_RULES = [  # a part of the worked out weight, what stands there instead, the one message expected
    ('per_length = "7 kg/m", ', "", ONLY_FROM),
    ('per_length = "7 kg/m"', 'per_length = " "', "weight: cannot read the figure ' '"),
    ('source = "ds", ', "", "weight is estimated and lacks source"),
    ('page = "1", ', "", "weight is estimated and lacks page"),
    (', basis = "7 kg/m times 2 m"', "", "weight is estimated and lacks basis"),
    ("kg = 14.0", "kg = 14.006", "weight: 14.006 kg is not 7 kg/m times the length, which is 14.000 kg"),
    ("kg = 14.0", "kg = 13.994", "weight: 13.994 kg is not 7 kg/m times the length, which is 14.000 kg"),
    ('"7 kg/m"', '"7 kg"', "weight: cannot read the figure '7 kg'"),
    ('"7 kg/m"', '"0 kg/m"', "weight: '0 kg/m' times the length is not a weight above zero"),
    ('"7 kg/m"', f'"{"9" * 400} kg/m"', f"weight: '{'9' * 400} kg/m' times the length is not a weight above zero"),
    ('"7 kg/m"', f'"{"9" * 400} 1/2 kg/m"', f"weight: cannot read the figure '{'9' * 400} 1/2 kg/m'"),
    ("kg = 14.0", "kg = nan", "weight must be a finite number above zero"),
    ('page = "1"', 'page = "1", published = "14 kg"', "weight is estimated and has a published figure"),
    ('page = "1"', 'page = "1", published_alt = "14 kg"', "weight is estimated and has a published figure"),
]
@pytest.mark.parametrize("old,new,message", WORKED_OUT_RULES)
def test_a_rule_of_the_worked_out_weight(mutate, tmp_path, old, new, message):
    assert [p.message for p in _errors(mutate(tmp_path, _worked_out(old, new)))] == [message]


def test_a_worked_out_weight_needs_a_length(mutate, tmp_path):
    cat = mutate(tmp_path, _worked_out(), (BOXB, "\nlength =", "\n#length ="))
    assert "weight may be estimated only on a straight with a length" in [p.message for p in _errors(cat)]


def test_a_corner_block_may_not_carry_a_worked_out_weight(mutate, tmp_path):
    cat = mutate(tmp_path, (BOX, 'weight = { kg = 8.0, published = "8 kg", source = "ds", page = "1" }', WORKED_OUT))
    assert [(p.id, p.message) for p in _errors(cat)] == [
        ("test.box.c3", "weight may be estimated only on a straight with a length")]


def test_a_length_does_not_let_a_corner_block_carry_a_worked_out_weight(mutate, tmp_path):
    length = 'length = { mm = 2000.0, published = "2 m", source = "ds", page = "1" }\n'
    cat = mutate(tmp_path, (BOX, 'weight = { kg = 8.0, published = "8 kg", source = "ds", page = "1" }', length + WORKED_OUT))
    assert ("test.box.c3", "weight may be estimated only on a straight with a length") in [
        (p.id, p.message) for p in _errors(cat)]


@pytest.mark.parametrize("edit,field", [
    ((BOXB, 'published = "14 kg",', 'published = "14 kg", per_length = "7 kg/m",'), "weight"),
    ((BOXB, 'published = "2 m",', 'published = "2 m", per_length = "7 kg/m",'), "length"),
    ((BOXB, 'published = "50 mm",', 'published = "50 mm", per_length = "7 kg/m",'), "chord_od"),
    ((BOXB, 'basis = "scaled from the end view, ds p1"',
      'basis = "scaled from the end view, ds p1", per_length = "7 kg/m"'), "chord_wall"),
])
def test_per_length_is_only_for_an_estimated_weight(mutate, tmp_path, edit, field):
    assert [p.message for p in _errors(mutate(tmp_path, edit))] == [
        f"{field}: per_length is only for an estimated weight"]


def test_a_worked_out_weight_may_not_also_be_listed_as_not_published(mutate, tmp_path):
    cat = mutate(tmp_path, _worked_out(), (BOXB, 'status = "approved"', 'not_published = ["weight"]\nstatus = "approved"'))
    assert [p.message for p in _errors(cat)] == ["weight is recorded and also listed in not_published"]
