import json

from battery_passport.evaluate import main, run, score_field, summarize, values_equal


def e(value, unit=None, page=1, **kw):
    return {"value": value, "unit": unit, "page": page, **kw}


def test_correct_and_page():
    r = score_field(e(3.2, "V", page=6), e(3.2, "V", page=5))
    assert r["correct"] == 1 and r["page_total"] == 1 and r["page_ok"] == 0


def test_wrong_missed_hallucinated():
    assert score_field(e(3.2, "V"), e(3.3, "V"))["wrong"] == 1
    assert score_field(e(3.2, "V"), None)["missed"] == 1
    assert score_field(e(None), e(5, "g"))["hallucinated"] == 1
    assert score_field(e(None), None)["both_null"] == 1


def test_unit_mismatch_is_wrong():
    assert score_field(e(280, "Ah"), e(280, "mAh"))["wrong"] == 1


def test_list_field_matches_entries_independently():
    gold = [e(900, "A"), e(3000, "A")]
    out = [e(3000, "A"), e(900, "A"), e(50, "A")]
    r = score_field(gold, out)
    assert (r["correct"], r["hallucinated"], r["missed"]) == (2, 1, 0)


def test_dimensions_and_range():
    assert values_equal({"width": 1.0, "height": 2.0}, {"height": 2, "width": 1, "length": None})
    assert not values_equal({"min": 0, "max": 55}, {"min": 0, "max": 60})


def test_gold_matches_itself_perfectly():
    g = e(3.2, "V")
    s = summarize({"performance.nominal_voltage": score_field(g, g)})
    assert s["recall"] == 1 and s["precision"] == 1


def test_wording_differences_do_not_count_as_wrong_for_descriptive_fields():
    path = "materials.chemistry"
    for gold, out in [
        ("LFP (lithium iron phosphate)", "Lithium iron phosphate (LFP)"),
        ("LFP", "LFP (lithium iron phosphate)"),
        ("Na-ion", "Sodium-ion (Na-ion)"),
    ]:
        assert score_field(e(gold), e(out), path)["correct"] == 1, (gold, out)
    assert score_field(e("Shenzhen Z Co.,Ltd."), e("Shenzhen Z Co., Ltd. (深圳)"), "general.manufacturer")["correct"] == 1


def test_loose_matching_still_rejects_different_things():
    assert score_field(e("GWL a.s."), e("Winston"), "general.manufacturer")["wrong"] == 1
    assert score_field(e("Cell, prismatic"), e("LYP type battery cell"), "general.battery_type")["wrong"] == 1
    assert score_field(e("NMC"), e("LFP"), "materials.chemistry")["wrong"] == 1


def test_model_number_stays_strict_and_unpathed_calls_stay_strict():
    assert score_field(e("LF280K"), e("LF280K-2"), "general.model")["wrong"] == 1
    assert score_field(e("LFP"), e("LFP (lithium iron phosphate)"))["wrong"] == 1


def test_ohm_symbol_and_spelled_out_unit_match():
    for symbol in ("mΩ", "mΩ"):  # Greek capital omega and the ohm sign
        assert score_field(e(0.25, "mOhm"), e(0.25, symbol))["correct"] == 1
    assert score_field(e(0.25, "mOhm"), e(0.25, "Ω"))["wrong"] == 1


def test_battery_type_only_needs_the_same_form_factor():
    path = "general.battery_type"
    for out in [
        "Cell, cylindrical (18650), Na-ion",
        "Cylindrical rechargeable lithium ion battery",
        "Na-ion cylindrical cell (18650), High Rate type",
    ]:
        assert score_field(e("Cell, cylindrical"), e(out), path)["correct"] == 1, out


def test_battery_type_rejects_other_form_factor_assembly_or_none():
    path = "general.battery_type"
    for out in ["Cell, prismatic", "Cylindrical battery pack", "LYP type battery cell", "Prismatic or cylindrical cell"]:
        assert score_field(e("Cell, cylindrical"), e(out), path)["wrong"] == 1, out


def test_missing_output_fails_the_eval_and_saves_nothing(tmp_path, monkeypatch):
    # Regression: a missing output was left out of the totals, so a partial run looked complete.
    monkeypatch.chdir(tmp_path)
    labels, outputs = tmp_path / "evals" / "labels", tmp_path / "outs"
    labels.mkdir(parents=True)
    outputs.mkdir()
    gold = json.dumps({"labelled": True, "general": {"model": {"value": "X"}}})
    (labels / "a.json").write_text(gold)
    (labels / "b.json").write_text(gold)
    (outputs / "a.json").write_text(gold)
    assert main(["--outputs-dir", "outs"]) == 1
    assert not (tmp_path / "evals" / "results" / "outs.json").exists()

    (outputs / "b.json").write_text(gold)
    assert main(["--outputs-dir", "outs"]) == 0
    assert (tmp_path / "evals" / "results" / "outs.json").exists()


def test_run_totals_recall_precision_and_page_accuracy_across_files(tmp_path):
    def save(folder, name, general, materials=None, performance=None, **top):
        folder.mkdir(exist_ok=True)
        data = {"general": general, "materials": materials or {}, "performance": performance or {}}
        (folder / name).write_text(json.dumps({**data, **top}))

    labels, outputs = tmp_path / "labels", tmp_path / "outputs"
    # a: 1 correct, 1 wrong, 1 missed, 1 extra
    save(labels, "a.json", {"model": e("X"), "weight": e(5, "g")},
         performance={"nominal_voltage": e(3.2, "V")}, labelled=True)
    save(outputs, "a.json", {"model": e("X"), "weight": e(6, "g")}, materials={"chemistry": e("LFP")})
    # b: 3 correct (one on the wrong page), 2 extra
    save(labels, "b.json", {"model": e("Y"), "weight": e(7, "g")},
         performance={"nominal_voltage": e(3.6, "V", page=3)}, labelled=True)
    save(outputs, "b.json", {"model": e("Y"), "weight": e(7, "g")},
         materials={"chemistry": e("NMC"), "cathode_material": e("NMC811")},
         performance={"nominal_voltage": e(3.6, "V", page=4)})
    # c: an unlabelled template must not be scored
    save(labels, "c.json", {"model": e("Z")}, labelled=False)
    save(outputs, "c.json", {})

    res = run(labels_dir=labels, outputs_dir=outputs)
    o = res["overall"]
    assert sorted(res["files"]) == ["a", "b"]
    assert (o["correct"], o["wrong"], o["missed"], o["hallucinated"]) == (4, 1, 1, 3)
    assert o["recall"] == 4 / 6 and o["precision"] == 4 / 8 and o["page_accuracy"] == 3 / 4
