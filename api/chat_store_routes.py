"""Saved data-assistant chats, kept per account so they follow a person between devices.

All routes are POST with a small JSON body and only ever touch the signed-in
person's own rows: the key is (user_id, chat_id) and user_id always comes from
the verified identity, never from the request.

- /research/assistant/chats/list   {}                      -> {"chats": [summary...]}
- /research/assistant/chats/get    {"id"}                  -> {"chat": chat with "format"}
- /research/assistant/chats/save   {chat}                  -> {"saved": bool, "chat": summary}
- /research/assistant/chats/delete {"id"}                  -> {"deleted": bool}

Every summary carries `version`, a hash of the stored copy. A save that sends
`base` (the version its copy came from) is applied only if the stored copy is
still that version; otherwise it is ignored with saved=false, conflict=true, and
the browser keeps its own copy as a new chat. Device clocks play no part.
A save without `base` (from an older page) is ignored (saved=false) when the
stored copy was changed more recently, so an older device cannot overwrite
newer messages.

`format` says how a chat's messages are written, so new kinds of content can be
added safely. Format 1 is stored as a plain list, as it always was; a later format
is stored as {"format": n, "messages": [...]}. This code reads both but writes only
format 1: readers must be live, and stay the rollback target, before anything writes
a new format. A save in an older format never replaces a chat stored in a newer one;
the browser keeps its own copy instead.

A new kind of chart needs no new format: a chart whose kind this code doesn't know is
kept as it came (within LATER_FIGURE characters), and the page says it can't show it. So after
going back to an earlier release, chats with newer charts still open and save. For that to
hold, a kind never changes once released: a chart with other fields gets a new kind. New
fields of a message do need a new format.
"""
from __future__ import annotations

import hashlib
import json
import logging
import re
from typing import Annotated, Any, Literal, Optional, Union

from fastapi import APIRouter, Request
from fastapi.concurrency import run_in_threadpool
from fastapi.responses import JSONResponse
from pydantic import BaseModel, ConfigDict, Discriminator, Field, Tag, field_validator, model_validator
from sqlalchemy import delete, func, select
from sqlalchemy.exc import IntegrityError, SQLAlchemyError

from db.app_models import AssistantChat

logger = logging.getLogger("ocean.assistant.chats")
router = APIRouter(prefix="/research/assistant/chats", tags=["assistant"])
PATHS = frozenset({"/research/assistant/chats/" + name for name in ("list", "get", "save", "delete")})
MAX_CHATS = 200
MAX_MESSAGES = 60
MAX_MESSAGES_JSON = 600_000
LATER_FIGURE = 30_000
KIND = r"^[a-z][a-z0-9_]{0,39}$"
FORMAT = 1  # the newest message format this API accepts in a save
CHAT_ID = r"^[a-z0-9][a-z0-9-]{1,47}$"
VERSION = r"^[0-9a-f]{16}$"


class _Strict(BaseModel):
    model_config = ConfigDict(extra="forbid")


class StoredTool(_Strict):
    name: str = Field(max_length=100)
    args: Optional[dict[str, Any]] = None


class StoredSource(_Strict):
    name: str = Field(max_length=500)
    url: Optional[str] = Field(default=None, max_length=2000)
    id: Optional[str] = Field(default=None, pattern=r"^[a-z0-9][a-z0-9-]{1,63}$")  # source register entry


class ShareColumn(_Strict):
    key: str = Field(max_length=40)
    samples: int = Field(ge=0)
    detected: int = Field(ge=0)


class ShareFigure(_Strict):
    kind: Literal["share"]
    by: Literal["year", "month", "season", "sst"]
    taxon: str = Field(max_length=160)
    split_at_c: Optional[float] = None
    columns: list[ShareColumn] = Field(max_length=60)


class MapPoint(_Strict):
    label: str = Field(max_length=120)
    lat: float = Field(ge=-90, le=90)
    lon: float = Field(ge=-180, le=180)
    samples: int = Field(ge=0)
    detected: Optional[int] = Field(default=None, ge=0)


class MapFigure(_Strict):
    kind: Literal["map"]
    taxon: Optional[str] = Field(default=None, max_length=160)
    points: list[MapPoint] = Field(max_length=150)


class TopTaxon(_Strict):
    taxon: str = Field(max_length=160)
    rank: Optional[str] = Field(default=None, max_length=20)
    detected: int = Field(ge=1)


class TopFigure(_Strict):
    kind: Literal["top"]
    place: Optional[str] = Field(default=None, max_length=80)
    samples: int = Field(ge=1)
    taxa: list[TopTaxon] = Field(min_length=2, max_length=10)
    years: Optional[list[Annotated[int, Field(ge=1900, le=2100)]]] = Field(default=None, max_length=30)
    months: Optional[list[Annotated[int, Field(ge=1, le=12)]]] = Field(default=None, max_length=12)
    date_from: Optional[str] = Field(default=None, pattern=r"^\d{4}-\d{2}-\d{2}$")
    date_to: Optional[str] = Field(default=None, pattern=r"^\d{4}-\d{2}-\d{2}$")


class SstPoint(_Strict):
    period: str = Field(pattern=r"^\d{4}(-\d{2})?$")
    mean_c: float
    min_c: Optional[float] = None
    max_c: Optional[float] = None


class SstFigure(_Strict):
    kind: Literal["sst"]
    area: str = Field(max_length=80)
    by: Literal["month", "year"]
    points: list[SstPoint] = Field(max_length=120)


class Counted(_Strict):
    samples: int = Field(ge=0)
    detected: int = Field(ge=0)


class CompareFigure(_Strict):
    kind: Literal["compare"]
    taxon: str = Field(max_length=160)
    site: str = Field(max_length=120)
    radius_km: float = Field(ge=0, le=1000)
    months: Optional[list[Annotated[int, Field(ge=1, le=12)]]] = Field(default=None, max_length=12)
    yours: Counted
    ocean: Counted


class CtdGroup(_Strict):
    key: str = Field(pattern=r"^(\d{1,5}-\d{1,5}|\d{4}-\d{2})$")  # a depth band in metres, or a month
    n: int = Field(ge=1)
    mean: float
    min: float
    max: float


class CtdFigure(_Strict):
    kind: Literal["ctd"]
    by: Literal["depth", "month"]
    variable: str = Field(max_length=40)
    unit: Optional[str] = Field(default=None, max_length=20)
    station: Optional[str] = Field(default=None, max_length=120)
    depth_max_m: Optional[float] = None
    casts: int = Field(ge=1)
    stations: int = Field(ge=1)
    first: str = Field(pattern=r"^\d{4}-\d{2}-\d{2}$")
    last: str = Field(pattern=r"^\d{4}-\d{2}-\d{2}$")
    groups: list[CtdGroup] = Field(min_length=2, max_length=120)


class LaterFigure(BaseModel):
    """A chart from a newer release, kept as it is. It is never drawn by this one."""
    model_config = ConfigDict(extra="allow")
    kind: str = Field(pattern=KIND)

    @model_validator(mode="after")
    def _bounded(self):
        if len(json.dumps(self.model_extra, ensure_ascii=False, allow_nan=False)) > LATER_FIGURE:  # NaN isn't JSON either
            raise ValueError("Chart too large")
        return self


KINDS = ("share", "top", "map", "sst", "compare", "ctd", "own")


def _kind(value) -> Optional[str]:
    """Which model reads a chart: its own for a known kind, wherever that kind is allowed, otherwise LaterFigure."""
    kind = value.get("kind") if isinstance(value, dict) else getattr(value, "kind", None)
    return kind if kind in KINDS else "later"


def _one_of(**models):
    return Annotated[Union[tuple(Annotated[model, Tag(kind)] for kind, model in models.items())], Discriminator(_kind)]


class OwnFigure(_Strict):
    """A chart from one of the person's own datasets, always with that dataset's name."""
    kind: Literal["own"]
    dataset: str = Field(max_length=120)
    not_shown: int = Field(default=0, ge=0)
    figure: _one_of(share=ShareFigure, top=TopFigure, map=MapFigure, compare=CompareFigure, ctd=CtdFigure, later=LaterFigure)


StoredFigure = _one_of(share=ShareFigure, top=TopFigure, map=MapFigure, sst=SstFigure, own=OwnFigure, later=LaterFigure)


class StoredMessage(_Strict):
    role: Literal["user", "assistant"]
    text: str = Field(max_length=60_000)
    tools: Optional[list[StoredTool]] = Field(default=None, max_length=40)
    sources: Optional[list[StoredSource]] = Field(default=None, max_length=80)
    figures: Optional[list[StoredFigure]] = Field(default=None, max_length=3)  # charts and maps built from tool results
    status: Optional[Literal["done", "error"]] = None


class ChatId(_Strict):
    id: str = Field(pattern=CHAT_ID)


class ChatBody(_Strict):
    id: str = Field(pattern=CHAT_ID)
    title: str = Field(default="", max_length=80)
    archived: bool = False
    created: int = Field(ge=0, le=2**53)
    updated: int = Field(ge=0, le=2**53)
    messages: list[StoredMessage] = Field(max_length=MAX_MESSAGES)
    base: Optional[str] = Field(default=None, pattern=VERSION)  # version this copy was based on
    format: int = Field(default=1, ge=1, le=FORMAT)

    @field_validator("title")
    @classmethod
    def _printable(cls, title: str) -> str:
        return re.sub(r"[\x00-\x1f\x7f]", " ", title)  # PostgreSQL refuses a NUL in a text


class Empty(_Strict):
    pass


def _error(status: int, code: str, message: str) -> JSONResponse:
    return JSONResponse(status_code=status, content={"error": {"code": code, "message": message}})


def _read(messages_json: str) -> tuple[int, list]:
    """The stored message format and messages; a plain list is format 1."""
    stored = json.loads(messages_json)
    return (stored["format"], stored["messages"]) if isinstance(stored, dict) else (1, stored)


def _version(row: AssistantChat) -> str:
    """A hash of everything stored for the chat: it changes whenever a save changes it."""
    stored = json.dumps([row.title, row.archived, row.created_ms, row.updated_ms, row.messages_json],
                        ensure_ascii=False, separators=(",", ":"))
    return hashlib.sha256(stored.encode()).hexdigest()[:16]


def _summary(row: AssistantChat) -> dict:
    return {"id": row.chat_id, "title": row.title, "archived": row.archived,
            "created": row.created_ms, "updated": row.updated_ms, "version": _version(row)}


async def _parse(request: Request, model):
    try:
        return model.model_validate_json(await request.body() or b"{}")
    except ValueError:
        return None


def _run(request: Request, work):
    """Run one transaction; storage problems become a 503 the browser can wait out."""
    try:
        with request.app.state.chat_session_factory() as session:
            with session.begin():
                return work(session, request.state.current_user.id)
    except IntegrityError:
        # Two devices created the same chat at once; a save retries once.
        return _error(409, "conflict", "This chat changed at the same time; try again")
    except SQLAlchemyError:
        logger.exception("saved chats unavailable")
        return _error(503, "chats_unavailable", "Saved chats are unavailable right now")


@router.post("/list")
async def list_chats(request: Request):
    if await _parse(request, Empty) is None:
        return _error(422, "invalid_request", "No fields are accepted")

    def work(session, user_id):
        rows = session.scalars(select(AssistantChat).where(AssistantChat.user_id == user_id)
            .order_by(AssistantChat.updated_ms.desc()).limit(MAX_CHATS)).all()
        return {"chats": [_summary(row) for row in rows]}
    return await _threaded(request, work)


@router.post("/get")
async def get_chat(request: Request):
    body = await _parse(request, ChatId)
    if body is None:
        return _error(422, "invalid_request", "Send the chat id")

    def work(session, user_id):
        row = session.get(AssistantChat, (user_id, body.id))
        if row is None:
            return _error(404, "not_found", "This chat is not saved")
        stored_format, messages = _read(row.messages_json)
        return {"chat": {**_summary(row), "format": stored_format, "messages": messages}}
    return await _threaded(request, work)


@router.post("/save")
async def save_chat(request: Request):
    body = await _parse(request, ChatBody)
    if body is None:
        return _error(422, "invalid_request", "Send a chat with its messages")
    messages_json = json.dumps([m.model_dump(exclude_unset=True) for m in body.messages],
                               ensure_ascii=False, separators=(",", ":"))
    if len(messages_json) > MAX_MESSAGES_JSON:
        return _error(413, "chat_too_large", "This chat is too long to save")

    def work(session, user_id):
        row = session.get(AssistantChat, (user_id, body.id), with_for_update=True)
        if row is None:
            count = session.scalar(select(func.count()).select_from(AssistantChat).where(AssistantChat.user_id == user_id))
            if count >= MAX_CHATS:
                return _error(409, "too_many_chats", f"Up to {MAX_CHATS} chats can be saved; delete some first")
            row = AssistantChat(user_id=user_id, chat_id=body.id)
            session.add(row)
        elif _read(row.messages_json)[0] > body.format:
            return {"saved": False, "conflict": True, "chat": _summary(row)}
        elif body.base is not None:
            if _version(row) != body.base:
                return {"saved": False, "conflict": True, "chat": _summary(row)}
        elif row.updated_ms > body.updated:
            return {"saved": False, "chat": _summary(row)}
        row.title, row.archived, row.messages_json = body.title.strip(), body.archived, messages_json
        row.created_ms, row.updated_ms = body.created, body.updated
        session.flush()
        return {"saved": True, "chat": _summary(row)}
    result = await _threaded(request, work)
    if isinstance(result, JSONResponse) and result.status_code == 409 and b"conflict" in result.body:
        return await _threaded(request, work)
    return result


@router.post("/delete")
async def delete_chat(request: Request):
    body = await _parse(request, ChatId)
    if body is None:
        return _error(422, "invalid_request", "Send the chat id")

    def work(session, user_id):
        result = session.execute(delete(AssistantChat).where(
            AssistantChat.user_id == user_id, AssistantChat.chat_id == body.id))
        return {"deleted": result.rowcount > 0}
    return await _threaded(request, work)


async def _threaded(request: Request, work):
    return await run_in_threadpool(_run, request, work)
