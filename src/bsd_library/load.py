"""Read the catalog's TOML files and its record of approvals into the model.

Bad content never raises: it becomes a Problem, and keys the loader does not
know are listed for the validator.
"""

import json
import tomllib
from collections import Counter
from pathlib import Path

from bsd_library.model import Catalog, Problem, Product, Quantity, Series, SideBrace, Source
from bsd_library.props import (CABLE_SIZES, ROLLING_SIZES, SPIGOT_SIZES, SOCKET_SIZES, SOCKET_LAYOUT, CAPTURE_SIZES, VIDEO_SIZES, SQUARE_SIZES, END_FITTING_SIZES, FORK_SIZES, PLAN_BRACE_SIZES, PLATE_EDGE_SIZES, PLATE_FITTING_SIZES,
                               RECEIVER_PROFILES, SIDE_HOLE_SIZES, STACK_SIZES)

APPROVED_FILENAME = "approved.json"
# The order of the brands, for the coverage page: the one .toml file that is no series.
RANKINGS_FILENAME = "rankings.toml"

# The key a quantity table carries its value under, and the unit it then has.
_UNITS = {"mm": "mm", "kg": "kg", "w": "W"}

# The names a junction's `size` and `extent` tables may use.
_AXES = ("x", "y", "z")
_FACES = ("+x", "-x", "+y", "-y", "+z", "-z")


def load_catalog(root: Path) -> Catalog:
    """Load every <root>/<category>/<brand>/<series>.toml and <root>/approved.json.

    Any other .toml file under the root but rankings.toml at the top is a problem.
    """
    series: list[Series] = []
    products: list[Product] = []
    problems: list[Problem] = []
    raw_keys: dict[str, tuple[tuple[str | None, str], ...]] = {}
    files = {path.relative_to(root).as_posix(): path for path in root.glob("*/*/*.toml", case_sensitive=True)}
    misplaced = {
        path.relative_to(root).as_posix()
        for path in root.rglob("*") if path.suffix.lower() == ".toml" and path.is_file()
    } - {*files, RANKINGS_FILENAME}
    for name in sorted(misplaced):
        message = "not loaded: a series file belongs at <category>/<brand_id>/<name>.toml"
        problems.append(Problem("error", name, None, message))
    for name, path in sorted(files.items()):
        file = _File(name)
        try:
            with path.open("rb") as stream:
                data = tomllib.load(stream)
        except (OSError, ValueError, RecursionError) as error:
            file.error(None, f"cannot read the file: {error}")
        else:
            _read_file(file, data, series, products)
        problems += file.problems
        if file.unknown:
            raw_keys[name] = tuple(file.unknown)
    approved, problem = read_approved(root)
    if problem is not None:
        problems.append(Problem("error", APPROVED_FILENAME, None, problem))
    # An unreadable file still occupies <category>/<brand_id>/<series>.toml.
    loaded = {s.file for s in series}
    unread = frozenset(f"{path.parent.name}.{path.stem}" for name, path in files.items() if name not in loaded)
    return Catalog(tuple(series), tuple(products), tuple(problems), raw_keys, approved, root, unread_series=unread)


def read_approved(root: Path) -> tuple[dict[str, dict], str | None]:
    """Return the entries of <root>/approved.json and, if it cannot be read, why.

    A missing file has no entries, and neither has one that cannot be read.
    """
    repeated: list[str] = []

    def to_dict(pairs: list[tuple]) -> dict:
        # The outermost object is closed last, so what stays here is its keys, the IDs.
        repeated[:] = [key for key, count in Counter(key for key, _ in pairs).items() if count > 1]
        return dict(pairs)

    try:
        data = json.loads((root / APPROVED_FILENAME).read_text(encoding="utf-8"), object_pairs_hook=to_dict)
    except FileNotFoundError:
        return {}, None
    except (OSError, ValueError, RecursionError) as error:
        return {}, f"cannot read the file: {error}"
    if not isinstance(data, dict) or not all(map(_is_approval, data.values())):
        return {}, 'is not {id: {"rev": whole number of at least 1, "fingerprint": text}}'
    if repeated:
        return {}, f"has an ID more than once: {', '.join(map(repr, repeated))}"
    return data, None


def _is_approval(entry) -> bool:
    if not isinstance(entry, dict) or entry.keys() != {"rev", "fingerprint"}:
        return False
    rev = _whole(entry["rev"])
    return rev is not None and rev >= 1 and _text(entry["fingerprint"]) is not None


class _File:
    """What has been found wrong or unrecognised in one file."""

    def __init__(self, name: str) -> None:
        self.name = name
        self.problems: list[Problem] = []
        self.unknown: list[tuple[str | None, str]] = []

    def error(self, owner: str | None, message: str) -> None:
        self.problems.append(Problem("error", self.name, owner, message))


class _Table:
    """One TOML table, emptied key by key as it is read.

    `owner` is the ID of the series or product the table belongs to, `path` the
    dotted prefix of its keys and `label` what error messages put before that.
    """

    def __init__(self, data: dict, file: _File, owner: str | None = None,
                 path: str = "", label: str = "") -> None:
        self.rest = dict(data)
        self.file = file
        self.owner = owner
        self.path = path
        self.label = label

    def error(self, key: str, what: str) -> None:
        self.file.error(self.owner, f"{self.label}{self.path}{key} {what}")

    def take(self, key: str, convert, missing=None):
        """Remove a key and return its value, or None if it has the wrong type."""
        if key not in self.rest:
            return missing
        value = convert(self.rest.pop(key))
        if value is None:
            self.error(key, "has the wrong type")
        return value

    def child(self, key: str, data: dict) -> "_Table":
        return _Table(data, self.file, self.owner, f"{self.path}{key}.", self.label)

    def close(self) -> None:
        """Record the keys that nothing has taken."""
        self.file.unknown += [(self.owner, self.path + key) for key in self.rest]

    def quantity(self, key: str, si_key: str) -> Quantity | None:
        data = self.take(key, _table)
        if data is None:
            return None
        table = self.child(key, data)
        if si_key not in data:
            self.error(key, f"has no {si_key} value")
        value = table.take(si_key, _number)
        published = table.take("published", _text)
        published_alt = table.take("published_alt", _text)
        source = table.take("source", _text)
        page = table.take("page", _text)
        estimated = table.take("estimated", _flag, False)
        basis = table.take("basis", _text)
        per_length = table.take("per_length", _text)
        table.close()
        if value is None:
            return None
        return Quantity(value, _UNITS[si_key], published, published_alt, source, page, estimated, basis, per_length)

    def quantities(self, key: str, si_key: str, names: tuple[str, ...]) -> dict[str, Quantity] | None:
        """Read a table of quantities, leaving out those that cannot be read."""
        data = self.take(key, _table, {})
        if data is None:
            return None
        table = self.child(key, data)
        found = {name: table.quantity(name, si_key) for name in data if name in names}
        table.close()
        return {name: quantity for name, quantity in found.items() if quantity is not None}


def _text(value):
    return value if isinstance(value, str) else None


def _texts(value):
    if isinstance(value, list) and all(isinstance(item, str) for item in value):
        return tuple(value)
    return None


def _flag(value):
    return value if isinstance(value, bool) else None


def _whole(value):
    return value if type(value) is int else None


def _number(value):
    if type(value) not in (int, float):
        return None
    try:
        return float(value)
    except OverflowError:
        return None


def _numbers(value):
    """A list of at least one number, as floats."""
    if isinstance(value, list) and value:
        numbers = tuple(map(_number, value))
        if None not in numbers:
            return numbers
    return None


def _counts(value):
    if isinstance(value, list) and value and all(_whole(n) is not None and n > 0 for n in value):
        return tuple(value)
    return None


def _spans(value, count=2):
    """A nonempty list of fixed-length measurement rows."""
    if isinstance(value, list) and value:
        spans = tuple(map(_numbers, value))
        if all(row is not None and len(row) == count for row in spans):
            return spans
    return None


def _table(value):
    return value if isinstance(value, dict) else None


def _array(value):
    return value if isinstance(value, list) else None


def _read_file(file: _File, data: dict, series: list[Series], products: list[Product]) -> None:
    """Add one parsed file's series and products to the lists."""
    top = _Table(data, file)
    schema = top.rest.pop("schema", None)
    if schema is None:
        file.error(None, "schema is missing: expected schema = 1")
        return
    if _whole(schema) != 1:
        file.error(None, "unsupported schema: expected the integer 1")
        return
    header = top.rest.pop("series", None)
    if not isinstance(header, dict):
        file.error(None, "no [series] table")
        return
    source_entries = top.take("source", _array, []) or []
    product_entries = top.take("product", _array, []) or []
    top.close()

    one_series = _read_series(file, header, _read_sources(file, source_entries))
    series.append(one_series)
    for number, entry in enumerate(product_entries, 1):
        product = _read_product(file, entry, number, one_series)
        if product is not None:
            products.append(product)


def _read_sources(file: _File, entries: list) -> dict[str, Source]:
    sources = {}
    for number, entry in enumerate(entries, 1):
        if not isinstance(entry, dict):
            file.error(None, f"source {number} is not a table")
            continue
        table = _Table(entry, file, label=f"source {number}: ")
        key = table.take("key", _text, "")
        url = table.take("url", _text, "")
        title = table.take("title", _text, "")
        edition = table.take("edition", _text, "")
        retrieved = table.take("retrieved", _text, "")
        access = table.take("access", _text, "")
        table.close()
        if not key:
            file.error(None, f"source {number} has no key")
            continue
        if key in sources:
            file.error(None, f"source {number}: key {key!r} is used twice")
            continue
        sources[key] = Source(key, url, title, edition, retrieved, access)
    return sources


def _read_series(file: _File, data: dict, sources: dict[str, Source]) -> Series:
    ident = data.get("id")
    table = _Table(data, file, _text(ident))
    ident = table.take("id", _text, "")

    load_source = load_page = None
    load_document = table.take("load_document", _table)
    if load_document is not None:
        document = table.child("load_document", load_document)
        # "" for a key the table lacks, so that None says that there is no table at all.
        load_source = document.take("source", _text, "")
        load_page = document.take("page", _text, "")
        document.close()

    one_series = Series(
        id=ident,
        brand=table.take("brand", _text, ""),
        brand_id=table.take("brand_id", _text, ""),
        name=table.take("name", _text, ""),
        category=table.take("category", _text, ""),
        profile=table.take("profile", _text, ""),
        connection_system=table.take("connection_system", _text, ""),
        connection_system_published=table.take("connection_system_published", _text, ""),
        joint_hardware=table.take("joint_hardware", _text, ""),
        finishes=table.take("finishes", _texts, ()),
        cross_section_reference=table.take("cross_section_reference", _text, ""),
        width=table.quantity("width", "mm"),
        height=table.quantity("height", "mm"),
        chord_od=table.quantity("chord_od", "mm"),
        chord_wall=table.quantity("chord_wall", "mm"),
        brace_od=table.quantity("brace_od", "mm"),
        diagonal_faces=table.take("diagonal_faces", _text),
        cross_tubes=table.take("cross_tubes", _text),
        load_source=load_source,
        load_page=load_page,
        not_published=table.take("not_published", _texts, ()),
        sources=sources,
        file=file.name,
        brace_wall=table.quantity("brace_wall", "mm"),
        brace_pitch=table.quantity("brace_pitch", "mm"),
        brace_verticals=table.take("brace_verticals", _flag, False),
        end_plate=table.quantity("end_plate", "mm"),
        end_plate_bars=table.take("end_plate_bars", _text),
        end_plate_bar=table.quantity("end_plate_bar", "mm"),
        end_plate_recess=table.quantity("end_plate_recess", "mm"),
        end_plate_inset=table.quantity("end_plate_inset", "mm"),
        end_plate_height=table.quantity("end_plate_height", "mm"),
        end_plate_chamfer=table.quantity("end_plate_chamfer", "mm"),
        end_plate_return=table.quantity("end_plate_return", "mm"),
        end_plate_return_height=table.quantity("end_plate_return_height", "mm"),
        end_frame_depth=table.quantity("end_frame_depth", "mm"),
        end_frame_width=table.quantity("end_frame_width", "mm"),
        end_frame_setback=table.quantity("end_frame_setback", "mm"),
        end_frame_wall=table.quantity("end_frame_wall", "mm"),
        end_frame_cut=table.quantity("end_frame_cut", "mm"),
        end_frame_alignment=table.take("end_frame_alignment", _text),
        end_insert_bore=table.quantity("end_insert_bore", "mm"),
        end_insert_depth=table.quantity("end_insert_depth", "mm"),
        end_insert_lip=table.quantity("end_insert_lip", "mm"),
        end_insert_clearance=table.quantity("end_insert_clearance", "mm"),
        receiver_rings=table.take("receiver_rings", _whole),
        receiver_length=table.quantity("receiver_length", "mm"),
        receiver_od=table.quantity("receiver_od", "mm"),
        receiver_bore=table.quantity("receiver_bore", "mm"),
        pin_offset=table.quantity("pin_offset", "mm"),
        pin_hole=table.quantity("pin_hole", "mm"),
        pin_exit=table.quantity("pin_exit", "mm"),
        pin_layout=table.take("pin_layout", _text),
        insert_cap_offset=table.quantity("insert_cap_offset", "mm"),
        insert_cap_diameter=table.quantity("insert_cap_diameter", "mm"),
        receiver_outer_profile=table.take("receiver_outer_profile", _spans) or (),
        receiver_inner_profile=table.take("receiver_inner_profile", _spans) or (),
        bolt_centres=table.quantity("bolt_centres", "mm"),
        bolt_centres_vertical=table.quantity("bolt_centres_vertical", "mm"),
        bolt_centres_inner=table.quantity("bolt_centres_inner", "mm"),
        bolt_hole=table.quantity("bolt_hole", "mm"),
        cross_od=table.quantity("cross_od", "mm"),
        lower_tie_od=table.quantity("lower_tie_od", "mm"),
        upper_tie_od=table.quantity("upper_tie_od", "mm"),
        **{name: table.quantity(name, "mm") for name in (*CABLE_SIZES, *ROLLING_SIZES, *SPIGOT_SIZES, *SOCKET_SIZES, *CAPTURE_SIZES, *VIDEO_SIZES, *SQUARE_SIZES)},
        intermediate_post_od=table.quantity("intermediate_post_od", "mm"),
        section_brace_od=table.quantity("section_brace_od", "mm"),
        diagonal_run=table.quantity("diagonal_run", "mm"),
        frame_every=table.take("frame_every", _whole),
        bay_top_od=table.quantity("bay_top_od", "mm"),
        bay_bottom_od=table.quantity("bay_bottom_od", "mm"),
        diagonal_foot=table.quantity("diagonal_foot", "mm"),
        brace_inset=table.quantity("brace_inset", "mm"),
        block_frame_depth=table.quantity("block_frame_depth", "mm"),
        block_frame_width=table.quantity("block_frame_width", "mm"),
        block_end_chamfer=table.quantity("block_end_chamfer", "mm"),
        frame_inset=table.quantity("frame_inset", "mm"),
        corner_gusset_leg=table.quantity("corner_gusset_leg", "mm"),
        corner_gusset_thickness=table.quantity("corner_gusset_thickness", "mm"),
        frame_plate_thickness=table.quantity("frame_plate_thickness", "mm"),
        frame_plate_size=table.quantity("frame_plate_size", "mm"),
        frame_opening_width=table.quantity("frame_opening_width", "mm"),
        frame_opening_height=table.quantity("frame_opening_height", "mm"),
        frame_corner_radius=table.quantity("frame_corner_radius", "mm"),
        frame_edge_radius=table.quantity("frame_edge_radius", "mm"),
        chord_pitch=table.quantity("chord_pitch", "mm"),
        frame_post_inset=table.quantity("frame_post_inset", "mm"),
        section_brace_span=table.quantity("section_brace_span", "mm"),
        cross_wall=table.quantity("cross_wall", "mm"),
        centre_frame_setback=table.quantity("centre_frame_setback", "mm"),
        section_brace_rise=table.quantity("section_brace_rise", "mm"),
        **{name: table.quantity(name, "mm") for name in (*FORK_SIZES, *STACK_SIZES, *PLAN_BRACE_SIZES)},
    )
    table.close()
    return one_series


def _read_side_braces(product: _Table) -> tuple[SideBrace, ...]:
    """The product's list of tables `{ side = "+y", low = 90.0, high = -90.0 }`, without those that cannot be read."""
    braces = []
    for number, entry in enumerate(product.take("side_braces", _array, []) or [], 1):
        if not isinstance(entry, dict):
            product.error(f"side_braces entry {number}", "is not a table")
            continue
        table = product.child(f"side_braces[{number}]", entry)
        values = (table.take("side", _text), table.take("low", _number), table.take("high", _number))
        table.close()
        for name in ("side", "low", "high"):
            if name not in entry:
                table.error(name, "is missing")
        if None not in values:
            braces.append(SideBrace(*values))
    return tuple(braces)


def _read_end_fitting(table: _Table) -> dict | None:
    data = table.take("end_fitting", _table)
    if data is None:
        return None
    fitting = table.child("end_fitting", data)
    sizes = {name: fitting.quantity(name, "mm") for name in (*END_FITTING_SIZES, *PLATE_FITTING_SIZES)}
    profiles = {name: fitting.take(name, _spans) for name in RECEIVER_PROFILES}
    fitting.close()
    return {name: value for name, value in (sizes | profiles).items() if value is not None}


def _read_product(file: _File, data, number: int, series: Series) -> Product | None:
    if not isinstance(data, dict):
        file.error(None, f"product {number} is not a table")
        return None
    if "id" not in data:
        file.error(None, f"product {number} has no id")
        return None
    ident = _text(data["id"])
    if ident is None:
        file.error(None, f"product {number}: id has the wrong type")
        return None

    table = _Table(data, file, ident)
    del table.rest["id"]
    reason = table.take("status_reason", _text)
    product = Product(
        id=ident,
        series=series,
        kind=table.take("kind", _text, ""),
        name=table.take("name", _text, ""),
        part_numbers=table.take("part_numbers", _texts, ()),
        finish=table.take("finish", _text),
        length=table.quantity("length", "mm"),
        size=table.quantities("size", "mm", _AXES),
        extent=table.quantities("extent", "mm", _FACES),
        ways=table.take("ways", _texts, ()),
        brace_panels=table.take("brace_panels", _whole),
        frame_centres=table.take("frame_centres", _numbers) or (),
        panel_nodes=table.take("panel_nodes", _numbers) or (),
        top_panel_nodes=table.take("top_panel_nodes", _numbers) or (),
        panel_run=table.take("panel_run", _number),
        opposed_panel_offset=table.take("opposed_panel_offset", _number),
        bend_radius=table.quantity("bend_radius", "mm"),
        end_bend=table.take("end_bend", _flag, False),
        end_fitting=_read_end_fitting(table),
        insert_cap_offset=table.quantity("insert_cap_offset", "mm"),
        insert_cap_diameter=table.quantity("insert_cap_diameter", "mm"),
        insert_cap_layout=table.take("insert_cap_layout", _text),
        insert_cap_inner_diameter=table.quantity("insert_cap_inner_diameter", "mm"),
        insert_cap_slot_angle=table.take("insert_cap_slot_angle", _number),
        insert_cap_bevel_angle=table.take("insert_cap_bevel_angle", _number),
        **{name: table.quantity(name, "mm") for name in SIDE_HOLE_SIZES},
        insert_pin_hole=table.quantity("insert_pin_hole", "mm"),
        insert_pin_shank=table.quantity("insert_pin_shank", "mm"),
        opposite_spans=table.take("opposite_spans", _spans) or (),
        diagonal_spans=table.take("diagonal_spans", _spans) or (),
        top_spans=table.take("top_spans", _spans) or (),
        bottom_spans=table.take("bottom_spans", _spans) or (),
        omit_gussets=table.take("omit_gussets", _flag, False),
        frame_cutback=table.quantity("frame_cutback", "mm"),
        second_section_brace_od=table.quantity("second_section_brace_od", "mm"),
        **{name: table.quantity(name, "mm") for name in PLATE_EDGE_SIZES},
        corner_plate_offset=table.quantity("corner_plate_offset", "mm"),
        corner_plate_radius=table.quantity("corner_plate_radius", "mm"),
        corner_plate_gap=table.quantity("corner_plate_gap", "mm"),
        internal_frames=table.take("internal_frames", _numbers) or (),
        castors=table.take("castors", lambda values: _spans(values, 3)) or (),
        castor_diameter=table.quantity("castor_diameter", "mm"),
        castor_tie_wall=table.quantity("castor_tie_wall", "mm"),
        **{name: table.quantity(name, "mm") for name in SOCKET_LAYOUT},
        castor_trail=table.quantity("castor_trail", "mm"),
        castor_stud_height=table.quantity("castor_stud_height", "mm"),
        rolling_height=table.quantity("rolling_height", "mm"),
        plan_spans=table.take("plan_spans", _spans) or (),
        side_offsets=table.take("side_offsets", _spans) or (),
        rail_starts=table.take("rail_starts", _numbers) or (),
        rail_counts=table.take("rail_counts", _counts) or (),
        cross_positions=table.take("cross_positions", lambda values: () if values == [] else _numbers(values)),
        cross_faces=table.take("cross_faces", lambda values: _texts(values) or None) or (),
        diagonal_cut=table.take("diagonal_cut", _text),
        first_diagonal=table.take("first_diagonal", _text),
        first_top_diagonal=table.take("first_top_diagonal", _text),
        section_braces=table.take("section_braces", _numbers) or (),
        first_section_brace=table.take("first_section_brace", _text),
        section_directions=table.take("section_directions", lambda values: _texts(values) or None) or (),
        diagonal_directions=table.take("diagonal_directions", lambda values: _texts(values) or None) or (),
        weight=table.quantity("weight", "kg"),
        power=table.quantity("power", "w"),
        status=table.take("status", _text, ""),
        status_reason=reason if reason and reason.strip() else None,
        rev=table.take("rev", _whole, 0),
        discontinued=table.take("discontinued", _flag, False),
        not_published=table.take("not_published", _texts, ()),
        notes=table.take("notes", _text),
        not_recorded=table.take("not_recorded", _texts, ()),
        through=table.take("through", _text),
        side_braces=_read_side_braces(table),
    )
    table.close()
    return product
