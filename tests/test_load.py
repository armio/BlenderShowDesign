import pytest

from bsd_library.load import load_catalog
from bsd_library.validate import validate

BOX = "truss/test/box.toml"

def test_loads_fixture(fixture_catalog):
    ids = sorted(p.id for p in fixture_catalog.products)
    assert ids == ["other.box.2000", "test.box.1000", "test.box.3000", "test.box.c3", "test.boxb.2000"]
    p = next(p for p in fixture_catalog.products if p.id == "test.box.3000")
    assert (p.length.value, p.length.unit, p.length.published) == (3000.0, "mm", "3 m")
    assert p.weight.published_alt == "44 lbs"
    assert p.series.sources["ds"].access == "open" and (p.series.load_source, p.series.load_page) == ("ds", "2")
    assert p.series.chord_wall.estimated and p.series.chord_wall.published is None
    assert p.series.file == BOX and fixture_catalog.problems == ()

def test_junction_fields(fixture_catalog):
    c = next(p for p in fixture_catalog.products if p.id == "test.box.c3")
    assert c.ways == ("+x", "-x", "+y") and c.size["x"].value == 320.0 and c.extent["-y"].value == 150.0

def test_bad_file_is_a_problem_not_a_crash(mutate, tmp_path):
    cat = mutate(tmp_path, ("truss/test/boxb.toml", 'schema = 1', 'schema = 1\n[[['))
    assert [(pr.level, pr.file) for pr in cat.problems] == [("error", "truss/test/boxb.toml")]
    assert len(cat.products) == 4

def test_unknown_keys_are_kept_for_the_validator(mutate, tmp_path):
    cat = mutate(tmp_path, (BOX, "[[source]]", "max_load = 500\n[[source]]"))
    assert cat.raw_keys[BOX] == (("test.box", "max_load"),)

def test_wrong_shapes_are_problems(mutate, tmp_path):
    cat = mutate(tmp_path, (BOX, 'length = { mm = 1000.0, published = "1 m", source = "ds", page = "1" }', 'length = "1 m"'),
                 (BOX, "rev = 2", 'rev = "two"'))
    p = next(p for p in cat.products if p.id == "test.box.1000")
    assert p.length is None and len(cat.problems) == 2 and all(pr.id == "test.box.1000" for pr in cat.problems)

def test_unknown_axes_and_faces_are_unknown_keys(mutate, tmp_path):
    cat = mutate(tmp_path, (BOX, "size = { x = ", "size = { q = "), (BOX, '"+y" = {', '"+Y" = {'))
    c = next(p for p in cat.products if p.id == "test.box.c3")
    assert sorted(c.size) == ["y", "z"] and sorted(c.extent) == ["+x", "-x", "-y"]
    assert cat.raw_keys[BOX] == (("test.box.c3", "size.q"), ("test.box.c3", "extent.+Y"))

def test_repeated_source_key_keeps_the_first(mutate, tmp_path):
    cat = mutate(tmp_path, (BOX, 'access = "open"                               # open | registration\n',
                            'access = "open"\n\n[[source]]\nkey = "ds"\nurl = "https://example.invalid/second.pdf"\n'))
    assert [(pr.level, pr.file, pr.message) for pr in cat.problems] == [("error", BOX, "source 2: key 'ds' is used twice")]
    series = next(s for s in cat.series if s.id == "test.box")
    assert series.sources["ds"].url == "https://example.invalid/test-box-300.pdf"


def test_a_catalog_file_in_the_wrong_place_is_an_error_naming_it(mutate, tmp_path):
    mutate(tmp_path)
    wrong = ["truss/tomcat.toml", "truss/test/sub/x.toml", "truss/test/UPPER.TOML", "x.toml", "Rankings.toml",
             "truss/rankings.toml"]
    for name in wrong:
        (tmp_path / name).parent.mkdir(parents=True, exist_ok=True)
        (tmp_path / name).write_text("schema = 1\n", encoding="utf-8")
    (tmp_path / "truss/notes.txt").write_text("not a catalog file", encoding="utf-8")
    cat = load_catalog(tmp_path)
    message = "not loaded: a series file belongs at <category>/<brand_id>/<name>.toml"
    assert [(p.level, p.file, p.id, p.message) for p in cat.problems] == [
        ("error", name, None, message) for name in sorted(wrong)]
    assert len(cat.products) == 5


def test_the_facts_of_a_plate_are_read(mutate, tmp_path):
    line = 'diagonal_faces = "all"'
    cat = mutate(tmp_path, (BOX, line, line + """
end_plate = { mm = 10.0, published = "10 mm", source = "ds", page = "1" }
end_plate_bars = "sides"
end_plate_bar = { mm = 80.0, published = "80 mm", source = "ds", page = "1" }
bolt_centres = { mm = 180.0, published = "180 mm", source = "ds", page = "1" }
bolt_hole = { mm = 16.0, estimated = true, basis = "drawn" }
cross_od = { mm = 40.0, published = "40 mm", source = "ds", page = "1" }"""))
    series = next(s for s in cat.series if s.id == "test.box")
    assert series.end_plate_bars == "sides"
    assert (series.end_plate_bar.value, series.bolt_centres.value, series.bolt_hole.value) == (80.0, 180.0, 16.0)
    assert series.cross_od.value == 40.0
    assert series.bolt_hole.estimated and series.bolt_hole.basis == "drawn"
    assert [p for p in validate(cat, require_record=False) if p.level == "error"
            and not p.message.startswith("changed since")] == [] and cat.raw_keys == {}


def test_a_series_without_the_facts_of_a_plate_has_none_for_each(fixture_catalog):
    for series in fixture_catalog.series:
        assert (series.end_plate_bars, series.end_plate_bar, series.bolt_centres, series.bolt_hole,
                series.cross_od) == (None,) * 5


def test_a_diagonal_run_is_read_with_its_value(mutate, tmp_path):
    line = 'diagonal_faces = "all"'
    run = 'diagonal_run = { mm = 250.0, published = "250 mm", source = "ds", page = "1" }'
    cat = mutate(tmp_path, (BOX, line, f"{line}\n{run}"))
    assert {s.id: s.diagonal_run and s.diagonal_run.value for s in cat.series} == {
        "other.box": None, "test.box": 250.0, "test.boxb": None}
    assert cat.problems == () and cat.raw_keys == {}


NAME_3M = 'name = "3 m straight"'


def test_the_places_of_braces_inside_a_truss_are_read_as_numbers(mutate, tmp_path):
    cat = mutate(tmp_path, (BOX, NAME_3M, f"{NAME_3M}\nsection_braces = [956, 2091.5]"))
    places = {p.id: p.section_braces for p in cat.products}
    assert places.pop("test.box.3000") == (956.0, 2091.5) and set(places.values()) == {()}
    assert [type(place) for place in next(p for p in cat.products if p.id == "test.box.3000").section_braces] == [
        float, float]
    assert cat.problems == () and cat.raw_keys == {}


@pytest.mark.parametrize("value", ['"956"', "[]", "[true]", '["956"]', "956", "[956, false]"])
def test_places_of_braces_that_are_no_list_of_numbers_are_a_problem(mutate, tmp_path, value):
    cat = mutate(tmp_path, (BOX, NAME_3M, f"{NAME_3M}\nsection_braces = {value}"))
    assert [(p.level, p.id, p.message) for p in cat.problems] == [
        ("error", "test.box.3000", "section_braces has the wrong type")]
    assert next(p for p in cat.products if p.id == "test.box.3000").section_braces == ()


BAY_SIZES = ("bay_top_od", "bay_bottom_od", "diagonal_foot")


def test_the_facts_of_bays_are_read(mutate, tmp_path, fixture_catalog):
    line = 'diagonal_faces = "all"'
    sizes = "\n".join(f'{name} = {{ mm = {value}, published = "{value:g} mm", source = "ds", page = "1" }}'
                      for name, value in zip(BAY_SIZES, (20.0, 40.0, 60.0)))
    cat = mutate(tmp_path, (BOX, line, f"{line}\nframe_every = 2\n{sizes}"))
    series = next(s for s in cat.series if s.id == "test.box")
    assert series.frame_every == 2
    assert [getattr(series, name).value for name in BAY_SIZES] == [20.0, 40.0, 60.0]
    assert cat.problems == () and cat.raw_keys == {}
    for series in fixture_catalog.series:
        assert [getattr(series, name) for name in ("frame_every", *BAY_SIZES)] == [None] * 4


@pytest.mark.parametrize("value", ['"2"', "2.0", "true", "[2]"])
def test_a_frame_every_that_is_no_whole_number_is_a_problem(mutate, tmp_path, value):
    line = 'diagonal_faces = "all"'
    cat = mutate(tmp_path, (BOX, line, f"{line}\nframe_every = {value}"))
    assert [(p.level, p.id, p.message) for p in cat.problems] == [
        ("error", "test.box", "frame_every has the wrong type")]
    assert next(s for s in cat.series if s.id == "test.box").frame_every is None


def test_a_plate_of_corner_parts_is_read(mutate, tmp_path):
    line = 'diagonal_faces = "all"'
    cat = mutate(tmp_path, (BOX, line, line + """
end_plate = { mm = 10.0, published = "10 mm", source = "ds", page = "1" }
end_plate_bars = "corners"
end_plate_bar = { mm = 140.0, published = "140 mm", source = "ds", page = "1" }
bolt_centres = { mm = 180.0, published = "180 mm", source = "ds", page = "1" }
bolt_centres_inner = { mm = 140.0, published = "140 mm", source = "ds", page = "1" }
bolt_hole = { mm = 16.0, estimated = true, basis = "drawn" }"""))
    series = next(s for s in cat.series if s.id == "test.box")
    assert (series.end_plate_bars, series.end_plate_bar.value, series.bolt_centres_inner.value) == (
        "corners", 140.0, 140.0)
    assert cat.problems == () and cat.raw_keys == {}


def test_a_series_without_inner_holes_has_none_for_them(fixture_catalog):
    assert [series.bolt_centres_inner for series in fixture_catalog.series] == [None] * len(fixture_catalog.series)


def test_the_through_axis_of_a_block_is_read(mutate, tmp_path):
    name = 'name = "3 way corner"'
    cat = mutate(tmp_path / "read", (BOX, name, f'{name}\nthrough = "y"'))
    assert next(p for p in cat.products if p.id == "test.box.c3").through == "y"
    assert cat.problems == () and cat.raw_keys == {}
    for number, value in enumerate(("1", "true", '["x"]')):
        cat = mutate(tmp_path / str(number), (BOX, name, f"{name}\nthrough = {value}"))
        assert next(p for p in cat.products if p.id == "test.box.c3").through is None
        assert [(p.level, p.id, p.message) for p in cat.problems] == [
            ("error", "test.box.c3", "through has the wrong type")]


def test_a_product_without_a_through_axis_has_none(fixture_catalog):
    assert [product.through for product in fixture_catalog.products] == [None] * len(fixture_catalog.products)
