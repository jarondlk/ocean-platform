from decimal import Decimal
import pytest
from evaluation.model_benchmark.runner import Budget, Variant, token_cost, reservation


def test_budget_refuses_before_dispatch_and_does_not_mutate_reservation():
    budget = Budget(yen="1000", yen_per_usd="160", cloud_reserve_yen="500")
    budget.reserve(Decimal("2"))
    before = budget.reserved_usd
    with pytest.raises(RuntimeError, match="ceiling"):
        budget.reserve(Decimal("1"))
    assert budget.reserved_usd == before


def test_cost_counts_thinking_as_output_and_priority_full_rate():
    v = Variant("test", "gemini-3.8-flash", "LOW", "answer", 1600, "priority")
    assert token_cost(v, 10000, 2000) == Decimal("0.054")


def test_reservation_includes_utf8_schema_and_framing():
    v = Variant("test", "gemini-3.5-flash-lite", "MINIMAL", "planner", 1600)
    case = {"prompt": "女川", "schema": {"type": "object"}}
    assert reservation(v, case) > token_cost(v, len(case["prompt"].encode()), 1600)


def test_unsupported_long_input_cannot_use_short_context_rate():
    v = Variant("test", "gemini-3.1-pro-preview", "LOW", "answer", 1600)
    with pytest.raises(ValueError):
        token_cost(v, 200001, 0)


def test_budget_rejects_missing_cloud_allowance():
    with pytest.raises(ValueError):
        Budget(yen="500", yen_per_usd="160")


def test_budget_keeps_prior_phase_reservations():
    budget = Budget(
        yen="1000", yen_per_usd="160", cloud_reserve_yen="500", prior_reserved_usd="2"
    )
    with pytest.raises(RuntimeError):
        budget.reserve(Decimal("1"))
    assert budget.reserved_usd == Decimal("2")


def test_capture_restores_process_hooks_after_failure(monkeypatch):
    import config
    import orchestration.settings_planner as planner
    from db import connection
    from evaluation.model_benchmark import capture

    old_catalog, old_runtime, old_auto = (
        planner.planner_catalog,
        planner.get_model_runtime,
        config.AUTO_SETTINGS_ENABLED,
    )
    monkeypatch.setattr(connection, "_engine", None)

    def fail():
        planner.planner_catalog = lambda: {}
        planner.get_model_runtime = lambda: None
        config.AUTO_SETTINGS_ENABLED = not old_auto
        raise ValueError("Capture failed")

    monkeypatch.setattr(capture, "_capture", fail)
    with pytest.raises(ValueError, match="Capture failed"):
        capture.capture()
    assert (
        planner.planner_catalog,
        planner.get_model_runtime,
        config.AUTO_SETTINGS_ENABLED,
    ) == (old_catalog, old_runtime, old_auto)


def test_raw_score_does_not_credit_contradictory_source_requirements():
    import json
    from retrieval.source_scope import FAMILIES
    from evaluation.model_benchmark.scoring import planner_score

    selected = {
        "version": 1,
        "sources": {f: {"enabled": f == "ctd", "filters": {}} for f in FAMILIES},
    }
    selected["sources"]["ctd"]["filters"] = {
        "bay": "O",
        "time_from": "2024-01-01",
        "time_to": "2024-12-31",
    }
    proposal = {
        "version": 1,
        "status": "ready",
        "explanation": "Use CTD.",
        "evidence_scope": selected,
        "required_sources": list(FAMILIES),
        "constraints": [
            {"family": "ctd", "field": f, "quote": q}
            for f, q in [("bay", "Onagawa"), ("time_from", "2024"), ("time_to", "2024")]
        ],
    }
    case = {
        "id": "ctd",
        "expected": {"route": "rag", "kind": None, "analysis_id": None},
        "request": {
            "query": "Show CTD salinity in Onagawa during 2024.",
            "settings_mode": "auto",
            "evidence_scope": {
                "version": 1,
                "sources": {f: {"enabled": False, "filters": {}} for f in FAMILIES},
            },
        },
    }
    catalog = {
        "analyses": [],
        "sst_datasets": [],
        "contexts": {"analysis": [], "reliability": []},
        "sources": {},
    }
    row = {"complete": True, "text": json.dumps(proposal), "model": "gemini-3.6-flash"}
    planner_score(row, case, catalog)
    assert not row["planner_raw_pass"] and not row["planner_effective_pass"]


def test_export_separates_fast_failures_from_usable_latency_and_hides_raw_text():
    from evaluation.model_benchmark.export import aggregate, sanitized

    common = {
        "variant": "v",
        "role": "answer",
        "model": "gemini-3.6-flash",
        "thinking": "LOW",
        "case_id": "q",
        "max_output_tokens": 1600,
        "tier_requested": "standard",
        "reserved_usd": "0.10",
    }
    bad = {
        **common,
        "repeat": 0,
        "complete": False,
        "latency_seconds": 0.1,
        "error_type": "ServerError",
        "error_message": "Private provider detail",
        "text": "Private scientific content",
    }
    good = {
        **common,
        "repeat": 1,
        "complete": True,
        "citation_pass": True,
        "latency_seconds": 10,
        "estimated_full_rate_usd": "0.01",
        "usage": {"prompt_token_count": 1000},
    }
    summary = aggregate([bad, good])[0]
    assert summary["all_attempt_median_seconds"] == 5.05
    assert summary["gate_pass_median_seconds"] == 10
    assert summary["app_gate_pass"] == 1 and summary["unmetered_reserved_usd"] == "0.10"
    exported = sanitized(bad, {})
    assert "text" not in exported and "error_message" not in exported
    assert summary["science_reviewed"] == 0 and summary["science_review_pass"] == ""
