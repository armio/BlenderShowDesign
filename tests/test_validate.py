"""The rules that guard every catalog entry, and the source check."""

import dataclasses
import json

import pytest

from bsd_library.approval import fingerprint
from bsd_library.geometry import generate
from bsd_library.load import load_catalog
from bsd_library.validate import check_sources, validate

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

def test_missing_fact_without_a_reason_is_an_error(mutate, tmp_path):
    cat = mutate(tmp_path, NO_WEIGHT, (BOX, 'status = "checked"', 'status = "draft"'))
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
    ([(BOXB, 'published = "14 kg", source = "ds", page = "1"', 'estimated = true, basis = "guess"')], "may not be estimated"),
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
    name = "n" * (120 - len("Test Brand Test Box B "))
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


def _product_name(name):  # after "Test Brand Test Box B ", which is 22 bytes
    return (BOXB, '"2 m straight"', f'"{name}"')


def test_a_display_name_of_255_bytes_is_allowed(mutate, tmp_path):
    assert _errors(mutate(tmp_path, _product_name("\u4e2d" * 77 + "ab"))) == []


def test_a_display_name_of_256_bytes_is_an_error(mutate, tmp_path):
    errors = _errors(mutate(tmp_path, _product_name("\u4e2d" * 77 + "abc")))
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
             "diagonal_run", "diagonal_foot", "bolt_centres_inner"]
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


def test_the_bars_of_a_plate_are_one_of_four(mutate, tmp_path):
    for value in ("all", "sides", "top-bottom"):
        assert _plate_said(mutate, tmp_path / value, PLATE, *_bars(value)) == []
    assert _plate_said(mutate, tmp_path / "both", PLATE, *_bars("both")) == [
        ("test.boxb", "end_plate_bars 'both' is not one of: all, sides, top-bottom, corners")]


@pytest.mark.parametrize(("name", "lines"), [
    ("end_plate_bars", _bars("sides")),
    ("end_plate_bar", _figures(end_plate_bar=80.0)),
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


OUTSIDE = "section_braces holds a place outside the length"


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


def test_braces_inside_the_truss_are_a_fact_of_a_product(mutate, tmp_path):
    listed = (BOXB, PANELS, 'not_published = ["brace_panels", "section_braces"]')
    catalog = mutate(tmp_path / "listed", listed)
    assert _said(catalog) == [] and _said(catalog, "warning") == []
    both = mutate(tmp_path / "both", listed, (BOXB, NAME_2M, f"{NAME_2M}\nsection_braces = [100.0]"))
    assert _said(both) == [("test.boxb", "section_braces is recorded and also listed in not_published")]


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


def test_what_a_plate_of_corner_parts_needs(mutate, tmp_path):
    names = ["end_plate_bars", "end_plate_bar", "bolt_centres", "bolt_centres_inner", "bolt_hole"]
    assert _corner_said(mutate, tmp_path / "plate", end_plate=None) == [f"{name} needs end_plate" for name in names]
    assert _corner_said(mutate, tmp_path / "bar", end_plate_bar=None) == [
        'end_plate_bars = "corners" needs end_plate_bar']
    for bars in ("sides", "top-bottom", "all", None):
        assert _corner_said(mutate, tmp_path / str(bars), end_plate_bar=80.0, end_plate_bars=bars) == [
            'bolt_centres_inner needs end_plate_bars = "corners"']
    assert _corner_said(mutate, tmp_path / "centres", bolt_centres=None) == [
        "bolt_hole needs bolt_centres", "bolt_centres_inner needs bolt_centres"]
    assert _corner_said(mutate, tmp_path / "neither", bolt_centres=None, bolt_hole=None) == [
        "bolt_centres_inner needs bolt_centres"]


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
    assert [message for _, message in _said(catalog)] == ["chord_od is missing"]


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


NEEDS_CORNERS = 'through needs end_plate_bars = "corners"'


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
