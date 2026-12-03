# System evaluation as a beta Cloud Run job

Status: **approved and applied on 2026-12-03 JST** by the operator with their own login,
using `apply_evaluation_job.sh` and the API image
`snapshot-api@sha256:4a6830f98f57c187ba9aefe2ee3599c4d4a615c09d46f1b57a897fd57c469e3e`.

Verification:
- The CLI identity's job permissions read back as `run.jobs.get`, `run.jobs.run`,
  `run.jobs.update` and `run.executions.get`; `run.jobs.delete` and `run.jobs.setIamPolicy`
  are denied, and it has no access to the results bucket.
- Service generation 106 (`ocean-v1-beta-serving-evalgcs-202afbe`) added only
  `OCEAN_EVALUATION_RESULTS` to the API container.
- The first execution, `ocean-v1-beta-evaluation-l5llm`, succeeded in about 6 minutes (208 questions,
  no failed requests) and wrote the results object, which the admin page now shows.

Goal: run the system evaluation (`python -m evaluation.system.run`) in the cloud rather than on
the operator's Mac. Write each run to Cloud Storage, and have the admin page read that object
so a new run appears without a new image.

Project `ocean-v1-beta-20261101`, region `asia-northeast1`.

## What the job is

| Setting | Value |
| --- | --- |
| Job | `ocean-v1-beta-evaluation` (Cloud Run job, 1 task, 0 retries, 60-minute task timeout, 2 vCPU, 2 GiB) |
| Image | The live API image (`snapshot-api@sha256:…`), which carries the assistant, its data and `evaluation/system` |
| Command | `python -m evaluation.system.run --data /opt/ocean/assistant-data --out gs://ocean-v1-beta-20261101-evaluation/system/system_evaluation.json --workers 8` |
| Environment | `PYTHONPATH=/opt/ocean` only. No secrets, no Cloud SQL connection, no VPC connector |
| Identity | New service account `ocean-v1-beta-evaluation@ocean-v1-beta-20261101.iam.gserviceaccount.com` |

The job reads only the assistant's bundled Parquet data and calls Gemini on Vertex AI. It never
touches the database, sign-in or secrets. Each run sends roughly 2–4 million input tokens to the
chat model across 208 questions plus repeats and the judge. That is billable Vertex AI use. A run
takes about 20–40 minutes.

## Exact grants requested

| # | Resource | Grant | Why |
| --- | --- | --- | --- |
| 1 | New bucket `gs://ocean-v1-beta-20261101-evaluation` (asia-northeast1, uniform access, public access prevention on, object versioning on) | created by the operator | Holds results and their 20-run history |
| 2 | New service account `ocean-v1-beta-evaluation` | created by the operator; no keys | The job's own identity |
| 3 | Project | `roles/aiplatform.user` to the evaluation account | Call Gemini, as the assistant does |
| 4 | Bucket from 1 | `roles/storage.objectAdmin` to the evaluation account | Read the previous run's history and replace the results object |
| 5 | Bucket from 1 | `roles/storage.objectViewer` to the existing serving account `ocean-v1-beta-serving@…` | The admin page reads the results |
| 6 | New job `ocean-v1-beta-evaluation` | created by the operator with the settings above | The job itself |
| 7 | That job only | new custom role `oceanBetaEvaluationRunner` (`run.jobs.get`, `run.jobs.run`, `run.jobs.runWithOverrides`, `run.jobs.update`, `run.executions.get`, `run.executions.list`) to the CLI identity `ocean-v1-beta-cli@…` | Start runs, point the job at a new API image after a release, read run status |
| 8 | Evaluation account from 2 | `roles/iam.serviceAccountUser` to the CLI identity | Required to update a job that runs as that account |

No other identity, role or resource changes are requested. Specifically, none of these:
- project-wide Cloud Run roles;
- Secret Manager or Cloud SQL access for the evaluation account;
- Cloud Scheduler.

## After the grants (within existing CLI rights)

1. Update the service's API container environment with
   `OCEAN_EVALUATION_RESULTS=gs://ocean-v1-beta-20261101-evaluation/system/system_evaluation.json`.
   Leave every other setting unchanged. The page then shows the newest cloud run, cached for 5 minutes.
2. Seed the bucket by uploading the latest local results file to that object (done by the script).
3. Run the job on request:
   `./scripts/gcloud_beta.sh run jobs execute ocean-v1-beta-evaluation --project ocean-v1-beta-20261101 --region asia-northeast1`.

## Later, separately

A weekly schedule (Cloud Scheduler calling `run.jobs.run`) needs its own approval: a scheduler
job, its invoking identity, and a billing decision on recurring model use.

## How to disable

Delete the job. Remove grants 3–5, 7 and 8. Delete the evaluation service account. Remove
`OCEAN_EVALUATION_RESULTS` from the service, and the page falls back to the results file inside
the image.
