# Start here

`main` holds OCEAN v1 (release `v1.0.0`). The legacy v0.7 code was removed
from `main` on Dec 3; it lives on in tag `v0.7.8-legacy`, which the legacy site
is built from. Read this page first; `README.md` is the public overview of v1
(the legacy README is kept in that tag).

| | Legacy site (v0.7.x) | OCEAN v1 |
|---|---|---|
| URL | legacy.oceaninfobio.com | oceaninfobio.com (`beta.` and `www.` redirect; [runbook](deploy/gcp-v1/domain-move/README.md)) |
| Branch / release | archived as tag `v0.7.8-legacy` | `main` (first release `v1.0.0`); changes go through `dev` first |
| Frontend | `frontend/` at tag `v0.7.8-legacy` | `frontend-v1/` (Next.js, EN/JA) |
| API entry | `api/main.py` at tag `v0.7.8-legacy` | `api/v1_host.py` |
| Cloud project | `data-infra-infobio` | `ocean-v1-beta-20261101` (Tokyo) |
| Status | archived; LLM features off | invite-only |

The site runs `api/v1_host.py` as the `api` container of the Cloud Run
service `ocean-v1-beta-serving`. It still imports parts of `orchestration/`,
`retrieval/`, `preprocessing/`, `ingestion/`, `schema/` and `db/`; modules
nothing in v1 imports were removed on Dec 3, so anything left there is in use
(or is a fixture for a test of code in use).

## What OCEAN v1 is

An invite-only site for Miyagi coastal monitoring data, signed in with Google:

- **Ask OCEAN** — a chat assistant (`assistant/`) that answers in English or
  Japanese from ANEMONE eDNA, MUR satellite sea-surface temperature and CTD
  profiles through read-only tools, and shows its sources and limits. Chats
  are saved per account. While an answer is prepared it shows a live time
  estimate. Answers can carry charts and maps built from the tool results
  (`assistant/figures.py`), never from model text.
- **Context Catalog** — every sealed collection, with an overview, a map,
  dataset pages and plain-language source records (`catalogue_sources/`),
  plus a page for each eDNA site, taxon and CTD station, and comparisons of two
  sites or two taxa (`assistant/edna_pages.py`).
  The About page lists data release notes
  (`catalogue_sources/data_releases.json`).
- **My data** — researchers and administrators add their own eDNA and CTD files,
  see them beside OCEAN's data and, if they allow it, ask about them in the chat
  ([MY_DATA_PLAN.md](docs/plans/ocean-v1/MY_DATA_PLAN.md)).
- **Admin** — People & access (invitations, roles, suspension) and System
  evaluation (the latest run of the evaluation set, `evaluation/system/`).

The old research path (controller, queue, workspace, experiments) was removed
on Dec 2. The model never writes values from memory: tools read the data and
answers cite them.

## Where things are

- **Operating the site** (release, go back, logs, restore): [docs/RUNBOOK.md](docs/RUNBOOK.md)
- **Current state:** [docs/plans/ocean-v1/STATUS.md](docs/plans/ocean-v1/STATUS.md)
- **Open work and owners:** [USABLE_BETA_PLAN.md](docs/plans/ocean-v1/beta/USABLE_BETA_PLAN.md)
- **Latest repository audit:** [REPOSITORY_AUDIT_2026-12-03.md](docs/REPOSITORY_AUDIT_2026-12-03.md)
- **Assistant deployment records:** [docs/assistant/](docs/assistant/)
- **Evaluation job:** [EVALUATION_JOB_PLAN.md](deploy/gcp-v1/EVALUATION_JOB_PLAN.md)
- **Cloud access from this Mac:** [AGENTS.md](AGENTS.md) and [deploy/gcp-v1/CLI_AUTOMATION.md](deploy/gcp-v1/CLI_AUTOMATION.md)
- **History:** [STATUS_HISTORY.md](docs/plans/ocean-v1/STATUS_HISTORY.md), the
  [planning hub](docs/plans/ocean-v1/README.md) and the
  [archived component evidence (C01–C27)](docs/plans/ocean-v1/EVIDENCE_ARCHIVE.md)
- **Legacy docs and release notes:** [docs/README.md](docs/README.md)

## Run and test locally

```bash
.venv/bin/python -m pytest   # full suite, about 3 minutes; PostgreSQL tests skip without a database
```

```bash
npm --prefix frontend-v1 test
```

```bash
npm --prefix frontend-v1 run typecheck
```

To try the chat with the real assistant and data and a fixed test user, start
the `assistant-api` and `assistant-ui` entries in `.claude/launch.json`, or by
hand:

```bash
OCEAN_ASSISTANT_DATA=data/assistant .venv/bin/python -m assistant.dev_server
```

```bash
npx --prefix frontend-v1 next dev frontend-v1/development/assistant --port 3112
```

The API listens on 127.0.0.1:3111 and keeps saved chats in a throwaway SQLite
file. The assistant needs Vertex AI credentials. On port 3112, `/?shell=1` shows
the whole signed-in app (top bar, Home, Ask OCEAN, Context Catalog, `/admin`)
over a fixed admin test identity, and `/login` shows the sign-in page; see
`frontend-v1/development/assistant/app/shell-dev.tsx` for the options.

To run the evaluation set locally (billable model calls):

```bash
.venv/bin/python -m evaluation.system.run --help
```

## Rules worth knowing

- Do not rewrite history: receipts and records cite commit IDs.
- Do not edit files pinned by receipts (for example `handoff.md` and the
  October audit files); check
  [EVIDENCE_ARCHIVE.md](docs/plans/ocean-v1/EVIDENCE_ARCHIVE.md) first.
- The beta CLI identity may read resources and logs, build images, update
  `ocean-v1-beta-serving` and `ocean-v1-dev-serving`, and update and run the `ocean-v1-beta-evaluation`
  job. SQL, secrets, IAM, new services, other jobs and cleanup policies need
  the operator's own access.
- After an API release, point the evaluation job at the new API image.
- Each serving deployment is recorded in [STATUS.md](docs/plans/ocean-v1/STATUS.md)
  and [RUNBOOK.md](docs/RUNBOOK.md) (generation, revision, images, way back). Receipts under `docs/plans/ocean-v1/beta/` stopped
  on Nov 30; whether to restart them is an open owner decision.
