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
from api.user_data_loggers import MAX_LOGGERS, _temperature_in, _zone_in, beside, read, zone_name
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


@pytest.mark.parametrize("name, zone", [("Date Time, GMT+09:00", 540), ("Date Time, GMT-07:00", -420), ("Date Time, GMT +05:30", 330), ("Time (UTC)", 0), ("日時(JST)", 540), ("Time UTC+9", 540),
                                        ("Date Time", None), ("Date Time, GMT+25:00", None), ("GMTime", None)])
def test_a_zone_is_read_from_the_name_only_where_it_is_stated(name, zone):
    assert _zone_in(name)[1] == zone


@pytest.mark.parametrize("name, unit", [("Temp, °C (LGR S/N: 1, SEN S/N: 1)", "°C"), ("Temp, °F", "°F"), ("temperature_f", "°F"), ("水温(℃)", "°C"), ("Temperature", None), ("Temp (K)", "?")])
def test_a_unit_is_read_from_the_name(name, unit):
    assert _temperature_in(name)[1] == unit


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


def test_fahrenheit_is_converted_only_where_the_name_says_so():
    exact = run("site,time,Temp (°F)\nBay,2024-06-01 00:00,50\nBay,2024-06-01 01:00,68\n")
    assert problem(exact, "converted_fahrenheit")["level"] == "note" and (exact["summary"]["min"], exact["summary"]["max"]) == (10.0, 20.0)
    unsaid = run(FILE.replace("temperature_c", "temp"))
    assert not unsaid["ok"] and problem(unsaid, "needs_unit") and "mean" not in unsaid["summary"]
    assert unsaid["summary"]["measurements"][0]["options"] == ["°C"]
    assert run(FILE.replace("temperature_c", "temp"), units={"temperature": "°C"})["ok"]
    # Fahrenheit values under a name without a unit don't pass as Celsius.
    hot = run(FILE.replace("temperature_c", "temp").replace(",16", ",61").replace(",18", ",64").replace(",17", ",63"), units={"temperature": "°C"})
    assert not hot["ok"] and "unit_does_not_fit" in codes(hot)


@pytest.mark.parametrize("dates, order", [
    (["06/12/24", "06/13/24"], "month/day/year"), (["12/06/2024", "13/06/2024"], "day/month/year"), (["24/06/01", "24/06/02", "24/06/03"], "year/month/day"),
    (["06/01/24", "06/02/24", "06/03/24"], "month/day/year"), (["01/06/24", "02/06/24", "03/06/24"], "day/month/year"), (["01-06-2024", "02-06-2024", "03-06-2024"], "day/month/year"),
])
def test_the_order_of_dates_is_the_one_in_which_days_follow_each_other(dates, order):
    report = run("site,time,temperature_c\n" + "".join(f"Bay,{d} 10:00,16\n" for d in dates))
    assert report["ok"] and problem(report, "dates_read_as")["to"] == order and report["summary"]["first"].startswith("2024-06")


def test_an_unclear_order_of_dates_is_not_guessed():
    report = run("site,time,temperature_c\nBay,06/05/24 10:00,16\nBay,06/05/24 11:00,16\n")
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
    assert report["ok"] and report["summary"]["loggers"] == 1 and not report["problems"]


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


def test_a_unit_chosen_belongs_to_its_column(client):  # noqa: F811
    client = client[0]
    dataset = post(client, "create", {"name": "L", "kind": "logger"}).json()["dataset"]["id"]
    upload(client, dataset, "temperatures", b"site,time,temp,Temp_2\nBay,2024-06-01,16,50\n")
    kept = post(client, "update", {"id": dataset, "units": {"temperature": "\u00b0C"}}).json()["dataset"]
    assert kept["report"]["ok"]
    other = post(client, "update", {"id": dataset, "columns": {"temperatures": {"temperature": "Temp_2"}}}).json()["dataset"]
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
