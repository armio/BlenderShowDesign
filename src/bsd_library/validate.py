"""The rules every catalog entry must meet, and the check of source addresses.

The loader leaves a field as None when its type is wrong and has already said
so, so every rule here allows for None.
"""

import math
import re
import unicodedata
from collections.abc import Callable
from datetime import date

from bsd_library.approval import changed_message, fingerprint
from bsd_library.geometry import section_outside
from bsd_library.model import Catalog, Problem, Product, Quantity, Series
from bsd_library.units import resolution, to_si

_ID = re.compile(r"[a-z0-9-]+\.[a-z0-9-]+\.[a-z0-9-]+")
_MAX_ID = 40
# The series fields that become folder, file and catalog names.
_SLUG = re.compile(r"[a-z0-9-]+")
_MAX_DISPLAY_NAME = 120
# The longest object or mesh name, in UTF-8 bytes, that Blender keeps as given.
# Measured with bpy 5.2.6 and 5.3.1: bpy.data.objects.new and meshes.new, with
# names of 1-, 2-, 3- and 4-byte characters and growing length, then comparing
# the block's name with the one asked for.
MAX_NAME_BYTES = 255
# What the build puts after an ID to name its longest mesh: "@", the digest, ".simple".
_MESH_SUFFIX = "@00000000.simple"
# Blender holds a custom whole-number property in 32 bits.
_MAX_REV = 2**31 - 1

_PROFILES = ("box", "triangle", "ladder", "pre-rig", "other")
_REFERENCES = ("outside", "centres")
_DIAGONAL_FACES = ("all", "sides", "top-bottom")
_KINDS = ("straight", "junction")
_STATUSES = ("draft", "checked", "approved")
_ACCESS = ("open", "registration")
_AXES = ("x", "y", "z")
_FACES = ("+x", "-x", "+y", "-y", "+z", "-z")

# How far a published figure may be from the SI value beside it.
_TOLERANCE = {"mm": 0.05, "kg": 0.005, "W": 0.5}
_EXTENT_TOLERANCE_MM = 0.1
# Room for the rounding of floating point arithmetic at a limit.
_SLACK = 1e-9


class _Subject:
    """Collects what is wrong with one series or product."""

    def __init__(self, problems: list[Problem], file: str, ident: str | None) -> None:
        self.problems = problems
        self.file = file
        self.id = ident

    def error(self, message: str) -> None:
        self.problems.append(Problem("error", self.file, self.id, message))

    def warning(self, message: str) -> None:
        self.problems.append(Problem("warning", self.file, self.id, message))


def validate(catalog: Catalog, *, require_record: bool = True) -> list[Problem]:
    """Return the loader's problems followed by every broken rule.

    Without `require_record`, an approved product need not be in the record yet.
    """
    problems = list(catalog.problems)
    for series in catalog.series:
        _check_series(_Subject(problems, series.file, series.id), series)
    ids: dict[str, str] = {}
    names: dict[str, str] = {}
    for product in catalog.products:
        subject = _Subject(problems, product.series.file, product.id)
        _check_id(subject, product, ids)
        _check_display_name(subject, product, names)
        _check_product(subject, product)
        _check_required(subject, product)
        _check_approval(subject, product, catalog.approved.get(product.id), require_record)
    for file, keys in catalog.raw_keys.items():
        for owner, key in keys:
            _Subject(problems, file, owner).error(f"unknown key {key!r}")
    return problems


def display_name(product: Product) -> str | None:
    """The name of the product's object in the library, or None if a part of it could not be read."""
    parts = (product.series.brand, product.series.name, product.name)
    return None if None in parts else " ".join(parts)


def check_sources(catalog: Catalog, fetch: Callable[[str], int]) -> list[Problem]:
    """Fetch every distinct source address once and report those that do not answer 200.

    `fetch` returns the final HTTP status of an address, after redirects.
    """
    problems: list[Problem] = []
    seen: set[str] = set()
    for series in catalog.series:
        subject = _Subject(problems, series.file, series.id)
        for source in series.sources.values():
            if not source.url or source.url in seen:
                continue
            seen.add(source.url)
            try:
                status = fetch(source.url)
            except Exception as error:
                subject.error(f"cannot fetch {source.url}: {error}")
            else:
                if status != 200:
                    subject.error(f"status {status} from {source.url}")
    return problems


def _check_choice(subject: _Subject, field: str, value: str | None, choices: tuple[str, ...]) -> None:
    if value is not None and value not in choices:
        subject.error(f"{field} {value!r} is not one of: {', '.join(choices)}")


def _check_named(subject: _Subject, field: str, value: str | None) -> bool:
    """Report a name that is absent or blank; say whether there is one to check further."""
    if value is None:  # the wrong type, which the loader has reported
        return False
    if not value.strip():
        subject.error(f"{field} is missing")
        return False
    return True


def _check_names(subject: _Subject, series: Series) -> None:
    """The build makes paths, catalog lines and tags of these, so no draft is excused."""
    for field in ("brand_id", "category"):
        value = getattr(series, field)
        if _check_named(subject, field, value) and not _SLUG.fullmatch(value):
            subject.error(f"{field} {value!r} is not lowercase letters, digits and hyphens")
    for field in ("brand", "name"):
        value = getattr(series, field)
        if _check_named(subject, field, value) and any(
                char in "/:" or unicodedata.category(char) == "Cc" for char in value):
            subject.error(f"{field} {value!r} has a '/', a ':' or a control character")


def _check_folder(subject: _Subject, series: Series) -> None:
    """Paths are made of the category and brand_id, so two files of one name must not share them."""
    folder = [series.category, series.brand_id]
    # A name that cannot be a folder has been reported as such.
    if all(name and _SLUG.fullmatch(name) for name in folder) and series.file.split("/")[:-1] != folder:
        subject.error(f"file must be in the folder {'/'.join(folder)}/")


def _check_series(subject: _Subject, series: Series) -> None:
    _check_names(subject, series)
    _check_folder(subject, series)
    # An absent profile or reference is "", which the rules on required facts report.
    _check_choice(subject, "profile", series.profile or None, _PROFILES)
    _check_choice(subject, "cross_section_reference", series.cross_section_reference or None, _REFERENCES)
    _check_choice(subject, "diagonal_faces", series.diagonal_faces, _DIAGONAL_FACES)

    _check_quantity(subject, series, "width", series.width, may_estimate=False)
    _check_quantity(subject, series, "height", series.height, may_estimate=False)
    _check_quantity(subject, series, "chord_od", series.chord_od,
                    may_estimate=series.cross_section_reference != "centres")
    _check_quantity(subject, series, "chord_wall", series.chord_wall)
    _check_quantity(subject, series, "brace_od", series.brace_od)
    _check_section(subject, series)

    for source in series.sources.values():
        label = f"source {source.key!r}"
        if source.url is not None and not source.url.startswith("https://"):
            subject.error(f"{label}: url {source.url!r} is not https")
        if source.retrieved is not None and not _is_date(source.retrieved):
            subject.error(f"{label}: retrieved {source.retrieved!r} is not an ISO date")
        _check_choice(subject, f"{label}: access", source.access, _ACCESS)
    if series.load_source is not None and series.load_source not in series.sources:
        subject.error(f"load_document names a missing source {series.load_source!r}")


def _check_section(subject: _Subject, series: Series) -> None:
    """The chords of a box section must fit side by side."""
    width, height, chord = series.width, series.height, series.chord_od
    if series.profile != "box" or not all(q is not None and _is_size(q.value) for q in (width, height, chord)):
        return
    # Without it nothing says whether width and height are outside sizes.
    if series.cross_section_reference not in _REFERENCES:
        return
    for axis, outside in zip(("width", "height"), section_outside(series)):
        _check_chords_fit(subject, f"outside {axis}", outside * 1000, chord.value)


def _check_chords_fit(subject: _Subject, field: str, mm: float, chord_mm: float) -> None:
    if mm < 2 * chord_mm - _SLACK:
        subject.error(f"{field} {mm:g} mm is less than twice chord_od {chord_mm:g} mm: the chords would overlap")


def _is_date(text: str) -> bool:
    try:
        date.fromisoformat(text)
    except ValueError:
        return False
    return True


def _check_id(subject: _Subject, product: Product, ids: dict[str, str]) -> None:
    ident = product.id
    if not _ID.fullmatch(ident):
        subject.error("ID is not brand.series.model in lowercase letters, digits and hyphens")
    if len(ident) > _MAX_ID:
        subject.error(f"ID is longer than {_MAX_ID} characters")
    if len(f"{ident}{_MESH_SUFFIX}".encode()) > MAX_NAME_BYTES:
        subject.error("ID is too long for the name of its simple mesh")
    series_id = product.series.id
    if series_id is not None and not ident.startswith(f"{series_id}."):
        subject.error(f"ID does not start with its series ID {series_id!r}")
    if ident in ids:
        subject.error(f"ID is used twice: in {ids[ident]} and in {subject.file}")
    else:
        ids[ident] = subject.file


def _check_display_name(subject: _Subject, product: Product, names: dict[str, str]) -> None:
    name = display_name(product)
    if name is None:
        return
    if len(name) > _MAX_DISPLAY_NAME:
        subject.error(f"display name is longer than {_MAX_DISPLAY_NAME} characters")
    if len(name.encode()) > MAX_NAME_BYTES:
        subject.error(f"display name is longer than {MAX_NAME_BYTES} bytes")
    if name in names:
        subject.error(f"display name {name!r} is used twice: by {names[name]} and by {product.id}")
    else:
        names[name] = product.id


def _check_product(subject: _Subject, product: Product) -> None:
    series = product.series
    _check_named(subject, "name", product.name)
    _check_choice(subject, "kind", product.kind, _KINDS)
    _check_choice(subject, "status", product.status, _STATUSES)
    if product.rev is not None and product.rev < 1:
        subject.error("rev is below 1")
    if product.rev is not None and product.rev > _MAX_REV:
        subject.error(f"rev is above {_MAX_REV}")
    if product.brace_panels is not None and product.brace_panels < 1:
        subject.error("brace_panels is below 1")

    size = product.size or {}
    extent = product.extent or {}
    _check_quantity(subject, series, "length", product.length, may_estimate=False)
    for axis, quantity in size.items():
        _check_quantity(subject, series, f"size.{axis}", quantity, may_estimate=False)
    for face, quantity in extent.items():
        _check_quantity(subject, series, f"extent.{face}", quantity)
    _check_quantity(subject, series, "weight", product.weight, may_estimate=False)
    _check_quantity(subject, series, "power", product.power)

    if product.kind == "junction":
        if product.ways:
            _check_ways(subject, product.ways)
        _check_extents(subject, size, extent)
        chord = series.chord_od
        if chord is not None and _is_size(chord.value):
            for axis, quantity in size.items():
                if _is_size(quantity.value):
                    _check_chords_fit(subject, f"size.{axis}", quantity.value, chord.value)


def _check_ways(subject: _Subject, ways: tuple[str, ...]) -> None:
    for way in ways:
        _check_choice(subject, "ways entry", way, _FACES)
    if not (2 <= len(ways) <= 6 and len(set(ways)) == len(ways)):
        subject.error("ways is not 2 to 6 distinct faces")


def _check_extents(subject: _Subject, size: dict[str, Quantity], extent: dict[str, Quantity]) -> None:
    for axis, whole in size.items():
        sides = [
            extent[face].value if face in extent else whole.value / 2
            for face in (f"+{axis}", f"-{axis}")
        ]
        # Written as "not within" so that a value of nan is an error too.
        if not abs(sum(sides) - whole.value) <= _EXTENT_TOLERANCE_MM + _SLACK:
            subject.error(f"extent on {axis} adds up to {sum(sides):g} mm, size is {whole.value:g} mm")


def _check_quantity(subject: _Subject, series: Series, field: str, quantity: Quantity | None,
                    may_estimate: bool = True) -> None:
    """Apply the rules on one figure: where it comes from and whether it agrees."""
    if quantity is None:
        return
    if not _is_size(quantity.value):
        subject.error(f"{field} must be a finite number above zero")
    if quantity.estimated:
        if not may_estimate:
            subject.error(f"{field} may not be estimated")
        if not quantity.basis:
            subject.error(f"{field} is estimated and lacks basis")
        if quantity.published is not None:
            subject.error(f"{field} is estimated and has a published figure")
    else:
        for key in ("published", "source", "page"):
            if not getattr(quantity, key):
                subject.error(f"{field} lacks {key}")
        if quantity.source and quantity.source not in series.sources:
            subject.error(f"{field} names a source that does not exist: {quantity.source!r}")
    _check_published(subject, field, quantity)
    _check_published_alt(subject, field, quantity)


def _is_size(value: float) -> bool:
    """Say whether a value can be compared with a published figure at all."""
    return math.isfinite(value) and value > 0


def _read_figure(subject: _Subject, field: str, text: str, unit: str) -> float | None:
    """Return the SI value of a published figure, or report why there is none."""
    try:
        value, figure_unit = to_si(text)
    except (ValueError, OverflowError):
        subject.error(f"{field}: cannot read the figure {text!r}")
        return None
    if figure_unit != unit:
        subject.error(f"{field}: {text!r} is in a different kind of unit from {unit}")
        return None
    return value


def _check_published(subject: _Subject, field: str, quantity: Quantity) -> None:
    text, unit = quantity.published, quantity.unit
    if text is None:
        return
    value = _read_figure(subject, field, text, unit)
    if value is None or not _is_size(quantity.value):
        return
    if not abs(value - quantity.value) <= _TOLERANCE[unit] + _SLACK:
        subject.error(f"{field}: {quantity.value:g} {unit} does not match the published figure {text!r}")


def _check_published_alt(subject: _Subject, field: str, quantity: Quantity) -> None:
    text, unit = quantity.published_alt, quantity.unit
    if text is None:
        return
    value = _read_figure(subject, field, text, unit)
    if value is None or not _is_size(quantity.value):
        return
    difference = abs(value - quantity.value)
    step = resolution(text)
    message = f"{field}: {quantity.value:g} {unit} is {difference:.3g} {unit} from the second published figure {text!r}"
    if not difference < step - _SLACK:
        subject.error(message)
    elif difference > step / 2 + _SLACK:
        subject.warning(message)


def _check_approval(subject: _Subject, product: Product, entry: dict | None, require_record: bool) -> None:
    """Hold an approved record still: a change to it takes a higher revision."""
    rev = product.rev
    if rev is None:  # the wrong type, which the loader has reported
        return
    if entry is not None and rev < entry["rev"]:
        # Approving cannot mend this, so it is the only thing said.
        subject.error(f"revision is lower than the approved revision {entry['rev']}")
        return
    if require_record and product.status == "approved" and (entry is None or entry["rev"] != rev):
        subject.error('approved but not recorded: run "python -m bsd_library approve" after the owner\'s review')
    if entry is not None and rev == entry["rev"] and fingerprint(product) != entry["fingerprint"]:
        subject.error(changed_message(rev))


def _check_required(subject: _Subject, product: Product) -> None:
    """Report the missing facts that an explained draft does not excuse."""
    series = product.series

    def require(field: str, present: object, listed: tuple[str, ...] | None, name: str | None = None) -> None:
        excused = product.status == "draft" and product.status_reason and field in (listed or ())
        if not present and not excused:
            subject.error(f"{name or field} is missing")

    if product.kind == "straight":
        require("length", product.length, product.not_published)
    elif product.kind == "junction":
        require("ways", product.ways, product.not_published)
        for axis in _AXES:
            require("size", axis in (product.size or {}), product.not_published, f"size.{axis}")
    require("weight", product.weight, product.not_published)

    fields = ["profile", "cross_section_reference", "width", "height",
              "connection_system", "connection_system_published"]
    if series.profile == "box":
        fields += ["chord_od", "brace_od"]
    for field in fields:
        require(field, getattr(series, field), series.not_published)
