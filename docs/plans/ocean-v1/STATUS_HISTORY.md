# Implementation status history

Dated log, newest first. The current one-page summary is [STATUS.md](STATUS.md).

## December 30 — Older rows of STATUS.md

| Part | State |
|---|---|
| Corrected lookups, current packages | Dec 30 (generation 142, revision `ocean-v1-beta-serving-numbers-64dd9b2`): frontend `frontend@sha256:b9643293…` and API `snapshot-api@sha256:1ae8da29…`. PRs #275 to #278 and #280, released with #281. 32 varied chat questions checked against the tables on live |
| Wider file checks, error pages, accessibility, faster start | Since Dec 29 (generation 141, revision `ocean-v1-beta-serving-recheck-a475ed7`): frontend `frontend@sha256:f9d9a272…` and API `snapshot-api@sha256:68ff00c2…`, the digests on dev (generation 51); `main` at `15159972`. PRs #263 to #267, released with #268: more ways of writing dates, times, names and depths are read, and what can't be read is reported; clearer sign-in, error and not-found pages; limits on request size; keyboard and screen-reader improvements. The service's startup checks run more often and startup CPU boost is on ([details](../../../deploy/gcp-v1/OPERATIONS.md#starting-for-the-first-visitor)). Checked signed in on dev and live with invented files, since deleted; no errors logged. Not tested: a real screen reader, and an ANEMONE folder on dev or live after #267. Way back: route to generation 140 (`ocean-v1-beta-serving-ctdkeep-d6abd45`), which checks saved datasets again by its own rules, so some files read since may show problems there. |

## December 29 — Older rows of STATUS.md

STATUS.md was shortened to the current state on Dec 29. The rows it had for the dev
environment, generations 140 and older, and earlier features are below, unchanged. Its
"Site" row, shortened there, is included.

**Do not use the rollback commands below.** They were right when written. Versions up to
generation 119 no longer start, and later ones have limits: see
[the runbook](../../RUNBOOK.md#going-back).

| Part | State |
|---|---|
| Site | `https://oceaninfobio.com` since Dec 3 (generation 111; now generation 141), Google sign-in, invite-only. Release `v1.0.0`, code on `main` (now at `15159972`, PR #268). `beta.oceaninfobio.com` and `www.` answer 301 to the same path on `oceaninfobio.com`. The legacy site runs at `https://legacy.oceaninfobio.com` (release `v0.7.8-legacy`, language-model features off). Cutover record and rollback: [domain-move runbook](../../../deploy/gcp-v1/domain-move/README.md#cutover-record-2026-12-03) |
| Dev environment | Since Dec 4: `https://dev.oceaninfobio.com`, service `ocean-v1-dev-serving` (since Dec 27 revision `ocean-v1-dev-serving-topfish-9ec5539`, generation 38, the same images as live. On Dec 23 revision `ocean-v1-dev-serving-compare-0da64cd`: frontend `frontend@sha256:a5e97504…` (build `e3450803`) and API `snapshot-api@sha256:554b9f0a…` (build `49a9296c`) from PR #195 at `0da64cd`: the comparison page. Checked signed out only. Rollback: `./scripts/gcloud_beta.sh run services update-traffic ocean-v1-dev-serving --to-revisions=ocean-v1-dev-serving-hsts-fe2be46=100 --region asia-northeast1 --project ocean-v1-beta-20261101`. Before that revision `ocean-v1-dev-serving-hsts-fe2be46`: frontend `frontend@sha256:49509843…` (build `8b6d987a`) from PR #192 at `fe2be46`: every response sends `Strict-Transport-Security: max-age=86400` (exact host only; one day to start, raise it once live has run cleanly); API unchanged `fcce2dac…`. Checked signed out: header on pages, redirects, 401s and static files. Rollback: `./scripts/gcloud_beta.sh run services update-traffic ocean-v1-dev-serving --to-revisions=ocean-v1-dev-serving-review-4444bce=100 --region asia-northeast1 --project ocean-v1-beta-20261101`. Before that revision `ocean-v1-dev-serving-review-4444bce`: frontend `frontend@sha256:d153427d…` (build `ff1c30dd`) and API `snapshot-api@sha256:fcce2dac…` (build `386ae84c`) from PR #189 at `4444bce`: the available data shows as "Internally reviewed"; the API carries the matching source records. Checked signed out: `/login` 200, `/v1/runtime` 401, clean API start; signed-in catalogue pages not checked. Rollback: `./scripts/gcloud_beta.sh run services update-traffic ocean-v1-dev-serving --to-revisions=ocean-v1-dev-serving-auth-2c8d4e9=100 --region asia-northeast1 --project ocean-v1-beta-20261101`. Before that, since Dec 17, revision `ocean-v1-dev-serving-auth-2c8d4e9`: frontend `frontend@sha256:6cb58b7c…` (build `5d9a1391`) from PR #186 at `2c8d4e9`: a failed or repeated sign-in callback now redirects to `/login?error=…` ("Sign-in didn't work. Please try again.") instead of returning 503 "V1 sign-in unavailable" (Auth.js error redirects have immutable headers; the route threw adding `Cache-Control`); API unchanged `50a03246…`. Checked signed out: stale callback 302 to `/login?error=Configuration` with no-store (was 503), `/login` 200, `/v1/runtime` 401, `/api/auth/providers` 200, no console errors. Rollback: `./scripts/gcloud_beta.sh run services update-traffic ocean-v1-dev-serving --to-revisions=ocean-v1-dev-serving-data-eaed83f=100 --region asia-northeast1 --project ocean-v1-beta-20261101`. Before that revision `ocean-v1-dev-serving-data-eaed83f`: API `snapshot-api@sha256:50a03246…` (build `9fad14cb`) from PR #185 at `eaed83f`, the first image whose assistant data was copied in by the packager (`--data`) instead of kept from the base image; same data version `36eb2025…`, proved by the build's offline check against `catalogue_sources/assistant_data.json`; frontend unchanged. Checked signed out: `/login` 200, `/v1/runtime` 401, clean API start. Rollback: `./scripts/gcloud_beta.sh run services update-traffic ocean-v1-dev-serving --to-revisions=ocean-v1-dev-serving-chats-0707f8c=100 --region asia-northeast1 --project ocean-v1-beta-20261101`. Before that revision `ocean-v1-dev-serving-chats-0707f8c`, both images built from `dev` at `0707f8c`: API `snapshot-api@sha256:4658482e…` (build `ec8b38a3`), frontend `frontend@sha256:59485416…` (build `602af44f`). Adds PR #179: saved chats carry a server version (hash of the stored copy, no migration); a save based on an older version is refused and the page keeps its own copy as a new chat "(this device)". Ship API and frontend together; an older API refuses the new `base` field. Checked signed in Dec 17 (chat save 200, catalogue summary 0.40 s on a fresh instance) and released to live (generation 115). Rollback: `./scripts/gcloud_beta.sh run services update-traffic ocean-v1-dev-serving --to-revisions=ocean-v1-dev-serving-catalogue-37f5a7e=100 --region asia-northeast1 --project ocean-v1-beta-20261101`. Before that revision `ocean-v1-dev-serving-catalogue-37f5a7e`: API `snapshot-api@sha256:874f9e14…` built from `dev` at `37f5a7e` (build `f7d8a4ad`; PR #177, collections listed by access check without reading data, to stop the 12–14 s first catalogue load), frontend unchanged; only the API image and revision name changed. Checked signed out: `/login` 200, `/v1/runtime` 401, no errors in the revision's logs; Home's catalogue time on a fresh instance not yet measured (needs a signed-in visit). Rollback: `./scripts/gcloud_beta.sh run services update-traffic ocean-v1-dev-serving --to-revisions=ocean-v1-dev-serving-semver-78f7054=100 --region asia-northeast1 --project ocean-v1-beta-20261101`. Before that revision `ocean-v1-dev-serving-semver-78f7054`: frontend `frontend@sha256:6c38ea9a…` built from `dev` at `78f7054` (build `7e10a90f`; semver 7.8.6, PR #173), API unchanged `snapshot-api@sha256:04137236…` (no API code change since `60b8a12`); only the frontend image and revision name changed. Checked signed out: `/login` 200, `/v1/runtime` 401, no console errors, no 5xx. Rollback: `./scripts/gcloud_beta.sh run services update-traffic ocean-v1-dev-serving --to-revisions=ocean-v1-dev-serving-00001-c82=100 --region asia-northeast1 --project ocean-v1-beta-20261101`. Before that revision `ocean-v1-dev-serving-00001-c82`, both images from `main` at `60b8a12`, formerly `9bf4b57`), its own database `ocean_v1_dev` and roles on the beta instance, and branch `dev` protected like `main`. Work goes to `dev` first, is checked on dev, then merged to `main` for release. Invite-only; the operator's Tohoku account is its only admin. Setup record, grants and undo: [dev runbook](../../../deploy/gcp-v1/dev-environment/README.md#setup-record-2026-12-04) |
| CTD files keep their casts when replaced | Since Dec 28 (generation 140, revision `ocean-v1-beta-serving-ctdkeep-d6abd45`): frontend `frontend@sha256:236146bf…` and API `snapshot-api@sha256:319ec53f…`, the digests on dev (generation 48); `main` at `15b5f45c`. PR #261, released with #262: a station or cast made from the file's other columns stays chosen when the file is replaced. Checked signed in on dev and live with invented files, since deleted; no errors logged. Way back: route to generation 139 (`ocean-v1-beta-serving-ctdmade-a543bc5`), where the problem returns. |
| My data: CTD files without a station or cast column | Since Dec 28 (generation 139, revision `ocean-v1-beta-serving-ctdmade-a543bc5`): frontend `frontend@sha256:aac98aeb…` and API `snapshot-api@sha256:0747e394…`, the digests on dev (generation 47); `main` at `33759cfd`. PR #259, released with #260: the missing column can be made from the file's others when the person chooses it. Checked signed in on dev and live with invented files, since deleted; no errors logged. Known problem there: replacing the file of such a dataset loses the choice, so its casts are no longer shown; fixed in generation 140. Way back: route to generation 138 (`ocean-v1-beta-serving-finish-ae8aa06`). |
| My data: last planned pieces | Since Dec 28 (generation 138, revision `ocean-v1-beta-serving-finish-ae8aa06`): frontend `frontend@sha256:c8c682a4…` and API `snapshot-api@sha256:1f01796f…`, the digests on dev (generation 46); `main` at `35a88d09`. PR #257, released with #258: a file that is also in another dataset is pointed out, the Context Catalog lists the person's own datasets, and administrators see how much each person stores. Checked signed in on dev and live with invented datasets, since deleted; no errors logged. Way back: route to generation 137 (`ocean-v1-beta-serving-chatkeep-1f32425`). |
| Safer saved chats | Since Dec 28 (generation 137, revision `ocean-v1-beta-serving-chatkeep-1f32425`): frontend `frontend@sha256:afda33e2…` and API `snapshot-api@sha256:9322c030…`, the digests on dev (generation 45); `main` at `94770bae`. PR #255, released with #256: charts of a kind this release doesn't know are kept with a chat, and one chat the account refuses no longer stops the others from being saved. Checked signed in on dev and live with invented chats, since deleted; no errors logged. Way back: route to generation 136 (`ocean-v1-beta-serving-anemone-38dadb9`), where those problems return. |
| My data: a folder from ANEMONE | Since Dec 27 (generation 136, revision `ocean-v1-beta-serving-anemone-38dadb9`): frontend `frontend@sha256:0d961660…` and API `snapshot-api@sha256:669f3c34…`, the digests on dev (generation 44); `main` at `b506570a`. PR #253, released with #254: an eDNA dataset can be filled from a downloaded ANEMONE folder. Checked signed in on dev and live with an invented folder, since deleted; no errors logged. A complete real folder hasn't been tried. Way back: route to generation 135 (`ocean-v1-beta-serving-mur2-fb0cb9e`). |
| My data: a second server for MUR | Since Dec 27 (generation 135, revision `ocean-v1-beta-serving-mur2-fb0cb9e`): frontend `frontend@sha256:e3d522ac…` and API `snapshot-api@sha256:250256b6…`, the digests on dev (generation 43); `main` at `d8b0d3bc`. PR #251, released with #252: NASA's VEDA service is asked when NOAA's server doesn't answer or lacks the day, except for 39 days on which the two differ. Checked signed in on dev and live with invented samples, since deleted: the same values on both; no errors logged on live. On dev NOAA refused the first lookup and the second found all. Way back: route to generation 134 (`ocean-v1-beta-serving-oisst3-7b1d44e`). |
| My data: more servers for OISST | Since Dec 27 (generation 134, revision `ocean-v1-beta-serving-oisst3-7b1d44e`): frontend `frontend@sha256:2989523b…` and API `snapshot-api@sha256:27d4bc73…`, the digests on dev (generation 42); `main` at `8ea6bbea`. PR #249, released with #250: NOAA's archive and its Atlantic laboratory are asked when the first server doesn't answer or lacks the day. The unused plotting dependencies, the only ones with Pillow, are gone. Checked signed in on dev and live with invented samples, since deleted: the same values on both, 7 of 8 days found, the eighth on none of the servers. Way back: route to generation 133 (`ocean-v1-beta-serving-noaa2-f547318`). |
| My data: a second server for Geo-Polar Blended | Since Dec 27 (generation 133, revision `ocean-v1-beta-serving-noaa2-f547318`): frontend `frontend@sha256:2bd694ab…` and API `snapshot-api@sha256:ed5ca03a…`, the digests on dev (generation 41); `main` at `febd4271`. PR #247, released with #248: NOAA's Pacific Islands server is asked first, the CoastWatch one when it doesn't answer. Checked signed in on dev and live with invented samples, since deleted: 8 of 8 in 2.5 s, no server errors logged; on dev also one chat question about them. Falling back to the other server was seen only in tests. Way back: route to generation 132 (`ocean-v1-beta-serving-chatsst-3c3308e`). |
| Ask OCEAN: one's own satellite temperatures | Since Dec 27 (generation 132, revision `ocean-v1-beta-serving-chatsst-3c3308e`): frontend `frontend@sha256:b79fab48…` and API `snapshot-api@sha256:c431bc58…`, the digests on dev (generation 40); `main` at `4233a894`. PR #245, released with #246: for a dataset allowed in chat, the mean and range of the temperatures looked up, and detections in warmer and cooler samples with a chart. Four test questions about invented data answered correctly before the merge; one more on dev after the release. NOAA's server for Geo-Polar Blended was down that evening: OCEAN kept the values it had and said so. Way back: route to generation 131 (`ocean-v1-beta-serving-sstsource-72d9794`). |
| My data: choosing the satellite temperature source | Since Dec 27 (generation 131, revision `ocean-v1-beta-serving-sstsource-72d9794`): frontend `frontend@sha256:0f03c809…` and API `snapshot-api@sha256:28d67b47…`, the digests on dev (generation 39); `main` at `fd9f26c4`. PR #243, released with #244 (and #242, notes and test names): MUR, NOAA Geo-Polar Blended or NOAA OISST for each dataset, never mixed. Checked signed in on dev and live with invented files, since deleted, on dev also with an Excel sheet and columns chosen by hand; no errors logged. Way back: route to generation 130 (`ocean-v1-beta-serving-topfish-9ec5539`), which only knows MUR: it labels the other sources' temperatures MUR's and would mix them when an unfinished lookup is continued. |
| Chart of the most detected fish | Since Dec 27 (generation 130, revision `ocean-v1-beta-serving-topfish-9ec5539`): frontend `frontend@sha256:87ce01dd…` and API `snapshot-api@sha256:2512a83b…`, the digests on dev (generation 38); `main` at `51ffbda7`. PR #240, released with #241: an answer that ranks the most detected taxa gets a bar chart of up to ten, for OCEAN's data and one's own; chats saved earlier don't gain it. Checked signed in: two test questions on dev, in English and Japanese; on live nine saved chats open normally and no errors were logged, but the new chart itself was not looked at there. Way back: route to generation 129 (`ocean-v1-beta-serving-chattables-0bcf777`), where a chat that holds the new chart opens without it and can't be saved again. |
| Clearer chat answers | Since Dec 27 (generation 129, revision `ocean-v1-beta-serving-chattables-0bcf777`): frontend `frontend@sha256:5a4d45f3…` and API `snapshot-api@sha256:3b2585a3…`, the digests on dev (generation 37); `main` at `8b13251a`. PRs #237 and #238, released with #239: code blocks keep their lines, the model no longer draws charts out of text, long tables are shown whole, and an answer that is cut off says so. Ten test questions showed that the no-drawing instruction doesn't slow answers. Checked signed in on live with nine saved chats; no errors logged. Known: the model sometimes takes long to start answering, and an answer is cut off after 150 seconds. Way back: route to generation 128 (`ocean-v1-beta-serving-sheets-0807624`). |
| My data: choosing the Excel sheet | Since Dec 26 (generation 128, revision `ocean-v1-beta-serving-sheets-0807624`): frontend `frontend@sha256:c653f970…` and API `snapshot-api@sha256:e6735a24…`, the digests on dev (generation 35); `main` at `4731e206`. PR #235, released with #236: where an Excel file has several filled sheets, the person picks the one to read; one workbook can hold both eDNA tables. Checked signed in with invented files, since deleted: eDNA on dev and live, CTD and replacing a file on dev; no errors logged. Not tried: a workbook saved by Excel itself. Way back: route to generation 127 (`ocean-v1-beta-serving-lesstext-64542a3`), which leaves datasets that need a chosen sheet out of the pages and keeps their files. |
| Shorter helper text | Since Dec 26 (generation 127, revision `ocean-v1-beta-serving-lesstext-64542a3`): frontend `frontend@sha256:8532ad70…`, API unchanged `snapshot-api@sha256:a97b8361…`, the digests on dev (generation 34); `main` at `b8f4ac36`. PR #233, released with #234: texts that repeat a heading or what the page shows are removed or shortened, EN/JA. Checked signed in on dev and live in English; Japanese not looked at there. Way back: route to generation 126 (`ocean-v1-beta-serving-columns-8104b0f`). |
| My data: choosing columns by hand | Since Dec 26 (generation 126, revision `ocean-v1-beta-serving-columns-8104b0f`): frontend `frontend@sha256:ea00c9f5…` and API `snapshot-api@sha256:a97b8361…`, the digests on dev (generation 33); `main` at `d2aa71fb`. PRs #230 and #231, released with #232: where OCEAN misses or misreads a column, the person picks the right one. Checked signed in on dev and live with invented files, since deleted; no errors logged. Not tried: chosen columns with satellite temperature or in Ask OCEAN, real files. Way back: route to generation 125 (`ocean-v1-beta-serving-excel-0252421`). |
| My data: Excel files | Since Dec 26 (generation 125, revision `ocean-v1-beta-serving-excel-0252421`): frontend `frontend@sha256:4874a3c9…` and API `snapshot-api@sha256:849fa8b3…`, the digests on dev (generation 31); `main` at `093b9696`. PRs #226, #227 and #228, released with #229: `.xlsx` uploads, files up to the full 10 MB (Next.js had cut them at about 7.5 MB), and an answer check for own CTD data. Way back: route to generation 124 (`ocean-v1-beta-serving-ctd-496c6ba`), which leaves Excel datasets out of the pages and keeps their files; a chat question about an Excel CTD dataset can fail there. |
| My data: CTD, charts, satellite temperature | Since Dec 25 (generation 124, revision `ocean-v1-beta-serving-ctd-496c6ba`): frontend `frontend@sha256:60559980…` and API `snapshot-api@sha256:ca683030…`, the digests on dev; `main` at `8098702b`. PRs #214, #215, #219, #223 and #224, released with #225: own CTD uploads, pages for OCEAN's CTD stations with one's own beside them, own CTD data and charts in Ask OCEAN, stricter file checks. (Generations 122 and 123, Dec 24, brought sequence variants added up, satellite temperature, own sites on the map and replacing files.) No migration. Checked signed in on live with invented files, since deleted: uploads, charts, species, site, comparison and CTD station pages, satellite lookup (6 of 6 samples), no errors logged. Not tried: Ask OCEAN on live, real files. **Rollback:** not by routing to an older revision once someone has saved a CTD dataset, because an API before this release mishandles it. Use generation 123's frontend `sha256:f106c1e18baff39df8736c615e9bbcb50453dd439d1c57d10a642583782385a0` with API `sha256:fce0f98e9c5c0bf58ccf7b96515d5825cea89751bfd27551a1c6aa458c88c86e` (branch `ops/live-ctd-fallback`): it ignores CTD datasets and keeps them, and refuses to save a chat that holds a chart of own data. Only unit-tested, never started on Cloud Run. |
| My data: first release | Since Dec 23 (generation 121, revision `ocean-v1-beta-serving-mydata2-94facef`): frontend `frontend@sha256:cb04606b…` and API `snapshot-api@sha256:b0d4389d…`, the digests on dev, built from `94facef`; `main` at `7ac9e39`. PRs #198–#204, released with #205: private eDNA uploads, used on the species, site and comparison pages and, when the owner of a dataset allows it, in Ask OCEAN. Database change `0024` (two new tables) run by the owner after a fresh backup; the owner checked the site signed in. No real eDNA file tried. **Rollback:** generation 119 and earlier can't start on `0024`. Use generation 119's frontend `sha256:a5e9750416851955c697219be06cec924aa3932e4f16455ae11679410e1af994` with API `sha256:aed3c68b9eba403f4b59a2887293dceace299d74d992ab257916ab399a3fc2e0` (branch `ops/live-0024-fallback`, `388c3b4`; started on dev without visitors). |
| Compare two sites or two taxa | Since Dec 23 (generation 119, revision `ocean-v1-beta-serving-compare-0da64cd`): frontend `frontend@sha256:a5e97504…` (build `e3450803`) and API `snapshot-api@sha256:554b9f0a…` (build `49a9296c`), the digests on dev; `main` at `827b55e`. PR #195: a Context Catalog page (`?view=catalogue&compare=sites` or `compare=taxa`, with `a` and `b`) that compares shares of samples, with sample counts and warnings for few samples, different seasons or separate periods; EN/JA. Site pages list every taxon (limit 400 to 2,000; Bise has 576). No migration; same assistant data `36eb2025…`. Evaluation job uses the new API image (image only; no run started). Checked signed out: `/login` EN/JA 200, `/v1/runtime` and the eDNA API 401, `beta.` 301, HSTS header, no errors logged. The page was viewed locally with the real data; not checked signed in on dev or live. Rollback (both images together): `./scripts/gcloud_beta.sh run services update-traffic ocean-v1-beta-serving --to-revisions=ocean-v1-beta-serving-hsts-fe2be46=100 --region asia-northeast1 --project ocean-v1-beta-20261101`, and point the evaluation job back at `snapshot-api@sha256:fcce2dac…` |
| HTTPS-only header (HSTS) | Since Dec 23 (generation 118, revision `ocean-v1-beta-serving-hsts-fe2be46`): frontend `frontend@sha256:49509843…` (build `8b6d987a`), the digest on dev; API unchanged `fcce2dac…`; `main` at `3c2a6b9`. PR #192: every response from the site sends `Strict-Transport-Security: max-age=86400` (exact host only, no preload; the load balancer's own `beta.`/`www.` redirects don't carry it). Next: raise the one-day value once live has run cleanly. Checked signed out: header on pages, redirects, 401s and static files; `legacy.` unaffected; clean start. Signed-in pages not checked. Rollback: `./scripts/gcloud_beta.sh run services update-traffic ocean-v1-beta-serving --to-revisions=ocean-v1-beta-serving-review-4444bce=100 --region asia-northeast1 --project ocean-v1-beta-20261101` |
| Data shown as internally reviewed | Since Dec 23 (generation 117, revision `ocean-v1-beta-serving-review-4444bce`): frontend `frontend@sha256:d153427d…` (build `ff1c30dd`) and API `snapshot-api@sha256:fcce2dac…` (build `386ae84c`), the digests on dev; `main` at `efbad36`. PR #189: the four current collections show "Internally reviewed" and the ANEMONE source records match (owner decision); new collections start as "Not reviewed"; AI-answer notes unchanged. No migration; same assistant data `36eb2025…`. Evaluation job `ocean-v1-beta-evaluation` uses the new API image (image only; no run started). Checked signed out: `/login` EN/JA 200, `/v1/runtime` 401, stale sign-in callback 302, `beta.`/`www.` 301, clean API start. The new labels were viewed locally with the real catalogue data; signed-in pages not checked on dev or live. Rollback (both images together): `./scripts/gcloud_beta.sh run services update-traffic ocean-v1-beta-serving --to-revisions=ocean-v1-beta-serving-auth-2c8d4e9=100 --region asia-northeast1 --project ocean-v1-beta-20261101`, and point the evaluation job back at `snapshot-api@sha256:50a03246…` |
| Sign-in callback fix, packager-copied data | Since Dec 23 (generation 116, revision `ocean-v1-beta-serving-auth-2c8d4e9`): frontend `frontend@sha256:6cb58b7c…` (build `5d9a1391`) and API `snapshot-api@sha256:50a03246…` (build `9fad14cb`), the digests on dev since Dec 17; `main` at `74dd39e`. PR #186: a failed or repeated sign-in callback redirects to `/login?error=…` instead of returning 503. PR #185: the assistant data in the image was copied in by the packager (`--data`) instead of kept from the base image; same data version `36eb2025…`. No migration. Evaluation job `ocean-v1-beta-evaluation` uses the new API image (image only; no run started). Checked signed out: stale callback 302 to `/login?error=Configuration` with the "Sign-in didn't work" message (503 just before the release), `/login` EN/JA 200, `/v1/runtime` 401, `beta.`/`www.` 301, no console errors; signed-in pages not checked on live. Rollback (both images together): `./scripts/gcloud_beta.sh run services update-traffic ocean-v1-beta-serving --to-revisions=ocean-v1-beta-serving-chats-0707f8c=100 --region asia-northeast1 --project ocean-v1-beta-20261101`, and point the evaluation job back at `snapshot-api@sha256:4658482e…` |
| Catalogue listing fix, saved-chat versions | Since Dec 17 (generation 115, revision `ocean-v1-beta-serving-chats-0707f8c`): API `snapshot-api@sha256:4658482e…` (build `ec8b38a3`) and frontend `frontend@sha256:59485416…` (build `602af44f`), both built from `dev` at `0707f8c` and checked on dev first; `main` at `c576d27` has the same image files. PR #177: collections are listed by an access check without reading data, so the first catalogue load on a new instance no longer times out (dev, fresh instance: 0.40 s; live before: 12–14 s); a collection whose files fail verification is listed and fails only when opened (owner decision); the first eDNA dataset page per instance still decodes the data (~12 s). PR #179: saved chats carry a server version (hash of the stored copy, no migration); a save based on an older copy is refused and the page keeps its own copy as a new chat "(this device)" / "(この端末)". API and frontend must stay together: an older API refuses the new `base` field. Evaluation job `ocean-v1-beta-evaluation` now uses the new API image (image only; no run started). Checked: on dev signed in (question, chat save 200, catalogue summary 0.40 s); on live signed out (`/login` EN/JA 200, `/v1/runtime` 401, `beta.`/`www.` 301, no console errors, no 5xx or errors in the revision's logs). Rollback (both images together): `./scripts/gcloud_beta.sh run services update-traffic ocean-v1-beta-serving --to-revisions=ocean-v1-beta-serving-semver-78f7054=100 --region asia-northeast1 --project ocean-v1-beta-20261101`, and point the evaluation job back at `snapshot-api@sha256:d3ba4702…` |
| Frontend semver fix | Since Dec 17 (generation 114, revision `ocean-v1-beta-serving-semver-78f7054`): frontend `frontend@sha256:6c38ea9a…` (build `7e10a90f`, built from `dev` at `78f7054`; `main` at `7a47601` has the same frontend source), the digest checked on dev first. semver 7.8.6 in both lockfiles (GHSA-rfgr-cjwv-66j6, PR #173); the release also brings the dev-site host allow-lists from PRs #169/#170, which still let this service serve only `oceaninfobio.com` and `beta.`. API unchanged `snapshot-api@sha256:d3ba4702…`, so the evaluation job needs no change. Only the frontend image and revision name changed. Checked signed out: `/login` (EN, JA) 200, `/v1/runtime` 401, `beta.` and `www.` 301 to the apex, no console errors, no 5xx or errors in the revision's logs; signed-in pages not checked. Rollback: `./scripts/gcloud_beta.sh run services update-traffic ocean-v1-beta-serving --to-revisions=ocean-v1-beta-serving-edna-53c769f=100 --region asia-northeast1 --project ocean-v1-beta-20261101` |
| eDNA pages, answer charts, release notes | Since Dec 4 (generation 113, revision `ocean-v1-beta-serving-edna-53c769f`, built from `main` at `53c769f` (PR #164): API `snapshot-api@sha256:d3ba4702…` (build `23e54dc8`), frontend `frontend@sha256:2045acd3…` (build `5c64f6d2`); both images changed in one revision so the new frontend never meets the old API, which refuses saved answers with charts). Context Catalog gains eDNA site and taxon pages (scientific names only, with an EN/JA note that common names are not listed yet); chat answers show up to three charts or maps built on the server from tool results, saved with the chat; the About page lists data release notes from `catalogue_sources/data_releases.json` (`python -m assistant.build_data … --released YYYY-MM-DD` adds one per data delivery). No model or prompt change, so no evaluation run. The evaluation job `ocean-v1-beta-evaluation` was pointed at the new API image on Dec 4 (only the image changed; no run started; latest execution still `zbk4h`). The first API build (`35b09249`) failed: since the domain move the packager expected the new address inside the old base image; fixed in PR #165 (the image's runtime files are the same either way). Only the revision name and the two images changed. Checked after deploy, signed in: sites, site, taxon and taxa pages, About release notes, a chat answer with its year chart saved to the account (200), no console errors, no 5xx in the revision's logs. Rollback: `./scripts/gcloud_beta.sh run services update-traffic ocean-v1-beta-serving --to-revisions=ocean-v1-beta-serving-uiaudit-14edba4=100 --region asia-northeast1 --project ocean-v1-beta-20261101` (chats saved with charts keep loading there; the old frontend does not draw the charts and drops them if it saves that chat again) |
| UI audit fixes | Since Dec 3 (generation 112, revision `ocean-v1-beta-serving-uiaudit-14edba4`, frontend `frontend@sha256:6fc00d3e…` built from `main` at `14edba4`, build `fbc27812`; API unchanged `snapshot-api@sha256:6f112cf3…`): the fixes from the [UI audit](../../UI_AUDIT_2026-12-03.md) (PR #162) — sign-in page scrolls, explains refused and failed sign-ins and follows the browser language; failure states say what to do, with Try again for failed answers and catalogue loads; answer formatting fixes; contrast, focus, tap-target and screen-reader fixes; Refresh access moved to the account dialog. Only the frontend image and revision name changed. Checked after deploy: `/login` (EN, JA, refused-account message) 200, Google sign-in completes, Home, Context Catalog and `/admin` load signed in, no console errors. Rollback: `./scripts/gcloud_beta.sh run services update-traffic ocean-v1-beta-serving --to-revisions=ocean-v1-beta-serving-apex2-d13e5b0=100 --region asia-northeast1 --project ocean-v1-beta-20261101` |
| Home and landing | Public landing page at `/login` (EN/JA); signed-in users open on Home (generation 86, revision `ocean-v1-beta-serving-home-adc63f1`) — [record](../../assistant/assistant-followups-20261202.json) |
| Ask OCEAN | **Chat assistant** (since Dec 2, serving generation 84; usage logged from generation 85): answers from ANEMONE eDNA, MUR satellite SST and CTD through read-only tools, with sources and limits — [record](../../assistant/assistant-live-20261202.json) |
| API | Slim API (since generation 87): sign-in, catalogue, chat and saved chats; the old research backend is removed from the code and image. Current image `snapshot-api@sha256:6f112cf3…` with frontend `frontend@sha256:6fc00d3e…` since generation 112 (UI audit fixes; before that `frontend@sha256:0bfe9749…`, generation 111, revision `ocean-v1-beta-serving-apex2-d13e5b0`, Dec 3: same images as generation 109 with `V1_PUBLIC_ORIGIN`, `AUTH_URL` and the frontend startup probe's `Host`/`X-Forwarded-Host` set to `oceaninfobio.com`; generation 110 changed only the first two and failed its startup probe. Rollback: generation 109 together with the step 1 URL map and the old DNS records, see the runbook. Before that: generation 109, revision `ocean-v1-beta-serving-v100-d13e5b0`, Dec 3; `v1.0.0` code, which also accepts `https://oceaninfobio.com` as the configured address; rollback: generation 108). Generation 108 (`snapshot-api@sha256:f3773444…`, revision `ocean-v1-beta-serving-deps-74e9f6a`): same code as generation 107 with certifi 2026.11.20, pyasn1 0.6.5 and opentelemetry-api 1.45.3 (Dependabot critical, high and medium advisories). API images are overlays on an older base, so the packager now installs any locked package whose version changed since the base (hash-pinned, `--no-deps`, then `pip check`) and the build proves the installed versions. Adding or removing a package still needs a new base image. The evaluation job uses this image; its run on it (execution `zbk4h`): answer correct 100%, tools and arguments 100%, numbers grounded 99%, declined 31/32, consistent 100%, p50 9.9 s, p95 30 s (slower than the previous run's 8.0 s / 23 s; the patched packages are not on the answer path, so this is most likely model-call variance). Rollback: generation 107 `ocean-v1-beta-serving-eta-c0b79e5` |
| Saved chats | Kept per account since Dec 2 (generation 90, revision `ocean-v1-beta-serving-savedui-25cac5e`, frontend `frontend@sha256:c9b5429b…`): table `assistant_chat` (migration `20261202_0022`, applied by the `ocean-v1-beta-db-migrate` job, now on `operator@sha256:353745f6…`); the browser keeps a copy and works offline. Up to 200 chats per account. Rollback: generation 88 revision `ocean-v1-beta-serving-chats-6e4b715` (that API accepts only the old migration head, so roll back to generation 89 `ocean-v1-beta-serving-saved-25cac5e` for the API) |
| Context Catalog | Provenance tab shows a plain-language source card since Dec 2 (generation 92, revision `ocean-v1-beta-serving-provui-5e04770`, frontend `frontend@sha256:5eb9c288…`): who made it, original source, how OCEAN got it, licence, citation, processing, limits, plus file counts, sizes, set checksums and downloadable file lists. Facts come from the reviewed register `catalogue_sources/` (built by `scripts/build_source_register.py`); unknown facts show "Not recorded". Licences, the ANEMONE citation and the CTD and metagenome creators are not yet recorded, and no entry is reviewed yet. Rollback: generation 90 `ocean-v1-beta-serving-savedui-25cac5e`; for the chat links below, roll back to generation 92 `ocean-v1-beta-serving-provui-5e04770` |
| Chat source links | Since Dec 2 (generation 95, revision `ocean-v1-beta-serving-linksfix-169e62a`, frontend `frontend@sha256:078e3fae…`): each source under a chat answer has "About this source", opening its source record at `/?view=catalogue&source=<id>`. Records for the assistant's own data (`ctd-stations`, `mur-sst-erddap`) link to the related catalogue records, and show the assistant's data version (SHA-256 of the 7 data files it reads, live `36eb2025…`). The chat's data and the catalogue's are separate copies processed differently, so links go to source records, not catalogue datasets. Saved chats keep the record id |
| Combined Context Catalog | Since Dec 2 (generation 99, revision `ocean-v1-beta-serving-stored-483664e`; frontend from generation 97 `frontend@sha256:b550f51b…`; API since generation 99, `snapshot-api@sha256:e801ba7b…`): the catalogue opens on one overview of all four sealed collections — totals, a collection timeline by month, a real map (Leaflet over GSI pale tiles: eDNA sites, the SST area, Onagawa Bay marked approximate because the CTD file has no coordinates), filter chips, search, and one list grouped by source and ANEMONE project (eDNA datasets named by sequencing run). Each dataset has a plain page (`?view=catalogue&dataset=<id>&snapshot=<id>`) with records per month, a map, its tables and its source record; the raw tree stays at `?view=catalogue&tree=1`. Data comes from `POST /catalogue/summary`, answered from `catalogue_sources/catalogue_summary.json` shipped in the API image (cut to the collections each user can see; about 4 s, mostly the access check). Refresh it with `scripts/save_catalogue_summary.py` after sealing new collections; until then a collection missing from the file falls back to a background build from ordinary catalogue calls (about 4–5 minutes after each API restart; the page shows "Reading every collection…" meanwhile), cached per access revision and snapshot set. The service gives the API CPU only during requests (`cpuIdle`), so each poll waits up to 11 s to keep the build running; with nobody waiting it pauses. Map tiles load from `cyberjapandata.gsi.go.jp` (CSP `img-src`), so viewers' browsers contact GSI. Rollback: generation 98 `ocean-v1-beta-serving-catalogwait-d969cf6` (live build only), or 95 `ocean-v1-beta-serving-linksfix-169e62a` |
| People & access (admin) | Live since Dec 3 (generation 103, revision `ocean-v1-beta-serving-lastlogin-44d4459`; API `snapshot-api@sha256:0fd73398…`, frontend `frontend@sha256:15a2964d…`; migration `20261203_0023` applied by the `ocean-v1-beta-db-migrate` job, now on `operator@sha256:12b672b8…`, revision `5c3de7c`). At `/admin`, administrators invite a Google address with a role and 7/14/30-day expiry (no email is sent; the page gives a message to copy), change roles, suspend/reactivate, withdraw or renew invitations, and see recent activity. The first sign-in of an invited address creates its account. Nobody can remove their own admin access or leave OCEAN without an active administrator; every change is written to `audit_event`. The serving role has SELECT/INSERT/UPDATE on `app_user` and `user_invitation` and SELECT/INSERT on `audit_event` (no DELETE). Sign-in records `last_login_at` (at most every 15 minutes) and fills a missing display name from Google. Rollback: the generation 99 API refuses head 0023, so keep this API and roll back only the frontend if needed |
| System evaluation (admin) | Live since Dec 3; runs in the cloud since generation 106 (revision `ocean-v1-beta-serving-evalgcs-202afbe`, which adds only `OCEAN_EVALUATION_RESULTS=gs://ocean-v1-beta-20261101-evaluation/system/system_evaluation.json`; images from generation 105: API `snapshot-api@sha256:4a6830f9…`, frontend `frontend@sha256:3804d7c5…`). `/admin#evaluation` shows the latest run of `python -m evaluation.system.run`: 208 EN/JA questions (questions v2) whose answers are computed straight from the assistant's data tables, asked to the real assistant. 132 core questions (one lookup) and 76 hard ones (two-place and two-year comparisons, two-step lookups, follow-up turns in one conversation, depth/variable-filtered CTD, daily SST coverage, misleading premises); the page breaks results down by difficulty. Deterministic retrieval and answer metrics with 95% Wilson/bootstrap intervals; AI-judged scores secondary. Run of Dec 3 (code `b6e05cc`, gemini-3.8-flash, 11 min): answer correct 176/176 (core and hard), values retrieved 99%, numbers grounded 99.3% (31 self-computed totals), declined 32/32 unanswerable or misleading, consistent 20/20, median 9.5 s, p95 64 s, about 1.9 M input tokens. Even the hard set is at the ceiling: differences between versions will show first in grounding, latency and tokens. Refusals are now detected in the answer's opening paragraph only. Cloud job `ocean-v1-beta-evaluation` (own service account: Vertex AI plus the results bucket only; grants in `deploy/gcp-v1/EVALUATION_JOB_PLAN.md`, applied Dec 3) runs on request with `./scripts/gcloud_beta.sh run jobs execute ocean-v1-beta-evaluation --project ocean-v1-beta-20261101 --region asia-northeast1`; first cloud run (execution `l5llm`, 6 min): answer correct 176/176, declined 31/32 (the miss, "does not track catch statistics", is a correct refusal the check now recognises in code; the job picks the fix up with the next image), p50 7.5 s, p95 17 s. Second cloud run on the generation 107 image (execution `hdb89`): answer correct 100%, lookup start times recorded for 207 of 208 answers, p50 8.0 s, p95 23 s, declined 29/32 (the AI judge rates all three misses as correct refusals; their phrasings are added in code for the next image). After an API release, point the job at the new image (`run jobs update --image`). Unscheduled by owner decision (Dec 3). Rollback: generation 105 `ocean-v1-beta-serving-evalhard-202afbe` (page reads the image's results file) |
| Chat answer-time estimate | Live since Dec 3 (generation 107, revision `ocean-v1-beta-serving-eta-c0b79e5`; API `snapshot-api@sha256:7fed1e9c…`, frontend `frontend@sha256:01f81ae1…`). While an answer is prepared the chat shows "about N s left", then "almost done", then "taking longer than usual". The chat stream sends an `estimate` event first and again as each data lookup starts. The estimate comes from the latest system evaluation run (`assistant/timing.py`: median and 90th percentile per language, by lookups made, at least 5 answers per cell). It refreshes whenever a new evaluation run lands, so no separate timing experiment is needed. Difficulty level was not used: it did not predict answer time (core median 7.7 s, hard 6.9 s), while lookups made did (5 s for one, 12 s for four or more). Runs from this image on record when each lookup starts (`tool_seconds`); the current cloud run predates that, so lookups are taken as evenly spaced. The evaluation job now uses the API image above. Rollback: generation 106 `ocean-v1-beta-serving-evalgcs-202afbe` |
| Old research infrastructure | Deleted Dec 2: research controller service, `ocean-v1-beta-research` queue, b4 sweep job, the two research alerts and 17 one-off research/diagnostic jobs. Kept: database jobs, enrollment job, SQL backup alert, service accounts, secrets and all database tables. Dec 3 cleanup: deleted the b3 worker VM and disk, the controller, supervisor and task-invoker service accounts (and their grants), roles `oceanBetaResearchTaskProducer` and `oceanBetaControllerCredential`, and the controller and supervisor database secrets. The database login `ocean_v1_research_controller` was removed the same day: the operator revoked its grants in Cloud SQL Studio ([script and lesson](../../../deploy/gcp-v1/sql/drop-research-controller-login.sql)) and the CLI deleted the login; the instance now has `postgres`, `ocean_v1_migrator` and `ocean_v1_serving`. Later the same day: serving revisions pruned to generations 105–111 (6 revisions), the one-time setup jobs (`db-bootstrap`, `db-finalize`, `db-normalize-owner`, `db-qualify`, `db-readback`, `enrollment-first-account`) and the empty secrets `termination-seed` and `verifier-database` deleted, and Artifact Registry pruned from 95 to 17 images: those used by the kept revisions and jobs, and the build bases pinned under `deploy/gcp/beta/` (overlay builds need them). No automatic cleanup policy, because an age rule would delete those pinned bases; prune by the same rule by hand |
| Other projects | Dec 3: the COP17 demo (`demo.oceaninfobio.com`, its service, 11 jobs, 4 secrets, 2 service accounts and database `ocean-cop17-postgres`) is retired; its database is archived as `gs://data-infra-infobio-ocean-cop17/final-export/ocean_cop17-20261203.sql.gz` (complete dump, 34 tables) and the bucket is kept. The C23 test project `ocean-v1-c23-20261024` is shut down (restorable until early January 2027). Later on Dec 3: the Onagawa prototype is retired (service, database `onagawa-postgres` archived as `gs://data-infra-infobio-prototype-data/final-export/onagawa_rag-20261203.sql.gz`, 16 tables, then deleted; its accounts, secrets and image repository deleted). Legacy service `ocean-platform`: the 18 tag URLs of old versions (which predated `LEGACY_LLM_FEATURES=off`) are removed; the old revisions remain untagged. Legacy jobs other than `ocean-migrate` are deleted, Vertex AI User is removed from the legacy service accounts, and the default compute account no longer has Editor. The 8 unused COP17 build images are deleted |

## December 3 — Research-path milestones and known issues retired

The research path these items tracked was removed on Dec 2, so STATUS.md now
lists the current open items instead (see also the
[repository audit](../../REPOSITORY_AUDIT_2026-12-03.md)). START_HERE.md and
[beta/USABLE_BETA_PLAN.md](beta/USABLE_BETA_PLAN.md) were rewritten for the
chat-assistant beta the same day. The removed STATUS.md text, unchanged:

### Milestones (as last recorded)

| Milestone | State |
|---|---|
| B0 resume/preflight | Done (Nov 14) |
| B1 usable Research path | Accepted (Nov 16): real cited CTD answer, reload, recovery checks |
| B2 data and catalogue | Mostly done; live withdrawal check on a disposable source open |
| B3 production experiments | Private worker lifecycle passed; signed-in experiment journey open |
| B4 durable operations | Alerts live; unattended delivery, hosted restore and worker recovery open |
| B5 acceptance and release | Not started |

### Known issues (as last recorded)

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

## November 27 — Readable-answers image on controller and serving API

The research controller (generation 11, updated with the operator's
credential at the user's request) and then the serving API container
(generation 79, scoped deployer) moved to the verified readable-answers image
`snapshot-api@sha256:d47032d2…`; each update was validated first and read
back with only the image and revision changed. The dispatch guard accepts
exactly this pair. Re-preparing the old MUR answer returns the existing
answer, so the MUR question was asked again; its exploration `d3af5ed0…` is
queued and waits for a manual dispatch.
[Deployment record](beta/answers-20261127/answers-live.json).

## November 27 — Support contact live

Serving generation 78 (`ocean-v1-beta-serving-readable-3e35423`) changes only
the frontend image, built from `3e35423`: "Report a problem" in the app menu
opens an email to the beta support address, which About also lists.
Separately, a verified readable-answers API candidate
(`snapshot-api@sha256:d47032d2…`) awaits the research controller update.
[Frontend deployment receipt](beta/ui-20261127/frontend-support-live.json) ·
[API candidate](beta/answers-20261127/answers-api-candidate.json).

## November 27 — Unfinished sections hidden and wait notice live

Serving generation 77 (`ocean-v1-beta-serving-readable-062fa7a`) changes only
the frontend image, built from `062fa7a`. Tools, Administration and Feedback
are hidden unless ready, the Experiments tab appears only with a configured
experiment service, and items queued for 90 s explain that they are saved and
waiting. An earlier build from `96edce4` was not deployed because its hosted
clean-checkout typecheck failed on a test declaration.
[Frontend deployment receipt](beta/ui-20261127/frontend-wait-live.json).

## November 27 — Readable Research and catalogue UI live

Serving generation 76 (`ocean-v1-beta-serving-readable-b7e5623`) changes only
the frontend image, built from `b7e5623`. Focus and tab switches no longer
reload the app, so first clicks and the catalogue's first load work. Research
opens on a welcome screen, lists conversations before showing the question box,
and shows the selected exploration's answer in the chat with limitations and
technical details collapsed. The catalogue uses collection cards, readable
names and a "More filters" panel. Signed-in live checks passed. The readable
answer templates in `research_synthesis.py` are committed but not live: they
run in the research controller, which the CLI identity cannot update. The
dispatch guard accepts generation 76 through its receipt.
[Frontend deployment receipt](beta/ui-20261127/frontend-readable-live.json).

## November 26 — Counts-only Research outbox observer prepared

The outbox observer reports aged pending and sent work, missing current
outboxes, and inconsistent timestamps for active explorations and answers.
A disposable PostgreSQL fixture verified both outboxes, lease filtering,
and rejection of a writable transaction. Cloud Run accepted the validation-only
request, and the focused hosted workflow passed. The live check remains open.
[Candidate receipt](beta/b4-20261126/outbox-health-candidate.json).

## November 26 — Beta operational alerts live

The university inbox received the synthetic Cloud Monitoring alert. The beta
now has active policies for the Tokyo Research queue backlog, private Research
delivery failures, and failed or skipped automated SQL backups. The synthetic
policy is disabled. Serving generation 75 and controller generation 10 remain
active, with the Research queue paused and empty and the Scheduler job paused.
The isolated restore, live exhausted-task recovery, integrated worker recovery,
and final release gates remain open.
[Monitoring receipt](beta/b4-20261126/monitoring-live.json).

## November 26 — Live evidence exports verified

The signed-in beta reopened the scheduled Research trial's saved answer and
`c13.inventory` citation on serving generation 75. The downloaded CSV and JSON
reopened from disk and matched the single retained result row and the original
snapshot. Live withdrawal on a separately scoped disposable source remains
open. The B4 delivery diagnostic passed focused and native PostgreSQL checks.
The three alert policies are prepared for the approved operator inbox. Cloud
activation and delivery verification require the operator credential.
[Browser export receipt](beta/b2-20261116/evidence-export-live-20261126.json).

## November 26 — Mockup navigation and IBM Plex live

Research, Context Catalog and Tools appear once in the header. The Research
rail holds investigations and conversations, while the catalogue has its own
directory. Settings and support are in the application menu. The beta serves
IBM Plex Sans, Sans JP and Mono and their license notices from its own host.
Both hosted v1 frontend jobs passed. Desktop, keyboard and 390-pixel layout
checks used a local fixture. Live checks covered login and font delivery.
Serving generation 75 updated the frontend, with the B2 API and controller
configuration verified against their accepted receipts.
[Frontend deployment receipt](beta/ui-20261126/frontend-plex-live.json).

## November 24 — Beta UI spacing update live

The signed-in beta uses aligned Research and catalogue gutters, square
cards, padded Workspace panels and one header with the sign-out control.
The saved Research answer and citation reopened on serving generation 74.
The 390-pixel layout fit without horizontal overflow. B4 operations remain
open, with scheduled delivery paused.
[Frontend deployment receipt](beta/b4-20261124/frontend-layout-live.json).

## November 24 — B4 scheduled Research recovery trial passed

Two scheduled callbacks recovered a queued exploration and answer without a
manual task run. The signed-in beta reopened the cited one-dataset result
after restoring the B2 API at generation 73. The Scheduler job is paused and
the queue is paused and empty. Alert delivery, isolated hosted restore,
integrated worker recovery and sustained delivery remain open.
[Live scheduled recovery receipt](beta/b4-20261124/research-sweep-live.json).

## November 24 — B4 scheduled recovery candidate

The bounded Research trial can now leave the saved exploration and answer in
their durable outboxes for the private recovery sweep. Disposable tests recover
both lost enqueue acknowledgements and repeat both deliveries using the same
identities. The Research chat card now reports exploration completion without
asserting the separate answer status. The Tokyo API and frontend candidate
images passed offline checks. The focused hosted job and both v1 frontend
jobs passed. Cloud Run accepted the validation-only API
request and preserved the live generation 71 configuration. The existing beta
queue is paused and empty. The current readback found seven successful
automated SQL backups and zero Monitoring alert policies or channels.
[Candidate receipt](beta/b4-20261124/research-sweep-candidate.json).
[B4 acceptance and live gates](beta/b4-20261124/OPERATIONS_ACCEPTANCE.md).

## November 24 — Bounded automatic Research trial passed

The signed-in beta delivered one Research exploration and its answer through
Cloud Tasks. The answer counted one dataset in the selected SST context and
reopened with its citation link after the previous B2 API was restored. The
queue is paused and empty, with zero Scheduler jobs. Unattended recovery and
full beta acceptance remain open.
[Live receipt](beta/b4-20261124/research-trial-live.json).
[Deployment handoff](handoffs/BETA_DEPLOYMENT.md#november-24--bounded-automatic-research-trial-passed).

## November 24 — A fresh beta Research answer completed

The signed-in beta completed a new regional SST lookup on B2 and reopened its
cited answer after reload. Retained evidence identified MUR final version 04.1.
The compound prompt needed an exact-lookup clarification, and the first
catalogue read timed out before a successful retry. Two Vertex invocations
were observed. The queue remains paused following manual delivery. Unattended
answering and full release remain open. See the
[live question receipt](beta/b2-20261116/first-sst-question-20261124.json).

## November 24 — B3 access preparation and June fish question

The B3 ledger grant plan and prefix-scoped storage policy passed local
qualification. Live SQL and storage activation remain open. The current eDNA
catalogue is available for raw inventory. A June-by-year Research comparison
needs a reviewed environmental cohort, consistent protocol and complete
aggregation before the beta can answer it with citations. See the
[beta completion plan](beta/BETA_COMPLETION_PLAN.md#june-fish-comparison-in-research).

## November 23 — B3 serving candidate built

The beta Research host can now be configured to show retained experiment
history and validated downloads. Signed-in synthetic HTTP checks verified
discovery and denied proposal changes, approval and launch. The Tokyo
candidate image passed an offline source and import proof, and the focused
GitHub workflow passed against the same runtime files. The live beta is
still serving B2. B3 activation needs the live ledger credential, narrowly
scoped output access, pinned worker and publication material, and a real
signed-in download. See the [deployment handoff](handoffs/BETA_DEPLOYMENT.md).

## November 23 — Read-only ledger for experiment downloads

C25 can use an independent PostgreSQL login for execution history and released
artifact metadata. The v1 serving composition requires that login before it
mounts the projection. The local role checks reject controller credentials and
extra application data grants. The deployed beta still needs explicit Research
host wiring, the live ledger login and verification of scoped GCS access.
See the [deployment handoff](handoffs/BETA_DEPLOYMENT.md).

## November 23 — Private Tokyo retained lifecycle passed

Source `286a508` passed an actual synthetic C22 experiment on the existing
private Tokyo worker. The run consumed one start, published its validated
output, recorded one signed physical termination proof and released the
reservation. The same-boot private transport and isolation checks passed.
The full C23 network gate and the signed-in beta storage and download journey
remain open. See the [deployment handoff](handoffs/BETA_DEPLOYMENT.md).

## November 23 — Durable experiment worker drain

B3 records the private worker's drain in its SQLite journal. A restarted
supervisor observes the same state. A resume requires the current drain
generation and an idle worker lock. Reconciliation of independently recorded
proofs still runs while drained. The physical Tokyo trial, runtime storage
permissions and signed-in publish and download remain open.
See the [remaining release sequence](beta/BETA_COMPLETION_PLAN.md#remaining-release-sequence).

## November 23 — Private experiment supervisor polling and drain

B3 has a single-job worker poll over the retained C23 ledger. It reconciles
committed proofs while draining, reopens current owner inputs for exact pending
work, and serializes staging, execution and cleanup. Unresolved prior work holds
the worker. The private acceptance harness uses this poll, with actual hosted
execution, cancellation and restart still gated. See the
[deployment handoff](handoffs/BETA_DEPLOYMENT.md).

## November 23 — Refreshed worker verified on the private Tokyo VM

B3 installed and verified source `3ef11f9` on the existing isolated Tokyo
worker. The exact source, protected imports, retained image and runtime passed.
The fresh boot had an empty worker cgroup. The VM stayed private and was stopped
after verification. The same-boot connectivity control, physical trial on the
new source, and signed-in publish and download remain open.
See the [deployment handoff](handoffs/BETA_DEPLOYMENT.md).

## November 23 — Restart recovery for committed termination proofs

B3 can recover a held execution slot after a lost proof or release response.
The private worker poll revalidates the committed signature, closed fence and
journal result against its exact source policy before releasing capacity. It
can perform this cleanup with launches paused and the owner suspended. A
closed row without the matching proof remains held. Hosted runtime access,
the supervisor and the signed-in experiment journey still need verification.
See the [deployment handoff](handoffs/BETA_DEPLOYMENT.md).

## November 23 — Generation-checked downloads and Tokyo transport probe

The download path checks the current Cloud Storage generation on every chunk
and downloads the bytes again when the generation changes. One operator
probe in Tokyo transferred the 8 MiB synthetic output once across 33
generation checks and verified its exact hash. The temporary live object
was removed. Runtime identity access and signed-in hosted application testing
remain open. See the [deployment handoff](handoffs/BETA_DEPLOYMENT.md).

## November 23 — Retained experiment output downloads

B3 now has an explicit private output writer and a C25 reader for validated
files. The workspace requires the ledger publication, verified termination
and capacity release. Download reads check the original hashes and current
owner and source access. The local checks cover interrupted writes, revocation
while publishing and downloading, and byte-for-byte chunk delivery.
Hosted storage, worker refresh, supervisor and production Start remain open.
See the [deployment handoff](handoffs/BETA_DEPLOYMENT.md).

## November 23 — Durable experiment status and history

The experiment workspace can read C23 status and consecutive history from an
explicit isolated store. It binds the current owner and frozen review and
verifies a release's signed termination packet before returning terminal
status. Consumed start remains pending verification. Confirmed release
without published output reports an unavailable outcome. This is an
undeployed B3 increment. The hosted store, supervisor, cancellation and
validated artifact delivery remain open. See the
[deployment handoff](handoffs/BETA_DEPLOYMENT.md).

## November 23 — Isolated Tokyo worker and hosted backup readback

The rebuilt gVisor worker passed two actual synthetic C22 runs in the beta
project. The first retained its validated artifact. Owner suspension after
terminal state denied publication in the second. Both recorded one physical
termination proof, one capacity release and successful cleanup against
separate disposable PostgreSQL roles. The same worker also passed recovery
after lost create and start acknowledgments and replay of a terminal result.
B3 production dispatch stays gated on the durable execution projection,
live supervisor and production recovery and capacity checks.
[Trial receipt](beta/b3-20261123/tokyo-worker-trial.json).

B4 verified seven successful beta Cloud SQL backups and point-in-time
recovery configuration. A hosted restore with measured recovery objectives is
still open. B2 browser file integrity and live disposable withdrawal remain
open. The serving and Research controller revisions stayed on the accepted
B2 images. See the [deployment handoff](handoffs/BETA_DEPLOYMENT.md).

## November 22 — Worker restart recovery and local restore rehearsal

The private worker can discover its held C23 reservations after a controller
restart and reopen a pending job with the current owner resolved from the
database. A paused, mismatched or already-started reservation remains held.
All 28 restricted PostgreSQL cases passed, including recovery after a lost
Start response. The beta execution route and worker remain gated.

The B2 frontend checks verified both UTF-8 download blobs, MIME types and
filenames. Actual saved files and live disposable withdrawal remain open.
The B4 synthetic PostgreSQL rehearsal restored a backup at migration head
`20261027_0021`. It preserved the evidence receipt and catalogue references
while applying the newer withdrawal and denying open, page and both exports.
The live beta restore and recovery measurements remain open. See the
[deployment handoff](handoffs/BETA_DEPLOYMENT.md).

## November 22 — Private experiment start and disposable export verification

B3 has a private, explicitly composed Start endpoint. It checks the current
C22 owner, proposal, approval and source binding, then records one durable
reservation. A fresh controller can reopen the exact envelope and inputs.
The Linux acceptance harness now uses the same path. All 156 focused tests
and 27 isolated PostgreSQL 18.3 cases passed. Public beta start remains disabled
while the worker, supervisor and hosted authorization are qualified.

B2's disposable HTTP test saved and parsed CSV and JSON and exercised a
withdrawal through the beta storage adapter with synthetic transport. Access
was denied while the receipt and source references stayed retained. Actual
browser files and live disposable withdrawal still need separate verification.
See the [deployment handoff](handoffs/BETA_DEPLOYMENT.md).

## November 22 — B2 catalogue ledger and B3 approval checkpoint

The exact deployed B2 binding accounts for 42 active datasets across four
collections. The metadata-only SST listing reached its last page at 53,559
objects and agrees with the earlier complete listing on object count and bytes.
The regional MUR preview stays active. Additional SST sources remain held,
including JCOPE pending a complete bounded partition manifest. Export files and
live disposable withdrawal still require verification. See the
[catalogue disposition receipt](beta/b2-20261116/catalogue-disposition-20261122.json).

B3 source `7531dc3` allows an owner to retain approval for an exact Linux
proposal while dispatch is disabled. C25 still advertises start as disabled.
The focused suite passed 208 tests. Ten real PostgreSQL 18.3 cases on a stopped
disposable loopback cluster verified restricted-controller reservation and replay
with the fake executor absent. The durable execution port, private start and
supervisor integration, and current physical worker qualification remain open.
See the [deployment handoff](handoffs/BETA_DEPLOYMENT.md).

## November 22 — Cold snapshot discovery repaired and live

The B2 API image `64f99fceba74…` is live on serving generation 69 and private
Research controller generation 10. The existing frontend, catalogue activation
and control generation `1795271687024996` were preserved. The focused hosted
run passed 902 runtime tests and 47 PostgreSQL cases.

Private Tokyo discovery passed in 13.94 seconds cold and 4.86 seconds warm,
with the exact baseline four-collection response and all 39 eDNA datasets.
The first signed-in picker lookup returned HTTP 200 in 13.96 seconds without
a retry. The disposable investigation's saved attachment and pin reopened, and
the original Q6 citation still opened. See the
[live delivery receipt](beta/b2-20261116/discovery-live-20261122.json).

Full B2 acceptance remains open for remaining data dispositions, exported-file
readback and live withdrawal. B3 worker preparation can proceed independently
once its owning contracts are reviewed. Production experiment execution remains gated.

## November 22 — Cold discovery bottleneck quantified

The live 15-second timeout is reproducible in the private Tokyo diagnostic.
Full C16 discovery took 19.62 seconds cold and 8.91 seconds warm, with the
same response hash and all four registered collections. Cold eDNA verification
took 14.43 seconds and metagenome verification took 3.65 seconds.

The new source uses bounded media reads for known-size catalogue payloads and
validates C10 scalar values and C12 identities on typed Arrow columns. Full
local response parity is recorded. The new source and image still need hosted,
actual GCS and signed-in deadline checks. See the
[discovery profile](beta/b2-20261116/discovery-baseline-20261122.json).

## November 21 — Research snapshot picker repair live

Serving generation 68 runs the patched frontend and Next.js 15.5.29. Both
affected hosted frontend jobs passed, including production dependency audits,
1,093 v1 tests, 61 host tests and the standalone authentication/proxy check.
The API still runs the qualified B2 catalogue image.

On the live frontend, the first cold discovery still returned 503 at 15.059
seconds. The new inline retry returned all four collections in 11.268 seconds.
A disposable CTD investigation saved an attachment and a pin and reopened with
the exact same context revision and hash after reload. The signed-in Q6 JSON and
CSV page-export requests both returned HTTP 200. Downloaded file bytes remain
unverified. A local disposable HTTP regression passed before and after source
withdrawal, including both export formats and receipt retention.

B2 remains open for cold discovery, live withdrawal, file-level export
verification and the remaining dataset dispositions. See the
[picker and context receipt](beta/b2-20261116/picker-live-20261121.json).

## November 21 — B2 closeout found the Research snapshot picker deadline

On the deployed B2 image, New Investigation could not load its snapshot choices.
A cold discovery returned HTTP 503 in 15.093 seconds. The warm retry returned
HTTP 200 in 7.998 seconds, which exhausted the eight-second browser timer after
transport overhead. The independent existing investigation list returned HTTP
200. The retained Q6 inventory table reopened and displayed both page-export
controls. The browser download session ended before either file was verified.

The frontend repair runs snapshot discovery when a snapshot form is opened,
uses the existing 15-second request budget, and provides an inline retry for
ordinary discovery failures. It retains global handling of access loss. This
source change requires hosted qualification and a signed-in checkout. Cold
whole-catalogue discovery and actual withdrawal/export acceptance remain open.

## November 21 — Qualified eDNA catalogue live in the signed-in beta

Serving generation 67 and private Research controller generation 9 use the
qualified B2 image `ab72b1b92edf…` and the eDNA activation on control generation
`1795247849876921`. The source-bound run passed 772 runtime tests and 47 real
PostgreSQL checks. The private Tokyo list returned the exact 39 datasets in
14.25 seconds cold and 3.65 seconds warm with 581,165,056 peak RSS bytes.

The signed-in browser displayed all 39 eDNA datasets, opened an inspector and
paged through the selected 128-row raw occurrence table. It reopened the original
completed Q6 answer and a citation. Research admission is enabled with the
queue paused and empty. Full B2 data dispositions and wider journey acceptance,
production experiment execution, operational recovery and final beta release
remain open. See the [live delivery receipt](beta/b2-20261116/decode-live-20261121.json).

## November 21 — eDNA cold validation isolated

The transport repair passed [hosted verification](beta/b2-20261116/transport-hosted-20261121.json)
and reduced the private cold list from 49.16 to 28.56 seconds while returning
the same response for all 39 datasets. A separate diagnostic found 25.48
seconds in cold input validation and a 3.82-second warm request. The 15-second
gate remains open. The typed-Parquet validation repair is now under qualification.
See the [transport image and timing receipt](beta/b2-20261116/transport-probe-20261121.json).

## November 21 — eDNA registered and live catalogue deadline still open

The public beta and private Research controller now run the verified B2 API
image with the original catalogue binding. The signed-in beta reopened the
original completed Q6 answer and its citations before and after the append.
Research admission resumed on the original binding. The managed Research queue
remains paused, with zero tasks and zero Scheduler jobs at the rollout readback.

The 39-dataset eDNA candidate is privately registered after 237 immutable
generation readbacks and one control generation update to `1795247849876921`.
The private Tokyo probe returned all 39 expected datasets in 49.16 seconds,
exceeding the existing 15-second deadline. The candidate binding is still
inactive. B2 and scientific review remain open. See the
[registration and probe receipt](beta/b2-20261116/registration-and-failed-probe-20261121.json).

## November 21 — B2 API image verified

B2 has a Tokyo-built API image at digest `525145a88ef8…`. The build verified
181 source pins, both catalogue bindings, the non-root runtime, and the serving
and controller imports. All five applicable jobs in the broader runtime CI
run also passed. The 39-dataset candidate remains in its private archive.
[Build and source receipt](beta/b2-20261116/api-image-20261121.json).

Cloud Run accepted a validate-only serving preview with the original catalogue
binding. Live readbacks match the B1 serving generation 62 and controller
generation 7 configurations. The operator's Google Cloud SDK sign-in is pending
for the controller and catalogue steps. After sign-in, complete the guarded
baseline rollout and retained Q6 readback before revalidating and appending the
catalogue control. Actual GCS performance and signed-in acceptance still gate
eDNA exposure.

## Current November16 — B2 source qualified; real private eDNA candidate prepared

Sourcea5f61caf8bad63c993853d26d96115fafec45b9e passes765 hosted runtime tests,
43 actual PostgreSQL16 C12/SQL parity cases and4 actual C21 retained-read/denial
scenarios after an unrelated append. The fresh read-only cloud selection confirms
unchanged serving62/controller7, current control revision34 and the original
three-family Research activation. No new sign-in was needed.

The source-guarded private candidate adds39 eDNA datasets, with156 byte-identical
scientific table payloads and39 explicit generated-metadata wording supersessions.
It preserves existing registrations, all28 retained references and current Research;
the proposed control reaches revision114 and remains **unpublished**. Exact-input
local retained-revision proof now passes. Nine refreshed local process-cold trials
at concurrency1/2/4 pass the15s/3GiB budgets; actual GCS/container/browser gates
remain open. The320-file/75934750-byte private scientific candidate archive is
hash-verified and immutable. [Qualified private candidate and hosted proof](beta/b2-20261116/qualified-private-candidate.json).

Next:source-bound B2 image/package, fixed-target observer/probe/cost/rollout
contracts, actual GCS and signed-in acceptance, and remaining logical dispositions
and source-owned SST partitions. Stage compatible API/controller against the old
activation **before** replacing lifecycle control, preserving actual Q6 readback;
only then register/probe/expose eDNA. Broad CI remains separately pending. No B2
cloud write, upload, build, rollout, model call or scientific approval has occurred.
B2 remains incomplete; queue/Scheduler/sweep/automation remainPAUSED.

## Current November16 — B2 fresh-base preparation and retained-evidence repair

The next source increment adds a39-eDNA-only preparer against an independently
selected enabled three-family base; old CTD-only/already-appended bases are refused.
It preserves all original bytes/retention and records generated operational
metadata supersessions while requiring identical scientific table hashes.

Before publication, an exact-input local check found that unrelated new seals
and a globally renamed policy would make C14 reject unchanged B1 retained evidence.
The repair preserves unchanged per-index policy and gives C20/C21 a canonical
audit-chain proof for unrelated seals/still-bound reference additions. Current
global cursor revisions, policy/withdrawal/registration and every nonadditive
epoch remain enforced. No actual Q6 action or beta database mutation occurred.
765 focused local tests and lint pass. Hosted verification, actual PostgreSQL
retained-read scenarios and real39-dataset preparation are pending for this new
source. [Amendment and original finding](beta/b2-20261116/current-base-and-retained-proof-amendment.json).
The earlier702/43 hosted result below remains bound to source7b5d935.
No B2 cloud write or deployment has occurred.

## Current November16 — B2 first source increment verified and pushed

The exact pinned eDNA inputs are recovered and preserved privately:41 registries,
328 objects/127885817bytes, with39 current-v3 datasets selected and2 older
bundles excluded. An independent source-row oracle agrees with the original
canonical exports:3498 occurrences/classifications/assays,349638 detections,
3155 unknown classifications,343 negative controls and3498 unresolved physical
sample identities. Existing CTD/metagenome/MUR snapshots and the accepted raw
quarantine are recovered without repeated uploads or imports.

C12 per-load validation reuse preserves row semantics. Its full-cohort concurrent
C14 path still failed before caching (18.56s/3.55GiB at concurrency4), so the B2
fallback now shares bounded verified semantic inputs while reading/hashing bytes
and checking current authority on every request. Nine isolated local cold trials
at concurrency1/2/4 pass:5.39–6.16s, at most1.28GiB process peak; warm four-request
trials take1.39s. Response hashes equal the pre-cache results. This is local
transport/synthetic-user evidence, **not actual GCS/container/browser acceptance**.
All702 focused local tests and changed-source lint pass. Source7b5d935 also passes
702 hosted runtime tests and43 actual PostgreSQL16 SQL/frozen-row parity tests.
The original missing-pgvector fixture attempt remains failed in its own receipt;
the corrected isolated CI fixture is accepted. Research-preserving append
qualification passes; the old default still rejects enabled mode.
[Initial checkpoint](beta/b2-20261116/implementation-local-checkpoint.json) and
[source-bound hosted verification](beta/b2-20261116/hosted-verification.json).
An additional88 local costly-path trials pass; warm raw detection pages take
1.48–1.72s and process peak stays1.52GiB. These are still local transport results.
[Costly-path follow-up](beta/b2-20261116/costly-paths-local-followup.json).

Metadata pagination is complete for raw/1860,edna/530,research-sst/53559 objects;
those are files, not logical datasets or an atomic source snapshot. Logical
dispositions, remaining per-path cold/eviction and actual-container/GCS measurements,
fresh-base eDNA-only preparation, source/image-bound delivery and signed-in
context/export/withdrawal gates remain open. The separate broad CI run is pending;
its complete results are not claimed by the focused acceptance. No B2 cloud
write, activation, deployment or model call has occurred. B1 serving62/controller7
and its evidence remain unchanged; queue/Scheduler/sweep/Codex schedule stayPAUSED.
The prior plan-only checkpoint below is historical. B2 is not complete.

## Current November16 — B2 plan prepared; implementation not started

B1 remains accepted. [Detailed B2 plan](beta/B2_DATA_CATALOGUE_PLAN.md) organizes source recovery and
inventory, C12 cold-path optimization, Research-preserving append preparation,
actual GCS/guarded delivery, signed-in context/export/withdrawal journeys and
final acceptance. [Source/receipt-bound planning audit](beta/b2-20261116/planning-audit.json). No benchmark,
cloud call, transfer, deployment, source reclassification or runtime change was
performed in this planning checkpoint.

Ready for preparation/local work; eDNA is **not ready for activation**. The old
normalized/raw private input directories are absent; the held preparation path
is an empty store directory. Recover generation/hash-pinned inputs using the
documented procedure, recording new recovery evidence without repeating uploads.
The old preparation targets a CTD-only base and its publisher requires
research_enabled=false; qualify a fresh-base append preserving current enabled
Research, old descriptors and all C17/C21 holds/references before publication.
The expected increment is39eDNA datasets, not the41old additions that included
already deployed metagenome/SST. All membership/totals require fresh reconciliation.

Prefer bounded per-load taxonomy/primitive validation improvements before adding
a production semantic cache. Measure complete39dataset cold/warm paths and
concurrency1/2/4 against current1CPU/4GiB API; proposed process-peak budget3GiB,
unchanged15s request deadline. The user's accepted17.671s full-page cold load
remains a separate nonblocking UX disposition. Private cache timing is diagnostic.
Close the incomplete SST inventory and give every intended dataset an explicit
state; preserve controls/unknowns/unresolved sample IDs, product and method units.
Use the real bounded C21 page export, not prototype transcript/bulk exports.

Next implementation increment: B2.1 exact input recovery/inventory and independent
oracle, followed by B2.2 measured cold-path repair. No new scientific decision is
needed to prepare honest raw inventory; missing generations or actual eligibility
reviews remain explicit gates. Queue/scheduling and execution stayPAUSED/gated;
B3–B5 acceptance is unchanged. Unrelated/scientific working files are preserved.
Earlier sections below are historical checkpoints.

## Current November16 — B1 complete; B2 readiness next

B1 is accepted within its documented Research scope. Fresh SDK sign-in succeeded
and actual queue/Scheduler readbacks close the former pending gate: queuePAUSED,
0tasks,0Scheduler jobs; serving62/controller7 and full settings remain unchanged.
Private controller IAM is still only the exact task-invoker identity. Original
observer/grants Jobs remain generation1,count20/1; fixture owner/probe Jobs stay
generation1,count4/6. No cloud mutation or completed test/action was replayed.
[Final B1 acceptance](beta/b1-20261114/b1-acceptance-20261116.json).

The prior real Gemini CTD object-lookup oracle, durable Q6 answer/two citations,
reload and existing15s per-job read evidence are reused at their exact accepted
source/image identities. Current-image cancel/lost-ACK/409-FULL recovery/continue/
duplicate/revoked-restored access passed; all8 controller deliveries wereHTTP200,
all10 no-retry single-task executions completed, fixture finally suspended with
no Google sign-in path. No new model call, Q6 action, build, rollout, enrollment,
source transfer, IAM grant or scientific approval occurred in closure.

The user accepted the measured **17.671s full cold navigation for now** on
November16. Further cold-navigation optimization is deferred and nonblocking at
this beta stage. The result remains17.671s; no15s full-page benchmark pass or
deadline change is invented. [User UX disposition](beta/b1-20261114/cold-navigation-ux-disposition-20261116.json). Fresh closing meters
still show8native model calls/26001input/1910combined output. Conservative gross
planningJPY873.80 retains the full200 recovery reserve and corrected Job minima,
under the standing operator-selected1000 allowance; no invoice/hard-cap claim.
Monthly beta target remainsJPY50000 with notice before exceeding it.

**Full beta acceptance remains open.** Next audit B2 data/eDNA/whole-scope
catalogue prerequisites. B3 production workers, B4 supervised outbox/queue/
backup/recovery and B5 whole-system evaluation/release decisions remain open.
Queue, Scheduler, runtime sweep and Codex scheduling remainPAUSED; B1 acceptance
does not claim unattended Research delivery or authorize skipping B4's gates.

New immutable closure archive: ~/Library/Application Support/OCEAN/
private-handoff-20261116-b1-closed (25files,5208333bytes,indexaa998ef6…).
Its25files supplement the unchanged728-file recovery archive/index277f301c…
and all earlier immutable receipts/backups. No auth flow, key, token, DSN or
original scientific table is included. Private control/cost roots are under
/private/tmp/ocean-b1-wrap-20261116/{control-accepted-20261116,cost-accepted-20261116}.
SDK flow03 completed successfully and its code was privately consumed; there is
no pending sign-in action. Unrelated/scientific checkout files are preserved.
Earlier sections below describe historical checkpoints, including the resolved
reauthentication hold; do not replay any of their operations.

## Current November16 — B1 functional recovery passed; final control readback pending

The actual current-image cancellation, lost-ACK/409/FULL-readback recovery,
frozen-context continuation, deterministic retained answer, four duplicate
deliveries and revoked/restored access checks passed. All eight controller
requests returned HTTP200. Ten single-task, no-retry executions completed;
fixture e59c73d1… is finally suspended with fresh SQL readback and has no Google
sign-in path. The real account, Q6 and original scientific bytes were untouched.
[Actual recovery and cost receipt](beta/b1-20261114/current-image-recovery-result.json).

Source740f966's hosted rehearsal passed21 checks (18 operator/planner,2 synthetic,
1 actual restricted-role PostgreSQL16 lifecycle scenario). Actual image55cef311/
source4872d04 remains on serving62/controller7, frontend0bde/source6fdf666.
Every Job/Execution source, image, program, phase, identity, numeric secret version
and emitted Task interface was checked. Task secret aliases resolve through each
v1 Execution's exact mapping; egress is verified from Job and v1 metadata rather
than invented from an omitted Task field. Original audit rejections are retained.

Fresh00:27UTC meters still show8 model calls,26001input/1910combined output; no
new model call. Conservative planning is **JPY873.79**, including the fullJPY200
recovery reserve and corrected4+6 Job minimums, under the operator-selected1000
allowance supported by standing future approval. The user did not type1000.
Monthly beta target remainsJPY50000; this is no invoice or provider hard cap.

**B1 closure is still pending** fresh queue/Scheduler metadata. Personal SDK
reauthentication expired after all cloud writes completed; its fresh sign-in is
open at the university passkey check (tab12). Complete it and leave the code page
open; never paste the code into chat. The dedicated identity still reads Cloud
Run/Monitoring; its queue403 was preserved and no role was expanded. Last actual
post-delivery task list was empty with queuePAUSED; scheduling was never enabled.
Do not replay any Job, delivery, enrollment, amendment or Q6 action. After login,
perform only fresh queue/tasks/Scheduler readbacks and preserve a separate closure
receipt. No new model, build or rollout is needed.

Existing15s history/answer/evidence jobs passed on this exact image. Full cold
navigation17.671s remains an open UX finding for release acceptance. B2 data,
B3 workers, B4 supervised delivery/recovery and B5 system/release gates remain.
New immutable private checkpoint: ~/Library/Application Support/OCEAN/
private-handoff-20261116-b1-recovery (728files,45771094bytes,index277f301c…);
all earlier backups/receipts unchanged. Private root /private/tmp/
ocean-b1-wrap-20261116; auth flow is separately /private/tmp/
ocean-b1-auth-20261116-02 and excluded from backups/Git. Earlier sections below
are historical checkpoints. Unrelated checkout/scientific files remain preserved.

## Current November16 — live62/7, actual recovery qualification next

API55cef311/source4872d04 is live on serving62/controller7; frontend0bde/source
6fdf666 and all other settings preserved.253runtime/146operator/25C21 PG/19role
checks,4image proofs and24-file source archive passed. All6phases completed,
original observers l6qn8/qj6bn succeeded; original Job generation1/count20.
Do not rerun any rollout/observer/amendment. Queue/scheduling stayPAUSED.
[Actual delivery](beta/b1-20261114/run-list-rollout-result.json).
Existing15s scheduler jobs now observe history13.211s from navigation, then
answer4.460s; exactQ6 answer7.526s, citation2.831s, complete inputs6.116s, sustained
background noerror. Total navigation17.671s remains an explicit UX finding.
B1remainsOPEN for current-image cancel/duplicate/retry/revocation. Fixed non-login
fixture harness2local tests pass; actual restricted-role PG rehearsal pending.
No live fixture account or recovery Job created yet. [Recovery plan](beta/b1-20261114/current-image-recovery-plan.json).
Image/runtime180sources unchanged by harness; no new model call/Q6delivery.
Latest private root /private/tmp/ocean-b1-wrap-20261116; new immutable backup
private-handoff-20261116-b1-wrap (542files,index3376974f…) predates62rollout and
latest fixture source; preserve a new increment after current deliveries.
Browser signed-in on About. Earlier sections are historical checkpoints.

## Current November16 — frontend live57; list-fence candidate

Frontend0bde2554/source6fdf666 is live on57, API5aed/controller6 unchanged.
All3CloudBuild gates, exact250-file archive, affected GitHub1089+61+1 checks/
audits passed. [Delivery](beta/b1-20261114/frontend-history-delivery.json).
Parallel event reads are observed; cold run listing10.454s still makes full
navigation exceed15s. Q6 exact answer and both citations reopen in6.307s. B1
remains OPEN. New list-only request fence preserves all context/payload/principal
checks and closes inside owner-locked SQL before commit;36local tests pass.
Hosted runtime/native PG, new API image and guarded rollout are still pending.
[Candidate](beta/b1-20261114/run-list-repair-plan.json). Queue/scheduling remainPAUSED;
no Q6 resend/new model call, no fixture account/recovery Job yet. New private
root /private/tmp/ocean-b1-wrap-20261116 includes actualSQL/frontend outcomes.
Do not repeat successful57frontend rollout or bt2ms SQL amendment. Earlier
sections below are historical; preserve all original receipts/unrelated files.

## Current November16 checkpoint — shared owner lock live, frontend history follow-up

Serving56/controller6 retain API5aedf3ba/source148182d. Restricted one-off
migrator Job bt2ms applied only FOR SHARE owner locking; same function OID/ACL/
owner/security metadata, fresh SQL readback,19hosted PG16/operator checks pass.
Admission restored; queue/Scheduler/sweep/Codex scheduling PAUSED. No model call.
[SQL delivery](beta/b1-20261114/shared-owner-delivery.json).
Q6 answer/citation/complete identities read in4.9/3.7/4.8s and background remains
healthy. Full reload still missed15s: serial six-run event hydration after the
6–8s listing. Do not call B1 complete. Frontend-only bounded3-reader candidate
keeps cursor order, full-batch authority checks, cancellation and15s deadline.
[Read follow-up](beta/b1-20261114/shared-owner-read-followup.json).
NativeCI43733614756/job132871271224 is exact2d4728b; original fixture failures
43732888694/43733183614 preserved. No SQL/observer/grant operation may be replayed.
Private root /private/tmp/ocean-b1-wrap-20261116/shared-owner. Browser signed-in
on About. Next qualify/build/deploy frontend-only history candidate, then actual
reload/background and current-image recovery matrix. No fixture account/recovery
Job has yet been created. Earlier sections below are historical checkpoints.

Shared owner-lock candidate prepared November16: local51pass/native1skip; hosted
PG16 concurrency/revocation/real-role journey pending. No live SQL change. Exact
function metadata/grants and all180 runtime sources preserved;15s unchanged.
Fresh planning599.7285JPY, native8 unchanged. [Plan](beta/b1-20261114/shared-owner-lock-plan.json).

Updated: 2026-11-15 JST. **P00 and C01–C26 are Complete within their documented boundaries with source-bound hosted delivery; C27 is Complete for local release preparation after passing disposable rehearsals. Full live release acceptance remains gated.**

## Current B1 checkpoint — live repair, remaining read contention

Updated November16JST: source148182d/image5aedf3ba is deployed and Ready on
serving53/controller6. All6guarded phases completed with full settings preserved,
60s old request envelope and two fresh original quiescence observers j6b59/wnhvp.
Do not repeat rollout or either observer. [Actual rollout](beta/b1-20261114/ready-list-rollout-result.json).
Q6's existing answer and citation read passed individual observed upper bounds
8.072s/12.511s, but background refresh failed again. Reliable15s acceptance and
current-image recovery remain OPEN. [Read follow-up](beta/b1-20261114/ready-list-read-followup.json).
No new question or model call occurred. Original source bytes/receipts preserved.

GCPCLI access works. The automatic usage-limit review interrupted the last
browser capture; normal browser access is now restored and the expired beta
session was refreshed. Tab11 is signed-in on About to stop polling. Queue,
Scheduler, sweep and Codex scheduling remain PAUSED; do not resubmit/redeliver Q6.
Private state: `/private/tmp/ocean-b1-finish-20261115/ready-list-candidate` includes
all phase/observer/source/build/CI files, failed background-read text and bounded
browser trials. Latest durable Q6 backups predate this rollout; preserve a new
indexed increment before handoff. Unrelated/scientific checkout files unchanged.

Next: validate shared owner-read locking against real disposable PostgreSQL16,
including blocked role/status changes and preserved mutation/idempotency/ACLs.
The existing owner function serializes concurrent readers with FOR NO KEY UPDATE;
any amendment must be fixed-source, restricted migrator, unchanged grants/owner/
security-definer/search_path, current quiescence and source-bound native evidence.
No SQL amendment, new recovery Job or test account has yet been created.
Then prove actual stable signed-in reload/background reads and bounded current-
image cancellation/duplicate/uncertain-outbox/revocation cases before B1 closure.

### Historical qualified preparation before the completed rollout

## Ready-list delivery qualified — guarded rollout next

Runtime148182d passed248hosted runtime checks and25actual PostgreSQL16.16
checks; operatorfc90172 passed146checks after exact180runtime-byte comparison.
Buildba3bade6…/image5aedf3ba… passed all4source/nonroot/offlineSDK/label proofs;
exact24-file generation-pinned source archive verified. Only2runtime sources
intentionally supersede a0e98fe. Separate fixed READYcontract targets exact
current83ce6e8e predecessor and full immutable settings. Fresh planning520.5131JPY
under standing1000operator allowance; no new model admission. [Qualification](beta/b1-20261114/ready-list-delivery-qualification.json).
Next: `beta_b1_repair_rollout.py --ready-candidate` drain validate/apply, old60s
request envelope and fresh original observer, then guarded controller/stage/
promote/admit stages. New private root `/private/tmp/ocean-b1-finish-20261115`;
inspect exclusive phase/observer intents before any repeat. Existing original
receipts stay immutable. Actual15s reads and current-image recovery remain open.

## Ongoing B1 completion — ready-list candidate, not yet deployed

User requested finishing B1. Local ready-list candidate changes only
api/v1_beta_question_services.py and orchestration/research_evidence.py.
One SQL transaction retains replay, exact bytes/hashes, current owner/source/
policy, C09 protection, dependency closure and closing authority before commit.
No lock/capability/deadline/model limit change or cross-request cache. Missing/
prepared receipts use the original installation path outside the read scope.
Identical synthetic response,52→34transportreads;4newprivacy/no-write tests and
the corrected source-count case pass. Earlier owning67cases had66functional
passes and one old count expectation failure, now corrected. Native PG test
added; hosted runtime/PG/build/deployment and actual15s read/recovery acceptance
remain pending. Q6 must not be resubmitted or redelivered. Live48/5andPAUSED
queue/scheduling unchanged. [Candidate](beta/b1-20261114/ready-list-repair-plan.json).

**Current beta progress — B1 in progress, 2026-11-15 JST:**

Q6's single answer delivery completed with one real Gemini synthesis attempt,
STOP, no repair/retry and closed leases. Signed-in full-page reload plus one
explicit read retry recovered the answer; both retained citation views opened,
and complete inventory input matches the independent CTD snapshot oracle.
Supported object lookup/traceability passed; Q4counts and scientific review are
not claimed. [Outcome](beta/b1-20261114/question06-answer-outcome.json).
Repair83ce6e8e/source a0e98fe remains serving48/controller5, all other settings
preserved. Queue/sweep/scheduling stay PAUSED; do not resubmit or redeliver Q6.
Native8calls are reconciled at506.9420JPY conservative planning, historical
missing usage retained and no new model admission.40budget/127operator tests
pass locally and on hosted4dc33a3/run43709165599;180runtime pins verified,
232runtime/24actualPG16 checks explicitly reused. [Hosted proof](beta/b1-20261114/question06-checkpoint-hosted-verification.json). [Cost](beta/b1-20261114/question06-terminal-reconciliation.json).
B1remains open for reliable15s reads and current-image recovery. Measured
sequential history+evidence can exceed15s; a successful retry is no reliability
pass. [Read gate](beta/b1-20261114/question06-read-reliability.json).
B2–B5, actual scientific reviews and full live release acceptance remain open.

Historical qualified-candidate checkpoint:

The83ce6e8e candidate now qualifies with full runtime/native acceptance and
final98727f4 operator CI (98 tests;180 unchanged runtime pins verified).
Exact drain validateOnly passed without changing serving43/controller4.
Guarded rollout and same-Q6 answer/citation/reload are next; no further sign-in
or approval needed. [Qualification](beta/b1-20261114/list-read-delivery-qualification.json).
Queue/scheduling remain PAUSED, existing live181 image unchanged.

Historical built-candidate checkpoint:

List-read runtime a0e98fe passed hosted232 runtime/63 operator/24 PostgreSQL16
checks. Its83ce6e8e image passed all4 Cloud Build proofs and exact staged-source
verification; rollout is pending the guarded operator-only follow-up and fresh
quiescence/cost evidence.700JPY validation and routine future follow-ups are
approved; monthly50k unchanged. Existing live181 image, completed Q6 and no
answer remain unchanged. [CI](beta/b1-20261114/list-read-hosted-verification.json),
[build](beta/b1-20261114/list-read-build-result.json),
[approval](beta/b1-20261114/question06-budget-authorization02.json).

Historical local-repair checkpoint:

Q6 completed after its single manual delivery (34s active; one additional native
model call). GCP login works. Saved-evidence reads remain intermittent, so no
answer was prepared. Queue is PAUSED and empty; serving43/controller4 remain on
181f26d4. [Actual outcome](beta/b1-20261114/question06-lookup-outcome.json).

The local evidence-list repair shares its final retention transaction, current
actor/dependency memo and closing authority fence. All replay, hash, owner and
protection checks remain. 79 focused local tests plus34 package checks pass;
synthetic transport reads66→52. Hosted/PostgreSQL checks and deployment remain
pending. [Candidate](beta/b1-20261114/list-read-repair-plan.json).
Fresh conservative planning663.4312JPY exceeds the explicit650 allowance,
retaining full300 Q6 model reserve and historical missing usage. Further paid
live validation is gated pending an amended allowance; monthly50k is unchanged.
[Budget](beta/b1-20261114/question06-pending-reservation.json). B1–B5 remain open.

Historical queued checkpoint:

Q6was submitted once and accepted queued asf7e35a7a… under the650approved
allowance (fresh full plan621.4768JPY). SDKlogin restored privately. Controller4/
serving43Ready on181f26d4; onlyResearch admission flags enabled, queue/scheduling
PAUSED. Source/context/oracle and guarded admission verified. Next is one
canonical manual run delivery; no model/answer pass yet. [Actual submission](beta/b1-20261114/question06-submitted.json).

Historical Q6 resumption:

Q6initial allowance650JPY is now explicitly approved; monthly50k unchanged.
Repaired serving41/controller4 remain Ready on181f26d4 with admissionfalse and
preserved configuration. Current exact source/archive/CI qualification passes.
Beta app sign-in refreshed after its expected8-hour expiry; personal GCPCLI
needs reauthentication and the fresh SDK passkey page is open. No new Q6question
or model/task/admission write. Fresh post-login cost/authority/observer still
required. [Authorization](beta/b1-20261114/question06-budget-authorization.json),
[resumption](beta/b1-20261114/question06-resume.json).

Historical repaired deployment:

Repair image181f26d4/source9eb9de8 is live: controller4 and serving41 Ready,
100%beta traffic, full configuration preservation. Research admission stays
false; queue/scheduling PAUSED. Actual signed-in hot history13.731s and retained
evidence11.226s meet15s for this journey; old failed answer remains unavailable.
[Rollout](beta/b1-20261114/repair-rollout-result.json),
[readback](beta/b1-20261114/repair-ui-readback.json).
Current planning316.3901JPY fits550; proposed Q6full model reserve brings it to
616.3901JPY. An explicit650initial-allowance amendment is pending; monthly50k
unchanged. No new model question submitted or B1completion claimed.
[Q6 plan](beta/b1-20261114/question06-plan.json). No new GCPsign-in needed now.

Historical delivery qualification:

Repair image181f26d4/source9eb9de8 is now source-bound delivery qualified:
4successful build proofs/exact staged archive,220hosted unit checks reused
with180byte-equal runtime pins, and native-followup24PostgreSQL16.16 tests plus
48operator checks passed. Current68operator adversarial checks/Ruff pass locally.
[Delivery](beta/b1-20261114/repair-delivery-qualification.json).
Serving39remains drained on7889ef20until guarded rollout; queue PAUSED.
Cost planning311.9020JPY of550 includes missing usage and next rollout margin.
Actual beta latency/model-answer/reload/recovery gates remain open.

Historical built candidate:

Repair candidate image181f26d4 (source9eb9de8) passed all4source-bound Cloud
Build proofs. Linux220checks passed; native acceptance stopped at the CI harness's
missing expected container address. The exact-peer follow-up preserves that
guard and reuses220unchanged-runtime checks after180pin comparison. Candidate
rollout remains gated; beta serving remains drained39 on7889ef20, queue PAUSED.
[Build](beta/b1-20261114/repair-build-result.json),
[native setup amendment](beta/b1-20261114/repair-ci-native-setup.json).
No repaired deployment or new answer acceptance is claimed.

Historical repair state:

Research admission is now drained at serving39 on the unchanged accepted API;
queue and scheduling remain PAUSED. Q5 diagnosis confirmed generation_incomplete
and closed leases. Synthetic provider probes isolated original schema400 versus
array-bound-removed200; beta-only schema adaptation and C21 ready-retention
write elimination are under focused tests. Host strict validation stays intact.
[Diagnostic](beta/b1-20261114/question05-diagnostic-result.json),
[probe](beta/b1-20261114/schema-probe-result.json),
[drain](beta/b1-20261114/repair-drain.json). No repaired runtime deployment yet.
Terminal planning302.3942JPY of550 includes missing-usage bounds; further
validation needs fresh admission/cost evidence. Actual B1 gates remain open.

Historical Q5 outcome:

Q4's free-form fixture failed deterministic grammar before any model call and
was cancelled once. Q5's supported CTD lookup completed (2tools/1model), but
its answer became unavailable after1additional model attempt (55.801s cumulative,
0repairs). Provider meters show4historical+new calls, including1HTTP400.
Evidence/list also hit503 at15seconds. Actual Gemini answer/citation/reload and
current latency gates remain open. No retry or new runtime deployment.
[Outcome](beta/b1-20261114/question05-outcome.json),
[read-only diagnostic preparation](beta/b1-20261114/question05-diagnostic-plan.json).
Queue and scheduling stay PAUSED. Read-only failure/usage diagnosis precedes
repairs and any additional paid question. Initial550JPY/monthly50k unchanged.

Historical pre-submit readback:

The user approved the single Q4 validation allowance550JPY. Fresh conservative
planning522.0093JPY fits it; the300JPY model reserve/shared14-call cap and
50,000JPY monthly target remain unchanged. Current cloud reads verify exact
accepted serving38/controller3 Ready, preserved configuration, queue PAUSED and
empty,0Scheduler and current catalogue/secret metadata. No new model call or
question: the counters still contain only2historical calls. Browser automatic
approval review blocks reading the beta tab after the earlier usage-limit
interruption; explicit approval to retry that same read-only observation is
pending. No alternative browser/API workaround was attempted. Actual Gemini
answer/reload/recovery acceptance remains open. [Authorization](beta/b1-20261114/question04-budget-authorization.json),
[current planning](beta/b1-20261114/question04-approved-reservation.json),
[readiness/block receipt](beta/b1-20261114/resume-20261115.json).

**Historical B1 deployment — 2026-11-14 JST:**

Admission generation38 / `ocean-v1-beta-serving-b1-live-20261114` is now Ready
at100%traffic with just the two Research flags true. Queue remains PAUSED;
no runtime Scheduler or new question yet. Actual authentication/private-origin
checks pass. [Admission receipt](beta/b1-20261114/admission-rollout.json).
One canonical manual-delivery helper is now portable and refuses automatic
retries after retaining a dispatch intent. Actual Gemini acceptance follows.
Latest model admission is held for the requested initial-validation allowance
amendment500→550JPY: refreshed conservative total509.1663JPY includes the full
300JPY model reserve and20JPY forward cloud margin. This is not an actual
invoice overrun. No new question/model call;136focused operator checks/Ruff pass.
[Budget hold](beta/b1-20261114/question04-budget-hold.json). Monthly target50,000JPY
is unchanged, and personal CLI/browser login work.

Serving generation36 / `ocean-v1-beta-serving-b1-provider-20261114` is now
Ready at100%traffic on API7889ef20, after fresh observer and traffic-only CAS
promotion. Controller generation3 is Ready on the same image. Existing signed-in
history loaded within10.931seconds and retained evidence within4.296seconds;
the existing deterministic answer remains readable. Admission remains false,
queue PAUSED and runtime Scheduler absent.121 focused operator tests pass.
[Promotion/UI receipt](beta/b1-20261114/drained-promotion.json),
[one-question oracle](beta/b1-20261114/question04-plan.json),
[current reservation](beta/b1-20261114/before-admission-reservation.json).
Next: fresh observer, staged admission and one actual Gemini question followed
by answer/reload/recovery/cost acceptance. No fourth question submitted yet.

Historical controller/stage checkpoint:

B1 controller image7889ef20 is deployed and Ready at generation3. Serving
generation35 has the same API image staged at zero traffic; 100% traffic remains
on drained revision00021-mgn with admission false. The first writer stopped at
the stage readback because Cloud Run retired the idle revision and retained the
old latestReady pointer. No update was retried. The amended reader now verifies
the exact immutable staged template without claiming runtime startup; actual
new-revision readiness remains required after guarded promotion.116 focused
tests and Ruff pass. [Live stage/amendment](beta/b1-20261114/idle-stage-amendment.json),
[writer preparation](beta/b1-20261114/writer-preparation.json),
[operator boundary](../../../deploy/gcp/beta/b1/README.md).
Runtime source/build/composed CI are unchanged. Fresh quiescence/cost precedes
promotion. Queue stays PAUSED/empty; no Scheduler or fourth question yet.

**Historical B0 completion — 2026-11-14 JST:**

B0 preparation and its dated live preflight passed. The exact deployed read-only
observer/entry wrapper are recovered as immutable source artifacts; a portable
job/execution/report guard now verifies the exact OCI index→Linux/amd64 digest
relationship and all unchanged job settings. All47 focused guard tests and Ruff
pass. No application image/source was changed; 180 API/71 frontend pins and
existing composed hosted CI remain unchanged. Original normal CI remains red.

Fresh personal GCP sign-in, numeric secret metadata/aliases, private task IAM,
SQL metadata, canonical catalogue control and all 22 audit entries pass.
The single observer `…-9grc7` completed at 07:36:12 UTC: 3 terminal runs,2 terminal
answer jobs,0open leases/pending work/uncertain model steps; read-only isolation
and proxy shutdown verified. Its guard proof passed while fresh at 07:37:48 UTC.
Snapshot freshness expires after 180seconds; this is not persistent rollout
clearance. Serving generation34/revision21 and controller generation2/revision2,
API/frontend images, queue PAUSED/0tasks and0Scheduler jobs remain unchanged.

The Console confirms existing¥50,000 beta alerts and¥3,000 Cloud Run cap.
Fresh conservative incremental observed/reserved planning total including the
single observer is¥176.2657, leaving¥323.7343 of the initial¥500 envelope.
This includes worst-selected-rate reserve for all storage sent bytes, not an
invoice. Model usage is still2calls/11,603tokens; no fourth question admitted.
The former¥370 model plus¥20 rollout reserve needs a defensible narrower bound
or documented amendment before B1 paid validation. No budget/cap was changed.

[B0 completion/evidence](beta/b0-20261114/README.md),
[portable tool boundary](../../../deploy/gcp/beta/b0/README.md),
[completion plan](beta/BETA_COMPLETION_PLAN.md).
Next: B1 stage/controller helper recovery or reconstruction/review, current
pre-apply gates and guarded controller→serving API rollout. The original 15-file
private helper set is not claimed recovered; new raw evidence is retained in
owner-only durable storage. Research dispatch/synthesis, scientific/worker/
experiment and release acceptance remain gated. Three-hour scheduling stays PAUSED.

**Historical main-Mac return progress — 2026-11-14 JST:**

The main Mac is synchronized to second-Mac checkpoint `7002312` on `overhaul`,
with unrelated local work preserved. The return audit rechecked live serving
revision `00021-mgn` (generation 34, 100% traffic), controller `00002-mcw`,
candidate build `ec6296cd` and 180 API/71 frontend source pins. Dedicated
`scripts/gcloud_beta.sh` inspection access works here without a new personal
sign-in. Login 200/protected runtime 401, 79 focused backend tests, focused
frontend checks and Ruff pass. No cloud update or signed-in journey was run.

The exact executed SQL-proxy digest is now verified as the Linux/amd64 member
of the reviewed OCI index; both raw manifest hashes are retained. This resolves
the missing registry relationship evidence, **not** the unchanged rollout guard
or the expired database/budget preflight. Fifteen private operator helpers are
absent from this Mac's documented locations; transfer by hash or reconstruct
and review before use. Serving/controller still use API `4b24ca90…`; qualified
API `7889ef20…` remains undeployed, Research dispatch/synthesis are off, and the
paused Codex schedule is unchanged. Original normal CI remains red; the separate
318-case/74-table PostgreSQL acceptance and its unexplained-crash limitation stand.

[Audit and exact image proof](beta/main-mac-return-20261114/audit.json),
[beta completion plan](beta/BETA_COMPLETION_PLAN.md),
[current deployment handoff](handoffs/BETA_DEPLOYMENT.md).
We are in cloud integration/operational acceptance: three live source families
and investigations are available; Research, eDNA, production experiments,
recovery and full release acceptance remain open. The plan retains all 43 C26
rows and 20 C27 gates. Next: B0 fresh scoped preflight/tool recovery, then B1
Research acceptance, followed by B2 data, B3 experiments, B4 operations and B5
integrated release. `release_accepted=false`; scientific approval remains false.

**Historical second Mac checkpoint — 2026-11-14 JST:**

The rollout is held and checkpointed at the operator's request. Fresh cloud
inspection on November 14 requires Google reauthentication; no sign-in or
further cloud mutation was started during wrap-up. All cloud observations
below are last verified November 11, not a current clearance.

The last verified serving state is temporary admission drain
`ocean-v1-beta-serving-00021-mgn`, generation 34, at 100% traffic,
observed 2026-11-11T13:01:35.482886Z. New Research dispatch and synthesis
admission flags are false. History/cancellation flags, frontend `7fe5e134` /
`be709b49…`, startup03 API `9969feb2` / `4b24ca90…` and all other writable
settings are preserved. Private controller `00002-mcw` still uses API
`4b24ca90…`; the qualified new API has not been deployed.
[Verified drain](beta/research-20261109/provider-amendment06/drain.json),
[current/prospective images](beta/research-20261109/provider-amendment06/images.json),
[effective hold and resume order](beta/research-20261109/provider-amendment06/rollout-hold.json).

Two aggregate-only read-only observer executions succeeded after the full
60-second old-request envelope: `kzm8g` at 13:06 UTC and `fpdhd` at 13:12 UTC
on November 11. Both found 3 terminal runs, 2 terminal answer jobs, no active
leases, no pending outbox work and no uncertain model steps; proxy shutdown
was verified. These snapshots have expired. The controller dry-run guard
rejected the executed proxy digest `1d2285ce…` against reviewed digest
`f333a9c5…`; their registry manifest relationship is unverified. The exact
guard remains intact. No controller intent/PUT/apply or new API serving
stage/promotion occurred.
[Completed observer and exact mismatch](beta/research-20261109/provider-amendment06/observer-completed.json).

Source `0f15bbcae3ad73ed76ddb32dd57b3a03dbedb49f` combines the beta-only
Gemini wire `const`→singleton-`enum` correction and bounded authority-read
scopes for retained answer/evidence reads. The original logical schemas,
strict host parsing, historical replay fingerprints, fresh authorization and
closing generation fences remain intact; no deadline was increased.
Tokyo [build `ec6296cd-55ea-42ec-a50a-552364f2a62c`](beta/research-20261109/provider-amendment06/build.json)
passed all four steps in 40.823529845 seconds and produced immutable API digest
`7889ef206cb34008e5a5806ab8bd0ebff486501e53160862e94bfd12b8d875f8`.
Both actual container proofs ran nonroot, network-disabled and read-only:
source/activation/role checks and the frozen SDK's real controller/synthesis
wire checks. The finite [180-source manifest](beta/research-20261109/provider-amendment06/production-source-manifest.json)
and 23-file context contain no original scientific payload or credential values.
Two earlier submissions created no builds: local staging-bucket parsing failed,
then the API rejected a proof argument over 10,000 bytes. The accepted build
splits that proof into two steps, maximum argument 6,462 bytes; only the label
step uses documented literal `$$`→`$` normalization. Their failures are retained.
[Read-scope verification](beta/research-20261109/provider-amendment06/read-scopes-verification.json),
[accepted build configuration](beta/research-20261109/provider-amendment06/cloudbuild.json).

[Normal CI 42941802734](https://github.com/jarondlk/ocean-platform/actions/runs/42941802734)
on source `0f15bbca` passed backend and all three frontend jobs. Backend evidence
is 1 scale gate, 17 shared integration cases and 7,270 remaining passes,
627 explicit skips and 83.89% coverage. Its PostgreSQL job repeated exit139
in the retained native artifact case before backup/restore. The failure remains
explicit and its cause unproven. [Isolated diagnostic 43020625782](https://github.com/jarondlk/ocean-platform/actions/runs/43020625782)
on head `41fda4d` passed both focused 120-second faulthandler and disabled-timer
variants. The full PostgreSQL test groups then passed all 318 cases with
16 explicit skips and actual PostgreSQL16.15 backup/restore of 74 tables,
including isolated restore cleanup. Successful unchanged backend/frontend
evidence is reused. This is explicit source-bound composed acceptance; the
original normal workflow remains red and the exact interpreter cause is unproven.
The checkpoint workflow change sets only this native group's scheduled diagnostic
timer to its default zero; fatal handling, every test and the 45-minute job bound
remain unchanged.
[Current composed CI receipt](beta/research-20261109/provider-amendment06/ci.json),
[exact one-scalar workflow proof](beta/research-20261109/provider-amendment06/workflow-supersession.json).
The earlier [318-case / 16-skip / 74-table restore proof](beta/research-20261109/startup-amendment03/ci.json)
belongs to the currently deployed `9969feb2` API, not acceptance of this new source.

[Applied cloud prerequisites](beta/research-20261109/startup-amendment03/cloud-prerequisites.json)
last verified scoped IAM, successful one-shot credential/grant jobs, enabled
numeric controller-secret version1 and temporary-grant cleanup. They were not
retried. Exact activation `4843e61b95c0c0af27079e669d9c661556a362fef3a4c17ce6a30ebe959a7694`
is published at generation 1794232040589985. The November 11 private controller
readback permits only the task-invoker IAM identity; queue readback is PAUSED
with 0 tasks and no runtime Scheduler. Reopen all current settings, IAM,
secret metadata, catalogue control references/audits, tasks and budget before
any write. Resolve the proxy digest proof, then obtain fresh global quiescence
after verifying drain and the preserved timeout envelope. Preserve every other
service setting during API-only rollout. Historical prepared observer details
are in [preflight.json](beta/research-20261109/provider-amendment06/preflight.json);
the completed executions and hold above supersede its preparation-only state.

Earlier live checks passed deterministic count with a native cited answer and
0 model calls, queued cancellation, terminal duplicate delivery and outbox
recovery. Actual question03 remains partial/`repair_budget` after 143 seconds
and two STOP responses; its saved native partial answer used 0 synthesis calls.
Read-only diagnostics verified valid lookup target/fact_ids but invalid action
kind strings; this proves the structural mismatch, not a provider cause.
The actual Gemini-backed cited-answer, persistence/reload and 15-second signed-in
history/evidence gates remain open. Frontend05 last measured answer-list at
2.473 seconds followed by evidence/list at 13.907 seconds. The qualified
read-scope change still requires deployed latency acceptance.
[History failure](beta/research-20261109/provider-amendment06/history-frontend05-failure.json),
[closed-model usage](beta/research-20261109/startup-amendment03/question03-model-cost-reconciled.json).

The historical [November 11, 21:27 JST ledger](beta/research-20261109/secondary-mac-continuation/cost-refresh-20261111-evening/validation-ledger.json)
records ¥95.010771902 observed plus ancillary reserve; model usage remains
2 calls, 10,599 input / 11,603 total tokens including thoughts, estimated
¥3.706505842. Replacing only the finished build's 600-second reserve with
its one-minute planning allowance of ¥0.949229999 gives
[known observed/reserved total ¥487.460001901](beta/research-20261109/provider-amendment06/candidate-budget-after-build.json),
leaving ¥12.539998099 outside the retained ¥370 model, ¥1.50 observer,
¥20 UI/rollout and already included ¥5 ancillary reserves. Post-ledger cloud
usage from the drain and two observers is not fully reconciled; this is a
stale planning reservation, not actual current spend. Refresh before any further
model question or recurring sweep. No fourth question was admitted.
The unchanged initial limit is 20 questions / ¥500. The [bounded monthly scenario](beta/research-20261109/secondary-mac-continuation/cost-refresh-20261111-evening/monthly-scenario.json)
is ¥36,810.84 including contingency, within the ¥50,000 target and ¥100,000
upper budget; these are planning estimates, not invoices or provider spend caps.

The recurring outbox sweep remains gated on actual model/citation/reload and
new-image live cost acceptance. Three-hour Codex scheduling stays PAUSED.
Scientific approval remains false. Original scientific bytes, immutable receipts
and the separate legacy, eDNA/ANEMONE, experiments and worker gates are preserved.

Reviewed helpers and their tests are retained in durable private storage,
with [hashes and replay restrictions](beta/research-20261109/provider-amendment06/retained-helpers.json).
Saved phase arguments and quiescence proofs are expired. The historical
one-shot refresh helper expects an obsolete execution count and must not be
replayed. Auxiliary diagnostic branch `codex/postgres-reopen-20261111` is retained.

**Historical checkpoints below:** These dated records preserve the sequence of
work. Their Research-off/revision17, empty-secret and pending PostgreSQL-retry
statements describe earlier states; effective pins and open gates are above.

**Secondary Mac continuation (2026-11-09 JST):** The clean receiving checkout
was fast-forwarded from `ad0c313` to the fetched `overhaul` checkpoint `4f4b616`;
no local work was discarded. All 35 scientific archive members and the manifest
match the supplied exact hashes and are restored in durable private storage
outside Git. The 31 files of older unrelated local work are preserved separately
for review, without applying them. Replacement activation `4843e61b…` is verified.
Fresh personal Google CLI sign-in and GitHub CLI sign-in succeeded on this Mac.
Fresh cloud reads retain revision `00017-kvz`, an empty PAUSED queue, zero
controller secret versions and no Research activation writes. The single failed
PostgreSQL job is being retried in run `42594709784`; successful backend and
frontend evidence is reused, and actual backup/restore acceptance remains open.
The refreshed bounded monthly scenario is ¥36,480.84 including contingency;
runtime sweep activation still requires live timing and budget evidence.
The user explicitly authorized the documented beta Research activation scope;
execution remains conditional on its CI, fresh-state and live acceptance gates.
[Continuation receipts](beta/research-20261109/secondary-mac-continuation/),
[current handoff](handoffs/BETA_DEPLOYMENT.md). Three-hour scheduling stays PAUSED.

**Portable checkpoint (2026-11-09 JST):** The user is moving to another Mac.
Private scientific inputs were recovered from pinned existing GCS objects for
an AirDrop folder, and the missing unpublished Research activation was
intentionally superseded by metadata hash `4843e61b…`. Portable API build
`f5d0d58d` passes. Full backend and all three frontend jobs pass on source
`3cdecc0`; the PostgreSQL job requires retry after an exit139 native artifact
test crash, and its final backup/restore gate is still open. The Desktop
folder's README and complete prompt carry the exact continuation.
[Current handoff](handoffs/BETA_DEPLOYMENT.md).

**Research compatibility amendment (2026-11-09 JST):** The Gemini request now
omits deprecated sampling configuration. All 67 focused Research checks and
Ruff pass, including SDK serialization against mock HTTP transport. Personal
GCP login is restored; current queue, private SQL and control-only storage
permissions were read back. The replacement API image and offline SDK wire
check pass. Full CI exposed test/lint mismatches that now pass locally; fresh
hosted follow-up is pending.
[Amendment](beta/research-20261109/README.md#compatibility-amendment).

**Research preparation checkpoint (2026-11-09 JST):** The user prioritized
Research questions and chose Gemini through Vertex AI. Four pinned images pass
build/image checks; disposable PostgreSQL16 verifies credential creation,
restricted grants and a saved cited-answer journey with synthetic data and
provider transport. [Activation review](beta/research-20261109/README.md) includes
the exact private controller, job, IAM, queue and runtime recovery proposals.
Research is not live: revision00017-kvz remains at100% traffic, model execution
off, Research queue PAUSED. New cloud scopes await specific activation approval.
Three-hour scheduling stays PAUSED; no legacy or scientific-data change.

**Live catalogue checkpoint (2026-11-05 JST):** Authenticated CTD, metagenome,
MUR regional SST and saved investigations are live on
`ocean-v1-beta-serving-00017-kvz` at 100% traffic. The latest increment removes
duplicate catalogue requests and repeated authority reads within an operation,
while preserving fresh access checks and payload verification. Initial discovery
still takes several seconds. ANEMONE/eDNA remains gated on its separate latency
and integrity acceptance; model/worker execution remains disabled. The three-hour
schedule remains paused. See the [current deployment handoff](handoffs/BETA_DEPLOYMENT.md)
and [latency receipt](beta/context-20261103/request-latency-20261105.md).
The latest plan adds local UI/UX work first and a fully isolated second GCP site.
P00 is accepted; C01 local validation was explicitly selected and completed on
2026-10-14 JST.
C02 was explicitly selected on 2026-10-14 JST and passed its software/synthetic
checks. C03 passed its local transaction-ordering and actual disposable PostgreSQL
acceptance. C04 now passes concurrent responsiveness, worker-lifetime, security
and cancellation acceptance. C05 passes embedding isolation, metagenome fidelity
and deterministic replacement-history acceptance. C06 passes strict generation/consumer acceptance. C07 passes CSV presentation/consumer acceptance; C08 passes catalogue contract/fixture acceptance; C09 is Complete for local snapshot/capture acceptance; C10 passes frozen CTD/metagenome adapter acceptance; C11 passes frozen SST product/coverage acceptance; C12 passes frozen canonical eDNA adapter acceptance; C13 passes scientific catalogue acceptance; C14 passes authenticated catalogue service acceptance; C15 passes local application-shell acceptance; C16 passes local catalogue-browser acceptance; C17 passes local investigation-persistence acceptance; C18 passes local interface acceptance and hosted delivery; C19 passes local controller acceptance and hosted delivery; C20 passes amended local acceptance and hosted delivery; C21 passes local acceptance and exact-source hosted delivery; C22 passes local acceptance and exact-source hosted delivery; C23 passes actual retained Linux/signature/release acceptance and exact-source hosted delivery; C24 passes offline configuration acceptance and exact-source hosted delivery; C25 local service/UI acceptance and exact-source hosted delivery are Complete; C26 local deterministic preparation and source-bound hosted software delivery are Complete; release acceptance remains not run. C27 local release preparation has subsequently completed; live release remains gated.
P00 and C01–C13 local work is authorized; the user also authorizes subsequent CXX local implementation after each readiness audit passes.
See [P00](handoffs/P00.md), [C01](handoffs/C01.md), [C02](handoffs/C02.md),
[C03](handoffs/C03.md), [C04](handoffs/C04.md), [C05](handoffs/C05.md), [C06](handoffs/C06.md), [C07](handoffs/C07.md), [C08](handoffs/C08.md), [C09](handoffs/C09.md) and [C10](handoffs/C10.md) handoffs for current evidence.

Current C23 delivery (Oct28 JST): **Complete.** Both actual retained synthetic
C22 approval -> reservation -> Linux scientific execution -> physical termination
signature -> independent capacity release cases pass. Actual owner suspension
after terminal denies publication while cleanup/release succeed. All 167 raw
worker members and independent DB snapshots pass full chain/wrapper/signature/
material/output/ledger audit; numeric pair agrees at 1e-12 and preserves int64.
[Completion](evidence/C23/completion-20261028.json). Accepted source f6f823b passes
[all four hosted jobs 40652395233](https://github.com/jarondlk/ocean-platform/actions/runs/40652395233):
6481 backend/622 gated skips/83.34%,315 actual PostgreSQL/16 expected
journal-host skips,930 v1/132 legacy frontend, both builds/typechecks/audits,
generated contracts and backup/restore. Full supported-runtime local/native and
actual Linux receipts remain distinct from hosted SQLite-capability skips.
All 236 actual worker source pins equal hosted/current source. VM, both private
PostgreSQL clusters and reverse tunnel are verified stopped; synthetic schemas/
roles cleared after verified export. No legacy/real-data/scientific-approval or
production-dispatch claim. C24 is ready for its configuration-only prerequisite
audit and is Not started. Scheduling stays PAUSED. [Handoff](handoffs/C23.md).

C24 preparation (2026-10-28 JST): the user proposed
`https://beta.oceaninfobio.com` for the independent overhaul site. The read-only
readiness audit reconciles 169 C20 source entries (19 intentional accepted
supersessions) and 236 C23 worker entries, with 370 distinct current source paths
matching accepted `f6f823b`. All 5,006 prior tracked evidence files and 42 unrelated
paths are preserved. [Readiness and development plan](C24_READINESS_AUDIT_2026-10-28.md)
is ready; implementation remains Not started. Independent session/OAuth/origin
checks, explicit v1 resources and offline renderer/runbook are planned. Real
auth hosting, Cloud Tasks adapter and live beta gates remain explicit. No DNS,
GCP or application-runtime change occurred. [C24 handoff](handoffs/C24.md).

Current C24 delivery (2026-10-28 JST): **Complete for offline configuration and
operator preparation.** Source `eeec2e1` passes [all four required hosted jobs](https://github.com/jarondlk/ocean-platform/actions/runs/40663077852):
6601 backend/622 gated skips/83.34% coverage, 315 actual PostgreSQL,
930 v1/132 legacy frontend, builds/typechecks/audits/generated contracts and
backup/restore. The 160 scoped local cases, Ruff, schema/example checks and
independent software review pass. All 15 C24 source/config/docs files match the
accepted hosted source; 370 prerequisite sources, original evidence and 42
unrelated paths are preserved. [Delivery](https://github.com/jarondlk/ocean-platform/blob/8f70cceb3a1a279d484a54d703530706c1a8af35/docs/plans/ocean-v1/evidence/C24/delivery.json).
The beta origin is a proposed configuration target. No DNS/cloud/OAuth/provider
validation, live adapter/deployment or data action occurred. Actual host/auth,
Cloud Tasks/outbox and supervisor implementations plus all live acceptance gates
remain pending. Production dispatch disabled; scheduler PAUSED. C25 local service/UI delivery is now Complete; see the current checkpoint below.
[Configuration](../../../deploy/gcp-v1/README.md), [handoff](handoffs/C24.md).

Current C25 delivery (2026-10-29 JST): **Complete for local service/UI acceptance and exact-source hosted software delivery.** Source `d882532` passes [all four required hosted jobs](https://github.com/jarondlk/ocean-platform/actions/runs/40799302862):6628 backend/623 gated skips/83.38% coverage;316 actual PostgreSQL;1051 v1/132 legacy frontend plus builds/typechecks/audits/generated contracts and native backup/restore. Proposal review/revision/exact approval, explicit durable execution projections, cancellation intent, validated outputs, scope-bearing bundles and C17 attachment are integrated. Historical execution survives a newer proposal-head token without weakening revision/hash/state checks. All354 implementation pins match accepted source;42 unrelated paths and original evidence/physical-source qualifications are preserved. Production start remains false and no implicit production port exists. No GCP/DNS/deployment/provider/model/real-data action occurred. C26 local preparation and hosted delivery subsequently completed; live hosting/auth, queue/worker/isolation and release gates remain separate. Scheduler PAUSED. [Handoff](handoffs/C25.md), [delivery](https://github.com/jarondlk/ocean-platform/blob/8f70cceb3a1a279d484a54d703530706c1a8af35/docs/plans/ocean-v1/evidence/C25/delivery.json).

Historical C26 readiness (2026-10-29 JST): **ready to begin local deterministic acceptance preparation; implementation was then Not started.** All 26 prerequisites reconcile 2,604 source entries/819 current paths with accepted C25 software `d882532`; 70 intentional superseded paths, original receipts and 42 protected unrelated paths are accounted for. C25's four required hosted jobs are green and unchanged suites are reused. The R01–R33/G0–G9 integrated matrix/scenarios and live protocol are next implementation work. Live hosting/auth, queue/worker integration, target configuration and 11 C24 live gates remain open; no GCP sign-in is needed for the local scope. Scheduler PAUSED. [Audit](C26_READINESS_AUDIT_2026-10-29.md), [handoff](handoffs/C26.md).

Original local implementation checkpoint: **C23 — Isolated Python execution preparation**. All393 scoped cases pass (292 new and101 existing regressions), Ruff passes, all17 new source/recipe/test files remain steady and946 prior source/1334 prior evidence files are preserved. Strict C22 byte/hash verification, non-executing supervisor, safe staging/output validation and fixed profile/offline image preparation are implemented. C23 remains In progress: actual runtime containment, durable integration, safe extraction and numerical acceptance remain pending. [Handoff](handoffs/C23.md), [original local checkpoint](https://github.com/jarondlk/ocean-platform/blob/8f70cceb3a1a279d484a54d703530706c1a8af35/docs/plans/ocean-v1/evidence/C23/checkpoint.json).

**C23 preparation hosted checks now pass:** source `b8e929e`, run39578854643,
5556 backend/275 gated skips/86.94% coverage,275 actual PostgreSQL,930 v1/132
legacy tests and all four required jobs. [Hosted receipt](https://github.com/jarondlk/ocean-platform/blob/8f70cceb3a1a279d484a54d703530706c1a8af35/docs/plans/ocean-v1/evidence/C23/hosted-preparation.json).
On2026-10-24 the authorized isolated project `ocean-v1-c23-20261024` and one
Linux/gVisor worker were created using the existing billing account. The pinned
scientific image was built offline and all22 packages verified. The worker had
a two-hour automatic STOP deadline. Authentication was restored onOct25; the
worker was verified stopped before restarting the same instance at18:04 JST.
The new actual STOP deadline is20:04 JST;24 original evidence files were exported.
The user authorized required
C23 spending using existing billing; a new budget amount is not a missing user
decision. [Worker record](C23_GCP_TEST_WORKER_PLAN.md).

Source `816c8c9` fixes the Next.js production advisories and passes all four
required hosted jobs in [run40070175545](https://github.com/jarondlk/ocean-platform/actions/runs/40070175545).
[Hosted dependency receipt](https://github.com/jarondlk/ocean-platform/blob/8f70cceb3a1a279d484a54d703530706c1a8af35/docs/plans/ocean-v1/evidence/C23/dependency-hosted.json). New durable
journal, trusted guest init, real adapter and operator acceptance harness pass
388 combined local cases, Ruff and shell syntax checks on unchanged source;
independent reviews and the mount-recovery amendment are retained in
[the new receipt](https://github.com/jarondlk/ocean-platform/blob/8f70cceb3a1a279d484a54d703530706c1a8af35/docs/plans/ocean-v1/evidence/C23/operator-local-20261025-amendment01/verification.json).
All1334 prior evidence paths remain unchanged; four dependency supersessions and
the preserved preexisting deployment-template edit are explicitly recorded.
No actual containment or numerical acceptance
is claimed, and C22 dispatch/release remains gated. Scheduled continuation stays PAUSED.

Previous delivered implementation: **C22 — Experiment proposals and frozen exports**. Source66b4106 is committed/pushed; [exact-source hosted CI](https://github.com/jarondlk/ocean-platform/actions/runs/39539257759) passes5264 backend/275 gated skips/86.70% coverage,275 actual PostgreSQL cases,930 v1/132 legacy tests, both builds/typechecks/audits, generated contracts and backup/restore. [Delivery receipt](https://github.com/jarondlk/ocean-platform/blob/8f70cceb3a1a279d484a54d703530706c1a8af35/docs/plans/ocean-v1/evidence/C22/delivery.json). C23 readiness followed that pushed delivery metadata checkpoint; its completed delivery is recorded above.

Previous delivered implementation: **C19 — Agent exploration controller**. Source4618188 is committed/pushed; [exact-source hosted CI](https://github.com/jarondlk/ocean-platform/actions/runs/39154765984) passes:4561 backend/187 gated skips/86.08%,187 actual PostgreSQL,673 v1/132 legacy frontend, both builds/typechecks/audits, generated checks, migration/idempotence and isolated backup/restore. [Handoff](handoffs/C19.md), [contract](C19_AGENT_CONTROLLER_CONTRACT.md), [delivery receipt](https://github.com/jarondlk/ocean-platform/blob/8f70cceb3a1a279d484a54d703530706c1a8af35/docs/plans/ocean-v1/evidence/C19/delivery.json). C20 readiness follows delivery.

Previous delivered implementation: **C16 — Complete catalogue browser**. **3,895 backend/127 gated skips/84.87% coverage;510 v1 tests, typecheck/build, nine generated checks;134 actual HTTP/tool parity cases; all51 canonical objects through parents;100000-object client/HTTP reachability and manual browser keyboard/accessibility-tree checks pass.** Source `4981642` is committed/pushed with [passing exact-source hosted CI](https://github.com/jarondlk/ocean-platform/actions/runs/39080160597):3886 backend/85.57%,127 actual PostgreSQL,510 v1/132 legacy tests and both typechecks/builds/audits. [Delivery receipt](https://github.com/jarondlk/ocean-platform/blob/8f70cceb3a1a279d484a54d703530706c1a8af35/docs/plans/ocean-v1/evidence/C16/delivery.json). [Handoff](handoffs/C16.md), [contract](C16_CATALOGUE_BROWSER_CONTRACT.md), [browser observations](https://github.com/jarondlk/ocean-platform/blob/8f70cceb3a1a279d484a54d703530706c1a8af35/docs/plans/ocean-v1/evidence/C16/browser-qa.md). Spoken screen-reader/independent user validation and production capacity are not claimed.

Previous delivered implementation: **C15 — New application shell**. **2,391 required; 3,823 backend/127 gated skips/84.79% coverage; 249 v1 tests, typecheck/build, nine generated checks and local browser/keyboard gates pass.** Trusted current identity, explicit preview isolation and presentation-only storage. [Handoff](handoffs/C15.md), [contract](C15_APPLICATION_SHELL_CONTRACT.md), [receipt](https://github.com/jarondlk/ocean-platform/blob/8f70cceb3a1a279d484a54d703530706c1a8af35/docs/plans/ocean-v1/evidence/C15/verification.json). Source `7b1659c` is committed/pushed with [passing hosted CI](https://github.com/jarondlk/ocean-platform/actions/runs/38923128922): **3,814 backend/85.49% coverage,127 actual PostgreSQL,249 v1/132 legacy frontend tests and both builds/typechecks/audits**. [Delivery receipt](https://github.com/jarondlk/ocean-platform/blob/8f70cceb3a1a279d484a54d703530706c1a8af35/docs/plans/ocean-v1/evidence/C15/delivery.json).

Earlier delivered implementation: **C14 — Catalogue service and tools**. **2,367 required tests; 3,799 backend/127 gated skips/84.75% coverage; 274 new cases; nine generated checks**. [Handoff](handoffs/C14.md), [contract](C14_CATALOGUE_SERVICE_CONTRACT.md), [receipt](https://github.com/jarondlk/ocean-platform/blob/8f70cceb3a1a279d484a54d703530706c1a8af35/docs/plans/ocean-v1/evidence/C14/verification.json). Source `19ba911` is committed/pushed with [passing hosted CI](https://github.com/jarondlk/ocean-platform/actions/runs/38916279621): **3,790 backend/85.45% coverage, 127 actual PostgreSQL and both frontend gates**. [Delivery receipt](https://github.com/jarondlk/ocean-platform/blob/8f70cceb3a1a279d484a54d703530706c1a8af35/docs/plans/ocean-v1/evidence/C14/delivery.json).

C13 — Scientific catalogue sections. Local acceptance: **1,991 required; 3,525 backend/127 gated PostgreSQL skips/84.50% coverage; nine generated checks**. Read [handoff](handoffs/C13.md), [contract](C13_SCIENTIFIC_CATALOGUE_CONTRACT.md) and [receipt](https://github.com/jarondlk/ocean-platform/blob/8f70cceb3a1a279d484a54d703530706c1a8af35/docs/plans/ocean-v1/evidence/C13/verification.json). Final source `98c2769` is committed/pushed with [passing hosted CI](https://github.com/jarondlk/ocean-platform/actions/runs/38876797068): **3,516 backend/85.22% coverage, 127 actual PostgreSQL, 163 v1/132 legacy frontend tests and both builds/typechecks/audits**. [Delivery receipt](https://github.com/jarondlk/ocean-platform/blob/8f70cceb3a1a279d484a54d703530706c1a8af35/docs/plans/ocean-v1/evidence/C13/delivery.json).

C12 — eDNA adapter. Local acceptance: **1,646 required; 3,220 backend/127 gated PostgreSQL skips/84.11% coverage; 82 actual PostgreSQL; 163 v1 tests and eight generated checks**. Read [handoff](handoffs/C12.md), [contract](C12_EDNA_ADAPTER_CONTRACT.md) and [receipt](https://github.com/jarondlk/ocean-platform/blob/8f70cceb3a1a279d484a54d703530706c1a8af35/docs/plans/ocean-v1/evidence/C12/verification.json). Source `d3ef699` is committed/pushed with [passing exact-source hosted CI](https://github.com/jarondlk/ocean-platform/actions/runs/38845253029): **3,211 backend/84.85% coverage, 127 actual PostgreSQL cases, 163 v1/132 legacy frontend tests and both typechecks/builds/audits**. [Delivery receipt](https://github.com/jarondlk/ocean-platform/blob/8f70cceb3a1a279d484a54d703530706c1a8af35/docs/plans/ocean-v1/evidence/C12/delivery.json).

C11 — SST adapter. Local acceptance is complete: 966 required tests; full backend 2,829 passed/84 gated PostgreSQL skips, 83.29% coverage. Read [the handoff](handoffs/C11.md), [contract](C11_SST_ADAPTER_CONTRACT.md) and [receipt](https://github.com/jarondlk/ocean-platform/blob/8f70cceb3a1a279d484a54d703530706c1a8af35/docs/plans/ocean-v1/evidence/C11/verification.json). Source `41cd876` is committed/pushed; [exact-source hosted CI](https://github.com/jarondlk/ocean-platform/actions/runs/38744193298) passes: 2,820 backend tests/84.04% coverage, 84 actual PostgreSQL cases and both frontend gates. [Delivery receipt](https://github.com/jarondlk/ocean-platform/blob/8f70cceb3a1a279d484a54d703530706c1a8af35/docs/plans/ocean-v1/evidence/C11/delivery.json).

C10 — CTD and metagenome adapters: Committed/pushed as `c3d5b8b`; [hosted CI passes](https://github.com/jarondlk/ocean-platform/actions/runs/38731722030). [Delivery receipt](https://github.com/jarondlk/ocean-platform/blob/8f70cceb3a1a279d484a54d703530706c1a8af35/docs/plans/ocean-v1/evidence/C10/delivery.json) records 2,570 backend tests/83.68% coverage, 84 actual PostgreSQL cases and both frontend gates. Read [C10 handoff](handoffs/C10.md), [contract](C10_ADAPTER_CONTRACT.md) and [receipt](https://github.com/jarondlk/ocean-platform/blob/8f70cceb3a1a279d484a54d703530706c1a8af35/docs/plans/ocean-v1/evidence/C10/verification.json).

C09 — Immutable catalogue snapshots: Committed/pushed as `9214bbe`; [hosted CI passes](https://github.com/jarondlk/ocean-platform/actions/runs/38703483565). [Delivery receipt](https://github.com/jarondlk/ocean-platform/blob/8f70cceb3a1a279d484a54d703530706c1a8af35/docs/plans/ocean-v1/evidence/C09/delivery.json) records 2,460 backend tests/83.39% coverage, 84 actual PostgreSQL cases and both frontend gates. Read [the snapshot contract](C09_SNAPSHOT_CONTRACT.md) and [local receipt](https://github.com/jarondlk/ocean-platform/blob/8f70cceb3a1a279d484a54d703530706c1a8af35/docs/plans/ocean-v1/evidence/C09/verification.json).
C08 is committed/pushed as `6d20a75` with [passing hosted CI](https://github.com/jarondlk/ocean-platform/actions/runs/38695834706);
[local receipt](https://github.com/jarondlk/ocean-platform/blob/8f70cceb3a1a279d484a54d703530706c1a8af35/docs/plans/ocean-v1/evidence/C08/verification.json), [delivery receipt](https://github.com/jarondlk/ocean-platform/blob/8f70cceb3a1a279d484a54d703530706c1a8af35/docs/plans/ocean-v1/evidence/C08/delivery.json).
C07 is committed/pushed as `1195796` with [passing hosted CI](https://github.com/jarondlk/ocean-platform/actions/runs/38670737411);
[local source receipt](https://github.com/jarondlk/ocean-platform/blob/8f70cceb3a1a279d484a54d703530706c1a8af35/docs/plans/ocean-v1/evidence/C07/verification.json), [delivery receipt](https://github.com/jarondlk/ocean-platform/blob/8f70cceb3a1a279d484a54d703530706c1a8af35/docs/plans/ocean-v1/evidence/C07/delivery.json).
C06 local acceptance and source hashes are recorded in [its receipt](https://github.com/jarondlk/ocean-platform/blob/8f70cceb3a1a279d484a54d703530706c1a8af35/docs/plans/ocean-v1/evidence/C06/verification.json).
C05 is committed/pushed as `fd8f520`; its original local source receipt is preserved.
[The delivery and C06 readiness audit](C06_READINESS_AUDIT_2026-10-15.md) records
passing hosted CI and confirms that C06 can start after explicit selection.
P00 passed its local UX/user-review gate; C01 passed its offline scope-validation
checks. C02 passed its synthetic scientific-processing and eligibility checks.
Real-data regeneration and review remain outstanding. C03 fixes atomic hold/deletion
ordering and passes 12 actual PostgreSQL cases; its disposable server is stopped.
Later implementation requires prerequisite evidence;
any component can be planned now. Work stays on overhaul, with main and legacy
production unchanged. See [site separation](SITE_SEPARATION.md) and
[UI/UX brief](UI_UX_BRIEF.md).

Current C26 delivery (2026-11-01 JST): **Complete for local deterministic preparation and source-bound hosted software delivery.** Original functional source `e0874e0` passes 1,604 local tests, all 43 R01–R33/G0–G9 preparation rows, all 11 actual shared-service scenarios, matched controller comparison and the complete 100,000-dataset traversal. Browser QA records 707 requests/204 unchanged pins and passing functional journeys, with open P2 D26-07 for concurrent-worker automatic first-history latency and explicit reload recovery. Accepted source `afe9cb2` passes [all four required hosted jobs](https://github.com/jarondlk/ocean-platform/actions/runs/41175282249): 6,712 backend passes (1 isolated scale + 17 integration + 6,694 remaining), 626 explicit skips, 83.64% combined coverage; 318 actual PostgreSQL cases/16 expected capability skips plus backup/restore; 1,051 v1/132 legacy frontend tests plus builds/typechecks/audits. The user extended only the backend job timeout from 60 to 90 minutes after the prior 60-minute cancellation. The workflow-only overlay preserves all 843 non-workflow source paths, original functional/browser identities, 5,141 original receipts and 42 protected paths. Prior exit-139 logs remain retained and their exact cause is unknown. `release_accepted=false`; all live gates remain explicit. Scheduler PAUSED; C27 local preparation subsequently completed, with live release gates retained. [Report](C26_IMPLEMENTATION_REPORT_2026-10-30.md), [delivery](https://github.com/jarondlk/ocean-platform/blob/8f70cceb3a1a279d484a54d703530706c1a8af35/docs/plans/ocean-v1/evidence/C26/delivery.json), [defects](C26_DEFECT_REGISTER_2026-10-30.md), [handoff](handoffs/C26.md).

| Component | State | Checkpoint | Validation | Handoff |
|---|---|---|---|---|
| [P00 — Local UI and UX prototype](components/P00-local-ui-prototype.md) | Complete | Accepted 2026-10-14; Pipeline & jobs omitted as requested | Typecheck, 27 tests and static build pass; scoped UX review plus final admin/keyboard checks; source and screenshots recorded | [P00](handoffs/P00.md) |
| [C01 — Scientific scope validation](components/C01-scientific-scope.md) | Complete | Shared scope contract; exact/synthesis/executor parity and saved receipts | 319 tests pass; Ruff and diff checks pass; [verified source receipt](https://github.com/jarondlk/ocean-platform/blob/8f70cceb3a1a279d484a54d703530706c1a8af35/docs/plans/ocean-v1/evidence/C01/verification.json) | [C01](handoffs/C01.md) |
| [C02 — Derived scientific evidence](components/C02-derived-scientific-evidence.md) | Complete | F02/F04/F05 fixed; frozen input receipts, review gate, retained history and supersession | Required suites and composite C01/consumer regressions pass; Ruff/diff pass; [receipt](https://github.com/jarondlk/ocean-platform/blob/8f70cceb3a1a279d484a54d703530706c1a8af35/docs/plans/ocean-v1/evidence/C02/verification.json) | [C02](handoffs/C02.md) |
| [C03 — Retention integrity](components/C03-retention-integrity.md) | Complete | Atomic predicate DELETE/hold UPDATE; committed count/audit parity; preserved held/dependent evidence; isolated server stopped | 35 required; 93 with auth/security; 12 actual PostgreSQL cases pass; full suite 1,684 passed, 51 expected gated skips; [receipt](https://github.com/jarondlk/ocean-platform/blob/8f70cceb3a1a279d484a54d703530706c1a8af35/docs/plans/ocean-v1/evidence/C03/verification.json) | [C03](handoffs/C03.md) |
| [C04 — Authentication responsiveness](components/C04-authentication-responsiveness.md) | Complete | Complete auth/limiter operations offloaded; worker-owned resources; security and both cancellation styles; independent review passes | 87 required; full suite 1,705 passed, 51 expected PostgreSQL skips, 81.46% coverage; Ruff/preservation pass; [receipt](https://github.com/jarondlk/ocean-platform/blob/8f70cceb3a1a279d484a54d703530706c1a8af35/docs/plans/ocean-v1/evidence/C04/verification.json) | [C04](handoffs/C04.md) |
| [C05 — Retrieval correctness](components/C05-retrieval-correctness.md) | Complete | Explicit query embedding identity; named Kraken/MetaEuk mapping; deterministic immutable replacements and preserved history; deferred rebuild runbook | 142 required; 12 actual C05 PostgreSQL cases; 39 existing PostgreSQL regressions; full suite 1,806 passed/63 gated skips, 81.77% coverage; [receipt](https://github.com/jarondlk/ocean-platform/blob/8f70cceb3a1a279d484a54d703530706c1a8af35/docs/plans/ocean-v1/evidence/C05/verification.json) | [C05](handoffs/C05.md) |
| [C06 — Model runtime contract](components/C06-model-runtime.md) | Complete | Typed immutable generation result; strict ordinary/structured completion; API/planner usage/timing and safe failure receipts | 230 required; 24 actual-adapter/API/SQLite/planner cases; full suite 1,937 passed/63 gated skips, 81.81% coverage; 39 actual PostgreSQL regressions; [receipt](https://github.com/jarondlk/ocean-platform/blob/8f70cceb3a1a279d484a54d703530706c1a8af35/docs/plans/ocean-v1/evidence/C06/verification.json) | [C06](handoffs/C06.md) |
| [C07 — Export safety](components/C07-export-safety.md) | Complete | One shared policy per language; safe strings/headers, typed numeric signs; existing CSV dialects and source data preserved | 196 required server tests; 47 shared cases; 132 legacy/76 v1 frontend tests and both builds/typechecks; full backend 2,121 passed/63 gated skips, 81.85% coverage; [receipt](https://github.com/jarondlk/ocean-platform/blob/8f70cceb3a1a279d484a54d703530706c1a8af35/docs/plans/ocean-v1/evidence/C07/verification.json) | [C07](handoffs/C07.md) |
| [C08 — Catalogue contracts and fixtures](components/C08-catalogue-contracts.md) | Complete | Versioned Python/TS envelopes, additive prototype boundary, source-qualified fixtures and exhaustive canonical inventory | 274 required tests; 162 v1 tests/typecheck/build; 100,000 datasets; 10,398 parity cases; full backend 2,314 passed/63 gated skips, 82.28% coverage; [receipt](https://github.com/jarondlk/ocean-platform/blob/8f70cceb3a1a279d484a54d703530706c1a8af35/docs/plans/ocean-v1/evidence/C08/verification.json) | [C08](handoffs/C08.md) |
| [C09 — Immutable catalogue snapshots](components/C09-catalogue-snapshots.md) | Complete | Content-addressed exports, bounded consistent capture, references/holds/revocation and synthetic quarantine | 206 required; 21 actual PostgreSQL; backend 2,469 passed/84 gated skips, 82.60% coverage; [receipt](https://github.com/jarondlk/ocean-platform/blob/8f70cceb3a1a279d484a54d703530706c1a8af35/docs/plans/ocean-v1/evidence/C09/verification.json) | [C09](handoffs/C09.md) |
| [C10 — CTD and metagenome adapters](components/C10-ctd-metagenome-adapters.md) | Complete | Source-qualified frozen Parquet inputs; exact scoped operations and reproducible C08/C09 integration | 680 required; backend 2,579 passed/84 gated skips, 82.90% coverage; [receipt](https://github.com/jarondlk/ocean-platform/blob/8f70cceb3a1a279d484a54d703530706c1a8af35/docs/plans/ocean-v1/evidence/C10/verification.json) | [C10](handoffs/C10.md) |
| [C11 — SST adapter](components/C11-sst-adapter.md) | Complete | Product-separated frozen observations; exact scoped operations, sampling-aware coverage and reproducibility | 966 required; backend 2,829 passed/84 gated skips, 83.29% coverage; [receipt](https://github.com/jarondlk/ocean-platform/blob/8f70cceb3a1a279d484a54d703530706c1a8af35/docs/plans/ocean-v1/evidence/C11/verification.json) | [C11](handoffs/C11.md) |
| [C12 — eDNA adapter](components/C12-edna-adapter.md) | Complete | Frozen canonical eDNA; shared SQL predicates; qualified raw/eligible full-population operations | 1,646 required; backend 3,220/127 gated skips, 84.11%; 82 actual PostgreSQL; [receipt](https://github.com/jarondlk/ocean-platform/blob/8f70cceb3a1a279d484a54d703530706c1a8af35/docs/plans/ocean-v1/evidence/C12/verification.json) | [C12](handoffs/C12.md) |
| [C13 — Analyses statistics metadata relationships](components/C13-scientific-catalogue-sections.md) | Complete | Final frozen scientific catalogue and legacy-method eligibility | 1,991 required; backend 3,525/127 gated skips, 84.50%; [final receipt](https://github.com/jarondlk/ocean-platform/blob/8f70cceb3a1a279d484a54d703530706c1a8af35/docs/plans/ocean-v1/evidence/C13/method-alias-amendment/verification.json) | [C13](handoffs/C13.md) |
| [C14 — Catalogue service and tools](components/C14-catalogue-service-tools.md) | Complete | Service/routes/tools, exhaustive traversal and boundary hardening | 2,367 required; backend 3,799/127 gated skips, 84.75%; 274 new cases | [C14](handoffs/C14.md) |
| [C15 — New application shell](components/C15-application-shell.md) | Complete | Trusted runtime shell, preview isolation, browser gates and hosted delivery | 2,391 required; backend3,823/127skips84.79%; frontend249tests/typecheck/build; nine generated checks | [C15](handoffs/C15.md) |
| [C16 — Complete catalogue browser](components/C16-catalogue-browser.md) | Complete | Explicit discovery and service tree/list/inspector; protected-view invalidation | 3,895 backend/127 gated skips/84.87%;510 v1;134 actual wire parity;100000 reachability; browser gates pass | [C16](handoffs/C16.md) |
| [C17 — Investigation persistence](components/C17-investigation-persistence.md) | Complete | All3 local checkpoints; source39bb811 hosted delivery complete | 4187 backend/187 gated skips/85.08%;60 actual PostgreSQL;155 affected API; protected files and683 older evidence unchanged | [C17](handoffs/C17.md) |
| [C18 — Chat and Workspace interface](components/C18-chat-workspace.md) | Complete | All3 local checkpoints and source596d871 hosted delivery pass | 4214 backend/187 skips/85.08%;673 frontend; strict builds/typechecks; actual C17/C16 browser and account/refresh checks | [C18](handoffs/C18.md) |
| [C19 — Agent exploration controller](components/C19-agent-controller.md) | Complete | All3 local checkpoints and source4618188 hosted delivery pass | 4570 backend/187 gated skips/85.43%;356 new cases/164 compatibility;9 generated checks; actual synthetic C14/C17 and100000 backend | [C19](handoffs/C19.md) |
| [C20 — Durable research execution](components/C20-durable-execution.md) | Complete | Original checkpoints plus pagination amendment; sourcea149239 hosted delivery passes | Local 4847 backend/231 skips/85.64%, 104 actual PG, 805 v1; hosted 4838 backend/231 actual PG/805 v1/132 legacy | [C20](handoffs/C20.md) |
| [C21 — Evidence and answer synthesis](components/C21-evidence-synthesis.md) | Complete | Source567684b exact-source hosted delivery passes; original receipts and workflow-only amendment retained | Hosted5031 backend/254 gated skips/86.48%;254 actual PG;930 v1/132 legacy, builds/typechecks/audits/generated contracts and backup/restore pass | [C21](handoffs/C21.md) |
| [C22 — Experiment proposals and frozen exports](components/C22-experiment-proposals.md) | Complete | Source66b4106 exact-source hosted CI39539257759 and delivery receipt pass |5273 backend/275 gated skips/86.14%;148 actual PG, independent reviews, strict nine-action HTTP; original receipts/qualifications retained | [C22](handoffs/C22.md) |
| [C23 — Isolated Python execution](components/C23-python-sandbox.md) | Complete | Both actual retained Linux cases and raw audit pass; f6f823b hosted green: 6481 backend, 315 PostgreSQL, 930 v1, 132 legacy | Owner suspension denies publication; physical proofs release capacity; resources stopped. Unsupported crash/reboot/queued cases retain capacity; scientific approval and production dispatch remain separate | [C23](handoffs/C23.md) |
| [C24 — Isolated GCP site and worker configuration](components/C24-gcp-worker-configuration.md) | Complete | Independent offline schema/renderer/templates, isolation matrix and operator runbook | 160 scoped local cases; eeec2e1 all four hosted jobs pass; provider/live deployment gates remain closed | [C24](handoffs/C24.md) |
| [C25 — Experimental Workspace interface](components/C25-experimental-workspace.md) | Complete | d882532 exact-source hosted delivery; local review/progress/results and historical-read acceptance | 6628 backend/623 skips/83.38%;316 actual PG;1051 v1/132 legacy;354 source pins; live gates explicit | [C25](handoffs/C25.md) |
| [C26 — System acceptance and evaluation](components/C26-system-acceptance.md) | Complete | Local preparation and source-bound hosted delivery; release remains gated | 1,604 local tests; 43 preparation rows; 100k inventory; 707 browser requests; hosted 6,712 backend/83.64%, 318 PostgreSQL, 1,051 v1/132 legacy frontend; open P2 disclosed | [C26](handoffs/C26.md) |
| [C27 — Release preparation and rollback](components/C27-release-readiness.md) | Complete | Local release package, exact requirement/gate manifest and disposable rehearsals; not ready to deploy | 20 native migration checks;58table hashes preserved;11targeted+5baseline cases;844accepted sources/5,368prior receipts/42protected paths;20operational gates+P2remain | [C27](handoffs/C27.md) |

## Updating this ledger

Use Not started, In progress, Blocked, Ready for review or Complete. Before
changing a state, read the actual checkout and prerequisite handoffs. Record the
latest checkpoint, evidence and exact next action here and in the component's
handoff. Add the handoff link only after that file exists. Keep the specification's
status line aligned. Required checks that are unavailable remain visible gates;
synthetic success does not imply scientific, cloud or release acceptance.

The user authorized verification and branch delivery on 2026-10-14 JST.
[The delivery audit](DELIVERY_AUDIT_2026-10-14.md) records two additional fixes,
the clean candidate suite and current source hashes. Component acceptance receipts
remain historical; that C01/C02 audit does not imply later implementation or deployment.

C03 and the readiness audit are checkpointed as `9a2d225`. The user explicitly
approved pending C03/C04 commits and pushes to origin/overhaul on 2026-10-15 JST,
resolving the prior automatic-review rejection. C03/C04 are delivered, and hosted CI passes for source `276540f` (1,714 backend
tests, 82.28% coverage, both frontends and 51 actual PostgreSQL cases). The C03
fixture now verifies the exact job-owned Docker address in CI; local safety
checks remain intact. See [C05 readiness/delivery audit](C05_READINESS_AUDIT_2026-10-15.md).
Older unrelated audit/benchmark work remains outside this delivery.

P00 has passed only G8, the local UX direction gate. No code revision has passed
the full v1 acceptance map. See [SETUP_RECEIPT.md](SETUP_RECEIPT.md)
for document validation only, and [ACCEPTANCE_MAP.md](ACCEPTANCE_MAP.md) for future checks.

C05 local acceptance includes independent source/acceptance review and two
idempotent upserts into a fresh owned PostgreSQL database. Both disposable servers
are stopped and all C05 fixture schemas removed. The read-only serving inventory
identifies 82 affected legacy documents; [rebuild instructions](C05_REBUILD_RUNBOOK.md)
are deferred. Real files, live stores and providers were not regenerated/called.
C05 hosted CI passes for `fd8f520`: 1,797 backend tests, 82.60% coverage,
both frontends, 63 actual PostgreSQL cases and backup/restore. The 63 broad-suite
PostgreSQL skips are covered by separate hosted integration steps. C06 was then explicitly selected after checkpoint `44c85b9`; its 99-test baseline
and offline F07 probes establish readiness. Current implementation acceptance
is recorded in [its handoff](handoffs/C06.md).

C06 ordinary/structured adapters and strict string wrappers now reject limits,
refusal, malformed/missing/unknown termination. Results preserve measured monotonic
duration and optional actual usage; incomplete parseable JSON cannot execute plans.
Independent review passes. Existing model/provider configuration, retry budgets,
embedding methods and real data remain unchanged. C06 is committed/pushed as `27d76c9`; hosted CI passes: 1,928 backend tests,
82.64% coverage, both frontends, 63 actual PostgreSQL cases and backup/restore.
See [delivery receipt](https://github.com/jarondlk/ocean-platform/blob/8f70cceb3a1a279d484a54d703530706c1a8af35/docs/plans/ocean-v1/evidence/C06/delivery.json). The local receipt remains historical.
C07 was explicitly selected; see [its handoff](handoffs/C07.md). C08 was subsequently selected; see its handoff.

C07 local acceptance is complete. Its intended changes supersede only the four
P00 CSV consumer/test files documented in the C07 receipt; the historical P00
receipt and remaining 32 files stay intact. All 30 older unrelated files, 7 real
scientific artifacts and 2 serving files are preserved. Original structured
records and immutable publication bundle bytes remain unchanged. Delivery and
hosted CI pass as `1195796`: 2,112 backend tests/82.67% coverage,
132 legacy/76 v1 tests, both frontend builds/typechecks and production dependency
audits, 63 PostgreSQL cases, idempotent upsert and isolated backup/restore.
The nine older unrelated local tests are excluded from delivery. C08 was subsequently selected; see its handoff.

C08 was explicitly selected on 2026-10-15 JST. P00/C01 prerequisites and C07
source receipts match the accepted checkout (including the four intentional
C07 P00 export updates). Baseline compatibility passes 81 tests. C08 implements
contracts and synthetic fixtures only; C09 and real catalogue services remain
unselected. See [handoff](handoffs/C08.md).

C08 local acceptance is complete: 2,314 backend tests/82.28% coverage,
274 required compatibility/contract tests and 162 v1 tests plus typecheck/build.
The 100,000-dataset fixture traverses all 200 pages, and 10,398 cross-runtime
cases have zero acceptance/normalization mismatches. All current P00/C01/C07
source hashes, scientific/serving files and unrelated work remain unchanged.
[Contract guide](C08_CATALOGUE_CONTRACT.md), [receipt](https://github.com/jarondlk/ocean-platform/blob/8f70cceb3a1a279d484a54d703530706c1a8af35/docs/plans/ocean-v1/evidence/C08/verification.json).
Hosted delivery passes as `6d20a75`: 2,305 backend tests/83.09%
coverage, both frontends (132 legacy/162 v1), 63 actual PostgreSQL cases, idempotent
upsert and isolated backup/restore. The local receipt remains historical;
[delivery evidence](https://github.com/jarondlk/ocean-platform/blob/8f70cceb3a1a279d484a54d703530706c1a8af35/docs/plans/ocean-v1/evidence/C08/delivery.json) is separate. C09 is unselected.

C09 readiness is verified: C03/C08 source receipts match, 51 baseline tests and
246 prerequisite regressions pass, and generated contracts are current. See
[C09 readiness audit](C09_READINESS_AUDIT_2026-10-15.md). C09 was subsequently selected and is Complete locally; see [its handoff](handoffs/C09.md) and [snapshot contract](C09_SNAPSHOT_CONTRACT.md). C10 remains unselected.

C09 was explicitly selected on 2026-10-15 JST after readiness checkpoint
`631bb0a`. Implement local immutable snapshots, bounded consistent source capture,
reference/hold/revocation behavior and synthetic transfer verification. No C10,
actual data transfer, legacy store access, cloud/provider or deployment work.
See [handoff](handoffs/C09.md).

C18 local interface acceptance and exact-source hosted delivery are complete. C18 was automatically selected after [98-entry prerequisite readiness](https://github.com/jarondlk/ocean-platform/blob/8f70cceb3a1a279d484a54d703530706c1a8af35/docs/plans/ocean-v1/evidence/c18-readiness-2026-10-18/verification.json) and C17 hosted delivery. [Current C18 handoff](handoffs/C18.md).

Historical C19 attempt before CI budget amendment: sourcea38b181 CI reached98percent
without a reported failure before its20-minute job timeout. A verified CI-only
amendment increases that job to30minutes with all13 application/test sources
unchanged; the subsequent exact-source hosted run passes. [Amendment](https://github.com/jarondlk/ocean-platform/blob/8f70cceb3a1a279d484a54d703530706c1a8af35/docs/plans/ocean-v1/evidence/C19/ci-budget-amendment/verification.json).

Scheduled continuation is PAUSED at the user’s request on2026-10-21 JST. C23 was later manually selected after readiness; the user confirmed no existing Linux/gVisor host and real execution must remain gated.

On2026-10-23, the user authorized GCP setup for C23. This supersedes the earlier
no-provisioning authorization boundary for the isolated test worker; original
receipts remain historical. It does not resume the scheduler or pass any real
runtime/scientific gate. Working sign-in, target/billing and spending limits are
required configuration before provisioning; see the worker plan above.


Historical C27 entry checkpoint (2026-11-01 JST): readiness passes against C26 closure `a69eb57` / accepted software `afe9cb2`: 844 source paths, 18 C26 proof hashes, 5,368 prior receipt files, 42 protected paths and actual single migration head `20261027_0021`. User selected implementation. Local release manifest/operator/transfer runbooks and disposable migration/history/drain/rollback rehearsals are In progress. The 5 baseline migration/template checks pass; the unsupported full-base offline SQL export is preserved as a historical reflection limitation, with supported exact spans/native upgrades under verification. All 20 operational gates and open P2 D26-07 remain; no deployment, cloud/provider/real-data action or tag/release publication. Scheduler PAUSED. [Readiness](C27_READINESS_AUDIT_2026-11-01.md), [release package](C27_RELEASE_PREPARATION.md), [handoff](handoffs/C27.md).


Current C27 delivery (2026-11-01 JST): **Complete for local release preparation; not ready to deploy.** The `v1.0.0-rc.1` document label binds accepted runtime `afe9cb2` and C26hostedCI41175282249 without a tag/image/release. Exact43masterrows/10local criteria/20unchanged pending operational gates, independenttargetworksheet, flags and operator/transfer/recovery runbooks are assembled. NativePostgreSQL20checks pass with schema/history preservation, controlled failure/retry and refused populated downgrade; supportedoffline0013/0016spans are qualified, fullbaseoffline reflection failure retained. Actual shared-stack dispatchdrain/full-off/restore/cancel/ACKloss checks preserve58table hashes;11targeted and5baseline tests pass. All844accepted source paths,5,368prior receipts and42protected paths remain unchanged. All90package artifacts verify; source-bound C26runtimeCI is reused rather than rerun for operator/evidence-only changes. OpenP2 D26-07 and all20operational gates remain. SchedulerPAUSED; no cloud/provider/real-data/deployment/tag/publication action. No further numbered component starts. [Release package](C27_RELEASE_PREPARATION.md), [verification](https://github.com/jarondlk/ocean-platform/blob/8f70cceb3a1a279d484a54d703530706c1a8af35/docs/plans/ocean-v1/evidence/C27/verification.json), [handoff](handoffs/C27.md).


Beta follow-on preparation (2026-11-01 JST): **offline preparation complete; runtime implementation/cloud setup not started.** User will sign in later. Actual host, research delivery/outbox and experiment admission/port/supervisor gaps are mapped to ordered checkpoints. Separate cloud worksheet retains67pending inputs and8proposed region/names; no live values inferred.21inspected source pins, all844accepted runtime/configuration paths and90C27artifacts remain unchanged. All20operational gates and P2 D26-07 remain. No GCP/login/deployment/data/provider action; schedulerPAUSED. [Preparation](beta/PREPARATION.md), [cloud plan](beta/CLOUD_PLAN.md), [handoff](handoffs/BETA_PREPARATION.md).


Current beta deployment continuation (2026-11-02 JST): **isolated cloud foundation verified; authenticated host/API software locally accepted; public beta not deployed.** Independent Tokyo project `ocean-v1-beta-20261101`, beta-only ¥50,000 all-service alert and ¥3,000 Cloud Run cap are saved. Twenty empty registry/network/identity/storage/secret/paused-queue operations verify; the unused default Compute Editor grant was removed only in beta. No paid runtime/image/DNS/secret value/data/dispatch is created yet. Backend35+9 native checks, host50+1 actual HTTP, static1051regressions/typecheck/build/audit pass.841 accepted paths remain unchanged;3 intentional supersessions and36 additive app files are audited;5368 prior evidence/90 C27 artifacts/42 protected paths preserved. Fresh five-job CI is pending for the new app checkpoint. Container packaging, actual JPY quotes, OAuth/account enrollment and private DB/ingress/provider wiring remain. All20 live gates andP2 D26-07 stay open; scheduler PAUSED. [Current handoff](handoffs/BETA_DEPLOYMENT.md). Earlier offline-preparation/no-cloud entries describe their historical checkpoints.


Beta cloud progress (2026-11-02 JST): app50566b7 and packaging7924a28 pushed; current CI41322838746 has authenticated-host, both frontend and PostgreSQL jobs green, backend remaining checks pending. Two immutable Linux images built successfully. Private Tokyo SQL and independent empty database are created with planned settings verified; migrations/roles/secrets/accounts remain pending. Initial image smoke failed; a confirmed test-harness assertion defect was corrected and a diagnostic run is in progress, preserving the first failure. Actual bounded JPY quote is ¥35,604.05/31days with reserve; no public beta, Cloud Run service, worker, LB/IP, DNS change or data transfer exists yet. OAuth console work awaits an unlocked Mac. [Current handoff](handoffs/BETA_DEPLOYMENT.md).


Beta checkpoint (2026-11-02 09:01JST): **all five source-bound host/API CI jobs pass** on50566b7 (6747backend/626explicit skips/83.67%,318PostgreSQL,132legacy/1051prototype/50host+1HTTP), with880current app paths and original evidence/protected work verified. Two immutable images and corrected actual Linux smoke pass. Private SQL/empty DB exist. User explicitly approved the one beta parent NS delegation; it is applied, four prior records unchanged and automatic SOAserial1→2 recorded. ChildDNS/publicCNAME and managedTLS resources exist; certificate lastPROVISIONING. Operator756c7a7 passes26guards/38native/independentreview; existingbuildae32526a finalstate unverified. CLI now needs reauthentication; fresh SDKpasskey page is open, local setup work continues. No public hosting, migration, app roles, secret values, user enrollment, queue/worker activation or live release acceptance. [Current handoff](handoffs/BETA_DEPLOYMENT.md), [hosted delivery](beta/checkpoint-20261102/hosted-delivery/delivery.json).


Beta security preparation (2026-11-02 morning JST): private credential installer/job renderer passes50mocked checks and independent review without cloud calls or generated values. A separate focused review confirmed the original DBoperator can expose plaintext role passwords in ordinary PostgreSQL/CloudSQL statement-error logging. No live credentials/bootstrap occurred; its use is held while a source-bound password-safety amendment is implemented and reviewed. Fresh SDKpasskey verification remains user-pending.


Beta password-safe checkpoint (2026-11-02 JST): operator8b06a1b replaces unsafe756for futurebootstrap;32pure+26guard+48native checks and independent review pass. Original sources/receipts remain frozen. Four synthetic job bindings select8b06a1b through a recorded renderer supersession; accepted API source stays7924a28. New immutable image context/build plan is ready but unsubmitted; actualSQLprivacy/collector attestation and all live stages wait for the user’s SDKpasskey verification. No live credentials or CloudRun jobs were created. All five application CI jobs remain accepted on unchanged880-path source50566b7. [Current handoff](handoffs/BETA_DEPLOYMENT.md).


Beta deployment progress (2026-11-02 afternoon JST): CLI and Console sign-in restored. Password-safe8b operator builde403b44c succeeded; beta certificateACTIVE. Exact two-flag SQL privacy patch verified with unrelated settings preserved. Seven coupled private credential versions and narrowly scoped2DB identities/2conditioned SQL memberships/4secret memberships are installed. Independent Google web OAuth client and private secretversion1 are created after explicit agreement/credential approval; app remainsTesting,0test users, no AppUser/callback acceptance. Four corrected create bodies received actual validateOnlyHTTP200 after preserving the initial name-field rejection; no jobs executed. A non-superuser native rehearsal exposed an automatic creator-membership issue, so ordering-only bootstrap fix remains unaccepted and rollback-only provider qualification is being prepared. Public service/LB/DNS endpoint, migrations, application roles, queue/worker/scientific/release gates remain pending. [Current deployment handoff](handoffs/BETA_DEPLOYMENT.md).


Beta live milestone (2026-11-02 JST): https://beta.oceaninfobio.com/login is publicly reachable with valid TLS; login200, CSS200, wrong Host403 and actual protected `/v1/runtime`401. Independent LB/IP/child A record and certificate are deployed. Private SQL owner normalization, bootstrap, migrations through0021 and exact serving grants all succeeded. Three-container revision00004-prr is Ready. Source6f03f9d and preceding wrappers are pushed; actual account enrollment/Google callback remain next. User defers lengthy broader release checks in favor of access; scientific/worker dispatch stays closed, scheduler PAUSED and legacy boundary preserved. [Current handoff](handoffs/BETA_DEPLOYMENT.md).


Authenticated beta access delivered (2026-11-02 JST): real Google login with the approved university identity now opens https://beta.oceaninfobio.com/ and renders the v1 shell with Administrator/Internal account access. Current Ready revision00006-sd9 uses the accepted frontend/API images, a private-API startup wait, and only ENABLE_V1_SHELL=true. One-shot enrollment-g58sh and actual account readback passed; temporary token accessor removed/version1 destroyed, and two bootstrap password accessors removed. Research/catalogue and execution remain unavailable until their real services/data are configured. Broader checks are deferred at the user's request; this is access delivery, not complete system/release acceptance. All880 accepted app paths,5368 prior evidence files and42 protected paths still verify unchanged. [Deployment handoff](handoffs/BETA_DEPLOYMENT.md).


Beta catalogue connected (2026-11-02 JST): sourceabcdff7 is pushed; actual buildbddb55b2 and offline Linux image proof PASS. Current Ready revision00007-lxt renders the authenticated Context Catalog with explicit-empty “No eligible snapshots”; catalogue/browser/SHELL enabled, research/dispatch closed, no DB/IAM changes.69 focused checks/14 packaging checks/Ruff/independent review pass;882 committed source paths reconciled with5368 original receipts/90 C27 artifacts/42 protected paths preserved. User selects all eligible existing data; reviewed raw quarantine packaging reconciles1860 actual files via a separately pinned11-path alias amendment, original scientific bytes/manifest untouched. Actual upload and scientific normalization/publication remain separate. Beta read-only CLI now uses the user's isolated wrapper; no role expansion. [Current handoff](handoffs/BETA_DEPLOYMENT.md).


Beta first raw cohort staged (2026-11-02 JST): reviewed preparer/sourceb34a62a and explicit11-path alias amendment preserve the original legacy manifest/raw bytes. Actual archive verification passes1860 unique payload files/89159370bytes/1863members; four create-only objects are copied to private beta quarantine and each exact generation downloaded/SHA256 verified. No publication, C09 seal, science approval, runtime legacy access or source mutation. Metadata-only remote inventory completesraw1860/eDNA530 but SST remains partial after8MiB metadata cap; further remote copy is unselected. Catalogue revision00007-lxt remains Ready and honestly empty until eligible snapshots are sealed/registered. [Current handoff](handoffs/BETA_DEPLOYMENT.md), [raw staging receipts](beta/raw-quarantine-20261102/).


Beta CTD activation delivered (2026-11-03 JST): **real authenticated CTD catalogue and both tables are live** at https://beta.oceaninfobio.com. Pushed sourcea4923c4, actual build4b8fa356 and network-none Linux image proof pass; Ready revision00008-ngj uses immutable snapshot-api877b1b3. Exact user approval precedes eight create-only generation/SHA256-verified private snapshot objects and one conditional beta-prefix Object Viewer grant. Actual Google browser discovery/inspector/cast and depth tables show162casts/10955observations with100-row first pages and explicit qualifications. Descriptive/unpublished/scientific approvalfalse; other raw columns/families and Research/queue/model/worker remain gated.232distinct focused cases across retained231+13runs,32packaging probes/Ruff/review pass;885sources/5368original receipts/90C27artifacts/42protected paths verify. Only API image/two source selectors changed; frontend/proxy/auth/network/secrets/scale preserved. HTTPS200/TLSverified, unauthenticatedruntime401. Broad CI deferred per user; old CI source50566b7 remains unchanged. Next: remaining scientific family qualification and durable retention/context integration before Research. SchedulerPAUSED. [Current handoff](handoffs/BETA_DEPLOYMENT.md), [activation receipts](beta/snapshot-activation-20261103/).


Earlier iterative beta continuation (2026-11-03 JST; superseded by the paused checkpoint above): user reauthorizes remaining scientific data/GCP deployment and three-hour same-chat automation (existing automation updated ACTIVE). Frontend0fc4775 actual build6b48b628 and Linux proof pass; generation9 revision00009-rn7 is live with image005eda32, ONLY frontendimage changed, CTD/API/auth/proxy/network/scale preserved; HTTPS200/TLSverified, unauthenticatedruntime401. Backend remains catalogue-only. Source1d20cf2 prepares eDNA/append publication/exact context grants; b3db9e9 accepts the new explicit authorization ref.279backend+57hosting/typecheck, publisher26/eDNA28/operator35 focused tests,34packagingprobes and28actual nativePG checks pass. Private41additional datasets/250immutablefiles/68844098bytes are sealed, not uploaded.39eDNA bundles retain3155unknown+343negativecontrols and unresolved physical identities; no environmental/scienceapproval claim. Actual offline integration found a C13globalfamilycarrier collision across39eDNAsources; owningfix/performance rehearsal is in progress and APIcandidate799c034a remains undeployed. Corrected contextoperatora9be3b94 image/proof passes; no realDBgrant/job executed. Personaloperator auth expired beforefreshcontrolread; the earlier main Mac SDK sign-in was cancelled at handoff. The dedicated identity remains available on that Mac within its scopes. Keep execution closed and preserve original receipts. [Current handoff](handoffs/BETA_DEPLOYMENT.md).
