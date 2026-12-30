from battery_passport.validate import iter_raw_evidence, validate, verify_quotes

GOOD = {
    "general": {"manufacturer": {"value": "EVE", "page": 1, "quote": "EVE Energy"}},
    "performance": {
        "nominal_voltage": {"value": 3.2, "unit": "V", "page": 6, "quote": "Typical Voltage 3.2V"},
        "internal_resistance": [{"value": {"min": 0.1, "max": 0.6}, "page": 6, "quote": "0.1~0.6"}],
    },
}


def test_good_result_has_no_problems():
    assert validate(GOOD) == []


def test_empty_result_is_valid():
    assert validate({}) == []


def test_null_value_without_quote_is_fine():
    assert validate({"general": {"model": {"value": None}}}) == []


def test_text_where_a_number_is_required_is_flagged():
    bad = {"performance": {"nominal_voltage": {"value": "3.2 V typical", "page": 1, "quote": "x"}}}
    problems = validate(bad)
    assert len(problems) == 1
    assert "performance.nominal_voltage" in problems[0] and "expected a number" in problems[0]


def test_text_is_fine_where_text_is_allowed():
    ok = {"materials": {"chemistry": {"value": "LFP", "page": 1, "quote": "LFP"}}}
    assert validate(ok) == []


def test_value_without_page_or_quote_is_flagged():
    problems = validate({"general": {"manufacturer": {"value": "EVE"}}})
    assert problems == ["general.manufacturer: has a value but no page/quote"]


def test_wrong_key_inside_a_range_is_rejected_once_per_field():
    bad = {"operating_conditions": {"charge_temperature": {"value": {"minn": 0}}}}
    problems = validate(bad)
    # The Union (number | text | Range | Dimensions) reports one error per member; we keep one.
    assert len(problems) == 1
    assert problems[0].startswith("operating_conditions.charge_temperature.value")


def test_iter_raw_evidence_paths_and_malformed_input():
    result = {
        "a": {"x": {"value": 1}, "y": [{"value": 2}, "junk", {"value": 3}], "z": None, "w": 5},
        "b": "not a dict",
    }
    assert [path for path, _ in iter_raw_evidence(result)] == ["a.x", "a.y[0]", "a.y[2]"]


def test_unknown_group_and_field_names_are_flagged():
    # Regression: Pydantic silently ignores extra keys, so a typo used to pass.
    result = {"general": {"manufactuer": {"value": "EVE"}}, "perfomance": {}}
    assert validate(result) == ["general.manufactuer: unknown field", "perfomance: unknown group"]


def test_unknown_names_are_reported_alongside_shape_errors():
    result = {"general": {"manufactuer": None, "model": {"unit": "x"}}}
    problems = validate(result)
    assert "general.manufactuer: unknown field" in problems
    assert any(p.startswith("general.model.value") for p in problems)


def _write_pdf(path, pages):
    """A minimal text PDF, one line per page, so no third-party datasheet is needed."""
    n = len(pages)
    objs = ["<< /Type /Catalog /Pages 2 0 R >>",
            f"<< /Type /Pages /Count {n} /Kids [{' '.join(f'{4 + 2 * i} 0 R' for i in range(n))}] >>",
            "<< /Type /Font /Subtype /Type1 /BaseFont /Helvetica >>"]
    for i, text in enumerate(pages):
        stream = f"BT /F1 12 Tf 20 100 Td ({text}) Tj ET"
        objs.append("<< /Type /Page /Parent 2 0 R /MediaBox [0 0 300 200] "
                    f"/Resources << /Font << /F1 3 0 R >> >> /Contents {5 + 2 * i} 0 R >>")
        objs.append(f"<< /Length {len(stream)} >>\nstream\n{stream}\nendstream")
    out, offsets = "%PDF-1.4\n", []
    for i, obj in enumerate(objs, 1):
        offsets.append(len(out))
        out += f"{i} 0 obj\n{obj}\nendobj\n"
    xref = "".join(f"{o:010} 00000 n \n" for o in offsets)
    out += (f"xref\n0 {len(objs) + 1}\n0000000000 65535 f \n{xref}"
            f"trailer\n<< /Size {len(objs) + 1} /Root 1 0 R >>\nstartxref\n{len(out)}\n%%EOF")
    path.write_bytes(out.encode("ascii"))


def test_verify_quotes_reads_each_page_of_a_pdf(tmp_path):
    pdf = tmp_path / "a.pdf"
    _write_pdf(pdf, ["Cover sheet", "Typical Voltage 3.2V"])
    field = {"value": 3.2, "page": 2, "quote": "Typical Voltage 3.2V"}
    assert verify_quotes({"g": {"f": field}}, pdf) == ([], 1)
    problems, _ = verify_quotes({"g": {"f": {**field, "page": 1}}}, pdf)
    assert "found on page [2]" in problems[0]
