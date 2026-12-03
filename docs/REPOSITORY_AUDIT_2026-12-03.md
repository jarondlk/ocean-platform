# Repository audit — December 3, 2026

Branch `overhaul` at `a1f993c`, beta generation 107. The audit was read-only, except for the
CI lint fix below. Nothing has been deleted. Each proposed action says whether it needs the
owner's approval.

## Fixed during the audit

- **CI was red on `overhaul` from Dec 2 to Dec 3** (5 failing runs). Ruff found 8 lint
  errors: a fixture import in `tests/test_v1_admin.py` and a lambda in
  `tests/integration/test_saved_chats_postgres.py`. The fix is commit `a1f993c`. The
  contract checks (`export_*.py --check`) pass locally.

## Needs attention

| # | Finding | Evidence | Proposed action |
|---|---|---|---|
| A1 | `main` is 334 commits behind `overhaul`. Its last change was Oct 12. Beta deploys from `overhaul`, but GitHub treats `main` as the default branch. | `git rev-list --count main..overhaul` | Decide whether `overhaul` becomes the default branch, or is merged into `main` once the legacy site is retired. **Owner decision.** |
| A2 | Dependabot scans only the default branch, so `overhaul` gets no Python vulnerability alerts. The 30 open alerts (nltk: 10 high, 20 medium) are for `requirements.txt` and `requirements-dev.txt` on `main`. `overhaul` no longer has those files. | `gh api …/dependabot/alerts` | Resolve with A1. Until then, run `pip-audit` on `requirements/*.txt` occasionally. npm audit of `frontend-v1` and `frontend-v1/hosting` found 0 vulnerabilities. |
| A3 | Four open PRs target `main`: #141 (Next.js security bump for the legacy `frontend/`), #142 (CI Postgres 16 clients), #143 and #144 (Dependabot). They are stuck on the same decision. | `gh pr list` | Merge or close them after A1. **Owner decision.** |
| A4 | The evaluation job's image does not follow API releases. After each API rollout it keeps running the previous image. | `EVALUATION_JOB_PLAN.md` | Add `run jobs update --image` to the release steps (the CLI identity may do it). Done for generation 107. |
| A6 | The "declines unanswerable" score relies on a list of refusal phrases. The cloud run at generation 107 scored 29/32, but the AI judge rated all three misses as correct refusals ("No eDNA samples were collected…", "It is not possible to determine…"). This is the fourth time a new phrasing was missed. | Execution `ocean-v1-beta-evaluation-hdb89` | The phrases are added in code. The job picks them up with the next API image. For a sturdier check, count a decline when the phrase list or the judge says the answer declined, and show both. |
| A5 | No Artifact Registry cleanup policy. The `ocean-v1-beta` repository holds 1.46 GB in 92 image versions: 40 `snapshot-api`, 27 `frontend`, 10 `context-frontend`. The service keeps 83 revisions. | `artifacts repositories describe` | Add a cleanup policy that keeps every image a live revision, job or rollback record uses, plus the last N per package. Needs repository-admin access, so it's **operator scope**. |

## Outdated documents

| # | Where | What is stale |
|---|---|---|
| D1 | `START_HERE.md` | Describes OCEAN v1 as "Research" and "Workspace" with a research controller, metagenome summaries and Miyagi-only data. The beta is now the chat assistant, the Context Catalog and the admin pages. The controller was deleted on Dec 2. It also says the full test suite "takes 20+ minutes" (now about 3 minutes), and gives the CLI identity's rights without the evaluation job. |
| D2 | `STATUS.md`: API row | Says the current image is `e48c7223…` (generation 93). It is `7fed1e9c…` (generation 107). |
| D3 | `STATUS.md`: "What does not work yet" | "Some answers take up to about 90 s". The cloud evaluation measures a median of 7.5 s and a 95th percentile of 17 s. |
| D4 | `STATUS.md`: Milestones and Known issues | B0–B5 gates, the B3 experiment workflow, C26 supersessions and the legacy `frontend/` audit all belong to the research architecture removed on Dec 2. They now hide the real open items. |
| D5 | `START_HERE.md`: rules | "Each serving deployment gets a receipt under `docs/plans/ocean-v1/beta/` and an entry in `scripts/beta_b1_dispatch.py`". The last receipt is from Nov 30 (generation 83). Deployments since then are recorded in `STATUS.md` and `docs/assistant/` instead. Either keep the rule and restart receipts, or record the current practice. **Owner decision.** |
| D6 | `docs/plans/ocean-v1/beta/USABLE_BETA_PLAN.md` | Written Nov 27, last changed Nov 30. It plans around the research path, which no longer exists. |
| D7 | `README.md` (52 KB) and `handoff.md` (102 KB) | They describe the legacy v0.7 site as of Oct 9. `START_HERE.md` says the README is deliberately unchanged because receipts pin it, so leave both as they are and keep pointing readers to `START_HERE.md`. |

Proposed: rewrite D1–D4 and D6 to match today's beta. That is safe, because none of them is
pinned by a receipt. **Needs a yes**, since it changes the project's front-door documents.

## Code and tests

- **Modules:** of 185 application modules, 115 are reached from the beta's entry points
  (`api.v1_host`, the assistant, the evaluation runner) and 34 only from the legacy
  `api.main`, mostly `orchestration` and `api`. 36 are reached from neither entry point.
  Most of those are ingestion and preprocessing pipelines run by `scripts/`. Candidates with
  no use found anywhere are `db.experiment_execution_models`, `schema.experiment_execution`,
  `ingestion.file_inventory` and `orchestration.query_orchestrator` (used only by tests). The
  `schema.research_*` and `schema.investigations` modules belong to the removed research
  path. Removing code is a separate, larger change. Do it after A1, and only when the legacy
  site is retired.
- **Tests:** 5,169 backend tests pass and 179 are skipped. Every skip needs a disposable
  PostgreSQL database; CI runs those in its PostgreSQL job. 609 frontend tests pass.
- **Dependencies:** compared with the latest releases, the runtime is behind on `google-genai`
  (2.25 vs 3.7, a major version), `pandas` (2.3 vs 3.1, a major version), `fastapi` (0.141 vs
  0.165) and `SQLAlchemy` (2.0 vs 2.1). Nothing urgent. Upgrade the major versions on their
  own branch, with the evaluation run as the regression check.

## Housekeeping on this Mac (not in Git)

| # | Item | Size | Proposed action |
|---|---|---|---|
| H1 | `.cache/anemone-archive` | 33 GB | An archive of ANEMONE downloads. Keep it if it is the only copy; otherwise move it off the laptop. **Owner decision.** |
| H2 | `.cache/release-v045`, `release-v050`, `anemone-v050`, `anemone-candidate`, `anemone-serving-test` | 1.6 GB | Old release and test caches. Delete them if the release receipts don't need them. **Needs a yes.** |
| H3 | Worktrees: `.claude/worktrees/fervent-ptolemy-7e69cc` (93 MB, branch already merged), one worktree in the scratchpad, two Codex worktrees, and one marked prunable | — | Remove the merged worktree and prune the dead one. Keep the Codex worktrees until their owner says otherwise. **Needs a yes.** |
| H4 | Local branches | — | Already merged into `overhaul`: `claude/fervent-ptolemy-7e69cc`. Keep `codex/assistant-runtime`: `prepare_slim_context.py` builds API images on its commit `c61356b`, and deleting the branch could lose that commit. Other branches are 1–37 commits ahead and need their owners to decide. |
| H5 | `.coverage`, `__pycache__/`, `.pytest_cache/`, `.ruff_cache/` | small | Already ignored by Git. Safe to delete at any time. |
| H6 | Untracked files, as listed by `git status` | — | `docs/LLM_MODEL_BENCHMARK_2026-10-09.md`, the two earlier audits, `docs/audits/`, `docs/benchmarks/`, `evaluation/model_benchmark/`, `tests/test_model_benchmark.py`, `output/`, `tmp/`. They are yours and uncommitted. Decide whether each should be committed or ignored. |

## Kept on purpose

- Commit `c61356b`, the base of every slim API image: kept by the tag `archive/codex/assistant-runtime` since the branch cleanup below.
- Database jobs (`db-migrate` and the others), the enrollment job, service accounts, secrets
  and every database table, as decided on Dec 2.
- `README.md`, `handoff.md` and the October audit files, which receipts pin.

## Branch cleanup — done Dec 3 (owner approved)

Only `overhaul` and `main` remain as working branches. Each unmerged branch was kept as an
annotated tag `archive/<branch>` on GitHub (checked against the branch tip), then deleted
locally and on GitHub. Restore one with `git branch <branch> archive/<branch>`.

| Archived as tag | Tip | What it was |
|---|---|---|
| `archive/cop17-demo` | `aec4397a` | COP17 demo site (37 commits not in `overhaul`) |
| `archive/codex/assistant-runtime` | `c61356bb` | Base runtime of every slim API image (`BASE_RUNTIME`) |
| `archive/codex/daily-limit-runtime` | `35c98c28` | Daily-limit runtime (research path) |
| `archive/codex/readable-answers-runtime` | `8f3aee40` | Readable-answers runtime (research path) |
| `archive/codex/run-order-runtime` | `f6f1c0be` | Run-order runtime (research path) |
| `archive/codex/table-count-questions` | `13602353` | Unfinished CTD/metagenome count questions (local only) |
| `archive/claude/b3-packager-supersessions` | `839a4109` | B3 packager fix (local only; research path) |

Deleted without a tag, already merged: `claude/fervent-ptolemy-7e69cc`. Removed worktrees, all
without uncommitted changes: the two Codex worktrees (`cop17-demo`, and the detached
`ocean-v073-release` at `5086c263`, which tag `v0.7.6` keeps), the merged Claude worktree, one
scratchpad worktree and one stale entry.

Finished later the same day (owner approved):

- `gcp` (fully merged into `main`) had a classic branch-protection rule that blocked deletion.
  The rule was removed and the branch deleted; `main`'s ruleset is unchanged.
- The open PRs into `main` blocked each other: #142 failed the npm audit that #141 fixed, and
  #141 failed the PostgreSQL check that #142 fixed. #141's Next.js 15.5.29 bump was added to
  #142, which was merged with every check passing (`b45c19af`); #141 was closed as included.
  #143 (GitHub Actions) was merged. Dependabot replaced #144 with #145 (12 legacy frontend
  updates), merged after a rebase with every check passing. No deploy workflow runs on `main`,
  so the live legacy site is unchanged.

The repository now has only `main` and `overhaul` and no open PRs. A1 (which branch is the
default) is still open.

## Branch of record and releases — done Dec 3 (owner approved)

- Legacy `main` gained a switch to turn off its language-model features (#146), then was
  tagged and released as `v0.7.8-legacy`.
- `overhaul` was merged into `main` (#148, merge commit `18a55540`, all required checks
  passed); `overhaul` was deleted. `main` is OCEAN v1, released as `v1.0.0`. This resolves
  A1–A3: Dependabot now scans the beta's dependencies.
- CodeQL flagged 38 "clear-text password" alerts on #148 (not a required check): 37 in frozen
  evidence copies under `docs/plans/ocean-v1/beta/`, one in
  `deploy/gcp/beta/operator/operator.py`. Still to review.
