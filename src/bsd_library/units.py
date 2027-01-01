"""Read a figure as its maker publishes it and give it in SI units."""

import re

MM_PER_IN = 25.4
MM_PER_FT = 304.8
KG_PER_LB = 0.45359237
_QUOTE_MARKS = str.maketrans({"‘": "'", "’": "'", "“": '"', "”": '"'})

_UNITS = {
    "ft": (MM_PER_FT, "mm"),
    "foot": (MM_PER_FT, "mm"),
    "feet": (MM_PER_FT, "mm"),
    "'": (MM_PER_FT, "mm"),
    "\u2032": (MM_PER_FT, "mm"),
    "in": (MM_PER_IN, "mm"),
    "inch": (MM_PER_IN, "mm"),
    "inches": (MM_PER_IN, "mm"),
    '"': (MM_PER_IN, "mm"),
    "\u2033": (MM_PER_IN, "mm"),
    "m": (1000.0, "mm"),
    "cm": (10.0, "mm"),
    "mm": (1.0, "mm"),
    "lb": (KG_PER_LB, "kg"),
    "kg": (1.0, "kg"),
    "kgs": (1.0, "kg"),
    "W": (1.0, "W"),
}
_METRIC = ("m", "cm", "mm", "kg", "kgs", "W")

# Digits, or digits in threes with a comma before each three ("1,219").
_WHOLE = r"(?:[1-9]\d{0,2}(?:,\d{3})+|\d+)"
# A decimal, a fraction or a mixed number (with a space or hyphen).
_NUMBER = rf"(?:(?:{_WHOLE}(?: +|-))?\d+/\d+|{_WHOLE}(?:\.\d+)?|\.\d+)"
# Pounds are printed in any letter case, with or without a full stop.
_UNIT = "|".join([r"(?i:lb(?:s|mass)?)\.?", *(re.escape(name) for name in _UNITS if name != "lb")])
_SIMPLE = re.compile(rf"({_NUMBER}) *({_UNIT})", re.ASCII)
_FEET_INCHES = re.compile(
    rf"""({_WHOLE}) *(?:['\u2032] *(?:- *)?|(?:ft|foot|feet) +)({_NUMBER}) *(?:["\u2033]|in|inch|inches)""",
    re.ASCII,
)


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


def weight_per_length(published: str) -> float:
    """Return a published weight per length, such as "3.2 kg/m", in kilograms per millimetre."""
    # The weight can be a fraction, so the length unit stands after the last slash.
    weight, slash, name = published.translate(_QUOTE_MARKS).rpartition("/")
    factor, unit = _UNITS.get(name.strip(" "), (None, None))
    if slash and unit == "mm":
        try:
            value, _, weight_unit = _parse(weight.rstrip(" "))
        except UnitError:
            weight_unit = None
        if weight_unit == "kg":
            return value / factor
    raise UnitError(f"cannot read figure: {published!r}")


def _parse(published: str) -> tuple[float, float, str]:
    """Return value, step and SI unit."""
    # Keep typographic foot and inch marks in the catalog alongside the SI value.
    published = published.translate(_QUOTE_MARKS)
    # Tube sizes can use a hyphen between whole inches and a proper fraction.
    if mixed := re.fullmatch(r'(\d+)-(\d+)/(\d+) *(?:"|″|in|inch|inches)', published, re.ASCII):
        whole, top, bottom = map(int, mixed.groups())
        if not 0 < top < bottom:
            raise UnitError(f"cannot read figure: {published!r}")
        return (whole + top / bottom) * MM_PER_IN, MM_PER_IN / bottom, "mm"
    if match := _FEET_INCHES.fullmatch(published):
        feet, inches = match.groups()
        value, step = _number(inches, published)
        if value >= 12:
            raise UnitError(f"cannot read figure: {published!r}")
        return int(feet.replace(",", "")) * MM_PER_FT + value * MM_PER_IN, step * MM_PER_IN, "mm"
    # A single comma with two decimal places cannot be a thousands separator.
    # Keep both digits for resolution(), including a trailing zero.
    if re.fullmatch(rf"\d+,\d{{2}} *(?:{_UNIT})", published, re.ASCII):
        published = published.replace(",", ".")
    if match := _SIMPLE.fullmatch(published):
        number, name = match.groups()
        # Fractions are not printed with metric units, so a hyphen there is something else.
        if "-" in number and name in _METRIC:
            raise UnitError(f"cannot read figure: {published!r}")
        value, step = _number(number, published)
        if name[0] in "lL":
            name = "lb"
        factor, unit = _UNITS[name]
        return value * factor, step * factor, unit
    raise UnitError(f"cannot read figure: {published!r}")


def _number(text: str, published: str) -> tuple[float, float]:
    """Return the value of a matched number and the step it is printed to."""
    text = text.replace(",", "")
    if "/" in text:
        *whole, fraction = text.replace("-", " ").split()
        numerator, denominator = map(int, fraction.split("/"))
        if denominator == 0:
            raise UnitError(f"cannot read figure: {published!r}")
        value = sum(map(int, whole)) + numerator / denominator
        return value, 1 / denominator
    decimals = len(text.partition(".")[2])
    return float(text), 10.0 ** -decimals
