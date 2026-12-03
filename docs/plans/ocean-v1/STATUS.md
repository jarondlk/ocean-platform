# OCEAN v1 beta — current status

As of **2026-12-03 JST**. This page is kept short and replaced, not appended.
The dated log is in [STATUS_HISTORY.md](STATUS_HISTORY.md); the remaining
work is in [beta/USABLE_BETA_PLAN.md](beta/USABLE_BETA_PLAN.md).

## What is live

| Part | State |
|---|---|
| Site | `https://beta.oceaninfobio.com`, Google sign-in, invite-only |
| Home and landing | Public landing page at `/login` (EN/JA); signed-in users open on Home (generation 86, revision `ocean-v1-beta-serving-home-adc63f1`) — [record](../../assistant/assistant-followups-20261202.json) |
| Ask OCEAN | **Chat assistant** (since Dec 2, serving generation 84; usage logged from generation 85): answers from ANEMONE eDNA, MUR satellite SST and CTD through read-only tools, with sources and limits — [record](../../assistant/assistant-live-20261202.json) |
| Limits | 50 questions per person and 300 for the site per day; 6 per person per minute |
| API | Slim API (since generation 87): sign-in, catalogue, chat and saved chats; the old research backend is removed from the code and image. Current image `snapshot-api@sha256:e48c7223…` (generation 93) |
| Saved chats | Kept per account since Dec 2 (generation 90, revision `ocean-v1-beta-serving-savedui-25cac5e`, frontend `frontend@sha256:c9b5429b…`): table `assistant_chat` (migration `20261202_0022`, applied by the `ocean-v1-beta-db-migrate` job, now on `operator@sha256:353745f6…`); the browser keeps a copy and works offline. Up to 200 chats per account. Rollback: generation 88 revision `ocean-v1-beta-serving-chats-6e4b715` (that API accepts only the old migration head, so roll back to generation 89 `ocean-v1-beta-serving-saved-25cac5e` for the API) |
| Context Catalog | Provenance tab shows a plain-language source card since Dec 2 (generation 92, revision `ocean-v1-beta-serving-provui-5e04770`, frontend `frontend@sha256:5eb9c288…`): who made it, original source, how OCEAN got it, licence, citation, processing, limits, plus file counts, sizes, set checksums and downloadable file lists. Facts come from the reviewed register `catalogue_sources/` (built by `scripts/build_source_register.py`); unknown facts show "Not recorded". Licences, the ANEMONE citation and the CTD and metagenome creators are not yet recorded, and no entry is reviewed yet. Rollback: generation 90 `ocean-v1-beta-serving-savedui-25cac5e`; for the chat links below, roll back to generation 92 `ocean-v1-beta-serving-provui-5e04770` |
| Chat source links | Since Dec 2 (generation 95, revision `ocean-v1-beta-serving-linksfix-169e62a`, frontend `frontend@sha256:078e3fae…`): each source under a chat answer has "About this source", opening its source record at `/?view=catalogue&source=<id>`. Records for the assistant's own data (`ctd-stations`, `mur-sst-erddap`) link to the related catalogue records, and show the assistant's data version (SHA-256 of the 7 data files it reads, live `36eb2025…`). The chat's data and the catalogue's are separate copies processed differently, so links go to source records, not catalogue datasets. Saved chats keep the record id |
| Combined Context Catalog | Since Dec 2 (generation 99, revision `ocean-v1-beta-serving-stored-483664e`; frontend from generation 97 `frontend@sha256:b550f51b…`; API since generation 99, `snapshot-api@sha256:e801ba7b…`): the catalogue opens on one overview of all four sealed collections — totals, a collection timeline by month, a real map (Leaflet over GSI pale tiles: eDNA sites, the SST area, Onagawa Bay marked approximate because the CTD file has no coordinates), filter chips, search, and one list grouped by source and ANEMONE project (eDNA datasets named by sequencing run). Each dataset has a plain page (`?view=catalogue&dataset=<id>&snapshot=<id>`) with records per month, a map, its tables and its source record; the raw tree stays at `?view=catalogue&tree=1`. Data comes from `POST /catalogue/summary`, answered from `catalogue_sources/catalogue_summary.json` shipped in the API image (cut to the collections each user can see; about 4 s, mostly the access check). Refresh it with `scripts/save_catalogue_summary.py` after sealing new collections; until then a collection missing from the file falls back to a background build from ordinary catalogue calls (about 4–5 minutes after each API restart; the page shows "Reading every collection…" meanwhile), cached per access revision and snapshot set. The service gives the API CPU only during requests (`cpuIdle`), so each poll waits up to 11 s to keep the build running; with nobody waiting it pauses. Map tiles load from `cyberjapandata.gsi.go.jp` (CSP `img-src`), so viewers' browsers contact GSI. Rollback: generation 98 `ocean-v1-beta-serving-catalogwait-d969cf6` (live build only), or 95 `ocean-v1-beta-serving-linksfix-169e62a` |
| People & access (admin) | Live since Dec 3 (generation 103, revision `ocean-v1-beta-serving-lastlogin-44d4459`; API `snapshot-api@sha256:0fd73398…`, frontend `frontend@sha256:15a2964d…`; migration `20261203_0023` applied by the `ocean-v1-beta-db-migrate` job, now on `operator@sha256:12b672b8…`, revision `5c3de7c`). At `/admin`, administrators invite a Google address with a role and 7/14/30-day expiry (no email is sent; the page gives a message to copy), change roles, suspend/reactivate, withdraw or renew invitations, and see recent activity. The first sign-in of an invited address creates its account. Nobody can remove their own admin access or leave OCEAN without an active administrator; every change is written to `audit_event`. The serving role has SELECT/INSERT/UPDATE on `app_user` and `user_invitation` and SELECT/INSERT on `audit_event` (no DELETE). Sign-in records `last_login_at` (at most every 15 minutes) and fills a missing display name from Google. Rollback: the generation 99 API refuses head 0023, so keep this API and roll back only the frontend if needed |
| System evaluation (admin) | Live since Dec 3; runs in the cloud since generation 106 (revision `ocean-v1-beta-serving-evalgcs-202afbe`, which adds only `OCEAN_EVALUATION_RESULTS=gs://ocean-v1-beta-20261101-evaluation/system/system_evaluation.json`; images from generation 105: API `snapshot-api@sha256:4a6830f9…`, frontend `frontend@sha256:3804d7c5…`). `/admin#evaluation` shows the latest run of `python -m evaluation.system.run`: 208 EN/JA questions (questions v2) whose answers are computed straight from the assistant's data tables, asked to the real assistant. 132 core questions (one lookup) and 76 hard ones (two-place and two-year comparisons, two-step lookups, follow-up turns in one conversation, depth/variable-filtered CTD, daily SST coverage, misleading premises); the page breaks results down by difficulty. Deterministic retrieval and answer metrics with 95% Wilson/bootstrap intervals; AI-judged scores secondary. Run of Dec 3 (code `b6e05cc`, gemini-3.8-flash, 11 min): answer correct 176/176 (core and hard), values retrieved 99%, numbers grounded 99.3% (31 self-computed totals), declined 32/32 unanswerable or misleading, consistent 20/20, median 9.5 s, p95 64 s, about 1.9 M input tokens. Even the hard set is at the ceiling: differences between versions will show first in grounding, latency and tokens. Refusals are now detected in the answer's opening paragraph only. Cloud job `ocean-v1-beta-evaluation` (own service account: Vertex AI plus the results bucket only; grants in `deploy/gcp-v1/EVALUATION_JOB_PLAN.md`, applied Dec 3) runs on request with `./scripts/gcloud_beta.sh run jobs execute ocean-v1-beta-evaluation --project ocean-v1-beta-20261101 --region asia-northeast1`; first cloud run (execution `l5llm`, 6 min): answer correct 176/176, declined 31/32 (the miss, "does not track catch statistics", is a correct refusal the check now recognises in code; the job picks the fix up with the next image), p50 7.5 s, p95 17 s. After an API release, point the job at the new image (`run jobs update --image`). No schedule yet. Rollback: generation 105 `ocean-v1-beta-serving-evalhard-202afbe` (page reads the image's results file) |
| Chat answer-time estimate | Live since Dec 3 (generation 107, revision `ocean-v1-beta-serving-eta-c0b79e5`; API `snapshot-api@sha256:7fed1e9c…`, frontend `frontend@sha256:01f81ae1…`). While an answer is prepared the chat shows "about N s left", then "almost done", then "taking longer than usual". The chat stream sends an `estimate` event first and again as each data lookup starts. The estimate comes from the latest system evaluation run (`assistant/timing.py`: median and 90th percentile per language, by lookups made, at least 5 answers per cell). It refreshes whenever a new evaluation run lands, so no separate timing experiment is needed. Difficulty level was not used: it did not predict answer time (core median 7.7 s, hard 6.9 s), while lookups made did (5 s for one, 12 s for four or more). Runs from this image on record when each lookup starts (`tool_seconds`); the current cloud run predates that, so lookups are taken as evenly spaced. The evaluation job now uses the API image above. Rollback: generation 106 `ocean-v1-beta-serving-evalgcs-202afbe` |
| Old research infrastructure | Deleted Dec 2: research controller service, `ocean-v1-beta-research` queue, b4 sweep job, the two research alerts and 17 one-off research/diagnostic jobs. Kept: database jobs, enrollment job, SQL backup alert, service accounts, secrets and all database tables |
| Plan | [Vision and simplification plan](https://claude.ai/artifact/JVWFjPZSjDA92NNz1mQRKN) |

## What a signed-in user can do today

- Ask questions about eDNA samples, fish detected, places, satellite SST and CTD in English or Japanese, with follow-ups.
- Browse the catalogue by collection, folder, search and filters.
- Keep many chats with rename, archive and delete; they are saved to the account and appear on any device.
- Report a problem by email from the app menu or the About page.

## What does not work yet

- Answers are not scientifically reviewed; the eDNA taxa and the chat's definitions need a reviewer.
- CTD (2024-01 to 2026-11) and eDNA (2017-12 to 2023-12) do not overlap in time.
- Some answers take up to about 90 s.
- The first catalogue load on a new instance can time out (data version list over 15 s); a retry works.

## Milestones

| Milestone | State |
|---|---|
| B0 resume/preflight | Done (Nov 14) |
| B1 usable Research path | Accepted (Nov 16): real cited CTD answer, reload, recovery checks |
| B2 data and catalogue | Mostly done; live withdrawal check on a disposable source open |
| B3 production experiments | Private worker lifecycle passed; signed-in experiment journey open |
| B4 durable operations | Alerts live; unattended delivery, hosted restore and worker recovery open |
| B5 acceptance and release | Not started |

## Known issues

- CI: the legacy `frontend/` dependency audit fails until the Next.js security
  bump (PR #141, blocked on PR #142) reaches `main` and `overhaul`.
- The B3 experiment-read workflow fails since Nov 30: its packager has no
  recorded supersession for the readable-answers change to
  `orchestration/research_synthesis.py`. Neither live image comes from it.
- The C26 acceptance check reports source changes since Oct 29 that were never
  recorded as authorized supersessions; this must be resolved before B5.
- Full cold navigation measured 17.7 s on Nov 16 (accepted as a known
  limitation); the focus-reload fix removes repeated reloads but has not been
  re-measured. On Nov 27 a cold open of a saved answer took about 6.5 s for
  answer events and 5.5 s for the evidence list. On Nov 30 (gen 81, one reload)
  a saved answer took about 13.8 s: the page waits for each step in turn and
  shows the answer only after its evidence list is checked. The catalogue took
  about 6 s, of which 5.1 s was the data version list (11.2 s on Research).
