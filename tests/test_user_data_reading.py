"""Files that were misread, refused or read without a word: columns that are no species, CTD exports, times with their own zone, loggers. All data is invented."""
from datetime import datetime, timedelta, timezone
import json

import pytest

from api.user_data_casts import cast_list, profile
from api.user_data_chat import casts as chat_casts
from api.user_data_checks import check, own_zone
from api.user_data_layouts import CHOICES, _measured, _sea_bird, station_in
from api.user_data_loggers import _zone
from api.user_data_sites import _read
from tests.test_user_data import client, codes, named, post, upload, upload_new  # noqa: F401  (fixtures)
from tests.test_v1_host import independent  # noqa: F401  (fixture)

NOW = datetime(2030, 1, 1, tzinfo=timezone.utc)
SAMPLES = b"sample_id,site,collected_at\nA1,Bay,2024-06-01 10:00\nA2,Bay,2024-06-02 10:00\n"
MATRIX = b"sample_id,Mugil cephalus,DNA_ng_ul,Pagrus major\nA1,5,12,0\nA2,0,9,3\n"
HEAD = "cast_id,station,date,depth_m,temperature_c\n"


def problem(report, code):
    return next(p for p in report["problems"] if p["code"] == code)


def edna(detections=MATRIX, samples=SAMPLES, zone="Asia/Tokyo", **left):
    files = {"samples": samples, "detections": detections, CHOICES: {"detections": {"not:" + name: "" for name in left.get("left", ())}}}
    return check("edna", files, zone, now=NOW), files


def ctd(rows, head=HEAD, zone="Asia/Tokyo", units=None, **chosen):
    files = {"profiles": (head + rows).encode(), CHOICES: {"profiles": chosen}}
    return check("ctd", files, zone, units, now=NOW), files


def logger(content, zone="Asia/Tokyo", unit=None, **chosen):
    return check("logger", {"temperatures": content.encode(), CHOICES: {"temperatures": chosen}}, zone, {"temperature": unit} if unit else None, now=NOW)


# -- columns that are no species ----------------------------------------------

def test_a_column_that_is_no_species_can_be_unticked():
    before, _ = edna()
    assert before["summary"]["taxa"] == 3 and problem(before, "maybe_not_species")["column"] == "DNA_ng_ul"
    assert before["columns"]["detections"]["species"] == {"names": ["Mugil cephalus", "DNA_ng_ul", "Pagrus major"], "left_out": [], "more": 0}
    report, files = edna(left=["DNA_ng_ul"])
    assert report["ok"] and report["summary"]["taxa"] == 2 and "maybe_not_species" not in codes(report) and "ignored_column" not in codes(report)
    assert problem(report, "not_species")["count"] == 1 and report["columns"]["detections"]["species"]["left_out"] == ["DNA_ng_ul"]
    assert {record["taxon"] for record in _read(files, "Asia/Tokyo")[1]} == {"Mugil cephalus", "Pagrus major"}
    # A sample without fish has none, however much DNA was measured.
    assert edna(MATRIX.replace(b"A2,0,9,3", b"A2,0,9,0"), left=["DNA_ng_ul"])[0]["summary"]["samples_without_detections"] == 1


def test_all_columns_can_not_be_left_out_and_a_name_the_file_lacks_does_no_harm():
    report, _ = edna(left=["Mugil cephalus", "DNA_ng_ul", "Pagrus major"])
    assert not report["ok"] and codes(report) >= {"no_species_left"} and len(report["columns"]["detections"]["species"]["left_out"]) == 3
    report, _ = edna(left=["Salinity"])
    assert report["ok"] and report["summary"]["taxa"] == 3 and "not_species" not in codes(report)


def test_with_very_many_species_the_doubtful_columns_are_listed_first():
    names = [f"Genus{chr(97 + i % 26)}{chr(97 + i // 26)} species" for i in range(600)]
    names[400], names[590] = "DNA_ng_ul", "Turb NTU 2"
    table = ("sample_id," + ",".join(names) + "\nA1" + ",1" * 600 + "\nA2" + ",2" * 600 + "\n").encode()
    report, _ = edna(table, left=[names[590]])
    listed = report["columns"]["detections"]
    assert {"DNA_ng_ul", "Turb NTU 2"} <= set(listed["species"]["names"]) and len(listed["species"]["names"]) + listed["species"]["more"] == 600 and listed["species"]["more"]
    assert not listed["names"] and report["summary"]["taxa"] == 599 and len(json.dumps(report)) < 200_000


def test_an_unticked_column_stays_so_when_the_file_is_replaced(named):  # noqa: F811
    client, _ = named  # noqa: F811
    dataset = post(client, "create", {"name": "Bay", "kind": "edna"}).json()["dataset"]["id"]
    post(client, "update", {"id": dataset, "details": {"time_zone": "Asia/Tokyo"}})
    upload(client, dataset, "samples", SAMPLES)
    upload(client, dataset, "detections", MATRIX)
    change = {"detections": {"not:DNA_ng_ul": ""}}
    first = post(client, "update", {"id": dataset, "columns": change}).json()["dataset"]
    assert first["summary"]["taxa"] == 2 and first["columns_chosen"] == ["detections"]
    back = post(client, "update", {"id": dataset, "columns": {"detections": {"not:DNA_ng_ul": None}}}).json()["dataset"]
    assert back["summary"]["taxa"] == 3 and not back["columns_chosen"] and back["token"] != first["token"]
    token = post(client, "update", {"id": dataset, "columns": change}).json()["dataset"]["token"]
    assert post(client, "update", {"id": dataset, "status": "ready", "token": token}).status_code == 200
    waiting = upload_new(client, dataset, "detections", MATRIX.replace(b"A1,5", b"A1,7")).json()["dataset"]["replacement"]
    assert waiting["report"]["summary"]["taxa"] == 2
    used = post(client, "replace", {"id": dataset, "action": "use", "token": waiting["token"]}).json()["dataset"]
    assert used["summary"]["taxa"] == 2 and used["columns_chosen"] == ["detections"] and used["report"]["columns"]["detections"]["species"]["left_out"] == ["DNA_ng_ul"]
    # A new file without that column has no use for the choice.
    upload_new(client, dataset, "detections", MATRIX.replace(b"DNA_ng_ul", b"Sebastes inermis"))
    used = post(client, "replace", {"id": dataset, "action": "use"}).json()["dataset"]
    assert used["summary"]["taxa"] == 3 and not used["columns_chosen"]


@pytest.mark.parametrize("columns", [{"detections": {"not:": ""}}, {"detections": {"not:a": "b"}}, {"detections": {"not:" + "a" * 201: ""}}, {"samples": {"not:a": ""}},
                                     {"detections": {f"not:{i}" + "a" * 190: "" for i in range(30)}}])
def test_senseless_or_endless_lists_of_columns_are_refused(client, columns):  # noqa: F811
    client, _ = client
    dataset = post(client, "create", {"name": "Bay", "kind": "edna"}).json()["dataset"]["id"]
    assert post(client, "update", {"id": dataset, "columns": columns}).status_code == 422


# -- CTD files ----------------------------------------------------------------

def test_a_depth_just_above_the_surface_is_the_surface_and_said():
    report, files = ctd("c,S,2024-06-01,-0.05,16\nc,S,2024-06-01,-0.02,16\nc,S,2024-06-01,1,15\n")
    assert report["ok"] and codes(report) == {"above_surface"} and problem(report, "above_surface")["examples"][0] == {"row": 2, "value": "-0.05"}
    casts, rows = cast_list(files, "Asia/Tokyo")
    assert profile(rows["c"], report["summary"]["measurements"])["depth_values"] == [0, 0, 1] and casts[0]["max_depth"] == 1
    assert list(chat_casts(files, "Asia/Tokyo", report["summary"]["measurements"]).rows.depth) == [0, 0, 1]


@pytest.mark.parametrize("rows", ["c,S,2024-06-01,-0.5,16\nc,S,2024-06-01,1,15\n", "c,S,2024-06-01,-0.1,16\nc,S,2024-06-01,-1,15\n",
                                  "c,S,2024-06-01,-0.1,16\nc,S,2024-06-01,-0.2,15\n"])  # in the air, or depths written as heights
def test_other_negative_depths_are_still_refused(rows):
    report, _ = ctd(rows)
    assert not report["ok"] and "negative_depth" in codes(report) and "above_surface" not in codes(report)


@pytest.mark.parametrize("line, units", [(",,,m,degC,mg/L", ("m", "°C", "mg/L")), ("-,-,yyyy-mm-dd,(m),(°C),[ml/l]", ("m", "°C", "mL/L")), ("単位,,,m,度,%", ("m", "°C", "%"))])
def test_a_line_of_units_gives_the_units(line, units):
    report, files = ctd(line + "\nc,S,2024-06-01,1,16,7\n", "cast_id,station,date,depth,temp,DO\n")
    assert report["ok"] and problem(report, "unit_line")["examples"][0]["row"] == 2 and report["summary"]["depths"] == 1
    assert tuple(m["unit"] for m in report["summary"]["measurements"]) == units and all(m["stated"] for m in report["summary"]["measurements"])
    assert len(cast_list(files, "Asia/Tokyo")[1]["c"]) == 1


def test_a_line_of_units_never_hides_a_doubt_or_a_row():
    # The name says one unit and the line another: it is asked for.
    report, _ = ctd(",,,m,degC,mL/L\nc,S,2024-06-01,1,16,7\n", "cast_id,station,date,depth_m,temperature_c,DO (mg/L)\n")
    assert problem(report, "needs_unit")["column"] == "DO (mg/L)"
    # A unit OCEAN doesn't know leaves the column out, as in a name.
    report, _ = ctd(",,,m,K\nc,S,2024-06-01,1,289\n", "cast_id,station,date,depth,temp\n")
    assert problem(report, "unknown_unit")["column"] == "temp"
    # A person's own column has its unit there too.
    report, _ = ctd(",,,m,degC\nc,S,2024-06-01,1,16\n", "cast_id,station,date,depth,T1\n", temperature="T1")
    assert report["ok"] and report["summary"]["measurements"][1]["unit"] == "°C"
    # Rows of data, however poor, are never taken for units.
    for row in ("c,S,2024-06-01,m,degC\n", ",,,1,degC\n", ",S,,m,degC\n", ",,JST,m,degC\n", ",,,,\n,,,x,y\n"):
        assert "unit_line" not in codes(ctd(row + "c,S,2024-06-01,1,16\n")[0]), row


@pytest.mark.parametrize("name, found", [
    ("Temperature [ITS-90, deg C]", ("temperature", "°C")), ("Depth [salt water, m]", ("depth_m", "m")), ("Salinity, Practical [PSU]", ("salinity", "PSU")), ("Oxygen, SBE 43 [mg/l]", ("oxygen", "mg/L")),
    ("Oxygen, SBE 43 [mg/l], WS = 2", ("oxygen", "mg/L")), ("Oxygen, SBE 43 [% saturation]", ("oxygen_saturation", "%")), ("Oxygen, SBE 43 [umol/kg]", ("oxygen", "µmol/kg")),
    ("Density [density, kg/m^3]", ("density", "kg/m³")), ("Density [sigma-t, kg/m^3 ]", ("sigma_t", "kg/m³")), ("Turbidity, WET Labs ECO [NTU]", ("turbidity", "NTU")),
    ("T090C", ("temperature", "°C")), ("depSM", ("depth_m", "m")), ("Sal00", ("salinity", "PSU")), ("Sbeox0Mg/L", ("oxygen", "mg/L")),
    # Another sensor, quantity or unit.
    ("Temperature, 2 [ITS-90, deg C]", None), ("Temperature Difference, 2 - 1 [ITS-90, deg C]", None), ("Potential Temperature [ITS-90, deg C]", None), ("Temperature [ITS-90, deg F]", None),
    ("Density [sigma-theta, kg/m^3]", None), ("Oxygen Saturation, Garcia & Gordon [mg/l]", None), ("Oxygen, SBE 43 [V]", None), ("Oxygen, 2 [mg/l]", None), ("Pressure, Digiquartz [db]", None),
    ("Fluorescence, WET Labs CDOM [mg/m^3]", None), ("Depth [salt water, ft]", None), ("T190C", None), ("Temperature [", None)])
def test_sea_birds_names_are_read_where_they_leave_no_doubt(name, found):
    assert _sea_bird(name) == found


def test_a_sea_bird_table_is_read_and_a_usual_name_comes_first():
    head = 'cast_id,station,date,"Depth [salt water, m]","Temperature [ITS-90, deg C]","Temperature, 2 [ITS-90, deg C]","Salinity, Practical [PSU]"'
    report, files = ctd("c,S,2024-06-01,1,16.5,16.4,33\n", head + "\n")
    assert report["ok"] and {m["name"]: m["unit"] for m in report["summary"]["measurements"]} == {"depth_m": "m", "temperature": "°C", "salinity": "PSU"}
    assert cast_list(files, "Asia/Tokyo")[1]["c"][0]["temperature"] == "16.5" and problem(report, "ignored_column")["column"].startswith("Temperature, 2")
    both, _ = ctd("c,S,2024-06-01,1,16,20,7,8\n", HEAD.strip() + ',"Temperature [ITS-90, deg C]",DO,"Oxygen, SBE 43 [mg/l]"\n', units={"oxygen": "mL/L"})
    assert both["ok"] and {m["name"]: m["column"] for m in both["summary"]["measurements"]} == {"depth_m": "depth_m", "temperature": "temperature_c", "oxygen": "DO"}
    assert codes(both) == {"unknown_unit", "ignored_column"}  # as before


@pytest.mark.parametrize("values", [("33", "n.d."), ("'0.1", "33"), ('"33,1"', "33"), ("33", "#REF!"), ("9e9", "8e9")])
def test_a_sea_bird_column_that_is_not_clean_never_stops_a_file(values):
    rows = [f"c,S,2024-06-01,{depth},16,{value}\n" for depth, value in enumerate(values)]
    report, files = ctd("".join(rows), HEAD.strip() + ",sal00\n")
    assert report["ok"] and codes(report) == {"column_left_out"} and problem(report, "column_left_out")["column"] == "sal00"
    assert [m["name"] for m in report["summary"]["measurements"]] == ["depth_m", "temperature"] and "salinity" not in cast_list(files, "Asia/Tokyo")[1]["c"][0]
    # Nothing else is measured: that is refused, as before.
    assert "no_measurements" in codes(ctd("".join(rows).replace(",16,", ","), "cast_id,station,date,depth_m,sal00\n")[0])


def test_a_unit_chosen_for_a_sea_bird_column_stays():
    report, _ = ctd("c,S,2024-06-01,1,16,7\n", HEAD.strip() + ",sbeox0Mg/L\n", units={"oxygen": "mL/L"}, oxygen="sbeox0Mg/L")
    assert report["summary"]["measurements"][-1]["unit"] == "mL/L"


REMARK = 'c,S,2024-06-01,1,16,"calm, clear\nno wind, low tide, no rain, few boats, fine, warm"\nc,S,2024-06-01,2,15,\n'


def test_a_closed_remark_may_have_as_many_commas_as_the_table():
    report, _ = ctd(REMARK, HEAD.strip() + ",remarks\n")
    assert report["ok"] and report["summary"]["depths"] == 2 and codes(report) == {"remark_like_row"}


@pytest.mark.parametrize("line", ["A2,Pagrus major,1e3,y", "A2,Pagrus major,.5,y", "A2,Pagrus major,1.2E+03,y", "A2,Pagrus major,x,y", "Bay,Pagrus major,,y", "Bay, Pagrus major, , y", "Bay,Pagrus major,few,yes", "A2, Pagrus major, few, yes"])
def test_a_line_in_a_remark_that_may_be_a_row_is_refused(line):
    for head, row in (("sample_id,taxon,reads,note\n", "A1,Mugil cephalus,5"), ("sample_id,Mugil cephalus,Pagrus major,note\n", "A1,5,3")):
        assert "open_quote" in codes(edna((head + row + ',"x\n' + line + '"\n').encode())[0])
    # In a table with a space after its own commas, words alone may be a row too.
    assert "open_quote" in codes(edna(b'sample_id, taxon, reads, note\nA1, Mugil cephalus, 5,"x\nwind, rain, no boats, calm"\n')[0])


@pytest.mark.parametrize("rows", ['c,S,2024-06-01,1,16,"5 m net\nc,S,2024-06-01,2,15,\nc,S,2024-06-01,3,14,calm"\n', 'c,"S,2024-06-01,1,16,\nd,T,2024-06-01,2,15,\ne,U",2024-06-01,3,14,\n'])
def test_rows_between_two_stray_quotation_marks_are_still_missed(rows):
    report, _ = ctd(rows, HEAD.strip() + ",remarks\n")
    assert codes(report) >= {"open_quote"}


# -- times and casts ----------------------------------------------------------

@pytest.mark.parametrize("text, minutes", [("2024-06-01T08:00+09:00", 540), ("2024-06-01 08:00:30.5 -0330", -210), ("2024-06-01T08:00Z", 0), ("2024年6月1日 8時00分+09:00", 540), ("2024-06-01 08:00", None), ("2024-06-01", None), ("20240601", None)])
def test_the_zone_a_time_states(text, minutes):
    assert own_zone(text) == minutes


def test_a_cast_with_its_own_offset_keeps_its_day():
    report, files = ctd("c,S,2024-06-01T08:00+09:00,1,16\n", zone=None)
    assert report["ok"] and report["summary"]["first"] == report["summary"]["last"] == "2024-06-01" and cast_list(files, None)[0][0]["date"] == "2024-06-01"
    assert problem(report, "zone_in_times")["to"] == "UTC+09:00"
    # A chosen zone still says which day it is.
    report, files = ctd("c,S,2024-06-01T08:00+09:00,1,16\n", zone="UTC")
    assert report["summary"]["first"] == "2024-05-31" == cast_list(files, "UTC")[0][0]["date"] and "zone_in_times" not in codes(report)


def test_for_samples_the_days_in_utc_are_said():
    report, _ = edna(samples=SAMPLES.replace(b" 10:00", b"T08:00+09:00"), zone=None)
    assert report["summary"]["first"] == "2024-05-31" and problem(report, "zone_in_times")["to"] == "UTC+09:00"
    assert "zone_in_times" not in codes(edna()[0])


TIMES = "date,cast_id,depth_m,temperature_c\n2024-06-01,20240601-0930,1,16\n2024-06-01,20240601-1415,1,15\n"


def test_a_cast_name_with_a_time_and_no_date_column_is_only_missing_the_date():
    assert codes(ctd("20240601-0930,1,16\n", "cast_id,depth_m,temperature_c\n")[0]) >= {"missing_column"}


def test_a_number_like_a_time_can_still_be_a_station():
    assert ctd(TIMES, "")[0]["columns"]["profiles"]["made"]["example"] == ["20240601-0930", "0930"]


def test_a_time_of_day_is_not_offered_as_a_station():
    report, _ = ctd(TIMES.replace("01,20240601-0930", "01 09:30,20240601-0930").replace("01,20240601-1415", "01 14:15,20240601-1415"), "")
    assert "made" not in report["columns"]["profiles"]
    # Chosen before, it stays, and is pointed out.
    chosen, _ = ctd(TIMES, "", station="=cast_id")
    assert chosen["ok"] and problem(chosen, "station_like_time")["examples"][0]["value"] == "0930"
    # Numbers that can't all be times are stations.
    report, _ = ctd(TIMES.replace("0930", "0961"), "")
    assert report["columns"]["profiles"]["made"]["example"] == ["20240601-0961", "0961"] and station_in("20240601-0930") == "0930"


def test_a_made_cast_that_passes_midnight_is_pointed_out():
    rows = "S,2024-06-01 23:50,1,16\nS,2024-06-01 23:58,20,15\nS,2024-06-02 00:03,30,14\nT,2024-06-01 12:00,1,16\nT,2024-06-02 12:00,1,16\n"
    report, _ = ctd(rows, "station,date,depth_m,temperature_c\n", cast_id="=station+date")
    assert report["ok"] and report["summary"]["casts"] == 4
    found = problem(report, "cast_over_midnight")
    assert found["count"] == 1 and found["examples"] == [{"row": 4, "value": "S 2024-06-01, S 2024-06-02"}]
    dates = ctd("S,2024-06-01,1,16\nS,2024-06-02,1,16\n", "station,date,depth_m,temperature_c\n", cast_id="=station+date")[0]
    assert "cast_over_midnight" not in codes(dates)


def test_a_tab_that_changes_a_unit_leaves_the_time_zone_alone(client):  # noqa: F811
    client, _ = client
    dataset = post(client, "create", {"name": "Casts", "kind": "ctd"}).json()["dataset"]["id"]
    content = b"cast_id,station,date,depth_m,salinity\nc,S,2024-06-01 08:00,1,33\n"
    upload(client, dataset, "profiles", content)
    post(client, "update", {"id": dataset, "details": {"time_zone": "Asia/Tokyo"}, "units": {"salinity": "PSU"}})
    assert post(client, "update", {"id": dataset, "status": "ready"}).status_code == 200
    upload_new(client, dataset, "profiles", content.replace(b",33", b",32"))
    zone = lambda **change: post(client, "replace", {"id": dataset, "action": "check", **change}).json()["dataset"]["replacement"]["time_zone"]  # noqa: E731
    assert zone(units={"salinity": "‰"}) == "Asia/Tokyo"  # nothing said about the zone
    assert zone(time_zone="UTC") == "UTC"
    assert zone(units={"salinity": "PSU"}) == "UTC" and zone(columns={"profiles": {"lat": ""}}) == "UTC"
    assert zone(time_zone=None) is None
    post(client, "replace", {"id": dataset, "action": "cancel"})
    assert upload_new(client, dataset, "profiles", content).json()["dataset"]["replacement"]["time_zone"] == "Asia/Tokyo"


# -- loggers ------------------------------------------------------------------

def test_two_unknown_names_with_a_unit_of_temperature_are_asked_about():
    report = logger("site,time,Air (°C),Water (°C)\nBay,2024-06-01 10:00,20,15\n")
    assert codes(report) == {"which_temperature"} and problem(report, "which_temperature")["to"] == "“Air (°C)”, “Water (°C)”"
    chosen = logger("site,time,Air (°C),Water (°C)\nBay,2024-06-01 10:00,20,15\n", temperature="Water (°C)")
    assert chosen["ok"] and chosen["summary"]["mean"] == 15
    assert "missing_column" in codes(logger("site,time,Water (°C)\nBay,2024-06-01 10:00,15\n"))  # one alone is left to the person, as before


@pytest.mark.parametrize("name", ["T_F", "温度F", "Temp in F", "Temp Water F", "Temp, oF", "Temp (F, mean)", "t_f", "水温（カ氏）"])
def test_a_name_that_may_say_fahrenheit_is_asked_about_and_celsius_pointed_out(name):
    content = f'site,time,"{name}"\nBay,2024-01-01 10:00,34\n'
    assert "needs_unit" in codes(logger(content, temperature=name))
    celsius, fahrenheit = (logger(content, unit=unit, temperature=name) for unit in ("°C", "°F"))
    assert celsius["ok"] and problem(celsius, "maybe_fahrenheit")["column"] == name and celsius["summary"]["mean"] == 34
    assert fahrenheit["ok"] and "maybe_fahrenheit" not in codes(fahrenheit) and fahrenheit["summary"]["mean"] == 1.11


@pytest.mark.parametrize("name", ["temp", "T1", "Temp_C (F1)", "Fjord", "Water off", "Surf"])
def test_other_names_say_nothing_of_fahrenheit(name):
    assert "maybe_fahrenheit" not in codes(logger(f'site,time,"{name}"\nBay,2024-01-01 10:00,14\n', unit="°C", temperature=name))


@pytest.mark.parametrize("name", ["Local time, UTC available", "Time (EST)", "Time (KST)", "time_est", "Tokyo time", "Japan Standard Time", "Time (Asia/Tokyo)", "東京時間", "日時（協定世界時）"])
def test_a_zone_that_is_named_but_not_read_is_pointed_out(name):
    assert _zone(name)[1:] == (None, True)
    report = logger(f'site,"{name}",temperature_c\nBay,2024-06-01 10:00,15\n', time=name)
    assert report["ok"] and problem(report, "zone_unclear")["column"] == name and report["summary"]["zone"] == "UTC+09:00"
    assert "needs_time_zone" in codes(logger(f'site,"{name}",temperature_c\nBay,2024-06-01 10:00,15\n', None, time=name))


@pytest.mark.parametrize("name, zone", [("Local time (UTC+9)", 540), ("Local time (JST)", 540), ("Tokyo time (JST)", 540), ("Time EST (UTC-5)", -300), ("datetime", None), ("Local time", None), ("Estimated time", None), ("datetime_local", None), ("latest_time", None), ("timestamp", None)])
def test_names_of_times_that_leave_no_doubt_need_no_remark(name, zone):
    assert _zone(name)[1:] == (zone, False)


@pytest.mark.parametrize("name, zone", [("Date Time JST (Asia/Tokyo)", 540), ("Time (JST; Asia/Tokyo)", 540), ("JST (KST)", 540), ("Time (UTC, not EST)", 0), ("Time (UTC) - not local", 0), ("Time (not local), UTC available", 0), ("Time (not local time), UTC also available", 0)])
def test_a_zone_that_is_said_twice_or_not_meant_leaves_no_doubt(name, zone):
    assert _zone(name)[1:] == (zone, False)


@pytest.mark.parametrize("name, zone", [("Local time (UTC)", "UTC"), ("Time (UTC, IST)", "UTC"), ("Time, UTC (EST shown)", "UTC"), ("Time JST (EST shown)", "UTC+09:00"), ("Time UTC, also local", "UTC")])
def test_a_stated_zone_beside_another_stays_and_is_pointed_out(name, zone):
    content = f'site,"{name}",temperature_c\nBay,2024-06-01 10:00,15\n'
    for chosen in (None, "Asia/Tokyo", "UTC"):
        report = logger(content, chosen, time=name)
        assert report["ok"] and problem(report, "zone_from_name")["to"] == zone == problem(report, "another_zone")["to"] and "zone_unclear" not in codes(report)


def visits(*days):
    return "site,time,temperature_c\n" + "".join(f"Bay,{day}/24 10:00,9\n" for day in days)


def test_a_few_dates_that_settle_the_order_of_all_others_are_pointed_out():
    odd = visits("01/05", "02/05", "03/05", "04/05", "05/05", "06/05", "13/05", "14/05")  # monthly as month/day, and two mistyped
    report = logger(odd)
    assert report["ok"] and report["summary"]["last"] == "2024-05-14" and problem(report, "few_dates_settle")["to"] == "day/month/year"
    assert problem(report, "few_dates_settle")["count"] == 2 and problem(report, "few_dates_settle")["examples"][0]["row"] == 8
    # An order chosen earlier changes nothing, as the dates settle it. Once they are corrected it is asked for.
    assert logger(odd, date_order="=month/day/year") == report and "orders" not in report["columns"]["temperatures"]
    assert "date_order" in codes(logger(odd.replace("13/05", "07/05").replace("14/05", "08/05")))


def test_dates_that_settle_their_order_need_no_remark():
    start = datetime(2024, 5, 1)
    daily, weekly = ([(start + timedelta(days=step * i)).strftime("%d/%m") for i in range(n)] for step, n in ((1, 15), (7, 20)))
    for days in (daily, weekly):
        report = logger(visits(*days))
        assert report["ok"] and "few_dates_settle" not in codes(report) and "orders" not in report["columns"]["temperatures"]


def test_the_usual_names_of_measurements_are_as_before():
    assert _measured("Temperature [ITS-90, deg C]") == ("temperature", 0, "?") and _measured("DO (mg/L)") == ("oxygen", 0, "mg/L")


def test_a_saved_dataset_that_now_needs_a_zone_is_repaired_with_the_same_file(client):  # noqa: F811
    client, _ = client
    dataset = post(client, "create", {"name": "Bay", "kind": "logger"}).json()["dataset"]["id"]
    upload(client, dataset, "temperatures", b"site,Time (UTC),temperature_c\nBay,2024-06-01 10:00,15\n")
    assert post(client, "update", {"id": dataset, "status": "ready"}).status_code == 200
    content = b'site,"Local time, UTC available",temperature_c\nBay,2024-06-01 10:00,15\n'
    assert "needs_time_zone" in {p["code"] for p in upload_new(client, dataset, "temperatures", content).json()["dataset"]["replacement"]["report"]["problems"]}
    assert post(client, "update", {"id": dataset, "details": {"time_zone": "Asia/Tokyo"}}).status_code == 409
    assert post(client, "replace", {"id": dataset, "action": "check", "time_zone": "Asia/Tokyo"}).json()["dataset"]["replacement"]["report"]["ok"]
    used = post(client, "replace", {"id": dataset, "action": "use"}).json()["dataset"]
    assert used["report"]["ok"] and used["summary"]["zone"] == "UTC+09:00"
