"""How the chat ends an answer: at the lookup limit, and when the model stops early (no model, no network)."""
import json
from types import SimpleNamespace

from google.genai import types
import pytest

from assistant import agent
from assistant.agent import MAX_TOOL_CALLS, NO_LOOKUPS_LEFT, SYSTEM, UNFINISHED
from tests.test_assistant_tools import tools as ocean  # noqa: F401  (fixture)
from tests.test_user_data_chat import assistant  # noqa: F401  (fixture)


def look(name="overview"):
    return types.Part(function_call=types.FunctionCall(name=name, args={}))


def play(assistant, turns, question="How many?", stop="STOP"):  # noqa: F811
    """Answer with the model's turns, each a list of texts and lookups; `stop`: why the last one ended. Returns the events and what each call was asked with."""
    asked, turns = [], list(turns)

    def stream(model, contents, config):
        parts = [types.Part(text=part) if isinstance(part, str) else part for part in turns[len(asked)]]
        asked.append(SimpleNamespace(config=config, contents=list(contents)))
        reason = types.FinishReason(stop) if len(asked) == len(turns) else types.FinishReason.STOP
        yield SimpleNamespace(usage_metadata=None, candidates=[SimpleNamespace(content=SimpleNamespace(parts=parts), finish_reason=None)])
        yield SimpleNamespace(usage_metadata=None, candidates=[SimpleNamespace(content=None, finish_reason=reason)])
    assistant.client.models.generate_content_stream = stream
    return list(assistant.stream([], question)), asked


def mode(call):
    return call.config.tool_config and call.config.tool_config.function_calling_config.mode


@pytest.mark.parametrize("stop", ["MAX_TOKENS", "SAFETY", "RECITATION"])
def test_an_answer_that_was_cut_off_says_so_and_a_whole_one_does_not(assistant, stop):  # noqa: F811
    done = play(assistant, [[look()], ["| Site | Sam"]], stop=stop)[0][-1]
    assert done["incomplete"] is True and done["answer"] == "| Site | Sam"
    assert "incomplete" not in play(assistant, [[look()], ["All of it."]])[0][-1]


def test_at_the_lookup_limit_the_results_are_written_up(assistant):  # noqa: F811
    events, asked = play(assistant, [*[["Let me look.", look()]] * MAX_TOOL_CALLS, ["Three samples; the rest is missing."]])
    assert events[-1]["answer"] == "Three samples; the rest is missing." and len(events[-1]["tool_calls"]) == MAX_TOOL_CALLS
    assert [mode(call) for call in asked] == [None] * MAX_TOOL_CALLS + ["NONE"]
    assert asked[-1].config.system_instruction == asked[0].config.system_instruction + NO_LOOKUPS_LEFT and SYSTEM in asked[0].config.system_instruction


def test_the_model_knows_the_date_in_japan(assistant, monkeypatch):  # noqa: F811
    from datetime import datetime, timezone

    late = datetime(2026, 11, 30, 20, tzinfo=timezone.utc)
    monkeypatch.setattr(agent, "datetime", SimpleNamespace(now=lambda zone: late.astimezone(zone)))
    assert "Today is 1 December 2026 in Japan" in play(assistant, [["Hello!"]])[1][0].config.system_instruction


def test_the_lookup_limit_also_holds_within_one_step(assistant):  # noqa: F811
    events, asked = play(assistant, [[look()] * 4, [look()] * (MAX_TOOL_CALLS + 5), ["Done."]])
    assert len(events[-1]["tool_calls"]) == sum(e["type"] == "tool" for e in events) == MAX_TOOL_CALLS
    replies = [json.loads(part.function_response.response["result"]) for part in asked[-1].contents[-1].parts]
    assert len(replies) == MAX_TOOL_CALLS + 5 and sum("Not looked up" in str(reply.get("error")) for reply in replies) == 9
    assert mode(asked[-1]) == "NONE" and events[-1]["answer"] == "Done."


def test_a_model_that_ends_without_a_word_is_asked_again(assistant):  # noqa: F811
    for turns in ([[look()], [], ["Three samples."]], [*[[look()]] * MAX_TOOL_CALLS, [look()], ["Three samples."]]):
        events, asked = play(assistant, turns)
        assert events[-1]["answer"] == "Three samples." == events[-2]["delta"] and mode(asked[-1]) == "NONE" and len(events[-1]["tool_calls"]) <= MAX_TOOL_CALLS
    assert "Write the answer now" in asked[-1].contents[-1].parts[0].function_response.response["result"]  # a lookup asked for after the limit gets a reply too


def test_an_empty_reply_that_was_refused_is_not_asked_for_again(assistant):  # noqa: F811
    events, asked = play(assistant, [[look()], []], stop="SAFETY")
    assert len(asked) == 2 and events[-1]["incomplete"] is True and events[-1]["answer"] == UNFINISHED["en"]


@pytest.mark.parametrize("question, lang", [("How many?", "en"), ("何件ですか？", "ja"), ("How many?\n\n(Answer in Japanese.)", "ja")])
def test_an_empty_answer_is_excused_in_the_language_of_the_question(assistant, question, lang):  # noqa: F811
    events, asked = play(assistant, [[look()], [""], [""], [""]], question)
    assert [mode(call) for call in asked] == [None, None, "NONE", "NONE"]
    assert events[-1]["answer"] == UNFINISHED[lang] == events[-2]["delta"]
