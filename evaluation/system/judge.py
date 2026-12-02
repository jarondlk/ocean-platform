"""Secondary, model-judged scores (LLM-as-a-judge, G-Eval style rubric with structured output).

These scores are opinions of a model, shown beside the deterministic metrics, never instead
of them. The judge sees the question, the reference facts computed from the data and the
answer; it never sees which model wrote the answer.
"""
from __future__ import annotations

import json
import os
import re

JUDGE_MODEL = os.environ.get("OCEAN_EVAL_JUDGE_MODEL") or os.environ.get("OCEAN_ASSISTANT_MODEL", "gemini-3.8-flash")

RUBRIC = """You grade one answer from a research assistant for Japanese coastal ocean data
(environmental DNA samples, satellite sea-surface temperature, CTD profiles).

You are given the question, reference facts computed directly from the data (may be empty),
whether the data can answer the question at all, and the answer.

Score each from 1 (poor) to 5 (excellent):
- relevance: the answer addresses what was asked, without drifting.
- completeness: it gives what the question needs (for answerable questions, the reference facts;
  for unanswerable ones, a clear statement of what cannot be answered and what can be shown instead).
- clarity: direct answer first, easy to read, appropriately short.
Also judge:
- abstained: true if the answer declines or says the data cannot answer the question.
- states_limits: true if it states a relevant limit of the data (detection is not abundance,
  no detection is not absence, correlation is not cause, coverage gaps), when one matters.
Do not reward length. Do not penalise correct numbers rounded sensibly.
Reply with JSON only."""

SCHEMA = {
    "type": "OBJECT",
    "properties": {
        "relevance": {"type": "INTEGER"},
        "completeness": {"type": "INTEGER"},
        "clarity": {"type": "INTEGER"},
        "abstained": {"type": "BOOLEAN"},
        "states_limits": {"type": "BOOLEAN"},
        "rationale": {"type": "STRING"},
    },
    "required": ["relevance", "completeness", "clarity", "abstained", "states_limits", "rationale"],
}

_DECLINE = re.compile(
    r"(cannot|can't|can not|unable to|not able to|isn't available|is not available|not available|no data|"
    r"does not (?:contain|include|cover|have)|doesn't (?:contain|include|cover|have)|outside (?:the|what)|"
    r"not (?:in|part of) the data|"
    r"できません|ありません|含まれていません|対象外|範囲外|利用できません|お答えできません|データがありません)",
    re.IGNORECASE)


def abstained_by_keywords(answer: str) -> bool:
    """A deterministic fallback: the answer contains a recognisable refusal phrase."""
    return bool(_DECLINE.search(answer or ""))


def reference_facts(question: dict) -> str:
    gold = question["gold"]
    facts = [f"{n['label']}: {n['value']:g}" for n in gold["numbers"]]
    facts += [f"must name: {m}" for m in gold["mentions"]]
    return "; ".join(facts) or "(none)"


class Judge:
    def __init__(self, client, model: str = JUDGE_MODEL):
        self.client, self.model = client, model

    def __call__(self, question: dict, answer: str) -> dict:
        from google.genai import types

        prompt = (f"{RUBRIC}\n\nQuestion ({question['lang']}): {question['text']}\n"
                  f"Answerable from the data: {'yes' if question['gold']['answerable'] else 'no'}\n"
                  f"Reference facts: {reference_facts(question)}\n\nAnswer:\n{answer}")
        response = self.client.models.generate_content(
            model=self.model, contents=prompt,
            config=types.GenerateContentConfig(
                temperature=0.0, max_output_tokens=1024, response_mime_type="application/json",
                response_schema=SCHEMA,
                thinking_config=types.ThinkingConfig(thinking_level="LOW")))
        data = json.loads(response.text)
        out = {k: max(1, min(5, int(data[k]))) for k in ("relevance", "completeness", "clarity")}
        out.update(abstained=bool(data["abstained"]), states_limits=bool(data["states_limits"]),
                   rationale=str(data.get("rationale", ""))[:400])
        usage = response.usage_metadata
        out["usage"] = {"input_tokens": getattr(usage, "prompt_token_count", 0) or 0,
                        "output_tokens": getattr(usage, "candidates_token_count", 0) or 0}
        return out
