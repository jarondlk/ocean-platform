"""Saved assistant chats on real PostgreSQL after the actual migrations."""
from __future__ import annotations

import os
import uuid

from fastapi.testclient import TestClient
import pytest
from sqlalchemy import create_engine, text
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import sessionmaker

import config
from db.app_models import AppUser, AssistantChat

pytestmark = pytest.mark.skipif(
    os.environ.get("RUN_POSTGRES_INTEGRATION") != "1",
    reason="requires the disposable PostgreSQL integration service",
)


@pytest.fixture
def account():
    engine = create_engine(config.DATABASE_URL, pool_pre_ping=True)
    factory = sessionmaker(bind=engine, expire_on_commit=False)
    identity, subject = uuid.uuid4(), "chats-" + uuid.uuid4().hex
    with factory.begin() as session:
        session.add(AppUser(id=identity, auth_subject=subject, auth_provider="oidc",
            email=subject + "@example.org", role="researcher", account_type="research", status="active"))
    yield engine, factory, identity, subject
    with factory.begin() as session:
        session.execute(text("DELETE FROM app_user WHERE id = :id"), {"id": identity})
    engine.dispose()


def test_migrated_table_enforces_bounds_and_follows_the_account(account):
    engine, factory, identity, _ = account
    with factory.begin() as session:
        session.add(AssistantChat(user_id=identity, chat_id="cpg1", title="t", archived=False,
            messages_json="[]", created_ms=1, updated_ms=1_800_000_000_000))
    for bad in ({"chat_id": "x"}, {"messages_json": "x" * 600_001}, {"updated_ms": -1}):
        values = {"user_id": identity, "chat_id": "cpg2", "title": "t", "archived": False,
            "messages_json": "[]", "created_ms": 1, "updated_ms": 1, **bad}
        with pytest.raises(IntegrityError), factory.begin() as session:
            session.add(AssistantChat(**values))
    with factory.begin() as session:
        session.execute(text("DELETE FROM app_user WHERE id = :id"), {"id": identity})
    with engine.connect() as connection:
        assert connection.scalar(text("SELECT count(*) FROM assistant_chat WHERE user_id = :id"), {"id": identity}) == 0


def test_serving_role_has_exactly_chat_rights_when_present():
    engine = create_engine(config.DATABASE_URL)
    with engine.connect() as connection:
        if not connection.scalar(text("SELECT EXISTS(SELECT 1 FROM pg_roles WHERE rolname='ocean_v1_serving')")):
            pytest.skip("no serving role in this database")
        rights = {p: connection.scalar(text("SELECT has_table_privilege('ocean_v1_serving','public.assistant_chat',:p)"), {"p": p})
            for p in ("SELECT", "INSERT", "UPDATE", "DELETE", "TRUNCATE", "REFERENCES", "TRIGGER")}
    engine.dispose()
    assert rights == {"SELECT": True, "INSERT": True, "UPDATE": True, "DELETE": True,
        "TRUNCATE": False, "REFERENCES": False, "TRIGGER": False}


def test_saved_chat_routes_on_postgres(account):
    # The authenticated host itself requires an ocean_v1_* database; the routes'
    # own SQL (row lock, upsert, delete) is exercised here on the migrated schema.
    from types import SimpleNamespace
    from fastapi import FastAPI
    from api import chat_store_routes
    _, factory, identity, _ = account
    app = FastAPI()
    app.state.chat_session_factory = factory

    @app.middleware("http")
    async def signed_in(request, call_next):
        request.state.current_user = SimpleNamespace(id=identity)
        return await call_next(request)
    app.include_router(chat_store_routes.router)
    chat = {"id": "cpg-route", "title": "Fish", "archived": False, "created": 1, "updated": 5,
        "messages": [{"role": "user", "text": "日本の魚"}, {"role": "assistant", "text": "a", "status": "done", "sources": [{"name": "ANEMONE", "url": None}]}]}
    with TestClient(app) as client:
        def post(name, body):
            return client.post("/research/assistant/chats/" + name, json=body)
        assert post("save", chat).json()["saved"] is True
        assert post("save", {**chat, "updated": 4}).json()["saved"] is False
        assert post("save", {**chat, "updated": 6, "title": "Fish 2"}).json()["saved"] is True
        assert post("get", {"id": "cpg-route"}).json()["chat"]["messages"] == chat["messages"]
        assert [(c["id"], c["title"]) for c in post("list", {}).json()["chats"]] == [("cpg-route", "Fish 2")]
        assert post("delete", {"id": "cpg-route"}).json() == {"deleted": True}
        assert post("delete", {"id": "cpg-route"}).json() == {"deleted": False}
