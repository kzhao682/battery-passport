"""The table behind the upload page (table_rows): table-driven, no API, no browser."""

from types import SimpleNamespace

import pytest

from battery_passport import app
from battery_passport.app import table_rows
from battery_passport.labels import field_paths

PATH = "performance.rated_capacity"
TWO_ENTRIES = {"performance": {"rated_capacity": [
    {"value": 3000, "unit": "mAh", "page": 1, "quote": "a"},
    {"value": 2900, "unit": "mAh", "page": 2, "quote": "b"},
]}}


@pytest.mark.parametrize(
    "problems, statuses",
    [
        (None, ["quote not checked", "quote not checked"]),
        ([], ["quote found", "quote found"]),
        ([f"{PATH}[1]: quote not on page 2"], ["quote found", "CHECK QUOTE"]),
    ],
)
def test_each_entry_shows_its_own_quote_status(problems, statuses):
    rows = [r for r in table_rows(TWO_ENTRIES, problems) if r["field"] == PATH]
    assert [r["status"] for r in rows] == statuses
    assert [(r["value"], r["unit"], r["normalized"], r["page"]) for r in rows] == [
        ("3000", "mAh", "3 Ah", 1),
        ("2900", "mAh", "2.9 Ah", 2),
    ]


@pytest.mark.parametrize(
    "result",
    [
        {},
        {"general": {"weight": None}},
        {"general": {"weight": {"value": None}}},
        {"performance": {"rated_capacity": []}},
    ],
)
def test_every_unstated_field_is_listed_as_a_gap(result):
    rows = table_rows(result, [])
    assert [r["field"] for r in rows] == [path for path, _ in field_paths()]
    assert {r["status"] for r in rows} == {"not stated"}


@pytest.mark.parametrize(
    "path, value, unit, column, expected",
    [
        ("operating_conditions.charge_temperature", {"min": 0.0, "max": 55.0}, "degC",
         "value", "min 0, max 55"),
        ("operating_conditions.charge_temperature", {"min": 0.0, "max": 55.0}, "degC",
         "normalized", "min 0, max 55 degC"),
        ("performance.nominal_voltage", 3.2, "V", "quote", "Typical 3.2V"),
        ("performance.self_discharge_rate", 3, "%", "normalized",
         "cannot convert '%' to %/month"),
    ],
)
def test_row_columns(path, value, unit, column, expected):
    group, name = path.split(".")
    evidence = {"value": value, "unit": unit, "page": 1, "quote": "Typical 3.2V"}
    rows = table_rows({group: {name: evidence}}, [])
    assert next(r for r in rows if r["field"] == path)[column] == expected


@pytest.mark.parametrize(
    "upload_name, presses, expected_calls",
    [
        ("a.pdf", [False], 0),  # nothing is sent until the button is pressed
        ("a.pdf", [True], 1),
        ("a.pdf", [True, True], 1),  # a paid result is reused
        ("a.pdf", [True, False], 1),  # and shown without pressing again
        ("../a.pdf", [True], 1),  # an uploaded name can't choose the folder
    ],
)
def test_upload_only_calls_the_api_when_asked(
    tmp_path, monkeypatch, upload_name, presses, expected_calls
):
    monkeypatch.chdir(tmp_path)
    (tmp_path / "temp").mkdir()
    monkeypatch.setattr(app.tempfile, "tempdir", str(tmp_path / "temp"))
    calls, shown = [], []

    def fake_extract(pdf_path):
        calls.append(pdf_path)
        return {}, {"input_tokens": 1, "output_tokens": 1}

    upload = SimpleNamespace(name=upload_name, getvalue=lambda: b"%PDF-1.4")
    monkeypatch.setattr(app, "extract", fake_extract)
    monkeypatch.setattr(app, "show_result", lambda result, pdf_path: shown.append(result))
    monkeypatch.setattr(app.st, "file_uploader", lambda *a, **kw: upload)
    for pressed in presses:
        monkeypatch.setattr(app.st, "button", lambda *a, **kw: pressed)
        app.upload_view()

    assert len(calls) == expected_calls
    assert all(c.name == "a.pdf" and ".." not in c.parts for c in calls)
    assert len(list(tmp_path.glob("outputs/app/*.json"))) == expected_calls
    assert len(shown) == (len(presses) if expected_calls else 0)


@pytest.mark.parametrize(
    "setting, views",
    [
        (None, ["demo"]),
        ("", ["demo"]),
        ("0", ["demo"]),
        ("true", ["demo"]),  # only exactly "1" turns extraction on
        ("1", ["upload"]),
    ],
)
def test_upload_is_only_offered_when_extraction_is_allowed(monkeypatch, setting, views):
    monkeypatch.delenv("ALLOW_EXTRACT", raising=False)
    if setting is not None:
        monkeypatch.setenv("ALLOW_EXTRACT", setting)
    opened = []
    for name in ("demo", "saved", "upload"):
        monkeypatch.setattr(app, f"{name}_view", lambda name=name: opened.append(name))
    monkeypatch.setattr(app.st, "radio", lambda *a, **kw: "Upload a PDF")
    app.main()
    assert opened == views
