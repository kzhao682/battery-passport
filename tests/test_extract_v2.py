import base64
import json
from types import SimpleNamespace
from typing import get_origin

import anthropic
import pytest

from battery_passport import extract_v2 as v2
from battery_passport.extract import ExtractionError
from battery_passport.schema import DatasheetExtraction


GROUPS = list(DatasheetExtraction.model_fields)


def _response(text, stop="end_turn"):
    """A raw messages.create() reply; text=None means no text block. Starts with a thinking block."""
    content = [SimpleNamespace(type="thinking", thinking="")]
    if text is not None:
        content.append(SimpleNamespace(type="text", text=text))
    usage = SimpleNamespace(input_tokens=10, output_tokens=5)
    return SimpleNamespace(stop_reason=stop, content=content, usage=usage)


def _empty_group(group):
    """Every field is required in the API schema: a group with all fields null / []."""
    fields = v2.api_group_model(group).model_fields
    return {n: ([] if get_origin(i.annotation) is list else None) for n, i in fields.items()}


def _fake_client(monkeypatch, create):
    client = SimpleNamespace(messages=SimpleNamespace(create=create))
    monkeypatch.setattr(v2.anthropic, "Anthropic", lambda: client)


def test_extract_v2_one_call_per_group_and_stamped(monkeypatch, tmp_path):
    pdf = tmp_path / "a.pdf"
    pdf.write_bytes(b"%PDF-1.4")
    calls = []

    def create(**kw):
        group = GROUPS[len(calls)]
        calls.append(kw)
        data = _empty_group(group)
        if group == "general":
            data["model"] = dict.fromkeys(("value", "unit", "conditions", "page", "quote", "confidence", "note"))
            data["model"].update(value="X", page=1, quote="X")
        return _response(json.dumps(data))

    _fake_client(monkeypatch, create)
    result, usage = v2.extract_v2(pdf)
    assert [c["output_config"]["format"] for c in calls] == [
        {"type": "json_schema", "schema": anthropic.transform_schema(v2.api_group_model(g))}
        for g in GROUPS
    ]
    sources = [c["messages"][0]["content"][0]["source"] for c in calls]
    assert [base64.standard_b64decode(s["data"]) for s in sources] == [b"%PDF-1.4"] * len(GROUPS)
    assert all("cache_control" not in c["messages"][0]["content"][0] for c in calls)
    assert set(result) == set(DatasheetExtraction.model_fields)
    assert result["general"]["model"]["document_id"] == "a.pdf"
    assert usage == {"input_tokens": 50, "output_tokens": 25}
    # each call's prompt lists only its own group's fields
    assert '"materials":' in calls[1]["messages"][0]["content"][1]["text"]
    assert '"general":' not in calls[1]["messages"][0]["content"][1]["text"]


@pytest.mark.parametrize(
    "stop, text, reason",
    [
        ("max_tokens", '{"manufacturer": {"val', "output may not match"),
        ("refusal", "I can't help with that.", "output may not match"),
        ("refusal", None, "output may not match"),
        ("end_turn", None, "no text"),
        ("end_turn", "not json", "does not match the schema"),
        ("end_turn", "{}", "does not match the schema"),
        ("model_context_window_exceeded", '{"manufacturer":', "does not match the schema"),
    ],
)
def test_extract_v2_raises_when_output_may_be_invalid(monkeypatch, tmp_path, stop, text, reason):
    pdf = tmp_path / "a.pdf"
    pdf.write_bytes(b"%PDF-1.4")
    _fake_client(monkeypatch, lambda **kw: _response(text, stop))
    with pytest.raises(ExtractionError, match=f"general: stop_reason={stop}; .*{reason}"):
        v2.extract_v2(pdf)


@pytest.mark.parametrize("stop", ["max_tokens", "refusal"])
def test_extract_v2_checks_stop_reason_even_if_the_reply_is_valid(monkeypatch, tmp_path, stop):
    pdf = tmp_path / "a.pdf"
    pdf.write_bytes(b"%PDF-1.4")
    reply = json.dumps(_empty_group("general"))
    _fake_client(monkeypatch, lambda **kw: _response(reply, stop))
    with pytest.raises(ExtractionError, match=f"general: stop_reason={stop}"):
        v2.extract_v2(pdf)


def test_extract_v2_failure_in_a_later_group_names_it_and_stops(monkeypatch, tmp_path):
    pdf = tmp_path / "a.pdf"
    pdf.write_bytes(b"%PDF-1.4")
    calls = []

    def create(**kw):
        calls.append(kw)
        if len(calls) == 1:
            return _response(json.dumps(_empty_group("general")))
        return _response('{"chem', "max_tokens")

    _fake_client(monkeypatch, create)
    with pytest.raises(ExtractionError, match="materials: stop_reason=max_tokens"):
        v2.extract_v2(pdf)
    assert len(calls) == 2


def test_api_schema_matches_schema_py_and_requires_every_key():
    for group, info in DatasheetExtraction.model_fields.items():
        M = v2.api_group_model(group)
        assert list(M.model_fields) == list(info.annotation.model_fields)
        assert all(f.is_required() for f in M.model_fields.values())
    ev = v2._api_evidence()
    assert "document_id" not in ev.model_fields and "quote" in ev.model_fields
    assert all(f.is_required() for f in ev.model_fields.values())
