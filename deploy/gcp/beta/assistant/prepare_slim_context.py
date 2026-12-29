"""Package the slim API (catalogue, sign-in and the data assistant) from one commit.

    python deploy/gcp/beta/assistant/prepare_slim_context.py --revision <commit> \
        --output <new dir outside the checkout> [--data data/assistant]

Overlay on the live assistant API image. Every runtime file the image carries
is compared with the commit: changed files are copied from Git objects (not the
working tree), files the commit no longer has are removed from the image, and
any module the API now imports, or migration it now has, that the image lacks
is added. The result is an
image whose runtime files equal the commit.

Assistant data: without --data the image keeps the data already in the base
image. With --data, the folder's 7 files must equal the commit's
catalogue_sources/assistant_data.json (hash and size) and replace the base
image's data. Either way the offline check proves the image's data equals that
record, so a data delivery is: rebuild the tables, commit the new record
(python -m assistant.data_manifest --write) and build with --data.

Python base: the first line of deploy/gcp/beta/api/Dockerfile names the public
Python image. While it equals the one the base image was built on, the build only
adds to the base image, and changed locked packages are upgraded in it. When it
differs, the system, Python and every locked package come from the new Python
image, and only /opt/ocean (application files and assistant data) is taken from
the base image; the build then also proves that both images start the same way.
Changing that one line is therefore how the system packages are renewed.

The Cloud Build config checks the base image first, then every packaged file
against the new manifest, that removed files are gone, and that the API and the
assistant import and load offline. Every Python file is compiled in the build,
because the service starts anew for the first visitor after a quiet spell.
"""
from __future__ import annotations

import argparse
import ast
import json
import os
from pathlib import Path
import re
import sys

ROOT = Path(__file__).resolve().parents[4]
sys.path.insert(0, str(ROOT / "deploy/gcp/beta/answers"))
sys.path.insert(0, str(Path(__file__).resolve().parent))
import prepare_api_context as answers  # noqa: E402
import prepare_context as assistant  # noqa: E402

BASE_IMAGE = answers.REGISTRY + "@sha256:9e6eea30b2d0c4bd8a5012e3bc5dd3075c050a7f118b5ff022131aa0dd45df4e"
BASE_RUNTIME = "c61356bba62f7a1379da1185f05022a5ccb62052"  # kept by tag archive/codex/assistant-runtime
PYTHON_LIBRARY = "/usr/local/lib/python3.12"
ENTRY_MODULES = ("api.v1_host", "api.assistant_routes", "assistant.agent", "evaluation.system.run")


def migrations(revision: str) -> set[str]:
    """Files loaded by path, never reached through imports: Alembic migrations, the source register, the data release notes, the stored catalogue summary and the latest system evaluation."""
    names = answers.git("ls-tree", "-r", "--name-only", revision, "migrations/versions/", "catalogue_sources/",
                         "evaluation/results/system_evaluation.json").decode().split()
    return {n for n in names
            if re.fullmatch(r"migrations/versions/\d{8}_\d{4}_[a-z0-9_]+\.py", n)
            or n in {"catalogue_sources/register.json", "catalogue_sources/catalogue_summary.json", "catalogue_sources/data_releases.json",
                     "evaluation/results/system_evaluation.json"}
            or re.fullmatch(r"catalogue_sources/files/[a-z0-9-]+\.tsv\.gz", n)}


def exists(revision: str, name: str) -> bool:
    entry = answers.git("ls-tree", revision, "--", name).split()
    return len(entry) == 4 and entry[:2] == [b"100644", b"blob"]


def module_file(revision: str, module: str) -> str | None:
    base = module.replace(".", "/")
    for name in (base + ".py", base + "/__init__.py"):
        if exists(revision, name):
            return name
    return None


def reachable(revision: str, entries) -> set[str]:
    """Repository Python files the entry modules import at this commit."""
    seen, stack = set(), list(entries)
    while stack:
        name = module_file(revision, stack.pop())
        if name is None or name in seen:
            continue
        seen.add(name)
        for node in ast.walk(ast.parse(answers.blob(revision, name))):
            found = []
            if isinstance(node, ast.Import):
                found = [alias.name for alias in node.names]
            elif isinstance(node, ast.ImportFrom) and node.module and node.level == 0:
                found = [node.module] + [node.module + "." + alias.name for alias in node.names]
            for module in found:
                parts = module.split(".")
                stack.extend(".".join(parts[:i]) for i in range(1, len(parts) + 1))
    return seen


def base_inventory() -> dict[str, str]:
    paths = answers.runtime_paths() + list(assistant.ADDED)
    return answers.pins_at(BASE_RUNTIME, paths)


LOCK = "requirements/runtime.txt"


def lock_blocks(raw: str) -> dict[str, tuple[str, str]]:
    """Package name -> (version, its lock entry with hashes, comments dropped)."""
    blocks: dict[str, tuple[str, str]] = {}
    name = None
    for line in raw.splitlines():
        match = re.fullmatch(r"([A-Za-z0-9_.-]+)==([^ ]+) \\", line)
        if match:
            name = match.group(1).lower()
            blocks[name] = (match.group(2), line + "\n")
        elif name and line.startswith("    --hash="):
            blocks[name] = (blocks[name][0], blocks[name][1] + line + "\n")
        else:
            name = None
    return blocks


def package_updates(revision: str) -> dict[str, str]:
    """Locked packages whose version changed since the base image (name -> lock entry).

    The base image installed the base revision's lock; the overlay can upgrade existing
    packages but not add or remove them, which needs a new base image."""
    before = lock_blocks(answers.git("show", f"{BASE_RUNTIME}:{LOCK}").decode())
    after = lock_blocks(answers.git("show", f"{revision}:{LOCK}").decode())
    if set(before) != set(after):
        raise ValueError(f"Packages added or removed since the base image: {sorted(set(before) ^ set(after))}")
    return {n: after[n][1] for n in sorted(after) if after[n][0] != before[n][0]}


API_DOCKERFILE = "deploy/gcp/beta/api/Dockerfile"
PYTHON_IMAGE = re.compile(r"^FROM (python:(3\.12\.\d+)-slim-[a-z]+@sha256:[0-9a-f]{64})$", re.M)
# What the images under the base image set, kept when the build starts from a new Python image.
# The build's compare-start-settings step fails if this ever differs from the base image.
START_SETTINGS = (
    "ENV PYTHONDONTWRITEBYTECODE=1 PYTHONUNBUFFERED=1 PIP_DISABLE_PIP_VERSION_CHECK=1 DEPLOYMENT_ENV=production "
    "ENABLE_V1_RESEARCH_CONTROLLER=false ENABLE_V1_RESEARCH_DISPATCH=false ENABLE_V1_SYNTHESIS=false ENABLE_V1_EXPERIMENT_DISPATCH=false "
    "OCEAN_V1_HOST_CONFIG=/opt/ocean/beta-host-config.json OCEAN_V1_CATALOGUE_MODE=sealed-gcs-v1 "
    "OCEAN_V1_CATALOGUE_CONFIG=/opt/ocean/beta-catalogue-source.json",
    "WORKDIR /opt/ocean", "EXPOSE 8000", 'ENTRYPOINT ["python", "/opt/ocean/beta_entry.py"]', 'CMD ["serve"]')


def python_base(revision: str) -> tuple[str, str] | None:
    """(image, Python version) when the commit names another Python image than the base image was built on, else None."""
    before, after = (re.sub(r"(?m)^#.*\n", "", answers.git("show", f"{r}:{API_DOCKERFILE}").decode()) for r in (BASE_RUNTIME, revision))
    if before == after:
        return None
    found = PYTHON_IMAGE.findall(after)
    if len(found) != 1 or PYTHON_IMAGE.sub("", before) != PYTHON_IMAGE.sub("", after):
        raise ValueError(f"Only the pinned Python 3.12 image may change in {API_DOCKERFILE}")
    return found[0]


def compare_start_settings(image: str) -> str:
    """Shell check: apart from Python's own version, both images have the same variables, user, folder, port and command.

    Cloud Build reads $$ as one dollar sign."""
    settings = ("{{range .Config.Env}}{{println .}}{{end}}{{json .Config.User}} {{json .Config.WorkingDir}} {{json .Config.ExposedPorts}} "
                "{{json .Config.Entrypoint}} {{json .Config.Cmd}}")
    show = "docker image inspect --format '" + settings + "' "
    return (f"set -eu; {show}{BASE_IMAGE} > /tmp/before; {show}{image} > /tmp/after; "
            "for f in before after; do grep -vE '^(PYTHON_VERSION|PYTHON_SHA256|GPG_KEY)=' /tmp/$$f | sort > /tmp/$$f.kept; done; "
            "test -s /tmp/before.kept; diff /tmp/before.kept /tmp/after.kept; echo 'Both images start the same way'")


DATA_MANIFEST = "catalogue_sources/assistant_data.json"


def committed_record(revision: str) -> dict:
    value = json.loads(answers.git("show", f"{revision}:{DATA_MANIFEST}"))
    if value.get("schema_version") != "ocean-assistant-data-v1" or not value.get("files") or not value.get("expect"):
        raise ValueError("Unsupported assistant data manifest")
    return value


def data_files(revision: str, folder: Path) -> dict[str, bytes]:
    """The folder's data files, only if every one equals the committed record (hash and size)."""
    record = committed_record(revision)
    files, wrong = {}, []
    for name, pin in record["files"].items():
        path = folder / name
        raw = path.read_bytes() if path.is_file() and not path.is_symlink() else None
        if raw is None or len(raw) != pin["bytes"] or answers.digest(raw) != pin["sha256"]:
            wrong.append(name)
        else:
            files[name] = raw
    if wrong:
        raise ValueError(f"Data folder differs from {DATA_MANIFEST} at {revision[:12]}: {wrong}")
    return files


def data_record(revision: str) -> dict:
    """The committed record of the assistant data the image must carry (see assistant/data_manifest.py)."""
    value = committed_record(revision)
    if value.get("schema_version") != "ocean-assistant-data-v1" or not value.get("files") or not value.get("expect"):
        raise ValueError("Unsupported assistant data manifest")
    return {"files": {n: f["sha256"] for n, f in value["files"].items()},
            "expect": {k: value["expect"][k] for k in ("distinct_coordinates", "north_south_distance_km")}}


def proof(manifest_sha: str, revision: str, removed: list[str], versions: dict[str, str] | None = None,
          data: dict | None = None, replaced: bool = False, python: str | None = None) -> str:
    data = data or data_record(revision)
    return ("import hashlib, json, os, sys\n"
            "sha = lambda p: hashlib.sha256(open(p, 'rb').read()).hexdigest() if os.path.exists(p) else None\n"
            f"assert sha('/opt/ocean/source-manifest.json') == {manifest_sha!r}\n"
            f"skip, renamed = {answers.NOT_IN_IMAGE!r}, {answers.RENAMED!r}\n"
            "manifest = json.load(open('/opt/ocean/source-manifest.json'))\n"
            "bad = [n for n, p in manifest['sources'].items() if n not in skip and sha('/opt/ocean/' + renamed.get(n, n)) != p]\n"
            f"assert not bad and manifest['revision'] == json.load(open('/opt/ocean/beta-host-config.json'))['revision'] == {revision!r}, bad\n"
            "dev = json.load(open('/opt/ocean/dev-host-config.json'))\n"
            f"assert (dev['revision'], dev['public_origin'], dev['database_name']) == ({revision!r}, {answers.DEV_PUBLIC_ORIGIN!r}, {answers.DEV_DATABASE!r})\n"
            f"left = [n for n in {removed!r} if os.path.exists('/opt/ocean/' + n)]\n"
            "assert not left, left\n"
            "assert os.getuid() == 10001\n"
            "from importlib.metadata import version\n"
            f"wrong = {{n: version(n) for n, v in {versions or {}!r}.items() if version(n) != v}}\n"
            "assert not wrong, wrong\n"
            + (f"assert sys.version.split()[0] == {python!r}, sys.version\n" if python else "") +
            "sys.path.insert(0, '/opt/ocean')\n"
            "from pathlib import Path\n"
            "from assistant.tools import OceanData, Tools\n"
            f"overview = Tools(OceanData(Path('{assistant.DATA_DIR}'))).overview()\n"
            f"data = {data['files']!r}\n"
            f"wrong = [n for n, p in data.items() if sha('{assistant.DATA_DIR}/' + n) != p]\n"
            f"assert not wrong, ('assistant data differs from {DATA_MANIFEST}', wrong)\n"
            + (f"assert sorted(os.listdir('{assistant.DATA_DIR}')) == {sorted(data['files'])!r}\n" if replaced else "")
            + 
            f"expect = {data['expect']!r}\n"
            "assert {k: overview['edna'][k] for k in expect} == expect, expect\n"
            f"from api import assistant_routes; assert assistant_routes.enabled({{'OCEAN_ASSISTANT_DATA': '{assistant.DATA_DIR}'}})\n"
            "import uvicorn, api.v1_host, assistant.agent, evaluation.system.run\n"
            "specs = [m.__spec__ for m in list(sys.modules.values()) if getattr(m, '__spec__', None) and str(m.__spec__.origin).endswith('.py')]\n"
            "stamp = lambda s: os.path.exists(s.cached) and int.from_bytes(open(s.cached, 'rb').read(12)[8:], 'little')\n"
            "slow = [s.origin for s in specs if stamp(s) != int(os.stat(s.origin).st_mtime)]\n"
            "assert len(specs) > 500 and not slow, ('not compiled ahead of time', slow)\n"
            "from evaluation.system.questions import build\n"
            f"questions, meta = build(Path('{assistant.DATA_DIR}'))\n"
            "assert meta['count'] == len(questions) >= 200 and {q.difficulty for q in questions} == {'core', 'hard'}\n"
            "print('Image files equal the slim runtime manifest; removed files are gone; the API, assistant and evaluation load offline, compiled ahead of time')\n")


def prepare(revision: str, output: Path, data: Path | None = None) -> dict:
    if not re.fullmatch(r"[0-9a-f]{40}", revision):
        raise ValueError("Use an explicit full commit")
    base_pins = base_inventory()
    kept = [n for n in base_pins if exists(revision, n)]
    removed = sorted(n for n in base_pins if n not in kept and n not in answers.NOT_IN_IMAGE)
    added = sorted((reachable(revision, ENTRY_MODULES) | migrations(revision)) - set(base_pins))
    pins = {**answers.pins_at(revision, kept), **answers.pins_at(revision, added)}
    changed = sorted(n for n in kept if pins[n] != base_pins[n])
    fresh = python_base(revision)
    locked = lock_blocks(answers.git("show", f"{revision}:{LOCK}").decode())
    updates = {n: entry for n, (_, entry) in locked.items()} if fresh else package_updates(revision)
    versions = {n: locked[n][0] for n in updates}
    if any(n in answers.NOT_IN_IMAGE and n not in {LOCK, API_DOCKERFILE} for n in changed):
        raise ValueError(f"Build inputs changed; this overlay cannot carry them: {changed}")
    copied = [n for n in changed if n not in {LOCK, API_DOCKERFILE}] + added
    record = committed_record(revision)
    new_data = data_files(revision, data) if data is not None else {}
    base_manifest = answers.canonical(answers.source_manifest(BASE_RUNTIME, base_pins))
    base_host = answers.canonical(answers.host_configuration(BASE_RUNTIME, answers.BASE_PUBLIC_ORIGIN))
    manifest = answers.canonical(answers.source_manifest(revision, pins))
    host = answers.canonical(answers.host_configuration(revision))
    dev_host = answers.canonical(answers.host_configuration(revision, answers.DEV_PUBLIC_ORIGIN, answers.DEV_DATABASE))
    image = answers.REGISTRY + ":slim-" + revision[:12]
    package = {"version": "ocean-beta-slim-api-package-v1", "runtime_revision": revision,
               "base_runtime_revision": BASE_RUNTIME, "base_image": BASE_IMAGE, "changed": changed,
               "added": added, "removed": removed, "source_manifest_file_sha256": answers.digest(manifest),
               "host_configuration_sha256": answers.digest(host), "dev_host_configuration_sha256": answers.digest(dev_host),
               "packager_sha256": answers.digest(Path(__file__).read_bytes()), "image_tag": image,
               "package_updates": versions, "python_image": fresh[0] if fresh else "base image",
               "assistant_data": {"data_version": record["data_version"], "release": record["release"],
                                  "source": "build context" if new_data else "base image"}}
    folders = sorted({str(Path("/opt/ocean", n).parent) for n in added} - {"/opt/ocean"})
    lines = ["FROM " + BASE_IMAGE, "USER 0:0"]
    if fresh:
        # The user has the number the base image's files and the running service expect.
        lines = [f"FROM {BASE_IMAGE} AS base", "FROM " + fresh[0], *START_SETTINGS, "COPY package-updates.txt /tmp/package-updates.txt",
                 "RUN python -m pip install --no-cache-dir --only-binary=:all: --require-hashes -r /tmp/package-updates.txt "
                 "&& rm /tmp/package-updates.txt && python -m pip check "
                 "&& groupadd --gid 10001 ocean && useradd --uid 10001 --gid 10001 --no-log-init --create-home ocean",
                 "COPY --from=base /opt/ocean/ /opt/ocean/"]
    elif updates:
        # Hash-pinned upgrades of packages already in the base image; --no-deps keeps every other package as built.
        lines += ["COPY package-updates.txt /tmp/package-updates.txt",
                  "RUN python -m pip install --no-cache-dir --only-binary=:all: --require-hashes --no-deps "
                  "-r /tmp/package-updates.txt && rm /tmp/package-updates.txt && python -m pip check"]
    if removed:
        lines.append("RUN rm -f " + " ".join("/opt/ocean/" + n for n in removed)
                     )
    if folders:
        lines.append("RUN mkdir -p " + " ".join(folders) + " && chmod 0555 " + " ".join(folders))
    # The serving entry point lives at its image name (beta_entry.py), not its source path.
    # One COPY per destination folder: a layer per file would pass Docker's 125-layer limit.
    by_folder: dict[str, list[str]] = {}
    for n in copied:
        target = answers.RENAMED.get(n, n)
        if Path(target).name != Path(n).name:
            lines.append(f"COPY --chown=0:0 --chmod=0444 application/{n} /opt/ocean/{target}")
        else:
            by_folder.setdefault(str(Path("/opt/ocean", target).parent) + "/", []).append("application/" + n)
    lines += [f"COPY --chown=0:0 --chmod=0444 {' '.join(sources)} {folder}" for folder, sources in sorted(by_folder.items())]
    if new_data:
        # Replace the base image's data with the files that equal the committed record.
        lines.append(f"RUN rm -rf {assistant.DATA_DIR} && mkdir -p {assistant.DATA_DIR} && chmod 0555 {assistant.DATA_DIR}")
        lines.append("COPY --chown=0:0 --chmod=0444 " + " ".join("assistant-data/" + n for n in new_data) + f" {assistant.DATA_DIR}/")
    lines.append("COPY --chown=0:0 --chmod=0444 source-manifest.json beta-host-config.json dev-host-config.json slim-api-package.json /opt/ocean/")
    # The files are read-only when the service runs, so Python can't keep what it compiles: without
    # this, every start compiles them all again while the first visitor waits.
    lines += [f"RUN python -m compileall -q {PYTHON_LIBRARY} /opt/ocean", "USER 10001:10001", ""]
    run = ["run", "--rm", "--network=none", "--read-only", "--cap-drop=ALL", "--security-opt=no-new-privileges", "--entrypoint=python"]
    build = {"serviceAccount": answers.BUILD_ACCOUNT, "timeout": "1800s" if fresh else "900s",
             "options": {"logging": "CLOUD_LOGGING_ONLY", "diskSizeGb": 100, "machineType": "E2_STANDARD_2"},
             "steps": [
                 {"name": answers.BUILDER, "id": "verify-live-base-image", "args": [*run, BASE_IMAGE, "-c",
                  answers.base_check(answers.digest(base_manifest), answers.digest(base_host))
                  .replace("reconstructed B2", "live assistant").replace("178 image files", "all image files")
                  .replace("== 181 and len(pins) == 178", f"== {len(base_pins)} and len(pins) == {len(base_pins) - len(answers.NOT_IN_IMAGE)}")]},
                 {"name": answers.BUILDER, "id": "build-slim-api", "env": ["DOCKER_BUILDKIT=1"],
                  "args": ["build", "--platform=linux/amd64", "--tag=" + image, "--label=org.opencontainers.image.revision=" + revision, "."]},
                 {"name": answers.BUILDER, "id": "verify-slim-api-offline",
                  "args": [*run, image, "-c", proof(answers.digest(manifest), revision, removed, versions, replaced=bool(new_data), python=fresh[1] if fresh else None)]},
                 *([{"name": answers.BUILDER, "id": "compare-start-settings", "entrypoint": "bash", "args": ["-c", compare_start_settings(image)]}] if fresh else [])],
             "images": [image]}
    files = {"Dockerfile": "\n".join(lines).encode(), "source-manifest.json": manifest, "beta-host-config.json": host, "dev-host-config.json": dev_host,
             "slim-api-package.json": answers.canonical(package), "cloudbuild.json": answers.canonical(build),
             **({"package-updates.txt": "".join(updates.values()).encode()} if updates else {}),
             **{"application/" + n: answers.blob(revision, n) for n in copied},
             **{"assistant-data/" + n: raw for n, raw in new_data.items()}}
    output = output.absolute()
    if output.exists() or output.is_relative_to(ROOT) or not output.parent.is_dir():
        raise ValueError("Choose a new directory outside the checkout")
    output.mkdir(mode=0o700)
    for name, raw in files.items():
        target = output / name
        target.parent.mkdir(parents=True, exist_ok=True, mode=0o700)
        with os.fdopen(os.open(target, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600), "wb") as stream:
            stream.write(raw)
    return {"image": image, "changed": len(changed), "added": added, "removed": len(removed), "files": len(files),
            "assistant_data": package["assistant_data"], "python_image": package["python_image"]}


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--revision", required=True)
    parser.add_argument("--output", type=Path, required=True)
    parser.add_argument("--data", type=Path, help="Folder whose assistant data files replace the base image's; must equal the committed record")
    args = parser.parse_args()
    print(json.dumps(prepare(args.revision, args.output, args.data), indent=2))
