# Domain move: beta to oceaninfobio.com, legacy to legacy.oceaninfobio.com

Prepared 2026-12-03. Decided: OCEAN v1 serves from **oceaninfobio.com**, `beta.` and `www.`
redirect there permanently, and the legacy site moves to **legacy.oceaninfobio.com** without
language-model features (release `v0.7.8-legacy`, `LEGACY_LLM_FEATURES=off`).

Already done (CLI): the API host config, the frontend host settings and the forwarded-header
adapter accept exactly `https://oceaninfobio.com` or `https://beta.oceaninfobio.com` (#149),
and the beta runs that code with `beta.` still selected. Switching is a settings change.

**Who:** steps marked **Operator** need your own access (DNS zone `oceaninfobio-com` in
`data-infra-infobio`, the legacy project, Certificate Manager, the load balancer and the
Google sign-in clients). Steps marked **CLI** the beta CLI identity can do. Read each resource
before changing it, and stop if anything differs from what is described here.

## Cutover record (2026-12-03)

Phases 0 and 1 are done. What changed, so it can be undone:

| Where | Change | Undo |
|---|---|---|
| Legacy, `data-infra-infobio` | Revision `ocean-platform-legacy078` (tag `v0.7.8-legacy`, `LEGACY_LLM_FEATURES=off`, `AUTH_URL`/CORS `https://legacy.oceaninfobio.com`) at 100%; domain mapping `legacy.oceaninfobio.com`; apex domain mapping deleted | `gcloud run services update-traffic ocean-platform --to-revisions=ocean-platform-conference1012=100` and recreate the apex mapping. The tag `conference-production` was removed on Dec 3 and that revision's images were already removed by the repository's cleanup policy, so a rollback may need a rebuild from the code it was built from |
| DNS zone `oceaninfobio-com` | Apex A `136.81.62.56` (was 216.239.32.21, .34.21, .36.21, .38.21); apex AAAA removed (was 2001:4860:4802:32/34/36/38::15); `www` A `136.81.62.56`; `legacy` CNAME `ghs.googlehosted.com.`; certificate DNS-authorization CNAMEs | Restore the old A and AAAA records |
| Beta load balancer | Certificate `ocean-v1-apex-cert` (apex and www) in map entries `ocean-v1-apex-entry`, `ocean-v1-www-entry`; URL map at step 4 | Import `url-map.step1-both-hosts.json` |
| `ocean-v1-beta-serving` | Generation 111, revision `ocean-v1-beta-serving-apex2-d13e5b0`: `V1_PUBLIC_ORIGIN`, `AUTH_URL` and the frontend startup probe headers set to `oceaninfobio.com` | Update back to generation 109's settings (all three) |
| Sign-in clients | Beta: redirect URI on the apex. Legacy: origin and redirect URI on `legacy.` | Old legacy entries were kept; the beta client's `beta.` redirect URI was removed later on Dec 3 (re-add `https://beta.oceaninfobio.com/api/auth/callback/google` to undo) |

**Lesson:** the frontend container's startup probe sends `Host` and `X-Forwarded-Host`
headers. They must match `V1_PUBLIC_ORIGIN`, or the new revision fails with "Invalid v1
origin" (generation 110). Change all three together.

Checked without signing in: `oceaninfobio.com/login` 200, `/v1/runtime` 401, `www.` and
`beta.` 301 to the apex (path and query kept; the explicit `:443` in `Location` was removed later on Dec 3 by setting `httpsRedirect: false`, since these requests already arrive over HTTPS),
`legacy.oceaninfobio.com/login` 200, public DNS resolves the apex to `136.81.62.56`, and
Google sign-in starts with the beta client and the apex callback. Checked signed in by the
operator the same day: chat, saved chats, the catalogue and `/admin` work on the apex, and
chat, evaluation runs and pipeline runs are gone on `legacy.`.

## Phase 0 — preparation (no user impact)

**0.1 Operator — lower DNS TTLs.** At least a day ahead, set the TTL of the apex
`oceaninfobio.com.` A records in zone `oceaninfobio-com` to 300 s, so the switch spreads fast.

```bash
gcloud dns record-sets list --zone=oceaninfobio-com --project=data-infra-infobio
```

**0.2 Operator — certificate for the apex and www (beta project).** Same pattern as the
beta certificate (`docs/plans/ocean-v1/beta/dns-20261102/README.md`): DNS authorizations, their
CNAMEs in the parent zone, a certificate, and entries in the existing certificate map.

```bash
P=ocean-v1-beta-20261101
gcloud certificate-manager dns-authorizations create ocean-v1-apex-auth --domain=oceaninfobio.com --type=per-project-record --project=$P
gcloud certificate-manager dns-authorizations create ocean-v1-www-auth --domain=www.oceaninfobio.com --type=per-project-record --project=$P
gcloud certificate-manager dns-authorizations describe ocean-v1-apex-auth --project=$P --format='value(dnsResourceRecord)'
gcloud certificate-manager dns-authorizations describe ocean-v1-www-auth --project=$P --format='value(dnsResourceRecord)'
```

Add each returned CNAME exactly as shown to zone `oceaninfobio-com` (TTL 300), then:

```bash
gcloud certificate-manager certificates create ocean-v1-apex-cert --domains=oceaninfobio.com,www.oceaninfobio.com --dns-authorizations=ocean-v1-apex-auth,ocean-v1-www-auth --scope=DEFAULT --project=$P
gcloud certificate-manager certificates describe ocean-v1-apex-cert --project=$P --format='value(managed.state)'   # wait for ACTIVE
gcloud certificate-manager maps entries create ocean-v1-apex-entry --map=ocean-v1-beta-cert-map --hostname=oceaninfobio.com --certificates=ocean-v1-apex-cert --project=$P
gcloud certificate-manager maps entries create ocean-v1-www-entry --map=ocean-v1-beta-cert-map --hostname=www.oceaninfobio.com --certificates=ocean-v1-apex-cert --project=$P
```

The certificate can become ACTIVE before DNS points at the load balancer. Check CAA records
on the parent zone first: they must allow Google Trust Services (`pki.goog`).

**0.3 Operator — Google sign-in for the beta.** In the beta project's OAuth client (APIs &
Services → Credentials), add the authorized JavaScript origin `https://oceaninfobio.com` and
the redirect URI `https://oceaninfobio.com/api/auth/callback/google`. Keep the `beta.` entries
until Phase 2.

**0.4 Operator — load balancer accepts the new hosts.** Export the live URL map and compare it
with what this plan expects before importing anything:

```bash
gcloud compute url-maps export ocean-v1-beta-serving-url-map --global --project=$P > /tmp/url-map.live.yaml
gcloud compute url-maps import ocean-v1-beta-serving-url-map --global --project=$P --source=deploy/gcp-v1/domain-move/url-map.step1-both-hosts.json
```

[`url-map.step1-both-hosts.json`](url-map.step1-both-hosts.json): `beta.` is served exactly as
today; `oceaninfobio.com` goes to the same backend with its own `X-Forwarded-Host`; `www.`
redirects to the apex. Nothing changes for users, because the apex still resolves to the
legacy site.

**0.5 Operator — legacy site to legacy.oceaninfobio.com without LLM features.** In
`data-infra-infobio` (service `ocean-platform`, `asia-northeast1`):

1. Build the legacy images from tag `v0.7.8-legacy` with the usual legacy build
   (`deploy/gcp/README.md`).
2. Add the redirect URI `https://legacy.oceaninfobio.com/api/auth/callback/google` (and the
   JavaScript origin) to the legacy OAuth client (`deploy/gcp/AUTHENTICATION.md`).
3. Create the domain mapping and its DNS record:

   ```bash
   gcloud beta run domain-mappings create --service=ocean-platform --domain=legacy.oceaninfobio.com --region=asia-northeast1 --project=data-infra-infobio
   gcloud beta run domain-mappings describe --domain=legacy.oceaninfobio.com --region=asia-northeast1 --project=data-infra-infobio
   ```

   Add the record it shows (a CNAME to `ghs.googlehosted.com.`) to zone `oceaninfobio-com`,
   then wait until the mapping's certificate is ready.
4. Deploy the new images, keeping every other setting, with `LEGACY_LLM_FEATURES=off` on the
   API container and `AUTH_URL=https://legacy.oceaninfobio.com` (plus the matching public
   app URL and CORS origin) on the frontend.
5. Check: sign in at `https://legacy.oceaninfobio.com`. Chat, evaluation runs and pipeline runs
   are gone from the menu, and `/chat` returns "Not available on the legacy site". Data,
   provenance and past evaluations still open. Anyone on `oceaninfobio.com` is sent to
   `legacy.` on sign-in.
6. Optionally remove the legacy service identity's Vertex AI User role, so no model call is
   possible even by mistake.

## Phase 1 — cutover (about 15 minutes; the beta is briefly unavailable)

Tell invited users beforehand: the address changes, and everyone signs in once more. Chats and
accounts are kept.

1. **Operator — DNS.** In zone `oceaninfobio-com`, replace the apex A records with
   `136.81.62.56` (TTL 300) and add `www.oceaninfobio.com. A 136.81.62.56`. Remove the legacy
   domain mapping for the apex:

   ```bash
   gcloud beta run domain-mappings delete --domain=oceaninfobio.com --region=asia-northeast1 --project=data-infra-infobio
   ```

2. **CLI — switch the site's address.** Update `ocean-v1-beta-serving` with only
   `V1_PUBLIC_ORIGIN` and `AUTH_URL` changed to `https://oceaninfobio.com` on the frontend
   container, and the frontend startup probe's `Host` and `X-Forwarded-Host` headers to
   `oceaninfobio.com` (validate first, then apply, then compare the template). From here,
   `oceaninfobio.com` works and `beta.` is refused until step 3.
3. **Operator — redirect beta.**

   ```bash
   gcloud compute url-maps import ocean-v1-beta-serving-url-map --global --project=$P --source=deploy/gcp-v1/domain-move/url-map.step4-beta-redirects.json
   ```

4. **CLI — check.** Sign-in, chat, saved chats, the catalogue and `/admin` on
   `https://oceaninfobio.com`; `beta.` and `www.` answer 301 to the same path on the apex;
   `legacy.` serves the legacy site.

**Rollback:** import the step 1 URL map, put the apex A records back to the legacy values
(216.239.32.21, .34.21, .36.21, .38.21) with the apex domain mapping, and switch the two
settings back to `https://beta.oceaninfobio.com`.

## Phase 2 — afterwards

- **Done Dec 3:** plain `http://` on any of the three hosts answers 301 to `https://oceaninfobio.com` with the same path and query (one hop; the `Location` shows `:443` because the scheme changes, which browsers handle). Resources: URL map `ocean-v1-beta-http-redirect`, proxy `ocean-v1-beta-http-proxy`, forwarding rule `ocean-v1-beta-http`. Originally planned as:
- **Operator, optional:** answer plain `http://` with a redirect to HTTPS. This needs a second
  forwarding rule on the same IP. The first five rules share one hourly charge, so it adds
  little.

  ```bash
  gcloud compute url-maps import ocean-v1-beta-http-redirect --global --project=$P --source=deploy/gcp-v1/domain-move/url-map.http-redirect.json
  gcloud compute target-http-proxies create ocean-v1-beta-http-proxy --global --url-map=ocean-v1-beta-http-redirect --project=$P
  gcloud compute forwarding-rules create ocean-v1-beta-http --global --load-balancing-scheme=EXTERNAL_MANAGED --network-tier=PREMIUM --address=136.81.62.56 --target-http-proxy=ocean-v1-beta-http-proxy --ports=80 --project=$P
  ```

- **Done Dec 3 (brought forward from 2027-01-05):** the `beta.` redirect URI was removed from the beta
  OAuth client (it had no `beta.` JavaScript origin). Every `beta.` request, sign-in and callback paths
  included, is redirected to the apex by the load balancer before it reaches the app, so sign-in only
  ever uses the apex callback and the entry was unused. Keep the `beta.` DNS zone and certificate as long as the redirect should work.
- **CLI (done Dec 3):** `https://oceaninfobio.com` is the packaged API host config value and
  the smoke default; START_HERE.md and STATUS.md updated. The invitation wording ("OCEAN
  beta") is unchanged while the site stays invite-only.
