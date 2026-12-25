"""A person's own CTD stations beside OCEAN's: what the pages get, and that only the owner gets it. All files here are invented."""
from concurrent.futures import ThreadPoolExecutor
import json
import time

import pytest
from sqlalchemy import text

from api import user_data_station_routes
from api.auth import route_permission
from api.rate_limit import policy_for_request
from api.user_data_casts import MAX_POINTS
from tests.test_user_data import OTHER, client, independent, post, ready as ready_edna, upload, upload_new  # noqa: F401  (fixtures)

HEAD = b"cast_id,station,date,depth_m,temperature_c,salinity,ph,lat,lon\n"
ROWS = (b"C1,St1,2024-06-01 08:00,0.5,17,33.1,8.1,38.3,141.5\nC1,St1,2024-06-01 08:00,1.5,18,33.3,,38.3,141.5\nC1,St1,2024-06-01 08:00,5,12,-999,8.0,38.3,141.5\n"
        b"C1,St1,2024-06-01 08:00,2,99999,33.2,8.1,38.3,141.5\nC2,St1,2024-07-01 08:00,3,20,33.0,8.1,38.3,141.5\nC9,St2,2024-07-02 08:00,1,21,33.0,8.1,,\n")


def make(http, content=HEAD + ROWS, name="Casts", **claims):
    dataset = post(http, "create", {"name": name, "kind": "ctd"}, **claims).json()["dataset"]["id"]
    post(http, "update", {"id": dataset, "details": {"time_zone": "Asia/Tokyo", "collected_by": "Me", "method": "Lowered by hand", "notes": ""}}, **claims)
    assert upload(http, dataset, "profiles", content, **claims).status_code == 200
    post(http, "update", {"id": dataset, "units": {"salinity": "PSU"}}, **claims)
    saved = post(http, "update", {"id": dataset, "status": "ready"}, **claims).json()
    assert saved["dataset"]["status"] == "ready", saved
    return dataset


def first(http, dataset, **claims):
    """The bodies that open the dataset's first station and that station's first cast."""
    row = next(s for s in post(http, "stations", **claims).json()["stations"] if s["dataset"] == dataset)
    body = {"id": dataset, "key": row["key"]}
    return body, {**body, "cast": post(http, "station", body, **claims).json()["cast_list"][0]["id"]}


def test_the_list_names_the_dataset_of_every_station(client):  # noqa: F811
    http, _ = client
    dataset = make(http)
    edna = ready_edna(http)
    rows = post(http, "stations").json()["stations"]
    assert [(r["dataset"], r["dataset_name"], r["station"], r["casts"]) for r in rows] == [(dataset, "Casts", "St1", 2), (dataset, "Casts", "St2", 1)]
    assert edna not in json.dumps(rows) and post(http, "station", {"id": edna, "key": rows[0]["key"]}).status_code == 404


def test_a_station_has_ocean_s_shape_and_the_person_s_units(client):  # noqa: F811
    http, _ = client
    body, _ = first(http, make(http))
    page = post(http, "station", body).json()
    assert (page["id"], page["station"], page["dataset_name"], page["method"], page["collected_by"]) == (body["key"], "St1", "Casts", "Lowered by hand", "Me")
    assert (page["lat"], page["lon"], page["casts"], page["first"], page["last"]) == (38.3, 141.5, 2, "2024-06-01", "2024-07-01")
    assert page["measures"] == [{"id": "temperature", "unit": "°C", "casts": 2}, {"id": "salinity", "unit": "PSU", "casts": 2}, {"id": "ph", "unit": None, "casts": 2}]
    assert [c["label"] for c in page["cast_list"]] == ["C1", "C2"]
    # 99999 at 2 m is no reading; the second cast starts below 2 m, so it stays a gap and never becomes zero.
    keys = [c["id"] for c in page["cast_list"]]
    assert page["near_surface"]["depth_m"] == 2 and page["near_surface"]["series"]["temperature"] == [
        {"cast": keys[0], "date": "2024-06-01", "n": 2, "median": 17.5, "min": 17.0, "max": 18.0},
        {"cast": keys[1], "date": "2024-07-01", "n": 0, "median": None, "min": None, "max": None}]


def test_a_cast_is_in_the_order_of_the_file_without_impossible_values(client):  # noqa: F811
    http, _ = client
    _, body = first(http, make(http))
    cast = post(http, "station-cast", body).json()
    assert (cast["station"], cast["id"], cast["label"], cast["date"], cast["every"], cast["one_way"]) == (body["key"], body["cast"], "C1", "2024-06-01", 1, False)
    assert cast["depth"] == [0.5, 1.5, 5, 2]
    assert {m["id"]: m["values"] for m in cast["measures"]} == {"temperature": [17, 18, 12, None], "salinity": [33.1, 33.3, None, 33.2], "ph": [8.1, None, 8.0, 8.1]}


def test_a_station_without_coordinates_says_nothing_about_its_place(client):  # noqa: F811
    http, _ = client
    dataset = make(http)
    row = next(s for s in post(http, "stations").json()["stations"] if s["station"] == "St2")
    page = post(http, "station", {"id": dataset, "key": row["key"]}).json()
    assert page["lat"] is None and page["lon"] is None


def test_a_cast_of_another_station_is_not_found(client):  # noqa: F811
    http, _ = client
    dataset = make(http)
    _, body = first(http, dataset)
    other = next(s["key"] for s in post(http, "stations").json()["stations"] if s["station"] == "St2")
    assert post(http, "station-cast", {**body, "key": other}).status_code == 404
    assert post(http, "station-cast", {**body, "cast": "0" * 16}).status_code == 404
    assert post(http, "station", {"id": dataset, "key": "0" * 16}).status_code == 404


@pytest.mark.parametrize("state", ["ready", "off", "waiting", "deleted"])
def test_another_account_gets_the_same_answer_as_for_nothing(client, state):  # noqa: F811
    http, _ = client
    dataset = make(http, HEAD + ROWS.replace(b"St1", b"Secret bay"), "Secret survey")
    station, cast = first(http, dataset)
    if state == "off":
        post(http, "update", {"id": dataset, "status": "off"})
    if state == "waiting":
        assert upload_new(http, dataset, "profiles", HEAD + ROWS.replace(b"St1", b"Waiting bay")).status_code == 200
    if state == "deleted":
        post(http, "delete", {"id": dataset})
    for name, body in (("station", station), ("station-cast", cast)):
        mine, nobody = post(http, name, body, **OTHER), post(http, name, {**body, "id": "0" * 32}, **OTHER)
        assert mine.status_code == 404 and mine.content == nobody.content
        assert post(http, name, body).status_code == (200 if state in ("ready", "waiting") else 404)
        assert "Waiting" not in post(http, name, body).text
    assert post(http, "stations", **OTHER).json() == {"stations": []}
    assert bool(post(http, "stations").json()["stations"]) is (state in ("ready", "waiting"))


def test_the_owner_cannot_be_named_in_the_request(client):  # noqa: F811
    http, engine = client
    station, cast = first(http, make(http))
    with engine.connect() as connection:
        owner = str(connection.execute(text("SELECT id FROM app_user WHERE auth_subject = 'subject-1'")).scalar_one())
    for name, body in (("stations", {}), ("station", station), ("station-cast", cast)):
        for field in ("user_id", "owner", "user"):
            assert post(http, name, {**body, field: owner}, **OTHER).status_code == 422


def test_two_people_reading_at_once_only_get_their_own(client):  # noqa: F811
    http, _ = client
    people = {"Alpha": {}, "Beta": OTHER}
    bodies = {word: first(http, make(http, HEAD + ROWS.replace(b"St1", word.encode() + b" bay"), word + " survey", **claims), **claims) for word, claims in people.items()}

    def read(turn):
        word = ("Alpha", "Beta")[turn % 2]
        name, body = (("stations", {}), ("station", bodies[word][0]))[turn // 2 % 2]
        return word, post(http, name, body, **people[word]).text
    with ThreadPoolExecutor(8) as pool:
        for word, seen in pool.map(read, range(24)):
            other = "Beta" if word == "Alpha" else "Alpha"
            assert word in seen and other not in seen and bodies[other][0]["id"] not in seen


def test_viewers_strangers_and_other_methods_are_refused(client):  # noqa: F811
    http, _ = client
    for path in user_data_station_routes.PATHS:
        assert route_permission("POST", path) == "data:upload" and route_permission("GET", path) is None
        assert http.post(path, json={}).status_code == 401
        assert post(http, path.rsplit("/", 1)[1], sub="subject-3", email="viewer@beta.invalid").status_code == 403
    assert policy_for_request("POST", "/my-data/station").limit == 30 and policy_for_request("POST", "/my-data/station-cast").limit == 60


def test_nothing_a_person_wrote_is_printed_or_logged(client, capfd, caplog):  # noqa: F811
    http, _ = client
    station, cast = first(http, make(http, HEAD + ROWS.replace(b"St1", b"Secret bay"), "Secret survey"))
    post(http, "station", station)
    post(http, "station-cast", cast)
    shown = capfd.readouterr()
    assert "Secret" not in shown.out + shown.err + caplog.text


def test_a_large_station_stays_quick_and_small(client):  # noqa: F811
    http, _ = client
    rows = b"".join(b"L%d,Big,%d-%02d-%02d 08:00,%.1f,15,33,8,,\n" % (c, 1960 + c // 336, c // 28 % 12 + 1, c % 28 + 1, d / 2) for c in range(2100) for d in range(20))
    long = b"".join(b"LONG,Big,2024-06-01 08:00,%.3f,15,33,8,,\n" % (d / 1000) for d in range(MAX_POINTS * 2 + 1))
    station, body = first(http, make(http, HEAD + rows + long))
    started = time.monotonic()
    answer = post(http, "station", station)
    assert time.monotonic() - started < 10 and len(answer.content) < 4_000_000  # the host stops at 15 s and 8 MB
    page = answer.json()
    assert page["casts"] == 2101 and len(page["cast_list"]) == 2000 == len(page["near_surface"]["series"]["ph"])
    cast = post(http, "station-cast", {**station, "cast": page["cast_list"][-1]["id"]}).json()
    assert cast["label"] == "LONG" and cast["every"] == 3 and len(cast["depth"]) <= MAX_POINTS and cast["depth"][-1] == MAX_POINTS * 2 / 1000 and cast["readings"] == MAX_POINTS * 2 + 1
