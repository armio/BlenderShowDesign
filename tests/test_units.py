import pytest

from bsd_library.units import UnitError, resolution, to_si


@pytest.mark.parametrize("text,value,unit", [
    ("10 ft", 3048.0, "mm"), ("2.5 ft", 762.0, "mm"), ("12 in", 304.8, "mm"),
    ('12"', 304.8, "mm"), ("10'-0\"", 3048.0, "mm"), ("1/8 in", 3.175, "mm"),
    ("20.5 in", 520.7, "mm"), ("20 1/2 in", 520.7, "mm"), ("3 m", 3000.0, "mm"), ("290 mm", 290.0, "mm"),
    ("100 lbs", 45.359237, "kg"), ("1 lb", 0.45359237, "kg"),
    ("28 kgs", 28.0, "kg"), ("28 kg", 28.0, "kg"), ("500 W", 500.0, "W"),
])
def test_to_si(text, value, unit):
    v, u = to_si(text)
    assert u == unit and v == pytest.approx(value, abs=1e-6)


@pytest.mark.parametrize("text", ["", "ten feet", "12", "12 furlongs", "325 in (82.55 mm)"])
def test_to_si_rejects(text):
    with pytest.raises(UnitError):
        to_si(text)


def test_resolution():
    assert resolution("28 kgs") == 1.0
    assert resolution("27.7 kgs") == pytest.approx(0.1)
    assert resolution("62 lbs") == pytest.approx(0.45359237)
    assert resolution("1/8 in") == pytest.approx(3.175)
    assert resolution("10'-0\"") == pytest.approx(25.4)
