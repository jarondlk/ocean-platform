"""CTD profiles a person adds: read, checked, kept and shown to them alone. All files here are invented."""
import json
from pathlib import Path

import pytest

from api.user_data_casts import MAX_POINTS, cast_list, profile
from api.user_data_checks import check
from api.user_data_chat import switched_on
from api.user_data_layouts import MEASUREMENTS, _measured, reading
from preprocessing.common import CTD_ALIAS_MAP
from tests.test_user_data import OTHER, app, client, codes, independent, post, ready as ready_edna, upload, upload_new  # noqa: F401  (fixtures)

HEAD = b"cast_id,station,date,depth_m,temperature_c,salinity\n"
CTD = HEAD + b"C1,St1,2024-06-01,1,17.5,33.1\nC1,St1,2024-06-01,5,16.0,33.4\nC2,St2,2024-06-02,2,18.0,33.0\n"
PSU = {"salinity": "PSU"}


def run(content=CTD, units=PSU, zone=None):
    return check("ctd", {"profiles": content}, zone, units)


def problem(report, code):
    return next(p for p in report["problems"] if p["code"] == code)


def test_a_clean_file_is_summarised():
    report = run()
    assert report["ok"] and not report["problems"]
    assert report["summary"] == {"casts": 2, "stations": 2, "depths": 3, "max_depth": 5.0, "with_coordinates": 0, "first": "2024-06-01", "last": "2024-06-02", "measurements": [
        {"name": "depth_m", "column": "depth_m", "unit": "m", "stated": True, "values": 3},
        {"name": "temperature", "column": "temperature_c", "unit": "°C", "stated": True, "values": 3},
        {"name": "salinity", "column": "salinity", "unit": "PSU", "stated": False, "values": 3, "options": ["PSU", "g/kg", "‰"]}]}
    assert report["sites"] == [["St1", 1], ["St2", 1]] and report["places"] == [None, None] and report["names"] == []


def test_the_template_passes_and_states_every_unit():
    templates = json.loads((Path(__file__).parents[1] / "frontend-v1/src/my-data-templates.json").read_text())
    report = check("ctd", {"profiles": templates["profiles"].encode()}, "Asia/Tokyo")
    assert report["ok"] and not report["problems"]
    measured = report["summary"]["measurements"]
    assert all(m["stated"] for m in measured) and {m["name"] for m in measured} == set(MEASUREMENTS) - {"oxygen_saturation", "sigma_t"}
    assert report["places"] == [[38.3, 141.5]]


def test_units_are_asked_for_never_guessed():
    report = run(units=None)
    assert not report["ok"] and problem(report, "needs_unit")["column"] == "salinity"
    assert "needs_unit" in codes(run(units={"salinity": "mg/L"}))
    # What the column's name says is not overruled by an earlier choice.
    kept = run(units={**PSU, "temperature": "K"})
    assert kept["ok"] and kept["summary"]["measurements"][1]["unit"] == "°C"


@pytest.mark.parametrize("alias, canonical", [(a, c) for a, c in CTD_ALIAS_MAP.items() if c not in ("ec", "ec25", "voltage", "orp", "par")])
def test_every_column_name_ocean_knows_is_read(alias, canonical):
    wanted = {"sample_id": "cast_id", "ctd_date": "date", "chl_a": "chlorophyll", "chl_flu": "chlorophyll", "do_mg_l": "oxygen"}.get(canonical, canonical)
    columns = {"cast_id": "C1", "station": "S", "date": "2024-06-01", "depth_m": "1", "turbidity_ntu": "1"}
    columns = {**{k: v for k, v in columns.items() if not (k == wanted or k.startswith(wanted))}, alias: {"cast_id": "C1", "date": "2024-06-01"}.get(wanted, "8")}
    report = check("ctd", {"profiles": (",".join(columns) + "\n" + ",".join(columns.values()) + "\n").encode()})
    assert not codes(report) & {"missing_column", "ignored_column", "unknown_unit"}
    if wanted not in ("cast_id", "date"):
        names = {m["name"] for m in report["summary"]["measurements"]}
        assert names & {wanted, "oxygen" if canonical == "do_percent" else wanted, "oxygen_saturation" if canonical == "do_percent" else wanted}


@pytest.mark.parametrize("name, measurement, unit", [
    ("Temp (°C)", "temperature", "°C"), ("水温(℃)", "temperature", "°C"), ("Temperature", "temperature", None), ("DO", "oxygen", None),
    ("DO (mg/L)", "oxygen", "mg/L"), ("DO_mgL", "oxygen", "mg/L"), ("溶存酸素 [ml/l]", "oxygen", "mL/L"), ("Oxygen [μmol/kg]", "oxygen", "µmol/kg"), ("oxygen_µmol_l", "oxygen", "µmol/L"),
    ("DO(%)", "oxygen_saturation", "%"), ("do_percent", "oxygen_saturation", "%"), ("Oxygen saturation", "oxygen_saturation", "%"), ("Chl-a [μg/l]", "chlorophyll", "µg/L"),
    ("Chl-Flu.(ppb)", "chlorophyll", "ppb"), ("濁度(FTU)", "turbidity", "FTU"), ("Density [kg/m^3]", "density", "kg/m³"), ("密度(kg/m³)", "density", "kg/m³"), ("sigmaT", "sigma_t", None),
    ("pH", "ph", ""), ("Depth (m)", "depth_m", "m"), ("水深", "depth_m", None), ("Temp (K)", "temperature", "?"), ("Depth [ft]", "depth_m", "?"),
])
def test_names_state_units(name, measurement, unit):
    found = _measured(name)
    assert (found[0], found[2]) == (measurement, unit)


def test_other_columns_are_not_mistaken_for_measurements():
    for name in ("EC25", "Pressure (dbar)", "photo", "domain", "Temp flag", "salinity_sd", "depth_bin", ""):
        assert _measured(name) is None


def test_two_oxygen_columns_are_told_apart():
    report = run(b"cast_id,station,date,depth_m,DO,DO_mgL\nC1,S,2024-06-01,1,98,8.1\n", {"oxygen_saturation": "%"})
    assert report["ok"] and {m["name"]: m["column"] for m in report["summary"]["measurements"]} == {"depth_m": "depth_m", "oxygen": "DO_mgL", "oxygen_saturation": "DO"}


@pytest.mark.parametrize("content, code", [
    (b"PK\x03\x04rest", "excel_file"), (HEAD, "no_rows"), (CTD.replace(b"station,", b"place_name,"), "missing_column"),
    (CTD.replace(b"depth_m", b"depth_ft"), "missing_column"), (CTD.replace(b"temperature_c,salinity", b"note,remark"), "no_measurements"),
    (CTD.replace(b",5,16.0", b",-5,16.0"), "negative_depth"), (CTD.replace(b",5,16.0", b",12000,16.0"), "too_deep"), (CTD.replace(b",5,16.0", b",x,16.0"), "bad_number"),
    (CTD.replace(b",5,16.0", b",,16.0"), "empty_value"), (CTD.replace(b",5,16.0", b",5,warm"), "bad_number"),
    (CTD.replace(b"C2", b"C1"), "cast_two_stations"), (CTD.replace(b"C2,St2", b"C1,St1"), "cast_two_dates"),
    (CTD.replace(b"2024-06-02", b"2999-06-02"), "future_date"), (CTD.replace(b"2024-06-02", b"2/6/24"), "bad_date"), (CTD.replace(b"2024-06-02", b"2024-06-02 09:00"), "needs_time_zone"),
    (CTD.replace(b"17.5", b"1750").replace(b"16.0", b"1600"), "unit_does_not_fit"),
])
def test_mistakes_are_named_and_block_saving(content, code):
    report = run(content)
    assert not report["ok"] and problem(report, code)["level"] == "error"


def test_what_instruments_write_only_warns():
    # As in OCEAN's own CTD files: a repeated depth, a marker for no value, empty cells.
    report = run(CTD + b"C2,St2,2024-06-02,2,99999,33.0\nC2,St2,2024-06-02,3,NaN,\n")
    assert report["ok"] and {p["code"]: p["count"] for p in report["problems"]} == {"duplicate_depth": 1, "impossible_value": 1}
    assert report["summary"]["measurements"][1]["values"] == 4
    assert codes(run(CTD.replace(b",33.1", b",").replace(b",33.4", b",").replace(b",33.0", b","))) == {"empty_column"}
    assert reading("-0.02", "chlorophyll", "µg/L") == -0.02 and reading("-999", "chlorophyll", "µg/L") is None


def test_days_are_as_written_and_a_cast_may_pass_midnight():
    rows = HEAD + b"C1,St1,2024-06-01 23:50,1,17.5,33.1\nC1,St1,2024-06-02 00:10,5,16.0,33.4\nC2,St1,2024-06-03 06:00,5,16.0,33.4\n"
    report = run(rows, zone="Asia/Tokyo")
    assert report["ok"] and (report["summary"]["first"], report["summary"]["last"]) == ("2024-06-01", "2024-06-03")
    assert [c["date"] for c in cast_list({"profiles": rows}, "Asia/Tokyo")[0]] == ["2024-06-01", "2024-06-03"]


def test_places_are_optional_and_checked():
    rows = b"cast_id,station,date,depth_m,temperature_c,lat,lon\n" + b"".join(b"C%d,St1,2024-06-01,%d,15,%s,141.5\n" % (i, d, lat) for i, lat in enumerate([b"38.3", b"38.4", b"39.9"]) for d in (1, 2))
    report = run(rows)
    assert report["ok"] and report["summary"]["with_coordinates"] == 3 and report["sites"] == [["St1", 3]] and report["places"] == [[38.4, 141.5]]
    assert problem(report, "far_from_site")["count"] == 1  # once for the cast, not for each depth
    assert "bad_coordinates" in codes(run(rows.replace(b"38.3,141.5", b"141.5,38.3")))


def test_a_profile_is_in_order_of_depth_and_bounded():
    rows = HEAD + b"C1,St1,2024-06-01,5,16.0,\nC1,St1,2024-06-01,1,99999,33.1\n"
    casts, by_cast = cast_list({"profiles": rows}, None)
    shown = profile(by_cast["C1"], run(rows)["summary"]["measurements"])
    assert shown == {"every": 1, "depth_values": [1.0, 5.0], "measurements": [{"name": "temperature", "unit": "°C", "values": [None, 16.0]}, {"name": "salinity", "unit": "PSU", "values": [33.1, None]}]}
    assert casts == [{"cast": "C1", "station": "St1", "date": "2024-06-01", "lat": None, "lon": None, "depths": 2, "max_depth": 5.0}]
    long = HEAD + b"".join(b"C1,St1,2024-06-01,%d,16,33\n" % i for i in range(MAX_POINTS * 2 + 1))
    shown = profile(cast_list({"profiles": long}, None)[1]["C1"], run(long)["summary"]["measurements"])
    assert shown["every"] == 3 and len(shown["depth_values"]) <= MAX_POINTS and shown["depth_values"][-1] == MAX_POINTS * 2


def draft(client, content=CTD, **claims):  # noqa: F811
    dataset = post(client, "create", {"name": "Casts", "kind": "ctd"}, **claims).json()["dataset"]["id"]
    assert upload(client, dataset, "profiles", content, **claims).status_code == 200
    return dataset


def ready(client, **claims):  # noqa: F811
    dataset = draft(client, **claims)
    post(client, "update", {"id": dataset, "units": PSU}, **claims)
    assert post(client, "update", {"id": dataset, "status": "ready"}, **claims).json()["dataset"]["status"] == "ready"
    return dataset


def test_adding_checking_saving_and_opening(client):  # noqa: F811
    client, _ = client
    dataset = draft(client)
    assert post(client, "update", {"id": dataset, "status": "ready"}).json()["error"]["code"] == "has_problems"
    assert post(client, "casts", {"id": dataset}).status_code == 404  # nothing uses a draft
    assert post(client, "update", {"id": dataset, "units": PSU}).json()["dataset"]["report"]["ok"]
    # Saving the details keeps the units, and a unit can be taken back.
    details = {"time_zone": None, "collected_by": "Me", "method": "", "notes": ""}
    kept = post(client, "update", {"id": dataset, "details": details}).json()["dataset"]
    assert kept["report"]["ok"] and kept["details"] == details
    assert not post(client, "update", {"id": dataset, "units": {"salinity": None}}).json()["dataset"]["report"]["ok"]
    post(client, "update", {"id": dataset, "units": PSU})
    saved = post(client, "update", {"id": dataset, "status": "ready"}).json()["dataset"]
    assert saved["kind"] == "ctd" and saved["names"] == [] and [f["role"] for f in saved["files"]] == ["profiles"]
    assert post(client, "update", {"id": dataset, "units": {"salinity": "g/kg"}}).json()["error"]["code"] == "not_a_draft"
    first = post(client, "casts", {"id": dataset}).json()
    assert [c["cast"] for c in first["casts"]] == ["C1", "C2"] and first["total"] == 2 and first["profile"]["cast"] == "C1"
    second = post(client, "casts", {"id": dataset, "key": first["casts"][1]["key"]}).json()["profile"]
    assert second["station"] == "St2" and second["measurements"][1] == {"name": "salinity", "unit": "PSU", "values": [33.0]}
    assert post(client, "casts", {"id": dataset, "key": "0" * 16}).status_code == 404
    assert post(client, "list").json()["datasets"][0]["summary"]["casts"] == 2
    assert post(client, "download", {"id": dataset, "role": "profiles"}).status_code == 200
    post(client, "update", {"id": dataset, "status": "off"})
    assert post(client, "casts", {"id": dataset}).status_code == 404
    assert post(client, "delete", {"id": dataset}).json() == {"deleted": True}


def test_only_the_owner_reaches_a_cast(client):  # noqa: F811
    client, _ = client
    dataset = ready(client)
    key = post(client, "casts", {"id": dataset}).json()["casts"][0]["key"]
    for body in ({"id": dataset}, {"id": dataset, "key": key}):
        assert post(client, "casts", body, **OTHER).status_code == 404
    for name, body in (("get", {}), ("update", {"units": PSU}), ("download", {"role": "profiles"}), ("replace", {"action": "check", "units": PSU})):
        assert post(client, name, {"id": dataset, **body}, **OTHER).status_code == 404
    assert post(client, "casts", {"id": dataset}, sub="subject-3", email="viewer@beta.invalid").status_code == 403


def test_a_new_file_is_checked_with_its_own_units(client):  # noqa: F811
    client, _ = client
    dataset = ready(client)
    new = CTD.replace(b"salinity", b"DO").replace(b"33.", b"8.")
    waiting = upload_new(client, dataset, "profiles", new).json()["dataset"]
    assert waiting["report"]["ok"] and not waiting["replacement"]["report"]["ok"]
    assert post(client, "replace", {"id": dataset, "action": "use"}).json()["error"]["code"] == "has_problems"
    chosen = post(client, "replace", {"id": dataset, "action": "check", "units": {"oxygen": "mg/L"}}).json()["dataset"]["replacement"]
    assert chosen["report"]["ok"] and [s["site"] for s in chosen["sites"]] == ["St1", "St2"]
    # Discarding them forgets the choice too.
    post(client, "replace", {"id": dataset, "action": "cancel"})
    assert not upload_new(client, dataset, "profiles", new).json()["dataset"]["replacement"]["report"]["ok"]
    post(client, "replace", {"id": dataset, "action": "check", "units": {"oxygen": "mg/L"}})
    used = post(client, "replace", {"id": dataset, "action": "use"}).json()["dataset"]
    assert used["version"] == 2 and used["replacement"] is None and used["report"]["ok"]
    assert post(client, "casts", {"id": dataset}).json()["profile"]["measurements"][1] == {"name": "oxygen", "unit": "mg/L", "values": [8.1, 8.4]}


def test_what_is_for_edna_ignores_and_refuses_ctd(client, monkeypatch):  # noqa: F811
    client, _ = client
    from api import user_data_routes
    from api.user_data_names import KnownNames
    monkeypatch.setattr(user_data_routes, "known_names", lambda: KnownNames([{"name": "Mugil cephalus", "rank": "species", "family": None}]))
    dataset = ready(client)
    casts = post(client, "casts", {"id": dataset}).json()["casts"]
    for body in ({"chat": True}, {"names": {"a": None}}):
        assert post(client, "update", {"id": dataset, **body}).status_code == 422
    assert post(client, "satellite", {"id": dataset, "on": True}).status_code == 404
    assert post(client, "site", {"id": dataset, "key": casts[0]["key"]}).status_code == 404
    assert post(client, "sites").json() == {"sites": []} and post(client, "taxon", {"name": "Mugil cephalus"}).json()["datasets"] == []
    # Beside an eDNA dataset, only that one is used.
    edna = ready_edna(client)
    assert {s["dataset"] for s in post(client, "sites").json()["sites"]} == {edna}
    assert [d["dataset"] for d in post(client, "taxon", {"name": "Mugil cephalus"}).json()["datasets"]] == [edna]
    assert post(client, "casts", {"id": edna}).status_code == 404
    assert post(client, "update", {"id": edna, "units": PSU}).status_code == 422
    assert upload(client, post(client, "create", {"name": "a", "kind": "ctd"}).json()["dataset"]["id"], "samples", CTD).status_code == 422


def test_chat_never_gets_a_ctd_dataset_even_if_its_switch_were_on(client):  # noqa: F811
    from sqlalchemy import text
    http, engine = client
    ready(http)
    with engine.begin() as connection:
        connection.execute(text("UPDATE user_dataset SET details_json = :d"), {"d": json.dumps({"chat": True})})
        owner = connection.scalar(text("SELECT user_id FROM user_dataset"))
    import uuid
    assert switched_on(http.app.state.chat_session_factory, uuid.UUID(str(owner))) == []


@pytest.mark.parametrize("units", [{"salinity": "K"}, {"colour": "PSU"}, {"salinity": 3}])
def test_unknown_units_are_refused(client, units):  # noqa: F811
    client, _ = client
    dataset = draft(client)
    assert post(client, "update", {"id": dataset, "units": units}).status_code == 422
