"""The typed records of the gear catalog.

The loader leaves a field as None when the file gives it the wrong type, whatever
the annotation says, and reports that in a Problem.
"""

from dataclasses import dataclass, field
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
    bolt_hole: Quantity | None = None
    cross_od: Quantity | None = None
    diagonal_run: Quantity | None = None
    # None and not 0 or False: the approval fingerprint leaves out only what is None.
    frame_every: int | None = None
    bay_top_od: Quantity | None = None
    bay_bottom_od: Quantity | None = None
    diagonal_foot: Quantity | None = None
    bolt_centres_inner: Quantity | None = None
    brace_inset: Quantity | None = field(default=None, kw_only=True)
    end_plate_recess: Quantity | None = None
    end_plate_inset: Quantity | None = None
    end_plate_height: Quantity | None = None
    end_plate_chamfer: Quantity | None = None
    end_plate_return: Quantity | None = None
    end_frame_depth: Quantity | None = None
    end_frame_width: Quantity | None = None
    end_frame_alignment: str | None = None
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


@dataclass(frozen=True)
class Product:
    id: str
    series: Series
    kind: str
    name: str
    part_numbers: tuple[str, ...]
    length: Quantity | None
    size: dict[str, Quantity]
    extent: dict[str, Quantity]
    ways: tuple[str, ...]
    brace_panels: int | None
    # All panel boundaries, including the first and last, in mm from the start end.
    panel_nodes: tuple[float, ...] = field(default=(), kw_only=True)
    panel_run: float | None = field(default=None, kw_only=True)
    first_diagonal: str | None = field(default=None, kw_only=True)
    # Where the braces inside a straight are, in mm from its start end. Passed by name, so that it can stand here.
    section_braces: tuple[float, ...] = field(default=(), kw_only=True)
    first_section_brace: str | None = field(default=None, kw_only=True)
    section_directions: tuple[str, ...] = field(default=(), kw_only=True)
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
