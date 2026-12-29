# Dev environment: dev.oceaninfobio.com

Prepared 2026-12-04. Decided: changes are tried on **dev.oceaninfobio.com** before they reach
the live site at oceaninfobio.com.

## How work flows

```
feature branch ──PR──► dev ──deploy──► dev.oceaninfobio.com   (check it here)
                        │
                        └──PR──► main ──deploy──► oceaninfobio.com   (the release)
```

- Feature branches start from `dev` and merge into `dev`. CI runs on both.
- After a merge into `dev`, build the images from that commit and update
  `ocean-v1-dev-serving` with them. Check the change on dev.oceaninfobio.com.
- To release, open a `dev` → `main` PR. After it merges, deploy **the same image digests**
  that were checked on dev to `ocean-v1-beta-serving`, and record the release in
  `docs/plans/ocean-v1/STATUS.md` and [`docs/RUNBOOK.md`](../../../docs/RUNBOOK.md), which has
  the commands.
- A hotfix may go straight to `main`. Merge `main` back into `dev` afterwards.

## What dev shares with the live site, and what it does not

| | Dev | Live |
|---|---|---|
| Project, region, network, image repository | `ocean-v1-beta-20261101`, `asia-northeast1` (shared) | same |
| Cloud Run service | `ocean-v1-dev-serving` | `ocean-v1-beta-serving` |
| Service account | `ocean-v1-dev-serving@…` | `ocean-v1-beta-serving@…` |
| Session and internal signing secrets | `ocean-v1-dev-auth`, `ocean-v1-dev-internal` (new values) | `ocean-v1-beta-auth`, `ocean-v1-beta-internal` |
| Google sign-in client | shared (`ocean-v1-beta-oauth`), plus a dev redirect URI | same |
| Database | `ocean_v1_dev` on instance `ocean-v1-beta-sql`, roles `ocean_v1_dev_migrator` and `ocean_v1_dev_serving` | `ocean_v1_beta`, roles `ocean_v1_migrator` and `ocean_v1_serving` |
| API settings file in the image | `/opt/ocean/dev-host-config.json` | `/opt/ocean/beta-host-config.json` |
| Address | `dev.oceaninfobio.com`, via a new host rule on the existing load balancer | `oceaninfobio.com` |
| Accounts and invitations | its own (the dev database) | its own |
| Data (eDNA, SST, CTD, catalogue) and evaluation results | the same, read-only | same |
| Scale | 0 to 1 instance, so it costs nothing while idle | same |

Neither site can serve as the other, which the code enforces:

- The frontend start-up adapter lets `ocean-v1-beta-serving` serve only `oceaninfobio.com` and
  `beta.oceaninfobio.com`, and `ocean-v1-dev-serving` serve only `dev.oceaninfobio.com`.
- The API start-up check requires the settings file's database to match the database in
  its login.
- The two sites have separate signing secrets, so a sign-in on one is not valid on the other.

**Why not a direct domain mapping** (as `legacy.` uses): the frontend accepts only
requests that carry the load balancer's `X-Forwarded-*` headers. Cloud Run alone also adds a
`Forwarded` header, which the frontend refuses. Going through the existing load balancer
keeps dev's security checks exactly the same as the live site's.

## Setup

Steps marked **Operator** need your own Google login (`gcloud auth login` with your
account, not `./scripts/gcloud_beta.sh`). Steps marked **CLI** the beta CLI identity can do.
Read each resource before changing it, and stop if anything differs from this page.

```bash
P=ocean-v1-beta-20261101; R=asia-northeast1
```

### 1. CLI: build images that know about dev

Only images built from a commit that includes this page know about dev: the API image carries
`dev-host-config.json` and a start-up check and migrations that understand `ocean_v1_dev`.
Build the API and frontend from `main` after these changes merge, as for any release. The
live service does not need to change. Then build the database setup image on top of that API
image:

```bash
.venv/bin/python deploy/gcp/beta/operator/prepare_context.py --output /tmp/ocean-operator --revision MAIN_COMMIT --api-image API_DIGEST --api-revision MAIN_COMMIT
```

Submit it with the usual Cloud Build settings (AGENTS.md) and a `docker build
--build-arg API_IMAGE=API_DIGEST` step, tagging
`asia-northeast1-docker.pkg.dev/ocean-v1-beta-20261101/ocean-v1-beta/operator`. Note the
digest.

### 2. Operator: service account

```bash
gcloud iam service-accounts create ocean-v1-dev-serving --display-name="OCEAN dev site" --project=$P
```

Give it the same roles as the live serving account, except secret access (step 3).
List those roles first:

```bash
gcloud projects get-iam-policy $P --flatten='bindings[].members' --filter='bindings.members:serviceAccount:ocean-v1-beta-serving@' --format='value(bindings.role)'
```

```bash
for b in $(gcloud storage buckets list --project=$P --format='value(name)'); do echo "== $b"; gcloud storage buckets get-iam-policy gs://$b --flatten='bindings[].members' --filter='bindings.members:serviceAccount:ocean-v1-beta-serving@' --format='value(bindings.role)'; done
```

For each project role listed (expected: Cloud SQL Client, Vertex AI User, logging and
monitoring writers):

```bash
gcloud projects add-iam-policy-binding $P --member=serviceAccount:ocean-v1-dev-serving@$P.iam.gserviceaccount.com --role=ROLE --condition=None
```

For each bucket role listed (expected: read access to the catalogue snapshots and to the
evaluation results):

```bash
gcloud storage buckets add-iam-policy-binding gs://BUCKET --member=serviceAccount:ocean-v1-dev-serving@$P.iam.gserviceaccount.com --role=ROLE
```

Do not give dev write access to any bucket the live site writes to.

### 3. Operator: dev database and its secrets

Create the empty database. It has no tables and no roles yet, and nobody can sign in to it:

```bash
gcloud sql databases create ocean_v1_dev --instance=ocean-v1-beta-sql --project=$P
```

Do not create its roles with `gcloud sql users create`: on PostgreSQL that makes them
Cloud SQL superusers, with access to the live database. The setup jobs in step 4 create
them with only the rights they need.

Install the seven dev secrets: signing secrets, role passwords and database logins. Look at
the plan first, then apply. New values go straight from the script into Secret Manager and
are never printed. The receipt holds only version names:

```bash
.venv/bin/python deploy/gcp-v1/dev-environment/prepare_dev_credentials.py
```

```bash
.venv/bin/python deploy/gcp-v1/dev-environment/prepare_dev_credentials.py --apply --confirm-database ocean_v1_dev --receipt /tmp/ocean-dev-credentials.json
```

Unlike the live setup, the script does not change the instance's `postgres` password. It
reads the current one from `ocean-v1-beta-bootstrap-database` and copies it into dev's own
bootstrap secret, changing only the database name. The script stops if any dev secret
already has a value, and it never overwrites.

Who reads which secret:

```bash
for s in ocean-v1-dev-auth ocean-v1-dev-internal ocean-v1-dev-serving-database ocean-v1-beta-oauth; do gcloud secrets add-iam-policy-binding $s --member=serviceAccount:ocean-v1-dev-serving@$P.iam.gserviceaccount.com --role=roles/secretmanager.secretAccessor --project=$P; done
```

```bash
for s in ocean-v1-dev-bootstrap-database ocean-v1-dev-migrator-password ocean-v1-dev-serving-password; do gcloud secrets add-iam-policy-binding $s --member=serviceAccount:ocean-v1-beta-db-bootstrap@$P.iam.gserviceaccount.com --role=roles/secretmanager.secretAccessor --project=$P; done
```

```bash
gcloud secrets add-iam-policy-binding ocean-v1-dev-migrator-database --member=serviceAccount:ocean-v1-beta-db-migrator@$P.iam.gserviceaccount.com --role=roles/secretmanager.secretAccessor --project=$P
```

### 4. Operator: set up the dev database and invite yourself

Render the five setup jobs from the credentials receipt. `MAIN_COMMIT` is the commit the
images in step 1 were built from:

```bash
.venv/bin/python deploy/gcp-v1/dev-environment/render_dev_jobs.py --operator-image OPERATOR_DIGEST --source-revision MAIN_COMMIT --operator-revision MAIN_COMMIT --credentials-receipt /tmp/ocean-dev-credentials.json --owner-email YOUR_GOOGLE_EMAIL --output /tmp/ocean-dev-jobs
```

Create each job from its file (Cloud Run v2 API), then run them one at a time **in this
order**, and check each stage's result before starting the next (see below):

```bash
for s in normalize-owner bootstrap migrate finalize invite-owner; do curl -sS -X POST -H "Authorization: Bearer $(gcloud auth print-access-token)" -H "Content-Type: application/json" "https://run.googleapis.com/v2/projects/$P/locations/$R/jobs?jobId=ocean-v1-dev-db-$s" -d @/tmp/ocean-dev-jobs/ocean-v1-dev-db-$s.json -o /dev/null -w "$s %{http_code}\n"; done
```

```bash
gcloud run jobs execute ocean-v1-dev-db-normalize-owner --region=$R --project=$P --wait
```

Then `bootstrap`, `migrate`, `finalize` and `invite-owner` the same way.

**Check the stage's own result, not the job status.** Cloud Run can report a run as
succeeded when the stage failed: the setup tool exits with an error, but the database proxy
running beside it then shuts down normally, and Cloud Run takes the proxy's exit as the
task's result (this happened to the `readback` stage on Dec 4). Each stage logs one JSON
result line; continue only if its `state` is `stage_completed`:

```bash
gcloud logging read 'resource.type="cloud_run_job" AND resource.labels.job_name="ocean-v1-dev-db-normalize-owner" AND jsonPayload.version="ocean-v1-beta-operator-result-v1"' --project=$P --freshness=1h --limit=1 --format='value(labels."run.googleapis.com/execution_name",jsonPayload.stage,jsonPayload.state,jsonPayload.error)'
```

A failed stage shows `failed` and an error message instead. What
each stage does:

| Stage | Logs in as | Does |
|---|---|---|
| normalize-owner | `postgres` | Makes `postgres` the owner of the empty database (Cloud SQL creates it owned by `cloudsqlsuperuser`) |
| bootstrap | `postgres` | Creates `ocean_v1_dev_migrator` and `ocean_v1_dev_serving` with no special rights, lets only them connect, and adds pgvector |
| migrate | dev migrator | Builds the schema to the current head |
| finalize | dev migrator | Gives the dev serving role exactly the table rights the live serving role has, and checks nothing else is reachable |
| invite-owner | dev migrator | Adds one pending **admin** invitation for your email, valid 7 days. It refuses if any account or invitation already exists, and refuses on the live database |

Every stage also checks that the two databases are kept apart: dev's roles cannot connect to
`ocean_v1_beta`, and the live roles cannot connect to `ocean_v1_dev`. A side effect: between
creating the database in step 3 and the bootstrap stage, the live setup jobs (if anyone ran
them) would refuse, because the new database still lets everyone connect.

There is no separate readback stage: `migrate`, `finalize` and `invite-owner` each report
what they found. (A `postgres` readback was tried on Dec 4 and failed, most likely because
`postgres` cannot read tables the dev migrator owns.)

When `invite-owner` succeeds, disable the dev bootstrap secret's version, since it holds the
`postgres` password. Enable it again only to run another `postgres` stage:

```bash
gcloud secrets versions disable 1 --secret=ocean-v1-dev-bootstrap-database --project=$P
```

You become admin on dev the first time you sign in there with that Google account (step 10).
The site checks your Google identity itself, so no token is handled during setup.

### 5. Operator: create the dev service

Export the live service, render the dev settings from it with the images from step 1, check
the difference, then create:

```bash
gcloud run services describe ocean-v1-beta-serving --region=$R --project=$P --format=json > /tmp/ocean-live.json
```

```bash
python3 deploy/gcp-v1/dev-environment/render_dev_service.py /tmp/ocean-live.json /tmp/ocean-dev.json --api-image=API_DIGEST --frontend-image=FRONTEND_DIGEST
```

The script stops if the live service differs from what it expects. It changes only the
name, service account, address, startup probe host, secrets, database login, API settings
file and images. Everything else is kept, including load-balancer-only ingress, no public
`run.app` address, 0 to 1 instances, the network and the Cloud SQL proxy.

`gcloud run services replace` needs the Cloud Resource Manager API, which is off in this
project. Create the service through the Cloud Run API instead:

```bash
curl -sS -X POST -H "Authorization: Bearer $(gcloud auth print-access-token)" -H "Content-Type: application/json" "https://$R-run.googleapis.com/apis/serving.knative.dev/v1/namespaces/$P/services" -d @/tmp/ocean-dev.json -o /dev/null -w "%{http_code}\n"
```

### 6. Operator: let the CLI deploy to dev

The same two grants the CLI identity has for the live service, on dev's resources only:

```bash
gcloud run services add-iam-policy-binding ocean-v1-dev-serving --region=$R --project=$P --member=serviceAccount:ocean-v1-beta-cli@$P.iam.gserviceaccount.com --role=projects/$P/roles/oceanBetaServiceDeployer
```

```bash
gcloud iam service-accounts add-iam-policy-binding ocean-v1-dev-serving@$P.iam.gserviceaccount.com --project=$P --member=serviceAccount:ocean-v1-beta-cli@$P.iam.gserviceaccount.com --role=roles/iam.serviceAccountUser
```

Record both in `deploy/gcp-v1/CLI_WRITE_ACCESS_PLAN.md`.

### 7. Operator: address and certificate

Load balancer backend for the dev service. Read the live backend first and use its load
balancing scheme and any security policy:

```bash
gcloud compute backend-services describe ocean-v1-beta-serving-backend --global --project=$P
```

```bash
gcloud compute network-endpoint-groups create ocean-v1-dev-serving-neg --region=$R --network-endpoint-type=serverless --cloud-run-service=ocean-v1-dev-serving --project=$P
```

```bash
gcloud compute backend-services create ocean-v1-dev-serving-backend --global --load-balancing-scheme=EXTERNAL_MANAGED --project=$P
```

```bash
gcloud compute backend-services add-backend ocean-v1-dev-serving-backend --global --network-endpoint-group=ocean-v1-dev-serving-neg --network-endpoint-group-region=$R --project=$P
```

Certificate, the same way as the apex certificate:

```bash
gcloud certificate-manager dns-authorizations create ocean-v1-dev-auth --domain=dev.oceaninfobio.com --type=per-project-record --project=$P
```

```bash
gcloud certificate-manager dns-authorizations describe ocean-v1-dev-auth --project=$P --format='value(dnsResourceRecord)'
```

Add that CNAME to zone `oceaninfobio-com` (project `data-infra-infobio`), then:

```bash
gcloud certificate-manager certificates create ocean-v1-dev-cert --domains=dev.oceaninfobio.com --dns-authorizations=ocean-v1-dev-auth --scope=DEFAULT --project=$P
```

```bash
gcloud certificate-manager maps entries create ocean-v1-dev-entry --map=ocean-v1-beta-cert-map --hostname=dev.oceaninfobio.com --certificates=ocean-v1-dev-cert --project=$P
```

Add the dev host rule to the URL map. Export the live map and compare it with
`../domain-move/url-map.step4-beta-redirects.json` first. The new file
[`url-map.with-dev.json`](url-map.with-dev.json) is that map plus only the `dev` host rule.
If the live map differs from the step 4 file, stop and re-derive the new file from the
live export.

```bash
gcloud compute url-maps export ocean-v1-beta-serving-url-map --global --project=$P > /tmp/url-map.live.yaml
```

```bash
gcloud compute url-maps import ocean-v1-beta-serving-url-map --global --project=$P --source=deploy/gcp-v1/dev-environment/url-map.with-dev.json
```

DNS: add `dev.oceaninfobio.com. A 136.81.62.56` (TTL 300) to zone `oceaninfobio-com`.

HTTP: the redirect map `ocean-v1-beta-http-redirect` sends every `http://` request to
`https://oceaninfobio.com`. [`http-redirect.with-dev.json`](http-redirect.with-dev.json) keeps
that and adds a rule sending `http://dev.oceaninfobio.com` to the same path on
`https://dev.oceaninfobio.com`:

```bash
gcloud compute url-maps import ocean-v1-beta-http-redirect --global --project=$P --source=deploy/gcp-v1/dev-environment/http-redirect.with-dev.json
```

The live site is not affected by this step: its host rules and backend are unchanged.

### 8. Operator: Google sign-in

In the beta project's OAuth client (APIs & Services → Credentials), add the redirect URI
`https://dev.oceaninfobio.com/api/auth/callback/google`. No JavaScript origin is needed:
sign-in runs on the server, and the client has none for the live site either.

### 9. Git: the dev branch

Create `dev` from `main` and protect it with the same rules as `main` (pull requests
required, CI must pass).

### 10. CLI: check

- `https://dev.oceaninfobio.com/login` answers 200 and Google sign-in starts with the dev
  callback.
- `https://oceaninfobio.com` is unchanged.
- Sign in on dev with the invited Google account within 7 days: you become admin. Check
  chat, saved chats, the catalogue, the eDNA pages and `/admin`, and invite anyone else
  from there.
- A dev session cookie is not accepted on the live site.

## Setup record (2026-12-04)

Done with the operator's login, from `main` at `9bf4b57` (PRs #169 and #170):

- Images: API `snapshot-api@sha256:04137236…` (build `9b500001`), frontend
  `frontend@sha256:6d7b7967…` (build `e9f56f44`), operator `operator@sha256:8fd5753a…`
  (build `d5da61f5`).
- Service account `ocean-v1-dev-serving` (Vertex AI predict role, service usage, Cloud SQL
  client limited to the beta instance, read-only on the evaluation and snapshot buckets), and
  database `ocean_v1_dev` on the beta instance with seven `ocean-v1-dev-*` secrets.
- Setup jobs: `normalize-owner`, `bootstrap`, `migrate` (66 tables, head `20261203_0023`),
  `finalize` (same six table grants as live) and `invite-owner` logged `stage_completed`;
  `readback` logged `failed` (Cloud Run still showed its run as succeeded, see step 4) and
  is removed from the stages. The dev bootstrap secret's version 1 is disabled. The five
  `ocean-v1-dev-db-*` jobs are kept for reruns; the `readback` job was deleted on Dec 4.
- Service `ocean-v1-dev-serving`, revision `ocean-v1-dev-serving-00001-c82`, created through
  the Cloud Run API. The CLI identity can update it (step 6).
- Backend `ocean-v1-dev-serving-backend`, certificate `ocean-v1-dev-cert` (active), map
  entry `ocean-v1-dev-entry`, the `dev` host rule on the URL map and on the HTTP redirect map,
  DNS `A` and the certificate's CNAME, and the sign-in redirect URI.
- Checked: dev `/login` 200, `/v1/runtime` 401 signed out; the invited Tohoku account became
  the only admin on sign-in (dev shows 1 person, live 3); eDNA site pages load; a dev
  session is not accepted on `oceaninfobio.com`; `http://dev.oceaninfobio.com` redirects to
  `https://dev.oceaninfobio.com`; apex, `beta.` and `www.` behave as before. Chat was not
  tried (each question is a billed model call).

## Undo

- Import `../domain-move/url-map.step4-beta-redirects.json`, and re-import the HTTP redirect
  map without the `dev` rule.
- Remove the `dev` DNS records.
- Delete the certificate map entry, certificate, DNS authorization, backend service,
  serverless NEG, `ocean-v1-dev-serving`, its secrets and its service account.
- Remove the dev redirect URI from the sign-in client.
- Delete the `ocean-v1-dev-db-*` jobs and the dev secrets, then drop `ocean_v1_dev` and
  its two roles.

The live site uses none of these.
