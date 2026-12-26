"""People choose which of their columns holds what, where OCEAN doesn't recognise it or reads it wrongly."""
from datetime import datetime, timezone

from api.user_data_casts import cast_list
from api.user_data_chat import casts, frames
from api.user_data_checks import check
from api.user_data_layouts import CHOICES
from api.user_data_sites import _read
from tests.test_user_data import client, named, post, ready, upload, upload_new  # noqa: F401  (fixture)
from tests.test_v1_host import independent  # noqa: F401  (fixture)

NOW = datetime(2026, 12, 1, tzinfo=timezone.utc)
SAMPLES = b"code,spot,when,sample\nS1,Bay,2024-06-01 10:00,first\nS2,Cape,2024-07-01 10:00,second\n"
RENAMED = SAMPLES.replace(b"S1", b"A1")  # the detections of the shared fixture name A1
DETECTIONS = b"code,fish,amount\nS1,Mugil cephalus,12\n"
CTD = b"id,place,day,down,T1,T2\nc1,Bay,2024-06-01,1,17.5,60\nc1,Bay,2024-06-01,2,17.1,61\n"
SAMPLE_COLUMNS = {"sample_id": "code", "site": "spot", "collected_at": "when"}
FISH_COLUMNS = {"sample_id": "code", "taxon": "fish", "reads": "amount"}
CTD_COLUMNS = {"cast_id": "id", "station": "place", "date": "day", "depth_m": "down", "temperature": "T1"}
UNITS = {"depth_m": "m", "temperature": "°C"}


def codes(report, level="error"):
    return {p["code"] for p in report["problems"] if p["level"] == level}


def edna(choices, samples=SAMPLES, detections=DETECTIONS):
    files = {"samples": samples, "detections": detections, CHOICES: choices}
    return check("edna", files, "Asia/Tokyo", now=NOW), files


def test_chosen_columns_are_read_everywhere_the_files_are():
    assert codes(edna({})[0]) >= {"missing_column"}
    report, files = edna({"samples": SAMPLE_COLUMNS, "detections": FISH_COLUMNS})
    assert report["ok"] and report["summary"]["samples"] == 2 and report["names"] == [["Mugil cephalus", 1]]
    assert report["columns"]["samples"]["read"] == SAMPLE_COLUMNS
    water, found = _read(files, "Asia/Tokyo")
    assert set(water) == {"S1", "S2"} and found[0]["taxon"] == "Mugil cephalus"
    assert {row["site"] for row in frames(files, "Asia/Tokyo", {}).samples.to_dict("records")} == {"Bay", "Cape"}


def test_chosen_ctd_columns_are_read_and_their_units_asked_for():
    files = {"profiles": CTD, CHOICES: {"profiles": CTD_COLUMNS}}
    asked = check("ctd", files, "Asia/Tokyo", now=NOW)
    assert codes(asked) == {"needs_unit"} and {p["column"] for p in asked["problems"] if p["code"] == "needs_unit"} == {"down", "T1"}
    report = check("ctd", files, "Asia/Tokyo", UNITS, now=NOW)
    assert report["ok"] and report["summary"]["max_depth"] == 2
    found, rows = cast_list(files, "Asia/Tokyo")
    assert [c["station"] for c in found] == ["Bay"] and rows["c1"][0]["temperature"] == "17.5"
    assert casts(files, "Asia/Tokyo", report["summary"]["measurements"])


def test_a_choice_comes_before_a_usual_name_and_can_leave_a_column_out():
    content = b"cast_id,station,date,depth_m,temperature (degC),raw,DO (mg/L)\nc1,Bay,2024-06-01,1,99,17,8\n"
    read = lambda chosen: check("ctd", {"profiles": content, CHOICES: {"profiles": chosen}}, "UTC", UNITS, now=NOW)  # noqa: E731
    assert read({})["columns"]["profiles"]["read"]["temperature"] == "temperature (degC)"
    chosen = read({"temperature": "raw", "oxygen": ""})
    assert chosen["columns"]["profiles"]["read"]["temperature"] == "raw" and "oxygen" not in chosen["columns"]["profiles"]["read"]
    assert {p["column"] for p in chosen["problems"] if p["code"] == "ignored_column"} == {"temperature (degC)", "DO (mg/L)"}
    # A column read as one thing can't be read as another too.
    taken = read({"station": "cast_id"})
    assert "missing_column" in codes(taken) and taken["columns"]["profiles"]["read"]["station"] == "cast_id"
    # A unit written in the name of a chosen column counts only where it fits.
    units = {m["name"]: m["unit"] for m in read({"oxygen_saturation": "DO (mg/L)"})["summary"]["measurements"]}
    assert units["oxygen_saturation"] is None


def test_a_chosen_column_that_is_gone_is_said_and_names_count_again():
    report, _ = edna({"samples": {"site": "spot"}}, samples=b"sample_id,site,collected_at\nS1,Bay,2024-06-01\n",
                     detections=b"sample_id,taxon,reads\nS1,Mugil cephalus,2\n")
    assert report["ok"] and "chosen_column_gone" in codes(report, "warning") and report["columns"]["samples"]["read"]["site"] == "site"


def test_tables_with_a_column_per_sample_or_species_offer_no_choice():
    header = ",".join(["taxon", *(f"S{i}" for i in range(80))])
    report, _ = edna({}, detections=f"{header}\nMugil cephalus,{','.join('1' * 80)}\n".encode())
    assert "detections" not in report["columns"]


def change(client, dataset, columns, **more):  # noqa: F811
    return post(client, "update", {"id": dataset, "columns": columns, **more})


def test_choices_are_kept_changed_and_undone_on_a_draft(client):  # noqa: F811
    client, _ = client
    dataset = post(client, "create", {"name": "Casts", "kind": "ctd"}).json()["dataset"]["id"]
    post(client, "update", {"id": dataset, "details": {"time_zone": "Asia/Tokyo"}})
    assert not upload(client, dataset, "profiles", CTD).json()["dataset"]["columns_chosen"]
    for target, name in CTD_COLUMNS.items():  # one at a time, as on the page
        answer = change(client, dataset, {"profiles": {target: name}})
        assert answer.status_code == 200, answer.text
    first = post(client, "update", {"id": dataset, "units": UNITS}).json()["dataset"]
    assert first["report"]["ok"] and first["columns_chosen"] and "columns" not in first["details"]
    # Another column for the temperature: its unit is asked for again, the depth's stays.
    other = change(client, dataset, {"profiles": {"temperature": "T2"}}).json()["dataset"]
    assert {m["name"]: m["unit"] for m in other["report"]["summary"]["measurements"]} == {"depth_m": "m", "temperature": None}
    assert other["token"] != first["token"]
    assert post(client, "update", {"id": dataset, "status": "ready", "token": first["token"]}).status_code == 409
    # The time zone and the details leave the choices alone.
    post(client, "update", {"id": dataset, "details": {"time_zone": "UTC", "notes": "x"}})
    # A column moved to another measurement leaves the first.
    moved = change(client, dataset, {"profiles": {"salinity": "T2"}}).json()["dataset"]["report"]["columns"]["profiles"]["read"]
    assert moved["salinity"] == "T2" and "temperature" not in moved and moved["cast_id"] == "id"
    undone = change(client, dataset, {"profiles": dict.fromkeys(undone_fields(first), None)}).json()["dataset"]
    assert not undone["columns_chosen"] and "missing_column" in codes(undone["report"])


def undone_fields(dataset):
    return dataset["report"]["columns"]["profiles"]["fields"]


def test_a_saved_dataset_changes_its_columns_only_with_its_files(named):  # noqa: F811
    client, _ = named  # noqa: F811
    dataset = ready(client)
    assert change(client, dataset, {"samples": {"site": "sample_id"}}).status_code == 409
    waiting = upload_new(client, dataset, "samples", RENAMED).json()["dataset"]["replacement"]
    assert not waiting["report"]["ok"] and waiting["report"]["columns"]["samples"]["names"] == ["code", "spot", "when", "sample"]
    checked = post(client, "replace", {"id": dataset, "action": "check", "time_zone": "Asia/Tokyo", "columns": {"samples": SAMPLE_COLUMNS}}).json()["dataset"]
    assert checked["replacement"]["report"]["ok"] and not checked["columns_chosen"] and checked["replacement"]["columns_chosen"]
    assert checked["report"]["columns"]["samples"]["read"]["site"] == "site"  # the saved files are read as before
    used = post(client, "replace", {"id": dataset, "action": "use", "token": checked["replacement"]["token"]}).json()["dataset"]
    assert used["columns_chosen"] and used["replacement"] is None and used["report"]["columns"]["samples"]["read"] == SAMPLE_COLUMNS
    sites = post(client, "sites").json()["sites"]
    assert {site["site"] for site in sites} == {"Bay", "Cape"}
    assert post(client, "site", {"id": dataset, "key": sites[0]["key"]}).status_code == 200
    # Dropped files take their choices with them.
    upload_new(client, dataset, "samples", RENAMED)
    post(client, "replace", {"id": dataset, "action": "check", "columns": {"samples": {"site": "sample"}}})
    dropped = post(client, "replace", {"id": dataset, "action": "cancel"}).json()["dataset"]
    assert dropped["report"]["columns"]["samples"]["read"] == SAMPLE_COLUMNS
    assert upload_new(client, dataset, "samples", RENAMED).json()["dataset"]["replacement"]["report"]["columns"]["samples"]["read"] == SAMPLE_COLUMNS


def test_choices_a_new_file_has_no_use_for_go_when_it_is_used(named):  # noqa: F811
    client, _ = named  # noqa: F811
    dataset = ready(client)
    upload_new(client, dataset, "samples", RENAMED)
    upload_new(client, dataset, "detections", DETECTIONS.replace(b"S1", b"A1"))
    post(client, "replace", {"id": dataset, "action": "check", "time_zone": "Asia/Tokyo", "columns": {"samples": SAMPLE_COLUMNS, "detections": FISH_COLUMNS}})
    assert post(client, "replace", {"id": dataset, "action": "use"}).json()["dataset"]["columns_chosen"] == ["detections", "samples"]
    waiting = upload_new(client, dataset, "samples", b"sample_id,site,collected_at\nA1,Bay,2024-06-01 10:00\n").json()["dataset"]["replacement"]
    assert waiting["report"]["ok"] and "chosen_column_gone" in codes(waiting["report"], "warning")
    used = post(client, "replace", {"id": dataset, "action": "use", "token": waiting["token"]}).json()["dataset"]
    assert used["columns_chosen"] == ["detections"] and "chosen_column_gone" not in codes(used["report"], "warning")
    assert used["report"]["columns"]["detections"]["read"] == FISH_COLUMNS


def test_choices_that_make_no_sense_are_refused(client):  # noqa: F811
    client, _ = client
    dataset = post(client, "create", {"name": "Bay", "kind": "edna"}).json()["dataset"]["id"]
    for columns in ({"profiles": {"station": "a"}}, {"samples": {"unknown": "a"}}, {"other": {}}, {"samples": {"site": "a", "lat": "a"}},
                    {"samples": {"site": "a" * 201}}, {"detections": {"variant": "a"}}):
        assert change(client, dataset, columns).status_code == 422, columns
