# OCEAN

**Ocean Coastal Ecosystem Archive Nexus** — an invite-only research site for
Japan's coastal ocean data, with a focus on Miyagi Prefecture. It is live at
**[oceaninfobio.com](https://oceaninfobio.com)** (release `v1.0.0`, Google
sign-in, English and Japanese).

You can ask questions in plain English or Japanese, browse every dataset, and
see each eDNA site and species on its own page. Every answer shows the data it
used, where that data came from, and what it cannot tell you.

> The previous site (v0.7) runs at
> [legacy.oceaninfobio.com](https://legacy.oceaninfobio.com) with its
> language-model features off. Its code and README are kept in tag
> [`v0.7.8-legacy`](https://github.com/jarondlk/ocean-platform/tree/v0.7.8-legacy).

## What you can do on the site

| Page | What it does |
|---|---|
| **Ask OCEAN** | A chat assistant that answers from the data through read-only tools. Answers list their sources and limits, and show charts and maps drawn straight from the data they looked up (never written by the model). Chats are saved to your account. |
| **Context Catalog** | Every dataset in OCEAN with an overview, a map, dataset pages and plain-language source records. |
| **eDNA sites and species** | A page for each ANEMONE sampling site (sampling history, taxa found, water temperature) and for each taxon (share of samples with it by year, month and site, and where it was found). Names are ANEMONE's scientific names; English and Japanese common names are not listed yet. |
| **My data** | Researchers and administrators add their own eDNA, CTD and temperature-logger files and see them beside OCEAN's. |
| **About** | Contact details and the data release notes. |
| **Admin** | People & access (invitations, roles, suspension) and the latest system evaluation. |

## Data

| Source | What OCEAN holds |
|---|---|
| [ANEMONE](https://db.anemone.bio/) MiFish eDNA | 3,155 water samples at 316 sites around Japan, 18 Dec 2017 – 29 Sep 2023, with 1,319 taxa detected. Negative controls are left out of counts. |
| MUR SST v4.1 (satellite sea-surface temperature, via NOAA CoastWatch ERDDAP) | The daily value at each eDNA sample's place and day, and daily series for named areas. |
| CTD station profiles | 534 casts at Ishinomaki, Mutsu and Onagawa, Jan 2024 – Nov 2026 (they do not overlap the eDNA period). |

Some things the data cannot tell you, and the assistant says so:

- An eDNA detection means DNA of a taxon was found in a water sample. It is not
  a count of fish, and read counts do not measure abundance.
- Not detecting a taxon does not prove it was absent.
- Detection rates always come with the number of samples behind them.
- Satellite temperature can differ from the water at the sampling spot,
  especially in bays and rivers.

**New data releases.** ANEMONE delivers new data as files, with no fixed
schedule. Rebuild the tables with
`python -m assistant.build_data --raw <downloaded files> --released YYYY-MM-DD`. This compares the
new tables with the current ones and adds a note to
[`catalogue_sources/data_releases.json`](catalogue_sources/data_releases.json),
which the About page shows.

## How it works

```
Browser ──► Cloud Run service "ocean-v1-beta-serving" (Tokyo)
              ├─ frontend   Next.js 15 / React 19 (frontend-v1/hosting): sign-in, pages, proxy
              ├─ api        FastAPI (api/v1_host.py): catalogue, eDNA pages, chat, saved chats, admin
              └─ sql-proxy  Cloud SQL for PostgreSQL (accounts, invitations, saved chats)
                   api ──► Vertex AI (Gemini) for the chat assistant
```

- **The assistant** (`assistant/`) is a tool-calling loop. Its ten read-only
  tools (`assistant/tools.py`) read the built tables and return small results
  that carry their sources and limits. The model never supplies numbers from
  memory. Charts and maps in answers are built from those tool results
  (`assistant/figures.py`).
- **The eDNA pages** (`assistant/edna_pages.py`, `api/edna_routes.py`) are plain
  summaries computed from the same tables, with no model involved.
- **The catalogue** is served from sealed snapshots (`catalogue_sources/`,
  `orchestration/`).
- **Access** is by invitation and Google sign-in. Each route needs a
  permission (`api/auth.py`), and the frontend proxy allows only a fixed list
  of paths (`frontend-v1/hosting/lib/proxy.ts`).
- **Evaluation**: a fixed question set (`evaluation/system/`) runs as the Cloud
  Run job `ocean-v1-beta-evaluation`, and its results appear on the Admin page.

## Run it locally

Requirements: Python 3.12, Node 22, and (for the chat) Vertex AI credentials.

```bash
python3.12 -m venv .venv && .venv/bin/pip install --require-hashes -r requirements/dev.txt
```

```bash
npm --prefix frontend-v1 ci
```

Start the API and the app:

```bash
OCEAN_ASSISTANT_DATA=data/assistant .venv/bin/python -m assistant.dev_server
```

```bash
npx --prefix frontend-v1 next dev frontend-v1/development/assistant --port 3112
```

Open `http://127.0.0.1:3112/?shell=1` to see the whole signed-in app with a
fixed admin test identity. The local API keeps saved chats in a throwaway
SQLite file. `data/assistant` (the built tables) is not in Git; build it with
`python -m assistant.build_data --raw <ANEMONE and CTD files>`, then fetch the
satellite temperatures with `python -m assistant.fetch_sst`.

## Tests

```bash
.venv/bin/python -m pytest
```

```bash
npm --prefix frontend-v1 test
```

```bash
npm --prefix frontend-v1 run typecheck
```

```bash
npm --prefix frontend-v1/hosting test
```

The full Python suite takes about 3 minutes. Tests that need PostgreSQL skip
when no database is available. The evaluation set (`python -m
evaluation.system.run`) makes billable model calls, so run it on purpose. After
a change that can reach the chat, `python -m evaluation.system.check` asks about
60 questions of every kind in about two minutes and prints each wrong answer.

## Repository map

| Path | What it is |
|---|---|
| `api/` | The v1 API host (`v1_host.py`), routes, sign-in and permissions |
| `assistant/` | Chat assistant, tools, answer figures, eDNA pages, data build and release notes |
| `frontend-v1/` | The web app (`src/`), the production host (`hosting/`) and the local dev shell (`development/`) |
| `catalogue_sources/` | Source register, catalogue summary and data release notes |
| `evaluation/system/` | The system evaluation set and runner |
| `deploy/gcp/beta/` | Image packaging for the API and frontend |
| `deploy/gcp-v1/` | Cloud operations: access, evaluation job, domain move |
| `migrations/`, `db/` | Database schema (Alembic) |
| `docs/` | Status, plans, audits and deployment records |

## Documentation

- [START_HERE.md](START_HERE.md): the short guide for anyone picking up the work.
- [docs/plans/ocean-v1/STATUS.md](docs/plans/ocean-v1/STATUS.md): what is
  live now. Earlier releases are in
  [STATUS_HISTORY.md](docs/plans/ocean-v1/STATUS_HISTORY.md).
- [docs/RUNBOOK.md](docs/RUNBOOK.md): operating the site: releasing, going back, logs,
  restoring the database.
- [deploy/gcp-v1/dev-environment/README.md](deploy/gcp-v1/dev-environment/README.md):
  how changes go through `dev` and dev.oceaninfobio.com before the live release.
- [AGENTS.md](AGENTS.md) and
  [deploy/gcp-v1/CLI_AUTOMATION.md](deploy/gcp-v1/CLI_AUTOMATION.md): cloud
  access from the operator's Mac.
- [docs/README.md](docs/README.md): legacy (v0.7) documents and release notes.
- [SECURITY.md](SECURITY.md): how to report a security problem.

## License

[MIT](LICENSE)
