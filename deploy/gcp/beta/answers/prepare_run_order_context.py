"""Package the newest-first run list as a one-file overlay on the live answers API image.

The live serving API and research controller both run the readable-answers
image built from runtime 8f3aee4. This packager selects a runtime commit that
differs from it only in ``orchestration/research_runs.py`` and reuses the
answers packager's Git readers, manifest reconstruction and image checks.
No cloud call is made here.
"""
from __future__ import annotations

import argparse
import json
import os
from pathlib import Path
import re

import prepare_api_context as answers

BASE_IMAGE = answers.REGISTRY + "@sha256:d47032d296d58f75b079158df440df7ad0a6abfcda59700a05c8589a224b4637"
BASE_RUNTIME = "8f3aee4031354416d8c03ef468e505b22b4f4a21"
CHANGED = "orchestration/research_runs.py"


def image_proof(manifest_sha: str, revision: str) -> str:
    return (answers.image_proof(manifest_sha, revision) +
            "import inspect\n"
            "import orchestration.research_runs as runs\n"
            "source = inspect.getsource(runs.ResearchRunService._list)\n"
            "assert 'ResearchRun.created_at.desc(), ResearchRun.id.desc()' in source and 'created_at_desc' in source\n"
            "print('Newest-first run list imports')\n")


def prepare(revision: str, output: Path) -> dict:
    if not re.fullmatch(r"[0-9a-f]{40}", revision):
        raise ValueError("Use an explicit full runtime commit")
    answers.git("merge-base", "--is-ancestor", BASE_RUNTIME, revision)
    paths = answers.runtime_paths()
    base_pins, pins = answers.pins_at(BASE_RUNTIME, paths), answers.pins_at(revision, paths)
    changed = sorted(name for name in paths if base_pins[name] != pins[name])
    if changed != [CHANGED]:
        raise ValueError(f"Runtime must differ from the live answers runtime only in {CHANGED}: {changed}")
    canonical, digest = answers.canonical, answers.digest
    base_manifest = canonical(answers.source_manifest(BASE_RUNTIME, base_pins))
    base_host = canonical(answers.host_configuration(BASE_RUNTIME))
    manifest, host = canonical(answers.source_manifest(revision, pins)), canonical(answers.host_configuration(revision))
    image = answers.REGISTRY + ":run-order-" + revision[:12]
    package = {"version": "ocean-beta-run-order-api-package-v1", "runtime_revision": revision,
               "base_runtime_revision": BASE_RUNTIME, "base_image": BASE_IMAGE, "overlay": [CHANGED],
               "base_source_manifest_file_sha256": digest(base_manifest), "base_host_configuration_sha256": digest(base_host),
               "source_manifest_file_sha256": digest(manifest), "host_configuration_sha256": digest(host),
               "packager_sha256": digest(Path(__file__).read_bytes()),
               "answers_packager_sha256": digest(Path(answers.__file__).read_bytes()), "image_tag": image}
    dockerfile = "\n".join([
        "FROM " + BASE_IMAGE,
        f"COPY --chown=0:0 --chmod=0444 application/{CHANGED} /opt/ocean/{CHANGED}",
        "COPY --chown=0:0 --chmod=0444 source-manifest.json /opt/ocean/source-manifest.json",
        "COPY --chown=0:0 --chmod=0444 beta-host-config.json /opt/ocean/beta-host-config.json",
        "COPY --chown=0:0 --chmod=0444 run-order-package.json /opt/ocean/run-order-package.json", ""]).encode()
    run = ["run", "--rm", "--network=none", "--read-only", "--cap-drop=ALL", "--security-opt=no-new-privileges", "--entrypoint=python"]
    base_check = answers.base_check(digest(base_manifest), digest(base_host)).replace("reconstructed B2", "reconstructed answers")
    build = {"serviceAccount": answers.BUILD_ACCOUNT, "timeout": "900s",
             "options": {"logging": "CLOUD_LOGGING_ONLY", "diskSizeGb": 100, "machineType": "E2_STANDARD_2"},
             "steps": [
                 {"name": answers.BUILDER, "id": "verify-live-base-image", "args": [*run, BASE_IMAGE, "-c", base_check]},
                 {"name": answers.BUILDER, "id": "build-run-order-api", "env": ["DOCKER_BUILDKIT=1"],
                  "args": ["build", "--platform=linux/amd64", "--tag=" + image, "--label=org.opencontainers.image.revision=" + revision, "."]},
                 {"name": answers.BUILDER, "id": "verify-run-order-api-offline", "args": [*run, image, "-c", image_proof(digest(manifest), revision)]}],
             "images": [image]}
    files = {"Dockerfile": dockerfile, "source-manifest.json": manifest, "beta-host-config.json": host,
             "run-order-package.json": canonical(package), "cloudbuild.json": canonical(build),
             "application/" + CHANGED: answers.blob(revision, CHANGED)}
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
