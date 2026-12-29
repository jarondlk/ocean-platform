"""People's own datasets on real PostgreSQL after the actual migrations."""
from __future__ import annotations

import base64
from concurrent.futures import ThreadPoolExecutor
from types import SimpleNamespace

from fastapi import FastAPI
from fastapi.testclient import TestClient
from sqlalchemy import create_engine, text
import pytest

import config
from tests.integration.test_saved_chats_postgres import account, pytestmark  # noqa: F401  (fixture and skip rule)


def service(factory, identity):
    from api import user_data_routes
    app = FastAPI()
    app.state.chat_session_factory = factory

    @app.middleware("http")
    async def signed_in(request, call_next):
        request.state.current_user = SimpleNamespace(id=identity)
        return await call_next(request)
    app.include_router(user_data_routes.router)
    return TestClient(app)


def test_routes_and_account_removal(account):  # noqa: F811
    engine, factory, identity, _ = account
    with service(factory, identity) as client:
        def post(name, body):
            return client.post("/my-data/" + name, json=body)
        dataset = post("create", {"name": "湾", "kind": "edna"}).json()["dataset"]["id"]
        for _ in range(2):  # adding a file, then replacing it
            for role, content in (("samples", b"sample_id,site,collected_at\nA1,Bay,2024-06-01\n"), ("detections", b"sample_id,taxon,reads\nA1,Mugil cephalus,3\n")):
                answer = post("upload", {"id": dataset, "role": role, "filename": "f.csv", "content": base64.b64encode(content).decode()})
                assert answer.status_code == 200, answer.text
        assert post("update", {"id": dataset, "status": "ready"}).json()["dataset"]["status"] == "ready"
        assert base64.b64decode(post("download", {"id": dataset, "role": "samples"}).json()["content"]).startswith(b"sample_id")
        new = base64.b64encode(b"sample_id,site,collected_at\nA1,Cape,2024-06-02\n").decode()
        assert post("upload", {"id": dataset, "role": "samples", "filename": "g.csv", "content": new, "replace": True}).json()["dataset"]["replacement"]["report"]["ok"]
        used = post("replace", {"id": dataset, "action": "use"}).json()["dataset"]
        assert used["version"] == 2 and [s["site"] for s in used["sites"]] == ["Cape"] and len(used["files"]) == 2
        assert post("list", {}).json()["usage"]["datasets"] == 1
    with factory.begin() as session:
        session.execute(text("DELETE FROM app_user WHERE id = :id"), {"id": identity})
    with engine.connect() as connection:
        for table in ("user_dataset", "user_dataset_file"):
            assert connection.scalar(text(f"SELECT count(*) FROM {table} WHERE user_id = :id"), {"id": identity}) == 0


def test_a_draft_being_changed_in_another_tab_is_not_cleared_away(account):  # noqa: F811
    _, factory, identity, _ = account
    with service(factory, identity) as client:
        old, changing = (client.post("/my-data/create", json={"name": name, "kind": "edna"}).json()["dataset"]["id"] for name in ("Old", "Changing"))
        with factory.begin() as session:
            session.execute(text("UPDATE user_dataset SET updated_at = now() - interval '8 days' WHERE user_id = :id"), {"id": identity})
        with factory.begin() as tab:
            tab.execute(text("SELECT 1 FROM user_dataset WHERE user_id = :id AND dataset_id = :dataset FOR UPDATE"), {"id": identity, "dataset": changing})
            assert [d["id"] for d in client.post("/my-data/list", json={}).json()["datasets"]] == [changing]
            tab.execute(text("UPDATE user_dataset SET updated_at = now() WHERE dataset_id = :dataset"), {"dataset": changing})
        assert [d["id"] for d in client.post("/my-data/list", json={}).json()["datasets"]] == [changing] and old != changing


def test_checking_again_waits_for_a_change_in_another_tab(account):  # noqa: F811
    _, factory, identity, _ = account
    with service(factory, identity) as client, ThreadPoolExecutor(1) as pool:
        dataset = client.post("/my-data/create", json={"name": "Bay", "kind": "edna"}).json()["dataset"]["id"]
        with factory.begin() as session:
            session.execute(text("UPDATE user_dataset SET report_json = replace(report_json, '\"rules\": ', '\"rules\": -') WHERE dataset_id = :dataset"), {"dataset": dataset})
            before = session.scalar(text("SELECT report_json FROM user_dataset WHERE dataset_id = :dataset"), {"dataset": dataset})
        assert '"rules": -' in before
        with factory.begin() as tab:
            tab.execute(text("UPDATE user_dataset SET report_json = replace(report_json, '\"rules\": -', '\"rules\": '), name = 'Cape' WHERE dataset_id = :dataset"), {"dataset": dataset})
            opened = pool.submit(client.post, "/my-data/get", json={"id": dataset})
            with pytest.raises(TimeoutError):
                opened.result(timeout=1)
        assert opened.result(timeout=20).json()["dataset"]["name"] == "Cape"


@pytest.mark.parametrize("table", ["user_dataset", "user_dataset_file"])
def test_serving_role_has_exactly_row_rights_when_present(table):
    engine = create_engine(config.DATABASE_URL)
    with engine.connect() as connection:
        if not connection.scalar(text("SELECT EXISTS(SELECT 1 FROM pg_roles WHERE rolname='ocean_v1_serving')")):
            pytest.skip("no serving role in this database")
        rights = {p for p in ("SELECT", "INSERT", "UPDATE", "DELETE", "TRUNCATE", "REFERENCES", "TRIGGER")
                  if connection.scalar(text("SELECT has_table_privilege('ocean_v1_serving','public." + table + "',:p)"), {"p": p})}
    engine.dispose()
    assert rights == {"SELECT", "INSERT", "UPDATE", "DELETE"}
