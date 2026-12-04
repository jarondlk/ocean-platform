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
  `docs/plans/ocean-v1/STATUS.md`.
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

Only images built from a commit that includes this page carry `dev-host-config.json`. Build
the API and frontend from `main` after this change merges, as for any release. The live
service does not need to change.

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

### 3. Operator: secrets

New signing secrets. The values go straight from the generator into Secret Manager and are
never shown:

```bash
for s in ocean-v1-dev-auth ocean-v1-dev-internal; do gcloud secrets create $s --replication-policy=user-managed --locations=$R --project=$P && python3 -c 'import secrets,sys; sys.stdout.write(secrets.token_urlsafe(48))' | gcloud secrets versions add $s --data-file=- --project=$P; done
```

Check how the live secrets are replicated first (`gcloud secrets describe ocean-v1-beta-auth
--project=$P`) and use the same policy.

Let the dev account read its own secrets and the shared Google sign-in secret:

```bash
for s in ocean-v1-dev-auth ocean-v1-dev-internal ocean-v1-beta-oauth; do gcloud secrets add-iam-policy-binding $s --member=serviceAccount:ocean-v1-dev-serving@$P.iam.gserviceaccount.com --role=roles/secretmanager.secretAccessor --project=$P; done
```

The database login secret `ocean-v1-dev-serving-database` is created in step 4.

### 4. Operator: dev database

**Not ready yet.** The database setup jobs (`deploy/gcp/beta/operator/operator.py`) only
target `ocean_v1_beta` and its roles. A follow-up change lets them target `ocean_v1_dev` with
its own roles (`ocean_v1_dev_migrator`, `ocean_v1_dev_serving`) and adds the exact steps
here: create the database, the role passwords and the login secrets; run bootstrap, migrate,
finalize and readback; then enroll you as the first admin. Do not create the database roles
with `gcloud sql users create`: on PostgreSQL that makes them Cloud SQL superusers, with
access to the live database.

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

```bash
gcloud run services replace /tmp/ocean-dev.json --region=$R --project=$P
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

The live site is not affected by this step: its host rules and backend are unchanged.

### 8. Operator: Google sign-in

In the beta project's OAuth client (APIs & Services → Credentials), add the authorized
JavaScript origin `https://dev.oceaninfobio.com` and the redirect URI
`https://dev.oceaninfobio.com/api/auth/callback/google`.

### 9. Git: the dev branch

Create `dev` from `main` and protect it with the same rules as `main` (pull requests
required, CI must pass).

### 10. CLI: check

- `https://dev.oceaninfobio.com/login` answers 200 and Google sign-in starts with the dev
  callback.
- `https://oceaninfobio.com` is unchanged.
- After the database step, sign in on dev as admin and check chat, saved chats, the
  catalogue, the eDNA pages and `/admin`.
- A dev session cookie is not accepted on the live site.

## Undo

- Import `../domain-move/url-map.step4-beta-redirects.json`.
- Remove the `dev` DNS records.
- Delete the certificate map entry, certificate, DNS authorization, backend service,
  serverless NEG, `ocean-v1-dev-serving`, its secrets and its service account.
- Remove the dev redirect URI from the sign-in client.
- Drop `ocean_v1_dev` and its two roles.

The live site uses none of these.
