"""Convert stated units to passport units (Day 6). Plain Python, no AI.

Target units follow docs/field_map.md (the Battery Pass data model: kg, Ah, kWh, ohm, degC, years).
The stated value, unit and quote are never changed; the converted value is added next to them.
Only unit scaling happens here. Nothing is calculated from other fields (a "0.5C" rate is not turned
into amps) and text values are not parsed: those get a note instead.
"""

import copy
import unicodedata

from .validate import iter_raw_evidence

_CURRENT = {"A": 1, "mA": 1000}
_VOLTAGE = {"V": 1, "mV": 1000}
_TEMPERATURE = {"degC": 1, "°C": 1}
_PERCENT = {"%": 1}

# field path -> (target unit, {stated unit: what to divide by}). Unit keys are case-sensitive on
# purpose: "mΩ" and "MΩ" differ by nine orders of magnitude.
CONVERSIONS = {
    "general.weight": ("kg", {"kg": 1, "Kg": 1, "g": 1000}),
    "performance.rated_capacity": ("Ah", {"Ah": 1, "mAh": 1000}),
    "performance.nominal_voltage": ("V", _VOLTAGE),
    "performance.min_voltage": ("V", _VOLTAGE),
    "performance.max_voltage": ("V", _VOLTAGE),
    "performance.rated_energy": ("kWh", {"kWh": 1, "KWh": 1, "Wh": 1000}),
    "performance.max_charge_current": ("A", _CURRENT),
    "performance.max_discharge_current": ("A", _CURRENT),
    "performance.internal_resistance": ("ohm", {"ohm": 1, "Ω": 1, "mOhm": 1000, "mΩ": 1000}),
    "performance.self_discharge_rate": ("%/month", {"%/month": 1}),
    "performance.round_trip_efficiency": ("%", _PERCENT),
    "durability.cycle_life": ("cycles", {"cycles": 1, "Cycles": 1}),
    "durability.end_of_life_threshold": ("%", _PERCENT),
    "durability.calendar_life": ("years", {"years": 1, "year": 1}),
    "operating_conditions.charge_temperature": ("degC", _TEMPERATURE),
    "operating_conditions.discharge_temperature": ("degC", _TEMPERATURE),
    "operating_conditions.storage_temperature": ("degC", _TEMPERATURE),
}


def _convert(path: str, value, unit) -> tuple[dict | None, str | None]:
    """({"value", "unit"}, None) if converted, else (None, why not)."""
    target, divisors = CONVERSIONS[path]
    if isinstance(value, str):
        return None, "value is text, not a number"
    if unit is None:
        return None, "no unit stated"
    stated = unicodedata.normalize("NFKC", unit).strip()  # ℃ -> °C, ohm sign -> Greek omega
    if path == "durability.end_of_life_threshold" and stated.startswith("%"):
        stated = "%"  # "% of initial capacity": the basis stays visible in the stated unit
    if stated not in divisors:
        return None, f"cannot convert {unit!r} to {target}"
    divisor = divisors[stated]
    if isinstance(value, dict):
        converted = {k: v / divisor for k, v in value.items() if v is not None}
    else:
        converted = value / divisor
    return {"value": converted, "unit": target}, None


def normalize(result: dict) -> dict:
    """A copy of the result where each convertible field also has "normalized": {value, unit}.

    A field with a value that can't be converted gets "normalize_note" instead. Fields with no
    target unit (text, dimensions) are left as they are.
    """
    out = copy.deepcopy(result)
    for key, ev in iter_raw_evidence(out):
        path = key.split("[")[0]
        if path not in CONVERSIONS or ev.get("value") is None:
            continue
        converted, note = _convert(path, ev["value"], ev.get("unit"))
        if converted:
            ev["normalized"] = converted
        else:
            ev["normalize_note"] = note
    return out
