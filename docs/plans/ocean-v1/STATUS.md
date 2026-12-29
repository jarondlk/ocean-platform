# OCEAN v1 — current status

As of **2026-12-29 JST**. This page is kept short and replaced, not appended: when a
release is recorded, the row it replaces moves unchanged to [STATUS_HISTORY.md](STATUS_HISTORY.md).
How to release, go back, read logs and restore the database: **[docs/RUNBOOK.md](../../RUNBOOK.md)**.
Open work and owners: [beta/USABLE_BETA_PLAN.md](beta/USABLE_BETA_PLAN.md).

## What is live

| Part | State |
|---|---|
| Site | `https://oceaninfobio.com`, Google sign-in, invite-only. Generation 143, code on `main` at `4a1b9139` (PR #284). `beta.oceaninfobio.com` and `www.` answer 301 to the same path on `oceaninfobio.com`. The legacy site runs at `https://legacy.oceaninfobio.com` (release `v0.7.8-legacy`, language-model features off) |
| Temperature loggers in My data | Since Dec 29 (generation 143, revision `ocean-v1-beta-serving-loggers-dc44d40`): frontend `frontend@sha256:292ff00e…` and API `snapshot-api@sha256:480e9037…`, the digests on dev (generation 54); `main` at `4a1b9139`. PR #279, released with #284. Checked signed in with an invented file, since deleted. Not tested with a real logger file. Way back: generation 142; there, logger datasets stay stored but can't be opened or deleted on the website |
| Corrected lookups, current packages | Dec 29 (generation 142, revision `ocean-v1-beta-serving-numbers-64dd9b2`): frontend `frontend@sha256:b9643293…` and API `snapshot-api@sha256:1ae8da29…`. PRs #275 to #278 and #280, released with #281. 32 varied chat questions checked against the tables on live |
| Wider file checks, error pages, accessibility, faster start | Since Dec 29 (generation 141, revision `ocean-v1-beta-serving-recheck-a475ed7`): frontend `frontend@sha256:f9d9a272…` and API `snapshot-api@sha256:68ff00c2…`, the digests on dev (generation 51); `main` at `15159972`. PRs #263 to #267, released with #268: more ways of writing dates, times, names and depths are read, and what can't be read is reported; clearer sign-in, error and not-found pages; limits on request size; keyboard and screen-reader improvements. The service's startup checks run more often and startup CPU boost is on ([details](../../../deploy/gcp-v1/OPERATIONS.md#starting-for-the-first-visitor)). Checked signed in on dev and live with invented files, since deleted; no errors logged. Not tested: a real screen reader, and an ANEMONE folder on dev or live after #267. Way back: route to generation 140 (`ocean-v1-beta-serving-ctdkeep-d6abd45`), which checks saved datasets again by its own rules, so some files read since may show problems there. |
| Dev environment | `https://dev.oceaninfobio.com`, service `ocean-v1-dev-serving`, generation 51, the same images as live; revision name not recorded. Own database and accounts. [How it works](../../../deploy/gcp-v1/dev-environment/README.md) |
| Database | `ocean_v1_beta` (live) and `ocean_v1_dev` on instance `ocean-v1-beta-sql`, both at `20261223_0024`. Versions up to generation 119 can't start on it |
| Limits | 50 questions per person and 300 for the site per day; 6 per person per minute |
| System evaluation | Job `ocean-v1-beta-evaluation`, run on request only (owner decision, Dec 3); each run is billed. The latest result shows at `/admin#evaluation` |
| Alerts | Failed or skipped SQL backup, by email (recorded Nov 26, not checked since). None recorded for the site being down |
| Plan | [Vision and simplification plan](https://claude.ai/artifact/JVWFjPZSjDA92NNz1mQRKN) |

## What a signed-in user can do today

- Ask questions about eDNA samples, fish detected, places, satellite SST and CTD in English or Japanese, with follow-ups.
- Browse the catalogue by collection, folder, search and filters.
- Open a page for each eDNA site, taxon and CTD station, and compare two sites or two taxa.
- Researchers and administrators: add their own eDNA and CTD files under My data, see them beside OCEAN's, look up satellite temperatures for them and, if they allow it, ask about them in the chat ([plan and limits](MY_DATA_PLAN.md)).
- Keep many chats with rename, archive and delete; they are saved to the account and appear on any device.
- Report a problem by email from the app menu or the About page.
- Administrators: manage people and see the system evaluation at `/admin`.

## What does not work yet

- AI answers are not scientifically reviewed, and the site says so. The data itself counts as internally reviewed (owner decision Dec 23; no reviewer or date recorded).
- CTD (2024-01 to 2026-11) and eDNA (2017-12 to 2023-12) do not overlap in time.
- Most answers take 5–15 s (median about 8 s, 95th percentile about 23 s in the latest cloud evaluation); multi-lookup comparisons take longer.
- The first eDNA dataset page on a new instance takes about 12 s (its data is decoded on first use).

## Open items

Owners and order are in [USABLE_BETA_PLAN.md](beta/USABLE_BETA_PLAN.md).

- **Review:** the four collections available on Dec 23 show "Internally reviewed" (owner decision; `frontend-v1/src/review.ts`). Their sealed records still say `not_reviewed`, and a new collection starts as "Not reviewed". Still marked unreviewed: the MUR rectangle and quality rules, the metagenome genus names (no taxonomist) and the source register's own details.
- **Source facts:** licences, the ANEMONE citation and the CTD and metagenome creators are not recorded.
- **CodeQL:** 0 open alerts. On Dec 3, 37 clear-text-password alerts in archived `docs/plans` evidence were dismissed as won't-fix and the one in `deploy/gcp/beta/operator/operator.py` as a false positive (all error messages are literals; results are metadata). Default setup cannot exclude paths, so new evidence copies under `docs/` may raise alerts again.
- **Domain move follow-ups:** none left. Signed-in check passed, HTTP→HTTPS redirect added, the `:443` removed from the HTTPS redirects (the HTTP→HTTPS one still writes it; browsers drop it, so nothing to fix), and the unused `beta.` redirect URI removed from the sign-in client, all Dec 3 ([runbook](../../../deploy/gcp-v1/domain-move/README.md), Phase 2).
- **Evaluation:** the job must follow each API release; the refusal check relies on a phrase list and should also count the AI judge's verdict (that fix is on hold, owner decision Dec 3). Unscheduled by owner decision (Dec 3).
- **Deployment records:** receipts stopped on Nov 30; decide whether to restart them or keep STATUS.md plus `docs/assistant/` records.

The B0–B5 milestones and the research-path known issues were retired on Dec 3; see [STATUS_HISTORY.md](STATUS_HISTORY.md).
