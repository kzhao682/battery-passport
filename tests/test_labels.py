import json

from battery_passport.labels import field_paths, make_template, write_templates


def test_template_covers_all_25_fields():
    paths = field_paths()
    assert len(paths) == 25
    t = make_template("X.pdf")
    for path, is_list in paths:
        group, name = path.split(".")
        assert isinstance(t[group][name], list) == is_list


def test_list_fields_match_schema():
    lists = {p for p, is_list in field_paths() if is_list}
    assert "performance.rated_capacity" in lists
    assert "general.weight" not in lists


def test_write_templates_never_overwrites_hand_labelled_work(tmp_path, monkeypatch):
    monkeypatch.chdir(tmp_path)
    (tmp_path / "evals" / "labels").mkdir(parents=True)
    files = [{"file": "a.pdf", "label_day3": True}, {"file": "b.pdf", "label_day3": True},
             {"file": "c.pdf", "label_day3": False}]
    (tmp_path / "evals" / "devset.json").write_text(json.dumps({"files": files}))
    existing = tmp_path / "evals" / "labels" / "a.json"
    existing.write_text("hand-labelled")
    written = write_templates()
    assert existing.read_text() == "hand-labelled"
    assert [p.name for p in written] == ["b.json"]
    template = json.loads(written[0].read_text())
    assert template == make_template("b.pdf")
    assert template["labelled"] is False  # a blank template must never be scored as gold
