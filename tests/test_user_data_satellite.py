"""Satellite temperature for a person's own samples: only when asked, only place and day, one batch at a time."""
import base64
from datetime import date, datetime, timedelta, timezone
import io
import json
import logging
import re
import time
from urllib.parse import unquote

import numpy as np
import pytest
import requests

from api import user_data_routes, user_data_satellite as satellite
from api.user_data_layouts import SHEET
from assistant import fetch_sst
from tests.test_user_data import DETECTIONS, OTHER, SAMPLES, client, draft, independent, named, post, ready, upload, upload_new  # noqa: F401  (fixtures)
from tests.excel_files import workbook

DAY = date(2024, 6, 1)
HEADER = "time,latitude,longitude,analysed_sst\nUTC,degrees_north,degrees_east,degree_C\n"


NASA, VEDA = "https://openveda.cloud/api/titiler-cmr/xarray/bbox/", "openveda.cloud"


class Server:
    """Stands in for NOAA's: no test reaches the network."""

    def __init__(self, monkeypatch):
        self.asked, self.hosts, self.status, self.value, self.day, self.down, self.text = [], [], 200, 17.4567, None, (), "Your query produced no matching results."
        self.lacking, self.picture, self.body = (), None, None
        monkeypatch.setattr(satellite.requests, "get", self.get)

    def get(self, url, **options):
        if url.startswith(NASA):
            return self.nasa(url)
        address, query = url.split("?")
        assert "[" not in query  # NOAA's archive refuses it
        url = unquote(url)
        query = unquote(query)
        source, at = next((name, at) for name, of in satellite.SOURCES.items() for at in of.servers if at.url == address)
        self.hosts.append(host := address.split("/")[2])
        assert options == {"timeout": (satellite.CONNECT, satellite.TIMEOUT), "allow_redirects": False}
        self.asked.append(query)
        answer = requests.Response()
        answer.status_code = 500 if source in self.down or host in self.down else self.status
        if host in self.lacking:
            answer.status_code = 404
        if answer.status_code == 404:
            answer._content = self.text.encode()
            return answer
        if source != satellite.MUR:  # each on its own grid, at noon, OISST with a depth
            level, of = "0.0," if at.level else "", satellite.SOURCES[source]
            cells = {"blended": ((38.275, 141.525, 16.5), (38.325, 141.475, "NaN")), "oisst": ((38.375, 141.625, 17.25), (38.125, 141.375, 17.4))}[source]
            rows = "".join(f"{query.split('[(')[1][:10]}T12:00:00Z,{level}{a},{b},{value if value == 'NaN' or at.unit != 'degree_K' else value + 273.15}\n" for a, b, value in cells)
            answer._content = (f"time,{'zlev,' if level else ''}latitude,longitude,{of.variable}\nUTC,{'m,' if level else ''}degrees_north,degrees_east,{at.unit}\n" + rows).encode()
            return answer
        day = self.day or url.split("[(")[1][:10]
        answer._content = (HEADER + f"{day}T09:00:00Z,38.3,141.5,NaN\n{day}T09:00:00Z,38.31,141.5,{self.value}\n{day}T09:00:00Z,38.34,141.5,9\n").encode()
        return answer

    def nasa(self, url):
        """The cells of the grid as a picture, the northernmost row first."""
        self.hosts.append(VEDA)
        self.asked.append(url.removeprefix(NASA))
        answer = requests.Response()
        answer.status_code = 500 if VEDA in self.down or satellite.MUR in self.down else 204 if VEDA in self.lacking or self.status == 404 else self.status
        west, south, east, north = map(float, url.removeprefix(NASA).split("/")[0].split(","))
        wide, high = map(int, url.split("/")[-1].split(".npy")[0].split("x"))
        assert round((east - west) * 100) == wide and round((north - south) * 100) == high
        values = np.full((high, wide), np.nan)
        for lat, lon, value in ((38.31, 141.5, float(self.value)), (38.34, 141.5, 9.0)):
            row, column = round((north - lat) * 100 - 0.5), round((lon - west) * 100 - 0.5)
            if 0 <= row < high and 0 <= column < wide:
                values[row, column] = value + 273.15
        stream = io.BytesIO()
        np.save(stream, self.picture if self.picture is not None else np.stack([values, np.full((high, wide), 255.0)]))
        answer._content = self.body or stream.getvalue()
        return answer


@pytest.fixture(autouse=True)
def heard(monkeypatch):
    """A migration run by an earlier test switches existing loggers off (migrations/env.py); what is logged matters here."""
    monkeypatch.setattr(satellite.logger, "disabled", False)
    monkeypatch.setattr(satellite, "_silent", {})


@pytest.fixture
def server(monkeypatch):
    return Server(monkeypatch)


def look(client, dataset, on=True, source=None, **claims):  # noqa: F811
    return post(client, "satellite", {"id": dataset, "on": on, **({"source": source} if source else {})}, **claims)


def test_only_a_rounded_place_and_the_day_are_sent(server):
    cells = satellite.fetch(*satellite._asked(38.30421, 141.49876, DAY))
    assert server.asked == ["analysed_sst[(2024-06-01T09:00:00Z)][(38.24):(38.36)][(141.44):(141.56)]"]
    # The nearest sea cell is chosen here, from the exact place; land (NaN) is passed over.
    assert satellite.nearest(cells, 38.30421, 141.49876) == [17.457, 0.65]
    assert satellite.nearest(cells, 38.2, 141.5) == satellite.nearest([], 38.3, 141.5) == [None, None]


def test_the_choice_is_the_same_as_for_oceans_samples(monkeypatch):
    """Whatever the rounding, the same cell as assistant/fetch_sst.py picks from its own box."""
    import httpx
    def grid(url):
        box = [float(x) for x in re.findall(r"(-?\d+\.\d+)\)", url.split("Z)]")[1])]
        rows = [(a / 100, b / 100) for a in range(round(box[0] * 100), round(box[1] * 100) + 1) for b in range(round(box[2] * 100), round(box[3] * 100) + 1)]
        return HEADER + "".join(f"2024-06-01T09:00:00Z,{a},{b},{'NaN' if (a * 100 + b * 100) % 7 < 5 else round(a + b, 3)}\n" for a, b in rows)
    monkeypatch.setattr(satellite.requests, "get", lambda url, **_: type("R", (), {"status_code": 200, "text": grid(unquote(url))})())
    with httpx.Client(transport=httpx.MockTransport(lambda r: httpx.Response(200, text=grid(str(r.url).replace("%5B", "[").replace("%5D", "]"))))) as other:
        for lat, lon in ((38.30421, 141.49876), (33.5555, 135.0049), (-12.3456, -45.6789), (35.0, 139.0)):
            theirs = fetch_sst.nearest("2024-06-01", lat, lon, other)
            assert satellite.nearest(satellite.fetch(*satellite._asked(lat, lon, DAY)), lat, lon) == [theirs["sst_c"], theirs["distance_km"]]


def test_another_days_temperature_is_never_used(server):
    server.day, server.lacking = "2024-05-31", (VEDA,)
    assert satellite.fetch(38.3, 141.5, DAY) == []


def test_nothing_is_sent_until_the_person_asks(named, server):  # noqa: F811
    client, _ = named  # noqa: F811
    dataset = ready(client)
    key = post(client, "sites").json()["sites"][0]["key"]
    assert post(client, "get", {"id": dataset}).json()["dataset"]["satellite"] is None
    assert post(client, "site", {"id": dataset, "key": key}).json()["temperature"] == [] and server.asked == []

    found = look(client, dataset).json()["dataset"]
    assert found["satellite"] == {"source": "mur", "total": 2, "done": 2, "found": 2, "later": 0} and len(server.asked) == 2
    assert [f["role"] for f in found["files"]] == ["samples", "detections"] and found["bytes"] == len(SAMPLES) + len(DETECTIONS)
    page = post(client, "site", {"id": dataset, "key": key}).json()
    assert page["temperature"] == [{"date": d, "water_temp_c": None, "sst_c": 17.46} for d in ("2024-06-01", "2024-07-01")]
    look(client, dataset)
    assert len(server.asked) == 2  # what is known is not asked again

    # Editing the details keeps both; the values can't be downloaded or uploaded as a file.
    assert post(client, "update", {"id": dataset, "details": {"time_zone": "Asia/Tokyo", "notes": "x"}}).json()["dataset"]["satellite"]["found"] == 2
    assert post(client, "download", {"id": dataset, "role": "satellite"}).status_code == 422
    removed = look(client, dataset, on=False).json()["dataset"]
    assert removed["satellite"] is None and removed["details"]["notes"] == "x" and len(server.asked) == 2
    assert post(client, "site", {"id": dataset, "key": key}).json()["temperature"] == []


def test_only_the_owner_and_only_a_saved_dataset(client, server):  # noqa: F811
    client, _ = client
    dataset, unfinished = ready(client), draft(client)
    upload(client, unfinished, "samples", SAMPLES)
    assert look(client, dataset, **OTHER).status_code == look(client, unfinished).status_code == 404
    post(client, "update", {"id": dataset, "status": "off"})
    assert look(client, dataset).status_code == 404 and server.asked == []


def test_batches_go_on_where_the_last_one_stopped(client, server, monkeypatch, caplog):  # noqa: F811
    client, _ = client
    dataset = ready(client)
    monkeypatch.setattr(satellite, "BATCH", 1)
    assert look(client, dataset).json()["dataset"]["satellite"]["done"] == 1
    server.status = 500
    with caplog.at_level(logging.INFO):
        refused = look(client, dataset)
    assert refused.status_code == 503 and refused.json()["error"]["code"] == "satellite_unavailable" and "141.5" not in caplog.text
    assert "satellite lookups failed (mur): status 500" in caplog.text
    assert post(client, "get", {"id": dataset}).json()["dataset"]["satellite"]["done"] == 1
    server.status = 200
    assert look(client, dataset).json()["dataset"]["satellite"] == {"source": "mur", "total": 2, "done": 2, "found": 2, "later": 0}


def test_a_server_that_is_down_is_noticed_at_once_and_its_address_not_logged(monkeypatch, caplog):
    asked = []

    def down(url, **_):
        asked.append(url)
        time.sleep(0.05)
        raise requests.ConnectTimeout("no answer from " + url)
    monkeypatch.setattr(satellite.requests, "get", down)
    wanted = {str(i): (38.3, 141.5, DAY + timedelta(days=i)) for i in range(satellite.BATCH)}
    assert satellite.look_up(wanted, {}) == ({}, False)
    assert len(asked) < satellite.BATCH  # the rest of the batch isn't tried
    assert "satellite lookups failed (mur): ConnectTimeout" in caplog.text and "erddap" not in caplog.text and "2024" not in caplog.messages[0]


def replace(client, dataset, samples):  # noqa: F811
    post(client, "upload", {"id": dataset, "role": "samples", "filename": "new.csv", "content": base64.b64encode(samples).decode(), "replace": True})
    return post(client, "replace", {"id": dataset, "action": "use"}).json()["dataset"]


def test_replacing_files_keeps_temperatures_only_where_place_and_day_are_the_same(client, server):  # noqa: F811
    client, engine = client
    dataset = ready(client)
    assert look(client, dataset).json()["dataset"]["satellite"]["done"] == 2
    asked = len(server.asked)
    new = replace(client, dataset, SAMPLES.replace(b"38.3,141.5", b"38.4,141.5", 1) + b"A9,Bay,2024-07-05,38.3,141.5\n")
    assert new["version"] == 2 and new["satellite"] == {"source": "mur", "total": 3, "done": 1, "found": 1, "later": 0}
    assert len(server.asked) == asked  # replacing files never asks NOAA by itself
    # A page still showing the old files doesn't send the new places either.
    stale = post(client, "satellite", {"id": dataset, "on": True, "version": 1}).json()["dataset"]
    assert stale["version"] == 2 and stale["satellite"]["done"] == 1 and len(server.asked) == asked
    assert look(client, dataset).json()["dataset"]["satellite"]["done"] == 3
    with engine.connect() as connection:
        assert connection.exec_driver_sql("SELECT DISTINCT version FROM user_dataset_file").scalars().all() == [2]


# Two places in one table: OCEAN would read the first by its usual names, the person says it is the second.
PLACES = [["code", "spot", "when", "lat", "lon", "north", "east"],
          ["A1", "Bay", "2024-06-01 01:00", "10", "20", "38.3", "141.5"], ["A2", "Bay", "2024-07-01 12:00", "10", "20", "38.35", "141.5"]]
CHOSEN = {"sample_id": "code", "site": "spot", "collected_at": "when", "lat": "north", "lon": "east"}
FISH = [["sample_id", "taxon", "reads"], ["A1", "Mugil cephalus", 5]]


@pytest.mark.parametrize("excel", [False, True])
def test_the_columns_and_sheets_a_person_chose_decide_what_is_looked_up(named, server, excel):  # noqa: F811
    """Also when the files are replaced: only samples whose chosen place and day stay the same keep their temperature."""
    client, _ = named  # noqa: F811
    old = [PLACES[0], *[[*row[:5], "50", "60"] for row in PLACES[1:]]]  # last year's sheet, never to be sent
    if excel:
        samples = detections = workbook({"rows": old, "name": "2023"}, {"rows": PLACES, "name": "2024"}, {"rows": FISH, "name": "Fish"})
        columns = {"samples": {SHEET: "2024", **CHOSEN}, "detections": {SHEET: "Fish"}}
    else:
        samples, detections = ("".join(",".join(map(str, row)) + "\n" for row in rows).encode() for rows in (PLACES, FISH))
        columns = {"samples": CHOSEN}
    dataset = post(client, "create", {"name": "Bay", "kind": "edna"}).json()["dataset"]["id"]
    post(client, "update", {"id": dataset, "details": {"time_zone": "Asia/Tokyo"}})
    upload(client, dataset, "samples", samples)
    upload(client, dataset, "detections", detections)
    checked = post(client, "update", {"id": dataset, "columns": columns}).json()["dataset"]
    assert checked["report"]["ok"], checked["report"]["problems"]
    assert post(client, "update", {"id": dataset, "status": "ready", "token": checked["token"]}).status_code == 200 and server.asked == []

    # The chosen place, and the UTC day of the chosen time (01:00 in Tokyo is the day before).
    assert look(client, dataset).json()["dataset"]["satellite"] == {"source": "mur", "total": 2, "done": 2, "found": 2, "later": 0}
    first, second = "[(2024-05-31T09:00:00Z)][(38.24):(38.36)][(141.44):(141.56)]", "[(2024-07-01T09:00:00Z)][(38.29):(38.41)][(141.44):(141.56)]"
    assert sorted(server.asked) == ["analysed_sst" + first, "analysed_sst" + second]
    key = post(client, "sites").json()["sites"][0]["key"]
    assert [row["date"] for row in post(client, "site", {"id": dataset, "key": key}).json()["temperature"]] == ["2024-05-31", "2024-07-01"]

    # The same file, now read from its other columns: every place is new, and nothing is sent until asked.
    upload_new(client, dataset, "samples", samples)
    post(client, "replace", {"id": dataset, "action": "check", "time_zone": "Asia/Tokyo", "columns": {"samples": {"lat": "lat", "lon": "lon"}}})
    used = post(client, "replace", {"id": dataset, "action": "use"}).json()["dataset"]
    assert used["version"] == 2 and used["satellite"] == {"source": "mur", "total": 2, "done": 0, "found": 0, "later": 0} and len(server.asked) == 2
    look(client, dataset)
    assert len(server.asked) == 4 and all("[(9.94):(10.06)][(19.94):(20.06)]" in asked for asked in server.asked[2:])

    # The same file and the same choices: what is known stays.
    upload_new(client, dataset, "samples", samples)
    same = post(client, "replace", {"id": dataset, "action": "use"}).json()["dataset"]
    assert same["version"] == 3 and same["satellite"]["done"] == 2
    look(client, dataset)
    assert len(server.asked) == 4


def test_values_for_files_replaced_during_a_lookup_are_not_kept(client, server, monkeypatch):  # noqa: F811
    client, engine = client
    dataset = ready(client)
    real = satellite.look_up

    def meanwhile(wanted, known, source):
        replace(client, dataset, SAMPLES.replace(b"38.3,141.5", b"38.4,141.5"))
        return real(wanted, known, source)
    monkeypatch.setattr(satellite, "look_up", meanwhile)
    answer = look(client, dataset).json()["dataset"]
    assert answer["version"] == 2 and answer["satellite"]["done"] == 0
    with engine.connect() as connection:
        assert connection.exec_driver_sql("SELECT count(*) FROM user_dataset_file WHERE role = 'satellite'").scalar() == 0


@pytest.mark.parametrize("change", ["remove", "off", "delete"])
def test_stopping_during_a_lookup_keeps_nothing(client, server, monkeypatch, change):  # noqa: F811
    client, engine = client
    dataset = ready(client)
    real = satellite.look_up

    def meanwhile(wanted, known, source):
        result = real(wanted, known, source)
        if change == "remove":
            look(client, dataset, on=False)
        else:
            post(client, "delete" if change == "delete" else "update", {"id": dataset, **({"status": "off"} if change == "off" else {})})
        return result
    monkeypatch.setattr(satellite, "look_up", meanwhile)
    assert look(client, dataset).status_code == 404
    with engine.connect() as connection:
        assert connection.exec_driver_sql("SELECT count(*) FROM user_dataset_file WHERE role = 'satellite'").scalar() == 0


def test_days_without_values(server):
    today = datetime.now(timezone.utc).date()
    wanted = {"old": (38.3, 141.5, date(2001, 5, 1)), "new": (38.3, 141.5, today - timedelta(days=1)), "gap": (38.3, 141.5, DAY)}
    server.status = 404
    found, answered = satellite.look_up(wanted, {})
    assert answered and found == {"old": [None, None], "new": "later", "gap": [None, None]} and len(server.asked) == 4  # both servers, for two days
    assert satellite.progress(wanted, found) == {"source": "mur", "total": 3, "done": 3, "later": 1, "found": 0}
    server.status = 200  # a few days on: only the one that was too new is asked again
    again, _ = satellite.look_up(wanted, found)
    assert list(again) == ["new"] and satellite.temperatures(satellite.dumps({**found, **again})) == {"new": 17.457}


def test_a_server_that_lost_the_product_is_not_a_day_without_values(server):
    server.status, server.text = 404, "Currently unknown datasetID=jplMURSST41"
    assert satellite.look_up({"a": (38.3, 141.5, DAY)}, {}) == ({}, False)


def test_each_source_is_asked_and_read_on_its_own_grid(server):
    place = (38.30421, 141.49876)
    read = lambda source: satellite.nearest(satellite.fetch(*satellite._asked(*place, DAY), source), *place, source)  # noqa: E731
    assert read("blended") == [16.5, 3.97] and read("oisst") == [17.25, 13.53]
    assert server.asked == ["analysed_sst[(2024-06-01T12:00:00Z)][(38.240):(38.360)][(141.440):(141.560)]",
                            "sst[(2024-06-01T12:00:00Z)][(0.0)][(38.045):(38.555)][(141.245):(141.755)]"]
    satellite.fetch(-90, 180, DAY, "oisst")  # never outside the grid
    assert server.asked[-1].endswith("[(-89.875):(-89.745)][(179.745):(179.875)]")
    # OISST begins in 1981, and its final values come late.
    today = datetime.now(timezone.utc).date()
    old, late = (38.3, 141.5, date(1990, 5, 1)), (38.3, 141.5, today - timedelta(days=30))
    assert satellite.look_up({"a": old}, {})[0] == {"a": [None, None]}
    assert satellite.look_up({"a": old}, {}, "oisst")[0]["a"][0] == 17.25
    server.status = 404
    assert satellite.look_up({"a": late}, {}, "oisst")[0] == {"a": "later"}


PACIFIC, COAST = "oceanwatch.pifsc.noaa.gov", "coastwatch.noaa.gov"


def test_a_second_server_with_the_same_product_steps_in(server, monkeypatch, caplog):
    wanted = {"a": (38.30421, 141.49876, DAY)}
    first = satellite.look_up(wanted, {}, "blended")
    assert first == ({"a": [16.5, 3.97]}, True) and server.hosts == [PACIFIC]
    server.down = (PACIFIC,)
    assert satellite.look_up(wanted, {}, "blended") == first and server.hosts[1:] == [PACIFIC, COAST]  # in °C from both
    assert caplog.messages == ["satellite server 1 of blended failed: status 500"]
    satellite.look_up(wanted, {}, "blended")
    assert server.hosts[3:] == [COAST]  # the silent one isn't waited for again
    server.down = (COAST,)
    assert satellite.look_up(wanted, {}, "blended") == first and server.hosts[4:] == [COAST, PACIFIC]
    server.down = (COAST, PACIFIC)
    assert satellite.look_up(wanted, {}, "blended") == ({}, False)
    server.down, now = (), time.monotonic()
    monkeypatch.setattr(satellite.time, "monotonic", lambda: now + satellite.REST + 1)
    del server.hosts[:]
    assert satellite.fetch(38.3, 141.5, DAY, "blended") and server.hosts == [PACIFIC]


MAIN, ARCHIVE, ATLANTIC = "coastwatch.pfeg.noaa.gov", "www.ncei.noaa.gov", "erddap.aoml.noaa.gov"


def test_the_other_oisst_servers_fill_a_missing_day_and_an_outage(server, caplog):
    ask = lambda day=DAY, lon=141.5: satellite.fetch(38.3, lon, day, "oisst")  # noqa: E731
    first = ask()
    assert first and server.hosts == [MAIN]
    server.lacking = (MAIN,)
    assert ask() == first and server.hosts[1:] == [MAIN, ARCHIVE] and not satellite._silent  # it answered, only without that day
    del server.hosts[:]
    # Each is asked only for the days it holds.
    assert ask(date(1993, 6, 1)) and server.hosts == [MAIN, ATLANTIC]
    server.lacking = (MAIN, ARCHIVE, ATLANTIC)
    assert ask() == [] and server.hosts[2:] == [MAIN, ARCHIVE, ATLANTIC]
    assert ask(date(2026, 6, 8)) == [] and server.hosts[5:] == [MAIN, ARCHIVE]
    # The first one lacks the day and the others are down: they may have it, so it isn't noted as a day without values.
    server.lacking, server.down = (MAIN,), (ARCHIVE, ATLANTIC)
    assert satellite.look_up({"a": (38.3, 141.5, DAY)}, {}, "oisst") == ({}, False)
    assert caplog.messages[:2] == ["satellite server 2 of oisst failed: status 500", "satellite server 3 of oisst failed: status 500"]
    satellite._silent.clear()
    server.lacking, server.down = (), (MAIN, ARCHIVE)
    assert ask() == first
    server.down = (MAIN, ARCHIVE, ATLANTIC)
    assert satellite.look_up({"a": (38.3, 141.5, DAY)}, {}, "oisst") == ({}, False)


def test_another_day_is_no_answer_for_the_one_asked(server, monkeypatch):
    server.value = "NaN"
    assert satellite._fetch(satellite.SOURCES["mur"].servers[0], 38.3, 141.5, DAY, "mur") == [(38.34, 141.5, 9.0)]
    server.day = "2024-05-31"  # another day than the one asked for
    assert satellite._fetch(satellite.SOURCES["mur"].servers[0], 38.3, 141.5, DAY, "mur") is None


def test_nasa_steps_in_for_mur_with_the_same_cells(server, caplog):
    wanted = {"a": (38.30421, 141.49876, DAY)}
    first = satellite.look_up(wanted, {})
    cells = satellite.fetch(38.3, 141.5, DAY)
    assert first == ({"a": [17.457, 0.65]}, True) and server.hosts == [MAIN, MAIN]
    server.down = (MAIN,)
    del server.asked[:]
    assert satellite.look_up(wanted, {}) == first and server.hosts[2:] == [MAIN, VEDA]
    assert server.asked[-1] == ("141.435,38.235,141.565,38.365/13x13.npy?collection_concept_id=C1996881146-POCLOUD"
                                "&granule_ur=20240601090000-JPL-L4_GHRSST-SSTfnd-MUR-GLOB-v02.0-fv04.1&variables=analysed_sst")
    assert sorted(satellite.fetch(38.3, 141.5, DAY)) == sorted((a, b, round(v, 3)) for a, b, v in cells)
    assert server.hosts[4:] == [VEDA]  # NOAA's isn't waited for again
    assert caplog.messages == ["satellite server 1 of mur failed: status 500"]
    server.down = (MAIN, VEDA)
    assert satellite.look_up(wanted, {}) == ({}, False)


def test_nasa_fills_a_day_and_never_reads_past_the_grid(server):
    server.lacking = (MAIN,)
    assert satellite.fetch(38.3, 141.5, DAY) and server.hosts == [MAIN, VEDA] and not satellite._silent
    satellite.fetch(90, 180, DAY)
    assert server.asked[-1].startswith("179.935,89.935,179.995,89.995/6x6.npy?")
    satellite.fetch(-90, -180, DAY)
    assert server.asked[-1].startswith("-179.995,-89.995,-179.935,-89.935/6x6.npy?")
    server.lacking = (MAIN, VEDA)
    assert satellite.fetch(38.3, 141.5, DAY) == []


@pytest.mark.parametrize("broken", ["shape", "celsius", "text", "cut off", "pickle"])
def test_an_unexpected_answer_from_nasa_is_a_failure_not_a_value(server, broken):
    server.down = (MAIN,)
    whole = np.stack([np.full((13, 13), 290.0), np.full((13, 13), 255.0)])
    if broken == "shape":
        server.picture = whole[:, :12]
    elif broken == "celsius":
        server.picture = whole - 273.15
    elif broken == "text":
        server.body = b"<html>sorry</html>"
    else:
        stream = io.BytesIO()
        np.save(stream, whole if broken == "cut off" else np.array([{}], dtype=object), allow_pickle=True)
        server.body = stream.getvalue()[:300 if broken == "cut off" else None]
    assert satellite.look_up({"a": (38.3, 141.5, DAY)}, {}) == ({}, False)


@pytest.mark.parametrize("day, asked", [("2020-06-30", True), ("2020-07-01", False), ("2020-08-03", False), ("2020-08-04", True), ("2023-02-26", False)])
def test_nasa_is_not_asked_for_days_it_made_anew(server, day, asked):
    server.down = (MAIN,)
    found, answered = satellite.look_up({"a": (38.3, 141.5, date.fromisoformat(day))}, {})
    assert (bool(found), answered) == (asked, asked) and server.hosts == [MAIN, VEDA][:1 + asked]


def test_masked_cells_of_nasa_are_not_sea(server):
    server.down = (MAIN,)
    server.picture = np.stack([np.full((13, 13), 290.0), np.zeros((13, 13))])
    assert satellite.fetch(38.3, 141.5, DAY) == []


def test_while_a_server_is_down_only_a_new_day_counts_as_answered(server):
    today = datetime.now(timezone.utc).date()
    server.lacking, server.down = (VEDA,), (MAIN,)
    for days, expected in ((3, ({"a": "later"}, True)), (40, ({}, False))):
        assert satellite.look_up({"a": (38.3, 141.5, today - timedelta(days=days))}, {}) == expected


def test_places_west_of_greenwich_on_a_grid_from_0_to_360(server):
    satellite.fetch(38.3, -122.5, DAY, "blended")
    assert server.asked[-1].endswith("[(237.440):(237.560)]") and server.hosts == [PACIFIC]
    satellite.fetch(51.5, 0.0, DAY, "blended")  # the box lies on both sides of where that grid begins
    assert server.asked[-1].endswith("[(-0.060):(0.060)]") and server.hosts == [PACIFIC, COAST] and not satellite._silent


def test_another_source_takes_the_place_of_the_first_only_once_it_answers(named, server, monkeypatch):  # noqa: F811
    client, _ = named  # noqa: F811
    dataset = ready(client)
    key = post(client, "sites").json()["sites"][0]["key"]
    seen = lambda: (lambda page: (page["sst_source"], [row["sst_c"] for row in page["temperature"]]))(post(client, "site", {"id": dataset, "key": key}).json())  # noqa: E731
    assert seen() == (None, [])
    look(client, dataset)
    assert seen() == ("mur", [17.46, 17.46])
    server.down = ("blended",)
    assert look(client, dataset, source="blended").json()["error"]["code"] == "satellite_unavailable" and seen() == ("mur", [17.46, 17.46])
    server.down, asked = (), len(server.asked)
    monkeypatch.setattr(satellite, "BATCH", 1)
    assert look(client, dataset, source="blended").json()["dataset"]["satellite"] == {"source": "blended", "total": 2, "done": 1, "found": 1, "later": 0}
    assert seen() == ("blended", [16.5])  # never values of both
    assert look(client, dataset).json()["dataset"]["satellite"]["done"] == 2 and seen() == ("blended", [16.5, 16.5])  # without a source: the one used
    assert len(server.asked) == asked + 2
    assert look(client, dataset, source="somewhere").status_code == 422
    # Replaced files keep the source, and so do changed details.
    assert replace(client, dataset, SAMPLES)["satellite"] == {"source": "blended", "total": 2, "done": 2, "found": 2, "later": 0}
    look(client, dataset, on=False)
    assert seen() == (None, [])


def test_a_source_chosen_in_another_tab_during_a_lookup_wins(client, server, monkeypatch):  # noqa: F811
    client, _ = client
    dataset = ready(client)
    real = satellite.look_up
    look(client, dataset)

    def meanwhile(wanted, known, source):
        monkeypatch.setattr(satellite, "look_up", real)
        look(client, dataset, source="oisst")
        return real(wanted, known, source)
    monkeypatch.setattr(satellite, "look_up", meanwhile)
    assert look(client, dataset, source="blended").json()["dataset"]["satellite"]["source"] == "oisst"


def test_temperatures_from_before_there_was_a_choice_are_murs(client, server):  # noqa: F811
    client, engine = client
    dataset = ready(client)
    look(client, dataset)
    with engine.begin() as connection:
        connection.exec_driver_sql("UPDATE user_dataset SET details_json = replace(details_json, '\"source\":\"mur\",', '')")
        assert "mur" not in connection.exec_driver_sql("SELECT details_json FROM user_dataset").scalar()
    assert post(client, "get", {"id": dataset}).json()["dataset"]["satellite"]["source"] == "mur"
    asked = len(server.asked)
    look(client, dataset, source="mur")
    assert len(server.asked) == asked  # not looked up anew


def test_samples_at_one_place_and_day_share_a_lookup(server):
    found, _ = satellite.look_up({"a": (38.3001, 141.5, DAY), "b": (38.2999, 141.5, DAY)}, {})
    assert len(server.asked) == 1 and found["a"] == [17.457, 1.1] and found["b"][0] == 17.457


def test_very_large_datasets_are_refused(client, server, monkeypatch):  # noqa: F811
    client, _ = client
    dataset = ready(client)
    monkeypatch.setattr(satellite, "MAX_LOOKUPS", 1)
    assert look(client, dataset).json()["error"]["code"] == "too_many_lookups" and server.asked == []
    assert user_data_routes.SATELLITE not in json.dumps(post(client, "get", {"id": dataset}).json()["dataset"]["details"])


def test_controls_and_samples_without_a_place_are_left_out():
    samples = b"sample_id,site,collected_at,lat,lon,is_control\nA1,Bay,2024-06-02 03:00,38.1,141.1,\nA2,Bay,2024-06-01,,,\nN1,Bay,2024-06-01,10,10,yes\n"
    # 03:00 in Japan is still the day before in UTC, as for OCEAN's samples.
    assert satellite.places({"samples": samples, "detections": DETECTIONS}, "Asia/Tokyo") == {"A1": (38.1, 141.1, DAY)}
