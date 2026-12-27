"""The totals of a selection, and how the add-on writes a quantity."""

from collections.abc import Iterable
from dataclasses import dataclass

from .props import is_gear, read_float

RIGGING_NOTE = "Weights are totals of catalog figures. A qualified person must check any rigging."
POUNDS_PER_KG = 2.2046226218
# The types of the modifiers that can repeat a piece. The library adds none.
_REPEATING_MODIFIERS = {"ARRAY", "NODES"}


@dataclass(frozen=True)
class Summary:
    count: int
    other: int
    weight_kg: float
    power_w: float
    without_weight: int
    uncounted: int


def summarise(objs: Iterable) -> Summary:
    """The totals of `objs`: Blender objects, or anything with `.get`."""
    count = other = without_weight = uncounted = 0
    weight_kg = power_w = 0.0
    for obj in objs:
        gear = is_gear(obj)
        if gear:
            count += 1
            weight = read_positive(obj, "bsd_weight_kg")
            if weight is None:
                without_weight += 1
            else:
                weight_kg += weight
            power_w += read_positive(obj, "bsd_power_w") or 0.0
        else:
            other += 1
        uncounted += _may_be_more(obj, gear)
    return Summary(count, other, weight_kg, power_w, without_weight, uncounted)


def _may_be_more(obj, gear: bool) -> bool:
    """Whether `obj` may stand for more gear than was counted for it."""
    if gear and any(modifier.type in _REPEATING_MODIFIERS for modifier in getattr(obj, "modifiers", ())):
        return True
    collection = getattr(obj, "instance_collection", None)
    return collection is not None and any(is_gear(inside) for inside in collection.all_objects)


def read_positive(obj, key: str) -> float | None:
    """The number property `key`, or None if there is no number above zero.

    The library writes no other, so anything else was edited or damaged.
    """
    number = read_float(obj, key)
    return number if number is not None and number > 0 else None


def format_number(value: float, decimals: int) -> str:
    """`value` with up to `decimals` decimals, at least one, and no trailing zeros."""
    return f"{value:.{decimals}f}".rstrip("0").rstrip(".")


def format_weight(kg: float) -> str:
    return f"{format_number(kg, 2)} kg ({kg * POUNDS_PER_KG:.1f} lb)"


def format_power(watts: float) -> str:
    return f"{format_number(watts, 1)} W"
