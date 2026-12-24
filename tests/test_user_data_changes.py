"""Interrupted uploads, two tabs at once and the limits, on invented files: nothing is lost, doubled or half saved."""
import base64
from concurrent.futures import ThreadPoolExecutor
import json

import pytest

from api import user_data_routes
from api import user_data_satellite as satellite
from tests.test_user_data import DETECTIONS, SAMPLES, client, draft, named, post, ready, stored, upload, upload_new  # noqa: F401  (fixtures)
from tests.test_v1_host import headers, independent  # noqa: F401  (fixture)

BIGGER = SAMPLES + b"A3,Cape,2024-08-01 09:30,38.2,141.6\n"


def test_an_upload_cut_off_on_the_way_changes_nothing(client):  # noqa: F811
    http, engine = client
    dataset = ready(http)
    before, files = post(http, "get", {"id": dataset}).json(), stored(engine)
    whole = json.dumps({"id": dataset, "role": "samples", "filename": "s.csv", "replace": True, "content": base64.b64encode(BIGGER).decode()}).encode()
    for end in (0, 1, len(whole) // 2, len(whole) - 1):
        assert http.post("/my-data/upload", content=whole[:end], headers=headers()).status_code == 422
    half = base64.b64encode(BIGGER).decode()[:-3]  # valid JSON around half a file
    assert post(http, "upload", {"id": dataset, "role": "samples", "filename": "s.csv", "replace": True, "content": half}).status_code == 422
    assert post(http, "get", {"id": dataset}).json() == before and stored(engine) == files


def test_sending_again_after_a_lost_answer_does_no_harm(client):  # noqa: F811
    http, engine = client
    dataset = ready(http)
    for _ in range(2):
        assert upload_new(http, dataset, "samples", BIGGER).status_code == 200
    assert len(stored(engine)) == 3
    first, again = (post(http, "replace", {"id": dataset, "action": "use"}).json()["dataset"] for _ in range(2))
    assert first["version"] == again["version"] == 2 and again["replacement"] is None and first["summary"] == again["summary"]
    assert post(http, "delete", {"id": dataset}).json() == {"deleted": True} and post(http, "delete", {"id": dataset}).json() == {"deleted": False}
    assert stored(engine) == []


def test_a_tab_left_open_cannot_undo_what_another_did(client):  # noqa: F811
    http, engine = client
    dataset = draft(http)
    upload(http, dataset, "samples", SAMPLES)
    post(http, "update", {"id": dataset, "details": {"time_zone": "Asia/Tokyo"}})
    upload(http, dataset, "detections", DETECTIONS)
    post(http, "update", {"id": dataset, "status": "ready"})
    # The other tab still shows a draft.
    assert upload(http, dataset, "samples", BIGGER).json()["error"]["code"] == "not_a_draft"
    assert post(http, "update", {"id": dataset, "details": {"time_zone": "UTC"}}).json()["error"]["code"] == "not_a_draft"
    assert post(http, "get", {"id": dataset}).json()["dataset"]["summary"]["samples"] == 2 and len(stored(engine)) == 2
    # Dropped in one tab, used in the other: the saved files stay.
    upload_new(http, dataset, "samples", BIGGER)
    post(http, "replace", {"id": dataset, "action": "cancel"})
    assert post(http, "replace", {"id": dataset, "action": "use"}).json()["dataset"]["version"] == 1
    # Deleted in one tab: nothing in the other brings it back.
    post(http, "delete", {"id": dataset})
    for name, body in (("replace", {"action": "use"}), ("update", {"name": "Back"}), ("upload", {"role": "samples", "filename": "s.csv", "content": "YSxi", "replace": True})):
        assert post(http, name, {"id": dataset, **body}).status_code == 404
    assert stored(engine) == []


def test_pages_read_whole_datasets_while_files_are_replaced(named):  # noqa: F811
    http, _ = named
    dataset = ready(http)
    fish = {"name": "Engraulis japonicus"}

    def reading(_):
        return post(http, "taxon", fish)
    with ThreadPoolExecutor(4) as pool:
        answers = pool.map(reading, range(24))
        for content in (BIGGER, SAMPLES, BIGGER):
            assert upload_new(http, dataset, "samples", content).status_code == 200
            assert post(http, "replace", {"id": dataset, "action": "use"}).status_code == 200
        for answer in answers:
            assert answer.status_code == 503 or answer.json()["datasets"][0]["samples"] in (2, 3)
    assert post(http, "taxon", fish).json()["datasets"][0]["samples"] == 3


@pytest.mark.xfail(strict=True, reason="A refused change is half saved: the details in the same request are kept although the answer is an error")
def test_a_refused_change_changes_nothing(client):  # noqa: F811
    http, _ = client
    dataset = draft(http)
    before = post(http, "get", {"id": dataset}).json()
    refused = post(http, "update", {"id": dataset, "status": "ready", "details": {"method": "changed"}})
    assert refused.status_code == 409
    assert post(http, "get", {"id": dataset}).json() == before


@pytest.mark.xfail(strict=True, reason="Files being replaced count twice towards the 50 MB, so someone above half can't replace a large file and is told to delete a dataset")
def test_a_file_can_be_replaced_by_one_of_the_same_size_when_space_is_nearly_full(client, monkeypatch):  # noqa: F811
    http, _ = client
    dataset = ready(http)
    monkeypatch.setattr(user_data_routes, "MAX_TOTAL", len(SAMPLES) + len(DETECTIONS) + 10)
    assert upload_new(http, dataset, "samples", SAMPLES.replace(b"Bay", b"Bey")).status_code == 200


@pytest.mark.xfail(strict=True, reason="Stored satellite temperatures count towards the limit but not in the space shown, so the two disagree")
def test_the_space_shown_is_the_space_counted(client, monkeypatch):  # noqa: F811
    http, _ = client
    dataset = ready(http)
    monkeypatch.setattr(satellite, "fetch", lambda lat, lon, day: [(lat, lon, 15.0)])
    assert post(http, "satellite", {"id": dataset, "on": True}).json()["dataset"]["satellite"]["done"] == 2
    shown = post(http, "list").json()["usage"]["bytes"]
    monkeypatch.setattr(user_data_routes, "MAX_TOTAL", shown + len(SAMPLES))
    assert upload(http, draft(http), "samples", SAMPLES).status_code == 200


def test_the_most_datasets_one_person_can_keep_all_work(named, monkeypatch):  # noqa: F811
    http, _ = named
    monkeypatch.setattr(user_data_routes, "MAX_DATASETS", 8)  # 20 would need more uploads than one minute allows
    made = [ready(http) for _ in range(user_data_routes.MAX_DATASETS)]
    assert post(http, "create", {"name": "One more", "kind": "edna"}).json()["error"]["code"] == "too_many_datasets"
    assert {s["dataset"] for s in post(http, "sites").json()["sites"]} == set(made)
    assert len(post(http, "taxon", {"name": "Engraulis japonicus"}).json()["datasets"]) == len(made)
    post(http, "delete", {"id": made[0]})
    assert post(http, "create", {"name": "One more", "kind": "edna"}).status_code == 200
