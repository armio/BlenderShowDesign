"""The totals of a selection, and how the add-on writes a quantity."""

import math
from collections.abc import Iterable
from dataclasses import dataclass
from decimal import ROUND_HALF_UP, Context, Decimal, localcontext

from .props import is_gear, read_float, read_json
from .text import is_text

RIGGING_NOTE = "Weights are totals of catalog figures. A qualified person must check any rigging."
POUNDS_PER_KG = 2.2046226218
# The types of the modifiers that can repeat a piece. The library adds none.
_REPEATING_MODIFIERS = {"ARRAY", "MIRROR", "NODES"}
# The ways a parent can put a copy of each of its children at many places on itself.
_REPEATING_INSTANCES = {"VERTS", "FACES"}
# A scale this close to 1 is float noise.
_SCALE_NOISE = 0.0001
# A float's shortest text can reach 309 digits before the point or 324 after it.
# Keep both ends of that range in a sum, with room for repeated pieces.
_DIGITS = 700


@dataclass(frozen=True)
class Summary:
    count: int
    other: int
    weight_kg: float
    power_w: float
    without_weight: int
    uncounted: int
    scaled: int = 0
    estimated_weight: int = 0


def summarise(objs: Iterable) -> Summary:
    """The totals of `objs`: Blender objects, or anything with `.get`."""
    count = other = without_weight = uncounted = scaled = estimated_weight = 0
    # Add the same decimal figures that _rounded reads. A float sum can fall
    # just short of a half depending on the order of the pieces.
    totals = Context(prec=_DIGITS)
    weight_kg = power_w = Decimal(0)
    # Whether each collection seen so far holds gear, so that its many instances are not each searched.
    holding: dict = {}
    for obj in objs:
        gear = is_gear(obj)
        if gear:
            count += 1
            weight = read_positive(obj, "bsd_weight_kg")
            if weight is None:
                without_weight += 1
            else:
                weight_kg = totals.add(weight_kg, Decimal(repr(weight)))
                estimated_weight += _weight_may_be_estimated(obj)
            power = read_positive(obj, "bsd_power_w")
            if power is not None:
                power_w = totals.add(power_w, Decimal(repr(power)))
            scaled += is_scaled(obj)
        else:
            other += 1
        uncounted += _may_be_more(obj, gear, holding)
    return Summary(count, other, float(weight_kg), float(power_w), without_weight, uncounted, scaled,
                   estimated_weight)


def _weight_may_be_estimated(obj) -> bool:
    if obj.get("bsd_estimated") in (None, ""):
        return False
    names = read_texts(obj, "bsd_estimated")
    # A list that cannot be read does not show that the weight is the maker's figure, so it counts.
    return names is None or "weight" in names


def is_scaled(obj) -> bool:
    """Whether `obj` is scaled, in world space if it has a world matrix. A mirrored one is."""
    matrix = getattr(obj, "matrix_world", None)
    if matrix is None:
        scales = tuple(getattr(obj, "scale", ()))
    else:
        x, y, z = axes = [[matrix[row][column] for row in range(3)] for column in range(3)]
        scales = [math.hypot(*axis) for axis in axes]
        # Mirrored: as `Matrix.to_scale` does, every scale is then taken as negative.
        if sum(x[i] * (y[i - 2] * z[i - 1] - y[i - 1] * z[i - 2]) for i in range(3)) < 0:
            scales = [-scale for scale in scales]
    return any(abs(scale - 1) > _SCALE_NOISE for scale in scales)


def _may_be_more(obj, gear: bool, holding: dict) -> bool:
    """Whether `obj` may stand for more gear than was counted for it."""
    if gear and (any(modifier.type in _REPEATING_MODIFIERS for modifier in getattr(obj, "modifiers", ()))
                 or getattr(getattr(obj, "parent", None), "instance_type", None) in _REPEATING_INSTANCES):
        return True
    return _holds_gear(getattr(obj, "instance_collection", None), holding)


def _holds_gear(collection, holding: dict) -> bool:
    """Whether there is gear in `collection`, or in a collection instanced inside it, to any depth.

    `holding` has the answers already worked out, and is given the new ones.
    """
    if collection is None:
        return False
    first = _key(collection)
    waiting, visited = [collection], set()
    while waiting and first not in holding:
        collection = waiting.pop()
        if collection is None:
            continue
        key = _key(collection)
        if key in visited:
            continue
        visited.add(key)
        if key in holding:
            if holding[key]:
                holding[first] = True
            continue
        for inside in getattr(collection, "all_objects", ()):
            if is_gear(inside):
                holding[key] = holding[first] = True
                break
            waiting.append(getattr(inside, "instance_collection", None))
    if first not in holding:
        # All that can be reached was searched, so none of it holds gear.
        holding.update(dict.fromkeys(visited, False))
    return holding[first]


def _key(collection) -> int:
    # Blender may give a new Python object for the same collection each time, so go by its address.
    return collection.as_pointer() if hasattr(collection, "as_pointer") else id(collection)


def read_positive(obj, key: str) -> float | None:
    """The number property `key`, or None if there is no number above zero.

    The library writes no other, so anything else was edited or damaged.
    """
    number = read_float(obj, key)
    return number if number is not None and number > 0 else None


def read_texts(obj, key: str) -> list[str] | None:
    """The list of texts in the JSON property `key`, or None if it holds anything else."""
    default = []
    items = read_json(obj, key, default)
    if items is default or not all(is_text(item) for item in items):
        return None
    return items


def format_number(value: float, decimals: int) -> str:
    """`value` with up to `decimals` decimals, at least one, and no trailing zeros."""
    text = _rounded(value, decimals)
    return text.rstrip("0").rstrip(".") if "." in text else text


def _rounded(value: float, decimals: int) -> str:
    """`value` with `decimals` decimals, halves going up as they do in the shortest text of the number."""
    # A total of very large weights is infinite, and has no digits to round.
    if not math.isfinite(value):
        return str(value)
    with localcontext() as context:
        context.prec = _DIGITS
        return f"{Decimal(repr(value)).quantize(Decimal(1).scaleb(-decimals), ROUND_HALF_UP):f}"


def format_weight(kg: float) -> str:
    return f"{format_number(kg, 2)} kg ({_rounded(kg * POUNDS_PER_KG, 1)} lb)"


def format_power(watts: float) -> str:
    return f"{format_number(watts, 1)} W"
