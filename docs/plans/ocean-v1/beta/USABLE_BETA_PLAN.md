# Plan — open work on the beta

> The state described here is that of Dec 3, 2026, before My data and the comparisons.
> The decisions and open work still stand unless [STATUS.md](../STATUS.md) says
> otherwise.

Rewritten 2026-12-03 JST for the chat-assistant beta. Current state:
[STATUS.md](../STATUS.md). The Nov 27 version of this page planned around the
research path (controller, queue, guided questions, experiments), which was
removed on Dec 2; it is kept in Git history (`git show 0c0018e2:docs/plans/ocean-v1/beta/USABLE_BETA_PLAN.md`).
The B0–B5 gates in [BETA_COMPLETION_PLAN.md](BETA_COMPLETION_PLAN.md) belong to
that path and no longer track the beta.

## Where the beta stands

An invited researcher can sign in, ask the chat assistant about eDNA, SST and
CTD in English or Japanese, keep chats on their account, browse the Context
Catalog with plain source records, and report a problem. Administrators manage
people and see the system evaluation. The latest cloud evaluation (208
questions, generation 107) answered every answerable question correctly, with a
median of about 8 s.

What keeps it from being trustworthy for research use is review, not
features: nothing has been scientifically reviewed, and several source facts
are not recorded.

## Who can do what

- **CLI identity (this Mac / Claude):** code, tests, image builds, updates to
  `ocean-v1-beta-serving`, updating and running the `ocean-v1-beta-evaluation`
  job, read-only checks.
- **Operator (you):** SQL, secrets, IAM, new services or jobs, Artifact
  Registry policies, budget decisions, GitHub repository settings.
- **Scientific reviewer:** eDNA taxa and definitions, the source register,
  anything published.

## Work, in order

### 1. Answers can be trusted — blocking for research use

Owner decision (Dec 3): who reviews, and when, is decided later, once the review plan is agreed.

| Step | Owner | Done when |
|---|---|---|
| Review the eDNA taxa, the chat's definitions and the source register entries | Reviewer | Each register entry marked reviewed, or its issues filed |
| Record licences, the ANEMONE citation and the CTD and metagenome creators | You + reviewer (CLI records them) | No "Not recorded" left for these facts; never guessed |
| Review a sample of evaluation answers with the reviewer, including the hard set | Reviewer + CLI | Disagreements turned into new evaluation questions or fixes |

### 2. Evaluation stays honest — important

| Step | Owner | Done when |
|---|---|---|
| Point the evaluation job at each new API image as part of every API release | CLI | Job image matches the serving API after each release |
| Count a decline when the phrase list or the AI judge says the answer declined, and show both | CLI | **On hold** (owner, Dec 3). When resumed: no correct refusal scored as a miss in the next run |
| Decide whether to schedule the job (each run is billable) | You | **Decided Dec 3:** unscheduled for now; runs stay on request |

### 3. Users can get in — important

| Step | Owner | Done when |
|---|---|---|
| Decide the first group of beta users and their roles | You | **Done:** first group decided |
| Invite them from `/admin` | Admin | **Done:** first group invited |
| Short help text: what the data is and what "not reviewed" means | CLI, reviewed by you | **Dropped** (owner, Dec 3): not needed |

### 4. Keep the repository and project healthy — in parallel

See the [repository audit of Dec 3](../../../REPOSITORY_AUDIT_2026-12-03.md).

| Step | Owner | Done when |
|---|---|---|
| Decide the branch of record: make `overhaul` the default branch, or merge it into `main` | You | **Done Dec 3:** `main` holds v1 and is the only branch; Dependabot scans it. Dec 3 also removed the unused archived Streamlit app and its `archive` dependency set and moved the `analysis` set to Pillow 13, clearing the Dependabot alerts (none of these sets is in a deployed image) |
| Prune Artifact Registry by hand (pruned Dec 3 to 17 images: in use, rollback, pinned build bases); an age-based policy would delete pinned bases | CLI | Repository holds only images in use, named for rollback or pinned |
| Decide whether deployment receipts restart, or STATUS.md plus `docs/assistant/` records are the practice | You | START_HERE.md states one rule |
| Remove legacy-only modules once the legacy site is retired | CLI | **Done Dec 3** ([PR #155](https://github.com/jarondlk/ocean-platform/pull/155)): the legacy frontend, `api/main.py` and every Python module that nothing in v1 imports (found by an import graph from the v1 entry points), their tests and the legacy deploy templates are gone; the legacy site builds from tag `v0.7.8-legacy`. Tests green |
| Upgrade `google-genai` and `pandas` major versions on their own branch | CLI | **On hold** (owner, Dec 3). When resumed: evaluation run shows no regression |

## To do

1. You: create the alert for the site being down ([STATUS.md, Open items](../STATUS.md#open-items)).
2. You and the lab: try one real temperature-logger, CTD and eDNA file in My data.

## Decisions needed from you

1. Restart deployment receipts, or keep the current records?

Deferred: who reviews the answers and the source register, and when (after the review plan is agreed).
Settled Dec 3: the first users are invited; the evaluation job stays unscheduled.
