"""Daily MUR SST at one representative ocean point for each named area.

    python -m assistant.fetch_area_sst --data data/assistant

The point is the ocean grid cell nearest the average position of the area's
eDNA sample sites (or the box centre when it has none). Each year is one
ERDDAP request, cached in ``area_sst_cache/``. Days the server does not return
are missing days; NaN values are kept as missing too.
"""
from __future__ import annotations

import argparse
import concurrent.futures
import csv
import io
import json
from pathlib import Path

import httpx
import pandas as pd

from assistant.fetch_sst import ERDDAP, nearest
from assistant.places import AREAS

YEARS = range(2017, 2024)


def ocean_point(name, samples, client):
    _, s, n, w, e = AREAS[name]
    inside = samples[samples.lat.between(s, n) & samples.lon.between(w, e)].drop_duplicates(["lat", "lon"])
    lat, lon = (inside.lat.mean(), inside.lon.mean()) if len(inside) else ((s + n) / 2, (w + e) / 2)
    for box in (0.05, 0.15, 0.4):
        found = nearest_box("2021-06-01", lat, lon, box, client)
        if found:
            return found
    return None


def nearest_box(day, lat, lon, box, client):
    import assistant.fetch_sst as single
    saved, single.BOX = single.BOX, box
    try:
        result = nearest(day, lat, lon, client)
    finally:
        single.BOX = saved
    return (result["sst_lat"], result["sst_lon"]) if result["sst_c"] is not None else None


def year_series(lat, lon, year, client):
    query = f"analysed_sst[({year}-01-01T09:00:00Z):({year}-12-31T09:00:00Z)][({lat:.3f})][({lon:.3f})]"
    response = client.get(ERDDAP + "?" + query, timeout=300)
    response.raise_for_status()
    rows = list(csv.reader(io.StringIO(response.text)))[2:]
    return [{"day": r[0][:10], "sst_c": None if r[3] in ("", "NaN") else float(r[3])} for r in rows]


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--data", type=Path, default=Path("data/assistant"))
    args = parser.parse_args()
    cache = args.data / "area_sst_cache"
    cache.mkdir(exist_ok=True)
    samples = pd.read_parquet(args.data / "edna_samples.parquet")
    samples = samples[~samples.is_control].dropna(subset=["lat"])
    with httpx.Client(headers={"User-Agent": "ocean-assistant-sst/1.0"}) as client:
        points = {}
        for name in AREAS:
            path = cache / f"{name}.point.json"
            if not path.exists():
                path.write_text(json.dumps(ocean_point(name, samples, client)))
            points[name] = json.loads(path.read_text())
            print(name, points[name], flush=True)
        jobs = [(name, year) for name, point in points.items() if point for year in YEARS
                if not (cache / f"{name}.{year}.json").exists()]
        with concurrent.futures.ThreadPoolExecutor(4) as pool:
            futures = {pool.submit(year_series, *points[name], year, client): (name, year) for name, year in jobs}
            for future in concurrent.futures.as_completed(futures):
                name, year = futures[future]
                try:
                    (cache / f"{name}.{year}.json").write_text(json.dumps(future.result()))
                    print("done", name, year, flush=True)
                except Exception as error:
                    print("failed", name, year, type(error).__name__, flush=True)
    rows = []
    for name, point in points.items():
        if not point:
            continue
        for year in YEARS:
            path = cache / f"{name}.{year}.json"
            if path.exists():
                rows += [{"area": name, "lat": point[0], "lon": point[1], **r} for r in json.loads(path.read_text())]
    frame = pd.DataFrame(rows)
    frame["day"] = pd.to_datetime(frame["day"])
    frame.to_parquet(args.data / "area_sst.parquet", index=False)
    print(frame.groupby("area").sst_c.agg(["size", "count"]).to_string())


if __name__ == "__main__":
    main()
