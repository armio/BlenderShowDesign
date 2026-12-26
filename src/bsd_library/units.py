"""Read a figure as its maker publishes it and give it in SI units."""

import re

MM_PER_IN = 25.4
MM_PER_FT = 304.8
KG_PER_LB = 0.45359237

_UNITS = {
    "ft": (MM_PER_FT, "mm"),
    "in": (MM_PER_IN, "mm"),
    '"': (MM_PER_IN, "mm"),
    "m": (1000.0, "mm"),
    "mm": (1.0, "mm"),
    "lb": (KG_PER_LB, "kg"),
    "lbs": (KG_PER_LB, "kg"),
    "kg": (1.0, "kg"),
    "kgs": (1.0, "kg"),
    "W": (1.0, "W"),
}

# A decimal ("20.5"), a fraction ("1/8") or a mixed number ("20 1/2").
_NUMBER = r"(?:(?:\d+ +)?\d+/\d+|\d+(?:\.\d+)?)"
_SIMPLE = re.compile(rf"({_NUMBER}) *({'|'.join(map(re.escape, _UNITS))})", re.ASCII)
_FEET_INCHES = re.compile(rf"""(\d+) *' *- *({_NUMBER}) *\"""", re.ASCII)


class UnitError(ValueError):
    """The text is not a figure in one of the accepted forms."""


def to_si(published: str) -> tuple[float, str]:
    """Return the value of a published figure and its SI unit: "mm", "kg" or "W"."""
    value, _, unit = _parse(published)
    return value, unit


def resolution(published: str) -> float:
    """Return the SI size of the smallest step the figure is printed to."""
    _, step, _ = _parse(published)
    return step


def _parse(published: str) -> tuple[float, float, str]:
    """Return value, step and SI unit."""
    if match := _FEET_INCHES.fullmatch(published):
        feet, inches = match.groups()
        value, step = _number(inches, published)
        return int(feet) * MM_PER_FT + value * MM_PER_IN, step * MM_PER_IN, "mm"
    if match := _SIMPLE.fullmatch(published):
        number, name = match.groups()
        value, step = _number(number, published)
        factor, unit = _UNITS[name]
        return value * factor, step * factor, unit
    raise UnitError(f"cannot read figure: {published!r}")


def _number(text: str, published: str) -> tuple[float, float]:
    """Return the value of a matched number and the step it is printed to."""
    if "/" in text:
        *whole, fraction = text.split()
        numerator, denominator = map(int, fraction.split("/"))
        if denominator == 0:
            raise UnitError(f"cannot read figure: {published!r}")
        value = sum(map(int, whole)) + numerator / denominator
        return value, 1 / denominator
    decimals = len(text.partition(".")[2])
    return float(text), 10.0 ** -decimals
