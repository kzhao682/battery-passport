"""Reply handling in the single-call extractor, with a fake client (no API)."""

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
