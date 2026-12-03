"""Cross-platform invariants for hash-locked deployment dependencies."""
from pathlib import Path


PROJECT_ROOT = Path(__file__).resolve().parent.parent


def _locked_version(requirements: str, package: str) -> tuple[int, ...]:
    """Return one explicitly pinned package version from requirements text."""
    prefix = f"{package}=="
    matches = [
        line.removeprefix(prefix).split()[0]
        for line in requirements.splitlines()
        if line.startswith(prefix)
    ]
    assert len(matches) == 1
    return tuple(int(part) for part in matches[0].split("."))


def test_linux_sqlalchemy_greenlet_dependency_is_explicitly_locked() -> None:
    """Apple Silicon lock generation must retain the Linux Cloud Run extra."""
    runtime_input = (PROJECT_ROOT / "requirements/runtime.in").read_text()
    input_version = _locked_version(runtime_input, "greenlet")
    assert input_version >= (3, 5, 5)
    for dependency_set in ("runtime", "dev", "analysis"):
        lock = (PROJECT_ROOT / f"requirements/{dependency_set}.txt").read_text()
        assert _locked_version(lock, "greenlet") == input_version, dependency_set


def test_current_dependency_inputs_and_locks_exclude_nltk() -> None:
    """Keep the removed NLTK dependency out of every active lock surface."""
    dependency_files = sorted((PROJECT_ROOT / "requirements").glob("*.in"))
    dependency_files.extend(sorted((PROJECT_ROOT / "requirements").glob("*.txt")))

    for dependency_file in dependency_files:
        package_names = {
            line.partition("==")[0].strip().lower()
            for line in dependency_file.read_text().splitlines()
            if "==" in line and not line.lstrip().startswith("#")
        }
        assert "nltk" not in package_names, dependency_file
