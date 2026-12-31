import ast
import dataclasses
import json
import math
import sys
from pathlib import Path

import pytest

from bsd_library import props
from bsd_library.model import SideBrace
from bsd_library.geometry import generate
from bsd_library.props import (INDEX_FILENAME, INDEX_SCHEMA, KEYS, OTHER_KIND_FIELDS, USER_KEYS, build_props, cited_sources,
                               estimated_quantities, is_gear, not_published_names, read_float, read_json, read_str)


def _product(catalog, ident="test.box.3000"):
    return next(p for p in catalog.products if p.id == ident)


def test_single_finish_keeps_placed_properties_with_the_part_number(fixture_catalog):
    product = dataclasses.replace(_product(fixture_catalog), finish="black")
    props = build_props(product, generate(product), "0.1.0")
    assert props["bsd_finish"] == "black"
    assert json.loads(props["bsd_finishes"]) == ["black"]


def test_build_props(fixture_catalog):
    product = _product(fixture_catalog)
    p = build_props(product, generate(product), "0.1.0")
    assert p["bsd_id"] == "test.box.3000" and p["bsd_rev"] == 1 and p["bsd_weight_kg"] == 20.0
    assert (p["bsd_length_mm"], p["bsd_width_mm"], p["bsd_height_mm"]) == pytest.approx((3000.0, 300.0, 300.0))
    assert p["bsd_connection_maker"] == "test" and p["bsd_connection_system"] == "test-plate-300"
    assert p["bsd_finish"] == "natural aluminium" and p["bsd_detail"] == "standard"
    assert json.loads(p["bsd_connections"])[1] == {"name": "end_b", "pos": [3.0, 0.0, 0.0], "dir": [1.0, 0.0, 0.0], "up": [0.0, 0.0, 1.0], "turns": 4}
    assert json.loads(p["bsd_load_doc"])["page"] == "2" and "bsd_power_w" not in p
    assert json.loads(p["bsd_estimated"]) == ["brace_panels", "chord_wall", "frame_layout"]
    assert set(p) <= set(KEYS) and all(isinstance(v, (str, int, float)) for v in p.values())


def test_values_the_record_lacks_are_left_out(fixture_catalog):
    product = _product(fixture_catalog)
    bare = dataclasses.replace(product, weight=None, part_numbers=(),
                               series=dataclasses.replace(product.series, finishes=(), joint_hardware="", load_source=None, load_page=None))
    p = build_props(bare, generate(bare), "0.1.0")
    assert not {"bsd_weight_kg", "bsd_finish", "bsd_joint_hardware", "bsd_load_doc"} & set(p)
    assert p["bsd_finishes"] == "[]" and p["bsd_part_numbers"] == "[]"


def test_no_load_values_in_props():
    assert not any("load" in k and k != "bsd_load_doc" for k in KEYS)


def test_no_key_names_an_allowable_load():
    words = ("load", "swl", "wll", "udl", "capacity", "allowable", "rating", "deflection")
    assert not [k for k in KEYS if k != "bsd_load_doc" and any(word in k.lower() for word in words)]


def test_readers_never_raise():                            # Review Focus 4
    obj = {"bsd_id": "x.y.z", "bsd_weight_kg": "heavy", "bsd_connections": "[{broken", "bsd_symbol": "5"}
    assert is_gear(obj) and read_float(obj, "bsd_weight_kg") is None
    assert read_json(obj, "bsd_connections", []) == [] and read_json(obj, "bsd_symbol", {}) == {}
    assert read_str(obj, "bsd_name") is None and not is_gear({}) and not is_gear({"bsd_id": 7})


def test_the_names_of_the_contract():
    assert (INDEX_FILENAME, INDEX_SCHEMA, USER_KEYS) == ("bsd_index.json", 1, ("bsd_finish", "bsd_detail"))
    assert KEYS == (
        "bsd_id", "bsd_name", "bsd_brand", "bsd_series", "bsd_category", "bsd_kind", "bsd_status", "bsd_rev",
        "bsd_weight_kg", "bsd_power_w", "bsd_length_mm", "bsd_width_mm", "bsd_height_mm", "bsd_finish",
        "bsd_finishes", "bsd_part_numbers", "bsd_estimated", "bsd_not_published", "bsd_not_recorded",
        "bsd_connection_maker",
        "bsd_connection_system", "bsd_connection_system_published", "bsd_joint_hardware", "bsd_connections",
        "bsd_symbol", "bsd_detail", "bsd_sources", "bsd_load_doc", "bsd_library_version")


def test_the_properties_carry_the_record(fixture_catalog):
    product = _product(fixture_catalog)
    gen = generate(product)
    p = build_props(product, gen, "0.1.0")
    texts = {
        "bsd_name": "3 m straight", "bsd_brand": "Test Brand", "bsd_series": "Test Box 300",
        "bsd_category": "truss", "bsd_kind": "straight", "bsd_status": "approved",
        "bsd_connection_system_published": "Plated", "bsd_joint_hardware": "4 bolt sets per joint",
        "bsd_library_version": "0.1.0",
    }
    assert {key: p[key] for key in texts} == texts
    assert json.loads(p["bsd_finishes"]) == ["natural aluminium", "black"]
    assert json.loads(p["bsd_part_numbers"]) == ["TB-3000"]
    assert json.loads(p["bsd_not_published"]) == ["brace_panels"]
    document = {"title": "Test Box 300 data sheet", "edition": "2026-01", "url": "https://example.invalid/test-box-300.pdf"}
    assert json.loads(p["bsd_sources"]) == [{**document, "access": "open", "retrieved": "2026-12-26"}]
    assert json.loads(p["bsd_load_doc"]) == {**document, "page": "2"}
    symbol = [[list(point) for point in line] for line in gen.symbol]
    assert json.loads(p["bsd_symbol"]) == {"unit": "m", "polylines": symbol}


BOX = "truss/test/box.toml"
DS_START = '[[source]]\nkey = "ds"'
DS_END = 'access = "open"                               # open | registration\n'
WEB = ('[[source]]\nkey = "web"\nurl = "https://example.invalid/page"\ntitle = "Page"\n'
       'edition = "2026"\nretrieved = "2026-12-26"\naccess = "open"\n')
CITE_WEB = (BOX, 'weight = { kg = 9.0, published = "9 kg", source = "ds"',
            'weight = { kg = 9.0, published = "9 kg", source = "web"')


def _titles(catalog, ident):
    product = _product(catalog, ident)
    return [s["title"] for s in json.loads(build_props(product, generate(product), "0.1.0")["bsd_sources"])]


def test_a_source_that_nothing_cites_is_carried(mutate, tmp_path):
    catalog = mutate(tmp_path, (BOX, DS_START, f"{WEB}\n{DS_START}"))
    assert _titles(catalog, "test.box.3000") == ["Test Box 300 data sheet", "Page"]  # by key: ds, web


def test_a_source_that_only_another_product_cites_is_carried(mutate, tmp_path):
    catalog = mutate(tmp_path, (BOX, DS_END, f"{DS_END}\n{WEB}"), CITE_WEB)
    assert _titles(catalog, "test.box.3000") == ["Test Box 300 data sheet", "Page"]
    assert _titles(catalog, "test.box.1000") == ["Test Box 300 data sheet", "Page"]


def test_the_source_of_the_load_document_is_cited(mutate, tmp_path):
    cite = (BOX, 'load_document = { source = "ds"', 'load_document = { source = "web"')
    catalog = mutate(tmp_path, (BOX, DS_END, f"{DS_END}\n{WEB}"), cite)
    assert "web" in cited_sources(_product(catalog, "test.box.3000"))


def test_the_order_of_the_sources_in_the_file_does_not_change_the_asset(mutate, tmp_path):
    built = []
    for name, edit in (("first", (BOX, DS_START, f"{WEB}\n{DS_START}")), ("last", (BOX, DS_END, f"{DS_END}\n{WEB}"))):
        product = _product(mutate(tmp_path / name, edit, CITE_WEB), "test.box.1000")
        built.append(build_props(product, generate(product), "0.1.0"))
    assert built[0] == built[1]


def test_cited_sources_are_those_of_the_product_its_series_and_the_load_document(fixture_catalog):
    product = _product(fixture_catalog)
    quantity = lambda key: dataclasses.replace(product.weight, source=key)
    series = dataclasses.replace(product.series, width=quantity("series"), height=None, load_source="load")
    made = dataclasses.replace(product, series=series, length=quantity("length"), weight=quantity("weight"),
                               power=quantity("power"), size={"x": quantity("size")},
                               extent={"+x": quantity("extent")})
    # The series' other quantities cite "ds"; the estimated chord_wall cites nothing.
    assert cited_sources(made) == {"ds", "series", "load", "length", "weight", "power", "size", "extent"}


def test_a_product_with_fields_that_could_not_be_read_cites_what_it_can(fixture_catalog):
    product = _product(fixture_catalog)
    nothing = dict.fromkeys(("width", "height", "chord_od", "chord_wall", "brace_od", "load_source"))
    bare = dataclasses.replace(product, series=dataclasses.replace(product.series, **nothing),
                               length=None, size=None, extent=None, weight=None, power=None)
    assert cited_sources(bare) == set()


def test_a_full_record_gives_every_property_in_order(fixture_catalog):
    product = _product(fixture_catalog)
    powered = dataclasses.replace(product, power=dataclasses.replace(product.weight, value=150.0, unit="W"))
    p = build_props(powered, generate(powered), "0.1.0")
    assert tuple(p) == KEYS and p["bsd_power_w"] == 150.0
    numbers = ("bsd_weight_kg", "bsd_power_w", "bsd_length_mm", "bsd_width_mm", "bsd_height_mm")
    assert type(p["bsd_rev"]) is int and all(type(p[key]) is float for key in numbers)


def test_a_corner_block(fixture_catalog):
    product = _product(fixture_catalog, "test.box.c3")
    p = build_props(product, generate(product), "0.1.0")
    assert (p["bsd_length_mm"], p["bsd_width_mm"], p["bsd_height_mm"]) == pytest.approx((320.0, 310.0, 300.0))
    assert [c["name"] for c in json.loads(p["bsd_connections"])] == ["+x", "-x", "+y"]
    assert json.loads(p["bsd_estimated"]) == ["chord_wall", "extent", "extent_default", "frame_layout"]


def test_sizes_are_rounded_to_a_micrometre(fixture_catalog):
    product = _product(fixture_catalog)
    longer = dataclasses.replace(product, length=dataclasses.replace(product.length, value=1001.0))
    assert build_props(longer, generate(longer), "0.1.0")["bsd_length_mm"] == 1001.0
    # 1.001 m on every axis shows the noise; the second box has figures below a micrometre.
    for hi, mm in (((1.001, 1.001, 1.001), 1001.0), ((0.3000126, 0.3000126, 0.3000126), 300.013)):
        gen = dataclasses.replace(generate(product), expected_lo=(0.0, 0.0, 0.0), expected_hi=hi)
        p = build_props(product, gen, "0.1.0")
        assert (p["bsd_length_mm"], p["bsd_width_mm"], p["bsd_height_mm"]) == (mm, mm, mm)


@pytest.mark.parametrize("name", ["width", "height", "chord_od", "brace_od", "length", "weight", "power"])
def test_every_estimated_quantity_is_named(fixture_catalog, name):
    product = _product(fixture_catalog)
    quantity = dataclasses.replace(product.length, estimated=True)
    if hasattr(product, name):
        changed = dataclasses.replace(product, **{name: quantity})
    else:
        changed = dataclasses.replace(product, series=dataclasses.replace(product.series, **{name: quantity}))
    # The model is the unchanged record's: only the record says what is estimated.
    p = build_props(changed, generate(product), "0.1.0")
    assert json.loads(p["bsd_estimated"]) == sorted(["brace_panels", "chord_wall", "frame_layout", name])


def test_an_estimated_size_is_named(fixture_catalog):
    product = _product(fixture_catalog, "test.box.c3")
    size = {axis: dataclasses.replace(q, estimated=True) for axis, q in product.size.items()}
    changed = dataclasses.replace(product, size=size)
    assert json.loads(build_props(changed, generate(changed), "0.1.0")["bsd_estimated"]).count("size") == 1


def test_not_published_joins_the_series_and_the_product(fixture_catalog):
    product = dataclasses.replace(_product(fixture_catalog), not_published=("power",))
    p = build_props(product, generate(product), "0.1.0")
    assert json.loads(p["bsd_not_published"]) == ["brace_panels", "power"]


def test_not_recorded_is_the_product_s_list(fixture_catalog):
    product = _product(fixture_catalog)
    assert build_props(product, generate(product), "0.1.0")["bsd_not_recorded"] == "[]"
    listed = dataclasses.replace(product, not_recorded=("power", "weight", "power"))
    p = build_props(listed, generate(product), "0.1.0")
    assert json.loads(p["bsd_not_recorded"]) == ["power", "weight"]
    assert json.loads(p["bsd_not_published"]) == ["brace_panels"]
    unread = dataclasses.replace(product, not_recorded=None)
    assert build_props(unread, generate(product), "0.1.0")["bsd_not_recorded"] == "[]"


def test_a_field_named_twice_as_not_published_appears_once(fixture_catalog):
    product = _product(fixture_catalog)
    series = dataclasses.replace(product.series, not_published=("power", "brace_panels"))
    both = dataclasses.replace(product, series=series, not_published=("weight", "power"))
    p = build_props(both, generate(both), "0.1.0")
    assert json.loads(p["bsd_not_published"]) == ["power", "brace_panels", "weight"]


def test_empty_text_is_left_out(fixture_catalog):
    product = _product(fixture_catalog)
    series = dataclasses.replace(product.series, brand="", brand_id="", name="", category="", connection_system="",
                                 connection_system_published="", joint_hardware="")
    blank = dataclasses.replace(product, name="", status="", series=series)
    p = build_props(blank, generate(blank), "")
    gone = {"bsd_name", "bsd_brand", "bsd_series", "bsd_category", "bsd_status", "bsd_connection_maker",
            "bsd_connection_system", "bsd_connection_system_published", "bsd_joint_hardware", "bsd_library_version"}
    assert not gone & set(p)


def test_lists_are_present_when_empty(fixture_catalog):
    product = _product(fixture_catalog)
    series = dataclasses.replace(product.series, chord_wall=None, finishes=(), not_published=(), sources={},
                                 load_source=None, load_page=None)
    empty = dataclasses.replace(product, part_numbers=(), series=series)
    gen = dataclasses.replace(generate(product), connections=(), estimated=())
    p = build_props(empty, gen, "0.1.0")
    lists = ("bsd_finishes", "bsd_part_numbers", "bsd_estimated", "bsd_not_published", "bsd_connections", "bsd_sources")
    assert [p[key] for key in lists] == ["[]"] * len(lists)


def test_a_load_document_without_a_page_keeps_its_shape(fixture_catalog):
    product = _product(fixture_catalog)
    unpaged = dataclasses.replace(product, series=dataclasses.replace(product.series, load_page=None))
    document = json.loads(build_props(unpaged, generate(unpaged), "0.1.0")["bsd_load_doc"])
    assert set(document) == {"title", "edition", "page", "url"} and document["page"] == ""


def test_props_imports_only_the_standard_library():
    """The add-on carries an exact copy of the file and runs without this package."""
    tree = ast.parse(Path(props.__file__).read_text(encoding="utf-8"))
    for node in ast.walk(tree):
        if isinstance(node, ast.If) and ast.unparse(node.test) == "TYPE_CHECKING":
            node.body = []
    imported = []
    for node in ast.walk(tree):
        if isinstance(node, ast.Import):
            imported += [alias.name for alias in node.names]
        elif isinstance(node, ast.ImportFrom):
            imported.append("." * node.level + (node.module or ""))
    assert imported and {name.split(".")[0] for name in imported} <= sys.stdlib_module_names


def test_read_str():
    obj = {"text": "black", "empty": "", "number": 5, "nothing": None, "list": ["black"], "bytes": b"black"}
    assert [read_str(obj, key) for key in obj] == ["black", "", None, None, None, None]


def test_an_empty_or_missing_id_is_not_gear():
    assert not is_gear({"bsd_id": ""}) and not is_gear({"bsd_id": None}) and not is_gear({"bsd_name": "x"})


@pytest.mark.parametrize("value", [0, -3, 20, 12.5, -0.5])
def test_read_float_gives_any_finite_number_as_a_float(value):
    got = read_float({"key": value}, "key")
    assert got == value and type(got) is float


@pytest.mark.parametrize("value", [None, "", "20", True, False, [20.0], {"kg": 20}, math.nan, math.inf, -math.inf,
                                   10**400])
def test_read_float_refuses_what_is_not_a_finite_number(value):
    assert read_float({"key": value}, "key") is None
    assert read_float({}, "key") is None


def test_read_json_gives_back_what_build_props_wrote(fixture_catalog):
    product = _product(fixture_catalog)
    p = build_props(product, generate(product), "0.1.0")
    assert read_json(p, "bsd_part_numbers", []) == ["TB-3000"]
    assert read_json(p, "bsd_load_doc", {})["page"] == "2"


@pytest.mark.parametrize("default", [["default"], {"default": 1}], ids=["list", "dict"])
@pytest.mark.parametrize("value", [None, "", "{", "null", "5", '"text"', "true", 5, 2.5, ["a"], {"a": 1},
                                   "[" * 100_000])
def test_read_json_gives_the_default_for_damage(value, default):
    assert read_json({"key": value}, "key", default) is default
    assert read_json({}, "key", default) is default


def test_read_json_wants_the_type_of_the_default():
    obj = {"list": "[1]", "dict": '{"a": 1}'}
    assert read_json(obj, "list", []) == [1] and read_json(obj, "dict", {}) == {"a": 1}
    assert read_json(obj, "list", {}) == {} and read_json(obj, "dict", []) == []


def test_turns_is_the_fifth_key_of_a_connection_point(fixture_catalog):
    for product in fixture_catalog.products:
        points = json.loads(build_props(product, generate(product), "0.1.0")["bsd_connections"])
        assert points and all(list(point) == ["name", "pos", "dir", "up", "turns"] for point in points)


@pytest.mark.parametrize("name", ["brace_pitch", "brace_wall", "end_plate", "end_plate_bar", "bolt_centres",
                                  "bolt_centres_vertical", "bolt_centres_inner", "bolt_hole", "cross_od",
                                  "bay_top_od", "bay_bottom_od", "diagonal_foot"])
def test_a_new_estimated_size_of_the_series_is_named_and_not_written(fixture_catalog, name):
    product = _product(fixture_catalog)
    quantity = dataclasses.replace(product.series.brace_od, value=40.0)
    cited = dataclasses.replace(product, series=dataclasses.replace(product.series, **{name: quantity}))
    assert set(build_props(cited, generate(cited), "0.1.0")) == set(build_props(product, generate(product), "0.1.0"))
    guessed = dataclasses.replace(quantity, estimated=True)
    changed = dataclasses.replace(product, series=dataclasses.replace(product.series, **{name: guessed}))
    assert name in json.loads(build_props(changed, generate(changed), "0.1.0")["bsd_estimated"])


@pytest.mark.parametrize(("ident", "named"), [("test.box.3000", True), ("test.box.c3", False)])
def test_an_estimated_brace_pitch_is_named_on_a_straight_only(fixture_catalog, ident, named):
    product = _product(fixture_catalog, ident)
    guess = dataclasses.replace(product.series.chord_wall, value=500.0)
    product = dataclasses.replace(product, series=dataclasses.replace(product.series, brace_pitch=guess))
    estimated = json.loads(build_props(product, generate(product), "0.1.0")["bsd_estimated"])
    assert ("brace_pitch" in estimated) is named and "chord_wall" in estimated


@pytest.mark.parametrize(("ident", "names"), [
    ("test.box.3000", ["brace_panels", "panel_nodes", "top_panel_nodes", "panel_run", "diagonal_spans", "top_spans",
                       "plan_spans", "side_offsets", "cross_positions", "cross_faces",
                       "opposed_panel_offset", "opposite_spans", "section_directions", "receiver_outer_profile",
                       "receiver_inner_profile", "pin_layout", "end_fitting", "bend_radius", "end_bend",
                       "length", "chord_wall", "weight", "power", "cross_tubes", "first_diagonal", "first_top_diagonal"]),
    ("test.box.c3", ["size", "extent", "ways", "chord_wall", "weight", "power"]),
])
def test_a_series_name_that_the_kind_cannot_hold_is_left_out(fixture_catalog, ident, names):
    product = _product(fixture_catalog, ident)
    listed = ("brace_panels", "panel_nodes", "top_panel_nodes", "panel_run", "diagonal_spans", "top_spans",
              "plan_spans", "side_offsets", "cross_positions", "cross_faces",
              "section_directions", "opposed_panel_offset", "opposite_spans", "receiver_outer_profile",
              "receiver_inner_profile", "pin_layout", "end_fitting", "bend_radius", "end_bend",
              "size", "extent", "ways", "length", "chord_wall", "weight", "cross_tubes", "first_diagonal",
              "first_top_diagonal")
    series = dataclasses.replace(product.series, not_published=listed)
    # The product's own names are its own to list, and a name the series lists too appears once.
    own = dataclasses.replace(product, series=series, not_published=("power", "weight"))
    expected = [name for name in listed if name in names] + ["power"]
    assert not_published_names(own) == expected
    assert json.loads(build_props(own, generate(product), "0.1.0")["bsd_not_published"]) == expected


def test_a_products_own_name_stays_whatever_its_kind(fixture_catalog):
    product = dataclasses.replace(_product(fixture_catalog, "test.box.c3"), not_published=("length",))
    series = dataclasses.replace(product.series, not_published=())
    assert not_published_names(dataclasses.replace(product, series=series)) == ["length"]


def test_not_published_names_of_lists_that_could_not_be_read(fixture_catalog):
    product = _product(fixture_catalog)
    series = dataclasses.replace(product.series, not_published=None)
    assert not_published_names(dataclasses.replace(product, series=series, not_published=None, kind=None)) == []


def test_the_fields_of_one_kind():
    assert OTHER_KIND_FIELDS == {"straight": ("ways", "size", "extent", "through", "side_braces"),
                                 "junction": ("length", "brace_panels", "panel_nodes", "top_panel_nodes", "panel_run",
                                              "opposed_panel_offset", "opposite_spans", "diagonal_spans", "top_spans",
                                              "bottom_spans", "internal_frames", "castors", "castor_diameter",
                                              "castor_tie_wall", "castor_stud_height", "castor_trail", "rolling_height", "frame_cutback",
                                              "second_section_brace_od", "omit_gussets",
                                              "leg_bore", "leg_front", "leg_rear",
                                              "plate_corner_cut", "plate_edge_radius", "bolt_edge_radius",
                                              "bolt_edge_bevel", "plate_return_radius",
                                              "corner_plate_offset", "corner_plate_radius", "corner_plate_gap",
                                              "plan_spans", "side_offsets",
                                              "diagonal_directions", "cross_positions", "cross_faces", "rail_starts", "rail_counts",
                                              "diagonal_cut", "first_diagonal", "first_top_diagonal",
                                              "frame_centres", "section_braces", "first_section_brace", "section_directions",
                                              "end_fitting", "insert_cap_offset", "insert_cap_diameter", "insert_cap_layout",
                                              "insert_cap_inner_diameter", "insert_cap_slot_angle", "insert_cap_bevel_angle",
                                              "insert_pin_hole", "insert_pin_shank",
                                              "side_hole_diameter", "side_hole_inset", "side_hole_pitch",
                                              "side_hole_last_pitch", "side_hole_bore", "bend_radius", "end_bend")}


@pytest.mark.parametrize(("ident", "named"), [("test.box.3000", True), ("test.box.c3", False)])
def test_a_not_published_brace_pitch_of_the_series_is_named_on_a_straight_only(fixture_catalog, ident, named):
    product = _product(fixture_catalog, ident)
    series = dataclasses.replace(product.series, not_published=("brace_pitch",))
    product = dataclasses.replace(product, series=series)
    assert ("brace_pitch" in not_published_names(product)) is named
    written = json.loads(build_props(product, generate(product), "0.1.0")["bsd_not_published"])
    assert ("brace_pitch" in written) is named


def test_the_estimates_and_sources_of_a_plate_are_written(fixture_catalog):
    product = _product(fixture_catalog)
    guess = dataclasses.replace(product.series.chord_wall, value=16.0)
    other = dataclasses.replace(next(iter(product.series.sources.values())), key="holes", title="Hole sheet")
    cited = dataclasses.replace(product.series.brace_od, value=180.0, source="holes")
    for ident in ("test.box.3000", "test.box.c3"):
        record = _product(fixture_catalog, ident)
        series = dataclasses.replace(record.series, end_plate=guess, end_plate_bars="sides",
                                     end_plate_bar=dataclasses.replace(guess, value=80.0), end_plate_recess=guess,
                                     bolt_hole=guess, bolt_centres=cited,
                                     sources={**record.series.sources, "holes": other})
        record = dataclasses.replace(record, series=series)
        props = build_props(record, generate(record), "0.1.0")
        assert {"end_plate_bar", "end_plate_recess", "bolt_hole"} <= set(json.loads(props["bsd_estimated"]))
        assert "Hole sheet" in [source["title"] for source in json.loads(props["bsd_sources"])]
        assert "holes" in cited_sources(record)


@pytest.mark.parametrize("ident", ["test.box.3000", "test.box.c3"])
@pytest.mark.parametrize("sizes,setting", [
    ({"end_plate_return_height", "bolt_centres_vertical", "end_frame_setback", "end_frame_wall", "end_frame_cut",
      "end_insert_bore", "end_insert_depth", "end_insert_lip", "end_insert_clearance"}, "cross_tubes"),
    ({"receiver_length", "receiver_od", "receiver_bore", "pin_offset", "pin_hole", "pin_exit"}, "receiver_rings"),
    ({"insert_cap_offset", "insert_cap_diameter"}, "insert_cap_layout"),
])
def test_receiver_facts_apply_to_straights_only(fixture_catalog, ident, sizes, setting):
    product = _product(fixture_catalog, ident)
    names = sizes | {setting}
    guessed = dataclasses.replace(product.series, **dict.fromkeys(sizes, product.series.chord_wall))
    listed = dataclasses.replace(product.series, not_published=tuple(names))
    props = build_props(dataclasses.replace(product, series=guessed), generate(product), "0.1.0")
    assert sizes.intersection(json.loads(props["bsd_estimated"])) == (sizes if product.kind == "straight" else set())
    assert set(not_published_names(dataclasses.replace(product, series=listed))) == (
        names if product.kind == "straight" else set())


CUT_PLATES = ("end_plate_inset", "end_plate_height", "end_plate_chamfer", "end_plate_return", "end_frame_depth",
              "end_frame_width")
BLOCK_FIGURES = ("block_frame_depth", "block_frame_width", "block_end_chamfer")


def _cut(product, **figures):
    """`product` of a series with chamfered plates, each figure of it an estimate."""
    guess = dataclasses.replace(product.series.chord_wall, value=40.0)
    series = dataclasses.replace(product.series, end_plate_bars="sides", end_frame_alignment="outside",
                                 **dict.fromkeys(CUT_PLATES, guess), **dict.fromkeys(figures, guess))
    return dataclasses.replace(product, series=series)


@pytest.mark.parametrize("ident", ["test.box.3000", "test.box.c3"])
def test_the_facts_of_cut_plates_count_for_straights_and_blocks(fixture_catalog, ident):
    product = _cut(_product(fixture_catalog, ident))
    assert set(CUT_PLATES) <= estimated_quantities(product)
    listed = dataclasses.replace(product.series, not_published=(*CUT_PLATES, "end_frame_alignment"))
    listed = dataclasses.replace(product, series=listed)
    assert set(not_published_names(listed)) == {*CUT_PLATES, "end_frame_alignment"}


@pytest.mark.parametrize(("ident", "block"), [("test.box.3000", False), ("test.box.c3", True)])
def test_a_block_with_frames_of_its_own_leaves_the_straights_frames_out(fixture_catalog, ident, block):
    product = _cut(_product(fixture_catalog, ident), **dict.fromkeys(BLOCK_FIGURES))
    named = estimated_quantities(product)
    assert set(BLOCK_FIGURES) & named == (set(BLOCK_FIGURES) if block else set())
    frames = {"end_frame_depth", "end_frame_width"}
    assert frames & named == (set() if block else frames)
    assert "end_plate_chamfer" in named
    listed = dataclasses.replace(product.series, not_published=(*BLOCK_FIGURES, *frames))
    assert set(not_published_names(dataclasses.replace(product, series=listed))) == (
        set(BLOCK_FIGURES) if block else frames)


def test_the_braces_of_a_block_are_named_among_its_estimates(fixture_catalog):
    product = _product(fixture_catalog, "test.box.c3")
    braced = dataclasses.replace(product, through="x", side_braces=(SideBrace("+y", 50.0, -50.0),))
    series = dataclasses.replace(product.series, end_plate=product.series.brace_od, end_plate_bars="corners",
                                 end_plate_bar=dataclasses.replace(product.series.brace_od, value=140.0))
    braced = dataclasses.replace(braced, series=series)
    assert "side_braces" in json.loads(build_props(braced, generate(braced), "0.1.0")["bsd_estimated"])


@pytest.mark.parametrize(("ident", "named"), [("test.box.3000", True), ("test.box.c3", False)])
def test_cross_od_is_a_fact_of_straights_alone(fixture_catalog, ident, named):
    product = _product(fixture_catalog, ident)
    guess = dataclasses.replace(product.series.chord_wall, value=40.0)
    estimated = dataclasses.replace(product, series=dataclasses.replace(product.series, cross_od=guess))
    written = json.loads(build_props(estimated, generate(estimated), "0.1.0")["bsd_estimated"])
    assert ("cross_od" in written) is named
    listed = dataclasses.replace(product, series=dataclasses.replace(product.series, not_published=("cross_od",)))
    assert ("cross_od" in not_published_names(listed)) is named


@pytest.mark.parametrize(("ident", "named"), [("test.box.3000", True), ("test.box.c3", False)])
@pytest.mark.parametrize("name", ["diagonal_run", "brace_inset", "frame_inset", "chord_pitch",
                                  "frame_post_inset", "section_brace_span", "cross_wall",
                                  "centre_frame_setback", "section_brace_rise", "frame_edge_radius", *props.FRAME_PLATE_SIZES, *props.GUSSET_SIZES,
                                  *props.FORK_SIZES, *props.STACK_SIZES, *props.PLAN_BRACE_SIZES])
def test_panel_sizes_are_facts_of_straights_alone(fixture_catalog, ident, named, name):
    product = _product(fixture_catalog, ident)
    guess = dataclasses.replace(product.series.chord_wall, value=250.0)
    estimated = dataclasses.replace(product, series=dataclasses.replace(product.series, **{name: guess}))
    written = json.loads(build_props(estimated, generate(product), "0.1.0")["bsd_estimated"])
    assert (name in written) is named
    listed = dataclasses.replace(product, series=dataclasses.replace(product.series, not_published=(name,)))
    assert (name in not_published_names(listed)) is named


def test_bend_radius_estimate_is_named_only_on_its_product(fixture_catalog):
    product = _product(fixture_catalog)
    radius = dataclasses.replace(product.series.chord_wall, value=19.4)
    changed = dataclasses.replace(product, bend_radius=radius)
    assert props.estimated_quantities(changed) == props.estimated_quantities(product) | {"bend_radius"}


def test_end_fitting_uses_the_product_estimates_and_cites_its_drawing(fixture_catalog):
    product = _product(fixture_catalog)
    drawing = dataclasses.replace(product.series.sources["ds"], key="fit", title="Short fitting")
    series = dataclasses.replace(product.series, sources={**product.series.sources, "fit": drawing})
    sizes = {"frame_inset", "receiver_length", "receiver_od", "receiver_bore", "pin_offset", "pin_hole", "pin_exit"}
    fitting = dict.fromkeys(sizes, dataclasses.replace(series.chord_wall, source="fit"))
    fitting["chord_wall"] = dataclasses.replace(series.chord_wall, published="3 mm", estimated=False, source="ds")
    record = dataclasses.replace(product, series=series, end_fitting=fitting)
    values = build_props(record, generate(product), "0.1.0")
    estimates = set(json.loads(values["bsd_estimated"]))
    assert sizes <= estimates and "chord_wall" not in estimates
    assert "Short fitting" in [s["title"] for s in json.loads(values["bsd_sources"])]


@pytest.mark.parametrize("slotted", [False, True])
def test_insert_cap_estimates_and_source_follow_the_model(fixture_catalog, slotted):
    product = _product(fixture_catalog, "test.boxb.2000")
    series = product.series
    drawing = dataclasses.replace(series.sources["ds"], key="caps", title="Insert detail")
    sizes = dict(receiver_length=80, receiver_od=46, receiver_bore=36, pin_offset=48, pin_hole=9, pin_exit=7,
                 frame_inset=100, insert_cap_offset=154, insert_cap_diameter=16)
    figures = {key: dataclasses.replace(series.chord_wall, value=mm, source="caps" if key.startswith("insert_cap") else "ds")
               for key, mm in sizes.items()}
    if slotted:
        product = dataclasses.replace(product, insert_cap_offset=figures.pop("insert_cap_offset"),
                                      insert_cap_diameter=figures.pop("insert_cap_diameter"),
                                      insert_cap_inner_diameter=dataclasses.replace(series.chord_wall, value=6.5),
                                      insert_cap_slot_angle=12.5, insert_cap_bevel_angle=18)
    series = dataclasses.replace(series, sources={**series.sources, "caps": drawing}, receiver_rings=1, **figures)
    product = dataclasses.replace(product, series=series, insert_cap_layout="negative-y-vertical")
    values = build_props(product, generate(product), "0.1.0")
    expected = {"insert_cap_diameter", "insert_cap_offset", "insert_cap_layout"}
    if slotted:
        expected.update(("insert_cap_inner_diameter", "insert_cap_slot_angle", "insert_cap_bevel_angle"))
    assert {name for name in json.loads(values["bsd_estimated"]) if name.startswith("insert_cap_")} == expected
    assert "Insert detail" in [source["title"] for source in json.loads(values["bsd_sources"])]


def test_castor_estimates_and_published_height_are_separate(fixture_catalog):
    product = _product(fixture_catalog, "test.boxb.2000")
    measured = dataclasses.replace(product.series.chord_wall, value=73)
    changed = dataclasses.replace(product, castor_diameter=measured, frame_cutback=measured,
                                  castor_tie_wall=dataclasses.replace(measured, value=3.6),
                                  rolling_height=product.series.height)
    assert props.estimated_quantities(changed) == props.estimated_quantities(product) | {
        "castor_diameter", "castor_tie_wall", "frame_cutback"}


def test_insert_pin_sizes_are_estimated_only_on_the_pierced_straight(fixture_catalog):
    product = _product(fixture_catalog, "test.boxb.2000")
    hole = dataclasses.replace(product.series.chord_wall, value=13)
    changed = dataclasses.replace(product, insert_pin_hole=hole, insert_pin_shank=dataclasses.replace(hole, value=12))
    assert props.estimated_quantities(changed) == props.estimated_quantities(product) | {
        "insert_pin_hole", "insert_pin_shank"}


def test_panel_nodes_are_named_as_estimated_only_when_given(fixture_catalog):
    record = _product(fixture_catalog)
    series = dataclasses.replace(record.series, diagonal_faces="all-opposed")
    product = dataclasses.replace(record, series=series, brace_panels=2)
    for nodes in ((), (35.0, 975.0, 2950.5)):
        record = dataclasses.replace(product, panel_nodes=nodes, panel_run=900.0 if nodes else None,
                                     opposed_panel_offset=0.0 if nodes else None)
        written = json.loads(build_props(record, generate(record), "0.1.0")["bsd_estimated"])
        assert ("panel_nodes" in written) is bool(nodes)
        assert ("panel_run" in written) is bool(nodes)
        assert ("opposed_panel_offset" in written) is bool(nodes)


def test_braces_inside_the_truss_are_named_as_estimated(fixture_catalog):
    product = _product(fixture_catalog)
    for places, named in (((1000.0,), True), ((), False)):
        record = dataclasses.replace(product, section_braces=places)
        written = json.loads(build_props(record, generate(record), "0.1.0")["bsd_estimated"])
        assert ("section_braces" in written) is named


@pytest.mark.parametrize("name", ["bay_top_od", "bay_bottom_od", "diagonal_foot"])
@pytest.mark.parametrize(("ident", "named"), [("test.box.3000", True), ("test.box.c3", False)])
def test_the_sizes_of_a_bay_are_facts_of_straights_alone(fixture_catalog, ident, named, name):
    product = _product(fixture_catalog, ident)
    guess = dataclasses.replace(product.series.chord_wall, value=40.0)
    estimated = dataclasses.replace(product, series=dataclasses.replace(product.series, **{name: guess}))
    written = json.loads(build_props(estimated, generate(estimated), "0.1.0")["bsd_estimated"])
    assert (name in written) is named
    listed = dataclasses.replace(product, series=dataclasses.replace(product.series, not_published=(name,)))
    assert (name in not_published_names(listed)) is named


@pytest.mark.parametrize("ident", ["test.box.3000", "test.box.c3"])
def test_the_inner_bolt_holes_are_a_fact_of_both_kinds(fixture_catalog, ident):
    product = _product(fixture_catalog, ident)
    guess = dataclasses.replace(product.series.chord_wall, value=140.0)
    estimated = dataclasses.replace(product, series=dataclasses.replace(product.series, bolt_centres_inner=guess))
    assert "bolt_centres_inner" in json.loads(build_props(estimated, generate(estimated), "0.1.0")["bsd_estimated"])
    series = dataclasses.replace(product.series, not_published=("bolt_centres_inner",))
    listed = dataclasses.replace(product, series=series)
    assert "bolt_centres_inner" in not_published_names(listed)


@pytest.mark.parametrize("ident", ["test.box.3000", "test.box.c3"])
def test_the_depth_of_the_strips_behind_corner_parts_is_a_fact_of_blocks_too(fixture_catalog, ident):
    product = _product(fixture_catalog, ident)
    guess = dataclasses.replace(product.series.chord_wall, value=20.0)
    for bars, straights_only in (("corners", False), ("sides", True)):
        series = dataclasses.replace(product.series, end_plate_bars=bars, end_plate_return=guess,
                                     end_plate=guess, end_plate_bar=dataclasses.replace(guess, value=140.0),
                                     end_plate_recess=None if bars == "corners" else guess)
        named = not straights_only or product.kind == "straight"
        record = dataclasses.replace(product, series=series)
        assert ("end_plate_return" in estimated_quantities(record)) is named
        listed = dataclasses.replace(series, end_plate_return=None, not_published=("end_plate_return",))
        assert ("end_plate_return" in not_published_names(dataclasses.replace(product, series=listed))) is named


def test_estimated_front_plate_dimensions_are_written_for_one_length(fixture_catalog):
    product = _product(fixture_catalog, "test.boxb.2000")
    guess = product.series.chord_wall
    rounded = dataclasses.replace(product, plate_corner_cut=dataclasses.replace(guess, value=56),
                                  plate_edge_radius=dataclasses.replace(guess, value=2),
                                  bolt_edge_radius=dataclasses.replace(guess, value=1),
                                  bolt_edge_bevel=dataclasses.replace(guess, value=2),
                                  plate_return_radius=dataclasses.replace(guess, value=3),
                                  corner_plate_offset=dataclasses.replace(guess, value=28),
                                  corner_plate_radius=dataclasses.replace(guess, value=4),
                                  corner_plate_gap=dataclasses.replace(guess, value=8))
    model = generate(product)
    original = build_props(product, model, "0.1.0")
    written = build_props(rounded, model, "0.1.0")
    assert set(json.loads(written["bsd_estimated"])) - set(json.loads(original["bsd_estimated"])) == {
        "plate_corner_cut", "plate_edge_radius", "bolt_edge_radius",
        "bolt_edge_bevel", "plate_return_radius", "corner_plate_offset", "corner_plate_radius", "corner_plate_gap"}


@pytest.mark.parametrize(("places", "named"), [((1500.0,), True), ((), False)])
def test_the_places_of_ties_are_an_estimate_only_where_there_are_ties(fixture_catalog, places, named):
    product = _product(fixture_catalog)
    guess = dataclasses.replace(product.series.chord_wall, value=20.0)
    series = dataclasses.replace(product.series, intermediate_post_od=guess)
    record = dataclasses.replace(product, series=series, cross_positions=places)
    written = json.loads(build_props(record, generate(record), "0.1.0")["bsd_estimated"])
    assert ("cross_positions" in written, "intermediate_post_od" in written) == (named, named)
    assert ("intermediate_post_od" in estimated_quantities(record)) is named
