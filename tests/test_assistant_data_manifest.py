"""The committed assistant-data record names the data the image carries and the build checks."""
import json
import os
import py_compile
import subprocess
import sys
from pathlib import Path

import pytest

from api.source_register_routes import ASSISTANT_DATA, assistant_data
from assistant import data_manifest

ROOT = Path(__file__).resolve().parent.parent


def test_the_committed_record_is_consistent_and_names_a_release_note():
    record = data_manifest.load()
    assert list(record["files"]) == list(data_manifest.FILES)
    releases = json.loads(data_manifest.RELEASES.read_text(encoding="utf-8"))["releases"]
    assert record["release"] in {r["id"] for r in releases}
    for key in ("edna_samples", "edna_detections", "ctd_casts", "distinct_coordinates", "north_south_distance_km"):
        assert isinstance(record["expect"][key], int) and record["expect"][key] > 0


def test_the_record_uses_the_same_files_and_hash_as_the_page(tmp_path, monkeypatch):
    assert data_manifest.FILES == ASSISTANT_DATA
    for index, name in enumerate(data_manifest.FILES):
        (tmp_path / name).write_bytes(b"synthetic " + bytes([index]))
    monkeypatch.setattr(data_manifest, "expected", lambda folder: {"distinct_coordinates": 1})
    record = data_manifest.build(tmp_path, "anemone-2026-12-02")
    assert record["data_version"] == assistant_data(str(tmp_path))["set_sha256"]
    assert data_manifest.differences(tmp_path, record) == []
    (tmp_path / "edna_sst.parquet").write_bytes(b"changed")
    (tmp_path / "summary.json").unlink()
    assert data_manifest.differences(tmp_path, record) == ["edna_sst.parquet: differs", "summary.json: missing"]


def test_a_record_whose_version_does_not_match_its_files_is_refused(tmp_path):
    record = data_manifest.load()
    record["files"]["summary.json"]["bytes"] += 1
    path = tmp_path / "assistant_data.json"
    path.write_text(json.dumps(record))
    with pytest.raises(ValueError, match="data_version"):
        data_manifest.load(path)


@pytest.mark.skipif(not (ROOT / "data/assistant/summary.json").is_file(), reason="built assistant data is not in this checkout")
def test_the_local_data_folder_matches_the_record():
    folder = ROOT / "data/assistant"
    record = data_manifest.load()
    assert data_manifest.differences(folder, record) == []
    assert data_manifest.expected(folder) == record["expect"]


def test_the_image_build_checks_the_data_against_the_record():
    sys.path.insert(0, str(ROOT / "deploy/gcp/beta/assistant"))
    import prepare_slim_context as slim
    record = data_manifest.load()
    data = slim.data_record("HEAD")
    assert data["files"] == {n: f["sha256"] for n, f in record["files"].items()}
    check = slim.proof("0" * 64, "1" * 40, [], {}, data)
    assert "== 216" not in check and record["files"]["edna_samples.parquet"]["sha256"] in check
    assert repr({"distinct_coordinates": record["expect"]["distinct_coordinates"],
                 "north_south_distance_km": record["expect"]["north_south_distance_km"]}) in check


def _slim():
    sys.path.insert(0, str(ROOT / "deploy/gcp/beta/assistant"))
    import prepare_slim_context
    return prepare_slim_context


def test_the_packager_takes_data_only_when_it_equals_the_record(tmp_path, monkeypatch):
    slim = _slim()
    for index, name in enumerate(data_manifest.FILES):
        (tmp_path / name).write_bytes(b"synthetic " + bytes([index]))
    monkeypatch.setattr(data_manifest, "expected", lambda folder: {"distinct_coordinates": 1, "north_south_distance_km": 2})
    record = data_manifest.build(tmp_path, "anemone-2026-12-02")
    monkeypatch.setattr(slim, "committed_record", lambda revision: record)
    files = slim.data_files("1" * 40, tmp_path)
    assert list(files) == list(data_manifest.FILES) and files["summary.json"] == b"synthetic " + bytes([6])
    (tmp_path / "ctd_casts.parquet").write_bytes(b"a different delivery")
    with pytest.raises(ValueError, match="ctd_casts.parquet"):
        slim.data_files("1" * 40, tmp_path)
    (tmp_path / "ctd_casts.parquet").unlink()
    (tmp_path / "ctd_casts.parquet").symlink_to(tmp_path / "summary.json")
    with pytest.raises(ValueError, match="ctd_casts.parquet"):
        slim.data_files("1" * 40, tmp_path)


def test_replaced_data_must_be_exactly_the_recorded_files():
    slim = _slim()
    data = {"files": {n: "0" * 64 for n in data_manifest.FILES}, "expect": {"distinct_coordinates": 1}}
    kept, replaced = (slim.proof("0" * 64, "1" * 40, [], {}, data, replaced=flag) for flag in (False, True))
    assert "os.listdir" not in kept
    assert f"assert sorted(os.listdir('/opt/ocean/assistant-data')) == {sorted(data_manifest.FILES)!r}" in replaced


def test_the_build_fails_when_a_loaded_file_is_not_compiled_ahead(tmp_path):
    check = _slim().proof("0" * 64, "1" * 40, [], {}, {"files": {}, "expect": {}})
    lines = [line for line in check.splitlines() if line.startswith(("specs =", "stamp =", "slow ="))]
    assert len(lines) == 3 and "not slow" in check
    for name in ("ahead", "never", "changed"):
        (tmp_path / f"probe_{name}.py").write_text("x = 1\n")
    for name in ("ahead", "changed"):
        py_compile.compile(str(tmp_path / f"probe_{name}.py"))
    os.utime(tmp_path / "probe_changed.py", (1, 1))
    code = "\n".join(["import os, sys", f"sys.path.insert(0, {str(tmp_path)!r})", "import probe_ahead, probe_never, probe_changed",
                      *lines, "print(sorted(os.path.basename(n) for n in slow if 'probe_' in n))"])
    found = subprocess.run([sys.executable, "-B", "-c", code], capture_output=True, text=True, check=True).stdout
    assert found.strip() == "['probe_changed.py', 'probe_never.py']"
