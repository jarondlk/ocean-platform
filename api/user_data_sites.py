"""One site of a person's own dataset, in the shape of OCEAN's site pages (assistant/edna_pages.py),
so the comparison page can put the two side by side. Pure: no storage, network or cached data.

The same rules as for OCEAN's data: controls are left out, days and months are UTC, and a share is
samples with the taxon / samples taken. Names count under the OCEAN name the person matched them to;
names OCEAN doesn't have stay as written and are marked `own`.
"""
from __future__ import annotations

from collections import Counter, defaultdict

from api.user_data_checks import TRUE, _number, _Report, _table, parse_time

MAX_TAXA = 2000  # as for OCEAN's sites; the page says when a list is cut short


def site_page(files: dict[str, bytes], zone: str | None, site: str, names: dict[str, dict]) -> dict | None:
    """`names`: {name as written: OCEAN's row for it}. None when the site has no water samples."""
    samples, detections = _table(files["samples"], "samples", _Report()), _table(files["detections"], "detections", _Report())
    if samples is None or detections is None:
        return None
    days, projects = {}, set()
    for _, record in samples[1]:
        if record.get("site") == site and record.get("is_control", "").lower() not in TRUE:
            days[record["sample_id"]] = parse_time(record["collected_at"], zone)[0]
            projects.add(record.get("project", ""))
    if not days or None in days.values():
        return None
    found, info, unmatched = defaultdict(set), {}, set()
    for _, record in detections[1]:
        if record["sample_id"] in days and (_number(record["reads"]) or 0) > 0:
            known = names.get(record["taxon"])
            # An unmatched name never merges with OCEAN's, even when it is spelled the same after a change of answer.
            key = (known["name"], False) if known else (record["taxon"], True)
            found[key].add(record["sample_id"])
            info[key] = known or {"name": record["taxon"], "rank": None, "family": None}
            if not known:
                unmatched.add(record["taxon"])
    total, dates = len(days), sorted(days.values())
    day = lambda value: value.date().isoformat()  # noqa: E731
    rows = sorted(found.items(), key=lambda item: (-len(item[1]), item[0]))
    return {
        "name": site, "codes": [], "projects": sorted(projects - {""}), "lat": None, "lon": None,
        "samples": total, "taxa": len(rows), "first": day(dates[0]), "last": day(dates[-1]),
        "samples_by_month": [{"month": m, "samples": n} for m, n in sorted(Counter(d.strftime("%Y-%m") for d in dates).items())],
        "taxa_found": [{**{k: info[key][k] for k in ("name", "rank", "family")}, "samples_detected": len(ids),
                        "share": round(len(ids) / total, 4), "first": day(min(days[i] for i in ids)),
                        "last": day(max(days[i] for i in ids)), "own": key[1]} for key, ids in rows[:MAX_TAXA]],
        "taxa_listed": min(len(rows), MAX_TAXA), "temperature": [], "unmatched": len(unmatched),
    }
