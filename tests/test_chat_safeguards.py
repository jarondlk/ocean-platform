"""What bounds the chat and keeps its log and the model free of other people's texts (no model, no network)."""
import json
from types import SimpleNamespace
import uuid

from fastapi import FastAPI
from fastapi.testclient import TestClient
from google.genai import errors, types
import pytest

from api import assistant_routes as routes
from api.rate_limit import InMemoryRateLimiter
from tests.test_user_data_chat import assistant, ocean  # noqa: F401  (fixtures)

DONE = {"type": "done", "answer": "Yes.", "tool_calls": [], "model_calls": 1, "seconds": 1.0, "usage": {"input_tokens": 1, "output_tokens": 1}}


@pytest.fixture
def chat(monkeypatch):
    """ask(person) -> the answer; `ask.stream` is what the assistant does."""
    monkeypatch.setattr(routes, "_assistant", lambda: SimpleNamespace(history=lambda messages: messages, stream=lambda *a: ask.stream()))
    monkeypatch.setattr(routes.evaluation_routes, "timing_table", lambda: None)
    app, person = FastAPI(), SimpleNamespace(id=None)
    app.state.assistant_limiter = InMemoryRateLimiter()

    @app.middleware("http")
    async def identity(request, call_next):
        request.state.current_user = SimpleNamespace(id=person.id)
        return await call_next(request)
    app.include_router(routes.router)
    http = TestClient(app)

    def ask(who):
        person.id = who
        return http.post(routes.CHAT_PATH, json={"messages": [{"role": "user", "text": "How warm is my secret bay?"}]})
    ask.stream = lambda: iter([DONE])
    return ask


ONE, TWO, THREE = (uuid.UUID(int=n) for n in (1, 2, 3))


def test_each_person_has_a_daily_limit_of_their_own(chat, monkeypatch):
    monkeypatch.setattr(routes, "PER_PERSON_DAILY", 1)
    assert [chat(who).status_code for who in (ONE, ONE, TWO, TWO)] == [200, 429, 200, 429]


def test_the_site_has_a_daily_limit_and_a_question_it_refuses_does_not_count_for_the_person(chat, monkeypatch):
    monkeypatch.setattr(routes, "PER_PERSON_DAILY", 2)
    monkeypatch.setattr(routes, "SITE_DAILY", 2)
    assert [chat(who).status_code for who in (ONE, TWO, THREE, ONE, ONE)] == [200, 200, 429, 429, 429]
    refused = chat(THREE)
    assert refused.json()["error"]["code"] == "daily_limit" and int(refused.headers["retry-after"]) > 0
    monkeypatch.setattr(routes, "SITE_DAILY", 100)
    assert [chat(ONE).status_code for _ in range(2)] == [200, 429]  # one was answered before


def test_a_question_does_not_count_while_the_assistant_is_unavailable(chat, monkeypatch):
    monkeypatch.setattr(routes, "PER_PERSON_DAILY", 1)
    monkeypatch.setattr(routes, "SITE_DAILY", 1)
    working = routes._assistant

    def broken():
        raise OSError("no tables")
    monkeypatch.setattr(routes, "_assistant", broken)
    assert [chat(ONE).status_code for _ in range(3)] == [503] * 3
    monkeypatch.setattr(routes, "_assistant", working)
    assert chat(ONE).status_code == 200


@pytest.mark.parametrize("failure, logged", [
    (errors.ClientError(429, {"error": {"message": "secret bay", "status": "RESOURCE_EXHAUSTED"}}), {"kind": "ClientError", "status": 429}),
    (errors.ServerError(503, {"error": {"message": "secret bay", "status": "UNAVAILABLE"}}), {"kind": "ServerError", "status": 503}),
    (KeyError("secret bay"), {"kind": "KeyError"})])
def test_a_failed_answer_is_logged_with_its_kind_and_status_and_no_text(chat, capsys, failure, logged):
    def stream():
        yield {"type": "text", "delta": "It"}
        raise failure
    chat.stream = stream
    assert json.loads(chat(ONE).text.splitlines()[-1])["type"] == "error"
    line, = capsys.readouterr().out.splitlines()
    assert json.loads(line) == {"severity": "WARNING", "message": "assistant_error", "event": "assistant_error", **logged}


def test_the_mark_of_an_incomplete_answer_reaches_the_page(chat):
    chat.stream = lambda: iter([{**DONE, "incomplete": True}])
    done = json.loads(chat(ONE).text.splitlines()[-1])
    assert done["incomplete"] is True and "usage" not in done


def model(assistant, *turns):  # noqa: F811
    """The model answers with these parts in turn, 7 tokens each; returns what it was sent."""
    sent, turns = [], iter(turns)

    def stream(model, contents, config):
        sent.append(list(contents))
        yield types.GenerateContentResponse(
            candidates=[types.Candidate(content=types.Content(role="model", parts=[next(turns)]), finish_reason="STOP")],
            usage_metadata=types.GenerateContentResponseUsageMetadata(prompt_token_count=100, candidates_token_count=7))
    assistant.client.models.generate_content_stream = stream
    return sent


CALL = types.Part(function_call=types.FunctionCall(name="overview", args={}))


@pytest.mark.parametrize("failure, told", [
    (RuntimeError("SELECT secret FROM app_user"), "RuntimeError"),
    (OSError("/private/secret/file"), "OSError"),
    (ValueError("months run from 1 to 12"), "ValueError: months run from 1 to 12")])
def test_the_model_reads_only_the_text_of_errors_about_its_own_request(assistant, failure, told):  # noqa: F811
    def broken():
        raise failure
    assistant.functions["overview"] = broken
    sent = model(assistant, CALL, types.Part(text="Sorry."))
    done = list(assistant.stream([], "What is there?"))[-1]
    assert json.loads(sent[1][-1].parts[0].function_response.response["result"]) == {"error": told}
    assert done["tool_calls"][0]["error"] == told


def test_the_tokens_of_every_call_to_the_model_are_counted(assistant):  # noqa: F811
    model(assistant, CALL, types.Part(text="Much."))
    done = list(assistant.stream([], "What is there?"))[-1]
    assert (done["usage"]["input_tokens"], done["usage"]["output_tokens"]) == (200, 14)
