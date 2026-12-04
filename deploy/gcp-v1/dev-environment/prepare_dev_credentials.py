"""Install the dev site's credentials in Secret Manager; the default is a read-only plan.

Run by the operator with their own gcloud login. New random values go straight from this
process into Secret Manager and are never printed or written to disk. The receipt holds only
secret version names.

Unlike the live setup (deploy/gcp/beta/setup/prepare_credentials.py), this never changes the
instance's `postgres` password, which the live site's setup jobs also use. The dev setup jobs
log in as `postgres` with the current password: it is read from the live bootstrap secret and
written into dev's own bootstrap secret, with only the database name changed.
"""
from __future__ import annotations

import argparse
import base64
import hashlib
import json
from pathlib import Path
import re
import secrets
import sys

import google_crc32c

sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "gcp/beta/setup"))
from prepare_credentials import (  # noqa: E402
    INSTANCE, NUMBER, PROJECT, REGION, RM, SM, SQL, ApiError, PrivateGoogleApi, SetupError, acquire_token, check_sql,
)

DATABASE = "ocean_v1_dev"
LIVE_BOOTSTRAP = "ocean-v1-beta-bootstrap-database"
NAMES = ("auth", "internal", "serving-database", "bootstrap-database", "migrator-database",
         "migrator-password", "serving-password")
IDS = tuple("ocean-v1-dev-" + name for name in NAMES)
LIVE_POSTGRES = re.compile(r"postgresql\+psycopg2://postgres:([A-Za-z0-9_-]{16,128})@127\.0\.0\.1:5432/ocean_v1_beta")
REPLICATION = {"userManaged": {"replicas": [{"location": REGION}]}}


def secret_name(identifier):
    if identifier not in IDS and identifier != LIVE_BOOTSTRAP:
        raise SetupError("Unexpected secret identifier")
    return "projects/" + NUMBER + "/secrets/" + identifier


def make_values(postgres_password, token_factory=lambda: secrets.token_urlsafe(48)):
    """Seven dev values; the four random ones are distinct 64-character URL-safe strings."""
    generated = [token_factory() for _ in range(4)]
    if len(set(generated)) != 4 or any(not re.fullmatch(r"[A-Za-z0-9_-]{64}", v) for v in generated) \
            or postgres_password in generated:
        raise SetupError("Independent URL-safe 64-character values required")
    auth, internal, migrator, serving = generated

    def dsn(user, password):
        return "postgresql+psycopg2://" + user + ":" + password + "@127.0.0.1:5432/" + DATABASE

    return dict(zip(IDS, (auth, internal, dsn("ocean_v1_dev_serving", serving), dsn("postgres", postgres_password),
                          dsn("ocean_v1_dev_migrator", migrator), migrator, serving)))


def live_postgres_password(api):
    """The instance's current postgres password, from the live bootstrap secret; never returned outside this module."""
    payload = api.request("GET", SM + secret_name(LIVE_BOOTSTRAP) + "/versions/latest:access").get("payload", {})
    try:
        match = LIVE_POSTGRES.fullmatch(base64.b64decode(payload["data"]).decode())
    except Exception:
        match = None
    if not match:
        raise SetupError("The live bootstrap secret does not have the expected form")
    return match.group(1)


def preflight(api):
    project = api.request("GET", RM)
    if project.get("projectId") != PROJECT or str(project.get("projectNumber")) != NUMBER \
            or project.get("lifecycleState") != "ACTIVE":
        raise SetupError("Exact active beta project and number required")
    check_sql(api.request("GET", SQL + "instances/" + INSTANCE))
    database = api.request("GET", SQL + "instances/" + INSTANCE + "/databases/" + DATABASE)
    if database.get("instance") != INSTANCE or database.get("name") != DATABASE:
        raise SetupError("Create the dev database first")
    missing = []
    for identifier in IDS:
        try:
            document = api.request("GET", SM + secret_name(identifier))
        except ApiError as error:
            if error.status == 404:
                missing.append(identifier)
                continue
            raise
        if document.get("replication") != REPLICATION:
            raise SetupError("Secret replication must be Tokyo only")
        versions = api.request("GET", SM + secret_name(identifier) + "/versions?pageSize=1")
        if versions.get("versions") or versions.get("nextPageToken"):
            raise SetupError("A dev secret already has a value; this tool never overwrites")
    return missing


def install(api, record, persist, token_factory=None):
    record["phase"] = "preflight"
    persist()
    for identifier in preflight(api):
        record["pending_mutation"] = identifier + ":create"
        persist()
        api.request("POST", SM + "projects/" + NUMBER + "/secrets?secretId=" + identifier,
                    {"replication": REPLICATION, "labels": {"environment": "dev", "system": "ocean-v1"}})
        record["created_containers"].append(identifier)
        record.pop("pending_mutation", None)
        persist()
    if preflight(api):
        raise SetupError("All seven empty dev secrets must exist before values are made")
    record["phase"] = "install_versions"
    persist()
    values = make_values(live_postgres_password(api), *([token_factory] if token_factory else []))
    try:
        for identifier in IDS:
            record["pending_mutation"] = identifier + ":addVersion"
            persist()
            data = values[identifier].encode()
            version = api.request("POST", SM + secret_name(identifier) + ":addVersion",
                                  {"payload": {"data": base64.b64encode(data).decode(),
                                               "dataCrc32c": str(google_crc32c.value(data))}})
            name = version.get("name", "")
            if not re.fullmatch(re.escape(secret_name(identifier)) + r"/versions/[1-9][0-9]*", name) \
                    or version.get("state") != "ENABLED":
                raise SetupError("Secret version acknowledgement mismatch")
            record["secret_versions"][identifier] = {"name": name, "state": "ENABLED"}
            record.pop("pending_mutation", None)
            persist()
    finally:
        values.clear()
    record["state"], record["phase"] = "credentials_installed", "completed"
    persist()


def plan():
    return {"version": "dev-private-credentials-plan-v1", "state": "plan_only", "project_id": PROJECT,
            "instance": INSTANCE, "database": DATABASE, "secrets": list(IDS),
            "postgres_password_changed": False, "reads": [LIVE_BOOTSTRAP], "cloud_calls": False}


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--apply", action="store_true")
    parser.add_argument("--receipt", type=Path)
    parser.add_argument("--confirm-database")
    args = parser.parse_args(argv)
    if not args.apply:
        print(json.dumps(plan(), indent=2))
        return 0
    if args.confirm_database != DATABASE or args.receipt is None or args.receipt.exists():
        print("Use --confirm-database ocean_v1_dev and a new --receipt path")
        return 2
    record = {"version": "dev-private-credentials-execution-v1", "state": "in_progress", "project_id": PROJECT,
              "project_number": NUMBER, "instance": INSTANCE, "database": DATABASE, "created_containers": [],
              "secret_versions": {}, "phase": "initial",
              "source_sha256": hashlib.sha256(Path(__file__).read_bytes()).hexdigest()}
    with args.receipt.open("x") as output:
        output.write(json.dumps(record, indent=2) + "\n")

    def persist():
        args.receipt.write_text(json.dumps(record, indent=2) + "\n")
    try:
        install(PrivateGoogleApi(acquire_token()), record, persist)
        print(json.dumps({"state": record["state"], "receipt": str(args.receipt)}))
        return 0
    except Exception as error:
        record["state"] = "failed_requires_manual_inspection"
        record["error"] = str(error) if isinstance(error, SetupError) else "Dev credential setup failed; inspect before retrying"
        persist()
        print(json.dumps({"state": record["state"], "phase": record["phase"], "receipt": str(args.receipt)}))
        return 2


if __name__ == "__main__":
    raise SystemExit(main())
