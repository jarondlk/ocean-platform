# Improvement Roadmap

> **Not current.** This is the plan of the old site (v0.7). For today's state and open
> items, see [STATUS.md](plans/ocean-v1/STATUS.md). Several commands named below are
> only in tag `v0.7.8-legacy`, among them `scripts/database_backup.py`.

This roadmap tracks practical improvements for turning the current research
prototype into a cleaner local/server/cloud system. The near-term goal is not
fully automatic ingestion; it is a reliable **manual scheduled batch update**
workflow that can later become automated.

## Current Baseline

- Data ingestion is manual and batch-oriented.
- `scripts/ingest.py` regenerates normalized Parquet outputs from the expected
  raw CTD, metagenome, and SST inputs.
- Follow-on scripts rebuild retrieval docs, analysis outputs, reliability
  outputs, and the PostgreSQL/pgvector database.
- The app reads previously generated artifacts and/or PostgreSQL. It does not
  watch for new files or run ingestion during user sessions.
- Repeated database loads use `scripts/load_db.py --upsert --embed`, with
  logical-key staging, source-row hashes, and one transaction. `--reset` is an
  explicit full-replacement operation.
- Retrieval/chat can expand primary top-K evidence through anchor-event
  cross-source links and report expected, retrieved, and missing source
  families.
- Chat can return a deterministic answer trust report that audits citations
  against primary evidence, linked evidence, pre-analysis context, and
  reliability context.
- The application is invite-only through OIDC, with viewer, researcher, and
  admin permissions enforced by a default-deny FastAPI policy.
- Cloud sign-in uses Google OIDC; the application does not own production
  password storage, recovery, MFA, or lockout.
- Chat interactions and thumbs-up/down feedback are persisted for the user and
  available to administrators through a filtered review/export surface.
- Production-like environments fail closed on unsafe authentication, secret,
  CORS, or local-persistence configuration.
- The GCP prototype is live on Cloud Run with Cloud SQL, Cloud Storage,
  Secret Manager, Cloud Run Jobs, Vertex AI, immutable Provenance snapshots,
  and OCEAN Platform release `v0.7.6`. The active data plane now uses the
  `ocean-*` service, job, identity, database, secret, registry, and bucket
  naming contract; private legacy rollback resources are retained temporarily.
- The accessible 2026-09-17 ANEMONE MiFish catalogue is stored as the
  `edna_metabarcoding` source family: 3,498 source occurrences/assays,
  349,638 assignment rows, 13,932 standard rows and 6,996 method-separated
  retrieval documents. There are 343 explicit negative controls and 3,155
  occurrences with unknown control status. Unknown/control records remain
  excluded from environmental-only analysis. Physical sample identity is
  unresolved; exact aggregate citations and provenance are live.
- Production has 7,319 documents and matching embeddings, with schema head
  `20261005_0016`. The agreed English scope of issue #70 is complete;
  [issue #89](https://github.com/jarondlk/ocean-platform/issues/89) remains open
  for the explicitly deferred real research demonstrations.
- Operational administration is consolidated under `/admin` with Users,
  Feedback, Pipeline, Database, System, and Debug sections.
- The README screenshot set was refreshed from the authenticated OCEAN
  Platform Cloud Run deployment on 2026-08-25.

## v0.7.6 AUTO settings/security patch (2026-10-09)

Opt-in AUTO planning, validated effective controls/history, published result
synthesis and fresh Miyagi analysis/workflow/protocol defaults are implemented.
Explicit protocol requirements/pins remain authoritative; different cohorts are
not silently merged. The patch addresses regex backtracking and immutable-bundle
path-flow alerts, requires encrypted SQL transport and refreshes current docs.
[Operations](RELEASE_0.7.6_OPERATIONS.md) and the
[health/security audit](GCP_HEALTH_SECURITY_2026-10-09.md) record bounded acceptance.
Remaining AUTO work includes hybrid routing, reviewed geography and broader
English/Japanese/unsupported-qualifier evaluation. #104 retains unfixed OS
advisories; #89/#102/#103/#107/#108 remain open.

## v0.7.5 ordinary historical evidence integration (2026-10-08)

The user-accepted retained Miyagi publication is integrated into Overview, Data,
Explore, source filters and Chat. Historical citations trace immutable publication
lineage and retain their exact date/product scope. The 1,455 final historical days,
six gaps, original two method-separated analyses and occurrence-proxy limitations
remain explicit. [Operations](RELEASE_0.7.5_OPERATIONS.md) records source `7a100dd`,
acceptance, preservation, cleanup and compatible v0.7.4 rollback. No new downloads,
formal review, canonical corpus, role or schema changes. Full #89/#102/#103 scope remains open.

## v0.7.4 provisional Miyagi demo (2026-10-08)

The user-approved provisional Miyagi 2020–2023 demo is published/deployed from
exact source `f73d5fd`. Frequency, seasonal/yearly series, separate read rankings
and relative SST comparisons passed normal production Chat and CSV checks.
[Operations](RELEASE_0.7.4_OPERATIONS.md) records exact images/data IDs,
backup/restore, preservation, cleanup and compatible v0.7.3 rollback.
No new provider downloads; NOAA acquisition is stopped and the follow-up paused.
Full formal sample/area evidence, latest-assay selection, scope expansion and
remaining spatial demonstrations stay open in #89/#102/#103. Read sums are not
abundance; regional temperature association does not establish causation.

## v0.7.3 software release (2026-10-07)

Overview coverage and bounded historical SST acquisition/review-staging software
are published/deployed at exact source `f65efdf`. See
[release notes](RELEASE_NOTES_0.7.3.md) and
[operations](RELEASE_0.7.3_OPERATIONS.md) for accepted images, normal admin
Chat/Overview, preservation, cleanup and rollback. Private context is acquired;
native patches, #102/#103 reviews, controlled publication and #89's six real
demonstrations remain pending. That was the status at the v0.7.3 rollout; the explicitly labelled v0.7.4
provisional Miyagi publication above supersedes it for the first demo.

## Previous versioned patch and outstanding work (2026-10-06)

v0.7.2 is published/deployed from exact source `03638e6`; see
[operations](RELEASE_0.7.2_OPERATIONS.md) and
[image QA](V0.7.2_CONTAINER_QA_2026-10-06.md). Source-balanced retrieval/coverage
and v0.7.1 normal isolated role acceptance closed #105/#101. The deployed
standalone frontend independently reports source-map-js 1.2.2, resolving #110.
Fresh inventory, private backup/restore, source-combination/filter checks and
normal v0.7.2 admin candidate/production/history checks passed; cleanup is complete.
The [pre-deployment audit](PRE_DEPLOYMENT_AUDIT_2026-10-06.md) records source
readiness fixes and [script status](../scripts/README.md).

Open work remains independently tracked: scientific ANEMONE evidence (#102),
historical SST preparation (#103), six real research demos (#89), OS advisories
(#104), explicitly deferred live mobile QA (#107) and transient sign-out (#108).
No real scientific approval is implied by completed synthetic or role checks.

Historical SST #103 now has implemented census/comparison/acquisition tooling and
bounded collection compatibility. The fresh READ ONLY census covers 216 reported
coordinate locations in 75 acquisition tiles, 2017–2023; unresolved coordinates
remain explicit. [Implementation evidence and remaining acceptance](HISTORICAL_SST_ISSUE_103_IMPLEMENTATION.md)
distinguish tested software and authenticated MUR/Himawari probes from pending
scientific comparison, product/QC review, full archive and reviewed publication.
[Dated comparison](HISTORICAL_SST_PRODUCT_COMPARISON_2026-10-06.md) records the user's
MUR v4.1 primary archive choice and Himawari's optional separate retrieval role.
The [dated acquisition evidence](HISTORICAL_SST_ACQUISITION_PILOT_2026-10-06.md)
adds private cloud storage/resume verification, recovered `04.1nrt` originals
that retain final-series gaps, and a capped serial raw worker.
The current [hybrid strategy](HISTORICAL_SST_HYBRID_2026-10-07.md) supersedes the
interrupted native-tile bulk run, retains its verified archive, and reduces the
planned raw volume/request count. Provider recovery and live hybrid acceptance
precede acquisition; scientific review and publication remain separate gates.

The release sections below preserve earlier decisions and evidence; v0.7.2
supersedes their statements about current production traffic and role deferrals.

## v0.6.0 published release: chat settings

The [adopted v0.6.0 plan](RELEASE_0.6.0_PLAN.md) is implemented and released:
independent source checkboxes, per-source filters, enforcement across evidence
paths, provider-effective generation controls, per-account browser settings
and bounded issue #70 fixes. [Verification and live release gates](RELEASE_0.6.0_IMPLEMENTATION.md)
include the applied history constraint migration `20261001_0014`. The immutable
GCP security-amended revision served 100% of production traffic before v0.6.1. The user
approved promotion with authenticated UI/history and repeated scientific-answer
QA deferred. Issue #70 was subsequently resolved for its agreed English scope in v0.6.1. See the [operations record](RELEASE_0.6.0_OPERATIONS.md).
The [readiness audit](V0.6.0_READINESS_AUDIT_2026-10-01.md) records the baseline
and the historical private-cloud authentication limit, since resolved.

## Published patch: v0.6.1

The user assigned the remaining v0.6.0 work to
[the v0.6.1 patch plan](RELEASE_0.6.1_PLAN.md) on 2026-10-02. The
[production browser QA](RELEASE_0.6.0_BROWSER_QA_2026-10-01.md) verified current-admin
settings, live source choices, scoped answers, downloads and provenance, while
reproducing two count-question paraphrases that wrongly ask for already-applied
filters. Track implementation separately from acceptance and release:

- [x] V061-01: fix exact-count routing/clarification and regressions.
- [x] V061-02: settings/account/storage lifecycle checks and repairs passed in isolated fixtures.
- [x] V061-03: admin, keyboard/mobile and history checks passed; live viewer/researcher checks explicitly user-deferred. Japanese acceptance is separately user-deferred.
- [x] V061-04: bounded English scientific matrix reviewed; corrected claims rerun and guarded rejection recorded.
- [x] V061-05: 0.6.1 metadata, source CI/build records and candidate prepared; live/scientific acceptance tracked above.
- [x] V061-06: exact-source v0.6.1 tag/release published; canonical GCP rollout and post-cutover checks passed; temporary QA access/resources removed.

Production revision `ocean-platform-v061-assay1002` serves 100% traffic from
validated source/tag `fd7dd41`. The compatible v0.6.0 rollback is retained.
The agreed English matrix for issue #70 passed and the issue is closed; see
[operations](RELEASE_0.6.1_OPERATIONS.md) for deployment and deferred checks.

## Repository maintenance after v0.6.1

The [2026-10-02 maintenance record](REPOSITORY_MAINTENANCE_2026-10-02.md)
tracks merged dependency updates, completed branch cleanup and evidence-backed
security notice dispositions. These source changes are separate from the
published v0.6.1 deployment.

Retired-manifest alerts were reconciled on 2026-10-06. Remaining maintenance:
harden the container OS/tooling findings recorded by candidate/production image
scans, and plan an explicit SQLAlchemy 2.1 database-driver migration. The
compatible maintenance patch retains SQLAlchemy 2.0 / psycopg2. A production
rollout requires the normal release and acceptance gates.

## v0.7.0 software published; real research demonstrations deferred (historical rollout)

The [accepted v0.7.0 plan](RELEASE_0.7.0_PLAN.md) translates
[issue #89](https://github.com/jarondlk/ocean-platform/issues/89) and its research
references into six reproducible time-series, spatial and matched-year questions.
The [2026-10-04 investigation](V0.7.0_DISCOVERY_2026-10-04.md) records the current
code/data gaps. The [implementation candidate](RELEASE_0.7.0_IMPLEMENTATION.md)
adds reviewed registries, product-aware SST panels, exact detection-frequency
calculations, immutable publication and six typed Chat workflows with charts and
exports. [PR #99](https://github.com/jarondlk/ocean-platform/pull/99) is merged;
exact-source CI, image/security review, backup/isolated restore, additive migration
and real admin candidate/production Chat/history/auth checks passed. The exact
v0.7.0 source is published and serves 100% traffic. The six real demos and live
viewer/researcher sign-in checks are explicitly user-deferred. No real registry
or research publication was applied; complete live role checks before research
approvals. See [operations](RELEASE_0.7.0_OPERATIONS.md) for verified rollout,
cleanup, manual-job alignment, rollback and retained residual security findings.

Implementation order: establish a reviewed physical-sample denominator and
eligible geographic cohort; obtain historical product-aware SST; qualify
area/time links; compute deterministic detection frequencies and matched
comparisons; publish immutable results shared by Chat, charts and exports;
complete real-data, role/history, security and release acceptance.

The local SST filename range is December 2025–February 2026, and the inspected
files are JCOPE-T model products. They cannot satisfy a 2020–2023 satellite-SST
comparison. Source-occurrence counts, unconfirmed grids and unknown
classification cannot silently become physical-sample detection frequencies.
Finalize the demonstrable region/period/product after the readiness census;
retain explicit dispositions for the original and any accepted alternative
examples. SQLAlchemy 2.1, autonomous refresh and inferential distribution models
remain separate work.

## Completed MVP hardening: v0.4.3

The ordered implementation plan is
[`RELEASE_0.4.3_PLAN.md`](RELEASE_0.4.3_PLAN.md). It covers:

1. classification tri-state validation and corrupt-lineage fail-closed handling;
2. controlled operational application/failure events;
3. hybrid retrieval transaction isolation and request-contract consistency; and
4. one shared scientific-eligibility contract for Data and analysis.

The pilot remains scientifically `unknown`. All four PR scopes were reviewed in
PR #58 and deployed on 2026-09-10. The backup, migration, immutable build, job
canaries, rollout, and remaining acceptance work are recorded in
[`RELEASE_0.4.3_OPERATIONS.md`](RELEASE_0.4.3_OPERATIONS.md).

## Completed MVP: ANEMONE eDNA Integration

Released as `v0.4.0`: ANEMONE MiFish environmental-DNA metabarcoding
as a first-class, provenance-traced source family. The implementation contract,
scientific boundaries, security requirements, and acceptance gates are in
[`docs/ANEMONE_INTEGRATION_PLAN.md`](ANEMONE_INTEGRATION_PLAN.md).

- [x] PR1: secure bounded acquisition and executable raw-data contract.
- [x] PR2: canonical eDNA schema, normalization, lineage, and transactional
      upsert.
- [x] PR3: retrieval, answer audit, API, Data view, and evidence navigation
      (deployed; review fixes included).
      Implementation contract:
      [`docs/ANEMONE_PR3_PLAN.md`](ANEMONE_PR3_PLAN.md).
- [x] PR3 review fixes: structured analysis-context scope, UTC date filtering,
      and generation-safe retrieval fallback publication.
- [x] PR4: descriptive biodiversity analysis, controls, assignment comparison,
      immutable exports/citations, and profile-gated CTD/SST observation input
      (deployed; no qualified live CTD/SST linkage profile was claimed).
      Implementation record and scientific gates:
      [`docs/ANEMONE_PR4_PLAN.md`](ANEMONE_PR4_PLAN.md).
- [x] Follow-up audit gate: verify complete registered analysis manifests,
      retain historical citation provenance, and filter cohorts before ranking.
- [x] PR5 code: registered local/GCS object publication, bounded manual stages,
      pinned job templates, immutable recipe delivery, saved-answer review checks.
- [x] PR5 rollout: bounded pilot, GCS/Cloud Run validation, migration and
      rollback rehearsal, deployment, and `v0.4.0` release. Classification and
      full scientific/model acceptance were explicitly deferred, not passed.
      Historical plan and release evidence:
      [`docs/ANEMONE_PR5_PLAN.md`](ANEMONE_PR5_PLAN.md).

The source type is `edna_metabarcoding` and the provider is `anemone`.
Interpreted MiFish tables are the MVP ingestion boundary. Raw FASTQ files are
inventoried and cited but are not downloaded or processed by default. The
short-lived download credential keeps acquisition manual until a reviewed
machine-access arrangement exists.

## Completed MVP: ANEMONE Classification and No-Evidence Safety

The classification and no-evidence workflow was released as `v0.4.1`, and its
direct exclusion-reason presentation was released as `v0.4.2`, without changing
the retained pilot's `unknown` classification. The detailed work order is in
[`docs/ANEMONE_NEXT_PATCH.md`](ANEMONE_NEXT_PATCH.md).

- [x] Provide an authenticated, evidence-backed draft/review/approve-or-reject classification
      path with a real reviewer identity, timestamp, rationale, exact source
      rows, and immutable audit history.
- [x] Preview classification effects against current canonical data using the
      existing analysis algorithm without changing corpus or publication state.
- [x] Apply approved classifications through normalization, canonical import,
      retrieval publication, analysis regeneration, embeddings, and provenance.
- [x] Keep unknown and control samples excluded until an approved review is
      published; never infer classification from names or coordinates.
- [x] Add deterministic no-evidence abstention before model generation, with
      durable outcome metadata and pending-publication handling.
- [x] Show applied recipe/retrieval filters and empty-cohort outcomes directly
      in Chat.
- [x] Complete exclusion-reason presentation across Data and analysis views.
      The v0.4.2 release exposes sample eligibility and exact reason codes in
      Data, and makes Eligibility and Exclusions first-class analysis tables.
- [ ] Run the deferred researcher acceptance matrix, including source-only,
      environmental-only, invalid/empty-cohort, citation, and rollback cases.

The remaining unchecked item is scientific acceptance work, not permission to
infer or apply a classification. `unknown` remains a valid final outcome.

## Near-Term Priority: Manual Scheduled Batch Updates

Goal: make updates repeatable enough to run manually on a schedule, such as
weekly or monthly, without making ingestion automatic yet.

- [x] Add a single orchestration command, `scripts/run_pipeline.py`,
      that runs the full batch in order:

  ```bash
  python scripts/ingest.py
  python scripts/build_retrieval_docs.py
  python scripts/run_pre_analysis.py
  python scripts/run_reliability.py
  python scripts/database_backup.py create
  python scripts/load_db.py --upsert --embed
  ```

- [x] Add flags to the orchestration command:
  `--skip-sst`, `--no-embed`, `--validate-only`, `--preflight-only`,
  `--execute`, `--reset-db`, and `--tag RUN_NAME`.
- [x] Write timestamped run logs under `data/pipeline_runs/` with command
      status and elapsed time.
- [x] Write a manifest snapshot for each run, including raw file paths,
      row counts, generated artifact paths, database snapshots, and diffs.
- [x] Add a provenance manifest layer that traces raw files, derived artifacts,
      retrieval documents, and embedding treatment.
- [x] Move hosted Provenance manifest and trace reads to integrity-verified,
      immutable snapshots published by the manual pipeline.
- [x] Add read-only `--upsert --dry-run` planning.
- [x] Add a documented manual schedule, for example:

  ```bash
  # 1. Place updated raw files in data/raw/ and onagawa_sst_subset/
  # 2. Run validation
  python scripts/run_pipeline.py --validate-only

  # 3. Run full scheduled batch
  python scripts/run_pipeline.py --execute --tag 2026-03-update --embed
  ```

- [x] Add a verified PostgreSQL backup before each database mutation and
      document artifact snapshot/off-host retention responsibilities.

## Data Ingestion Improvements

- [x] Add a manual provenance manifest command:

  ```bash
  python scripts/build_provenance_manifest.py --write --run-id 2026-03-update
  ```

- [x] Add stricter validation for expected raw columns, date ranges, sample ID
      formats, and duplicate sample IDs before writing outputs.
- [x] Make `onagawa_sst_subset/` expectations explicit with a generated manifest
      because the raw NetCDF tree is intentionally not tracked in git.
- [x] Add source-specific input reports:
  CTD rows/casts, metagenome samples/runs/taxa, SST files/days.
- [x] Add row-count and sample-count diffing between the previous run and the
      new run.
- [x] Add row-level source hashes for keyed corpus records.

## Database Loading Improvements

- [x] Make transactional `--upsert --embed` the default scheduled update path
      while retaining stale keys for explicit operator review.
- [x] Add read-only upsert dry-run planning for keyed tables and retrieval
      document embedding refresh candidates.
- [x] Add a database backup command before mutation, using `pg_dump` or an
      equivalent containerized backup command.
- [x] Add mutating idempotent upsert support for tables keyed by `sample_id`,
      `doc_id`, `event_id`, and SST timestamps, using row hashes and a staging
      transaction as the safety contract.
- [x] Add Alembic migrations for application metadata tables.
- [x] Add PostgreSQL/pgvector CI integration tests for migrations, invitation
      acceptance, user persistence, audit events, shared rate limits, repeated
      upserts, and isolated restore checks.

## Containerization and Deployment

- [x] Archive the legacy Streamlit `Containerfile` and compose overlay under
      `archive/legacy-streamlit/`.
- [x] Add `deploy/compose/ollama.yml` for optional containerized Ollama.
- [x] Add a server deployment guide with reverse proxy/TLS, backups, and
      private-only Ollama networking.
- [x] Add a production environment template and private-service Compose
      topology for server deployments.
- [x] Deploy the bounded managed GCP prototype with workload identity, Google
      OIDC, Cloud Run/Jobs, Cloud SQL, Cloud Storage, Secret Manager, Vertex AI,
      budget controls, and tested rollback.
- [ ] Decide where large raw and generated artifacts live on a server:
      local volume, NAS, S3-compatible object storage, or managed bucket.

## Cloud UI Replacement

Streamlit remains useful as historical reference material for thesis demos,
screenshots, and parity checks. The cloud-facing implementation direction is
now a conventional web architecture: Next.js frontend plus FastAPI backend.

- [x] Archive the Streamlit UI under `archive/legacy-streamlit/` rather than
      keeping it as the active root entrypoint.
- [x] Extract reusable application behavior behind FastAPI endpoints so the
      frontend calls APIs rather than importing Streamlit-specific functions.
- [x] Prototype a small API layer first: query, retrieve, ask, evidence search,
      dataset status, pipeline run status, and evaluation results.
- [x] Start a Next.js + FastAPI proof of concept.
- [x] Refresh the public README screenshots with current Next.js/FastAPI
      prototype captures.

Candidate directions:

| Option | Fit | Tradeoff |
| --- | --- | --- |
| [Next.js](https://nextjs.org/docs) frontend + [FastAPI](https://fastapi.tiangolo.com/) backend | Best likely cloud-facing architecture; strong for auth, routing, polished UI, streaming chat, and API separation | Requires a TypeScript/React frontend |
| FastAPI + server-rendered templates/HTMX | Simpler than React; keeps most code Python-side | Less rich for complex dashboards and interactive exploration |
| [Dash](https://dash.plotly.com/) | Good for scientific dashboards and Plotly-heavy analytics | Less flexible for polished app/product UX than a custom frontend |
| Keep archived Streamlit runnable | Useful for private parity checks and historical reference | Not the forward path for public cloud UX, auth, multi-user polish, or frontend maintainability |

Evaluation criteria:

- [x] Invite-only OIDC authentication, verified-email invitation acceptance,
      viewer/researcher/admin authorization, suspension, and audit events.
- [x] Keep local mock credentials isolated while presenting a single neutral
      production sign-in action.
- [x] Select and configure Google OIDC with hosted email/password,
      recovery, MFA, lockout, and abuse protection.
- [ ] Streaming token-by-token chat UX.
- [x] Source-citation rendering, Markdown answer rendering, and answer trust
      report in the Chat interface.
- [x] Explore evidence panel tables, filters, charts, and CSV downloads.
- [x] API contract between frontend and RAG backend, including the authenticated
      Next.js proxy boundary.
- [x] Prove deployment on one managed-cloud prototype with immutable builds,
      bounded jobs, authentication, rollback, and cost ceilings.
- [ ] Automate a reviewed release workflow without weakening manual cost and
      production-approval gates.
- [ ] Maintainability for a mostly Python codebase.
- [x] Ability to show pipeline freshness, database health, model health, and
      evaluation reports clearly.

Current migration direction: **Next.js + FastAPI**, with Streamlit kept only as
an archived reference for remaining parity checks.

## App and RAG Improvements

- [ ] Use `archive/legacy-streamlit/app.py` only to identify remaining parity
      gaps; implement new UI behavior in Next.js and reusable behavior in
      FastAPI/service modules.
- [x] Surface manual pipeline freshness, active/background job state, logs,
      history, and artifact diffs in the UI.
- [x] Surface provenance manifest, document trace, embedding treatment, and
      upsert dry-run planning in the UI.
- [x] Add a health/status page for PostgreSQL, local JSONL fallback, Ollama,
      model availability, and artifact presence.
- [x] Add linked cross-source evidence expansion for retrieval/chat requests.
- [x] Add context-aware answer citation audit and trust report UI.
- [x] Replace historical README screenshots with current prototype screenshots.
- [x] Add validated citation links from answers and trust reports into exact
      provenance, sample, source-data, analysis, and reliability views.
- [ ] Add clearer warnings when the app is using local BM25 fallback instead of
      PostgreSQL/pgvector.

## Evaluation and Quality

- [x] Provide saved runs, reports, analytics, questions, Standard/Ablation
      controls, comparison, and CSV exports in the Evaluation UI.
- [x] Validate a bounded Vertex Baseline/Full evaluation through the manual
      `ocean-evaluation` Cloud Run Job and reopen its artifacts in the UI.
- [ ] Connect the Evaluation start controls to the external Cloud Run Job with
      a least-privilege execution bridge and server-side workload ceilings.
- [ ] Run the full ablation study after each major data update.
- [ ] Add a short scheduled-update QA checklist:
  tests pass, pipeline completes, document counts look plausible, app starts,
  representative questions retrieve expected sources.
- [x] Add opt-in LLM-as-judge and quality scoring controls while keeping them
      disabled for bounded smoke runs by default.
- [ ] Calibrate judge scoring, define its retention/access policy, and approve
      its cost envelope before making it a routine release gate.

## Later: Incremental or Automatic Ingestion

These are intentionally **not** the immediate plan.

- [ ] Add incremental detection of new/changed raw files from manifests.
- [ ] Add per-source incremental jobs for CTD, metagenome, and SST.
- [ ] Add opt-in, policy-backed deletion handling for stale database keys.
- [ ] Add a scheduler, such as cron/systemd timer, GitHub Actions self-hosted
      runner, Airflow, Prefect, or cloud scheduled jobs.
- [ ] Add file-watcher or object-storage event ingestion only if data arrival
      becomes frequent enough to justify it.

v0.6.1 was published and deployed on 2026-10-02 after source/build/security, 48 deterministic runs and the bounded 31-response English scientific matrix passed. Admin/mobile/keyboard and 11 candidate history readbacks passed. Live viewer/researcher and Japanese acceptance are explicitly user-deferred. [Scientific QA](RELEASE_0.6.1_SCIENTIFIC_QA.md) retains earlier rejected attempts and accepted case dispositions; [operations](RELEASE_0.6.1_OPERATIONS.md) records verified deployment, cleanup and rollback.
