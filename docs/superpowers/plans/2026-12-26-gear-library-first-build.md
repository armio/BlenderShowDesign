# Gear Library First Build Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Build the tooling that turns a plain-text catalog of gear facts into a Blender asset library and a small add-on, prove it on two Tomcat box-truss series, and publish release 0.1.

**Architecture:** A TOML catalog is the single source of truth. A Python package (`bsd_library`) loads and validates it, generates meshes with pure-Python geometry code, and drives headless Blender to write `.blend` asset files, an index, thumbnails and a contact sheet. A separate Blender extension (`bsd_gear`) reads the properties on placed objects and the index of the installed library. The two share nothing at run time except property names and the index file.

**Tech Stack:** Python 3.13, Blender as a Python module (`bpy` 5.2.6 and 5.3.1 from PyPI), pytest, uv, `tomllib`, GitHub Actions.

**Spec:** `docs/superpowers/specs/2026-12-26-gear-library-design.md`

## Global Constraints

- Blender: minimum 5.2 LTS, tested on 5.3. Every Blender test runs on `bpy==5.2.6` and `bpy==5.3.1`.
- Add-on: GPL-3.0-or-later, pure Python, no required external downloads, no dependence on another extension, relative imports only, no network access, never writes into its own folder.
- Catalog data and generated assets: CC0-1.0. No logos. `NOTICE.md` states the project is not affiliated with any manufacturer.
- 1 Blender unit = 1 metre. Catalog values are SI (mm, kg, W) alongside the figure and unit exactly as published.
- Datum: straight truss is Z up, length along local +X, origin at the centre of the start end. Corner and junction blocks have their origin at the centre of the block, taken as the point where the centrelines of its ways meet.
- One product placed is exactly one Blender object and one mesh.
- Property names start with `bsd_`, use SI units and carry the unit in the name. Once released they never change.
- A model whose bounding box differs from the record by more than 1 mm fails the build.
- IDs are lowercase slugs `brand.series.model`, never renamed or reused.
- Releases contain only `approved` products.
- No allowable-load values are stored anywhere. Wherever weights are totalled, show exactly: `Weights are totals of catalog figures. A qualified person must check any rigging.`
- Nothing is ever labelled safe, approved for use or compatible unless both ends name the same maker and the same connection system. Every other snap shows a warning.
- Only facts the maker publishes are entered. Maker files, drawings and wording are never copied. No maker CAD or GDTF files, no logos, and nothing from the owner's private inventory or prices goes in the repository.
- Tests use invented products (`test.*`, `other.*`). No real maker figure appears in a test.
- Authorship in every file is `BlenderShowDesign contributors`. No personal names or addresses.
- Routine stages (implementing tasks, entering facts) run on the lighter model tier. Reviews and the independent data check run on the stronger tier. This is the owner's instruction.
- Work lands through pull requests on a branch, never directly on `main`.

## Review Focus

Each line has a test in the task named after it.

1. **Objects placed by Link or Pack are selected.** Pack is Blender's default for a new library. These objects cannot be edited. Connect, Detail switch and Refresh skip them with a message and still process the rest; Inspector and Summary still show their data. (Tasks 11, 12, 13)
2. **The library is missing, moved, or does not contain the object's ID** (a scene opened on another computer). Inspector shows the object's own data. Detail switch and Refresh change nothing and say why. Nothing raises. (Tasks 11, 13)
3. **Hand-edited or damaged `bsd_` properties**: text where a number belongs, broken JSON in `bsd_connections`. The panel still draws, Summary counts the object under "without weight", Connect skips it with a message. (Tasks 6, 11, 12)
4. **Mixed selections**: gear together with cameras, lights, empties and ordinary meshes, and gear that is rotated, parented or scaled. Other objects are ignored and counted as "other". Connect works in world space and warns when an object is scaled. (Tasks 11, 12)
5. **Catalog mistakes at entry**: duplicate IDs across files, an SI value that disagrees with the published figure, a published figure that cannot be read, an unknown key such as a load value. The validator reports every problem with file and ID in one run and exits 1; the build refuses to start. (Tasks 3, 7)

## Blender facts tested before planning

Tested on 2026-12-26 with `bpy` 5.2.6 and 5.3.1, no GPU, no display.

- `bpy` wheels need Python 3.13. `uv venv --python 3.13` then `uv pip install bpy==<version>`; about 1 GB per environment.
- Set `BLENDER_USER_RESOURCES` to a temporary folder before `import bpy`; extension installs and preferences then stay inside it.
- `bpy.ops.wm.read_factory_settings(use_empty=True)` gives an empty scene. It also resets preferences.
- "Append (Reuse Data)" is `bpy.ops.wm.append(directory=f"{blend}/Object/", filename=name, do_reuse_local_id=True)`. File > Append is the same call without `do_reuse_local_id`.
- Fetch one mesh: `with bpy.data.libraries.load(path, link=False) as (src, dst): dst.meshes = [name]`. Link: `link=True`. Pack: `link=True, pack=True`. Linked and packed objects have `is_editable == False`. Objects loaded this way are in no collection.
- A mesh kept in the library with `use_fake_user = True` loses that flag when appended, so an unused copy is purged normally.
- Asset data: `obj.asset_mark()`, then `obj.asset_data.catalog_id`, `.author`, `.description`, `.license`, `.tags.new(name)`, `.use_preferred_import_method = True`, `.preferred_import_method = 'APPEND_REUSE'`.
- `obj.asset_generate_preview()` gives an empty image headless. Use a render: `with bpy.context.temp_override(id=obj): bpy.ops.ed.lib_id_load_custom_preview(filepath=<absolute png>)`.
- Cycles on CPU renders 256 px in about 1 s. EEVEE took 24 to 46 s. Use Cycles.
- Catalog file: `blender_assets.cats.txt` in the library root, `VERSION 1`, then `<uuid>:<path>:<simple name>` per line.
- Asset libraries: `bpy.context.preferences.filepaths.asset_libraries.new(name=..., directory=...)`; read the folder with `getattr(lib, "path", "")`.
- Extension tool: `<bpy package>/<major.minor>/scripts/addons_core/bl_pkg/cli/blender_ext.py` with `validate <dir>` and `build --source-dir <dir> --output-dir <out>`. Install: `bpy.ops.extensions.package_install_files(filepath=zip, repo="user_default", enable_on_install=True)`; the module is then `bl_ext.user_default.bsd_gear`.
- Operators and panels register and run in background mode. Data-block names of 120 characters are kept whole.

## File map

```
pyproject.toml  .gitignore  LICENSE  LICENSES/CC0-1.0.txt  NOTICE.md  README.md
tools/setup_venvs.sh  tools/test.sh
catalog/rankings.toml                      ranked brand order per category (spec section 9)
catalog/approved.json                      what the owner approved, by ID and revision
catalog/truss/tomcat/*.toml                the proving series
src/bsd_library/
  units.py        published figure -> SI
  model.py        dataclasses for the catalog
  load.py         TOML -> model
  validate.py     catalog rules, source check
  props.py        the bsd_ property contract (source of truth)
  coverage.py     coverage page
  approval.py     record of what the owner approved
  contact_sheet.py  SVG contact sheet
  cli.py  __main__.py
  geometry/mesh.py  truss_box.py  junction.py  __init__.py
  blender/build.py  thumbnails.py  package.py      (these import bpy)
addon/bsd_gear/
  blender_manifest.toml  __init__.py
  core/props.py   exact copy of src/bsd_library/props.py
  core/index.py  core/inspector.py  core/summary.py  core/compat.py  (no bpy)
  library.py  panel.py  ops_connect.py  ops_detail.py  ops_refresh.py  (bpy)
tests/            pure tests            tests/blender/   tests that need bpy
tests/fixtures/catalog/                 invented products
docs/coverage.md  docs/contact-sheets/
.github/workflows/ci.yml
```

---

### Task 1: Project skeleton and unit parsing

**Files:**
- Create: `pyproject.toml`, `.gitignore`, `LICENSE`, `LICENSES/CC0-1.0.txt`, `NOTICE.md`, `tools/setup_venvs.sh`, `tools/test.sh`, `src/bsd_library/__init__.py`, `src/bsd_library/units.py`, `tests/blender/conftest.py`, `tests/blender/test_smoke.py`
- Modify: `README.md`
- Test: `tests/test_units.py`

**Interfaces:**
- Produces: `units.to_si(published: str) -> tuple[float, str]` (unit is `"mm"`, `"kg"` or `"W"`), `units.resolution(published: str) -> float` (SI size of one unit of the last printed digit), `units.UnitError(ValueError)`, constants `MM_PER_IN = 25.4`, `MM_PER_FT = 304.8`, `KG_PER_LB = 0.45359237`.
- Produces: environments `.venv-bl52` (`bpy==5.2.6`) and `.venv-bl53` (`bpy==5.3.1`), each with `pytest` and this project installed editable. `tools/test.sh` runs `BSD_REQUIRE_BPY=1 pytest -q` in both and fails if either fails.
- Produces: `tests/blender/conftest.py` with fixture `bpy` (the module) and autouse fixture `clean_scene`.

- [ ] **Step 1: Create `pyproject.toml`**: project `bsd-library`, version `0.1.0`, `requires-python = ">=3.13"`, no runtime dependencies, setuptools with packages found under `src`, pytest options `testpaths = ["tests"]` and `pythonpath = ["addon"]`. `.gitignore`: `.venv-*/`, `build/`, `dist/`, `__pycache__/`, `.pytest_cache/`.
- [ ] **Step 2: Write `tools/setup_venvs.sh` and `tools/test.sh`**, then run `tools/setup_venvs.sh`. Expected: `.venv-bl52/bin/python -c "import bpy; print(bpy.app.version_string)"` prints `5.2.6 LTS` and the same in `.venv-bl53` prints `5.3.1`.
- [ ] **Step 3: Write the failing tests** in `tests/test_units.py`

```python
@pytest.mark.parametrize("text,value,unit", [
    ("10 ft", 3048.0, "mm"), ("2.5 ft", 762.0, "mm"), ("12 in", 304.8, "mm"),
    ('12"', 304.8, "mm"), ("10'-0\"", 3048.0, "mm"), ("1/8 in", 3.175, "mm"),
    ("20.5 in", 520.7, "mm"), ("3 m", 3000.0, "mm"), ("290 mm", 290.0, "mm"),
    ("100 lbs", 45.359237, "kg"), ("1 lb", 0.45359237, "kg"),
    ("28 kgs", 28.0, "kg"), ("28 kg", 28.0, "kg"), ("500 W", 500.0, "W"),
])
def test_to_si(text, value, unit):
    v, u = to_si(text)
    assert u == unit and v == pytest.approx(value, abs=1e-6)

@pytest.mark.parametrize("text", ["", "ten feet", "12", "12 furlongs", "325 in (82.55 mm)"])
def test_to_si_rejects(text):
    with pytest.raises(UnitError):
        to_si(text)

def test_resolution():
    assert resolution("28 kgs") == 1.0
    assert resolution("27.7 kgs") == pytest.approx(0.1)
    assert resolution("62 lbs") == pytest.approx(0.45359237)
```

- [ ] **Step 4: Run** `.venv-bl53/bin/pytest tests/test_units.py -q`. Expected: FAIL, `units` not found.
- [ ] **Step 5: Implement `units.py`** to the signatures above. One figure and one unit per string; anything else raises `UnitError`.
- [ ] **Step 6: Run** the same command. Expected: PASS.
- [ ] **Step 7: Write `tests/blender/conftest.py`**. It sets `BLENDER_USER_RESOURCES` to a session temporary folder before importing `bpy`. If `bpy` cannot be imported it leaves the folder's tests out with `collect_ignore_glob`, unless `BSD_REQUIRE_BPY=1`, when the import error stands. `clean_scene` calls `read_factory_settings(use_empty=True)` before each test.
- [ ] **Step 8: Write `tests/blender/test_smoke.py`**

```python
def test_supported_blender(bpy):
    assert (5, 2, 0) <= bpy.app.version < (5, 4, 0)
    assert bpy.app.background
    assert len(bpy.data.objects) == 0
```

- [ ] **Step 9: Run** `tools/test.sh`. Expected: PASS in both environments.
- [ ] **Step 10: Add licences and notice.** `LICENSE` is the GPL-3.0 text from `https://www.gnu.org/licenses/gpl-3.0.txt`. `LICENSES/CC0-1.0.txt` is from `https://creativecommons.org/publicdomain/zero/1.0/legalcode.txt`. If either host is blocked, stop and report; do not write a licence from memory. `NOTICE.md` says: code is GPL-3.0-or-later; catalog data and generated assets are CC0-1.0; brand and product names only identify products; the project is not affiliated with or endorsed by any manufacturer. `README.md` gets a short description and the two commands above.
- [ ] **Step 11: Commit** `Add project skeleton, test environments and unit parsing`.

Lead's note, not for a subagent: once Step 9 passes, save `tools/setup_venvs.sh` as the cloud environment's setup script so later sessions start ready.

### Task 2: Catalog model and loader

**Files:**
- Create: `src/bsd_library/model.py`, `src/bsd_library/load.py`, `tests/fixtures/catalog/truss/test/box.toml`, `tests/fixtures/catalog/truss/test/boxb.toml`, `tests/fixtures/catalog/truss/other/box.toml`, `tests/conftest.py`
- Test: `tests/test_load.py`

**Interfaces:**
- Consumes: nothing from Task 1.
- Produces, all frozen dataclasses in `model.py`:
  - `Quantity(value: float, unit: str, published: str | None, published_alt: str | None, source: str | None, page: str | None, estimated: bool, basis: str | None)`
  - `Source(key, url, title, edition, retrieved, access)`, all `str`
  - `Series(id, brand, brand_id, name, category, profile, connection_system, connection_system_published, joint_hardware, finishes: tuple[str, ...], cross_section_reference, width: Quantity | None, height: Quantity | None, chord_od: Quantity | None, chord_wall: Quantity | None, brace_od: Quantity | None, load_source: str | None, load_page: str | None, not_published: tuple[str, ...], sources: dict[str, Source], file: str)`
  - `Product(id, series: Series, kind, name, part_numbers: tuple[str, ...], length: Quantity | None, size: dict[str, Quantity], extent: dict[str, Quantity], ways: tuple[str, ...], brace_panels: int | None, weight: Quantity | None, power: Quantity | None, status, status_reason: str | None, rev: int, discontinued: bool, not_published: tuple[str, ...], notes: str | None)`
  - `Problem(level: str, file: str, id: str | None, message: str)` with `level` `"error"` or `"warning"`
  - `Catalog(series: tuple[Series, ...], products: tuple[Product, ...], problems: tuple[Problem, ...], raw_keys: dict[str, tuple[str, ...]])`
- Produces: `load.load_catalog(root: Path) -> Catalog`. It reads `<root>/*/*/*.toml` in sorted order and nothing else. A quantity table carries its SI value under `mm`, `kg` or `w`. It never raises on bad content: a file that cannot be parsed becomes an error `Problem` and the other files still load. `raw_keys` maps each file to the keys the loader did not recognise, for the validator.
- Produces: fixtures in `tests/conftest.py`: `fixtures_dir` (the path `tests/fixtures/catalog`) and `fixture_catalog` (`load_catalog` of it).

The catalog format, as the first fixture file. This file is also the worked example for people entering data.

```toml
# tests/fixtures/catalog/truss/test/box.toml   (invented product)
schema = 1

[series]
id = "test.box"
brand = "Test Brand"
brand_id = "test"
name = "Test Box 300"
category = "truss"
profile = "box"                               # box | triangle | ladder | pre-rig | other
connection_system = "test-plate-300"          # our slug: what must match to count as compatible
connection_system_published = "Plated"        # the maker's own name for it
joint_hardware = "4 bolt sets per joint"
finishes = ["natural aluminium", "black"]
cross_section_reference = "outside"           # outside | centres
width  = { mm = 300.0, published = "300 mm", source = "ds", page = "1" }
height = { mm = 300.0, published = "300 mm", source = "ds", page = "1" }
chord_od   = { mm = 50.0, published = "50 mm", source = "ds", page = "1" }
chord_wall = { mm = 3.0, estimated = true, basis = "scaled from the end view, ds p1" }
brace_od   = { mm = 25.0, published = "25 mm", source = "ds", page = "1" }
load_document = { source = "ds", page = "2" }
not_published = ["brace_pattern"]

[[source]]
key = "ds"
url = "https://example.invalid/test-box-300.pdf"
title = "Test Box 300 data sheet"
edition = "2026-01"
retrieved = "2026-12-26"
access = "open"                               # open | registration

[[product]]
id = "test.box.3000"
kind = "straight"                             # straight | junction
name = "3 m straight"
part_numbers = ["TB-3000"]
length = { mm = 3000.0, published = "3 m", source = "ds", page = "1" }
weight = { kg = 20.0, published = "20 kg", published_alt = "44 lbs", source = "ds", page = "1" }
status = "approved"                           # draft | checked | approved
rev = 1

[[product]]
id = "test.box.1000"
kind = "straight"
name = "1 m straight"
length = { mm = 1000.0, published = "1 m", source = "ds", page = "1" }
weight = { kg = 9.0, published = "9 kg", source = "ds", page = "1" }
status = "checked"
rev = 2

[[product]]
id = "test.box.c3"
kind = "junction"
name = "3 way corner"
ways = ["+x", "-x", "+y"]
size = { x = { mm = 320.0, published = "320 mm", source = "ds", page = "1" }, y = { mm = 310.0, published = "310 mm", source = "ds", page = "1" }, z = { mm = 300.0, published = "300 mm", source = "ds", page = "1" } }
# distance from the origin to each face; omitted faces are half the published size
extent = { "+x" = { mm = 160.0, estimated = true, basis = "plates on both x faces, ds p1 drawing" }, "-x" = { mm = 160.0, estimated = true, basis = "same" }, "+y" = { mm = 160.0, estimated = true, basis = "plate on +y only" }, "-y" = { mm = 150.0, estimated = true, basis = "no plate" } }
weight = { kg = 8.0, published = "8 kg", source = "ds", page = "1" }
status = "draft"
status_reason = "waiting for the second check"
rev = 1
```

`boxb.toml` is series `test.boxb`, named `Test Box B` (same brand, `connection_system = "test-pin-300"`), with one approved product `test.boxb.2000`, named `2 m straight`, 14 kg. `other/box.toml` is series `other.box`, named `Other Box` (brand `Other Brand`, `brand_id = "other"`, `connection_system = "test-plate-300"`), with one approved product `other.box.2000`, named `2 m straight`, 15 kg. Both are 300 mm square with 50 mm chords.

- [ ] **Step 1: Write the fixtures and the failing tests**

```python
def test_loads_fixture(fixture_catalog):
    ids = sorted(p.id for p in fixture_catalog.products)
    assert ids == ["other.box.2000", "test.box.1000", "test.box.3000", "test.box.c3", "test.boxb.2000"]
    p = next(p for p in fixture_catalog.products if p.id == "test.box.3000")
    assert (p.length.value, p.length.unit, p.length.published) == (3000.0, "mm", "3 m")
    assert p.weight.published_alt == "44 lbs"
    assert p.series.sources["ds"].access == "open"
    assert p.series.chord_wall.estimated and p.series.chord_wall.published is None
    assert p.series.file.endswith("truss/test/box.toml")

def test_junction_fields(fixture_catalog):
    c = next(p for p in fixture_catalog.products if p.id == "test.box.c3")
    assert c.ways == ("+x", "-x", "+y") and c.size["x"].value == 320.0 and c.extent["-y"].value == 150.0

def test_bad_file_is_a_problem_not_a_crash(tmp_path):   # copy fixtures, append "[[[" to one file
    cat = load_catalog(tmp_path)
    assert any(pr.level == "error" and pr.file.endswith("boxb.toml") for pr in cat.problems)
    assert len(cat.products) == 4

def test_unknown_keys_are_kept_for_the_validator(tmp_path):   # add  max_load = 500  under [series]
    assert "max_load" in load_catalog(tmp_path).raw_keys[<path of box.toml>]
```

- [ ] **Step 2: Run** `.venv-bl53/bin/pytest tests/test_load.py -q`. Expected: FAIL.
- [ ] **Step 3: Implement `model.py` and `load.py`.**
- [ ] **Step 4: Run** again. Expected: PASS.
- [ ] **Step 5: Commit** `Add catalog model and loader`.

### Task 3: Validation, source check and command line

**Files:**
- Create: `src/bsd_library/validate.py`, `src/bsd_library/cli.py`, `src/bsd_library/__main__.py`
- Test: `tests/test_validate.py`, `tests/test_cli.py`

**Interfaces:**
- Consumes: `Catalog`, `Problem`, `Quantity` (Task 2); `to_si`, `resolution` (Task 1).
- Produces: `validate.validate(catalog: Catalog) -> list[Problem]`; `validate.check_sources(catalog: Catalog, fetch: Callable[[str], int]) -> list[Problem]` where `fetch` returns an HTTP status; `cli.main(argv: list[str]) -> int`.
- Produces: commands `python -m bsd_library validate [--catalog DIR]` and `python -m bsd_library check-sources [--catalog DIR]`. Each prints one line per problem as `file: id: level: message` and returns 1 if any problem is an error. `check-sources` sends the client name `bsd-library-check` and nothing else about the user.

Rules. `validate` checks all of them on every product and returns every problem; it never stops at the first.

| Rule | Error when |
|------|-----------|
| ID | not `brand.series.model` in lowercase letters, digits and hyphens; longer than 40 characters; does not start with its series ID; used twice anywhere (the message names both files) |
| Names | the display name `"<brand> <series name> <product name>"` is longer than 120 characters or used twice |
| Enums | `profile`, `kind`, `status`, `cross_section_reference`, `access`, `ways` values outside the lists shown in Task 2; `rev` below 1; `ways` not 2 to 6 distinct faces |
| Required | a straight lacks `length`; a junction lacks `size` or `ways`; any product lacks `weight`; a series lacks `profile`, `width`, `height` or either connection-system field. Allowed only when `status = "draft"`, `status_reason` is set and the field is named in `not_published` |
| Published | a quantity that is not estimated lacks `published`, `source` or `page`, or names a source key that does not exist |
| Estimated | an estimated quantity lacks `basis` or has `published`; `length`, `width`, `height`, `size` or `weight` is estimated |
| Audit | `to_si(published)` fails; or its result differs from the SI value by more than 0.05 mm, 0.005 kg or 0.5 W; or `published_alt` differs from the SI value by one or more units of its own last digit |
| Extent | for a junction axis, the two extents do not add up to `size` within 0.1 mm |
| Sources | `url` is not `https`; `retrieved` is not an ISO date; `load_document` names a missing source |
| Unknown keys | any key the loader did not recognise |

Warning, not error: `published_alt` differs from the SI value by between half a unit and one unit of its last digit. Makers round the second figure both ways.

- [ ] **Step 1: Write the failing tests.** `tests/test_validate.py` has helper `mutated(tmp_path, file, old, new) -> Catalog` that copies the fixtures, replaces text in one file and loads.

```python
def test_fixture_is_clean(fixture_catalog):
    assert [p for p in validate(fixture_catalog) if p.level == "error"] == []

CASES = [  # file, old, new, fragment expected in an error message
    ("box.toml", 'id = "test.box.1000"', 'id = "test.box.3000"', "used twice"),
    ("box.toml", 'id = "test.box.1000"', 'id = "Test.Box.1000"', "lowercase"),
    ("box.toml", "mm = 3000.0, published", "mm = 3048.0, published", "does not match the published figure"),
    ("box.toml", 'published = "3 m"', 'published = "three metres"', "cannot read"),
    ("box.toml", 'published_alt = "44 lbs"', 'published_alt = "50 lbs"', "second published figure"),
    ("box.toml", 'status = "checked"', 'status = "done"', "status"),
    ("box.toml", "[[source]]", "max_load = 500\n[[source]]", "unknown key"),
    ("box.toml", 'source = "ds", page = "2" }', 'source = "nope", page = "2" }', "source"),
    ("boxb.toml", "weight =", "#weight =", "weight"),
    ("box.toml", '"-y" = { mm = 150.0', '"-y" = { mm = 140.0', "extent"),
    ("box.toml", "https://example.invalid", "http://example.invalid", "https"),
]
@pytest.mark.parametrize("file,old,new,fragment", CASES)
def test_rule(tmp_path, file, old, new, fragment):
    errors = [p for p in validate(mutated(tmp_path, file, old, new)) if p.level == "error"]
    assert any(fragment in p.message for p in errors)
    assert all(p.file.endswith(".toml") for p in errors)

def test_all_problems_reported_in_one_run(tmp_path):      # Review Focus 5
    # apply the first four CASES to one copy
    errors = [p for p in validate(cat) if p.level == "error"]
    assert len({p.message for p in errors}) >= 4
    assert {p.id for p in errors} >= {"test.box.3000"}

def test_alt_figure_within_one_unit_is_a_warning(tmp_path):   # 20 kg with "45 lbs": 0.41 kg off, resolution 0.45
    problems = validate(mutated(tmp_path, "box.toml", '"44 lbs"', '"45 lbs"'))
    assert [p.level for p in problems if "second published figure" in p.message] == ["warning"]

def test_missing_required_fact_allowed_only_as_explained_draft(tmp_path): ...
    # weight removed + status draft + status_reason + not_published = ["weight"]  -> no error

def test_check_sources_reports_unreachable(fixture_catalog):
    problems = check_sources(fixture_catalog, fetch=lambda url: 404)
    assert problems and all(p.level == "error" and "404" in p.message for p in problems)
```

`tests/test_cli.py`: `main(["validate", "--catalog", fixtures]) == 0`; with a duplicated ID it returns 1 and the captured output contains the file name and `test.box.3000`.

- [ ] **Step 2: Run** `.venv-bl53/bin/pytest tests/test_validate.py tests/test_cli.py -q`. Expected: FAIL.
- [ ] **Step 3: Implement** `validate.py`, `cli.py`, `__main__.py`.
- [ ] **Step 4: Run** again. Expected: PASS.
- [ ] **Step 5: Commit** `Add catalog validation and command line`.

### Task 4: Mesh primitives and the box-truss straight generator

**Files:**
- Create: `src/bsd_library/geometry/__init__.py`, `src/bsd_library/geometry/mesh.py`, `src/bsd_library/geometry/truss_box.py`
- Test: `tests/test_mesh.py`, `tests/test_truss_box.py`

**Interfaces:**
- Consumes: `Product`, `Series` (Task 2).
- Produces in `mesh.py`, all lengths in metres, `Vec3 = tuple[float, float, float]`:
  - `MeshData(vertices: tuple[Vec3, ...], faces: tuple[tuple[int, ...], ...])`
  - `tube(p0: Vec3, p1: Vec3, od: float, sides: int) -> MeshData`, a closed prism. `sides` must be a multiple of 4. For a tube along a main axis the first ring vertex lies on another main axis, so the bounding box across the tube is exactly `od`.
  - `box(lo: Vec3, hi: Vec3) -> MeshData`, `merge(parts: Iterable[MeshData]) -> MeshData`, `bounds(mesh: MeshData) -> tuple[Vec3, Vec3]`
  - `digest(mesh: MeshData) -> str`, 8 hex characters of SHA-256 over vertices rounded to 1e-6 and the faces
- Produces in `geometry/__init__.py`:
  - `Connection(name: str, pos: Vec3, dir: Vec3, up: Vec3)`
  - `Generated(standard: MeshData, simple: MeshData, symbol: tuple[tuple[tuple[float, float], ...], ...], connections: tuple[Connection, ...], expected_lo: Vec3, expected_hi: Vec3, estimated: tuple[str, ...])`
  - `SIZE_TOLERANCE_M = 0.001` and `size_errors(gen: Generated) -> list[str]`, empty when both meshes' bounds are within the tolerance of the expected box on every axis
- Produces: `truss_box.generate_straight(product: Product) -> Generated`.

Geometry decisions for the straight, with W, H, L and chord diameter d from the record:
- Four chords along +X from x = 0 to x = L. With `cross_section_reference = "outside"` their centres are at y = ±(W − d)/2, z = ±(H − d)/2. With `"centres"` they are at ±W/2, ±H/2 and the expected box grows by d.
- `standard`: chords with 12 sides; a square end frame of four brace tubes (8 sides) at each end between chord centres; on each of the four faces a zigzag of brace tubes between chord centres. Panels per face are `product.brace_panels` when given, else `max(1, round(L / H))` with `"brace_pattern"` added to `estimated`. `estimated` names only what the generator itself assumed.
- `simple`: the four chords with 4 sides and nothing else.
- `symbol`: the first polyline is the closed outline `(0, −W/2) (L, −W/2) (L, W/2) (0, W/2)` and back to the start. Further polylines draw the two inner chord edges and the top-face zigzag.
- `connections`: `end_a` at `(0, 0, 0)` with dir `(−1, 0, 0)`, and `end_b` at `(L, 0, 0)` with dir `(1, 0, 0)`; both with up `(0, 0, 1)`.
- Expected box: `(0, −W/2, −H/2)` to `(L, W/2, H/2)`.

- [ ] **Step 1: Write the failing tests**

```python
def test_tube_along_x_has_exact_bounds():
    lo, hi = bounds(tube((0, 0, 0), (2, 0, 0), 0.05, 12))
    assert lo == pytest.approx((0, -0.025, -0.025), abs=1e-9) and hi == pytest.approx((2, 0.025, 0.025), abs=1e-9)

def test_tube_rejects_sides_not_multiple_of_four():
    with pytest.raises(ValueError): tube((0, 0, 0), (1, 0, 0), 0.05, 6)

def test_digest_is_stable_and_sensitive():
    a = tube((0, 0, 0), (1, 0, 0), 0.05, 8)
    assert digest(a) == digest(tube((0, 0, 0), (1, 0, 0), 0.05, 8)) and len(digest(a)) == 8
    assert digest(a) != digest(tube((0, 0, 0), (1.001, 0, 0), 0.05, 8))

def test_straight_matches_record(fixture_catalog):          # test.box.3000
    g = generate_straight(product)
    assert size_errors(g) == []
    assert g.expected_lo == pytest.approx((0, -0.15, -0.15), abs=1e-9) and g.expected_hi == pytest.approx((3, 0.15, 0.15), abs=1e-9)
    for i in (0, 1):
        assert bounds(g.simple)[i] == pytest.approx(bounds(g.standard)[i], abs=1e-9)
    assert len(g.simple.faces) < len(g.standard.faces) / 4

def test_straight_connections_and_symbol(fixture_catalog):
    g = generate_straight(product)
    assert [(c.name, c.pos, c.dir, c.up) for c in g.connections] == [
        ("end_a", (0.0, 0.0, 0.0), (-1.0, 0.0, 0.0), (0.0, 0.0, 1.0)),
        ("end_b", (3.0, 0.0, 0.0), (1.0, 0.0, 0.0), (0.0, 0.0, 1.0))]
    assert [c for point in g.symbol[0] for c in point] == pytest.approx([0, -0.15, 3, -0.15, 3, 0.15, 0, 0.15, 0, -0.15], abs=1e-9)

def test_estimates_are_named(fixture_catalog):
    assert generate_straight(product).estimated == ("brace_pattern",)

def test_same_record_same_mesh(fixture_catalog):
    assert digest(generate_straight(product).standard) == digest(generate_straight(product).standard)

def test_size_errors_catches_two_millimetres():   # Generated with expected_hi x moved by 0.002
    assert size_errors(bad) != []
```

- [ ] **Step 2: Run** `.venv-bl53/bin/pytest tests/test_mesh.py tests/test_truss_box.py -q`. Expected: FAIL.
- [ ] **Step 3: Implement** to the signatures and decisions above.
- [ ] **Step 4: Run** again. Expected: PASS.
- [ ] **Step 5: Commit** `Add mesh primitives and box truss generator`.

### Task 5: Junction-block generator and dispatch

**Files:**
- Create: `src/bsd_library/geometry/junction.py`
- Modify: `src/bsd_library/geometry/__init__.py`
- Test: `tests/test_junction.py`

**Interfaces:**
- Consumes: `MeshData`, `tube`, `box`, `merge`, `Generated`, `Connection`, `size_errors` (Task 4); `Product` (Task 2).
- Produces: `junction.generate_junction(product: Product) -> Generated`; `geometry.generate(product: Product) -> Generated`, which picks by `(series.profile, product.kind)` and raises `NotImplementedError` naming the pair for anything but box straights and box junctions.

Geometry decisions, with the series cross-section W by H and the product's extents e(face):
- Origin at the centre of the frame. The frame is a cube of twelve chord tubes (12 sides) whose outside is W in x and y and H in z.
- Each extent defaults to half the published size on its axis when the record does not give it.
- For each face in `ways` whose extent is greater than the frame's half size, a flat plate fills the gap from the frame face to the extent.
- `simple` is one closed box from the expected low corner to the expected high corner.
- `symbol`: one closed rectangle of the expected box in plan.
- `connections`: one per way, named by its face (`"+x"`), at the extent on that axis, dir pointing outward, up `(0, 0, 1)` for horizontal faces and `(1, 0, 0)` for `+z` and `-z`.
- Expected box: `(−e(-x), −e(-y), −e(-z))` to `(e(+x), e(+y), e(+z))`.
- `estimated` always includes `"frame_layout"`, plus `"extent_default"` when any extent was defaulted.

- [ ] **Step 1: Write the failing tests**

```python
def test_junction_matches_record(fixture_catalog):         # test.box.c3
    g = generate_junction(product)
    assert size_errors(g) == []
    assert g.expected_lo == pytest.approx((-0.16, -0.15, -0.15), abs=1e-9) and g.expected_hi == pytest.approx((0.16, 0.16, 0.15), abs=1e-9)

def test_junction_connections(fixture_catalog):
    g = generate_junction(product)
    assert [(c.name, c.dir) for c in g.connections] == [
        ("+x", (1.0, 0.0, 0.0)), ("-x", (-1.0, 0.0, 0.0)), ("+y", (0.0, 1.0, 0.0))]
    assert [x for c in g.connections for x in c.pos] == pytest.approx([0.16, 0, 0, -0.16, 0, 0, 0, 0.16, 0], abs=1e-9)

def test_junction_flags_estimates(fixture_catalog):
    assert generate_junction(product).estimated == ("frame_layout", "extent_default")   # z extents were defaulted

def test_dispatch(fixture_catalog):
    assert generate(straight).connections[0].name == "end_a" and generate(corner).connections[0].name == "+x"

def test_dispatch_rejects_unknown_shape(fixture_catalog):   # dataclasses.replace the series profile with "triangle"
    with pytest.raises(NotImplementedError, match="triangle"): generate(p)
```

- [ ] **Step 2: Run** `.venv-bl53/bin/pytest tests/test_junction.py -q`. Expected: FAIL.
- [ ] **Step 3: Implement.**
- [ ] **Step 4: Run** again. Expected: PASS.
- [ ] **Step 5: Commit** `Add junction block generator`.

### Task 6: The property contract

**Files:**
- Create: `src/bsd_library/props.py`
- Test: `tests/test_props.py`

**Interfaces:**
- Consumes: `Product` (Task 2), `Generated` (Task 4).
- Produces: `props.py`, which imports only the standard library because the add-on carries an exact copy:
  - `INDEX_FILENAME = "bsd_index.json"`, `INDEX_SCHEMA = 1`, `USER_KEYS = ("bsd_finish", "bsd_detail")`, `KEYS` (the names below, in order)
  - `build_props(product, gen, library_version: str) -> dict[str, str | int | float]`
  - `is_gear(obj) -> bool`: true when `obj.get("bsd_id")` is a non-empty string. `obj` is anything with `.get`.
  - `read_str(obj, key) -> str | None`, `read_float(obj, key) -> float | None`, `read_json(obj, key, default)`. None of them raises on a missing, mistyped or damaged value.

| Property | Type | Content |
|----------|------|---------|
| `bsd_id`, `bsd_name`, `bsd_brand`, `bsd_series`, `bsd_category`, `bsd_kind`, `bsd_status` | text | from the record; `bsd_series` is the series name |
| `bsd_rev` | whole number | record revision |
| `bsd_weight_kg`, `bsd_power_w` | number | left out when the record has none |
| `bsd_length_mm`, `bsd_width_mm`, `bsd_height_mm` | number | overall size: the expected box on x, y, z in mm |
| `bsd_finish` | text | the first offered finish; the user may change it |
| `bsd_finishes`, `bsd_part_numbers`, `bsd_estimated`, `bsd_not_published` | JSON list of text | `bsd_estimated` is the sorted names of the record's estimated quantities (`chord_wall`, `extent`) and of `gen.estimated`; `bsd_not_published` joins the series' list and the product's |
| `bsd_connection_maker`, `bsd_connection_system`, `bsd_connection_system_published`, `bsd_joint_hardware` | text | maker is `brand_id` |
| `bsd_connections` | JSON list | `{"name", "pos", "dir", "up"}` in metres |
| `bsd_symbol` | JSON object | `{"unit": "m", "polylines": [...]}` |
| `bsd_detail` | text | `"standard"` or `"simple"`; starts as `"standard"` |
| `bsd_sources` | JSON list | `{"title", "edition", "url", "access", "retrieved"}` |
| `bsd_load_doc` | JSON object | `{"title", "edition", "page", "url"}`; left out when the series has none |
| `bsd_library_version` | text | version of the build |

- [ ] **Step 1: Write the failing tests**

```python
def test_build_props(fixture_catalog):                     # test.box.3000
    p = build_props(product, generate(product), "0.1.0")
    assert p["bsd_id"] == "test.box.3000" and p["bsd_rev"] == 1 and p["bsd_weight_kg"] == 20.0
    assert (p["bsd_length_mm"], p["bsd_width_mm"], p["bsd_height_mm"]) == (3000.0, 300.0, 300.0)
    assert p["bsd_connection_maker"] == "test" and p["bsd_connection_system"] == "test-plate-300"
    assert p["bsd_finish"] == "natural aluminium" and p["bsd_detail"] == "standard"
    assert json.loads(p["bsd_connections"])[1] == {"name": "end_b", "pos": [3.0, 0.0, 0.0], "dir": [1.0, 0.0, 0.0], "up": [0.0, 0.0, 1.0]}
    assert json.loads(p["bsd_load_doc"])["page"] == "2" and "bsd_power_w" not in p
    assert json.loads(p["bsd_estimated"]) == ["brace_pattern", "chord_wall"]
    assert set(p) <= set(KEYS) and all(isinstance(v, (str, int, float)) for v in p.values())

def test_no_load_values_in_props(fixture_catalog):
    assert not any("load" in k and k != "bsd_load_doc" for k in KEYS)

def test_readers_never_raise():                            # Review Focus 3
    obj = {"bsd_id": "x.y.z", "bsd_weight_kg": "heavy", "bsd_connections": "[{broken"}
    assert is_gear(obj) and read_float(obj, "bsd_weight_kg") is None
    assert read_json(obj, "bsd_connections", []) == [] and read_str(obj, "bsd_name") is None
    assert not is_gear({}) and not is_gear({"bsd_id": 7})
```

- [ ] **Step 2: Run** `.venv-bl53/bin/pytest tests/test_props.py -q`. Expected: FAIL.
- [ ] **Step 3: Implement `props.py`.**
- [ ] **Step 4: Run** again. Expected: PASS.
- [ ] **Step 5: Commit** `Add the bsd property contract`.

### Task 7: Library build

**Files:**
- Create: `src/bsd_library/blender/__init__.py`, `src/bsd_library/blender/build.py`, `tests/blender/helpers.py`
- Modify: `src/bsd_library/cli.py`, `tests/blender/conftest.py`
- Test: `tests/blender/test_build.py`, `tests/blender/test_asset_structure.py`

**Interfaces:**
- Consumes: `load_catalog`, `validate`, `generate`, `size_errors`, `digest`, `build_props`, `INDEX_FILENAME`, `INDEX_SCHEMA`.
- Produces: `build.build_library(catalog: Catalog, out_dir: Path, *, release: bool, library_version: str, thumb_dir: Path | None = None) -> BuildReport` with `BuildReport(files: list[Path], products: list[str], skipped: dict[str, str])`. It raises `BuildError` listing every problem when the catalog has a validation error or any model fails `size_errors`, and writes nothing in that case.
- Produces: `build.CATALOG_NAMESPACE = uuid.UUID("b11069b6-7bad-4647-9b9c-d8add338c693")`; `build.catalog_uuid(path: str) -> str` is `uuid5` of that namespace and the path.
- Produces: command `python -m bsd_library build --out DIR [--release] [--thumbs DIR]`. Without `--thumbs` no thumbnails are rendered.
- Produces: test helpers `place(blend: Path, name: str, *, reuse: bool = True) -> Object` (append, return the new object), `place_linked(blend, name) -> Object` and `place_packed(blend, name) -> Object` (both put the object in the scene), `select_only(*objs)`, `register_library(path: Path, name: str = "BSD Test")`; session fixture `built_library` (the fixture catalog built with `release=False`, no thumbnails) and fixture `registered_library` (adds it to the asset libraries after the scene reset).

What the build writes into `out_dir`:
- One file per category and brand: `<category>/<brand_id>.blend`, saved compressed, holding every product of that brand and category.
- Per product: mesh `<id>@<digest>` (standard), mesh `<id>@<digest>.simple` with `use_fake_user = True`, where the digest is taken over both meshes merged, and one object named `"<brand> <series name> <product name>"` using the standard mesh, linked into the scene and spaced along Y. The object carries `build_props(...)` as custom properties and is marked as an asset with catalog `<Category>/<Brand>/<Series name>`, author `BlenderShowDesign contributors`, license `CC0-1.0`, a one-line description, tags for category, brand, series, kind and `bsd`, plus `status:<status>` when not approved, and the preferred import method `APPEND_REUSE`.
- `blender_assets.cats.txt` with one line per catalog path and each parent path, sorted, UUIDs from `catalog_uuid`.
- `bsd_index.json`: `{"schema": 1, "library_version": ..., "products": {id: {"rev", "file", "object", "mesh", "mesh_simple", "status", "props"}}}` with sorted keys and no timestamps.
- With `release=True` only `approved` products are written; the rest go to `BuildReport.skipped` with their status.
- `thumb_dir=None` renders nothing. Task 8 fills this in.

- [ ] **Step 1: Write the helpers and the failing tests**

```python
# tests/blender/test_build.py
def test_build_writes_library(built_library):
    assert (built_library / "truss/test.blend").exists() and (built_library / "truss/other.blend").exists()
    index = json.loads((built_library / "bsd_index.json").read_text())
    assert index["schema"] == 1 and len(index["products"]) == 5
    e = index["products"]["test.box.3000"]
    assert e["file"] == "truss/test.blend" and e["object"] == "Test Brand Test Box 300 3 m straight"
    assert re.fullmatch(r"test\.box\.3000@[0-9a-f]{8}", e["mesh"]) and e["mesh_simple"] == e["mesh"] + ".simple"
    assert e["props"]["bsd_weight_kg"] == 20.0

def test_catalog_file(built_library):
    lines = (built_library / "blender_assets.cats.txt").read_text().splitlines()
    assert lines[0] == "VERSION 1"
    assert f"{catalog_uuid('Truss/Test Brand/Test Box 300')}:Truss/Test Brand/Test Box 300:Truss-Test Brand-Test Box 300" in lines

def test_release_holds_only_approved(tmp_path, fixture_catalog):
    report = build_library(fixture_catalog, tmp_path, release=True, library_version="0.1.0")
    assert sorted(report.products) == ["other.box.2000", "test.box.3000", "test.boxb.2000"]
    assert report.skipped == {"test.box.1000": "checked", "test.box.c3": "draft"}

def test_build_is_repeatable(tmp_path, fixture_catalog):   # build twice into two folders
    assert (a / "bsd_index.json").read_bytes() == (b / "bsd_index.json").read_bytes()

def test_build_refuses_invalid_catalog(tmp_path):          # Review Focus 5: catalog with a duplicated ID
    with pytest.raises(BuildError, match="used twice"): build_library(cat, out, release=False, library_version="0.1.0")
    assert not out.exists() or not any(out.iterdir())

def test_asset_metadata(bpy, built_library):
    bpy.ops.wm.open_mainfile(filepath=str(built_library / "truss/test.blend"))
    ad = bpy.data.objects["Test Brand Test Box 300 3 m straight"].asset_data
    assert ad.use_preferred_import_method and ad.preferred_import_method == "APPEND_REUSE"
    assert ad.catalog_id == catalog_uuid("Truss/Test Brand/Test Box 300") and ad.license == "CC0-1.0"
    assert ad.author == "BlenderShowDesign contributors" and {"truss", "bsd"} <= {t.name for t in ad.tags}
    corner = bpy.data.objects["Test Brand Test Box 300 3 way corner"].asset_data
    assert "status:draft" in {t.name for t in corner.tags}

# tests/blender/test_asset_structure.py   — the permanent version of the 2026-12-26 test
NAME = "Test Brand Test Box 300 3 m straight"
def test_default_append_gives_one_object_and_one_mesh(bpy, built_library):
    place(built_library / "truss/test.blend", NAME, reuse=False)
    assert len(bpy.data.objects) == 1 and len(bpy.data.meshes) == 1

def test_reuse_append_shares_the_mesh(bpy, built_library):
    objs = [place(built_library / "truss/test.blend", NAME) for _ in range(3)]
    assert len({o.data.name for o in objs}) == 1 and len(bpy.data.meshes) == 1
    assert all(o["bsd_id"] == "test.box.3000" and json.loads(o["bsd_connections"]) for o in objs)

def test_size_in_blender_matches_record(bpy, built_library):
    obj = place(built_library / "truss/test.blend", NAME)
    assert tuple(obj.dimensions) == pytest.approx((3.0, 0.3, 0.3), abs=0.001)
    assert bpy.context.scene.unit_settings.system == "METRIC"

def test_data_survives_save_reopen_and_duplicate(bpy, built_library, tmp_path): ...
    # save, reopen, obj.copy(): bsd_id, bsd_rev and bsd_symbol are unchanged on all of them

def test_linked_and_packed_objects_keep_data_but_are_not_editable(bpy, built_library):
    for o in (place_linked(blend, NAME), place_packed(blend, NAME)):
        assert o["bsd_id"] == "test.box.3000" and not o.is_editable

def test_simple_mesh_waits_in_the_library(bpy, built_library):
    # open truss/test.blend: the ".simple" mesh exists, use_fake_user is True, no object uses it
```

- [ ] **Step 2: Run** `tools/test.sh`. Expected: the new tests FAIL in both environments.
- [ ] **Step 3: Implement `build.py`**, the helpers, the fixtures and the `build` command. Start each `.blend` from `read_factory_settings(use_empty=True)`.
- [ ] **Step 4: Run** `tools/test.sh`. Expected: PASS in both environments.
- [ ] **Step 5: Commit** `Add the library build`.

### Task 8: Thumbnails and contact sheet

**Files:**
- Create: `src/bsd_library/blender/thumbnails.py`, `src/bsd_library/contact_sheet.py`
- Modify: `src/bsd_library/blender/build.py`, `src/bsd_library/cli.py`
- Test: `tests/blender/test_thumbnails.py`, `tests/test_contact_sheet.py`

**Interfaces:**
- Consumes: `build_library(..., thumb_dir=...)` (Task 7), `Generated`, `Product`, `Series`.
- Produces: `thumbnails.render_thumbnail(obj, png: Path, size: int = 256) -> None`: Cycles, CPU, 16 samples, transparent background, a three-quarter view framed on the object, one sun light. `thumbnails.set_preview(obj, png: Path) -> None` loads it as the asset's custom preview using an absolute path.
- Produces: with `thumb_dir` set, `build_library` renders `<thumb_dir>/<id>.png` for each product and sets it as the preview.
- Produces: `contact_sheet.render_contact_sheet(series: Series, products: list[Product], generated: dict[str, Generated], thumbs: dict[str, Path]) -> str`, a self-contained SVG. One cell per product: the thumbnail embedded as a PNG data URI; the plan symbol's polylines drawn at one common scale for the whole sheet; then name, ID, part numbers, size in mm with the published figures, weight in kg with the published figure, status and revision; estimated details and `not_published` items listed in a marked line. A header gives brand, series, connection system and the sources.
- Produces: command `python -m bsd_library contact-sheet --out docs/contact-sheets [--series ID]`, writing `<out>/<category>/<brand_id>/<series file stem>.svg`. It renders its thumbnails into a temporary folder.

- [ ] **Step 1: Write the failing tests**

```python
# tests/blender/test_thumbnails.py
def test_thumbnail_becomes_the_preview(bpy, tmp_path, fixture_catalog):
    # build a catalog cut down to test.box.3000 with thumb_dir=tmp_path / "t", then open the library file
    assert (tmp_path / "t/test.box.3000.png").stat().st_size > 1000
    assert tuple(obj.preview.image_size) == (256, 256) and obj.preview.is_image_custom

# tests/test_contact_sheet.py     (thumbs are 1x1 PNG files written by the test)
def test_contact_sheet_shows_every_product(fixture_catalog, tmp_path):
    svg = render_contact_sheet(series, products, generated, thumbs)
    ET.fromstring(svg)                                   # well formed
    for text in ("test.box.3000", "3 m straight", "TB-3000", "3000", "20 kg", "44 lbs", "approved", "rev 1"):
        assert text in svg
    assert svg.count("data:image/png;base64,") == len(products)
    assert "estimated" in svg and "brace_pattern" in svg and "test-plate-300" in svg

def test_symbols_share_one_scale(fixture_catalog, tmp_path):
    # the 3 m symbol's drawn width is three times the 1 m symbol's, within 1 %
```

- [ ] **Step 2: Run** `tools/test.sh`. Expected: the new tests FAIL.
- [ ] **Step 3: Implement.**
- [ ] **Step 4: Run** `tools/test.sh`. Expected: PASS in both environments.
- [ ] **Step 5: Commit** `Add thumbnails and the contact sheet`.

### Task 9: Coverage page

**Files:**
- Create: `src/bsd_library/coverage.py`, `catalog/rankings.toml`, `docs/coverage.md`
- Modify: `src/bsd_library/cli.py`
- Test: `tests/test_coverage.py`

**Interfaces:**
- Consumes: `Catalog` (Task 2).
- Produces: `catalog/rankings.toml`, one table per category in the spec's order, each with `brands = [...]` in the order of the spec's section 9 table.
- Produces: `coverage.render_coverage(catalog: Catalog, rankings: dict) -> str`, Markdown. For each category, a table with one row per ranked brand: rank, brand, series entered, products approved, checked, draft. Brands with nothing entered show `not started`. Under each started brand: a list of draft products with their `status_reason`, and a list of facts named in `not_published`.
- Produces: command `python -m bsd_library coverage --out docs/coverage.md [--check]`. `--check` writes nothing and returns 1 when the file differs from what would be generated.

- [ ] **Step 1: Write the failing tests**

```python
RANK = {"truss": {"brands": ["Test Brand", "Other Brand", "Third Brand"]}}
def test_coverage_counts(fixture_catalog):
    md = render_coverage(fixture_catalog, RANK)
    assert "| 1 | Test Brand | 2 | 2 | 1 | 1 |" in md and "| 2 | Other Brand | 1 | 1 | 0 | 0 |" in md
    assert "| 3 | Third Brand | not started |" in md
    assert "test.box.c3" in md and "waiting for the second check" in md and "brace_pattern" in md

def test_check_mode(tmp_path, fixtures_dir):     # write, then --check returns 0; edit the file, --check returns 1
```

- [ ] **Step 2: Run** `.venv-bl53/bin/pytest tests/test_coverage.py -q`. Expected: FAIL.
- [ ] **Step 3: Implement**, then run `python -m bsd_library coverage --out docs/coverage.md` on the real (still empty) catalog.
- [ ] **Step 4: Run** again. Expected: PASS.
- [ ] **Step 5: Commit** `Add the coverage page`.

### Task 10: Approval record

The spec says any change to a record after approval raises its revision and returns it to `draft`. This task makes the validator enforce that.

**Files:**
- Create: `src/bsd_library/approval.py`, `catalog/approved.json` (`{}`), `tests/fixtures/catalog/approved.json`
- Modify: `src/bsd_library/model.py`, `src/bsd_library/load.py`, `src/bsd_library/validate.py`, `src/bsd_library/cli.py`
- Test: `tests/test_approval.py`

**Interfaces:**
- Consumes: `Catalog`, `Product`, `validate` (Tasks 2 and 3).
- Produces: `Catalog.approved: dict[str, dict]`, read by `load_catalog` from `<root>/approved.json` as `{id: {"rev": int, "fingerprint": str}}`; empty when the file is missing.
- Produces: `approval.fingerprint(product: Product) -> str`, SHA-256 over the canonical JSON of every fact on the product and its series, sources included, leaving out `status`, `status_reason` and the file path.
- Produces: `approval.record(catalog: Catalog, root: Path) -> list[str]`. For each `approved` product whose entry is missing or has a lower `rev`, it writes the entry and returns the IDs, keys sorted. It raises `ApprovalError` when an entry has the same `rev` and a different fingerprint.
- Produces: command `python -m bsd_library approve [--catalog DIR]`, which runs `validate` without the first rule below, then `record`.
- Produces: three more errors from `validate`:
  - `approved but not recorded: run "python -m bsd_library approve" after the owner's review` when a product is `approved` and has no entry at its `rev`;
  - `changed since it was approved at revision N: raise rev and set status to draft` when the entry has the same `rev` and a different fingerprint, whatever the status;
  - `revision is lower than the approved revision N`.

- [ ] **Step 1: Write the failing tests**

```python
def test_fixture_record_matches(fixture_catalog):
    assert sorted(fixture_catalog.approved) == ["other.box.2000", "test.box.3000", "test.boxb.2000"]
    assert [p for p in validate(fixture_catalog) if p.level == "error"] == []

def test_fingerprint_follows_facts_not_status(fixture_catalog):
    # dataclasses.replace(status="draft") keeps the fingerprint; replacing the weight changes it

def test_edit_after_approval_is_an_error(tmp_path):
    cat = mutated(tmp_path, "box.toml", 'kg = 20.0, published = "20 kg", published_alt = "44 lbs"', 'kg = 21.0, published = "21 kg"')
    assert any("changed since it was approved at revision 1" in p.message and p.id == "test.box.3000" for p in validate(cat))

def test_new_revision_back_in_draft_is_accepted(tmp_path):
    # the same edit plus rev = 2 and status = "draft": no approval error for test.box.3000

def test_approved_without_record_is_an_error_until_recorded(tmp_path):
    cat = mutated(tmp_path, "box.toml", 'status = "checked"', 'status = "approved"')
    assert any("approved but not recorded" in p.message for p in validate(cat))
    assert record(cat, tmp_path) == ["test.box.1000"]
    assert [p for p in validate(load_catalog(tmp_path)) if p.level == "error"] == []

def test_record_refuses_to_overwrite(tmp_path):     # the edit from the second test, then record(): ApprovalError
```

- [ ] **Step 2: Run** `.venv-bl53/bin/pytest tests/test_approval.py -q`. Expected: FAIL.
- [ ] **Step 3: Implement**, then create the fixture record with `python -m bsd_library approve --catalog tests/fixtures/catalog`.
- [ ] **Step 4: Run** `tools/test.sh`. Expected: PASS in both environments, earlier tests included.
- [ ] **Step 5: Commit** `Add the approval record`.

### Task 11: Add-on skeleton, inspector and selection summary

**Files:**
- Create: `addon/bsd_gear/blender_manifest.toml`, `addon/bsd_gear/__init__.py`, `addon/bsd_gear/core/__init__.py`, `addon/bsd_gear/core/props.py`, `addon/bsd_gear/core/index.py`, `addon/bsd_gear/core/inspector.py`, `addon/bsd_gear/core/summary.py`, `addon/bsd_gear/library.py`, `addon/bsd_gear/panel.py`
- Modify: `tests/blender/conftest.py`
- Test: `tests/test_addon_core.py`, `tests/blender/test_panel.py`

**Interfaces:**
- Consumes: `src/bsd_library/props.py` (Task 6) as the file to copy; `built_library`, `registered_library`, `place`, `place_linked`, `place_packed`, `select_only` (Task 7).
- Produces: the manifest: `schema_version = "1.0.0"`, `id = "bsd_gear"`, `version = "0.1.0"`, `name = "BlenderShowDesign Gear"`, `tagline = "Inspect, connect and total live-event gear from the open library"`, `maintainer = "BlenderShowDesign contributors"`, `type = "add-on"`, `blender_version_min = "5.2.0"`, `license = ["SPDX:GPL-3.0-or-later"]`, `tags = ["Object", "Scene"]`, and `[permissions] files = "Read the installed gear library"`.
- Produces: `bsd_gear.register()` and `unregister()`. `__init__.py` imports `bpy` only inside them, so the `core` package imports without Blender. All imports inside the add-on are relative.
- Produces in `core/index.py`: `load_index(path: Path) -> dict | None` (None when the file is missing, unreadable or not `schema` 1; never raises) and `best_entry(indexes: list[tuple[Path, dict]], product_id: str) -> tuple[Path, dict] | None`, giving the library folder and the product's entry with the highest `rev`; the first wins a tie.
- Produces in `core/inspector.py`: `Row(label: str, value: str, alert: bool = False, url: str | None = None)` and `inspector_rows(obj, entry: dict | None, editable: bool) -> list[Row]`.
- Produces in `core/summary.py`: `Summary(count: int, other: int, weight_kg: float, power_w: float, without_weight: int, by_product: list[tuple[str, str, int]])`, `summarise(objs: Iterable) -> Summary`, and `RIGGING_NOTE = "Weights are totals of catalog figures. A qualified person must check any rigging."`
- Produces in `library.py`: `find_indexes() -> list[tuple[Path, dict]]` (every asset library folder holding a readable index) and `entry_for(obj) -> tuple[Path, dict] | None`.
- Produces in `panel.py`: panels `BSD_PT_inspector` and `BSD_PT_summary` in the 3D View sidebar, tab `Show Design`; operator `bsd.finish_set` with `finish: StringProperty`, which sets `bsd_finish` on selected editable gear when the finish is one of the object's `bsd_finishes`. The panels' draw methods only lay out what `inspector_rows` and `summarise` return.
- Produces: session fixture `addon` in `tests/blender/conftest.py`, which registers the add-on from `addon/` and registers it again if a scene reset dropped it.

Inspector rows, in order: Name, Brand, Series, ID, Revision, Status (alert when not `approved`), Part numbers, Size (L × W × H mm), Weight (kg and lb), Power, Finish, Connection (`<maker> / <system>`), Joint hardware, Estimated, Not published, one row per source (title and edition, with its URL), Load document (with its URL). A row whose property is absent is left out. A row whose property is present but cannot be read shows `unreadable` with alert. Then, when they apply, rows labelled `Notice` with alert: `Linked or packed: cannot be edited`, `Library has revision N: run Refresh`, `Not found in an installed library`.

- [ ] **Step 1: Write the failing tests**

```python
# tests/test_addon_core.py
def test_props_copy_is_identical():
    assert Path("addon/bsd_gear/core/props.py").read_bytes() == Path("src/bsd_library/props.py").read_bytes()

def test_core_imports_without_bpy():
    code = ("import sys; sys.path.insert(0, 'addon'); import bsd_gear.core.summary, bsd_gear.core.inspector, "
            "bsd_gear.core.index, bsd_gear.core.props; assert 'bpy' not in sys.modules")
    subprocess.run([sys.executable, "-c", code], check=True)

def test_summary_totals_and_survives_bad_data():           # Review Focus 3 and 4
    objs = [{"bsd_id": "a.b.c", "bsd_name": "C", "bsd_weight_kg": 20.0, "bsd_power_w": 100.0},
            {"bsd_id": "a.b.c", "bsd_name": "C", "bsd_weight_kg": 20.0},
            {"bsd_id": "a.b.d", "bsd_name": "D", "bsd_weight_kg": "heavy"},
            {}, {"name": "Camera"}]
    s = summarise(objs)
    assert (s.count, s.other, s.weight_kg, s.power_w, s.without_weight) == (3, 2, 40.0, 100.0, 1)
    assert s.by_product == [("a.b.c", "C", 2), ("a.b.d", "D", 1)]

def test_inspector_rows_survive_bad_data():                # Review Focus 3
    rows = inspector_rows({"bsd_id": "a.b.c", "bsd_weight_kg": "heavy", "bsd_sources": "[{broken"}, None, True)
    assert any(r.label == "Weight" and r.value == "unreadable" and r.alert for r in rows)
    assert any(r.label == "Notice" and r.value == "Not found in an installed library" for r in rows)

def test_inspector_flags_status_revision_and_lock():
    rows = inspector_rows({"bsd_id": "a.b.c", "bsd_rev": 1, "bsd_status": "draft"}, {"rev": 2}, False)
    alerts = [r.value for r in rows if r.alert]
    assert "draft" in alerts and "Library has revision 2: run Refresh" in alerts
    assert "Linked or packed: cannot be edited" in alerts

def test_load_index_never_raises(tmp_path):
    f = tmp_path / "bsd_index.json"
    assert load_index(f) is None
    f.write_text("{broken"); assert load_index(f) is None
    f.write_text('{"schema": 99}'); assert load_index(f) is None

# tests/blender/test_panel.py     NAME = "Test Brand Test Box 300 3 m straight"; blend = <library> / "truss/test.blend"
def test_registers(bpy, addon):
    assert hasattr(bpy.types, "BSD_PT_inspector") and hasattr(bpy.types, "BSD_PT_summary")

def test_entry_for_finds_the_library(bpy, addon, registered_library):
    assert entry_for(place(blend, NAME))[1]["rev"] == 1

def test_no_library_is_not_an_error(bpy, addon, built_library):        # Review Focus 2: library not registered
    obj = place(blend, NAME)
    assert entry_for(obj) is None and inspector_rows(obj, None, obj.is_editable)

def test_summary_counts_linked_gear_and_ignores_others(bpy, addon, built_library):   # Review Focus 1 and 4
    # one appended, one linked and one packed truss plus a camera, a light and an empty, all selected
    s = summarise(bpy.context.selected_objects)
    assert (s.count, s.other, s.weight_kg) == (3, 3, 60.0)

def test_finish_set(bpy, addon, built_library):
    # sets "black" on the appended truss; leaves the packed one alone; refuses "pink"
```

- [ ] **Step 2: Run** `tools/test.sh`. Expected: the new tests FAIL.
- [ ] **Step 3: Implement.** Copy `props.py` with `cp`; never edit the copy. The summary panel draws count, total weight in kg and lb, total power, the per-product list, `N without weight` and `N other objects not counted` when they are not zero, and always `RIGGING_NOTE`.
- [ ] **Step 4: Run** `tools/test.sh`. Expected: PASS in both environments.
- [ ] **Step 5: Commit** `Add the add-on with inspector and selection summary`.

### Task 12: Connect

**Files:**
- Create: `addon/bsd_gear/core/compat.py`, `addon/bsd_gear/ops_connect.py`
- Modify: `addon/bsd_gear/__init__.py`, `addon/bsd_gear/panel.py`
- Test: `tests/test_compat.py`, `tests/blender/test_connect.py`

**Interfaces:**
- Consumes: `is_gear`, `read_str`, `read_json` (the add-on's copy of Task 6); `addon`, `place`, `place_packed`, `select_only`.
- Produces in `core/compat.py`: `matches(a, b) -> bool`, true only when both have non-empty and equal `bsd_connection_maker` and equal `bsd_connection_system`; `describe(obj) -> str`, giving `"<maker> / <system>"` or `"unknown"`.
- Produces in `ops_connect.py`: `connect_objects(moving: Iterable[Object], others: Iterable[Object], allow_mismatch: bool) -> list[tuple[str, str]]`. It does the work and returns its reports as `(level, message)` with level `"INFO"` or `"WARNING"`.
- Produces: operator `bsd.connect` (label `Connect`) with `allow_mismatch: BoolProperty(default=False)`. It passes the selected objects and the visible objects that are not selected to `connect_objects` and reports each result. `BSD_PT_inspector` gets its button and an `Allow mismatch` toggle.

Behaviour of `connect_objects`:
- It moves each editable gear object in `moving`. Targets are the connection points of the gear objects in `others`.
- A target point is open when no gear object, other than the one being moved, has a connection point within 1 mm of it. A point taken earlier in the same call is no longer open.
- With `allow_mismatch` off, only open points on matching objects are candidates. The candidate nearest to any of the moving object's points wins, measured in world space.
- The moving object is placed so that its chosen point sits on the target point, its direction is opposite the target's direction, and its up equals the target's up. Its scale is kept. Everything uses world matrices, so rotated and parented objects work.
- Reports, exactly:
  - snapped to a matching point: INFO `Connected <name> to <target name>.`
  - no candidate, but an open point exists on a non-matching object: WARNING `No matching open end. The nearest open end is <describe(target)>. Turn on Allow mismatch to snap to it anyway.`
  - no open point at all: WARNING `No open end found.`
  - snapped to a non-matching point: WARNING `Snapped <describe(obj)> to <describe(target)>. These are different connection systems and are not shown as compatible.`
  - skipped: WARNING `Skipped <n>: linked or packed.` and WARNING `Skipped <n>: connection data unreadable.`
  - scaled: WARNING `<name> is scaled, so its size no longer matches its record.`
- Objects that are not gear are ignored without a report. No report uses the words safe, approved or certified.

- [ ] **Step 1: Write the failing tests**

```python
# tests/test_compat.py
def test_matches_needs_maker_and_system():
    a = {"bsd_connection_maker": "test", "bsd_connection_system": "test-plate-300"}
    assert matches(a, dict(a))
    assert not matches(a, {**a, "bsd_connection_maker": "other"})       # another brand sold as interchangeable
    assert not matches(a, {**a, "bsd_connection_system": "test-pin-300"})
    assert not matches(a, {}) and not matches({}, {}) and describe({}) == "unknown"

# tests/blender/test_connect.py    helper world_conn(obj, name) -> (pos, dir, up) as tuples in world space
def test_snaps_to_nearest_open_end(bpy, addon, built_library):
    a = place(blend, NAME); b = place(blend, NAME); b.location = (3.4, 0.5, 0.2)
    assert connect_objects([b], [a], False) == [("INFO", f"Connected {b.name} to {a.name}.")]
    pa, da, ua = world_conn(a, "end_b"); pb, db, ub = world_conn(b, "end_a")
    assert pb == pytest.approx(pa, abs=1e-5) and db == pytest.approx(tuple(-x for x in da), abs=1e-5)
    assert ub == pytest.approx(ua, abs=1e-5)

def test_operator_runs(bpy, addon, built_library):
    # same set-up, select_only(b): bpy.ops.bsd.connect() == {"FINISHED"} and the two points coincide

def test_target_may_be_rotated_and_parented(bpy, addon, built_library):   # Review Focus 4
    # a is the child of an empty at (5, 2, 1) rotated 30 degrees about Z and 20 about Y; same three assertions

def test_taken_end_is_not_open(bpy, addon, built_library):
    # b already sits on a.end_b; c is placed nearest to that point; after connecting, c is on a.end_a or b.end_b

def test_other_system_is_refused_by_default(bpy, addon, built_library):
    a = place(blend, NAME); p = place(blend, "Test Brand Test Box B 2 m straight"); p.location = (3.2, 0, 0)
    before = p.matrix_world.copy()
    reports = connect_objects([p], [a], False)
    assert p.matrix_world == before and reports[0][0] == "WARNING"
    assert reports[0][1].startswith("No matching open end. The nearest open end is test / test-plate-300.")

def test_other_brand_same_system_is_refused_by_default(bpy, addon, built_library):
    # "Other Brand Other Box 2 m straight" against test.box.3000: not moved, same warning

def test_allow_mismatch_snaps_and_warns(bpy, addon, built_library):
    reports = connect_objects([p], [a], True)
    assert reports == [("WARNING", "Snapped test / test-pin-300 to test / test-plate-300. These are different connection systems and are not shown as compatible.")]
    # and the two points coincide

def test_skips_linked_and_packed_but_moves_the_rest(bpy, addon, built_library):      # Review Focus 1
    reports = connect_objects([packed, b], [a], False)
    assert ("WARNING", "Skipped 1: linked or packed.") in reports and reports[0][0] == "INFO"

def test_skips_damaged_connection_data(bpy, addon, built_library):                   # Review Focus 3
    b["bsd_connections"] = "[{broken"
    assert connect_objects([b], [a], False) == [("WARNING", "Skipped 1: connection data unreadable.")]

def test_ignores_non_gear_and_warns_on_scale(bpy, addon, built_library):             # Review Focus 4
    b.scale = (2, 2, 2); reports = connect_objects([camera, empty, b], [a, light], False)
    assert tuple(b.scale) == (2, 2, 2) and ("WARNING", f"{b.name} is scaled, so its size no longer matches its record.") in reports
    assert len(reports) == 2

def test_no_open_end(bpy, addon, built_library):
    assert connect_objects([b], [], False) == [("WARNING", "No open end found.")]

def test_no_report_claims_safety():
    src = Path("addon/bsd_gear/ops_connect.py").read_text().lower()
    assert not any(word in src for word in ("safe", "approved", "certified"))
```

- [ ] **Step 2: Run** `tools/test.sh`. Expected: the new tests FAIL.
- [ ] **Step 3: Implement.** Build each connection frame from position, direction and up with `mathutils`.
- [ ] **Step 4: Run** `tools/test.sh`. Expected: PASS in both environments.
- [ ] **Step 5: Commit** `Add Connect`.

### Task 13: Detail switch and Refresh

**Files:**
- Create: `addon/bsd_gear/ops_detail.py`, `addon/bsd_gear/ops_refresh.py`
- Modify: `addon/bsd_gear/library.py`, `addon/bsd_gear/__init__.py`, `addon/bsd_gear/panel.py`
- Test: `tests/blender/test_detail.py`, `tests/blender/test_refresh.py`

**Interfaces:**
- Consumes: `entry_for` (Task 11); `USER_KEYS`, `KEYS` (the add-on's copy of Task 6); `build_library`, `register_library` and the placing helpers (Task 7).
- Produces in `library.py`: `fetch_mesh(library_root: Path, entry: dict, name: str) -> Mesh | None`. It returns the local, not linked, mesh of that name when one exists, otherwise appends it from `library_root / entry["file"]`, and returns None when the file or the mesh is missing.
- Produces in `ops_detail.py`: `set_detail(objs: Iterable[Object], level: str) -> list[tuple[str, str]]` with level `"standard"` or `"simple"`, returning reports as in Task 12. Operator `bsd.detail_set` with `level: EnumProperty` of `STANDARD` and `SIMPLE` calls it on the selection.
- Produces in `ops_refresh.py`: `refresh_objects(objs: Iterable[Object]) -> list[tuple[str, str]]`. Operator `bsd.refresh` with `scope: EnumProperty` of `SELECTED` (default) and `ALL` calls it on the selection or on every object in the scene.
- Produces: buttons for both operators in `BSD_PT_inspector`.

Behaviour of `set_detail`, for each gear object:
- skip it when it is linked or packed, when no installed library has its ID, or when the library's revision differs from the object's;
- otherwise give the object the library's `mesh` or `mesh_simple` and set `bsd_detail`. Only that object changes; other objects using the old mesh keep it.
- Reports: INFO `Set <n> to <level>.`, then when the count is not zero: WARNING `Skipped <n>: linked or packed.`, WARNING `Skipped <n>: not found in an installed library.`, WARNING `Skipped <n>: out of date, run Refresh first.`

Behaviour of `refresh_objects`, for each gear object:
- up to date means `bsd_rev` equals the library's `rev` and the object's mesh is the library's `mesh` or `mesh_simple`;
- otherwise copy every property in the entry's `props` onto the object except those in `USER_KEYS`, remove properties named in `KEYS` that the entry no longer has, and give the object the current mesh for its `bsd_detail`. Location, rotation, scale and parent are untouched.
- Reports: INFO `Refreshed <n>, <m> already up to date.`, then the first two warnings above when their count is not zero.

- [ ] **Step 1: Write the failing tests.** Fixture `library_rev2(tmp_path)` copies the fixture catalog, changes `test.box.3000` to `rev = 2`, `status = "checked"`, weight 21 kg and length 3.1 m, and builds it into a second folder.

```python
# tests/blender/test_detail.py
def test_switch_to_simple_and_back(bpy, addon, registered_library):
    obj = place(blend, NAME); standard = obj.data.name
    assert set_detail([obj], "simple") == [("INFO", "Set 1 to simple.")]
    assert obj.data.name == standard + ".simple" and obj["bsd_detail"] == "simple" and len(bpy.data.objects) == 1
    bpy.ops.outliner.orphans_purge(do_recursive=True)       # the unused standard mesh goes
    set_detail([obj], "standard")
    assert obj.data.name == standard and tuple(obj.dimensions) == pytest.approx((3.0, 0.3, 0.3), abs=0.001)

def test_operator_runs(bpy, addon, registered_library):
    # select_only(obj): bpy.ops.bsd.detail_set(level="SIMPLE") == {"FINISHED"} and the mesh name ends ".simple"

def test_switch_changes_only_the_given_user_of_a_shared_mesh(bpy, addon, registered_library):
    a, b = place(blend, NAME), place(blend, NAME); set_detail([a], "simple")
    assert a.data.name.endswith(".simple") and not b.data.name.endswith(".simple")

def test_switch_skips_linked_packed_and_unknown(bpy, addon, registered_library):     # Review Focus 1 and 2
    stray = place(blend, NAME); stray["bsd_id"] = "gone.from.library"; mesh = stray.data.name
    reports = set_detail([place_packed(blend, NAME), stray], "simple")
    assert reports == [("INFO", "Set 0 to simple."), ("WARNING", "Skipped 1: linked or packed."),
                       ("WARNING", "Skipped 1: not found in an installed library.")]
    assert stray.data.name == mesh

def test_switch_without_any_library(bpy, addon, built_library):                      # Review Focus 2
    obj = place(blend, NAME); mesh = obj.data.name
    assert set_detail([obj], "simple")[1] == ("WARNING", "Skipped 1: not found in an installed library.")
    assert obj.data.name == mesh

# tests/blender/test_refresh.py
def test_refresh_updates_data_and_mesh_and_keeps_user_choices(bpy, addon, registered_library, library_rev2):
    obj = place(blend, NAME); obj["bsd_finish"] = "black"; obj.location = (4, 5, 6)
    register_library(library_rev2, "BSD Test 2")
    assert refresh_objects([obj]) == [("INFO", "Refreshed 1, 0 already up to date.")]
    assert obj["bsd_rev"] == 2 and obj["bsd_weight_kg"] == 21.0 and obj["bsd_finish"] == "black"
    assert tuple(obj.dimensions) == pytest.approx((3.1, 0.3, 0.3), abs=0.001) and tuple(obj.location) == (4, 5, 6)

def test_refresh_keeps_simple_detail(...):       # an object on "simple" ends on the new ".simple" mesh
def test_refresh_leaves_up_to_date_objects(...): # [("INFO", "Refreshed 0, 1 already up to date.")], mesh unchanged
def test_refresh_scope(...):                     # the operator with SELECTED touches the selection only; ALL touches all gear
def test_detail_refuses_out_of_date(...):        # after registering rev 2: ("WARNING", "Skipped 1: out of date, run Refresh first.")
def test_refresh_skips_linked_packed_and_unknown(...):                               # Review Focus 1 and 2
    # reports: Refreshed 0, 0 already up to date. / Skipped 1: linked or packed. / Skipped 1: not found in an installed library.

def test_placement_after_a_rebuild_in_place_never_reuses_the_old_mesh(bpy, addon, tmp_path, built_library):
    # copy built_library to tmp_path/"lib"; old = place(from it); build the rev 2 catalog into the same folder;
    new = place(tmp_path / "lib/truss/test.blend", NAME)
    assert old.data.name != new.data.name and tuple(new.dimensions)[0] == pytest.approx(3.1, abs=0.001)
    assert tuple(old.dimensions)[0] == pytest.approx(3.0, abs=0.001)
```

- [ ] **Step 2: Run** `tools/test.sh`. Expected: the new tests FAIL.
- [ ] **Step 3: Implement.**
- [ ] **Step 4: Run** `tools/test.sh`. Expected: PASS in both environments.
- [ ] **Step 5: Commit** `Add Detail switch and Refresh`.

### Task 14: Packaging

**Files:**
- Create: `src/bsd_library/blender/package.py`, `docs/install.md`
- Modify: `src/bsd_library/cli.py`
- Test: `tests/blender/test_package.py`, `tests/test_versions.py`

**Interfaces:**
- Consumes: `build_library` (Task 7), thumbnails (Task 8), the add-on folder (Tasks 11 to 13).
- Produces: `package.extension_tool() -> Path` (the `blender_ext.py` bundled with `bpy`; raises `PackageError` naming the path tried when it is missing); `package.build_extension(out_dir: Path) -> Path` (validates `addon/bsd_gear`, then builds `bsd_gear-<version>.zip`); `package.build_library_zip(catalog: Catalog, out_dir: Path, version: str) -> Path` (a release build with thumbnails, zipped as `bsd-library-<version>.zip` with `NOTICE.md`, `LICENSES/CC0-1.0.txt` and `INSTALL.txt` at its top level).
- Produces: command `python -m bsd_library package --out dist`.
- Produces: `docs/install.md`: add the unzipped library folder under Preferences > Asset Libraries; leave the Asset Browser's import method on `Follow Asset or Preferences`; install the add-on zip with Install from Disk; what Link and Pack do to placed gear.

- [ ] **Step 1: Write the failing tests**

```python
def test_versions_agree():      # the version in pyproject.toml and in blender_manifest.toml are both "0.1.0"

def test_extension_builds_and_validates(bpy, tmp_path):
    z = build_extension(tmp_path)
    names = zipfile.ZipFile(z).namelist()
    assert z.name == "bsd_gear-0.1.0.zip" and "blender_manifest.toml" in names and "core/props.py" in names
    assert not any("__pycache__" in n for n in names)

def test_extension_installs_and_enables(tmp_path):
    # Runs in a child Python process with its own BLENDER_USER_RESOURCES, so the session's add-on is not disturbed.
    # The child calls bpy.ops.extensions.package_install_files(filepath=zip, repo="user_default", enable_on_install=True)
    # and asserts: result == {"FINISHED"}; "bl_ext.user_default.bsd_gear" in bpy.context.preferences.addons.keys();
    # hasattr(bpy.types, "BSD_PT_inspector"). The test asserts the child's return code is 0.

def test_library_zip_holds_only_approved(bpy, tmp_path, fixture_catalog):
    names = zipfile.ZipFile(z := build_library_zip(fixture_catalog, tmp_path, "0.1.0")).namelist()
    assert {"bsd_index.json", "blender_assets.cats.txt", "truss/test.blend", "NOTICE.md", "INSTALL.txt"} <= set(names)
    index = json.loads(zipfile.ZipFile(z).read("bsd_index.json"))
    assert sorted(index["products"]) == ["other.box.2000", "test.box.3000", "test.boxb.2000"]
```

- [ ] **Step 2: Run** `tools/test.sh`. Expected: the new tests FAIL.
- [ ] **Step 3: Implement.**
- [ ] **Step 4: Run** `tools/test.sh`. Expected: PASS in both environments.
- [ ] **Step 5: Commit** `Add packaging for the add-on and the library`.

### Task 15: Proving series: Tomcat Light Duty 12 in and Medium Duty 20.5 in, plated

This task follows the process in the spec's section 8. Entering runs on the lighter tier. The independent check runs on the stronger tier and does not see the first pass's reasoning.

**Files:**
- Create: `catalog/truss/tomcat/ld12-plated.toml`, `catalog/truss/tomcat/md20-plated.toml`, `docs/contact-sheets/truss/tomcat/ld12-plated.svg`, `docs/contact-sheets/truss/tomcat/md20-plated.svg`
- Modify: `catalog/approved.json`, `docs/coverage.md`

**Scope and fixed decisions:**
- Sources, both open and both reachable on 2026-12-26: the maker's data sheets `Box Truss - Light Duty Truss 12" x 12" - Plated` and `Box Truss - Medium Duty Truss 20.5" x 20.5" - Plated`, linked from `https://www.tomcatglobal.com/pages/download-center`, and the product pages under `https://www.tomcatglobal.com/collections/light-duty-12x12-plated` and `https://www.tomcatglobal.com/collections/medium-duty-20-5x20-5-plated`. Every value is read from these at entry time, with its page.
- Series IDs `tomcat.ld12-plated` and `tomcat.md20-plated`. Product IDs use the maker's item code in lowercase without its `TC` prefix, for example `tomcat.ld12-plated.1212-120b`. These IDs are permanent once released.
- Products: for each series the nine straights (item codes ending `024B 030B 036B 048B 060B 072B 096B 120B 144B`) and the five corner blocks (`C2B C3B C4B C5B C6B`), prefixed `1212-` and `2020-`. That is 28 products. Every corner block is `kind = "junction"`.
- `connection_system_published = "Plated"`. `connection_system = "plated-12"` and `"plated-20-5"`: the two series share the maker's name but not a bolt pattern, so they must not count as matching each other.
- Weight is the total printed on the data sheet. The SI value converts the first figure printed; the second figure goes in `published_alt`. The web pages' weight-per-foot figures disagree with the sheets for some lengths; they are recorded in `notes` and never used to work out a total.
- Where the data sheet prints no total weight (expected for 12 ft in both series and 2.5 ft in the 20.5 in series), the product stays `draft` with `not_published = ["weight"]` and a `status_reason`. It is not guessed.
- Where the sheet and the web page give different dimensions for a block, the sheet wins and the other figure goes in `notes`.
- Which faces a 2, 3 or 4 way block opens on is read from the data sheet's drawings. Extents the sheet does not dimension are `estimated` with a `basis` naming the drawing.
- Tube sizes, finishes, bolt-hole centres and joint hardware are entered when printed. The maker does not dimension the brace layout: leave `brace_panels` unset.
- No load figure is entered. `load_document` points at page 2 of each sheet.
- Left for later Tomcat work: spigoted versions; tru, articulated, variable, wedge, hinge and sleeve blocks; base plates; circles.
- Nothing is copied from the maker's documents except facts: no drawings, images or wording.

- [ ] **Step 1: Enter both series** as `draft`, every quantity citing source and page.
- [ ] **Step 2: Run** `python -m bsd_library validate` and `python -m bsd_library check-sources`. Expected: no errors; every source answers 200.
- [ ] **Step 3: Independent check.** A fresh stronger-tier reviewer opens the sources and compares every number, code and name in both files. It returns a table of record, field, catalog value, source value and verdict. Every mismatch is fixed and checked again. Products that pass become `checked`.
- [ ] **Step 4: Build and check.** Run `python -m bsd_library build --out build/library`. Expected: 28 products, no size errors.
- [ ] **Step 5: Contact sheets and coverage.** Run `python -m bsd_library contact-sheet --out docs/contact-sheets` and `python -m bsd_library coverage --out docs/coverage.md`. Look at both sheets: every product has a model, a symbol and its numbers.
- [ ] **Step 6: Commit** `Add Tomcat Light Duty 12 in and Medium Duty 20.5 in plated truss`, push, and open a draft pull request that embeds both contact sheets and lists every estimated detail, every `not_published` fact and every draft product with its reason.
- [ ] **Step 7: Owner review.** Stop here until the owner has reviewed the contact sheets. On approval, set the checked products to `approved`, run `python -m bsd_library approve`, regenerate the contact sheets and the coverage page, commit `Approve Tomcat plated truss after owner review`, and merge.

### Task 16: Continuous checks and release 0.1

**Files:**
- Create: `.github/workflows/ci.yml`, `CHANGELOG.md`
- Modify: `README.md`

**Interfaces:**
- Consumes: the test suite, `validate`, `coverage --check`, `package`.

- [ ] **Step 1: Write `.github/workflows/ci.yml`.** It runs on pull requests and on pushes to `main`. Job `test` on `ubuntu-latest` with matrix `bpy: ['5.2.6', '5.3.1']` and `fail-fast: false`: `actions/checkout@v4`; `actions/setup-python@v5` with `python-version: '3.13'`; `sudo apt-get update && sudo apt-get install -y libegl1 libegl-mesa0 libgl1 libxi6 libxxf86vm1 libxfixes3 libxrender1 libxkbcommon0 libsm6`; `pip install "bpy==${{ matrix.bpy }}" pytest -e .`; `BSD_REQUIRE_BPY=1 pytest -q`; `python -m bsd_library validate`; `python -m bsd_library coverage --out docs/coverage.md --check`.
- [ ] **Step 2: Commit** `Add continuous checks` as a commit holding only this file, and push. If the push is refused because the session may not change workflow files, drop that commit, save the file as `tools/ci.yml`, commit and push that, and tell the owner to move it to `.github/workflows/ci.yml`.
- [ ] **Step 3: Watch the first run.** Expected: both jobs pass. If `import bpy` fails for a missing shared library, add the package that provides the named file to the `apt-get` line and push again.
- [ ] **Step 4: Build the release files** after Task 15 has merged: `python -m bsd_library package --out dist` in `.venv-bl52`. Expected: `dist/bsd_gear-0.1.0.zip` and `dist/bsd-library-0.1.0.zip`; the library holds only approved products.
- [ ] **Step 5: Try the release as a user would**, with a script run in `.venv-bl53` and a fresh `BLENDER_USER_RESOURCES`: unzip the library, add it as an asset library, install the add-on zip, place two 10 ft sections and a corner block, then run Connect, Detail switch and the summary. Expected: no errors, the pieces join, and the total weight equals the sum of the three records.
- [ ] **Step 6: Write `CHANGELOG.md`** for 0.1.0 and add install steps and the coverage link to `README.md`. Commit `Prepare release 0.1.0` and merge through a pull request.
- [ ] **Step 7: Create the release as a draft** on GitHub: tag `v0.1.0` on `main`, both zips attached, notes from the changelog. Publishing it is the owner's step; tell them it is ready.
