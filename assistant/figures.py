"""Charts and maps for chat answers, built straight from tool results.

The model never writes chart data: after each tool call, `build` looks at the
tool's own result and returns a small figure when one fits, or None. Figures
are data only (no text from the model); the browser draws and labels them.

Kinds:
  share  share of samples with a taxon per year, month, season or SST half
  map    eDNA sampling points (samples, or samples with a taxon by site)
  sst    monthly or yearly mean satellite SST for a named area
"""
from __future__ import annotations

import math

from assistant.edna_pages import site_id

MAX_FIGURES = 3
MAX_COLUMNS = 60
MAX_POINTS = 150
SHARE_GROUPS = ("year", "month", "season")


def _int(value) -> int | None:
    try:
        number = int(value)
    except (TypeError, ValueError):
        return None
    return number if number >= 0 else None


def _float(value, digits: int) -> float | None:
    try:
        number = float(value)
    except (TypeError, ValueError):
        return None
    return None if math.isnan(number) or math.isinf(number) else round(number, digits)


def _coords(lat, lon) -> tuple[float, float] | None:
    lat, lon = _float(lat, 4), _float(lon, 4)
    if lat is None or lon is None or not (-90 <= lat <= 90 and -180 <= lon <= 180):
        return None
    return lat, lon


def _share(args: dict, result: dict) -> dict | None:
    by = args.get("group_by")
    if by not in SHARE_GROUPS or not result.get("taxon"):
        return None
    columns = []
    for row in result.get("groups") or []:
        samples, detected = _int(row.get("samples")), _int(row.get("detected"))
        if row.get(by) is None or samples is None or detected is None:
            continue
        columns.append({"key": str(row[by])[:40], "samples": samples, "detected": detected})
    if len(columns) < 2:
        return None
    return {"kind": "share", "by": by, "taxon": str(result["taxon"])[:160], "columns": columns[:MAX_COLUMNS]}


def _sst_split(result: dict) -> dict | None:
    split = _float(result.get("split_at_c"), 2)
    columns = []
    for row in result.get("groups") or []:
        samples, detected = _int(row.get("samples")), _int(row.get("samples_with_taxon"))
        if row.get("group") in ("cooler", "warmer") and samples and detected is not None:
            columns.append({"key": row["group"], "samples": samples, "detected": detected})
    if len(columns) != 2 or split is None or not result.get("taxon"):
        return None
    return {"kind": "share", "by": "sst", "taxon": str(result["taxon"])[:160], "split_at_c": split, "columns": columns}


def _site_map(result: dict, data) -> dict | None:
    if not result.get("taxon"):
        return None
    # One point per place, as on the site pages: "2020-Asamushi" and "2021-Asamushi" are one site.
    samples = data.samples.assign(site_id=data.samples.site.map(site_id))
    places = samples.groupby("site_id")[["lat", "lon"]].median()
    merged: dict[str, dict] = {}
    for row in result.get("groups") or []:
        site, samples_n, detected = row.get("site"), _int(row.get("samples")), _int(row.get("detected"))
        if not isinstance(site, str) or samples_n is None or detected is None:
            continue
        sid = site_id(site)
        if sid not in places.index:
            continue
        where = _coords(places.at[sid, "lat"], places.at[sid, "lon"])
        if where:
            point = merged.setdefault(sid, {"label": sid[:120], "lat": where[0], "lon": where[1], "samples": 0, "detected": 0})
            point["samples"] += samples_n
            point["detected"] += detected
    if not merged:
        return None
    return {"kind": "map", "taxon": str(result["taxon"])[:160], "points": list(merged.values())[:MAX_POINTS]}


def _sample_map(result: dict) -> dict | None:
    grouped: dict[tuple[float, float], dict] = {}
    for row in result.get("samples") or []:
        where = _coords(row.get("lat"), row.get("lon"))
        if not where:
            continue
        point = grouped.setdefault(where, {"label": str(row.get("site") or "")[:120], "lat": where[0], "lon": where[1], "samples": 0})
        point["samples"] += 1
    if not grouped:
        return None
    return {"kind": "map", "taxon": None, "points": list(grouped.values())[:MAX_POINTS]}


def _area_sst(args: dict, result: dict) -> dict | None:
    by = args.get("group_by", "month")
    points = []
    for row in result.get("groups") or []:
        period, mean = str(row.get(by) or ""), _float(row.get("mean"), 2)
        if mean is None or not period[:4].isdigit():
            continue
        points.append({"period": period[:7], "mean_c": mean, "min_c": _float(row.get("min"), 2), "max_c": _float(row.get("max"), 2)})
    if len(points) < 2:
        return None
    return {"kind": "sst", "area": str(result.get("area") or "")[:80], "by": "year" if by == "year" else "month",
            "points": points[:120]}


def build(name: str, args: dict, result, data) -> dict | None:
    """A figure for one tool result, or None. Never raises: a figure is optional."""
    if not isinstance(result, dict) or result.get("error"):
        return None
    try:
        if name == "detection_frequency":
            return _site_map(result, data) if args.get("group_by") == "site" else _share(args, result)
        if name == "compare_by_sst":
            return _sst_split(result)
        if name == "list_samples":
            return _sample_map(result)
        if name == "area_sst_series":
            return _area_sst(args, result)
    except Exception:  # noqa: BLE001 - a broken figure must not break the answer
        return None
    return None


def keep(figures: list[dict]) -> list[dict]:
    """The last few figures, without repeats."""
    seen, out = set(), []
    for figure in reversed(figures):
        key = repr(figure)
        if key not in seen:
            seen.add(key)
            out.append(figure)
    return list(reversed(out[:MAX_FIGURES]))
