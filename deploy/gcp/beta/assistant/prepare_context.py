"""Package the chat assistant as an overlay on the live daily-limit API image.

    python deploy/gcp/beta/assistant/prepare_context.py --revision <runtime commit> \
        --data data/assistant --output <new dir outside the checkout>

Copies the changed and added runtime files from the commit (Git objects, not
the working tree), the built assistant tables, and a source manifest and host
configuration naming the new revision. The Cloud Build config checks the base
image first, then every packaged file against the manifest, then loads the
assistant on the packaged data offline.
"""
from __future__ import annotations

import argparse
import json
import os
from pathlib import Path
import re
import sys

ROOT = Path(__file__).resolve().parents[4]
sys.path.insert(0, str(ROOT / "deploy/gcp/beta/answers"))
import prepare_api_context as answers  # noqa: E402

BASE_IMAGE = answers.REGISTRY + "@sha256:5059b589f1c8a9c4379bae2bb10e7e16deea9f41685035e1711313d35de4e179"
BASE_RUNTIME = "35c98c286f960f29505ca04f25ae4e31662c8c78"
CHANGED = ("api/auth.py", "api/rate_limit.py", "api/v1_host.py")
ADDED = ("api/assistant_routes.py", "assistant/__init__.py", "assistant/agent.py", "assistant/places.py", "assistant/tools.py")
DATA = ("edna_samples.parquet", "edna_detections.parquet", "edna_sst.parquet", "area_sst.parquet",
        "ctd_casts.parquet", "ctd_profiles.parquet", "summary.json")
DATA_DIR = "/opt/ocean/assistant-data"


def proof(manifest_sha: str, revision: str, data_pins: dict) -> str:
    return ("import hashlib, json, os, sys\n"
            "sha = lambda p: hashlib.sha256(open(p, 'rb').read()).hexdigest() if os.path.exists(p) else None\n"
            f"assert sha('/opt/ocean/source-manifest.json') == {manifest_sha!r}\n"
            f"skip, renamed = {answers.NOT_IN_IMAGE!r}, {answers.RENAMED!r}\n"
            "manifest = json.load(open('/opt/ocean/source-manifest.json'))\n"
            "bad = [n for n, p in manifest['sources'].items() if n not in skip and sha('/opt/ocean/' + renamed.get(n, n)) != p]\n"
            f"assert not bad and manifest['revision'] == json.load(open('/opt/ocean/beta-host-config.json'))['revision'] == {revision!r}, bad\n"
            f"data = {data_pins!r}\n"
            f"assert all(sha('{DATA_DIR}/' + n) == p for n, p in data.items())\n"
            "assert os.getuid() == 10001\n"
            "sys.path.insert(0, '/opt/ocean')\n"
            "from pathlib import Path\n"
            "from assistant.tools import OceanData, Tools\n"
            f"overview = Tools(OceanData(Path('{DATA_DIR}'))).overview()\n"
            "assert overview['edna']['distinct_coordinates'] == 216 and overview['edna']['north_south_distance_km'] == 3185\n"
            f"from api import assistant_routes; assert assistant_routes.enabled({{'OCEAN_ASSISTANT_DATA': '{DATA_DIR}'}})\n"
            "import api.v1_host, assistant.agent\n"
            "print('All packaged files match the manifest; the assistant loads its data offline')\n")


def prepare(revision: str, data: Path, output: Path) -> dict:
    if not re.fullmatch(r"[0-9a-f]{40}", revision):
        raise ValueError("Use an explicit full runtime commit")
    answers.git("merge-base", "--is-ancestor", BASE_RUNTIME, revision)
    paths = answers.runtime_paths()
    base_pins, pins = answers.pins_at(BASE_RUNTIME, paths), answers.pins_at(revision, paths)
    changed = sorted(n for n in paths if base_pins[n] != pins[n])
    if changed != sorted(CHANGED):
        raise ValueError(f"Runtime must change exactly {CHANGED}: {changed}")
    added = {name: answers.blob(revision, name) for name in ADDED}
    all_pins = {**pins, **{n: answers.digest(raw) for n, raw in added.items()}}
    base_manifest = answers.canonical(answers.source_manifest(BASE_RUNTIME, base_pins))
    base_host = answers.canonical(answers.host_configuration(BASE_RUNTIME, answers.BASE_PUBLIC_ORIGIN))
    manifest = answers.canonical(answers.source_manifest(revision, all_pins))
    host = answers.canonical(answers.host_configuration(revision))
    data_bytes = {name: (data / name).read_bytes() for name in DATA}
    data_pins = {name: answers.digest(raw) for name, raw in data_bytes.items()}
    image = answers.REGISTRY + ":assistant-" + revision[:12]
    package = {"version": "ocean-beta-assistant-api-package-v1", "runtime_revision": revision,
               "base_runtime_revision": BASE_RUNTIME, "base_image": BASE_IMAGE, "changed": list(CHANGED),
               "added": list(ADDED), "data": data_pins, "source_manifest_file_sha256": answers.digest(manifest),
               "host_configuration_sha256": answers.digest(host),
               "packager_sha256": answers.digest(Path(__file__).read_bytes()), "image_tag": image}
    def copy(name, target):
        return f"COPY --chown=0:0 --chmod=0444 {name} {target}"
    dockerfile = "\n".join([
        "FROM " + BASE_IMAGE, "USER 0:0", f"RUN mkdir -p /opt/ocean/assistant {DATA_DIR} && chmod 0555 /opt/ocean/assistant {DATA_DIR}",
        *(copy("application/" + n, "/opt/ocean/" + n) for n in (*CHANGED, *ADDED)),
        *(copy("data/" + n, f"{DATA_DIR}/" + n) for n in DATA),
        copy("source-manifest.json", "/opt/ocean/source-manifest.json"),
        copy("beta-host-config.json", "/opt/ocean/beta-host-config.json"),
        copy("assistant-package.json", "/opt/ocean/assistant-package.json"), "USER 10001:10001", ""]).encode()
    run = ["run", "--rm", "--network=none", "--read-only", "--cap-drop=ALL", "--security-opt=no-new-privileges", "--entrypoint=python"]
    build = {"serviceAccount": answers.BUILD_ACCOUNT, "timeout": "900s",
             "options": {"logging": "CLOUD_LOGGING_ONLY", "diskSizeGb": 100, "machineType": "E2_STANDARD_2"},
             "steps": [
                 {"name": answers.BUILDER, "id": "verify-live-base-image", "args": [*run, BASE_IMAGE, "-c",
                  answers.base_check(answers.digest(base_manifest), answers.digest(base_host)).replace("reconstructed B2", "reconstructed daily-limit")]},
                 {"name": answers.BUILDER, "id": "build-assistant-api", "env": ["DOCKER_BUILDKIT=1"],
                  "args": ["build", "--platform=linux/amd64", "--tag=" + image, "--label=org.opencontainers.image.revision=" + revision, "."]},
                 {"name": answers.BUILDER, "id": "verify-assistant-api-offline",
                  "args": [*run, image, "-c", proof(answers.digest(manifest), revision, data_pins)]}],
             "images": [image]}
    files = {"Dockerfile": dockerfile, "source-manifest.json": manifest, "beta-host-config.json": host,
             "assistant-package.json": answers.canonical(package), "cloudbuild.json": answers.canonical(build),
             **{"application/" + n: answers.blob(revision, n) for n in CHANGED}, **{"application/" + n: raw for n, raw in added.items()},
             **{"data/" + n: raw for n, raw in data_bytes.items()}}
    output = output.absolute()
    if output.exists() or output.is_relative_to(ROOT) or not output.parent.is_dir():
        raise ValueError("Choose a new directory outside the checkout")
    output.mkdir(mode=0o700)
    for name, raw in files.items():
        target = output / name
        target.parent.mkdir(parents=True, exist_ok=True, mode=0o700)
        with os.fdopen(os.open(target, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600), "wb") as stream:
            stream.write(raw)
    return {"package": package, "files": len(files)}


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--revision", required=True)
    parser.add_argument("--data", type=Path, required=True)
    parser.add_argument("--output", type=Path, required=True)
    args = parser.parse_args()
    print(json.dumps(prepare(args.revision, args.data, args.output), indent=2))
