# Plan — from current beta to a usable beta

Written 2026-11-27 JST. Current state: [STATUS.md](../STATUS.md). This plan
orders the work so that invited researchers can rely on the beta as early as
possible; the full release gates stay in
[BETA_COMPLETION_PLAN.md](BETA_COMPLETION_PLAN.md) and are not weakened here.

## What "usable" means

An invited researcher can, without operator help:

1. Sign in, browse the catalogue and understand what each dataset is.
2. Ask a question about CTD, SST or metagenome data and receive a readable,
   cited answer within a few minutes.
3. Reopen the answer and its evidence later, and download the evidence.
4. See plainly when something is delayed, unavailable or not scientifically
   reviewed — and report a problem.

Operators are alerted when delivery fails, and costs stay inside the existing
¥50,000/month beta target. Experiments are **not** part of "usable"; they stay
labelled as coming later until B3 passes.

## Who can do what

- **CLI identity (this Mac / Claude):** code, tests, image builds, updates to
  `ocean-v1-beta-serving`, read-only checks.
- **Operator (you):** research controller updates, Cloud Tasks queue and
  Scheduler, SQL, secrets, IAM, user enrollment, budget decisions.
- **Scientific reviewer:** eligibility of eDNA cohorts and any published
  analysis.

## Work, in order

### 1. Answers arrive automatically — blocking

Today questions can be submitted, but delivery is paused, so they wait for a
manual dispatch.

| Step | Owner | Done when |
|---|---|---|
| Show users when delivery is paused ("answers are delayed") instead of an endless "queued" state | CLI | **Partly done (gen 77):** items queued for 90 s show a saved-and-waiting notice. The runtime cannot see the queue, so a true "paused" message needs a server flag set by the operator |
| Run the live outbox-health check and the exhausted-task recovery trial (B4 open items) | Operator | Both receipts recorded; no stuck explorations or answers |
| Rolling 24-hour limits on new questions and answers | CLI | **Done (controller gen 13, serving gen 82):** the live runtime had no such limit. Runtime branch `codex/daily-limit-runtime` (`35c98c2`); the serving API reads `OCEAN_V1_RESEARCH_DAILY_LIMIT_JSON` |
| Choose the limits and deploy them | Operator decides, CLI deploys | **Done (Nov 30):** 20 questions and 20 answers, set on the serving API only and read back ([receipt](usable-20261130/daily-limit-live.json)). Reaching a limit was tested only locally |
| Set queue rate limits, then resume the queue and Scheduler | Operator | Queue `RUNNING`, Scheduler enabled, limits read back |
| Supervised soak: 10 real questions over 48 h | Operator + CLI | All answered unattended; alerts silent or acted on; cost measured |

### 2. Answers are readable — blocking

| Step | Owner | Done when |
|---|---|---|
| Build one API image: live B2 runtime `0994e9d` plus only `orchestration/research_synthesis.py` | CLI | **Done:** `snapshot-api@sha256:d47032d2…` from branch `codex/readable-answers-runtime` (`8f3aee4`), hosted backend/PostgreSQL/v1 jobs passed, 178 image files verified against pins. [Candidate record](answers-20261127/answers-api-candidate.json) |
| Update the research controller to that image first (image digest in the candidate record) | Operator | **Done (Nov 27–28)** |
| Update the serving `api` container to the same image; record receipt and extend the dispatch guard | CLI | **Done (Nov 27–28)** |
| Re-ask the saved MUR question and one CTD count | CLI (signed in) | **Done (Nov 27–28)** |

**Follow-ups found in the live check — done (gen 80, `9057116`):** the answer
view now moves to a newly asked question; exploration options are numbered with
their status and repeats are marked "(asked again)"; the row-preview sentence
reads "Example rows from the result. This is a sample, not the full result."

**Found in the gen-80 live check — done (controller gen 12, serving
gen 81):** the run list API ordered explorations by random ID, so after a reload
the chat cards, option numbers and default answer were in an arbitrary order.
It now pages newest first by `created_at`, and the page shows them oldest to
newest ([receipt](run-order-20261130/run-order-live.json)). Confirmed
signed in after a full reload
([check](run-order-20261130/run-order-signed-in-check.json)); loading a second
page of questions is covered by tests only.

### 3. The answers are right for real questions — blocking

**Found Nov 30:** Research accepts only a fixed set of exact questions, so
ordinary wording never reaches the model. This blocks "usable" even with
automatic delivery. A guided question builder (`185791d`, live since gen 82) offers
only supported questions. Counts of CTD casts and depth observations still need
a reviewed controller change, and free text needs its own design.

| Step | Owner | Done when |
|---|---|---|
| Agree a starter set of ~10 questions (CTD, SST, metagenome) with expected answers ([draft](usable-20261130/STARTER_QUESTIONS.md)) | You + reviewer | Question list and reference results written down |
| Run them one at a time within the validation allowance; record each outcome | CLI + operator | **1 of 10 run:** question 8 matched (1,455). Each answer matches its reference or the gap is filed |
| Fix the problems from the first guided question: the stuck answer view, the unreadable count answer and the wrong "not the full result" caption ([result](usable-20261130/guided-question-live.json)) | CLI | A second guided question works without Reload, and its answer states the result in a sentence |
| Fix clarification and partial-answer cases found | CLI | Re-run passes |
| Put the verified questions on the welcome screen as examples | CLI | Examples shown in EN/JA |
| Mark eDNA as "inventory only — not yet scientifically reviewed" in the catalogue and answers | CLI | **Done (gen 83):** catalogue labels checked live; gen 82 wrongly marked an SST answer as eDNA, fixed in gen 83 ([receipt](usable-20261130/frontend-edna-label-live.json)). No live answer that uses eDNA has been checked |

### 4. It feels fast enough — important

| Step | Owner | Done when |
|---|---|---|
| Re-measure cold navigation and investigation/conversation opening | CLI | **Partly done (gen 81):** saved answer about 13.8 s, catalogue about 6 s, one reload each; full cold navigation not re-measured |
| Remove duplicate list/snapshot requests and slow first catalogue reads | CLI | Each screen loads in under 5 s on the beta, or the gap is explained |

### 5. Users can get in and get help — important

| Step | Owner | Done when |
|---|---|---|
| Decide the first group of beta users | You | Names/roles agreed |
| Enroll them with the existing enrollment tooling | Operator | Each can sign in with the intended role |
| Replace the "Feedback unavailable" page with a working contact (email or issue link) | CLI | **Done (gen 78):** "Report a problem" in the app menu and the address on About |
| Short About/help text: what the data is, what "descriptive" and "not reviewed" mean | CLI | Reviewed by you |
| Hide or relabel Experiments, Tools and Administration until they work | CLI | **Done (gen 77)** |

### 6. Keep the repository healthy — in parallel

| Step | Owner | Done when |
|---|---|---|
| Merge PR #142, rebase and merge #141, bring the Next.js bump to `overhaul` | You approve, CLI does | CI green on `main` and `overhaul` |
| Record the C26 source supersessions since Oct 29 | CLI | `run_system_acceptance.py` audit passes |
| Continue the UI wording pass (Workspace context panel, evidence page) and move copy into the EN/JA table | CLI | No internal terms in normal screens |

## After "usable": finishing the beta (unchanged gates)

- **B2:** live withdrawal on a disposable source.
- **B3:** signed-in experiment from proposal to download, worker network and
  restart checks.
- **B4:** isolated hosted restore with measured RPO/RTO; integrated worker
  recovery; sustained delivery.
- **B5:** C26 evaluation on the deployed candidate, C27 rollout/rollback
  rehearsal, security findings (#104) triaged, scientific and release sign-off.

## Decisions needed from you

1. Is "usable" without experiments acceptable for the first invited users?
2. Who are the first beta users, and which roles do they need?
3. Daily model-call budget and queue rate for unattended delivery.
4. Who reviews the starter questions and the eDNA labelling?
5. Whether to grant the CLI identity update access on the research controller,
   or keep controller updates as an operator step.
