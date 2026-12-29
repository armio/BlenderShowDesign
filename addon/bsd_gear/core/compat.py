"""Whether two ends match, where the connection points of a piece are, and how many ways round a joint fits."""

import math

from .props import read_float, read_json
from .text import is_text

# Unit vectors whose cross product is shorter than this are parallel.
_PARALLEL = 1e-6
# No joint has more positions than this; a point that says so was edited, and they are not all tried.
_MOST_TURNS = 360


def matches(a, b) -> bool:
    """Whether `a` and `b` name the same maker and the same connection system."""
    system = _system(a)
    return system is not None and system == _system(b)


def ends_fit(moving: dict, target: dict) -> bool:
    """Forks and tongues fit only each other. All other point names are labels."""
    a, b = moving["name"], target["name"]
    if a == "fork":
        return b == "tongue"
    if a == "tongue":
        return b == "fork"
    return b not in ("fork", "tongue")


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


def shared_turns(moving: dict, target: dict) -> int:
    """How many equally spaced positions about its direction the joint of two connection points has."""
    fewer, more = sorted((_turns(moving), _turns(target)))
    return fewer if more % fewer == 0 else 1


def _turns(point: dict) -> int:
    """The `turns` of `point`, or 1 unless it is a usable whole number."""
    turns = point.get("turns")
    # A boolean is an int to Python, but not a number of positions.
    return turns if type(turns) is int and 1 <= turns <= _MOST_TURNS else 1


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
