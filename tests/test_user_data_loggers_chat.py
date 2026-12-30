"""A person's own temperature loggers in Ask OCEAN: summaries by day or month, only when switched on, never mixed (no model, invented files)."""
from types import SimpleNamespace

import pytest

from api.user_data_chat import switched_on
from assistant import figures
from assistant.agent import OWN_CTD_SYSTEM, OWN_LOGGER_SYSTEM, OWN_SYSTEM, own_system
from assistant.own_data import EDNA_TOOLS, LOGGER_GROUPS, LOGGER_LIMITS, LOGGER_TOOLS, OwnTools, Unavailable
from tests.test_assistant_tools import tools as ocean  # noqa: F401  (fixture)
from tests.test_user_data import OTHER, client, independent, post, upload  # noqa: F401  (fixtures)
from tests.test_user_data_chat import assistant, dataset as edna_dataset  # noqa: F401  (fixture)
from tests.test_user_data_loggers import saved, series
from tests.test_user_data_privacy import person

TWO = ("site,time,temperature_c,logger_id,depth_m,lat,lon\nMock Pier,2024-06-30 08:00,16,A,2,38.3,141.5\nMock Pier,2024-06-30 20:00,18,A,2,38.3,141.5\nMock Pier,2024-07-01 08:00,20,A,2,38.3,141.5\n"
       "Mock Pier,2024-07-01 08:00,14,B,10,38.3,141.5\nMock Point,2024-07-01 08:00,22,C,,,\n")


@pytest.fixture
def factory(client):  # noqa: F811
    return client[0].app.state.chat_session_factory


def own(client, factory, ocean, content=TWO, **more):  # noqa: F811
    dataset = saved(client[0], content, **more)
    post(client[0], "update", {"id": dataset, "chat": True, "details": {"time_zone": "Asia/Tokyo", "method": "Invented logger", "notes": "secret", "collected_by": "someone"}})
    return dataset, OwnTools(switched_on(factory, person(client[1], "subject-1")), ocean)


def only(result):
    assert len(result["datasets"]) == 1, result
    return result["datasets"][0]


def test_only_datasets_in_use_and_switched_on_take_part(client, factory, ocean):  # noqa: F811
    dataset = saved(client[0], TWO)
    assert switched_on(factory, person(client[1], "subject-1")) == []
    post(client[0], "update", {"id": dataset, "chat": True})
    [found] = switched_on(factory, person(client[1], "subject-1"))
    assert found.kind == "logger" and switched_on(factory, person(client[1], "subject-2")) == []
    post(client[0], "update", {"id": dataset, "chat": False})  # after the question began, before its file is read
    with pytest.raises(Unavailable):
        found.load()
    assert "can't be read" in OwnTools([found], ocean).my_logger_temperature()["error"]


def test_what_loggers_there_are(client, factory, ocean):  # noqa: F811
    _, mine = own(client, factory, ocean)
    assert set(mine.functions) == {"my_datasets", *LOGGER_TOOLS} and "Temperature loggers" in mine.descriptions["my_datasets"]
    row, result = only(mine.my_datasets()), mine.my_datasets()
    assert (row["type"], row["loggers"], row["sites"], row["first"], row["last"], row["days_counted_in"]) == ("temperature loggers", 3, 2, "2024-06-30", "2024-07-01", "UTC+09:00")
    assert row["each_logger"][0] == {"site": "Mock Pier", "logger": "A", "depth_m": 2.0, "lat": 38.3, "lon": 141.5, "first": "2024-06-30", "last": "2024-07-01", "readings": 3, "mean": 18.0, "min": 16.0, "max": 20.0}
    assert result["limits"] == LOGGER_LIMITS and row["method_as_described_by_the_person"] == "Invented logger"
    assert "secret" not in str(result) and "someone" not in str(result)
    assert figures.build_own("my_datasets", {}, result, mine) == [] == figures.build_own("my_logger_temperature", {}, mine.my_logger_temperature(), mine)


def test_temperatures_by_month_and_day_each_logger_apart(client, factory, ocean):  # noqa: F811
    _, mine = own(client, factory, ocean)
    month = only(mine.my_logger_temperature(site="mock  pier"))
    assert (month["site"], month["unit"], month["group_by"], [one["logger"] for one in month["loggers"]]) == ("Mock Pier", "°C", "month", ["A", "B"])
    first = month["loggers"][0]
    assert first["groups"] == [{"period": "2024-06", "mean": 17.0, "days": 1, "readings": 2, "min": 16.0, "max": 18.0}, {"period": "2024-07", "mean": 20.0, "days": 1, "readings": 1, "min": 20.0, "max": 20.0}]
    assert (first["mean"], first["days_with_readings"], first["readings"]) == (18.0, 2, 3)  # of readings, not of months
    july = only(mine.my_logger_temperature(date_from="2024-07-01", date_to="2024-07-31", group_by="day"))
    assert [(one["site"], one["groups"][0]["period"], one["readings"]) for one in july["loggers"]] == [("Mock Pier", "2024-07-01", 1), ("Mock Pier", "2024-07-01", 1), ("Mock Point", "2024-07-01", 1)]
    assert "days" not in july["loggers"][0]["groups"][0]
    none = only(mine.my_logger_temperature(date_from="2025-01-01"))
    assert "No logger readings" in none["error"] and none["last"] == "2024-07-01"
    assert only(mine.my_logger_temperature(site="Nowhere"))["your_sites"] == ["Mock Pier", "Mock Point"]
    assert "Several of your sites" in only(mine.my_logger_temperature(site="mock p"))["error"]


def test_the_coldest_and_warmest_day_are_given_also_where_days_are_not_listed(client, factory, ocean):  # noqa: F811
    _, mine = own(client, factory, ocean, series(24 * 400, lambda i: 15 - 2 * (i // 24 == 300) + 3 * (i // 24 in (310, 320))))
    logger, = only(mine.my_logger_temperature())["loggers"]
    assert (logger["coldest_day"]["date"], logger["coldest_day"]["daily_mean"]) == ("2025-03-28", 13.0)
    assert logger["warmest_day"] == {"date": "2025-04-07", "daily_mean": 18.0, "readings": 24, "other_days_with_this_mean": 1}


def test_a_long_answer_is_cut_short_and_says_so(client, factory, ocean):  # noqa: F811
    _, mine = own(client, factory, ocean, series(24 * 400))
    row = only(mine.my_logger_temperature(group_by="day"))
    assert len(row["loggers"][0]["groups"]) == LOGGER_GROUPS and row["not_shown"]["groups"] == row["loggers"][0]["days_with_readings"] - LOGGER_GROUPS
    assert len(str(mine.my_logger_temperature(group_by="day"))) < 24_000
    assert "not_shown" not in only(mine.my_logger_temperature())


def test_until_a_month_includes_all_of_it(client, factory, ocean):  # noqa: F811
    _, mine = own(client, factory, ocean, series(24 * 40))
    assert only(mine.my_logger_temperature(date_to="2024-06"))["loggers"][0]["last"] == "2024-06-30"
    assert only(mine.my_logger_temperature(date_to="June 2024"))["loggers"][0]["last"] == "2024-06-30"
    assert only(mine.my_logger_temperature(date_to="2024"))["loggers"][0]["last"] == "2024-07-10"
    assert only(mine.my_logger_temperature(date_to="2024-06-02"))["loggers"][0]["last"] == "2024-06-02"


def test_lists_that_are_cut_say_so(client, factory, ocean):  # noqa: F811
    _, mine = own(client, factory, ocean, "site,time,temperature_c\n" + "".join(f"P{i:02},2024-06-01 10:00,16\n" for i in range(40)))
    row = only(mine.my_datasets())
    assert len(row["each_logger"]) == 30 and row["loggers"] == 40 and row["not_shown"]["each_logger"] == 10
    names = only(mine.my_logger_temperature(site="nowhere"))
    assert len(names["your_sites"]) == 30 and names["not_shown"]["your_sites"] == 10


def test_other_kinds_are_told_apart(client, factory, ocean):  # noqa: F811
    _, mine = own(client, factory, ocean, name="Bay loggers")
    both = OwnTools([*mine.datasets, edna_dataset()], ocean)
    assert {*LOGGER_TOOLS, *EDNA_TOOLS} <= set(both.functions)
    fish = next(d.name for d in both.datasets if d.kind == "edna")
    assert "holds eDNA samples, not temperature logger data. Use my_samples" in both.my_logger_temperature(fish)["error"]
    assert "holds temperature logger data, not eDNA samples. Use my_logger_temperature" in both.my_samples("Bay loggers")["error"]


def test_the_model_is_told_only_about_the_kinds_switched_on():
    def told(edna=0, ctd=0, logger=0):
        return own_system(SimpleNamespace(edna=edna, ctd=ctd, logger=logger, satellite=False))
    assert told(logger=2) == OWN_LOGGER_SYSTEM.format(count=2)
    assert "temperature loggers" not in told(edna=1, ctd=1)
    assert told(edna=1, ctd=1, logger=1) == told(edna=1, ctd=1) + told(logger=1)
    assert all(name in OWN_LOGGER_SYSTEM for name in LOGGER_TOOLS) and OWN_SYSTEM and OWN_CTD_SYSTEM


def test_the_lookup_can_be_declared_to_the_model(client, factory, ocean, assistant):  # noqa: F811
    _, mine = own(client, factory, ocean)
    declared = {d.name for d in assistant._config(mine).tools[0].function_declarations}
    assert "my_logger_temperature" in declared
