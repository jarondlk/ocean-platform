"""A quick check of the chat after a change: about 60 questions of every kind, in about two minutes.

    python -m evaluation.system.check                 # billable model calls, like evaluation.system.run
    python -m evaluation.system.check --shift 1       # other questions of the same kinds, or the other language

Prints every wrong answer with what was expected and looked up, asks it once more to tell chance from a fault, and
ends with exit code 1 if there was one. Nothing is saved: use evaluation.system.run for results to keep and compare.
"""
from __future__ import annotations

import argparse
from collections import defaultdict
from concurrent.futures import ThreadPoolExecutor
from dataclasses import asdict
from pathlib import Path
import sys
import time

from evaluation.system.questions import Data, Question, build
from evaluation.system.run import Runner, evaluate

# Kinds of which two are asked: what was corrected most recently, and questions the data can't answer.
TWICE = {"unanswerable", "misleading", "period", "outside_series", "names", "except_place", "two_places", "follow_up_answer"}


def pick(questions: list[Question], own: list[Question], shift: int = 0) -> list[Question]:
    """One or two questions of each kind, and each of one's own data once, English and Japanese in turn."""
    kinds, chosen = defaultdict(dict), []
    for question in questions:
        kinds[question.category].setdefault(question.id.rsplit("-", 1)[0], {})[question.lang] = question
    for kind, pairs in kinds.items():
        pairs = list(pairs.values())
        for n in range(min(2 if kind in TWICE else 1, len(pairs))):
            chosen.append(pairs[(shift + n * max(1, len(pairs) // 2)) % len(pairs)])
    mine = defaultdict(dict)
    for question in own:
        mine[question.id.rsplit("-", 1)[0]][question.lang] = question
    return [pair.get(("en", "ja")[(n + shift) % 2]) or next(iter(pair.values())) for n, pair in enumerate([*chosen, *mine.values()])]


def faults(scores: dict, error: str | None) -> list[str]:
    return [text for wrong, text in ((error, f"failed: {error}"), (scores.get("execution_accuracy") is False, "wrong or incomplete"),
                                     (scores.get("abstention_correct") is False, "answered although the data can't"), (not error and not scores["language_match"], "other language")) if wrong]


def main(argv=None) -> int:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--data", type=Path, default=Path("data/assistant"))
    parser.add_argument("--workers", type=int, default=8)
    parser.add_argument("--shift", type=int, default=0, help="ask other questions of the same kinds")
    args = parser.parse_args(argv)
    from evaluation.system.own import own_questions

    started = time.perf_counter()
    questions = [asdict(q) for q in pick(build(args.data)[0], own_questions(Data(args.data), "all"), args.shift)]
    plain, own = Runner(args.data, judge=False), Runner(args.data, judge=False, own="all")

    def ask(question):
        runner = own if question["category"] == "own_data" else plain
        outcome = runner.ask(question["text"], question["history"])
        scores = evaluate(question, outcome, None)
        return outcome, scores, faults(scores, outcome["error"])

    def one(question):
        outcome, scores, wrong = ask(question)
        return question, outcome, scores, wrong, ask(question)[2] if wrong else None

    wrong_ones, unfounded, seconds = 0, [], []
    with ThreadPoolExecutor(max_workers=args.workers) as pool:
        for question, outcome, scores, wrong, again in pool.map(one, questions):
            seconds.append(outcome["seconds"] or 0)
            if scores["ungrounded_numbers"]:
                unfounded.append(f"{question['id']}: {', '.join(scores['ungrounded_numbers'])}")
            if wrong:
                wrong_ones += 1
                gold = question["gold"]
                print(f"\n{question['id']}: {'; '.join(wrong)} ({'wrong again' if again else 'right'} when asked once more)")
                print("  asked:   ", " / ".join([*question["history"], question["text"]]))
                print("  expected:", "; ".join([f"{n['label']}: {n['value']:g}" for n in gold["numbers"]] + gold["mentions"]) or "that the data can't answer this")
                print("  looked up:", "; ".join(f"{c['name']}({', '.join(f'{k}={v}' for k, v in c['args'].items())})" for c in outcome["tool_calls"]) or "nothing")
                print("  answered:", outcome["answer"][:1500].replace("\n", "\n    "), flush=True)
    if unfounded:
        print("\nNumbers in no lookup's result (often a sum the model made):", *unfounded, sep="\n  ")
    print(f"\n{len(questions)} questions, {wrong_ones} wrong, slowest answer {max(seconds):.0f} s, {time.perf_counter() - started:.0f} s in all")
    return 1 if wrong_ones else 0


if __name__ == "__main__":
    sys.exit(main())
