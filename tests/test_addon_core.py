"""The add-on's parts that need no Blender."""

import ast
import json
import subprocess
import sys
import tomllib
from pathlib import Path
from types import SimpleNamespace

import pytest

from bsd_gear.core.index import best_entry, differs, load_index
from bsd_gear.core.inspector import Row, inspector_rows
from bsd_gear.core.props import KEYS
from bsd_gear.core.summary import RIGGING_NOTE, Summary, format_number, format_power, format_weight, summarise

ADDON = Path("addon/bsd_gear")


def test_props_copy_is_identical():
    assert Path("addon/bsd_gear/core/props.py").read_bytes() == Path("src/bsd_library/props.py").read_bytes()


def test_core_imports_without_bpy():
    code = ("import sys; sys.path.insert(0, 'addon'); import bsd_gear.core.summary, bsd_gear.core.inspector, "
            "bsd_gear.core.index, bsd_gear.core.props; assert 'bpy' not in sys.modules")
    subprocess.run([sys.executable, "-c", code], check=True)


def test_summary_totals_and_survives_bad_data():           # Review Focus 1 and 4
    objs = [{"bsd_id": "a.b.c", "bsd_weight_kg": 20.0, "bsd_power_w": 100.0},
            {"bsd_id": "a.b.c", "bsd_weight_kg": 20.0},
            {"bsd_id": "a.b.d", "bsd_weight_kg": "heavy"},
            {}, {"name": "Camera"}]
    s = summarise(objs)
    assert (s.count, s.other, s.weight_kg, s.power_w, s.without_weight, s.uncounted) == (3, 2, 40.0, 100.0, 1, 0)


def test_summary_totals_are_the_same_in_either_order():
    pieces = [{"bsd_id": "test.box.a", "bsd_weight_kg": 1.1, "bsd_power_w": 2.0},
              {"bsd_id": "test.box.b", "bsd_weight_kg": 2.1, "bsd_power_w": 3.1},
              {"bsd_id": "test.box.c", "bsd_weight_kg": 3.115, "bsd_power_w": 1.05}]
    forward = summarise(pieces)
    assert forward == summarise(reversed(pieces))
    assert (forward.weight_kg, forward.power_w) == (6.315, 6.15)


def test_inspector_rows_survive_bad_data():                # Review Focus 4
    rows = inspector_rows({"bsd_id": "a.b.c", "bsd_weight_kg": "heavy", "bsd_sources": "[{broken", "bsd_part_numbers": "[]"}, None, True)
    assert any(r.label == "Weight" and r.value == "unreadable" and r.alert for r in rows)
    assert any(r.label == "Source" and r.value == "unreadable" for r in rows)
    assert any(r.label == "Notice" and r.value == "Not found in an installed library" for r in rows)
    assert not any(r.label in ("Part numbers", "Power", "Finish") for r in rows)


def test_inspector_flags_status_revision_and_lock():       # Review Focus 3 and 4
    obj = {"bsd_id": "a.b.c", "bsd_rev": 2, "bsd_status": "draft"}
    alerts = [r.value for r in inspector_rows(obj, {"rev": 3}, False) if r.alert]
    assert {"draft", "Library has revision 3: run Refresh", "Linked: cannot be changed"} <= set(alerts)
    older = [r.value for r in inspector_rows(obj, {"rev": 1}, True) if r.alert]
    assert "Installed library is older (revision 1)" in older and not any("run Refresh" in v for v in older)


def test_inspector_survives_a_damaged_revision():          # Review Focus 4
    rows = inspector_rows({"bsd_id": "a.b.c", "bsd_rev": "one"}, {"rev": 1}, True)
    assert any(r.label == "Revision" and r.value == "unreadable" and r.alert for r in rows)
    assert any(r.label == "Notice" and r.value == "Library has revision 1: run Refresh" for r in rows)


def test_load_index_never_raises(tmp_path):
    f = tmp_path / "bsd_index.json"
    assert load_index(f) is None
    f.write_text("{broken"); assert load_index(f) is None
    f.write_text('{"schema": 99}'); assert load_index(f) is None


def test_load_index_compares_the_schema_number(tmp_path):
    f = tmp_path / "bsd_index.json"
    f.write_text('{"schema": 99, "products": {}}')
    assert load_index(f) is None
    f.write_text('{"schema": 1, "products": {}}')
    assert load_index(f) == {"schema": 1, "products": {}}


def test_manifest():
    assert tomllib.loads((ADDON / "blender_manifest.toml").read_text(encoding="utf-8")) == {
        "schema_version": "1.0.0",
        "id": "bsd_gear",
        "version": "0.1.0",
        "name": "BlenderShowDesign Gear",
        "tagline": "Inspect, connect and total live-event gear from the open library",
        "maintainer": "BlenderShowDesign contributors",
        "copyright": ["2026 BlenderShowDesign contributors"],
        "type": "add-on",
        "blender_version_min": "5.2.0",
        "license": ["SPDX:GPL-3.0-or-later"],
        "tags": ["Object", "Scene"],
        "permissions": {"files": "Read the installed gear library"},
    }


def test_imports_inside_the_addon_are_relative():
    outside = set(sys.stdlib_module_names) | {"bpy", "mathutils"}
    for path in ADDON.rglob("*.py"):
        # The exact copy names the build side's types for a type checker only.
        if path.name == "props.py":
            continue
        for node in ast.walk(ast.parse(path.read_text(encoding="utf-8"))):
            if isinstance(node, ast.Import):
                names = [alias.name for alias in node.names]
            elif isinstance(node, ast.ImportFrom) and node.level == 0:
                names = [node.module]
            else:
                continue
            assert {name.split(".")[0] for name in names} <= outside, f"{path}: {names}"


def test_bpy_is_imported_only_inside_register():
    tree = ast.parse((ADDON / "__init__.py").read_text(encoding="utf-8"))
    assert not any(isinstance(node, (ast.Import, ast.ImportFrom)) for node in tree.body)


@pytest.mark.parametrize("value, decimals, text", [
    (314.45, 1, "314.5"), (8.165, 2, "8.17"), (2.5, 0, "3"), (3.5, 0, "4"), (0.125, 2, "0.13"),
    (314.449, 1, "314.4"), (100.0, 0, "100"), (20, 2, "20"), (0.0, 0, "0"),
])
def test_halves_are_rounded_up(value, decimals, text):
    assert format_number(value, decimals) == text


def test_halves_are_rounded_up_in_every_quantity():
    assert format_weight(8.165) == "8.17 kg (18.0 lb)" and format_power(2.25) == "2.3 W"
    # 0.25 lb, as near as a float comes to it from above.
    assert format_weight(0.11339809256635167) == "0.11 kg (0.3 lb)"
    rows = inspector_rows({"bsd_length_mm": 314.45, "bsd_width_mm": 2.25, "bsd_height_mm": 1.05}, None, True)
    assert rows[0] == Row("Size", "314.5 × 2.3 × 1.1 mm")


@pytest.mark.parametrize("value", [1e300, 1.7976931348623157e308, float("inf"), 5e-324])
def test_a_number_of_any_size_can_be_written(value):               # Review Focus 4: edited by hand
    assert format_weight(value).endswith(" lb)") and format_number(value, 1)


def test_number_formats():
    assert format_number(20.0, 2) == "20" and format_number(20.50, 2) == "20.5" and format_number(1.234, 2) == "1.23"
    assert format_number(100.0, 1) == "100" and format_number(0.0, 1) == "0" and format_number(2.25001, 1) == "2.3"
    assert format_weight(20.0) == "20 kg (44.1 lb)" and format_weight(0.0) == "0 kg (0.0 lb)"
    assert format_power(1250.0) == "1250 W" and format_power(12.34) == "12.3 W"


FULL = {
    "bsd_id": "test.box.3000",
    "bsd_name": "3 m straight",
    "bsd_brand": "Test Brand",
    "bsd_series": "Test Box 300",
    "bsd_rev": 1,
    "bsd_status": "approved",
    "bsd_part_numbers": '["TB-1", "TB-2"]',
    "bsd_length_mm": 3000.0,
    "bsd_width_mm": 300.0,
    "bsd_height_mm": 290.55,
    "bsd_weight_kg": 20.0,
    "bsd_power_w": 100,
    "bsd_finish": "black",
    "bsd_finishes": '["black"]',
    "bsd_connection_maker": "test",
    "bsd_connection_system": "test-plate-300",
    "bsd_joint_hardware": "4 bolt sets per joint",
    "bsd_estimated": '["chord_wall"]',
    "bsd_not_published": '["brace_panels"]',
    "bsd_sources": json.dumps([
        {"title": "Sheet A", "edition": "2026-01", "url": "https://example.invalid/a.pdf"},
        {"title": "Sheet B", "edition": "2026-02", "url": "http://example.invalid/b.pdf"},
        {"title": "Sheet C", "edition": "2026-03", "url": "file:///etc/passwd"},
    ]),
    "bsd_load_doc": json.dumps(
        {"title": "Loads", "edition": "2", "page": "4", "url": "https://example.invalid/l.pdf"}),
}


def test_inspector_rows_of_a_complete_object():
    assert inspector_rows(FULL, {"rev": 1}, True) == [
        Row("Name", "3 m straight"),
        Row("Brand", "Test Brand"),
        Row("Series", "Test Box 300"),
        Row("ID", "test.box.3000"),
        Row("Revision", "1"),
        Row("Record status", "approved"),
        Row("Part numbers", "TB-1, TB-2"),
        Row("Size", "3000 × 300 × 290.6 mm"),
        Row("Weight", "20 kg (44.1 lb)"),
        Row("Power", "100 W"),
        Row("Finish", "black"),
        Row("Connection", "test / test-plate-300"),
        Row("Joint hardware", "4 bolt sets per joint"),
        Row("Estimated", "chord_wall"),
        Row("Not published", "brace_panels"),
        Row("Source", "Sheet A, 2026-01", url="https://example.invalid/a.pdf"),
        Row("Source", "Sheet B, 2026-02", url="http://example.invalid/b.pdf"),
        Row("Source", "Sheet C, 2026-03"),
        Row("Load document", "Loads, 2, page 4", url="https://example.invalid/l.pdf"),
    ]


def test_the_inspector_shows_what_is_published_but_not_recorded_after_what_is_not_published():
    rows = inspector_rows(FULL | {"bsd_not_recorded": '["size", "power"]'}, {"rev": 1}, True)
    after = rows.index(Row("Not published", "brace_panels")) + 1
    assert rows[after] == Row("Not recorded", "size, power")


@pytest.mark.parametrize("held", [{}, {"bsd_not_recorded": ""}, {"bsd_not_recorded": "[]"}])
def test_a_piece_with_nothing_listed_as_not_recorded_has_no_row(held):
    assert not any(row.label == "Not recorded" for row in inspector_rows(FULL | held, {"rev": 1}, True))


# Half of a surrogate pair, as a name of a connection point.
CUT_NAME = "\ud800"


def _points(*names):
    point = {"pos": [0, 0, 0], "dir": [1, 0, 0], "up": [0, 0, 1], "turns": 4}
    return json.dumps([{**point, "name": name} for name in names])


@pytest.mark.parametrize("names", [("+x", "-y"), ("end_a", "end_b")])
def test_the_inspector_lists_the_connection_points(names):
    rows = inspector_rows(FULL | {"bsd_connections": _points(*names)}, {"rev": 1}, True)
    after = rows.index(Row("Connection", "test / test-plate-300")) + 1
    assert rows[after] == Row("Connections", ", ".join(names))
    assert rows[after + 1].label == "Joint hardware"


def test_connection_points_are_listed_without_a_maker_or_a_system():
    assert Row("Connections", "+x") in inspector_rows({"bsd_connections": _points("+x")}, None, True)


@pytest.mark.parametrize("value", [None, "", "[]"])
def test_no_connection_points_give_no_row(value):
    assert not any(row.label == "Connections" for row in inspector_rows({"bsd_connections": value}, None, True))


@pytest.mark.parametrize("value", [
    "[{broken", "{}", "5", "[1]", '[{"name": "end_a"}]', json.dumps([{"name": CUT_NAME}]), 5, ["end_a"],
])
def test_connection_points_that_cannot_be_read(value):
    rows = inspector_rows({"bsd_connections": value}, None, True)
    assert [r for r in rows if r.label == "Connections"] == [Row("Connections", "unreadable", True)]


def test_load_document_without_a_page_or_a_web_address():
    obj = {"bsd_load_doc": json.dumps({"title": "Loads", "edition": "2", "page": "", "url": "ftp://x"})}
    assert inspector_rows(obj, {"rev": 0}, True)[0] == Row("Load document", "Loads, 2")


def test_notices_come_last_in_order():
    rows = inspector_rows({"bsd_name": "x"}, None, False)
    assert rows[1:] == [Row("Notice", "Linked: cannot be changed", True),
                        Row("Notice", "Not found in an installed library", True)]
    assert inspector_rows({}, {"rev": 2}, True) == [Row("Notice", "Library has revision 2: run Refresh", True)]


@pytest.mark.parametrize("rev", [True, 1.0, "1", None])
def test_a_revision_that_is_no_whole_number_is_lower(rev):
    obj = {} if rev is None else {"bsd_rev": rev}
    assert Row("Notice", "Library has revision 0: run Refresh", True) in inspector_rows(obj, {"rev": 0}, True)


def test_absent_and_empty_values_are_left_out():
    empty = {key: "" for key in KEYS}
    lists = {key: "[]" for key in ("bsd_part_numbers", "bsd_estimated", "bsd_not_published", "bsd_sources")}
    for obj in ({}, empty, lists, dict.fromkeys(KEYS)):
        assert inspector_rows(obj, {"rev": 0}, True) in ([], [Row("Notice", "Library has revision 0: run Refresh", True)])
    assert inspector_rows({"bsd_connection_maker": "test"}, None, True)[:-1] == []


@pytest.mark.parametrize("value", [-5, 0, -0.5, float("nan"), float("inf"), True, "20"])
@pytest.mark.parametrize("label, key", [("Weight", "bsd_weight_kg"), ("Power", "bsd_power_w"),
                                        ("Size", "bsd_width_mm")])
def test_a_number_not_above_zero_is_unreadable(label, key, value):
    obj = {"bsd_length_mm": 1.0, "bsd_width_mm": 1.0, "bsd_height_mm": 1.0, key: value}
    assert Row(label, "unreadable", True) in inspector_rows(obj, {"rev": 0}, True)


def test_a_size_with_a_side_missing_is_unreadable():
    assert inspector_rows({"bsd_length_mm": 1.0}, None, True)[0] == Row("Size", "unreadable", True)


@pytest.mark.parametrize("label, key, text", [
    ("Source", "bsd_sources", "[1]"),
    ("Source", "bsd_sources", '[{"title": 5, "edition": "1"}]'),
    ("Source", "bsd_sources", '[{"title": "a"}]'),
    ("Source", "bsd_sources", '[{"title": "a", "edition": "1"}, null]'),
    ("Source", "bsd_sources", '{"title": "a"}'),
    ("Part numbers", "bsd_part_numbers", "[1, null]"),
    ("Estimated", "bsd_estimated", '["a", 2]'),
    ("Not published", "bsd_not_published", "null"),
    ("Not recorded", "bsd_not_recorded", "[1]"),
    ("Finish", "bsd_finishes", "[3]"),
    ("Finish", "bsd_finishes", "{broken"),
    ("Load document", "bsd_load_doc", '{"title": 5}'),
    ("Load document", "bsd_load_doc", '{"title": "a", "edition": "1", "page": 2}'),
    ("Load document", "bsd_load_doc", "[]"),
    ("Load document", "bsd_load_doc", "[" * 100_000),
])
def test_bad_json_is_unreadable(label, key, text):
    rows = inspector_rows({"bsd_finish": "black", key: text}, None, True)
    assert [r for r in rows if r.label == label] == [Row(label, "unreadable", True)]


@pytest.mark.parametrize("url", [None, 5, "", "www.example.invalid"])
def test_a_source_without_a_web_address_has_no_url(url):
    obj = {"bsd_sources": json.dumps([{"title": "a", "edition": "1", "url": url}])}
    assert inspector_rows(obj, None, True)[0] == Row("Source", "a, 1")


@pytest.mark.parametrize("value", [5, -1.5, True, ["a"], {"a": 1}])
def test_every_property_of_the_wrong_type_at_once(value):
    obj = dict.fromkeys(KEYS, value)
    rows = inspector_rows(obj, {"rev": 1}, True)
    assert all(isinstance(r.value, str) for r in rows)
    numbers_fit = value == 5 and value is not True
    unreadable = {r.label for r in rows if r.value == "unreadable" and r.alert}
    expected = {"Name", "Brand", "Series", "ID", "Record status", "Part numbers", "Finish", "Connection",
                "Connections", "Joint hardware", "Estimated", "Not published", "Not recorded", "Source", "Load document"}
    if not numbers_fit:
        expected |= {"Revision", "Size", "Weight", "Power"}
    assert unreadable == expected
    assert summarise([obj]) == Summary(0, 1, 0.0, 0.0, 0, 0)


@pytest.mark.parametrize("value", [-5, 0, float("nan"), "20", True, None])
def test_summary_ignores_a_weight_and_power_not_above_zero(value):
    s = summarise([{"bsd_id": "a.b.c", "bsd_weight_kg": value, "bsd_power_w": value}])
    assert s == Summary(count=1, other=0, weight_kg=0.0, power_w=0.0, without_weight=1, uncounted=0)


def test_summary_of_nothing():
    assert summarise([]) == summarise(iter([])) == Summary(0, 0, 0.0, 0.0, 0, 0)


def test_summary_counts_an_object_that_may_stand_for_more_only_once():
    class Obj(dict):
        def __init__(self, props, **attributes):
            super().__init__(props)
            self.__dict__.update(attributes)

    gear = {"bsd_id": "a.b.c"}
    array, nodes, other = (SimpleNamespace(type=t) for t in ("ARRAY", "NODES", "BEVEL"))
    coll = SimpleNamespace(all_objects=[Obj(gear), Obj(gear)])
    assert summarise([Obj(gear, modifiers=[array, nodes], instance_collection=coll)]).uncounted == 1
    assert summarise([Obj(gear, modifiers=[other], instance_collection=None)]).uncounted == 0
    assert summarise([Obj({}, modifiers=[array])]).uncounted == 0
    assert summarise([Obj({}, instance_collection=SimpleNamespace(all_objects=[Obj({})]))]).uncounted == 0


def _instance(*inside):
    return SimpleNamespace(instance_collection=SimpleNamespace(all_objects=list(inside)), get={}.get)


def test_summary_looks_into_nested_instances():
    venue = _instance(_instance(_instance({"bsd_id": "a.b.c"})))
    assert summarise([venue]).uncounted == 1
    assert summarise([_instance(_instance(_instance({})))]).uncounted == 0


def test_summary_survives_instances_that_loop():
    first, second = SimpleNamespace(all_objects=[]), SimpleNamespace(all_objects=[])
    first.all_objects.append(SimpleNamespace(instance_collection=second, get={}.get))
    second.all_objects.append(SimpleNamespace(instance_collection=first, get={}.get))
    rig = SimpleNamespace(instance_collection=first, get={}.get)
    assert summarise([rig]).uncounted == 0
    second.all_objects.append({"bsd_id": "a.b.c"})
    assert summarise([rig]).uncounted == 1


# Half of a surrogate pair: a `str` to Python, but Blender cannot show it.
CUT = "\ud800"


@pytest.mark.parametrize("label, key, value", [
    ("Source", "bsd_sources", json.dumps([{"title": CUT, "edition": "1"}])),
    ("Source", "bsd_sources", json.dumps([{"title": "a", "edition": CUT}])),
    ("Part numbers", "bsd_part_numbers", json.dumps(["TB-1", CUT])),
    ("Finish", "bsd_finishes", json.dumps(["black", CUT])),
    ("Load document", "bsd_load_doc", json.dumps({"title": CUT, "edition": "1"})),
    ("Load document", "bsd_load_doc", json.dumps({"title": "a", "edition": "1", "page": CUT})),
    ("Name", "bsd_name", CUT),
    ("Connection", "bsd_connection_maker", CUT),
])
def test_text_that_blender_cannot_show_is_unreadable(label, key, value):
    rows = inspector_rows({"bsd_finish": "black", "bsd_connection_system": "s", key: value}, None, True)
    assert [r for r in rows if r.label == label] == [Row(label, "unreadable", True)]


def test_a_web_address_that_blender_cannot_show_is_not_offered():
    obj = {"bsd_sources": json.dumps([{"title": "a", "edition": "1", "url": "https://" + CUT}])}
    assert inspector_rows(obj, None, True)[0] == Row("Source", "a, 1")


def test_rigging_note():
    assert RIGGING_NOTE == "Weights are totals of catalog figures. A qualified person must check any rigging."


def _entry(**changes):
    entry = {"rev": 1, "file": "truss/test.blend", "object": "o", "mesh": "m", "mesh_simple": "s"}
    entry["props"] = {"bsd_id": "a.b.c", "bsd_rev": changes.get("rev", 1)}
    return {**entry, **changes}


def _index(entry):
    return {"schema": 1, "library_version": "0.1.0", "products": {"a.b.c": entry}}


def test_load_index_reads_a_good_index(tmp_path):
    f = tmp_path / "bsd_index.json"
    f.write_text(json.dumps(_index(_entry())))
    assert load_index(f) == _index(_entry())


@pytest.mark.parametrize("content", [
    b"", b"[]", b"1", b"null", b"{}", b'{"schema": 1}', b'{"schema": true, "products": {}}',
    b'{"schema": "1", "products": {}}', b'{"schema": 1, "products": []}', b'{"schema": 2, "products": {}}',
    b"\xff\xfe\x00", b"[" * 100_000,
])
def test_load_index_refuses_what_is_no_index(tmp_path, content):
    f = tmp_path / "bsd_index.json"
    f.write_bytes(content)
    assert load_index(f) is None


def test_load_index_of_a_folder(tmp_path):
    assert load_index(tmp_path) is None


def test_best_entry_takes_the_highest_revision_and_the_first_of_a_tie():
    one, two, also_two = Path("one"), Path("two"), Path("also_two")
    indexes = [(one, _index(_entry(rev=1))), (two, _index(_entry(rev=2, object="first"))),
               (also_two, _index(_entry(rev=2)))]
    assert best_entry(indexes, "a.b.c") == (two, _entry(rev=2, object="first"))
    assert best_entry(indexes, "a.b.d") is None and best_entry([], "a.b.c") is None


@pytest.mark.parametrize("broken", [
    None, [], "entry", _entry(rev=True), _entry(rev=2.0), _entry(rev="2"), _entry(rev=None), _entry(file=1),
    _entry(object=None), _entry(mesh=[]), _entry(mesh_simple=2), _entry(props=[]), _entry(object="\ud800"),
    *({k: v for k, v in _entry(rev=9).items() if k != missing} for missing in _entry()),
])
def test_best_entry_passes_over_a_broken_entry(broken):
    good = (Path("good"), _index(_entry()))
    assert best_entry([(Path("bad"), _index(broken)), good], "a.b.c") == (Path("good"), _entry())
    assert best_entry([(Path("bad"), _index(broken))], "a.b.c") is None


@pytest.mark.parametrize("entry", [
    _entry(rev=3, props={"bsd_id": "a.b.c", "bsd_rev": 1}),
    _entry(rev=3, props={}),
    _entry(rev=3, props={"bsd_id": "a.b.d", "bsd_rev": 3}),
    _entry(rev=3, props={"bsd_id": "a.b.c"}),
    _entry(rev=3, props={"bsd_rev": 3}),
    _entry(rev=3, props={"bsd_id": "a.b.c", "bsd_rev": 3.0}),
    _entry(rev=1, props={"bsd_id": "a.b.c", "bsd_rev": True}),
    _entry(rev=2.0, props={"bsd_id": "a.b.c", "bsd_rev": 2}),
])
def test_best_entry_passes_over_an_entry_whose_properties_disagree_with_it(entry):
    good = (Path("good"), _index(_entry()))
    assert best_entry([(Path("bad"), _index(entry)), good], "a.b.c") == (Path("good"), _entry())
    assert best_entry([(Path("bad"), _index(entry))], "a.b.c") is None


class _Obj(dict):
    """An object of Blender: properties, and the attributes given."""

    def __init__(self, props, **attributes):
        super().__init__(props)
        self.__dict__.update(attributes)


GEAR = {"bsd_id": "a.b.c"}


def test_summary_flags_a_mirrored_piece():
    mirrored = _Obj(GEAR, modifiers=[SimpleNamespace(type="MIRROR")])
    assert summarise([mirrored]).uncounted == 1
    assert summarise([_Obj({}, modifiers=[SimpleNamespace(type="MIRROR")])]).uncounted == 0


@pytest.mark.parametrize("instance_type, flagged", [("VERTS", 1), ("FACES", 1), ("NONE", 0), ("COLLECTION", 0)])
def test_summary_flags_gear_that_its_parent_instances(instance_type, flagged):
    parent = SimpleNamespace(instance_type=instance_type)
    assert summarise([_Obj(GEAR, parent=parent)]).uncounted == flagged
    assert summarise([_Obj({}, parent=parent)]).uncounted == 0
    assert summarise([_Obj(GEAR, parent=None)]).uncounted == 0


def _matrix(x, y=1.0, z=1.0):
    return ((x, 0.0, 0.0, 5.0), (0.0, y, 0.0, 6.0), (0.0, 0.0, z, 7.0), (0.0, 0.0, 0.0, 1.0))


@pytest.mark.parametrize("matrix, scaled", [
    (_matrix(1.0), 0), (_matrix(1.00001, 0.99999), 0), (_matrix(2.0), 1), (_matrix(1.0, 0.5), 1),
    (_matrix(1.0, 1.0, 1.001), 1), (_matrix(0.0), 1), (_matrix(-1.0), 1), (_matrix(-1.0, -1.0), 0),
    (((0.0, -1.0, 0.0, 0.0), (1.0, 0.0, 0.0, 0.0), (0.0, 0.0, 1.0, 0.0), (0.0, 0.0, 0.0, 1.0)), 0),
])
def test_summary_counts_gear_that_is_scaled_in_the_world(matrix, scaled):
    # The object's own scale says otherwise: the world matrix is what counts.
    gear = _Obj(GEAR | {"bsd_weight_kg": 20.0}, matrix_world=matrix, scale=(1.0, 1.0, 1.0))
    summary = summarise([gear])
    assert (summary.scaled, summary.weight_kg) == (scaled, 20.0)
    assert summarise([_Obj({}, matrix_world=matrix)]).scaled == 0


def test_summary_takes_the_own_scale_of_what_has_no_world_matrix():
    assert summarise([_Obj(GEAR, scale=(1.0, 2.0, 1.0))]).scaled == 1
    assert summarise([_Obj(GEAR, scale=(1.0, 1.0, 1.0))]).scaled == 0
    assert summarise([GEAR]).scaled == 0


@pytest.mark.parametrize("inside", [[{}], [GEAR]], ids=["no-gear", "gear"])
def test_summary_works_out_a_collection_once(inside):
    class Collection:
        reads = 0

        def __init__(self, objects):
            self.objects = objects

        @property
        def all_objects(self):
            self.reads += 1
            return self.objects

    inner = Collection([_Obj(props) for props in inside])
    outer = Collection([_Obj({}, instance_collection=inner)])
    instances = [_Obj({}, instance_collection=c) for c in (outer, outer, inner, outer, inner)]
    assert summarise(instances).uncounted == (5 if inside == [GEAR] else 0)
    assert outer.reads == 1
    # What was found out about it on the way to the answer for the outer one is kept.
    assert inner.reads == 1
    summarise(instances)
    assert outer.reads == 2


@pytest.mark.parametrize("estimated, counted", [
    (None, 0), ("", 0), ("[]", 0), ('["chord_wall"]', 0), ('["weight"]', 1), ('["chord_wall", "weight"]', 1),
    # A list that cannot be read does not show that the weight is the maker's figure.
    ("{broken", 1), ('["a", 2]', 1), ('"weight"', 1), (5, 1), (0, 1),
])
def test_summary_counts_a_weight_that_is_estimated(estimated, counted):
    piece = {"bsd_id": "a.b.c", "bsd_weight_kg": 20.0}
    if estimated is not None:
        piece["bsd_estimated"] = estimated
    summary = summarise([piece])
    assert (summary.estimated_weight, summary.weight_kg, summary.without_weight) == (counted, 20.0, 0)


@pytest.mark.parametrize("piece", [
    {"bsd_id": "a.b.c"}, {"bsd_id": "a.b.c", "bsd_weight_kg": "heavy"}, {"bsd_weight_kg": 20.0},
], ids=["no-weight", "unreadable-weight", "not-gear"])
def test_summary_counts_no_estimate_for_what_has_no_weight_in_the_total(piece):
    assert summarise([piece | {"bsd_estimated": '["weight"]'}]).estimated_weight == 0


def test_the_inspector_says_that_a_weight_is_estimated():
    rows = inspector_rows(FULL | {"bsd_weight_kg": 17.4, "bsd_estimated": '["chord_wall", "weight"]'}, {"rev": 1}, True)
    assert Row("Weight", "17.4 kg (38.4 lb), estimated") in rows
    assert Row("Power", "100 W") in rows and Row("Estimated", "chord_wall, weight") in rows


@pytest.mark.parametrize("estimated", ["", "[]", '["power"]', "{broken", '["weight", 2]', 5])
def test_the_inspector_adds_nothing_to_a_weight_not_listed_as_estimated(estimated):
    rows = inspector_rows({"bsd_weight_kg": 20.0, "bsd_estimated": estimated}, None, True)
    assert Row("Weight", "20 kg (44.1 lb)") in rows


def test_an_estimated_weight_that_cannot_be_read_is_only_unreadable():
    rows = inspector_rows({"bsd_weight_kg": "heavy", "bsd_estimated": '["weight"]'}, None, True)
    assert Row("Weight", "unreadable", True) in rows


class _Array(list):
    """What Blender hands back for a list: an ID property array."""

    def to_list(self):
        return list(self)


ENTRY_PROPS = {"bsd_id": "a.b.c", "bsd_rev": 1, "bsd_status": "approved", "bsd_weight_kg": 20.0,
               "bsd_length_mm": 3000, "bsd_finish": "black", "bsd_detail": "standard",
               "bsd_library_version": "0.1.0"}


@pytest.mark.parametrize("change", [
    {}, {"bsd_weight_kg": 20}, {"bsd_length_mm": 3000.0}, {"bsd_rev": 1.0}, {"bsd_finish": "red"},
    {"bsd_detail": None}, {"bsd_finish": None}, {"bsd_library_version": "0.0.1"}, {"bsd_library_version": None},
    {"bsd_mine": "kept"}, {"note": "kept"},
])
def test_what_does_not_make_a_piece_differ(change):
    obj = {key: value for key, value in (ENTRY_PROPS | change).items() if value is not None}
    assert not differs(obj, ENTRY_PROPS)


@pytest.mark.parametrize("change", [
    {"bsd_status": "checked"}, {"bsd_status": 1}, {"bsd_status": None}, {"bsd_weight_kg": 2.0},
    {"bsd_weight_kg": "20.0"}, {"bsd_weight_kg": None}, {"bsd_weight_kg": float("nan")}, {"bsd_rev": True},
    {"bsd_power_w": 5.0}, {"bsd_connections": "[]"},
])
def test_what_makes_a_piece_differ(change):
    obj = {key: value for key, value in (ENTRY_PROPS | change).items() if value is not None}
    assert differs(obj, ENTRY_PROPS)


def test_what_refresh_would_not_write_is_not_held_against_a_piece():
    spoiled = {"bsd_new": [1.0, 2.0], "bsd_flag": True, "bsd_nan": float("nan"), "name": "x", "bsd_big": 2**31}
    obj = ENTRY_PROPS | {"bsd_new": _Array([1.0, 2.0])}
    assert not differs(obj, ENTRY_PROPS | spoiled)
    # A name that the entry has is not one that it lacks.
    assert not differs(ENTRY_PROPS | {"bsd_power_w": 7}, ENTRY_PROPS | {"bsd_power_w": [1]})


def test_inspector_says_that_a_piece_differs():
    notice = Row("Notice", "Differs from the installed library: run Refresh", True)
    entry = {"rev": 1, "props": ENTRY_PROPS}
    assert notice not in inspector_rows(dict(ENTRY_PROPS), entry, True)
    assert inspector_rows(ENTRY_PROPS | {"bsd_weight_kg": 2.0}, entry, True)[-1] == notice
    # Another revision has its own notice.
    for rev in (0, 2, None):
        rows = inspector_rows(ENTRY_PROPS | {"bsd_rev": rev, "bsd_weight_kg": 2.0}, entry, True)
        assert notice not in rows


def test_the_status_is_that_of_the_record():
    rows = inspector_rows({"bsd_status": "approved"}, None, True)
    assert Row("Record status", "approved") in rows and not any(row.label == "Status" for row in rows)
