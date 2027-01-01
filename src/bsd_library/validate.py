"""The rules every catalog entry must meet, and the check of source addresses.

The loader leaves a field as None when its type is wrong and has already said
so, so every rule here allows for None.
"""

import math
import re
import unicodedata
from bisect import bisect_left
from collections.abc import Callable, Iterator
from datetime import date
from itertools import combinations, pairwise

from bsd_library.approval import changed_message, fingerprint
from bsd_library.geometry import (CLIPPED_CORNERS, CORNERS, SIZE_TOLERANCE_M, TWO_BARS, bars_along, castor, frame_inset,
                                  panel_count, section_outside)
from bsd_library.geometry.inset import bar_hole_centre
from bsd_library.geometry.mesh import (CORNERS_OF_SECTION, bolt_places, corner_holes, corner_parts, hole_fits,
                                      hole_inside, long_edge_depth, plate_bars)
from bsd_library.geometry.junction import EXTENT_TOLERANCE_MM, brace_room, braces_meeting_strips, half_across
from bsd_library.geometry.receiver import CHORD_SIDES, INSERT_MARGIN_MM, INSERT_SETBACK_MM
from bsd_library.geometry.truss_box import CENTRED_PAIRS, CROSS_STATION_TOLERANCE_MM, strip_met
from bsd_library.load import APPROVED_FILENAME
from bsd_library.model import Catalog, Problem, Product, Quantity, Series, effective_series
from bsd_library.props import (BAY_SIZES, BLOCK_SIZES, CHAMFERED_END_SIZES, CORNER_FOOT_SIZES, CORNER_PLATE_SIZES, END_FITTING_SIZES, END_INSERT_SIZES, FORK_SIZES,
                               FORK_FRAME_SIZES, CABLE_SIZES, ROLLING_SIZES, SPIGOT_SIZES, SOCKET_SIZES, SOCKET_LAYOUT, CAPTURE_SIZES, VIDEO_SIZES, SQUARE_SIZES, FRAME_PLATE_SIZES, GUSSET_SIZES, INSERT_CAP_SIZES, INSERT_PIN_SIZES, OTHER_KIND_FIELDS,
                               PLAN_BRACE_SIZES, PLATE_EDGE_SIZES, PLATE_FITTING_SIZES, RECEIVER_PROFILES, RECEIVER_SIZES, SLOPED_FRAME_SIZES,
                               SIDE_HOLE_SIZES, STACK_SIZES, THROUGH_FOOT_SIZES, is_chamfered, not_published_names)
from bsd_library.units import resolution, to_si, weight_per_length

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
_DIAGONAL_FACES = ("all", "all-opposed", "all-rotated", "sides", "sides-and-top", "top-bottom")
_PLATE_BARS = ("all", *TWO_BARS, CORNERS, CLIPPED_CORNERS)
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
                 *_CHAMFERED_END, *BLOCK_SIZES, "end_plate_return_height", "end_frame_setback", *SLOPED_FRAME_SIZES, *END_INSERT_SIZES, *_RECEIVER, *RECEIVER_PROFILES,
                 "pin_layout", *INSERT_CAP_SIZES,
                 "bolt_centres", "bolt_centres_vertical", "bolt_centres_inner", "bolt_hole", "cross_od", "diagonal_run", "brace_inset", *BAY_SIZES, "frame_inset", "chord_pitch",
                 "diagonal_faces", "cross_tubes", "lower_tie_od", "upper_tie_od", "intermediate_post_od", "section_brace_od", "frame_post_inset", "section_brace_span",
                 "cross_wall", "centre_frame_setback", "section_brace_rise", *FRAME_PLATE_SIZES, *GUSSET_SIZES, *CABLE_SIZES, *ROLLING_SIZES, *SPIGOT_SIZES, *SOCKET_SIZES, *CAPTURE_SIZES, *VIDEO_SIZES, *SQUARE_SIZES, "frame_edge_radius",
                 *FORK_SIZES, *STACK_SIZES, *PLAN_BRACE_SIZES, "load_document")
_PRODUCT_FACTS = ("part_numbers", "finish", "length", "size", "extent", "ways", "brace_panels", "panel_nodes",
                  "top_panel_nodes", "panel_run", "opposed_panel_offset", "opposite_spans", "diagonal_spans", "top_spans",
                  "bottom_spans", "internal_frames", "castors", "castor_diameter",
                  "castor_tie_wall", "castor_stud_height", "castor_trail", "rolling_height", "frame_cutback", "second_section_brace_od", "omit_gussets", "rail_starts", "rail_counts", *SOCKET_LAYOUT, *PLATE_EDGE_SIZES,
                  *CORNER_PLATE_SIZES, "plan_spans", "side_offsets",
                  "diagonal_directions", "cross_positions", "cross_faces", "diagonal_cut", "first_diagonal", "first_top_diagonal", "frame_centres", "section_braces",
                  "first_section_brace", "section_directions", "side_braces", "end_fitting", *INSERT_CAP_SIZES, "insert_cap_layout",
                  "insert_cap_inner_diameter", "insert_cap_slot_angle", "insert_cap_bevel_angle",
                  *INSERT_PIN_SIZES, *SIDE_HOLE_SIZES, "bend_radius", "weight", "power")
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
    _check_quantity(subject, series, "end_plate_return_height", series.end_plate_return_height)
    _check_quantity(subject, series, "end_frame_setback", series.end_frame_setback)
    for name in (*CHAMFERED_END_SIZES, *BLOCK_SIZES, *SLOPED_FRAME_SIZES, *END_INSERT_SIZES, *RECEIVER_SIZES, *INSERT_CAP_SIZES,
                 *FRAME_PLATE_SIZES, *GUSSET_SIZES, *CABLE_SIZES, *ROLLING_SIZES, *SPIGOT_SIZES, *SOCKET_SIZES, *CAPTURE_SIZES, *VIDEO_SIZES, *SQUARE_SIZES, *FORK_SIZES, *STACK_SIZES, *PLAN_BRACE_SIZES):
        _check_quantity(subject, series, name, getattr(series, name))
    _check_quantity(subject, series, "bolt_centres", series.bolt_centres)
    _check_quantity(subject, series, "bolt_centres_vertical", series.bolt_centres_vertical)
    _check_quantity(subject, series, "bolt_centres_inner", series.bolt_centres_inner)
    _check_quantity(subject, series, "bolt_hole", series.bolt_hole)
    _check_quantity(subject, series, "cross_od", series.cross_od)
    _check_quantity(subject, series, "lower_tie_od", series.lower_tie_od)
    _check_quantity(subject, series, "upper_tie_od", series.upper_tie_od)
    _check_quantity(subject, series, "intermediate_post_od", series.intermediate_post_od)
    _check_quantity(subject, series, "section_brace_od", series.section_brace_od)
    _check_quantity(subject, series, "diagonal_run", series.diagonal_run)
    for name in ("brace_inset", *BAY_SIZES):
        _check_quantity(subject, series, name, getattr(series, name))
    _check_quantity(subject, series, "frame_inset", series.frame_inset)
    _check_quantity(subject, series, "frame_edge_radius", series.frame_edge_radius)
    _check_quantity(subject, series, "chord_pitch", series.chord_pitch)
    _check_quantity(subject, series, "frame_post_inset", series.frame_post_inset)
    _check_quantity(subject, series, "section_brace_span", series.section_brace_span)
    for name in ("centre_frame_setback", "cross_wall", "section_brace_rise"):
        _check_quantity(subject, series, name, getattr(series, name))
    if (series.centre_frame_setback is not None or series.section_brace_rise is not None or
            (series.cross_wall is not None and series.stack_plate is None and not series.vertical_fork_frames
             and not _paired_ties(series) and not series.independent_corner_ties
             and series.cross_tubes not in
             ("ladder", "top-ladder", "alternating", "alternating-frames", "leg-sockets", "square-sockets", "video-sockets"))):
        _check_centre_frame(subject, series)
    if any(getattr(series, name) is not None for name in GUSSET_SIZES):
        _check_gussets(subject, series)
    if any(getattr(series, name) is not None for name in FRAME_PLATE_SIZES):
        _check_frame_plates(subject, series)
    elif series.frame_edge_radius is not None:
        subject.error("frame_edge_radius needs frame plates")
    if series.frame_post_inset is not None or series.section_brace_span is not None:
        _check_frame_posts(subject, series)
    if series.cross_tubes == "rolling-frames":
        _check_rolling_sizes(subject, series)
    elif (series.vertical_fork_frames or series.alternating_forks or series.cross_tubes in ("leg-sockets", "square-sockets", "video-sockets")
          or any(getattr(series, name) is not None for name in STACK_SIZES)):
        _check_stacked_series(subject, series)
    elif series.cross_tubes == "crossed-ends" or any(getattr(series, name) is not None for name in FORK_SIZES):
        _check_fork(subject, series)
        if series.plan_brace_wall is not None:
            subject.error("plan_brace_wall needs receivers")
    elif series.plan_brace_od is not None or series.plan_brace_wall is not None:
        _check_plan_braces(subject, series)
    elif series.frame_inset is not None and series.receiver_rings is None:
        subject.error("frame_inset needs receivers")
    if series.cross_tubes not in ("square-sockets", "video-sockets") and any(
            getattr(series, name) is not None for name in CAPTURE_SIZES):
        subject.error("capture dimensions need square-sockets or video-sockets")
    if series.cross_tubes != "video-sockets" and any(getattr(series, name) is not None for name in VIDEO_SIZES):
        subject.error("gusset spans and tie_pitch need video-sockets")
    if series.cross_tubes != "square-sockets" and any(getattr(series, name) is not None for name in SQUARE_SIZES):
        subject.error("square tube and capture sizes need square-sockets")
    if series.cross_tubes == "square-sockets":
        if series.pin_layout != "horizontal":
            subject.error("square-sockets needs horizontal pins")
    elif series.cross_tubes in ("leg-sockets", "video-sockets"):
        if series.pin_layout not in ("horizontal", "vertical"):
            subject.error(f"{series.cross_tubes} needs horizontal or vertical pins")
    else:
        _check_choice(subject, "pin_layout", series.pin_layout,
                      ("top-vertical", "horizontal", "upper-diagonal", "horizontal-mixed"))
        if any(getattr(series, name) is not None for name in SOCKET_SIZES):
            subject.error("leg socket sizes need leg-sockets")
    if series.pin_layout == "horizontal-mixed" and not series.vertical_fork_frames:
        subject.error("horizontal-mixed needs paired-frames or cable-ladder or a raised-backbone")
    if (series.pin_layout is not None and series.receiver_rings is None and not series.vertical_fork_frames
            and series.cross_tubes not in ("leg-sockets", "square-sockets", "video-sockets")):
        subject.error("pin_layout needs receivers")
    if bool(series.receiver_outer_profile) != bool(series.receiver_inner_profile):
        subject.error("receiver_outer_profile and receiver_inner_profile must be given together")
    elif series.receiver_outer_profile and series.receiver_rings is None:
        subject.error("receiver profiles need receivers")
    _check_section(subject, series)
    _check_plate(subject, series)
    _check_frame_cuts(subject, series)
    if any(getattr(series, name) is not None for name in END_INSERT_SIZES):
        _check_end_insert(subject, series)
    if any(getattr(series, name) is not None for name in _RECEIVER):
        _check_receivers(subject, series)
    if series.insert_cap_offset is not None or series.insert_cap_diameter is not None:
        _check_insert_caps(subject, series)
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
    if series.chord_pitch is not None:
        if series.receiver_rings is None or series.cross_section_reference != "outside" or width.value != height.value:
            subject.error("chord_pitch needs a square outside size and receivers")
        # The published section and the measured chord spacing must each fit.
        _check_chords_fit(subject, "nominal width", width.value, chord.value)
        if not _usable(series.chord_pitch):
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


def _paired_ties(series: Series) -> bool:
    """Paired transverse tubes on sloped rectangular frames, with or without posts."""
    return (series.end_frame_wall is not None and series.end_plate_bars == "sides"
            and series.diagonal_faces == "sides" and series.cross_tubes is None)


def _check_cross(subject: _Subject, series: Series) -> None:
    """The size and arrangement of the members joining the chords, which are no thicker than the chords."""
    cross, chord = series.cross_od, series.chord_od
    for name in ("cross_od", "bay_top_od", "bay_bottom_od"):
        across = getattr(series, name)
        if _usable(across) and _usable(chord) and across.value > chord.value + _SLACK:
            subject.error(f"{name} is larger than chord_od")
    layouts = ("alternating", "alternating-frames", "paired-every-second", *CENTRED_PAIRS,
               "paired-frames", "full-frames", "raised-backbone", "cable-ladder", "rolling-frames", "leg-sockets", "square-sockets", "video-sockets")
    if series.cross_tubes == "cable-ladder":
        if series.pin_layout != "horizontal-mixed":
            subject.error("cable-ladder needs mixed vertical forks")
    if series.cross_tubes == "rolling-frames" and series.pin_layout != "horizontal":
        subject.error("rolling-frames needs horizontal pins and vertical forks")
    if series.cross_tubes != "full-frames" and any(getattr(series, name) is not None for name in SPIGOT_SIZES):
        subject.error("tongue_reach and fork_outer_radius need full-frames")
    if series.cross_tubes != "rolling-frames" and any(getattr(series, name) is not None for name in ROLLING_SIZES):
        subject.error("castor_bar_height, fork_crown_offset, far_frame_inset and lower_tie_drop need rolling-frames")
    if series.cross_tubes not in ("cable-ladder", "rolling-frames") and series.castor_bar_width is not None:
        subject.error("castor_bar_width needs cable-ladder or rolling-frames")
    if series.cross_tubes != "cable-ladder" and any(getattr(series, name) is not None for name in CABLE_SIZES
                                                   if name != "castor_bar_width"):
        subject.error("inclined support and locator sizes need cable-ladder")
    if series.cross_tubes == "raised-backbone":
        if series.pin_layout != "horizontal-mixed":
            subject.error("raised-backbone needs horizontal-mixed pins")
    elif series.backbone_rise is not None or series.backbone_inset is not None:
        subject.error("backbone_rise and backbone_inset need raised-backbone")
    if series.cross_tubes == "full-frames" and not series.vertical_fork_frames:
        subject.error('full-frames needs vertical forks with pin_layout = "horizontal"')
    if series.cross_tubes == "paired-frames" and series.stack_inset is None and not series.vertical_fork_frames:
        subject.error("paired-frames needs stack_inset or vertical forks with horizontal pins")
    if not (series.vertical_fork_frames and series.cross_tubes == "paired-frames"):
        for field in ("lower_tie_od", "upper_tie_od"):
            if (field == "upper_tie_od" and series.cross_tubes == "alternating-frames"
                    and series.end_plate_bars == "top-bottom"):
                upper = series.upper_tie_od
                if _usable(upper) and _usable(cross) and upper.value != cross.value:
                    subject.error("upper_tie_od on alternating frames must equal cross_od")
            elif getattr(series, field) is not None:
                subject.error(f"{field} needs paired-frames with horizontal pins")
    if series.intermediate_post_od is not None:
        if series.cross_tubes != "full-frames":
            subject.error("intermediate_post_od needs full-frames")
        if _usable(series.intermediate_post_od):
            diameter = series.intermediate_post_od.value
            if _usable(series.chord_od) and diameter >= series.chord_od.value:
                subject.error("intermediate_post_od must be smaller than chord_od")
            if _usable(series.cross_wall) and 2 * series.cross_wall.value >= diameter:
                subject.error("cross_wall must be less than half intermediate_post_od")
    if series.section_brace_od is not None and series.cross_tubes not in ("paired-frames", "full-frames", "rolling-frames"):
        subject.error("section_brace_od needs paired-frames, full-frames or rolling-frames")
    if (series.cross_tubes == "alternating" or _paired_ties(series)) and series.cross_wall is not None:
        if cross is None:
            subject.error("cross_wall needs cross_od on alternating tubes" if not _paired_ties(series) else
                          "cross_wall needs cross_od on paired tubes")
        elif _usable(cross) and _usable(series.cross_wall) and 2 * series.cross_wall.value >= cross.value:
            subject.error("cross_wall must be less than half of cross_od")
    _check_choice(subject, "cross_tubes", series.cross_tubes, (*layouts, "bottom", "ladder", "top-ladder", "crossed-ends"))
    rails = series.cross_tubes in ("bottom", "ladder")
    top = series.cross_tubes == "top-ladder"
    if rails or top or series.diagonal_faces == "sides-and-top":
        name = "top ladder rungs" if top else "bottom rails"
        if top and series.diagonal_faces != "all":
            subject.error('top-ladder needs diagonal_faces = "all"')
        elif not top and (not rails or series.diagonal_faces != "sides-and-top"):
            subject.error('give cross_tubes = "bottom" or "ladder" together with diagonal_faces = "sides-and-top"')
        if series.profile != "box" or series.receiver_rings is None or series.frame_inset is None:
            subject.error(f"{name} need a box with receivers and frame_inset")
        if series.cross_tubes in ("ladder", "top-ladder"):
            _check_ladder_sizes(subject, series)
        elif cross is None or (_usable(cross) and _usable(chord) and cross.value != chord.value):
            subject.error("bottom rails need cross_od equal to chord_od")
        if _usable(chord) and _usable(series.brace_od) and series.brace_od.value >= chord.value / math.sqrt(2):
            face = "lower" if top else "upper"
            subject.error(f"the {face} frame tubes need brace_od below chord_od divided by the square root of 2")
        for field in ("corner_gusset_leg", "brace_pitch"):
            if getattr(series, field) is not None:
                subject.error(f"{name} cannot be used with {field}")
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
        for name in ("diagonal_run", "cross_tubes", "receiver_rings", "brace_inset", "fork_slot", "stack_plate",
                     "backbone_od"):
            if getattr(series, name) is not None:
                subject.error(f"{name} is not used with frame_every")
    for name in ("bay_top_od", "bay_bottom_od"):
        # Only a top and a bottom without diagonals have members inside a bay.
        if getattr(series, name) is not None and series.diagonal_faces != "sides":
            subject.error(f'{name} needs diagonal_faces = "sides"')


def _check_ladder_sizes(subject: _Subject, series: Series) -> None:
    """The first and last rungs share chord saddles with the frame posts."""
    for name in ("cross_od", "cross_wall", "brace_wall"):
        if getattr(series, name) is None:
            subject.error(f"ladder rungs need {name}")
    for diameter, wall in (("cross_od", "cross_wall"), ("brace_od", "brace_wall")):
        outside, thickness = getattr(series, diameter), getattr(series, wall)
        if _usable(outside) and _usable(thickness) and 2 * thickness.value >= outside.value:
            subject.error(f"{wall} must be less than half of {diameter}")
    if all(_usable(q) for q in (series.cross_od, series.brace_od, series.chord_od)):
        # At the intersection of the two tube axes the outermost point
        # common to both cylinders must still be inside the chord.
        if math.hypot(series.cross_od.value, series.brace_od.value) >= series.chord_od.value - _SLACK:
            subject.error("cross_od and brace_od must let the ladder rungs clear the posts at the chords")


def _check_plan_braces(subject: _Subject, series: Series) -> None:
    """Separate diagonal sizes on the two horizontal faces of a receiver box."""
    if series.profile != "box" or series.receiver_rings is None or series.frame_inset is None:
        subject.error("plan_brace_od needs a box with receivers and frame_inset, or fork and tongue ends")
    if series.diagonal_faces != "all":
        subject.error('plan_brace_od with receivers needs diagonal_faces = "all"')
    for name in ("cross_tubes", "brace_pitch"):
        if getattr(series, name) is not None:
            subject.error(f"plan_brace_od cannot be used with {name}")
    plan, side, chord = series.plan_brace_od, series.brace_od, series.chord_od
    if plan is None:
        subject.error("plan_brace_wall needs plan_brace_od")
    for name, outside in (("plan_brace_wall", plan), ("brace_wall", side)):
        wall = getattr(series, name)
        if _usable(wall) and _usable(outside) and 2 * wall.value >= outside.value:
            subject.error(f"{name} must be less than half the corresponding diagonal diameter")
    if all(_usable(q) for q in (plan, side, chord)) and math.hypot(plan.value, side.value) >= chord.value - _SLACK:
        subject.error("plan_brace_od and brace_od must let perpendicular diagonals clear each other at the chords")


def _check_spigot_sizes(subject, s, radius, reach, shank, pin, spot, slot, tab, floor):
    """Round-ended tab and tangent cheek arcs. All distances are from pin or shaft axes."""
    outer, lip = s.fork_outer_radius.value, s.fork_nose_radius.value
    root, bend = s.fork_root.value, s.fork_root_radius.value
    tip, roll = s.tongue_reach.value, s.tongue_nose_radius.value
    shoulder, fillet = s.tongue_root.value, s.tongue_root_radius.value
    if s.frame_inset.value <= shank + radius:
        subject.error("frame_inset must clear the spigot shank and end post")
    if not (pin < spot < reach - lip and slot < floor and math.hypot(pin, floor) < radius):
        subject.error("fork_spotface and fork_outer_floor must clear the pin, lip and slot")
    if not (slot + lip < radius and lip < outer < radius and
            0 <= slot + lip - (radius - outer) < outer - lip):
        subject.error("fork_outer_radius must meet the inner lip tangentially")
    elif spot >= radius - slot or outer >= reach:
        subject.error("fork_spotface and fork_outer_radius must clear the tip")
    if not (pin < min(shoulder, tip - roll) and reach < tip and tab < roll < radius - tab and
            reach < shoulder + fillet < shank and tab + fillet < radius):
        subject.error("tongue_reach, shoulder and nose must fit between the bore and shank")
    if not (spot < root and bend == slot and root + bend < shank and
            abs(tip - tab - root) + tab < bend):
        subject.error("the rounded tongue tip must fit inside the semicircular fork_slot")
    # The concave shoulder cut and convex lip need clearance at every
    # section, including where their tangent is oblique to the shaft.
    if (slot + lip < tab + fillet or shoulder < reach - lip) and (
            math.hypot(max(0., reach - lip - shoulder), max(0., tab + fillet - slot - lip)) >= fillet - lip):
        subject.error("tongue_root must leave clearance around the fork lip")


def _check_stacked_series(subject: _Subject, series: Series) -> None:
    """Gusseted forks or bolted end bars, with or without stacking blocks."""
    square = series.cross_tubes == "square-sockets"
    video = series.cross_tubes == "video-sockets"
    sockets = square or video or series.cross_tubes == "leg-sockets"
    vertical = series.vertical_fork_frames
    if series.end_plate is not None and not vertical and not sockets:
        _check_bolted_feet(subject, series)
        return
    through = any(getattr(series, name) is not None for name in THROUGH_FOOT_SIZES)
    raised = series.cross_tubes == "raised-backbone"
    corner = not raised and (through or any(getattr(series, name) is not None for name in CORNER_FOOT_SIZES))
    spigot = any(getattr(series, name) is not None for name in SPIGOT_SIZES)
    omit = ("fork_fillet", "fork_inner_floor")
    if spigot:
        omit += ("gusset_plate", "gusset_setback", "gusset_width")
    cable = series.cross_tubes == "cable-ladder"
    if cable:
        omit += ("gusset_setback", "gusset_width")
    if square:
        omit += ("fork_nose_radius", "tongue_nose_radius", "gusset_setback")
    elif video:
        omit += ("gusset_setback",)
    if vertical or series.alternating_forks or sockets:
        omit += tuple(name for name in STACK_SIZES if name not in FORK_FRAME_SIZES)
    else:
        omit += ("stack_hole_shift",)
        omit += ("stack_inset", "stack_hole_pitch", "stack_bevel") if corner else CORNER_FOOT_SIZES
        if through:
            omit += ("stack_foot", "stack_lip", *(k for k in CORNER_FOOT_SIZES if k != "stack_offset"))
        else:
            omit += THROUGH_FOOT_SIZES
    if raised:
        omit = tuple(name for name in omit if name not in (
            "backbone_od", "backbone_wall", "backbone_rise", "backbone_inset"))
    else:
        omit += ("backbone_rise", "backbone_inset")
    required = (*(field for field in (*FORK_SIZES, *STACK_SIZES) if field not in omit),
                "frame_inset", "cross_od", "cross_wall", "chord_od", "brace_od", "width", "height")
    if spigot:
        required += (*SPIGOT_SIZES, "intermediate_post_od")
        if series.pin_layout != "horizontal" or series.cross_tubes != "full-frames":
            subject.error("rounded spigots need full-frames and horizontal pins")
            return
    if cable:
        required += CABLE_SIZES
    if sockets:
        required += SOCKET_SIZES
    if square:
        required += (*CAPTURE_SIZES, *SQUARE_SIZES, "chord_wall", "brace_wall")
    elif video:
        required += (*CAPTURE_SIZES, *VIDEO_SIZES)
    small_tie = "upper_tie_od" if series.upper_tie_od is not None else "lower_tie_od"
    if vertical and series.cross_tubes == "paired-frames":
        if (series.lower_tie_od is None) == (series.upper_tie_od is None):
            subject.error("vertical forks need exactly one of lower_tie_od and upper_tie_od")
            return
        required += (small_tie,)
    kind = "vertical forks" if vertical else "horizontal forks with stacking blocks"
    if sockets:
        kind = "frames with leg sockets"
    if series.alternating_forks:
        kind = "alternating ties with horizontal forks"
    for field in required:
        if getattr(series, field) is None:
            subject.error(f"{kind} need {field}")
    framed = not corner and (raised or sockets or series.cross_tubes in ("paired-frames", "full-frames", "cable-ladder"))
    if not framed and not series.alternating_forks and series.cross_tubes is not None:
        subject.error("stacking blocks cannot be used with cross_tubes")
    for field in (*omit, *PLAN_BRACE_SIZES, "end_plate", "receiver_rings", "brace_pitch",
                  "brace_inset", "diagonal_run", "chord_pitch"):
        if getattr(series, field) is not None:
            subject.error(f"{kind} cannot be used with {field}")
    if series.profile != "box" or series.diagonal_faces != "sides" or series.cross_section_reference != "outside":
        subject.error(f'{kind} need an outside box section with diagonal_faces = "sides"')
    if not all(_usable(getattr(series, name)) for name in required):
        return
    radius = series.chord_od.value / 2
    half = series.width.value / 2 - radius
    rise = series.height.value / 2 - radius
    if min(half, rise) <= radius:
        subject.error(f"{kind} need width and height greater than twice chord_od")
    if half != rise and not framed and (not corner or through):
        subject.error("stacking blocks with alternating ties need a square section")
    if series.cross_od.value != 2 * radius:
        subject.error("cross_od must equal chord_od on gusseted fork frames")
    if series.cross_wall.value >= radius:
        subject.error("cross_wall must be smaller than half cross_od")
    if series.brace_od.value >= 2 * radius * math.cos(math.pi / 64):
        subject.error("brace_od must fit on the chord flats")
    if _usable(series.brace_wall) and 2 * series.brace_wall.value >= series.brace_od.value:
        subject.error("brace_wall must be less than half brace_od")
    if _usable(series.section_brace_od):
        if series.section_brace_od.value >= 2 * radius * math.cos(math.pi / 64):
            subject.error("section_brace_od must fit on the chord flats")
        if _usable(series.brace_wall) and 2 * series.brace_wall.value >= series.section_brace_od.value:
            subject.error("brace_wall must be less than half section_brace_od")
    reach, shank = series.fork_reach.value, series.fork_shank.value
    pin, spot = series.fork_pin.value / 2, series.fork_spotface.value / 2
    slot, tab = series.fork_slot.value / 2, series.tongue_thickness.value / 2
    floor = series.fork_outer_floor.value
    stock = series.fork_od.value / 2 if square else radius
    if tab >= slot:
        subject.error("tongue_thickness must be less than fork_slot")
    if spigot:
        _check_spigot_sizes(subject, series, radius, reach, shank, pin, spot, slot, tab, floor)
        return
    if square:
        if not pin < spot < reach:
            subject.error("fork_spotface must be larger than fork_pin and fit inside fork_reach")
        if abs(series.fork_root_radius.value - slot) > _SLACK:
            subject.error("fork_root_radius must equal half fork_slot on square-sockets")
    else:
        nose = series.fork_nose_radius.value
        if not pin < spot < reach - nose or slot + 2 * nose >= radius:
            subject.error("fork_nose_radius must leave room for fork_pin, fork_spotface and fork_slot")
    if floor <= slot or math.hypot(floor, spot) >= stock:
        subject.error("fork_outer_floor must leave fork_spotface inside the chord and clear of fork_slot")
    if not square and series.fork_root_radius.value > slot:
        subject.error("fork_root_radius cannot exceed half fork_slot")
    for part in ("fork", "tongue"):
        root = getattr(series, f"{part}_root").value
        if root <= reach or root + getattr(series, f"{part}_root_radius").value >= shank:
            subject.error(f"{part}_root and {part}_root_radius must fit between fork_reach and fork_shank")
    if not square and (pin >= reach - series.tongue_nose_radius.value or tab + series.tongue_nose_radius.value >= radius):
        subject.error("tongue_nose_radius must clear fork_pin and the tongue flats")
    if tab + series.tongue_root_radius.value >= stock:
        subject.error("tongue_root_radius must leave room beside tongue_thickness")

    if video:
        _check_video_sizes(subject, series, radius, half, rise)
        return
    if square:
        _check_square_sizes(subject, series, radius, half - radius, rise - radius)
        return
    inset = series.frame_inset.value
    if vertical and series.pin_layout != "horizontal-mixed":
        if inset - radius <= shank:
            subject.error("frame_inset must clear fork_shank by more than half cross_od")
    elif inset - radius - series.gusset_plate.value <= shank:
        subject.error("gusset_plate must fit between fork_shank and the frame at frame_inset")
    if cable:
        _check_cable_sizes(subject, series, radius, half, rise)
        return
    near = series.gusset_setback.value
    if near < radius or (near + series.gusset_width.value) * math.sqrt(2) >= min(half, rise):
        subject.error("gusset_setback and gusset_width must clear the chord and neighbouring gussets")
    if sockets:
        outer = series.leg_radius.value
        hole = series.leg_hole.value
        pitch = series.leg_hole_pitch.value
        if series.leg_plate.value >= radius:
            subject.error("leg_plate must be thinner than the chord radius")
        if hole >= pitch or pitch + hole >= 2 * (rise - radius):
            subject.error("leg_hole_pitch must separate the leg_hole bores and keep them clear of the chords")
        if series.leg_inset.value - outer <= inset + radius or 2 * outer >= half - 2 * radius:
            subject.error("leg_radius and leg_inset must keep sockets clear of the frames and centre rail")
        return
    if raised:
        if series.backbone_od.value != 2 * radius or series.backbone_wall.value >= radius:
            subject.error("backbone_od must match chord_od and exceed twice backbone_wall")
        if not 2 * radius < series.backbone_rise.value < 2 * rise - 2 * radius:
            subject.error("backbone_rise must clear the upper and lower chords")
        if series.backbone_inset.value >= inset:
            subject.error("backbone_inset must leave both ends outside the inner frames")
        return
    if series.alternating_forks or (vertical and series.cross_tubes == "full-frames"):
        return
    if vertical:
        diameter = getattr(series, small_tie).value
        if 2 * series.cross_wall.value >= diameter:
            subject.error(f"cross_wall must be less than half {small_tie}")
        # The smaller saddle must end before it reaches the side web,
        # even at the shallowest part of a chord facet.
        if math.hypot(diameter, series.brace_od.value) >= 2 * radius * math.cos(math.pi / 64):
            subject.error(f"{small_tie} and brace_od must clear each other at the chord")
        return
    if through:
        _check_short_foot(subject, series, half, radius)
        return
    if corner:
        _check_corner_foot(subject, series, half, radius)
        return
    if series.stack_inset.value - series.stack_width.value / 2 <= inset + radius:
        subject.error("stack_inset and stack_width must keep the stacking block clear of the frame")
    lip, plate = series.stack_lip.value, series.stack_plate.value
    if lip >= radius or plate >= radius / 2:
        subject.error("stack_lip and stack_plate must fit under the lower chord")
    else:
        seat = math.sqrt(plate * (2 * radius - plate)) + lip / 2
        if seat >= radius or not plate * (radius - plate) / seat <= series.stack_bevel.value < half - seat:
            subject.error("stack_bevel must keep the stack_plate clear of both chords and leave a flat")
        pitch, hole = series.stack_hole_pitch.value, series.stack_hole.value
        rim = series.stack_countersink.value
        if hole >= rim:
            subject.error("stack_hole must be smaller than stack_countersink")
        if series.stack_sink_depth.value >= plate:
            subject.error("stack_sink_depth must leave a straight bore through part of stack_plate")
        if rim >= min(pitch, series.stack_width.value, 2 * (half - seat - series.stack_bevel.value) - pitch):
            subject.error("stack_hole_pitch and stack_countersink must leave two separate openings on the flat seat")
    if series.stack_depth.value <= series.stack_foot.value + radius:
        subject.error("stack_depth must allow for stack_foot and a full chord radius")


def _check_short_foot(subject: _Subject, series: Series, half: float, radius: float) -> None:
    """A plate above both tube axes and a block drilled through to the lower saddle."""
    offset, width = series.stack_offset.value, series.stack_width.value
    reach = width / math.sqrt(2)
    if 2 * offset - reach <= 2 * radius or 2 * offset + reach >= half:
        subject.error("stack_width and stack_offset must leave a flat between the tubes and separate the feet")
    drop = series.stack_saddle_drop.value
    if drop >= radius or series.stack_depth.value + drop <= radius:
        subject.error("stack_saddle_drop and stack_depth must leave both saddle arcs and a straight side")
    if series.stack_sink_depth.value >= series.stack_plate.value:
        subject.error("stack_sink_depth must leave a straight bore in stack_plate")
    hole, rim = series.stack_hole.value, series.stack_countersink.value
    block = series.stack_block_hole.value
    if hole >= min(rim, block) or max(rim, block) >= min(width, 2 * (offset - radius)):
        subject.error("stack_hole must open into stack_block_hole and stack_countersink within the flat seat")


def _check_bolted_feet(subject: _Subject, series: Series) -> None:
    foot = ("stack_width", "stack_depth", "stack_plate", "stack_lip", "stack_foot", "stack_offset",
            "stack_hole", "stack_countersink", "stack_sink_depth", "stack_counterbore", "stack_counterbore_depth")
    rail = series.backbone_od is not None
    corners = series.end_plate_bars == CLIPPED_CORNERS and (rail or series.cross_tubes == "alternating")
    if rail and (not corners or series.end_plate_return is not None):
        subject.error("a bolted centre rail needs corner plates without returns")
    # Corner plate checks cover the end tubes on alternating layouts.
    bars = () if corners else CHAMFERED_END_SIZES
    frame = ("backbone_od", "backbone_wall") if rail else SLOPED_FRAME_SIZES
    required = (*foot, *frame, *bars, "width", "height", "chord_od", "cross_od",
                "cross_wall", "brace_od", "brace_wall")
    for name in required:
        if getattr(series, name) is None:
            subject.error(f"bolted stacking feet need {name}")
    if rail:
        allowed = (*foot, *frame)
    else:
        allowed = (*foot, "stack_hole_shift") + (("cross_tubes",) if corners else ())
    for name in (*STACK_SIZES, *FORK_SIZES, *PLAN_BRACE_SIZES, "cross_tubes", "frame_inset",
                 "receiver_rings", "chord_pitch", "brace_pitch"):
        if name not in allowed and getattr(series, name) is not None:
            subject.error(f"bolted stacking feet cannot be used with {name}")
    if (series.profile != "box" or series.diagonal_faces != "sides" or
            series.cross_section_reference != "outside" or (not corners and series.end_plate_bars != "sides")):
        subject.error("bolted stacking feet need an outside box with side bars or alternating corner plates and side diagonals")
    if not all(_usable(getattr(series, name)) for name in required):
        return
    if not rail and not _usable(series.end_frame_depth):
        return
    chord = series.chord_od.value
    if (not rail and series.end_frame_depth.value != chord) or series.cross_od.value != chord:
        subject.error("end_frame_depth and cross_od must equal chord_od for bolted stacking feet")
    if series.cross_wall.value * 2 >= chord:
        subject.error("cross_wall must be less than half cross_od")
    if series.brace_od.value >= chord:
        subject.error("brace_od must be smaller than chord_od")
    if series.brace_wall.value * 2 >= series.brace_od.value:
        subject.error("brace_wall must be less than half brace_od")
    _check_corner_foot(subject, series, (series.width.value - chord) / 2, chord / 2)


def _check_corner_foot(subject: _Subject, series: Series, half: float, radius: float) -> None:
    offset = series.stack_offset.value
    reach = series.stack_width.value / math.sqrt(2)
    if series.backbone_od is None:
        if (2 * offset - reach <= 2 * radius or 2 * offset + reach - radius >= half or
                2 * reach <= radius + series.stack_lip.value):
            subject.error("stack_width and stack_offset must separate the feet and leave a flat lip")
    else:
        if series.backbone_od.value != 2 * radius:
            subject.error("backbone_od must equal cross_od")
        if series.backbone_wall.value >= radius:
            subject.error("backbone_wall must be less than half backbone_od")
        if 2 * offset - reach <= 2 * radius or 2 * offset + reach + series.stack_lip.value >= half - radius:
            subject.error("stack_width and stack_offset must leave a lower flat and clear the centre rail")
    if series.stack_lip.value >= radius or series.stack_plate.value >= radius / 2:
        subject.error("stack_lip and stack_plate must fit below the corner tubes")
    if series.stack_depth.value <= series.stack_foot.value + radius:
        subject.error("stack_depth must allow for stack_foot and a full chord radius")
    rim, bore = series.stack_countersink.value, series.stack_counterbore.value
    shift = series.stack_hole_shift
    if _usable(shift) and offset - shift.value <= radius + max(rim, bore) / 2:
        subject.error("stack_hole_shift must keep both recesses clear of the flat frame wall")
    if (series.stack_hole.value >= min(rim, bore) or
            max(rim, bore) >= min(series.stack_width.value, 2 * (offset - radius))):
        subject.error("stack_hole must fit inside stack_countersink and stack_counterbore on the foot flats")
    if series.stack_sink_depth.value >= series.stack_plate.value:
        subject.error("stack_sink_depth must be less than stack_plate")
    if series.stack_counterbore_depth.value >= series.stack_depth.value + series.stack_plate.value:
        subject.error("stack_counterbore_depth must leave material below the plate")


def _check_side_holes(subject: _Subject, product: Product) -> None:
    series = product.series
    mixed = series.pin_layout == "horizontal-mixed"
    if not mixed:
        if series.stack_offset is None or series.end_plate is not None:
            subject.error("side_hole_diameter needs a straight with corner feet or mixed vertical forks")
        if product.side_hole_bore is not None or product.side_hole_last_pitch is not None:
            subject.error("side_hole_bore and side_hole_last_pitch need mixed vertical forks")
    fields = SIDE_HOLE_SIZES if mixed else ("side_hole_diameter", "side_hole_inset", "side_hole_pitch")
    for field in fields:
        q = getattr(product, field)
        if q is None or not q.estimated:
            subject.error(f"give an estimate for {field} with the other transverse hole dimensions")
    if not all(_usable(q) for q in (product.side_hole_diameter, product.side_hole_inset, product.side_hole_pitch,
                                    series.chord_od, series.frame_inset, product.length)):
        return
    diameter = product.side_hole_diameter.value
    pitch, start = product.side_hole_pitch.value, product.side_hole_inset.value
    if diameter >= min(pitch, series.chord_od.value / 2):
        subject.error("side_hole_diameter must be smaller than side_hole_pitch and the chord radius")
    if mixed:
        if not all(_usable(q) for q in (series.fork_shank, product.side_hole_last_pitch, product.side_hole_bore)):
            return
        last = product.side_hole_last_pitch.value
        if last <= diameter or product.side_hole_bore.value >= diameter:
            subject.error("side_hole_bore must be smaller than side_hole_diameter and the latter than side_hole_last_pitch")
        # The inside of the first pin can be covered by a frame tube.
        if start <= series.fork_shank.value + diameter / 2 or 2 * (start + pitch + last) + diameter >= product.length.value:
            subject.error("side_hole_inset and pitches must keep both triples apart and clear of the shanks")
        return
    if (start <= series.frame_inset.value + (series.chord_od.value + diameter) / 2 or
            2 * (start + pitch) + diameter >= product.length.value):
        subject.error("side_hole_inset and side_hole_pitch must keep both pairs apart and beyond the frames")


def _check_alternating_feet(subject: _Subject, product: Product) -> tuple[float, float] | None:
    """A tie at each internal panel node, on the face where the side diagonals meet."""
    s = product.series
    nodes, run = product.panel_nodes, product.panel_run
    for name in ("cross_positions", "diagonal_spans", "section_braces", "plan_spans", "side_offsets",
                 "diagonal_directions", "top_panel_nodes"):
        if getattr(product, name) or (name == "cross_positions" and product.cross_positions is not None):
            subject.error(f"alternating feet cannot be used with {name}")
    if not nodes or run is None or not product.first_diagonal:
        subject.error("alternating feet need panel_nodes, panel_run and first_diagonal")
        return None
    if not _is_size(run) or not all(map(_usable, (product.length, s.end_plate, s.end_frame_depth, s.chord_od,
                                                  s.stack_offset, s.stack_width, s.stack_lip, s.height, s.brace_od))):
        return None
    radius = s.chord_od.value / 2
    start = s.end_plate.value + s.end_frame_depth.value / 2
    end = product.length.value - start
    reach = 2 * s.stack_offset.value + s.stack_width.value / math.sqrt(2) + s.stack_lip.value
    # Only bottom ties need clearance from the feet. Both faces must clear the end posts.
    if end - start <= 2 * reach:
        subject.error("opposite stacking feet must clear one another")
    for i, x in enumerate(nodes[1:-1]):
        bottom = (i % 2 == 0) == (product.first_diagonal == "down")
        if min(x - start, end - x) <= radius + (reach if bottom else radius):
            subject.error("panel_nodes must keep the ties clear of the feet and frames")
            break
    pitch = s.height.value - 2 * radius
    spans = tuple(((a + b - run) / 2, (a + b + run) / 2) for a, b in pairwise(nodes))
    previous = start + radius
    for lo, hi in _saddle_bounds(spans, pitch, s.brace_od.value / 2, 2 * radius):
        if lo <= previous or hi >= end - radius:
            subject.error("panel_run must keep the side diagonals apart and clear of the end posts")
            break
        previous = hi
    return start, end


def _check_raised_layout(subject: _Subject, product: Product) -> tuple[float, float] | None:
    """The side webs run between complete posts at every station."""
    s = product.series
    ties = product.cross_positions or ()
    if not ties or not product.diagonal_spans or not product.first_diagonal:
        subject.error("raised-backbone needs cross_positions, diagonal_spans and first_diagonal")
    for field in ("section_braces", "plan_spans", "side_offsets", "diagonal_directions"):
        if getattr(product, field):
            subject.error(f"raised-backbone cannot be used with {field}")
    if not all(_usable(q) for q in (product.length, s.frame_inset, s.chord_od, s.brace_od, s.height)):
        return None
    start = s.frame_inset.value
    end = product.length.value - start
    chord = s.chord_od.value
    stations = (start, *ties, end)
    if any(b - a <= chord for a, b in pairwise(stations)):
        subject.error("cross_positions must separate the posts and end frames")
    bounds = _saddle_bounds(product.diagonal_spans, s.height.value - chord, s.brace_od.value / 2, chord, sides=64)
    previous = start
    for low, high in bounds:
        if (low <= previous + _SLACK or low <= start + chord / 2 or high >= end - chord / 2
                or any(low - chord / 2 <= x <= high + chord / 2 for x in ties)):
            subject.error("diagonal_spans must clear the frame posts and adjacent saddles")
            break
        previous = high
    return start, end


def _check_paired_feet_layout(subject: _Subject, product: Product) -> tuple[float, float] | None:
    """Each internal station has an upper and a lower tie."""
    series = product.series
    ties, spans = product.cross_positions, product.diagonal_spans
    rectangular = series.end_plate is not None and series.backbone_od is None
    label = "the bolted frame" if rectangular else "the centre rail"
    if not spans or not product.first_diagonal:
        subject.error(f"{label} needs diagonal_spans and first_diagonal")
    if not ties:
        subject.error(f"{label} needs cross_positions for the paired ties")
    if rectangular and product.frame_cutback is None:
        subject.error(f"{label} needs frame_cutback")
    for field in ("section_braces", "plan_spans", "side_offsets", "diagonal_directions"):
        if getattr(product, field):
            subject.error(f"{label} cannot be used with {field}")
    depth = series.end_frame_depth if rectangular else series.chord_od
    inset = (series.end_plate, depth) if series.end_plate is not None else (series.frame_inset,)
    if not all(_usable(q) for q in (series.height, series.chord_od, product.length, *inset,
                                    series.stack_offset, series.stack_width, series.stack_lip, series.brace_od)):
        return None
    start = series.end_plate.value + depth.value / 2 if series.end_plate is not None else series.frame_inset.value
    end = product.length.value - start
    chord = series.chord_od.value
    reach = 2 * series.stack_offset.value + series.stack_width.value / math.sqrt(2) + series.stack_lip.value
    if (end - start <= 2 * reach or
            any(not start + reach + chord / 2 < x < end - reach - chord / 2 for x in ties or ()) or
            any(b - a <= chord for a, b in pairwise(ties or ()))):
        subject.error("cross_positions must clear the feet and other ties" if rectangular else
                      "cross_positions must leave room for the feet and the rail between each pair of ties")
    pitch = series.height.value - chord
    if rectangular:
        if pitch <= chord:
            subject.error("height must leave space for diagonal_spans between the chord tangents")
            return None
        # The horizontal end cuts are ellipses. Their outer X extremes
        # must clear the rectangular frames and the adjacent diagonals.
        previous = start + chord / 2
        for a, b in spans:
            slope = (b - a) / pitch
            trim = (chord * slope - series.brace_od.value * math.hypot(1, slope)) / 2
            if a + trim <= previous or b - trim >= end - chord / 2:
                subject.error("diagonal_spans must separate the flat ends and clear the end posts")
                break
            previous = b - trim
    else:
        for lo, hi in _saddle_bounds(spans, pitch, series.brace_od.value / 2, chord):
            if lo <= start + chord / 2 or hi >= end - chord / 2:
                subject.error("diagonal_spans must clear the end posts")
                break
    return start, end


def _check_stacked_layout(subject: _Subject, product: Product) -> tuple[float, float] | None:
    series = product.series
    vertical = series.vertical_fork_frames
    kind = "vertical forks" if vertical else "stacking blocks"
    bare = series.alternating_forks
    if bare:
        kind = "alternating ties with horizontal forks"
    ties, spans, sections = product.cross_positions, product.diagonal_spans, product.section_braces
    full = series.cross_tubes == "full-frames"
    framed = full or series.cross_tubes == "paired-frames"
    if framed and product.frame_cutback is None and series.intermediate_post_od is None:
        subject.error("frames with paired ties need frame_cutback")
    if not spans or not product.first_diagonal or len(spans) % 2:
        subject.error(f"{kind} need an even number of diagonal_spans and first_diagonal")
    if bare and sections:
        subject.error("alternating ties with horizontal forks cannot use section_braces")
    if not bare and (not full or sections) and not product.first_section_brace:
        subject.error(f"{kind} need section_braces and first_section_brace")
    for field in ("side_offsets", "plan_spans", "diagonal_directions", "section_directions"):
        if getattr(product, field):
            subject.error(f"{kind} cannot be used with {field}")
    spigot = full and series.tongue_reach is not None
    if spigot:
        if not product.omit_gussets:
            subject.error("rounded spigots require omit_gussets on the open end frames")
        if ties is None or 2 * (len(ties) + 1) != len(spans):
            subject.error("cross_positions must place a frame after every two diagonal_spans")
            return None
    elif ties is None or len(ties) != len(spans) - 1 or any(
            not left[1] < x < right[0] for x, left, right in zip(ties, spans, spans[1:])):
        subject.error("cross_positions must place a tie between every pair of diagonal_spans")
    short = series.stack_block_hole is not None
    position = series.stack_offset if short else series.stack_inset
    extra = (series.gusset_plate,) if vertical or bare else (position, series.stack_width)
    if spigot:
        extra = (series.intermediate_post_od,)
    if not all(_usable(q) for q in (product.length, series.frame_inset, series.chord_od, series.brace_od,
                                    series.width, series.height, *extra)):
        return None
    length, start = product.length.value, series.frame_inset.value
    end = length - start
    chord, brace = series.chord_od.value, series.brace_od.value
    width, rise = series.width.value - chord, series.height.value - chord
    inboard = vertical and series.pin_layout != "horizontal-mixed"
    if vertical or bare:
        edge = start + chord / 2 + (series.gusset_plate.value if inboard and not (spigot or product.omit_gussets) else 0.)
    elif short:
        edge = start + 2 * position.value + series.stack_width.value / math.sqrt(2)
    else:
        edge = position.value + series.stack_width.value / 2
    if length <= 2 * edge or any(not edge + chord / 2 < x < length - edge - chord / 2 for x in ties or ()):
        if vertical or bare:
            subject.error("cross_positions must leave room for the end frames and any inboard gusset plates")
        else:
            field = "stack_offset" if short else "stack_inset"
            subject.error(f"stack_width and {field} must leave room between the blocks for cross_positions")
    stations = (start, *(ties or ()), end)
    if any(b - a <= chord for a, b in pairwise(stations)):
        subject.error("cross_positions must leave room for the tubes and frames")
    internal = series.section_brace_od.value if _usable(series.section_brace_od) else brace
    if (any(not edge + internal / 2 < x < length - edge - internal / 2 or
            any(abs(x - tie) <= (chord + internal) / 2 for tie in ties or ()) for x in sections) or
            any(b - a <= internal for a, b in pairwise(sections))):
        obstacles = "gussets" if vertical else "blocks"
        subject.error(f"section_braces must increase and clear the ties and {obstacles}")
    bounds = _saddle_bounds(spans, rise, brace / 2, chord, sides=64 if framed or bare else CHORD_SIDES)
    if bare:
        previous = edge
        for lo, hi in bounds:
            if lo <= previous + _SLACK or hi >= end - chord / 2 - _SLACK:
                subject.error("diagonal_spans must clear the end posts and adjacent saddles")
                break
            previous = hi
    elif spigot:
        post = series.intermediate_post_od.value / 2
        previous = edge
        for i, (lo, hi) in enumerate(bounds):
            bay = i // 2
            left, right = stations[bay:bay + 2]
            low = edge if bay == 0 else left + post
            high = length - edge if bay + 2 == len(stations) else right - post
            if lo <= max(previous, low) + _SLACK or hi >= high - _SLACK:
                subject.error("diagonal_spans must clear posts and the adjacent saddle in each two-panel bay")
                break
            previous = hi
    elif full:
        # The inboard strips add thickness only at the two end frames.
        for i, ((lo, hi), (left, right)) in enumerate(zip(bounds, pairwise(stations))):
            low = edge if i == 0 else left + chord / 2
            high = length - edge if i == len(spans) - 1 else right - chord / 2
            if lo <= low + _SLACK or hi >= high - _SLACK:
                subject.error("diagonal_spans must clear both frame posts and any inboard gussets in each bay")
                break
    elif framed:
        # Only even stations have posts in the paired layout. Narrow
        # ties leave adjacent side saddles untrimmed.
        previous = None
        for i, ((lo, hi), (left, right)) in enumerate(zip(bounds, pairwise(stations))):
            gap = lo - left if i % 2 == 0 else right - hi
            if inboard and i in (0, len(spans) - 1):
                gap -= series.gusset_plate.value
            if gap <= chord / 2 + _SLACK:
                subject.error("diagonal_spans must leave the saddles clear of the frame posts")
                break
            if vertical and previous is not None and lo <= previous + _SLACK:
                subject.error("diagonal_spans must keep adjacent saddles apart at the ties")
                break
            previous = hi
    elif any(lo <= start + chord / 2 or hi >= end - chord / 2 for lo, hi in bounds):
        subject.error("diagonal_spans must clear the end posts")
    _check_section_clearance(subject, product, width, rise, brace / 2, internal / 2)
    return start, end


def _check_fork(subject: _Subject, series: Series) -> None:
    """The pin, root, slot and two different spotfaces all fit the round stock."""
    crossed = series.cross_tubes == "crossed-ends"
    faces = "all" if crossed else "sides"
    if series.profile != "box" or series.diagonal_faces != faces:
        subject.error(f'fork_slot needs a box with diagonal_faces = "{faces}"')
    if crossed and series.plan_brace_od is not None:
        subject.error("crossed-ends uses brace_od on all four faces, omit plan_brace_od")
    if not crossed and series.cross_tubes is not None:
        subject.error("fork_slot cannot be used with cross_tubes")
    for field in ("end_plate", "receiver_rings", "brace_pitch", "brace_inset", "diagonal_run"):
        if getattr(series, field) is not None:
            subject.error(f"fork_slot cannot be used with {field}")
    diameters = ("brace_od", "cross_od") if crossed else ("brace_od", "plan_brace_od", "cross_od")
    names = (*FORK_SIZES, "chord_od", *diameters, "frame_inset", "width", "height")
    for field in names:
        if getattr(series, field) is None:
            subject.error(f"fork and tongue ends need {field}")
    if not all(_usable(getattr(series, field)) for field in names):
        return
    radius = series.chord_od.value / 2
    pin = series.fork_pin.value / 2
    slot = series.fork_slot.value / 2
    tongue = series.tongue_thickness.value / 2
    root = series.fork_root.value
    blend = series.fork_root_radius.value
    reach = series.fork_reach.value
    spot = series.fork_spotface.value / 2
    fillet = series.fork_fillet.value
    if tongue >= slot:
        subject.error("tongue_thickness must be less than fork_slot")
    nose = series.fork_nose_radius.value
    if pin >= reach - nose or slot >= radius - nose:
        subject.error("fork_nose_radius must leave room for fork_pin and fork_slot within fork_reach")
    if reach >= root or root + blend >= series.fork_shank.value:
        subject.error("fork_root must clear fork_reach and fit with fork_root_radius inside fork_shank")
    if blend >= slot or tongue + blend >= radius:
        subject.error("fork_root_radius must fit the half fork_slot and the shoulder beside tongue_thickness")
    if pin >= spot - fillet or spot >= reach or math.hypot(spot, slot) >= radius:
        subject.error("fork_spotface and fork_fillet must clear fork_pin, fork_reach and fork_slot")
    over = max(0, spot - (reach - nose))
    skin = radius - nose + math.sqrt(max(0, nose**2 - over**2))
    for field in ("fork_outer_floor", "fork_inner_floor"):
        floor = getattr(series, field).value
        if floor <= slot or floor + fillet >= skin or math.hypot(pin, floor) >= radius:
            subject.error(f"{field} must leave material between fork_slot, fork_fillet and fork_pin")
    if series.frame_inset.value - series.cross_od.value / 2 <= series.fork_shank.value:
        subject.error("frame_inset must clear fork_shank by more than half cross_od")
    if series.width.value != series.height.value:
        subject.error("crossed fork frames need a square section")
    if crossed and math.sqrt(2) * series.brace_od.value >= series.chord_od.value - _SLACK:
        subject.error("brace_od must let perpendicular diagonals clear each other at the chords")
    for field in diameters:
        if getattr(series, field).value >= 2 * radius:
            subject.error(f"{field} must be smaller than chord_od on a fork frame")


def _check_fork_layout(subject: _Subject, product: Product) -> tuple[float, float] | None:
    """A fork straight uses matching zigzags or a separate plan with paired ties."""
    if not product.diagonal_spans or not product.first_diagonal:
        subject.error("a fork straight needs diagonal_spans and first_diagonal")
    if product.section_braces or product.diagonal_directions:
        subject.error("a fork straight cannot have section_braces or diagonal_directions")
    series = product.series
    if not all(_usable(q) for q in (product.length, series.frame_inset, series.cross_od)):
        return None
    start = series.frame_inset.value
    end = product.length.value - start
    if end - start <= series.cross_od.value:
        subject.error("frame_inset and cross_od leave no space between fork frames")
    if series.cross_tubes == "crossed-ends":
        for field in ("plan_spans", "side_offsets"):
            if getattr(product, field):
                subject.error(f"crossed-ends cannot be used with {field}")
        if product.internal_frames:
            stations = (start, *product.internal_frames, end)
            if any(not b - a > series.cross_od.value for a, b in pairwise(stations)):
                subject.error("internal_frames must increase and clear each X between the ends")
            nodes = {b for (_, b), (c, _) in pairwise(product.diagonal_spans) if b == c}
            if any(x not in nodes for x in product.internal_frames):
                subject.error("internal_frames must sit at shared diagonal_spans endpoints")
        # With no perimeter rails, the web axes can pass the end X.
        # The saddles are cut at the chords between the two shank seams.
        if product.diagonal_spans and _usable(series.fork_shank):
            spans = product.diagonal_spans
            if min(spans[0][0], product.length.value - spans[-1][1]) < series.fork_shank.value - _SLACK:
                subject.error("diagonal_spans must stay between the two fork_shank seams")
        return None
    if product.side_offsets:
        if len(product.side_offsets) != len(product.diagonal_spans):
            subject.error("side_offsets needs one pair per entry in diagonal_spans")
        if _usable(series.chord_od) and _usable(series.brace_od):
            clearance = (series.chord_od.value * math.cos(math.pi / 64) - series.brace_od.value) / 2
            if any(not abs(d) < clearance for pair in product.side_offsets for d in pair):
                subject.error("side_offsets must leave the full width of each brace on its chord")
    ties = product.cross_positions
    if ties is None or not product.plan_spans or len(product.plan_spans) != len(ties) + 1:
        subject.error("plan_spans needs one span per bay separated by cross_positions")
    if len(product.diagonal_spans) != 2 * len(product.plan_spans):
        subject.error("fork straights need two diagonal_spans per entry in plan_spans")
    if product.plan_spans:
        _check_span_positions(subject, "plan_spans", product.plan_spans, (start, end), product.length)
    for x, left, right in zip(ties or (), product.plan_spans, product.plan_spans[1:]):
        if not left[1] < x < right[0]:
            subject.error("cross_positions must separate successive plan_spans")
    return start, end


def _check_gussets(subject: _Subject, series: Series) -> None:
    """Fit a right triangle between each pair of perpendicular frame tubes."""
    if series.corner_gusset_leg is None or series.corner_gusset_thickness is None:
        subject.error("corner_gusset_leg and corner_gusset_thickness must be given together")
    if series.profile != "box" or series.receiver_rings is None or series.frame_inset is None or series.cross_od is None:
        subject.error("corner gussets need a box with receivers, frame_inset and cross_od")
    for name in ("frame_plate_thickness", "frame_post_inset", "centre_frame_setback"):
        if getattr(series, name) is not None:
            subject.error(f"corner gussets cannot be used with {name}")
    required = (*GUSSET_SIZES, "cross_od", "chord_od", "width", "height")
    if not all(_usable(getattr(series, name)) for name in required):
        return
    tube, chord = series.cross_od.value, series.chord_od.value
    # The two rails meet at 45 degrees. Their inside seam must clear
    # the chord and leave a flat seat for the corner of the gusset.
    if chord >= math.sqrt(2) * tube - _SLACK:
        subject.error("corner gussets need chord_od below sqrt(2) times cross_od")
    if series.corner_gusset_thickness.value >= tube - _SLACK:
        subject.error("corner_gusset_thickness must be less than cross_od")
    pitch = min(section_outside(series)) * 1000 - chord
    if 2 * series.corner_gusset_leg.value + tube >= pitch - _SLACK:
        subject.error("corner_gusset_leg must leave a gap between adjacent gussets")


def _check_frame_plates(subject: _Subject, series: Series) -> None:
    """A plate around the four chords replaces the four tubes of each end frame."""
    for name in FRAME_PLATE_SIZES:
        if getattr(series, name) is None:
            subject.error(f"frame plates need {name}")
    if series.receiver_rings is None or series.frame_inset is None:
        subject.error("frame plates need receivers and frame_inset")
    if series.diagonal_faces != "all-rotated":
        subject.error('frame plates need diagonal_faces = "all-rotated"')
    for name in ("frame_post_inset", "section_brace_span", "centre_frame_setback", "cross_tubes",
                 "cross_od", "diagonal_run", "brace_inset", "brace_pitch"):
        if getattr(series, name) is not None:
            subject.error(f"frame plates cannot be used with {name}")
    if series.brace_verticals:
        subject.error("frame plates cannot be used with brace_verticals")
    required = (*FRAME_PLATE_SIZES, "width", "height", "chord_od")
    if not all(_usable(getattr(series, name)) for name in required):
        return
    chord = series.chord_od.value
    pitch = section_outside(series)[0] * 1000 - chord
    if series.profile != "box" or series.width.value != series.height.value or pitch <= chord + _SLACK:
        subject.error("frame plates need a square box with space between the chords")
        return
    # The chords cut through the corners. Beyond this diagonal limit a
    # tip of the square would stand outside the corresponding notch.
    if not pitch - _SLACK <= series.frame_plate_size.value < pitch + chord / math.sqrt(2) - _SLACK:
        subject.error("frame_plate_size must reach the chord centres and keep the corners inside the chords")
    width, height = series.frame_opening_width.value, series.frame_opening_height.value
    corner = series.frame_corner_radius.value
    if _usable(series.frame_edge_radius):
        radius = series.frame_edge_radius.value
        if abs(2 * radius - series.frame_plate_thickness.value) > _SLACK:
            subject.error("frame_edge_radius must be half the plate thickness")
        if series.frame_plate_size.value - 2 * radius < pitch - _SLACK:
            subject.error("frame_plate_size must leave the flat faces reaching the chord centres")
        # The opening can extend past the inside tangents if its bounding
        # square clears all four chords and the straight runs end in the gap.
        if max(width, height) >= pitch - chord / math.sqrt(2) - _SLACK:
            subject.error("frame_opening_width and frame_opening_height must keep the opening clear of the chords")
        if max(width, height) - 2 * corner >= pitch - chord - _SLACK:
            subject.error("frame_corner_radius must keep the straight runs between the chords")
    elif max(width, height) >= pitch - chord - _SLACK:
        subject.error("frame_opening_width and frame_opening_height must fit inside the clear gap between chords")
    if corner * 2 >= min(width, height) - _SLACK:
        subject.error("frame_corner_radius must be less than half of each opening dimension")


def _check_frame_posts(subject: _Subject, series: Series) -> None:
    """Check the independent frame posts and diagonals landing on horizontal cross tubes."""
    post, span = series.frame_post_inset, series.section_brace_span
    if post is None or span is None:
        subject.error("frame_post_inset and section_brace_span must be given together")
    if series.receiver_rings is None or series.frame_inset is not None:
        subject.error("frame_post_inset needs receivers without frame_inset")
    if series.cross_tubes != "alternating" or series.cross_od is None:
        subject.error('section_brace_span needs cross_tubes = "alternating" and cross_od')
    if not all(_usable(q) for q in (post, span, series.chord_od, series.brace_od, series.cross_od,
                                     series.receiver_length, series.width, series.height)):
        return
    chord, brace, cross = series.chord_od.value, series.brace_od.value, series.cross_od.value
    if cross <= brace:
        subject.error("section_brace_span needs cross_od greater than brace_od")
    if post.value < series.receiver_length.value + brace / 2 - _SLACK:
        subject.error("frame_post_inset must clear the receiver by at least half the post diameter")
    width, height = (distance * 1000 - chord for distance in section_outside(series))
    if height <= cross:
        subject.error("section_brace_span needs a gap between the cross tubes")
    # At a cross tube the section brace must land inboard of the vertical posts.
    if span.value + 2 * brace > width + _SLACK:
        subject.error("section_brace_span must leave a brace diameter at each side of the chord grid")


def _check_centre_frame(subject: _Subject, series: Series) -> None:
    """The four members meet on equal mitres, with one diagonal between the posts."""
    if series.receiver_rings is None:
        subject.error("centre_frame_setback needs receivers")
    for field in ("frame_inset", "frame_post_inset", "brace_inset", "cross_tubes", "chord_pitch"):
        if getattr(series, field) is not None:
            subject.error(f"a single centre frame cannot use {field}")
    names = ("cross_od", "cross_wall", "brace_od", "brace_wall", "centre_frame_setback", "section_brace_rise")
    for name in names:
        if getattr(series, name) is None:
            subject.error(f"a single centre frame needs {name}")
    if not all(_usable(getattr(series, k)) for k in (*names, "width", "height", "chord_od")):
        return
    cross, wall, brace, thickness, flat, rise = (getattr(series, name).value for name in names)
    if cross != series.chord_od.value or series.width.value != series.height.value:
        subject.error("a single centre frame needs a square grid and cross_od equal to chord_od")
    if 2 * wall >= cross or 2 * thickness >= brace:
        subject.error("cross_wall and brace_wall must each be less than the corresponding radius")
    if brace >= cross or 2 * flat >= cross:
        subject.error("brace_od and twice centre_frame_setback must be less than cross_od")
    pitch = section_outside(series)[0] * 1000 - cross
    if pitch <= 2 * cross or not pitch - cross < rise <= pitch:
        subject.error("section_brace_rise must reach the posts within one tube radius of each corner")


def _check_insert_caps(subject: _Subject, series: Series) -> None:
    """The circular caps sit on the chord behind the welded receiver."""
    offset, diameter = series.insert_cap_offset, series.insert_cap_diameter
    if series.profile != "box" or series.receiver_rings is None:
        subject.error("insert caps need a box with receivers")
    if offset is None or diameter is None:
        subject.error("insert_cap_offset and insert_cap_diameter must be given together")
    if _usable(diameter) and _usable(series.chord_od) and diameter.value >= series.chord_od.value / math.sqrt(2) - _SLACK:
        subject.error("insert_cap_diameter must be less than chord_od divided by the square root of 2")
    if all(_usable(q) for q in (offset, diameter, series.receiver_length)):
        if offset.value - diameter.value / 2 <= series.receiver_length.value + _SLACK:
            subject.error("insert_cap_offset must keep the whole cap beyond receiver_length")


def _check_receivers(subject: _Subject, series: Series) -> None:
    """A receiver fits the chord and leaves room for a pin between the rings and the rear bevel."""
    if series.end_plate is not None:
        subject.error("receivers cannot be used with end_plate")
    measured = bool(series.receiver_outer_profile and series.receiver_inner_profile)
    counts = (0, 1, 2) if measured else (1, 2)
    if series.receiver_rings is not None and series.receiver_rings not in counts:
        subject.error("receiver_rings must be 0, 1 or 2" if measured else "receiver_rings must be 1 or 2")
    sizes = (*RECEIVER_SIZES, "chord_od", "chord_wall", "brace_od")
    for name in (*sizes, "receiver_rings"):
        if getattr(series, name) is None:
            subject.error(f"receivers need {name}")
    if not all(_usable(getattr(series, name)) for name in sizes):
        return

    chord, wall = series.chord_od.value, series.chord_wall.value
    bore, outer = series.receiver_bore.value, series.receiver_od.value
    collar = outer > chord + _SLACK and series.cross_section_reference == "centres"
    if 2 * wall >= chord:
        subject.error("chord_wall must be less than half of chord_od")
    elif bore > chord - 2 * wall + _SLACK and not (measured and collar):
        subject.error("receiver_bore exceeds the inside diameter of the chord")
    if outer <= bore:
        subject.error("receiver_od must exceed receiver_bore")
    if collar:
        for name in ("width", "height"):
            span = getattr(series, name)
            if _usable(span) and outer > span.value + _SLACK:
                subject.error(f"receiver_od exceeds the {name} between chord centres")
    elif outer > chord + _SLACK:
        subject.error('receiver_od above chord_od needs cross_section_reference = "centres"')
    if series.brace_od.value > chord + _SLACK:
        subject.error("brace_od is larger than chord_od")

    length, offset, hole = series.receiver_length.value, series.pin_offset.value, series.pin_hole.value
    if hole > bore / 2 + _SLACK:
        subject.error("pin_hole exceeds half of receiver_bore")
    if series.pin_exit.value > hole + _SLACK:
        subject.error("pin_exit exceeds pin_hole")
    if measured:
        _check_receiver_profiles(subject, series, collar)
    elif offset - hole / 2 <= 0.35 * length + _SLACK or offset + hole / 2 >= 0.9 * length - _SLACK:
        subject.error("pin_offset must keep the entire pin hole between 35% and 90% of receiver_length")


def _check_receiver_profiles(subject: _Subject, series: Series, collar: bool) -> None:
    """The two paths start at the joint face and have flat bands around both pin openings."""
    length, offset, hole = series.receiver_length.value, series.pin_offset.value, series.pin_hole.value
    chord, outer, bore = series.chord_od.value / 2, series.receiver_od.value / 2, series.receiver_bore.value / 2
    clearance = hole / 2 + 0.01 * length
    ordered = True
    for name in RECEIVER_PROFILES:
        profile = getattr(series, name)
        # A square internal shoulder has two radii at one distance. The
        # smaller bore then continues unchanged to the back of the insert.
        step = (name == "receiver_inner_profile" and len(profile) >= 4
                and profile[-3][0] == profile[-2][0] >= offset + clearance - _SLACK
                and profile[-3][1] > profile[-2][1] == profile[-1][1])
        samples = profile[:-2] + profile[-1:] if step else profile
        if len(profile) < 2 or profile[0][0] != 0 or not all(
                a < b and math.isfinite(b) for (a, _), (b, _) in pairwise(samples)):
            subject.error(f"{name} needs at least two strictly increasing finite distances starting at zero")
            ordered = False
            continue
        end, radius = profile[-1]
        if name == "receiver_outer_profile":
            if end != length or radius >= chord:
                subject.error("receiver_outer_profile must end at receiver_length below the chord radius")
            if collar:
                if not all(0 < r <= outer and (x > offset or r > bore) for x, r in profile):
                    subject.error("receiver_outer_profile must fit within receiver_od and clear the mouth up to the pin")
            elif not all(bore < r <= outer for _, r in profile):
                subject.error("receiver_outer_profile radii must exceed half receiver_bore and fit within receiver_od")
            band = outer
        else:
            if end <= length or radius >= chord - series.chord_wall.value:
                subject.error("receiver_inner_profile must extend into the hollow chord and leave a shoulder")
            # A square step behind the pin can lead into a narrower passage.
            # The pin intersects only the wider part of the bore.
            entry = profile[:-2] if step else profile
            if radius <= 0 or profile[0][1] != bore or not all(hole / math.sqrt(2) < r <= bore for _, r in entry):
                subject.error("receiver_inner_profile radii must start at half receiver_bore and clear the pin")
            if collar and any(x > length and r >= chord for x, r in profile):
                subject.error("receiver_inner_profile must stay inside the chord behind the collar")
            band = profile[-3][1] if step else radius
        if not any(a <= offset - clearance + _SLACK and b >= offset + clearance - _SLACK and r == s == band
                   for (a, r), (b, s) in pairwise(profile)):
            subject.error(f"{name} needs a flat band covering the pin hole and 1% of receiver_length on each side")

    if collar and ordered:
        # The wall is linear between consecutive samples of either profile.
        # Check every corner, including those on only one of the two paths.
        outside, inside = series.receiver_outer_profile, series.receiver_inner_profile
        end = min(outside[-1][0], inside[-1][0])
        if any(_radius_at(outside, x) <= _radius_at(inside, x) + _SLACK
               for x, _ in (*outside, *inside) if x <= end):
            subject.error("receiver_outer_profile must stay outside receiver_inner_profile")


def _radius_at(profile: tuple[tuple[float, float], ...], x: float) -> float:
    """Radius at a distance within a measured profile, interpolated between its samples."""
    i = bisect_left(profile, x, lo=1, key=lambda point: point[0])
    a, r = profile[i - 1]
    b, s = profile[i]
    return r + (s - r) * ((x - a) / (b - a))


def _check_plate(subject: _Subject, series: Series) -> None:
    """The bars of a connection plate and its bolt holes."""
    _check_choice(subject, "end_plate_bars", series.end_plate_bars, _PLATE_BARS)
    bars, inner, centres = series.end_plate_bars, series.bolt_centres_inner, series.bolt_centres
    corner_frames = bars == CLIPPED_CORNERS and (
        series.cross_tubes == "alternating-frames" or series.backbone_od is not None)
    if series.bolt_centres_vertical is not None and not corner_frames and (
            series.end_plate_bars not in TWO_BARS or series.end_plate_chamfer is None):
        subject.error("bolt_centres_vertical needs chamfered bars or corner plates on alternating frames")
    if inner is not None and bars != CORNERS and (
            bars != "top-bottom" or series.end_plate_chamfer is None
            or (series.end_plate_return is not None and series.cross_tubes != "alternating-frames")
            or series.end_frame_wall is not None):
        subject.error('bolt_centres_inner needs end_plate_bars = "corners", or chamfered top and bottom bars '
                      "with returns only on round frames")
    if series.end_plate_return_height is not None and (
            series.end_plate_bars != "sides" or series.end_plate_return is None or not is_chamfered(series)):
        subject.error('end_plate_return_height needs end_plate_return and chamfered end_plate_bars = "sides"')
    if series.end_frame_setback is not None:
        if not series.end_frame_setback.estimated:
            subject.error("end_frame_setback must be estimated")
        if (series.end_frame_alignment != "outside" or series.end_plate_bars not in TWO_BARS
                or series.end_plate_chamfer is None or series.end_plate_return is not None
                or any(getattr(series, name) is not None for name in SLOPED_FRAME_SIZES)):
            subject.error("end_frame_setback needs outside alignment and two chamfered bars "
                          "without returns or sloped frame members")
    for name in BLOCK_SIZES:
        if getattr(series, name) is not None and (bars == CLIPPED_CORNERS or not is_chamfered(series)):
            subject.error(f"{name} needs chamfered end plates")
    if series.cross_tubes == "alternating-frames" and bars != CLIPPED_CORNERS:
        if bars != "top-bottom":
            subject.error('alternating-frames needs end_plate_bars = "clipped-corners" or "top-bottom"')
        else:
            _check_chamfered_end(subject, series)
            return
    if bars == CLIPPED_CORNERS:
        _check_corner_plates(subject, series)
        return
    if is_chamfered(series):
        _check_chamfered_end(subject, series)
        return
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


def _check_corner_plates(subject: _Subject, series: Series) -> None:
    """Four diagonal plates on round frames or sloped rectangular end tubes."""
    rectangular = series.cross_tubes == "alternating"
    if rectangular:
        if series.end_frame_alignment != "outside":
            subject.error('corner plates without alternating-frames need end_frame_alignment = "outside"')
        for name in ("end_plate_inset", "end_frame_width", "end_frame_depth", *SLOPED_FRAME_SIZES):
            if getattr(series, name) is None:
                subject.error(f"corner plates on rectangular frames need {name}")
        if (_usable(series.end_plate_inset) and _usable(series.end_frame_width) and
                series.end_plate_inset.value >= series.end_frame_width.value - _SLACK):
            subject.error("end_plate_inset must leave the plate resting on both frame tubes")
        if (_usable(series.end_plate_return) and _usable(series.end_frame_depth) and
                series.end_plate_return.value > series.end_frame_depth.value + _SLACK):
            subject.error("end_plate_return must stay within end_frame_depth")
    elif series.independent_corner_ties:
        if series.diagonal_faces != "sides":
            subject.error('independent ties on corner plates need diagonal_faces = "sides"')
        if series.profile != "box":
            subject.error("independent ties on corner plates need a box")
    elif series.cross_tubes != "alternating-frames" and series.backbone_od is None:
        subject.error("corner plates need alternating or alternating-frames cross tubes, paired ties or a centre rail")
    if not series.independent_corner_ties and (series.profile != "box" or series.cross_section_reference != "outside"):
        subject.error("corner plates need a box with outside dimensions")
    if _usable(series.width) and _usable(series.height):
        width, height = series.width.value, series.height.value
        vertical = series.bolt_centres_vertical
        if width != height and series.independent_corner_ties:
            subject.error("independent ties on corner plates need a square box")
        elif width != height and rectangular:
            subject.error("corner plates on rectangular tubes need a square box")
        elif width != height and vertical is None:
            subject.error("non-square alternating frames need bolt_centres_vertical")
        elif _usable(vertical) and _usable(series.bolt_centres):
            # Equal chord diameters cancel when comparing the two insets.
            if abs((width - series.bolt_centres.value) - (height - vertical.value)) > _SLACK:
                subject.error("bolt_centres and bolt_centres_vertical must leave equal insets from the chord axes")
    if rectangular and series.end_plate_return is None:
        subject.error("corner plates on rectangular tubes need end_plate_return")
    for name in ("end_plate", "end_plate_bar", "bolt_centres", "bolt_hole",
                 "chord_od", "chord_wall", "cross_od", "cross_wall", "brace_od", "brace_wall"):
        if getattr(series, name) is None:
            subject.error(f"corner plates need {name}")
    excluded = ("end_plate_chamfer", "end_plate_height") if rectangular else _CHAMFERED_END
    for name in (*excluded, "end_plate_recess", "brace_pitch", "receiver_rings"):
        if name != "end_plate_return" and getattr(series, name) is not None:
            subject.error(f"corner plates cannot be used with {name}")
    for tube in ("chord", "brace", "cross"):
        od, wall = getattr(series, tube + "_od"), getattr(series, tube + "_wall")
        if _usable(od) and _usable(wall) and 2 * wall.value >= od.value:
            subject.error(f"{tube}_wall must be less than half of {tube}_od")
    if not _usable(series.chord_od):
        return
    chord = series.chord_od.value
    if _usable(series.cross_od) and series.cross_od.value != chord:
        subject.error("corner plates need cross_od equal to chord_od")
    if _usable(series.brace_od) and series.brace_od.value > chord / 2 + _SLACK:
        subject.error("alternating frames need brace_od at most half of chord_od")
    if not rectangular and _usable(series.end_plate_return) and abs(2 * series.end_plate_return.value - chord) > _SLACK:
        subject.error("end_plate_return must reach the frame axis at half of chord_od")


def _check_corner_fit(subject: _Subject, product: Product, series: Series) -> None:
    """Measure normal to the 45 degree edges, from the chord towards the centre."""
    for name in CORNER_PLATE_SIZES:
        value = getattr(product, name)
        if value is not None:
            if series.end_plate_bars != CLIPPED_CORNERS:
                subject.error(f'{name} needs end_plate_bars = "clipped-corners"')
            if not value.estimated:
                subject.error(f"{name} must be estimated")
    if series.end_plate_bars != CLIPPED_CORNERS:
        return
    offset, edge = product.corner_plate_offset, product.corner_plate_radius
    if offset is None:
        subject.error("corner plates need corner_plate_offset")
    if not all(map(_usable, (offset, series.chord_od, series.width, series.height, series.end_plate, series.end_plate_bar,
                              series.bolt_centres, series.bolt_hole))):
        return
    chord = series.chord_od.value
    allowance = 0 if series.cross_section_reference == "centres" else chord
    half = (series.width.value - allowance) / 2
    rise = (series.height.value - allowance) / 2
    near = offset.value
    far = near + series.end_plate_bar.value
    thickness = series.end_plate.value
    radius = edge.value if _usable(edge) else 0.
    if near <= chord / 2 + _SLACK:
        subject.error("corner_plate_offset must clear the chord radius")
    # With rectangular frames each plate extends past the chord axes on both sides.
    extra = chord / 2 - series.end_plate_inset.value if _usable(series.end_plate_inset) else 0.
    gap = product.corner_plate_gap
    if gap is not None:
        if series.cross_tubes != "alternating" or extra <= _SLACK:
            subject.error("corner_plate_gap needs overlapping rectangular frame tubes")
        if edge is not None:
            subject.error("corner_plate_gap cannot be used with corner_plate_radius")
        # The short flats cover the rail overhang only. The long diagonal
        # meets each flat at the chord axis, where the return starts.
        if _usable(gap) and not math.isclose(far * math.sqrt(2), half - gap.value / 2, abs_tol=1e-5):
            subject.error("corner_plate_gap must put the end of the diagonal on the frame axis")
        if series.end_plate_bar.value * math.sqrt(2) <= extra + _SLACK:
            subject.error("corner_plate_gap must leave a straight edge along the frame")
    elif far * math.sqrt(2) + extra >= min(half, rise) - _SLACK:
        subject.error("corner_plate_offset and end_plate_bar must leave a gap at the midline")
    if radius >= thickness - _SLACK:
        subject.error("corner_plate_radius must be less than end_plate")
    # If fitted, the return occupies one plate thickness at the far edge.
    lip = thickness if series.end_plate_return is not None else 0.
    inset = half - series.bolt_centres.value / 2
    normal = math.sqrt(2) * inset
    hole = series.bolt_hole.value / 2
    if (inset <= chord / 2 + hole + _SLACK or normal - hole <= near + radius + _SLACK or
            normal + hole >= far - lip - _SLACK):
        subject.error("the bolt holes must clear the frames, diagonal edges and plate returns")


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


def _check_end_insert(subject: _Subject, series: Series) -> None:
    """A hollow insert leaves a radial gap inside the open chord and a lip at the end."""
    if series.end_plate_chamfer is None:
        subject.error("end inserts need chamfered end plates")
    for name in END_INSERT_SIZES:
        if getattr(series, name) is None:
            subject.error(f"end inserts need {name}")
    if not all(_usable(getattr(series, name)) for name in (*END_INSERT_SIZES, "chord_od", "chord_wall")):
        return
    inside = series.chord_od.value - 2 * series.chord_wall.value
    bore = series.end_insert_bore.value
    if bore >= inside - _SLACK:
        subject.error("end_insert_bore must be smaller than the inside diameter of the chord")
    elif 2 * series.end_insert_clearance.value >= inside - bore - _SLACK:
        subject.error("end_insert_clearance must leave a wall around the insert bore")
    if series.end_insert_lip.value >= series.end_insert_depth.value:
        subject.error("end_insert_lip must be less than end_insert_depth")


def _check_frame_cuts(subject: _Subject, series: Series) -> None:
    wall, cut = series.end_frame_wall, series.end_frame_cut
    if wall is None and cut is None:
        return
    if wall is None or cut is None:
        subject.error("end_frame_wall and end_frame_cut must be given together")
        return
    if not cut.estimated:
        subject.error("end_frame_cut must be estimated")
    corners = series.end_plate_bars == CLIPPED_CORNERS and series.cross_tubes == "alternating"
    if (not corners and series.end_plate_chamfer is None) or series.end_frame_alignment != "outside":
        subject.error('sloped end frame cuts need chamfered end plates or corner plates and end_frame_alignment = "outside"')
    if not all(map(_usable, (wall, cut, series.end_frame_depth, series.end_frame_width, series.chord_od))):
        return
    width = series.end_frame_width.value
    if abs(width - series.chord_od.value / 2) > _SLACK:
        subject.error("sloped end frame cuts need end_frame_width equal to half of chord_od")
    if 2 * wall.value >= min(width, series.end_frame_depth.value):
        subject.error("end_frame_wall must be less than half of both end_frame_width and end_frame_depth")
    if cut.value >= width:
        subject.error("end_frame_cut must be less than end_frame_width")
    if series.cross_section_reference in _REFERENCES and _usable(series.width) and _usable(series.height):
        # A tangent to a circular chord has this reach at the inner edge of the frame tube.
        reach = math.hypot(width, cut.value)
        pitch = min(section_outside(series)) * 1000 - series.chord_od.value
        if pitch <= 2 * reach + _SLACK:
            subject.error("opposite end frame cuts must leave room between them")


def _check_plate_edges(subject: _Subject, product: Product, series: Series) -> None:
    sizes = {name: getattr(product, name) for name in PLATE_EDGE_SIZES if getattr(product, name) is not None}
    if not sizes:
        return
    if product.bolt_edge_bevel and product.bolt_edge_radius:
        subject.error("give only one of bolt_edge_bevel and bolt_edge_radius")
    if not (product.plate_corner_cut and product.plate_edge_radius and
            (product.bolt_edge_radius or product.bolt_edge_bevel)):
        subject.error("plate_corner_cut, plate_edge_radius and a bolt mouth size must be given together")
        return
    for name, q in sizes.items():
        if not q.estimated:
            subject.error(f"{name} must be estimated")
    if _usable(product.plate_return_radius):
        r = product.plate_return_radius.value
        if not _usable(series.end_plate_return) or r >= series.end_plate_return.value:
            subject.error("plate_return_radius must be less than end_plate_return")
        if _usable(series.end_plate) and 2 * r > series.end_plate.value:
            subject.error("plate_return_radius cannot exceed half the plate thickness")
    if series.end_plate_chamfer is None or series.end_plate_inset is None:
        subject.error("rounded plate edges need chamfered end plates")
        return
    if all(map(_usable, sizes.values())):
        _check_chamfered_end(subject, series, product)


def _check_chamfered_end(subject: _Subject, series: Series, rounded: Product | None = None) -> None:
    """Check the end in the same bar-local coordinates as the generator."""
    horizontal = series.end_plate_bars == "top-bottom"
    if series.end_plate_bars not in TWO_BARS:
        subject.error('chamfered end plates need end_plate_bars = "sides" or "top-bottom"')
    if series.end_plate_recess is not None:
        subject.error("chamfered end plates cannot have end_plate_recess")
    _check_choice(subject, "end_frame_alignment", series.end_frame_alignment, _REFERENCES)
    sizes = (*CHAMFERED_END_SIZES, "end_plate", "end_plate_bar", "bolt_centres", "bolt_hole", "chord_od", "chord_wall")
    if (horizontal or series.end_frame_setback is not None) and series.end_plate_return is None:
        sizes = tuple(name for name in sizes if name != "end_plate_return")
    round_frame = series.cross_tubes == "alternating-frames"
    if round_frame:
        sizes = tuple(name for name in sizes if name not in ("end_frame_width", "end_frame_depth"))
        sizes += ("cross_od", "bolt_centres_inner", "brace_od")
        for name in ("end_frame_width", "end_frame_depth", "end_frame_alignment", "end_frame_setback",
                     "brace_pitch", "receiver_rings", *SLOPED_FRAME_SIZES):
            if getattr(series, name) is not None:
                subject.error(f"horizontal bars on round frames cannot use {name}")
        if series.profile != "box" or series.cross_section_reference != "outside":
            subject.error("horizontal bars on round frames need a box with outside dimensions")
    elif series.end_frame_alignment is None:
        subject.error("chamfered end plates need end_frame_alignment")
    for name in sizes:
        if getattr(series, name) is None:
            subject.error(f"chamfered end plates need {name}")
    if series.cross_section_reference not in _REFERENCES or (not round_frame and series.end_frame_alignment not in _REFERENCES):
        return
    if series.bolt_centres_vertical is not None:
        sizes += ("bolt_centres_vertical",)
    if not all(_usable(getattr(series, name)) for name in (*sizes, "width", "height")):
        return

    chord = series.chord_od.value
    if round_frame:
        # The bars of these are always at the top and bottom, so the posts stand between the sides.
        opening = section_outside(series)[0] * 1000 - 2 * chord
        if series.cross_od.value != chord:
            subject.error("round frames need cross_od equal to chord_od")
        if series.brace_od.value >= chord * math.cos(math.pi / 120):
            subject.error("brace_od must fit the chord facets on round frames")
        if series.end_plate_inset.value > chord / 2 + _SLACK:
            subject.error("end_plate_inset must leave the plate resting on the round frame")
        if _usable(series.end_plate_return) and series.end_plate_return.value > chord / 2 + _SLACK:
            subject.error("end_plate_return cannot pass the round frame axis")
        if series.end_plate_return and series.end_plate_height.value <= opening + _SLACK:
            subject.error("end_plate_height must span the opening between the round posts")
        if series.end_plate_return and (
                series.end_plate_chamfer.value >= series.end_plate_bar.value - series.end_plate.value):
            subject.error("end_plate_chamfer must leave room for the return thickness")
    if 2 * series.chord_wall.value >= chord:
        subject.error("chord_wall must be less than half of chord_od")
    for name in ("end_frame_width", "block_frame_width"):
        quantity = getattr(series, name)
        if _usable(quantity) and quantity.value > chord + _SLACK:
            subject.error(f"{name} is larger than chord_od")
    _check_end_fit(subject, series, "cross_od" if round_frame else "end_frame_width",
                   "plate_corner_cut" if rounded else "end_plate_chamfer", rounded=rounded)


def _check_end_fit(
    subject: _Subject, series: Series, frame_name: str, chamfer_name: str, short: tuple[float, float] = (0.0, 0.0),
    *, rounded: Product | None = None,
) -> None:
    """Fit two bars and their legs between the four chords and in front of the frame, for a series whose chamfered
    end is otherwise complete. The frame's width and the cut of the bars are those of the two series fields named:
    a straight's, or those of the end sides of a block. A block draws the bars `short` mm further in and lower, where
    a side of it across or up is that much short of the section. A piece with `rounded` plates has a cut of its own."""
    horizontal = series.end_plate_bars == "top-bottom"
    width, height = (outside * 1000 for outside in section_outside(series))
    if horizontal:
        width, height = height, width
    chord, frame = series.chord_od.value, getattr(series, frame_name).value

    # By symmetry it is enough to check the upper half of the right bar, measured from the section centre.
    outer = width / 2 - series.end_plate_inset.value
    inner = outer - series.end_plate_bar.value
    top, chamfer = series.end_plate_height.value / 2, getattr(rounded or series, chamfer_name).value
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
    if _usable(series.end_frame_setback):
        setback += series.end_frame_setback.value
        if setback > (chord + frame) / 2 + _SLACK:
            subject.error("end_frame_setback places the frame centre past the chord centre")
    frame_y, frame_z = width / 2 - setback, height / 2 - setback
    if outer <= frame_y + _SLACK and top <= frame_z + _SLACK:
        subject.error("the plate does not reach the end frame")
    # The inner return is as thick as the plate. Both it and the frame must leave the hole open.
    lip = inner + (series.end_plate.value if series.end_plate_return else 0.0)
    rise = min(top, frame_z)
    return_rise = series.end_plate_return_height.value / 2 if _usable(series.end_plate_return_height) else rise
    if return_rise > rise + _SLACK:
        subject.error("end_plate_return_height must fit within the bar and the frame opening")
    if series.end_plate_return and lip + return_rise > limit + _SLACK:
        subject.error(f"the return extends beyond {chamfer_name}")
    # The holes stay where they are, and what is round them moves with the bars.
    clear = ((lip - in_by, min(outer, frame_y) - in_by), (0, rise - down_by))
    centre, hole = bar_hole_centre(series), series.bolt_hole.value
    if sum(centre) + hole / math.sqrt(2) >= limit - in_by - down_by - _SLACK or not hole_fits(centre, hole, clear):
        subject.error("the bolt holes must clear the plate edges, returns and end frame" + note)

    if _usable(series.bolt_centres_inner):
        offset = series.bolt_centres_inner.value / 2
        if offset + hole >= centre[1] - _SLACK or not hole_fits((centre[0], offset), hole, clear):
            subject.error("bolt_centres_inner must keep adjacent bolt holes clear of each other")
        if rounded:
            subject.error("bolt_centres_inner cannot be used with rounded plates")

    if rounded is None:
        return
    mouth_field = "bolt_edge_bevel" if rounded.bolt_edge_bevel else "bolt_edge_radius"
    for name in ("plate_edge_radius", mouth_field):
        if getattr(rounded, name).value >= series.end_plate.value:
            subject.error(f"{name} must be less than end_plate")
    # At the front face the perimeter retreats normally by the radius.
    # The midline at z = 0 is a mirror plane and stays in place.
    radius = rounded.plate_edge_radius.value
    inner, outer, top = inner + radius, outer - radius, top - radius
    limit -= math.sqrt(2) * radius
    cut = outer + top - limit
    if not _SLACK < cut < min(top, outer - inner) - _SLACK:
        subject.error("plate_edge_radius must leave every edge of the front perimeter intact")
    mouth = hole + 2 * getattr(rounded, mouth_field).value
    front = ((inner, outer), (0, top))
    if sum(centre) + mouth / math.sqrt(2) >= limit - _SLACK or not hole_fits(centre, mouth, front):
        subject.error("the bolt mouths must clear the rounded plate edges")


def _check_plate_sizes(subject: _Subject, series: Series) -> None:
    """Bars or corner parts no wider than half the section, and holes inside them."""
    bars = series.end_plate_bars
    sides = (series.width, series.height)
    if series.cross_section_reference == "centres":
        sides += (series.chord_od,)
    if series.chord_pitch is not None:
        sides += (series.chord_pitch, series.chord_od)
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
    series = effective_series(product)
    _check_named(subject, "name", product.name)
    if product.finish is not None and (not product.finish.strip() or product.finish not in series.finishes):
        subject.error("finish must name one of the series finishes")
    _check_choice(subject, "kind", product.kind, _KINDS)
    _check_choice(subject, "status", product.status, _STATUSES)
    _check_choice(subject, "through", product.through, _AXES)
    if product.rev is not None and product.rev < 1:
        subject.error("rev is below 1")
    if product.rev is not None and product.rev > _MAX_REV:
        subject.error(f"rev is above {_MAX_REV}")
    if product.brace_panels == 0 and product.kind == "straight" and series.receiver_rings is not None:
        if not (product.notes or "").strip():
            subject.error("brace_panels = 0 needs notes that say where the faces without panels are shown")
        for field in ("first_diagonal", "cross_positions"):
            if getattr(product, field):
                subject.error(f"brace_panels = 0 cannot be used with {field}")
    elif product.brace_panels is not None and product.brace_panels < 1:
        subject.error("brace_panels is below 1")

    for field in OTHER_KIND_FIELDS.get(product.kind, ()):
        value = getattr(product, field)
        if value is False:
            continue
        if value is not None and (field in ("cross_positions", "end_fitting") or value not in ((), {})):
            subject.error(f"unknown key {field!r} for a {product.kind}")
    if product.through is not None and series.end_plate_bars != CORNERS and not is_chamfered(series):
        subject.error('through needs end_plate_bars = "corners" or chamfered end plates')

    if product.kind == "straight":
        directions = ("up", "down", "crossed") if series.cross_tubes == "crossed-ends" else ("up", "down")
        _check_choice(subject, "first_diagonal", product.first_diagonal, directions)
        _check_choice(subject, "first_top_diagonal", product.first_top_diagonal, ("up", "down"))
        if product.first_diagonal is not None and series.diagonal_faces not in (
                "sides", "sides-and-top", "all", "all-rotated", "all-opposed"):
            subject.error('first_diagonal needs diagonal_faces = "sides", "sides-and-top", "all", '
                          '"all-rotated" or "all-opposed"')
        count = product.brace_panels
        if count is None and product.panel_nodes:
            count = len(product.panel_nodes) - 1
        if series.cross_tubes in CENTRED_PAIRS and count and count % 2:
            subject.error(f"{series.cross_tubes} needs an even brace_panels count")
        inset = series.brace_inset
        if _usable(inset) and _usable(product.length) and 2 * inset.value >= product.length.value:
            subject.error("brace_inset must be less than half the length")
        if product.panel_nodes:
            _check_panel_nodes(subject, product)
        paired_faces = series.plan_brace_od is not None and series.receiver_rings is not None
        if series.diagonal_faces == "all-opposed":
            _check_opposed_directions(subject, product)
        elif paired_faces or series.cross_tubes == "top-ladder":
            if product.top_panel_nodes:
                name = "plan_brace_od" if paired_faces else "top-ladder"
                subject.error(f"{name} needs top_spans instead of top_panel_nodes")
        elif product.top_panel_nodes or (product.first_top_diagonal is not None and series.diagonal_faces != "sides-and-top"):
            _check_top_panels(subject, product, series)
        _check_plate_edges(subject, product, series)
        _check_corner_fit(subject, product, series)
        if series.cross_tubes == "alternating-frames":
            _check_alternating_frames(subject, product, series)
        _check_bend_radius(subject, product, series)
        _check_section_braces(subject, product)
        _check_panels(subject, product)
        if series.corner_gusset_leg is not None and product.section_braces:
            subject.error("corner gussets cannot be used with section_braces")
        if series.frame_plate_thickness is not None or product.frame_centres:
            _check_measured_frames(subject, product, series)
        if product.end_fitting is not None:
            _check_end_fitting(subject, product, series)
        _check_insert_layout(subject, product, series)
        frames = _check_receiver_frames(subject, product, series) if series.receiver_rings is not None else None
        if any(getattr(product, name) is not None for name in SIDE_HOLE_SIZES):
            _check_side_holes(subject, product)
        stacked_corners = (series.end_plate_bars == CLIPPED_CORNERS and series.stack_plate is not None
                           and series.backbone_od is None)
        if product.diagonal_cut is not None:
            _check_choice(subject, "diagonal_cut", product.diagonal_cut, ("flat",))
            if not stacked_corners and not (_paired_ties(series) and series.brace_verticals):
                subject.error("diagonal_cut needs stacked corner plates or sloped frames with side posts")
            if _paired_ties(series) and series.brace_verticals:
                if series.brace_wall is None or series.diagonal_run is None:
                    subject.error("diagonal_cut on a frame with side posts needs brace_wall and diagonal_run")
                elif _usable(series.brace_od) and 2 * series.brace_wall.value >= series.brace_od.value:
                    subject.error("brace_wall must be less than half brace_od")
        if series.cross_tubes in ("leg-sockets", "square-sockets", "video-sockets"):
            frames = _check_socket_layout(subject, product)
        elif series.cross_tubes == "rolling-frames":
            frames = _check_rolling_layout(subject, product)
        elif series.cross_tubes == "cable-ladder":
            frames = _check_cable_layout(subject, product)
        elif series.cross_tubes == "raised-backbone":
            frames = _check_raised_layout(subject, product)
        elif stacked_corners:
            frames = _check_alternating_feet(subject, product)
        elif series.independent_corner_ties:
            frames = _check_independent_corner_ties(subject, product)
        elif series.backbone_od is not None or (series.end_plate is not None and series.stack_plate is not None):
            frames = _check_paired_feet_layout(subject, product)
        elif (series.vertical_fork_frames or series.alternating_forks or series.stack_inset is not None
              or series.stack_offset is not None):
            frames = _check_stacked_layout(subject, product)
        elif series.fork_slot is not None:
            frames = _check_fork_layout(subject, product)
        elif product.plan_spans or product.side_offsets:
            subject.error("plan_spans and side_offsets need fork_slot")
        if product.panel_run is not None or product.opposed_panel_offset is not None:
            _check_panel_run(subject, product, frames)
        if product.diagonal_directions:
            if product.first_diagonal is not None:
                subject.error("diagonal_directions cannot be used with first_diagonal")
            if len(product.diagonal_directions) != len(product.diagonal_spans):
                subject.error("diagonal_directions needs one direction per diagonal_spans pair")
            if any(direction not in ("up", "down") for direction in product.diagonal_directions):
                subject.error("diagonal_directions must contain only 'up' or 'down'")
        if product.diagonal_spans:
            _check_diagonal_spans(subject, product, frames)
        if product.opposite_spans:
            _check_opposite_spans(subject, product, series, frames)
        if product.cross_positions is not None:
            _check_cross_positions(subject, product)
        if product.cross_faces and not series.independent_corner_ties:
            subject.error("cross_faces needs independent ties on round end frames with corner plates")
        if product.omit_gussets:
            if series.cross_tubes != "full-frames":
                subject.error("omit_gussets needs full-frames")
            if not product.notes:
                subject.error("explain omit_gussets in notes")
        if product.frame_cutback is not None:
            if series.intermediate_post_od is not None:
                subject.error("frame_cutback cannot be used with intermediate_post_od")
            if series.end_frame_wall is not None:
                paired_feet = series.stack_plate is not None and series.end_plate is not None
                paired = paired_feet or _paired_ties(series)
                if ((series.cross_tubes != "alternating" and not paired) or not _usable(series.cross_od) or
                        not _usable(series.chord_od) or series.chord_od.value != series.cross_od.value):
                    subject.error("frame_cutback needs alternating or paired cross tubes of chord diameter on sloped frames")
            elif series.corner_gusset_leg is None and not series.independent_corner_ties and series.cross_tubes not in (
                    "alternating-frames", "paired-frames", "full-frames", "cable-ladder"):
                subject.error("frame_cutback needs corner gussets, sloped end frames, alternating frames or paired frames")
            if not product.frame_cutback.estimated:
                subject.error("frame_cutback must be estimated")
            if any(_usable(q) and 2 * product.frame_cutback.value >= q.value for q in (series.chord_od, series.cross_od)):
                subject.error("frame_cutback must be less than both the chord and frame tube radii")
        ties = ()
        if series.cross_tubes not in ("cable-ladder", "rolling-frames"):
            ties = _check_castors(subject, product, series, frames)
            if product.castor_tie_wall is not None:
                _check_castor_tie(subject, product, series, ties)
        if paired_faces:
            _check_face_spans(subject, product, frames, "separate plan braces")
            _check_plan_clearance(subject, product, series, frames, ties)
        elif series.diagonal_faces == "sides-and-top" or series.cross_tubes == "top-ladder":
            _check_rail_layout(subject, product, series, frames)
        elif product.top_spans:
            subject.error("top_spans needs bottom rails, a ladder or plan_brace_od with receivers")

    size = product.size or {}
    extent = product.extent or {}
    _check_quantity(subject, series, "length", product.length, may_estimate=False)
    _check_quantity(subject, series, "bend_radius", product.bend_radius)
    _check_quantity(subject, series, "frame_cutback", product.frame_cutback)
    second = product.second_section_brace_od
    _check_quantity(subject, series, "second_section_brace_od", second)
    if second is not None:
        if series.cross_tubes != "alternating-frames" or len(product.section_braces) != 2:
            subject.error("second_section_brace_od needs two section braces on alternating frames")
        # The clearance checks use the larger diameter for both braces.
        if _usable(series.brace_od) and second.value >= series.brace_od.value:
            subject.error("second_section_brace_od must be smaller than brace_od")
        if _usable(series.brace_wall) and second.value <= 2 * series.brace_wall.value:
            subject.error("brace_wall must be less than half second_section_brace_od")
    _check_quantity(subject, series, "castor_diameter", product.castor_diameter)
    _check_quantity(subject, series, "castor_tie_wall", product.castor_tie_wall)
    _check_quantity(subject, series, "castor_stud_height", product.castor_stud_height)
    if product.castor_stud_height is not None and series.cross_tubes != "cable-ladder":
        subject.error("castor_stud_height needs cable-ladder")
    if (product.rail_starts or product.rail_counts) and series.cross_tubes != "square-sockets":
        subject.error("rail_starts and rail_counts need square-sockets")
    for name in SOCKET_LAYOUT:
        value = getattr(product, name)
        _check_quantity(subject, series, name, value)
        if value is not None and series.cross_tubes not in ("leg-sockets", "square-sockets", "video-sockets"):
            subject.error(f"{name} needs leg-sockets")
    _check_quantity(subject, series, "castor_trail", product.castor_trail)
    if product.castor_trail is not None and series.cross_tubes != "rolling-frames":
        subject.error("castor_trail needs rolling-frames")
    _check_quantity(subject, series, "rolling_height", product.rolling_height,
                    may_estimate=series.cross_tubes == "rolling-frames")
    for name in (*PLATE_EDGE_SIZES, *CORNER_PLATE_SIZES, *INSERT_CAP_SIZES, "insert_cap_inner_diameter",
                 *INSERT_PIN_SIZES, *SIDE_HOLE_SIZES):
        _check_quantity(subject, series, name, getattr(product, name))
    for axis, quantity in size.items():
        _check_quantity(subject, series, f"size.{axis}", quantity, may_estimate=False)
    for face, quantity in extent.items():
        _check_quantity(subject, series, f"extent.{face}", quantity)
    _check_quantity(subject, series, "weight", product.weight)
    _check_estimated_weight(subject, product)
    _check_quantity(subject, series, "power", product.power)

    if product.kind == "junction":
        if series.fork_slot is not None:
            subject.error("fork and tongue ends are only for straights")
        if series.end_plate_bars == CLIPPED_CORNERS:
            subject.error('end_plate_bars = "clipped-corners" is only for straights')
        elif is_chamfered(series):
            # Top and bottom bars of a straight are a series' own; how a block would have them is not known.
            if series.end_plate_bars == "top-bottom":
                subject.error('a block cannot have end_plate_bars = "top-bottom" yet')
            if product.through not in ("x", "y"):
                subject.error('a block with chamfered end plates needs through = "x" or "y"')
            for name in ("bolt_centres_vertical", "end_plate_return_height", "end_frame_setback", *SLOPED_FRAME_SIZES,
                         *END_INSERT_SIZES):
                if getattr(series, name) is not None:
                    subject.error(f"a block with chamfered end plates cannot have {name} yet")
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


def _check_bend_radius(subject: _Subject, product: Product, series: Series) -> None:
    """The straight runs must have room for the tangent arcs between the two chords."""
    bend, nodes = product.bend_radius, product.panel_nodes
    if bend is None:
        if product.end_bend:
            subject.error("end_bend needs bend_radius")
        return
    if series.diagonal_faces not in ("all", "all-opposed", "all-rotated"):
        subject.error("bend_radius needs diagonals on all four faces")
    if series.frame_inset is None:
        subject.error("bend_radius needs frame_inset")
    if len(nodes) < 3:
        subject.error("bend_radius needs panel_nodes with at least two panels")
    if product.diagonal_spans or product.panel_run is not None or series.diagonal_run or series.brace_verticals:
        subject.error("bend_radius cannot be used with individual runs, diagonal_spans or brace_verticals")
    if not all(_usable(q) for q in (bend, series.brace_od, series.chord_od, series.width, series.height)):
        return
    if bend.value <= series.brace_od.value / 2:
        subject.error("bend_radius must exceed the rod radius")
    clearance = min(section_outside(series)) * 1000 - 2 * series.chord_od.value
    if clearance <= 2 * bend.value + series.brace_od.value:
        subject.error("bend_radius must leave space between bends on opposite chords")
    if any(b - a <= 2 * bend.value for a, b in pairwise(nodes)):
        subject.error("panel_nodes must be more than two bend radii apart")


def _check_panel_nodes(subject: _Subject, product: Product) -> None:
    """Each pair of consecutive boundaries defines one panel of a straight."""
    nodes, length = product.panel_nodes, product.length
    if product.brace_panels is None:
        if "brace_panels" not in (product.not_published or ()):
            subject.error("panel_nodes needs brace_panels")
        elif len(nodes) < 2:
            subject.error("panel_nodes needs at least two places to estimate a count")
    elif product.brace_panels == 0:
        subject.error("brace_panels = 0 cannot be used with panel_nodes")
    elif len(nodes) != product.brace_panels + 1:
        subject.error("panel_nodes needs one more place than brace_panels")
    for field, places in (("panel_nodes", nodes), ("top_panel_nodes", product.top_panel_nodes)):
        if _usable(length) and not all(0 < place < length.value for place in places):
            subject.error(f"{field} holds a place outside the length")
        elif not all(a < b for a, b in pairwise(places)):
            subject.error(f"{field} must be strictly increasing")
    inset = product.series.brace_inset
    if nodes and _usable(inset) and _usable(length):
        if abs(nodes[0] - inset.value) > _SLACK or abs(length.value - nodes[-1] - inset.value) > _SLACK:
            subject.error("panel_nodes must agree with brace_inset at both ends")
    if not (product.notes or "").strip():
        subject.error("panel_nodes needs notes that say how the positions were estimated")


def _check_opposed_directions(subject: _Subject, product: Product) -> None:
    """Both opposed pairs share one measured grid when either direction is given."""
    if product.top_panel_nodes:
        subject.error('top_panel_nodes needs diagonal_faces = "all"')
    for field in ("first_diagonal", "first_top_diagonal"):
        if getattr(product, field) is None:
            continue
        if not product.panel_nodes:
            subject.error(f"{field} needs panel_nodes on opposed faces")
        if product.panel_run is not None or product.opposed_panel_offset is not None:
            subject.error(f"{field} cannot be used with panel_run or opposed_panel_offset on opposed faces")


def _check_top_panels(subject: _Subject, product: Product, series: Series) -> None:
    """A second zigzag describes both horizontal faces, with one diagonal per panel."""
    field = "top_panel_nodes" if product.top_panel_nodes else "first_top_diagonal"
    if series.diagonal_faces != "all":
        subject.error(f'{field} needs diagonal_faces = "all"')
    if not product.panel_nodes:
        subject.error(f"{field} needs panel_nodes")
    elif product.top_panel_nodes and len(product.top_panel_nodes) != len(product.panel_nodes):
        subject.error("top_panel_nodes needs as many places as panel_nodes")
    for name, value in (("opposite_spans", product.opposite_spans), ("panel_run", product.panel_run),
                        ("diagonal_run", series.diagonal_run), ("bend_radius", product.bend_radius),
                        ("brace_verticals", series.brace_verticals)):
        if value:
            subject.error(f"{field} cannot be used with {name}")


def _check_insert_layout(subject: _Subject, product: Product, series: Series) -> None:
    if product.insert_cap_offset is not None or product.insert_cap_diameter is not None:
        if product.series.insert_cap_offset is not None or product.series.insert_cap_diameter is not None:
            subject.error("give insert_cap_offset and insert_cap_diameter on either the series or the straight")
        _check_insert_caps(subject, series)
    offset, diameter = series.insert_cap_offset, series.insert_cap_diameter
    layout = product.insert_cap_layout
    if any(value is not None for value in (product.insert_cap_inner_diameter, product.insert_cap_slot_angle,
                                           product.insert_cap_bevel_angle)):
        _check_slotted_cap(subject, product, series)
    if product.insert_pin_hole is not None or product.insert_pin_shank is not None:
        _check_insert_pin(subject, product, series)
    if offset is None or diameter is None:
        if layout is not None:
            subject.error("insert_cap_layout needs insert_cap_offset and insert_cap_diameter")
        return
    if layout is None:
        subject.error("insert caps need insert_cap_layout on every straight")
    else:
        _check_choice(subject, "insert_cap_layout", layout, ("horizontal", "negative-y-vertical", "top-vertical"))
    if product.end_fitting is not None:
        if series.cross_tubes != "top-ladder":
            subject.error("insert caps cannot be used with end_fitting outside a top-ladder layout")
        elif product.insert_cap_offset is None:
            # The replacement receiver can be longer than the one checked
            # against the common cap positions on the series.
            _check_insert_caps(subject, series)
    if all(_usable(q) for q in (offset, diameter, product.length)):
        if offset.value + diameter.value / 2 >= product.length.value / 2 - _SLACK:
            subject.error("insert_cap_offset must keep the whole cap before half the length")


def _check_slotted_cap(subject: _Subject, product: Product, series: Series) -> None:
    """A slotted cap has a bevel that widens from its flat face to the chord."""
    outer, inner = series.insert_cap_diameter, product.insert_cap_inner_diameter
    slot, bevel = product.insert_cap_slot_angle, product.insert_cap_bevel_angle
    if outer is None or series.insert_cap_offset is None:
        subject.error("slotted caps need insert_cap_offset and insert_cap_diameter")
    if inner is None or slot is None or bevel is None:
        subject.error("give insert_cap_inner_diameter, insert_cap_slot_angle and insert_cap_bevel_angle together")
        return
    if _usable(inner) and _usable(outer) and inner.value >= outer.value - _SLACK:
        subject.error("insert_cap_inner_diameter must be less than insert_cap_diameter")
    if not 0 < slot < 90:
        subject.error("insert_cap_slot_angle must be above 0 and below 90 degrees")
    if not 0 < bevel < 45:
        subject.error("insert_cap_bevel_angle must be above 0 and below 45 degrees")
    elif _usable(outer) and _usable(series.chord_od):
        radius = series.chord_od.value / 2
        reach = outer.value / 2 + radius * (1 - math.cos(math.pi / 4)) * math.tan(math.radians(bevel))
        if reach >= radius * math.sin(math.pi / 4) - _SLACK:
            subject.error("the insert cap bevel must stay within 45 degrees of the outward chord radius")


def _check_insert_pin(subject: _Subject, product: Product, series: Series) -> None:
    """The secondary pin crosses a straight section of the rear passage."""
    hole, shank = product.insert_pin_hole, product.insert_pin_shank
    if hole is None or shank is None:
        subject.error("give insert_pin_hole and insert_pin_shank together")
        return
    if not hole.estimated or not shank.estimated:
        subject.error("insert_pin_hole and insert_pin_shank must be estimated")
    if product.insert_cap_layout is None or product.insert_cap_layout != series.pin_layout:
        subject.error("an insert pin needs insert_cap_layout matching pin_layout")
    bevel = product.insert_cap_bevel_angle
    if product.insert_cap_inner_diameter is None or product.insert_cap_slot_angle is None or bevel is None:
        subject.error("an insert pin needs slotted caps")
        return
    profile = series.receiver_inner_profile
    if not series.receiver_outer_profile or len(profile) < 2 or profile[-2][1] != profile[-1][1]:
        subject.error("an insert pin needs measured profiles ending in a constant-radius inner passage")
        return
    offset, face = series.insert_cap_offset, series.insert_cap_diameter
    if not all(_usable(q) for q in (hole, shank, offset, face, series.receiver_length, series.chord_od)):
        return
    if not face.value + _SLACK < shank.value < hole.value - _SLACK:
        subject.error("insert_pin_shank must exceed insert_cap_diameter and be smaller than insert_pin_hole")
    # The hole rim has two quarter-circle arcs and four side edges.
    elif shank.value >= hole.value * math.cos(math.pi / (CHORD_SIDES // 2 + 4)) - _SLACK:
        subject.error("insert_pin_shank must clear the flat sides of the modelled hole")
    (start, throat), (end, _) = profile[-2:]
    if hole.value / 2 >= 0.7 * throat - _SLACK:
        subject.error("insert_pin_hole must be less than 70% of the rear passage diameter")
    half = hole.value / 2 + INSERT_MARGIN_MM
    if offset.value - half <= max(start, series.receiver_length.value) + _SLACK or offset.value + half >= end - _SLACK:
        subject.error("the insert pin hole and its margins must fit within the rear passage beyond the receiver")
    # The inner face is set back from the chord surface at the widest
    # point of the shank. Neither end bevel may enter the open passage.
    chord = series.chord_od.value / 2
    if 0 < bevel < 45 and shank.value < 2 * chord:
        radius = shank.value / 2
        available = math.sqrt((chord - radius) * (chord + radius)) - INSERT_SETBACK_MM - throat
        if shank.value - face.value >= 2 * available * math.tan(math.radians(bevel)) - _SLACK:
            subject.error("the insert pin bevel must end outside the rear passage")


def _check_end_fitting(subject: _Subject, product: Product, series: Series) -> None:
    """Check the entire fitting against the same rules as the series it replaces."""
    base = product.series
    if any(name in product.end_fitting for name in PLATE_FITTING_SIZES):
        if base.end_plate_chamfer is None or base.end_plate_bars not in TWO_BARS:
            subject.error("a plate end_fitting needs chamfered plate bars on the series")
            return
        if product.end_fitting.keys() - set(PLATE_FITTING_SIZES):
            subject.error("end_fitting cannot mix plate and receiver dimensions")
        for name in PLATE_FITTING_SIZES:
            if name not in product.end_fitting:
                subject.error(f"end_fitting needs {name}")
            else:
                _check_quantity(subject, series, f"end_fitting.{name}", product.end_fitting[name])
        # _check_plate_edges checks rounded plates with the piece's own corner cut.
        if product.plate_corner_cut is None:
            _check_chamfered_end(subject, series)
        return
    if base.receiver_rings is None or not (base.receiver_outer_profile and base.receiver_inner_profile):
        subject.error("end_fitting needs measured receiver profiles on the series")
        return
    missing = [name for name in (*END_FITTING_SIZES, *RECEIVER_PROFILES) if name not in product.end_fitting]
    for name in missing:
        subject.error(f"end_fitting needs {name}")
    for name in END_FITTING_SIZES:
        _check_quantity(subject, series, f"end_fitting.{name}", product.end_fitting.get(name))
    if not missing:
        _check_receivers(subject, series)


def _check_measured_frames(subject: _Subject, product: Product, series: Series) -> None:
    plate = series.frame_plate_thickness is not None
    label = "frame plates" if plate else "frame_centres"
    if not plate:
        if series.profile != "box" or series.receiver_rings is None or series.frame_inset is None:
            subject.error("frame_centres needs a box with receivers and frame_inset")
        if series.diagonal_faces != "all-rotated":
            subject.error('frame_centres needs diagonal_faces = "all-rotated"')
        for name in ("frame_post_inset", "centre_frame_setback", "cross_tubes", "diagonal_run", "brace_inset",
                     "brace_pitch", "brace_verticals"):
            if getattr(series, name):
                subject.error(f"frame_centres cannot be used with {name}")
        if product.bend_radius is not None:
            subject.error("frame_centres cannot be used with bend_radius on tubular frames")
    if not product.panel_nodes and (plate or product.brace_panels != 0):
        subject.error("frame plates need panel_nodes" if plate else "frame_centres needs panel_nodes")
    for name in ("section_braces", "opposite_spans", "diagonal_spans", "panel_run", "end_fitting"):
        if getattr(product, name) not in (None, ()):
            subject.error(f"{label} cannot be used with {name}")
    if product.frame_centres:
        if not (product.notes or "").strip():
            subject.error("frame_centres needs notes that explain the measured positions")
        positions = product.frame_centres
        if len(positions) != 2 or not all(map(math.isfinite, positions)) or positions[0] >= positions[1]:
            subject.error("frame_centres needs two strictly increasing finite positions")


def _check_plate_clearance(subject: _Subject, product: Product, series: Series, start: float, end: float) -> None:
    """Keep the full width of the end cuts clear of the plates."""
    nodes = product.panel_nodes
    if len(nodes) < 2 or not all(_usable(q) for q in (series.brace_od, series.width, series.height, series.chord_od)):
        return
    half = series.frame_plate_thickness.value / 2
    radius = series.brace_od.value / 2
    near = far = radius
    if _usable(product.bend_radius):
        # A bent rod's free ends are located at the chord surfaces. The
        # tangent to the first bend is steeper than the line to its centre.
        # Projecting the radius with that shallower slope allows for the
        # full inclined cut. A terminal bend stops at its own station.
        rise = section_outside(series)[0] * 1000 - 2 * series.chord_od.value - radius - product.bend_radius.value
        if rise <= 0:
            return
        near = radius * math.hypot(1, (nodes[1] - nodes[0]) / rise)
        far = 0 if product.end_bend else radius * math.hypot(1, (nodes[-1] - nodes[-2]) / rise)
    if nodes[0] - near <= start + half + _SLACK or nodes[-1] + far >= end - half - _SLACK:
        subject.error("panel_nodes must leave the end cuts clear of both frame plates")


def _check_receiver_frames(subject: _Subject, product: Product, series: Series) -> tuple[float, float] | None:
    """Use measured centres first, then the series inset or the outermost section braces."""
    centre = series.centre_frame_setback is not None
    if product.brace_panels == 0 and series.frame_inset is None and not centre:
        subject.error("brace_panels = 0 needs frame_inset")
        return None
    places = product.section_braces
    if not all(a < b for a, b in pairwise(places)):
        subject.error("section_braces must be strictly increasing for receivers")
        return None
    plate = series.frame_plate_thickness
    # With a ladder or bottom rails only the separate rungs use cross_od.
    rails = series.diagonal_faces == "sides-and-top" or series.cross_tubes == "top-ladder"
    cross = series.brace_od if rails else plate or series.cross_od or series.brace_od
    if not all(_usable(q) for q in (product.length, series.receiver_length, cross)):
        return None
    if series.receiver_inner_profile and series.receiver_inner_profile[-1][0] >= product.length.value / 2:
        subject.error("receiver_inner_profile must end before half the product length")
    if centre:
        half = product.length.value / 2
        if product.brace_panels != 0 or product.first_section_brace is None:
            subject.error("a single centre frame needs brace_panels = 0 and first_section_brace")
        if len(places) != 1 or abs(places[0] - half) > _SLACK:
            subject.error("a single centre frame needs one section_braces position at half the length")
        if half < series.receiver_length.value + cross.value / 2 - _SLACK:
            subject.error("the centre frame must fit between the receivers")
        return half, half
    if series.frame_inset is not None:
        if not _usable(series.frame_inset):
            return None
        field = "frame_inset"
        start, end = series.frame_inset.value, product.length.value - series.frame_inset.value
        if product.frame_centres:
            if len(product.frame_centres) != 2:
                return None
            field = "frame_centres"
            start, end = product.frame_centres
        if any(x < start - _SLACK or x > end + _SLACK for x in places):
            subject.error("section_braces must lie between the end frames")
        elif product.brace_panels == 0 and any(min(abs(x - start), abs(x - end)) > _SLACK for x in places):
            subject.error("section_braces must coincide with an end frame when brace_panels = 0")
    else:
        if len(places) < 2:
            subject.error("section_braces needs at least two positions for receivers without frame_inset")
            return None
        field = "section_braces"
        start, end = places[0], places[-1]
    inset = min(start, product.length.value - end)
    if _usable(series.frame_post_inset) and _usable(series.brace_od):
        post = series.frame_post_inset.value
        limit = (cross.value - series.brace_od.value) / 2
        if any(not -_SLACK <= distance - post <= limit + _SLACK for distance in (start, product.length.value - end)):
            subject.error("frame_post_inset must keep the posts within the depth of each end cross tube")
        if not product.panel_nodes:
            subject.error("frame_post_inset needs panel_nodes to locate the alternating cross tubes")
        bends = [x for x in product.panel_nodes[1:-1]
                 if all(abs(x - at) > CROSS_STATION_TOLERANCE_MM for at in places)]
        stations = sorted([*bends, *places])
        if any(b - a < cross.value - _SLACK for a, b in pairwise(stations)):
            subject.error("section_braces and panel_nodes must leave room for each pair of cross tubes")
    if plate is not None:
        if inset <= series.receiver_length.value + plate.value / 2 + _SLACK:
            subject.error(f"{field} must leave both frame plates clear of the receivers")
        _check_plate_clearance(subject, product, series, start, end)
    elif inset < series.receiver_length.value + cross.value / 2 - _SLACK:
        subject.error(f"{field} must leave room for the receivers and half the frame tube diameter")
    if end - start <= cross.value + _SLACK:
        subject.error(f"{field} must leave a gap between the end frames")
    if _usable(series.brace_inset) and series.brace_inset.value < max(start, product.length.value - end) - _SLACK:
        subject.error("brace_inset must keep the panels between the end frames")
    for name, nodes in (("panel_nodes", product.panel_nodes), ("top_panel_nodes", product.top_panel_nodes)):
        if any(x < start - _SLACK or x > end + _SLACK for x in nodes):
            subject.error(f"{name} must lie between the end frames")
    return start, end


def _check_cross_positions(subject: _Subject, product: Product) -> None:
    """Measured positions replace the default pairs or locate every rail or rung."""
    series, places = product.series, product.cross_positions
    if series.diagonal_faces not in ("sides", "sides-and-top") and series.cross_tubes != "top-ladder":
        subject.error('cross_positions needs diagonal_faces = "sides" or "sides-and-top", or cross_tubes = "top-ladder"')
    round_bars = series.cross_tubes == "alternating-frames" and series.end_plate_bars == "top-bottom"
    if not round_bars and not series.alternating_forks and series.cross_tubes not in (
            None, "bottom", "ladder", "top-ladder", "paired-frames", "full-frames", "raised-backbone", "cable-ladder", "rolling-frames", "leg-sockets", "square-sockets", "video-sockets"):
        subject.error("cross_positions cannot be used with cross_tubes")
    if series.brace_verticals:
        subject.error("cross_positions cannot be used with brace_verticals")
    if not (product.notes or "").strip():
        subject.error("cross_positions needs notes that say how the layout was estimated")
    length = product.length.value if _usable(product.length) else math.inf
    if not all(0 < x < length for x in places):
        subject.error("cross_positions holds a place outside the length")
    if not all(a < b for a, b in pairwise(places)):
        subject.error("cross_positions must be strictly increasing")


def _check_face_spans(subject: _Subject, product: Product, frames: tuple[float, float] | None, name: str) -> None:
    """Measured zigzags with independent side and top schedules."""
    if not product.diagonal_spans or not product.top_spans:
        subject.error(f"{name} need diagonal_spans and top_spans")
    if product.first_diagonal is None or product.first_top_diagonal is None:
        subject.error(f"{name} need first_diagonal and first_top_diagonal")
    if product.top_spans:
        if len(product.top_spans) != product.brace_panels:
            subject.error("top_spans must have as many pairs as brace_panels")
        _check_span_positions(subject, "top_spans", product.top_spans, frames, product.length)


def _saddle_bounds(spans: tuple[tuple[float, float], ...], pitch: float, radius: float,
                   chord: float, *, sides: int = CHORD_SIDES, square: bool = False) -> Iterator[tuple[float, float]]:
    """Axial limits after the saddle cut at each chord, in mm."""
    # Use the flats of the faceted chord to bound the shallowest cut.
    flat = chord / 2 if square else chord / 2 * math.cos(math.pi / sides)
    if pitch <= 0 or radius >= flat:
        return
    cut = flat if square else math.sqrt(flat * flat - radius * radius)
    for a, b in spans:
        slope = (b - a) / pitch
        reach = radius * math.hypot(1, slope) - slope * cut
        yield a - reach, b + reach


def _check_capture_bore(subject: _Subject, product: Product, seat: float) -> None:
    s = product.series
    bore = product.leg_bore.value / 2
    hole, tab = s.leg_hole.value / 2, s.capture_tab.value / 2
    if not max(hole, tab) < bore < s.leg_radius.value:
        subject.error("leg_bore must clear leg_hole and capture_tab and fit inside leg_radius")
    else:
        # The cross drill must finish before the nearest radial seam in
        # each quadrant of the bore. The outer cylinder has more room.
        limit = min(math.pi / 5, math.pi / 4 - math.asin(tab / bore), math.atan2(seat - s.capture_clip.value, seat))
        if math.asin(hole / bore) >= limit:
            subject.error("leg_hole must clear capture_tab and capture_clip on the leg_bore")


def _check_square_layout(subject: _Subject, product: Product, stations: tuple[float, ...]) -> None:
    """The two captures touch the post and chord. Each rail has its own row of holes."""
    s = product.series
    radius = s.chord_od.value / 2
    seat = s.leg_inset.value - stations[0] - radius
    centre = s.width.value / 2 - 2 * radius - seat
    for name in ("leg_front", "leg_rear"):
        if abs(getattr(product, name).value - centre) > _SLACK:
            subject.error(f"{name} must seat the capture against the chord and end frame")
    _check_capture_bore(subject, product, seat)
    if len(stations) < 4 or len(stations) % 2:
        subject.error("cross_positions needs an even number of intermediate posts for the central bumpers")
    starts, counts = product.rail_starts, product.rail_counts
    if not len(starts) == len(counts) == len(stations) - 1:
        subject.error("rail_starts and rail_counts need one entry per bay")
        return
    if any(type(n) is not int or n <= 0 for n in counts):
        subject.error("rail_counts needs positive integers")
        return
    gap = radius + s.rail_hole.value / 2
    for (a, b), first, n in zip(pairwise(stations), starts, counts):
        if not (a + gap < first and first + (n - 1) * s.rail_pitch.value < b - gap):
            subject.error("rail_starts and rail_counts must keep each rail_hole clear of both ties")
            break


def _check_socket_layout(subject: _Subject, product: Product) -> tuple[float, float] | None:
    """Open-bottom intermediate frames with one or more side diagonals in each bay."""
    s = product.series
    square = s.cross_tubes == "square-sockets"
    for name in SOCKET_LAYOUT:
        if getattr(product, name) is None:
            subject.error(f"{s.cross_tubes} needs {name}")
    if not product.diagonal_spans or not product.first_diagonal or not product.cross_positions:
        subject.error(f"{s.cross_tubes} needs diagonal_spans, first_diagonal and cross_positions")
    if (product.section_braces or product.first_section_brace or product.side_offsets or product.plan_spans
            or product.diagonal_directions or product.side_hole_diameter):
        subject.error(f"{s.cross_tubes} needs plain chords and alternating side webs only")
    video = s.cross_tubes == "video-sockets"
    sizes = SOCKET_SIZES
    if square or video:
        sizes += CAPTURE_SIZES + (SQUARE_SIZES if square else VIDEO_SIZES)
    if not all(_usable(q) for q in (s.chord_od, s.brace_od, product.length, s.frame_inset, s.width, s.height,
                                    *(getattr(s, name) for name in sizes),
                                    *(getattr(product, name) for name in SOCKET_LAYOUT))):
        return None
    radius = s.chord_od.value / 2
    length, inset = product.length.value, s.frame_inset.value
    stations = (inset, *(product.cross_positions or ()), length - inset)
    if square:
        _check_square_layout(subject, product, stations)
        outer = s.capture_reach.value
    elif video:
        outer = s.capture_reach.value
        centre = s.width.value / 2 - 2 * radius - s.leg_radius.value
        for name in ("leg_front", "leg_rear"):
            if abs(getattr(product, name).value - centre) > _SLACK:
                subject.error(f"{name} must centre the socket tangent to the chord")
        _check_capture_bore(subject, product, s.leg_radius.value)
    else:
        bore = product.leg_bore.value / 2
        outer = s.leg_radius.value
        centre = s.width.value / 2 - 2 * radius - outer
        if s.leg_hole.value >= math.sqrt(2) * bore:
            subject.error("leg_hole must fit inside the middle quadrant of leg_bore")
        for name in ("leg_front", "leg_rear"):
            if abs(getattr(product, name).value - centre) + bore >= outer:
                subject.error(f"{name} must leave the entire leg_bore inside the socket")
    clear = s.leg_inset.value + outer + radius
    if (stations[1] <= clear or stations[-2] >= length - clear
            or any(b - a <= 2 * radius for a, b in pairwise(stations))):
        subject.error("cross_positions must clear the leg sockets and leave room for the upper rail")
    pitch = s.height.value - 2 * radius
    previous = inset
    used = set()
    for lo, hi in _saddle_bounds(product.diagonal_spans, pitch, s.brace_od.value / 2, 2 * radius, sides=64, square=square):
        i = bisect_left(stations, lo)
        if (lo <= previous + _SLACK or not 0 < i < len(stations) or lo <= stations[i - 1] + radius
                or hi >= stations[i] - radius):
            subject.error("diagonal_spans must clear each post and adjacent saddles")
            break
        previous = hi
        used.add(i)
    else:
        if len(used) != len(stations) - 1:
            subject.error("diagonal_spans must brace each bay between posts")
    return inset, length - inset


def _check_video_sizes(subject: _Subject, s: Series, radius: float, half: float, rise: float) -> None:
    """The upper gussets are rectangular tubes with mitres on both round rails."""
    if s.frame_inset.value - radius <= s.fork_shank.value:
        subject.error("frame_inset must leave room for the fork shank")
    gap, span = s.gusset_inner.value / 2, s.gusset_outer.value / 2
    width, depth = s.gusset_width.value, s.gusset_plate.value / 2
    if not 2 * s.gusset_wall.value < min(width, 2 * depth) or depth >= radius:
        subject.error("gusset_wall and gusset_plate must leave an open tube on the post")
    elif not radius < gap < gap + width < span < half - radius:
        subject.error("gusset_inner and gusset_outer must fit the inclined gusset_width under the tie")
    else:
        slope = math.sqrt(((span - gap) / width) ** 2 - 1)
        reach = half - math.sqrt(radius**2 - depth**2) - gap
        if reach >= 2 * (rise - radius) * slope:
            subject.error("gusset_inner and gusset_outer would extend a gusset below the post")
    hole, offset = s.tie_hole.value / 2, s.tie_pitch.value / 2
    if hole >= radius or not radius + hole < offset < half - 2 * radius - hole:
        subject.error("tie_pitch and tie_hole must clear the backbone and both posts")

    leg = s.leg_radius.value
    inset = s.leg_inset.value - s.frame_inset.value
    clip, reach = s.capture_clip.value, s.capture_reach.value
    if inset <= radius + leg or not leg < reach < half - 2 * radius - leg:
        subject.error("leg_inset and capture_reach must clear the end frame and backbone")
    if not abs(inset - radius - leg) < clip < leg or 2 * leg - clip <= math.sqrt(2) * leg:
        subject.error("capture_clip must trim both edges and clear the barrel")
    lip = s.leg_height.value / 2 - s.leg_plate.value
    if not rise < lip < s.leg_height.value / 2 <= rise + radius:
        subject.error("leg_height and leg_plate must place the lip against the round chord")
    if not s.leg_hole.value < s.leg_hole_pitch.value < 2 * (rise - radius) - s.leg_hole.value:
        subject.error("leg_hole_pitch must separate both holes and clear the chords")


def _check_square_sizes(subject: _Subject, s: Series, radius: float, half: float, rise: float) -> None:
    """Square stock. Half and rise run to the inside faces of the chords."""
    corner, wall = s.chord_corner.value, s.chord_wall.value
    if not corner < radius or not corner * (1 - math.cos(math.pi / 12) / math.sqrt(2)) < wall < radius:
        subject.error("chord_corner and chord_wall must leave flats and a positive wall at each corner")
    if s.brace_od.value >= 2 * (radius - corner):
        subject.error("brace_od must fit between the chord corners")
    if not radius - wall < s.fork_od.value / 2 <= radius:
        subject.error("fork_od must seat on the chord wall without projecting beyond the chord")
    if s.frame_inset.value - radius <= s.fork_shank.value:
        subject.error("frame_inset must clear fork_shank by more than half cross_od")

    # The 30 degree rectangular tube meets the tie along its upper mitre
    # and the post along the other. Both mitres must span the whole section.
    if not 2 * s.gusset_wall.value < s.gusset_plate.value <= 2 * radius or 2 * s.gusset_wall.value >= s.gusset_width.value:
        subject.error("gusset_wall must leave an open tube and gusset_plate must fit on the post")
    if not 2 * s.gusset_width.value / math.sqrt(3) < s.gusset_run.value < min(half, 2 * rise / math.sqrt(3)):
        subject.error("gusset_run must let the full gusset_width fit between the posts and chords")

    seat = s.leg_inset.value - s.frame_inset.value - radius
    outer, reach, clip = s.leg_radius.value, s.capture_reach.value, s.capture_clip.value
    if outer >= min(seat, reach) or not 0 < clip < seat or 2 * seat - clip <= math.sqrt(2) * outer:
        subject.error("leg_inset, capture_clip and capture_reach must leave room around leg_radius")
    if half - seat - reach <= radius:
        subject.error("capture_reach must clear the centre rail")
    lip = s.leg_height.value / 2 - s.leg_plate.value
    if s.leg_height.value > s.height.value or not rise + corner <= lip < s.height.value / 2 - corner:
        subject.error("leg_height and leg_plate must put each capture against the chord flat")
    if not s.leg_hole.value < s.leg_hole_pitch.value < 2 * min(rise, lip) - s.leg_hole.value:
        subject.error("leg_hole_pitch must separate the transverse bores and keep them clear of the chords")

    bevel, notch = s.bumper_bevel.value, s.bumper_notch.value
    inner, outer = s.bumper_inner.value, s.bumper_outer.value
    drill, recess = s.bumper_hole.value, s.bumper_recess.value
    if (bevel >= s.bumper_depth.value * math.sqrt(3) or
            not s.bumper_neck.value + 2 * bevel < s.bumper_width.value <= 2 * radius or
            not 2 * outer + notch + 2 * bevel < s.bumper_height.value <= s.height.value):
        subject.error("bumper_bevel and bumper_notch must leave a tapered pad on the post and chords")
    if not drill < recess < min(s.bumper_neck.value, notch) or not recess < 2 * inner < 2 * outer - notch - recess:
        subject.error("bumper_hole and bumper_recess must fit the necks and clear the notches")
    if abs(outer - rise - radius) > _SLACK or drill != s.post_hole.value or drill >= 2 * (radius - max(wall, corner)):
        subject.error("bumper_outer must align with the chord and bumper_hole must match post_hole")

    # All drills are on face centre lines. Allow for the inside rounds
    # in the end ties, end posts and intermediate members respectively.
    cross = s.cross_wall.value
    end, post, tie = s.end_hole.value / 2, s.post_hole.value / 2, s.tie_hole.value / 2
    if (s.rail_hole.value / 2 >= radius - 2 * cross or max(end, post) >= radius - cross - s.gusset_wall.value
            or max(end, post, tie, s.rail_hole.value / 2) >= radius - cross - corner):
        subject.error("end_hole, post_hole, tie_hole and rail_hole must clear the inner tube corners")
    if (not end < s.end_offset.value < s.post_offset.value - post - end or s.post_offset.value + post >= rise
            or not end < inner < half - end or not post < inner < rise - post):
        subject.error("post_offset, end_offset and bumper_inner must separate the drills and clear the tube ends")
    if not tie < s.tie_offset.value < half - s.tie_shift.value - tie:
        subject.error("tie_offset and tie_shift must keep both tie_hole bores inside the tie")
    if not max(2 * tie, s.rail_hole.value) < s.rail_pitch.value < (rise - tie) / 2:
        subject.error("rail_pitch must separate the rail and post holes and keep the post holes clear of the chords")
    if any(abs(n * s.rail_pitch.value - inner) <= tie + post for n in range(3)):
        subject.error("bumper_inner must clear the intermediate post holes at rail_pitch")


def _check_rolling_sizes(subject: _Subject, series: Series) -> None:
    """Horizontal pin, full-radius tongue and paired spotfaces clipped by the barrel."""
    s = series
    required = tuple(k for k in FORK_SIZES if k != "fork_fillet") + (
        *FORK_FRAME_SIZES, *ROLLING_SIZES, "castor_bar_width", "frame_inset", "chord_od",
        "width", "height", "brace_od", "section_brace_od", "cross_od", "cross_wall")
    for name in required:
        if getattr(s, name) is None:
            subject.error(f"rolling-frames needs {name}")
    for name in (*STACK_SIZES, *PLAN_BRACE_SIZES, "fork_fillet", "end_plate", "receiver_rings",
                 "brace_pitch", "brace_inset", "diagonal_run", "chord_pitch"):
        if name not in required and getattr(s, name) is not None:
            subject.error(f"rolling-frames cannot be used with {name}")
    if s.profile != "box" or s.diagonal_faces != "sides" or s.cross_section_reference != "outside":
        subject.error("rolling-frames needs an outside box section with side braces")
    if not all(_usable(getattr(s, name)) for name in required):
        return
    r, frame = s.chord_od.value / 2, s.cross_od.value / 2
    half, rise = s.width.value / 2 - r, s.height.value / 2 - r
    if not s.cross_wall.value < frame < r / math.sqrt(2):
        subject.error("cross_wall and cross_od must leave separate post and tie saddles on the chord")
    if max(s.brace_od.value, s.section_brace_od.value) >= 2 * r * math.cos(math.pi / 64):
        subject.error("both brace diameters must fit on the chord flats")
    if _usable(s.brace_wall) and 2 * s.brace_wall.value >= min(s.brace_od.value, s.section_brace_od.value):
        subject.error("brace_wall must leave a bore in both diagonals")
    if math.hypot(frame, frame + s.lower_tie_drop.value) >= r * math.cos(math.pi / 64):
        subject.error("lower_tie_drop must leave the lower rail saddle clear of the post")
    if min(s.frame_inset.value, s.far_frame_inset.value) - frame - s.gusset_plate.value <= s.fork_shank.value:
        subject.error("frame_inset must leave room for the outboard gusset beyond the shank")
    span = (s.gusset_setback.value + s.gusset_width.value) * math.sqrt(2)
    if s.gusset_setback.value < r or span >= min(half - s.lower_tie_drop.value, rise):
        subject.error("gusset_setback and gusset_width must clear the chords and adjacent plates")
    pin, spot = s.fork_pin.value / 2, s.fork_spotface.value / 2
    slot, tab = s.fork_slot.value / 2, s.tongue_thickness.value / 2
    reach, nose = s.fork_reach.value, s.fork_nose_radius.value
    if tab >= slot or not math.isclose(slot, s.fork_root_radius.value):
        subject.error("fork_slot must clear the tongue and have a semicircular root")
    bend = s.tongue_root_radius.value
    if r != s.tongue_nose_radius.value or tab + bend >= r:
        subject.error("tongue_nose_radius must equal the chord radius and leave room for the shoulder")
    offset = s.fork_crown_offset.value
    if (not 0 < slot - offset < reach - nose or not pin < spot <= reach - nose + _SLACK
            or slot + nose >= r or reach + offset >= r):
        subject.error("fork_crown_offset and fork_nose_radius must leave room for the tip and spotfaces")
    for q in (s.fork_inner_floor, s.fork_outer_floor):
        if q.value <= slot or not math.hypot(q.value, pin) < r < math.hypot(q.value, spot):
            subject.error("each fork recess floor must clear the bore and break through the curved skin")
    if pin >= s.tongue_root.value or not reach <= s.tongue_root.value + bend < s.fork_shank.value:
        subject.error("tongue_root must leave room for the fork and finish before the shank")
    if math.hypot(max(0., reach - s.tongue_root.value), max(0., tab + bend - slot)) >= bend:
        subject.error("the shoulder at tongue_root must fit between the cheeks")
    if math.hypot(tab, max(0., r - s.fork_root.value)) >= slot:
        subject.error("the tongue corners must clear the round end of the slot")
    if not r < s.fork_root.value + slot < s.fork_shank.value or s.fork_root.value <= spot:
        subject.error("fork_root must fit between the spotface and shank and clear the tongue tip")


def _check_rolling_layout(subject: _Subject, product: Product) -> tuple[float, float] | None:
    s = product.series
    spans, places, sections = product.diagonal_spans, product.cross_positions, product.section_braces
    if not spans or not product.first_diagonal or not sections or not product.first_section_brace:
        subject.error("rolling-frames needs diagonal_spans, section_braces and both initial directions")
    if not places or len(spans) != 2 * (len(places or ()) + 1):
        subject.error("cross_positions must give one complete frame between each pair of side panels")
    if any(getattr(product, name) for name in ("plan_spans", "side_offsets", "bottom_spans", "internal_frames",
                                              "section_directions", "diagonal_directions", "side_hole_diameter",
                                              "castor_tie_wall", "frame_cutback")):
        subject.error("rolling-frames needs plain saddles, alternating sides and separate castor bars")
    for name in ("castor_diameter", "castor_trail", "rolling_height"):
        if getattr(product, name) is None:
            subject.error(f"rolling-frames needs {name}")
    if not all(_usable(q) for q in (product.length, product.castor_diameter, product.castor_trail, product.rolling_height,
                                    s.width, s.height, s.chord_od, s.cross_od, s.brace_od, s.section_brace_od,
                                    s.frame_inset, s.far_frame_inset, s.castor_bar_width, s.castor_bar_height)):
        return None
    length, inset = product.length.value, s.frame_inset.value
    far = length - s.far_frame_inset.value
    chord, frame, brace = s.chord_od.value, s.cross_od.value, s.brace_od.value
    pitch, width = s.height.value - chord, s.width.value - chord
    stations = (inset, *(places or ()), far)
    if any(b - a <= frame for a, b in pairwise(stations)):
        subject.error("cross_positions must leave room for all four members of each frame")
    bounds = list(_saddle_bounds(spans, pitch, brace / 2, chord, sides=64))
    for i, (lo, hi) in enumerate(bounds):
        bay = i // 2
        if (bay + 1 >= len(stations) or lo <= stations[bay] + frame / 2 or
                hi >= stations[bay + 1] - frame / 2 or (i and lo <= bounds[i - 1][1])):
            subject.error("diagonal_spans must clear the frame posts and neighbouring saddles")
            break
    diagonal = s.section_brace_od.value
    if (any(not inset < x < far or any(abs(x - t) <= (frame + diagonal) / 2 for t in stations)
            for x in sections) or any(b - a <= diagonal for a, b in pairwise(sections))):
        subject.error("section_braces must increase and clear the transverse frames")
    _check_section_clearance(subject, product, width, pitch, brace / 2, diagonal / 2)
    wheel, trail = product.castor_diameter.value, product.castor_trail.value
    if not (math.isclose(wheel, 101.6) and math.isclose(s.castor_bar_width.value, .75 * wheel) and
            math.isclose(s.castor_bar_height.value, .5 * wheel) and math.isclose(chord, .75 * wheel)):
        subject.error("rolling-frames needs 4 inch wheels, 3 by 2 inch castor bars and 3 inch chords")
    drop = product.rolling_height.value - s.height.value
    if not .35 * wheel < trail < .45 * wheel or not 1.25 * wheel < drop < 1.35 * wheel:
        subject.error("castor_trail and rolling_height must fit the wheel in its swivel fork")
    bars = sorted({x for x, y, yaw in product.castors})
    if len(bars) != 2 or len(product.castors) != 4:
        subject.error("rolling-frames needs four castors on two bars")
        return None
    if bars[0] <= inset + wheel or bars[1] >= far - wheel or bars[1] - bars[0] <= 2 * wheel:
        subject.error("castor wheels must clear each other and both end frames")
    for x in bars:
        pair = sorted((y, yaw) for u, y, yaw in product.castors if u == x)
        if (len(pair) != 2 or not pair[0][0] < 0 < pair[1][0] or
                any(yaw != 180 or abs(y) <= 52.5 or abs(y) + wheel / 2 > (width - chord) / 2
                    for y, yaw in pair)):
            subject.error("castors must sit on opposite sides, clear the chords and trail towards the tongues")
        if any(abs(x - t) <= (wheel + frame) / 2 for t in (*stations, *sections)):
            subject.error("castor bars must clear all frames and section_braces")
    return inset, far


def _check_cable_sizes(subject: _Subject, series: Series, radius: float, half: float, rise: float) -> None:
    """An open ladder with square rails, diagonal supports and two relieved locators."""
    # Each opening occupies a panel extending seven radii from the
    # centre. Leave one more radius to seat the end rail on the chord.
    if half <= 8 * radius:
        subject.error("width must leave room for the cable ladder access panels")
    if series.cross_wall.value >= .3125 * radius:
        subject.error("cross_wall must clear the access openings in the end rails")
    if series.support_width.value > min(2 * radius, series.castor_bar_width.value):
        subject.error("support_width must fit on the rails and castor bars")
    if series.castor_bar_width.value < 2 * radius or series.locator_width.value > 2 * radius:
        subject.error("castor_bar_width must span the rail width and locator_width must fit under it")
    thick = series.support_thickness.value
    if thick >= 2 * radius or 2 * series.cross_wall.value >= thick:
        subject.error("support_thickness must fit the chord and leave room for two walls")
    run = series.support_run.value
    if rise <= 2 * radius or not 2 * radius < run < half - thick:
        subject.error("support_run must clear the side and stop short of the centre of the ladder")
    if not 0 < series.locator_radius.value < min(half, series.locator_drop.value) - radius * .75:
        subject.error("locator_radius must leave room for the shoulder and bottom edge")
    if series.brace_od.value >= radius * math.sqrt(2):
        subject.error("brace_od must leave the transverse saddle clear")


def _check_cable_layout(subject: _Subject, product: Product) -> tuple[float, float] | None:
    s = product.series
    if not product.diagonal_spans or not product.first_diagonal or not product.cross_positions:
        subject.error("cable-ladder needs diagonal_spans, first_diagonal and cross_positions")
    if (product.side_offsets or product.section_braces or product.plan_spans or product.bottom_spans
            or product.section_directions or product.first_section_brace or product.side_hole_diameter):
        subject.error("cable-ladder has no extra plan, transverse or offset webs or chord holes")
    for name in ("castor_diameter", "castor_tie_wall", "castor_stud_height", "rolling_height", "frame_cutback"):
        if getattr(product, name) is None:
            subject.error(f"cable-ladder needs {name}")
    if not all(_usable(q) for q in (product.length, s.frame_inset, s.chord_od, s.brace_od, s.width, s.height,
                                    s.castor_bar_width, s.locator_drop, product.castor_diameter,
                                    product.castor_stud_height, product.rolling_height, product.castor_tie_wall)):
        return None
    length, inset = product.length.value, s.frame_inset.value
    chord = s.chord_od.value
    half = (s.width.value - chord) / 2
    wheel = product.castor_diameter.value
    drop = product.rolling_height.value - s.height.value
    bar = s.castor_bar_width.value
    if not 1.22 * wheel < drop < 1.4 * wheel or drop <= s.locator_drop.value:
        subject.error("rolling_height must clear the locator and fit the swivel above the wheel")
    if 2 * product.castor_tie_wall.value >= chord:
        subject.error("castor_tie_wall must leave an opening in the bar")
    if not .06 * wheel <= product.castor_stud_height.value <= .1 * wheel:
        subject.error("castor_stud_height must fit the nut and washer")
    if not math.isclose(chord, wheel / 2) or not math.isclose(bar, .75 * wheel):
        subject.error("castor_diameter needs a bar three quarters as wide and half as high")
    bars = sorted({x for x, y, yaw in product.castors})
    if len(bars) != 2 or len(product.castors) != 4:
        subject.error("give two castors on each of two bars")
        return None
    for x in bars:
        pair = sorted((y, yaw) for u, y, yaw in product.castors if u == x)
        if len(pair) != 2 or not math.isclose(pair[0][0], -pair[1][0]):
            subject.error("castors need opposite pivot positions at each bar")
            continue
        for y, yaw in pair:
            if (abs(yaw) != 90 or abs(y) + .5 * wheel > half - chord / 2 or
                    abs(y) <= .9 * wheel or abs(y + math.copysign(.390625 * wheel, yaw)) > half + chord / 2 - wheel / 2):
                subject.error("castors must face across the truss and fit between the sides")
    rails = [(x, chord / 2) for x in (inset, *(product.cross_positions or ()), length - inset)]
    rails.extend((x, max(bar / 2, .4 * wheel)) for x in bars)
    if (not inset < bars[0] < bars[1] < length - inset or
            any(b - a <= u + v for (a, u), (b, v) in pairwise(sorted(rails)))):
        subject.error("castor bars and cross_positions must clear the end posts and one another")
    inner = product.internal_frames
    if (tuple(sorted(set(inner))) != inner or not set(bars).issubset(inner)
            or not set(inner).issubset((*bars, *(product.cross_positions or ())))):
        subject.error("internal_frames must increase and sit on both castor bars and any supported rails")
    pitch = s.height.value - chord
    if pitch > 0:
        bounds = _saddle_bounds(product.diagonal_spans, pitch, s.brace_od.value / 2, chord, sides=64)
        edge = inset + chord / 2
        if any(a <= edge or b >= length - edge for a, b in bounds):
            subject.error("diagonal_spans must clear the cable ladder posts")
        if any(left[1] >= right[0] for left, right in pairwise(bounds)):
            subject.error("diagonal_spans must leave adjacent saddles apart")
    return inset, length - inset


def _check_castors(subject: _Subject, product: Product, series: Series,
                   frames: tuple[float, float] | None) -> set[float]:
    """Check a rolling section and return the stations of its full-width bottom ties."""
    wheels, diameter, height = product.castors, product.castor_diameter, product.rolling_height
    if not wheels and diameter is None and height is None:
        if product.bottom_spans or (product.internal_frames and series.cross_tubes != "crossed-ends"):
            subject.error("bottom_spans and internal_frames need castors except for internal X frames on crossed-ends")
        return set()
    if not wheels or diameter is None or height is None:
        subject.error("give castors, castor_diameter and rolling_height together")
        return set()
    if not diameter.estimated:
        subject.error("castor_diameter must be estimated")
    if product.frame_cutback is None:
        subject.error("castors need frame_cutback")
    if (series.receiver_rings is None or series.corner_gusset_leg is None or series.cross_od is None or
            series.plan_brace_od is None or not product.top_spans):
        subject.error("castors need a gusseted receiver box with cross_od, plan_brace_od and top_spans")
        return set()
    if product.bottom_spans:
        if len(product.bottom_spans) != product.brace_panels:
            subject.error("bottom_spans must have as many pairs as brace_panels")
        if product.bottom_spans == product.top_spans:
            subject.error("omit bottom_spans when the bottom follows top_spans")
        _check_span_positions(subject, "bottom_spans", product.bottom_spans, frames, product.length)
    if not all(math.isfinite(v) for wheel in wheels for v in wheel):
        subject.error("give finite castor positions and yaw angles")
        return set()
    if any(abs(yaw) > 180 for _, _, yaw in wheels):
        subject.error("castor yaw must lie between -180 and 180 degrees")
    sizes = (diameter, height, product.length, series.width, series.height, series.receiver_od,
             series.chord_od, series.cross_od, series.brace_od, series.plan_brace_od)
    if not frames or not all(_usable(q) for q in sizes):
        return set()
    width, body = (v * 1000 for v in section_outside(series))
    d, chord, arm = diameter.value, series.chord_od.value / 2, series.cross_od.value / 2
    # An enlarged collar raises the top without moving the lower chord grid.
    outer = max(chord, series.receiver_od.value / 2)
    drop = (castor.AXLE_DROP + 0.5) * d
    expected = body - 2 * chord + outer + drop
    if abs(expected - height.value) > 1000 * SIZE_TOLERANCE_M + _SLACK:
        subject.error("rolling_height must agree with the overall height including the wheels within 1 mm")
    if not castor.BOSS_RADIUS * d < arm < castor.BOSS_TOP * d:
        subject.error("cross_od must fit the castor mounting boss")
    if chord <= arm:
        subject.error("the chord radius must exceed the arm radius")
    if outer >= drop:
        subject.error("the lower chords and receiver collars must clear the floor")
    if body - 2 * chord <= castor.STEM_TOP * d + arm:
        subject.error("castor stems must fit below the upper bracing")
    inner = product.internal_frames
    if any(not frames[0] < x < frames[1] for x in inner):
        subject.error("internal_frames must lie between the end frames")
    stations = (frames[0], *inner, frames[1])
    if any(a >= b for a, b in pairwise(stations)):
        subject.error("internal_frames must be strictly increasing")
    elif any(b - a <= 2 * arm for a, b in pairwise(stations)):
        subject.error("internal_frames must leave room for each frame")
    ties = set()
    reach = castor.REACH * d
    for (x, y, _), (u, v, _) in combinations(wheels, 2):
        if x == u:
            if y != -v:
                subject.error("castors at one x need matching opposite pivots")
                return set()
            ties.add(x)
        if math.hypot(x - u, y - v) <= 2 * reach:
            subject.error("castors must clear each other at the pivots and wheels")
            return set()
    half = width / 2 - chord
    # Where the turntable starts below the boss, the chord may still
    # extend sideways into its wider rim.
    depth = castor.BOSS_TOP * d
    rim = castor.TURNTABLE_RADIUS * d
    if chord > depth:
        rim += math.sqrt((chord - depth) * (chord + depth))
    for x, y, _ in wheels:
        if not frames[0] < x < frames[1] or min(x, product.length.value - x) <= reach:
            subject.error("castors must fit inside the length and between the end frames")
        if (not y or abs(y) + reach > width / 2 or half - abs(y) <= chord + castor.BOSS_RADIUS * d or
                (x not in ties and abs(y) <= castor.OVERHANG * d)):
            subject.error("castors must clear the chords, fit inside the width and leave room for their arms")
        if chord > depth and half - abs(y) <= rim:
            subject.error("each castor turntable must clear the lower chord")
        if any(abs(x - frame) <= 2 * arm for frame in stations):
            subject.error("castor supports must clear the end and internal frames")
        _check_castor_webs(subject, product, x, y, d, half, body - 2 * chord, arm, x in ties)
    for (x, y, _), (u, v, _) in combinations(wheels, 2):
        if x != u and abs(x - u) <= 2 * arm and (x in ties or u in ties or y * v > 0):
            subject.error("castor supports must clear each other")
            break
    return ties


def _check_castor_tie(subject: _Subject, product: Product, series: Series, ties: set[float]) -> None:
    """A hollow tie has to meet both mounting bosses and open at the flat chord cuts."""
    wall = product.castor_tie_wall
    if not wall.estimated:
        subject.error("castor_tie_wall must be estimated")
    if not ties:
        subject.error("castor_tie_wall needs opposite castors at the same x")
        return
    sizes = (wall, product.castor_diameter, product.frame_cutback, series.chord_od, series.cross_od)
    if not all(_usable(q) for q in sizes):
        return
    diameter = product.castor_diameter.value
    inner = series.cross_od.value / 2 - wall.value
    # Enclose the boss but keep the tube bore inside the stem edge at the flat.
    limit = math.hypot(castor.BOSS_FLAT, castor.STEM_RADIUS) * diameter
    if not castor.BOSS_RADIUS * diameter + _SLACK < inner < limit - _SLACK:
        subject.error("castor_tie_wall must leave room for the mounting boss")
        return
    chord, cut = series.chord_od.value / 2, product.frame_cutback.value
    if cut < chord and inner <= math.sqrt((chord - cut) * (chord + cut)) + 0.01:
        subject.error("castor_tie_wall must leave an opening at the chord exceeding 0.01 mm")


def _axis_distance(x: float, y: float, a: float, b: float, low: float, high: float) -> float:
    """Distance from a point to a brace axis between (a, low) and (b, high)."""
    dx, dy = b - a, high - low
    length = math.hypot(dx, dy)
    if not length:
        return math.hypot(x - a, y - low)
    dx, dy = dx / length, dy / length
    t = min(length, max(0, (x - a) * dx + (y - low) * dy))
    return math.hypot(x - a - t * dx, y - low - t * dy)


def _check_castor_webs(subject: _Subject, product: Product, x: float, y: float, diameter: float,
                       half: float, rise: float, arm: float, tie: bool) -> None:
    """A short arm can share the axial range of a bottom diagonal on the far side."""
    for i, (a, b) in enumerate(product.diagonal_spans):
        if (i % 2 == 0) != (product.first_diagonal == "up"):
            a, b = b, a
        if _axis_distance(x, 0, a, b, 0, rise) <= arm + product.series.brace_od.value / 2:
            subject.error("castor supports must clear the side diagonals")
            break
    if tie:
        return  # Full-width ties are checked against the cut ends below.
    tip = y - math.copysign(castor.OVERHANG * diameter, y)
    edge = math.copysign(half, y)
    for i, (a, b) in enumerate(product.bottom_spans or product.top_spans):
        start = -half if (i % 2 == 0) == (product.first_top_diagonal == "up") else half
        # A brace runs across the whole width. It either crosses this
        # arm or comes closest at the arm tip or the chord centreline.
        crosses = a < x < b and min(tip, edge) <= start * (1 - 2 * (x - a) / (b - a)) <= max(tip, edge)
        gap = min(_axis_distance(x, end, a, b, start, -start) for end in (tip, edge))
        if crosses or gap <= arm + product.series.plan_brace_od.value / 2:
            subject.error("castor arms must clear the bottom diagonals")
            break


def _check_plan_clearance(subject: _Subject, product: Product, series: Series,
                          frames: tuple[float, float] | None, ties: set[float]) -> None:
    """Check both pairs of faces between the two end frames."""
    if product.section_braces:
        subject.error("plan_brace_od cannot be used with section_braces")
    tube = series.cross_od or series.brace_od
    if not frames or not all(_usable(q) for q in (tube, series.plan_brace_od, series.brace_od, series.chord_od,
                                                 series.width, series.height)):
        return
    width, height = section_outside(series)
    for field, diameter, outside in (("diagonal_spans", series.brace_od, height),
                                     ("top_spans", series.plan_brace_od, width),
                                     ("bottom_spans", series.plan_brace_od, width)):
        spans = getattr(product, field)
        stations = product.internal_frames
        if field == "bottom_spans":
            if not spans and not ties:
                continue
            spans = spans or product.top_spans
            stations = (*stations, *ties)
        pitch = outside * 1000 - series.chord_od.value
        bounds = _saddle_bounds(spans, pitch, diameter.value / 2, series.chord_od.value)
        obstacles = [(x - tube.value / 2, x + tube.value / 2) for x in stations]
        start = frames[0] + tube.value / 2
        for a, b in sorted([*bounds, *obstacles]):
            if a < start - _SLACK or b > frames[1] - tube.value / 2 + _SLACK:
                subject.error(f"{field} must keep the diagonal saddles clear of each other, frame tubes and ties")
                break
            start = b


def _check_rail_layout(subject: _Subject, product: Product, series: Series,
                       frames: tuple[float, float] | None) -> None:
    """Side and top zigzags with independent rail positions."""
    top = series.cross_tubes == "top-ladder"
    _check_face_spans(subject, product, frames, "top ladder rungs" if top else "bottom rails")
    if top:
        _check_top_ladder(subject, product, series, frames)
        return
    ladder = series.cross_tubes == "ladder"
    if len(product.section_directions) < 2:
        subject.error("bottom rails need section_directions for both end frames")
    sections = product.section_braces
    if frames and (len(sections) < 2 or (not ladder and len(sections) != 2) or
                   abs(sections[0] - frames[0]) > _SLACK or abs(sections[-1] - frames[1]) > _SLACK):
        subject.error("bottom rails need section_braces at the two end frames")
    places, tube = product.cross_positions, series.cross_od
    if ladder:
        if not places or len(places) < 2:
            subject.error("the ladder needs cross_positions including both end rungs")
            return
    elif not places or len(places) - 1 != product.brace_panels:
        subject.error("bottom rails need one more cross_positions entry than brace_panels")
        return
    if not frames or not all(_usable(q) for q in (tube, series.brace_od, series.receiver_length, product.length)):
        return
    if any(b - a < tube.value - _SLACK for a, b in pairwise(places)):
        subject.error("cross_positions must leave room for each bottom rail")
    if min(places[0], product.length.value - places[-1]) < series.receiver_length.value + tube.value / 2 - _SLACK:
        subject.error("cross_positions must keep the bottom rails clear of the receivers")
    if ladder:
        if abs(places[0] - frames[0]) > _SLACK or abs(places[-1] - frames[1]) > _SLACK:
            subject.error("ladder cross_positions must start and end at the frame centres")
        if any(b - a < series.brace_od.value - _SLACK for a, b in pairwise(sections)):
            subject.error("section_braces must leave room for each brace")
        # Only a coincident rung receives a second saddle on the brace.
        gap = (tube.value + series.brace_od.value) / 2
        if any(_SLACK < abs(x - rung) < gap - _SLACK for x in sections[1:-1] for rung in places):
            subject.error("internal section_braces must coincide with a ladder rung or clear it")
        return
    # A projected end may pass a rail axis. Compare the centres of the
    # measured spans to the bays so adjacent diagonals can overlap.
    for name in ("diagonal_spans", "top_spans"):
        bays = zip(pairwise(places), getattr(product, name))
        if any(not left < (a + b) / 2 < right for (left, right), (a, b) in bays):
            subject.error(f"{name} needs one diagonal midpoint in each bay between bottom rails")
    # On equal cylinders the lower saddle follows a 45 degree line.
    # The nearest part of the post is a radius away from that line.
    if min(places[0] - frames[0], frames[1] - places[-1]) < series.brace_od.value / math.sqrt(2) - _SLACK:
        subject.error("cross_positions must keep the bottom rails inside and clear of the frame posts")


def _check_top_ladder(subject: _Subject, product: Product, series: Series,
                      frames: tuple[float, float] | None) -> None:
    """One diagonal on every face between consecutive top rungs."""
    if product.section_braces:
        subject.error("top-ladder cannot be used with section_braces")
    rungs = product.cross_positions
    if not rungs or len(rungs) < 2 or len(rungs) - 1 != product.brace_panels:
        subject.error("top-ladder needs one more cross_positions entry than brace_panels")
        return
    if frames and (rungs[0] < frames[0] - _SLACK or rungs[-1] > frames[1] + _SLACK):
        subject.error("top-ladder cross_positions must lie between the end frames")
    for field in ("diagonal_spans", "top_spans"):
        bays = zip(pairwise(rungs), getattr(product, field))
        if any(not left < a < b < right for (left, right), (a, b) in bays):
            subject.error(f"{field} needs one span inside each pair of top rungs")
    if not all(_usable(q) for q in (product.length, series.receiver_length, series.cross_od, series.brace_od,
                                    series.chord_od, series.width, series.height)):
        return
    rung, brace = series.cross_od.value / 2, series.brace_od.value / 2
    if min(rungs[0], product.length.value - rungs[-1]) < series.receiver_length.value + rung - _SLACK:
        subject.error("top-ladder cross_positions must keep both end rungs clear of the receivers")
    # On the top face the rungs and diagonals share the same plane. Bound
    # the diagonal's axial extent after its saddle cut at each chord.
    pitch = section_outside(series)[0] * 1000 - series.chord_od.value
    bounds = _saddle_bounds(product.top_spans, pitch, brace, series.chord_od.value)
    for (left, right), (a, b) in zip(pairwise(rungs), bounds):
        if min(a - left, right - b) < rung - _SLACK:
            subject.error("top_spans must leave the diagonal saddles clear of the top rungs")
            break


def _check_independent_corner_ties(subject: _Subject, product: Product) -> tuple[float, float] | None:
    """Full-size transverse ties between two round end frames, without intermediate posts."""
    series = product.series
    spans, sections = product.diagonal_spans, product.section_braces
    if product.cross_positions is None:
        subject.error("independent ties on corner plates need cross_positions")
    ties = product.cross_positions or ()
    faces = product.cross_faces or ("both",) * len(ties)
    if len(faces) != len(ties):
        subject.error("cross_faces needs one face per cross_positions entry")
    if any(face not in ("top", "bottom", "both") for face in faces):
        subject.error("cross_faces must contain only 'top', 'bottom' or 'both'")
    if not spans or not product.first_diagonal:
        subject.error("independent ties on corner plates need diagonal_spans and first_diagonal")
    if not sections or not product.first_section_brace:
        subject.error("independent ties on corner plates need section_braces and first_section_brace")
    if product.frame_cutback is None:
        subject.error("independent ties on corner plates need frame_cutback")
    if product.plan_spans or product.side_offsets:
        subject.error("plan_spans and side_offsets need fork_slot")
    if not all(map(_usable, (series.end_plate, series.chord_od, series.brace_od, series.width,
                             product.frame_cutback, product.length))):
        return None
    chord = series.chord_od.value
    radius = series.brace_od.value / 2
    pitch = series.width.value - (0 if series.cross_section_reference == "centres" else chord)
    start = series.end_plate.value + chord / 2
    end = product.length.value - start
    stations = (start, *ties, end)
    # Opposite faces can have different stations less than a tube diameter apart.
    top = [x for x, face in zip(ties, faces) if face != "bottom"]
    bottom = [x for x, face in zip(ties, faces) if face != "top"]
    if any(b - a <= chord + _SLACK for row in (top, bottom) for a, b in pairwise((start, *row, end))):
        subject.error("cross_positions must clear the end frames and adjacent ties on the same face")
    if (any(not start < x < end or any(abs(x - at) <= chord / 2 + radius + _SLACK for at in stations)
            for x in sections) or any(b - a <= 2 * radius + _SLACK for a, b in pairwise(sections))):
        subject.error("section_braces must increase and clear the frames and ties")
    previous = start + chord / 2
    flat = product.frame_cutback.value
    left, right = (bottom, top) if product.first_diagonal == "up" else (top, bottom)
    for (a, b), (lo, hi) in zip(spans, _saddle_bounds(spans, pitch, radius, chord, sides=120)):
        if lo <= previous + _SLACK or hi >= end - chord / 2 - _SLACK:
            subject.error("diagonal_spans must clear the end posts and adjacent saddles")
            break
        previous = hi
        # A tie reaches the side web only between its flat cut and the
        # web radius. Bound the X extent of both tubes within that strip.
        if flat < radius:
            slope = (b - a) / pitch
            depth = math.sqrt((chord / 2 * math.cos(math.pi / 120))**2 - radius**2)
            reach = (math.sqrt((chord / 2)**2 - depth**2)
                     + math.sqrt(radius**2 - flat**2) * math.hypot(1, slope))
            low, high = slope * depth - reach, slope * chord / 2 + reach
            if any(low <= x - a <= high for x in left) or any(low <= b - x <= high for x in right):
                subject.error("cross_positions must keep the ties clear of the side saddles")
                break
        left, right = right, left
    _check_section_clearance(subject, product, pitch, pitch, radius, radius)
    return start, end


def _check_alternating_frames(subject: _Subject, product: Product, series: Series) -> None:
    """Full frames on even stations with paired ties in between."""
    count, spans, places = product.brace_panels, product.diagonal_spans, product.section_braces
    if not count or count % 2:
        subject.error("alternating frames need an even brace_panels count")
    if not spans or product.first_diagonal is None:
        subject.error("alternating frames need diagonal_spans and first_diagonal")
    if not places or product.first_section_brace is None:
        subject.error("alternating frames need section_braces and first_section_brace")
    if product.frame_cutback is None:
        subject.error("alternating frames need frame_cutback")
    if not count or len(spans) != count or not all(map(_usable, (
            series.chord_od, series.brace_od, series.end_plate, series.width, series.height, product.length))):
        return
    chord = series.chord_od.value
    start = series.end_plate.value + chord / 2
    end = product.length.value - start
    if product.cross_positions is None:
        step = (end - start) / count
        stations = [start + i * step for i in range(count + 1)]
    elif len(product.cross_positions) != count - 1:
        subject.error("cross_positions must give every intermediate station on alternating frames")
        return
    else:
        stations = [start, *product.cross_positions, end]
    if any(b - a <= chord + _SLACK for a, b in pairwise(stations)):
        subject.error("alternating frames need room for each frame and the ties between frames")
        return
    width = series.width.value - chord
    rise = series.height.value - chord
    radius = series.brace_od.value / 2
    bounds = _saddle_bounds(spans, rise, radius, chord)
    for i, ((a, b), (lo, hi)) in enumerate(zip(spans, bounds)):
        left, right = stations[i:i + 2]
        if not left < a < b < right:
            subject.error("diagonal_spans needs one diagonal inside each interval between stations")
            break
        if (lo - left if i % 2 == 0 else right - hi) <= chord / 2 + _SLACK:
            subject.error("diagonal_spans must leave the saddles clear of the frame posts")
            break
        if (right - hi if i % 2 == 0 else lo - left) <= _SLACK:
            subject.error("diagonal_spans must keep adjacent saddles apart at the ties")
            break
    if (any(not start < x < end or any(abs(x - station) <= chord / 2 + radius for station in stations)
            for x in places) or any(b - a <= 2 * radius for a, b in pairwise(places))):
        subject.error("section_braces must increase and clear the frames, ties and one another")
    _check_section_clearance(subject, product, width, rise, radius, radius)


def _check_section_clearance(subject: _Subject, product: Product, width: float, rise: float,
                             side_radius: float, section_radius: float) -> None:
    if min(width, rise) <= 0:
        return
    # The axes in the section and on the side have directions (0, width, ±rise)
    # and (run, 0, ±rise). Project the station gap onto their common normal.
    for a, b in product.diagonal_spans:
        slope = (b - a) / rise
        separation = (side_radius + section_radius) * math.hypot(1., slope, (b - a) / width)
        # The closest points on the infinite axes can lie beyond a chord.
        # Between chord levels the side tube projects at most this much
        # past each endpoint along X, even before cutting the saddles.
        reach = side_radius * math.hypot(1., slope) + section_radius
        if any(a - reach <= x <= b + reach and min(abs(x - a), abs(x - b)) <= separation
               for x in product.section_braces):
            subject.error("section_braces must pass clear of the side diagonals")
            break


def _check_diagonal_spans(subject: _Subject, product: Product, frames: tuple[float, float] | None) -> None:
    """Consecutive diagonals may overlap or leave a gap, but both ends advance along the truss."""
    spans, series = product.diagonal_spans, product.series
    paired = series.diagonal_faces == "sides" and product.cross_positions is not None
    measured = series.plan_brace_od is not None and series.receiver_rings is not None
    if (series.diagonal_faces not in ("all-rotated", "sides-and-top") and not paired and
            series.cross_tubes not in ("top-ladder", "alternating-frames", "crossed-ends") and not measured):
        subject.error('diagonal_spans needs "all-rotated", "sides-and-top", "sides" with cross_positions, '
                      '"top-ladder", "alternating-frames", "crossed-ends" or plan_brace_od with receivers')
    if product.brace_panels is None:
        subject.error("diagonal_spans needs brace_panels")
    elif len(spans) != product.brace_panels:
        subject.error("diagonal_spans must have as many pairs as brace_panels")
    if not (product.notes or "").strip():
        detail = " and the joining orientation" if series.cross_tubes == "alternating-frames" else ""
        subject.error(f"diagonal_spans needs notes that say how the positions{detail} were estimated")
    for name, value in (("panel_nodes", product.panel_nodes), ("diagonal_run", series.diagonal_run),
                        ("brace_verticals", series.brace_verticals), ("brace_inset", series.brace_inset)):
        if value:
            subject.error(f"diagonal_spans cannot be used with {name}")
    if series.cross_tubes == "crossed-ends" and product.first_diagonal == "crossed":
        # These diagonals occupy the same bay. Their projected runs can
        # differ, but both pass through its centre and need a clear mitre.
        if len(spans) != 2 or product.internal_frames:
            subject.error("crossed faces require two diagonal_spans and no internal_frames")
        if not all(_usable(q) for q in (product.length, series.fork_shank, series.frame_inset,
                                         series.cross_od, series.brace_od, series.chord_od, series.width)):
            return
        length = product.length.value
        pitch = series.width.value - (series.chord_od.value if series.cross_section_reference == "outside" else 0.)
        for a, b in spans:
            if not (series.fork_shank.value <= a < b and abs(a + b - length) <= _SLACK):
                subject.error("crossed diagonal_spans must be centred between the shanks")
            elif (min(pitch, b - a) <= 3 * max(series.brace_od.value, series.chord_od.value / 2) or
                  a + (b - a) / 3 <= series.frame_inset.value + series.cross_od.value / 2):
                subject.error("crossed diagonal_spans must leave room for the mitre and end frames")
    else:
        _check_span_positions(subject, "diagonal_spans", spans, frames, product.length)


def _check_opposite_spans(subject: _Subject, product: Product, series: Series,
                          frames: tuple[float, float] | None) -> None:
    """The bottom and +Y faces follow the same panels, with their own endpoints."""
    if series.diagonal_faces not in ("all", "all-rotated"):
        subject.error('opposite_spans needs diagonal_faces = "all" or "all-rotated"')
    if series.frame_inset is None:
        subject.error("opposite_spans needs frame_inset")
    if not product.panel_nodes:
        subject.error("opposite_spans needs panel_nodes")
    elif len(product.opposite_spans) != len(product.panel_nodes) - 1:
        subject.error("opposite_spans needs one pair per panel")
    for name, value in (("panel_run", product.panel_run), ("diagonal_run", series.diagonal_run),
                        ("bend_radius", product.bend_radius), ("brace_verticals", series.brace_verticals)):
        if value:
            subject.error(f"opposite_spans cannot be used with {name}")
    _check_span_positions(subject, "opposite_spans", product.opposite_spans, frames, product.length)


def _check_span_positions(subject: _Subject, field: str, spans: tuple[tuple[float, float], ...],
                          frames: tuple[float, float] | None, length: Quantity | None) -> None:
    if not all(0 < a < b and math.isfinite(b) for a, b in spans):
        subject.error(f"{field} needs finite positive positions with the start before the end")
    elif not all(a < c and b < d for (a, b), (c, d) in pairwise(spans)):
        subject.error(f"{field} must have strictly increasing starts and ends")
    elif frames is not None:
        if spans[0][0] < frames[0] - _SLACK or spans[-1][1] > frames[1] + _SLACK:
            subject.error(f"{field} must lie between the end frames")
    elif _usable(length) and spans[-1][1] >= length.value:
        subject.error(f"{field} must lie inside the length")


def _check_panel_run(subject: _Subject, product: Product, frames: tuple[float, float] | None) -> None:
    """The centred diagonals may cross panel boundaries but must fit between the end frames."""
    run, nodes, offset = product.panel_run, product.panel_nodes, product.opposed_panel_offset
    if product.series.frame_every is not None:
        subject.error("panel_run is not used with frame_every")
        return
    if offset is not None:
        if product.series.diagonal_faces != "all-opposed":
            subject.error('opposed_panel_offset needs diagonal_faces = "all-opposed"')
        if not math.isfinite(offset):
            subject.error("opposed_panel_offset must be a finite number")
            offset = None
        if run is None:
            subject.error("opposed_panel_offset needs panel_run")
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
    # Only the bottom and +Y face move, so keep the extremes of both pairs.
    field = "panel_run"
    if offset is not None:
        start += min(0, offset)
        end += max(0, offset)
        field = "panel_run with opposed_panel_offset"
    if frames is not None:
        if start < frames[0] - _SLACK or end > frames[1] + _SLACK:
            subject.error(f"{field} must lie between the end frames")
    elif _usable(product.length) and (start < -_SLACK or end > product.length.value + _SLACK):
        subject.error(f"{field} extends past the end of the straight")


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
    for name in ("diagonal_spans", "cross_positions", "frame_centres", "internal_frames"):
        # An empty list of cross_positions says that there are no ties.
        if getattr(product, name) or (name == "cross_positions" and product.cross_positions is not None):
            subject.error(f"{name} is not used with frame_every")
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
            if series.chord_pitch is not None:
                read += (series.chord_pitch, series.chord_od)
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
        setback = series.end_frame_setback.value if _usable(series.end_frame_setback) else 0.0
        above = max(0.0, chord.value / 2 - width.value - setback)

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
        insert = product.series.end_insert_depth
        if _usable(insert) and _usable(product.length) and 2 * insert.value >= product.length.value:
            subject.error("end_insert_depth must be less than half the length")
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
    if quantity.per_length is not None and not (field == "weight" and quantity.estimated):
        subject.error(f"{field}: per_length is only for an estimated weight")
    if quantity.source and quantity.source not in series.sources:
        subject.error(f"{field} names a source that does not exist: {quantity.source!r}")
    _check_published(subject, field, quantity)
    _check_published_alt(subject, field, quantity)


def _check_estimated_weight(subject: _Subject, product: Product) -> None:
    """A weight may be estimated by one sum only: the maker's weight per length times the length."""
    weight, length = product.weight, product.length
    if weight is None or not weight.estimated:
        return
    for key in ("source", "page"):
        if not getattr(weight, key):
            subject.error(f"weight is estimated and lacks {key}")
    if product.kind != "straight" or length is None:
        subject.error("weight may be estimated only on a straight with a length")
    text = weight.per_length
    if text is None:
        subject.error("weight may be estimated only from the maker's weight per length, given as per_length")
        return
    try:
        per_mm = weight_per_length(text)
    except (ValueError, OverflowError):
        subject.error(f"weight: cannot read the figure {text!r}")
        return
    if length is None or not _is_size(length.value):
        return
    expected = per_mm * length.value
    if not _is_size(expected):
        subject.error(f"weight: {text!r} times the length is not a weight above zero")
    elif _is_size(weight.value) and not abs(expected - weight.value) <= _TOLERANCE["kg"] + _SLACK:
        subject.error(f"weight: {weight.value:g} kg is not {text} times the length, which is {expected:.3f} kg")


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
    if fact in INSERT_CAP_SIZES and isinstance(owner, Product):
        return getattr(owner, fact) is not None or getattr(owner.series, fact) is not None
    value = getattr(owner, fact)
    if fact == "cross_positions":
        return value is not None
    if fact == "size":
        return len(value or {}) == len(_AXES)
    return value not in (None, "", (), {})


def _check_listed_of_series(subject: _Subject, series: Series, products: list[Product]) -> None:
    """A series lists its own facts, and facts of its products that none of them records."""
    for name in series.not_published or ():
        if name not in _SERIES_FACTS and name not in _PRODUCT_FACTS:
            subject.error(f"not_published names an unknown fact: {name}")
            continue
        on_series = name in _SERIES_FACTS and _records(series, name)
        on_product = name in _PRODUCT_FACTS and any(_records(product, name) for product in products)
        _check_absent(subject, name, on_series or on_product)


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
