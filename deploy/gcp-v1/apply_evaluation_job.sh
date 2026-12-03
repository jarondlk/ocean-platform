#!/usr/bin/env bash
# Apply EVALUATION_JOB_PLAN.md: run by the operator with their own gcloud login,
# NOT ./scripts/gcloud_beta.sh (the CLI identity cannot create these resources).
#
#   bash deploy/gcp-v1/apply_evaluation_job.sh <API image with @sha256 digest>
#
# Each step prints before it runs and the script stops at the first failure. Steps
# that already took effect fail on a re-run, so rerun from that step by hand.
set -euo pipefail

IMAGE="${1:?usage: apply_evaluation_job.sh <api image@sha256:...>}"
[[ "$IMAGE" == asia-northeast1-docker.pkg.dev/ocean-v1-beta-20261101/ocean-v1-beta/*@sha256:* ]] \
  || { echo "Use the beta API image by digest" >&2; exit 2; }

P=ocean-v1-beta-20261101
R=asia-northeast1
BUCKET=ocean-v1-beta-20261101-evaluation
JOB=ocean-v1-beta-evaluation
SA=ocean-v1-beta-evaluation@$P.iam.gserviceaccount.com
CLI=ocean-v1-beta-cli@$P.iam.gserviceaccount.com
SERVING=ocean-v1-beta-serving@$P.iam.gserviceaccount.com
OUT=gs://$BUCKET/system/system_evaluation.json

step() { echo; echo "== $*"; }

step "1. Results bucket"
gcloud storage buckets create "gs://$BUCKET" --project="$P" --location="$R" \
  --uniform-bucket-level-access --public-access-prevention
gcloud storage buckets update "gs://$BUCKET" --project="$P" --versioning

step "2. Evaluation service account (no keys)"
gcloud iam service-accounts create "${SA%%@*}" --project="$P" \
  --display-name="OCEAN beta system evaluation" \
  --description="Runs the system evaluation job; Vertex AI and the evaluation bucket only"

step "3. Vertex AI for the evaluation account"
gcloud projects add-iam-policy-binding "$P" --member="serviceAccount:$SA" \
  --role=roles/aiplatform.user --condition=None

step "4-5. Bucket access: evaluation account writes, serving account reads"
gcloud storage buckets add-iam-policy-binding "gs://$BUCKET" --project="$P" \
  --member="serviceAccount:$SA" --role=roles/storage.objectAdmin
gcloud storage buckets add-iam-policy-binding "gs://$BUCKET" --project="$P" \
  --member="serviceAccount:$SERVING" --role=roles/storage.objectViewer

step "6. The job"
gcloud run jobs create "$JOB" --project="$P" --region="$R" --image="$IMAGE" \
  --service-account="$SA" --tasks=1 --max-retries=0 --task-timeout=3600s \
  --cpu=2 --memory=2Gi --set-env-vars=PYTHONPATH=/opt/ocean --command=python \
  --args="-m,evaluation.system.run,--data,/opt/ocean/assistant-data,--out,$OUT,--workers,8"

step "7. Job-scoped runner role for the CLI identity"
gcloud iam roles create oceanBetaEvaluationRunner --project="$P" \
  --title="OCEAN beta evaluation runner" \
  --description="Start, update and inspect the evaluation job only" \
  --permissions=run.jobs.get,run.jobs.run,run.jobs.runWithOverrides,run.jobs.update,run.executions.get,run.executions.list \
  --stage=GA
gcloud run jobs add-iam-policy-binding "$JOB" --project="$P" --region="$R" \
  --member="serviceAccount:$CLI" --role="projects/$P/roles/oceanBetaEvaluationRunner"

step "8. CLI identity may act as the evaluation account (to update the job)"
gcloud iam service-accounts add-iam-policy-binding "$SA" --project="$P" \
  --member="serviceAccount:$CLI" --role=roles/iam.serviceAccountUser

step "Seed the results object with the latest committed run (keeps its history)"
gcloud storage cp evaluation/results/system_evaluation.json "$OUT" --project="$P" \
  --content-type=application/json

echo
echo "Done. Tell Claude so it can verify the grants, point the page at $OUT and run the job once."
