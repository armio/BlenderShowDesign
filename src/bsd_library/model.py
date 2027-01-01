"""The typed records of the gear catalog.

The loader leaves a field as None when the file gives it the wrong type, whatever
the annotation says, and reports that in a Problem.
"""

from dataclasses import dataclass, field, replace
from pathlib import Path


@dataclass(frozen=True)
class Quantity:
    value: float
    unit: str
    published: str | None
    published_alt: str | None
    source: str | None
    page: str | None
    estimated: bool
    basis: str | None
    # The maker's weight per length, as printed, where an estimated weight is worked out from it.
    per_length: str | None = None


@dataclass(frozen=True)
class Source:
    key: str
    url: str
    title: str
    edition: str
    retrieved: str
    access: str


@dataclass(frozen=True)
class SideBrace:
    """One brace in a long side of a block: where its centre line meets those of the side's two through tubes."""

    side: str
    # Places on the through axis, in mm from the origin, at the lower tube and at the upper one.
    low: float
    high: float


@dataclass(frozen=True)
class Series:
    id: str
    brand: str
    brand_id: str
    name: str
    category: str
    profile: str
    connection_system: str
    connection_system_published: str
    joint_hardware: str
    finishes: tuple[str, ...]
    cross_section_reference: str
    width: Quantity | None
    height: Quantity | None
    chord_od: Quantity | None
    chord_wall: Quantity | None
    brace_od: Quantity | None
    diagonal_faces: str | None
    load_source: str | None
    load_page: str | None
    not_published: tuple[str, ...]
    sources: dict[str, Source]
    file: str
    brace_wall: Quantity | None = None
    brace_pitch: Quantity | None = None
    brace_verticals: bool = False
    cross_tubes: str | None = field(default=None, kw_only=True)
    end_plate: Quantity | None = None
    end_plate_bars: str | None = None
    end_plate_bar: Quantity | None = None
    bolt_centres: Quantity | None = None
    bolt_centres_vertical: Quantity | None = field(default=None, kw_only=True)
    bolt_centres_inner: Quantity | None = field(default=None, kw_only=True)
    bolt_hole: Quantity | None = None
    cross_od: Quantity | None = None
    lower_tie_od: Quantity | None = field(default=None, kw_only=True)
    upper_tie_od: Quantity | None = field(default=None, kw_only=True)
    castor_bar_height: Quantity | None = field(default=None, kw_only=True)
    far_frame_inset: Quantity | None = field(default=None, kw_only=True)
    fork_od: Quantity | None = field(default=None, kw_only=True)
    chord_corner: Quantity | None = field(default=None, kw_only=True)
    leg_height: Quantity | None = field(default=None, kw_only=True)
    capture_reach: Quantity | None = field(default=None, kw_only=True)
    capture_clip: Quantity | None = field(default=None, kw_only=True)
    capture_tab: Quantity | None = field(default=None, kw_only=True)
    gusset_wall: Quantity | None = field(default=None, kw_only=True)
    gusset_run: Quantity | None = field(default=None, kw_only=True)
    bumper_width: Quantity | None = field(default=None, kw_only=True)
    bumper_height: Quantity | None = field(default=None, kw_only=True)
    bumper_depth: Quantity | None = field(default=None, kw_only=True)
    bumper_bevel: Quantity | None = field(default=None, kw_only=True)
    bumper_neck: Quantity | None = field(default=None, kw_only=True)
    bumper_notch: Quantity | None = field(default=None, kw_only=True)
    bumper_outer: Quantity | None = field(default=None, kw_only=True)
    bumper_inner: Quantity | None = field(default=None, kw_only=True)
    bumper_hole: Quantity | None = field(default=None, kw_only=True)
    bumper_recess: Quantity | None = field(default=None, kw_only=True)
    rail_hole: Quantity | None = field(default=None, kw_only=True)
    rail_pitch: Quantity | None = field(default=None, kw_only=True)
    tie_hole: Quantity | None = field(default=None, kw_only=True)
    tie_offset: Quantity | None = field(default=None, kw_only=True)
    tie_shift: Quantity | None = field(default=None, kw_only=True)
    post_hole: Quantity | None = field(default=None, kw_only=True)
    post_offset: Quantity | None = field(default=None, kw_only=True)
    end_hole: Quantity | None = field(default=None, kw_only=True)
    end_offset: Quantity | None = field(default=None, kw_only=True)
    gusset_inner: Quantity | None = field(default=None, kw_only=True)
    gusset_outer: Quantity | None = field(default=None, kw_only=True)
    tie_pitch: Quantity | None = field(default=None, kw_only=True)
    leg_inset: Quantity | None = field(default=None, kw_only=True)
    leg_radius: Quantity | None = field(default=None, kw_only=True)
    leg_plate: Quantity | None = field(default=None, kw_only=True)
    leg_hole: Quantity | None = field(default=None, kw_only=True)
    leg_hole_pitch: Quantity | None = field(default=None, kw_only=True)
    lower_tie_drop: Quantity | None = field(default=None, kw_only=True)
    tongue_reach: Quantity | None = field(default=None, kw_only=True)
    fork_outer_radius: Quantity | None = field(default=None, kw_only=True)
    fork_crown_offset: Quantity | None = field(default=None, kw_only=True)
    castor_bar_width: Quantity | None = field(default=None, kw_only=True)
    support_width: Quantity | None = field(default=None, kw_only=True)
    support_thickness: Quantity | None = field(default=None, kw_only=True)
    support_run: Quantity | None = field(default=None, kw_only=True)
    locator_width: Quantity | None = field(default=None, kw_only=True)
    locator_drop: Quantity | None = field(default=None, kw_only=True)
    locator_radius: Quantity | None = field(default=None, kw_only=True)
    intermediate_post_od: Quantity | None = field(default=None, kw_only=True)
    section_brace_od: Quantity | None = field(default=None, kw_only=True)
    diagonal_run: Quantity | None = None
    # None and not 0 or False: the approval fingerprint leaves out only what is None.
    frame_every: int | None = None
    bay_top_od: Quantity | None = None
    bay_bottom_od: Quantity | None = None
    diagonal_foot: Quantity | None = None
    brace_inset: Quantity | None = field(default=None, kw_only=True)
    frame_inset: Quantity | None = field(default=None, kw_only=True)
    corner_gusset_leg: Quantity | None = field(default=None, kw_only=True)
    corner_gusset_thickness: Quantity | None = field(default=None, kw_only=True)
    frame_plate_thickness: Quantity | None = field(default=None, kw_only=True)
    frame_plate_size: Quantity | None = field(default=None, kw_only=True)
    frame_opening_width: Quantity | None = field(default=None, kw_only=True)
    frame_opening_height: Quantity | None = field(default=None, kw_only=True)
    frame_corner_radius: Quantity | None = field(default=None, kw_only=True)
    frame_edge_radius: Quantity | None = field(default=None, kw_only=True)
    chord_pitch: Quantity | None = field(default=None, kw_only=True)
    frame_post_inset: Quantity | None = field(default=None, kw_only=True)
    section_brace_span: Quantity | None = field(default=None, kw_only=True)
    cross_wall: Quantity | None = field(default=None, kw_only=True)
    centre_frame_setback: Quantity | None = field(default=None, kw_only=True)
    section_brace_rise: Quantity | None = field(default=None, kw_only=True)
    end_plate_recess: Quantity | None = None
    end_plate_inset: Quantity | None = None
    end_plate_height: Quantity | None = None
    end_plate_chamfer: Quantity | None = None
    end_plate_return: Quantity | None = None
    end_plate_return_height: Quantity | None = field(default=None, kw_only=True)
    end_frame_depth: Quantity | None = None
    end_frame_width: Quantity | None = None
    end_frame_setback: Quantity | None = field(default=None, kw_only=True)
    end_frame_wall: Quantity | None = field(default=None, kw_only=True)
    end_frame_cut: Quantity | None = field(default=None, kw_only=True)
    end_frame_alignment: str | None = None
    end_insert_bore: Quantity | None = field(default=None, kw_only=True)
    end_insert_depth: Quantity | None = field(default=None, kw_only=True)
    end_insert_lip: Quantity | None = field(default=None, kw_only=True)
    end_insert_clearance: Quantity | None = field(default=None, kw_only=True)
    fork_slot: Quantity | None = field(default=None, kw_only=True)
    tongue_thickness: Quantity | None = field(default=None, kw_only=True)
    fork_reach: Quantity | None = field(default=None, kw_only=True)
    fork_nose_radius: Quantity | None = field(default=None, kw_only=True)
    fork_root: Quantity | None = field(default=None, kw_only=True)
    fork_root_radius: Quantity | None = field(default=None, kw_only=True)
    fork_pin: Quantity | None = field(default=None, kw_only=True)
    fork_spotface: Quantity | None = field(default=None, kw_only=True)
    fork_fillet: Quantity | None = field(default=None, kw_only=True)
    fork_outer_floor: Quantity | None = field(default=None, kw_only=True)
    fork_inner_floor: Quantity | None = field(default=None, kw_only=True)
    tongue_root: Quantity | None = field(default=None, kw_only=True)
    tongue_root_radius: Quantity | None = field(default=None, kw_only=True)
    tongue_nose_radius: Quantity | None = field(default=None, kw_only=True)
    gusset_setback: Quantity | None = field(default=None, kw_only=True)
    gusset_width: Quantity | None = field(default=None, kw_only=True)
    gusset_plate: Quantity | None = field(default=None, kw_only=True)
    stack_inset: Quantity | None = field(default=None, kw_only=True)
    stack_width: Quantity | None = field(default=None, kw_only=True)
    stack_depth: Quantity | None = field(default=None, kw_only=True)
    backbone_od: Quantity | None = field(default=None, kw_only=True)
    backbone_rise: Quantity | None = field(default=None, kw_only=True)
    backbone_inset: Quantity | None = field(default=None, kw_only=True)
    backbone_wall: Quantity | None = field(default=None, kw_only=True)
    stack_hole_shift: Quantity | None = field(default=None, kw_only=True)
    stack_offset: Quantity | None = field(default=None, kw_only=True)
    stack_block_hole: Quantity | None = field(default=None, kw_only=True)
    stack_saddle_drop: Quantity | None = field(default=None, kw_only=True)
    stack_counterbore: Quantity | None = field(default=None, kw_only=True)
    stack_counterbore_depth: Quantity | None = field(default=None, kw_only=True)
    stack_plate: Quantity | None = field(default=None, kw_only=True)
    stack_bevel: Quantity | None = field(default=None, kw_only=True)
    stack_lip: Quantity | None = field(default=None, kw_only=True)
    stack_foot: Quantity | None = field(default=None, kw_only=True)
    stack_hole_pitch: Quantity | None = field(default=None, kw_only=True)
    stack_hole: Quantity | None = field(default=None, kw_only=True)
    stack_countersink: Quantity | None = field(default=None, kw_only=True)
    stack_sink_depth: Quantity | None = field(default=None, kw_only=True)
    fork_shank: Quantity | None = field(default=None, kw_only=True)
    plan_brace_od: Quantity | None = field(default=None, kw_only=True)
    plan_brace_wall: Quantity | None = field(default=None, kw_only=True)
    receiver_rings: int | None = None
    receiver_length: Quantity | None = None
    receiver_od: Quantity | None = None
    receiver_bore: Quantity | None = None
    pin_offset: Quantity | None = None
    pin_hole: Quantity | None = None
    pin_exit: Quantity | None = None
    # For blocks with chamfered plates, where they differ from the straights.
    block_frame_depth: Quantity | None = None
    block_frame_width: Quantity | None = None
    block_end_chamfer: Quantity | None = None
    pin_layout: str | None = field(default=None, kw_only=True)
    insert_cap_offset: Quantity | None = field(default=None, kw_only=True)
    insert_cap_diameter: Quantity | None = field(default=None, kw_only=True)
    # Pairs of (distance from the end, radius), both in mm.
    receiver_outer_profile: tuple[tuple[float, float], ...] = ()
    receiver_inner_profile: tuple[tuple[float, float], ...] = ()

    @property
    def independent_corner_ties(self) -> bool:
        """Round end frames with four corner plates and independently placed ties."""
        return (self.end_plate_bars == "clipped-corners" and self.cross_tubes is None
                and self.backbone_od is None and self.stack_plate is None)

    @property
    def alternating_forks(self) -> bool:
        """Horizontal forks and single alternating cross tubes without stacking blocks."""
        return self.cross_tubes == "alternating" and self.fork_slot is not None and self.stack_plate is None

    @property
    def vertical_fork_frames(self) -> bool:
        """Gusseted frames with horizontal pin axes."""
        if self.pin_layout == "horizontal-mixed":
            return self.cross_tubes in ("paired-frames", "cable-ladder", "raised-backbone")
        return self.cross_tubes in ("paired-frames", "full-frames", "rolling-frames") and self.pin_layout == "horizontal"


@dataclass(frozen=True)
class Product:
    id: str
    series: Series
    kind: str
    name: str
    part_numbers: tuple[str, ...]
    finish: str | None = field(default=None, kw_only=True)
    length: Quantity | None
    size: dict[str, Quantity]
    extent: dict[str, Quantity]
    ways: tuple[str, ...]
    brace_panels: int | None
    # Measured positions of the two end frame centres in mm from the start end.
    frame_centres: tuple[float, ...] = field(default=(), kw_only=True)
    # All panel boundaries, including the first and last, in mm from the start end.
    panel_nodes: tuple[float, ...] = field(default=(), kw_only=True)
    # Independent boundaries for the top and bottom faces of a matching pair.
    top_panel_nodes: tuple[float, ...] = field(default=(), kw_only=True)
    panel_run: float | None = field(default=None, kw_only=True)
    # Shift the bottom and +Y face diagonals along X by this many mm.
    opposed_panel_offset: float | None = field(default=None, kw_only=True)
    bend_radius: Quantity | None = field(default=None, kw_only=True)
    end_bend: bool = field(default=False, kw_only=True)
    # Measured receiver or plate dimensions that vary for this straight.
    end_fitting: dict[str, Quantity | tuple[tuple[float, float], ...]] | None = field(default=None, kw_only=True)
    # Sizes specific to this straight in place of common series sizes.
    insert_cap_offset: Quantity | None = field(default=None, kw_only=True)
    insert_cap_diameter: Quantity | None = field(default=None, kw_only=True)
    insert_cap_layout: str | None = field(default=None, kw_only=True)
    # A slotted insert cap has an annular face, an angular gap and a bevel, both angles in degrees.
    insert_cap_inner_diameter: Quantity | None = field(default=None, kw_only=True)
    insert_cap_slot_angle: float | None = field(default=None, kw_only=True)
    insert_cap_bevel_angle: float | None = field(default=None, kw_only=True)
    # A through pin behind the receiver, at the insert cap position.
    side_hole_diameter: Quantity | None = field(default=None, kw_only=True)
    side_hole_inset: Quantity | None = field(default=None, kw_only=True)
    side_hole_pitch: Quantity | None = field(default=None, kw_only=True)
    side_hole_last_pitch: Quantity | None = field(default=None, kw_only=True)
    side_hole_bore: Quantity | None = field(default=None, kw_only=True)
    insert_pin_hole: Quantity | None = field(default=None, kw_only=True)
    insert_pin_shank: Quantity | None = field(default=None, kw_only=True)
    # Individual intervals on the bottom and +Y faces, paired with panel_nodes on top and -Y.
    opposite_spans: tuple[tuple[float, float], ...] = field(default=(), kw_only=True)
    diagonal_spans: tuple[tuple[float, float], ...] = field(default=(), kw_only=True)
    # Diagonals on top, or on both horizontal faces with separate plan brace sizes.
    # Axial distances in mm from the start end.
    top_spans: tuple[tuple[float, float], ...] = field(default=(), kw_only=True)
    # The bottom follows the top unless it has its own axial spans.
    bottom_spans: tuple[tuple[float, float], ...] = field(default=(), kw_only=True)
    # Distance from a chord axis to the flat tube cut in the frame, in mm.
    omit_gussets: bool = field(default=False, kw_only=True)
    frame_cutback: Quantity | None = field(default=None, kw_only=True)
    second_section_brace_od: Quantity | None = field(default=None, kw_only=True)
    plate_corner_cut: Quantity | None = field(default=None, kw_only=True)
    plate_edge_radius: Quantity | None = field(default=None, kw_only=True)
    bolt_edge_radius: Quantity | None = field(default=None, kw_only=True)
    bolt_edge_bevel: Quantity | None = field(default=None, kw_only=True)
    plate_return_radius: Quantity | None = field(default=None, kw_only=True)
    # The inset and optional front round of the diagonal edges of each corner plate.
    corner_plate_offset: Quantity | None = field(default=None, kw_only=True)
    corner_plate_radius: Quantity | None = field(default=None, kw_only=True)
    corner_plate_gap: Quantity | None = field(default=None, kw_only=True)
    internal_frames: tuple[float, ...] = field(default=(), kw_only=True)
    # Pivot x from the start and y from the centreline (mm), then yaw in degrees.
    castors: tuple[tuple[float, float, float], ...] = field(default=(), kw_only=True)
    castor_diameter: Quantity | None = field(default=None, kw_only=True)
    castor_tie_wall: Quantity | None = field(default=None, kw_only=True)
    rail_starts: tuple[float, ...] = field(default=(), kw_only=True)
    rail_counts: tuple[int, ...] = field(default=(), kw_only=True)
    leg_bore: Quantity | None = field(default=None, kw_only=True)
    leg_front: Quantity | None = field(default=None, kw_only=True)
    leg_rear: Quantity | None = field(default=None, kw_only=True)
    castor_trail: Quantity | None = field(default=None, kw_only=True)
    castor_stud_height: Quantity | None = field(default=None, kw_only=True)
    rolling_height: Quantity | None = field(default=None, kw_only=True)
    # Spans of the top and bottom diagonals, measured from the first pin plane in mm.
    plan_spans: tuple[tuple[float, float], ...] = field(default=(), kw_only=True)
    # Signed offsets along Y at the start and end of each side diagonal, in mm.
    side_offsets: tuple[tuple[float, float], ...] = field(default=(), kw_only=True)
    # Cross tubes, bottom rails or ladder rungs in mm from the start end.
    # None follows the pattern, () gives no pairs.
    cross_positions: tuple[float, ...] | None = field(default=None, kw_only=True)
    # On round end frames with corner plates, omitted faces give a pair at every position.
    cross_faces: tuple[str, ...] = field(default=(), kw_only=True)
    diagonal_cut: str | None = field(default=None, kw_only=True)
    first_diagonal: str | None = field(default=None, kw_only=True)
    first_top_diagonal: str | None = field(default=None, kw_only=True)
    # Where the braces inside a straight are, in mm from its start end. Passed by name, so that it can stand here.
    section_braces: tuple[float, ...] = field(default=(), kw_only=True)
    first_section_brace: str | None = field(default=None, kw_only=True)
    section_directions: tuple[str, ...] = field(default=(), kw_only=True)
    diagonal_directions: tuple[str, ...] = field(default=(), kw_only=True)
    weight: Quantity | None
    power: Quantity | None
    status: str
    status_reason: str | None
    rev: int
    discontinued: bool
    not_published: tuple[str, ...]
    notes: str | None
    # Facts the maker prints a figure for and the record leaves out; `notes` says why.
    not_recorded: tuple[str, ...] = ()
    # The tubes of a block along this axis run through from face to face.
    through: str | None = None
    # The braces in the long sides of a block.
    side_braces: tuple[SideBrace, ...] = field(default=(), kw_only=True)


def effective_series(product: Product) -> Series:
    """Use this straight's end fitting or insert cap sizes where they vary within the series."""
    series = replace(product.series, **product.end_fitting) if product.end_fitting else product.series
    if product.insert_cap_offset is not None or product.insert_cap_diameter is not None:
        return replace(series, insert_cap_offset=product.insert_cap_offset, insert_cap_diameter=product.insert_cap_diameter)
    return series


@dataclass(frozen=True)
class Problem:
    level: str  # "error" or "warning"
    file: str
    id: str | None
    message: str


@dataclass(frozen=True)
class Catalog:
    series: tuple[Series, ...]
    products: tuple[Product, ...]
    problems: tuple[Problem, ...]
    raw_keys: dict[str, tuple[tuple[str | None, str], ...]]
    # What was approved: {id: {"rev": int, "fingerprint": str}}.
    approved: dict[str, dict] = field(default_factory=dict)
    # The folder it was loaded from, for messages about the catalog as a whole.
    folder: Path = field(default=Path("catalog"), compare=False)
    # Series IDs inferred from the paths of files that could not be read.
    unread_series: frozenset[str] = frozenset()
