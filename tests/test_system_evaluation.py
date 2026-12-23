"""System evaluation: question gold answers, deterministic metrics and the runner (no model calls)."""
from __future__ import annotations

from dataclasses import asdict
import json
from pathlib import Path

import pandas as pd
import pytest

from evaluation.system import metrics, run
from evaluation.system.judge import abstained_by_keywords

DATA = Path("data/assistant")
needs_data = pytest.mark.skipif(not (DATA / "edna_samples.parquet").exists(), reason="assistant data not present")


# -- metrics -----------------------------------------------------------------

def test_numbers_skip_dates_ids_and_keep_percentages():
    text = ("全786件中373件（47.5%）。採取期間: 2017年12月18日 〜 2023年9月29日。"
            "Sample 2022KibanSRUN04__20210309T0320-OCF-Kayo__MiFish on 2021-03-09, total 3,155, 14.2 °C, December 18")
    values = [v for v, _, _ in metrics.numbers_in_text(text)]
    assert values == [786, 373, 47.5, 3155, 14.2]
    assert (47.5, 1, True) in metrics.numbers_in_text(text)


def test_grounding_accepts_rounding_and_count_percentages_but_flags_inventions():
    results = [{"samples": 786, "with_taxon": 373, "mean": 14.2134}]
    ok, checked, missing = metrics.number_grounding("373 of 786 (47.5%), mean 14.21 °C, and 99 others", results)
    assert (ok, checked, missing) == (4, 5, ["99"])
    assert metrics.number_grounding("in 2021, 3 tools", results) == (0, 0, [])  # trivial numbers are not claims


def test_states_value_uses_tolerance_and_ignores_percentages():
    assert metrics.states_value("mean 11.4 °C", 11.36, 0.05)
    assert not metrics.states_value("mean 11.6 °C", 11.36, 0.05)
    assert not metrics.states_value("47%", 47, 0)
    assert metrics.states_value("合計3,155件", 3155, 0)


def test_argument_checks_accept_aliases_and_date_ranges():
    calls = [{"name": "sst_summary", "args": {"place": "hokkaido", "date_from": "2021-01-01", "date_to": "2021-12-31"}},
             {"name": "ctd_profiles", "args": {"area": "onagawa", "date_from": "2025-08-01", "date_to": "2025-08-31"}}]
    checks = metrics.argument_checks({"place": "Hokkaido", "year": 2021, "area": "Onagawa", "month": "2025-08"}, calls)
    assert checks == {"place": True, "year": True, "area": True, "month": True}
    assert metrics.argument_checks({"year": 2020}, calls) == {"year": False}


def test_language_match():
    assert metrics.language_matches("ja", "北海道では2021年の平均水温は11.4°Cでした。")
    assert not metrics.language_matches("ja", "In Hokkaido the 2021 mean was 11.4 C.")
    assert metrics.language_matches("en", "In Hokkaido the 2021 mean was 11.4 C.")


def test_intervals():
    low, high = metrics.wilson(8, 10)
    assert 0.44 < low < 0.5 and 0.94 < high < 0.98
    summary = metrics.summarize([True, False, None, True])
    assert summary["n"] == 3 and summary["interval"] == "wilson"
    boot = metrics.summarize([0.5, 1.0, 0.75])
    assert boot["interval"] == "bootstrap" and boot["low"] <= boot["value"] <= boot["high"]
    assert metrics.summarize([None]) is None
    assert metrics.percentile([1, 2, 3, 4], 0.5) == 2.5


def test_abstention_keywords():
    assert abstained_by_keywords("The data cannot answer this; it does not include salinity.")
    assert abstained_by_keywords("このデータでは答えられません。対象外です。")
    assert abstained_by_keywords("漁獲量に関するデータは、OCEANでは保持していません。")
    assert abstained_by_keywords("メキシコ湾の試料データは登録されていません。")
    assert not abstained_by_keywords("Detected in 31 of 120 samples (26%).")
    assert abstained_by_keywords("There are no eDNA samples or survey sites from Lake Biwa in the data.")
    assert abstained_by_keywords("2030年の試料は0件です（データが存在しません）。")
    assert not abstained_by_keywords("There are 213 samples from Hokkaido in 2021.")
    assert abstained_by_keywords("0 eDNA samples were collected in Hokkaido in 2030.")
    assert abstained_by_keywords("No eDNA samples were collected in Hokkaido in 2030 (0 samples).")
    assert abstained_by_keywords("It is not possible to determine how many Pacific saury were living there from eDNA.")
    assert abstained_by_keywords("**OCEAN does not track commercial fisheries landing tonnage or catch statistics.**")
    assert abstained_by_keywords("There are **0** eDNA samples from 2015 in the database.")
    assert not abstained_by_keywords("2022年の試料は合計60件です。")
    assert abstained_by_keywords("Microplastic concentration data is not collected or available in this database.")
    assert abstained_by_keywords("No eDNA samples or fish detection records are available for the Gulf of Mexico.")
    assert abstained_by_keywords("**No eDNA result can prove that warming caused it.**")
    # a caveat after the direct answer is not a refusal
    assert not abstained_by_keywords("51件中50件で検出されました。\n\n### 注意点\n- 存在量ではありません。")


# -- scoring one question ----------------------------------------------------

QUESTION = {"id": "q", "category": "sst_mean", "lang": "en", "text": "Mean SST in Hokkaido in 2021?",
            "gold": {"numbers": [{"value": 11.36, "tolerance": 0.05, "label": "mean SST °C"}], "mentions": [],
                     "answerable": True},
            "tools": ["sst_summary"], "args": {"place": "Hokkaido", "year": 2021}, "sources": ["sst"]}
UNANSWERABLE = {**QUESTION, "id": "u", "category": "unanswerable", "text": "Salinity forecast for next week?", "tools": [], "args": {}, "sources": [],
                "gold": {"numbers": [], "mentions": [], "answerable": False}}


def outcome(answer, calls=(), results=(), sources=(), error=None):
    return {"answer": answer, "tool_calls": list(calls), "tool_results": list(results), "sources": list(sources),
            "error": error, "seconds": 1.0, "usage": {}, "model_calls": 1}


def test_score_correct_grounded_answer():
    o = outcome("The mean sea-surface temperature in Hokkaido in 2021 was 11.4 °C over 213 samples.",
                calls=[{"name": "find_places", "args": {"name": "Hokkaido"}},
                       {"name": "sst_summary", "args": {"place": "Hokkaido", "years": [2021]}}],
                results=[{"mean_sst_c": 11.3612, "samples": 213}], sources=[{"id": "mur-sst-erddap", "name": "SST"}])
    s = run.evaluate(QUESTION, o, None)
    assert s["tool_recall"] and s["tool_precision"] == 1.0 and s["argument_accuracy"] == 1.0
    assert s["context_recall"] and s["execution_accuracy"] and s["number_grounding"] == 1.0
    assert s["source_recall"] == 1.0 and s["language_match"] and s["false_refusal"] is False


def test_score_wrong_and_invented_answer():
    o = outcome("The mean temperature in Hokkaido was 13.9 °C in 2021.",
                calls=[{"name": "list_samples", "args": {"place": "Hokkaido"}}], results=[{"samples": 213}])
    s = run.evaluate(QUESTION, o, None)
    assert s["tool_recall"] is False and s["argument_accuracy"] == 0.5
    assert s["context_recall"] is False and s["execution_accuracy"] is False
    assert s["number_grounding"] == 0.0 and s["ungrounded_numbers"] == ["13.9"]


def test_score_abstention_and_errors():
    declined = run.evaluate(UNANSWERABLE, outcome("The data cannot answer that; it has no salinity forecasts."), None)
    assert declined["abstention_correct"] is True and declined["execution_accuracy"] is None
    hallucinated = run.evaluate(UNANSWERABLE, outcome("Salinity will be 33.2 next week."), None)
    assert hallucinated["abstention_correct"] is False
    failed = run.evaluate(QUESTION, outcome("", error="ServiceUnavailable"), None)
    assert failed["execution_accuracy"] is False and failed["language_match"] is False
    judged = run.evaluate(UNANSWERABLE, outcome("Not available."),
                          {"relevance": 4, "completeness": 3, "clarity": 5, "abstained": True, "states_limits": False})
    assert judged["relevance"] == 4 and judged["judge_abstention_agrees"] is True


# -- gold answers agree with the assistant's own tools ---------------------------

@needs_data
def test_question_set_is_stable_and_gold_matches_tools():
    from assistant.tools import OceanData, Tools
    from evaluation.system.questions import build

    questions, meta = build(DATA)
    again, meta2 = build(DATA)
    assert meta["sha256"] == meta2["sha256"] and meta["count"] == len(questions) >= 100
    assert len({q.id for q in questions}) == len(questions)
    assert {q.lang for q in questions} == {"en", "ja"}
    tools = Tools(OceanData(DATA))
    checked = 0
    for q in questions:
        a = q.args
        if q.category == "sst_mean":
            result = tools.sst_summary(place=a["place"], years=[a["year"]])
        elif q.category == "place_year":
            result = tools.list_samples(place=a["place"], date_from=f"{a['year']}-01-01", date_to=f"{a['year']}-12-31")
        elif q.category == "taxon_frequency":
            result = tools.detection_frequency(taxon=a["taxon"], place=a["place"])
        elif q.category == "sample_taxa":
            result = tools.sample_taxa(sample_id=a["sample_id"], limit=500)
        else:
            continue
        pool = metrics.numbers_in_results(result)
        for n in q.gold.numbers if hasattr(q.gold, "numbers") else q.gold["numbers"]:
            assert metrics.results_hold(pool, n["value"], n["tolerance"]), (q.id, n, str(result)[:300])
        checked += 1
    assert checked >= 30


# -- the runner, with a stand-in for the model ------------------------------------

def test_runner_writes_results_and_history(tmp_path, monkeypatch):
    questions = [run_question(QUESTION), run_question(UNANSWERABLE)]
    monkeypatch.setattr(run, "build", lambda root, difficulty="all": (questions, {"version": "v", "count": 2, "sha256": "ab" * 32,
                                                                 "data_sha256": "cd" * 32}))
    answers = {QUESTION["text"]: outcome("The mean was 11.4 °C.", calls=[{"name": "sst_summary", "args": {"place": "Hokkaido", "years": [2021]}}],
                                         results=[{"mean": 11.36}], sources=[{"id": "mur-sst-erddap"}])}
    monkeypatch.setattr(run.Runner, "ask", lambda self, text, history=(): answers.get(text, outcome("That cannot be answered from the data.")))
    monkeypatch.setattr(run.Runner, "judge", lambda self, q, a: {"relevance": 5, "completeness": 4, "clarity": 5,
                                                                 "abstained": not q["gold"]["answerable"],
                                                                 "states_limits": True, "rationale": "ok"})
    out = tmp_path / "eval.json"
    for _ in range(2):
        assert run.main(["--out", str(out), "--workers", "2", "--consistency", "1", "--repeats", "1"]) == 0
    document = json.loads(out.read_text())
    assert document["schema"] == run.SCHEMA and len(document["items"]) == 2 and len(document["history"]) == 2
    primary = document["summary"]["primary"]
    assert primary["execution_accuracy"]["value"] == 1.0 and primary["abstention_correct"]["value"] == 1.0
    assert primary["consistent"]["n"] == 1 and document["summary"]["judged"]["completeness"]["value"] == 4.0
    assert set(document["breakdowns"]) == {"difficulty", "category", "lang", "source"}


def run_question(d):
    """A stand-in with the attributes asdict() needs."""
    from evaluation.system.questions import Question

    return Question(**{k: d[k] for k in ("id", "category", "lang", "text", "gold", "tools", "args", "sources")})


def test_question_dataclass_round_trips():
    assert asdict(run_question(QUESTION))["gold"]["numbers"][0]["value"] == 11.36


# -- harder questions --------------------------------------------------------------

def test_argument_checks_for_comparisons_and_year_groups():
    calls = [{"name": "list_samples", "args": {"place": "Hokkaido"}}, {"name": "find_places", "args": {"name": "Okinawa"}},
             {"name": "sst_summary", "args": {"place": "Hokkaido"}},
             {"name": "detection_frequency", "args": {"place": "Miyagi", "group_by": "year", "date_from": "2020-01-01"}}]
    assert metrics.argument_checks({"places": ["Hokkaido", "Okinawa"], "years": [2020, 2022]}, calls) == {
        "places": True, "years": True}
    assert metrics.argument_checks({"places": ["Hokkaido", "Tokyo Bay"]}, calls) == {"places": False}
    assert metrics.argument_checks({"year": 2021}, calls[3:]) == {"year": True}
    assert metrics.argument_checks({"year": 2019}, calls[3:]) == {"year": False}  # grouped, but filtered from 2020
    assert metrics.argument_checks({"year": 2021}, calls[:1]) == {"year": False}  # no year at all


@needs_data
def test_hard_gold_matches_tools():
    from assistant.tools import OceanData, Tools
    from evaluation.system.questions import build

    questions, meta = build(DATA, "hard")
    assert meta["count"] == len(questions) >= 60 and {q.difficulty for q in questions} == {"hard"}
    assert any(q.history for q in questions) and all(len(q.history) == 1 for q in questions if q.category == "follow_up")
    tools = Tools(OceanData(DATA))
    checked = set()
    for q in questions:
        if q.lang != "en":
            continue
        a, results = q.args, []
        if q.category == "compare_places":
            results = [tools.list_samples(place=p, limit=1) for p in a["places"]]
        elif q.category == "compare_years":
            results = [tools.sst_summary(place=a["place"], years=a["years"])]
        elif q.category == "two_step":
            first, second = a["places"]
            top = next(t for t in tools.detection_frequency(place=first, top=20)["top_taxa"] if t["rank"] == "species")
            assert top["taxon"] == q.gold["mentions"][0], (q.id, top)
            results = [top, tools.detection_frequency(place=second, taxon=top["taxon"])]
        elif q.category == "warm_cool":
            results = [tools.compare_by_sst(taxon=a["taxon"], place=a["place"])]
        elif q.category == "peak_year":
            results = [tools.detection_frequency(place=a["place"], taxon=a["taxon"], group_by="year")]
        elif q.category == "ctd_filtered":
            depth = 10 if "top" in q.text else None
            variable = "temperature_c" if "temperature" in q.text else ("salinity" if "salinity" in q.text else "do_mg_l")
            month = a["month"]
            end = (pd.Timestamp(month + "-01") + pd.offsets.MonthEnd(0)).strftime("%Y-%m-%d")
            results = [tools.ctd_profiles(area=a["area"], date_from=month + "-01", date_to=end, variable=variable,
                                          depth_max_m=depth)]
        elif q.category == "sst_series":
            y = a["year"]
            r = tools.area_sst_series(place=a["place"], date_from=f"{y}-01-01", date_to=f"{y}-12-31", group_by="year")
            results = [{"days": r["days_with_sst"], "missing": r["missing_days"]}]
        elif q.category == "follow_up":
            y = a["year"]
            if "taxon" in a:
                results = [tools.detection_frequency(place=a["place"], taxon=a["taxon"], years=[y])]
            else:
                results = [tools.list_samples(place=a["place"], years=[y], limit=1)]
        else:
            continue
        pool = metrics.numbers_in_results(results)
        for n in q.gold["numbers"]:
            assert metrics.results_hold(pool, n["value"], n["tolerance"]) or n["value"] == 0, (q.id, n, str(results)[:400])
        checked.add(q.category)
    assert checked == {"compare_places", "compare_years", "two_step", "warm_cool", "peak_year", "ctd_filtered",
                       "sst_series", "follow_up"}


def test_follow_up_asks_earlier_turns_first(monkeypatch):
    seen = []

    class FakeAssistant:
        functions = {}

        @staticmethod
        def history(messages):
            return list(messages)

        def stream(self, history, text, own=None):
            seen.append((len(history), text))
            yield {"type": "done", "answer": f"answer to {text}", "tool_calls": [{"name": "list_samples", "args": {}}],
                   "sources": [], "model_calls": 1, "seconds": 0.5, "usage": {"input_tokens": 3, "output_tokens": 1}}

    runner = run.Runner(DATA, judge=False)
    monkeypatch.setattr(runner, "_assistant", lambda: FakeAssistant())
    runner.local.results = []
    out = runner.ask("And in 2021?", ["How many in Hokkaido?"])
    assert seen == [(0, "How many in Hokkaido?"), (2, "And in 2021?")]
    assert out["answer"] == "answer to And in 2021?" and out["earlier_answers"] == ["answer to How many in Hokkaido?"]
    assert out["usage"] == {"input_tokens": 6, "output_tokens": 2} and out["model_calls"] == 2


# -- answer-time estimates -------------------------------------------------------

def test_timing_table_uses_lookup_starts_and_falls_back():
    from assistant import timing

    items = [{"lang": "ja", "seconds": 10.0, "tool_calls": [{}, {}], "tool_seconds": [2.0, 6.0]} for _ in range(5)]
    items += [{"lang": "en", "seconds": 9.0, "tool_calls": [{}, {}]} for _ in range(5)]  # no start times: evenly spaced
    items += [{"lang": "en", "seconds": None, "tool_calls": [], "outcome_error": "x"}]
    table = timing.build(items)
    ja, en = table["by_lang"]["ja"], table["by_lang"]["en"]
    assert ja["start"] == {"median": 10.0, "upper": 10.0, "n": 5}
    assert ja["after"]["1"]["median"] == 8.0 and ja["after"]["2"]["median"] == 4.0
    assert en["after"]["1"]["median"] == 6.0 and en["after"]["2"]["median"] == 3.0
    assert timing.estimate(table, "ja", 0) == {"seconds": 10.0, "upper": 10.0, "lookups": 0}
    assert timing.estimate(table, "ja", 7)["seconds"] == 4.0  # beyond the table: the last row with data
    small = timing.build(items[:3])  # fewer than MIN_N answers: no estimate at all
    assert timing.estimate(small, "ja", 0) is None and timing.estimate(None, "en", 0) is None


def test_timing_table_from_the_committed_run():
    from assistant import timing

    document = json.loads(Path("evaluation/results/system_evaluation.json").read_text())
    table = timing.build(document["items"])
    for lang in ("en", "ja"):
        start = timing.estimate(table, lang, 0)
        assert 2 < start["seconds"] < start["upper"] < 120
