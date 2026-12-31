"""Mesh generators in plain Python. All lengths are in metres."""

import math
from collections.abc import Iterator
from dataclasses import dataclass, replace

from ..model import Product, Series
from .mesh import MeshData, Vec3, bounds, corner_plate, recessed_bars, ring

# The kinds of `end_plate_bars` that make a plate two bars.
TWO_BARS = ("sides", "top-bottom")
# The kind that makes a plate four parts, one in each corner of the section.
CORNERS = "corners"
# Four separate parts too, each cut off along two parallel diagonal edges.
CLIPPED_CORNERS = "clipped-corners"

SIZE_TOLERANCE_M = 0.001
# One nanometre of floating-point noise, so that a deviation of exactly the tolerance passes.
_ROUNDING_M = 1e-9
# An outside width and height closer than this make a square section.
_SQUARE_M = 0.0001


@dataclass(frozen=True)
class Connection:
    name: str
    pos: Vec3
    dir: Vec3
    up: Vec3
    # The number of equally spaced positions about `dir` in which the joint can be drawn.
    turns: int


@dataclass(frozen=True)
class Generated:
    standard: MeshData
    simple: MeshData
    symbol: tuple[tuple[tuple[float, float], ...], ...]
    connections: tuple[Connection, ...]
    expected_lo: Vec3
    expected_hi: Vec3
    estimated: tuple[str, ...]


def size_errors(gen: Generated) -> list[str]:
    """Why either mesh does not fill the expected box to within the tolerance."""
    errors = []
    for label, mesh in (("standard", gen.standard), ("simple", gen.simple)):
        # Neither has a bounding box: min and max pass over a NaN.
        if not mesh.vertices:
            errors.append(f"{label} mesh: has no vertices")
            continue
        if not all(math.isfinite(c) for vertex in mesh.vertices for c in vertex):
            errors.append(f"{label} mesh: has a coordinate that is not a finite number")
            continue
        lo, hi = bounds(mesh)
        for end, actual, expected in (("min", lo, gen.expected_lo), ("max", hi, gen.expected_hi)):
            for axis, got, want in zip("xyz", actual, expected):
                if abs(got - want) > SIZE_TOLERANCE_M + _ROUNDING_M:
                    errors.append(f"{label} mesh: {axis} {end} is {got:.4f} m, expected {want:.4f} m")
    return errors


def section_outside(series: Series) -> tuple[float, float]:
    """Outside width and height across the chords, excluding enlarged end fittings."""
    if series.chord_pitch is not None:
        outside = (series.chord_pitch.value + series.chord_od.value) / 1000
        return outside, outside
    width, height = series.width.value / 1000, series.height.value / 1000
    if series.cross_section_reference == "centres":
        chord_od = series.chord_od.value / 1000
        width, height = width + chord_od, height + chord_od
    return width, height


def frame_inset(series: Series) -> float:
    """How far in from each end of a straight the centre line of its end frame is, in metres."""
    # The frame stands behind the plate, half its own depth in from the inner face.
    thickness = 0.0 if series.end_plate is None else series.end_plate.value / 1000
    depth = series.brace_od if series.cross_od is None else series.cross_od
    if series.end_frame_depth is not None:
        depth = series.end_frame_depth
    return thickness + depth.value / 1000 / 2


def panel_count(product: Product) -> int:
    """How many panels a straight is drawn with: the number of the record, else an estimate."""
    if product.brace_panels is not None:
        return product.brace_panels
    if product.panel_nodes:
        return len(product.panel_nodes) - 1
    series = product.series
    if series.brace_pitch is None:
        _, height = section_outside(series)
        panels = max(1, round(product.length.value / 1000 / height))
    else:
        # Halves go up, which round() would not do.
        panels = max(1, math.floor(product.length.value / series.brace_pitch.value + 0.5))
    every = series.frame_every
    # An estimate fills whole bays.
    return panels if every is None else every * max(1, round(panels / every))


def joint_turns(series: Series) -> int:
    """How many ways round a truss of this series joins another.

    Plates with bars on two sides meet bar on bar: two. Else four if the section is square, and two if not.
    Four corner parts count as a square: their outer holes stand on a square, whatever the inner ones do.
    """
    if series.stack_plate is not None:
        return 1  # Leave the stacking blocks underneath, even for a square section.
    if series.cross_tubes == "alternating-frames" and series.upper_tie_od is not None:
        return 2  # Equal ties and horizontal bars line up after a half turn.
    if series.vertical_fork_frames or series.alternating_forks or series.cross_tubes in ("ladder", "top-ladder", "alternating-frames", "leg-sockets", "square-sockets", "video-sockets"):
        # The rung face must continue on the same side of the assembly.
        return 1
    if series.pin_layout in ("top-vertical", "upper-diagonal"):
        # A half turn would change the pin axes at the mating face.
        return 1
    if series.fork_slot is not None or series.pin_layout == "horizontal":
        # A quarter turn would put the tongue across the fork slot or
        # turn all the horizontal pins upright.
        return 2
    if series.end_plate_bars in TWO_BARS:
        return 2
    width, height = section_outside(series)
    return 4 if abs(width - height) < _SQUARE_M else 2


def bars_along(end_plate_bars: str | None, up: int) -> int | None:
    """Which of a plate's two directions its bars run in, or None for a ring; up lies in the direction `up`."""
    if end_plate_bars == "sides":
        return up
    return 1 - up if end_plate_bars == "top-bottom" else None


def plate_bar(series: Series) -> float:
    """The width of one bar of the connection plate, or the reach of a corner part, in metres."""
    bar = series.chord_od if series.end_plate_bar is None else series.end_plate_bar
    return bar.value / 1000


def plate_mesh(
    series: Series, axis: int, span: tuple[float, float], up: int, lo: Vec3, hi: Vec3,
    *, outer: int = 0, tube: tuple[int, tuple[float, float], float] | None = None,
) -> Iterator[MeshData]:
    """The connection plate across the main axis `axis`, cut off at the box from `lo` to `hi`.

    `outer` is which end of `span` is its outer face; `outer` and `tube` matter only to the strips of corner parts.
    """
    centres, hole = series.bolt_centres, series.bolt_hole
    bolts = None if centres is None or hole is None else (centres.value / 1000, hole.value / 1000)
    if series.end_plate_bars == CORNERS:
        inner, back = series.bolt_centres_inner, series.end_plate_return
        return corner_plate(axis, span, *section_outside(series), series.chord_od.value / 1000, plate_bar(series),
                            lo, hi, up, bolts, None if inner is None else inner.value / 1000,
                            back=0.0 if back is None else back.value / 1000, outer=outer, tube=tube)
    if series.end_plate_recess is not None:
        return recessed_bars(axis, span, *section_outside(series), plate_bar(series), lo, hi, up, bolts,
                             series.chord_od.value / 2000, series.end_plate_recess.value / 1000)
    return ring(axis, span, *section_outside(series), plate_bar(series), lo, hi,
                bars_along(series.end_plate_bars, up), bolts)


def rectangle(x0: float, y0: float, x1: float, y1: float) -> tuple[tuple[float, float], ...]:
    """A closed polyline of the plan symbol around the rectangle between two corners."""
    return ((x0, y0), (x1, y0), (x1, y1), (x0, y1), (x0, y0))


def generate(product: Product) -> Generated:
    """The model of `product`, from the generator for its profile and kind."""
    generator = _generator(product)
    if generator is None:
        raise NotImplementedError(f"no generator for profile {product.series.profile!r}, kind {product.kind!r}")
    made = generator(product)
    if product.cross_positions == ():
        # No frame or tie stands between the ends, so there are no places to estimate.
        made = replace(made, estimated=tuple(name for name in made.estimated if name != "cross_positions"))
    return made


def has_generator(product: Product) -> bool:
    """Whether `generate` supports the product's profile and kind."""
    return _generator(product) is not None


def _generator(product: Product):
    # Imported here because the generators import from this module.
    from .junction import generate_junction
    from .truss_box import generate_straight

    generators = {("box", "straight"): generate_straight, ("box", "junction"): generate_junction}
    return generators.get((product.series.profile, product.kind))
