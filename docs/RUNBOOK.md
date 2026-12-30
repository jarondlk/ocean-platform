# Running OCEAN: what to do when

As of **2026-12-30 JST** (generation 147). This is the one current page for
operating oceaninfobio.com. If another page disagrees, this one and
[STATUS.md](plans/ocean-v1/STATUS.md) are right. Update both with every release.

**Not confirmed** marks what the repository can't show; check it in the cloud first.

| I want to… | Go to |
|---|---|
| undo a bad release | [Going back](#going-back) |
| find out what is wrong | [Looking at logs](#looking-at-logs) |
| get lost data back | [Restoring the database](#restoring-the-database) |
| put a change live | [Releasing](#releasing) |

## What is live

| | Live | Dev |
|---|---|---|
| Address | `https://oceaninfobio.com` | `https://dev.oceaninfobio.com` |
| Cloud Run service | `ocean-v1-beta-serving` | `ocean-v1-dev-serving` |
| Generation | 147 | 64 |
| Revision | `ocean-v1-beta-serving-ctdnote-5e2a2e3` | `ocean-v1-dev-serving-ctdnote-5e2a2e3` |
| Images | `frontend@sha256:a8f2dacc…`, `snapshot-api@sha256:89ec7061…` | the same |
| Database, both on `ocean-v1-beta-sql` | `ocean_v1_beta` | `ocean_v1_dev` |
| Database version | `20261223_0024` | `20261223_0024` |

Both run in project `ocean-v1-beta-20261101`, region `asia-northeast1`. Each has three
containers: `frontend`, `api` and `sql-proxy`. Nothing runs while nobody visits, so
the first visit after a quiet spell takes 15 to 20 seconds. That is not a fault.
The website gives up after 150 seconds if the API doesn't start.

To see what is live now, whatever this page says:

```bash
./scripts/gcloud_beta.sh run services describe ocean-v1-beta-serving --region asia-northeast1 --project ocean-v1-beta-20261101 --format='yaml(metadata.generation,status.latestReadyRevisionName,status.traffic,spec.template.spec.containers[].image)'
```

`./scripts/gcloud_beta.sh` works only on the owner's Mac
([what it may do](../deploy/gcp-v1/CLI_AUTOMATION.md)).

## Going back

**The safe way back is generation 146.** It uses the same database. Anyone allowed
to use the script can do it:

```bash
./scripts/gcloud_beta.sh run services update-traffic ocean-v1-beta-serving --to-revisions=ocean-v1-beta-serving-chat-efbf1d3=100 --region asia-northeast1 --project ocean-v1-beta-20261101
```

Then check that `/login` opens, that a signed-in person can open a catalogue page, and that
the logs show no errors.

What to know:

- Generation 146 lacks only the line about CTD dates under the Context Catalog's timeline. No known drawbacks.
- Traffic then stays on 146. A new release gets no visitors until traffic is sent
  to it: see step 6 of [Releasing](#releasing).
- The images of generations 139 to 147 and both emergency pairs below existed on Dec 30. Images are
  removed by hand; never remove those of the live version or of its way back.
- If the API image changed, the evaluation job should follow it (step 7 of Releasing).

**Going further back has a cost.** Older rollback commands in the history are not safe any more:

| Going back to | What happens |
|---|---|
| 145 | Starts. It checks saved My data files again by its own, older rules, so a file that only 146 and later read correctly may show a problem. Its chat counts only one place at a time and says, wrongly, that OCEAN doesn't support uploads |
| 144 | Starts. As 145. A logger file whose site column only 145 recognises may show a problem, and in the chat a period that ends in a month or year alone is cut short |
| 143 | Starts. As 144, and the chat counts zero for a species name OCEAN doesn't have |
| 141 and 142 | Starts. Temperature-logger datasets are kept, but can't be opened, downloaded or deleted on the website until 143 or later is back. 141 also has the chat lookups that 142 corrected |
| 124 to 140 | Starts, but handles some saved datasets and chats wrongly, more of them the older it is. Logger datasets as above. 140 and older check saved files again by older rules, so files read since may show problems there. Read its row, and that of every version after it, in [STATUS_HISTORY.md](plans/ocean-v1/STATUS_HISTORY.md) first |
| 120 to 123 | Mishandles saved CTD datasets |
| 119 and older | Doesn't start: it doesn't know database version `0024` |

Two emergency pairs of images exist for a problem that 146 has too. They need a normal
deployment, not a change of traffic.

| Pair | Frontend | API | Tried |
|---|---|---|---|
| Before CTD uploads (ignores CTD datasets, keeps them) | `sha256:f106c1e18baff39df8736c615e9bbcb50453dd439d1c57d10a642583782385a0` | `sha256:fce0f98e9c5c0bf58ccf7b96515d5825cea89751bfd27551a1c6aa458c88c86e` | Unit tests only; never started on Cloud Run |
| Before My data | `sha256:a5e9750416851955c697219be06cec924aa3932e4f16455ae11679410e1af994` | `sha256:aed3c68b9eba403f4b59a2887293dceace299d74d992ab257916ab399a3fc2e0` | Started on dev, without visitors |

## Looking at logs

Errors and warnings of the last day:

```bash
./scripts/gcloud_beta.sh logging read 'resource.type="cloud_run_revision" AND resource.labels.service_name="ocean-v1-beta-serving" AND severity>=WARNING' --freshness=1d --limit=50 --project ocean-v1-beta-20261101
```

Requests that failed:

```bash
./scripts/gcloud_beta.sh logging read 'resource.type="cloud_run_revision" AND resource.labels.service_name="ocean-v1-beta-serving" AND httpRequest.status>=500' --freshness=1d --limit=50 --project ocean-v1-beta-20261101
```

Everything the containers wrote, without the list of requests:

```bash
./scripts/gcloud_beta.sh logging read 'resource.type="cloud_run_revision" AND resource.labels.service_name="ocean-v1-beta-serving" AND (log_id("run.googleapis.com/stdout") OR log_id("run.googleapis.com/stderr"))' --freshness=1h --limit=100 --project ocean-v1-beta-20261101
```

For dev, write `ocean-v1-dev-serving` instead. Look for:

| Text | Meaning |
|---|---|
| `OCEAN could not start: … failed (…)` | The API didn't start. It names the step and the kind of error only, never settings |
| `Stored catalogue checked in … s` | A normal start |
| `assistant_error` | A chat answer failed; `kind` names the error |
| `assistant_turn` | A chat answer was given. Question and answer texts are never logged |
| `user datasets unavailable`, `own datasets unavailable for chat` | My data couldn't be read |

The API writes some errors as plain text, which Cloud Logging may show without a
severity. So if the first command finds nothing, use the last one.

**Alerts:** the only recorded alert that still applies is "Automated SQL backup window
failed or skipped", by email. None is recorded for the site being down or for failed
requests. **Not confirmed:** that the backup alert is still on.

## Releasing

1. Merge the change into `dev` by pull request. Every CI job must say success;
   a skipped or cancelled job is not a pass.
2. Build the images from that commit and deploy them to `ocean-v1-dev-serving`.
3. Check the change on dev, signed in. Use invented data and delete it afterwards. When chat lookups
   changed, also run the tests of the released tables, which CI skips because it doesn't have them:
   with `data/assistant` in place, `python -m pytest tests/test_assistant_data_manifest.py tests/test_system_evaluation.py tests/test_user_data_chat.py`.
4. Merge `dev` into `main` by pull request.
5. Deploy **the same image digests** to live. Don't build again. Read the service first:
   its other settings must stay as they are.

   ```bash
   ./scripts/gcloud_beta.sh run services update ocean-v1-beta-serving --region asia-northeast1 --project ocean-v1-beta-20261101 --revision-suffix=NAME-COMMIT --container=frontend --image=FRONTEND_WITH_DIGEST --container=api --image=API_WITH_DIGEST
   ```

   Change both images together. After a way back was used, the new revision gets no
   visitors yet.
6. If so, send them to it:

   ```bash
   ./scripts/gcloud_beta.sh run services update-traffic ocean-v1-beta-serving --to-latest --region asia-northeast1 --project ocean-v1-beta-20261101
   ```

7. If the API image changed, let the evaluation job use it. This starts no run. A run
   is billed, so ask the owner first.

   ```bash
   ./scripts/gcloud_beta.sh run jobs update ocean-v1-beta-evaluation --image=API_WITH_DIGEST --region asia-northeast1 --project ocean-v1-beta-20261101
   ```

8. Check live signed in, and read the logs.
9. Record the release here and in STATUS.md, with its way back and the limits of that. Move
   the row it replaces to STATUS_HISTORY.md, unchanged.

An urgent fix may go straight to `main`; merge `main` back into `dev` afterwards.
How dev and live are kept apart: [dev environment](../deploy/gcp-v1/dev-environment/README.md).

**Building.** `deploy/gcp/beta/assistant/prepare_slim_context.py` prepares the API image and its
`cloudbuild.json`; `deploy/gcp/beta/frontend/prepare_context.py` prepares the website image. The website's
`cloudbuild.json` is not in the repository: it is carried over from the previous build
folder, and it lists sentences the website must contain, so update it when such
a text changes. Settings every build needs: [CLI automation](../deploy/gcp-v1/CLI_AUTOMATION.md).

**When the database changes,** the order matters:

1. Release code that accepts both the old and the new database version.
2. The owner makes a fresh backup, then runs the migration job (`ocean-v1-beta-db-migrate`).
   Do the same on dev first.
3. Read the job's own result line in the logs (`stage_completed`). Cloud Run can call a
   failed run a success ([why](../deploy/gcp-v1/dev-environment/README.md#4-operator-set-up-the-dev-database-and-invite-yourself)).
4. Release the code that uses the change. Write down which older versions no longer start.

## Restoring the database

> **Never tried.** These steps are written from Google's documentation (read
> 2026-12-29) and the repository's notes. OCEAN has only restored a backup of invented
> data on a laptop, at an older database version. Try steps 1 to 4 once in a quiet
> week, note how long they take, and correct this page.

**Only the owner can do this**, with their own Google login. The script may not touch the database.

What was recorded on [23 November 2026](plans/ocean-v1/beta/b4-20261123/backup-readback.json), **not confirmed** since:
a backup every night at about 03:00 to 06:00 JST, the last 7 kept, and recovery to any
moment of the last 7 days. PostgreSQL 16, private network only, protected against deletion.

Before you start:

- **Live and dev share one instance.** Restoring a backup onto it overwrites **both**
  databases, and the log needed to recover to other moments. So first restore to a **new**
  instance, which harms nothing.
- Restoring brings back what people deleted since, including My data files. Delete
  those again: deleting is promised to them.
- A new instance costs money until it is deleted.
- If a release caused the damage, go back first ([Going back](#going-back)), so
  that it stops.

**1. See what can be restored.**

```bash
gcloud sql backups list --instance=ocean-v1-beta-sql --project=ocean-v1-beta-20261101
```

```bash
gcloud sql instances get-latest-recovery-time ocean-v1-beta-sql --project=ocean-v1-beta-20261101
```

**2. Make a backup of the present state**, damaged or not, so nothing gets worse.

```bash
gcloud sql backups create --instance=ocean-v1-beta-sql --project=ocean-v1-beta-20261101
```

**3. Copy the database as it was at a chosen moment to a new instance.** The time is UTC
(JST minus 9 hours). Choose a moment just before the damage:

```bash
gcloud sql instances clone ocean-v1-beta-sql ocean-v1-beta-restore --point-in-time='2026-12-29T03:00:00Z' --project=ocean-v1-beta-20261101
```

The copy has the same settings, database users and passwords, but its own address and no
backups. This always makes a new instance; it can't write into the present one.

**4. Look at the copy** in Cloud SQL Studio (Google Cloud console), in `ocean_v1_beta`:
the version in `alembic_version` should be `20261223_0024`, and the row counts of `app_user`,
`user_invitation`, `assistant_chat` and `user_dataset` should be plausible beside the present ones.

**5. Choose how to bring the data back.**

| Case | What to do |
|---|---|
| A few rows are missing | Copy those rows from the restored instance by hand, in Cloud SQL Studio. Nothing else changes |
| The live database is lost, the instance works | Restore a nightly backup onto the instance (below). Dev goes back to that night too, and everything written since is lost |
| The instance itself is lost | Let the site use the restored instance. This changes the database address in the `sql-proxy` settings and in the login secret, and the service account's access, which is planned as limited to one instance. **Not worked out**: plan it before it is needed |

Restoring a nightly backup onto the present instance. **This can't be undone** except from the
backup made in step 2, so stop and read it twice:

```bash
gcloud sql backups restore BACKUP_ID --restore-instance=ocean-v1-beta-sql --project=ocean-v1-beta-20261101
```

Google's page doesn't say whether the instance restarts or connections drop; expect the site to
be unavailable meanwhile.

**6. Check** signed in on live and dev: people, saved chats, My data, and the logs.

**7. Delete the extra instance** when nothing on it is needed any more. It copies the original's settings,
so protection against deletion may have to be turned off first. Check the name twice:
it ends in `-restore`.

Google's pages: [restoring a backup](https://docs.cloud.google.com/sql/docs/postgres/backup-recovery/restoring),
[recovering to a moment](https://docs.cloud.google.com/sql/docs/postgres/backup-recovery/pitr),
[copying an instance](https://docs.cloud.google.com/sql/docs/postgres/clone-instance),
[the restore command](https://docs.cloud.google.com/sdk/gcloud/reference/sql/backups/restore).

## What only the owner can do

- Anything on the database: backups, restoring, migrations, running SQL.
- Secrets, and who has access to what in Google Cloud.
- New services or jobs, deleting services, the load balancer, addresses and certificates.
- The Google sign-in settings, budgets and billing, alerts.
- GitHub repository settings.
- Decide on billed evaluation runs, and on what counts as reviewed.

An administrator of the site can invite, suspend and change the roles of people at `/admin`.
The script can read services, jobs and logs, build images, update the two services, and update and run the
evaluation job.

## Who to contact

The owner, through the contact address on the site's About page. A security problem: [SECURITY.md](../SECURITY.md).
