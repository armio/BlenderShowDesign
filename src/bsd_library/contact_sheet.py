"""The contact sheet of a series: one SVG page with each product's picture, plan symbol and figures."""

import base64
import re
import textwrap
from decimal import Decimal
from pathlib import Path
from xml.sax.saxutils import escape, quoteattr

from .geometry import CLIPPED_CORNERS, CORNERS, TWO_BARS, Generated
from .model import Product, Quantity, Series
# The one rule for which of a record's figures are estimates.
from .props import (BAY_SIZES, BLOCK_SIZES, CHAMFERED_END_SIZES, CORNER_PLATE_SIZES, END_INSERT_SIZES, FORK_SIZES, CABLE_SIZES, ROLLING_SIZES, SPIGOT_SIZES, SOCKET_SIZES, SOCKET_LAYOUT, CAPTURE_SIZES, VIDEO_SIZES, SQUARE_SIZES, FRAME_PLATE_SIZES, GUSSET_SIZES,
                    INSERT_CAP_SIZES, INSERT_PIN_SIZES, PLAN_BRACE_SIZES, PLATE_EDGE_SIZES, RECEIVER_PROFILES,
                    RECEIVER_SIZES, SIDE_HOLE_SIZES, SLOPED_FRAME_SIZES, STACK_SIZES, estimated_quantities, is_chamfered,
                    not_published_names, not_recorded_names)

_COLUMNS = 3
_MARGIN = 20
_PADDING = 10
_CELL_WIDTH = 360
_PAGE_WIDTH = 2 * _MARGIN + _COLUMNS * _CELL_WIDTH
_THUMB = 256
_SYMBOL_WIDTH, _SYMBOL_HEIGHT = _CELL_WIDTH - 2 * _PADDING, 100
_LINE = 16
_MARKED = "#a04000"
# Said on every sheet; the words for what is left out are in the guide alone.
_SIMPLIFIED = ('Every model is simplified. The guide (docs/install.md, "Every model is simplified") says what is never '
               "drawn, whatever the maker's part looks like.")
# How to read a plan symbol, as `_symbol` and the two generators draw it.
_KEY = ("Key: a straight's plan symbol, seen from above, shows its outline, the inner edges of its chords, the members "
        "of its top face between its end frames and, where one is drawn, the connection plate at each end. The end "
        "frames and the braces inside the truss are not in the symbol. A block's ways are named on the block's own "
        "axes. In its plan symbol, seen from above, +x points right and +y up the page, and +z points out of the page, "
        "towards you. A line from the centre to an edge marks a connection on that side. A diamond at the centre marks "
        "a connection on +z or -z.")
_KEY_RECEIVERS = ("Key: the plan symbol shows the outline, inner chord edges and top bracing. "
                  "The lines across the ends mark the top tubes of the end frames. "
                  "The inner diagonals and receiver details appear only in the standard model.")
# Added for a series that records a plate thickness: without one no plate is drawn.
_KEY_PLATES = (" A heavier or double outline at an edge marks a connection plate on that side. A plate on +z or -z "
               "is drawn as the outline of the section around the centre, which can fall on edges of the block and "
               "make them heavier too.")
# In its place for a series whose plate is two bars.
_KEY_PLATE_BARS = (" A connection plate is two bars. On a side of the block they are drawn at that edge as seen from "
                   "above: a short mark at each end of the edge where the bars stand upright, one long mark where they "
                   "lie across. A plate on +z or -z is drawn as its two bars, seen face on.")
# In its place for a series whose plate is four corner parts.
_KEY_PLATE_CORNERS = (" A connection plate is four corner parts, one in each corner of the section. On a side of a "
                      "block and at the end of a straight they are drawn as seen from above: two marks along that "
                      "edge, one for each corner seen there, each as long as a whole part is along the edge. The "
                      "outline of a small block can cut a mark short or leave it out. A plate on +z or -z is drawn as "
                      "its four parts, seen face on.")
# The names of the marked line in plain words; a name without them is printed as it is.
_WORDS = {
    "brace_panels": "number of brace panels",
    "panel_nodes": "positions of the brace panel boundaries",
    "top_panel_nodes": "positions of the top and bottom panel boundaries",
    "panel_run": "distance each panel diagonal runs along the truss",
    "opposed_panel_offset": "shift of the bottom and +y face diagonals along x",
    "bend_radius": "bend radius of the diagonal braces",
    "end_fitting": "plate or receiver and end frame dimensions",
    "diagonal_directions": "directions of individual face diagonals",
    "opposite_spans": "start and end positions of the bottom and +y face diagonals",
    "diagonal_spans": "start and end positions of the diagonals",
    "top_spans": "start and end positions of the top diagonals",
    "bottom_spans": "start and end positions of the bottom diagonals",
    "internal_frames": "positions of the internal frames",
    "castors": "castor positions, directions, mounting details and single joining orientation",
    "omit_gussets": "absence of end gussets",
    "second_section_brace_od": "diameter of the second internal diagonal",
    "frame_cutback": "distance from each chord axis to the frame tube cut",
    "castor_diameter": "wheel diameter",
    "castor_tie_wall": "wall thickness of the full-width castor tie",
    "fork_od": "turned diameter of the cylindrical fork and tongue blanks",
    "chord_corner": "outside corner radius of the square chords",
    "leg_height": "overall height of a barrel including both captures",
    "capture_reach": "distance from the socket axis to each free edge of its capture",
    "capture_clip": "setback of the diagonal cut on both edges touching the frame",
    "capture_tab": "width of the two opposed flush tabs at each receiver end",
    "gusset_wall": "wall of the rectangular upper gusset tubes",
    "gusset_run": "distance across the tie from the post face to the inner tip of the gusset",
    "bumper_width": "full bumper width along X",
    "bumper_height": "full bumper height",
    "bumper_depth": "projection of each bumper beyond the chord face",
    "bumper_bevel": "edge setback on the outer bumper face",
    "bumper_neck": "width across the bumper at the outer mounting holes",
    "bumper_notch": "height of each narrow section of a bumper",
    "bumper_outer": "vertical distance from centre to the outer mounting holes",
    "bumper_inner": "vertical distance from centre to the inner mounting holes",
    "bumper_hole": "diameter of each bumper mounting hole",
    "bumper_recess": "diameter of the recess at each bumper mounting hole",
    "rail_hole": "diameter of each vertical hole along the upper centre rail",
    "rail_pitch": "spacing of successive holes in each length of centre rail",
    "tie_hole": "diameter of the tie holes and any matching post holes",
    "tie_offset": "distance to each vertical hole from the centre of its tie pattern",
    "tie_shift": "shift of the intermediate tie pattern towards negative Y",
    "post_hole": "diameter of the small holes through the posts",
    "post_offset": "vertical distance from centre to each small axial hole in a post",
    "end_hole": "diameter of the larger axial holes in the end posts and ties",
    "end_offset": "vertical distance from centre to the larger axial holes in an end post",
    "rail_starts": "first hole positions along the upper centre rail",
    "rail_counts": "hole counts along each centre rail section",
    "gusset_inner": "clear gap between the inner gusset edges at the upper tie",
    "gusset_outer": "span over the outer gusset edges at the upper tie",
    "tie_pitch": "distance between the two holes in an intermediate tie",
    "leg_inset": "distance from pin plane to socket axis",
    "leg_radius": "outside radius of each leg socket",
    "leg_plate": "thickness of each socket flange",
    "leg_hole": "diameter of each transverse socket hole",
    "leg_hole_pitch": "vertical spacing of the socket holes",
    "leg_bore": "inside diameter of each leg socket",
    "leg_front": "distance to the socket bore towards negative Y",
    "leg_rear": "distance to the socket bore towards positive Y",
    "castor_trail": "distance along the truss from swivel axis to wheel axle",
    "castor_stud_height": "fastener height above the castor bar",
    "rolling_height": "overall height including castors",
    "tongue_root": "distance from the pin to the start of the tongue shoulder",
    "tongue_root_radius": "radius at the tongue shoulder",
    "tongue_nose_radius": "radius of the rounded tongue tip",
    "gusset_setback": "perpendicular distance from the chord axis to the near edge of the diagonal gusset",
    "gusset_width": "width across the diagonal gusset",
    "gusset_plate": "thickness of the diagonal gusset",
    "stack_inset": "distance from the pin to the stacking block centre",
    "stack_width": "length of the stacking block along the truss",
    "stack_depth": "projection of the stacking block below the chords",
    "stack_plate": "thickness of the seat above the stacking block",
    "stack_bevel": "horizontal run of the bevel on each side of the seat",
    "stack_lip": "projection of the lip beyond the chord axis",
    "stack_foot": "height of the straight side below the lower round",
    "stack_hole_pitch": "distance between the stacking plate hole centres",
    "stack_hole": "diameter of each stacking plate hole",
    "stack_countersink": "outside diameter of the stacking plate countersink",
    "stack_sink_depth": "depth of the stacking plate countersink",
    "backbone_od": "outside diameter of the lower centre rail",
    "backbone_rise": "height of the centre rail axis above the lower chord axes",
    "backbone_inset": "distance from the pin plane to each open rail end",
    "backbone_wall": "wall thickness of the lower centre rail",
    "stack_offset": "inward distance to the foot centre from each corner tube axis",
    "stack_hole_shift": "bore shift towards the end and the centre plane on each axis",
    "stack_counterbore": "diameter of the lower recess in each foot",
    "stack_counterbore_depth": "depth of the recess from the underside of each foot",
    "stack_block_hole": "diameter of the through bore in each foot",
    "stack_saddle_drop": "distance from the base to the lower saddle axis below it",
    "side_hole_diameter": "diameter of the transverse chord holes",
    "side_hole_inset": "distance from the pin plane to the first transverse hole",
    "side_hole_pitch": "spacing between the two transverse holes",
    "side_hole_last_pitch": "spacing from the second to the third retaining pin",
    "side_hole_bore": "inside diameter of the retaining pins",
    "fork_slot": "clear width of the fork slot",
    "tongue_thickness": "thickness of the tongue",
    "fork_reach": "distance from the pin centre to the fitting tip",
    "fork_nose_radius": "radius of the rounded fitting tip",
    "fork_root": "distance from the pin centre to the start of the root curve",
    "fork_root_radius": "radius at the root of the fork and tongue",
    "fork_pin": "diameter of the pin holes in the fork and tongue",
    "fork_spotface": "diameter of the flat recess around each fork pin hole",
    "fork_fillet": "fillet radius at the bottom of each recess",
    "fork_outer_floor": "distance from the chord axis to the outer recess floor",
    "fork_inner_floor": "distance from the chord axis to the inner recess floor",
    "fork_shank": "distance from the pin centre to the chord joint",
    "plan_brace_od": "diameter of the top and bottom diagonals",
    "plan_brace_wall": "wall thickness of the top and bottom diagonals",
    "side_offsets": "lateral offsets of the side diagonals",
    "plan_spans": "start and end positions of the top and bottom diagonals",
    "cross_positions": "positions of the cross tube pairs",
    "cross_faces": "faces carrying the cross tubes at each position",
    "section_directions": "directions of the braces inside the truss",
    "brace_pitch": "brace panel spacing",
    "brace_wall": "brace wall",
    "brace_od": "brace diameter",
    "chord_od": "chord diameter",
    "chord_wall": "chord wall",
    "diagonal_faces": "faces with diagonals",
    "diagonal_cut": "cut at the ends of the side diagonals",
    "first_diagonal": "direction of the first diagonal",
    "first_top_diagonal": "direction of the first diagonal on top and underneath",
    "cross_tubes": "arrangement of cross tubes",
    "end_plate": "connection plate thickness and shape (drawn as a plain ring)",
    "end_plate_bar": "width of the connection plate's bars",
    "end_plate_recess": "recess at the ends of the side bars",
    "end_plate_inset": "inset of the side bars",
    "end_plate_height": "height of the side bars",
    "end_plate_chamfer": "cut at the outer corners of the side bars",
    "end_plate_return": "depth of the returns on the side bars",
    "end_plate_return_height": "height of the returns on the side bars",
    "end_frame_depth": "depth of the end frame",
    "end_frame_width": "width of an end frame member",
    "end_frame_setback": "inward offset of the frame members from the outside of the section",
    "end_frame_wall": "wall thickness of the end frame tube",
    "end_frame_cut": "change in length across each end of a frame tube",
    "corner_plate_offset": "distance from the chord axis to the nearer diagonal edge of the corner plate",
    "corner_plate_radius": "radius on the two diagonal edges of each corner plate",
    "corner_plate_gap": "clear gap between the flats of adjacent corner plates",
    "plate_corner_cut": "corner cut on this straight",
    "plate_edge_radius": "radius around the front edge of the plate",
    "bolt_edge_radius": "radius at the mouth of each bolt hole",
    "bolt_edge_bevel": "width of the 45 degree bevel at each bolt mouth",
    "plate_return_radius": "radius on the free edge of each plate return",
    "end_frame_alignment": "alignment of the end frame",
    "end_insert_bore": "inside diameter of the chord insert",
    "end_insert_depth": "depth of the chord insert",
    "end_insert_lip": "exposed length of the chord insert",
    "end_insert_clearance": "radial gap between the insert and the chord",
    "end_insert_profile": "shape of the chord insert and its bevels",
    "receiver_rings": "number of identification rings on the receiver",
    "pin_layout": "orientation of the receiver pin holes",
    "insert_cap_offset": "distance from each end to the insert cap centres",
    "insert_cap_diameter": "diameter of the insert caps",
    "insert_cap_layout": "orientation of the insert caps",
    "insert_cap_inner_diameter": "inside diameter of the slotted insert caps",
    "insert_cap_slot_angle": "opening angle of the insert cap slots",
    "insert_cap_bevel_angle": "bevel angle of the insert caps",
    "insert_pin_hole": "diameter of the insert pin holes",
    "insert_pin_shank": "shank diameter of the insert pins",
    "receiver_profile": "shape of the receiver and its identification rings",
    "receiver_outer_profile": "outer profile of the receiver",
    "receiver_inner_profile": "inner profile of the receiver",
    "receiver_length": "length of the receiver",
    "receiver_od": "outside diameter of the receiver",
    "receiver_bore": "diameter of the receiver opening",
    "pin_offset": "distance from the end to the pin centre",
    "pin_hole": "diameter of the pin hole at the entrance",
    "pin_exit": "diameter of the pin hole at the exit",
    "bolt_centres": "distance between bolt hole centres",
    "bolt_centres_vertical": "vertical distance between bolt hole centres",
    "bolt_centres_inner": "horizontal distance between inner bolt hole centres",
    "bolt_hole": "bolt hole diameter",
    "cross_od": "diameter of cross tubes and end frames",
    "lower_tie_od": "diameter of the lower ties between frames",
    "upper_tie_od": "diameter of the upper ties between frames",
    "castor_bar_height": "height of the rectangular castor bars",
    "far_frame_inset": "distance from the fork pins to the far frame",
    "lower_tie_drop": "distance below the lower chord axes to the lower rails",
    "tongue_reach": "distance from the pin to the rounded tongue tip",
    "fork_outer_radius": "outside rounding radius of each fork cheek",
    "fork_crown_offset": "distance from the pin to the centre of the fork tip arc",
    "castor_bar_width": "width along x of the castor bars",
    "support_width": "width along x of each inclined support",
    "support_thickness": "outside depth across each inclined support",
    "support_run": "inward run of the inclined support to the bar top",
    "locator_width": "width along x of each stacking locator",
    "locator_drop": "height of the locator under the end rail",
    "locator_radius": "radius of the recess on each locator end",
    "intermediate_post_od": "diameter of the intermediate posts",
    "section_brace_od": "diameter of the internal diagonals",
    "diagonal_run": "distance a diagonal runs along the truss",
    "bay_top_od": "diameter of the members across the top inside a bay",
    "bay_bottom_od": "diameter of the members across the bottom inside a bay",
    "diagonal_foot": "distance of a diagonal's foot from a frame",
    "brace_inset": "distance from each end to the brace panels",
    "corner_gusset_leg": "length of each equal leg of the triangular corner gussets",
    "corner_gusset_thickness": "thickness of the corner gussets along the truss",
    "frame_plate_thickness": "thickness of each end frame plate",
    "frame_plate_size": "side length of the square frame plate before cutting the chord notches",
    "frame_opening_width": "width of the opening in the frame plate",
    "frame_opening_height": "height of the opening in the frame plate",
    "frame_corner_radius": "corner radius of the opening in the frame plate",
    "frame_edge_radius": "radius of the rolled outer edge of the frame plate",
    "frame_centres": "positions of the two end frames",
    "frame_inset": "distance from each end to the centre of the end frame",
    "chord_pitch": "distance between adjacent chord centres in the model",
    "frame_post_inset": "distance from each end to the vertical frame posts",
    "section_brace_span": "width across the section between the brace intersections with the cross tube axes",
    "cross_wall": "wall thickness of the frame tubes",
    "centre_frame_setback": "distance from a chord axis to the flat cut on each frame member",
    "section_brace_rise": "vertical distance between the section brace intersections with the post axes",
    "extent": "extent (see its lines)",
    "extent_default": "centre taken as the middle where no extent is given",
    "frame_layout": "layout and member sizes of frame and bracing (simplified)",
    "section_braces": "places of the braces inside the truss",
    "side_braces": "places of the braces in the sides of the block",
    "block_frame_depth": "depth of the frames in a corner block",
    "block_frame_width": "width of a frame member in a corner block",
    "block_end_chamfer": "cut at the outer corners of the bars between the tube ends of a corner block",
}
# The words of the parts that name what is left out, where they differ: nothing of it is drawn.
_WORDS_LEFT_OUT = _WORDS | {
    "end_plate": "connection plate thickness (no plate is drawn)",
    "bolt_centres_inner": "distance between inner bolt hole centres",
}
# The words for a plate that is two bars, whose shape is not simplified to a ring.
_WORDS_TWO_BARS = _WORDS | {"end_plate": "connection plate thickness"}
# The words for a plate that is four corner parts.
_WORDS_CORNERS = _WORDS_TWO_BARS | {
    "end_plate_bar": "reach of a corner part of the connection plate",
    "end_plate_return": "depth of the strips behind the corner parts",
    "bolt_centres_inner": "distance between inner bolt hole centres",
}
_WORDS_HORIZONTAL = _WORDS_TWO_BARS | {
    "end_plate_inset": "inset of the horizontal bars",
    "end_plate_height": "span of the horizontal bars",
    "end_plate_chamfer": "cut at the outer corners of the horizontal bars",
    "end_plate_return": "depth of the returns on the horizontal bars",
}
# The words for a block with chamfered plates, whose bars stand on its sides and may lie on its top and bottom.
_WORDS_CUT_BLOCK = _WORDS_TWO_BARS | {
    "end_plate_inset": "inset of the plate bars",
    "end_plate_height": "length of the plate bars",
    "end_plate_chamfer": "cut at the outer corners of the plate bars",
    "end_plate_return": "depth of the legs behind the plate bars",
    "end_frame_depth": "depth of the frames",
    "end_frame_width": "width of a frame member",
    "end_frame_alignment": "alignment of the frames",
}
# Characters XML cannot hold, escaped or not.
_UNWRITABLE = re.compile("[^\t\n\r\x20-\ud7ff\ue000-\ufffd\U00010000-\U0010ffff]")


def render_contact_sheet(series: Series, products: list[Product], generated: dict[str, Generated],
                         thumbs: dict[str, Path]) -> str:
    """The sheet of `products`, in the order given, as a self-contained SVG.

    `generated` and `thumbs` are keyed by product ID; a product may be absent from either.
    """
    page: list[str] = []
    y = _MARGIN
    for text, size, is_marked in _header(series, products):
        for line in _wrap(text, (_PAGE_WIDTH - 2 * _MARGIN) // 8, break_long_words=False):
            y += size + 6
            page.append(_text(_MARGIN, y, line, size, *_style(is_marked)))
    y += _PADDING

    scale = _symbol_scale([generated[p.id] for p in products if p.id in generated])
    cells = [_cell(p, generated.get(p.id), thumbs.get(p.id), scale) for p in products]
    for first in range(0, len(cells), _COLUMNS):
        row = cells[first:first + _COLUMNS]
        height = max(height for _, height in row)
        for column, (parts, _) in enumerate(row):
            x = _MARGIN + column * _CELL_WIDTH
            page.append(f'<g transform="translate({x},{y})">')
            page.append(f'<rect width="{_CELL_WIDTH}" height="{height}" fill="none" stroke="#bbbbbb"/>')
            page += parts
            page.append("</g>")
        y += height

    height = y + _MARGIN
    return "\n".join([
        f'<svg xmlns="http://www.w3.org/2000/svg" width="{_PAGE_WIDTH}" height="{height}" '
        f'viewBox="0 0 {_PAGE_WIDTH} {height}" font-family="sans-serif">',
        f'<rect width="{_PAGE_WIDTH}" height="{height}" fill="#ffffff"/>',
        *page,
        "</svg>\n",
    ])


def _header(series: Series, products: list[Product]) -> list[tuple[str, int, bool]]:
    """The lines above the cells, each with its font size and whether it is marked."""
    system = series.connection_system or "none"
    if series.connection_system_published:
        system += f" (maker's name: {series.connection_system_published})"
    identity = f"brand_id: {series.brand_id}, category: {series.category}, profile: {series.profile}"
    lines = [(f"{series.brand} {series.name}", 20, False), (identity, 13, False),
             (f"connection system: {system}", 13, False), ("sources:", 13, False)]
    lines += [
        (f"[{s.key}] {s.title}, edition {s.edition}, {s.url} ({s.access}, retrieved {s.retrieved})", 12, False)
        for s in series.sources.values()
    ]
    lines += [(text, 12, is_marked) for text, is_marked in _series_facts(series)]
    if series.end_plate_bars == CORNERS:
        plates = _KEY_PLATE_CORNERS
    elif series.end_plate_bars in TWO_BARS:
        plates = _KEY_PLATE_BARS
    else:
        plates = _KEY_PLATES
    if series.end_plate is None:
        plates = ""
    key = _KEY_RECEIVERS if series.receiver_rings is not None else _KEY + plates
    if series.stack_offset is not None and series.end_plate is not None:
        ties = "only the upper ties of the alternating layout" if series.cross_tubes == "alternating" else "paired ties"
        if series.backbone_od is not None:
            ties = "four diagonal corner plates per end, paired ties, the lower centre rail"
        key = ("Key: measure length between the outside plate faces, and all positions from the start face. "
               f"The plan shows {ties} and four feet. Keep the feet underneath when joining ends.")
    elif series.stack_block_hole is not None:
        key = ("Key: each end has two forks and two tongues. Length runs between the vertical pin axes. "
               "Measure positions from the start pin plane. The ties alternate between top and bottom. "
               "The plan shows four feet. Both tips project beyond the pins.")
    elif series.stack_offset is not None:
        key = ("Key: each end has two forks and two tongues. Length runs between the vertical pin axes. "
               "Measure positions from the start pin plane. The plan shows paired ties, the lower centre rail "
               "and four feet. Both tips project beyond the pins.")
    elif series.cross_tubes == "raised-backbone":
        key = ("Key: two vertical forks and two tongues at opposite corners of each end. "
               "Length runs between the horizontal pin axes. The first and last frames have only an upper tie. "
               "Each interior station has a raised cross tube and a centre post. Keep the centre rail below.")
    elif series.cross_tubes == "video-sockets":
        key = (f"Measure between the {series.pin_layout} pin axes, starting at the tongues. "
               "The upper ties between the two end frames each have two vertical bores. "
               "The underside is open. The four sockets stay with the truss when the legs are removed.")
    elif series.cross_tubes == "square-sockets":
        key = ("Measure between horizontal pin axes from the tongues. The section excludes the side bumpers. "
               "The plan shows the bumper outlines, four sockets and the upper centre rail. "
               "The bottom is open. Separate legs are omitted.")
    elif series.cross_tubes == "leg-sockets":
        key = (f"Measure between the {series.pin_layout} pin axes, starting at the tongues. "
               "The plan shows four open leg sockets and the upper centre rail. Only the end frames "
               "have lower ties. The gussets face outwards. Separate legs are omitted.")
    elif series.cross_tubes == "rolling-frames":
        key = ("Length runs from the four tongue pins to the four fork pins. The tongues project farther. "
               "Single lines mark complete frames. Rectangles show the two castor bars. "
               "All wheels trail towards the tongues. Rolling height includes the wheels.")
    elif series.tongue_reach is not None:
        key = ("Measure from the tongue pins to the fork pins. The tongues extend farther than the forks. "
               "Each pair of side diagonals lies between two frames. The end frames have no corner strips.")
    elif series.intermediate_post_od is not None:
        key = ("Key: four tongues at the start and four forks at the far end. Length runs between horizontal pin axes. "
               "Each line across the plan marks two posts and two rails. Interior posts are narrower. "
               "Where present, end gussets face inwards.")
    elif series.cross_tubes == "full-frames":
        key = ("Key: four tongues at the start and four forks at the far end. Length runs between horizontal pin axes. "
               "Each line across the plan marks two posts and two rails. The end gussets face inwards. "
               "Internal diagonals are listed separately for each length.")
    elif series.cross_tubes == "cable-ladder":
        key = ("Key: the top is open. Lines across the plan mark lower rails and castor bars. "
               "The upper chords have opposite forks and tongues. Measure from the first pin plane. "
               "Castor triples give x, y and yaw. The internal frames are pairs of inclined supports. "
               "Rolling height includes the wheels.")
    elif series.pin_layout == "horizontal-mixed":
        small = "upper" if series.upper_tie_od is not None else "lower"
        key = ("Key: two forks and two tongues at each end. The plan follows the upper chords. "
               "Length runs between horizontal pin axes. The gussets face outwards. "
               f"The {small} ties are smaller between frames. Connect keeps the top face up.")
    elif series.vertical_fork_frames:
        upper = series.upper_tie_od is not None
        small, large, where = ("upper", "lower", "above") if upper else ("lower", "upper", "below")
        key = ("Key: four tongues at the start and four forks at the far end. Length runs between horizontal pin axes. "
               f"Every second tie pair has posts. Between frames the {small} ties are smaller than the {large} ones. "
               f"The gussets face inwards. Connect keeps the smaller ties {where}.")
    elif series.cross_tubes == "paired-frames":
        key = ("Key: each end has two forks and two tongues. Length runs between the vertical pin axes. "
               "Measure positions from the start pin plane. The plan shows paired upper and lower ties. "
               "Posts complete the frames at both ends and every second tie position. The stacking blocks stay below.")
    elif series.alternating_forks:
        key = ("Each end has two horizontal forks and two tongues. Length runs between the vertical pin axes. "
               "Single ties alternate between top and bottom at the bends. Measure from the start pin plane. "
               "The gussets face outwards. Keep the upper chords on top.")
    elif series.stack_inset is not None:
        key = ("Key: each end has two forks and two tongues. Length runs between the vertical pin axes. "
               "Both tips project beyond the pins. Measure positions from the start pin plane. "
               "The ties alternate between top and bottom. The stacking blocks stay below.")
    elif series.cross_tubes == "crossed-ends":
        key = ("Key: length runs from the fork pins to the tongue pins. "
               "Both tips project past the pins. The plan shows the top braces. "
               "The other three faces follow the same stations. Each end has just two crossed diagonals.")
    elif series.fork_reach is not None:
        key = ("Key: length is measured between the fork and tongue pin centres. "
               "Both tips extend beyond those centres. Positions are measured from the fork pin.")
    elif series.end_plate_bars == CLIPPED_CORNERS and series.cross_tubes == "alternating":
        key = ("Key: each rectangular end frame carries four separate corner plates. "
               "The cross tubes alternate between the top and bottom at successive side bends.")
    elif series.independent_corner_ties and any(p.cross_faces for p in products):
        key = ("Key: the plan shows the corner plates, end frames and upper ties. "
               "Read cross_faces in order of cross_positions. Each position has both ties unless specified. "
               "Only the standard model shows lower ties and the side and section diagonals.")
    elif series.independent_corner_ties:
        key = ("Key: the plan shows four corner plates on each round end frame. "
               "Each interior line across the chords marks a pair of upper and lower ties. "
               "Only the standard model shows the side and section diagonals.")
    elif series.end_plate_bars == CLIPPED_CORNERS:
        key = ("Key: the plan shows the corner plates, frames and ties. "
               "Each end and every second panel boundary has a full frame. "
               "Between frames the top tube takes the brace diameter and the bottom tube the chord diameter.")
    elif any(p.castors for p in products):
        key = ("Key: the plan shows the top diagonals, frame ties, castor supports and projected treads. "
               "Bottom diagonals follow the top unless bottom_spans are given. Section dimensions exclude castors. "
               "The rolling_height measurement includes them. Castor triples give pivot x from the start, y from "
               "the centreline and yaw from +x towards +y.")
    elif series.plan_brace_od is not None:
        gussets = ", triangular corner gussets" if series.corner_gusset_leg is not None else ""
        key = ("Key: the plan symbol shows the outline, inner chord edges, top diagonals and top tubes of the end "
               "frames. The bottom diagonals follow the same spans. The side diagonals"
               f"{gussets} and receiver details appear only in the standard model.")
    elif series.cross_tubes == "top-ladder":
        key = ("Key: the plan symbol shows the outline, inner chord edges, top diagonals and ladder rungs. "
               "The side and bottom diagonals, posts, lower end tubes and receiver details appear only in "
               "the standard model.")
    elif series.cross_tubes in ("bottom", "ladder"):
        rails = "ladder rungs" if series.cross_tubes == "ladder" else "bottom rails"
        key = ("Key: the plan symbol shows the outline, inner chord edges, top diagonals and top tubes of the end "
               f"frames. The {rails}, inner diagonals and receiver details appear only in the standard model.")
    elif series.corner_gusset_leg is not None:
        key = ("Key: the plan symbol shows the outline, inner chord edges and top bracing. "
               "The lines across the ends mark the top tubes of the end frames. "
               "The triangular corner gussets and receiver details appear only in the standard model.")
    elif series.frame_plate_thickness is not None:
        key = ("Key: the plan symbol shows the outline, inner chord edges and top bracing. "
               "The narrow rectangles across the ends mark the frame plates. "
               "The openings and receiver details appear only in the standard model.")
    return lines + [(_SIMPLIFIED, 12, False), (key, 12, False)]


def _series_facts(series: Series) -> list[tuple[str, bool]]:
    """What the record says of the series, a line each, and whether the line is marked as an estimate."""
    facts = []
    if series.cross_section_reference:
        facts.append((f"cross_section_reference: {series.cross_section_reference}", False))
    for name in ("width", "height", "chord_od", "chord_wall", "brace_od", "brace_wall", "brace_pitch", "end_plate",
                 "end_plate_bar", "end_plate_recess", *CHAMFERED_END_SIZES, *BLOCK_SIZES, "end_plate_return_height", "end_frame_setback",
                 *SLOPED_FRAME_SIZES, "bolt_centres", "bolt_centres_vertical", "bolt_centres_inner", "bolt_hole",
                 *END_INSERT_SIZES, *RECEIVER_SIZES, *INSERT_CAP_SIZES, *FORK_SIZES, *STACK_SIZES, *PLAN_BRACE_SIZES,
                 *FRAME_PLATE_SIZES, *GUSSET_SIZES, *CABLE_SIZES, *ROLLING_SIZES, *SPIGOT_SIZES, *SOCKET_SIZES, *CAPTURE_SIZES, *VIDEO_SIZES, *SQUARE_SIZES, "frame_edge_radius",
                 "cross_od", "lower_tie_od", "upper_tie_od", "intermediate_post_od", "section_brace_od", "diagonal_run", "brace_inset", *BAY_SIZES, "frame_inset", "chord_pitch",
                 "frame_post_inset", "section_brace_span", "cross_wall", "centre_frame_setback", "section_brace_rise"):
        quantity = getattr(series, name)
        if quantity is not None:
            facts.append((f"{name}: {_figure(quantity)}", quantity.estimated))
    for name in RECEIVER_PROFILES:
        profile = getattr(series, name)
        if profile:
            facts.append(_profile_line(name, profile))
    for name, value in (("diagonal_faces", series.diagonal_faces),
                        ("cross_tubes", series.cross_tubes),
                        ("brace_verticals", "yes" if series.brace_verticals else ""),
                        ("frame_every", series.frame_every),
                        ("end_plate_bars", series.end_plate_bars),
                        ("end_frame_alignment", series.end_frame_alignment),
                        ("receiver_rings", series.receiver_rings),
                        ("pin_layout", series.pin_layout),
                        ("joint_hardware", series.joint_hardware),
                        ("finishes", ", ".join(series.finishes))):
        if value not in (None, ""):
            facts.append((f"{name}: {value}", False))
    # A pointer to the maker's document only: no load value is ever shown.
    source = series.sources.get(series.load_source)
    if source is not None:
        page = f", page {series.load_page}" if series.load_page else ""
        facts.append((f"load tables: {source.title}, {source.edition}{page}", False))
    return facts


def _profile_line(name: str, profile: tuple[tuple[float, float], ...]) -> tuple[str, bool]:
    points = ", ".join(f"({_number(x)}, {_number(r)})" for x, r in profile)
    return f"{name}: {points} (distance from the end, radius) in mm, estimated", True


def _figure(quantity: Quantity) -> str:
    """One figure with its unit, how the maker prints it or why it is estimated, and where it is from."""
    text = f"{_number(quantity.value)} {quantity.unit}"
    published = ", ".join(figure for figure in (quantity.published, quantity.published_alt) if figure)
    if published:
        text += f" ({published})"
    if quantity.estimated:
        text += ", estimated"
        if quantity.per_length:
            text += f", worked out from {quantity.per_length}"
        text += f", basis: {quantity.basis}"
    if quantity.source:
        page = f" p. {quantity.page}" if quantity.page else ""
        text += f" [{quantity.source}{page}]"
    return text


def _symbol_scale(models: list[Generated]) -> float:
    """Pixels per metre at which the largest plan symbol of all fits its place."""
    scales = []
    for gen in models:
        for axis, room in enumerate((_SYMBOL_WIDTH, _SYMBOL_HEIGHT)):
            values = [point[axis] for line in gen.symbol for point in line]
            if values and max(values) > min(values):
                scales.append(room / (max(values) - min(values)))
    return min(scales, default=1.0)


def _cell(product: Product, gen: Generated | None, thumb: Path | None, scale: float) -> tuple[list[str], int]:
    """The elements of one product's cell, placed from its top left corner, and its height."""
    parts: list[str] = []
    if thumb is not None:
        data = base64.b64encode(thumb.read_bytes()).decode("ascii")
        parts.append(f'<image x="{(_CELL_WIDTH - _THUMB) // 2}" y="{_PADDING}" width="{_THUMB}" '
                     f'height="{_THUMB}" href="data:image/png;base64,{data}"/>')
    y = _PADDING + _THUMB + _PADDING
    if gen is None:
        parts.append(_text(_PADDING, y + _SYMBOL_HEIGHT // 2, "no model", 16, _MARKED))
    else:
        parts += _symbol(product.id, gen, y, scale)
    y += _SYMBOL_HEIGHT + _PADDING

    wrap = (_CELL_WIDTH - 2 * _PADDING) // 7
    lines = _facts(product)
    marked = _marked(product, gen)
    if marked:
        lines.append((marked, True))
    for text, is_marked in lines:
        for line in _wrap(text, wrap):
            y += _LINE
            parts.append(_text(_PADDING, y, line, 12, *_style(is_marked)))
    return parts, y + _PADDING


def _symbol(ident: str, gen: Generated, top: int, scale: float) -> list[str]:
    """The plan symbol seen from above, with +y up the page, in the middle of its place."""
    points = [point for line in gen.symbol for point in line]
    if not points:
        return []
    xs, ys = [x for x, _ in points], [y for _, y in points]
    left = _PADDING + (_SYMBOL_WIDTH - (max(xs) - min(xs)) * scale) / 2 - min(xs) * scale
    middle = top + _SYMBOL_HEIGHT / 2 + (max(ys) + min(ys)) / 2 * scale
    lines = [
        '<polyline fill="none" stroke="#000000" points="'
        + " ".join(f"{left + x * scale:.2f},{middle - y * scale:.2f}" for x, y in line)
        + '"/>'
        for line in gen.symbol
    ]
    return [f'<g class="symbol" data-id={_attribute(ident)}>', *lines, "</g>"]


def _facts(product: Product) -> list[tuple[str, bool]]:
    """What the record says of the product, a line each, and whether the line is marked as an estimate."""
    lines = [product.name, product.id]
    if product.kind:
        lines.append(f"kind: {product.kind}")
    lines.append(f"part numbers: {', '.join(product.part_numbers) or 'none'}")
    if product.finish:
        lines.append(f"finish: {product.finish}")
    if product.kind == "junction" and product.ways:
        lines.append(f"ways: {', '.join(product.ways)}")
    if product.kind == "junction" and product.through:
        lines.append(f"through: {product.through}")

    lines = [(line, False) for line in lines]
    lines += _dimensions(product)
    for name in ("rolling_height", "castor_diameter", "castor_tie_wall", "castor_stud_height", "castor_trail",
                 "frame_cutback", "second_section_brace_od", *SOCKET_LAYOUT, *PLATE_EDGE_SIZES, *CORNER_PLATE_SIZES):
        quantity = getattr(product, name)
        if quantity is not None:
            lines.append(_line(name, quantity, ""))
    if product.castors:
        places = ", ".join(f"({_number(x)} mm, {_number(y)} mm, {_number(yaw)}°)" for x, y, yaw in product.castors)
        lines.append((f"castors: {places}", True))
    if product.internal_frames:
        places = ", ".join(f"{_number(x)} mm" for x in product.internal_frames)
        lines.append((f"internal_frames: {places} from the start end", True))
    lines += [(f"extent {face}: {_figure(q)}", q.estimated) for face, q in product.extent.items()]
    if product.brace_panels is not None:
        lines.append((f"brace_panels: {product.brace_panels}", False))
    for name, nodes in (("panel_nodes", product.panel_nodes), ("top_panel_nodes", product.top_panel_nodes)):
        if nodes:
            places = ", ".join(f"{place:g} mm" for place in nodes)
            lines.append((f"{name}: {places} from the start end", False))
    if product.frame_centres:
        places = ", ".join(f"{_number(x)} mm" for x in product.frame_centres)
        lines.append((f"frame_centres: {places} from the start end", True))
    if product.panel_run is not None:
        lines.append((f"panel_run: {_number(product.panel_run)} mm", False))
    if product.opposed_panel_offset is not None:
        lines.append((f"opposed_panel_offset: {_number(product.opposed_panel_offset)} mm", True))
    if product.bend_radius is not None:
        lines.append(_line("bend_radius", product.bend_radius, ""))
    if product.end_bend:
        lines.append(("end_bend: yes", False))
    for name in (*INSERT_CAP_SIZES, "insert_cap_inner_diameter", *INSERT_PIN_SIZES, *SIDE_HOLE_SIZES):
        value = getattr(product, name)
        if value is not None:
            lines.append(_line(name, value, ""))
    if product.insert_cap_layout:
        lines.append((f"insert_cap_layout: {product.insert_cap_layout}", True))
    for name in ("insert_cap_slot_angle", "insert_cap_bevel_angle"):
        angle = getattr(product, name)
        if angle is not None:
            lines.append((f"{name}: {_number(angle)}°", True))
    for name, value in (product.end_fitting or {}).items():
        label = f"end_fitting.{name}"
        if name in RECEIVER_PROFILES:
            lines.append(_profile_line(label, value))
        else:
            lines.append(_line(label, value, ""))
    if product.side_offsets:
        offsets = ", ".join(f"({_number(a)}, {_number(b)})" for a, b in product.side_offsets)
        lines.append((f"side_offsets: {offsets} mm along y", True))
    rails = product.series.cross_tubes in ("bottom", "ladder", "top-ladder")
    paired_faces = product.series.plan_brace_od is not None and product.series.receiver_rings is not None
    fork_frames = (product.series.stack_plate is not None or product.series.vertical_fork_frames
                   or product.series.alternating_forks or product.series.cross_tubes in ("leg-sockets", "square-sockets", "video-sockets"))
    round_frames = product.series.cross_tubes == "alternating-frames" or product.series.independent_corner_ties
    for name, pairs in (("diagonal_spans", product.diagonal_spans), ("top_spans", product.top_spans),
                        ("bottom_spans", product.bottom_spans),
                        ("opposite_spans", product.opposite_spans), ("plan_spans", product.plan_spans)):
        if pairs:
            spans = ", ".join(f"{_number(a)}–{_number(b)} mm" for a, b in pairs)
            measured = (rails or paired_faces or fork_frames or round_frames or
                        product.series.cross_tubes == "crossed-ends" or name != "diagonal_spans")
            lines.append((f"{name}: {spans} from the start end", measured))
    if product.rail_starts:
        starts = ", ".join(_number(x) for x in product.rail_starts)
        lines.append((f"rail_starts: {starts} mm from the start pin plane", True))
        lines.append((f"rail_counts: {', '.join(map(str, product.rail_counts))}", True))
    if product.cross_positions is not None:
        places = ", ".join(f"{_number(x)} mm" for x in product.cross_positions)
        lines.append((f"cross_positions: {places} from the start end" if places else "cross_positions: none",
                      bool(places) and (rails or fork_frames or round_frames)))
    if product.cross_faces:
        lines.append((f"cross_faces: {', '.join(product.cross_faces)}", True))
    if product.diagonal_directions:
        lines.append((f"diagonal_directions: {', '.join(product.diagonal_directions)}", False))
    if product.diagonal_cut:
        lines.append((f"diagonal_cut: {product.diagonal_cut}", False))
    if product.first_diagonal:
        lines.append((f"first_diagonal: {product.first_diagonal}", False))
    if product.first_top_diagonal:
        lines.append((f"first_top_diagonal: {product.first_top_diagonal}", False))
    if product.section_braces:
        # A ladder rung and a section brace can share a station. Print
        # both with the same precision so their coincidence stays visible.
        measured = product.series.cross_tubes == "ladder" or round_frames or fork_frames
        places = ", ".join(f"{_number(x) if measured else format(x, 'g')} mm" for x in product.section_braces)
        lines.append((f"section_braces: {places} from the start end", measured))
    elif product.series.cross_tubes == "full-frames":
        lines.append(("section_braces: none in the model", True))
    if product.omit_gussets:
        lines.append(("omit_gussets: no end gussets on this length", True))
    if product.first_section_brace:
        lines.append((f"first_section_brace: {product.first_section_brace}", False))
    if product.section_directions:
        lines.append((f"section_directions: {', '.join(product.section_directions)}", False))
    for brace in product.side_braces:
        lines.append((f"side_braces: {brace.side} from {brace.low:g} mm on {product.through} at the lower tube to "
                      f"{brace.high:g} mm at the upper one", False))

    lines.append(_line("weight", product.weight, _missing(product, "weight")))
    if product.power is not None:
        lines.append(_line("power", product.power, _missing(product, "power")))

    after = [f"status: {product.status}, rev {product.rev}"]
    if product.status_reason:
        after.append(f"reason: {product.status_reason}")
    if product.discontinued:
        after.append("discontinued")
    if product.notes:
        after.append(f"notes: {product.notes}")
    return lines + [(line, False) for line in after]


def _dimensions(product: Product) -> list[tuple[str, bool]]:
    """A line for each dimension of the product, and whether it is marked as an estimate."""
    if product.kind != "straight":
        if not product.size:
            return [(f"size: {_missing(product, 'size')}", False)]
        return [_line(axis, product.size.get(axis), _missing(product, "size")) for axis in "xyz"]
    series = product.series
    section = (series.width, series.height)
    width, height = ("not published" if q is None else _number(q.value) for q in section)
    lines = [_line("length", product.length, _missing(product, "length")),
             (f"section: {width} x {height} mm (see the series)", any(q and q.estimated for q in section))]
    if series.cross_section_reference == "centres" and any(section):
        lines.append(("width and height are between chord centres", False))
    return lines


def _missing(product: Product, fact: str) -> str:
    """What the sheet says in the place of an absent figure of the fact."""
    return "not recorded (see notes)" if fact in not_recorded_names(product) else "not published"


def _line(name: str, quantity: Quantity | None, missing: str) -> tuple[str, bool]:
    """The line of one figure of a product, and whether it is marked as an estimate."""
    if quantity is None:
        return f"{name}: {missing}", False
    return f"{name}: {_figure(quantity)}", quantity.estimated


def _marked(product: Product, gen: Generated | None) -> str:
    """The line of what is not published, not recorded or estimated, or "" if there is nothing."""
    estimated = sorted(estimated_quantities(product) | set(gen.estimated if gen else ()))
    bars = product.series.end_plate_bars
    if product.kind == "junction" and is_chamfered(product.series):
        estimated_words = _WORDS_CUT_BLOCK
    elif bars == CORNERS:
        estimated_words = _WORDS_CORNERS
    elif bars == "top-bottom":
        estimated_words = _WORDS_HORIZONTAL
    else:
        # A copy: some lines below set single words.
        estimated_words = dict(_WORDS_TWO_BARS if bars in TWO_BARS else _WORDS)
    if bars == CLIPPED_CORNERS:
        estimated_words = _WORDS_TWO_BARS | {
            "end_plate_bar": "width between the diagonal edges of each corner plate",
            "end_plate_inset": "inset of each corner plate from both outside faces",
            "end_plate_return": "depth of the returns on the corner plates",
            "frame_centres": "frame and tie positions and single joining orientation",
            "frame_cutback": "distance from the chord axis to the flat on the frame and tie tubes",
            "diagonal_spans": "start and end positions of the side diagonals",
        }
        if product.cross_faces:
            estimated_words["cross_positions"] = "positions of the cross tubes"
    if product.series.cross_tubes == "alternating-frames" and product.cross_positions is not None:
        estimated_words = estimated_words | {
            "cross_positions": "positions of the intermediate frames and tie pairs",
            "frame_centres": "positions of the end frames",
        }
    if product.series.receiver_rings == 0:
        estimated_words = _WORDS | {"receiver_profile": "shape of the receiver"}
    if product.series.frame_plate_thickness is not None:
        estimated_words = estimated_words | {"frame_centres": "positions of the two end frame plates"}
    if product.series.plan_brace_od is not None and product.series.receiver_rings is not None:
        estimated_words = estimated_words | {
            "diagonal_spans": "start and end positions of the side diagonals",
            "top_spans": _WORDS["top_spans"] if product.bottom_spans else _WORDS["plan_spans"],
            "first_diagonal": "direction of the first side diagonal",
        }
    if product.series.cross_tubes in ("bottom", "ladder", "top-ladder"):
        rails = {"bottom": "bottom rails", "ladder": "ladder rungs", "top-ladder": "top ladder rungs"}[
            product.series.cross_tubes]
        faces = "side and bottom" if product.series.cross_tubes == "top-ladder" else "side"
        estimated_words = estimated_words | {
            "cross_od": f"diameter of the {rails}",
            "cross_wall": f"wall thickness of the {rails}",
            "cross_positions": f"positions of the {rails}",
            "diagonal_spans": f"start and end positions of the {faces} diagonals",
            "first_top_diagonal": "direction of the first diagonal on top",
        }
    if product.series.stack_plate is not None or product.series.alternating_forks:
        estimated_words = estimated_words | {
            "fork_root_radius": "radius at the root of the slot",
            "fork_outer_floor": "distance from the chord axis to the upper recess floor",
            "cross_positions": "positions of the alternating upper and lower ties",
        }
    if product.series.cross_tubes in ("paired-frames", "full-frames"):
        estimated_words = estimated_words | {
            "fork_root_radius": "radius at the root of the slot",
            "cross_positions": "positions of the paired upper and lower ties",
            "frame_cutback": "distance from the chord axis to the flat on the frame and tie tubes",
        }
    if product.series.cross_tubes in ("leg-sockets", "square-sockets", "video-sockets"):
        estimated_words = estimated_words | {"cross_positions": "positions of intermediate posts and upper ties"}
    if product.series.cross_tubes == "rolling-frames":
        estimated_words = estimated_words | {
            "fork_reach": "projection of the forks beyond their pin plane",
            "fork_root_radius": "radius at the root of the slot",
            "cross_positions": "positions of the complete intermediate frames",
        }
    if product.series.cross_tubes == "cable-ladder":
        estimated_words = estimated_words | {
            "internal_frames": "positions of the inclined supports",
            "cross_positions": "positions of the square bottom rails",
            "frame_cutback": "distance from the chord axis to the saddle flat",
            "fork_root_radius": "radius at the root of the slot",
        }
    if product.series.pin_layout == "horizontal-mixed":
        estimated_words["side_hole_pitch"] = "spacing from the first to the second retaining pin"
    if product.series.tongue_reach is not None:
        estimated_words = estimated_words | {"fork_reach": "distance from the pin to the fork tip"}
    if product.series.cross_tubes == "raised-backbone":
        estimated_words["cross_positions"] = "positions of the frames supporting the raised centre rail"
    if product.series.cross_tubes == "full-frames":
        estimated_words["cross_positions"] = "positions of the complete intermediate frames"
        if not product.section_braces:
            estimated_words["section_braces"] = "absence of internal diagonals"
    if product.series.stack_offset is not None:
        estimated_words = estimated_words | {"stack_width": "width across the diagonal foot"}
        if product.series.backbone_od is not None or product.series.end_plate is not None:
            estimated_words["cross_positions"] = "positions of the paired upper and lower ties"
    notes = [f"{label}: {', '.join(words.get(name, name) for name in names)}"
             for label, names, words in (("Not published", not_published_names(product), _WORDS_LEFT_OUT),
                                         ("published but not recorded", not_recorded_names(product), _WORDS_LEFT_OUT),
                                         ("estimated", estimated, estimated_words))
             if names]
    return f"! {'; '.join(notes)}" if notes else ""


def _number(value: float) -> str:
    """The value as recorded, every digit of it, without trailing zeros or an exponent."""
    # repr is the shortest text that reads back as the same number.
    text = format(Decimal(repr(value)), "f")
    return text.rstrip("0").rstrip(".") if "." in text else text


def _wrap(text: str, width: int, break_long_words: bool = True) -> list[str]:
    """SVG does not wrap text, so this does; an ID or a part number is not broken at its hyphens."""
    return textwrap.wrap(text, width, break_long_words=break_long_words, break_on_hyphens=False)


def _style(is_marked: bool) -> tuple[str, str]:
    """The fill and class of a line of text."""
    return (_MARKED, "marked") if is_marked else ("#000000", "")


def _text(x: int, y: int, text: str, size: int, fill: str = "#000000", kind: str = "") -> str:
    named = f" class={_attribute(kind)}" if kind else ""
    return f'<text x="{x}" y="{y}" font-size="{size}" fill="{fill}"{named}>{escape(_clean(text))}</text>'


def _attribute(value: str) -> str:
    return quoteattr(_clean(value))


def _clean(text: str) -> str:
    return _UNWRITABLE.sub("\ufffd", text)
