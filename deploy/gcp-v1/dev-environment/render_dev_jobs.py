"""Render the Cloud Run v2 job bodies that set up the dev database; nothing is created or run.

Stages, in order: normalize-owner, bootstrap, migrate, finalize, invite-owner, readback.
Each job runs the operator image (deploy/gcp/beta/operator) with --confirm-database
ocean_v1_dev, next to a Cloud SQL proxy, exactly as the live setup jobs did. The jobs reuse
the live setup identities (db-bootstrap for postgres stages, db-migrator for the rest), which
are given access to dev's own secrets only.
"""
from __future__ import annotations

import argparse
import json
from pathlib import Path
import re

PROJECT, NUMBER, REGION = "ocean-v1-beta-20261101", "534831104543", "asia-northeast1"
CONNECTION = PROJECT + ":" + REGION + ":ocean-v1-beta-sql"
DATABASE = "ocean_v1_dev"
PROXY = "gcr.io/cloud-sql-connectors/cloud-sql-proxy@sha256:f333a9c59890c3c67b8505166c5dbdcc0b29fca9173a2e09ca0446ab6997a736"
STAGES = ("normalize-owner", "bootstrap", "migrate", "finalize", "invite-owner", "readback")
POSTGRES_STAGES = {"normalize-owner", "bootstrap", "readback"}
SECRETS = ("ocean-v1-dev-bootstrap-database", "ocean-v1-dev-migrator-database",
           "ocean-v1-dev-migrator-password", "ocean-v1-dev-serving-password")


def secret_versions(receipt):
    if (receipt.get("version") != "dev-private-credentials-execution-v1" or receipt.get("state") != "credentials_installed"
            or receipt.get("project_id") != PROJECT or receipt.get("database") != DATABASE):
        raise ValueError("A completed dev credentials receipt is required")
    versions = {}
    for identifier in SECRETS:
        name = receipt.get("secret_versions", {}).get(identifier, {}).get("name", "")
        match = re.fullmatch(f"projects/{NUMBER}/secrets/{re.escape(identifier)}/versions/([1-9][0-9]*)", name)
        if not match:
            raise ValueError("Explicit numeric secret versions required")
        versions[identifier] = match.group(1)
    return versions


def render(*, image, receipt, source, operator, owner_email):
    if not re.fullmatch(rf"asia-northeast1-docker\.pkg\.dev/{PROJECT}/ocean-v1-beta/operator@sha256:[a-f0-9]{{64}}", image):
        raise ValueError("Operator image digest required")
    if not (re.fullmatch(r"[a-f0-9]{40}", source) and re.fullmatch(r"[a-f0-9]{40}", operator)):
        raise ValueError("Full source and operator commits required")
    email = owner_email.strip().lower()
    if not re.fullmatch(r"[^@\s]+@[^@\s]+\.[^@\s]+", email):
        raise ValueError("Owner email required")
    versions = secret_versions(receipt)
    jobs = {}
    for stage in STAGES:
        postgres = stage in POSTGRES_STAGES
        secrets = {"OCEAN_V1_OPERATOR_DATABASE_URL": "ocean-v1-dev-bootstrap-database" if postgres else "ocean-v1-dev-migrator-database"}
        if stage == "bootstrap":
            secrets.update(OCEAN_V1_MIGRATOR_PASSWORD="ocean-v1-dev-migrator-password",
                           OCEAN_V1_SERVING_PASSWORD="ocean-v1-dev-serving-password")
        plain = {"DEPLOYMENT_ENV": "production", "OCEAN_V1_PROJECT_ID": PROJECT, "OCEAN_V1_SQL_CONNECTION_NAME": CONNECTION,
                 "OCEAN_V1_SOURCE_REVISION": source, "OCEAN_V1_OPERATOR_REVISION": operator,
                 "ENABLE_V1_RESEARCH_CONTROLLER": "false", "ENABLE_V1_RESEARCH_DISPATCH": "false",
                 "ENABLE_V1_SYNTHESIS": "false", "ENABLE_V1_EXPERIMENT_DISPATCH": "false"}
        if stage == "invite-owner":
            plain["OCEAN_V1_OWNER_EMAIL"] = email
        env = [{"name": k, "value": v} for k, v in plain.items()] + [
            {"name": k, "valueSource": {"secretKeyRef": {"secret": s, "version": versions[s]}}} for k, s in secrets.items()]
        account = ("ocean-v1-beta-db-bootstrap" if postgres else "ocean-v1-beta-db-migrator") + f"@{PROJECT}.iam.gserviceaccount.com"
        jobs["ocean-v1-dev-db-" + stage] = {
            "labels": {"environment": "dev", "system": "ocean-v1"},
            "template": {"taskCount": 1, "parallelism": 1, "template": {
                "serviceAccount": account, "maxRetries": 0, "timeout": "600s",
                "executionEnvironment": "EXECUTION_ENVIRONMENT_GEN2",
                "vpcAccess": {"egress": "PRIVATE_RANGES_ONLY", "networkInterfaces": [{
                    "network": f"projects/{PROJECT}/global/networks/ocean-v1-beta-network",
                    "subnetwork": f"projects/{PROJECT}/regions/{REGION}/subnetworks/ocean-v1-beta-subnet"}]},
                "containers": [
                    {"name": "operator", "image": image, "env": env, "dependsOn": ["sql-proxy"],
                     "args": [stage, "--confirm-project", PROJECT, "--confirm-database", DATABASE,
                              "--confirm-source", source, "--confirm-operator", operator],
                     "resources": {"limits": {"cpu": "1", "memory": "1Gi"}}},
                    {"name": "sql-proxy", "image": PROXY,
                     "args": ["--private-ip", "--address=127.0.0.1", "--port=5432", "--quitquitquit", "--admin-port=9091",
                              "--health-check", "--http-address=0.0.0.0", "--http-port=9090", CONNECTION],
                     "resources": {"limits": {"cpu": "1", "memory": "256Mi"}},
                     "startupProbe": {"httpGet": {"path": "/readiness", "port": 9090}, "periodSeconds": 5,
                                      "timeoutSeconds": 2, "failureThreshold": 24}}]}}}
    return jobs


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--operator-image", required=True)
    parser.add_argument("--source-revision", required=True, help="Commit the operator image's API layer was built from")
    parser.add_argument("--operator-revision", required=True, help="Commit operator.py was packaged from")
    parser.add_argument("--credentials-receipt", type=Path, required=True)
    parser.add_argument("--owner-email", required=True)
    parser.add_argument("--output", type=Path, required=True)
    args = parser.parse_args()
    if args.output.exists():
        parser.error("New output directory required")
    jobs = render(image=args.operator_image, receipt=json.loads(args.credentials_receipt.read_text()),
                  source=args.source_revision, operator=args.operator_revision, owner_email=args.owner_email)
    args.output.mkdir(parents=True)
    for name, body in jobs.items():
        (args.output / (name + ".json")).write_text(json.dumps(body, indent=2) + "\n")
    print(json.dumps({"state": "rendered_only", "jobs": list(jobs), "output": str(args.output)}))
