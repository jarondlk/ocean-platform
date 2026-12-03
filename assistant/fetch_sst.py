"""Add satellite SST at each eDNA sample's place and day.

    python -m assistant.fetch_sst --data data/assistant

Source: MUR SST v4.1 (JPL, 0.01 degree, daily foundation SST), read from
NOAA CoastWatch ERDDAP (``jplMURSST41``). For each sample with coordinates it
reads a +-0.05 degree box on the sample's UTC day and keeps the nearest ocean
cell, so coastal sites whose own cell is land still get a value, with the
distance recorded. Responses are cached, so an interrupted run resumes.
"""
from __future__ import annotations

import argparse
import concurrent.futures
import csv
import io
import json
import math
from pathlib import Path

import httpx
import pandas as pd

ERDDAP = "https://coastwatch.pfeg.noaa.gov/erddap/griddap/jplMURSST41.csv"
BOX = 0.05


def _km(lat1, lon1, lat2, lon2):
    dlat, dlon = math.radians(lat2 - lat1), math.radians(lon2 - lon1)
    a = math.sin(dlat / 2) ** 2 + math.cos(math.radians(lat1)) * math.cos(math.radians(lat2)) * math.sin(dlon / 2) ** 2
    return 6371 * 2 * math.asin(math.sqrt(a))


def nearest(day: str, lat: float, lon: float, client: httpx.Client) -> dict:
    query = (f"analysed_sst[({day}T09:00:00Z)][({lat - BOX:.4f}):({lat + BOX:.4f})]"
             f"[({lon - BOX:.4f}):({lon + BOX:.4f})]")
    response = client.get(ERDDAP + "?" + query, timeout=90)
    if response.status_code == 404:  # ERDDAP: no data in the request
        return {"sst_c": None, "sst_lat": None, "sst_lon": None, "distance_km": None}
    response.raise_for_status()
    rows = list(csv.reader(io.StringIO(response.text)))[2:]
    cells = [(float(r[1]), float(r[2]), float(r[3])) for r in rows if r[3] not in ("", "NaN")]
    if not cells:
        return {"sst_c": None, "sst_lat": None, "sst_lon": None, "distance_km": None}
    best = min(cells, key=lambda c: _km(lat, lon, c[0], c[1]))
    return {"sst_c": round(best[2], 3), "sst_lat": best[0], "sst_lon": best[1],
            "distance_km": round(_km(lat, lon, best[0], best[1]), 2)}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--data", type=Path, default=Path("data/assistant"))
    parser.add_argument("--workers", type=int, default=6)
    args = parser.parse_args()
    samples = pd.read_parquet(args.data / "edna_samples.parquet")
    wanted = samples.dropna(subset=["lat", "lon"])
    keys = sorted({(t.strftime("%Y-%m-%d"), round(la, 5), round(lo, 5))
                   for t, la, lo in zip(wanted.collected_utc, wanted.lat, wanted.lon)})
    cache_path = args.data / "sst_cache.jsonl"
    cache = {}
    if cache_path.exists():
        for line in cache_path.read_text().splitlines():
            item = json.loads(line)
            cache[(item["day"], item["lat"], item["lon"])] = item
    todo = [k for k in keys if k not in cache]
    print(f"{len(keys)} place-days, {len(todo)} to fetch", flush=True)
    with httpx.Client(headers={"User-Agent": "ocean-assistant-sst/1.0"}) as client, \
            cache_path.open("a") as out, concurrent.futures.ThreadPoolExecutor(args.workers) as pool:
        futures = {pool.submit(nearest, *k, client): k for k in todo}
        for done, future in enumerate(concurrent.futures.as_completed(futures), 1):
            day, lat, lon = futures[future]
            try:
                item = {"day": day, "lat": lat, "lon": lon, **future.result()}
            except Exception as error:  # keep going; a rerun retries it
                print("failed", day, lat, lon, type(error).__name__, flush=True)
                continue
            cache[(day, lat, lon)] = item
            out.write(json.dumps(item) + "\n")
            if done % 200 == 0:
                out.flush()
                print(done, "fetched", flush=True)
    frame = pd.DataFrame(cache.values())
    joined = wanted.assign(day=wanted.collected_utc.dt.strftime("%Y-%m-%d"),
                           lat_r=wanted.lat.round(5), lon_r=wanted.lon.round(5))
    joined = joined.merge(frame, left_on=["day", "lat_r", "lon_r"], right_on=["day", "lat", "lon"],
                          how="left", suffixes=("", "_cache"))
    out = joined[["sample_id", "day", "sst_c", "sst_lat", "sst_lon", "distance_km"]]
    out.to_parquet(args.data / "edna_sst.parquet", index=False)
    print(json.dumps({"samples": len(out), "with_sst": int(out.sst_c.notna().sum()),
                      "median_distance_km": float(out.distance_km.median())}, indent=2))


if __name__ == "__main__":
    main()
