"""The properties every placed object carries: their names, meaning and readers.

The library writes them and the add-on reads them. The add-on carries an exact
copy of this file, so it imports only the standard library. A released property
name never changes.
"""

import json
import math
from dataclasses import fields
from typing import TYPE_CHECKING

if TYPE_CHECKING:
    from bsd_library.geometry import Generated
    from bsd_library.model import Product, Series

INDEX_FILENAME = "bsd_index.json"
INDEX_SCHEMA = 1
# Insert cap sizes shared by a series or given per straight.
INSERT_CAP_SIZES = ("insert_cap_offset", "insert_cap_diameter")
SOCKET_SIZES = ("leg_inset", "leg_radius", "leg_plate", "leg_hole", "leg_hole_pitch")
CAPTURE_SIZES = ("leg_height", "capture_reach", "capture_clip", "capture_tab", "gusset_wall", "tie_hole")
VIDEO_SIZES = ("gusset_inner", "gusset_outer", "tie_pitch")
SQUARE_SIZES = ("fork_od", "chord_corner", "gusset_run", "bumper_width", "bumper_height",
                "bumper_depth", "bumper_bevel", "bumper_neck", "bumper_notch", "bumper_outer",
                "bumper_inner", "bumper_hole", "bumper_recess", "rail_hole", "rail_pitch",
                "tie_offset", "tie_shift", "post_hole", "post_offset", "end_hole", "end_offset")
SOCKET_LAYOUT = ("leg_bore", "leg_front", "leg_rear")
SIDE_HOLE_SIZES = ("side_hole_diameter", "side_hole_inset", "side_hole_pitch",
                   "side_hole_last_pitch", "side_hole_bore")
INSERT_PIN_SIZES = ("insert_pin_hole", "insert_pin_shank")
CORNER_PLATE_SIZES = ("corner_plate_offset", "corner_plate_radius", "corner_plate_gap")
PLATE_EDGE_SIZES = ("plate_corner_cut", "plate_edge_radius", "bolt_edge_radius", "bolt_edge_bevel", "plate_return_radius")
PLATE_FITTING_SIZES = ("end_plate_inset", "bolt_hole")
# The product fields that only the other kind has.
OTHER_KIND_FIELDS = {"straight": ("ways", "size", "extent", "through", "side_braces"),
                     "junction": ("length", "brace_panels", "panel_nodes", "top_panel_nodes", "panel_run",
                                  "opposed_panel_offset", "opposite_spans", "diagonal_spans", "top_spans",
                                  "bottom_spans", "internal_frames", "castors", "castor_diameter",
                                  "castor_tie_wall", "castor_stud_height", "castor_trail", "rolling_height", "frame_cutback", "second_section_brace_od", "omit_gussets", *SOCKET_LAYOUT, *PLATE_EDGE_SIZES,
                                  *CORNER_PLATE_SIZES, "plan_spans", "side_offsets",
                                  "diagonal_directions", "cross_positions", "cross_faces", "rail_starts", "rail_counts",
                                  "diagonal_cut", "first_diagonal", "first_top_diagonal",
                                  "frame_centres", "section_braces", "first_section_brace",
                                  "section_directions", "end_fitting", *INSERT_CAP_SIZES, "insert_cap_layout",
                                  "insert_cap_inner_diameter", "insert_cap_slot_angle", "insert_cap_bevel_angle",
                                  *INSERT_PIN_SIZES, *SIDE_HOLE_SIZES, "bend_radius", "end_bend")}
# The series quantities that only one kind of product uses, and that kind.
CHAMFERED_END_SIZES = ("end_plate_inset", "end_plate_height", "end_plate_chamfer", "end_plate_return",
                       "end_frame_depth", "end_frame_width")
# What a series with chamfered plates says of its blocks alone, where they differ from its straights.
BLOCK_SIZES = ("block_frame_depth", "block_frame_width", "block_end_chamfer")
SLOPED_FRAME_SIZES = ("end_frame_wall", "end_frame_cut")
FORK_SIZES = ("fork_slot", "tongue_thickness", "fork_reach", "fork_nose_radius", "fork_root",
              "fork_root_radius", "fork_pin", "fork_spotface", "fork_fillet", "fork_outer_floor",
              "fork_inner_floor", "fork_shank")
CORNER_FOOT_SIZES = ("backbone_od", "backbone_wall", "stack_offset", "stack_counterbore",
                     "stack_counterbore_depth")
THROUGH_FOOT_SIZES = ("stack_block_hole", "stack_saddle_drop")
FORK_FRAME_SIZES = ("tongue_root", "tongue_root_radius", "tongue_nose_radius", "gusset_setback",
                    "gusset_width", "gusset_plate")
STACK_SIZES = (*FORK_FRAME_SIZES, "stack_inset", "stack_width", "stack_depth", "stack_plate", "stack_bevel",
               "stack_lip", "stack_foot", "stack_hole_pitch", "stack_hole", "stack_countersink",
               "stack_sink_depth", "stack_hole_shift", *CORNER_FOOT_SIZES, *THROUGH_FOOT_SIZES,
               "backbone_rise", "backbone_inset")
PLAN_BRACE_SIZES = ("plan_brace_od", "plan_brace_wall")
GUSSET_SIZES = ("corner_gusset_leg", "corner_gusset_thickness")
SPIGOT_SIZES = ("tongue_reach", "fork_outer_radius")
ROLLING_SIZES = ("castor_bar_height", "fork_crown_offset", "far_frame_inset", "lower_tie_drop")
CABLE_SIZES = ("castor_bar_width", "support_width", "support_thickness", "support_run",
               "locator_width", "locator_drop", "locator_radius")
FRAME_PLATE_SIZES = ("frame_plate_thickness", "frame_plate_size", "frame_opening_width", "frame_opening_height",
                     "frame_corner_radius")
END_INSERT_SIZES = ("end_insert_bore", "end_insert_depth", "end_insert_lip", "end_insert_clearance")
RECEIVER_SIZES = ("receiver_length", "receiver_od", "receiver_bore", "pin_offset", "pin_hole", "pin_exit")
BAY_SIZES = ("bay_top_od", "bay_bottom_od", "diagonal_foot")
RECEIVER_PROFILES = ("receiver_outer_profile", "receiver_inner_profile")
END_FITTING_SIZES = ("frame_inset", "chord_wall", *RECEIVER_SIZES)
ONE_KIND_QUANTITIES = dict.fromkeys(("brace_pitch", "cross_od", "diagonal_run", "brace_inset", *BAY_SIZES, "frame_inset", "chord_pitch",
                                     "frame_post_inset", "section_brace_span", "cross_wall", "lower_tie_od", "upper_tie_od", "intermediate_post_od", "section_brace_od",
                                     "centre_frame_setback", "section_brace_rise", "frame_edge_radius", *FRAME_PLATE_SIZES, *GUSSET_SIZES, *CABLE_SIZES, *ROLLING_SIZES, *SPIGOT_SIZES, *SOCKET_SIZES, *CAPTURE_SIZES, *VIDEO_SIZES, *SQUARE_SIZES,
                                     *CHAMFERED_END_SIZES, "end_plate_return_height", "end_frame_setback", *SLOPED_FRAME_SIZES, *END_INSERT_SIZES,
                                     "bolt_centres_vertical", *RECEIVER_SIZES, *INSERT_CAP_SIZES,
                                     *FORK_SIZES, *STACK_SIZES, *PLAN_BRACE_SIZES), "straight") | dict.fromkeys(BLOCK_SIZES, "junction")
ONE_KIND_SERIES_FIELDS = {**ONE_KIND_QUANTITIES, "cross_tubes": "straight", "end_frame_alignment": "straight",
                          "receiver_rings": "straight", "pin_layout": "straight",
                          **dict.fromkeys(RECEIVER_PROFILES, "straight")}
# The properties a user may change on a placed object.
USER_KEYS = ("bsd_finish", "bsd_detail")
KEYS = (
    "bsd_id",
    "bsd_name",
    "bsd_brand",
    "bsd_series",
    "bsd_category",
    "bsd_kind",
    "bsd_status",
    "bsd_rev",
    "bsd_weight_kg",
    "bsd_power_w",
    "bsd_length_mm",
    "bsd_width_mm",
    "bsd_height_mm",
    "bsd_finish",
    "bsd_finishes",
    "bsd_part_numbers",
    "bsd_estimated",
    "bsd_not_published",
    "bsd_not_recorded",
    "bsd_connection_maker",
    "bsd_connection_system",
    "bsd_connection_system_published",
    "bsd_joint_hardware",
    "bsd_connections",
    "bsd_symbol",
    "bsd_detail",
    "bsd_sources",
    "bsd_load_doc",
    "bsd_library_version",
)


def build_props(product: "Product", gen: "Generated", library_version: str) -> dict[str, str | int | float]:
    """The properties of the object for `product`, whose model is `gen`.

    A value the record lacks is left out; a list is always there.
    """
    series = product.series
    finishes = (product.finish,) if product.finish is not None else series.finishes
    # Rounded to a micrometre, so that no floating-point noise is stored.
    length, width, height = (round((hi - lo) * 1000, 3) for lo, hi in zip(gen.expected_lo, gen.expected_hi))
    connections = [{"name": c.name, "pos": c.pos, "dir": c.dir, "up": c.up, "turns": c.turns}
                   for c in gen.connections]
    # Every source of the series, because a fact without a figure names none. By key, so that their order in the
    # file does not show.
    sources = [
        {"title": s.title, "edition": s.edition, "url": s.url, "access": s.access, "retrieved": s.retrieved}
        for _, s in sorted(series.sources.items())
    ]
    load_document = None
    if series.load_source is not None:
        source = series.sources[series.load_source]
        load_document = json.dumps(
            {"title": source.title, "edition": source.edition, "page": series.load_page or "", "url": source.url}
        )

    values = {
        "bsd_id": product.id,
        "bsd_name": product.name,
        "bsd_brand": series.brand,
        "bsd_series": series.name,
        "bsd_category": series.category,
        "bsd_kind": product.kind,
        "bsd_status": product.status,
        "bsd_rev": product.rev,
        "bsd_weight_kg": None if product.weight is None else product.weight.value,
        "bsd_power_w": None if product.power is None else product.power.value,
        "bsd_length_mm": length,
        "bsd_width_mm": width,
        "bsd_height_mm": height,
        "bsd_finish": finishes[0] if finishes else None,
        "bsd_finishes": json.dumps(finishes),
        "bsd_part_numbers": json.dumps(product.part_numbers),
        "bsd_estimated": json.dumps(sorted(estimated_quantities(product) | set(gen.estimated))),
        "bsd_not_published": json.dumps(not_published_names(product)),
        "bsd_not_recorded": json.dumps(not_recorded_names(product)),
        "bsd_connection_maker": series.brand_id,
        "bsd_connection_system": series.connection_system,
        "bsd_connection_system_published": series.connection_system_published,
        "bsd_joint_hardware": series.joint_hardware,
        "bsd_connections": json.dumps(connections),
        "bsd_symbol": json.dumps({"unit": "m", "polylines": gen.symbol}),
        "bsd_detail": "standard",
        "bsd_sources": json.dumps(sources),
        "bsd_load_doc": load_document,
        "bsd_library_version": library_version,
    }
    return {key: value for key, value in values.items() if value is not None and value != ""}


def not_published_names(product: "Product") -> list[str]:
    """What is not published of `product`: the series' names that its kind can hold, then its own."""
    other = OTHER_KIND_FIELDS.get(product.kind, ())
    of_series = [name for name in product.series.not_published or ()
                 if name not in other and _of_kind(ONE_KIND_SERIES_FIELDS, name, product)]
    return list(dict.fromkeys([*of_series, *(product.not_published or ())]))


def _of_kind(one_kind: dict[str, str], name: str, product: "Product") -> bool:
    """Whether a series fact is used by the product's kind, where `one_kind` holds the facts of one kind alone."""
    # Behind corner parts, the return is the depth of their strips, which blocks have too.
    if name == "end_plate_return" and product.series.end_plate_bars == "corners":
        return True
    series = product.series
    # A block with chamfered plates has the plates and frames too, but for a figure that it has of its own.
    if product.kind == "junction" and name in (*CHAMFERED_END_SIZES, "end_frame_alignment") and is_chamfered(series):
        own = {"end_frame_depth": series.block_frame_depth, "end_frame_width": series.block_frame_width}
        return own.get(name) is None
    return one_kind.get(name, product.kind) == product.kind


def is_chamfered(series: "Series") -> bool:
    """Whether the series holds a fact of a chamfered end, and so has cut plates."""
    held = [name for name in (*CHAMFERED_END_SIZES, "end_frame_alignment") if getattr(series, name) is not None]
    # Recessed bars can have inner returns of their own depth, and corner parts strips behind them.
    own_return = series.end_plate_recess is not None or series.end_plate_bars == "corners"
    return bool(held) and not (own_return and held == ["end_plate_return"])


def not_recorded_names(product: "Product") -> list[str]:
    """What the maker prints of `product` and its record leaves out, each name once."""
    return list(dict.fromkeys(product.not_recorded or ()))


def estimated_quantities(product: "Product") -> set[str]:
    """The names of the record's quantities that are estimates, of those that the product's kind uses."""
    series = product.series
    names = ("width", "height", "chord_od", "chord_wall", "brace_od", "brace_wall", "brace_pitch", "end_plate",
             "end_plate_bar", "end_plate_recess", *CHAMFERED_END_SIZES, *BLOCK_SIZES, "end_plate_return_height", "end_frame_setback", *SLOPED_FRAME_SIZES,
             "bolt_centres", "bolt_centres_vertical", "bolt_centres_inner", "bolt_hole",
             "cross_od", "lower_tie_od", "upper_tie_od", "intermediate_post_od", "section_brace_od",
             "diagonal_run", "brace_inset", *BAY_SIZES, "frame_inset", "chord_pitch", "frame_post_inset", "section_brace_span", "cross_wall",
             "centre_frame_setback", "section_brace_rise", "frame_edge_radius", *FRAME_PLATE_SIZES, *GUSSET_SIZES, *CABLE_SIZES, *ROLLING_SIZES, *SPIGOT_SIZES, *SOCKET_SIZES, *CAPTURE_SIZES, *VIDEO_SIZES, *SQUARE_SIZES,
             *END_INSERT_SIZES, *RECEIVER_SIZES, *INSERT_CAP_SIZES, *FORK_SIZES, *STACK_SIZES, *PLAN_BRACE_SIZES)
    fitting = product.end_fitting or {}
    quantities = [(name, fitting.get(name, getattr(series, name))) for name in names
                  if _of_kind(ONE_KIND_QUANTITIES, name, product)]
    quantities += [(name, getattr(product, name)) for name in ("length", "weight", "power", "bend_radius",
                                                             *INSERT_CAP_SIZES, "insert_cap_inner_diameter",
                                                             *INSERT_PIN_SIZES, *SIDE_HOLE_SIZES, "castor_diameter",
                                                             "castor_tie_wall", "castor_stud_height", "castor_trail", "rolling_height",
                                                             "frame_cutback", "second_section_brace_od", *SOCKET_LAYOUT, *PLATE_EDGE_SIZES, *CORNER_PLATE_SIZES)]
    quantities += [("size", quantity) for quantity in product.size.values()]
    quantities += [("extent", quantity) for quantity in product.extent.values()]
    estimates = {name for name, quantity in quantities if quantity is not None and quantity.estimated}
    if product.omit_gussets:
        estimates.difference_update(("gusset_plate", "gusset_width", "gusset_setback"))
    if not product.section_braces:
        estimates.discard("section_brace_od")
    if product.cross_positions == ():
        estimates.discard("intermediate_post_od")
    return estimates


def cited_sources(product: "Product") -> set[str]:
    """The keys of the sources that the record cites: by its quantities, its series' and the load document."""
    cited = {product.series.load_source}
    for owner in (product.series, product):
        for field in fields(owner):
            value = getattr(owner, field.name)
            # Quantities can also be in size, extent or end_fitting.
            for item in value.values() if isinstance(value, dict) else (value,):
                cited.add(getattr(item, "source", None))
    return cited - {None}


def is_gear(obj) -> bool:
    """Whether `obj`, anything with `.get`, is a piece from the library."""
    return bool(read_str(obj, "bsd_id"))


def read_str(obj, key: str) -> str | None:
    """The text property `key`, or None if there is none."""
    value = obj.get(key)
    return value if isinstance(value, str) else None


def read_float(obj, key: str) -> float | None:
    """The number property `key` as a float, or None if there is no finite number."""
    value = obj.get(key)
    # A boolean is an int to Python, but not a number here.
    if isinstance(value, bool) or not isinstance(value, (int, float)):
        return None
    try:
        number = float(value)
    except OverflowError:
        return None
    return number if math.isfinite(number) else None


def read_json(obj, key: str, default):
    """What the JSON property `key` holds, if it is a list or dict like `default`; else `default`."""
    text = read_str(obj, key)
    if text is None:
        return default
    try:
        value = json.loads(text)
    except (ValueError, RecursionError):
        return default
    return value if type(value) is type(default) else default
