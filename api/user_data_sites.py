"""One site, or one taxon, of a person's own dataset, in the shape of OCEAN's pages (assistant/edna_pages.py),
so the site, species and comparison pages can show the two side by side. Pure: no storage, network or cached data.

The same rules as for OCEAN's data: controls are left out, days and months are UTC, and a share is
samples with the taxon / samples taken. Names count under the OCEAN name the person matched them to;
names OCEAN doesn't have stay as written and are marked `own`.
"""
from __future__ import annotations

from collections import Counter, defaultdict

from api.user_data_checks import TRUE, _number, _Report, measured, parse_time, place
from api.user_data_layouts import CHOICES, read_detections, read_samples

MAX_TAXA = 2000  # as for OCEAN's sites; the page says when a list is cut short


def _read(files: dict[str, bytes], zone: str | None):
    """({sample_id: (site, UTC time, record)} of the water samples, detections above zero), or None."""
    choices = files.get(CHOICES, {})
    samples = read_samples(files["samples"], _Report(), choices.get("samples"))
    detections = samples and read_detections(files["detections"], {record["sample_id"] for _, record in samples}, _Report(), choices.get("detections"))
    if not detections:
        return None
    water = {record["sample_id"]: (record.get("site"), parse_time(record["collected_at"], zone)[0], record)
             for _, record in samples if record.get("is_control", "").lower() not in TRUE}
    if any(time is None for _, time, _ in water.values()):
        return None
    return water, [record for _, record in detections[0] if record["sample_id"] in water and (_number(record["reads"]) or 0) > 0]


def _place(records) -> dict:
    points = [(_number(r.get("lat", "")), _number(r.get("lon", ""))) for r in records]
    lat, lon = place([p for p in points if None not in p]) or (None, None)
    return {"lat": lat, "lon": lon}


def _day(value) -> str:
    return value.date().isoformat()


def taxon_in(files: dict[str, bytes], zone: str | None, names, taxon: str) -> dict | None:
    """Where and when one taxon was found in a dataset. `names` as for `site_page`; `taxon`: OCEAN's name.

    `unmatched`: how many names in the dataset OCEAN doesn't have."""
    read = _read(files, zone)
    if read is None:
        return None
    water, detections = read
    known = {name: names.get(name) for name in {record["taxon"] for record in detections}}
    written = {name for name, row in known.items() if row and row["name"] == taxon}
    hit = {record["sample_id"] for record in detections if record["taxon"] in written}
    months, sites = defaultdict(list), defaultdict(list)
    for identifier, (site, time, _) in water.items():
        months[time.month].append(identifier)
        sites[site].append(identifier)

    def row(ids):
        detected = sum(i in hit for i in ids)
        return {"samples": len(ids), "detected": detected, "share": round(detected / len(ids), 4) if ids else None}
    found = []
    for site, ids in sites.items():
        days = [water[i][1] for i in ids if i in hit]
        if days:
            found.append({"site": site, **_place([water[i][2] for i in ids]), **row(ids), "first": _day(min(days)), "last": _day(max(days))})
    return {**row(list(water)), "by_month": [{"month": m, **row(ids)} for m, ids in sorted(months.items())],
            "sites": sorted(found, key=lambda s: (-s["detected"], s["site"])), "unmatched": sum(row is None for row in known.values())}


def site_page(files: dict[str, bytes], zone: str | None, site: str, names, satellite: dict[str, float] | None = None) -> dict | None:
    """`names`: a dictionary, or a `Lookup`: name as written -> OCEAN's row for it. `satellite`: {sample_id: °C}. None when the site has no water samples."""
    read = _read(files, zone)
    here = {i: (time, record) for i, (name, time, record) in read[0].items() if name == site} if read else {}
    if not here:
        return None
    days = {i: time for i, (time, _) in here.items()}
    projects = {record.get("project", "") for _, record in here.values()}
    found, info, unmatched = defaultdict(set), {}, set()
    for record in read[1]:
        if record["sample_id"] in days:
            known = names.get(record["taxon"])
            # An unmatched name never merges with OCEAN's, even when it is spelled the same after a change of answer.
            key = (known["name"], False) if known else (record["taxon"], True)
            found[key].add(record["sample_id"])
            info[key] = known or {"name": record["taxon"], "rank": None, "family": None}
            if not known:
                unmatched.add(record["taxon"])
    total, dates = len(days), sorted(days.values())
    rows = sorted(found.items(), key=lambda item: (-len(item[1]), item[0]))
    warmth = [(time, measured(record, "water_temp_c"), (satellite or {}).get(i)) for i, (time, record) in here.items()]
    warmth = sorted((w for w in warmth if w[1] is not None or w[2] is not None), key=lambda w: w[0])
    return {
        "name": site, "codes": [], "projects": sorted(projects - {""}), **_place([record for _, record in here.values()]),
        "samples": total, "taxa": len(rows), "first": _day(dates[0]), "last": _day(dates[-1]),
        "samples_by_month": [{"month": m, "samples": n} for m, n in sorted(Counter(d.strftime("%Y-%m") for d in dates).items())],
        "taxa_found": [{**{k: info[key][k] for k in ("name", "rank", "family")}, "samples_detected": len(ids),
                        "share": round(len(ids) / total, 4), "first": _day(min(days[i] for i in ids)),
                        "last": _day(max(days[i] for i in ids)), "own": key[1]} for key, ids in rows[:MAX_TAXA]],
        "taxa_listed": min(len(rows), MAX_TAXA),
        "temperature": [{"date": _day(time), "water_temp_c": water, "sst_c": None if sst is None else round(sst, 2)} for time, water, sst in warmth],
        "unmatched": len(unmatched), "sample_days": sorted({_day(d) for d in dates}),
    }
