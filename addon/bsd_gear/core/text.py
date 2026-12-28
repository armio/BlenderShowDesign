"""Which values are text that Blender can show."""


def is_text(value) -> bool:
    """Whether `value` is a text that Blender takes: it refuses half of a surrogate pair."""
    if not isinstance(value, str):
        return False
    try:
        value.encode("utf-8")
    except UnicodeEncodeError:
        return False
    return True
