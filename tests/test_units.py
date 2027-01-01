import pytest

from bsd_library.units import UnitError, resolution, to_si, weight_per_length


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


@pytest.mark.parametrize("text,value,unit", [
    ("10'", 3048.0, "mm"), ("10\u2032", 3048.0, "mm"), ('12"', 304.8, "mm"), ("12\u2033", 304.8, "mm"),
    ('5\' 6"', 1676.4, "mm"), ("5\u2032 6\u2033", 1676.4, "mm"), ('5\'6"', 1676.4, "mm"),
    ('5\' 6 1/2"', 1689.1, "mm"),
    ("62 lb.", 28.12272694, "kg"), ("62 lbs.", 28.12272694, "kg"), ("62 LBS", 28.12272694, "kg"),
    ("62 Lb", 28.12272694, "kg"), ("62 LB.", 28.12272694, "kg"),
    ("10 feet", 3048.0, "mm"), ("1 foot", 304.8, "mm"), ("12 inches", 304.8, "mm"), ("1 inch", 25.4, "mm"),
    ("30.5 cm", 305.0, "mm"),
    ("1,219 mm", 1219.0, "mm"), ("1,219.5 mm", 1219.5, "mm"), ("1,000,000 W", 1000000.0, "W"),
    ("1,000 lbs", 453.59237, "kg"), ("1,000'-0\"", 304800.0, "mm"),
])
def test_common_printed_forms(text, value, unit):
    v, u = to_si(text)
    assert u == unit and v == pytest.approx(value, abs=1e-6)


@pytest.mark.parametrize("text,plain", [
    ("0,37 m", "0.37 m"), ("6,00 m", "6.00 m"), ("1,50 kg", "1.50 kg"),
    ("8,40 kg", "8.40 kg"), ("3,67 ft", "3.67 ft"), ("5,20 lbs", "5.20 lbs"),
])
def test_decimal_comma_with_two_places_keeps_the_printed_precision(text, plain):
    assert to_si(text) == to_si(plain)
    assert resolution(text) == resolution(plain)


@pytest.mark.parametrize("text", [
    "1,5 kg", "1,2190 mm", "1234,567 mm", "0,500 kg", ",500 kg", "1,219, mm", "1.219,5 mm",
    ",50 kg", "1,50.5 kg", "1,219,50 mm", "1.219,50 mm", "1,50,000 mm",
    "5' 6", "5 6\"", "'", '"', "10 ft.", "62 kg.", "",
])
def test_what_is_still_refused(text):
    with pytest.raises(UnitError):
        to_si(text)


@pytest.mark.parametrize("foot, inch", [("’", "”"), ("‘", "“")])
def test_quotation_marks_can_stand_for_feet_and_inches(foot, inch):
    for printed, plain in [(f"7.5{foot}", "7.5 ft"), (f"1.25{inch}", "1.25 in"), (f"7{foot} 3{inch}", "7' 3\"")]:
        assert to_si(printed) == to_si(plain)
        assert resolution(printed) == resolution(plain)
    with pytest.raises(UnitError):
        to_si(f"7{inch} 3{foot}")


def test_resolution_of_the_printed_forms():
    assert resolution("10'") == pytest.approx(304.8)
    assert resolution('5\' 6"') == pytest.approx(25.4)
    assert resolution("30.5 cm") == pytest.approx(1.0)
    assert resolution("1,219 mm") == 1.0
    assert resolution("62 lb.") == pytest.approx(0.45359237)


def test_resolution():
    assert resolution("28 kgs") == 1.0
    assert resolution("27.7 kgs") == pytest.approx(0.1)
    assert resolution("62 lbs") == pytest.approx(0.45359237)
    assert resolution("1/8 in") == pytest.approx(3.175)
    assert resolution("10'-0\"") == pytest.approx(25.4)


@pytest.mark.parametrize("text,value,step", [
    (".125 in", 3.175, .0254),
    ('12-1/8"', 307.975, 3.175),
    ("10 ft 6 in", 3200.4, 25.4),
    ("2 ft 7-1/2 in", 800.1, 12.7),
    ('10\'-11 7/8"', 3349.625, 3.175),
])
def test_additional_printed_forms(text, value, step):
    assert to_si(text) == (pytest.approx(value), "mm")
    assert resolution(text) == pytest.approx(step)


@pytest.mark.parametrize("text", [
    '10\'-14"', "10 ft 12 in", '10\'-11 8/8"', '12-1/0"',
    "-.125 in", ". in", "10 ft -6 in", "12--1/8 in",
])
def test_additional_invalid_forms(text):
    with pytest.raises(UnitError):
        to_si(text)
    with pytest.raises(UnitError):
        resolution(text)


def test_pound_mass_keeps_the_printed_resolution():
    assert to_si("19.520 lbmass") == to_si("19.520 lb")
    assert resolution("19.520 lbmass") == pytest.approx(.00045359237)
    with pytest.raises(UnitError):
        to_si("19.520 lbf")


def test_inch_tube_wall_with_a_leading_decimal_point():
    assert to_si('.135"') == to_si('0.135"')
    assert resolution('.135"') == pytest.approx(.0254)
    for text in ('.', '. in', '..7"', '-.125"', ' .125"'):
        with pytest.raises(UnitError):
            to_si(text)


@pytest.mark.parametrize("printed", ['1-1/2"', '1-1/2”', '1-1/2″', '1-1/2 in', '1-1/2 inches'])
def test_hyphenated_mixed_inches(printed):
    assert to_si(printed) == to_si('1 1/2 in')
    assert resolution(printed) == resolution('1 1/2 in')


@pytest.mark.parametrize("printed", ['1-2"', '1-2/1"', '1-1/0"', '1-1/2 kg', '1-1/2 mm'])
def test_hyphen_needs_a_proper_inch_fraction(printed):
    with pytest.raises(UnitError):
        to_si(printed)


@pytest.mark.parametrize("text,kg_per_mm", [
    ("10 lbs/ft", 10 * 0.45359237 / 304.8),
    ("2.5 lb/ft", 2.5 * 0.45359237 / 304.8),
    ("4 LB./ft", 4 * 0.45359237 / 304.8),
    ("3.2 kg/m", 0.0032),
    ("3,25 kg/m", 0.00325),
    ("1/2 lb / in", 0.5 * 0.45359237 / 25.4),
    ("6 lbs/'", 6 * 0.45359237 / 304.8),
    ("6 lbs/\u2019", 6 * 0.45359237 / 304.8),
])
def test_weight_per_length(text, kg_per_mm):
    assert weight_per_length(text) == pytest.approx(kg_per_mm)


@pytest.mark.parametrize("text", [
    "19 lbs", "lbs/ft", "ft/19 lbs", "19 lbs/2 ft", "19 lbs/ft 2", "19 lbs/kg", "19 ft/ft", "5 ft 3 in/ft",
    "19 lbs/FT", "19 lbs/ft/ft", "19 lbs per ft", "", "1/0 lb/ft",
])
def test_weight_per_length_rejects(text):
    with pytest.raises(UnitError) as error:
        weight_per_length(text)
    assert str(error.value) == f"cannot read figure: {text!r}"
