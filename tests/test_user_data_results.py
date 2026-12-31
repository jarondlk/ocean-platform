"""Results that must be right or be asked about: times, ambiguous species, marks for missing data, and choices when a file or a tab is changed. All data is invented."""
from datetime import datetime, timedelta, timezone
import gzip
import json
import logging

import pytest
from sqlalchemy import text
from sqlalchemy.orm import Session

from api import user_data_routes, user_data_satellite as satellite, v1_host
from api.rate_limit import policy_for_request
from api.user_data_checks import RULES, check, parse_time, place
from api.user_data_layouts import reading, taxon_name
from assistant.ctd_pages import CtdPages
from tests.test_user_data import DETECTIONS, SAMPLES, client, draft, named, post, ready, upload, upload_new  # noqa: F401  (fixtures)
from tests.test_v1_host import headers, independent  # noqa: F401  (fixture)

CAST = b"cast_id,station,date,depth_m,%s\nC1,S,2024-06-01,1,5.6\nC1,S,2024-06-01,2,5.5\n"


def samples(*rows, extra="", zone="Asia/Tokyo"):
    table = f"sample_id,site,date{extra}\n" + "\n".join(rows)
    return check("edna", {"samples": table.encode(), "detections": DETECTIONS}, zone)


def found(report, code):
    return next((p for p in report["problems"] if p["code"] == code), None)


# ---- times ----

def test_a_time_beside_a_date_at_midnight_is_used():
    report = samples("A1,Bay,2024-06-01 00:00:00,14:30", "A2,Bay,2024-07-01 0:00,15:00", extra=",time")
    assert (report["summary"]["first"], report["summary"]["last"]) == ("2024-06-01", "2024-07-01") and not found(report, "two_times") and not found(report, "midnight_dates")


def test_dates_all_at_midnight_have_no_time():
    report = samples("A1,Bay,2024-06-01 00:00:00", "A2,Bay,2024-07-01T00:00", zone=None)
    assert report["ok"] and report["summary"]["first"] == "2024-06-01" and found(report, "midnight_dates")["count"] == 2
    one = samples("A1,Bay,2024-06-01 00:00", "A2,Bay,2024-07-01 09:30")  # here midnight is a time like any other
    assert one["summary"]["first"] == "2024-05-31" and not found(one, "midnight_dates")


def test_two_different_times_are_pointed_out():
    report = samples("A1,Bay,2024-06-01 09:30,14:30", "A2,Bay,2024-07-01 09:30,9:30:00", extra=",time")
    assert found(report, "two_times") == {"code": "two_times", "level": "warning", "file": "samples", "count": 1, "examples": [{"row": 2, "value": "2024-06-01 09:30, 14:30"}]}


def test_the_time_of_a_cast_is_kept():
    table = b"cast_id,station,date,time,depth_m,temperature_c\nC1,S,2024-06-01 00:00:00,08:15,1,18\nC2,S,2024-06-01 00:00:00,23:50,1,18\n"
    report = check("ctd", {"profiles": table}, "Asia/Tokyo")
    assert report["ok"] and (report["summary"]["first"], report["summary"]["last"]) == ("2024-06-01", "2024-06-01")
    assert found(check("ctd", {"profiles": table}), "needs_time_zone")


@pytest.mark.parametrize("time", ["14:30 JST", "13:30 PM", "午前2:30 PM", "約14:30", "14時", "24:00", "9:5", "1430", "0.604", "14:30-15:10", "2024-05-31 14:30:00"])
def test_a_time_that_cannot_be_read_leaves_the_date(time):
    for day in ("2024-06-01 00:00:00", "2024-06-01"):
        report = samples(f"A1,Bay,{day},{time}", f"A2,Bay,{day},14:30", extra=",time")
        assert report["ok"] and (report["summary"]["first"], report["summary"]["last"]) == ("2024-06-01", "2024-06-01")
        assert found(report, "time_unread") == {"code": "time_unread", "level": "warning", "file": "samples", "count": 1, "examples": [{"row": 2, "value": time}]}
    assert found(samples(f"A1,Bay,2024-06-31,{time}", extra=",time"), "bad_date")


@pytest.mark.parametrize("time", ["14：30", "1900-01-01 14:30:00", "1899-12-30T14:30", "2024-06-01 14:30:00", "14時30分", "14:30:00+09:00", "2:30 PM", "2:30:00 p.m.", "午後2:30", "午後 2時30分"])
def test_the_ways_a_time_is_written(time):
    table = f"sample_id,site,date,time\nA1,Bay,2024-06-01 00:00:00,{time}\n".encode()
    report = check("edna", {"samples": table, "detections": b"sample_id,taxon,reads\nA1,Mugil cephalus,5\n"}, "Asia/Tokyo")
    assert report["ok"] and not found(report, "time_unread") and not found(report, "two_times")
    assert report["summary"]["first"] == "2024-06-01"


def test_a_missing_time_is_no_time():
    for empty in ("", "NA", "-"):
        report = samples(f"A1,Bay,2024-06-01 00:00,{empty}", "A2,Bay,2024-07-01 00:00,14:30", extra=",time")
        assert report["ok"] and report["summary"]["first"] == "2024-06-01" and not found(report, "time_unread")


def test_from_when_to_when_is_no_time_zone():
    assert parse_time("2024-06-01 14:30-15:10", None) == (None, "bad_date") and parse_time("2024-06-01 14:30+14:00", None)[0]


# ---- names, types and values ----

@pytest.mark.parametrize("written, name", [
    ("Sebastes inermis;Sebastes ventricosus", "Sebastes inermis; Sebastes ventricosus"), ("g__Sebastes;s__Sebastes_inermis;s__Sebastes_cheni", "Sebastes inermis; Sebastes cheni"),
    ("Mugilidae;Mugil;Mugil cephalus", "Mugil cephalus"), ("Mugil cephalus;Mugil cephalus", "Mugil cephalus"), ("Mugil;cephalus", "Mugil cephalus"),
    ("Perciformes incertae sedis;Mugil cephalus", "Mugil cephalus"), ("Sebastes group;Sebastes inermis", "Sebastes inermis"), ("Vertebrata;Bony fishes;Mugil cephalus", "Mugil cephalus"), ("Mugil cephalus;Mugil cephalus cephalus", "Mugil cephalus cephalus"),
])
def test_two_species_in_one_cell_stay_together(written, name):
    assert taxon_name({"taxon": written}) == name == taxon_name({"taxon": name})


def test_a_long_list_of_species_is_shortened():
    names = [f"Sebastes species{letter}name" for letter in "abcdefghijklmnopqrstuvwxyz"]
    first, other = taxon_name({"taxon": ";".join(names)}), taxon_name({"taxon": ";".join(names[:-1])})
    assert len(first) <= 280 and first.startswith(names[0] + "; ") and first.endswith("; …; " + names[-1]) and first != other
    assert taxon_name({"taxon": first}) == first
    report = check("edna", {"samples": SAMPLES, "detections": f"sample_id,taxon,reads\nA1,{';'.join(names)},5\nA1,{';'.join(names[:-1])},4\n".encode()}, "Asia/Tokyo")
    assert report["ok"] and report["summary"]["taxa"] == 2


def test_how_sample_types_were_read_is_said():
    report = samples("A1,Bay,2024-06-01,Seawater", "A2,Bay,2024-06-01,FNC", "A3,Bay,2024-06-01,Mock community", "A4,Bay,2024-06-01,Filter", extra=",sample_type")
    assert report["summary"]["controls"] == 2 and (found(report, "read_as_water")["count"], found(report, "read_as_water")["to"]) == (2, "Seawater, Filter")
    assert not found(samples("A1,Mock Bay,2024-06-01"), "maybe_control")


def test_rows_without_reads_are_no_detections():
    report = check("edna", {"samples": SAMPLES, "detections": b"sample_id,taxon,reads\nA1,Mugil cephalus,5\nA2,Mugil cephalus,0\n"}, "Asia/Tokyo")
    assert report["summary"]["detections"] == 1


def test_marks_for_missing_data_are_left_out_though_their_unit_has_room_for_them():
    table = b"cast_id,station,date,depth_m,turbidity_ftu,chl_ug_l\nC1,S,2024-06-01,1,0.5,1\nC1,S,2024-06-01,2,9999,999\nC1,S,2024-06-01,3,999,2\nC1,S,2024-06-01,4,0.6,2\n"
    report = check("ctd", {"profiles": table})
    assert report["ok"] and {(p["code"], p["column"], p["examples"][0]["row"]) for p in report["problems"] if "value" in p["code"]} == {
        ("maybe_no_value", "turbidity_ftu", 4), ("impossible_value", "turbidity_ftu", 3), ("impossible_value", "chl_ug_l", 3)}
    assert reading("9999", "turbidity", "FTU") is None and reading("999", "turbidity", "FTU") == 999 and reading("999", "density", "kg/m³") == 999
    left_out = check("ctd", {"profiles": table.replace(b",4,0.6", b",9999,0.6")})
    assert left_out["ok"] and found(left_out, "no_depth") == {"code": "no_depth", "level": "warning", "file": "profiles", "column": "depth_m", "count": 1, "examples": [{"row": 5}]}
    assert not check("ctd", {"profiles": CAST.replace(b",1,", b",9999,").replace(b",2,", b",9999,") % b"chl_ug_l"})["ok"]


def test_a_site_across_the_date_line_stays_there():
    assert place([(10, 179.99), (10, -179.99), (10, 179.97)]) == [10, 179.99] and place([(10, 179.9), (10, -179.7), (10, -179.7)]) == [10, -179.7]
    report = samples("A1,Bay,2024-06-01,10,179.99", "A2,Bay,2024-06-01,10,-179.99", extra=",lat,lon")
    assert not found(report, "far_from_site") and abs(report["places"][0][1]) == 180


def test_small_differences_in_density_are_kept():
    import pandas as pd
    casts = pd.DataFrame({"cast_id": ["C1"], "area": "my", "station": "S", "date": pd.to_datetime(["2024-06-01"])})
    profiles = pd.DataFrame({"cast_id": ["C1", "C1"], "depth": [1.0, 2.0], "density": [1.024812, 1.024853]})
    assert CtdPages(casts, profiles, {"density": "g/cm³"}).cast("my:S", "C1")["measures"][0]["values"] == [1.024812, 1.024853]


# ---- another file, another tab ----

def ctd(http):
    return http.post("/my-data/create", json={"name": "Casts", "kind": "ctd"}, headers=headers()).json()["dataset"]["id"]


def test_a_unit_is_asked_for_again_when_a_new_file_has_another_column(client):  # noqa: F811
    http, _ = client
    dataset = ctd(http)
    upload(http, dataset, "profiles", CAST % b"DO")
    assert post(http, "update", {"id": dataset, "units": {"oxygen": "mg/L"}}).json()["dataset"]["report"]["ok"]
    assert upload(http, dataset, "profiles", CAST % b"DO").json()["dataset"]["report"]["ok"]  # the same column
    assert found(upload(http, dataset, "profiles", CAST % b"O2").json()["dataset"]["report"], "needs_unit")
    post(http, "update", {"id": dataset, "units": {"oxygen": "mL/L"}})
    assert post(http, "update", {"id": dataset, "status": "ready"}).status_code == 200
    assert upload_new(http, dataset, "profiles", CAST % b"O2").json()["dataset"]["replacement"]["report"]["ok"]
    assert found(upload_new(http, dataset, "profiles", CAST % b"DO").json()["dataset"]["replacement"]["report"], "needs_unit")
    chosen = post(http, "replace", {"id": dataset, "action": "check", "units": {"oxygen": "mg/L"}}).json()["dataset"]["replacement"]
    assert chosen["report"]["ok"]
    assert found(upload_new(http, dataset, "profiles", CAST % b"oxygen").json()["dataset"]["replacement"]["report"], "needs_unit")


def age(engine, days, where):
    with engine.begin() as connection:
        connection.execute(text(f"UPDATE user_dataset_file SET uploaded_at = :at WHERE {where}"), {"at": datetime.now(timezone.utc) - timedelta(days=days)})


def test_choices_for_files_that_expired_are_not_for_the_next(client):  # noqa: F811
    http, engine = client
    dataset = ready(http)
    upload_new(http, dataset, "samples", SAMPLES)
    post(http, "replace", {"id": dataset, "action": "check", "time_zone": "UTC"})
    age(engine, 8, "version = 2")
    post(http, "list")
    assert post(http, "get", {"id": dataset}).json()["dataset"]["replacement"] is None
    assert upload_new(http, dataset, "samples", SAMPLES).json()["dataset"]["replacement"]["time_zone"] == "Asia/Tokyo"


def test_files_that_wait_together_go_together(client):  # noqa: F811
    http, engine = client
    dataset = ready(http)
    upload_new(http, dataset, "samples", SAMPLES)
    age(engine, 8, "version = 2")
    upload_new(http, dataset, "detections", DETECTIONS)
    post(http, "list")
    assert len(post(http, "get", {"id": dataset}).json()["dataset"]["replacement"]["files"]) == 2
    age(engine, 8, "version = 2")
    post(http, "list")
    assert post(http, "get", {"id": dataset}).json()["dataset"]["replacement"] is None


def test_only_the_details_sent_are_changed(client):  # noqa: F811
    http, _ = client
    dataset = ready(http)
    for change in ({"method": "1 L Sterivex"}, {"notes": "Calm"}, {"method": ""}):
        details = post(http, "update", {"id": dataset, "details": change}).json()["dataset"]["details"]
    assert details == {"time_zone": "Asia/Tokyo", "collected_by": "", "method": "", "notes": "Calm"}


def test_checking_again_never_replaces_a_newer_check(client, monkeypatch):  # noqa: F811
    http, engine = client
    dataset = ready(http)
    upload_new(http, dataset, "samples", SAMPLES + b"A3,Cape,2024-08-01 09:30,38.2,141.6\n")
    with engine.begin() as connection:
        connection.execute(text("UPDATE user_dataset SET report_json = replace(report_json, :now, :before)"), {"now": f'"rules":{RULES}', "before": '"rules":1'})
    refresh = Session.refresh

    def late(self, *args, **more):
        monkeypatch.setattr(Session, "refresh", refresh)
        assert post(http, "replace", {"id": dataset, "action": "use"}).status_code == 200  # in another tab, just before
        self.rollback()
        return refresh(self, *args, **more)
    monkeypatch.setattr(Session, "refresh", late)
    with http.app.state.chat_session_factory() as session:
        row = session.query(user_data_routes.UserDataset).one()
        user_data_routes._current(session, row)
        assert row.version == 2 and json.loads(row.report_json)["summary"]["samples"] == 3


# ---- the service ----

def test_opening_and_changing_datasets_have_their_own_limit():
    assert {policy_for_request("POST", "/my-data/" + name).scope for name in ("get", "update", "replace")} == {"my_data_checks"}


def test_a_failed_start_says_which_step_and_kind_but_no_values(monkeypatch):
    monkeypatch.setenv("OCEAN_V1_HOST_CONFIG", "/nowhere/settingSentinel.json")
    lines = []  # not caplog: other tests set up logging of their own
    monkeypatch.setattr(logging.getLogger("uvicorn.error"), "error", lambda text, *values: lines.append(text % values))
    with pytest.raises(v1_host.HostConfigurationError):
        v1_host.create_from_environment()
    assert lines == ["OCEAN could not start: settings failed (ValueError)"]


def test_temperatures_of_another_day_are_left_out(client, named, monkeypatch):  # noqa: F811
    http, engine = client
    monkeypatch.setattr(satellite, "fetch", lambda lat, lon, day, source: [(lat, lon, day.day / 2)])  # the value tells its day
    table = b"sample_id,site,date,time,lat,lon\nA1,Bay,2024-06-01 00:00:00,14:30,38.3,141.5\nA2,Bay,2024-06-05 10:00,,38.3,141.5\n"
    dataset = draft(http)
    post(http, "update", {"id": dataset, "details": {"time_zone": "Asia/Tokyo"}})
    upload(http, dataset, "samples", table)
    upload(http, dataset, "detections", DETECTIONS)
    assert post(http, "update", {"id": dataset, "status": "ready"}).status_code == 200
    post(http, "satellite", {"id": dataset, "on": True})

    def stored(rules, values=None):
        with engine.begin() as connection:
            if values:
                connection.execute(text("UPDATE user_dataset_file SET content_gzip = :now WHERE role = 'satellite'"), {"now": gzip.compress(json.dumps(values).encode())})
            connection.execute(text("UPDATE user_dataset SET report_json = replace(report_json, :now, :before)"), {"now": f'"rules":{RULES}', "before": f'"rules":{rules}'})
    stored(7, {"A1": [15.5, 0.0], "A2": [2.5, 0.0]})  # A1 was read as 31 May
    now = post(http, "get", {"id": dataset}).json()["dataset"]
    assert (now["satellite"]["done"], now["satellite"]["total"]) == (1, 2)
    again = post(http, "satellite", {"id": dataset, "on": True}).json()["dataset"]
    page = post(http, "site", {"id": dataset, "key": again["sites"][0]["key"]}).json()
    assert again["satellite"]["done"] == 2 and [each["sst_c"] for each in page["temperature"]] == [0.5, 2.5]


@pytest.mark.parametrize("time, first", [("5:30 AM", "2024-05-31"), ("12:15 AM", "2024-05-31"), ("午前5時30分", "2024-05-31"), ("9:30 AM", "2024-06-01"), ("12:15 PM", "2024-06-01"), ("午後9:30", "2024-06-01")])
def test_morning_and_afternoon_beside_a_date(time, first):
    report = samples(f"A1,Bay,2024-06-01,{time}", extra=",time")
    assert not found(report, "time_unread") and report["summary"]["first"] == first
    files = {"samples": f"sample_id,site,date,time\nA1,Bay,2024-06-01,{time}\n".encode(), "detections": b"sample_id,taxon,reads\nA1,Mugil cephalus,5\n"}
    # Its satellite temperature was looked up for the date alone before rules 12.
    assert satellite.moved(files, "Asia/Tokyo", 11) == ({"A1"} if first != "2024-06-01" else set())
