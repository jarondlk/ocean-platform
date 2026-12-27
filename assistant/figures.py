"""Charts and maps for chat answers, built straight from tool results.

The model never writes chart data: after each tool call, `build` looks at the
tool's own result and returns a small figure when one fits, or None. Figures
are data only (no text from the model); the browser draws and labels them.

Kinds:
  share  share of samples with a taxon per year, month, season or SST half
  top    the taxa found in the most samples, with the number of samples examined
  map    eDNA sampling points (samples, or samples with a taxon by site)
  sst    monthly or yearly mean satellite SST for a named area
  own    a figure from one of the person's own datasets, with its name: share, top, map,
         compare (one of their sites beside OCEAN's nearby samples, as two separate shares), or
         ctd (one measurement of their casts by depth or month: mean, lowest and highest).
         A kind of its own, so a page that doesn't know it draws nothing rather than showing
         the person's numbers as if they were OCEAN's.
"""
from __future__ import annotations

import math

import pandas as pd

from assistant.edna_pages import site_id
from assistant.own_data import SOURCE_PREFIX, OwnDataset, OwnTools
from assistant.places import match_area

MAX_FIGURES = 3
MAX_COLUMNS = 60
MAX_POINTS = 150
MAX_TAXA = 10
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


def _period(args: dict) -> dict:
    """The dates the samples were chosen by, so two rankings of different periods can be told apart."""
    period = {}
    for key, low, high in (("years", 1900, 2100), ("months", 1, 12)):
        if args.get(key):
            period[key] = sorted({int(v) for v in args[key] if low <= int(v) <= high})[:30]
    for key in ("date_from", "date_to"):
        if args.get(key):
            period[key] = pd.Timestamp(args[key]).strftime("%Y-%m-%d")
    return period


def _top(args: dict, result: dict) -> dict | None:
    """The ranking itself; split by year, month or place it is a different question, which one chart can't show."""
    samples = _int(result.get("samples_examined"))
    if args.get("group_by") or not samples:
        return None
    taxa = []
    for row in result.get("top_taxa") or []:
        detected = _int(row.get("samples_with_taxon"))
        if row.get("taxon") and detected and detected <= samples:
            rank = row.get("rank")
            taxa.append({"taxon": str(row["taxon"])[:160], "rank": rank[:20] if isinstance(rank, str) else None, "detected": detected})
    if len(taxa) < 2:
        return None
    place = str(args.get("place") or "").strip()
    area = match_area(place) if place else None  # the area the samples were chosen by, under OCEAN's name for it
    return {"kind": "top", "place": (area[0] if area else place)[:80] or None, "samples": samples, "taxa": taxa[:MAX_TAXA], **_period(args)}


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
            if "top_taxa" in result:
                return _top(args, result)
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


def _own_map(frame, points: dict[str, dict], taxon: str | None) -> dict | None:
    """One point per site as the person named it, plus how many of the sites are not on the map."""
    placed = []
    for site, where in frame.groupby("site")[["lat", "lon"]].median().iterrows():
        at = _coords(where.lat, where.lon)
        if at and site in points:
            placed.append({"label": str(site)[:120], "lat": at[0], "lon": at[1], **points[site]})
    if not placed:
        return None
    placed = sorted(placed, key=lambda p: -p["samples"])[:MAX_POINTS]
    return {"not_shown": int(frame.site.nunique()) - len(placed),
            "figure": {"kind": "map", "taxon": taxon and taxon[:160], "points": placed}}


def _own_places(dataset: OwnDataset, args: dict, row: dict) -> dict | None:
    # Counted from every matching sample: the tool's own list may be cut short.
    filters = {key: args.get(key) for key in ("place", "date_from", "date_to", "months", "years")}
    frame, _ = dataset.counts._select(**filters)
    if "groups" not in row:
        return _own_map(frame, {site: {"samples": int(n)} for site, n in frame.site.value_counts().items()}, None)
    points = {r["site"]: {"samples": int(r["samples"]), "detected": int(r["detected"])} for r in row["groups"]}
    return _own_map(frame, points, str(row["taxon"]))


def _own_compare(row: dict) -> dict | None:
    sides = {}
    for side, key in (("yours", "yours"), ("ocean", "ocean_nearby")):
        samples, detected = _int((row.get(key) or {}).get("samples")), _int((row.get(key) or {}).get("samples_with_taxon"))
        if not samples or detected is None:
            return None
        sides[side] = {"samples": samples, "detected": detected}
    used = row["ocean_months_used"]
    return {"figure": {"kind": "compare", "taxon": str(row["taxon"])[:160], "site": str(row["your_site"]["site"])[:120],
                       "radius_km": float(row["radius_km"]), "months": None if used == "all" else sorted({int(m) for m in used}), **sides}}


def _own_ctd(row: dict) -> dict | None:
    by, groups = row["group_by"], row["groups"]
    # A chart of only some of the groups would look complete.
    if by not in ("depth", "month") or len(groups) < 2 or "not_shown" in row:
        return None
    return {"figure": {"kind": "ctd", "by": by, "variable": row["variable"], "unit": None if row["unit"] == "no unit" else row["unit"],
                       "station": row["station"][:120] if row.get("station") else None, "depth_max_m": row.get("depth_max_m"), "casts": row["casts"],
                       "stations": row["stations"], "first": row["dates"][0], "last": row["dates"][1],
                       "groups": [{"key": str(g[by]).removesuffix(" m").replace("–", "-"), "n": g["observations"], "mean": float(g["mean"]), "min": float(g["min"]), "max": float(g["max"])}
                                  for g in groups]}}


def _own(name: str, args: dict, row: dict, dataset: OwnDataset) -> dict | None:
    if name == "my_detection_frequency":
        if "top_taxa" in row:
            top = _top(args, row)
            return top and {"figure": top}
        if not row.get("matched_as"):  # a name the dataset doesn't have: no chart of zeros
            return None
        if args.get("group_by") == "site":
            return _own_places(dataset, args, row)
        share = _share(args, row)
        return share and {"figure": share}
    if name == "my_ctd_profiles":
        return _own_ctd(row)
    if name == "my_datasets" and dataset.kind == "edna":
        samples = dataset.counts.data.samples
        return _own_map(samples, {site: {"samples": int(n)} for site, n in samples.site.value_counts().items()}, None)
    if name == "my_samples":
        return _own_places(dataset, args, row)
    if name == "compare_my_samples_by_sst" and row.get("matched_as"):
        split = _sst_split(row)
        return split and {"figure": split}
    if name == "compare_my_site":
        return _own_compare(row)
    return None


def build_own(name: str, args: dict, result, own: OwnTools) -> list[dict]:
    """Figures for one lookup in the person's own data, one per dataset and never merged. Never raises."""
    figures: list[dict] = []
    if not isinstance(result, dict) or result.get("error"):
        return figures
    # A dataset is known by its id, as two may have the same name; results and their sources are in the same order.
    datasets = {SOURCE_PREFIX + d.id: d for d in own.datasets}
    for row, source in zip(result.get("datasets") or [], result.get("sources") or []):
        try:
            found = None if row.get("error") else _own(name, args, row, datasets[source["id"]])
        except Exception:  # noqa: BLE001 - a broken figure must not break the answer
            continue
        if found:
            figures.append({"kind": "own", "dataset": row["dataset"][:120], "not_shown": 0, **found})
    return figures[:MAX_FIGURES]


def keep(figures: list[dict]) -> list[dict]:
    """The last few figures, without repeats."""
    seen, out = set(), []
    for figure in reversed(figures):
        key = repr(figure)
        if key not in seen:
            seen.add(key)
            out.append(figure)
    return list(reversed(out[:MAX_FIGURES]))
