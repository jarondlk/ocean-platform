"""Deterministic scoring of retrieval (tool use) and answers, with confidence intervals.

Retrieval
- tool_recall: a tool that can retrieve the answer was called (BFCL / DeepEval tool correctness).
- tool_precision: share of calls that were to a tool suited to the question or a helper.
- argument_accuracy: share of required arguments (place, year, month, taxon, sample) a call used.
- context_recall: every correct value appears in what the tools returned (RAGAS context recall,
  checked exactly instead of by a model).
Answer
- execution_accuracy: every correct value (and name) is stated in the answer, within tolerance
  (Text-to-SQL execution accuracy, Spider/BIRD).
- number_grounding: share of the answer's numbers found in the tool results or the question; an ungrounded number
  is a likely hallucination (faithfulness, RAGAS/FActScore style, checked without a model).
- source_attribution: the answer's sources cover the data families it depends on, and nothing else.
- language_match: the answer is in the language of the question.
"""
from __future__ import annotations

import math
import random
import re
import unicodedata
from typing import Iterable

from assistant.places import match_area
from evaluation.system.judge import opening

_DATE = re.compile(r"(?<![0-9])\d{4}[-/]\d{1,2}(?:[-/]\d{1,2})?(?:[T ]\d{1,2}:[\d:.+Z-]+)?(?![0-9])")
_DATE_WORDS = re.compile(
    r"(?:\d{4}年)?\d{1,2}月\d{1,2}日|"
    r"\b(?:Jan|Feb|Mar|Apr|May|Jun|Jul|Aug|Sep|Sept|Oct|Nov|Dec)[a-z]*\.? \d{1,2}(?:st|nd|rd|th)?\b|"
    r"\b\d{1,2}(?:st|nd|rd|th)? (?:Jan|Feb|Mar|Apr|May|Jun|Jul|Aug|Sep|Sept|Oct|Nov|Dec)[a-z]*\b")
_ID = re.compile(r"(?<![A-Za-z0-9_.-])(?:[A-Za-z0-9_.-]*[A-Za-z_][A-Za-z0-9_.-]*\d[A-Za-z0-9_.-]*|\d+[A-Za-z_][A-Za-z0-9_.-]*)")
_NUMBER = re.compile(r"(?<![A-Za-z0-9_.])-?\d{1,3}(?:,\d{3})+(?:\.\d+)?%?|(?<![A-Za-z0-9_.])-?\d+(?:\.\d+)?%?")
_KANA = re.compile(r"[぀-ヿ一-鿿]")
_LATIN = re.compile(r"[A-Za-z]")


def normalize(text: str) -> str:
    return unicodedata.normalize("NFKC", text or "")


def numbers_in_text(text: str) -> list[tuple[float, int, bool]]:
    """Numbers stated in prose as (value, decimals, is_percent); dates and identifiers are skipped."""
    text = _ID.sub(" ", _DATE_WORDS.sub(" ", _DATE.sub(" ", normalize(text))))
    found = []
    for token in _NUMBER.findall(text):
        percent = token.endswith("%")
        raw = token.rstrip("%").replace(",", "")
        decimals = len(raw.split(".")[1]) if "." in raw else 0
        try:
            found.append((float(raw), decimals, percent))
        except ValueError:
            continue
    return found


def numbers_in_results(value) -> list[float]:
    """Every number in tool results, including numbers inside strings (dates and IDs skipped)."""
    out: list[float] = []

    def walk(v):
        if isinstance(v, bool) or v is None:
            return
        if isinstance(v, (int, float)):
            if math.isfinite(v):
                out.append(float(v))
        elif isinstance(v, str):
            out.extend(n for n, _, _ in numbers_in_text(v))
        elif isinstance(v, dict):
            for item in v.values():
                walk(item)
        elif isinstance(v, (list, tuple)):
            for item in v:
                walk(item)
    walk(value)
    return out


def _close(stated: float, decimals: int, target: float, tolerance: float = 0.0) -> bool:
    rounding = 0.5 * 10 ** -decimals + 1e-9
    return abs(stated - target) <= max(tolerance, rounding if decimals else 1e-9) or round(target, decimals) == stated


def states_value(text: str, value: float, tolerance: float) -> bool:
    return any(not percent and _close(n, d, value, tolerance) for n, d, percent in numbers_in_text(text))


def headline_correct(question: dict, answer: str) -> bool | None:
    """For a question about one number: whether the first paragraph gives it. None if that names no number of its own, or for any other question."""
    numbers = question["gold"]["numbers"]
    if len(numbers) != 1 or not numbers[0]["value"]:  # a zero is often written in words
        return None
    first = opening(answer)
    if states_value(first, numbers[0]["value"], numbers[0]["tolerance"]):
        return True
    asked = {n for text in (question.get("text") or "", *(question.get("history") or [])) for n, _, _ in numbers_in_text(text)}
    others = [n for n, decimals, percent in numbers_in_text(first) if not percent and n not in asked and not (decimals == 0 and 1990 <= n <= 2035)]
    return False if others else None


def mentions(text: str, name: str) -> bool:
    """Whether the text has this name, or one of several written as "a|b"."""
    text = normalize(text).replace("*", "").lower()
    return any(one in text for one in name.lower().split("|"))


def results_hold(results_numbers: list[float], value: float, tolerance: float) -> bool:
    return any(abs(r - value) <= max(tolerance, 1e-9) or round(r, 2) == round(value, 2) for r in results_numbers)


def is_trivial(value: float, decimals: int, percent: bool) -> bool:
    """Small whole numbers and years carry no checkable claim (counts of 'two tools', months, years)."""
    return not percent and decimals == 0 and (abs(value) <= 12 or 1990 <= value <= 2035)


def grounded(value: float, decimals: int, percent: bool, pool: list[float], ints: list[int]) -> bool:
    if any(_close(value, decimals, r) for r in pool):
        return True
    if percent:
        if any(_close(value / 100, decimals + 2, r) for r in pool):
            return True
        # A simple percentage of two counts the tools gave is allowed by the assistant's rules.
        return any(b and _close(value, decimals, 100 * a / b) for b in ints for a in ints if a <= b)
    return False


def number_grounding(answer: str, results: list) -> tuple[int, int, list[str]]:
    pool = numbers_in_results(results)
    ints = sorted({int(r) for r in pool if r == int(r) and 0 < r <= 100_000})[:400]
    checked, ok, missing = 0, 0, []
    for value, decimals, percent in numbers_in_text(answer):
        if is_trivial(value, decimals, percent):
            continue
        checked += 1
        if grounded(value, decimals, percent, pool, ints):
            ok += 1
        else:
            missing.append(f"{value:g}{'%' if percent else ''}")
    return ok, checked, missing


def language_matches(question_lang: str, answer: str) -> bool:
    # Tables of scientific names and sample IDs are in Latin letters in either language.
    prose = _ID.sub(" ", "\n".join(line for line in answer.splitlines() if not line.lstrip().startswith("|")))
    answer = prose if len(_KANA.findall(prose)) >= 10 else answer
    kana, latin = len(_KANA.findall(answer)), len(_LATIN.findall(answer))
    if question_lang == "ja":
        return kana >= 10 and kana >= 0.2 * (kana + latin)
    return latin >= 10 and kana <= 0.1 * (kana + latin)


def _year_ok(args: dict, year: int) -> bool:
    years = args.get("years") or []
    if isinstance(years, (int, float)):
        years = [years]
    if any(int(y) == year for y in years if str(y).lstrip("-").isdigit() or isinstance(y, (int, float))):
        return True
    start, end = str(args.get("date_from") or ""), str(args.get("date_to") or "")
    return start.startswith(str(year)) and end.startswith(str(year))


def _covers_year_by_year(call: dict, year: int) -> bool:
    """A call that spans ``year`` and reports each year separately (group_by year; sst_summary does so by default)."""
    args = call.get("args") or {}
    by_year = args.get("group_by") == "year" or (call.get("name") == "sst_summary" and "group_by" not in args)
    if not by_year:
        return False
    years = args.get("years")
    if years:
        return _year_ok(args, year)
    start, end = str(args.get("date_from") or "")[:4], str(args.get("date_to") or "")[:4]
    return (not start or (start.isdigit() and int(start) <= year)) and (not end or (end.isdigit() and year <= int(end)))


def _month_ok(args: dict, month: str) -> bool:
    start, end = str(args.get("date_from") or ""), str(args.get("date_to") or "")
    return start.startswith(month) and end.startswith(month)


def _place_ok(args: dict, want: str) -> bool:
    return any(args.get(name) and (match_area(str(args[name])) or ("",))[0].lower() == str(want).lower()
               for name in ("place", "name"))


def argument_checks(expected: dict, calls: list[dict]) -> dict[str, bool]:
    """For each required argument, whether some tool call used it correctly. ``places`` and
    ``years`` list values that must each be used by some call (comparisons may use one call
    per value or one call for all)."""
    checks = {}
    for key, want in expected.items():
        if key == "places":
            checks[key] = all(any(_place_ok(c.get("args") or {}, w) for c in calls) for w in want)
            continue
        if key == "years":
            checks[key] = all(any(_year_ok(c.get("args") or {}, int(w)) or _covers_year_by_year(c, int(w))
                                  for c in calls) for w in want)
            continue
        ok = False
        for call in calls:
            args = call.get("args") or {}
            if key == "place":
                ok = ok or _place_ok(args, want)
            elif key == "area":
                ok = ok or str(args.get("area", "")).lower() == want.lower()
            elif key == "year":
                ok = ok or _year_ok(args, int(want)) or _covers_year_by_year(call, int(want))
            elif key == "month":
                ok = ok or _month_ok(args, want)
            elif key == "taxon":
                ok = ok or str(args.get("taxon", "")).strip().lower() == want.lower()
            elif key == "sample_id":
                ok = ok or args.get("sample_id") == want
        checks[key] = ok
    return checks


SOURCE_FAMILIES = {"anemone": "edna", "mur-sst-erddap": "sst", "ctd-stations": "ctd"}


def source_families(sources: Iterable[dict]) -> set[str]:
    ids = [s.get("id") or "" for s in sources]
    return {SOURCE_FAMILIES[i] for i in ids if i in SOURCE_FAMILIES} | {"own" for i in ids if i.startswith("my-data-")}


def score(question: dict, outcome: dict) -> dict:
    """Deterministic scores for one answered question; None where a metric does not apply."""
    gold, answer, calls = question["gold"], outcome.get("answer") or "", outcome.get("tool_calls") or []
    called = [c["name"] for c in calls]
    suited = set(question["tools"])
    allowed = suited | set(("find_places", "explain_limits", "overview"))
    pool = numbers_in_results(outcome.get("tool_results") or [])
    s: dict = {}
    s["tool_recall"] = (bool(suited & set(called))) if suited else None
    s["tool_precision"] = (sum(n in allowed for n in called) / len(called)) if (called and suited) else None
    args = argument_checks(question["args"], calls) if question["args"] else {}
    s["argument_accuracy"] = (sum(args.values()) / len(args)) if args else None
    s["argument_checks"] = args
    if gold["answerable"] and gold["numbers"]:
        s["context_recall"] = all(results_hold(pool, n["value"], n["tolerance"]) for n in gold["numbers"])
    else:
        s["context_recall"] = None
    if gold["answerable"]:
        values = [states_value(answer, n["value"], n["tolerance"]) for n in gold["numbers"]]
        names = [mentions(answer, m) for m in gold["mentions"]]
        # The right number further down doesn't make up for a wrong one in the first paragraph.
        s["headline_correct"] = headline_correct(question, answer)
        s["execution_accuracy"] = all(values + names) and s["headline_correct"] is not False if (values or names) else None
        s["values_found"] = values
    else:
        s["execution_accuracy"] = None
    # A number repeated from the question ("years with at least 20 samples") is not one the answer made up.
    asked = [question.get("text") or "", *(question.get("history") or [])]
    ok, checked, missing = number_grounding(answer, [*(outcome.get("tool_results") or []), asked])
    s["number_grounding"] = (ok / checked) if checked else None
    s["numbers_checked"], s["ungrounded_numbers"] = checked, missing
    expected_sources = set(question["sources"])
    got = source_families(outcome.get("sources") or [])
    if expected_sources:
        s["source_recall"] = len(expected_sources & got) / len(expected_sources)
        s["source_precision"] = (len(expected_sources & got) / len(got)) if got else None
    else:
        s["source_recall"] = s["source_precision"] = None
    s["language_match"] = language_matches(question["lang"], answer) if answer else False
    s["tool_errors"] = sum(1 for c in calls if c.get("error"))
    return s


# -- intervals ---------------------------------------------------------------

def wilson(successes: float, n: int, z: float = 1.96) -> tuple[float, float]:
    if n == 0:
        return (float("nan"), float("nan"))
    p = successes / n
    centre = (p + z * z / (2 * n)) / (1 + z * z / n)
    half = z * math.sqrt(p * (1 - p) / n + z * z / (4 * n * n)) / (1 + z * z / n)
    return (max(0.0, centre - half), min(1.0, centre + half))


def bootstrap(values: list[float], rounds: int = 2000, seed: int = 7) -> tuple[float, float]:
    if not values:
        return (float("nan"), float("nan"))
    rng = random.Random(seed)
    means = sorted(sum(rng.choice(values) for _ in values) / len(values) for _ in range(rounds))
    return (means[int(0.025 * rounds)], means[int(0.975 * rounds) - 1])


def summarize(values: list, kind: str = "rate") -> dict | None:
    """Mean with a 95% interval: Wilson for pass/fail, bootstrap for fractions and scores."""
    values = [v for v in values if v is not None]
    if not values:
        return None
    if all(isinstance(v, bool) for v in values):
        hits = sum(values)
        low, high = wilson(hits, len(values))
        return {"value": hits / len(values), "low": low, "high": high, "n": len(values), "interval": "wilson"}
    numbers = [float(v) for v in values]
    low, high = bootstrap(numbers)
    return {"value": sum(numbers) / len(numbers), "low": low, "high": high, "n": len(numbers), "interval": "bootstrap"}


def percentile(values: list[float], q: float) -> float | None:
    values = sorted(values)
    if not values:
        return None
    k = (len(values) - 1) * q
    lo, hi = math.floor(k), math.ceil(k)
    return values[lo] + (values[hi] - values[lo]) * (k - lo)
