# OCEAN v1 beta — current status

As of **2026-11-30 JST**. This page is kept short and replaced, not appended.
The dated log is in [STATUS_HISTORY.md](STATUS_HISTORY.md); the remaining
work is in [beta/USABLE_BETA_PLAN.md](beta/USABLE_BETA_PLAN.md).

## What is live

| Part | State |
|---|---|
| Site | `https://beta.oceaninfobio.com`, Google sign-in, invite-only |
| Serving | `ocean-v1-beta-serving` generation 83, revision `ocean-v1-beta-serving-label-c3650fa` (frontend `c3650fa`; API = daily-limit image `5059b589…`) — [API](beta/usable-20261130/daily-limit-live.json) and [frontend](beta/usable-20261130/frontend-edna-label-live.json) receipts |
| Research controller | `ocean-v1-beta-research-controller` generation 13, same daily-limit image as the serving API |
| Research limits | 20 new questions and 20 new answers, shared by all users, in any 24 hours. They cap how many are accepted, not cost |
| Research delivery | Cloud Tasks queue and Scheduler job queue **paused** (read back Nov 30); the only Scheduler job is **paused** (read back earlier on Nov 30); manual operator dispatch only |
| Data in the catalogue | CTD, metagenome, MUR regional SST (2020–2023) and raw ANEMONE eDNA inventory (39 datasets) |
| Monitoring | Alert policies for queue backlog, Research delivery failures and SQL backups are active |
| Experiments | Not available to users (B3 open) |

## What a signed-in user can do today

- Browse the catalogue by collection, folder, search and filters.
- Create investigations and conversations, choose data, and reopen saved work.
- Read saved answers with citations, open evidence, and download CSV/JSON.
- Report a problem by email from the app menu or the About page.

## What does not work yet

- **New questions are not answered automatically.** The question box accepts
  submissions, but delivery is paused, so a new question waits until an
  operator dispatches it. After 90 s the page now tells the user the question
  is saved and still waiting.
- **Free-text questions are not understood.** Research accepts a fixed set of
  exact questions; anything else stops for clarification before the model runs.
  The live guided builder offers only supported questions. One has run live: the
  MUR count matched its expected 1,455
  ([result](beta/usable-20261130/guided-question-live.json)). That run also showed
  that the answer view can get stuck after a new question until Reload is
  selected, and that count answers are hard to read. CTD and metagenome
  counts stay unsupported until a controller change is reviewed
  ([starter questions](beta/usable-20261130/STARTER_QUESTIONS.md)).
- **Answers prepared before Nov 27 keep their old technical wording.** New
  answers read plainly — the re-asked MUR question answered "MUR Miyagi
  2020–2023 — … sea-surface temperature from MUR v04.1; 0.05° grid; … values in
  °C. Not yet scientifically reviewed." ([signed-in check](beta/answers-20261127/answers-signed-in-check.json)).
- **eDNA questions** cannot give scientific results: the live eDNA data is raw
  inventory with unknown or control classifications and no resolved sample
  identities.
- Experiments, Tools, Administration and in-app Feedback are not integrated;
  they are hidden from the interface until they are.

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
