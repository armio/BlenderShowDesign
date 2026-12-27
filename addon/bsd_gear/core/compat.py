"""Whether two ends match, and where the connection points of a piece are."""

import math

from .props import read_float, read_json
from .text import is_text

# Unit vectors whose cross product is shorter than this are parallel.
_PARALLEL = 1e-6


def matches(a, b) -> bool:
    """Whether `a` and `b` name the same maker and the same connection system."""
    system = _system(a)
    return system is not None and system == _system(b)


def describe(obj) -> str:
    """The maker and connection system of `obj`, as a report names them."""
    system = _system(obj)
    return "unknown" if system is None else " / ".join(system)


def _system(obj) -> tuple[str, str] | None:
    """The maker and connection system of `obj`, or None unless it names both."""
    system = (obj.get("bsd_connection_maker"), obj.get("bsd_connection_system"))
    return system if all(is_text(value) and value for value in system) else None


def read_connections(obj) -> list[dict] | None:
    """The connection points of `obj`, or None unless every one of them can be used."""
    points = read_json(obj, "bsd_connections", [])
    return points if points and all(_is_point(point) for point in points) else None


def _is_point(point) -> bool:
    if not isinstance(point, dict) or not is_text(point.get("name")):
        return False
    if not all(_is_vector(point.get(key)) for key in ("pos", "dir", "up")):
        return False
    direction, up = unit(point["dir"]), unit(point["up"])
    if direction is None or up is None:
        return False
    (ax, ay, az), (bx, by, bz) = direction, up
    return math.hypot(ay * bz - az * by, az * bx - ax * bz, ax * by - ay * bx) > _PARALLEL


def _is_vector(value) -> bool:
    return (
        isinstance(value, list)
        and len(value) == 3
        and all(read_float({"number": number}, "number") is not None for number in value)
    )


def unit(vector) -> tuple[float, float, float] | None:
    """`vector`, three finite numbers, at length 1; None if it has no length."""
    largest = max(abs(number) for number in vector)
    if not largest:
        return None
    # Scaled down first, so that the length of very large numbers is still finite.
    scaled = [number / largest for number in vector]
    length = math.hypot(*scaled)
    return tuple(number / length for number in scaled)
