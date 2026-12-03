"""Build the reviewed source register the Context Catalogue shows as provenance.

Reads the hand-written facts in catalogue_sources/entries.json, adds a file
inventory for every source and writes:

- catalogue_sources/register.json        one record per source and ANEMONE project
- catalogue_sources/files/<id>.tsv.gz    the file list: "sha256<TAB>bytes<TAB>path"

The "set checksum" of an entry is the SHA-256 of its uncompressed file list, so
anyone can download the list and check it. Facts that were never recorded stay
null; this script never fills them in.

    python scripts/build_source_register.py --ctd ~/Research/data \
        --anemone ~/Research/data/anemone/raw/db.anemone.bio/dist/MiFish/ANEMONE
"""
from __future__ import annotations

import argparse
import copy
import gzip
import hashlib
import importlib.util
import json
import os
import sys
from concurrent.futures import ThreadPoolExecutor
from datetime import date
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
OUT = ROOT / "catalogue_sources"
SKIP = {"index.html", ".DS_Store"}
SCHEMA = "ocean-source-register-v1"


def _module(path: Path):
    spec = importlib.util.spec_from_file_location(path.stem, path)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def sha256_file(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as handle:
        for block in iter(lambda: handle.read(1 << 20), b""):
            digest.update(block)
    return digest.hexdigest()


def hashed(root: Path, paths: list[Path]) -> list[tuple[str, int, str]]:
    def one(path: Path):
        return sha256_file(path), path.stat().st_size, path.relative_to(root).as_posix()
    with ThreadPoolExecutor(max_workers=min(8, os.cpu_count() or 4)) as pool:
        return sorted(pool.map(one, paths), key=lambda row: row[2])


def listing(rows: list[tuple[str, int, str]]) -> bytes:
    return "".join(f"{sha}\t{size}\t{path}\n" for sha, size, path in rows).encode()


def hashed_on(day: str) -> dict:
    return {"en": f"Hashed on {day}", "ja": f"{day} にハッシュを計算"}


def inventory(entry_id: str, rows, basis: dict, checked: dict) -> dict:
    text = listing(rows)
    (OUT / "files").mkdir(parents=True, exist_ok=True)
    # mtime=0 keeps the compressed file identical between runs.
    with gzip.GzipFile(OUT / "files" / f"{entry_id}.tsv.gz", "wb", mtime=0) as handle:
        handle.write(text)
    return {"count": len(rows), "bytes": sum(size for _, size, _ in rows),
            "set_sha256": hashlib.sha256(text).hexdigest(), "basis": basis, "checked": checked}


def pinned(entry_id: str, pins: dict[str, tuple[int, str]], local: Path | None, basis: dict) -> dict:
    """Files the catalogue build pinned; re-hash the local copies when they exist."""
    rows = sorted(((sha, size, name) for name, (size, sha) in pins.items()), key=lambda row: row[2])
    if local is not None:
        for sha, size, name in rows:
            path = local / name
            if path.stat().st_size != size or sha256_file(path) != sha:
                sys.exit(f"{entry_id}: {name} differs from the catalogue build's pin")
        day = date.today().isoformat()
        return inventory(entry_id, rows, basis, {"en": f"Re-hashed on {day}; matches the catalogue build",
                                                 "ja": f"{day} に再計算。カタログ作成時と一致"})
    return inventory(entry_id, rows, basis, {"en": "Checksums recorded when the catalogue was built",
                                             "ja": "カタログ作成時に記録したチェックサム"})


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--anemone", type=Path, required=True, help="local copy of db.anemone.bio/dist/MiFish/ANEMONE")
    parser.add_argument("--ctd", type=Path, required=True, help="folder with the data assistant's S_*.tsv CTD files")
    args = parser.parse_args()
    facts = json.loads((OUT / "entries.json").read_text())
    entries = {entry["id"]: entry for entry in facts["entries"]}
    today = date.today().isoformat()
    data = ROOT / "deploy/gcp/beta/data"

    ctd = ROOT / "data/raw/ctd/CTD_Onagawa.tsv"
    entries["ctd-onagawa"]["files"] = inventory("ctd-onagawa", hashed(ctd.parent, [ctd]),
        {"en": "The file the catalogue entry was built from", "ja": "カタログのエントリ作成に使ったファイル"}, hashed_on(today))
    entries["metagenome"]["files"] = pinned("metagenome", _module(data / "prepare_metagenome.py").INPUTS, ROOT / "data/raw/meta",
        {"en": "The files the catalogue entry was built from", "ja": "カタログのエントリ作成に使ったファイル"})
    entries["mur-sst-miyagi"]["files"] = pinned("mur-sst-miyagi", _module(data / "prepare_sst.py").SOURCE_FILES, None,
        {"en": "The OCEAN regional summary files the catalogue entry was built from (not the original satellite files)",
         "ja": "カタログのエントリ作成に使った OCEAN 地域集計ファイル（元の衛星ファイルではありません）"})

    stations = sorted(args.ctd.expanduser().glob("S_*.tsv"))
    if len(stations) != 3:
        sys.exit("expected the three S_*.tsv CTD files")
    entries["ctd-stations"]["files"] = inventory("ctd-stations", hashed(stations[0].parent, stations),
        {"en": "The files the data assistant's CTD tables were built from", "ja": "データアシスタントの CTD 表の作成に使ったファイル"}, hashed_on(today))
    # Values are fetched per sample; no source files are kept.
    entries["mur-sst-erddap"]["files"] = None

    # ANEMONE: one entry per project folder, plus the whole copy.
    root = args.anemone.expanduser().resolve()
    projects = sorted(p.name for p in root.iterdir() if p.is_dir())
    every = [p for p in sorted(root.rglob("*")) if p.is_file() and p.name not in SKIP]
    rows = hashed(root, every)
    mirror = {"en": "OCEAN's copy of the original ANEMONE files. The catalogue does not record which of these files each record came from.",
              "ja": "OCEAN が保持する ANEMONE の元ファイルの複製。各記録がどのファイルに由来するかはカタログに記録されていません。"}
    entries["anemone"]["files"] = inventory("anemone", rows, mirror, hashed_on(today))
    parent, template = entries["anemone"], facts["anemone_project_template"]
    ordered = [entries.pop("anemone")]
    for project in projects:
        entry = copy.deepcopy({k: v for k, v in parent.items() if k not in {"files", "assistant_source"}})
        entry.update(id=f"anemone-{project.lower()}", parent="anemone",
                     match={"source_family": "edna_metabarcoding", "provider_project_id": project}, same_origin=[],
                     title={k: v.format(project=project) for k, v in template["title"].items()})
        entry["original_source"]["url"] = template["original_source_url"].format(project=project)
        entry["files"] = inventory(entry["id"], [r for r in rows if r[2].startswith(project + "/")], mirror, hashed_on(today))
        ordered.append(entry)
    ordered += entries.values()
    for entry in ordered:
        entry.setdefault("reviewed", None)
    register = {"schema_version": SCHEMA, "built": today, "entries": ordered}
    (OUT / "register.json").write_text(json.dumps(register, indent=1, ensure_ascii=False) + "\n")
    print(json.dumps({e["id"]: e["files"] and [e["files"]["count"], e["files"]["bytes"]] for e in ordered}, indent=1))


if __name__ == "__main__":
    main()
