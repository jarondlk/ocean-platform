"""Temperature loggers a person adds: read, checked, shown to them alone, and beside their own samples. All files here are invented."""
from datetime import datetime, timedelta, timezone
import json
import math
import re
from pathlib import Path

import pytest

from api import user_data_routes as routes
from api.auth import route_permission
from api.user_data_checks import check
from api.user_data_loggers import MAX_LOGGERS, _temperature_in, _zone, _zone_in, beside, read, zone_name
from tests.excel_files import workbook
from tests.test_user_data import OTHER, app, client, codes, independent, named, post, upload, upload_new  # noqa: F401  (fixtures)

ROOT = Path(__file__).parents[1]
MOCK = ROOT / "tests/fixtures/my_data_mock/11-loggers"
FILE = "site,time,temperature_c\nBay,2024-06-01 00:00,16\nBay,2024-06-01 12:00,18\nBay,2024-06-02 00:00,17\n"
NOW = datetime(2030, 1, 1, tzinfo=timezone.utc)


def run(content=FILE, zone="Asia/Tokyo", units=None, **columns):
    files = {"temperatures": content if isinstance(content, bytes) else content.encode()}
    return check("logger", {**files, **({"columns": {"temperatures": columns}} if columns else {})}, zone, units, now=NOW)


def loggers(content=FILE, zone="Asia/Tokyo", units=None, **columns):
    return read({"temperatures": content if isinstance(content, bytes) else content.encode(), "columns": {"temperatures": columns}}, zone, units)


def problem(report, code):
    return next(p for p in report["problems"] if p["code"] == code)


def hobo(rows, zone="GMT+09:00", unit="°C", title='"Plot Title: Pier, east"\n', time="Date Time"):
    return f'{title}"#","{time}, {zone}","Temp, {unit} (LGR S/N: 123, SEN S/N: 123)","Stopped (LGR S/N: 123)"\n' + "".join(f"{i},{when},{value},{event}\n" for i, (when, value, event) in enumerate(rows, 1))


def series(n, value=lambda i: 15 + math.sin(i / 10), start=datetime(2024, 6, 1), step=60):
    return "site,time,temperature_c\n" + "".join(f"Bay,{start + timedelta(minutes=step * i):%Y-%m-%d %H:%M},{value(i):.3f}\n" for i in range(n))


# -- reading ------------------------------------------------------------------

def test_a_clean_file_is_summarised():
    report = run()
    assert report["ok"] and not report["problems"]
    assert report["summary"] == {"readings": 3, "sites": 1, "loggers": 1, "with_coordinates": 0, "first": "2024-06-01", "last": "2024-06-02", "interval": [43200, 43200],
                                 "zone": "UTC+09:00", "mean": 17.0, "min": 16.0, "max": 18.0}
    assert report["sites"] == [["Bay", 3]] and report["places"] == [None] and report["names"] == []


def test_the_template_passes_without_a_remark():
    text = json.loads((ROOT / "frontend-v1/src/my-data-templates.json").read_text())["temperatures"]
    report = run(text)
    assert report["ok"] and not report["problems"] and report["places"] == [[38.3, 141.5]]
    assert set(report["columns"]["temperatures"]["read"]) == {"site", "time", "temperature", "logger_id", "depth_m", "lat", "lon"}


def test_the_mock_files_are_read_as_the_same_water():
    template = run((MOCK / "template.csv").read_bytes())
    assert template["ok"] and not template["problems"] and template["summary"]["loggers"] == 2
    celsius, fahrenheit = (run((MOCK / f"hobo-{name}.csv").read_bytes(), None, site="=Mock Bay") for name in ("export", "fahrenheit"))
    assert celsius["ok"] and fahrenheit["ok"] and codes(fahrenheit) - codes(celsius) == {"converted_fahrenheit"}
    assert codes(celsius) == {"title_row", "read_as", "event_rows", "site_for_all", "logger_from_name", "dates_read_as", "zone_from_name", "out_of_water"}
    assert celsius["summary"] == fahrenheit["summary"] and problem(celsius, "event_rows")["count"] == 2
    mistakes = run((MOCK / "mistakes.csv").read_bytes(), units={"temperature": "°C"})
    assert codes(mistakes) == {"bad_number", "bad_date", "no_temperature", "impossible_value", "duplicate_time", "time_gap", "read_as", "coordinates_not_numbers"} and not mistakes["ok"]


@pytest.mark.parametrize("name, zone", [("Date Time, GMT+09:00", 540), ("Date Time, GMT-07:00", -420), ("Date Time, GMT +05:30", 330), ("Time (UTC)", 0), ("datetime_utc", 0), ("time_utc", 0), ("timestamp_jst", 540), ("DateTimeUTC", 0), ("datetimeutc", 0), ("utc_time", 0), ("Date.Time..GMT.09.00", None), ("Time (not UTC)", None), ("日時(JST)", 540), ("Time UTC+9", 540),
                                        ("Date Time", None), ("Date Time, GMT+25:00", None), ("GMTime", None)])
def test_a_zone_is_read_from_the_name_only_where_it_is_stated(name, zone):
    assert _zone_in(name)[1] == zone


@pytest.mark.parametrize("name, zone", [
    *((f"Time ({text})", 540) for text in ("UTC + 9", "UTC+9", "UTC +9", "UTC+ 9", "UTC + 09:00", "UTC+9h", "UTC+9 hours", "GMT + 9 hrs", "UTC+0900", "ＵＴＣ＋９", "UTC＋９時間", "JST, UTC+9", "JST")),
    ("日時（UTC + 9）", 540), ("日時（ＵＴＣ＋０９：００）", 540), ("日時 (UTC+9時間)", 540), ("時刻（日本時間）", 540), ("測定時刻 JST（UTC+9）", 540), ("Time UTC + 9", 540), ("time_utc+9", 540), ("Time (UTC + 9), 5 min mean", 540),
    ("Time (+9 UTC)", 540), ("Time (+09:00 UTC)", 540), ("Time +0900 UTC", 540), ("日時（＋０９：００　ＵＴＣ）", 540), ("日時（+9時間 UTC）", 540), ("time_+9_utc", 540), ("Time (+9 JST)", 540), ("Time (-5 GMT)", -300), ("Time (−05:00 UTC)", -300),
    ("時刻（－５ ＵＴＣ）", -300), ("Time (+9 UTC+9)", 540), ("Time (UTC+09:00 JST)", 540), ("Time (Etc/GMT-9)", 540), ("時刻（Ｅｔｃ／ＧＭＴ－９）", 540), ("Time (Etc/GMT+5)", -300), ("Time (Etc/UTC)", 0), ("Time 1 (UTC)", 0), ("time2_utc", 0),
    ("Time (UTC - 5)", -300), ("Time (UTC−5)", -300), ("時刻（ＵＴＣ－５）", -300), ("Time (UTC+5:30)", 330), ("Time (UTC±0)", 0), ("Time (UTC/GMT)", 0), ("Time (UTC), 10 min", 0), ("協定時刻（ＵＴＣ）", 0),
])
def test_hours_beside_a_zone_are_read_when_they_are_certain(name, zone):
    assert _zone(name)[1:] == (zone, False)


@pytest.mark.parametrize("name", [
    "Time (UTC plus 9)", "Time (UTC minus 5)", "Time (UTCplus9)", "time_utc_plus_9", "Time UTC_9", "datetime_utc9", "time_gmt_0900", "Date.Time..GMT.09.00", "Time (UTC 9)", "Time (UTC+5.5)", "Time (UTC+25)", "Time (UTC+9:75)", "Time (UTC offset 9)",
    "Time (9 hours ahead of UTC)", "Time (5 h behind GMT)", "Time (9 UTC)", "Time (09:00 UTC)", "Time (UTC) +9", "Time (+9) UTC", "Time (+ 9 UTC)", "Time (+5.5 UTC)", "Time (+25 UTC)", "Time (+9 UTC+8)", "Time (+8 JST)", "日時（UTCより9時間進み）", "日時（９時間 ＵＴＣ）",
    "日時（ー９ ＵＴＣ）", "Time (Etc/GMT-9.5)", "Time (UTC/local)", "Time (UTC?)", "Time (UTC converted to local)", "Time (UTC corrected to local)", "Time (local/UTC)", "Time (instead of UTC)", "日時（UTCに9時間加算）", "Etc/GMT-9 time",
    "GMT - 5 min mean", "Time (UTC+5 min)", "Time (UTC – 5)", "Time (JST+1)", "Time (UTC→JST)", "Time UTC to JST", "Time converted from UTC", "Time (non-UTC)", "Time (no UTC)", "Time (not UTC)", "time_not_utc", "日時（UTCプラス9）", "日時（UTC以外）", "日時（UTCではない）", "日時（UTCから変換）", "日時（ＵＴＣ　９）",
])
def test_hours_beside_a_zone_that_are_not_certain_leave_the_choice_to_the_person(name):
    assert _zone(name)[1:] == (None, True)


def test_the_zone_chosen_counts_where_the_name_is_not_clear():
    def day(name, zone="Asia/Tokyo"):
        return f"site,{name},temperature_c\n" + "".join(f"Bay,2024-06-01 {h:02}:00,{h}\n" for h in range(24)), zone
    for name in ("Time (+09:00 UTC)", "Time (9 hours ahead of UTC)", "Time (Etc/GMT-9)"):
        assert _zone(name)[0] == "Time"  # still known as the time
    for name in ("Time (UTC + 9)", "Time (UTC plus 9)", "日時（UTC＋9時間）", "Time (+09:00 UTC)", "Time (Etc/GMT-9)", "Time (9 hours ahead of UTC)"):
        found, about = loggers(*day(name))
        assert found[0].daily(about["minutes"])["mean"] == [11.5]
    unclear = run(*day("Time (UTC plus 9)"))
    assert unclear["ok"] and problem(unclear, "zone_unclear")["column"] == "Time (UTC plus 9)" and "zone_from_name" not in codes(unclear)
    assert "needs_time_zone" in codes(run(*day("Time (UTC plus 9)", None))) and "zone_unclear" not in codes(run(*day("Time (UTC + 9)")))


@pytest.mark.parametrize("name, unit", [("Temp, °C (LGR S/N: 1, SEN S/N: 1)", "°C"), ("Temp, °F", "°F"), ("temperature_f", "°F"), ("水温(℃)", "°C"), ("Temperature", None), ("Temp (K)", "?")])
def test_a_unit_is_read_from_the_name(name, unit):
    assert _temperature_in(name)[1] == unit


def test_a_zone_behind_an_underscore_is_used_over_the_one_chosen():
    found, about = loggers(FILE.replace("time,", "datetime_utc,"), "Asia/Tokyo")
    assert about["minutes"] == 540 and datetime.fromtimestamp(int(found[0].times[0]), timezone.utc) == datetime(2024, 6, 1, tzinfo=timezone.utc)
    assert problem(run(FILE.replace("time,", "datetime_utc,")), "zone_from_name")["to"] == "UTC"


def test_a_date_alone_has_the_offset_of_the_times_beside_it():
    text = HEAD + "Bay,2024-06-01T23:00+09:00,10\nBay,2024-06-02,10\nBay,2024-06-02T01:00+09:00,10\n"
    assert run(text, None)["summary"]["interval"] == [3600, 3600]
    assert "needs_time_zone" in codes(run(text.replace("T01:00+09:00", "T01:00Z"), None))


def test_the_zone_of_the_name_is_used_and_the_chosen_one_only_counts_days():
    content = hobo([("06/01/24 11:00:00 PM", 16, ""), ("06/13/24 11:00:00 PM", 17, "")])
    for zone, first, stated in ((None, "2024-06-01", "UTC+09:00"), ("UTC", "2024-06-01", "UTC"), ("Asia/Tokyo", "2024-06-01", "UTC+09:00")):
        found, about = loggers(content, zone, site="=Pier")
        assert datetime.fromtimestamp(int(found[0].times[0]), timezone.utc) == datetime(2024, 6, 1, 14, tzinfo=timezone.utc)
        report = run(content, zone, site="=Pier")
        assert (report["summary"]["first"], report["summary"]["zone"]) == (first, stated)
    early = hobo([("06/01/24 01:00:00 AM", 16, ""), ("06/13/24 01:00:00 AM", 17, "")])
    assert run(early, "UTC", site="=Pier")["summary"]["first"] == "2024-05-31"


def test_a_zone_is_never_guessed():
    report = run(zone=None)
    assert not report["ok"] and problem(report, "needs_time_zone")["count"] == 3
    # Offsets in the rows say it, and so do days without a time.
    assert run(FILE.replace(":00,", ":00+09:00,"), None)["summary"]["zone"] == "UTC+09:00"
    assert run("site,time,temperature_c\nBay,2024-06-01,16\nBay,2024-06-02,17\n", None)["ok"]


def test_fahrenheit_is_converted_and_said_so():
    exact = run("site,time,Temp (°F)\nBay,2024-06-01 00:00,50\nBay,2024-06-01 01:00,68\n")
    assert problem(exact, "converted_fahrenheit")["level"] == "note" and (exact["summary"]["min"], exact["summary"]["max"]) == (10.0, 20.0)


WINTER = 'site,time,"{}"\n' + "".join(f"Bay,2024-02-{d:02} 10:00,{39 + d % 5}\n" for d in range(1, 29))


@pytest.mark.parametrize("name", ["Ch: 1 - Temperature   (°F)", "Temp, ºF (LGR S/N: 1)", "Temp, ˚F", "SST (F)", "sst_f", "Temp, °F (LGR S/N: 1, LBL: Water (deep))", "Probe 2 [degrees F]", "Sensor ℉", "WaterTempF", "Reading in Fahrenheit", "華氏"])
@pytest.mark.parametrize("units", [None, {"temperature": "°C"}])
def test_a_column_whose_name_states_fahrenheit_is_never_taken_as_celsius(name, units):
    chosen = run(WINTER.format(name), units=units, temperature=name)
    assert chosen["ok"] and problem(chosen, "converted_fahrenheit") and 3 < chosen["summary"]["mean"] < 6 and "measurements" not in chosen["summary"]


def test_a_unit_the_name_does_not_state_is_asked_for_and_a_likely_wrong_one_is_pointed_out():
    unsaid = run(FILE.replace("temperature_c", "temp"))
    assert not unsaid["ok"] and problem(unsaid, "needs_unit") and "mean" not in unsaid["summary"]
    assert unsaid["summary"]["measurements"][0]["options"] == ["°C", "°F"]
    fine = run(FILE.replace("temperature_c", "temp"), units={"temperature": "°C"})
    assert fine["ok"] and not codes(fine) - {"read_as"}
    winter = WINTER.format("temp")
    wrong, right = run(winter, units={"temperature": "°C"}), run(winter, units={"temperature": "°F"})
    assert problem(wrong, "unit_may_be_wrong")["level"] == "warning" and wrong["summary"]["mean"] > 39  # pointed out, not converted
    assert "unit_may_be_wrong" not in codes(right) and problem(right, "converted_fahrenheit") and 3 < right["summary"]["mean"] < 6
    assert "unit_may_be_wrong" in codes(run(FILE.replace("temperature_c", "temp").replace(",16", ",29").replace(",17", ",28").replace(",18", ",30"), units={"temperature": "°F"}))
    hot = run(FILE.replace("temperature_c", "temp").replace(",16", ",61").replace(",18", ",64").replace(",17", ",63"), units={"temperature": "°C"})
    assert not hot["ok"] and "unit_does_not_fit" in codes(hot)


def test_of_several_temperature_columns_the_person_is_asked():
    text = "site,time,{},{}\nBay,2024-06-12 10:00,30,16\nBay,2024-06-13 10:00,31,17\n"
    for air, water in (("temperature_c", "water_temp_c"), ("Temp °C (LGR S/N: 1; LBL: Air)", "Temp °C (LGR S/N: 1; LBL: Water)"), ("temp", "Temp (°F)")):
        asked = run(text.format(air, water))
        assert not asked["ok"] and codes(asked) == {"which_temperature"} and problem(asked, "which_temperature")["count"] == 2 and water in problem(asked, "which_temperature")["to"]
        assert water in asked["columns"]["temperatures"]["names"] and "temperature" not in asked["columns"]["temperatures"]["read"]
    chosen = run(text.format("temperature_c", "water_temp_c"), temperature="water_temp_c")
    assert chosen["ok"] and chosen["summary"]["mean"] == 16.5
    assert run(text.format("temperature_c", "air_temp"))["ok"]


def dated(*days, site="Bay"):
    return "".join(f"{site},{day} 10:00,16\n" for day in days)


HEAD = "site,time,temperature_c\n"


@pytest.mark.parametrize("dates, order", [
    (["06/12/24", "06/13/24"], "month/day/year"), (["12/06/2024", "13/06/2024"], "day/month/year"), ([f"24/06/{d:02}" for d in range(1, 7)], "year/month/day"),
    ([f"{d:02}/06/24" for d in range(1, 29)], "day/month/year"), ([f"06/{d:02}/24" for d in range(1, 29)], "month/day/year"),
])
def test_a_day_above_12_settles_the_order_of_dates(dates, order):
    report = run(HEAD + dated(*dates))
    assert report["ok"] and problem(report, "dates_read_as")["to"] == order and report["summary"]["first"].startswith("2024-06")


@pytest.mark.parametrize("dates", [
    ["06/05/24"], ["06/01/24", "06/02/24", "06/03/24"], ["01-06-2024", "02-06-2024", "03-06-2024"],  # days that follow each other are no proof
    [f"{m:02}/05/24" for m in range(1, 7)] + ["13/05/24"], [f"{m:02}/05/24" for m in range(1, 7)] + ["07/15/24"],  # one day above 12 may be the mistake
    [f"{m:02}/05/24" for m in range(1, 8)], [f"{m:02}/01/24" for m in range(1, 13)], ["24/06/21", "24/06/22", "24/06/23"],
])
def test_an_unclear_order_of_dates_is_not_guessed(dates):
    report = run(HEAD + dated(*dates))
    assert not report["ok"] and codes(report) == {"date_order"}


def test_the_order_of_dates_is_settled_for_each_logger_by_itself():
    a, b = [f"06/{d:02}/24" for d in range(1, 29)], [f"{d:02}/07/24" for d in range(1, 29)]
    both = run(HEAD + dated(*a, site="A") + dated(*b, site="B"))
    assert both["ok"] and problem(both, "dates_read_as")["to"] == "month/day/year, day/month/year" and (both["summary"]["first"], both["summary"]["last"]) == ("2024-06-01", "2024-07-28")
    unclear = run(HEAD + dated(*a, site="A") + dated(*b[:7], site="B"))
    assert not unclear["ok"] and codes(unclear) == {"date_order"} and problem(unclear, "date_order")["examples"][0]["row"] == 30


@pytest.mark.parametrize("written, order", [("%d/%m/%y", "day/month/year"), ("%m/%d/%y", "month/day/year"), ("%y/%m/%d", "year/month/day"), ("%d/%m/%Y", "day/month/year")])
@pytest.mark.parametrize("days", [30, 100, 700])
def test_a_long_record_is_read_in_its_own_order(written, order, days):
    report = run(HEAD + dated(*((datetime(2022, 3, 5) + timedelta(days=i)).strftime(written) for i in range(days))))
    assert problem(report, "dates_read_as")["to"] == order and report["summary"]["first"] == "2022-03-05" and "orders" not in report["columns"]["temperatures"]


def test_days_in_a_row_past_the_twelfth_settle_the_order():
    assert run(HEAD + dated(*(f"06/{d:02}/24" for d in range(4, 14))))["summary"]["last"] == "2024-06-13"


def test_the_person_chooses_the_order_the_dates_leave_open():
    text = HEAD + dated(*(f"06/{d:02}/24" for d in range(1, 10)))
    asked = run(text)
    assert not asked["ok"] and asked["columns"]["temperatures"]["orders"] == {"options": ["month/day/year", "day/month/year", "year/month/day"], "read": None}
    assert "date_order" not in asked["columns"]["temperatures"]["fields"]
    for order, last in (("month/day/year", "2024-06-09"), ("day/month/year", "2024-09-06")):
        report = run(text, date_order="=" + order)
        assert report["ok"] and report["summary"]["last"] == last and problem(report, "dates_read_as")["to"] == order and report["columns"]["temperatures"]["orders"]["read"] == order
    # What the dates themselves say comes before the choice, and one mistyped date is named once the order is known.
    assert run(HEAD + dated(*(f"06/{d:02}/24" for d in range(1, 29))), date_order="=day/month/year")["summary"]["last"] == "2024-06-28"
    typo = run(HEAD + dated(*(f"{m:02}/05/24" for m in range(1, 7)), "13/05/24"), date_order="=month/day/year")
    assert codes(typo) == {"bad_date", "dates_read_as"} and problem(typo, "bad_date")["examples"][0]["row"] == 8


def test_one_odd_date_does_not_decide_for_thousands():
    rows = "".join(f"Bay,06/{1 + i // 1440:02}/24 {i // 60 % 24:02}:{i % 60:02},16\n" for i in range(12960))
    report = run(HEAD + rows + "Bay,13/06/24 10:00,16\n")
    assert not report["ok"] and codes(report) == {"date_order"}


def test_date_and_time_can_be_in_two_columns():
    report = run("site,Date,Time,temperature_c\nBay,2024-06-01,09:00,16\nBay,2024-06-01 00:00:00,1899-12-31 10:00,17\nBay,2024-06-01,,18\n")
    assert problem(report, "empty_value")["count"] == 1 and report["summary"]["interval"] == [3600, 3600]
    split = '"#","Date","Time, GMT+09:00","Temp, °C"\n1,06/12/24,09:00:00,16\n2,06/13/24,09:00:00,17\n'
    assert run(split, None, site="=Pier")["summary"]["zone"] == "UTC+09:00"


def test_an_excel_file_is_read_like_text():
    rows = [["site", "time", "temperature_c"], ["Bay", datetime(2024, 6, 1, 23), 16.5], ["Bay", datetime(2024, 6, 2), 16.4], ["Bay", datetime(2024, 6, 2, 1), 16.3]]
    report = run(workbook(rows))
    assert report["ok"] and report["summary"]["interval"] == [3600, 3600]


def test_columns_split_by_semicolons_are_named():
    assert codes(run('"Plot Title: Pier, east"\n"#";"Date Time, GMT+09:00";"Temp, °C";"Stopped"\n1;06/12/24 09:00;16,2;\n')) == {"semicolons"}


# -- the site of the whole file -------------------------------------------------

def test_a_file_without_a_site_needs_its_name():
    text = FILE.replace("site,", "").replace("Bay,", "")
    report = run(text)
    assert not report["ok"] and problem(report, "missing_column")["column"] == "site"
    named_now = run(text, site="= Mock   Bay ")
    assert named_now["ok"] and named_now["sites"] == [["Mock Bay", 3]] and problem(named_now, "site_for_all")["to"] == "Mock Bay"
    assert named_now["columns"]["temperatures"]["read"]["site"] == "=Mock Bay"
    assert not run(text, site="=")["ok"] and not run(text, site="")["ok"]
    # A site column that a name replaces is pointed out.
    assert problem(run(site="=Pier"), "ignored_column")["column"] == "site"


# -- checks -----------------------------------------------------------------------

def test_values_the_sea_cannot_have_are_left_out_and_pointed_out():
    report = run(series(50).replace("\nBay,2024-06-01 05:00,", "\nBay,2024-06-01 05:00,-") + "Bay,2024-06-03 02:00,45.1\nBay,2024-06-03 03:00,-999\n")
    assert report["ok"] and problem(report, "impossible_value")["count"] == 3 and report["summary"]["readings"] == 49 and report["summary"]["max"] <= 16
    assert run("site,time,temperature_c\nBay,2024-06-01 00:00,-3\nBay,2024-06-01 01:00,45\n")["problems"] == []


def test_repeated_times_and_gaps_are_pointed_out_and_kept():
    text = series(30) + "Bay,2024-06-02 05:00,15\nBay,2024-06-09 05:00,15\n"
    report = run(text)
    assert report["ok"] and codes(report) == {"duplicate_time", "time_gap"} and report["summary"]["readings"] == 32
    assert problem(report, "time_gap")["examples"][0]["value"] == "2024-06-02 05:00 – 2024-06-09 05:00, Bay"
    # Two loggers may record at the same time.
    two = "site,time,temperature_c,logger_id\nBay,2024-06-01 00:00,16,A\nBay,2024-06-01 00:00,17,B\n"
    assert not run(two)["problems"] and run(two)["summary"]["loggers"] == 2
    assert run(two.replace("logger_id", "depth_m").replace(",A", ",1").replace(",B", ",5"))["summary"]["loggers"] == 2


def test_a_logger_out_of_the_water_is_pointed_out_never_removed():
    report = run(series(400, lambda i: 27 if i < 3 or i > 396 else 15 + math.sin(i / 10)))
    found = problem(report, "out_of_water")
    assert report["ok"] and found["level"] == "warning" and found["count"] == 2 and report["summary"]["readings"] == 400 and report["summary"]["max"] == 27
    assert [e["row"] for e in found["examples"]] == [5, 399]
    assert not run(series(400))["problems"]
    # A sudden change in the middle is the sea's, or not for the check to say.
    assert not run(series(400, lambda i: 15 if i < 200 else 20))["problems"]


@pytest.mark.parametrize("content, code", [
    ("site,time,temperature_c\n", "no_rows"), (FILE.replace("time", "when"), "missing_column"), (FILE.replace("temperature_c", "value"), "missing_column"),
    (FILE.replace(",16", ",warm"), "bad_number"), (FILE.replace("06-02", "06-31"), "bad_date"), (FILE.replace("12:00", "25:00"), "bad_date"), (FILE.replace("2024", "2999"), "future_date"),
    (FILE.replace("Bay,2024-06-02", ",2024-06-02"), "empty_value"), (FILE.replace("Bay", "B" * 301), "too_long"), (FILE.replace(",17", ",#N/A"), "excel_error"),
    ("site,time,temperature_c\n" + "".join(f"S{i},2024-06-01 00:00,16\n" for i in range(MAX_LOGGERS + 1)), "too_many_loggers"),
])
def test_mistakes_are_named_and_block_saving(content, code):
    report = run(content)
    assert not report["ok"] and problem(report, code)["level"] == "error"


def test_a_depth_that_was_measured_does_not_split_a_logger():
    report = run("site,time,temperature_c,depth_m\n" + "".join(f"Bay,2024-06-01 {i:02d}:00,16,{2 + i / 10}\n" for i in range(24)))
    assert report["ok"] and report["summary"]["loggers"] == 1 and codes(report) == {"depths_joined"} and problem(report, "depths_joined")["examples"][0]["value"] == "Bay, 2–4.3 m"


def hours(n, depth, temperature=lambda i: 16 + 3 * math.sin(i * math.pi / 12), minute=0, every=60):
    start = datetime(2024, 6, 1, 0, minute)
    return "".join(f"Bay,{start + timedelta(minutes=every * i):%Y-%m-%d %H:%M},{temperature(i):.2f},{depth(i)}\n" for i in range(n))


@pytest.mark.parametrize("depth", [
    lambda i: round(2 + 0.4 * math.sin(i / 2), 1), lambda i: round(2 + math.sin(i / 2)), lambda i: "" if i % 7 == 0 else 2,  # with the tide, to 0.1 m and to 1 m; missing in some rows
    lambda i: 2 if i < 40 else 5, lambda i: 2 + i // 15,  # moved once; sinking
])
def test_depths_of_one_logger_that_change_do_not_split_it(depth):
    found, about = loggers(HEAD.replace("_c\n", "_c,depth_m\n") + hours(72, depth))
    assert len(found) == 1 and [round(day) for day in found[0].daily(about["minutes"])["mean"]] == [16, 16, 16]


def test_depths_far_apart_are_never_averaged():
    head = HEAD.replace("_c\n", "_c,depth_m\n")
    def cold(i):
        return 10
    gaps = "".join(line for i, line in enumerate(hours(96, lambda i: 10, cold, minute=7).splitlines(True)) if i % 7 not in (2, 3))
    after = "".join(f"Bay,{datetime(2024, 6, 1, 0, 30) + timedelta(hours=91 + i):%Y-%m-%d %H:%M},8,20\n" for i in range(96))
    for text, depths in ((hours(96, lambda i: 1) + gaps, [[1, 1], [10, 10]]), (hours(96, lambda i: 2) + after, [[2, 2], [20, 20]])):
        found, about = loggers(head + text)
        assert [one.depths for one in found] == depths and round(found[1].daily(about["minutes"])["mean"][1]) in (8, 10)
    tides = [lambda i, at=at: round(at + 0.4 * math.sin(i / 2), 1) for at in (2, 9)]
    assert [one.depths for one in loggers(head + hours(96, tides[0]) + hours(96, tides[1], cold))[0]] == [[1.6, 2.4], [8.6, 9.4]]
    # A string of depths past what can be told apart, and one that goes down step by step: only the person knows.
    for text in ("".join(hours(24, lambda i, z=z: z, lambda i, z=z: 20 - z) for z in range(1, 13)), hours(72, lambda i: 2 + i // 10)):
        report = run(head + text)
        assert not report["ok"] and problem(report, "depths_unclear")["level"] == "error"
    assert len(loggers(HEAD.replace("_c\n", "_c,depth_m,logger_id\n") + "".join(line + ",A\n" for line in hours(72, lambda i: 2 + i // 10).splitlines()))[0]) == 1


@pytest.mark.parametrize("other", ["Water (°C)", "Tw (°C)", "SST (°C)", "Probe 2 [°F]", "水中（℃）"])
def test_a_second_temperature_under_an_unknown_name_is_asked_about_too(other):
    report = run(f'site,time,"Temp, °C","{other}"\nBay,2024-06-01 00:00,25,15\n')
    assert not report["ok"] and codes(report) == {"which_temperature"} and other[:4] in problem(report, "which_temperature")["to"]


@pytest.mark.parametrize("name", ["Temp, °C (LGR S/N: 1, LBL: Air)", "Air Temp (°C)", "気温（℃）"])
def test_air_is_not_taken_for_water_unasked(name):
    text = f'site,time,"{name}"\nBay,2024-06-01 00:00,25\n'
    assert problem(run(text), "missing_column")["column"] == "temperature" and run(text, temperature=name)["ok"]


def test_loggers_without_names_at_fixed_depths_stay_apart():
    head = HEAD.replace("_c\n", "_c,depth_m\n")
    same_time = head + hours(72, lambda i: 2) + hours(72, lambda i: 10, lambda i: 12)
    in_turn = head + hours(72, lambda i: 2) + hours(72, lambda i: 10, lambda i: 12, minute=5)
    slower = head + hours(400, lambda i: 2, every=10) + hours(60, lambda i: 10, lambda i: 12)
    for text in (same_time, in_turn, slower):
        assert [one.depths for one in loggers(text)[0]] == [[2.0, 2.0], [10.0, 10.0]]


def test_every_problem_a_logger_raises_has_words():
    words = (ROOT / "frontend-v1/src/my-data.ts").read_text().split("function problemText")[1].split("function examplesText")[0]
    raised = set(re.findall(r'(?:report\.add\(|_many\(report, )"([a-z_]+)"', (ROOT / "api/user_data_loggers.py").read_text()))
    assert len(raised) > 25 and not raised - set(re.findall(r"^    ([a-z_]+): ", words, re.M))


def test_days_are_counted_in_the_zone_given():
    one = loggers("site,time,temperature_c\nBay,2024-06-01 08:00,10\nBay,2024-06-01 10:00,14\nBay,2024-06-02 08:00,12\n")[0][0]
    assert one.daily(540) == {"date": ["2024-06-01", "2024-06-02"], "readings": [2, 1], "mean": [12.0, 12.0], "min": [10.0, 12.0], "max": [14.0, 12.0]}
    assert one.daily(0)["date"] == ["2024-05-31", "2024-06-01"]
    assert [zone_name(m) for m in (0, 540, -210)] == ["UTC", "UTC+09:00", "UTC-03:30"]


# -- the person's own pages ---------------------------------------------------------

@pytest.mark.parametrize("site, spot, other, place, expected", [
    ("Bay", None, "bay ", None, {"by": "name", "km": None}), ("Bay", (38.3, 141.5), "Bay", [38.3, 141.5], {"by": "name", "km": 0.0}),
    ("St1", (38.3, 141.5), "St1", [35.0, 139.0], None), ("Bay", (38.3, 141.5), "Pier", [38.305, 141.5], {"by": "distance", "km": 0.56}),
    ("Bay", (38.3, 141.5), "Pier", [38.32, 141.5], None), ("Bay", (38.3, 141.5), "Pier", None, None),
])
def test_a_logger_stands_for_a_site_by_name_or_nearness(site, spot, other, place, expected):
    assert beside(site, spot, other, place) == expected


def saved(client, content, name="Loggers", zone="Asia/Tokyo", **columns):  # noqa: F811
    dataset = post(client, "create", {"name": name, "kind": "logger"}).json()["dataset"]["id"]
    assert upload(client, dataset, "temperatures", content if isinstance(content, bytes) else content.encode()).status_code == 200
    change = {"details": {"time_zone": zone}, **({"columns": {"temperatures": columns}} if columns else {})}
    assert post(client, "update", {"id": dataset, **change}).status_code == 200
    answer = post(client, "update", {"id": dataset, "status": "ready"})
    assert answer.status_code == 200, answer.text
    return dataset


def test_a_dataset_is_added_checked_and_opened_by_its_owner_alone(client):  # noqa: F811
    client = client[0]
    text = "time,temperature_c,logger_id\n2024-06-01 08:00,10,A\n2024-06-01 10:00,14,A\n2024-06-02 08:00,12,B\n"
    dataset = saved(client, text, site="=Mock Bay")
    page = post(client, "logger", {"id": dataset}).json()
    assert [one["logger"] for one in page["loggers"]] == ["A", "B"] and page["zone"] == "UTC+09:00" and page["chosen"] == page["loggers"][0]["key"]
    assert page["daily"] == {"date": ["2024-06-01"], "readings": [2], "mean": [12.0], "min": [10.0], "max": [14.0]} and page["days"] == 1
    second = post(client, "logger", {"id": dataset, "key": page["loggers"][1]["key"]}).json()
    assert second["daily"]["date"] == ["2024-06-02"]
    assert post(client, "logger", {"id": dataset, "key": "0" * 16}).status_code == 404
    assert post(client, "logger", {"id": dataset}, **OTHER).status_code == 404
    assert post(client, "casts", {"id": dataset}).status_code == 404 and upload(client, dataset, "profiles", b"x").status_code == 422
    post(client, "update", {"id": dataset, "status": "off"})
    assert post(client, "logger", {"id": dataset}).status_code == 404
    assert route_permission("POST", "/my-data/logger") == "data:upload" and route_permission("GET", "/my-data/logger") is None and "/my-data/logger" in routes.PATHS


def test_only_the_last_days_of_a_long_record_are_sent(client, monkeypatch):  # noqa: F811
    client = client[0]
    monkeypatch.setattr(routes, "MAX_DAYS", 2)
    page = post(client, "logger", {"id": saved(client, series(100))}).json()
    assert page["days"] == 5 and page["daily"]["date"] == ["2024-06-04", "2024-06-05"]


def test_the_site_named_stays_when_the_file_is_replaced(client):  # noqa: F811
    client = client[0]
    text = "time,temperature_c\n2024-06-01 08:00,10\n"
    dataset = saved(client, text, site="=Mock Bay")
    waiting = upload_new(client, dataset, "temperatures", text.replace("10\n", "11\n").encode()).json()["dataset"]["replacement"]
    assert waiting["report"]["ok"] and waiting["report"]["summary"]["mean"] == 11
    used = post(client, "replace", {"id": dataset, "action": "use"}).json()["dataset"]
    assert used["replacement"] is None and used["sites"][0]["site"] == "Mock Bay" and used["report"]["summary"]["mean"] == 11


def test_a_site_typed_for_a_file_is_dropped_when_the_next_one_has_sites(client):  # noqa: F811
    client = client[0]
    alone, sites = "time,temperature_c\n2024-06-01 08:00,10\n", HEAD + "Harbour,2024-06-01 08:00,10\nReef,2024-06-01 08:00,20\n"
    dataset = saved(client, alone, site="=Old Pier")
    waiting = upload_new(client, dataset, "temperatures", sites.encode()).json()["dataset"]["replacement"]
    assert waiting["report"]["ok"] and [site["site"] for site in waiting["sites"]] == ["Harbour", "Reef"]
    post(client, "replace", {"id": dataset, "action": "use"})
    assert [one["site"] for one in post(client, "logger", {"id": dataset}).json()["loggers"]] == ["Harbour", "Reef"]
    draft = post(client, "create", {"name": "D", "kind": "logger"}).json()["dataset"]["id"]
    upload(client, draft, "temperatures", alone.encode())
    post(client, "update", {"id": draft, "columns": {"temperatures": {"site": "=Old Pier"}}})
    assert [site["site"] for site in upload(client, draft, "temperatures", sites.encode()).json()["dataset"]["sites"]] == ["Harbour", "Reef"]


def test_the_order_of_dates_is_chosen_for_one_file(client):  # noqa: F811
    c, _ = client
    dates = (HEAD + dated(*(f"06/{d:02}/24" for d in range(1, 10)))).encode()
    dataset = post(c, "create", {"name": "Short", "kind": "logger"}).json()["dataset"]["id"]
    upload(c, dataset, "temperatures", dates)
    choose = {"id": dataset, "details": {"time_zone": "Asia/Tokyo"}, "columns": {"temperatures": {"date_order": "=month/day/year"}}}
    for wrong in ("month/day/year", "=year", ""):
        assert post(c, "update", {**choose, "columns": {"temperatures": {"date_order": wrong}}}).status_code == 422
    assert post(c, "update", choose).json()["dataset"]["report"]["ok"] and post(c, "update", {"id": dataset, "status": "ready"}).status_code == 200
    assert post(c, "logger", {"id": dataset}).json()["loggers"][0]["last"] == "2024-06-09"
    waiting = upload_new(c, dataset, "temperatures", dates).json()["dataset"]["replacement"]["report"]
    assert not waiting["ok"] and problem(waiting, "date_order")
    assert post(c, "replace", {"id": dataset, "action": "check", "time_zone": "Asia/Tokyo", "columns": choose["columns"]}).json()["dataset"]["replacement"]["report"]["ok"]
    assert post(c, "replace", {"id": dataset, "action": "use"}).status_code == 200 and post(c, "logger", {"id": dataset}).json()["loggers"][0]["last"] == "2024-06-09"


def test_fahrenheit_can_be_chosen_for_loggers_only(client):  # noqa: F811
    client = client[0]
    dataset, ctd = (post(client, "create", {"name": "x", "kind": kind}).json()["dataset"]["id"] for kind in ("logger", "ctd"))
    upload(client, dataset, "temperatures", WINTER.format("temp").encode())
    kept = post(client, "update", {"id": dataset, "units": {"temperature": "°F"}}).json()["dataset"]["report"]
    assert "converted_fahrenheit" in codes(kept) and 3 < kept["summary"]["mean"] < 6
    assert post(client, "update", {"id": ctd, "units": {"temperature": "°F"}}).status_code == 422
    assert post(client, "replace", {"id": saved(client, FILE), "action": "check", "units": {"salinity": "°F"}}).status_code == 422


def test_a_unit_chosen_belongs_to_its_column(client):  # noqa: F811
    client = client[0]
    dataset = post(client, "create", {"name": "L", "kind": "logger"}).json()["dataset"]["id"]
    upload(client, dataset, "temperatures", b"site,time,temp,Probe\nBay,2024-06-01,16,50\n")
    kept = post(client, "update", {"id": dataset, "units": {"temperature": "\u00b0C"}}).json()["dataset"]
    assert kept["report"]["ok"]
    other = post(client, "update", {"id": dataset, "columns": {"temperatures": {"temperature": "Probe"}}}).json()["dataset"]
    assert not other["report"]["ok"] and "needs_unit" in codes(other["report"])


SAMPLES = b"sample_id,site,collected_at,lat,lon,water_temp_c\nA1,Mock Bay,2024-06-01 08:00,38.3,141.5,15\nA2,Mock Bay,2024-06-02 10:00,38.3,141.5,\nB1,Far,2024-06-02 10:00,35.0,139.0,\n"


def edna(client):  # noqa: F811
    dataset = post(client, "create", {"name": "Fish", "kind": "edna"}).json()["dataset"]["id"]
    upload(client, dataset, "samples", SAMPLES)
    upload(client, dataset, "detections", b"sample_id,taxon,reads\nA1,Engraulis japonicus,12\n")
    post(client, "update", {"id": dataset, "details": {"time_zone": "Asia/Tokyo"}})
    ready = post(client, "update", {"id": dataset, "status": "ready"}).json()["dataset"]
    return dataset, {site["site"]: site["key"] for site in ready["sites"]}


def test_a_site_shows_the_loggers_in_use_for_the_days_sampled(named):  # noqa: F811
    named = named[0]
    dataset, keys = edna(named)

    def beside_site(site="Mock Bay"):
        page = post(named, "site", {"id": dataset, "key": keys[site]}).json()
        assert "sample_days" not in page
        return page["loggers"], page["loggers_not_shown"]
    assert beside_site() == ([], 0)
    # The first sample's UTC day is 31 May, as the page counts it.
    same = saved(named, "site,time,temperature_c\nmock bay,2024-06-01 07:00,10\nmock bay,2024-06-01 08:30,12\nmock bay,2024-06-01 09:30,20\n", "By name")
    near = saved(named, "site,time,temperature_c,lat,lon,depth_m\nPier,2024-06-02 12:00,16,38.303,141.5,2\n", "By place")
    saved(named, "site,time,temperature_c,lat,lon\nCape,2024-06-02 12:00,16,38.4,141.5\n", "Too far")
    found, left = beside_site()
    assert left == 0 and [(one["dataset"], one["by"], one["km"]) for one in found] == [(same, "name", None), (near, "distance", 0.33)]
    assert found[0]["days"] == [{"date": "2024-05-31", "readings": 2, "mean": 11.0, "min": 10.0, "max": 12.0}]
    assert found[1]["days"] == [{"date": "2024-06-02", "readings": 1, "mean": 16.0, "min": 16.0, "max": 16.0}] and found[1]["depths"] == [2.0, 2.0]
    assert beside_site("Far") == ([], 0)
    post(named, "update", {"id": same, "status": "off"})
    assert [one["dataset"] for one in beside_site()[0]] == [near]


def test_another_persons_loggers_never_show(named):  # noqa: F811
    named = named[0]
    dataset, keys = edna(named)
    theirs = post(named, "create", {"name": "Theirs", "kind": "logger"}, **OTHER).json()["dataset"]["id"]
    upload(named, theirs, "temperatures", b"site,time,temperature_c\nMock Bay,2024-06-01,10\n", **OTHER)
    assert post(named, "update", {"id": theirs, "status": "ready"}, **OTHER).status_code == 200
    assert post(named, "site", {"id": dataset, "key": keys["Mock Bay"]}).json()["loggers"] == []


def test_a_guessed_id_of_a_logger_dataset_answers_like_none(client):  # noqa: F811
    client = client[0]
    dataset = saved(client, FILE)
    for name, body in (("logger", {}), ("get", {}), ("download", {"role": "temperatures"}), ("update", {"chat": True})):
        theirs, none = (post(client, name, {"id": i, **body}, **OTHER) for i in (dataset, "0" * 32))
        assert theirs.status_code == none.status_code == 404 and theirs.json() == none.json()


@pytest.mark.parametrize("name", ["観測点", "place", "Site code", "St."])
def test_more_names_of_the_site_are_read(name):
    content = f"{name},time,temperature (°C)\nHarbour,2024-06-01 00:00,10\nHarbour,2024-06-01 01:00,10\nReef,2024-06-01 00:00,20\nReef,2024-06-01 01:00,20\n".encode()
    assert {one.site for one in loggers(content)[0]} == {"Harbour", "Reef"}


def test_a_number_with_an_underscore_is_no_number():
    from api.user_data_layouts import number
    assert number("1_5") is None and number("1.5") == 1.5
