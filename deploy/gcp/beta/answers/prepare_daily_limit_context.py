"""Package the daily question and answer limits as an overlay on the live run-order API image.

The live serving API and research controller both run the run-order image built
from runtime f6f1c0b. This packager selects a runtime commit that differs from
it in exactly the six admission files below and reuses the answers packager's
Git readers, manifest reconstruction and image checks. The limit stays off
until the serving API sets its own variable. No cloud call is made here.
"""
from __future__ import annotations

import argparse
import json
import os
from pathlib import Path
import re

import prepare_api_context as answers

BASE_IMAGE = answers.REGISTRY + "@sha256:494f80bc483e708b83585b2a860a2e7982836bf6ed9f7c748920a490c9d65a12"
BASE_RUNTIME = "f6f1c0bed84c5520af940d06de3de5b94cbbb74a"
CHANGED = (
    "api/v1_beta_question_entry.py",
    "api/v1_beta_question_services.py",
    "api/v1_host.py",
    "api/v1_research_controller_host.py",
    "orchestration/research_answers.py",
    "orchestration/research_runs.py",
)


def image_proof(manifest_sha: str, revision: str) -> str:
    return (answers.image_proof(manifest_sha, revision) +
            "import inspect\n"
            "import orchestration.research_runs as runs\n"
            "source = inspect.getsource(runs.ResearchRunService._list)\n"
            "assert 'ResearchRun.created_at.desc(), ResearchRun.id.desc()' in source and 'created_at_desc' in source\n"
            "from api.v1_beta_question_services import BetaResearchDailyLimit, load_research_daily_limit\n"
            "assert load_research_daily_limit({}) is None\n"
            "fields = BetaResearchDailyLimit.model_validate({'version': 'ocean-v1-beta-research-daily-limit-v1', 'questions': 1, 'answers': 1})\n"
            "assert (fields.questions, fields.answers) == (1, 1)\n"
            "print('Newest-first run list and opt-in daily limit import')\n")


def prepare(revision: str, output: Path) -> dict:
    if not re.fullmatch(r"[0-9a-f]{40}", revision):
        raise ValueError("Use an explicit full runtime commit")
    answers.git("merge-base", "--is-ancestor", BASE_RUNTIME, revision)
    paths = answers.runtime_paths()
    base_pins, pins = answers.pins_at(BASE_RUNTIME, paths), answers.pins_at(revision, paths)
    changed = sorted(name for name in paths if base_pins[name] != pins[name])
    if changed != list(CHANGED):
        raise ValueError(f"Runtime must differ from the live run-order runtime in exactly {CHANGED}: {changed}")
    canonical, digest = answers.canonical, answers.digest
    base_manifest = canonical(answers.source_manifest(BASE_RUNTIME, base_pins))
    base_host = canonical(answers.host_configuration(BASE_RUNTIME))
    manifest, host = canonical(answers.source_manifest(revision, pins)), canonical(answers.host_configuration(revision))
    image = answers.REGISTRY + ":daily-limit-" + revision[:12]
    package = {"version": "ocean-beta-daily-limit-api-package-v1", "runtime_revision": revision,
               "base_runtime_revision": BASE_RUNTIME, "base_image": BASE_IMAGE, "overlay": list(CHANGED),
               "base_source_manifest_file_sha256": digest(base_manifest), "base_host_configuration_sha256": digest(base_host),
               "source_manifest_file_sha256": digest(manifest), "host_configuration_sha256": digest(host),
               "packager_sha256": digest(Path(__file__).read_bytes()),
               "answers_packager_sha256": digest(Path(answers.__file__).read_bytes()), "image_tag": image}
    dockerfile = "\n".join([
        "FROM " + BASE_IMAGE,
        *(f"COPY --chown=0:0 --chmod=0444 application/{name} /opt/ocean/{name}" for name in CHANGED),
        "COPY --chown=0:0 --chmod=0444 source-manifest.json /opt/ocean/source-manifest.json",
        "COPY --chown=0:0 --chmod=0444 beta-host-config.json /opt/ocean/beta-host-config.json",
        "COPY --chown=0:0 --chmod=0444 daily-limit-package.json /opt/ocean/daily-limit-package.json", ""]).encode()
    run = ["run", "--rm", "--network=none", "--read-only", "--cap-drop=ALL", "--security-opt=no-new-privileges", "--entrypoint=python"]
    base_check = answers.base_check(digest(base_manifest), digest(base_host)).replace("reconstructed B2", "reconstructed run-order")
    build = {"serviceAccount": answers.BUILD_ACCOUNT, "timeout": "900s",
             "options": {"logging": "CLOUD_LOGGING_ONLY", "diskSizeGb": 100, "machineType": "E2_STANDARD_2"},
             "steps": [
                 {"name": answers.BUILDER, "id": "verify-live-base-image", "args": [*run, BASE_IMAGE, "-c", base_check]},
                 {"name": answers.BUILDER, "id": "build-daily-limit-api", "env": ["DOCKER_BUILDKIT=1"],
                  "args": ["build", "--platform=linux/amd64", "--tag=" + image, "--label=org.opencontainers.image.revision=" + revision, "."]},
                 {"name": answers.BUILDER, "id": "verify-daily-limit-api-offline", "args": [*run, image, "-c", image_proof(digest(manifest), revision)]}],
             "images": [image]}
    files = {"Dockerfile": dockerfile, "source-manifest.json": manifest, "beta-host-config.json": host,
             "daily-limit-package.json": canonical(package), "cloudbuild.json": canonical(build),
             **{"application/" + name: answers.blob(revision, name) for name in CHANGED}}
    output = output.absolute()
    if output.exists() or output.is_relative_to(answers.ROOT) or not output.parent.is_dir():
        raise ValueError("Choose a new directory outside the checkout")
    output.mkdir(mode=0o700)
    for name, raw in files.items():
        target = output / name
        target.parent.mkdir(parents=True, exist_ok=True, mode=0o700)
        with os.fdopen(os.open(target, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600), "wb") as stream:
            stream.write(raw)
    return {"package": package, "files": {name: digest(raw) for name, raw in sorted(files.items())}}


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--revision", required=True)
    parser.add_argument("--output", type=Path, required=True)
    args = parser.parse_args()
    print(json.dumps(prepare(args.revision, args.output), indent=2))
