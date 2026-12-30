"""The casts of a person's own CTD dataset, and the profile of one, for the dataset's page. Pure: no storage, network or cached data.

Only what the check accepted is shown: values the sea can't have are left out, as the check says. Rows
stay as they are otherwise: nothing is averaged, converted or filled in.
"""
from __future__ import annotations

from collections import defaultdict

from api.user_data_checks import _number, _Report, parse_time, place, written_day
from api.user_data_layouts import CHOICES, read_profiles, reading

MAX_CASTS = 2000  # listed; the page says when there are more
MAX_POINTS = 2000  # depths sent for one chart, which is far narrower than this


def cast_list(files: dict[str, bytes], zone: str | None) -> tuple[list[dict], dict[str, list]]:
    """(the casts, oldest first, {cast id: its rows})."""
    read = read_profiles(files["profiles"], _Report(), files.get(CHOICES, {}).get("profiles"))
    rows = defaultdict(list)
    for _, record in read[0] if read else []:
        rows[record["cast_id"]].append(record)
    casts = []
    for cast, records in rows.items():
        time, when = min(((t, when) for when in {r["date"] for r in records} if (t := parse_time(when, zone)[0])), default=(None, ""))
        points = [(_number(r.get("lat", "")), _number(r.get("lon", ""))) for r in records]
        lat, lon = place([p for p in points if None not in p]) or (None, None)
        casts.append({"cast": cast, "station": records[0]["station"], "date": time and written_day(time, zone, when), "lat": lat, "lon": lon,
                      "depths": len(records), "max_depth": max(_number(r["depth_m"]) or 0 for r in records)})
    return sorted(casts, key=lambda c: (c["date"] or "", c["station"], c["cast"])), rows


def in_order(records: list[dict]) -> list[dict]:
    """One cast's rows in the order of the file, so that the way down and the way up stay apart. Rows in no order are sorted by depth."""
    depths = [_number(r["depth_m"]) or 0 for r in records]
    way = sum(abs(b - a) for a, b in zip(depths, depths[1:]))
    return records if way <= 3 * (max(depths) - min(depths)) else sorted(records, key=lambda r: _number(r["depth_m"]) or 0)


def profile(records: list[dict], measurements: list[dict]) -> dict:
    """One cast's values by depth. `measurements`: as the check lists them."""
    ordered = in_order(records)
    step = -(-len(ordered) // MAX_POINTS)
    if step > 1:
        ordered = [*ordered[:-1:step], ordered[-1]]
    return {"every": step, "depth_values": [_number(r["depth_m"]) for r in ordered],
            "measurements": [{"name": m["name"], "unit": m["unit"], "values": [reading(r.get(m["name"], ""), m["name"], m["unit"]) for r in ordered]}
                             for m in measurements if m["name"] != "depth_m" and m["values"]]}
