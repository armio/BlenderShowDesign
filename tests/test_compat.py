"""Which ends match, and which connection data can be read."""

import json

import pytest

from bsd_gear.core.compat import describe, matches, read_connections


def test_matches_needs_maker_and_system():
    a = {"bsd_connection_maker": "test", "bsd_connection_system": "test-plate-300"}
    assert matches(a, dict(a)) and describe(a) == "test / test-plate-300"
    assert not matches(a, {**a, "bsd_connection_maker": "other"})       # another brand sold as interchangeable
    assert not matches(a, {**a, "bsd_connection_system": "test-pin-300"})
    assert not matches(a, {}) and not matches({}, {}) and describe({}) == "unknown"


def test_read_connections():                                             # Review Focus 4
    good = '[{"name": "end_a", "pos": [0, 0, 0], "dir": [-1, 0, 0], "up": [0, 0, 1]}]'
    assert read_connections({"bsd_connections": good})[0]["name"] == "end_a"
    for bad in ("[{broken", "[]", "5", '[{"name": "end_a"}]', '[{"name": "end_a", "pos": [0, 0], "dir": [1, 0, 0], "up": [0, 0, 1]}]'):
        assert read_connections({"bsd_connections": bad}) is None
    assert read_connections({}) is None


@pytest.mark.parametrize("value", [None, "", 5, ["test"], "\ud83d"])
@pytest.mark.parametrize("key", ["bsd_connection_maker", "bsd_connection_system"])
def test_an_end_without_both_texts_matches_nothing(key, value):
    a = {"bsd_connection_maker": "test", "bsd_connection_system": "test-plate-300", key: value}
    assert not matches(a, dict(a)) and describe(a) == "unknown"


POINT = {"name": "end_a", "pos": [-1.5, 0, 0], "dir": [-2, 0, 0], "up": [0, 0, 0.5]}


def read(*points):
    return read_connections({"bsd_connections": json.dumps(list(points))})


def test_read_connections_keeps_what_is_stored():
    assert read(POINT, {**POINT, "name": "end_b"}) == [POINT, {**POINT, "name": "end_b"}]
    # Numbers that a matrix can take, however they are sized.
    assert read({**POINT, "dir": [-1e308, -1e308, 0], "up": [0, 0, 1e-300]})


@pytest.mark.parametrize("change", [
    {"name": None}, {"name": 5}, {"name": "\ud83d"},
    {"pos": None}, {"pos": 5}, {"pos": "abc"}, {"pos": [0, 0, 0, 0]}, {"pos": {"x": 0, "y": 0, "z": 0}},
    {"pos": [0, "0", 0]}, {"pos": [0, None, 0]}, {"pos": [True, 0, 0]}, {"pos": [float("nan"), 0, 0]},
    {"pos": [float("inf"), 0, 0]}, {"pos": [10**400, 0, 0]},
    {"dir": [False, False, True]}, {"dir": [float("-inf"), 0, 0]}, {"dir": [0, 0, 0]},
    {"up": [0, 0, 0]}, {"up": [float("nan"), 0, 1]},
    {"up": [1, 0, 0]}, {"up": [-3, 0, 0]},                               # parallel to dir
])
def test_read_connections_refuses_one_bad_value(change):
    assert read({**POINT, **change}) is None
    assert read(POINT, {**POINT, **change}) is None


@pytest.mark.parametrize("value", [None, 5, "[1]", "[null]", '{"name": "end_a"}', "[" * 100_000])
def test_read_connections_refuses_what_is_not_a_list_of_points(value):
    assert read_connections({"bsd_connections": value}) is None
