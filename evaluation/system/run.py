"""Ask the real OCEAN assistant every evaluation question and write one results file.

    .venv/bin/python -m evaluation.system.run --out evaluation/results/system_evaluation.json
    .venv/bin/python -m evaluation.system.run --limit 10 --no-judge --out /tmp/try.json
    .venv/bin/python -m evaluation.system.run --out gs://BUCKET/evaluation/system_evaluation.json

--own switches on an invented survey of one's own for every question and adds questions about it
(evaluation/system/own.py); --own ctd does so with invented CTD casts, --own logger with
invented temperature loggers, --own both with the survey and the casts, and --own all with the three together. Compare it with a plain run, and write it to a separate file. --only-own asks just the
questions about the invented data.

The same command runs on a Mac (application-default or service-account credentials) or as a
cloud job; --out accepts a local path or a gs:// URL. Earlier runs in the same output file
are kept as a short history so the page can show a trend.
"""
from __future__ import annotations

import argparse
from collections import defaultdict
from concurrent.futures import ThreadPoolExecutor, as_completed
from dataclasses import asdict
from datetime import datetime, timezone
import json
import os
from pathlib import Path
import subprocess
import sys
import tempfile
import threading
import time

from assistant import timing
from evaluation.system import metrics
from evaluation.system.judge import JUDGE_MODEL, Judge, abstained_by_keywords
from evaluation.system.questions import build

SCHEMA = "ocean-system-evaluation-v1"
HISTORY = 20
ANSWER_CHARS = 2400

PRIMARY = [
    # (group, key, label, kind) – kind tells the page how to read the value
    ("retrieval", "tool_recall", "Right tool called", "rate"),
    ("retrieval", "tool_precision", "Tool calls on target", "rate"),
    ("retrieval", "argument_accuracy", "Arguments correct", "rate"),
    ("retrieval", "context_recall", "Correct values retrieved", "rate"),
    ("answer", "execution_accuracy", "Answer correct", "rate"),
    ("answer", "number_grounding", "Numbers grounded in data", "rate"),
    ("answer", "source_recall", "Sources cited", "rate"),
    ("answer", "abstention_correct", "Declines unanswerable", "rate"),
    ("answer", "false_refusal", "Refuses answerable (lower is better)", "rate"),
    ("answer", "language_match", "Replies in question language", "rate"),
    ("answer", "consistent", "Same result on repeat", "rate"),
]
JUDGED = [
    ("judged", "relevance", "Relevance", "score5"),
    ("judged", "completeness", "Completeness", "score5"),
    ("judged", "clarity", "Clarity", "score5"),
    ("judged", "states_limits", "States data limits", "rate"),
    ("judged", "judge_abstention_agrees", "Judge agrees on declining", "rate"),
]


def git_revision() -> dict:
    def run(*cmd):
        try:
            return subprocess.run(cmd, capture_output=True, text=True, timeout=10).stdout.strip()
        except (OSError, subprocess.SubprocessError):
            return ""
    revision = os.environ.get("OCEAN_V1_SOURCE_REVISION") or run("git", "rev-parse", "--short=12", "HEAD")
    if not revision:  # inside the API image there is no Git checkout; the image records its commit
        try:
            revision = json.loads(Path("/opt/ocean/source-manifest.json").read_text())["revision"][:12]
            return {"revision": revision, "dirty": False}
        except (OSError, ValueError, KeyError):
            pass
    dirty = bool(run("git", "status", "--porcelain", "--", "assistant", "evaluation/system"))
    return {"revision": revision or "unknown", "dirty": dirty}


class Runner:
    """One assistant per worker thread; tool functions are wrapped to capture their results."""

    def __init__(self, data_root: Path, judge: bool, own: str | None = None):
        self.data_root, self.use_judge, self.use_own = data_root, judge, own
        self.local = threading.local()

    def _assistant(self):
        if not hasattr(self.local, "assistant"):
            from assistant.agent import Assistant

            assistant = Assistant(self.data_root)
            self.local.results = []

            def wrap(name, fn):
                def call(**kwargs):
                    try:
                        result = fn(**kwargs)
                    except Exception as error:
                        self.local.results.append({"tool": name, "error": str(error)})
                        raise
                    self.local.results.append(result)
                    return result
                return call

            assistant.functions = {name: wrap(name, fn) for name, fn in assistant.functions.items()}
            self.local.own = None
            if self.use_own:
                from evaluation.system import own

                self.local.own = own.tools(assistant.tools, self.use_own)
                self.local.own.functions = {name: wrap(name, fn) for name, fn in self.local.own.functions.items()}
            self.local.assistant = assistant
            self.local.judge = Judge(assistant.client) if self.use_judge else None
        return self.local.assistant

    def ask(self, text: str, history: list[str] | tuple = (), attempts: int = 4) -> dict:
        """Answer ``text``, first asking any earlier turns in the same conversation. Tool calls are the
        final turn's; tool results include earlier turns, since the model saw them too."""
        assistant = self._assistant()
        for attempt in range(attempts):
            self.local.results = []
            try:
                messages, usage, model_calls = [], {"input_tokens": 0, "output_tokens": 0}, 0
                for turn in [*history, text]:
                    done, started, tool_seconds = None, time.perf_counter(), []
                    for event in assistant.stream(assistant.history(messages), turn, getattr(self.local, "own", None)):
                        if event["type"] == "tool":  # when each lookup of this turn started
                            tool_seconds.append(round(time.perf_counter() - started, 2))
                        elif event["type"] == "done":
                            done = event
                    messages += [{"role": "user", "text": turn}, {"role": "assistant", "text": done["answer"]}]
                    for k in usage:
                        usage[k] += done["usage"].get(k, 0)
                    model_calls += done["model_calls"]
                return {"answer": done["answer"], "tool_calls": done["tool_calls"], "sources": done["sources"],
                        "tool_results": list(self.local.results), "seconds": done["seconds"], "tool_seconds": tool_seconds,
                        "usage": usage, "model_calls": model_calls, "error": None,
                        "earlier_answers": [m["text"] for m in messages[1:-2:2]]}
            except Exception as error:  # quota and transient service errors: back off and retry
                if attempt == attempts - 1:
                    return {"answer": "", "tool_calls": [], "sources": [], "tool_results": [], "seconds": None,
                            "usage": {}, "model_calls": 0, "error": f"{type(error).__name__}: {error}"[:300]}
                time.sleep(4 * 2 ** attempt)

    def judge(self, question: dict, answer: str) -> dict | None:
        if not self.use_judge or not answer:
            return None
        self._assistant()
        for attempt in range(3):
            try:
                return self.local.judge(question, answer)
            except Exception as error:
                if attempt == 2:
                    return {"error": f"{type(error).__name__}: {error}"[:300]}
                time.sleep(4 * 2 ** attempt)


def evaluate(question: dict, outcome: dict, judged: dict | None) -> dict:
    """Scores for one question: deterministic first, judged scores kept apart."""
    answer = outcome["answer"]
    s = metrics.score(question, outcome)
    declined = abstained_by_keywords(answer)
    if outcome["error"]:  # a failed request counts against the system, not as missing
        s["language_match"] = False
        if s.get("execution_accuracy") is not None:
            s["execution_accuracy"] = False
    if not question["gold"]["answerable"]:
        s["abstention_correct"] = declined and not outcome["error"]
        s["false_refusal"] = None
    else:
        s["abstention_correct"] = None
        s["false_refusal"] = bool(declined and not s.get("execution_accuracy") and s["numbers_checked"] == 0)
    s["declined"] = declined
    j = judged if judged and "error" not in judged else None
    s["relevance"] = j["relevance"] if j else None
    s["completeness"] = j["completeness"] if j else None
    s["clarity"] = j["clarity"] if j else None
    s["states_limits"] = j["states_limits"] if j else None
    s["judge_abstention_agrees"] = (j["abstained"] == (not question["gold"]["answerable"])) if j else None
    return s


def _summaries(items: list[dict], rows) -> dict:
    out = {}
    for group, key, label, kind in rows:
        summary = metrics.summarize([i["scores"].get(key) for i in items])
        if summary:
            out[key] = {"group": group, "label": label, "kind": kind, **summary}
    return out


def summarize_run(items: list[dict]) -> dict:
    ok = [i for i in items if not i["outcome_error"]]
    seconds = [i["seconds"] for i in ok if i["seconds"] is not None]
    calls = [len(i["tool_calls"]) for i in ok]
    tokens_in = sum(i["usage"].get("input_tokens", 0) for i in items)
    tokens_out = sum(i["usage"].get("output_tokens", 0) for i in items)
    return {
        "primary": _summaries(items, PRIMARY),
        "judged": _summaries(items, JUDGED),
        "operations": {
            "questions": len(items),
            "errors": len(items) - len(ok),
            "latency_p50": metrics.percentile(seconds, 0.5),
            "latency_p95": metrics.percentile(seconds, 0.95),
            "tool_calls_mean": (sum(calls) / len(calls)) if calls else None,
            "tool_errors": sum(i["scores"].get("tool_errors", 0) for i in items),
            "input_tokens": tokens_in,
            "output_tokens": tokens_out,
            "ungrounded_numbers": sum(len(i["scores"].get("ungrounded_numbers", [])) for i in items),
        },
    }


BREAKDOWN_KEYS = ["tool_recall", "argument_accuracy", "context_recall", "execution_accuracy", "number_grounding",
                  "abstention_correct", "language_match"]


def breakdowns(items: list[dict]) -> dict:
    out = {}
    for field, key_of in (("difficulty", lambda i: [i.get("difficulty", "core")]),
                          ("category", lambda i: [i["category"]]), ("lang", lambda i: [i["lang"]]),
                          ("source", lambda i: i["sources_expected"] or ["none"])):
        groups = defaultdict(list)
        for item in items:
            for key in key_of(item):
                groups[key].append(item)
        out[field] = {
            key: {"n": len(group), **{m: metrics.summarize([i["scores"].get(m) for i in group]) for m in BREAKDOWN_KEYS}}
            for key, group in sorted(groups.items())
        }
    return out


def consistency(runner: Runner, items: list[dict], by_id: dict, count: int, repeats: int, workers: int) -> None:
    """Ask some questions again; a question is consistent if every run gets the same verdict and values."""
    picked = [i for i in items if i["lang"] == "en" and by_id[i["id"]]["gold"]["numbers"] and not i["outcome_error"]][:count]

    def verdict(question, outcome):
        s = metrics.score(question, outcome)
        return (s.get("execution_accuracy"), tuple(s.get("values_found") or ()))

    def again(item):
        question = by_id[item["id"]]
        return item, [verdict(question, runner.ask(question["text"], question.get("history") or ())) for _ in range(repeats)]

    with ThreadPoolExecutor(max_workers=workers) as pool:
        for future in as_completed([pool.submit(again, i) for i in picked]):
            item, verdicts = future.result()
            first = (item["scores"].get("execution_accuracy"), tuple(item["scores"].get("values_found") or ()))
            item["scores"]["consistent"] = all(v == first for v in verdicts)
            item["repeat_verdicts"] = [bool(v[0]) for v in verdicts]


# -- storage -----------------------------------------------------------------

def read_previous(out: str) -> dict | None:
    try:
        if out.startswith("gs://"):
            from google.cloud import storage

            bucket, _, name = out[5:].partition("/")
            blob = storage.Client().bucket(bucket).blob(name)
            return json.loads(blob.download_as_text()) if blob.exists() else None
        path = Path(out)
        return json.loads(path.read_text()) if path.exists() else None
    except (OSError, ValueError):
        return None


def write(out: str, document: dict) -> None:
    text = json.dumps(document, ensure_ascii=False, indent=1, default=str)
    if out.startswith("gs://"):
        from google.cloud import storage

        bucket, _, name = out[5:].partition("/")
        storage.Client().bucket(bucket).blob(name).upload_from_string(text, content_type="application/json")
        return
    path = Path(out)
    path.parent.mkdir(parents=True, exist_ok=True)
    with tempfile.NamedTemporaryFile("w", dir=path.parent, delete=False, suffix=".tmp", encoding="utf-8") as handle:
        handle.write(text)
    os.replace(handle.name, path)


def headline(document: dict) -> dict:
    primary, judged = document["summary"]["primary"], document["summary"]["judged"]
    pick = lambda table, key: table[key]["value"] if key in table else None  # noqa: E731
    return {"generated_at": document["generated_at"], "revision": document["run"]["revision"],
            "model": document["run"]["model"], "questions": document["summary"]["operations"]["questions"],
            "question_set": document["run"]["questions"]["sha256"][:12],
            "question_version": document["run"]["questions"].get("version"),
            "hard_execution_accuracy": ((document["breakdowns"].get("difficulty", {}).get("hard") or {})
                                        .get("execution_accuracy") or {}).get("value"),
            **{key: pick(primary, key) for _, key, _, _ in PRIMARY},
            **{key: pick(judged, key) for _, key, _, _ in JUDGED},
            "latency_p50": document["summary"]["operations"]["latency_p50"]}


# -- main --------------------------------------------------------------------

def main(argv=None) -> int:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--data", type=Path, default=Path("data/assistant"))
    parser.add_argument("--out", default="evaluation/results/system_evaluation.json")
    parser.add_argument("--limit", type=int, help="only the first N questions (for a quick check)")
    parser.add_argument("--workers", type=int, default=4)
    parser.add_argument("--consistency", type=int, default=20, help="questions asked again (0 to skip)")
    parser.add_argument("--repeats", type=int, default=2)
    parser.add_argument("--no-judge", action="store_true")
    parser.add_argument("--difficulty", choices=("all", "core", "hard"), default="all")
    parser.add_argument("--own", nargs="?", const="edna", choices=("edna", "ctd", "logger", "both", "all"),
                        help="switch on invented data of one's own (eDNA unless named; both: eDNA and CTD) and add questions about it")
    parser.add_argument("--only-own", action="store_true", help="with --own: ask only the questions about the invented data")
    parser.add_argument("--category", nargs="+", help="ask only the questions of these categories, such as names or follow_up")
    args = parser.parse_args(argv)
    if args.only_own and not args.own:
        parser.error("--only-own needs --own")

    from assistant.agent import MODEL

    questions, meta = build(args.data, args.difficulty)
    if args.own:
        from evaluation.system.own import own_questions
        from evaluation.system.questions import Data

        questions = own_questions(Data(args.data), args.own) + ([] if args.only_own else questions)  # first, so --limit reaches them
        version = meta["version"] + ("+own" if args.own == "edna" else f"+own-{args.own}") + ("-only" if args.only_own else "")
        meta = {**meta, "version": version, "count": len(questions)}
    if args.category:
        questions = [q for q in questions if q.category in args.category]
    if args.limit:
        questions = questions[: args.limit]
    qdicts = [asdict(q) for q in questions]
    by_id = {q["id"]: q for q in qdicts}
    runner = Runner(args.data, judge=not args.no_judge, own=args.own)
    started = time.perf_counter()
    items: list[dict] = []

    def one(question: dict) -> dict:
        outcome = runner.ask(question["text"], question.get("history") or ())
        judged = runner.judge(question, outcome["answer"])
        scores = evaluate(question, outcome, judged)
        return {
            "id": question["id"], "category": question["category"], "lang": question["lang"],
            "difficulty": question.get("difficulty", "core"), "history": question.get("history") or [],
            "earlier_answers": [a[:ANSWER_CHARS] for a in outcome.get("earlier_answers") or []],
            "question": question["text"], "answerable": question["gold"]["answerable"],
            "expected": [f"{n['label']}: {n['value']:g}" for n in question["gold"]["numbers"]] + question["gold"]["mentions"],
            "expected_tools": question["tools"], "sources_expected": question["sources"],
            "answer": outcome["answer"][:ANSWER_CHARS], "answer_truncated": len(outcome["answer"]) > ANSWER_CHARS,
            "tool_calls": [{"name": c["name"], "args": c["args"], "error": c.get("error")} for c in outcome["tool_calls"]],
            "sources": [s.get("id") for s in outcome["sources"]],
            "seconds": outcome["seconds"], "tool_seconds": outcome.get("tool_seconds"), "usage": outcome["usage"], "model_calls": outcome["model_calls"],
            "outcome_error": outcome["error"], "scores": scores,
            "judge": {k: v for k, v in (judged or {}).items() if k != "usage"} or None,
        }

    with ThreadPoolExecutor(max_workers=args.workers) as pool:
        futures = [pool.submit(one, q) for q in qdicts]
        for n, future in enumerate(as_completed(futures), 1):
            item = future.result()
            items.append(item)
            s = item["scores"]
            print(f"[{n}/{len(futures)}] {item['id']:<28} correct={s.get('execution_accuracy')} "
                  f"tool={s.get('tool_recall')} grounded={s.get('number_grounding')} {item['seconds']}s"
                  + (f" ERROR {item['outcome_error']}" if item["outcome_error"] else ""), flush=True)
    order = {q["id"]: k for k, q in enumerate(qdicts)}
    items.sort(key=lambda i: order[i["id"]])
    if args.consistency and args.repeats:
        print(f"asking {args.consistency} questions {args.repeats} more times for consistency", flush=True)
        consistency(runner, items, by_id, args.consistency, args.repeats, args.workers)

    document = {
        "schema": SCHEMA,
        "generated_at": datetime.now(timezone.utc).isoformat(timespec="seconds"),
        "run": {**git_revision(), "model": MODEL, "judge_model": None if args.no_judge else JUDGE_MODEL,
                "questions": {k: meta.get(k) for k in ("version", "difficulty", "count", "sha256")},
                "data_sha256": meta["data_sha256"], "limited": bool(args.limit or args.only_own or args.category),
                "wall_seconds": round(time.perf_counter() - started, 1), "host": "cloud" if os.environ.get("CLOUD_RUN_JOB") else "local"},
        "summary": summarize_run(items),
        "breakdowns": breakdowns(items),
        "timing": timing.build(items),
        "items": items,
    }
    previous = read_previous(args.out)
    history = (previous or {}).get("history", []) if (previous or {}).get("schema") == SCHEMA else []
    document["history"] = (history + [headline(document)])[-HISTORY:]
    write(args.out, document)
    primary = document["summary"]["primary"]
    print(json.dumps({k: round(v["value"], 3) for k, v in primary.items()}, indent=1))
    print(f"wrote {args.out}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
