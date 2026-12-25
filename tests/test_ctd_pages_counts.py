"""OCEAN's CTD station pages against a count made without pandas, over the same (invented) parquet files."""
from collections import defaultdict
import random
from statistics import median

from fastapi import FastAPI
from fastapi.testclient import TestClient
import pandas as pd
import pyarrow.parquet as parquet
import pytest

from api import ctd_routes

MEASURES = ["temperature_c", "salinity", "do_percent", "do_mg_l", "chl_a", "turbidity", "sigma_t", "density", "pH"]


def write(folder, seed):
    pick, profiles, casts = random.Random(seed), [], []
    for number in range(25):
        area, station = pick.choice(["Onagawa", "Mutsu"]), pick.choice(["s1", "s2", "s10"])
        date = pd.Timestamp(2024, pick.randint(1, 12), pick.randint(1, 28))
        off = set(pick.sample(MEASURES, 3))  # not measured in this cast
        depths = [round(pick.uniform(0, 5), 3) for _ in range(pick.randint(1, 25))]
        depths = sorted(depths) if pick.random() < 0.7 else depths
        for depth in depths:
            profiles.append({"cast_id": f"c{number}", "area": area, "station": station, "date": date, "depth": depth, **{
                m: None if m in off else 99999.0 if pick.random() < 0.1 else round(pick.uniform(-5, 40), 3) for m in MEASURES}})
        casts.append({"cast_id": f"c{number}", "area": area, "station": station, "date": date, "max_depth_m": max(depths), "observations": len(depths)})
    pd.DataFrame(profiles).astype(dict.fromkeys(MEASURES, float)).to_parquet(folder / "ctd_profiles.parquet")
    pd.DataFrame(casts).to_parquet(folder / "ctd_casts.parquet")


def value(cell):
    return None if cell is None or cell != cell or cell == 99999 else cell


def near(shown, counted, digits):
    return shown is counted if shown is None or counted is None else abs(shown - counted) <= 0.51 * 10 ** -digits


@pytest.mark.parametrize("seed", range(4))
def test_every_number_on_the_pages_can_be_counted_again(tmp_path, monkeypatch, seed):
    write(tmp_path, seed)
    monkeypatch.setenv(ctd_routes.DATA_ENV, str(tmp_path))
    app = FastAPI()
    app.include_router(ctd_routes.router)
    http = TestClient(app)
    rows, stations = defaultdict(list), defaultdict(list)
    for row in parquet.read_table(tmp_path / "ctd_profiles.parquet").to_pylist():
        rows[row["cast_id"]].append(row)
    for cast in parquet.read_table(tmp_path / "ctd_casts.parquet").to_pylist():
        stations[f"{cast['area']}:{cast['station']}"].append(cast)

    listing = http.post("/catalogue/ctd/stations", json={}).json()
    assert (listing["coverage"]["casts"], listing["coverage"]["stations"]) == (25, len(stations)) and {s["id"] for s in listing["stations"]} == set(stations)
    for shown in listing["stations"]:
        casts = sorted(stations[shown["id"]], key=lambda c: (c["date"], c["cast_id"]))
        here = [row for cast in casts for row in rows[cast["cast_id"]]]
        assert (shown["casts"], shown["readings"], shown["first"], shown["last"]) == (len(casts), len(here), str(casts[0]["date"].date()), str(casts[-1]["date"].date()))
        assert near(shown["depth_min"], min(r["depth"] for r in here), 2) and near(shown["depth_max"], max(r["depth"] for r in here), 2)
        with_values = {m: sum(any(value(r[m]) is not None for r in rows[c["cast_id"]]) for c in casts) for m in MEASURES}
        assert {m["id"]: m["casts"] for m in shown["measures"]} == {m: n for m, n in with_values.items() if n}
        page = http.post("/catalogue/ctd/station", json={"id": shown["id"]}).json()
        assert [c["id"] for c in page["cast_list"]] == [c["cast_id"] for c in casts]
        for measure, points in page["near_surface"]["series"].items():
            assert [p["cast"] for p in points] == [c["cast_id"] for c in casts]
            for point in points:
                found = [v for r in rows[point["cast"]] if r["depth"] <= 2 and (v := value(r[measure])) is not None]
                assert point["n"] == len(found)
                for name, counted in (("median", median), ("min", min), ("max", max)):
                    assert near(point[name], counted(found) if found else None, 4)
        for cast in casts:
            readings, one = rows[cast["cast_id"]], http.post("/catalogue/ctd/cast", json={"station": shown["id"], "id": cast["cast_id"]}).json()
            depths = [r["depth"] for r in readings]
            assert one["readings"] == len(readings) and one["one_way"] == (depths == sorted(depths))
            assert all(near(a, b, 3) for a, b in zip(one["depth"], depths, strict=True))
            assert {m["id"] for m in one["measures"]} == {m for m in MEASURES if any(value(r[m]) is not None for r in readings)}
            for measure in one["measures"]:
                assert all(near(a, value(r[measure["id"]]), 4) for a, r in zip(measure["values"], readings, strict=True))
