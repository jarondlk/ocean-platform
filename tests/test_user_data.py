"""People's own datasets: private to each account, checked before use, bounded in size."""
import base64
from datetime import datetime, timedelta, timezone
import json
from pathlib import Path
from types import SimpleNamespace
import uuid

from fastapi.testclient import TestClient
import pytest
from sqlalchemy import text

from api import user_data_routes
from api.auth import ROLE_PERMISSIONS, route_permission
from api.user_data_checks import RULES, check, parse_time
from api.user_data_names import KnownNames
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
    assert report == {"rules": RULES, "ok": True, "problems": [], "summary": {"samples": 2, "sites": 1, "controls": 0, "with_coordinates": 2,
        "first": "2024-06-01", "last": "2024-07-01", "detections": 1, "taxa": 1, "reads": 12, "samples_without_detections": 1},
        "names": [["Engraulis japonicus", 1]], "sites": [["Bay", 2]], "places": [[38.3, 141.5]], "columns": report["columns"], "sheets": {}}
    assert report["columns"]["detections"] == {"names": ["sample_id", "taxon", "reads"], "fields": ["sample_id", "taxon", "reads"],
                                               "read": {"sample_id": "sample_id", "taxon": "taxon", "reads": "reads"}}


def test_the_downloadable_templates_pass_the_check():
    templates = json.loads((Path(__file__).parents[1] / "frontend-v1/src/my-data-templates.json").read_text())
    report = check("edna", {role: templates[role].encode() for role in ("samples", "detections")}, "Asia/Tokyo")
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


def upload_new(client, dataset, role, content, **claims):
    return post(client, "upload", {"id": dataset, "role": role, "filename": "new-" + role + ".csv", "replace": True,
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
    assert upload_new(client, dataset, "samples", SAMPLES, **OTHER).status_code == 404
    for action in ("check", "use", "cancel"):
        assert post(client, "replace", {"id": dataset, "action": action}, **OTHER).status_code == 404
    assert post(client, "delete", {"id": dataset}, **OTHER).json() == {"deleted": False}
    assert post(client, "get", {"id": dataset}).json() == before


def stored(engine):
    with engine.connect() as connection:
        return connection.execute(text("SELECT version, role, filename FROM user_dataset_file ORDER BY version, role")).all()


def test_new_files_wait_until_they_are_used(named):
    client, engine = named
    dataset = draft(client)
    upload(client, dataset, "samples", SAMPLES)
    upload(client, dataset, "detections", b"sample_id,taxon,reads\nA1,Engraulis japonicas,1\nA1,Mugil cephalas,1\n")
    post(client, "update", {"id": dataset, "details": {"time_zone": "Asia/Tokyo", "notes": "mine"}, "names": {"Engraulis japonicas": None, "Mugil cephalas": None}})
    post(client, "update", {"id": dataset, "status": "ready"})
    post(client, "update", {"id": dataset, "chat": True})
    before = post(client, "get", {"id": dataset}).json()["dataset"]
    assert before["replacement"] is None and before["version"] == 1
    # A corrected samples file that no longer has A1: checked with the detections that stay.
    waiting = upload_new(client, dataset, "samples", b"sample_id,site,collected_at\nB1,Cape,2024-06-01\n").json()["dataset"]
    assert {k: v for k, v in waiting.items() if k != "replacement"} == {k: v for k, v in before.items() if k != "replacement"}
    assert codes(waiting["replacement"]["report"]) >= {"unknown_sample"} and not waiting["replacement"]["report"]["ok"]
    assert [f["role"] for f in waiting["replacement"]["files"]] == ["samples"]
    assert post(client, "replace", {"id": dataset, "action": "use"}).json()["error"]["code"] == "has_problems"
    assert [s["site"] for s in post(client, "sites").json()["sites"]] == ["Bay"]
    # With matching detections it can be used; until then every page keeps the saved files.
    fixed = upload_new(client, dataset, "detections", b"sample_id,taxon,reads\nB1,Engraulis japonicas,5\nB1,Mugil cephalus,2\n").json()["dataset"]
    assert fixed["replacement"]["report"]["ok"] and fixed["summary"] == before["summary"] and fixed["replacement"]["report"]["summary"]["taxa"] == 2
    assert base64.b64decode(post(client, "download", {"id": dataset, "role": "samples"}).json()["content"]) == SAMPLES
    used = post(client, "replace", {"id": dataset, "action": "use"}).json()["dataset"]
    assert (used["version"], used["status"], used["chat"], used["replacement"], used["details"]["notes"]) == (2, "ready", True, None, "mine")
    assert used["summary"] == fixed["replacement"]["report"]["summary"] and [s["site"] for s in used["sites"]] == ["Cape"]
    assert states(post(client, "get", {"id": dataset})) == {"Engraulis japonicas": ("kept", None), "Mugil cephalus": ("same", "Mugil cephalus")}
    with engine.connect() as connection:  # an answer for a name that is gone isn't kept
        assert json.loads(connection.scalar(text("SELECT report_json FROM user_dataset")))["answers"] == {"Engraulis japonicas": None}
    assert stored(engine) == [(2, "detections", "new-detections.csv"), (2, "samples", "new-samples.csv")]
    # Asking again, as from another tab, changes nothing.
    assert post(client, "replace", {"id": dataset, "action": "use"}).json()["dataset"] == used


def test_one_new_file_joins_the_one_that_stays(client):
    client, engine = client
    dataset = ready(client)
    assert upload_new(client, dataset, "detections", DETECTIONS + b"A2,Mugil cephalus,4\n").json()["dataset"]["replacement"]["report"]["ok"]
    assert post(client, "list").json()["usage"]["bytes"] == len(SAMPLES) + 2 * len(DETECTIONS) + len(b"A2,Mugil cephalus,4\n")
    assert post(client, "replace", {"id": dataset, "action": "use"}).json()["dataset"]["summary"]["taxa"] == 2
    assert stored(engine) == [(2, "detections", "new-detections.csv"), (2, "samples", "samples.csv")]


def test_new_files_can_have_their_own_time_zone_or_be_dropped(client):
    client, engine = client
    dataset = ready(client)

    def zone(action, **more):
        found = post(client, "replace", {"id": dataset, "action": action, **more}).json()["dataset"]
        return found["details"]["time_zone"], found["replacement"] and found["replacement"]["time_zone"], found["summary"]["first"]
    morning = b"sample_id,site,collected_at\nA1,Bay,2024-06-01 03:00\nA2,Bay,2024-07-01 03:00\n"
    assert upload_new(client, dataset, "samples", morning).json()["dataset"]["replacement"]["report"]["summary"]["first"] == "2024-05-31"
    assert zone("check", time_zone="UTC") == ("Asia/Tokyo", "UTC", "2024-06-01")
    assert "waiting_zone" not in json.dumps(post(client, "update", {"id": dataset, "details": {"time_zone": "Asia/Tokyo"}}).json())
    assert zone("cancel") == ("Asia/Tokyo", None, "2024-06-01") and len(stored(engine)) == 2
    upload_new(client, dataset, "samples", morning)  # the zone chosen for the dropped file is forgotten
    assert zone("check", time_zone=None)[1] is None
    assert post(client, "replace", {"id": dataset, "action": "use"}).json()["error"]["code"] == "has_problems"
    zone("check", time_zone="UTC")
    assert zone("use") == ("UTC", None, "2024-06-01")


def test_only_saved_datasets_have_files_replaced_and_forgotten_ones_go(client):
    client, engine = client
    unfinished, dataset = draft(client), ready(client)
    assert upload_new(client, unfinished, "samples", SAMPLES).status_code == 409
    assert post(client, "replace", {"id": unfinished, "action": "use"}).status_code == 404
    upload_new(client, dataset, "samples", SAMPLES)
    assert len(stored(engine)) == 3
    with engine.begin() as connection:
        connection.execute(text("UPDATE user_dataset_file SET uploaded_at = :t"), {"t": datetime.now(timezone.utc) - timedelta(days=8)})
    post(client, "list")
    assert [row[0] for row in stored(engine)] == [1, 1]
    upload_new(client, dataset, "samples", SAMPLES)
    assert post(client, "delete", {"id": dataset}).json() == {"deleted": True} and stored(engine) == []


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
    ("create", {"name": " ", "kind": "edna"}), ("create", {"name": "a", "kind": "metagenome"}), ("create", {"name": "a", "kind": "edna", "user_id": "x"}),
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


TAXA = [{"name": n, "rank": r, "family": f} for n, r, f in (
    ("Engraulis japonicus", "species", "Engraulidae"), ("Mugil cephalus", "species", "Mugilidae"), ("Sebastes", "genus", "Sebastidae"),
    ("Sebastes inermis", "species", "Sebastidae"), ("Gobiidae", "family", "Gobiidae"), ("Cobitis sp. BIWAE type A", "species", "Cobitidae"))]


@pytest.mark.parametrize("written, status, name", [
    ("Engraulis japonicus", "same", "Engraulis japonicus"), ("engraulis_Japonicus ", "same", "Engraulis japonicus"),
    ("Cobitis sp. BIWAE type A", "same", "Cobitis sp. BIWAE type A"),
    ("Engraulis japonicas", "ask", "Engraulis japonicus"), ("Mugil cephalus Linnaeus, 1758", "ask", "Mugil cephalus"),
    # An unsettled species is only ever its genus, however close the letters are.
    ("Sebastes sp.", "ask", "Sebastes"), ("Sebastes spp", "ask", "Sebastes"), ("Sebastes cf. inermis", "ask", "Sebastes"),
    ("Sebastes inermis/cheni", "ask", "Sebastes"), ("Cobitis sp. BIWAE type B", "unknown", None), ("Gobiidae sp.", "unknown", None),
    ("Sebastes schlegelii", "unknown", None), ("カタクチイワシ", "unknown", None), ("/", "unknown", None), ("___", "unknown", None),
])
def test_names_match_only_when_the_same_and_otherwise_ask(written, status, name):
    row, = KnownNames(TAXA).match([[written, 3]], {})
    assert (row["name"], row["samples"], row["status"]) == (written, 3, status)
    assert (row["match"] or row["suggestion"] or {"name": None})["name"] == name
    assert (row["match"] is None) == (status != "same")


@pytest.fixture
def named(client, monkeypatch):
    monkeypatch.setattr(user_data_routes, "known_names", lambda: KnownNames(TAXA))
    return client


TYPO = b"sample_id,taxon,reads\nA1,Engraulis japonicas,12\nA1,Pagrus major,4\nA2,Pagrus major,4\nA1,Mugil cephalus,0\n"


def states(answer):
    assert answer.status_code == 200, answer.text
    return {n["name"]: (n["status"], (n["match"] or {}).get("name")) for n in answer.json()["dataset"]["names"]}


def test_answers_about_names_are_kept_and_never_change_the_file(named):
    client, _ = named
    dataset = draft(client)
    upload(client, dataset, "samples", SAMPLES)
    assert states(upload(client, dataset, "detections", TYPO)) == {"Pagrus major": ("unknown", None), "Engraulis japonicas": ("ask", None)}

    def answer(names):
        return post(client, "update", {"id": dataset, "names": names})
    assert states(answer({"Engraulis japonicas": "Engraulis japonicus"}))["Engraulis japonicas"] == ("used", "Engraulis japonicus")
    # Checking again, saving and editing details all keep the answer.
    post(client, "update", {"id": dataset, "details": {"time_zone": "Asia/Tokyo"}})
    saved = post(client, "update", {"id": dataset, "status": "ready"})
    assert states(saved)["Engraulis japonicas"] == ("used", "Engraulis japonicus") and "answers" not in saved.json()["dataset"]["report"]
    assert states(answer({"Engraulis japonicas": None, "Not in the file": None})) == {"Pagrus major": ("unknown", None), "Engraulis japonicas": ("kept", None)}
    assert base64.b64decode(post(client, "download", {"id": dataset, "role": "detections"}).json()["content"]) == TYPO
    assert answer({"Engraulis japonicas": "Made up"}).status_code == 422
    assert post(client, "update", {"id": dataset, "names": {"Pagrus major": "Mugil cephalus"}}, **OTHER).status_code == 404


def test_datasets_saved_before_matching_are_matched_when_opened(named):
    client, engine = named
    dataset = ready(client)
    with engine.begin() as connection:
        old = json.loads(connection.scalar(text("SELECT report_json FROM user_dataset")))
        del old["rules"], old["names"], old["answers"], old["sites"], old["places"]
        connection.execute(text("UPDATE user_dataset SET report_json = :r"), {"r": json.dumps(old)})
    assert states(post(client, "get", {"id": dataset})) == {"Engraulis japonicus": ("same", "Engraulis japonicus")}


PLACED = (b"sample_id,site,collected_at,lat,lon,is_control\nA1,Bay,2024-06-01,38.1,141.1,no\nA2,Bay,2024-06-02,38.2,141.9,no\nA3,Bay,2024-06-03,38.6,141.2,no\n"
          b"N1,Bay,2024-06-01,10,10,yes\nB1,Cape,2024-06-01,,,no\n")


def test_the_site_list_says_where_each_site_is_as_its_own_page_does(named):
    client, engine = named
    dataset = draft(client)
    upload(client, dataset, "samples", PLACED)
    upload(client, dataset, "detections", b"sample_id,taxon,reads\nA1,Mugil cephalus,5\n")
    assert post(client, "update", {"id": dataset, "status": "ready"}).status_code == 200

    def places():
        return {s["site"]: (s["lat"], s["lon"], s["key"]) for s in post(client, "sites").json()["sites"]}
    # By hand: the middle latitude and longitude of the three water samples; the control's place never counts.
    assert {site: found[:2] for site, found in places().items()} == {"Bay": (38.2, 141.2), "Cape": (None, None)}
    for lat, lon, key in places().values():
        page = post(client, "site", {"id": dataset, "key": key}).json()
        assert (page["lat"], page["lon"]) == (lat, lon)
    assert "places" not in post(client, "get", {"id": dataset}).json()["dataset"]["report"]
    # A dataset saved before places were kept gets them when the list is opened, and keeps its answers.
    before = places()
    with engine.begin() as connection:
        old = json.loads(connection.scalar(text("SELECT report_json FROM user_dataset")))
        del old["rules"], old["places"]
        connection.execute(text("UPDATE user_dataset SET report_json = :r"), {"r": json.dumps({**old, "answers": {"Mugil cephalus": None}})})
    assert places() == before
    with engine.connect() as connection:
        assert json.loads(connection.scalar(text("SELECT report_json FROM user_dataset")))["answers"] == {"Mugil cephalus": None}


def test_the_check_says_where_each_site_is_before_saving(client):
    client, _ = client
    dataset = draft(client)
    found = upload(client, dataset, "samples", PLACED).json()["dataset"]["sites"]
    assert [(s["site"], s["samples"], s["lat"], s["lon"]) for s in found] == [("Bay", 3, 38.2, 141.2), ("Cape", 1, None, None)]
    saved = ready(client)
    waiting = upload_new(client, saved, "samples", SAMPLES.replace(b"38.3", b"34.5")).json()["dataset"]
    assert [(s["lat"], s["lon"]) for s in waiting["sites"]] == [(38.3, 141.5)]
    assert waiting["replacement"]["sites"] == [{"site": "Bay", "samples": 2, "lat": 34.5, "lon": 141.5}]


def test_a_sample_far_from_the_others_of_its_site_is_pointed_out():
    # The middle of the site would hide it on the map.
    rows = [b"sample_id,site,collected_at,lat,lon"] + [b"S%d,Bay,2024-06-01,%s,141.5" % (i, lat) for i, lat in enumerate([b"38.3", b"38.31", b"39.3", b"38.6"])]
    report = run(b"\n".join(rows))
    far = [p for p in report["problems"] if p["code"] == "far_from_site"]
    assert [(p["level"], p["count"], p["examples"]) for p in far] == [("warning", 1, [{"row": 4, "value": "39.3, 141.5, Bay"}])]
    # A degree of longitude is shorter in the north: 0.55 of them is 47 km here and 61 km at the equator.
    at = lambda lat: b"sample_id,site,collected_at,lat,lon\n" + b"".join(b"S%d,Bay,2024-06-01,%s,%s\n" % (i, lat, lon) for i, lon in enumerate([b"141.0", b"141.0", b"141.55"]))  # noqa: E731
    assert "far_from_site" not in codes(run(at(b"39.5"))) and "far_from_site" in codes(run(at(b"0.1")))


def test_places_stay_inside_their_limit():
    rows = "".join(f"S{i:04d},Site {i:04d},2024-06-01,38.{i:05d},141.{i:05d}\n" for i in range(1500))
    report = run(("sample_id,site,collected_at,lat,lon\n" + rows).encode())
    placed = [p for p in report["places"] if p]
    assert len(report["places"]) == len(report["sites"]) and 500 < len(placed) < len(report["sites"])
    assert len(json.dumps(placed, separators=(",", ":"))) <= 12_000 and report["places"][0] == [38.0, 141.0]


def test_files_are_accepted_when_the_species_list_is_unavailable(client, monkeypatch):
    client, _ = client
    monkeypatch.setattr(user_data_routes, "known_names", lambda: None)
    dataset = ready(client)
    assert post(client, "get", {"id": dataset}).json()["dataset"]["names"] is None
    assert post(client, "update", {"id": dataset, "names": {"Engraulis japonicus": None}}).status_code == 422


def test_many_long_names_stay_inside_the_stored_limit(named):
    client, engine = named
    dataset = draft(client)
    names = [f"{i:04d}" + '"' * 290 for i in range(3000)]
    rows = "".join('A1,"%s",1\n' % n.replace('"', '""') for n in names)
    shown = states(upload(client, dataset, "detections", ("sample_id,taxon,reads\n" + rows).encode()))
    assert 100 < len(shown) < 3000
    assert post(client, "update", {"id": dataset, "names": {n: None for n in shown}}).status_code == 422
    with engine.connect() as connection:
        assert connection.scalar(text("SELECT length(report_json) FROM user_dataset")) <= 200_000


BAYS = (b"sample_id,site,collected_at,is_control,project\nA1,Bay,2024-06-01 09:30,no,P\nA2,Bay,2024-06-20 09:30,no,P\nA3,Bay,2024-08-01 07:00,no,\n"
        b"A4,Bay,2024-08-01 09:00,no,\nN1,Bay,2024-06-01 09:30,yes,P\nB1,Cape,2024-06-01,no,P\nN2,Tank,2024-06-01,yes,\n")
FISH = (b"sample_id,taxon,reads\nA1,Engraulis japonicus,5\nA1,engraulis_japonicus,5\nA2,Engraulis japonicas,1\nA3,Pagrus major,9\n"
        b"A3,Mugil cephalus,0\nN1,Mugil cephalus,7\nB1,Mugil cephalus,7\n")


def test_a_site_counts_samples_not_rows_and_leaves_controls_out(named):
    client, _ = named
    dataset = draft(client)
    post(client, "update", {"id": dataset, "details": {"time_zone": "Asia/Tokyo"}})
    upload(client, dataset, "samples", BAYS)
    upload(client, dataset, "detections", FISH)

    def site(name="Bay", **claims):
        key = user_data_routes._site_key(SimpleNamespace(dataset_id=dataset), name)
        return post(client, "site", {"id": dataset, "key": key}, **claims)
    # A draft is not offered or opened.
    assert post(client, "list").status_code == 200 and post(client, "sites").json() == {"sites": []} and site().status_code == 404
    assert post(client, "update", {"id": dataset, "status": "ready"}).status_code == 200
    assert [(s["site"], s["samples"], s["dataset_name"]) for s in post(client, "sites").json()["sites"]] == [("Bay", 4, "My bay"), ("Cape", 1, "My bay")]

    def found(page):
        return {t["name"]: (t["samples_detected"], t["share"], t["own"]) for t in page["taxa_found"]}
    page = site().json()
    # By hand: 4 water samples; two spellings of one name in A1 are one detection; the control N1 and zero reads never count.
    assert (page["samples"], page["taxa"], page["unmatched"], page["projects"]) == (4, 3, 2, ["P"])
    assert found(page) == {"Engraulis japonicus": (1, 0.25, False), "Engraulis japonicas": (1, 0.25, True), "Pagrus major": (1, 0.25, True)}
    # Months are UTC, as on OCEAN's own pages: 07:00 in Japan on 1 August is still July.
    assert page["samples_by_month"] == [{"month": "2024-06", "samples": 2}, {"month": "2024-07", "samples": 1}, {"month": "2024-08", "samples": 1}]
    assert (page["first"], page["last"]) == ("2024-06-01", "2024-08-01")
    # Accepting the suggestion moves that sample to OCEAN's name.
    post(client, "update", {"id": dataset, "names": {"Engraulis japonicas": "Engraulis japonicus"}})
    assert found(site().json()) == {"Engraulis japonicus": (2, 0.5, False), "Pagrus major": (1, 0.25, True)}
    assert site("Tank").status_code == site("Nowhere").status_code == site(**OTHER).status_code == 404
    assert post(client, "sites", **OTHER).json() == {"sites": []}
    post(client, "update", {"id": dataset, "status": "off"})
    assert post(client, "sites").json() == {"sites": []} and site().status_code == 404


def test_a_taxon_is_found_across_a_persons_own_datasets(named):
    client, _ = named
    dataset = draft(client)
    post(client, "update", {"id": dataset, "details": {"time_zone": "Asia/Tokyo", "method": "1 L, Sterivex"}})
    upload(client, dataset, "samples", BAYS)
    upload(client, dataset, "detections", FISH)

    def taxon(name="Engraulis japonicus", **claims):
        return post(client, "taxon", {"name": name}, **claims)
    assert taxon().json() == {"name": "Engraulis japonicus", "datasets": []}  # a draft is not used
    post(client, "update", {"id": dataset, "status": "ready"})
    # By hand: 5 water samples (Bay 4, Cape 1); only A1 has it, twice under two spellings. The control never counts.
    row = taxon().json()["datasets"][0]
    assert (row["samples"], row["detected"], row["share"], row["unmatched"], row["method"]) == (5, 1, 0.2, 2, "1 L, Sterivex")
    assert [(s["site"], s["samples"], s["detected"], s["first"], s["last"]) for s in row["sites"]] == [("Bay", 4, 1, "2024-06-01", "2024-06-01")]
    assert row["sites"][0]["key"] == post(client, "sites").json()["sites"][0]["key"]
    assert [(m["month"], m["samples"], m["detected"]) for m in row["by_month"]] == [(6, 3, 1), (7, 1, 0), (8, 1, 0)]
    # Accepting a suggestion adds that sample; the numbers agree with the site's own page.
    post(client, "update", {"id": dataset, "names": {"Engraulis japonicas": "Engraulis japonicus"}})
    row = taxon().json()["datasets"][0]
    page = post(client, "site", {"id": dataset, "key": row["sites"][0]["key"]}).json()
    seen = next(t for t in page["taxa_found"] if t["name"] == "Engraulis japonicus")
    assert (row["sites"][0]["detected"], row["sites"][0]["share"], row["unmatched"]) == (2, 0.5, 1) == (seen["samples_detected"], seen["share"], 1)
    # Found only in the control, or not at all: none of five samples.
    absent = taxon("Mugil cephalus").json()["datasets"][0]
    assert (absent["samples"], absent["detected"]) == (5, 1) and absent["sites"][0]["site"] == "Cape"
    assert taxon("Pagrus major").status_code == 404 and taxon(**OTHER).json()["datasets"] == []
    post(client, "update", {"id": dataset, "status": "off"})
    assert taxon().json()["datasets"] == []


def test_a_dataset_without_the_taxon_says_so_without_reading_its_files(named, monkeypatch):
    client, _ = named
    ready(client)
    monkeypatch.setattr(user_data_routes, "_contents", lambda *_: pytest.fail("files were read"))
    row = post(client, "taxon", {"name": "Mugil cephalus"}).json()["datasets"][0]
    assert (row["samples"], row["detected"], row["share"], row["sites"], row["by_month"]) == (2, 0, 0.0, [], [])


def test_quick_matching_agrees_with_the_full_one(named):
    known = user_data_routes.known_names()
    taxa = [["engraulis_japonicus", 1], ["Engraulis japonicas", 1], ["Pagrus major", 2], ["Mugil cephalus", 1]]
    for answers in ({}, {"Engraulis japonicas": "Engraulis japonicus"}, {"Engraulis japonicas": None}, {"Engraulis japonicas": "Gone away"}):
        assert known.matched(taxa, answers) == {n["name"]: n["match"]["name"] for n in known.match(taxa, answers) if n["match"]}


def test_a_site_page_carries_its_place_and_water_temperature():
    from api.user_data_sites import site_page
    samples = (b"sample_id,site,collected_at,lat,lon,water_temp_c,is_control\nA1,Bay,2024-06-02,38.1,141.1,17.5,\nA2,Bay,2024-06-01,38.3,141.3,16,\n"
               b"A3,Bay,2024-06-03,,,,\nN1,Bay,2024-06-01,10,10,99,yes\n")
    page = site_page({"samples": samples, "detections": DETECTIONS}, None, "Bay", {})
    assert (page["lat"], page["lon"]) == (38.2, 141.2)
    assert [(t["date"], t["water_temp_c"], t["sst_c"]) for t in page["temperature"]] == [("2024-06-01", 16.0, None), ("2024-06-02", 17.5, None)]


def test_site_names_keep_full_width_spaces():
    report = run("sample_id,site,collected_at\nA1,松島\u3000湾,2024-06-01\n".encode(), DETECTIONS)
    assert report["sites"] == [["松島\u3000湾", 1]]


def test_a_site_page_has_the_fields_of_oceans_own():
    from assistant.edna_pages import EdnaPages
    import inspect
    from api.user_data_sites import site_page
    page = site_page({"samples": SAMPLES, "detections": DETECTIONS}, "Asia/Tokyo", "Bay", {})
    source = inspect.getsource(EdnaPages.site) + inspect.getsource(EdnaPages._site_rows.func)
    for field in set(page) - {"unmatched", "sample_days"} | set(page["taxa_found"][0]) - {"own"}:
        assert f'"{field}"' in source, field


def test_a_file_already_in_another_dataset_is_pointed_out(client):
    client, *_ = client
    first, second = draft(client), draft(client)
    assert upload(client, first, "samples", SAMPLES).json()["dataset"]["also_in"] == []
    assert upload(client, second, "samples", SAMPLES).json()["dataset"]["also_in"] == [{"role": "samples", "id": first, "name": "My bay"}]
    # Never a reason to refuse saving: the report says nothing about it.
    assert codes(upload(client, second, "detections", DETECTIONS).json()["dataset"]["report"]) == {"needs_time_zone"}
    # Another person's copy of the same file is never mentioned.
    theirs = draft(client, **OTHER)
    assert upload(client, theirs, "samples", SAMPLES, **OTHER).json()["dataset"]["also_in"] == []
    upload(client, first, "samples", SAMPLES + b"A3,Bay,2024-07-02 09:30,38.3,141.5\n")
    assert post(client, "get", {"id": second}).json()["dataset"]["also_in"] == []
