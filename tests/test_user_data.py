"""People's own datasets: private to each account, checked before use, bounded in size."""
import base64
from datetime import datetime, timedelta, timezone
import json
from pathlib import Path
import uuid

from fastapi.testclient import TestClient
import pytest
from sqlalchemy import text

from api import user_data_routes
from api.auth import ROLE_PERMISSIONS, route_permission
from api.user_data_checks import check, parse_time
from db.app_models import AppUser
from tests.test_v1_host import app, headers, independent  # noqa: F401  (fixture)

SAMPLES = b"sample_id,site,collected_at,lat,lon\nA1,Bay,2024-06-01 09:30,38.3,141.5\nA2,Bay,2024-07-01 09:30,38.3,141.5\n"
DETECTIONS = b"sample_id,taxon,reads\nA1,Engraulis japonicus,12\n"
OTHER = {"sub": "subject-2", "email": "other@beta.invalid"}


def codes(report):
    return {p["code"] for p in report["problems"]}


def run(samples=SAMPLES, detections=DETECTIONS, zone="Asia/Tokyo"):
    return check("edna", {"samples": samples, "detections": detections}, zone)


def test_a_clean_dataset_is_summarised():
    report = run()
    assert report == {"ok": True, "problems": [], "summary": {"samples": 2, "sites": 1, "controls": 0, "with_coordinates": 2,
        "first": "2024-06-01", "last": "2024-07-01", "detections": 1, "taxa": 1, "reads": 12, "samples_without_detections": 1}}


def test_the_downloadable_templates_pass_the_check():
    templates = json.loads((Path(__file__).parents[1] / "frontend-v1/src/my-data-templates.json").read_text())
    report = check("edna", {role: content.encode() for role, content in templates.items()}, "Asia/Tokyo")
    assert report["ok"] and not report["problems"]
    assert report["summary"]["controls"] == 1 and report["summary"]["samples_without_detections"] == 1


@pytest.mark.parametrize("samples, detections, code", [
    (b"PK\x03\x04rest", DETECTIONS, "excel_file"),
    (b"a\x00b,c\n1,2\n", DETECTIONS, "unreadable"),
    (b"sample_id,site,collected_at\n", DETECTIONS, "no_rows"),
    (b"sample_id,site\nA1,Bay\n", DETECTIONS, "missing_column"),
    (SAMPLES.replace(b"lon", b"lat"), DETECTIONS, "duplicate_column"),
    (SAMPLES.replace(b"A2", b"A1"), DETECTIONS, "duplicate_sample"),
    (SAMPLES.replace(b"2024-07-01", b"01/07/2024"), DETECTIONS, "bad_date"),
    (SAMPLES.replace(b"2024-07-01", b"2024-13-01"), DETECTIONS, "bad_date"),
    (SAMPLES.replace(b"2024-07-01", b"2999-07-01"), DETECTIONS, "future_date"),
    (SAMPLES.replace(b"38.3", b"141.5").replace(b",141.5\n", b",38.3\n"), DETECTIONS, "bad_coordinates"),
    (SAMPLES.replace(b"A2,Bay", b"A2,"), DETECTIONS, "empty_value"),
    (SAMPLES, DETECTIONS.replace(b"A1", b"A9"), "unknown_sample"),
    (SAMPLES, DETECTIONS.replace(b"12", b"1.5"), "bad_reads"),
    (SAMPLES, DETECTIONS.replace(b"12", b"nan"), "bad_reads"),
    (SAMPLES, DETECTIONS.replace(b"12", b"-1"), "bad_reads"),
    (SAMPLES, DETECTIONS + b"A1,Engraulis japonicus,3\n", "duplicate_detection"),
])
def test_mistakes_are_named_and_block_saving(samples, detections, code):
    report = run(samples, detections)
    assert code in codes(report) and report["ok"] is False


def test_missing_empty_samples_and_unknown_columns_only_warn():
    report = run(SAMPLES.replace(b",lon", b",lon,colour").replace(b"141.5\n", b"141.5,blue\n"), DETECTIONS + b"A2,Mugil cephalus,3\n")
    assert report["ok"] and codes(report) == {"no_empty_samples", "ignored_column"}


def test_tab_separated_and_japanese_files_are_read():
    report = run("sample_id\tsite\tcollected_at\nA1\t松島湾\t2024/6/1 9:30\n".encode("cp932"))
    assert report["ok"] and report["summary"]["sites"] == 1 and report["summary"]["first"] == "2024-06-01"


def test_a_time_zone_is_never_guessed():
    assert "needs_time_zone" in codes(run(zone=None))
    assert parse_time("2024-06-01T09:30+09:00", None)[0] == datetime(2024, 6, 1, 0, 30, tzinfo=timezone.utc)
    assert parse_time("2024-06-01 09:30", "Asia/Tokyo")[0] == datetime(2024, 6, 1, 0, 30, tzinfo=timezone.utc)
    assert parse_time("2024-06-01T09:30Z", "Asia/Tokyo")[0] == datetime(2024, 6, 1, 9, 30, tzinfo=timezone.utc)


def test_reports_stay_small_however_bad_the_file():
    rows = b"".join(b"X%d,%s,bad\n" % (i, b"T" * 200) for i in range(5000))
    report = run(detections=b"sample_id,taxon,reads\n" + rows)
    assert len(json.dumps(report)) < 5000 and max(p["count"] for p in report["problems"]) == 5000


@pytest.fixture
def client(independent):  # noqa: F811
    engine, factory = independent
    with engine.begin() as connection:
        connection.execute(text("UPDATE alembic_version SET version_num = '20261223_0024'"))
    with factory.begin() as session:
        for number, role in ((2, "researcher"), (3, "viewer")):
            session.add(AppUser(id=uuid.uuid4(), auth_subject=f"subject-{number}", auth_provider="oidc",
                email=("other" if number == 2 else "viewer") + "@beta.invalid", display_name="Other", role=role,
                account_type="internal", status="active"))
    with TestClient(app(factory), base_url="http://127.0.0.1:8000") as test_client:
        yield test_client, engine


def post(client, name, body=None, **claims):
    return client.post("/my-data/" + name, json=body or {}, headers=headers(**claims))


def upload(client, dataset, role, content, **claims):
    return post(client, "upload", {"id": dataset, "role": role, "filename": role + ".csv",
        "content": base64.b64encode(content).decode()}, **claims)


def draft(client, **claims):
    return post(client, "create", {"name": " My  bay ", "kind": "edna"}, **claims).json()["dataset"]["id"]


def ready(client, **claims):
    dataset = draft(client, **claims)
    post(client, "update", {"id": dataset, "details": {"time_zone": "Asia/Tokyo"}}, **claims)
    upload(client, dataset, "samples", SAMPLES, **claims)
    upload(client, dataset, "detections", DETECTIONS, **claims)
    saved = post(client, "update", {"id": dataset, "status": "ready"}, **claims)
    assert saved.status_code == 200, saved.text
    return dataset


def test_adding_checking_saving_and_managing_a_dataset(client):
    client, _ = client
    dataset = draft(client)
    first = upload(client, dataset, "samples", SAMPLES).json()["dataset"]
    assert first["name"] == "My bay" and first["report"]["ok"] is False
    assert codes(first["report"]) == {"missing_file", "needs_time_zone"}
    assert post(client, "update", {"id": dataset, "status": "ready"}).json()["error"]["code"] == "has_problems"
    upload(client, dataset, "detections", DETECTIONS)
    # Choosing the time zone checks the stored files again.
    assert post(client, "update", {"id": dataset, "details": {"time_zone": "Asia/Tokyo", "method": "MiFish"}}).json()["dataset"]["report"]["ok"]
    assert post(client, "update", {"id": dataset, "status": "ready"}).json()["dataset"]["status"] == "ready"
    assert upload(client, dataset, "samples", SAMPLES).status_code == 409
    assert post(client, "update", {"id": dataset, "status": "off", "name": "Renamed"}).json()["dataset"]["name"] == "Renamed"
    listed = post(client, "list").json()
    assert [(d["name"], d["status"], d["summary"]["samples"]) for d in listed["datasets"]] == [("Renamed", "off", 2)]
    assert listed["usage"] == {"datasets": 1, "bytes": len(SAMPLES) + len(DETECTIONS)}
    file = post(client, "download", {"id": dataset, "role": "samples"}).json()
    assert file["filename"] == "samples.csv" and base64.b64decode(file["content"]) == SAMPLES
    assert post(client, "delete", {"id": dataset}).json() == {"deleted": True}
    assert post(client, "get", {"id": dataset}).status_code == 404
    assert post(client, "list").json()["usage"] == {"datasets": 0, "bytes": 0}


def test_no_route_reaches_another_persons_dataset(client):
    client, _ = client
    dataset = ready(client)
    before = post(client, "get", {"id": dataset}).json()
    assert post(client, "list", **OTHER).json()["datasets"] == []
    for name, body in (("get", {}), ("update", {"name": "Mine"}), ("download", {"role": "samples"})):
        assert post(client, name, {"id": dataset, **body}, **OTHER).status_code == 404, name
    assert upload(client, dataset, "samples", SAMPLES, **OTHER).status_code == 404
    assert post(client, "delete", {"id": dataset}, **OTHER).json() == {"deleted": False}
    assert post(client, "get", {"id": dataset}).json() == before


def test_viewers_and_unknown_actions_are_refused(client):
    client, _ = client
    viewer = {"sub": "subject-3", "email": "viewer@beta.invalid"}
    for path in user_data_routes.PATHS:
        assert route_permission("POST", path) == "data:upload" and route_permission("GET", path) is None
        assert client.post(path, json={}, headers=headers(**viewer)).status_code == 403
        assert client.post(path, json={}).status_code == 401
    assert "data:upload" not in ROLE_PERMISSIONS["viewer"]
    assert client.get("/v1/runtime", headers=headers(**viewer)).json()["capabilities"]["data"]["status"] == "forbidden"
    assert post(client, "export").status_code == 403


def test_limits_hold(client, monkeypatch):
    client, _ = client
    dataset = draft(client)
    monkeypatch.setattr(user_data_routes, "MAX_FILE", len(SAMPLES))
    assert upload(client, dataset, "samples", SAMPLES + b"x").status_code == 413
    assert upload(client, dataset, "samples", SAMPLES).status_code == 200
    monkeypatch.setattr(user_data_routes, "MAX_TOTAL", len(SAMPLES))
    assert upload(client, dataset, "samples", SAMPLES).status_code == 200  # the same file again takes no extra space
    assert upload(client, dataset, "detections", DETECTIONS).json()["error"]["code"] == "storage_full"
    monkeypatch.setattr(user_data_routes, "MAX_DATASETS", 1)
    assert post(client, "create", {"name": "b", "kind": "edna"}).json()["error"]["code"] == "too_many_datasets"


def test_only_uploads_may_be_large(client):
    client, _ = client
    dataset = draft(client)
    big = b"sample_id,taxon,reads\n" + b"A1,Mugil cephalus,1\n" * 100_000
    assert len(big) > 1024 * 1024 and upload(client, dataset, "detections", big).status_code == 200
    assert post(client, "create", {"name": "x" * 1_100_000, "kind": "edna"}).status_code == 413


@pytest.mark.parametrize("name, body", [
    ("create", {"name": " ", "kind": "edna"}), ("create", {"name": "a", "kind": "ctd"}), ("create", {"name": "a", "kind": "edna", "user_id": "x"}),
    ("get", {"id": "../x"}), ("upload", {"id": "0" * 32, "role": "original", "filename": "a", "content": "YQ=="}), ("list", {"user_id": "x"}),
])
def test_malformed_requests_are_refused(client, name, body):
    assert post(client[0], name, body).status_code == 422


def test_forgotten_drafts_are_removed_but_saved_datasets_stay(client):
    client, engine = client
    kept, forgotten = ready(client), draft(client)
    upload(client, forgotten, "samples", SAMPLES)
    with engine.begin() as connection:
        connection.execute(text("UPDATE user_dataset SET updated_at = :t"), {"t": datetime.now(timezone.utc) - timedelta(days=8)})
    assert [d["id"] for d in post(client, "list").json()["datasets"]] == [kept]
    with engine.connect() as connection:
        assert connection.scalar(text("SELECT count(*) FROM user_dataset_file")) == 2


def test_the_tab_waits_for_the_database_change(independent):  # noqa: F811
    _, factory = independent  # an earlier schema
    with TestClient(app(factory), base_url="http://127.0.0.1:8000") as earlier:
        assert earlier.get("/v1/runtime", headers=headers()).json()["capabilities"]["data"]["status"] == "unavailable"


def test_the_tab_is_ready_after_the_database_change(client):
    assert client[0].get("/v1/runtime", headers=headers()).json()["capabilities"]["data"]["status"] == "ready"


def test_missing_tables_report_unavailable_and_logs_carry_no_contents(client, caplog):
    client, engine = client
    with engine.begin() as connection:
        connection.execute(text("DROP TABLE user_dataset"))
    response = post(client, "create", {"name": "Secret bay", "kind": "edna"})
    assert response.status_code == 503 and response.json()["error"]["code"] == "my_data_unavailable"
    assert "Secret bay" not in caplog.text
