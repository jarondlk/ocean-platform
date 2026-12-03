"""Release notes for the eDNA data: what each ANEMONE data release added.

A note compares the newly built tables with the ones they replace (none for the first data in
OCEAN) and is appended to catalogue_sources/data_releases.json, which the About page shows.
`assistant.build_data --released <date>` writes one automatically; to write one by hand:

    python -m assistant.releases --data data/assistant --released 2026-12-02 [--previous <old data folder>]

Counts leave out negative controls. Names are ANEMONE's scientific names at the assigned rank.
"""
from __future__ import annotations

import argparse
from datetime import date
import json
from pathlib import Path

import pandas as pd

SCHEMA = "ocean-data-releases-v1"
NOTES = Path(__file__).resolve().parents[1] / "catalogue_sources" / "data_releases.json"
LISTED = 30


def _state(samples: pd.DataFrame, detections: pd.DataFrame) -> dict:
    from assistant.edna_pages import site_id
    kept = samples[~samples.is_control.astype(bool)]
    det = detections[detections.sample_id.isin(kept.sample_id)]
    return {"samples": set(kept.sample_id), "sites": set(kept.site.map(site_id)), "taxa": set(det.taxon),
            "projects": set(kept.project), "first": kept.collected_utc.min(), "last": kept.collected_utc.max(),
            "frame": kept}


def _day(value) -> str | None:
    return None if value is None or pd.isna(value) else pd.Timestamp(value).date().isoformat()


def record(samples: pd.DataFrame, detections: pd.DataFrame, released: str,
           previous: tuple[pd.DataFrame, pd.DataFrame] | None = None) -> dict:
    date.fromisoformat(released)
    now = _state(samples, detections)
    before = _state(*previous) if previous is not None else None
    totals = {"samples": len(now["samples"]), "sites": len(now["sites"]), "taxa": len(now["taxa"]),
              "first": _day(now["first"]), "last": _day(now["last"])}
    if before is None:
        added = {"samples": totals["samples"], "sites": [], "site_count": totals["sites"], "taxa": [],
                 "taxon_count": totals["taxa"], "projects": sorted(now["projects"]),
                 "first": totals["first"], "last": totals["last"]}
        kind = "initial"
    else:
        new_ids = now["samples"] - before["samples"]
        new_frame = now["frame"][now["frame"].sample_id.isin(new_ids)]
        new_sites, new_taxa = sorted(now["sites"] - before["sites"]), sorted(now["taxa"] - before["taxa"])
        added = {"samples": len(new_ids), "sites": new_sites[:LISTED], "site_count": len(new_sites),
                 "taxa": new_taxa[:LISTED], "taxon_count": len(new_taxa),
                 "projects": sorted(now["projects"] - before["projects"]),
                 "first": _day(new_frame.collected_utc.min()) if len(new_frame) else None,
                 "last": _day(new_frame.collected_utc.max()) if len(new_frame) else None}
        kind = "update"
    return {"id": f"anemone-{released}", "dataset": "anemone", "kind": kind, "released": released,
            "totals": totals, "added": added}


def append(note: dict, path: Path = NOTES) -> dict:
    value = json.loads(path.read_text(encoding="utf-8")) if path.exists() else {"schema_version": SCHEMA, "releases": []}
    if value.get("schema_version") != SCHEMA:
        raise ValueError("Unsupported release notes")
    if any(r["id"] == note["id"] for r in value["releases"]):
        raise ValueError(f"A release note {note['id']} already exists")
    value["releases"].append(note)
    value["releases"].sort(key=lambda r: r["released"])
    path.write_text(json.dumps(value, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
    return value


def _tables(folder: Path) -> tuple[pd.DataFrame, pd.DataFrame]:
    return pd.read_parquet(folder / "edna_samples.parquet"), pd.read_parquet(folder / "edna_detections.parquet")


def main():
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--data", type=Path, default=Path("data/assistant"))
    parser.add_argument("--previous", type=Path, help="The data folder this release replaces (omit for the first data)")
    parser.add_argument("--released", required=True, help="Release date, YYYY-MM-DD")
    parser.add_argument("--notes", type=Path, default=NOTES)
    args = parser.parse_args()
    note = record(*_tables(args.data), args.released, _tables(args.previous) if args.previous else None)
    append(note, args.notes)
    print(json.dumps(note, indent=2, ensure_ascii=False))


if __name__ == "__main__":
    main()
