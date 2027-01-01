import pytest

from bsd_library.load import load_catalog
from bsd_library.validate import validate

BOX = "truss/test/box.toml"


def test_end_fitting_replaces_the_series_sizes_for_one_product_only(mutate, tmp_path):
    from bsd_library.model import effective_series

    sizes = dict(frame_inset=107, chord_wall=2.4, receiver_length=72, receiver_od=48, receiver_bore=35,
                 pin_offset=39, pin_hole=11, pin_exit=8)
    lines = [f'end_fitting.{name} = {{ mm = {value}, estimated = true, basis = "drawing", source = "ds" }}'
             for name, value in sizes.items()]
    lines += ["end_fitting.receiver_outer_profile = [[0, 24], [62, 24], [72, 21]]",
              "end_fitting.receiver_inner_profile = [[0, 17.5], [14, 13], [92, 13]]"]
    cat = mutate(tmp_path, (BOX, "rev = 2", "\n".join(["rev = 2", *lines])))
    assert not cat.problems and BOX not in cat.raw_keys
    short, long = (next(p for p in cat.products if p.id == f"test.box.{length}") for length in (1000, 3000))
    assert long.end_fitting is None and effective_series(long) is short.series is long.series
    fitted = effective_series(short)
    assert fitted.chord_wall != short.series.chord_wall
    for name, value in sizes.items():
        q = short.end_fitting[name]
        assert getattr(fitted, name) == q
        assert (q.value, q.unit, q.source, q.estimated, q.basis) == (value, "mm", "ds", True, "drawing")
    assert fitted.receiver_outer_profile == ((0, 24), (62, 24), (72, 21))
    assert fitted.receiver_inner_profile == ((0, 17.5), (14, 13), (92, 13))


def test_bend_radius_and_end_bend_are_optional_product_facts(mutate, tmp_path):
    edit = 'rev = 2\nbend_radius = { mm = 19.4, estimated = true, basis = "drawing" }\nend_bend = true'
    cat = mutate(tmp_path, (BOX, "rev = 2", edit))
    assert not cat.problems and BOX not in cat.raw_keys
    radius = next(p.bend_radius for p in cat.products if p.id == "test.box.1000")
    assert (radius.value, radius.unit, radius.basis, radius.estimated) == (19.4, "mm", "drawing", True)
    assert all(p.bend_radius is None for p in cat.products if p.id != "test.box.1000")
    assert [p.id for p in cat.products if p.end_bend] == ["test.box.1000"]


def test_end_bend_needs_a_boolean(mutate, tmp_path):
    cat = mutate(tmp_path, (BOX, "rev = 2", "rev = 2\nend_bend = 1"))
    assert [(p.id, p.message) for p in cat.problems] == [("test.box.1000", "end_bend has the wrong type")]


def test_end_fitting_reports_bad_values_and_unknown_keys_with_their_paths(mutate, tmp_path):
    edit = ('rev = 2\nend_fitting.pin_hole = { mm = "bad", extra = 4 }\n'
            'end_fitting.receiver_inner_profile = [[0, 9], [45]]\nend_fitting.width = 12')
    cat = mutate(tmp_path, (BOX, "rev = 2", edit))
    assert {p.message for p in cat.problems} == {
        "end_fitting.pin_hole.mm has the wrong type", "end_fitting.receiver_inner_profile has the wrong type"}
    assert set(cat.raw_keys[BOX]) == {("test.box.1000", "end_fitting.pin_hole.extra"),
                                      ("test.box.1000", "end_fitting.width")}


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


@pytest.mark.parametrize("line", ["", "schema = 99", "schema = true", "schema = 1.0", 'schema = "1"'])
def test_only_schema_one_is_read(mutate, tmp_path, line):
    cat = mutate(tmp_path, (BOX, "schema = 1", line))
    problem, = validate(cat)
    assert (problem.level, problem.file, problem.id) == ("error", BOX, None)
    assert "schema" in problem.message and "1" in problem.message
    assert {s.id for s in cat.series} == {"test.boxb", "other.box"}
    assert {p.id for p in cat.products} == {"test.boxb.2000", "other.box.2000"}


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
    (tmp_path / "rankings.toml").unlink()  # On Windows and macOS, Rankings.toml would be written into it.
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
end_plate_recess = { mm = 9.0, published = "9 mm", source = "ds", page = "1" }
bolt_centres = { mm = 180.0, published = "180 mm", source = "ds", page = "1" }
bolt_hole = { mm = 16.0, estimated = true, basis = "drawn" }
cross_od = { mm = 40.0, published = "40 mm", source = "ds", page = "1" }"""))
    series = next(s for s in cat.series if s.id == "test.box")
    assert series.end_plate_bars == "sides"
    assert (series.end_plate_recess.value, series.end_plate_recess.unit) == (9.0, "mm")
    assert (series.end_plate_bar.value, series.bolt_centres.value, series.bolt_hole.value) == (80.0, 180.0, 16.0)
    assert series.cross_od.value == 40.0
    assert series.bolt_hole.estimated and series.bolt_hole.basis == "drawn"
    assert [p for p in validate(cat, require_record=False) if p.level == "error"
            and not p.message.startswith("changed since")] == [] and cat.raw_keys == {}


def test_a_series_without_the_facts_of_a_plate_has_none_for_each(fixture_catalog):
    for series in fixture_catalog.series:
        assert (series.end_plate_bars, series.end_plate_bar, series.end_plate_recess, series.bolt_centres,
                series.bolt_centres_vertical, series.bolt_hole, series.cross_od) == (None,) * 7
        assert (series.end_plate_inset, series.end_plate_height, series.end_plate_chamfer, series.end_plate_return,
                series.end_frame_depth, series.end_frame_width, series.end_frame_alignment) == (None,) * 7
        assert (series.end_insert_bore, series.end_insert_depth, series.end_insert_lip,
                series.end_insert_clearance) == (None,) * 4


def test_receiver_sizes_and_identification_rings_are_optional_series_facts(mutate, tmp_path):
    line = 'diagonal_faces = "all"'
    sizes = dict(receiver_length=80, receiver_od=46, receiver_bore=36, pin_offset=48, pin_hole=9, pin_exit=7)
    lines = [f'{name} = {{ mm = {mm}, estimated = true, basis = "scaled" }}' for name, mm in sizes.items()]
    series = ['diagonal_faces = "all-opposed"', "receiver_rings = 2", 'pin_layout = "top-vertical"', *lines,
              "receiver_outer_profile = [[0, 23], [68, 23], [80, 21.5]]",
              "receiver_inner_profile = [[0, 18], [20, 14], [106, 14]]"]
    cat = mutate(tmp_path, (BOX, line, "\n".join(series)))
    assert cat.problems == () and cat.raw_keys == {}
    for record in cat.series:
        if record.id == "test.box":
            assert record.receiver_rings == 2 and record.diagonal_faces == "all-opposed"
            assert record.pin_layout == "top-vertical"
            assert record.receiver_outer_profile == ((0.0, 23.0), (68.0, 23.0), (80.0, 21.5))
            assert record.receiver_inner_profile == ((0.0, 18.0), (20.0, 14.0), (106.0, 14.0))
            for name, mm in sizes.items():
                quantity = getattr(record, name)
                assert (quantity.value, quantity.unit, quantity.basis) == (mm, "mm", "scaled")
        else:
            assert record.receiver_rings is None and all(getattr(record, name) is None for name in sizes)
            assert record.pin_layout is None
            assert record.receiver_outer_profile == record.receiver_inner_profile == ()


def test_each_straight_can_give_a_panel_run_and_section_directions(mutate, tmp_path):
    line = 'name = "3 m straight"'
    extra = '\npanel_run = 450\nopposed_panel_offset = -8.5\nsection_directions = ["down", "down"]'
    cat = mutate(tmp_path, (BOX, line, line + extra))
    assert cat.problems == () and cat.raw_keys == {}
    for p in cat.products:
        if p.id == "test.box.3000":
            assert p.panel_run == 450.0 and type(p.panel_run) is float
            assert p.opposed_panel_offset == -8.5 and type(p.opposed_panel_offset) is float
            assert p.section_directions == ("down", "down")
        else:
            assert p.panel_run is None and p.opposed_panel_offset is None and p.section_directions == ()


def test_a_diagonal_run_is_read_with_its_value(mutate, tmp_path):
    line = 'diagonal_faces = "all"'
    run = 'diagonal_run = { mm = 250.0, published = "250 mm", source = "ds", page = "1" }'
    cat = mutate(tmp_path, (BOX, line, f"{line}\n{run}"))
    assert {s.id: s.diagonal_run and s.diagonal_run.value for s in cat.series} == {
        "other.box": None, "test.box": 250.0, "test.boxb": None}
    assert cat.problems == () and cat.raw_keys == {}


NAME_3M = 'name = "3 m straight"'


def test_rotated_diagonals_use_pairs_of_distances_and_a_series_frame_inset(mutate, tmp_path):
    faces = 'diagonal_faces = "all-rotated"'
    inset = 'frame_inset = { mm = 117, estimated = true, basis = "side view" }'
    cat = mutate(tmp_path, (BOX, 'diagonal_faces = "all"', f"{faces}\n{inset}"),
                 (BOX, NAME_3M, f"{NAME_3M}\ndiagonal_spans = [[123, 1234.5], [1350, 2840]]"))
    assert cat.problems == () and cat.raw_keys == {}
    product = next(p for p in cat.products if p.id == "test.box.3000")
    assert product.series.diagonal_faces == "all-rotated"
    assert (product.series.frame_inset.value, product.series.frame_inset.unit) == (117, "mm")
    assert product.diagonal_spans == ((123.0, 1234.5), (1350.0, 2840.0))
    assert all(type(value) is float for span in product.diagonal_spans for value in span)
    assert all(p.diagonal_spans == () for p in cat.products if p.id != product.id)


@pytest.mark.parametrize("field", ["opposite_spans", "top_spans", "bottom_spans", "plan_spans", "side_offsets"])
def test_spans_are_optional_pairs_of_distances(mutate, tmp_path, field):
    cat = mutate(tmp_path, (BOX, NAME_3M, f"{NAME_3M}\n{field} = [[103.5, 1410], [1400, 2900]]"))
    assert cat.problems == () and cat.raw_keys == {}
    spans = {p.id: getattr(p, field) for p in cat.products}
    given = spans.pop("test.box.3000")
    assert given == ((103.5, 1410.0), (1400.0, 2900.0))
    assert all(type(x) is float for pair in given for x in pair)
    assert set(spans.values()) == {()}


@pytest.mark.parametrize("field", ["diagonal_spans", "opposite_spans", "top_spans", "bottom_spans", "plan_spans", "side_offsets"])
@pytest.mark.parametrize("value", ["[]", "[2, 4]", "[[1]]", "[[1, 2, 3]]", "[[2, 4], [true, 7]]", '"2, 4"'])
def test_spans_need_pairs_of_numbers(mutate, tmp_path, field, value):
    cat = mutate(tmp_path, (BOX, NAME_3M, f"{NAME_3M}\n{field} = {value}"))
    assert [(p.id, p.message) for p in cat.problems] == [("test.box.3000", f"{field} has the wrong type")]


@pytest.mark.parametrize("value,expected", [("[]", ()), ("[312, 950.5]", (312.0, 950.5))])
def test_empty_cross_positions_are_distinct_from_the_default_layout(mutate, tmp_path, value, expected):
    cat = mutate(tmp_path, (BOX, NAME_3M, f"{NAME_3M}\ncross_positions = {value}"))
    assert cat.problems == () and cat.raw_keys == {}
    positions = {p.id: p.cross_positions for p in cat.products}
    given = positions.pop("test.box.3000")
    assert given == expected and all(type(x) is float for x in given)
    assert set(positions.values()) == {None}


@pytest.mark.parametrize("value", ["0", "[false]", '["32"]', "[[12, 80]]"])
def test_cross_positions_need_a_list_of_numbers(mutate, tmp_path, value):
    cat = mutate(tmp_path, (BOX, NAME_3M, f"{NAME_3M}\ncross_positions = {value}"))
    assert [(p.id, p.message) for p in cat.problems] == [("test.box.3000", "cross_positions has the wrong type")]


def test_only_the_straight_with_cross_faces_gets_the_schedule(mutate, tmp_path):
    extra = '\ncross_positions = [350, 550, 900]\ncross_faces = ["top", "both", "bottom"]'
    catalog = mutate(tmp_path, (BOX, NAME_3M, NAME_3M + extra))
    assert not catalog.problems
    for p in catalog.products:
        assert p.cross_faces == (("top", "both", "bottom") if p.id == "test.box.3000" else ())


def test_cross_tubes_belong_to_the_series_and_first_diagonal_to_one_straight(mutate, tmp_path):
    cat = mutate(tmp_path, (BOX, 'diagonal_faces = "all"', 'diagonal_faces = "sides"\ncross_tubes = "alternating"'),
                 (BOX, NAME_3M, f'{NAME_3M}\nfirst_diagonal = "down"'))
    assert cat.problems == () and cat.raw_keys == {}
    assert {s.id: s.cross_tubes for s in cat.series} == {
        "other.box": None, "test.box": "alternating", "test.boxb": None}
    first = {p.id: p.first_diagonal for p in cat.products}
    assert first.pop("test.box.3000") == "down" and set(first.values()) == {None}


def test_the_panel_inset_and_first_internal_brace_are_optional(mutate, tmp_path):
    line = 'diagonal_faces = "all"'
    inset = 'brace_inset = { mm = 41.0, estimated = true, basis = "scaled" }'
    cat = mutate(tmp_path, (BOX, line, f"{line}\n{inset}"),
                 (BOX, NAME_3M, f'{NAME_3M}\nsection_braces = [900]\nfirst_section_brace = "up"'))
    assert cat.problems == () and cat.raw_keys == {}
    assert {s.id: s.brace_inset and s.brace_inset.value for s in cat.series} == {
        "other.box": None, "test.box": 41.0, "test.boxb": None}
    first = {p.id: p.first_section_brace for p in cat.products}
    assert first.pop("test.box.3000") == "up" and set(first.values()) == {None}


@pytest.mark.parametrize("name", ["section_braces", "panel_nodes", "top_panel_nodes", "frame_centres", "internal_frames"])
def test_brace_positions_are_read_as_numbers(mutate, tmp_path, name):
    cat = mutate(tmp_path, (BOX, NAME_3M, f"{NAME_3M}\n{name} = [956, 2091.5]"))
    places = {p.id: getattr(p, name) for p in cat.products}
    given = places.pop("test.box.3000")
    assert given == (956.0, 2091.5) and set(places.values()) == {()}
    assert [type(place) for place in given] == [float, float]
    assert cat.problems == () and cat.raw_keys == {}


@pytest.mark.parametrize("name", ["section_braces", "panel_nodes", "top_panel_nodes", "frame_centres", "internal_frames"])
@pytest.mark.parametrize("value", ['"956"', "[]", "[true]", '["956"]', "956", "[956, false]"])
def test_places_of_braces_that_are_no_list_of_numbers_are_a_problem(mutate, tmp_path, name, value):
    cat = mutate(tmp_path, (BOX, NAME_3M, f"{NAME_3M}\n{name} = {value}"))
    assert [(p.level, p.id, p.message) for p in cat.problems] == [
        ("error", "test.box.3000", f"{name} has the wrong type")]
    assert getattr(next(p for p in cat.products if p.id == "test.box.3000"), name) == ()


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


@pytest.mark.parametrize("value", ["[]", "[1, 2, 3]", "[[1, 2]]", "[[1, 2, 3, 4]]", "[[1, 2, true]]", '[[1, 2, "3"]]'])
def test_castors_need_pivot_and_yaw_triples(mutate, tmp_path, value):
    cat = mutate(tmp_path, (BOX, NAME_3M, f"{NAME_3M}\ncastors = {value}"))
    assert [(p.id, p.message) for p in cat.problems] == [("test.box.3000", "castors has the wrong type")]


def test_fork_and_plan_brace_sizes_retain_the_measurement_and_source(mutate, tmp_path):
    from bsd_library.props import FORK_SIZES, PLAN_BRACE_SIZES

    lines = [f'{name} = {{ mm = {i}, estimated = true, basis = "drawing", source = "ds" }}'
             for i, name in enumerate((*FORK_SIZES, *PLAN_BRACE_SIZES), 1)]
    faces = 'diagonal_faces = "all"'
    catalog = mutate(tmp_path, (BOX, faces, "\n".join([faces, *lines])))
    assert not catalog.problems and not catalog.raw_keys
    series = next(s for s in catalog.series if s.id == "test.box")
    for i, name in enumerate((*FORK_SIZES, *PLAN_BRACE_SIZES), 1):
        q = getattr(series, name)
        assert (q.value, q.unit, q.source, q.estimated, q.basis) == (i, "mm", "ds", True, "drawing")


def test_per_length_is_read_for_every_quantity(mutate, tmp_path):
    cat = mutate(tmp_path, (BOX, 'published = "9 kg", source', 'published = "9 kg", per_length = "9 kg/m", source'),
                 (BOX, 'published = "1 m", source', 'published = "1 m", per_length = "text", source'))
    assert not cat.problems and BOX not in cat.raw_keys
    product = next(p for p in cat.products if p.id == "test.box.1000")
    assert (product.weight.per_length, product.length.per_length) == ("9 kg/m", "text")
    other = next(p for p in cat.products if p.id == "test.box.3000")
    assert other.weight.per_length is None


def test_per_length_needs_text(mutate, tmp_path):
    cat = mutate(tmp_path, (BOX, 'published = "9 kg", source', 'published = "9 kg", per_length = 9, source'))
    assert [(p.id, p.message) for p in cat.problems] == [("test.box.1000", "weight.per_length has the wrong type")]
