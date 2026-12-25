"""CTD station pages and their routes, on a tiny invented data set."""
from pathlib import Path

from fastapi import FastAPI
from fastapi.testclient import TestClient
import pandas as pd
import pytest

from api import ctd_routes
from assistant.ctd_pages import CtdPages
from assistant.tools import LIMITS, OceanData

# (area, station, cast, date, [(depth, temperature, salinity, oxygen mg/L), ...])
CASTS = [
    ("Onagawa", "s2", "c1", "2024-01-18", [(0.0, 9.0, 0.5, None), (1.0, 10.0, 33.0, None), (2.0, 10.2, 33.2, None), (2.5, 30.0, 34.0, None)]),
    ("Onagawa", "s2", "c2", "2024-03-01", [(0.0, 8.0, 99999.0, 8.1), (1.0, 8.4, 99999.0, 99999.0)]),
    ("Onagawa", "s11", "c3", "2024-02-01", [(0.0, 7.0, 33.0, None), (3.0, 6.5, 33.1, None), (0.5, 6.9, 33.0, None)]),
    ("Mutsu", "s2", "c4", "2025-01-01", [(0.0, 5.0, 32.0, None)]),
]


def write(folder: Path) -> Path:
    folder.mkdir(parents=True)
    rows = [{"cast_id": cast, "area": area, "station": station, "date": pd.Timestamp(day), "depth": depth,
             "temperature_c": t, "salinity": s, "do_mg_l": o, "pH": None}
            for area, station, cast, day, readings in CASTS for depth, t, s, o in readings]
    profiles = pd.DataFrame(rows).astype({"do_mg_l": float, "pH": float})
    casts = profiles.groupby(["cast_id", "area", "station", "date"], as_index=False).agg(
        max_depth_m=("depth", "max"), observations=("depth", "size"))
    casts.to_parquet(folder / "ctd_casts.parquet")
    profiles.to_parquet(folder / "ctd_profiles.parquet")
    return folder


@pytest.fixture
def data(tmp_path: Path) -> Path:
    return write(tmp_path / "d")


@pytest.fixture
def pages(data) -> CtdPages:
    return CtdPages.ocean(OceanData(data))


def test_stations_are_an_area_and_a_name_together(pages):
    listing = pages.stations()
    assert listing["coverage"] == {"casts": 4, "stations": 3, "areas": 2, "first": "2024-01-18", "last": "2025-01-01"}
    assert [s["id"] for s in listing["stations"]] == ["Mutsu:s2", "Onagawa:s2", "Onagawa:s11"]
    row = listing["stations"][1]
    assert (row["casts"], row["first"], row["last"], row["depth_min"], row["depth_max"]) == (2, "2024-01-18", "2024-03-01", 0.0, 2.5)
    assert row["measures"] == [{"id": "temperature_c", "unit": "°C", "casts": 2}, {"id": "salinity", "unit": None, "casts": 1},
                               {"id": "do_mg_l", "unit": "mg/L", "casts": 1}]
    assert listing["limits"] == LIMITS["ctd"] and listing["sources"][0]["id"] == "ctd-stations"


def test_near_surface_is_a_median_with_its_count_and_missing_casts_stay_as_gaps(pages):
    page = pages.station("Onagawa:s2")
    assert [c["id"] for c in page["cast_list"]] == ["c1", "c2"]
    assert page["cast_list"][1]["measures"] == ["temperature_c", "do_mg_l"]
    assert page["near_surface"]["depth_m"] == 2.0
    # The reading at 2.5 m is not near the surface, and one bad first reading does not move the median.
    assert page["near_surface"]["series"]["salinity"] == [
        {"cast": "c1", "date": "2024-01-18", "n": 3, "median": 33.0, "min": 0.5, "max": 33.2},
        {"cast": "c2", "date": "2024-03-01", "n": 0, "median": None, "min": None, "max": None}]
    assert page["near_surface"]["series"]["temperature_c"][0]["n"] == 3
    assert pages.station("Onagawa:s99") is None and pages.station("s2") is None


def test_a_cast_keeps_every_reading_in_recorded_order_and_no_reading_codes_as_missing(pages):
    cast = pages.cast("Onagawa:s2", "c2")
    assert cast["depth"] == [0.0, 1.0] and cast["one_way"]
    assert {m["id"]: m["values"] for m in cast["measures"]} == {"temperature_c": [8.0, 8.4], "do_mg_l": [8.1, None]}
    returning = pages.cast("Onagawa:s11", "c3")
    assert returning["depth"] == [0.0, 3.0, 0.5] and not returning["one_way"]
    assert pages.cast("Mutsu:s2", "c2") is None and pages.cast("Onagawa:s2", "nope") is None


def test_another_set_of_casts_brings_its_own_units_limits_and_sources(data):
    ocean = OceanData(data)
    page = CtdPages(ocean.casts, ocean.profiles, units={"salinity": "PSU"}, limits=("Mine",)).station("Mutsu:s2")
    assert page["measures"] == [{"id": "salinity", "unit": "PSU", "casts": 1}]
    assert page["limits"] == ["Mine"] and page["sources"] == []


def test_routes_validate_and_answer(data, monkeypatch):
    monkeypatch.setenv(ctd_routes.DATA_ENV, str(data))
    app = FastAPI()
    app.include_router(ctd_routes.router)
    http = TestClient(app)
    assert len(http.post("/catalogue/ctd/stations", json={}).json()["stations"]) == 3
    assert http.post("/catalogue/ctd/station", json={"id": "Onagawa:s2"}).json()["casts"] == 2
    assert http.post("/catalogue/ctd/cast", json={"station": "Onagawa:s2", "id": "c1"}).json()["readings"] == 4
    assert http.post("/catalogue/ctd/station", json={"id": "Nowhere"}).status_code == 404
    assert http.post("/catalogue/ctd/cast", json={"station": "Mutsu:s2", "id": "c1"}).status_code == 404
    assert http.post("/catalogue/ctd/station", json={"id": 3}).status_code == 422
    assert http.post("/catalogue/ctd/cast", json={"id": "c1"}).status_code == 422
    assert http.post("/catalogue/ctd/stations", json={"extra": 1}).status_code == 422
    (data / "ctd_profiles.parquet").unlink()
    assert http.post("/catalogue/ctd/stations", json={}).status_code == 503


def test_every_route_is_allowed_through_the_host_auth_and_proxy():
    from api import v1_host
    from api.auth import route_permission
    proxy = (Path(__file__).resolve().parents[1] / "frontend-v1/hosting/lib/proxy.ts").read_text()
    assert ctd_routes.PATHS == {route.path for route in ctd_routes.router.routes}
    for path in ctd_routes.PATHS:
        assert path in v1_host.READ_POST_PATHS and f'"{path}"' in proxy
        assert route_permission("POST", path) == "data:read" and route_permission("GET", path) is None


def test_the_chat_leaves_out_the_no_reading_code_too(data):
    from assistant.tools import Tools
    result = Tools(OceanData(data)).ctd_profiles(area="Onagawa", variable="do_mg_l")
    assert (result["observations"], result["groups"][0]["mean"], result["groups"][0]["max"]) == (1, 8.1, 8.1)
