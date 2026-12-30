"""Building the demo files (make demo): table-driven, no API, no real PDFs."""

import json

import pytest

from battery_passport import demo


def setup(tmp_path, monkeypatch, outputs):
    monkeypatch.chdir(tmp_path)
    (tmp_path / "outputs").mkdir()
    for stem in outputs:
        (tmp_path / "outputs" / f"{stem}.json").write_text(json.dumps({"id": stem}))
    monkeypatch.setattr(demo, "label_files", lambda: ["a.pdf", "b.pdf"])


@pytest.mark.parametrize("problems", [[], ["general.model: quote not on page 1"]])
def test_each_labelled_file_gets_its_output_and_quote_check(tmp_path, monkeypatch, problems):
    setup(tmp_path, monkeypatch, ["a", "b", "unlabelled"])
    monkeypatch.setattr(demo, "verify_quotes", lambda result, pdf: (problems, 1))
    assert [p.name for p in demo.build()] == ["a.json", "b.json"]
    saved = json.loads((tmp_path / "demo" / "b.json").read_text())
    assert saved == {"result": {"id": "b"}, "problems": problems}


@pytest.mark.parametrize("outputs", [[], ["a"]])
def test_a_missing_output_stops_the_build_and_writes_nothing(tmp_path, monkeypatch, outputs):
    setup(tmp_path, monkeypatch, outputs)
    monkeypatch.setattr(demo, "verify_quotes", lambda result, pdf: ([], 1))
    with pytest.raises(FileNotFoundError):
        demo.build()
    assert not (tmp_path / "demo").exists()
