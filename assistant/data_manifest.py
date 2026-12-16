"""The committed record of which data the assistant answers from.

    python -m assistant.data_manifest --data data/assistant           # check the folder against the record
    python -m assistant.data_manifest --data data/assistant --write   # record a new data delivery

The tables are built outside Git (``assistant.build_data`` and the SST step) and
ship inside the API image. ``catalogue_sources/assistant_data.json`` names each
file by SHA-256 and size, the data version the page shows (the same hash as
``api.source_register_routes.assistant_data``), the release note it belongs to,
and the counts the image build checks. Run ``--write`` after building a new
delivery and commit the result with its release note.
"""
from __future__ import annotations

import argparse
import hashlib
import json
from pathlib import Path

SCHEMA = "ocean-assistant-data-v1"
FILES = ("edna_samples.parquet", "edna_detections.parquet", "edna_sst.parquet", "area_sst.parquet",
         "ctd_casts.parquet", "ctd_profiles.parquet", "summary.json")
ROOT = Path(__file__).resolve().parent.parent
MANIFEST = ROOT / "catalogue_sources" / "assistant_data.json"
RELEASES = ROOT / "catalogue_sources" / "data_releases.json"


def data_version(files: dict[str, dict]) -> str:
    """SHA-256 over one line per file (hash, size, name), in FILES order."""
    rows = "".join(f"{files[name]['sha256']}\t{files[name]['bytes']}\t{name}\n" for name in FILES)
    return hashlib.sha256(rows.encode()).hexdigest()


def expected(folder: Path) -> dict:
    """The counts an image build checks: the build summary plus two figures the assistant derives."""
    from assistant.tools import OceanData, Tools
    overview = Tools(OceanData(folder)).overview()["edna"]
    summary = json.loads((folder / "summary.json").read_text(encoding="utf-8"))
    return {**summary, "distinct_coordinates": overview["distinct_coordinates"],
            "north_south_distance_km": overview["north_south_distance_km"]}


def build(folder: Path, release: str) -> dict:
    files = {}
    for name in FILES:
        data = (folder / name).read_bytes()
        files[name] = {"sha256": hashlib.sha256(data).hexdigest(), "bytes": len(data)}
    return {"schema_version": SCHEMA, "release": release, "data_version": data_version(files),
            "files": files, "expect": expected(folder)}


def load(path: Path = MANIFEST) -> dict:
    value = json.loads(path.read_text(encoding="utf-8"))
    if value.get("schema_version") != SCHEMA or list(value.get("files", {})) != list(FILES):
        raise ValueError("Unsupported assistant data manifest")
    if data_version(value["files"]) != value.get("data_version"):
        raise ValueError("Assistant data manifest: data_version does not match its files")
    return value


def latest_release(path: Path = RELEASES) -> str:
    releases = json.loads(path.read_text(encoding="utf-8"))["releases"]
    return max(releases, key=lambda r: r["released"])["id"]


def differences(folder: Path, manifest: dict) -> list[str]:
    """Files in the folder that differ from the record (empty when they match)."""
    wrong = []
    for name, pin in manifest["files"].items():
        path = folder / name
        if not path.is_file():
            wrong.append(f"{name}: missing")
        elif path.stat().st_size != pin["bytes"] or hashlib.sha256(path.read_bytes()).hexdigest() != pin["sha256"]:
            wrong.append(f"{name}: differs")
    return wrong


def main():
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--data", type=Path, default=Path("data/assistant"))
    parser.add_argument("--write", action="store_true", help="Record this folder as the current data")
    args = parser.parse_args()
    if args.write:
        value = build(args.data, latest_release())
        MANIFEST.write_text(json.dumps(value, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
        print(json.dumps({"data_version": value["data_version"], "release": value["release"]}, indent=2))
        return
    wrong = differences(args.data, load())
    print("\n".join(wrong) if wrong else "Data folder matches catalogue_sources/assistant_data.json")
    raise SystemExit(1 if wrong else 0)


if __name__ == "__main__":
    main()
