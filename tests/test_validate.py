"""The rules that guard every catalog entry, and the source check."""

import json

import pytest

from bsd_library.approval import fingerprint
from bsd_library.load import load_catalog
from bsd_library.model import effective_series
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
             "diagonal_run", "brace_inset"]
# What a series must record beside a fact, so that the fact alone is not refused.
PLATE = 'end_plate = { mm = 10.0, estimated = true, basis = "scaled" }'
COMPANIONS = {
    "end_plate_bar": [PLATE], "bolt_centres": [PLATE],
    # 40 mm holes 250 mm apart lie in the 50 mm bars of a 300 mm plate.
    "bolt_hole": [PLATE, 'bolt_centres = { mm = 250.0, estimated = true, basis = "scaled" }'],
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


def _first_diagonal(value):
    return (BOXB, NAME_2M, f"{NAME_2M}\nfirst_diagonal = {value}")


@pytest.mark.parametrize("first", ['"up"', '"down"'])
def test_first_diagonal_with_each_cross_tube_arrangement(mutate, tmp_path, first):
    edits = [SIDES, _first_diagonal(first)]
    assert _said(mutate(tmp_path / "paired", *edits)) == []
    assert _said(mutate(tmp_path / "alternating", *edits, _added(ALTERNATING))) == []
    assert _said(mutate(tmp_path / "every-second", *edits, _added('cross_tubes = "paired-every-second"'))) == []
    assert _said(mutate(tmp_path / "every-third", *edits, _added(EVERY_THIRD))) == []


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
@pytest.mark.parametrize("layout", [ALTERNATING, 'cross_tubes = "paired-every-second"', EVERY_THIRD])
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
                                                     "paired-frames, full-frames, raised-backbone, cable-ladder, rolling-frames, leg-sockets, square-sockets, video-sockets, bottom, ladder, top-ladder"),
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


def test_plate_layouts_without_alternating_frames(mutate, tmp_path):
    for value in ("all", "sides", "top-bottom"):
        assert _plate_said(mutate, tmp_path / value, PLATE, *_bars(value)) == []
    assert _plate_said(mutate, tmp_path / "both", PLATE, *_bars("both")) == [
        ("test.boxb", "end_plate_bars 'both' is not one of: all, sides, top-bottom, corners")]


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


@pytest.mark.parametrize("name", END_SIZES)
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


def test_chamfered_plates_are_for_straights_alone(mutate, tmp_path):
    line = 'diagonal_faces = "all"'
    catalog = mutate(tmp_path, (BOX, line, "\n".join([line, *_chamfered()])))
    assert _said(catalog) == [("test.box.c3", "chamfered end plates are only for straights")]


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


def test_panel_nodes_can_give_unequal_panels_but_not_with_a_series_inset(mutate, tmp_path):
    product = (BOXB, NAME_2M, NODE_FIELDS)
    assert validate(mutate(tmp_path / "alone", (BOXB, PANELS, ""), product)) == []
    inset = 'brace_inset = { mm = 25, estimated = true, basis = "scaled" }'
    catalog = mutate(tmp_path / "both", (BOXB, PANELS, inset), product)
    assert _said(catalog) == [("test.boxb.2000", "panel_nodes cannot be used with brace_inset")]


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
    fields = dict(end_plate_bars='"corners"', cross_tubes='"alternating-frames"') | (series or {})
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
    assert any(name in msg and "corners" in msg for _, msg in _said(cat))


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
    lines = _chamfered(bars="corners", **sizes)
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
    lines = _chamfered(bars="corners", end_plate_height=None, end_plate_chamfer=None,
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
