"""The rules every catalog entry must meet, and the check of source addresses.

The loader leaves a field as None when its type is wrong and has already said
so, so every rule here allows for None.
"""

import math
import re
import unicodedata
from collections.abc import Callable
from datetime import date
from itertools import pairwise

from bsd_library.approval import changed_message, fingerprint
from bsd_library.geometry import CORNERS, TWO_BARS, bars_along, frame_inset, panel_count, section_outside
from bsd_library.geometry.mesh import (CORNERS_OF_SECTION, bolt_places, corner_holes, corner_parts, hole_fits,
                                      hole_inside, long_edge_depth, plate_bars)
from bsd_library.geometry.junction import EXTENT_TOLERANCE_MM, brace_room, braces_meeting_strips, half_across
from bsd_library.geometry.truss_box import strip_met
from bsd_library.load import APPROVED_FILENAME
from bsd_library.model import Catalog, Problem, Product, Quantity, Series
from bsd_library.props import (BAY_SIZES, BLOCK_SIZES, CHAMFERED_END_SIZES, OTHER_KIND_FIELDS, RECEIVER_SIZES,
                               is_chamfered, not_published_names)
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
_DIAGONAL_FACES = ("all", "all-opposed", "sides", "top-bottom")
_PLATE_BARS = ("all", *TWO_BARS, CORNERS)
# What a series may only record of a plate that it records.
_OF_A_PLATE = ("end_plate_bars", "end_plate_bar", "end_plate_recess", "bolt_centres", "bolt_centres_inner", "bolt_hole")
_CHAMFERED_END = (*CHAMFERED_END_SIZES, "end_frame_alignment")
_RECEIVER = (*RECEIVER_SIZES, "receiver_rings")
_KINDS = ("straight", "junction")
_STATUSES = ("draft", "checked", "approved")
_ACCESS = ("open", "registration")
_AXES = ("x", "y", "z")
_FACES = ("+x", "-x", "+y", "-y", "+z", "-z")
# How far a side of a block with chamfered plates may be from where the trusses have theirs: printed sizes are rounded.
_BLOCK_TOLERANCE_MM = 0.25
# Deeper than this, what stands behind two neighbouring faces of a block, behind corner parts or behind bars, crosses
# outside the tube between them, which has flat sides: (1 + cos(15 degrees) / sqrt(2)) / 2 = 0.8415.
_DEEPEST_RETURN = 0.84

# The facts each level records, which are also what it may list in not_published,
# and a product in not_recorded.
_SERIES_FACTS = ("profile", "connection_system", "connection_system_published", "joint_hardware", "finishes",
                 "cross_section_reference", "width", "height", "chord_od", "chord_wall", "brace_od",
                 "brace_wall", "brace_pitch", "end_plate", "end_plate_bar", "end_plate_recess",
                 *_CHAMFERED_END, *BLOCK_SIZES, *_RECEIVER,
                 "bolt_centres", "bolt_centres_inner", "bolt_hole", "cross_od", "diagonal_run", "brace_inset",
                 *BAY_SIZES, "diagonal_faces", "cross_tubes", "load_document")
_PRODUCT_FACTS = ("part_numbers", "length", "size", "extent", "ways", "brace_panels", "panel_nodes", "panel_run",
                  "first_diagonal", "section_braces", "first_section_brace", "section_directions", "side_braces", "weight",
                  "power")
# What the box generators read, beyond what every product must record anyway.
_BOX_SERIES_READS = ("chord_od", "chord_wall", "brace_od", "diagonal_faces")
_BOX_PRODUCT_READS = {"straight": ("length", "brace_panels"), "junction": ("size",)}

# How far a published figure may be from the SI value beside it.
_TOLERANCE = {"mm": 0.05, "kg": 0.005, "W": 0.5}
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
    files: dict[str, list[str]] = {}
    for series in catalog.series:
        if series.id:
            files.setdefault(series.id, []).append(series.file)
    for series in catalog.series:
        subject = _Subject(problems, series.file, series.id)
        _check_series(subject, series)
        if len(files.get(series.id, ())) > 1:
            subject.error(f"series ID is used by more than one file: {', '.join(files[series.id])}")
        _check_listed_of_series(subject, series, [p for p in catalog.products if p.series.file == series.file])
    _check_brands(problems, catalog)
    # The facts reported as missing, by series file; they are not warned of as well.
    missing: dict[str, set[str]] = {}
    ids: dict[str, str] = {}
    names: dict[str, str] = {}
    for product in catalog.products:
        subject = _Subject(problems, product.series.file, product.id)
        _check_id(subject, product, ids)
        _check_display_name(subject, product, names)
        _check_product(subject, product)
        reported = _check_required(subject, product)
        missing.setdefault(product.series.file, set()).update(reported)
        _check_listed_of_product(subject, product)
        _check_listed_as_not_recorded(subject, product)
        _warn_of_unrecorded_product_facts(subject, product, reported | _unread(catalog, subject.file, subject.id))
        _check_approval(subject, product, catalog.approved.get(product.id), require_record)
    for series in catalog.series:
        subject = _Subject(problems, series.file, series.id)
        reported = missing.get(series.file, set()) | _unread(catalog, series.file, series.id)
        _warn_of_unrecorded_series_facts(subject, series, reported)
    held = {product.id for product in catalog.products}
    for ident in sorted(set(catalog.approved) - held):
        # Until its file can be read, we cannot tell whether the product is still in it.
        if ident.rpartition(".")[0] in catalog.unread_series:
            continue
        _Subject(problems, APPROVED_FILENAME, ident).error(
            "recorded as approved but missing from the catalog: an approved ID is never renamed or removed; "
            "restore it and mark it discontinued")
    for file, keys in catalog.raw_keys.items():
        for owner, key in keys:
            _Subject(problems, file, owner).error(f"unknown key {key!r}")
    return problems


def display_name(product: Product) -> str | None:
    """The name of the product's object in the library, or None if a part of it could not be read.

    It is "<product name>, <brand> <series name>". Blender cuts long names in the middle under the pictures of the
    Asset Browser, so the product's own name, which tells the pieces of a series apart, comes first.
    """
    name, brand, series = product.name, product.series.brand, product.series.name
    return None if None in (name, brand, series) else f"{name}, {brand} {series}"


def check_sources(catalog: Catalog, fetch: Callable[[str], int]) -> list[Problem]:
    """Fetch every distinct source address once and report those that do not answer 200.

    A 401 or 403 is only a warning if every reference to the address requires registration.
    `fetch` returns the final HTTP status of an address, after redirects.
    """
    problems: list[Problem] = []
    first: dict[str, _Subject] = {}
    public: dict[str, _Subject] = {}
    for series in catalog.series:
        subject = _Subject(problems, series.file, series.id)
        for source in series.sources.values():
            if not source.url:
                continue
            first.setdefault(source.url, subject)
            if source.access != "registration":
                public.setdefault(source.url, subject)
    for url, subject in first.items():
        try:
            status = fetch(url)
        except Exception as error:
            subject.error(f"cannot fetch {url}: {error}")
        else:
            if status in (401, 403) and url not in public:
                subject.warning(f"answers {status}: behind a registration, not checked")
            elif status != 200:
                public.get(url, subject).error(f"status {status} from {url}")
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
    # A blank connection system is reported as a missing fact.
    if series.connection_system and not _SLUG.fullmatch(series.connection_system):
        subject.error(f"connection_system {series.connection_system!r} is not lowercase letters, digits and hyphens")
    brand_id = series.brand_id
    if series.id is not None and brand_id and _SLUG.fullmatch(brand_id):
        prefix, dot, suffix = series.id.partition(".")
        if not dot or prefix != brand_id:
            subject.error(f"series ID does not start with its brand_id {brand_id!r}")
        elif not _SLUG.fullmatch(suffix):
            subject.error("series ID is not brand.series in lowercase letters, digits and hyphens")
    for field in ("brand", "name"):
        value = getattr(series, field)
        if _check_named(subject, field, value) and any(
                char in "/:" or unicodedata.category(char) == "Cc" for char in value):
            subject.error(f"{field} {value!r} has a '/', a ':' or a control character")


def _check_brands(problems: list[Problem], catalog: Catalog) -> None:
    """A brand has one brand_id and a brand_id one brand, over the whole catalog.

    The first file loaded that has either sets the pair, and a later file that differs is reported.
    """
    ids: dict[str, Series] = {}  # by the brand's name, whatever its case
    brands: dict[str, Series] = {}  # by brand_id
    for series in catalog.series:
        brand, brand_id = series.brand, series.brand_id
        # One that is absent or cannot be a folder has been reported as such.
        if not brand or not brand.strip() or not brand_id or not _SLUG.fullmatch(brand_id):
            continue
        subject = _Subject(problems, series.file, series.id)
        first = ids.setdefault(brand.casefold(), series)
        if first.brand_id != brand_id:
            subject.error(f"brand {brand!r} has brand_id {brand_id!r}, but {first.file} gives "
                          f"brand {first.brand!r} the brand_id {first.brand_id!r}")
        first = brands.setdefault(brand_id, series)
        if first.brand != brand:
            subject.error(f"brand_id {brand_id!r} has brand {brand!r}, but {first.file} gives "
                          f"brand_id {brand_id!r} the brand {first.brand!r}")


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
    _check_quantity(subject, series, "brace_wall", series.brace_wall)
    _check_quantity(subject, series, "brace_pitch", series.brace_pitch)
    _check_quantity(subject, series, "end_plate", series.end_plate)
    _check_quantity(subject, series, "end_plate_bar", series.end_plate_bar)
    _check_quantity(subject, series, "end_plate_recess", series.end_plate_recess)
    for name in (*CHAMFERED_END_SIZES, *BLOCK_SIZES, *RECEIVER_SIZES):
        _check_quantity(subject, series, name, getattr(series, name))
    _check_quantity(subject, series, "bolt_centres", series.bolt_centres)
    _check_quantity(subject, series, "bolt_centres_inner", series.bolt_centres_inner)
    _check_quantity(subject, series, "bolt_hole", series.bolt_hole)
    _check_quantity(subject, series, "cross_od", series.cross_od)
    _check_quantity(subject, series, "diagonal_run", series.diagonal_run)
    for name in ("brace_inset", *BAY_SIZES):
        _check_quantity(subject, series, name, getattr(series, name))
    _check_section(subject, series)
    _check_plate(subject, series)
    if any(getattr(series, name) is not None for name in _RECEIVER):
        _check_receivers(subject, series)
    _check_cross(subject, series)
    _check_bays(subject, series)

    for source in series.sources.values():
        label = f"source {source.key!r}"
        if source.url is not None and not source.url.startswith("https://"):
            subject.error(f"{label}: url {source.url!r} is not https")
        if source.retrieved is not None and not _is_date(source.retrieved):
            subject.error(f"{label}: retrieved {source.retrieved!r} is not an ISO date")
        _check_choice(subject, f"{label}: access", source.access, _ACCESS)
        _check_named(subject, f"{label}: title", source.title)
        _check_named(subject, f"{label}: edition", source.edition)
    _check_load_document(subject, series)


def _check_load_document(subject: _Subject, series: Series) -> None:
    source, page = series.load_source, series.load_page
    if source is not None:
        if not source.strip():
            subject.error("load_document lacks source")
        elif source not in series.sources:
            subject.error(f"load_document names a missing source {source!r}")
    if page is not None and not page.strip():
        subject.error("load_document lacks page")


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


def _usable(quantity: Quantity | None) -> bool:
    return quantity is not None and _is_size(quantity.value)


def _check_cross(subject: _Subject, series: Series) -> None:
    """The size and arrangement of the members joining the chords, which are no thicker than the chords."""
    chord = series.chord_od
    for name in ("cross_od", "bay_top_od", "bay_bottom_od"):
        across = getattr(series, name)
        if _usable(across) and _usable(chord) and across.value > chord.value + _SLACK:
            subject.error(f"{name} is larger than chord_od")
    layouts = ("alternating", "paired-every-second", "paired-every-third")
    _check_choice(subject, "cross_tubes", series.cross_tubes, layouts)
    if series.cross_tubes in layouts:
        if series.diagonal_faces != "sides":
            subject.error('cross_tubes needs diagonal_faces = "sides"')
        if series.brace_verticals:
            subject.error("cross_tubes cannot be used with brace_verticals")
        if series.diagonal_run is not None and series.cross_tubes != "paired-every-third":
            subject.error("cross_tubes cannot be used with diagonal_run")


def _check_bays(subject: _Subject, series: Series) -> None:
    """The facts of a straight that full frames divide into bays."""
    if series.frame_every is None:
        for name in BAY_SIZES:
            if getattr(series, name) is not None:
                subject.error(f"{name} needs frame_every")
    else:
        if series.frame_every < 2:
            subject.error("frame_every is below 2")
        if series.brace_verticals:
            subject.error("brace_verticals is not used with frame_every")
        for name in ("diagonal_run", "cross_tubes", "receiver_rings", "brace_inset"):
            if getattr(series, name) is not None:
                subject.error(f"{name} is not used with frame_every")
    for name in ("bay_top_od", "bay_bottom_od"):
        # Only a top and a bottom without diagonals have members inside a bay.
        if getattr(series, name) is not None and series.diagonal_faces != "sides":
            subject.error(f'{name} needs diagonal_faces = "sides"')


def _check_receivers(subject: _Subject, series: Series) -> None:
    """A receiver fits the chord and leaves room for a pin between the rings and the rear bevel."""
    if series.end_plate is not None:
        subject.error("receivers cannot be used with end_plate")
    if series.receiver_rings is not None and series.receiver_rings not in (1, 2):
        subject.error("receiver_rings must be 1 or 2")
    sizes = (*RECEIVER_SIZES, "chord_od", "chord_wall", "brace_od")
    for name in (*sizes, "receiver_rings"):
        if getattr(series, name) is None:
            subject.error(f"receivers need {name}")
    if not all(_usable(getattr(series, name)) for name in sizes):
        return

    chord, wall = series.chord_od.value, series.chord_wall.value
    bore, outer = series.receiver_bore.value, series.receiver_od.value
    if 2 * wall >= chord:
        subject.error("chord_wall must be less than half of chord_od")
    elif bore > chord - 2 * wall + _SLACK:
        subject.error("receiver_bore exceeds the inside diameter of the chord")
    if outer <= bore or outer > chord + _SLACK:
        subject.error("receiver_od must exceed receiver_bore and be no larger than chord_od")
    if series.brace_od.value > chord + _SLACK:
        subject.error("brace_od is larger than chord_od")

    length, offset, hole = series.receiver_length.value, series.pin_offset.value, series.pin_hole.value
    if hole > bore / 2 + _SLACK:
        subject.error("pin_hole exceeds half of receiver_bore")
    if series.pin_exit.value > hole + _SLACK:
        subject.error("pin_exit exceeds pin_hole")
    if offset - hole / 2 <= 0.35 * length + _SLACK or offset + hole / 2 >= 0.9 * length - _SLACK:
        subject.error("pin_offset must keep the entire pin hole between 35% and 90% of receiver_length")


def _check_plate(subject: _Subject, series: Series) -> None:
    """The bars of a connection plate and its bolt holes."""
    _check_choice(subject, "end_plate_bars", series.end_plate_bars, _PLATE_BARS)
    bars, inner, centres = series.end_plate_bars, series.bolt_centres_inner, series.bolt_centres
    if inner is not None and bars != CORNERS:
        subject.error('bolt_centres_inner needs end_plate_bars = "corners"')
    if is_chamfered(series):
        _check_chamfered_end(subject, series)
        return
    for name in BLOCK_SIZES:
        if getattr(series, name) is not None:
            subject.error(f"{name} needs chamfered end plates")
    if series.end_plate is None:
        for name in _OF_A_PLATE + (("end_plate_return",) if bars == CORNERS else ()):
            if getattr(series, name) is not None:
                subject.error(f"{name} needs end_plate")
    if series.bolt_hole is not None and series.bolt_centres is None:
        subject.error("bolt_hole needs bolt_centres")
    if bars == CORNERS and series.end_plate_bar is None:
        subject.error('end_plate_bars = "corners" needs end_plate_bar')
    if inner is not None and centres is None:
        subject.error("bolt_centres_inner needs bolt_centres")
    if _usable(inner) and _usable(centres) and inner.value >= centres.value - _SLACK:
        subject.error("bolt_centres_inner is not smaller than bolt_centres")
    _check_plate_recess(subject, series)
    _check_plate_sizes(subject, series)
    if bars == CORNERS:
        _check_corner_tubes(subject, series)


def _check_corner_tubes(subject: _Subject, series: Series) -> None:
    """Between corner parts, chords with a wall are open: the wall leaves a bore, and the braces can be cut to fit."""
    wall, chord = series.chord_wall, series.chord_od
    if not (_usable(wall) and _usable(chord)):
        return
    if 2 * wall.value >= chord.value:
        subject.error("chord_wall must be less than half of chord_od")
    # The other members across are never thicker than a chord.
    if _usable(series.brace_od) and series.brace_od.value > chord.value + _SLACK:
        subject.error("brace_od is larger than chord_od: a brace cannot be cut to fit the chord")


def _check_plate_recess(subject: _Subject, series: Series) -> None:
    """The rounded ends of a recessed side bar follow the outside of the chords."""
    recess, chord, bar = series.end_plate_recess, series.chord_od, series.end_plate_bar
    if recess is None:
        return
    if series.end_plate_bars != "sides":
        subject.error('end_plate_recess needs end_plate_bars = "sides"')
    if chord is None:
        subject.error("end_plate_recess needs chord_od")
    if not _usable(chord):
        return
    if _usable(recess) and recess.value >= chord.value / 2:
        subject.error("end_plate_recess must be less than half of chord_od")
    if _usable(bar) and bar.value < chord.value:
        subject.error("end_plate_bar is narrower than chord_od for a recessed plate")


def _check_chamfered_end(subject: _Subject, series: Series) -> None:
    """Check the end in the same bar-local coordinates as the generator."""
    horizontal = series.end_plate_bars == "top-bottom"
    if series.end_plate_bars not in TWO_BARS:
        subject.error('chamfered end plates need end_plate_bars = "sides" or "top-bottom"')
    if series.end_plate_recess is not None:
        subject.error("chamfered end plates cannot have end_plate_recess")
    _check_choice(subject, "end_frame_alignment", series.end_frame_alignment, _REFERENCES)
    sizes = (*CHAMFERED_END_SIZES, "end_plate", "end_plate_bar", "bolt_centres", "bolt_hole", "chord_od", "chord_wall")
    if horizontal and series.end_plate_return is None:
        sizes = tuple(name for name in sizes if name != "end_plate_return")
    for name in (*sizes, "end_frame_alignment"):
        if getattr(series, name) is None:
            subject.error(f"chamfered end plates need {name}")
    if series.cross_section_reference not in _REFERENCES or series.end_frame_alignment not in _REFERENCES:
        return
    if not all(_usable(getattr(series, name)) for name in (*sizes, "width", "height")):
        return

    chord = series.chord_od.value
    if 2 * series.chord_wall.value >= chord:
        subject.error("chord_wall must be less than half of chord_od")
    for name in ("end_frame_width", "block_frame_width"):
        quantity = getattr(series, name)
        if _usable(quantity) and quantity.value > chord + _SLACK:
            subject.error(f"{name} is larger than chord_od")
    _check_end_fit(subject, series, "end_frame_width", "end_plate_chamfer")


def _check_end_fit(
    subject: _Subject, series: Series, frame_name: str, chamfer_name: str, short: tuple[float, float] = (0.0, 0.0)
) -> None:
    """Fit two bars and their legs between the four chords and in front of the frame, for a series whose chamfered
    end is otherwise complete. The frame's width and the cut of the bars are those of the two series fields named:
    a straight's, or those of the end sides of a block. A block draws the bars `short` mm further in and lower, where
    a side of it across or up is that much short of the section."""
    horizontal = series.end_plate_bars == "top-bottom"
    width, height = (outside * 1000 for outside in section_outside(series))
    if horizontal:
        width, height = height, width
    chord, frame = series.chord_od.value, getattr(series, frame_name).value

    # By symmetry it is enough to check the upper half of the right bar, measured from the section centre.
    outer = width / 2 - series.end_plate_inset.value
    inner = outer - series.end_plate_bar.value
    top, chamfer = series.end_plate_height.value / 2, getattr(series, chamfer_name).value
    in_by, down_by = short
    note = ""
    if max(short) > _SLACK:
        note = f" (with the {max(short):.3g} mm by which a side of the block is short of the section)"
    if inner - in_by <= _SLACK:
        subject.error("end_plate_inset and end_plate_bar must leave a gap between the bars" + note)
    if 2 * top > height + _SLACK:
        subject.error("end_plate_height exceeds the section " + ("width" if horizontal else "height"))
    if chamfer >= min(top - down_by, series.end_plate_bar.value):
        subject.error(f"{chamfer_name} must be less than the bar width and half the plate height" + note)

    # The cut is y + z = limit. A circle projects its radius times sqrt(2) onto y + z.
    limit = outer + top - chamfer
    chord_centre_sum = (width + height) / 2 - chord
    if limit > chord_centre_sum - chord / math.sqrt(2) + _SLACK:
        subject.error(f"{chamfer_name} does not clear the chord ends")

    setback = frame if series.end_frame_alignment == "outside" else (chord + frame) / 2
    frame_y, frame_z = width / 2 - setback, height / 2 - setback
    if outer <= frame_y + _SLACK and top <= frame_z + _SLACK:
        subject.error("the plate does not reach the end frame")
    # The inner return is as thick as the plate. Both it and the frame must leave the hole open.
    lip = inner + (series.end_plate.value if series.end_plate_return else 0.0)
    rise = min(top, frame_z)
    if series.end_plate_return and lip + rise > limit + _SLACK:
        subject.error(f"the return extends beyond {chamfer_name}")
    # The holes stay where they are, and what is round them moves with the bars.
    clear = ((lip - in_by, min(outer, frame_y) - in_by), (0, rise - down_by))
    centres, hole = series.bolt_centres.value, series.bolt_hole.value
    if (centres + hole / math.sqrt(2) >= limit - in_by - down_by - _SLACK
            or not hole_fits((centres / 2, centres / 2), hole, clear)):
        subject.error("the bolt holes must clear the plate edges, returns and end frame" + note)


def _check_plate_sizes(subject: _Subject, series: Series) -> None:
    """Bars or corner parts no wider than half the section, and holes inside them."""
    bars = series.end_plate_bars
    sides = (series.width, series.height)
    if series.cross_section_reference == "centres":
        sides += (series.chord_od,)
    if bars not in (None, *_PLATE_BARS) or series.cross_section_reference not in _REFERENCES:
        return
    if not all(map(_usable, sides)):
        return
    width, height = (outside * 1000 for outside in section_outside(series))

    if _usable(series.end_plate_bar):
        # The side of the section across the bars.
        across = {"sides": width, "top-bottom": height}.get(bars, min(width, height))
        if 2 * series.end_plate_bar.value > across + _SLACK:
            subject.error("end_plate_bar is wider than half the section")
    if bars == CORNERS:
        _check_corner_parts(subject, series, width, height)
        return

    bar = series.chord_od if series.end_plate_bar is None else series.end_plate_bar
    centres, hole = series.bolt_centres, series.bolt_hole
    if series.end_plate is None or not all(map(_usable, (bar, centres, hole))):
        return
    if bars == "sides" and _usable(series.end_plate_recess) and _usable(series.chord_od):
        # The holes must lie entirely between the two rounded ends, each one chord radius high.
        height -= series.chord_od.value
    # A whole plate as on a straight, where up is the second direction across.
    rects = plate_bars(width, height, bar.value, bars_along(bars, 1))
    if not all(any(hole_fits(place, hole.value, rect) for rect in rects) for place in bolt_places(centres.value)):
        subject.error("the bolt holes do not lie in the bars of the plate")


def _check_corner_parts(subject: _Subject, series: Series, width: float, height: float) -> None:
    """A corner part long enough to clear its chord, and its holes inside it and apart. The sizes are in mm."""
    chord, reach = series.chord_od, series.end_plate_bar
    if not (_usable(chord) and _usable(reach)):
        return
    if reach.value <= chord.value / 2 * (1 + math.sqrt(2)) + _SLACK:
        subject.error("end_plate_bar is too short for a corner part")
        return
    centres, inner, hole = series.bolt_centres, series.bolt_centres_inner, series.bolt_hole
    if series.end_plate is None or not (_usable(centres) and _usable(hole) and (inner is None or _usable(inner))):
        return
    parts = corner_parts(width, height, chord.value, reach.value)
    # On a plate whose up is the second direction across; where it is the first, a hole that lies in its part
    # here lies in it there too.
    holes = corner_holes(1, centres.value, None if inner is None else inner.value)
    if not all(hole_inside(place, hole.value, part) for part, places in zip(parts, holes) for place in places):
        subject.error("the bolt holes do not lie in the corner parts of the plate")
    elif _usable(series.end_plate_return) and any(
            long_edge_depth(place, corner, width, height, chord.value, reach.value)
            <= series.end_plate.value + hole.value / 2 + _SLACK
            for corner, places in zip(CORNERS_OF_SECTION, holes) for place in places):
        subject.error("the bolt holes do not stand clear of the strips behind the corner parts")
    # The centres of the two holes are half the difference apart, and the part is cut half way between them.
    if inner is not None and inner.value < centres.value - _SLACK and centres.value - inner.value <= (
            2 * hole.value + _SLACK):
        subject.error("the two bolt holes of a corner part touch each other")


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
    _check_choice(subject, "through", product.through, _AXES)
    if product.rev is not None and product.rev < 1:
        subject.error("rev is below 1")
    if product.rev is not None and product.rev > _MAX_REV:
        subject.error(f"rev is above {_MAX_REV}")
    if product.brace_panels is not None and product.brace_panels < 1:
        subject.error("brace_panels is below 1")

    for field in OTHER_KIND_FIELDS.get(product.kind, ()):
        if getattr(product, field) not in (None, (), {}):
            subject.error(f"unknown key {field!r} for a {product.kind}")
    if product.through is not None and series.end_plate_bars != CORNERS and not is_chamfered(series):
        subject.error('through needs end_plate_bars = "corners" or chamfered end plates')

    if product.kind == "straight":
        _check_choice(subject, "first_diagonal", product.first_diagonal, ("up", "down"))
        if product.first_diagonal is not None and series.diagonal_faces != "sides":
            subject.error('first_diagonal needs diagonal_faces = "sides"')
        if series.cross_tubes == "paired-every-third" and product.brace_panels and product.brace_panels % 2:
            subject.error("paired-every-third needs an even brace_panels count")
        inset = series.brace_inset
        if _usable(inset) and _usable(product.length) and 2 * inset.value >= product.length.value:
            subject.error("brace_inset must be less than half the length")
        if product.panel_nodes:
            _check_panel_nodes(subject, product)
        _check_section_braces(subject, product)
        _check_panels(subject, product)
        if series.receiver_rings is not None:
            _check_receiver_frames(subject, product)
        if product.panel_run is not None:
            _check_panel_run(subject, product)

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
        if is_chamfered(series):
            # Top and bottom bars of a straight are a series' own; how a block would have them is not known.
            if series.end_plate_bars == "top-bottom":
                subject.error('a block cannot have end_plate_bars = "top-bottom" yet')
            if product.through not in ("x", "y"):
                subject.error('a block with chamfered end plates needs through = "x" or "y"')
        if series.receiver_rings is not None:
            subject.error("receivers are only for straights")
        if product.ways:
            _check_ways(subject, product.ways)
        _check_extents(subject, size, extent)
        chord = series.chord_od
        if chord is not None and _is_size(chord.value):
            for axis, quantity in size.items():
                if _is_size(quantity.value):
                    _check_chords_fit(subject, f"size.{axis}", quantity.value, chord.value)
            _check_frame_fits(subject, product)
        if series.end_plate_bars == CORNERS:
            _check_block_covers_section(subject, product)
        if is_chamfered(series):
            _check_framed_block(subject, product)
        if product.side_braces:
            _check_side_braces(subject, product)

    _check_plates_fit(subject, product)
    if product.kind == "straight" and series.end_plate_bars == CORNERS:
        _check_strips_clear(subject, product)


def _check_strips_clear(subject: _Subject, product: Product) -> None:
    """No member inside a straight runs into a strip behind a corner part."""
    series = product.series
    needed = (series.width, series.height, series.chord_od, series.brace_od, series.end_plate, series.end_plate_bar,
              series.end_plate_return, product.length)
    if not all(map(_usable, needed)) or series.cross_section_reference not in _REFERENCES:
        return
    # What is drawn is only worth judging where nothing else is wrong with the record.
    wrong = any(problem.level == "error" and problem.file == subject.file
                and problem.id in (series.id, product.id) for problem in subject.problems)
    if not wrong and strip_met(product):
        subject.error("a member inside the truss meets a strip behind the corner parts")


def _check_panel_nodes(subject: _Subject, product: Product) -> None:
    """Each pair of consecutive boundaries defines one panel of a straight."""
    nodes, length = product.panel_nodes, product.length
    if product.brace_panels is None:
        subject.error("panel_nodes needs brace_panels")
    elif len(nodes) != product.brace_panels + 1:
        subject.error("panel_nodes needs one more place than brace_panels")
    if _usable(length) and not all(0 < place < length.value for place in nodes):
        subject.error("panel_nodes holds a place outside the length")
    elif not all(a < b for a, b in pairwise(nodes)):
        subject.error("panel_nodes must be strictly increasing")
    if product.series.brace_inset is not None:
        subject.error("panel_nodes cannot be used with brace_inset")
    if not (product.notes or "").strip():
        subject.error("panel_nodes needs notes that say how the positions were estimated")


def _check_receiver_frames(subject: _Subject, product: Product) -> None:
    """The first and last section braces locate the end frames behind the two receivers."""
    series, places = product.series, product.section_braces
    if len(places) < 2 or not all(a < b for a, b in pairwise(places)):
        subject.error("section_braces needs at least two strictly increasing positions for receivers")
        return
    cross = series.cross_od or series.brace_od
    if not all(_usable(q) for q in (product.length, series.receiver_length, cross)):
        return
    start, end = places[0], places[-1]
    inset = min(start, product.length.value - end)
    if inset < series.receiver_length.value + cross.value / 2 - _SLACK:
        subject.error("section_braces must leave room for the receivers and half the frame tube diameter")
    if end - start <= cross.value + _SLACK:
        subject.error("section_braces must leave a gap between the end frames")
    if _usable(series.brace_inset) and series.brace_inset.value < max(start, product.length.value - end) - _SLACK:
        subject.error("brace_inset must keep the panels between the end frames")
    if any(x < start - _SLACK or x > end + _SLACK for x in product.panel_nodes):
        subject.error("panel_nodes must lie between the end frames")


def _check_panel_run(subject: _Subject, product: Product) -> None:
    """The centred diagonals may cross panel boundaries but must fit between the end frames."""
    run, nodes = product.panel_run, product.panel_nodes
    if product.series.frame_every is not None:
        subject.error("panel_run is not used with frame_every")
        return
    if product.series.diagonal_run is not None:
        subject.error("panel_run cannot be used with diagonal_run")
    if not nodes:
        subject.error("panel_run needs panel_nodes")
    if not _is_size(run):
        subject.error("panel_run must be a finite number above zero")
        return
    if len(nodes) < 2:
        return
    # The first and last centres bound all the others as the nodes are ordered.
    start, end = (nodes[0] + nodes[1] - run) / 2, (nodes[-2] + nodes[-1] + run) / 2
    if product.series.receiver_rings is not None and len(product.section_braces) >= 2:
        if start < product.section_braces[0] - _SLACK or end > product.section_braces[-1] + _SLACK:
            subject.error("panel_run must lie between the end frames")
    elif _usable(product.length) and (start < -_SLACK or end > product.length.value + _SLACK):
        subject.error("panel_run extends past the end of the straight")


def _check_section_braces(subject: _Subject, product: Product) -> None:
    """The braces inside a straight are between its ends."""
    _check_choice(subject, "first_section_brace", product.first_section_brace, ("up", "down"))
    if product.first_section_brace is not None and not product.section_braces:
        subject.error("first_section_brace needs section_braces")
    if product.section_directions:
        if product.first_section_brace is not None:
            subject.error("section_directions cannot be used with first_section_brace")
        if len(product.section_directions) != len(product.section_braces):
            subject.error("section_directions needs one direction per section_braces position")
        if any(direction not in ("up", "down") for direction in product.section_directions):
            subject.error("section_directions must contain only 'up' or 'down'")
    length = product.length
    # Written as "not within" so that a place of nan is an error too.
    if _usable(length) and not all(0 < place < length.value for place in product.section_braces):
        subject.error("section_braces holds a place outside the length")


def _check_panels(subject: _Subject, product: Product) -> None:
    """The panels of a straight fill whole bays, each longer than a cross tube is thick, and a diagonal's foot
    leaves a diagonal in each."""
    series = product.series
    every, panels = series.frame_every, product.brace_panels
    # Each of these is reported as such.
    if every is None or every < 2 or (panels is not None and panels < 1):
        return
    if panels is not None and panels % every:
        subject.error("brace_panels is not a multiple of frame_every")
    if product.panel_nodes:
        subject.error("panel_nodes is not used with frame_every")
        return

    length, foot, plate, depth = product.length, series.diagonal_foot, series.end_plate, series.end_frame_depth
    cross = series.brace_od if series.cross_od is None else series.cross_od
    if not all(map(_usable, (length, cross))) or not all(q is None or _usable(q) for q in (plate, depth)):
        return
    if panels is None:
        # The sizes that the estimate reads.
        if series.brace_pitch is not None:
            read = (series.brace_pitch,)
        else:
            read = (series.width, series.height)
            if series.cross_section_reference == "centres":
                read += (series.chord_od,)
        if not all(map(_usable, read)):
            return
        panels = panel_count(product)
    panel = (length.value - 2 * frame_inset(series) * 1000) / panels
    if panel <= cross.value + _SLACK:
        subject.error("a panel is no longer than a cross tube is thick")
    else:
        _check_bay_clearances(subject, series, panels, panel, cross.value)
    if _usable(foot) and foot.value >= panel - _SLACK:
        subject.error("diagonal_foot leaves no diagonal in a panel")


def _check_bay_clearances(subject: _Subject, series: Series, panels: int, panel: float, cross: float) -> None:
    """The members inside the bays and the full frames stand clear of each other and of the end frames."""
    every = series.frame_every
    # Only a series with diagonals on the sides has members inside a bay drawn.
    members = []
    if series.diagonal_faces == "sides":
        members = [q.value for q in (series.bay_top_od, series.bay_bottom_od) if _usable(q)]
    # The panels start at the centre of the end frame, half its depth before its inner side. A frame is a cross tube
    # deep unless the record says otherwise.
    deep = cross if series.end_frame_depth is None else series.end_frame_depth.value
    # An end frame flush with the outside, narrower than half a chord, starts this far above the axis of a tube
    # across the truss. A tube of radius r is then only sqrt(r**2 - above**2) thick towards it.
    above = 0.0
    chord, width = series.chord_od, series.end_frame_width
    # Where a fact that places a chamfered end frame, or its depth, is unknown, that is reported as such, and how
    # far the frame reaches is not judged.
    placed = _usable(chord) and _usable(width) and series.end_frame_alignment in _REFERENCES
    judged = (placed and series.end_frame_depth is not None) or not is_chamfered(series)
    if series.end_frame_alignment == "outside" and placed:
        above = max(0.0, chord.value / 2 - width.value)

    def meets_end_frame(distance: float, od: float) -> bool:
        """Whether a tube of diameter `od`, so far from the centre of the end frame, runs into it."""
        radius = od / 2
        within = deep / 2 + math.sqrt(max(0.0, radius**2 - above**2)) + _SLACK
        return judged and radius >= above - _SLACK and distance <= within

    # The first full frame inside the straight, if there are two bays or more.
    full_frame = every < panels
    if any(meets_end_frame(panel, od) for od in members):
        subject.error("a member inside a bay runs into the end frame")
    elif members and every > 2 and panel <= max(members) + _SLACK:
        subject.error("a member inside a bay runs into the next one")
    elif members and full_frame and panel <= (cross + max(members)) / 2 + _SLACK:
        subject.error("a member inside a bay runs into a full frame")
    elif full_frame and meets_end_frame(every * panel, cross):
        subject.error("a full frame runs into the end frame")


def _check_frame_fits(subject: _Subject, product: Product) -> None:
    """The frame of a block stands behind the plate of each way, where its chords must still fit."""
    plate, chord = product.series.end_plate, product.series.chord_od
    if not (_usable(plate) and _usable(chord)):
        return
    for axis, quantity in (product.size or {}).items():
        if _is_size(quantity.value):
            plates = sum(way in (product.ways or ()) for way in (f"+{axis}", f"-{axis}"))
            _check_chords_fit(subject, f"size.{axis} less its plates", quantity.value - plates * plate.value,
                              chord.value)


def _check_block_covers_section(subject: _Subject, product: Product) -> None:
    """With corner parts, no side of a block is much nearer the middle than the section of the trusses joining across it.

    Across the through tubes of a way, the parts of that way's plate stand round them, and a side that is short at all
    moves the tubes into the parts: it may be off by a rounding step only. On any other side the parts and their strips
    stay clear of the tubes until the side is short by (the square root of 2, less 1) times a chord's radius, where the
    tube reaches the cut corner of a part.
    """
    series = product.series
    needed = [series.width, series.height, series.chord_od]
    if series.cross_section_reference not in _REFERENCES or not all(map(_usable, needed)):
        return
    ways = tuple(way for way in product.ways or () if way in _FACES)
    through = product.through
    along = any(way[1] == through for way in ways)
    plate = series.end_plate.value if _usable(series.end_plate) else 0.0
    for face in _FACES:
        half = half_across(ways, face[1], section_outside(series))
        quantity, extent = (product.size or {}).get(face[1]), (product.extent or {}).get(face)
        if half is None or not _usable(quantity):
            continue
        short = EXTENT_TOLERANCE_MM if along and face[1] != through else (math.sqrt(2) - 1) * series.chord_od.value / 2
        side = (quantity.value / 2 if extent is None else extent.value) - plate * (face in ways)
        least = half * 1000 - short
        if side < least - _SLACK:
            subject.error(f"side {face} of the block, less its plate, is {side:g} mm from the middle: with corner "
                          f"parts it is no nearer than {least:g} mm, as the trusses that join across it reach "
                          f"{half * 1000:g} mm")


def _clean_series(subject: _Subject, product: Product) -> bool:
    """Whether nothing is wrong with the series, so that a block can be judged on what it says."""
    return not any(problem.level == "error" and problem.file == subject.file and problem.id == product.series.id
                   for problem in subject.problems)


def _block_reach(product: Product) -> dict[str, float] | None:
    """How far each face of a block is from its origin, in mm, or None if a size of it is not usable."""
    size, extent = product.size or {}, product.extent
    # An extent of the wrong type is None: the faces it would place are not known.
    if extent is None or not all(_usable(size.get(axis)) for axis in _AXES) or not all(map(_usable, extent.values())):
        return None
    return {face: extent[face].value if face in extent else size[face[1]].value / 2 for face in _FACES}


def _check_framed_block(subject: _Subject, product: Product) -> None:
    """A block with chamfered plates: its sides against the trusses that join it, and its plates, legs and frames
    against each other. The sizes are in mm."""
    series, through = product.series, product.through
    ways = tuple(way for way in product.ways or () if way in _FACES)
    reach = _block_reach(product)
    needed = (*CHAMFERED_END_SIZES, "end_plate", "end_plate_bar", "bolt_centres", "bolt_hole", "chord_od", "width",
              "height")
    if (reach is None or through not in ("x", "y") or series.end_plate_bars != "sides"
            or series.cross_section_reference not in _REFERENCES
            or not all(_usable(getattr(series, name)) for name in needed) or not _clean_series(subject, product)):
        return
    across = "y" if through == "x" else "x"
    width, height = (outside * 1000 for outside in section_outside(series))
    thick, chord = series.end_plate.value, series.chord_od.value

    # The plates of the sides along the tubes lie on them, and the tubes stand where those of the trusses do.
    for axis, half in ((across, width / 2), ("z", height / 2)):
        for face in (f"+{axis}", f"-{axis}"):
            side = reach[face] - thick * (face in ways)
            if not abs(side - half) <= _BLOCK_TOLERANCE_MM + _SLACK:
                subject.error(f"side {face} of the block, less its plate, is {side:g} mm from the middle: half the "
                              f"section there is {half:g} mm, and the two differ by no more than "
                              f"{_BLOCK_TOLERANCE_MM:g} mm")
    # The trusses on the sides along the tubes are a section wide.
    for face in (f"+{through}", f"-{through}"):
        side = reach[face] - thick
        if not side >= width / 2 - _BLOCK_TOLERANCE_MM - _SLACK:
            subject.error(f"side {face} of the block, less one plate thickness, is {side:g} mm from the middle: it "
                          f"is no nearer than {width / 2 - _BLOCK_TOLERANCE_MM:g} mm, half the width of the trusses "
                          "on the sides along the tubes")

    # A side that a rounded size leaves a little short of the section takes the bars of the block with it: in, on
    # the ends, and down, on every side. What is further short has its own message above.
    # The tubes go out with sides that are both a little long: `off` is how far the nearer one is drawn in.
    off, short = {}, {}
    for axis, half in ((across, width / 2), ("z", height / 2)):
        by = half - min(reach[face] - thick * (face in ways) for face in (f"+{axis}", f"-{axis}"))
        off[axis] = min(max(by, -_BLOCK_TOLERANCE_MM), _BLOCK_TOLERANCE_MM)
        short[axis] = max(off[axis], 0.0)

    # Only an end with a way has bars.
    if any(way[1] == through for way in ways):
        frame_name = "end_frame_width" if series.block_frame_width is None else "block_frame_width"
        cut_name = "end_plate_chamfer" if series.block_end_chamfer is None else "block_end_chamfer"
        _check_end_fit(subject, series, frame_name, cut_name, (short[across], short["z"]))

    depth = (series.block_frame_depth or series.end_frame_depth).value
    leg = series.end_plate_return.value
    outer = width / 2 - series.end_plate_inset.value
    lip = outer - series.end_plate_bar.value + thick
    top, cut = series.end_plate_height.value / 2, series.end_plate_chamfer.value
    centres, hole = series.bolt_centres.value, series.bolt_hole.value
    long_axes = sorted({way[1] for way in ways if way[1] != through})
    # How deep behind the plate the frame stands at each end of the block, or the leg of an end with a way.
    ends = {face: max(depth, leg if face in ways else 0.0) for face in (f"+{through}", f"-{through}")}
    if long_axes:
        # The uprights and the members across stand behind the bars, at each end of the block.
        uprights = min(reach[f"+{through}"], reach[f"-{through}"]) - thick - depth
        if centres / 2 + hole / 2 >= uprights - _SLACK:
            subject.error(f"the bolt holes of the bars on the sides along the tubes reach {centres / 2 + hole / 2:g} "
                          f"mm from the middle: they do not stand clear of the uprights at the ends of the block, "
                          f"which start {uprights:g} mm from it")
        clear = min(reach[face] - thick - deep for face, deep in ends.items())
        if lip > clear + _SLACK:
            subject.error(f"the legs behind the bars on the sides along the tubes reach {lip:g} mm from the middle: "
                          f"they do not stand clear of the ends of the block, where there is room to {clear:g} mm")
    for axis in long_axes:
        # The bars of these sides lie on the through tubes: their holes stand clear of them, and the bars reach them.
        inner = (width if axis == "z" else height) / 2 - chord
        for face in (f"+{axis}", f"-{axis}"):
            if face not in ways:
                continue
            # The tubes at either end of the bars' height stand where the sides of that axis put them.
            other = "z" if axis == across else across
            drawn = inner - off[other]
            if centres / 2 + hole / 2 >= drawn - _SLACK:
                subject.error(f"the bolt holes of the bars on {face} reach {centres / 2 + hole / 2:g} mm from the "
                              f"middle: they do not stand clear of the through tubes there, whose inner edge is "
                              f"{drawn:g} mm from it")
            # The series fits these bars at the full height; lowered, their holes and cut are judged again.
            low, outer_cut = top - short[other], series.end_plate_chamfer.value
            if short[other] > _SLACK and (
                    outer_cut >= min(low, series.end_plate_bar.value) - _SLACK
                    or centres / 2 + hole / 2 >= low - _SLACK
                    or centres + hole / math.sqrt(2) >= outer + low - outer_cut - _SLACK):
                subject.error(f"the bars on {face} are drawn {short[other]:.3g} mm lower than end_plate_height says, "
                              "as a side of the block is that much short of the section: their bolt holes and corner "
                              "cut do not fit")
            if top <= inner + _SLACK:
                subject.error(f"end_plate_height is {series.end_plate_height.value:g} mm: the bars on {face} do not "
                              f"reach the through tubes there, whose inner edge is {inner:g} mm from the middle")
            # A leg runs from the plate towards the tubes of the opposite side. Where that side has a way too, the
            # rule further down keeps each leg to its own half of the block.
            opposite = face.translate(str.maketrans("+-", "-+"))
            room = reach[face] + reach[opposite] - thick - chord
            if opposite not in ways and leg > room + _SLACK:
                subject.error(f"the legs behind the bars on {face} run {leg:g} mm in from the plate: there are "
                              f"{room:g} mm to the tubes of the opposite side")
    for axis in long_axes:
        # Where the leg's chord stands, seen along the leg.
        tube = (width if axis == "z" else height) / 2 - chord / 2
        if lip + min(top, tube) > outer + top - cut + _SLACK:
            subject.error("the return extends beyond end_plate_chamfer")
            break
    if "z" in long_axes and series.end_plate_height.value > width + _SLACK:
        subject.error(f"end_plate_height is {series.end_plate_height.value:g} mm: on the top or bottom of a block "
                      f"the bars run across it, which is {width:g} mm wide")

    one, other = (thick + deep for deep in ends.values())
    length = reach[f"+{through}"] + reach[f"-{through}"]
    if length <= one + other + _SLACK:
        deep = f"each is {one:g} mm deep" if one == other else f"they are {one:g} and {other:g} mm deep"
        subject.error(f"the frames, plates and legs of the two ends of the block leave no room between them: {deep}, "
                      f"and the block {length:g} mm long")
    for axis in long_axes:
        size = reach[f"+{axis}"] + reach[f"-{axis}"]
        if {f"+{axis}", f"-{axis}"} <= set(ways) and size <= 2 * (thick + leg) + _SLACK:
            subject.error(f"the plates and legs of the two sides on {axis} leave no room between them: each is "
                          f"{thick + leg:g} mm deep, and the block {size:g} mm across")
    if len(long_axes) == 2 and leg > _DEEPEST_RETURN * chord + _SLACK:
        subject.error("end_plate_return is more than 0.84 x chord_od: the legs behind two neighbouring sides of a "
                      "block would run through each other")


def _check_side_braces(subject: _Subject, product: Product) -> None:
    """The braces in the long sides of a block: where they are, and that they end clear of its frames."""
    series, through = product.series, product.through
    if through not in ("x", "y"):
        subject.error('side_braces needs through = "x" or "y"')
        return
    if series.chord_wall is None:
        subject.error("side_braces needs chord_wall")
    across = "y" if through == "x" else "x"
    sides = [brace.side for brace in product.side_braces]
    for side in dict.fromkeys(sides):
        if side not in (f"+{across}", f"-{across}"):
            subject.error(f'side_braces: {side!r} is not a long side: with through = "{through}" those are '
                          f"+{across} and -{across}")
        if sides.count(side) > 1:
            subject.error(f"side_braces has {side} more than once")
    fine = True
    for brace in product.side_braces:
        if not (math.isfinite(brace.low) and math.isfinite(brace.high)):
            subject.error(f"side_braces {brace.side}: low and high must be finite numbers")
            fine = False
        elif brace.low == brace.high:
            subject.error(f"side_braces {brace.side}: low and high are the same place")
            fine = False
    chord, brace_od, wall = series.chord_od, series.brace_od, series.chord_wall
    if not (all(map(_usable, (chord, brace_od, wall))) and 2 * wall.value < chord.value):
        return
    if brace_od.value > chord.value + _SLACK:
        subject.error("brace_od is larger than chord_od: a brace cannot be cut to fit the chord")
        return
    needed = [series.width, series.height, series.end_plate]
    if is_chamfered(series):
        needed += [series.block_frame_depth or series.end_frame_depth,
                   *(getattr(series, name) for name in ("end_plate_return", "end_plate_inset", "end_plate_bar"))]
    ways = product.ways
    # The places of the tubes follow from the ways, which have their own message if they cannot be read.
    if (not fine or not ways or not all(way in _FACES for way in ways) or _block_reach(product) is None
            or series.cross_section_reference not in _REFERENCES or not all(map(_usable, needed))
            or series.end_plate_bars not in _PLATE_BARS):
        return
    near, far, rise = (metres * 1000 for metres in brace_room(product))
    if rise <= 0:
        return
    for brace in product.side_braces:
        # A brace meets the surface of a tube this share of its way from the tube's centre line, and there shows
        # half its width along the tubes to either side.
        share = chord.value / 2 / rise
        feet = (brace.low + share * (brace.high - brace.low), brace.high - share * (brace.high - brace.low))
        half = brace_od.value / 2 * math.hypot(rise, brace.high - brace.low) / rise
        start, stop = min(feet) - half, max(feet) + half
        if start < near - _SLACK or stop > far + _SLACK:
            subject.error(f"side_braces {brace.side}: the brace reaches from {start:.1f} to {stop:.1f} mm on "
                          f"{through} and runs into the frame at an end of the block: there is room from {near:g} "
                          f"to {far:g} mm")
        elif is_chamfered(series) and brace.side in (f"+{across}", f"-{across}"):
            _check_brace_legs(subject, product, brace.side, start, stop, near, far)
    if (series.end_plate_bars == CORNERS and _usable(series.end_plate_return) and _clean_series(subject, product)
            and all(side in (f"+{across}", f"-{across}") for side in sides)):
        for side, way in braces_meeting_strips(product):
            subject.error(f"side_braces {side}: the brace would run into a strip behind the corner parts of {way}")


def _check_brace_legs(
    subject: _Subject, product: Product, side: str, start: float, stop: float, near: float, far: float
) -> None:
    """A brace in a side of a block with chamfered plates, which reaches from `start` to `stop` along the through
    tubes, against the legs behind the bars. In mm."""
    series, ways = product.series, product.ways
    chord, rod = series.chord_od.value / 2, series.brace_od.value / 2
    leg = series.end_plate_return.value
    width = section_outside(series)[0] * 1000
    # The inner faces of the legs, from the middle of the section.
    inner = width / 2 - series.end_plate_inset.value - series.end_plate_bar.value

    # The legs of the ends stand where the bars do. Where those reach a side's tubes, a leg deeper than the frame
    # leaves the brace less room.
    depth = (series.block_frame_depth or series.end_frame_depth).value
    if inner + series.end_plate.value > width / 2 - chord - rod + _SLACK:
        for end, gap in ((f"-{product.through}", start - near), (f"+{product.through}", far - stop)):
            if end in ways and leg - depth > gap + _SLACK:
                subject.error(f"side_braces {side}: the brace would run into the leg behind the bars of {end}")

    # Those of the sides along the tubes run from one through tube to the next. A brace between them is clear.
    if start >= -inner - _SLACK and stop <= inner + _SLACK:
        return
    if side in ways and leg > chord - rod + _SLACK:
        subject.error(f"side_braces {side}: the side has a way, and the brace would run into the legs behind its bars")
    # On the top and bottom they reach the brace only once they are past the tube it ends on.
    for face in ("+z", "-z"):
        if face in ways and leg > chord + math.sqrt(chord**2 - rod**2) + _SLACK:
            subject.error(f"side_braces {side}: the brace would run into the legs behind the bars of {face}")


def _check_plates_fit(subject: _Subject, product: Product) -> None:
    """The two plates at opposite ends of a straight, or of a way's axis, must leave room between them."""
    plate = product.series.end_plate
    if plate is None or not _is_size(plate.value):
        return
    # The strips behind corner parts run on into the product, and end on the frame tube behind the plate.
    strip = product.series.end_plate_return
    strip = strip.value if product.series.end_plate_bars == CORNERS and _usable(strip) else None
    if product.kind == "straight":
        lengths = [product.length]
        cross = product.series.cross_od or product.series.brace_od
        if strip is not None and _usable(cross) and strip > cross.value + _SLACK:
            subject.error("end_plate_return is deeper than the end frame's tube is thick")
        for name in ("end_frame_depth", "end_plate_return"):
            depth = getattr(product.series, name)
            if _usable(depth) and _usable(product.length) and 2 * (plate.value + depth.value) >= product.length.value:
                subject.error(f"end_plate and {name} together must be less than half the length")
    elif product.kind == "junction":
        size = product.size or {}
        lengths = [size.get(way[1]) for way in product.ways or () if way in _FACES]
        chord = product.series.chord_od
        if strip is not None and _usable(chord) and strip > _DEEPEST_RETURN * chord.value + _SLACK:
            subject.error("end_plate_return is more than 0.84 x chord_od: the strips behind two neighbouring faces "
                          "of a block would run through each other")
        if strip is not None and any(
                q is not None and _is_size(q.value) and q.value <= 2 * (plate.value + strip) + _SLACK
                for q in lengths):
            subject.error("end_plate and end_plate_return together must be less than half the block")
    else:
        return
    if any(q is not None and _is_size(q.value) and q.value <= 2 * plate.value for q in lengths):
        subject.error("end_plate is thicker than half the product")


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
        if not abs(sum(sides) - whole.value) <= EXTENT_TOLERANCE_MM + _SLACK:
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
        if not (quantity.basis or "").strip():
            subject.error(f"{field} is estimated and lacks basis")
        if quantity.published is not None or quantity.published_alt is not None:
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


def _records(owner: Series | Product, fact: str) -> bool:
    """Whether the series or product holds the fact."""
    if fact == "load_document":
        return owner.load_source is not None or owner.load_page is not None
    value = getattr(owner, fact)
    if fact == "size":
        return len(value or {}) == len(_AXES)
    return value not in (None, "", (), {})


def _check_listed_of_series(subject: _Subject, series: Series, products: list[Product]) -> None:
    """A series lists its own facts, and facts of its products that none of them records."""
    for name in series.not_published or ():
        if name in _SERIES_FACTS:
            _check_absent(subject, name, _records(series, name))
        elif name in _PRODUCT_FACTS:
            _check_absent(subject, name, any(_records(product, name) for product in products))
        else:
            subject.error(f"not_published names an unknown fact: {name}")


def _check_listed_of_product(subject: _Subject, product: Product) -> None:
    for name in product.not_published or ():
        if name in _PRODUCT_FACTS:
            _check_absent(subject, name, _records(product, name))
        else:
            subject.error(f"not_published names an unknown fact: {name}")


def _check_listed_as_not_recorded(subject: _Subject, product: Product) -> None:
    """A product's facts that the maker prints and the record leaves out."""
    # With the series' names, which speak for each of its products.
    unpublished = not_published_names(product)
    for name in product.not_recorded or ():
        if name not in _PRODUCT_FACTS:
            subject.error(f"not_recorded names an unknown fact: {name}")
            continue
        if _records(product, name):
            subject.error(f"{name} is recorded and also listed in not_recorded")
        if name in unpublished:
            subject.error(f"{name} is listed in both not_published and not_recorded")
    if product.not_recorded and not (product.notes or "").strip():
        subject.error("not_recorded needs notes that say what the maker prints and why it is not used")


def _check_absent(subject: _Subject, name: str, recorded: bool) -> None:
    """A fact listed in not_published must be one the record does not hold."""
    if recorded:
        subject.error(f"{name} is recorded and also listed in not_published")


def _warn_of_unrecorded(subject: _Subject, owner: Series | Product, facts: tuple[str, ...],
                        excused: set[str]) -> None:
    for fact in facts:
        if fact not in excused and not _records(owner, fact):
            subject.warning(f"{fact} is not recorded and not listed in not_published")


def _warn_of_unrecorded_series_facts(subject: _Subject, series: Series, reported: set[str]) -> None:
    excused = reported | set(series.not_published or ())
    if "load_document" not in excused and not _records(series, "load_document"):
        subject.warning("no load_document recorded and load_document is not listed in not_published")
    if series.profile == "box":
        _warn_of_unrecorded(subject, series, _BOX_SERIES_READS, excused)


def _unread(catalog: Catalog, file: str, ident: str | None) -> set[str]:
    """The fields of one series or product that the loader has reported as unreadable."""
    return {p.message.split()[0].split(".")[0] for p in catalog.problems if p.file == file and p.id == ident}


def _warn_of_unrecorded_product_facts(subject: _Subject, product: Product, reported: set[str]) -> None:
    series = product.series
    read = _BOX_PRODUCT_READS.get(product.kind, ()) if series.profile == "box" else ()
    listed = {*(series.not_published or ()), *_excused_by_product(product)}
    _warn_of_unrecorded(subject, product, (*read, "weight"), reported | listed)


def _excused_by_product(product: Product) -> tuple[str, ...]:
    """The facts that the product's own lists say it does without."""
    return (*(product.not_published or ()), *(product.not_recorded or ()))


def _check_required(subject: _Subject, product: Product) -> set[str]:
    """Report the missing facts that an explained draft does not excuse, and return their names."""
    series = product.series
    own = _excused_by_product(product)
    reported: set[str] = set()

    def require(field: str, present: object, listed: tuple[str, ...] | None, name: str | None = None) -> None:
        excused = product.status == "draft" and product.status_reason and field in (listed or ())
        if not present and not excused:
            subject.error(f"{name or field} is missing")
            reported.add(field)

    if product.kind == "straight":
        require("length", product.length, own)
    elif product.kind == "junction":
        require("ways", product.ways, own)
        for axis in _AXES:
            require("size", axis in (product.size or {}), own, f"size.{axis}")
    require("weight", product.weight, own)

    fields = ["profile", "cross_section_reference", "width", "height",
              "connection_system", "connection_system_published"]
    if series.profile == "box":
        fields += ["chord_od", "brace_od"]
    for field in fields:
        require(field, getattr(series, field), series.not_published)
    return reported
