"""Unit conversion (normalize): table-driven, no API, no PDFs."""

import copy

import pytest

from battery_passport.normalize import normalize


def one(path, value, unit):
    group, name = path.split(".")
    return {group: {name: {"value": value, "unit": unit}}}


def field(result, path):
    group, name = path.split(".")
    return result[group][name]


@pytest.mark.parametrize(
    "path, value, unit, expected, target",
    [
        ("general.weight", 5220, "g", 5.22, "kg"),
        ("performance.rated_capacity", 3500, "mAh", 3.5, "Ah"),
        ("performance.rated_energy", 896, "Wh", 0.896, "kWh"),
        ("performance.internal_resistance", {"min": 100, "max": 600}, "mΩ",
         {"min": 0.1, "max": 0.6}, "ohm"),
        ("operating_conditions.charge_temperature", {"min": None, "max": 55}, "℃",
         {"max": 55}, "degC"),
    ],
)
def test_converts_and_keeps_the_stated_value(path, value, unit, expected, target):
    result = one(path, value, unit)
    before = copy.deepcopy(result)
    out = field(normalize(result), path)
    assert out["normalized"] == {"value": expected, "unit": target}
    assert (out["value"], out["unit"]) == (value, unit)
    assert result == before  # the input is not changed


@pytest.mark.parametrize(
    "path, value, unit, note",
    [
        ("performance.max_charge_current", 0.5, "C", "cannot convert 'C' to A"),
        ("performance.self_discharge_rate", 3, "%", "cannot convert '%' to %/month"),
        ("performance.internal_resistance", 1, "MΩ", "cannot convert 'MΩ' to ohm"),
        ("general.weight", "about 5", "kg", "value is text, not a number"),
        ("general.weight", 5, None, "no unit stated"),
    ],
)
def test_unconvertible_values_get_a_note_instead(path, value, unit, note):
    out = field(normalize(one(path, value, unit)), path)
    assert out["normalize_note"] == note
    assert "normalized" not in out


@pytest.mark.parametrize(
    "path, value, unit",
    [
        ("materials.chemistry", "LFP", None),
        ("general.dimensions", {"diameter": 18, "height": 65}, "mm"),
        ("general.weight", None, "g"),
    ],
)
def test_fields_with_nothing_to_convert_are_untouched(path, value, unit):
    result = one(path, value, unit)
    assert normalize(result) == result


@pytest.mark.parametrize(
    "path, value, unit, expected, target",
    [
        ("performance.max_charge_current", 1500, "mA", 1.5, "A"),
        ("performance.nominal_voltage", 3200, "mV", 3.2, "V"),
        ("durability.end_of_life_threshold", 80, "% of initial capacity", 80, "%"),
        ("durability.cycle_life", 6000, "Cycles", 6000, "cycles"),
        ("general.weight", 5, "Kg", 5, "kg"),
    ],
)
def test_converts_unit_aliases_and_smaller_units(path, value, unit, expected, target):
    out = field(normalize(one(path, value, unit)), path)
    assert out["normalized"] == {"value": expected, "unit": target}
