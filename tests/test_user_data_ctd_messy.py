"""CTD files as instruments and people write them, counted again independently and tried from two accounts. All data is invented."""
from datetime import datetime, timedelta
import random

import pytest
from sqlalchemy import text

from api.user_data_casts import cast_list, profile
from api.user_data_checks import check
from tests.test_user_data import OTHER, client, codes, post, upload, upload_new  # noqa: F401  (fixtures)
from tests.test_v1_host import independent  # noqa: F401  (fixture)

HEAD = "cast_id,station,date,depth_m,temperature_c,salinity\n"
PSU = {"salinity": "PSU"}


def run(rows, head=HEAD, zone="Asia/Tokyo", units=PSU):
    return check("ctd", {"profiles": (head + rows).encode()}, zone, units)


def shown(rows, head=HEAD, zone="Asia/Tokyo", units=PSU):
    """The first cast as its page gets it: (the cast, {measurement: values}, depths)."""
    files, report = {"profiles": (head + rows).encode()}, run(rows, head, zone, units)
    assert report["ok"], codes(report)
    casts, by_cast = cast_list(files, zone)
    page = profile(by_cast[casts[0]["cast"]], report["summary"]["measurements"])
    return casts[0], {m["name"]: m["values"] for m in page["measurements"]}, page["depth_values"]


@pytest.mark.parametrize("seed", range(40))
def test_summaries_and_charts_agree_with_an_independent_count(seed):
    pick = random.Random(seed)
    casts, rows = {}, []
    for number in range(pick.randint(1, 8)):
        start = datetime(2024, pick.randint(1, 12), pick.randint(1, 28), pick.randint(0, 23), pick.randint(0, 59))
        lat, lon = (round(pick.uniform(38, 38.2), 4), round(pick.uniform(141, 141.2), 4)) if pick.random() < 0.7 else (None, None)
        depths = sorted(pick.sample(range(400), pick.randint(3, 30)))
        # At most every third value is a mark, so that the unit is never doubted.
        readings = [(start + timedelta(minutes=i), depth / 10, pick.choice([None, 99999, -999]) if i % 3 == 2 else round(pick.uniform(-2, 30), 3),
                     None if i and pick.random() < 0.3 else round(pick.uniform(20, 35), 3)) for i, depth in enumerate(depths)]
        casts[f"c{number}"] = (pick.choice(["A", "湾B", "C 1"]), lat, lon, readings)
    for cast, (station, lat, lon, readings) in casts.items():
        rows += [",".join("" if v is None else str(v) for v in (cast, station, time.strftime("%Y-%m-%d %H:%M"), depth, warm, salt, lat, lon))
                 for time, depth, warm, salt in readings]
    pick.shuffle(rows) if seed % 2 and all(t[0].date() == c[3][0][0].date() for c in casts.values() for t in c[3]) else None
    content = ("cast_id,station,date,depth_m,temp_c,salinity,lat,lon\n" + "\n".join(rows) + "\n").encode()
    zone = pick.choice(["Asia/Tokyo", "UTC"])
    report = check("ctd", {"profiles": content}, zone, PSU)
    every = [reading for cast in casts.values() for reading in cast[3]]
    expected = {"casts": len(casts), "stations": len({c[0] for c in casts.values()}), "depths": len(every), "max_depth": max(r[1] for r in every),
                "with_coordinates": sum(c[1] is not None for c in casts.values()),
                "first": str(min(r[0] for r in every).date()), "last": str(max(r[0] for r in every).date())}
    assert report["ok"] and {key: report["summary"][key] for key in expected} == expected
    listed, by_cast = cast_list({"profiles": content}, zone)
    assert len(listed) == len(casts)
    for cast in listed:
        station, lat, lon, readings = casts[cast["cast"]]
        assert cast == {"cast": cast["cast"], "station": station, "date": str(readings[0][0].date()), "lat": lat, "lon": lon,
                        "depths": len(readings), "max_depth": readings[-1][1]}
        page = profile(by_cast[cast["cast"]], report["summary"]["measurements"])
        assert page["depth_values"] == [r[1] for r in readings]
        assert {m["name"]: m["values"] for m in page["measurements"]} == {
            "temperature": [r[2] if r[2] is not None and -3 <= r[2] <= 45 else None for r in readings], "salinity": [r[3] for r in readings]}


@pytest.mark.parametrize("encoding", ["utf-8", "utf-8-sig", "cp932", "euc_jp"])
def test_a_japanese_logger_file_is_read_in_every_usual_encoding(encoding):
    content = "キャスト番号,観測点,観測日,水深(m),水温(℃),塩分\n1,女川湾,2024/6/1,1,16,33\n".encode(encoding)
    report = check("ctd", {"profiles": content}, None, PSU)
    assert report["ok"] and report["sites"] == [["女川湾", 1]]
    assert [(m["name"], m["unit"]) for m in report["summary"]["measurements"]] == [("depth_m", "m"), ("temperature", "°C"), ("salinity", "PSU")]


@pytest.mark.parametrize("rows, code", [
    (",,,m,degC,PSU\nC,S,2024-06-01,1,16,33\n", "bad_number"),  # a second header line with the units
    ("C,S,2024-06-01,-999,16,33\n", "negative_depth"),
    ("C,S,2024-06-01,1,inf,33\n", "bad_number"),
    ("C,S,2024-06-01 8:10 PM,1,16,33\n", "bad_date"),
    ("1,A,2024-06-01,1,16,33\n1,B,2024-06-01,1,16,33\n", "cast_two_stations"),  # cast numbers that start again at each station
])
def test_what_cannot_be_read_is_refused_with_its_reason(rows, code):
    report = run(rows)
    assert not report["ok"] and code in codes(report)


def test_a_time_with_its_own_zone_is_not_moved_by_the_chosen_one():
    for written in ("2024-06-02T08:10:00+09:00", "2024-06-01T23:10:00Z"):
        assert shown(f"C,S,{written},5,16,33\n")[0]["date"] == "2024-06-02"


@pytest.mark.xfail(strict=True, reason="Readings are only sorted by depth, so those of the way down and the way up alternate: the chart is a zigzag, and nothing says so")
def test_the_way_down_and_the_way_up_are_told_apart():
    down, up = [(1, 20), (5, 18), (9, 12)], [(8.9, 14), (4.9, 19), (0.9, 21)]
    rows = "".join(f"C,S,2024-06-01,{depth},{warm},33\n" for depth, warm in down + up)
    _, values, depths = shown(rows)
    # Either the order of the file is kept, as on OCEAN's own station pages, or the person is told.
    assert depths == [depth for depth, _ in down + up] or run(rows)["problems"]


@pytest.mark.xfail(strict=True, reason="-9.990e-29, which Sea-Bird software writes for a bad value, is drawn as 0 °C")
def test_the_bad_value_mark_of_sea_bird_files_is_not_a_measurement():
    assert shown("C,S,2024-06-01,1,16,33\nC,S,2024-06-01,2,-9.990e-29,33\nC,S,2024-06-01,3,15,33\n")[1]["temperature"] == [16.0, None, 15.0]


@pytest.mark.xfail(strict=True, reason="Of two depth columns the one that states a unit wins, even when it is the depth of the bottom")
@pytest.mark.parametrize("head", ["cast_id,station,date,Depth,Water depth (m),temp_c\n", "cast_id,station,date,深度(m),水深(m),temp_c\n"])
def test_the_depth_of_the_bottom_is_not_taken_for_the_depth_of_the_reading(head):
    report = run("C,S,2024-06-01,1,50,16\nC,S,2024-06-01,2,50,15\n", head, units={"depth_m": "m"})
    # Which one is meant can't be known, so asking is right too.
    assert not report["ok"] or report["summary"]["max_depth"] == 2


@pytest.mark.xfail(strict=True, reason="A known mark for no value in more than half the rows is read as a wrong unit, and the file is refused")
def test_a_sensor_that_was_mostly_off_does_not_block_the_file():
    report = run("".join(f"C,S,2024-06-01,{depth},16,{99999 if depth < 8 else 33}\n" for depth in range(1, 12)))
    assert "unit_does_not_fit" not in codes(report)


@pytest.mark.xfail(strict=True, reason="The list of casts takes the day of the first row, the summary the earliest one")
def test_a_cast_over_midnight_listed_from_the_bottom_up_has_one_day():
    rows = "C,S,2024-06-02 00:10,5,16,33\nC,S,2024-06-01 23:50,1,17,33\n"
    assert shown(rows)[0]["date"] == run(rows)["summary"]["first"]


# ---- Two accounts, and replacing files ----

def make(http, word, state, **who):
    dataset = post(http, "create", {"name": word + " casts", "kind": "ctd"}, **who).json()["dataset"]["id"]
    content = f"{HEAD}{word}-c,{word} st,2024-06-01,1,17,33\n".encode()
    assert upload(http, dataset, "profiles", content, **who).status_code == 200
    post(http, "update", {"id": dataset, "units": PSU}, **who)
    if state != "draft":
        assert post(http, "update", {"id": dataset, "status": "ready"}, **who).status_code == 200
    if state == "off":
        post(http, "update", {"id": dataset, "status": "off"}, **who)
    if state == "waiting":
        assert upload_new(http, dataset, "profiles", content, **who).json()["dataset"]["replacement"]
    if state == "deleted":
        post(http, "delete", {"id": dataset}, **who)
    return dataset


@pytest.mark.parametrize("state", ["draft", "ready", "off", "waiting", "deleted"])
def test_another_account_finds_and_changes_nothing(client, state):  # noqa: F811
    http, engine = client
    dataset = make(http, "Secret", state)
    opened = post(http, "casts", {"id": dataset})
    key = opened.json()["casts"][0]["key"] if opened.status_code == 200 else "0" * 16
    mine = make(http, "Mine", "ready", **OTHER)

    def kept():
        with engine.connect() as connection:
            return [tuple(row) for name in ("user_dataset", "user_dataset_file") for row in
                    connection.execute(text(f"SELECT * FROM {name} WHERE dataset_id = :id"), {"id": dataset})]
    before, content = kept(), {"role": "profiles", "filename": "x.csv", "content": "YSxi"}
    for name, body in (("get", {}), ("casts", {}), ("casts", {"key": key}), ("update", {"units": {"salinity": "g/kg"}}), ("update", {"status": "off"}),
                       ("update", {"status": "ready"}), ("update", {"name": "Mine"}), ("download", {"role": "profiles"}), ("upload", content),
                       ("upload", {**content, "replace": True}), ("replace", {"action": "check", "units": {"salinity": "g/kg"}}),
                       ("replace", {"action": "use"}), ("replace", {"action": "cancel"})):
        answer = post(http, name, {"id": dataset, **body}, **OTHER)
        assert answer.status_code == 404 and "Secret" not in answer.text, name
    assert post(http, "delete", {"id": dataset}, **OTHER).json() == {"deleted": False}
    assert post(http, "casts", {"id": mine, "key": key}, **OTHER).status_code == 404  # a key belongs to one dataset
    assert "Secret" not in post(http, "list", **OTHER).text
    assert kept() == before


def test_the_unit_and_zone_of_waiting_files_leave_the_dataset_as_it_is_until_they_are_used(client):  # noqa: F811
    http, _ = client
    dataset = make(http, "A", "ready")
    before = post(http, "casts", {"id": dataset}).json()
    upload_new(http, dataset, "profiles", (HEAD + "B,S,2024-06-02 08:00,2,15,34\n").encode())
    waiting = post(http, "replace", {"id": dataset, "action": "check", "time_zone": "Asia/Tokyo", "units": {"salinity": "g/kg"}}).json()["dataset"]
    assert waiting["replacement"]["report"]["ok"] and post(http, "casts", {"id": dataset}).json() == before
    assert post(http, "replace", {"id": dataset, "action": "use"}).status_code == 200
    after = post(http, "casts", {"id": dataset}).json()
    assert [(c["cast"], c["date"]) for c in after["casts"]] == [("B", "2024-06-02")]
    assert after["profile"]["measurements"][1] == {"name": "salinity", "unit": "g/kg", "values": [34.0]}
