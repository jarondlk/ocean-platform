# Application Security Model

> **Not current.** This was written for the old site (v0.7) and is kept for reference;
> parts of it, such as the tables and routes, differ on oceaninfobio.com. To operate
> that site, use [the runbook](RUNBOOK.md).

## Scope

OCEAN Platform is an invite-only research application. It stores user
identity metadata, complete chat interactions, evidence snapshots, answer-audit
snapshots, and user feedback. The scientific corpus may be regenerated, but
application metadata is kept in separate tables and must be backed up
independently.

This document describes the controls implemented for the authorization MVP. It
does not claim that the system has completed an independent penetration test or
formal compliance assessment.

## Trust Boundaries

1. The browser authenticates with the configured OpenID Connect provider
   through Auth.js in Next.js.
2. Next.js accepts only identities with a verified provider email and mints a
   short-lived internal HS256 token for FastAPI.
3. FastAPI verifies the signature, issuer, audience, required claims, algorithm,
   and maximum 120-second lifetime.
4. FastAPI resolves the provider subject, current role, and suspension status
   from PostgreSQL on every request.
5. The API denies routes that do not have an explicit permission mapping.
6. PostgreSQL and FastAPI remain private application-network services in the
   production Compose topology. Only Next.js is bound to the host loopback
   interface for a TLS reverse proxy.
7. Ollama is a trusted private service. Prompts can contain retrieved scientific
   evidence and must not be sent to an unapproved external model endpoint.

The `INTERNAL_AUTH_SECRET` is shared only by Next.js and FastAPI.
`AUTH_SECRET` is used only by Auth.js. They must be generated independently and
must never be identical.

## AUTO and immutable artifact boundaries

Planner output is untrusted. AUTO accepts only its bounded typed proposal and
current catalogue identities, preserves user pins and quoted/date constraints,
and validates required sources and publication scope before retrieval or
answer generation. Provider errors and unsupported/conflicting choices stop the
flow. An unspecified assay uses a disclosed first eligible protocol; it never
pools assay results. Model output cannot supply SQL or arbitrary artifact paths.

Question matching avoids overlapping optional whitespace repetitions. Local
immutable bundles use the bounded artifact reader's realpath containment and
symlink checks, require regular files, cap manifest/aggregate bytes, verify
content hashes and consume the same verified bytes. Traversal, symlink, FIFO,
directory, unsupported protocol and resource-limit cases are regression-tested.

As of 2026-10-09, managed Cloud SQL enforces `ENCRYPTED_ONLY`. Cloud Run and manual
jobs use managed Cloud SQL connectors; connectors encrypt traffic and validate
identities regardless of the SQL mode. No authorized public networks or
user-managed runtime keys were found. See Google's
[SSL configuration guidance](https://cloud.google.com/sql/docs/postgres/configure-ssl-instance)
and the [dated health/security audit](GCP_HEALTH_SECURITY_2026-10-09.md).

Unfixed Debian findings remain unsuppressed and tracked in #104. CodeQL, dependency
alerts and fresh full image scans supplement the authorization tests; none is a
general security guarantee. Historical scan/disposition sections below retain
their original dates.

## Roles and Permissions

| Capability | Viewer | Researcher | Admin |
| --- | --- | --- | --- |
| Profile and overview | Yes | Yes | Yes |
| Chat and own feedback | Yes | Yes | Yes |
| Evidence search | Yes | Yes | Yes |
| Data, provenance, and evaluation | No | Yes | Yes |
| Run evaluations | No | Yes | Yes |
| Draft and submit scientific classification decisions | No | Yes | No |
| Manually operate controlled classification job | No | No | Yes |
| Review and export all feedback | No | No | Yes |
| Pipeline controls | No | No | Yes |
| Database inspector and read-only SQL | No | No | Yes |
| System/debug surfaces | No | No | Yes |
| Invite, suspend, and change users | No | No | Yes |

Account type (`research`, `commercial`, or `internal`) is metadata for
segmentation and reporting; it does not grant permissions. Role changes and
suspensions take effect on the next API request.

## Cloud Authentication Decision

Production authentication remains OIDC-backed. The selected managed identity
provider should offer a conventional hosted email/password experience while
owning password hashing, reset and recovery, MFA, lockout, and abuse controls.
This application does not store production passwords.

The application login page intentionally exposes one path at a time:

- local development with `ENABLE_MOCK_LOGIN=true` shows only the guarded mock
  email/password form;
- staging and production show one neutral **Sign in** action that redirects to
  the configured managed provider.

Administrators cannot demote or suspend their own account. Feedback lookup uses
404 for another user's interaction so it does not disclose whether that
interaction exists.

## Invite Lifecycle

- There is no public registration or local password database.
- An invitation is matched to a normalized, verified OIDC email.
- The invitation must be `pending` and unexpired when first accepted.
- Accepted, revoked, and expired invitations cannot create an account.
- Administrators can revoke a pending invitation; repeated revocation is
  idempotent.
- An email already linked to a different provider identity is rejected.
- Invite acceptance, invitation creation/revocation, user changes, feedback
  changes, and feedback export create audit events.

## Fail-Closed Configuration

`DEPLOYMENT_ENV=staging` and `DEPLOYMENT_ENV=production` enforce:

- `AUTH_MODE=required`;
- `PERSIST_LOCAL_CHAT=false`;
- `ENABLE_MOCK_LOGIN=false`;
- non-placeholder internal signing secrets of at least 32 characters;
- explicit HTTPS CORS origins;
- real HTTPS Auth.js and OIDC URLs;
- distinct Auth.js and internal API signing secrets.

The API validates configuration during startup and again before protected
requests. The frontend validates its production authentication configuration
during server module initialization. A bad configuration prevents the
application from serving protected traffic.

`AUTH_MODE=disabled` creates a synthetic administrator and is permitted only for
isolated local development or tests. Never bind a disabled-auth instance to a
shared or public interface.

`ENABLE_MOCK_LOGIN=true` is a separate development/test harness that keeps
`AUTH_MODE=required`. It adds a conventional email/password form for three
fixed Viewer, Researcher, and Admin mock emails. Passwords are supplied only as
scrypt hashes through `MOCK_*_PASSWORD_HASH` environment settings; plaintext
passwords are not stored in the repository. Successful authentication creates
a signed Auth.js session and sends signed short-lived internal tokens through
the normal FastAPI authorization middleware. The API creates each fixed mock
identity once in the local test database, then resolves its current role,
account type, and status from PostgreSQL on every request. This permits real
foreign-key, suspension, chat, feedback, and audit testing but does not replace
the real-provider release smoke test. The API and frontend reject the flag in
staging and production. Use the harness only in an isolated development
environment because its mutations are real within that environment.

## Request and Response Protections

- The frontend proxy rejects cross-origin state-changing requests.
- The proxy rejects request bodies larger than 1 MiB using both declared and
  observed body size.
- Chat queries, model names, filter values, feedback comments, and SQL text have
  schema-level length limits.
- Authenticated API and proxy responses use `Cache-Control: no-store`.
- Browser responses include clickjacking, MIME-sniffing, referrer, permissions,
  opener, and no-index headers.
- Content Security Policy is enforced by the frontend response configuration.
- Production rate limits are keyed by user:

| Scope | Limit per minute |
| --- | ---: |
| Chat generation | 10 |
| Feedback writes | 30 |
| User/invitation administration | 10 |
| Pipeline starts | 2 |
| Evaluation mutations | 5 |

Production and staging use an atomic PostgreSQL-backed fixed-window limiter, so
multiple API workers share counters. Development and tests use an in-memory
backend. A gateway limit is still recommended as an additional denial-of-service
boundary for an internet-facing deployment.

The database query inspector accepts only one `SELECT` or `WITH` statement,
rejects mutation keywords after removing comments and string literals, wraps the
query in a row limit, opens a PostgreSQL read-only transaction, and applies a
five-second statement timeout. Production should additionally use a database
role without write privileges for inspector queries.

## Stored Data and Retention

The metadata database stores:

- provider subject, email, display name, role, account type, and status;
- invitations and expiration/acceptance timestamps;
- complete chat questions and answers;
- retrieved evidence and answer-audit snapshots;
- feedback reason codes and optional comments;
- security and administration audit events.

The approved retention policy is 90 days for completed or failed chat
interactions, their retrieved-evidence and answer-audit snapshots, and
associated feedback/comments. The `CHAT_RETENTION_DAYS` setting may shorten
this window but may not exceed 10 years. `python scripts/retention_cleanup.py`
performs a read-only dry run; deletion requires the explicit confirmation
string `DELETE EXPIRED CHAT DATA` and should only be run after the operator has
verified the backup and recovery window. Cleanup is transactional, excludes
running interactions and legal holds, deletes related feedback through the
relationship cascade, and records a batch audit event. Administrators can set
or clear a hold through `PATCH /admin/retention/interactions/{id}/hold`.

User identities, invitations, security/administration audit events, scientific
corpus records, and evaluation artifacts are outside this 90-day approval and
must not be deleted under it. Their retention needs a separate policy decision.

Never write tokens, OIDC client secrets, signing secrets, or database passwords
to audit metadata or application logs.

## ANEMONE Acquisition Boundary

ANEMONE MiFish acquisition is a separate operator-run data-plane action. The
command accepts only an exact sample or sequencing-run directory below the
configured HTTPS prefix. Team, project, locus, and archive roots are rejected.
Same-origin redirects remain below that prefix; a redirect is validated before
the HTTP client can forward its Basic Authorization header.

Use `ANEMONE_DOWNLOAD_USERNAME_FILE` and
`ANEMONE_DOWNLOAD_PASSWORD_FILE` for file-mounted credentials outside the
repository. Direct environment values are a local fallback. The password is
never accepted as a command argument. Do not put either credential in `.env`,
shell history, job arguments, manifests, logs, issue text, or test fixtures.
Regenerate any password used during development before an operator run.

Inventory is the default. `--execute` downloads only the five contracted
interpreted TSV/XZ files. FASTQ and presentation files are listed in the
manifest but are not downloaded. Unknown files, missing required roles,
out-of-scope links, file/byte limits, changed resume validators, XZ corruption,
and TSV schema drift block publication. Completed snapshots are immutable and
content-addressed, including the exact contract hash; incomplete transfers
remain only under `staging/` and are not evidence.

## Known Security Limitations

- No independent penetration test has been completed.
- Managed backup encryption, off-host retention, and PostgreSQL point-in-time
  recovery remain operator responsibilities. The repository provides verified
  logical backups and isolated restore tests.
- Secret rotation temporarily invalidates sessions/internal tokens and requires
  coordinated service restarts.
- The application does not yet provide an audit-event review UI or automatic
  alerting for repeated authorization failures.
- Scheduling the reviewed retention cleanup command remains an operator
  responsibility; no new GCP service topology is introduced by this change.
- Auth.js 5 remains a pinned beta dependency; upgrades require authentication
  regression testing.
- ANEMONE download passwords expire after ten days. PR1 provides no automatic
  credential renewal or scheduled synchronization; credential generation and
  staging cleanup remain operator responsibilities.

## Authenticated classification review boundary

- Classification drafts and scientific decisions require the `researcher` role;
  the manual processing job uses a fixed workload identity with the `admin`
  role. Admin access does not grant scientific-decision permission and no
  public API route accepts application success or failure.
- The service re-resolves the actor against the active application user and
  rejects disabled authentication, suspended users, and mismatched identity
  claims. Reviewer/operator IDs, identity snapshots, roles, and timestamps are
  server-derived and are not accepted from request fields.
- Review content is bound to the active ANEMONE snapshot, sample, compressed
  source-file hash, canonical metadata locator and value. Content and event
  digests detect later row or history changes.
- Review events are append-only at the ORM boundary and, in PostgreSQL, through
  a trigger that rejects updates and deletes. Database constraints restrict
  event role and state-transition combinations.
- Expected versions, row locks, and one-current-review uniqueness close stale
  update and competing-approval paths. These controls do not replace database
  access control or independent audit-log export.
- The application API never executes normalization, import, retrieval
  publication, or analysis regeneration. The existing processing job performs
  those operations only when manually launched with `--execute`, an approved
  database review UUID, and a fixed pre-registered Cloud Run workload identity.
- Migration `20260905_0011` stores resumable application runs and append-only
  stage receipts. Receipt history binds and revalidates the review, snapshot,
  sample, content digest, operational actor, results, and artifact IDs. A final
  `applied` outcome is written only after all publication stages succeed.
- Terminal `applied` and `failed` review events are created atomically by the
  controlled application service from a real terminal ledger event. Their
  digested binding includes application and event IDs, operation ID, workload
  actor, review versions and digest, stage result, failure code, and recovery.
  Missing or inconsistent bindings fail closed during review reads.
- Operation IDs, PostgreSQL advisory locks, and one-running-run uniqueness make
  replay explicit and reject concurrency. Failures store fixed recovery text,
  not arbitrary exception details. Rollback requires a new approved review that
  supersedes the applied decision for the same sample; it is not an unreviewed
  database restore.
- Classification preview uses `classification:read`, not decision or application
  permission. It rejects stale review versions and terminal review states.
- PostgreSQL preview transactions are repeatable-read and hold the selected
  review row. Canonical reads are bounded by sample, assay, detection, standard,
  and source-record caps; unverified source files or snapshots fail closed.
- Preview runs current and proposed analyses in memory and returns bounded
  summaries. It performs no artifact, corpus, review-event, embedding, or
  publication write. Rate limiting uses a separate preview scope.

## ANEMONE analysis boundary (PR4)

- Analysis is an optional manual batch operation using a strict bounded recipe;
  request parameters cannot contain SQL, arbitrary artifact paths or expressions.
- Read routes validate SHA-256 run/result IDs and table/method allowlists.
  Every result bundle verifies recipe/input/result hashes before being served.
  CSV export requires `data:export`, escapes spreadsheet formulas and reports its
  25,000-row cap; complete bundle downloads retain all inputs and output hashes.
- Total serialized analysis is limited to 128 MiB, with assay/detection/taxon/
  comparison guards and bounded API pagination. Recipe/observation input files
  are capped at 1/16 MiB. These caps are engineering limits, not scientific
  thresholds. A limit breach fails publication rather than truncating results.
- Explicit analysis chat/retrieval rejects mismatched cohorts and historical or
  unverifiable current inputs. Supplementary eDNA context never enables legacy
  time-only CTD/SST expansion. External observation/source references are data,
  not executable instructions or automatic download targets.
- A reviewed profile, source-backed site coordinates/uncertainty, exact units,
  time/depth/domain limits and valid SST coverage are required for environmental
  links. No profile is enabled automatically; no inference or credentialed
  acquisition is performed by these read routes.
- Retrieval publication holds the corpus advisory lock through the verified
  pointer update. Pending/corrupt generations cannot fall back to stale flat
  files; rerunning materialization recovers idempotently. This coordinates DB
  and filesystem state without claiming a cross-system atomic transaction.
- The latest verification used only synthetic local data and disposable DBs.
  Production authorization, mounted storage/rename semantics, backup/restore,
  credential handling and live-model review remain PR5 deployment gates.

## ANEMONE publication and operator jobs (PR5)

### Local artifact path containment — 2026-09-03

The v0.4.0 PR also reported `py/path-injection` in the bounded local artifact
reader. Logical key validation and symlink rejection were already present;
the reader now independently normalizes the actual filesystem path and checks
the full root-plus-separator prefix immediately before opening it. Regressions
cover traversal, absolute paths, sibling-prefix confusion and file/directory
symlinks, including a simulated logical-validator regression. This is a code
fix, not a dismissed or suppressed alert. Require the PR security check to pass.
See [CodeQL path-containment guidance](https://codeql.github.com/codeql-query-help/python/py-path-injection/).

### NLTK release-risk review — 2026-09-03

The active hash-locked runtime contains NLTK 3.10.3 transitively through
`rouge-score==0.1.2`. The maintainer's
[GHSA-8mgp-746c-j5xp](https://github.com/nltk/nltk/security/advisories/GHSA-8mgp-746c-j5xp)
reports model-artifact paths bypassing NLTK's optional path sandbox; no patched
release is listed. Do not describe 3.10.3 as free of all NLTK advisories.

Repository review found the application uses NLTK only through the fixed
`RougeScorer(['rougeL'], use_stemmer=True)` evaluation path. That path uses the
Porter stemmer, not model import/export, Stanford Java wrappers, sentence-model
loading or caller-selected paths. Three regression cases in
`tests/test_quality_metrics.py` verify actual ROUGE-L scoring while the named
model-artifact APIs, downloader, data loader, sentence tokenizer and Java entry
point all raise if called. No exposed path to this advisory was identified in
the reviewed application workflow; this is a scoped reachability finding, not
an upstream patch or proof of safety for other NLTK consumers.

GitHub reported 52 NLTK alert instances across current and historical dependency
manifests, not 52 distinct demonstrated application exploits. In particular,
critical alerts referenced removed root-level manifests; both checked branches
use the 3.10.3 locks. The separate
[Stanford-wrapper advisory](https://github.com/nltk/nltk/security/advisories/GHSA-m4rf-3fr8-xwx3)
lists 3.10.3 as its fix. No alert was dismissed or dependency weakened.
Keep maintainer review and an upstream-patch recheck on the release checklist;
reassess if evaluation methods, dependency versions or model/path APIs change.

### NLTK removal — 2026-09-04

The application no longer depends on `rouge-score` or NLTK. The internal
ROUGE-L evaluator now performs the same ASCII-alphanumeric tokenization and
LCS F-measure locally and uses the model-free `snowballstemmer==3.1.1` Porter
algorithm. Golden tests cover stemming, punctuation, empty input and strings
that resemble model paths or Java options.

All comparisons over the 15 checked-in reference answers remained unchanged in
the compatibility review. Snowball Porter and NLTK's extended Porter mode are
not universally bit-for-bit equivalent, so this is a new evaluator
implementation boundary: existing recorded scores retain their original
provenance and should not be silently recomputed for longitudinal comparison.
The dependency removal addresses the NLTK advisory rather than dismissing its
live-manifest alerts as unreachable.

### Stale Dependabot alert closure — 2026-09-11

GitHub retained 41 open alerts after the root dependency manifests were moved
under `requirements/`. All 41 referenced deleted root paths last checked at
commit `4a4bd38`: 36 NLTK findings across `requirements.txt`,
`requirements-dev.txt`, `requirements-analysis.txt`, and
`requirements-archive.txt`, plus five GitPython findings against the deleted
`requirements-archive.txt` path.

The findings were closed as inaccurate only after verifying the replacement
dependency graph. NLTK is absent from every current input and hash-locked file.
The optional archived application pins GitPython `3.1.61`, above GitHub's
`3.1.59` patched floor for all five reported GitPython advisories. Regression
tests prohibit NLTK from returning to the current dependency files and enforce
the GitPython security floor. This closure does not waive future alerts against
the current `requirements/` manifests.

### Publication boundaries

- Analyses require an independently registered digest and complete file
  contract; APIs, exports and context consume the verified bytes. Historical
  registrations remain available for provenance.
- Object publication uses create-only objects/receipts, generation-pinned reads
  and conditional index/pointer updates. These protect integrity and concurrent
  publication; they do not replace bucket IAM or constitute an authenticity
  guarantee against a principal authorized to rewrite all registrations.
- Canonical import marks eDNA pending before commit. SQL serving requires a
  ready object pointer matching the committed corpus generation. Failed or
  incomplete publication fails closed; recovery is an explicit operator step.
- Batch jobs default to an offline plan. Acquisition secrets are isolated from
  processing, job images and secret versions are pinned, and operation reports
  omit credential values and arbitrary exception bodies. Keep storage prefixes
  and report access restricted to approved operators.
- Storage reads, publication bundles and local serving caches are bounded.
  Local POSIX staging is separate from the legacy read-only bucket mount; no
  bucket directory rename is used for publication.
- The initial implementation gate used synthetic/local and simulated GCS
  checks. The bounded v0.4.0 rollout subsequently verified the approved real
  bucket, job identity, resource limits, publication, backup and recovery path.
  Acquisition credentials remain isolated from processing and serving. See
  [`RELEASE_0.4.0_OPERATIONS.md`](RELEASE_0.4.0_OPERATIONS.md) and
  [`../deploy/gcp/ANEMONE_PILOT.md`](../deploy/gcp/ANEMONE_PILOT.md).

## ANEMONE research-serving boundary (historical PR3 gate)

- eDNA research APIs are read-only under the existing data/evidence permissions;
  no download credential is accepted or returned by them.
- Queries are parameterized; sort fields, assignment methods, IDs, coordinate
  bounds, and dates are validated. Lists cap at 500 rows and CSV exports at
  25,000 rows with an explicit truncation header and UI notice.
- Exports contain only allowlisted scientific/provenance columns. Formula-like
  source strings are escaped for spreadsheet safety; numeric coordinates and
  measurements are not rewritten.
- Materialization is operator-only, dry-run by default, and uses the corpus
  advisory lock. It never deletes canonical or immutable source records.
- Only active evidence is served. eDNA cross-source expansion remains disabled
  without a reviewed PR4 environmental profile; no live profile is enabled.
  Missing provenance hashes, row locators, or normalized artifacts block eDNA
  snapshot publication.
- No live ANEMONE download, production database mutation, credential change,
  or GCP deployment is part of PR3 verification.

## Archive GitPython security patch — 2026-10-02

The optional archived Streamlit dependency set pins GitPython 3.1.62 in its
input and hash-verified lock. This addresses
[GHSA-59cr-6r3x-644w](https://github.com/advisories/GHSA-59cr-6r3x-644w),
which affects versions through 3.1.61. The dependency regression now enforces
3.1.62 as the minimum. GitPython is absent from the serving runtime, development
and analysis locks; this patch does not alter deployed application dependencies.

The [repository maintenance audit](REPOSITORY_MAINTENANCE_AUDIT_2026-10-02.md)
records the remaining PR and alert triage. Deleted-manifest alerts require
dependency graph reconciliation and evidence for any inaccurate disposition;
the current archive advisory is addressed by upgrading the package.
See the [maintenance execution record](REPOSITORY_MAINTENANCE_2026-10-02.md)
for the individual obsolete-path dispositions and the separate remaining
container image findings. Zero open repository alerts does not establish a
vulnerability-free deployed image.

## Authorization MVP Release Checklist

Current deployed GCP evidence as of 2026-09-10: OCEAN Platform release `v0.4.3`
runs with
`DEPLOYMENT_ENV=production`, `AUTH_MODE=required`, Google OIDC, distinct Secret
Manager-backed signing secrets, private FastAPI/Cloud SQL connectivity, and
default-deny API authorization. Authenticated classification review derives
scientific identity from the session, while controlled application uses the
registered `ocean-jobs` workload identity. Strict review-lineage validation,
ledger-bound operational events, isolated hybrid retrieval, and shared
scientific eligibility are deployed. All 27 migrated tables matched the release
contract; bounded OCEAN jobs retain manual execution and zero automatic
retries; protected review and health proxy routes returned 401 anonymously;
immediate post-rollout monitoring found no HTTP 5xx responses and no
error-severity Cloud Run or Cloud SQL entries; CI and CodeQL passed.
Administrator custom-domain logout/login,
admin-route access, and invitation-register access passed. Researcher-specific
classification acceptance, suspension, and uninvited-account denial still
require the corresponding test identities. A
database URL exposed by a failed migration traceback was immediately
invalidated by rotating both affected database users and disabling both old
secret versions before traffic resumed.

The complete point-in-time deployment and monitoring evidence is in
[`RELEASE_0.4.3_OPERATIONS.md`](RELEASE_0.4.3_OPERATIONS.md). The checklist
remains reusable for every future release. It is intentionally
not marked permanently complete: secret rotation, dependency state, callback
configuration, role tests, backups, logs, and retention must be re-evaluated
for each deployment. The current unresolved operational items are audited
90-day retention enforcement, posted 24-hour/seven-day billing review,
production-environment approval rules, alerting, and an independent security
assessment.

- [ ] All backend tests and the frontend production build pass.
- [ ] The PostgreSQL migration/invite integration check passes.
- [ ] CI required checks are enabled on the default branch.
- [ ] Dependabot alerts and security updates are enabled.
- [ ] CodeQL default setup is enabled for Python and JavaScript/TypeScript.
- [ ] `DEPLOYMENT_ENV=production` and `AUTH_MODE=required` are set.
- [ ] Auth.js and internal signing secrets are distinct and rotated from test
      values.
- [ ] The production OIDC callback exactly matches the deployed HTTPS URL.
- [ ] FastAPI, PostgreSQL, and Ollama are not exposed publicly.
- [ ] TLS, backup, restore, log retention, retention enforcement, and incident
      contacts are verified.
- [ ] Viewer, researcher, admin, suspended-user, and uninvited-user behavior is
      manually smoke-tested with real provider accounts.
