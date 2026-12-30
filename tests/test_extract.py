"""Reply handling in the single-call extractor, with a fake client (no API)."""

import base64
from types import SimpleNamespace

import pytest

from battery_passport import extract as ex


@pytest.mark.parametrize(
    "stop, content, message",
    [
        ("refusal", [], "stop_reason=refusal"),
        ("refusal", [SimpleNamespace(type="text", text="{}")], "stop_reason=refusal"),
        ("end_turn", [SimpleNamespace(type="thinking", thinking="")], "no text"),
        ("max_tokens", [SimpleNamespace(type="text", text='{"general": {}}')], "cut off"),
    ],
)
def test_unusable_reply_raises_extraction_error(monkeypatch, tmp_path, stop, content, message):
    # Regression: a reply with no text block used to raise a bare StopIteration.
    pdf = tmp_path / "a.pdf"
    pdf.write_bytes(b"%PDF-1.4")
    reply = SimpleNamespace(stop_reason=stop, content=content)
    client = SimpleNamespace(messages=SimpleNamespace(create=lambda **kw: reply))
    monkeypatch.setattr(ex.anthropic, "Anthropic", lambda: client)
    with pytest.raises(ex.ExtractionError, match=message):
        ex.extract(pdf)


def test_extract_parses_the_reply_stamps_document_id_and_reports_usage(monkeypatch, tmp_path):
    pdf = tmp_path / "a.pdf"
    pdf.write_bytes(b"%PDF-1.4")
    content = [
        SimpleNamespace(type="thinking", thinking=""),
        SimpleNamespace(type="text", text='```json\n{"general": {"model": {"value": "X"}}}\n```'),
    ]
    usage = SimpleNamespace(input_tokens=10, output_tokens=5)
    reply = SimpleNamespace(stop_reason="end_turn", content=content, usage=usage)
    calls = []
    client = SimpleNamespace(messages=SimpleNamespace(create=lambda **kw: calls.append(kw) or reply))
    monkeypatch.setattr(ex.anthropic, "Anthropic", lambda: client)
    result, used = ex.extract(pdf)
    source = calls[0]["messages"][0]["content"][0]["source"]
    assert base64.standard_b64decode(source["data"]) == b"%PDF-1.4"
    assert result == {"general": {"model": {"value": "X", "document_id": "a.pdf"}}}
    assert used == {"input_tokens": 10, "output_tokens": 5}


@pytest.mark.parametrize("text", ["not json", "[1, 2]"])
def test_reply_that_is_not_a_json_object_is_rejected(text):
    with pytest.raises(ex.ExtractionError):
        ex.parse_json_object(text)
