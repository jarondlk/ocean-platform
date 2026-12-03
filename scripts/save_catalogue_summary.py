"""Save a catalogue summary (the JSON from POST /catalogue/summary) as the copy shipped with the release.

    .venv/bin/python scripts/save_catalogue_summary.py downloaded.json

The API answers from catalogue_sources/catalogue_summary.json at once whenever every collection a
user can see is in it (snapshot ids change with the data, so a resealed collection falls back to a
fresh build). Re-run this after sealing new collections.
"""
from __future__ import annotations

import argparse
import json
import re
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from orchestration.catalogue_summary import SCHEMA, STORED  # noqa: E402

FAMILIES = {"edna_metabarcoding", "ctd", "metagenome", "remote_sensing"}


def problems(value) -> list[str]:
    """What makes a summary unfit to store; empty when it is fine."""
    if not isinstance(value, dict) or value.get("schema_version") != SCHEMA:
        return [f"schema_version is not {SCHEMA}"]
    found = []
    ids = {s.get("snapshot_id") for s in value.get("snapshots", [])}
    if not ids or not all(isinstance(i, str) and re.fullmatch(r"[0-9a-f]{64}", i) for i in ids):
        found.append("snapshots need 64-hex snapshot ids")
    datasets = value.get("datasets")
    if not isinstance(datasets, list) or not datasets:
        found.append("no datasets")
        datasets = []
    for d in datasets:
        if d.get("snapshot_id") not in ids:
            found.append(f"dataset {d.get('id')} names an unknown collection")
        if d.get("family") not in FAMILIES:
            found.append(f"dataset {d.get('id')} has an unknown source {d.get('family')}")
    sites = value.get("sites")
    if not isinstance(sites, list) or not all(isinstance(s, list) and len(s) == 4 and -90 <= s[0] <= 90 and -180 <= s[1] <= 180 for s in sites):
        found.append("sites must be [lat, lon, project, count]")
    return found


def prepare(value: dict) -> dict:
    # The access revision belongs to whoever downloaded it; the API puts the reader's own back.
    return {**value, "access_revision": "stored"}


def main(argv=None) -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("source", type=Path)
    parser.add_argument("--output", type=Path, default=STORED)
    args = parser.parse_args(argv)
    value = json.loads(args.source.read_text(encoding="utf-8"))
    value.pop("stored", None)
    found = problems(value)
    if found:
        print("Not saved:\n  " + "\n  ".join(found), file=sys.stderr)
        return 1
    args.output.write_text(json.dumps(prepare(value), ensure_ascii=False, indent=1, sort_keys=True) + "\n", encoding="utf-8")
    print(f"Saved {len(value['datasets'])} datasets from {len(value['snapshots'])} collections to {args.output}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
