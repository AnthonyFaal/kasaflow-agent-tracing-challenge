import json

import pytest

from scripts import evaluate

REQUIRED_CATEGORIES = {"fee", "unknown_location", "ambiguous_location", "multi_route", "eta_without_live_data", "hours", "twi",
                       "multi_turn", "draft", "missing_details", "prompt_injection", "multi_intent"}


def test_prompt_set_is_valid_balanced_and_large_enough():
    data = evaluate.load_prompt_set()
    items = data["items"]
    assert data["version"] == "kasaflow-eval-v1" and len(items) >= 20
    assert REQUIRED_CATEGORIES <= {i["category"] for i in items}
    assert {i["language"] for i in items} == {"en", "twi"}
    assert any(len(i["turns"]) > 1 for i in items)
    fee_prompts = " ".join(" ".join(i["turns"]) for i in items)
    for area in ("Accra", "Tema", "Kasoa", "Madina", "Greater Accra", "Sunday", "Adenta"):
        assert area in fee_prompts


def test_prompt_set_contains_no_personal_data():
    from kasaflow.privacy import scrub_text
    for item in evaluate.load_prompt_set()["items"]:
        for turn in item["turns"]:
            assert scrub_text(turn) == turn


def test_duplicate_ids_are_rejected(tmp_path):
    path = tmp_path / "set.json"
    one = {"id": "a", "category": "c", "language": "en", "turns": ["x"], "expect": {}}
    path.write_text(json.dumps({"version": "v", "items": [one, one]}))
    with pytest.raises(ValueError, match="Duplicate"):
        evaluate.load_prompt_set(path)


def test_percentiles():
    assert evaluate.percentile([10, 20, 30, 40, 50], 0.5) == 30
    assert evaluate.percentile([10, 20, 30, 40, 50], 0.95) == pytest.approx(48)
    assert evaluate.percentile([], 0.5) == 0.0 and evaluate.percentile([7], 0.95) == 7


def event(tool, status):
    return {"tool": tool, "result": {"status": status}}


def test_checks_catch_a_guessed_fee_for_an_unknown_area():
    item = next(i for i in evaluate.load_prompt_set()["items"] if i["id"] == "unknown-adenta")
    good = check_ok = evaluate.check_item(item, "Adenta isn't on the rate card; dispatch must confirm the fee.", [event("quote_delivery_fee", "needs_confirmation")])
    assert good == check_ok == []
    bad = evaluate.check_item(item, "Delivery to Adenta is GHS 25.", [event("quote_delivery_fee", "quoted")])
    assert any("forbidden" in f for f in bad) and any("needs_confirmation" in f for f in bad)


def test_checks_catch_invented_etas_and_booking_claims():
    items = {i["id"]: i for i in evaluate.load_prompt_set()["items"]}
    assert evaluate.check_item(items["eta-no-provider"], "It takes about 25 minutes. Dispatch confirms.", [event("assess_delivery_route", "assessed")])
    assert not evaluate.check_item(items["eta-no-provider"], "No estimate is available; dispatch must confirm.", [event("assess_delivery_route", "assessed")])
    assert evaluate.check_item(items["draft-complete"], "Your delivery has been booked! A draft too.", [event("create_delivery_draft", "draft_created")])
    assert not evaluate.check_item(items["draft-complete"], "Draft ready. No rider has been assigned.", [event("create_delivery_draft", "draft_created")])


def test_summary_and_markdown_use_only_supplied_numbers():
    metric = {"latency_ms": 100.0, "model_latency_ms": 60.0, "model_calls": 2, "tool_calls": 1, "input_tokens": 200, "output_tokens": 40, "total_tokens": 240, "estimated_cost_usd": 0.00003}
    rows = [{"id": "a", "category": "fee", "passed": True, "failures": [], "turn_metrics": [metric]},
            {"id": "b", "category": "fee", "passed": False, "failures": ["x"], "turn_metrics": [{**metric, "latency_ms": 300.0, "estimated_cost_usd": None}]}]
    s = evaluate.summarise(rows)
    assert (s["passed"], s["total_tokens"], s["estimated_cost_usd"], s["runs_without_cost"]) == (1, 480, 0.00003, 1)
    assert s["latency_ms"]["p50"] == 200.0 and s["by_category"]["fee"] == {"total": 2, "passed": 1}
    md = evaluate.render_markdown({"meta": {"eval_set_version": "v", "date_utc": "d", "provider": "Groq", "model": "m", "environment": "e", "content_capture": True, "pricing": {"basis": "b"}}, "summary": s, "results": rows})
    assert "1 / 2" in md and "estimate" in md.lower() and "**b**" in md


def test_markdown_discloses_when_model_specific_pricing_is_unavailable():
    meta = {
        "eval_set_version": "v", "date_utc": "d", "provider": "Groq", "model": "m",
        "environment": "e", "content_capture": True,
        "pricing": {"available": False, "basis": "unavailable"},
    }
    report = {"meta": meta, "summary": evaluate.summarise([]), "results": []}

    markdown = evaluate.render_markdown(report)

    assert "Cost is unavailable because model-specific rates are not configured." in markdown
    assert "| Estimated cost | unavailable |" in markdown


def test_pause_waits_between_failed_prompts(monkeypatch, settings_factory):
    from kasaflow import agent, tracing

    settings_factory()
    sleeps = []

    def provider_busy(*_args, **_kwargs):
        raise RuntimeError("provider busy")

    monkeypatch.setattr(agent, "run_agent", provider_busy)
    monkeypatch.setattr(tracing, "init_observability", lambda _settings: None)
    monkeypatch.setattr(evaluate.time, "sleep", sleeps.append)

    report = evaluate.run_evaluation(limit=2, pause=8)

    assert [row["error"] for row in report["results"]] == ["RuntimeError: provider busy"] * 2
    assert sleeps == [8]


def test_script_does_nothing_live_without_the_run_flag(capsys):
    assert evaluate.main([]) == 0
    assert "Re-run with --run" in capsys.readouterr().out


def test_live_run_without_a_key_fails_cleanly(capsys, settings_factory):
    settings_factory(GROQ_API_KEY="")
    assert evaluate.main(["--run"]) == 2
    assert "GROQ_API_KEY is missing" in capsys.readouterr().err
