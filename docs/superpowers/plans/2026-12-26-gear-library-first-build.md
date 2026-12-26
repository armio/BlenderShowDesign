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
- Datum: straight truss is Z up, length along local +X, origin at the centre of the start end. Corner and junction blocks have their origin where the centre lines of their ways meet.
- One product placed is exactly one Blender object using one mesh.
- Property names start with `bsd_`, use SI units and carry the unit in the name. Once released they never change.
- A model whose bounding box differs from the record by more than 1 mm fails the build.
- IDs are lowercase slugs `brand.series.model`, never renamed or reused.
- Releases contain only `approved` products.
- No allowable-load values are stored anywhere. Wherever weights are totalled, show exactly: `Weights are totals of catalog figures. A qualified person must check any rigging.`
- Nothing is ever labelled safe or approved for use, matching ends included. Two ends count as compatible only when both name the same maker and the same connection system. Every other snap shows a warning.
- Only facts the maker publishes are entered. Maker files, drawings and wording are never copied. No maker CAD or GDTF files, no logos, and nothing from the owner's private inventory or prices goes in the repository.
- Tests use invented products (`test.*`, `other.*`). No real maker figure appears in a test.
- Authorship in every file is `BlenderShowDesign contributors`. No personal names or addresses.
- From the spec: routine stages (collecting sources, entering facts) run on a lighter model tier; verification runs on a stronger tier. This plan's own choice: task implementers run on the lighter tier and task reviewers on the stronger tier.
- Steps marked **Lead** are done by the session running the plan and are not handed to an implementer: they push, open or merge pull requests, wait for the owner, or change a `status`.
- Work lands through pull requests on a branch, never directly on `main`. Tasks 1 to 15 share the branch `claude/gear-library-tooling`, started from the branch that holds this plan. Each series in Task 16 and the release in Task 17 have their own.

## Review Focus

Each line has a test in the tasks named after it.

1. **Mixed and transformed selections**: gear together with cameras, lights, empties and ordinary meshes, and gear that is rotated, parented or scaled. Other objects are ignored and counted as "other". Connect works in world space and warns when an object is scaled. (Tasks 11, 12)
2. **Gear that stands for more than one piece**: a truss with an Array or other Geometry Nodes modifier, or an empty that instances a collection of gear. The summary would count one piece or none. It says how many such objects are selected and that the weight may be incomplete. (Task 11)
3. **The installed library does not match the scene**: missing, moved, without the object's ID, its file deleted, or older than the object (a scene opened on another computer). Inspector shows the object's own data. Detail switch and Refresh change nothing and say why; Refresh never lowers a revision. Nothing raises. (Tasks 11, 13)
4. **Objects that are not as the library left them**: placed with Link, so they cannot be changed, or with `bsd_` properties edited by hand or damaged (text where a number belongs, broken JSON in `bsd_connections`). The panel still draws. Summary counts a bad weight under "without weight". Connect, Detail switch and Refresh skip what they cannot handle with a message and process the rest. (Tasks 6, 11, 12, 13)
5. **Catalog mistakes at entry**: duplicate IDs across files, an SI value that disagrees with the published figure, a published figure that cannot be read, an unknown key such as a load value. The validator reports every problem with file and ID in one run and exits 1; the build refuses to start. (Tasks 3, 7)

## Blender facts tested before planning

Tested on 2026-12-26 with `bpy` 5.2.6 and 5.3.1, no GPU, no display. Results were the same in both.

- `bpy` wheels need Python 3.13. `uv venv --python 3.13` then `uv pip install bpy==<version>`; about 1 GB per environment.
- Set `BLENDER_USER_RESOURCES` to a temporary folder before `import bpy`; extension installs and preferences then stay inside it.
- `bpy.ops.wm.read_factory_settings(use_empty=True)` gives an empty scene in metric units. It also resets preferences (the asset-library list is emptied and `save_version` goes back to 1) and makes every object reference held from before unusable. Classes registered with `bpy.utils.register_class` stay registered.
- After a script changes `location`, rotation, `scale`, `parent` or `obj.data`, `matrix_world` and `dimensions` keep their old values until `bpy.context.view_layer.update()`. Inside an operator called through `bpy.ops` they are current on entry.
- An asset's `preferred_import_method` accepts `'LINK'`, `'APPEND'` and `'PACK'`. `'APPEND_REUSE'` raises unless an experimental preference is on. `'PACK'` is also the default of a new asset library.
- What each route leaves in the scene:

  | Route | Object | Mesh |
  |-------|--------|------|
  | Asset Browser drag with Pack | local, `is_editable` true, asset mark cleared, properties kept | packed: stored in the scene file, one copy shared by every placement, `is_editable` false, `is_linked_packed` true; still there when the library is gone |
  | File > Append, or drag with Append | local | local, a new copy per placement; the second copy's name ends `.001` |
  | Link | `is_editable` false | linked |
  | Linked, then packed by the user | `is_editable` false | packed |

- A Pack drag cannot be run without a screen. Blender's drag code (`view3d_dropboxes.cc`, 5.2 release branch) links and packs the object and then makes the object local. Scripts reproduce it with:

  ```python
  with bpy.data.libraries.load(str(blend), link=True, pack=True) as (src, dst):
      dst.objects = [name]
  obj = dst.objects[0]
  bpy.context.scene.collection.objects.link(obj)
  obj = obj.make_local(clear_liboverride=True, clear_asset_data=True)
  ```

- Writes to an object whose `is_editable` is false raise nothing. They are lost or damage the object when the file is reopened. Always test `is_editable` first.
- A local mesh and a packed mesh may have the same name. `bpy.data.meshes.get((name, None))` returns the local one only, and `bpy.data.meshes.get(name)` may return a plainly linked one. Find a packed mesh with `next((m for m in bpy.data.meshes if m.name == name and m.is_linked_packed), None)`.
- A local copy of one mesh: `with bpy.data.libraries.load(path, link=False) as (src, dst): dst.meshes = [name]`. A mesh kept in the library with `use_fake_user = True` loses that flag on the way, so an unused copy is purged normally. `libraries.load` raises `OSError` when the file is missing or is not a readable `.blend`; a name that is not in the file gives None in `dst.meshes`. `bpy.ops.outliner.orphans_purge(do_recursive=True)` runs in background mode.
- A plainly linked piece keeps its library file's old data in memory until the scene is reopened, and a Pack placement from that file fails once the file has changed on disk.
- The Add Modifier menu's Array adds a Geometry Nodes modifier (type `NODES`). Type `ARRAY` is the menu's `Array (Legacy)`.
- File > Append in a script: `bpy.ops.wm.append(directory=f"{blend}/Object/", filename=name)`. An appended object keeps the location it has in the library file.
- Asset data: `obj.asset_mark()`, then `obj.asset_data.catalog_id`, `.author`, `.description`, `.license`, `.tags.new(name)`, `.use_preferred_import_method`, `.preferred_import_method`. All survive a compressed save.
- `obj.asset_generate_preview()` gives an empty image headless. Use a render: `with bpy.context.temp_override(id=obj): bpy.ops.ed.lib_id_load_custom_preview(filepath=<absolute png>)`. Cycles on CPU renders 256 px at 16 samples in under 1 s; EEVEE took 24 to 46 s.
- Catalog file: `blender_assets.cats.txt` in the library root, `VERSION 1`, then `<uuid>:<path>:<simple name>` per line.
- Asset libraries: `bpy.context.preferences.filepaths.asset_libraries.new(name=..., directory=...)`; read the folder with `getattr(lib, "path", "")`.
- Extension tool: `<bpy package>/<major.minor>/scripts/addons_core/bl_pkg/cli/blender_ext.py` with `validate <dir>` and `build --source-dir <dir> --output-dir <out>`. Install: `bpy.ops.extensions.package_install_files(filepath=zip, repo="user_default", enable_on_install=True)`; the module is then `bl_ext.user_default.bsd_gear`.
- Operators and panels register and run in background mode, and `context.selected_objects` and `context.visible_objects` exist there. Data-block names of 120 characters are kept whole.

## File map

```
pyproject.toml  LICENSE  LICENSES/  NOTICE.md  README.md  CHANGELOG.md
tools/                  environment set-up and the test runner
catalog/                the real catalog: <category>/<brand_id>/<series>.toml, rankings.toml, approved.json
src/bsd_library/        units, model, load, validate, props, approval, coverage, contact_sheet, cli
src/bsd_library/geometry/   mesh primitives and generators; no bpy
src/bsd_library/blender/    build, thumbnails, package; the only modules that import bpy
addon/bsd_gear/         the extension; core/ imports no bpy; core/props.py is an exact copy of src/bsd_library/props.py
tests/                  pure tests;  tests/blender/ needs bpy;  tests/fixtures/catalog/ holds invented products
docs/                   coverage.md, contact-sheets/, install.md
.github/workflows/ci.yml
```

Test modules in `tests/blender/` import shared helpers with `from helpers import ...`; pytest puts a test file's own folder on the import path.

---

### Task 1: Project skeleton and unit parsing

**Files:**
- Create: `pyproject.toml`, `.gitignore`, `LICENSE`, `LICENSES/CC0-1.0.txt`, `NOTICE.md`, `tools/setup_venvs.sh`, `tools/test.sh`, `src/bsd_library/__init__.py`, `src/bsd_library/units.py`, `tests/blender/conftest.py`, `tests/blender/test_smoke.py`
- Modify: `README.md`
- Test: `tests/test_units.py`

**Interfaces:**
- Produces: `units.to_si(published: str) -> tuple[float, str]` (unit is `"mm"`, `"kg"` or `"W"`), `units.resolution(published: str) -> float` (the SI size of the smallest step the figure is printed to), `units.UnitError(ValueError)`, constants `MM_PER_IN = 25.4`, `MM_PER_FT = 304.8`, `KG_PER_LB = 0.45359237`.
- Produces: environments `.venv-bl52` (`bpy==5.2.6`) and `.venv-bl53` (`bpy==5.3.1`), each with `pytest` and this project installed editable. `tools/test.sh` runs `BSD_REQUIRE_BPY=1 pytest -q` in both and fails if either fails.
- Produces: `tests/blender/conftest.py` with session fixture `bpy` (the module) and autouse function fixture `clean_scene`.

Figures `to_si` accepts, and nothing else:

| Form | Examples | `resolution` |
|------|----------|--------------|
| decimal number and unit | `10 ft`, `20.5 in`, `12"`, `3 m`, `290 mm`, `100 lbs`, `1 lb`, `28 kgs`, `28 kg`, `500 W` | one unit of the last printed digit |
| fraction or mixed number and unit | `1/8 in`, `20 1/2 in` | one step of the denominator |
| feet and inches | `10'-0"` | that of the inch part |

- [ ] **Step 1: Create `pyproject.toml`**: project `bsd-library`, version `0.1.0`, `requires-python = ">=3.13"`, no runtime dependencies, setuptools with packages found under `src`, pytest options `testpaths = ["tests"]` and `pythonpath = ["addon"]`. Create an empty `src/bsd_library/__init__.py` now, so that the editable install in Step 2 finds the package. `.gitignore`: `.venv-*/`, `build/`, `dist/`, `__pycache__/`, `.pytest_cache/`.
- [ ] **Step 2: Write `tools/setup_venvs.sh` and `tools/test.sh`**, then run `tools/setup_venvs.sh`. Expected: `.venv-bl52/bin/python -c "import bpy; print(bpy.app.version_string)"` prints `5.2.6 LTS` and the same in `.venv-bl53` prints `5.3.1`.
- [ ] **Step 3: Write the failing tests** in `tests/test_units.py`

```python
@pytest.mark.parametrize("text,value,unit", [
    ("10 ft", 3048.0, "mm"), ("2.5 ft", 762.0, "mm"), ("12 in", 304.8, "mm"),
    ('12"', 304.8, "mm"), ("10'-0\"", 3048.0, "mm"), ("1/8 in", 3.175, "mm"),
    ("20.5 in", 520.7, "mm"), ("20 1/2 in", 520.7, "mm"), ("3 m", 3000.0, "mm"), ("290 mm", 290.0, "mm"),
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
    assert resolution("1/8 in") == pytest.approx(3.175)
    assert resolution("10'-0\"") == pytest.approx(25.4)
```

- [ ] **Step 4: Run** `.venv-bl53/bin/pytest tests/test_units.py -q`. Expected: FAIL, `units` not found.
- [ ] **Step 5: Implement `units.py`** to the signatures and the table above.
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

### Task 2: Catalog model and loader

**Files:**
- Create: `src/bsd_library/model.py`, `src/bsd_library/load.py`, `tests/fixtures/catalog/truss/test/box.toml`, `tests/fixtures/catalog/truss/test/boxb.toml`, `tests/fixtures/catalog/truss/other/box.toml`, `tests/conftest.py`
- Test: `tests/test_load.py`

**Interfaces:**
- Consumes: nothing from Task 1.
- Produces, all frozen dataclasses in `model.py`:
  - `Quantity(value: float, unit: str, published: str | None, published_alt: str | None, source: str | None, page: str | None, estimated: bool, basis: str | None)`
  - `Source(key, url, title, edition, retrieved, access)`, all `str`
  - `Series(id, brand, brand_id, name, category, profile, connection_system, connection_system_published, joint_hardware, finishes: tuple[str, ...], cross_section_reference, width: Quantity | None, height: Quantity | None, chord_od: Quantity | None, chord_wall: Quantity | None, brace_od: Quantity | None, diagonal_faces: str | None, load_source: str | None, load_page: str | None, not_published: tuple[str, ...], sources: dict[str, Source], file: str)`
  - `Product(id, series: Series, kind, name, part_numbers: tuple[str, ...], length: Quantity | None, size: dict[str, Quantity], extent: dict[str, Quantity], ways: tuple[str, ...], brace_panels: int | None, weight: Quantity | None, power: Quantity | None, status, status_reason: str | None, rev: int, discontinued: bool, not_published: tuple[str, ...], notes: str | None)`
  - `Problem(level: str, file: str, id: str | None, message: str)` with `level` `"error"` or `"warning"`
  - `Catalog(series: tuple[Series, ...], products: tuple[Product, ...], problems: tuple[Problem, ...], raw_keys: dict[str, tuple[tuple[str | None, str], ...]])`
- Produces: `load.load_catalog(root: Path) -> Catalog`. It reads `<root>/*/*/*.toml` in sorted order and nothing else.
  - A quantity table carries its SI value under `mm`, `kg` or `w`; `Quantity.unit` is then `"mm"`, `"kg"` or `"W"`, as `to_si` spells them. `load_document = { source, page }` fills `load_source` and `load_page`.
  - `Series.file`, `Problem.file` and the keys of `raw_keys` are the same string: the file's path relative to `root` with forward slashes, for example `truss/test/box.toml`.
  - `raw_keys` lists what the loader did not recognise, as `(owner, key)`: the owner is the series ID for a key under `[series]`, the product ID for a key in a product, and None elsewhere; a key inside a quantity is dotted, for example `weight.max`.
  - It never raises on bad content. A file that cannot be parsed, or has no `[series]` table, adds an error `Problem` and is left out; the other files still load. A product without an `id` is left out with an error. A missing text field loads as None where its type is `str | None` (`diagonal_faces` included) and as an empty string where its type is `str`; a missing `rev` loads as 0. A field of the wrong type, or a quantity without its SI key, loads as None and adds an error naming the field.
- Produces in `tests/conftest.py`, all session scope: `fixtures_dir` (the path `tests/fixtures/catalog`), `fixture_catalog` (`load_catalog` of it), and `mutate`, a function `mutate(dest: Path, *edits: tuple[str, str, str]) -> Catalog`. It copies the contents of `fixtures_dir` into `dest`, applies each edit `(file relative to dest, old, new)` in order, asserting that `old` occurs exactly once in that file at that moment, and returns `load_catalog(dest)`.

The catalog format, as the first fixture file. This file is also the worked example for people entering data. `cross_section_reference` says whether the maker's width and height are outside dimensions or the distances between chord centre lines.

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
cross_section_reference = "outside"           # outside | centres: what width and height measure
width  = { mm = 300.0, published = "300 mm", source = "ds", page = "1" }
height = { mm = 300.0, published = "300 mm", source = "ds", page = "1" }
chord_od   = { mm = 50.0, published = "50 mm", source = "ds", page = "1" }
chord_wall = { mm = 3.0, estimated = true, basis = "scaled from the end view, ds p1" }
brace_od   = { mm = 25.0, published = "25 mm", source = "ds", page = "1" }
diagonal_faces = "all"                        # all | sides | top-bottom: the faces that carry diagonal braces
load_document = { source = "ds", page = "2" }
not_published = ["brace_panels"]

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
ways = ["+x", "-x", "+y"]                     # faces that take a truss end: +x -x +y -y +z -z
size = { x = { mm = 320.0, published = "320 mm", source = "ds", page = "1" }, y = { mm = 310.0, published = "310 mm", source = "ds", page = "1" }, z = { mm = 300.0, published = "300 mm", source = "ds", page = "1" } }
# distance from the origin to each face; omitted faces are half the published size
extent = { "+x" = { mm = 160.0, estimated = true, basis = "plates on both x faces, ds p1 drawing" }, "-x" = { mm = 160.0, estimated = true, basis = "same" }, "+y" = { mm = 160.0, estimated = true, basis = "plate on +y only" }, "-y" = { mm = 150.0, estimated = true, basis = "no plate" } }
weight = { kg = 8.0, published = "8 kg", source = "ds", page = "1" }
status = "draft"
status_reason = "waiting for the second check"
rev = 3
```

Optional product keys the example does not show: `brace_panels` (whole number), `power` (a quantity under `w`), `notes` (text), `discontinued` (true or false).

The other two fixture files copy this one's `schema` line and its `[series]` and `[[source]]` tables and change only the lines listed. Each has exactly one product.

| File | Changed series and source lines | Its product |
|------|--------------------------------|-------------|
| `truss/test/boxb.toml` | `id = "test.boxb"`, `name = "Test Box B"`, `connection_system = "test-pin-300"`, `connection_system_published = "Pinned"`, `joint_hardware = "4 pins per joint"`, `url = "https://example.invalid/test-box-b.pdf"`, `title = "Test Box B data sheet"` | `id = "test.boxb.2000"`, `kind = "straight"`, `name = "2 m straight"`, `length = { mm = 2000.0, published = "2 m", source = "ds", page = "1" }`, `weight = { kg = 14.0, published = "14 kg", source = "ds", page = "1" }`, `status = "approved"`, `rev = 1` |
| `truss/other/box.toml` | `id = "other.box"`, `brand = "Other Brand"`, `brand_id = "other"`, `name = "Other Box"`, `url = "https://example.invalid/other-box.pdf"`, `title = "Other Box data sheet"` | the same with `id = "other.box.2000"` and `kg = 15.0, published = "15 kg"` |

- [ ] **Step 1: Write the fixtures and the failing tests**

```python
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
```

- [ ] **Step 2: Run** `.venv-bl53/bin/pytest tests/test_load.py -q`. Expected: FAIL.
- [ ] **Step 3: Implement `model.py`, `load.py` and the fixtures in `tests/conftest.py`.**
- [ ] **Step 4: Run** again. Expected: PASS.
- [ ] **Step 5: Commit** `Add catalog model and loader`.

### Task 3: Validation, source check and command line

**Files:**
- Create: `src/bsd_library/validate.py`, `src/bsd_library/cli.py`, `src/bsd_library/__main__.py`
- Test: `tests/test_validate.py`, `tests/test_cli.py`

**Interfaces:**
- Consumes: `Catalog`, `Problem`, `Quantity`, and fixtures `fixture_catalog`, `fixtures_dir`, `mutate(dest, *edits) -> Catalog` (Task 2); `to_si`, `resolution` (Task 1). The fixture file `tests/fixtures/catalog/truss/test/box.toml` shows the format.
- Produces: `validate.validate(catalog: Catalog) -> list[Problem]`. It returns `catalog.problems` first, then its own.
- Produces: `validate.check_sources(catalog: Catalog, fetch: Callable[[str], int]) -> list[Problem]`. `fetch` returns the final HTTP status after redirects. Each distinct URL is fetched once. Any status other than 200 is an error naming the status; an exception from `fetch` is an error carrying its text.
- Produces: `cli.main(argv: list[str]) -> int`, and commands `python -m bsd_library validate [--catalog DIR]` and `python -m bsd_library check-sources [--catalog DIR]`. `--catalog` defaults to `catalog` here and in every later command. Each prints one line per problem as `file: id: level: message` and returns 1 if any problem is an error. The command's own `fetch` uses GET, returns the code of an HTTP error instead of raising, and sends the client name `bsd-library-check` and nothing else about the user.

Rules. `validate` checks all of them on every product and returns every problem; it never stops at the first.

| Rule | Error when |
|------|-----------|
| ID | not `brand.series.model` in lowercase letters, digits and hyphens; longer than 40 characters; does not start with its series ID; used twice anywhere (the message names both files) |
| Names | the display name `"<brand> <series name> <product name>"` is longer than 120 characters or used twice |
| Enums | `profile` not one of `box`, `triangle`, `ladder`, `pre-rig`, `other`; `cross_section_reference` not `outside` or `centres`; `diagonal_faces` given and not `all`, `sides` or `top-bottom`; `kind` not `straight` or `junction`; `status` not `draft`, `checked` or `approved`; `access` not `open` or `registration`; a `ways` entry not one of `+x -x +y -y +z -z`; `ways` not 2 to 6 distinct faces; `rev` below 1. An absent `profile` or `cross_section_reference` is left to the Required rule, and `ways` is checked only on a junction that has it |
| Required | a straight lacks `length`; a junction lacks `ways` or any axis of `size`; any product lacks `weight`; a series lacks `profile`, `cross_section_reference`, `width`, `height` or either connection-system field; a `box` series lacks `chord_od` or `brace_od` |
| Published | a quantity that is not estimated lacks `published`, `source` or `page`, or names a source key that does not exist |
| Estimated | an estimated quantity lacks `basis` or has `published`; `length`, `width`, `height`, `size` or `weight` is estimated; `chord_od` is estimated on a series measured between `centres` |
| Audit | `published` or `published_alt` cannot be read by `to_si` or is in a different kind of unit; `published` differs from the SI value by more than 0.05 mm, 0.005 kg or 0.5 W; `published_alt` differs from the SI value by one or more of its own `resolution` |
| Extent | for a junction axis that has `size`, the two extents (each defaulting to half the size) do not add up to the size within 0.1 mm |
| Sources | `url` is not `https`; `retrieved` is not an ISO date; `load_document` names a missing source |
| Unknown keys | any entry in `raw_keys` |

A missing Required fact is allowed, with no error, only on a product whose `status` is `draft`, which has a `status_reason`, and where the field is named in `not_published`: the product's own list for a product field, the series' list for a series field. A missing series field is reported once per product of that series that does not meet this.

`validate` never raises, whatever the loader left as None.

Warning, not error: `published_alt` differs from the SI value by between half and one of its `resolution`. Makers round the second figure both ways.

- [ ] **Step 1: Write the failing tests**

```python
BOX, BOXB = "truss/test/box.toml", "truss/test/boxb.toml"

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
```

`tests/test_cli.py`: `main(["validate", "--catalog", str(fixtures_dir)]) == 0`; on a `mutate` copy with a duplicated ID it returns 1 and the captured output contains `truss/test/box.toml` and `test.box.3000`.

- [ ] **Step 2: Run** `.venv-bl53/bin/pytest tests/test_validate.py tests/test_cli.py -q`. Expected: FAIL.
- [ ] **Step 3: Implement** `validate.py`, `cli.py`, `__main__.py`.
- [ ] **Step 4: Run** again. Expected: PASS.
- [ ] **Step 5: Commit** `Add catalog validation and command line`.

### Task 4: Mesh primitives and the box-truss straight generator

**Files:**
- Create: `src/bsd_library/geometry/__init__.py`, `src/bsd_library/geometry/mesh.py`, `src/bsd_library/geometry/truss_box.py`
- Test: `tests/test_mesh.py`, `tests/test_truss_box.py`

**Interfaces:**
- Consumes: `Product`, `Series`, `Quantity` (Task 2; read `src/bsd_library/model.py`); fixture `fixture_catalog`. Quantities are in mm; meshes are in metres.
- Produces in `mesh.py`, all lengths in metres, `Vec3 = tuple[float, float, float]`:
  - `MeshData(vertices: tuple[Vec3, ...], faces: tuple[tuple[int, ...], ...])`
  - `tube(p0: Vec3, p1: Vec3, od: float, sides: int) -> MeshData`, a closed prism whose vertices lie on the circle of diameter `od`. `sides` must be a multiple of 4. For a tube along a main axis the first ring vertex lies on another main axis, so the bounding box across the tube is exactly `od`.
  - `box(lo: Vec3, hi: Vec3) -> MeshData`, a closed box of 8 vertices and 6 four-sided faces; `merge(parts: Iterable[MeshData]) -> MeshData`, `bounds(mesh: MeshData) -> tuple[Vec3, Vec3]`
  - `digest(mesh: MeshData) -> str`, 8 hex characters of SHA-256 over vertices rounded to 1e-6 and the faces
- Produces in `geometry/__init__.py`:
  - `Connection(name: str, pos: Vec3, dir: Vec3, up: Vec3)`
  - `Generated(standard: MeshData, simple: MeshData, symbol: tuple[tuple[tuple[float, float], ...], ...], connections: tuple[Connection, ...], expected_lo: Vec3, expected_hi: Vec3, estimated: tuple[str, ...])`
  - `SIZE_TOLERANCE_M = 0.001` and `size_errors(gen: Generated) -> list[str]`, empty when both meshes' bounds are within the tolerance of the expected box on every axis
- Produces in `geometry/__init__.py`: `section_outside(series: Series) -> tuple[float, float]`, the outside width and height in metres: the published figures when `cross_section_reference` is `outside`, each plus `chord_od` when it is `centres`.
- Produces: `truss_box.generate_straight(product: Product) -> Generated`. The caller guarantees `length`, and the series' `width`, `height`, `chord_od` and `brace_od`.

Geometry decisions for the straight, with outside width W and outside height H from `section_outside`, length L, chord diameter d and brace diameter b:
- Four chords (12 sides) along +X from x = 0 to x = L, centred at y = ±(W − d)/2, z = ±(H − d)/2.
- At each end a square frame of four brace tubes (8 sides) joining neighbouring chord centres, in the planes x = b/2 and x = L − b/2.
- Bracing uses tubes of 8 sides between the two chord centres of a face. With n panels the nodes are at x_i = b/2 + i·(L − b)/n. n is `product.brace_panels` when given, else `max(1, round(L / H))` with `"brace_panels"` added to `estimated`.
- A face with diagonals has n of them: diagonal i runs from the chord with the lower y (or lower z, on a side face) at x_i to the other chord at x_i+1 when i is even, and the other way when i is odd. A face without diagonals has a straight member across it at each inner node, x_1 to x_n−1.
- `series.diagonal_faces` says which faces have diagonals: `all`; `sides`, the two vertical faces at y = ±(W − d)/2; `top-bottom`, the two horizontal faces. When it is None all four get diagonals and `"diagonal_faces"` is added to `estimated`.
- No part of either mesh lies outside x = 0 to L. `estimated` names only what the generator itself assumed.
- `simple`: the four chords with 4 sides and nothing else.
- `symbol`: the first polyline is the closed outline `(0, −W/2) (L, −W/2) (L, W/2) (0, W/2)` and back to the start. The second and third are the inner edges of the two chords seen from above. The rest is the top face's bracing: one zigzag polyline through its nodes when that face has diagonals, otherwise one two-point polyline per straight member.
- `connections`: `end_a` at `(0, 0, 0)` with dir `(−1, 0, 0)`, and `end_b` at `(L, 0, 0)` with dir `(1, 0, 0)`; both with up `(0, 0, 1)`.
- Expected box: `(0, −W/2, −H/2)` to `(L, W/2, H/2)`.

- [ ] **Step 1: Write the failing tests** (`product` is `test.box.3000` from `fixture_catalog`)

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

def test_straight_matches_record(fixture_catalog):
    g = generate_straight(product)
    assert size_errors(g) == []
    assert g.expected_lo == pytest.approx((0, -0.15, -0.15), abs=1e-9) and g.expected_hi == pytest.approx((3, 0.15, 0.15), abs=1e-9)
    for i in (0, 1):
        assert bounds(g.simple)[i] == pytest.approx(g.expected_lo if i == 0 else g.expected_hi, abs=1e-9)
        assert bounds(g.standard)[i] == pytest.approx(bounds(g.simple)[i], abs=1e-9)
    assert len(g.simple.faces) < len(g.standard.faces) / 4

def test_centre_line_sizes_grow_the_box_by_one_chord(fixture_catalog):
    centres = dataclasses.replace(product, series=dataclasses.replace(product.series, cross_section_reference="centres"))
    g = generate_straight(centres)
    assert size_errors(g) == [] and g.expected_hi == pytest.approx((3, 0.175, 0.175), abs=1e-9)

def test_straight_connections_and_symbol(fixture_catalog):
    g = generate_straight(product)
    assert [(c.name, c.pos, c.dir, c.up) for c in g.connections] == [
        ("end_a", (0.0, 0.0, 0.0), (-1.0, 0.0, 0.0), (0.0, 0.0, 1.0)),
        ("end_b", (3.0, 0.0, 0.0), (1.0, 0.0, 0.0), (0.0, 0.0, 1.0))]
    assert [c for point in g.symbol[0] for c in point] == pytest.approx([0, -0.15, 3, -0.15, 3, 0.15, 0, 0.15, 0, -0.15], abs=1e-9)

def test_estimates_are_named(fixture_catalog):
    assert generate_straight(product).estimated == ("brace_panels",)
    assert generate_straight(dataclasses.replace(product, brace_panels=6)).estimated == ()
    unknown = dataclasses.replace(product, series=dataclasses.replace(product.series, diagonal_faces=None))
    assert generate_straight(unknown).estimated == ("brace_panels", "diagonal_faces")

def test_diagonals_only_on_the_side_faces(fixture_catalog):        # 10 panels, so 9 straight members on top
    sides = dataclasses.replace(product, series=dataclasses.replace(product.series, diagonal_faces="sides"))
    g, full = generate_straight(sides), generate_straight(product)
    assert size_errors(g) == [] and len(g.standard.faces) < len(full.standard.faces) and len(full.symbol) == 4
    assert len(g.symbol) == 3 + 9 and all(len(line) == 2 and line[0][0] == line[1][0] for line in g.symbol[3:])

def test_same_record_same_mesh(fixture_catalog):
    assert digest(generate_straight(product).standard) == digest(generate_straight(product).standard)

def test_size_errors_catches_two_millimetres(fixture_catalog):
    g = generate_straight(product)
    bad = dataclasses.replace(g, expected_hi=(g.expected_hi[0] + 0.002, g.expected_hi[1], g.expected_hi[2]))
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
- Consumes, from `src/bsd_library/geometry/` (Task 4): `MeshData`, `tube(p0, p1, od, sides)`, `box(lo, hi)` (6 four-sided faces), `merge(parts)`, `bounds(mesh)`, `Generated`, `Connection(name, pos, dir, up)`, `size_errors(gen)`, and `truss_box.generate_straight(product)`; `Product` (Task 2); fixture `fixture_catalog`.
- Produces: `junction.generate_junction(product: Product) -> Generated`. The caller guarantees `ways`, all three axes of `size` and the series' `chord_od`.
- Produces: `geometry.generate(product: Product) -> Generated`, which picks by `(series.profile, product.kind)` and raises `NotImplementedError` naming the pair for anything but box straights and box junctions; and `geometry.has_generator(product: Product) -> bool`, true for exactly the pairs `generate` supports. It reads only the profile and the kind, so it is safe on a record that lacks facts.

Geometry decisions, with the product's extents e(face) and chord diameter d:
- The origin is where the centre lines of the ways meet. Each extent is the distance from the origin to that face of the block; it defaults to half the published size on its axis when the record does not give it.
- Expected box: `(−e(-x), −e(-y), −e(-z))` to `(e(+x), e(+y), e(+z))`.
- `standard`: twelve chord tubes (12 sides, diameter d) along the twelve edges of the expected box, each running the full length of its edge and set in by d/2 so that the frame's outside is exactly the expected box. Plates and gussets are not modelled.
- `simple`: one closed box, the expected box.
- `symbol`: one closed rectangle, the expected box in plan.
- `connections`: one per way in the order of `ways`, named by its face (`"+x"`), at the extent on that axis, dir pointing outward, up `(0, 0, 1)` for horizontal faces and `(1, 0, 0)` for `+z` and `-z`.
- `estimated` always includes `"frame_layout"`, plus `"extent_default"` when any extent was defaulted.

- [ ] **Step 1: Write the failing tests** (`corner` is `test.box.c3`, `straight` is `test.box.3000`)

```python
def test_junction_matches_record(fixture_catalog):
    g = generate_junction(corner)
    assert size_errors(g) == []
    assert g.expected_lo == pytest.approx((-0.16, -0.15, -0.15), abs=1e-9) and g.expected_hi == pytest.approx((0.16, 0.16, 0.15), abs=1e-9)
    assert bounds(g.standard)[0] == pytest.approx(g.expected_lo, abs=1e-9) and bounds(g.standard)[1] == pytest.approx(g.expected_hi, abs=1e-9)
    assert len(g.simple.faces) == 6

def test_junction_connections(fixture_catalog):
    g = generate_junction(corner)
    assert [(c.name, c.dir) for c in g.connections] == [
        ("+x", (1.0, 0.0, 0.0)), ("-x", (-1.0, 0.0, 0.0)), ("+y", (0.0, 1.0, 0.0))]
    assert [x for c in g.connections for x in c.pos] == pytest.approx([0.16, 0, 0, -0.16, 0, 0, 0, 0.16, 0], abs=1e-9)

def test_junction_flags_estimates(fixture_catalog):
    assert generate_junction(corner).estimated == ("frame_layout", "extent_default")   # z extents were defaulted

def test_dispatch(fixture_catalog):
    assert generate(straight).connections[0].name == "end_a" and generate(corner).connections[0].name == "+x"
    assert has_generator(straight) and has_generator(corner)

def test_dispatch_rejects_unknown_shape(fixture_catalog):
    p = dataclasses.replace(straight, series=dataclasses.replace(straight.series, profile="triangle"))
    with pytest.raises(NotImplementedError, match="triangle"): generate(p)
    assert not has_generator(p) and has_generator(dataclasses.replace(straight, length=None))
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
- Consumes: `Product` (Task 2), `Generated`, `Connection` and `generate(product)` (Tasks 4 and 5, in `src/bsd_library/geometry/__init__.py`); fixture `fixture_catalog`.
- Produces: `props.py`, which imports only the standard library because the add-on carries an exact copy:
  - `INDEX_FILENAME = "bsd_index.json"`, `INDEX_SCHEMA = 1`, `USER_KEYS = ("bsd_finish", "bsd_detail")`, `KEYS` (the names below, in order)
  - `build_props(product, gen, library_version: str) -> dict[str, str | int | float]`
  - `is_gear(obj) -> bool`: true when `obj.get("bsd_id")` is a non-empty string. `obj` is anything with `.get`.
  - `read_str(obj, key) -> str | None`, `read_float(obj, key) -> float | None`, `read_json(obj, key, default)`. None of them raises on a missing, mistyped or damaged value. `read_json` returns `default` when the text does not parse or the parsed value is not of the same type (list or dict) as `default`.

| Property | Type | Content |
|----------|------|---------|
| `bsd_id`, `bsd_name`, `bsd_brand`, `bsd_series`, `bsd_category`, `bsd_kind`, `bsd_status` | text | from the record; `bsd_series` is the series name |
| `bsd_rev` | whole number | record revision |
| `bsd_weight_kg`, `bsd_power_w` | number | |
| `bsd_length_mm`, `bsd_width_mm`, `bsd_height_mm` | number | overall size: the expected box on x, y, z in mm |
| `bsd_finish` | text | the first offered finish; the user may change it |
| `bsd_finishes`, `bsd_part_numbers`, `bsd_estimated`, `bsd_not_published` | JSON list of text | `bsd_estimated` is the sorted names of the record's estimated quantities (`chord_wall`, `extent`) and of `gen.estimated`; `bsd_not_published` joins the series' list and the product's |
| `bsd_connection_maker`, `bsd_connection_system`, `bsd_connection_system_published`, `bsd_joint_hardware` | text | maker is `brand_id` |
| `bsd_connections` | JSON list | `{"name", "pos", "dir", "up"}` in metres |
| `bsd_symbol` | JSON object | `{"unit": "m", "polylines": [...]}` |
| `bsd_detail` | text | `"standard"` or `"simple"`; starts as `"standard"` |
| `bsd_sources` | JSON list | `{"title", "edition", "url", "access", "retrieved"}` |
| `bsd_load_doc` | JSON object | `{"title", "edition", "page", "url"}` |
| `bsd_library_version` | text | version of the build |

A text, number or JSON-object property with no value in the record is left out. JSON-list properties are always present and may be `[]`.

- [ ] **Step 1: Write the failing tests** (`product` is `test.box.3000`)

```python
def test_build_props(fixture_catalog):
    p = build_props(product, generate(product), "0.1.0")
    assert p["bsd_id"] == "test.box.3000" and p["bsd_rev"] == 1 and p["bsd_weight_kg"] == 20.0
    assert (p["bsd_length_mm"], p["bsd_width_mm"], p["bsd_height_mm"]) == pytest.approx((3000.0, 300.0, 300.0))
    assert p["bsd_connection_maker"] == "test" and p["bsd_connection_system"] == "test-plate-300"
    assert p["bsd_finish"] == "natural aluminium" and p["bsd_detail"] == "standard"
    assert json.loads(p["bsd_connections"])[1] == {"name": "end_b", "pos": [3.0, 0.0, 0.0], "dir": [1.0, 0.0, 0.0], "up": [0.0, 0.0, 1.0]}
    assert json.loads(p["bsd_load_doc"])["page"] == "2" and "bsd_power_w" not in p
    assert json.loads(p["bsd_estimated"]) == ["brace_panels", "chord_wall"]
    assert set(p) <= set(KEYS) and all(isinstance(v, (str, int, float)) for v in p.values())

def test_values_the_record_lacks_are_left_out(fixture_catalog):
    bare = dataclasses.replace(product, weight=None, part_numbers=(),
                               series=dataclasses.replace(product.series, finishes=(), joint_hardware="", load_source=None, load_page=None))
    p = build_props(bare, generate(bare), "0.1.0")
    assert not {"bsd_weight_kg", "bsd_finish", "bsd_joint_hardware", "bsd_load_doc"} & set(p)
    assert p["bsd_finishes"] == "[]" and p["bsd_part_numbers"] == "[]"

def test_no_load_values_in_props():
    assert not any("load" in k and k != "bsd_load_doc" for k in KEYS)

def test_readers_never_raise():                            # Review Focus 4
    obj = {"bsd_id": "x.y.z", "bsd_weight_kg": "heavy", "bsd_connections": "[{broken", "bsd_symbol": "5"}
    assert is_gear(obj) and read_float(obj, "bsd_weight_kg") is None
    assert read_json(obj, "bsd_connections", []) == [] and read_json(obj, "bsd_symbol", {}) == {}
    assert read_str(obj, "bsd_name") is None and not is_gear({}) and not is_gear({"bsd_id": 7})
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
- Consumes: `load_catalog`, `validate`, `Catalog`, fixtures `fixture_catalog` and `mutate` (Tasks 2 and 3); `generate`, `has_generator`, `size_errors`, `digest`, `merge` (Tasks 4 and 5); `build_props`, `INDEX_FILENAME`, `INDEX_SCHEMA` (Task 6); `cli.main` (Task 3). Read their modules under `src/bsd_library/` for the signatures.
- Produces: `build.build_library(catalog: Catalog, out_dir: Path, *, release: bool, library_version: str, thumb_dir: Path | None = None) -> BuildReport` with `BuildReport(files: list[Path], products: list[str], skipped: dict[str, str])`. It raises `BuildError` listing every problem when the catalog has a validation error or any model fails `size_errors`, and writes nothing in that case. **It replaces the open Blender scene and resets preferences**: every object reference and registered asset library from before the call is gone.
- Produces: `build.CATALOG_NAMESPACE = uuid.UUID("b11069b6-7bad-4647-9b9c-d8add338c693")`; `build.catalog_uuid(path: str) -> str` is `uuid5` of that namespace and the path.
- Produces: command `python -m bsd_library build --out DIR [--catalog DIR] [--release] [--thumbs DIR]`. The library version is `importlib.metadata.version("bsd-library")`. Without `--thumbs` no thumbnails are rendered. It prints one line per product: `built <id>` or `skipped <id>: <reason>`.
- Produces in `tests/blender/helpers.py`: names `NAME = "Test Brand Test Box 300 3 m straight"`, `NAME_B = "Test Brand Test Box B 2 m straight"`, `NAME_OTHER = "Other Brand Other Box 2 m straight"`; `place(blend: Path, name: str) -> Object`, which does what a Pack drag does (the code is in "Blender facts") and returns the local object; `place_appended(blend, name) -> Object` (File > Append; returns the object it added); `place_linked(blend, name) -> Object` and `place_packed_raw(blend, name) -> Object` (`libraries.load` with `link=True`, the second also `pack=True`, object put in the scene and left as it is); `select_only(*objs)`; `register_library(path: Path, name: str = "BSD Test")`.
- Produces in `tests/blender/conftest.py`: session fixture `built_library -> Path` (the fixture catalog built with `release=False` and no thumbnails into a `tmp_path_factory` folder), fixture `blend -> Path` (`built_library / "truss/test.blend"`), and function fixture `registered_library -> Path` (registers `built_library` as an asset library after the per-test scene reset).

What the build writes into `out_dir`:
- One file per category and brand: `<category>/<brand_id>.blend`, saved compressed with `preferences.filepaths.save_version = 0` (set again after each scene reset), holding every built product of that brand and category. A brand with no built product gets no file.
- Per product: mesh `<id>@<digest>` (standard), mesh `<id>@<digest>.simple` with `use_fake_user = True`, where the digest is taken over both meshes merged, and one object named `"<brand> <series name> <product name>"` using the standard mesh, in the scene at the origin. The object carries `build_props(...)` as custom properties and is marked as an asset with catalog `<Category>/<Brand>/<Series name>` (category with its first letter in upper case), author `BlenderShowDesign contributors`, license `CC0-1.0`, a one-line description, tags for category, brand, series, kind and `bsd`, plus `status:<status>` when not approved, and `use_preferred_import_method = True` with `preferred_import_method = 'PACK'`.
- `blender_assets.cats.txt` with one line per catalog path and each parent path, sorted, UUIDs from `catalog_uuid`.
- `bsd_index.json`: `{"schema": 1, "library_version": ..., "products": {id: {"rev", "file", "object", "mesh", "mesh_simple", "status", "props"}}}` with sorted keys and no timestamps. `file` is relative to the library root with forward slashes.
- Before writing, it deletes the `.blend` files named in an index already in `out_dir`, with that index and the catalog file. Nothing else in the folder is touched.

Which products are built:
- With `release=True` only `approved` products; the rest go to `BuildReport.skipped` with their status as the reason.
- A product whose shape has no generator is skipped with the reason `no generator: <profile> <kind>`. This is checked first, with `has_generator`.
- A product that lacks a fact its generator needs (a straight without `length`; a junction without `ways` or an axis of `size`; a series without `width`, `height`, `chord_od` or `brace_od`) is skipped with the reason `draft: no <field>`, naming the first one missing in that order. Validation only lets a draft be in that state. A product without a weight is built.
- `thumb_dir=None` renders nothing. Task 8 fills this in.

- [ ] **Step 1: Write the helpers and the failing tests**

```python
# tests/blender/test_build.py
BOX = "truss/test/box.toml"
def build(cat, out, release=False):
    return build_library(cat, out, release=release, library_version="0.1.0")

def test_build_writes_library(built_library):
    assert (built_library / "truss/test.blend").exists() and (built_library / "truss/other.blend").exists()
    index = json.loads((built_library / "bsd_index.json").read_text())
    assert index["schema"] == 1 and len(index["products"]) == 5
    e = index["products"]["test.box.3000"]
    assert e["file"] == "truss/test.blend" and e["object"] == NAME
    assert re.fullmatch(r"test\.box\.3000@[0-9a-f]{8}", e["mesh"]) and e["mesh_simple"] == e["mesh"] + ".simple"
    assert e["props"]["bsd_weight_kg"] == 20.0

def test_catalog_file(built_library):
    lines = (built_library / "blender_assets.cats.txt").read_text().splitlines()
    assert lines[0] == "VERSION 1"
    assert f"{catalog_uuid('Truss/Test Brand/Test Box 300')}:Truss/Test Brand/Test Box 300:Truss-Test Brand-Test Box 300" in lines

def test_release_holds_only_approved(tmp_path, fixture_catalog):
    report = build(fixture_catalog, tmp_path, release=True)
    assert sorted(report.products) == ["other.box.2000", "test.box.3000", "test.boxb.2000"]
    assert report.skipped == {"test.box.1000": "checked", "test.box.c3": "draft"}

def test_build_is_repeatable(tmp_path, fixture_catalog):
    build(fixture_catalog, tmp_path / "a"); build(fixture_catalog, tmp_path / "b")
    assert (tmp_path / "a/bsd_index.json").read_bytes() == (tmp_path / "b/bsd_index.json").read_bytes()

def test_rebuild_removes_files_it_no_longer_writes(tmp_path, fixture_catalog):
    build(fixture_catalog, tmp_path)
    other = tuple(p for p in fixture_catalog.products if p.series.brand_id == "other")
    build(dataclasses.replace(fixture_catalog, products=other), tmp_path)
    assert not (tmp_path / "truss/test.blend").exists() and (tmp_path / "truss/other.blend").exists()
    assert not list(tmp_path.rglob("*.blend1"))

def test_build_refuses_invalid_catalog(mutate, tmp_path):          # Review Focus 5
    cat = mutate(tmp_path / "cat", (BOX, 'id = "test.box.1000"', 'id = "test.box.3000"'))
    with pytest.raises(BuildError, match="used twice"): build(cat, tmp_path / "out")
    assert not (tmp_path / "out").exists() or not any((tmp_path / "out").iterdir())

def test_draft_without_size_is_skipped_not_fatal(mutate, tmp_path):
    cat = mutate(tmp_path / "cat", (BOX, "size = { x =", "#size = { x ="),
                 (BOX, 'status_reason = "waiting for the second check"', 'status_reason = "size not printed"\nnot_published = ["size"]'))
    report = build(cat, tmp_path / "out")
    assert report.skipped == {"test.box.c3": "draft: no size"} and len(report.products) == 4

def test_shape_without_a_generator_is_skipped(tmp_path, fixture_catalog):      # test.box.1000 is checked, so no approval rule applies
    p = next(p for p in fixture_catalog.products if p.id == "test.box.1000")
    tri = dataclasses.replace(p, series=dataclasses.replace(p.series, profile="triangle", chord_od=None))
    report = build(dataclasses.replace(fixture_catalog, products=(tri,)), tmp_path)
    assert report.products == [] and report.skipped == {"test.box.1000": "no generator: triangle straight"}
    assert not (tmp_path / "truss/test.blend").exists()

def test_asset_metadata(bpy, blend):
    bpy.ops.wm.open_mainfile(filepath=str(blend))
    obj = bpy.data.objects[NAME]; ad = obj.asset_data
    assert ad.use_preferred_import_method and ad.preferred_import_method == "PACK"
    assert ad.catalog_id == catalog_uuid("Truss/Test Brand/Test Box 300") and ad.license == "CC0-1.0"
    assert ad.author == "BlenderShowDesign contributors" and {"truss", "bsd"} <= {t.name for t in ad.tags}
    assert tuple(obj.location) == (0, 0, 0)
    corner = bpy.data.objects["Test Brand Test Box 300 3 way corner"].asset_data
    assert "status:draft" in {t.name for t in corner.tags}

# tests/blender/test_asset_structure.py   — the permanent version of the 2026-12-26 tests
def test_pack_drag_gives_editable_objects_sharing_one_mesh(bpy, blend):
    objs = [place(blend, NAME) for _ in range(3)]
    assert len(bpy.data.objects) == 3 and all(o.is_editable and o.asset_data is None for o in objs)
    assert len(bpy.data.meshes) == 1 and objs[0].data.is_linked_packed
    assert all(o["bsd_id"] == "test.box.3000" and json.loads(o["bsd_connections"]) for o in objs)

def test_file_append_gives_one_object_and_one_mesh_each_time(bpy, blend):
    a = place_appended(blend, NAME)
    assert len(bpy.data.objects) == 1 and len(bpy.data.meshes) == 1
    b = place_appended(blend, NAME)
    assert len(bpy.data.objects) == 2 and b.data.name == a.data.name + ".001"

def test_size_and_position_in_blender(bpy, blend):
    obj = place(blend, NAME)
    assert tuple(obj.dimensions) == pytest.approx((3.0, 0.3, 0.3), abs=0.001) and tuple(obj.location) == (0, 0, 0)
    assert bpy.context.scene.unit_settings.system == "METRIC"

def test_data_survives_save_reopen_and_duplicate(bpy, blend, tmp_path): ...
    # place, move to (1, 2, 3), save into tmp_path, reopen: bsd_id, bsd_rev, bsd_symbol and the location are
    # unchanged on the object and on obj.copy()

def test_linked_objects_keep_data_but_cannot_be_changed(bpy, blend):
    for o in (place_linked(blend, NAME), place_packed_raw(blend, NAME)):
        assert o["bsd_id"] == "test.box.3000" and not o.is_editable

def test_simple_meshes_wait_in_the_library(bpy, blend):
    bpy.ops.wm.open_mainfile(filepath=str(blend))
    simple = [m for m in bpy.data.meshes if m.name.endswith(".simple")]
    assert len(simple) == 4 and all(m.use_fake_user for m in simple)
    assert not any(o.data in simple for o in bpy.data.objects)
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
- Consumes: `build_library(catalog, out_dir, *, release, library_version, thumb_dir=None)` in `src/bsd_library/blender/build.py` (Task 7), which builds every product of a brand into one scene, all at the origin; `Generated` and `generate` (Tasks 4 and 5); `Product`, `Series`, `Catalog` (Task 2); fixture `fixture_catalog`.
- Produces: `thumbnails.render_thumbnail(obj, png: Path, size: int = 256) -> None`: Cycles, CPU, 16 samples, transparent background, a three-quarter view framed on the object, one sun light. Only `obj` is visible to the render. The function removes the camera, the light and the `Render Result` image it made and puts back every setting and visibility it changed.
- Produces: `thumbnails.set_preview(obj, png: Path) -> None` loads the image as the asset's custom preview using an absolute path.
- Produces: with `thumb_dir` set, `build_library` renders `<thumb_dir>/<id>.png` for each product it builds and sets it as the preview.
- Produces: `contact_sheet.render_contact_sheet(series: Series, products: list[Product], generated: dict[str, Generated], thumbs: dict[str, Path]) -> str`, a self-contained SVG. Both dicts are keyed by product ID. One cell per product: the thumbnail embedded as a PNG data URI; the plan symbol inside `<g class="symbol" data-id="<product id>">` as `<polyline points="x,y x,y ...">` elements, all cells at one common scale; then name, ID, part numbers, size in mm with the published figures, weight in kg with the published figure, status and revision; estimated details and `not_published` items listed in a marked line. A product missing from `generated` gets its text and the words `no model`. A product may lack its weight or its size (a missing axis counts as no size); the cell then shows `not published` once in that figure's place. A header gives brand, series, connection system and the sources.
- Produces: command `python -m bsd_library contact-sheet --out docs/contact-sheets [--catalog DIR] [--series ID]`, writing `<out>/<category>/<brand_id>/<series file stem>.svg`. It renders its thumbnails into a temporary folder.

- [ ] **Step 1: Write the failing tests**

```python
# tests/blender/test_thumbnails.py
def test_thumbnails_become_previews_and_leave_nothing_behind(bpy, tmp_path, fixture_catalog):
    two = tuple(p for p in fixture_catalog.products if p.id in ("test.box.3000", "test.box.1000"))
    build_library(dataclasses.replace(fixture_catalog, products=two), tmp_path / "lib", release=False,
                  library_version="0.1.0", thumb_dir=tmp_path / "t")
    assert (tmp_path / "t/test.box.3000.png").stat().st_size > 1000
    bpy.ops.wm.open_mainfile(filepath=str(tmp_path / "lib/truss/test.blend"))
    assert sorted(o.type for o in bpy.data.objects) == ["MESH", "MESH"]
    assert len(bpy.data.images) == len(bpy.data.cameras) == len(bpy.data.lights) == 0
    for obj in bpy.data.objects:
        assert tuple(obj.preview.image_size) == (256, 256) and obj.preview.is_image_custom

# tests/test_contact_sheet.py     (series test.box; thumbs are 1x1 PNG files written by the test)
def test_contact_sheet_shows_every_product(fixture_catalog, tmp_path):
    svg = render_contact_sheet(series, products, generated, thumbs)
    ET.fromstring(svg)                                   # well formed
    for text in ("test.box.3000", "3 m straight", "TB-3000", "3000", "20 kg", "44 lbs", "approved", "rev 1"):
        assert text in svg
    assert svg.count("data:image/png;base64,") == len(products) == 3
    assert "estimated" in svg and "brace_panels" in svg and "test-plate-300" in svg

def test_symbols_share_one_scale(fixture_catalog, tmp_path):
    # width = max x - min x over the first polyline in each product's <g class="symbol">
    assert width("test.box.3000") == pytest.approx(3 * width("test.box.1000"), rel=0.01)

def test_product_without_a_model_still_has_a_cell(fixture_catalog, tmp_path):
    del generated["test.box.c3"]; del thumbs["test.box.c3"]
    svg = render_contact_sheet(series, products, generated, thumbs)
    assert "test.box.c3" in svg and "no model" in svg and svg.count("data:image/png;base64,") == 2
    bare = [dataclasses.replace(p, weight=None, size={}) if p.id == "test.box.c3" else p for p in products]
    assert render_contact_sheet(series, bare, generated, thumbs).count("not published") == svg.count("not published") + 2
```

- [ ] **Step 2: Run** `tools/test.sh`. Expected: the new tests FAIL.
- [ ] **Step 3: Implement.**
- [ ] **Step 4: Run** `tools/test.sh`. Expected: PASS in both environments.
- [ ] **Step 5: Commit** `Add thumbnails and the contact sheet`.

### Task 9: Coverage page

**Files:**
- Create: `src/bsd_library/coverage.py`, `catalog/rankings.toml`, `tests/fixtures/catalog/rankings.toml`, `docs/coverage.md`
- Modify: `src/bsd_library/cli.py`
- Test: `tests/test_coverage.py`

**Interfaces:**
- Consumes: `Catalog`, `load_catalog` (Task 2); `cli.main` (Task 3); fixtures `fixture_catalog`, `fixtures_dir`.
- Produces: `catalog/rankings.toml` with six tables in this order: `truss`, `hoists`, `staging`, `lighting`, `led`, `loudspeakers`. Each has `title` and `brands`, copied from the table in section 9 of the spec (`docs/superpowers/specs/2026-12-26-gear-library-design.md`), brands in that order and spelled as there, leaving out any text in brackets (`CM`, `ETC`). A series belongs to the table named by its `category`. Cameras and control gear are not ranked yet and get no table.
- Produces: `tests/fixtures/catalog/rankings.toml` holding the `RANK` content below. `load_catalog` does not read it: it is not three folders deep.
- Produces: `coverage.render_coverage(catalog: Catalog, rankings: dict) -> str`, Markdown. For each category in the rankings' order, a heading with its `title` and a table with one row per ranked brand: rank, brand, series entered, products approved, checked, draft. A brand matches when its name equals `series.brand`, so a series must spell its brand as the rankings do. Brands with nothing entered show `not started`. Brands in the catalog but not in the ranking follow, with `-` as their rank. Under each started brand: a list of draft products with their `status_reason`, and a list of facts named in `not_published`.
- Produces: command `python -m bsd_library coverage --out docs/coverage.md [--catalog DIR] [--check]`, reading `<catalog>/rankings.toml`. `--check` writes nothing and returns 1 when the file differs from what would be generated.

- [ ] **Step 1: Write the failing tests**

```python
RANK = {"truss": {"title": "Truss", "brands": ["Test Brand", "Third Brand"]}}
def test_coverage_counts(fixture_catalog):
    md = render_coverage(fixture_catalog, RANK)
    assert "| 1 | Test Brand | 2 | 2 | 1 | 1 |" in md and "| 2 | Third Brand | not started |" in md
    assert "| - | Other Brand | 1 | 1 | 0 | 0 |" in md
    assert "test.box.c3" in md and "waiting for the second check" in md and "brace_panels" in md

def test_check_mode(tmp_path, fixtures_dir):
    out = str(tmp_path / "coverage.md"); args = ["coverage", "--catalog", str(fixtures_dir), "--out", out]
    assert main(args) == 0 and main(args + ["--check"]) == 0
    (tmp_path / "coverage.md").write_text("edited")
    assert main(args + ["--check"]) == 1 and (tmp_path / "coverage.md").read_text() == "edited"
```

- [ ] **Step 2: Run** `.venv-bl53/bin/pytest tests/test_coverage.py -q`. Expected: FAIL.
- [ ] **Step 3: Implement**, then run `python -m bsd_library coverage --out docs/coverage.md` on the real (still empty) catalog.
- [ ] **Step 4: Run** again. Expected: PASS.
- [ ] **Step 5: Commit** `Add the coverage page`.

### Task 10: Approval record

The spec says any change to a record after approval raises its revision and returns it to `draft`. This task makes the validator enforce that.

**Files:**
- Create: `src/bsd_library/approval.py`, `catalog/approved.json` (`{}`), `tests/fixtures/catalog/approved.json`
- Modify: `src/bsd_library/model.py`, `src/bsd_library/load.py`, `src/bsd_library/validate.py`, `src/bsd_library/cli.py`, and `tests/test_validate.py` only if an earlier test needs a different product to stay clear of the new rules
- Test: `tests/test_approval.py`

**Interfaces:**
- Consumes: `Catalog`, `Product`, `load_catalog`, `validate`, `cli.main` (Tasks 2 and 3); fixtures `fixture_catalog` and `mutate(dest: Path, *edits: tuple[str, str, str]) -> Catalog` from `tests/conftest.py`, which copies the fixture catalog into `dest`, applies each `(file, old, new)` and loads it. The fixture text is `tests/fixtures/catalog/truss/test/box.toml`.
- Produces: `Catalog.approved: dict[str, dict]`, read by `load_catalog` from `<root>/approved.json` as `{id: {"rev": int, "fingerprint": str}}`. It is empty when the file is missing. A file that is not valid JSON of that shape gives an empty dict and an error `Problem` with `file` `approved.json`.
- Produces: `approval.fingerprint(product: Product) -> str`, SHA-256 over canonical JSON of the product's facts, its series' facts and only the sources those facts cite. Values that are None or empty are left out, as are `status`, `status_reason` and the file path.
- Produces: `approval.record(catalog: Catalog, root: Path) -> list[str]`. For each `approved` product whose entry is missing or has a lower `rev`, it writes the entry, keeps the file's keys sorted and returns the IDs sorted. It raises `ApprovalError` when an entry has the same `rev` and a different fingerprint.
- Produces: command `python -m bsd_library approve [--catalog DIR]`, which runs `validate` without the first rule below, then `record`.
- Produces: three more errors from `validate`. Entries whose ID is not in the catalog are ignored.
  - `approved but not recorded: run "python -m bsd_library approve" after the owner's review` when a product is `approved` and has no entry at its `rev`;
  - `changed since it was approved at revision N: raise rev and set status to draft` when the entry has the same `rev` and a different fingerprint, whatever the status;
  - `revision is lower than the approved revision N`.

- [ ] **Step 1: Write the failing tests**

```python
BOX = "truss/test/box.toml"
NEW_WEIGHT = (BOX, 'kg = 20.0, published = "20 kg", published_alt = "44 lbs"', 'kg = 21.0, published = "21 kg"')

def test_fixture_record_matches(fixture_catalog):
    assert sorted(fixture_catalog.approved) == ["other.box.2000", "test.box.3000", "test.boxb.2000"]
    assert [p for p in validate(fixture_catalog) if p.level == "error"] == []

def test_fingerprint_follows_facts_not_status(fixture_catalog, mutate, tmp_path):        # product is test.box.3000
    assert fingerprint(dataclasses.replace(product, status="draft")) == fingerprint(product)
    assert fingerprint(dataclasses.replace(product, weight=None)) != fingerprint(product)
    extra = '[[source]]\nkey = "web"\nurl = "https://example.invalid/page"\ntitle = "Page"\nedition = "2026"\nretrieved = "2026-12-26"\naccess = "open"\n\n[[source]]\nkey = "ds"'
    cat = mutate(tmp_path, (BOX, '[[source]]\nkey = "ds"', extra))                         # a source nothing cites
    assert fingerprint(next(p for p in cat.products if p.id == "test.box.3000")) == fingerprint(product)

def test_edit_after_approval_is_an_error(mutate, tmp_path):
    cat = mutate(tmp_path, NEW_WEIGHT)
    assert any("changed since it was approved at revision 1" in p.message and p.id == "test.box.3000" for p in validate(cat))

def test_new_revision_back_in_draft_is_accepted(mutate, tmp_path):
    cat = mutate(tmp_path, NEW_WEIGHT, (BOX, "rev = 1", "rev = 2"),
                 (BOX, 'status = "approved"', 'status = "draft"\nstatus_reason = "weight corrected"'))
    assert [p for p in validate(cat) if p.level == "error"] == []

def test_approved_without_record_is_an_error_until_recorded(mutate, tmp_path):
    cat = mutate(tmp_path, (BOX, 'status = "checked"', 'status = "approved"'))
    assert any("approved but not recorded" in p.message for p in validate(cat))
    assert record(cat, tmp_path) == ["test.box.1000"]
    assert [p for p in validate(load_catalog(tmp_path)) if p.level == "error"] == []

def test_record_refuses_to_overwrite(mutate, tmp_path):
    with pytest.raises(ApprovalError): record(mutate(tmp_path, NEW_WEIGHT), tmp_path)

def test_damaged_record_is_a_problem(mutate, tmp_path):
    mutate(tmp_path); (tmp_path / "approved.json").write_text("{broken")
    cat = load_catalog(tmp_path)
    assert cat.approved == {} and any(p.file == "approved.json" and p.level == "error" for p in cat.problems)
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
- Consumes: `src/bsd_library/props.py` (Task 6) as the file to copy: it gives `is_gear`, `read_str`, `read_float`, `read_json`, `INDEX_FILENAME`, `INDEX_SCHEMA`. From Task 7, in `tests/blender/helpers.py` and `tests/blender/conftest.py`: `NAME`, `place` (Pack drag: a local object), `place_linked` (an object that cannot be changed), `select_only`, and fixtures `built_library`, `blend`, `registered_library`. The index format is in `src/bsd_library/blender/build.py`: `{"schema": 1, "library_version", "products": {id: {"rev", "file", "object", "mesh", "mesh_simple", "status", "props"}}}`.
- Produces: the manifest: `schema_version = "1.0.0"`, `id = "bsd_gear"`, `version = "0.1.0"`, `name = "BlenderShowDesign Gear"`, `tagline = "Inspect, connect and total live-event gear from the open library"`, `maintainer = "BlenderShowDesign contributors"`, `type = "add-on"`, `blender_version_min = "5.2.0"`, `license = ["SPDX:GPL-3.0-or-later"]`, `tags = ["Object", "Scene"]`, and `[permissions] files = "Read the installed gear library"`.
- Produces: `bsd_gear.register()` and `unregister()`. `__init__.py` imports `bpy` only inside them, so the `core` package imports without Blender. All imports inside the add-on are relative.
- Produces in `core/index.py`: `load_index(path: Path) -> dict | None` (None when the file is missing, unreadable or not `schema` 1; never raises) and `best_entry(indexes: list[tuple[Path, dict]], product_id: str) -> tuple[Path, dict] | None`, giving the library folder and the product's entry with the highest `rev`; the first wins a tie.
- Produces in `core/inspector.py`: `Row(label: str, value: str, alert: bool = False, url: str | None = None)` and `inspector_rows(obj, entry: dict | None, editable: bool) -> list[Row]`.
- Produces in `core/summary.py`: `Summary(count: int, other: int, weight_kg: float, power_w: float, without_weight: int, uncounted: int)`, `summarise(objs: Iterable) -> Summary`, and `RIGGING_NOTE = "Weights are totals of catalog figures. A qualified person must check any rigging."`
- Produces in `library.py`: `find_indexes() -> list[tuple[Path, dict]]` (every registered asset library folder holding a readable index) and `entry_for(obj) -> tuple[Path, dict] | None`.
- Produces in `panel.py`: panels `BSD_PT_inspector` and `BSD_PT_summary` in the 3D View sidebar, tab `Show Design`; operator `bsd.finish_set` (class `BSD_OT_finish_set`) with `finish: StringProperty`. It sets `bsd_finish` on each selected gear object that is editable and lists that finish in its `bsd_finishes`. It returns `{"FINISHED"}` when at least one object changed; otherwise it reports a WARNING and returns `{"CANCELLED"}`. The panels' draw methods only lay out what `inspector_rows` and `summarise` return, plus the operators' buttons: `BSD_PT_inspector` draws one `bsd.finish_set` button for each entry of the active object's `bsd_finishes`. Every operator of the add-on that changes objects has `bl_options = {"REGISTER", "UNDO"}`.
- Produces: session fixture `addon` in `tests/blender/conftest.py`. It imports `bsd_gear` from `addon/` and calls `register()` once; registered classes survive the per-test scene reset.

Inspector rows, in this order and with these labels: `Name`, `Brand`, `Series`, `ID`, `Revision`, `Status` (alert when not `approved`), `Part numbers`, `Size` (`L × W × H mm`), `Weight` (kg and lb), `Power`, `Finish`, `Connection` (`<maker> / <system>`), `Joint hardware`, `Estimated`, `Not published`, one `Source` row per source (`<title>, <edition>`, with its URL), `Load document` (`<title>, <edition>, page <page>`, with its URL). A row whose property is absent, or is an empty text or list, is left out. A row whose property is present but cannot be read shows `unreadable` with alert; broken `bsd_sources` gives one such `Source` row. Then, when they apply, rows labelled `Notice` with alert:
- `Linked: cannot be changed` when `editable` is false;
- `Not found in an installed library` when `entry` is None;
- `Library has revision N: run Refresh` when the entry's `rev` is higher than the object's;
- `Installed library is older (revision N)` when it is lower.

A `bsd_rev` that is missing or not a whole number counts as lower than any library revision.

Summary rules. A gear object adds 1 to `count`, its readable weight and power to the totals, and 1 to `without_weight` when it has no readable weight. Anything else adds 1 to `other`. `uncounted` counts selected objects that may stand for more gear than was counted: a gear object with a modifier of type `ARRAY` or `NODES` (the library never adds a modifier), and an object whose `instance_collection` has at least one gear object in its `all_objects`, child collections included. `summarise` reads `modifiers` and `instance_collection` with `getattr`, so plain dicts work in tests.

- [ ] **Step 1: Write the failing tests**

```python
# tests/test_addon_core.py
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

# tests/blender/test_panel.py
def test_registers(bpy, addon):
    assert hasattr(bpy.types, "BSD_PT_inspector") and hasattr(bpy.types, "BSD_PT_summary")
    assert "UNDO" in BSD_OT_finish_set.bl_options

def test_entry_for_finds_the_library(bpy, addon, registered_library, blend):
    root, entry = entry_for(place(blend, NAME))
    assert root == registered_library and entry["rev"] == 1

def test_no_library_is_not_an_error(bpy, addon, blend):                # Review Focus 3: library not registered
    obj = place(blend, NAME)
    assert entry_for(obj) is None and inspector_rows(obj, None, obj.is_editable)

def test_summary_counts_linked_gear_and_ignores_others(bpy, addon, blend):   # Review Focus 1 and 4
    # one placed and one linked truss plus a camera, a light and an empty, all selected
    s = summarise(bpy.context.selected_objects)
    assert (s.count, s.other, s.weight_kg, s.uncounted) == (2, 3, 40.0, 0)

def test_summary_flags_arrays_and_instances(bpy, addon, blend):       # Review Focus 2
    a = place(blend, NAME); a.modifiers.new("Array", "ARRAY")                          # the menu's Array (Legacy)
    b = place(blend, NAME); b.modifiers.new("Array", "NODES").node_group = bpy.data.node_groups.new("Array", "GeometryNodeTree")
    coll = bpy.data.collections.new("Rig"); child = bpy.data.collections.new("Rig truss"); coll.children.link(child)
    inside = place(blend, NAME); bpy.context.scene.collection.objects.unlink(inside); child.objects.link(inside)
    empty = bpy.data.objects.new("Rig", None); empty.instance_type = "COLLECTION"; empty.instance_collection = coll
    s = summarise([a, b, empty])
    assert (s.count, s.other, s.weight_kg, s.uncounted) == (2, 1, 40.0, 3)

def test_finish_set(bpy, addon, blend):
    a = place(blend, NAME); linked = place_linked(blend, NAME); select_only(a, linked)
    assert bpy.ops.bsd.finish_set(finish="black") == {"FINISHED"}
    assert a["bsd_finish"] == "black" and linked["bsd_finish"] == "natural aluminium"
    assert bpy.ops.bsd.finish_set(finish="pink") == {"CANCELLED"} and a["bsd_finish"] == "black"
```

- [ ] **Step 2: Run** `tools/test.sh`. Expected: the new tests FAIL.
- [ ] **Step 3: Implement.** Copy `props.py` with `cp`; never edit the copy. The duplicate is deliberate: the add-on must install and run without `bsd_library`, and `test_props_copy_is_identical` keeps the two files equal. The summary panel draws count, total weight in kg and lb, total power, then when they are not zero `N without weight`, `N other objects not counted` and, with alert, `N arrayed or instanced: weight may be incomplete`, and always `RIGGING_NOTE`.
- [ ] **Step 4: Run** `tools/test.sh`. Expected: PASS in both environments.
- [ ] **Step 5: Commit** `Add the add-on with inspector and selection summary`.

### Task 12: Connect

**Files:**
- Create: `addon/bsd_gear/core/compat.py`, `addon/bsd_gear/ops_connect.py`
- Modify: `addon/bsd_gear/__init__.py`, `addon/bsd_gear/panel.py`, `tests/blender/helpers.py`
- Test: `tests/test_compat.py`, `tests/blender/test_connect.py`

**Interfaces:**
- Consumes: `is_gear`, `read_str`, `read_json` from `addon/bsd_gear/core/props.py`. From `tests/blender/helpers.py` (Task 7): `NAME`, `NAME_B`, `NAME_OTHER`, `place(blend, name)` (a local object, as a Pack drag leaves it), `place_linked(blend, name)` (an object that cannot be changed), `select_only(*objs)`. Fixtures `addon` (Task 11), `built_library` and `blend` (Task 7); the other brand's file is `built_library / "truss/other.blend"`.
- A placed `NAME` object is 3 m long with `end_a` at its origin facing −X and `end_b` at local `(3, 0, 0)` facing +X, both with up +Z. `bsd_connections` holds them as a JSON list of `{"name", "pos", "dir", "up"}` in metres.
- Produces in `core/compat.py`: `matches(a, b) -> bool`, true only when both have non-empty and equal `bsd_connection_maker` and non-empty and equal `bsd_connection_system`; `describe(obj) -> str`, giving `"<maker> / <system>"` or `"unknown"`; `read_connections(obj) -> list[dict] | None`, None unless `bsd_connections` is a non-empty list of objects that each have a text `name` and three numbers in each of `pos`, `dir` and `up`.
- Produces in `ops_connect.py`: `connect_objects(moving: Iterable[Object], others: Iterable[Object], allow_mismatch: bool) -> list[tuple[str, str]]`. It does the work and returns its reports as `(level, message)` with level `"INFO"` or `"WARNING"`.
- Produces: operator `bsd.connect` (class `BSD_OT_connect`, label `Connect`, `bl_options = {"REGISTER", "UNDO"}`) with `allow_mismatch: BoolProperty(default=False)`. It passes the selected objects and the visible objects that are not selected to `connect_objects`, reports each result, and returns `{"FINISHED"}` when at least one object was moved, else `{"CANCELLED"}`. `BSD_PT_inspector` gets its button and an `Allow mismatch` toggle.
- Produces in `tests/blender/helpers.py`: `world_conn(obj, name) -> tuple[Vec3, Vec3, Vec3]`, the position, direction and up of that connection point in world space as tuples, direction and up at unit length, read after `bpy.context.view_layer.update()`.

Behaviour of `connect_objects`:
- It calls `bpy.context.view_layer.update()` before it reads any matrix and again after each move.
- It moves each gear object in `moving` that is editable and has readable connections. Targets are the connection points of the gear objects in `others` that have readable connections.
- A target point is open when no gear object in `others` or `moving`, other than the target's own object and the object being moved, has a connection point within 1 mm of it. An object moved earlier in the same call therefore closes the point it took.
- With `allow_mismatch` off, only open points on matching objects are candidates; with it on, every open point is. The pair of one moving point and one candidate with the smallest world-space distance wins.
- The moving object is placed so that its chosen point sits on the target point, its direction is opposite the target's direction, and its up equals the target's up. Its scale is kept. Everything uses world matrices, so rotated and parented objects work.
- Reports come in this order: for each object in `moving`, its result and then its scale warning; after them the skip counts. The texts, exactly:
  - snapped to a matching point: INFO `Connected <name> to <target name>.`
  - snapped to a point that does not match: WARNING `Snapped <describe(obj)> to <describe(target)>. These do not match and are not shown as compatible.`
  - no candidate, but an open point exists on an object that does not match: WARNING `No matching open end. The nearest open end is <describe(target)>. Turn on Allow mismatch to snap to it anyway.`
  - no open point at all: WARNING `No open end found.`
  - any scale component differs from 1 by more than 0.0001: WARNING `<name> is scaled, so its size no longer matches its record.`
  - skipped: WARNING `Skipped <n>: linked, cannot be changed.` and WARNING `Skipped <n>: connection data unreadable.`
- Objects that are not gear are ignored without a report. No report uses the words safe, approved or certified.

- [ ] **Step 1: Write the failing tests**

```python
# tests/test_compat.py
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

# tests/blender/test_connect.py
def joined(a, a_end, b, b_end):
    (pa, da, ua), (pb, db, ub) = world_conn(a, a_end), world_conn(b, b_end)
    return pb == pytest.approx(pa, abs=1e-5) and db == pytest.approx(tuple(-x for x in da), abs=1e-5) and ub == pytest.approx(ua, abs=1e-5)

def test_snaps_to_nearest_open_end(bpy, addon, blend):
    a = place(blend, NAME); b = place(blend, NAME); b.location = (3.4, 0.5, 0.2)
    assert connect_objects([b], [a], False) == [("INFO", f"Connected {b.name} to {a.name}.")]
    assert joined(a, "end_b", b, "end_a") and tuple(b.location) == pytest.approx((3, 0, 0), abs=1e-5)

def test_operator_moves_the_selection(bpy, addon, blend):
    a = place(blend, NAME); b = place(blend, NAME); b.location = (3.4, 0.5, 0.2); select_only(b)
    assert bpy.ops.bsd.connect() == {"FINISHED"} and joined(a, "end_b", b, "end_a")
    assert "UNDO" in BSD_OT_connect.bl_options

def test_target_may_be_rotated_and_parented(bpy, addon, blend):        # Review Focus 1
    rig = bpy.data.objects.new("Rig", None); bpy.context.scene.collection.objects.link(rig)
    rig.location = (5, 2, 1); rig.rotation_euler = (0, radians(20), radians(30))          # XYZ order
    a = place(blend, NAME); a.parent = rig
    b = place(blend, NAME); b.location = (7.8, 3.6, 0.1)
    for _ in range(2):                                                  # the move leaves float noise in the scale: no warning for it
        assert connect_objects([b], [a], False) == [("INFO", f"Connected {b.name} to {a.name}.")]
    assert joined(a, "end_b", b, "end_a") and world_conn(a, "end_b")[0] == pytest.approx((7.441, 3.410, -0.026), abs=0.001)

def test_moving_object_may_be_parented(bpy, addon, blend):             # Review Focus 1
    rig = bpy.data.objects.new("Rig", None); bpy.context.scene.collection.objects.link(rig)
    rig.location = (3, 1, 0); rig.rotation_euler = (0, 0, radians(45))
    a = place(blend, NAME); b = place(blend, NAME); b.parent = rig; b.location = (0.5, 0, 0)
    for _ in range(2):
        assert connect_objects([b], [a], False) == [("INFO", f"Connected {b.name} to {a.name}.")]
    assert joined(a, "end_b", b, "end_a") and world_conn(b, "end_b")[0] == pytest.approx((6, 0, 0), abs=1e-5)

def test_taken_end_is_not_open(bpy, addon, blend):
    a = place(blend, NAME); b = place(blend, NAME); b.location = (3, 0, 0)       # b.end_a already sits on a.end_b
    c = place(blend, NAME); c.location = (3.1, 0.2, 0)                           # nearest to that taken joint
    assert connect_objects([c], [a, b], False) == [("INFO", f"Connected {c.name} to {b.name}.")]
    assert joined(b, "end_b", c, "end_b") and world_conn(c, "end_a")[0] == pytest.approx((9, 0, 0), abs=1e-5)

def test_end_taken_earlier_in_the_same_call_is_not_open(bpy, addon, blend):
    a = place(blend, NAME); b = place(blend, NAME); b.location = (3.2, 0.1, 0)
    c = place(blend, NAME); c.location = (3.3, -0.2, 0)
    assert connect_objects([b, c], [a], False) == [("INFO", f"Connected {b.name} to {a.name}."), ("INFO", f"Connected {c.name} to {a.name}.")]
    assert joined(a, "end_b", b, "end_a") and joined(a, "end_a", c, "end_a")

REFUSED = "No matching open end. The nearest open end is test / test-plate-300. Turn on Allow mismatch to snap to it anyway."
def test_other_system_is_refused_by_default(bpy, addon, blend):
    a = place(blend, NAME); p = place(blend, NAME_B); p.location = (3.2, 0, 0)
    bpy.context.view_layer.update(); before = p.matrix_world.copy()
    assert connect_objects([p], [a], False) == [("WARNING", REFUSED)] and p.matrix_world == before

def test_other_brand_same_system_is_refused_by_default(bpy, addon, blend, built_library):
    a = place(blend, NAME); o = place(built_library / "truss/other.blend", NAME_OTHER); o.location = (3.2, 0, 0)
    bpy.context.view_layer.update(); before = o.matrix_world.copy()
    assert connect_objects([o], [a], False) == [("WARNING", REFUSED)] and o.matrix_world == before

def test_allow_mismatch_snaps_and_warns(bpy, addon, blend):
    a = place(blend, NAME); p = place(blend, NAME_B); p.location = (3.2, 0, 0)
    assert connect_objects([p], [a], True) == [("WARNING", "Snapped test / test-pin-300 to test / test-plate-300. These do not match and are not shown as compatible.")]
    assert joined(a, "end_b", p, "end_a")

def test_skips_linked_but_moves_the_rest(bpy, addon, blend):           # Review Focus 4
    linked = place_linked(blend, NAME)                                  # stays at the origin
    a = place(blend, NAME); a.location = (0, 5, 0); b = place(blend, NAME); b.location = (3.4, 5.5, 0.2)
    assert connect_objects([linked, b], [a], False) == [("INFO", f"Connected {b.name} to {a.name}."), ("WARNING", "Skipped 1: linked, cannot be changed.")]

@pytest.mark.parametrize("damage", ["[{broken", '[{"name": "end_a"}]'])
def test_skips_damaged_connection_data(bpy, addon, blend, damage):     # Review Focus 4
    a = place(blend, NAME); b = place(blend, NAME); b.location = (3.4, 0.5, 0.2); b["bsd_connections"] = damage
    assert connect_objects([b], [a], False) == [("WARNING", "Skipped 1: connection data unreadable.")]
    b2 = place(blend, NAME); b2.location = (3.4, 0.5, 0.2); a["bsd_connections"] = damage      # a damaged target is no target
    assert connect_objects([b2], [a], False) == [("WARNING", "No open end found.")]

def test_ignores_other_objects_and_warns_on_scale(bpy, addon, blend):  # Review Focus 1
    # camera, light and empty are new objects of those types linked to the scene
    a = place(blend, NAME); b = place(blend, NAME); b.location = (3.4, 0.5, 0.2); b.scale = (2, 2, 2)
    reports = connect_objects([camera, empty, b], [a, light], False)
    assert reports == [("INFO", f"Connected {b.name} to {a.name}."), ("WARNING", f"{b.name} is scaled, so its size no longer matches its record.")]
    assert tuple(b.scale) == pytest.approx((2, 2, 2)) and joined(a, "end_b", b, "end_a")

def test_no_open_end(bpy, addon, blend):
    assert connect_objects([place(blend, NAME)], [], False) == [("WARNING", "No open end found.")]

def test_no_report_claims_safety():
    src = Path("addon/bsd_gear/ops_connect.py").read_text().lower()
    assert not any(word in src for word in ("safe", "approved", "certified"))
```

- [ ] **Step 2: Run** `tools/test.sh`. Expected: the new tests FAIL.
- [ ] **Step 3: Implement.** Build each connection frame from position, direction and up with `mathutils`, and set `matrix_world`.
- [ ] **Step 4: Run** `tools/test.sh`. Expected: PASS in both environments.
- [ ] **Step 5: Commit** `Add Connect`.

### Task 13: Detail switch and Refresh

**Files:**
- Create: `addon/bsd_gear/ops_detail.py`, `addon/bsd_gear/ops_refresh.py`
- Modify: `addon/bsd_gear/library.py`, `addon/bsd_gear/__init__.py`, `addon/bsd_gear/panel.py`, `tests/blender/conftest.py`
- Test: `tests/blender/test_detail.py`, `tests/blender/test_refresh.py`

**Interfaces:**
- Consumes: `entry_for(obj) -> tuple[Path, dict] | None` in `addon/bsd_gear/library.py` (Task 11): the library folder and the index entry `{"rev", "file", "object", "mesh", "mesh_simple", "status", "props"}` with the highest `rev` among the registered libraries. `USER_KEYS`, `KEYS`, `read_str` from `addon/bsd_gear/core/props.py`. From Task 7: `NAME`, `place`, `place_appended`, `place_linked`, `select_only`, `register_library(path, name)`, fixtures `built_library`, `blend`, `registered_library`, and `build_library(catalog, out_dir, *, release, library_version)`, which replaces the open scene and resets preferences. From Task 2: `mutate(dest, *edits) -> Catalog`. From Task 11: fixture `addon`.
- What a placed object looks like is in "Blender facts": after a Pack drag the object is local and its mesh is packed and shared; after File > Append the mesh is local and the second copy's mesh name ends `.001`.
- Produces in `library.py`: `fetch_mesh(library_root: Path, entry: dict, name: str) -> Mesh | None`. It returns a mesh already in the file with exactly that name when it is local or packed (a local one first; never a plainly linked one). Otherwise it loads a local copy from `library_root / entry["file"]`. It returns None when the file is missing or unreadable (`OSError`) or does not hold the mesh.
- Produces in `library.py`: `uses_mesh(obj, entry: dict) -> bool`, true when the object's mesh name, with any ending of a dot and three or more digits removed, is the entry's `mesh` or `mesh_simple`.
- Produces in `ops_detail.py`: `set_detail(objs: Iterable[Object], level: str) -> list[tuple[str, str]]` with level `"standard"` or `"simple"`, returning reports as in Task 12. Operator `bsd.detail_set` (class `BSD_OT_detail_set`) with `level: EnumProperty` of `STANDARD` and `SIMPLE` calls it on the selection.
- Produces in `ops_refresh.py`: `refresh_objects(objs: Iterable[Object]) -> list[tuple[str, str]]`. Operator `bsd.refresh` (class `BSD_OT_refresh`) with `scope: EnumProperty` of `SELECTED` (default) and `ALL` calls it on the selection or on every object in the scene.
- Produces: both operators have `bl_options = {"REGISTER", "UNDO"}`, report each result and return `{"FINISHED"}` when at least one object changed, else `{"CANCELLED"}`. `BSD_PT_inspector` gets their buttons.
- Produces in `tests/blender/conftest.py`: session fixture `library_rev2 -> Path`, a second library folder in which `test.box.3000` is at revision 2. It is `mutate(<a tmp_path_factory folder>, *EDITS)` built with `release=False`, with `EDITS` on `truss/test/box.toml`: `rev = 1` → `rev = 2`; `status = "approved"` → `status = "checked"`; `kg = 20.0, published = "20 kg", published_alt = "44 lbs"` → `kg = 21.0, published = "21 kg"`; `mm = 3000.0, published = "3 m"` → `mm = 3100.0, published = "3.1 m"`. Being session scope, pytest builds it before the per-test scene reset and before `registered_library`, so the build cannot wipe what a test has set up.

An object's revision is `bsd_rev`; a value that is not a whole number counts as lower than any library revision.

Behaviour of `set_detail`. Each gear object is checked in this order and skipped at the first that applies:
1. it is not editable;
2. no installed library has its ID;
3. the library's revision is higher than the object's;
4. the library's revision is lower than the object's;
5. `fetch_mesh` returns None for the library's `mesh` (standard) or `mesh_simple` (simple).

Otherwise the object gets that mesh and `bsd_detail` is set. Only that object changes; other objects using the old mesh keep it. Nothing is changed on a skipped object.

Reports: INFO `Set <n> to <level>.`, then one WARNING for each reason whose count is not zero, in the order above:
`Skipped <n>: linked, cannot be changed.` · `Skipped <n>: not found in an installed library.` · `Skipped <n>: out of date, run Refresh first.` · `Skipped <n>: newer than the installed library.` · `Skipped <n>: library file missing.`

Behaviour of `refresh_objects`, for each gear object:
- skipped for reasons 1, 2 and 4 above, so a revision is never lowered;
- up to date when its revision equals the library's and `uses_mesh` is true;
- otherwise the mesh for its `bsd_detail` (`simple`, or standard for any other value) is fetched first. When that is None the object is skipped as `library file missing` and nothing on it changes. Then every property in the entry's `props` is copied onto the object except those in `USER_KEYS`, properties named in `KEYS` that the entry no longer has are removed, and the object gets the mesh. Location, rotation, scale and parent are untouched.

Reports: INFO `Refreshed <n>, <m> already up to date.`, then the warnings for reasons 1, 2, 4 and 5 when their count is not zero.

- [ ] **Step 1: Write the fixture and the failing tests**

```python
# tests/blender/test_detail.py
def test_switch_to_simple_and_back(bpy, addon, registered_library, blend):
    obj = place(blend, NAME); standard = obj.data.name
    assert set_detail([obj], "simple") == [("INFO", "Set 1 to simple.")]
    assert obj.data.name == standard + ".simple" and obj["bsd_detail"] == "simple" and len(bpy.data.objects) == 1
    bpy.ops.outliner.orphans_purge(do_recursive=True)       # the unused standard mesh goes
    set_detail([obj], "standard"); bpy.context.view_layer.update()
    assert obj.data.name == standard and tuple(obj.dimensions) == pytest.approx((3.0, 0.3, 0.3), abs=0.001)

def test_operator_runs(bpy, addon, registered_library, blend):
    obj = place(blend, NAME); select_only(obj)
    assert bpy.ops.bsd.detail_set(level="SIMPLE") == {"FINISHED"} and obj.data.name.endswith(".simple")
    assert "UNDO" in BSD_OT_detail_set.bl_options and "UNDO" in BSD_OT_refresh.bl_options

def test_switch_never_hands_out_a_plainly_linked_mesh(bpy, addon, registered_library, blend):
    place_linked(blend, NAME); obj = place(blend, NAME)             # a linked and a packed mesh of one name
    set_detail([obj], "simple"); set_detail([obj], "standard")
    assert obj.data.library is None or obj.data.is_linked_packed

def test_switch_changes_only_the_given_user_of_a_shared_mesh(bpy, addon, registered_library, blend):
    a, b = place(blend, NAME), place(blend, NAME); set_detail([a], "simple")
    assert a.data.name.endswith(".simple") and not b.data.name.endswith(".simple")

def test_switch_skips_linked_and_unknown(bpy, addon, registered_library, blend):     # Review Focus 3 and 4
    stray = place(blend, NAME); stray["bsd_id"] = "gone.from.library"; mesh = stray.data.name
    reports = set_detail([place_linked(blend, NAME), stray], "simple")
    assert reports == [("INFO", "Set 0 to simple."), ("WARNING", "Skipped 1: linked, cannot be changed."),
                       ("WARNING", "Skipped 1: not found in an installed library.")]
    assert stray.data.name == mesh

def test_switch_without_any_library(bpy, addon, blend):                              # Review Focus 3
    obj = place(blend, NAME); mesh = obj.data.name
    assert set_detail([obj], "simple") == [("INFO", "Set 0 to simple."), ("WARNING", "Skipped 1: not found in an installed library.")]
    assert obj.data.name == mesh

@pytest.mark.parametrize("spoil", [Path.unlink, lambda f: f.write_bytes(b"broken")])
def test_switch_when_the_library_file_is_gone(bpy, addon, built_library, tmp_path, spoil):  # Review Focus 3
    lib = tmp_path / "lib"; shutil.copytree(built_library, lib); register_library(lib)
    obj = place(lib / "truss/test.blend", NAME); mesh = obj.data.name
    spoil(lib / "truss/test.blend")                                                  # the index is still there
    assert set_detail([obj], "simple") == [("INFO", "Set 0 to simple."), ("WARNING", "Skipped 1: library file missing.")]
    assert obj.data.name == mesh and obj["bsd_detail"] == "standard"

# tests/blender/test_refresh.py       rev2_blend = library_rev2 / "truss/test.blend"
def test_refresh_updates_data_and_mesh_and_keeps_user_choices(bpy, addon, registered_library, library_rev2, blend):
    obj = place(blend, NAME); obj["bsd_finish"] = "black"; obj.location = (4, 5, 6)
    register_library(library_rev2, "BSD Test 2")
    assert refresh_objects([obj]) == [("INFO", "Refreshed 1, 0 already up to date.")]
    bpy.context.view_layer.update()
    assert obj["bsd_rev"] == 2 and obj["bsd_weight_kg"] == 21.0 and obj["bsd_status"] == "checked" and obj["bsd_finish"] == "black"
    assert tuple(obj.dimensions) == pytest.approx((3.1, 0.3, 0.3), abs=0.001) and tuple(obj.location) == (4, 5, 6)

def test_refresh_keeps_simple_detail(...):       # an object on "simple" ends on the rev 2 ".simple" mesh, bsd_detail still "simple"
def test_refresh_leaves_up_to_date_objects(...): # [("INFO", "Refreshed 0, 1 already up to date.")], mesh unchanged
def test_refresh_scope(...):                     # the operator with SELECTED touches the selection only; ALL touches all gear

def test_appended_copies_count_as_up_to_date(bpy, addon, registered_library, blend):
    a, b = place_appended(blend, NAME), place_appended(blend, NAME)                  # b's mesh name ends ".001"
    assert refresh_objects([a, b]) == [("INFO", "Refreshed 0, 2 already up to date.")]

def test_detail_refuses_out_of_date(bpy, addon, registered_library, library_rev2, blend):
    obj = place(blend, NAME); register_library(library_rev2, "BSD Test 2")
    assert set_detail([obj], "simple") == [("INFO", "Set 0 to simple."), ("WARNING", "Skipped 1: out of date, run Refresh first.")]

def test_an_older_library_never_lowers_a_revision(bpy, addon, registered_library, library_rev2):   # Review Focus 3
    obj = place(library_rev2 / "truss/test.blend", NAME); mesh = obj.data.name       # rev 2 object, rev 1 library installed
    newer = ("WARNING", "Skipped 1: newer than the installed library.")
    assert refresh_objects([obj]) == [("INFO", "Refreshed 0, 0 already up to date."), newer]
    assert set_detail([obj], "simple") == [("INFO", "Set 0 to simple."), newer]
    assert obj["bsd_rev"] == 2 and obj["bsd_weight_kg"] == 21.0 and obj.data.name == mesh

def test_refresh_skips_linked_and_unknown(bpy, addon, registered_library, blend):    # Review Focus 3 and 4
    stray = place(blend, NAME); stray["bsd_id"] = "gone.from.library"
    assert refresh_objects([place_linked(blend, NAME), stray]) == [("INFO", "Refreshed 0, 0 already up to date."),
        ("WARNING", "Skipped 1: linked, cannot be changed."), ("WARNING", "Skipped 1: not found in an installed library.")]

def test_refresh_when_the_library_file_is_gone(bpy, addon, registered_library, library_rev2, blend, tmp_path):   # Review Focus 3
    lib2 = tmp_path / "lib2"; shutil.copytree(library_rev2, lib2); (lib2 / "truss/test.blend").unlink(); register_library(lib2, "BSD Test 2")
    obj = place(blend, NAME)
    assert refresh_objects([obj]) == [("INFO", "Refreshed 0, 0 already up to date."), ("WARNING", "Skipped 1: library file missing.")]
    assert obj["bsd_rev"] == 1 and obj["bsd_weight_kg"] == 20.0

def test_damaged_revision_is_refreshed(bpy, addon, registered_library, blend):       # Review Focus 4
    obj = place(blend, NAME); obj["bsd_rev"] = "one"
    assert refresh_objects([obj]) == [("INFO", "Refreshed 1, 0 already up to date.")] and obj["bsd_rev"] == 1

def test_placements_after_a_library_update_never_reuse_the_old_mesh(bpy, addon, built_library, library_rev2, tmp_path):
    lib = tmp_path / "lib"; shutil.copytree(built_library, lib)
    old = place(lib / "truss/test.blend", NAME)
    shutil.copytree(library_rev2, lib, dirs_exist_ok=True)                           # the library is updated in place
    new = place(lib / "truss/test.blend", NAME); bpy.context.view_layer.update()
    assert old.data.name != new.data.name and new["bsd_rev"] == 2
    assert tuple(new.dimensions)[0] == pytest.approx(3.1, abs=0.001) and tuple(old.dimensions)[0] == pytest.approx(3.0, abs=0.001)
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
- Consumes: `build_library(catalog, out_dir, *, release, library_version, thumb_dir)` (Tasks 7 and 8), `Catalog` and fixture `fixture_catalog` (Task 2), `cli.main` (Task 3), the add-on folder `addon/bsd_gear` (Tasks 11 to 13).
- Produces: `package.extension_tool() -> Path`, the `blender_ext.py` bundled with `bpy` (its path is in "Blender facts"); it raises `PackageError` naming the path tried when the file is missing.
- Produces: `package.build_extension(out_dir: Path) -> Path`, which validates `addon/bsd_gear` with that tool and builds `bsd_gear-<version>.zip`.
- Produces: `package.build_library_zip(catalog: Catalog, out_dir: Path, version: str) -> Path`: a release build with thumbnails, zipped as `bsd-library-<version>.zip` with the library's files at the top level of the zip beside `NOTICE.md`, `LICENSES/CC0-1.0.txt` and `INSTALL.txt`, which is a copy of `docs/install.md`.
- Produces: command `python -m bsd_library package --out dist [--catalog DIR]`, which builds both. `build_extension` and `build_library_zip` create `out_dir` when it does not exist; the bundled tool does not.
- Produces: `docs/install.md`, in plain language:
  - unzip the library and add its folder under Preferences > File Paths > Asset Libraries; install the add-on zip with Install from Disk;
  - leave the Asset Browser's import method on `Follow Asset or Preferences`. Every piece then arrives with Pack: an ordinary object that can be moved, whose mesh is stored once in the scene file and shared by all copies, so the scene still opens where the library is not installed;
  - Append also works and gives each copy its own mesh. Link gives pieces that cannot be moved, connected, switched or refreshed;
  - after replacing the library folder with a newer one, save and reopen any scene that is open;
  - limits of this version: pieces joined into one object count as one piece; a piece with an Array or other Geometry Nodes modifier, or inside an instanced collection, is flagged in the summary and its weight may be incomplete;
  - the rigging note, word for word as in Global Constraints.

- [ ] **Step 1: Write the failing tests**

```python
def test_versions_agree():      # the version in pyproject.toml and in addon/bsd_gear/blender_manifest.toml are both "0.1.0"

def test_extension_builds_and_validates(bpy, tmp_path):
    z = build_extension(tmp_path / "dist")            # a folder that does not exist yet
    names = zipfile.ZipFile(z).namelist()
    assert z.name == "bsd_gear-0.1.0.zip" and "blender_manifest.toml" in names and "core/props.py" in names
    assert not any("__pycache__" in n for n in names)

def test_extension_installs_and_enables(tmp_path):
    # Runs in a child Python process with its own BLENDER_USER_RESOURCES, so the session's add-on is not disturbed.
    # The child calls bpy.ops.extensions.package_install_files(filepath=zip, repo="user_default", enable_on_install=True)
    # and asserts: result == {"FINISHED"}; "bl_ext.user_default.bsd_gear" in bpy.context.preferences.addons.keys();
    # hasattr(bpy.types, "BSD_PT_inspector"). The test asserts the child's return code is 0.

def test_library_zip_holds_only_approved(bpy, tmp_path, fixture_catalog):
    z = zipfile.ZipFile(build_library_zip(fixture_catalog, tmp_path, "0.1.0"))
    assert {"bsd_index.json", "blender_assets.cats.txt", "truss/test.blend", "NOTICE.md", "LICENSES/CC0-1.0.txt", "INSTALL.txt"} <= set(z.namelist())
    assert sorted(json.loads(z.read("bsd_index.json"))["products"]) == ["other.box.2000", "test.box.3000", "test.boxb.2000"]
    assert z.read("INSTALL.txt") == Path("docs/install.md").read_bytes()
```

- [ ] **Step 2: Run** `tools/test.sh`. Expected: the new tests FAIL.
- [ ] **Step 3: Implement.**
- [ ] **Step 4: Run** `tools/test.sh`. Expected: PASS in both environments.
- [ ] **Step 5: Commit** `Add packaging for the add-on and the library`.

### Task 15: Continuous checks and the tooling pull request

The checks go in before any real data, so every series in Task 16 is validated on its own pull request.

**Files:**
- Create: `.github/workflows/ci.yml`

**Interfaces:**
- Consumes: the test suite, and the commands `validate` and `coverage --check`.

- [ ] **Step 1: Write `.github/workflows/ci.yml`.** It runs on pull requests and on pushes to `main`. Job `test` on `ubuntu-latest` with matrix `bpy: ['5.2.6', '5.3.1']` and `fail-fast: false`: `actions/checkout@v4`; `actions/setup-python@v5` with `python-version: '3.13'`; `sudo apt-get update && sudo apt-get install -y libegl1 libegl-mesa0 libgl1 libxi6 libxxf86vm1 libxfixes3 libxrender1 libxkbcommon0 libsm6`; `pip install "bpy==${{ matrix.bpy }}" pytest -e .`; `BSD_REQUIRE_BPY=1 pytest -q`; `python -m bsd_library validate`; `python -m bsd_library coverage --out docs/coverage.md --check`.
- [ ] **Step 2 (Lead): Commit** `Add continuous checks` as a commit holding only this file, and push the branch. If the push is refused because the session may not change workflow files, drop that commit, save the file as `tools/ci.yml`, commit and push that, and tell the owner to move it to `.github/workflows/ci.yml`.
- [ ] **Step 3 (Lead): Open a draft pull request** for `claude/gear-library-tooling` into `main`, titled `Gear library tooling and add-on`. Its description lists what each command does and the five Review Focus lines with the tests that cover them.
- [ ] **Step 4 (Lead): Watch the first run.** Expected: both jobs pass. If `import bpy` fails for a missing shared library, add the package that provides the named file to the `apt-get` line and push again. If the file was saved as `tools/ci.yml` there is no run until the owner moves it: say in the pull request that the checks have not run, and do this step after the move and before the merge.
- [ ] **Step 5 (Lead): Merge when the owner says so.** Task 16 starts from `main` after the merge.

### Task 16: Proving series: Tomcat Light Duty 12 in, then Medium Duty 20.5 in, plated

This task follows section 8 of the spec once per series. The Light Duty 12 in series goes through every step and merges before the Medium Duty 20.5 in series starts. Each series has its own branch (`claude/tomcat-ld12-plated`, then `claude/tomcat-md20-plated`) and its own pull request.

Steps marked **Entry** run on the lighter tier. Steps marked **Check** run on the stronger tier, with a fresh reviewer that sees the catalog file and the sources but not the entry pass's reasoning. Only the lead changes a `status`.

**Files, per series:**
- Create: `catalog/truss/tomcat/ld12-plated.toml`, `docs/contact-sheets/truss/tomcat/ld12-plated.svg` (then `md20-plated.toml` and `md20-plated.svg`)
- Modify: `catalog/approved.json`, `docs/coverage.md`

**Scope and fixed decisions:**
- Format: the same as `tests/fixtures/catalog/truss/test/box.toml`, which is the worked example.
- Sources, both open and both reachable on 2026-12-26. Key `ds`: the maker's data sheet, `Box Truss - Light Duty Truss 12" x 12" - Plated` or `Box Truss - Medium Duty Truss 20.5" x 20.5" - Plated`, linked from `https://www.tomcatglobal.com/pages/download-center`; `page` is the sheet's page number. Key `web`: the collection page `https://www.tomcatglobal.com/collections/light-duty-12x12-plated` or `https://www.tomcatglobal.com/collections/medium-duty-20-5x20-5-plated`; `page` is the item code of the product page the figure is on. Every value is read from these at entry time.
- Series: `id = "tomcat.ld12-plated"`, `name = "Light Duty 12 in Plated"`; then `id = "tomcat.md20-plated"`, `name = "Medium Duty 20.5 in Plated"`. Both: `brand = "Tomcat"`, `brand_id = "tomcat"`, `category = "truss"`, `profile = "box"`, `connection_system_published = "Plated"`.
- `connection_system = "plated-12"` and `"plated-20-5"`: the two series share the maker's name for the connection but not a bolt pattern, so they must not count as matching each other.
- `cross_section_reference` is read from the sheet's end view: `outside` when the printed 12 in or 20.5 in spans the outer faces of the chords, which is what is expected.
- Products, 14 per series: nine straights (item codes ending `024B 030B 036B 048B 060B 072B 096B 120B 144B`) and five corner blocks (`C2B C3B C4B C5B C6B`), prefixed `1212-` or `2020-`. Every corner block is `kind = "junction"`.
- Product IDs use the item code in lowercase without its `TC` prefix, for example `tomcat.ld12-plated.1212-120b`; `part_numbers` holds the code as printed. These IDs are permanent once released.
- Product names: a straight is `<length> straight` with the length in feet as the maker prints it (`10 ft straight`, `2.5 ft straight`); a block is `<n> way corner`.
- Weight is the total printed on the data sheet. The SI value converts the first figure printed; the second figure goes in `published_alt`. The web pages' weight-per-foot figures disagree with the sheets for some lengths; they are recorded in `notes` and never used to work out a total.
- Where the data sheet prints no total weight (expected for 12 ft in both series and 2.5 ft in the 20.5 in series), the product stays `draft` with `not_published = ["weight"]` and a `status_reason`. It is not guessed. It is still built and shown on the contact sheet, and it is left out of the release.
- Corner blocks:
  - The sheet draws each block in plan and dimensions the 2, 3 and 4 way blocks on two axes. Those two `size` axes cite `ds`. The third axis cites `web`. Where the sheet and a product page disagree on an axis the sheet prints, the sheet wins and the other figure goes in `notes`.
  - The product pages give one size for every block of a series, which cannot be right for all of them. A block the sheet does not dimension at all (expected for the 5 and 6 way blocks) therefore stays `draft` with `not_published = ["size"]` and a `status_reason`, and has no model yet.
  - `ways` are the faces that carry a plate in the sheet's drawing of that block. The maker builds other orientations to order; `notes` says the record is the orientation drawn.
  - `extent` is entered for an axis only when the drawing shows how its size splits about the centre lines of the ways, for example a plate on one face only. It is `estimated` with a `basis` naming the drawing. Otherwise it is left out: the build then centres that axis and lists `extent_default` among the estimates.
- Tube sizes, finishes and joint hardware are entered when printed. A chord or brace diameter that is not printed is entered as `estimated` with a `basis` naming the drawing it was scaled from. Both sheets say which faces carry diagonal bracing: `diagonal_faces` is entered from the sheet's words and drawings. The number of brace panels is not dimensioned: `brace_panels` stays unset and the series lists `brace_panels` in `not_published`.
- No load figure is entered. `load_document` points at page 2 of each sheet.
- Left for later Tomcat work: spigoted versions; tru, articulated, variable, wedge, hinge and sleeve blocks; base plates; circles.

For each series in turn:

- [ ] **Step 1 (Entry): Enter the series.** Every product is `status = "draft"` and `rev = 1`; every quantity cites its source and page.
- [ ] **Step 2 (Entry): Run** `python -m bsd_library validate` and `python -m bsd_library check-sources`. Expected: no errors, and every source answers 200. Commit `Enter Tomcat <series name> as draft`. The entry pass ends here and reports what it entered, what it could not find, and anything it was unsure of.
- [ ] **Step 3 (Check): Independent check.** The reviewer opens the sources and compares every number, code and name in the file. It returns a table of record, field, catalog value, source value and verdict. The lead has every mismatch fixed and checked again, then sets the products that passed and have every required fact to `checked`.
- [ ] **Step 4 (Lead): Build.** Run `python -m bsd_library build --out build/library`. Expected: no size errors; the report names all 14 products of the series, each as built or as skipped with its reason; every `checked` product is built.
- [ ] **Step 5 (Lead): Contact sheet and coverage.** Run `python -m bsd_library contact-sheet --out docs/contact-sheets --series <series id>` and `python -m bsd_library coverage --out docs/coverage.md`. Look at the sheet: every product has its numbers, and every built product has a model and a symbol.
- [ ] **Step 6 (Lead): Commit** `Add Tomcat <series name> truss`, push, and open a draft pull request. Its description links the contact sheet on the branch and lists every estimated detail, every `not_published` fact and every draft product with its reason. It also says that each 2, 3 and 4 way block is recorded in the orientation the sheet draws, and that the maker builds others to order.
- [ ] **Step 7 (Lead): Owner review.** Stop here until the owner has reviewed the contact sheet. On approval, set the checked products to `approved`, run `python -m bsd_library approve`, regenerate the contact sheet and the coverage page, commit `Approve Tomcat <series name> truss after owner review`, push, and merge when the owner says so.

### Task 17: Release 0.1

**Files:**
- Create: `CHANGELOG.md`
- Modify: `README.md`

**Interfaces:**
- Consumes: the `package` command (Task 14), the merged catalog (Task 16), and the Pack-drag recipe in "Blender facts".

All steps of this task are **Lead** steps.

- [ ] **Step 1: Build the release files** on a branch `claude/release-0.1` cut from `main` after both series have merged: `python -m bsd_library package --out dist` in `.venv-bl52`. Expected: `dist/bsd_gear-0.1.0.zip` and `dist/bsd-library-0.1.0.zip`; the library's index holds only approved products.
- [ ] **Step 2: Try the release as a user would**, with a script run in `.venv-bl53` and a fresh `BLENDER_USER_RESOURCES`: unzip the library, add it as an asset library, install the add-on zip, then place the pieces one at a time with the Pack-drag recipe, which leaves each at the origin. Place the first `tomcat.ld12-plated.1212-120b`. Place a second, move it to (3.3, 0.3, 0) and run Connect with only it selected. Place the third piece, an approved Light Duty corner block or a third straight if no block is approved, move it to (6.4, 0.3, 0) and run Connect with only it selected. Then switch one piece to simple and back, and total the three. Expected: no errors; each Connect reports `Connected`; the second is joined to the first and the third to the second, each joined pair of connection points within 1 mm in world space; and the total weight equals the sum of the three records' weights in the index.
- [ ] **Step 3: Ask for the desktop check.** A real drag from the Asset Browser cannot be run without a screen. Ask the owner to install both zips in desktop Blender 5.2 or later as `docs/install.md` says, drag one truss into an empty scene, and confirm three things: the piece can be moved; the `Show Design` tab shows its data; a second copy joins the first with Connect. The release notes say whether this check has been done.
- [ ] **Step 4: Write `CHANGELOG.md`** for 0.1.0 and add install steps and the coverage link to `README.md`. Commit `Prepare release 0.1.0`, open a draft pull request, and merge when the owner says so.
- [ ] **Step 5: Create the release as a draft** on GitHub: tag `v0.1.0` on `main`, both zips attached, notes from the changelog. If the session cannot create it, give the owner the two zips and the notes instead. Publishing the release is the owner's step; tell them it is ready.
