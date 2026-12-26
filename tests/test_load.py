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
