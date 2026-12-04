"""Turn the live service's exported settings into the dev service's settings.

Reads `gcloud run services describe ocean-v1-beta-serving --format=json` and writes a
document for `gcloud run services replace`. Everything is kept except what makes dev its
own site: name, service account, address, secrets, database login and API settings file.
Stops if the live service does not look exactly as expected.
"""
from __future__ import annotations

import argparse
import copy
import json
from pathlib import Path

LIVE, DEV = "ocean-v1-beta-serving", "ocean-v1-dev-serving"
PROJECT = "ocean-v1-beta-20261101"
LIVE_ORIGIN, DEV_ORIGIN = "https://oceaninfobio.com", "https://dev.oceaninfobio.com"
DEV_ACCOUNT = f"{DEV}@{PROJECT}.iam.gserviceaccount.com"
# Live secret -> dev secret. The Google sign-in client is shared; everything else is dev's own.
SECRETS = {"ocean-v1-beta-auth": "ocean-v1-dev-auth", "ocean-v1-beta-internal": "ocean-v1-dev-internal",
           "ocean-v1-beta-oauth": "ocean-v1-beta-oauth", "ocean-v1-beta-serving-database": "ocean-v1-dev-serving-database"}
FRONTEND_ENV = {"AUTH_URL": (LIVE_ORIGIN, DEV_ORIGIN), "V1_PUBLIC_ORIGIN": (LIVE_ORIGIN, DEV_ORIGIN)}
API_ENV = {"OCEAN_V1_HOST_CONFIG": ("/opt/ocean/beta-host-config.json", "/opt/ocean/dev-host-config.json"),
           "OCEAN_V1_DATABASE_USER": ("ocean_v1_serving", "ocean_v1_dev_serving")}
PROBE_HEADERS = {"Host": ("oceaninfobio.com", "dev.oceaninfobio.com"),
                 "X-Forwarded-Host": ("oceaninfobio.com", "dev.oceaninfobio.com")}
# Kept from the live service: load-balancer-only ingress, no public run.app address, scaling.
SERVICE_ANNOTATIONS = {"run.googleapis.com/ingress", "run.googleapis.com/default-url-disabled",
                       "run.googleapis.com/invoker-iam-disabled", "run.googleapis.com/maxScale",
                       "run.googleapis.com/scalingMode", "run.googleapis.com/launch-stage"}
DESCRIPTION = "OCEAN dev site (dev.oceaninfobio.com): changes are tried here before the live release"
IMAGE_PREFIX = "asia-northeast1-docker.pkg.dev/ocean-v1-beta-20261101/ocean-v1-beta/"
REVISION_ANNOTATIONS_DROPPED = {"run.googleapis.com/client-name", "run.googleapis.com/client-version"}


class RenderError(ValueError):
    pass


def _swap(items, key, value_key, expected, what):
    seen = set()
    for item in items or []:
        if item.get(key) in expected:
            old, new = expected[item[key]]
            if item.get(value_key) != old:
                raise RenderError(f"{what} {item[key]} is not {old!r} on the live service")
            item[value_key] = new
            seen.add(item[key])
    if seen != set(expected):
        raise RenderError(f"{what} missing on the live service: {sorted(set(expected) - seen)}")


def render(live: dict, *, api_image: str, frontend_image: str) -> dict:
    if live.get("metadata", {}).get("name") != LIVE or live.get("kind") != "Service":
        raise RenderError("Expected the exported ocean-v1-beta-serving service")
    for image in (api_image, frontend_image):
        if not image.startswith(IMAGE_PREFIX) or "@sha256:" not in image:
            raise RenderError("Images must be digests in the ocean-v1-beta repository")
    template = copy.deepcopy(live["spec"]["template"])
    meta = template.setdefault("metadata", {})
    meta.pop("name", None)
    annotations = {k: v for k, v in meta.get("annotations", {}).items() if k not in REVISION_ANNOTATIONS_DROPPED}
    aliases = {}
    for pair in annotations.get("run.googleapis.com/secrets", "").split(","):
        alias, _, path = pair.partition(":")
        prefix, _, name = path.rpartition("/")
        if name not in SECRETS:
            raise RenderError(f"Unexpected secret on the live service: {name or pair}")
        aliases[alias] = f"{prefix}/{SECRETS[name]}"
    if sorted(p.rpartition("/")[2] for p in aliases.values()) != sorted(set(SECRETS.values())):
        raise RenderError("The live service does not use exactly the four expected secrets")
    annotations["run.googleapis.com/secrets"] = ",".join(f"{a}:{p}" for a, p in aliases.items())
    meta["annotations"] = annotations
    spec = template["spec"]
    if spec.get("serviceAccountName") != f"{LIVE}@{PROJECT}.iam.gserviceaccount.com":
        raise RenderError("Unexpected live service account")
    spec["serviceAccountName"] = DEV_ACCOUNT
    containers = {c["name"]: c for c in spec["containers"]}
    if set(containers) != {"frontend", "api", "sql-proxy"}:
        raise RenderError("Expected the frontend, api and sql-proxy containers")
    _swap(containers["frontend"]["env"], "name", "value", FRONTEND_ENV, "Frontend setting")
    _swap(containers["frontend"]["startupProbe"]["httpGet"]["httpHeaders"], "name", "value", PROBE_HEADERS, "Startup probe header")
    _swap(containers["api"]["env"], "name", "value", API_ENV, "API setting")
    # The dev settings file exists only in API images built after the dev environment was added.
    containers["api"]["image"], containers["frontend"]["image"] = api_image, frontend_image
    # Drop labels Cloud Run sets itself (prefix "cloud.googleapis.com"); keep the project's own.
    labels = {k: v for k, v in live["metadata"].get("labels", {}).items() if k.partition("/")[0] != "cloud.googleapis.com"}
    labels["environment"] = "dev"
    return {"apiVersion": live["apiVersion"], "kind": "Service",
            "metadata": {"name": DEV, "namespace": live["metadata"]["namespace"], "labels": labels,
                         "annotations": {**{k: v for k, v in live["metadata"].get("annotations", {}).items() if k in SERVICE_ANNOTATIONS},
                                         "run.googleapis.com/description": DESCRIPTION}},
            "spec": {"template": template, "traffic": [{"latestRevision": True, "percent": 100}]}}


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("live", type=Path, help="JSON from: gcloud run services describe ocean-v1-beta-serving --format=json")
    parser.add_argument("output", type=Path)
    parser.add_argument("--api-image", required=True)
    parser.add_argument("--frontend-image", required=True)
    args = parser.parse_args()
    if args.output.exists():
        raise SystemExit("Output already exists")
    args.output.write_text(json.dumps(render(json.loads(args.live.read_text()), api_image=args.api_image, frontend_image=args.frontend_image), indent=2) + "\n")
    print(f"Wrote {args.output}")
