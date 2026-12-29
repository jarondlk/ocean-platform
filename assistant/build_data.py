"""Build the chat assistant's tables from the raw data folder.

    python -m assistant.build_data --raw ~/Research/data --out data/assistant

Reads the ANEMONE MiFish download (sample, experiment and 3NN community files)
and the CTD station files, and writes small Parquet tables. SST is added
separately by ``assistant.fetch_sst`` because it needs the network.

When new ANEMONE files arrive, add them to the raw folder and rebuild with
``--released YYYY-MM-DD``: the release note (what the release added compared
with the tables being replaced) is appended to catalogue_sources/data_releases.json.
"""
from __future__ import annotations

import argparse
import csv
import io
import json
import lzma
from pathlib import Path

import pandas as pd

ANEMONE = "anemone/raw/db.anemone.bio/dist/MiFish/ANEMONE"
CTD_FILES = {"S_Ishinomaki.tsv": "Ishinomaki", "S_Mutsu.tsv": "Mutsu", "S_Onagawa.tsv": "Onagawa"}
RANKS = ("class", "order", "family", "genus", "species")


def _tsv(path: Path) -> list[dict]:
    return list(csv.DictReader(io.StringIO(lzma.open(path, "rt").read()), delimiter="\t"))


def _number(value):
    try:
        return float(value)
    except (TypeError, ValueError):
        return None


def _site(samp_name: str) -> tuple[str, str]:
    """'20211021T0430-SMD-Shimoda' -> ('SMD', 'Shimoda'); controls keep their site."""
    parts = samp_name.split("-")[1:]
    if parts and parts[-1] == "NC":
        parts = parts[:-1]
    code = parts[0] if parts else ""
    name = "-".join(parts[1:]) or code
    return code, name


def _taxon(row: dict) -> dict:
    """Lowest named rank; 'unidentified X' means the match stops above species."""
    values = {rank: (row.get(rank) or "").strip() for rank in RANKS}
    for rank in reversed(RANKS):
        value = values[rank]
        if value and not value.startswith("unidentified"):
            return {**values, "taxon": value, "rank": rank}
    return {**values, "taxon": values["species"] or "unidentified", "rank": "unresolved"}


def build_edna(root: Path) -> tuple[pd.DataFrame, pd.DataFrame]:
    samples, detections = [], []
    for sample_file in sorted(root.glob("*/*/*/sample.tsv.xz")):
        folder = sample_file.parent
        meta = {r["key"]: r["value"] for r in _tsv(sample_file)}
        sample_id = folder.name
        readme = folder / "README.txt"
        control = meta["samp_name"].endswith("-NC") or (
            readme.exists() and "NEGATIVE CONTROL" in readme.read_text(errors="ignore"))
        code, site = _site(meta["samp_name"])
        lat = lon = None
        if meta.get("lat_lon"):
            lat, lon = (float(x) for x in meta["lat_lon"].split())
        samples.append({
            "sample_id": sample_id, "project": meta.get("project_name", "").removeprefix("ANEMONE ").strip(),
            "run": folder.parent.name, "site_code": code, "site": site,
            "collected_utc": pd.Timestamp(meta["collection_date_utc"]),
            "collected_local": meta.get("collection_date_local", ""),
            "lat": lat, "lon": lon, "water_temp_c": _number(meta.get("temp")),
            "salinity": _number(meta.get("salinity")), "device": meta.get("samp_collec_device", ""),
            "volume_ml": _number(meta.get("samp_size")), "is_control": control,
            "source_url": "https://db.anemone.bio/dist/MiFish/ANEMONE/" + "/".join(folder.relative_to(root).parts) + "/",
        })
        community = folder / "community_qc3nn_target.tsv.xz"
        if not community.exists():
            continue
        for row in _tsv(community):
            detections.append({"sample_id": sample_id, **_taxon(row),
                               "reads": int(row["nreads"]), "copies_per_ml": _number(row.get("ncopiesperml"))})
    samples = pd.DataFrame(samples)
    detections = pd.DataFrame(detections)
    # One row per sample and taxon: several sequence variants can map to one taxon.
    # min_count: a concentration that was never measured stays missing instead of adding up to 0.
    detections = (detections.groupby(["sample_id", "taxon", "rank", *RANKS], as_index=False, dropna=False)
                  .agg(reads=("reads", "sum"), copies_per_ml=("copies_per_ml", lambda values: values.sum(min_count=1))))
    return samples, detections


def build_ctd(raw: Path) -> tuple[pd.DataFrame, pd.DataFrame]:
    frames = []
    for name, area in CTD_FILES.items():
        frame = pd.read_csv(raw / name, sep="\t")
        frame.insert(0, "area", area)
        frames.append(frame)
    rows = pd.concat(frames, ignore_index=True).rename(columns={
        "label": "cast_id", "Chl-a": "chl_a", "Chl-Flu": "chl_flu", "DO": "do_percent", "DO_mgL": "do_mg_l",
        "temperature": "temperature_c", "sigmaT": "sigma_t", "EC": "ec", "EC25": "ec25"})
    rows["date"] = pd.to_datetime(rows["date"])
    # Labels look like 2024-07-I-hm: the last part is the station.
    rows["station"] = rows["cast_id"].str.split("-").str[-1]
    casts = (rows.groupby(["cast_id", "area", "station", "date"], as_index=False)
             .agg(max_depth_m=("depth", "max"), observations=("depth", "size")))
    keep = ["cast_id", "area", "station", "date", "depth", "temperature_c", "salinity", "do_percent", "do_mg_l",
            "chl_a", "turbidity", "sigma_t", "density", "pH"]
    return casts, rows[keep]


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--raw", type=Path, required=True)
    parser.add_argument("--out", type=Path, default=Path("data/assistant"))
    parser.add_argument("--released", help="Date of the ANEMONE data release being added (YYYY-MM-DD); writes a release note")
    args = parser.parse_args()
    args.out.mkdir(parents=True, exist_ok=True)
    samples, detections = build_edna(args.raw / ANEMONE)
    previous = None
    if args.released and (args.out / "edna_samples.parquet").is_file():
        previous = (pd.read_parquet(args.out / "edna_samples.parquet"), pd.read_parquet(args.out / "edna_detections.parquet"))
    casts, profiles = build_ctd(args.raw)
    for name, frame in {"edna_samples": samples, "edna_detections": detections,
                        "ctd_casts": casts, "ctd_profiles": profiles}.items():
        frame.to_parquet(args.out / f"{name}.parquet", index=False)
    summary = {"edna_samples": len(samples), "edna_controls": int(samples.is_control.sum()),
               "edna_samples_with_coordinates": int(samples.lat.notna().sum()),
               "edna_detections": len(detections), "edna_dates": [str(samples.collected_utc.min().date()), str(samples.collected_utc.max().date())],
               "ctd_casts": len(casts), "ctd_observations": len(profiles),
               "ctd_dates": [str(casts.date.min().date()), str(casts.date.max().date())]}
    (args.out / "summary.json").write_text(json.dumps(summary, indent=2) + "\n")
    print(json.dumps(summary, indent=2))
    if args.released:
        from assistant import releases
        note = releases.record(samples, detections, args.released, previous)
        releases.append(note)
        print(json.dumps({"release_note": note["id"], "added": note["added"]}, indent=2, ensure_ascii=False))


if __name__ == "__main__":
    main()
