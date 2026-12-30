# OCEAN v1 — current status

As of **2026-12-30 JST**. This page is kept short and replaced, not appended: when a
release is recorded, the row it replaces moves unchanged to [STATUS_HISTORY.md](STATUS_HISTORY.md).
How to release, go back, read logs and restore the database: **[docs/RUNBOOK.md](../../RUNBOOK.md)**.
Open work and owners: [beta/USABLE_BETA_PLAN.md](beta/USABLE_BETA_PLAN.md).

## What is live

| Part | State |
|---|---|
| Site | `https://oceaninfobio.com`, Google sign-in, invite-only. Release `v1.1.1` (Dec 30), generation 147, code on `main` at `71c690c9` (PR #305); later commits up to the tag change documents only. `beta.oceaninfobio.com` and `www.` answer 301 to the same path on `oceaninfobio.com`. The legacy site runs at `https://legacy.oceaninfobio.com` (release `v0.7.8-legacy`, language-model features off) |
| CTD dates in the Context Catalog | Since Dec 30 (generation 147, `v1.1.1`, revision `ocean-v1-beta-serving-ctdnote-5e2a2e3`): frontend `frontend@sha256:a8f2dacc…` and API `snapshot-api@sha256:89ec7061…`, the digests on dev (generation 64). PR #304, released with #305: a line under the timeline says that the CTD station pages and the chat have later casts. Way back: generation 146 |
| Chat, My data and website corrections | Dec 30 (generation 146, `v1.1.0`, revision `ocean-v1-beta-serving-chat-efbf1d3`): frontend `frontend@sha256:a79e7755…` and API `snapshot-api@sha256:fdea18cd…`; `main` at `25bc8273`. PRs #292 to #299, released with #300: several places in one chat question, places named with "except", hints for misspelled names, no numbers without a lookup, and how to add data of one's own; more unusual files read in My data; maps by keyboard; pyarrow 26.0.1 and SQLAlchemy 2.1.10; unused science code removed (kept in tag `archive/science-code-2026-12`). The full question set was handled correctly, and five questions on live were right. Way back: generation 145 |
| Housekeeping and corrections | Dec 30 (generation 145, revision `ocean-v1-beta-serving-tidy-6ffe95a`): frontend `frontend@sha256:d5c0ba59…` and API `snapshot-api@sha256:b5c8b7a9…`; `main` at `00c3b215`. PRs #283 and #287 to #290, released with #291: whole months and years in chat periods, clearer remarks and limit messages, more names for a logger's site column, unused code removed. All 240 evaluation questions were right, and two on live. Way back: generation 144 |
| Unknown species names in Ask OCEAN | Dec 30 (generation 144, revision `ocean-v1-beta-serving-names-10f1892`): frontend `frontend@sha256:292ff00e…` (as in 143) and API `snapshot-api@sha256:1ee25a2b…`; `main` at `84e835ab`. PR #285, released with #286: when no taxon has the name asked about, the answer says so instead of counting zero. Two chat questions were right on dev; none was asked on live. Way back: generation 143 |
| Temperature loggers in My data | Since Dec 30 (generation 143, revision `ocean-v1-beta-serving-loggers-dc44d40`): frontend `frontend@sha256:292ff00e…` and API `snapshot-api@sha256:480e9037…`, the digests on dev (generation 54); `main` at `4a1b9139`. PR #279, released with #284. Checked signed in with an invented file, since deleted. Not tested with a real logger file. Way back: generation 142; there, logger datasets stay stored but can't be opened or deleted on the website |
| Dev environment | `https://dev.oceaninfobio.com`, service `ocean-v1-dev-serving`, generation 64, the same images as live. Own database and accounts. [How it works](../../../deploy/gcp-v1/dev-environment/README.md) |
| Database | `ocean_v1_beta` (live) and `ocean_v1_dev` on instance `ocean-v1-beta-sql`, both at `20261223_0024`. Versions up to generation 119 can't start on it |
| Limits | 50 questions per person and 300 for the site per day; 6 per person per minute |
| System evaluation | Job `ocean-v1-beta-evaluation`, run on request only (owner decision, Dec 3); each run is billed. The latest result shows at `/admin#evaluation` |
| Alerts | Failed or skipped SQL backup, by email (recorded Nov 26, not checked since). None recorded for the site being down |
| Plan | [Vision and simplification plan](https://claude.ai/artifact/JVWFjPZSjDA92NNz1mQRKN) |

## What a signed-in user can do today

- Ask questions about eDNA samples, fish detected, places, satellite SST and CTD in English or Japanese, with follow-ups.
- Browse the catalogue by collection, folder, search and filters.
- Open a page for each eDNA site, taxon and CTD station, and compare two sites or two taxa.
- Researchers and administrators: add their own eDNA, CTD and temperature-logger files under My data, see them beside OCEAN's, look up satellite temperatures for them and, if they allow it, ask about them in the chat ([plan and limits](MY_DATA_PLAN.md)).
- Keep many chats with rename, archive and delete; they are saved to the account and appear on any device.
- Report a problem by email from the app menu or the About page.
- Administrators: manage people and see the system evaluation at `/admin`.

## What does not work yet

- AI answers are not scientifically reviewed, and the site says so. The data itself counts as internally reviewed (owner decision Dec 23; no reviewer or date recorded).
- CTD (2024-01 to 2026-11) and eDNA (2017-12 to 2023-09; negative controls to 2023-12) do not overlap in time.
- Most answers take 5–15 s (median about 8 s, 95th percentile about 23 s in the latest cloud evaluation); multi-lookup comparisons take longer.
- The first eDNA dataset page on a new instance takes about 12 s (its data is decoded on first use).

## Open items

Owners and order are in [USABLE_BETA_PLAN.md](beta/USABLE_BETA_PLAN.md).

- **To do, owner: an alert when the site is down.** In the Google Cloud console, project `ocean-v1-beta-20261101`: Monitoring → Uptime checks → create one for `https://oceaninfobio.com/login` with an email alert. The command-line account has no access to Monitoring. In the same place, check that the backup alert is still on.
- **To do: try real files from the lab in My data.** One temperature-logger, one CTD and one eDNA file. Everything so far was tested with invented files only.
- **CTD dates differ between two pages:** the Context Catalog's timeline ends in March 2026, because its sealed CTD collection holds the Onagawa file up to 2026-03-02. The CTD station pages and the chat use the newer tables, up to 2026-11-17. Both are right about their own data, and a note under the timeline says so (since `v1.1.1`). It goes away by itself once a newer CTD collection is sealed.

- **Review:** the four collections available on Dec 23 show "Internally reviewed" (owner decision; `frontend-v1/src/review.ts`). Their sealed records still say `not_reviewed`, and a new collection starts as "Not reviewed". Still marked unreviewed: the MUR rectangle and quality rules, the metagenome genus names (no taxonomist) and the source register's own details.
- **Source facts, for later review:** not recorded, so `catalogue_sources/entries.json` says null (never fill one in by guess):
  - licence: ANEMONE, both CTD collections, the metagenome and both satellite sources;
  - how to cite: ANEMONE, both CTD collections and the metagenome;
  - who made the data and where it came from: both CTD collections and the metagenome.

  Raw files of two of these are in this public repository: `data/raw/ctd/CTD_Onagawa.tsv` and `data/raw/meta/`.
  `LICENSE` (MIT) doesn't say whether it covers data. To decide: may they stay public, and under which terms.
- **CodeQL:** 0 open alerts. On Dec 3, 37 clear-text-password alerts in archived `docs/plans` evidence were dismissed as won't-fix and the one in `deploy/gcp/beta/operator/operator.py` as a false positive (all error messages are literals; results are metadata). Default setup cannot exclude paths, so new evidence copies under `docs/` may raise alerts again.
- **Domain move follow-ups:** none left. Signed-in check passed, HTTP→HTTPS redirect added, the `:443` removed from the HTTPS redirects (the HTTP→HTTPS one still writes it; browsers drop it, so nothing to fix), and the unused `beta.` redirect URI removed from the sign-in client, all Dec 3 ([runbook](../../../deploy/gcp-v1/domain-move/README.md), Phase 2).
- **Evaluation:** the job must follow each API release; the refusal check relies on a phrase list and should also count the AI judge's verdict (that fix is on hold, owner decision Dec 3). Unscheduled by owner decision (Dec 3).
- **Deployment records:** receipts stopped on Nov 30; decide whether to restart them or keep STATUS.md plus `docs/assistant/` records.

The B0–B5 milestones and the research-path known issues were retired on Dec 3; see [STATUS_HISTORY.md](STATUS_HISTORY.md).
