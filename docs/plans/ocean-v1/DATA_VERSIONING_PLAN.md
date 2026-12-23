# Assistant data versioned apart from code

Drafted 2026-12-17. Status: **steps 1–2 done** (`catalogue_sources/assistant_data.json`,
`python -m assistant.data_manifest`, `prepare_slim_context.py --data`); step 3 not started
(needs a grant).

## Where the data lives today

- The chat assistant reads 7 files from `/opt/ocean/assistant-data` in the API image:
  `edna_samples`, `edna_detections`, `edna_sst`, `area_sst`, `ctd_casts`, `ctd_profiles`
  (Parquet) and `summary.json`, 3.8 MB. They are built locally by
  `python -m assistant.build_data` into `data/assistant/`, which Git ignores.
- The files entered an image once, through `deploy/gcp/beta/assistant/prepare_context.py`
  (`--data data/assistant`), as an overlay on an older daily-limit image. Every API image
  since then is built by `prepare_slim_context.py` on top of that image
  (`snapshot-api@sha256:9e6eea30…`) and **keeps its data unchanged**.
- The build checks prove the data with fixed numbers: `distinct_coordinates == 216` (both
  packagers) and `north_south_distance_km == 3185`.
- The page shows a data version (SHA-256 over the 7 files, live `36eb2025…`), but no file
  in Git records which files that is.

So code and data are released together without saying so, and a data delivery today means
rebuilding the old base image by hand and editing the hard-coded checks.

## What goes wrong at the next delivery

1. No record in Git of which data a release served, so a release can't be reproduced or
   rolled back by data alone.
2. A rebuilt base changes every package in the image, not only the data.
3. The checks fail on correct new data (216 sites will change) and pass on wrong data that
   happens to keep 216 sites.

## Proposal

### Step 1: a committed data manifest (no runtime change)

Add `catalogue_sources/assistant_data.json`:

```json
{
  "schema_version": "ocean-assistant-data-v1",
  "released": "2026-12-02",
  "files": {"edna_samples.parquet": "<sha256>", "...": "..."},
  "data_version": "<sha256 over the files, as the page shows it>",
  "expect": {"edna_samples": 3498, "edna_detections": 102860, "distinct_coordinates": 216,
             "edna_dates": ["2017-12-18", "2023-12-16"], "ctd_casts": 534}
}
```

- `python -m assistant.data_manifest --data data/assistant --write` writes it after all tables
  (including the SST step) are built; without `--write` it checks a folder against it.
- A test checks that `data/assistant/` (when present) matches the manifest, and that the
  release notes in `catalogue_sources/data_releases.json` name the same delivery.
- The slim packager's check reads the file hashes and the two derived counts from the manifest
  instead of `216`. For the current image this changes nothing (data version `36eb2025…`).

### Step 2: the packager copies the data (still in the image)

- `prepare_slim_context.py --data data/assistant` copies the 7 files into the build context
  only if every hash matches the committed manifest, and the Dockerfile replaces
  `/opt/ocean/assistant-data` with them. Without `--data` it keeps the base image's data,
  and the check proves that data equals the manifest.
- A data delivery is then: rebuild tables, commit the new manifest and release note (PR),
  build with `--data`. No new base image, no package changes.
- Rollback by data = deploy the previous image; the manifest in Git says which data it had.
- With `--data` the offline check also proves the data folder holds exactly the recorded files,
  and `slim-api-package.json` in the image names the data version and whether the data came
  from the build context or the base image.

### Step 3 (not recommended now, needs a grant): data outside the image

Analysed 2026-12-23: the 7 files are 3.8 MB, a delivery is a 90-second build, and there has been
one delivery so far, so a bucket adds a start-up dependency and grants for little gain. Reconsider if
the data reaches hundreds of MB, deliveries become weekly, or someone who doesn't deploy must update it.

- Upload each data version to a private bucket path named by its `data_version`; the API
  reads and hash-checks it at start-up, choosing the version from the manifest in the image.
- Needs the CLI or the operator to write to that bucket and the serving identities to read
  it, so it is an owner decision. Steps 1–2 don't depend on it.

## Not in scope

- The catalogue's sealed snapshots (C14), which are already versioned in their own bucket.
- Evaluation questions: they are computed from the data tables, so they follow the data;
  after a delivery the job runs on the new image as usual.

## Owner decisions

- Agree steps 1–2 before the next delivery (the CLI can do both; no new grants).
- Whether step 3 is wanted, and which bucket.
