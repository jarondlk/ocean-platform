"""Chat assistant endpoint: one streamed answer per message.

POST /research/assistant/chat with {"messages": [{"role": "user"|"assistant", "text": ...}], "locale": "en"|"ja"}.
The last message is the new question; earlier ones are the conversation so far,
kept by the browser. The response is newline-delimited JSON events:
{"type": "estimate", ...}, {"type": "tool", ...}, {"type": "text", "delta": ...},
{"type": "done", ...} or {"type": "error", ...}. An estimate gives the seconds an answer
usually still needs ("seconds", median) and rarely exceeds ("upper", 90th percentile), from the
latest system evaluation run; one is sent first and again as each data lookup starts. Daily limits are counted per person and for the site.
"""
from __future__ import annotations

from functools import lru_cache
import json
import logging
import os
from pathlib import Path
from typing import Literal

from fastapi import APIRouter, Request
from fastapi.concurrency import run_in_threadpool
from fastapi.responses import JSONResponse, StreamingResponse
from pydantic import BaseModel, ConfigDict, Field
from sqlalchemy.exc import SQLAlchemyError

from api import v1_evaluation_routes as evaluation_routes
from api.rate_limit import RateLimitPolicy, Uncounted
from assistant import timing

logger = logging.getLogger("ocean.assistant")
router = APIRouter(prefix="/research/assistant", tags=["assistant"])
CHAT_PATH = "/research/assistant/chat"
DATA_ENV = "OCEAN_ASSISTANT_DATA"
PER_PERSON_DAILY = int(os.environ.get("OCEAN_ASSISTANT_DAILY_PER_PERSON", "50"))
SITE_DAILY = int(os.environ.get("OCEAN_ASSISTANT_DAILY_SITE", "300"))


class Message(BaseModel):
    model_config = ConfigDict(extra="forbid", strict=True)
    role: Literal["user", "assistant"]
    text: str = Field(min_length=1, max_length=8000)


class ChatRequest(BaseModel):
    model_config = ConfigDict(extra="forbid", strict=True)
    messages: list[Message] = Field(min_length=1, max_length=40)
    locale: Literal["en", "ja"] = "en"


def enabled(environ=os.environ) -> bool:
    path = environ.get(DATA_ENV)
    return bool(path) and (Path(path) / "edna_samples.parquet").is_file()


@lru_cache(maxsize=1)
def _assistant():
    from assistant.agent import Assistant
    return Assistant(Path(os.environ[DATA_ENV]))


def usage_log(fields: dict, severity: str = "INFO") -> None:
    """One structured line on stdout; Cloud Run turns it into a jsonPayload log entry.

    Python's logging is not configured in the API container, so logger.info
    never reaches Cloud Logging. Usage only: never question or answer text.
    """
    print(json.dumps({"severity": severity, "message": fields.get("event", "assistant"), **fields}), flush=True)


def _own_tools(request: Request, assistant):
    """(this person's tools for the datasets they switched on, or None; whether those couldn't be reached)."""
    from api.user_data_chat import switched_on
    from assistant.own_data import OwnTools
    factory = getattr(request.app.state, "chat_session_factory", None)
    if factory is None:
        return None, False
    try:
        datasets = switched_on(factory, request.state.current_user.id)
    except SQLAlchemyError as failure:  # OCEAN's own data can still be asked about
        logger.error("own datasets unavailable for chat: %s", type(failure).__name__)
        return None, True
    return (OwnTools(datasets, assistant.tools) if datasets else None), False


def _error(status, code, message):
    return JSONResponse(status_code=status, content={"error": {"code": code, "message": message}})


@router.post("/chat")
async def chat(request: Request):
    try:
        body = ChatRequest.model_validate_json(await request.body())
    except ValueError:
        return _error(422, "invalid_request", "Send messages ending with your question")
    if body.messages[-1].role != "user":
        return _error(422, "invalid_request", "The last message must be your question")
    limiter = request.app.state.assistant_limiter
    user = request.state.current_user
    counted = []

    async def give_back():
        for count in counted:
            await run_in_threadpool(limiter.give_back, **count)

    for subject, policy in ((str(user.id), RateLimitPolicy("assistant_person_day", PER_PERSON_DAILY, 86400)),
                            ("site", RateLimitPolicy("assistant_site_day", SITE_DAILY, 86400))):
        retry = await run_in_threadpool(limiter.retry_after, subject=subject, policy=policy)
        if retry is not None:
            await give_back()  # a refused question doesn't count for the person
        counted.append({"subject": subject, "policy": policy})
        if isinstance(retry, Uncounted):
            return _error(503, "limits_unavailable", "Questions can't be counted just now. Please try again.")
        if retry is not None:
            response = _error(429, "daily_limit", "The daily question limit has been reached. Please try again later.")
            response.headers["Retry-After"] = str(retry)
            return response
    try:
        assistant = await run_in_threadpool(_assistant)
    except Exception:
        logger.exception("assistant unavailable")
        await give_back()
        return _error(503, "assistant_unavailable", "The assistant is unavailable")
    own, own_unavailable = await run_in_threadpool(_own_tools, request, assistant)
    history = assistant.history([m.model_dump() for m in body.messages[:-1]])
    question = body.messages[-1].text
    if body.locale == "ja":
        question += "\n\n(Answer in Japanese.)"

    table = await run_in_threadpool(evaluation_routes.timing_table)

    def estimate(lookups: int) -> str | None:
        found = timing.estimate(table, body.locale, lookups)
        return json.dumps({"type": "estimate", **found}) + "\n" if found else None

    def events():
        lookups = 0
        try:
            first = estimate(0)
            if first:
                yield first
            for event in assistant.stream(history, question, own, own_unavailable):
                if event["type"] == "done":
                    # Usage only: no question or answer text in logs.
                    usage_log({"event": "assistant_turn", "user": str(user.id),
                        "tools": [c["name"] for c in event["tool_calls"]], "model_calls": event["model_calls"],
                        "seconds": event["seconds"], **event["usage"]})
                    event = {k: v for k, v in event.items() if k != "usage"}
                yield json.dumps(event, ensure_ascii=False, default=str) + "\n"
                if event["type"] == "tool":
                    lookups += 1
                    update = estimate(lookups)
                    if update:
                        yield update
        except Exception as error:
            # The status an outside service answered with, such as 429: the kind alone doesn't tell them apart.
            status = getattr(error, "code", None)
            usage_log({"event": "assistant_error", "kind": type(error).__name__, **({"status": status} if type(status) is int else {})}, severity="WARNING")
            yield json.dumps({"type": "error", "message": "The assistant could not finish this answer."}) + "\n"

    return StreamingResponse(events(), media_type="application/x-ndjson",
                             headers={"X-Accel-Buffering": "no"})
