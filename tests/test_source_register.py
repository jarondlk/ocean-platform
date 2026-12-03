"""The source register the Context Catalogue shows as provenance."""
import gzip
import hashlib
import json
from pathlib import Path

from fastapi import FastAPI
from fastapi.testclient import TestClient

from api import source_register_routes as routes
from api.auth import route_permission
from api.v1_host import READ_POST_PATHS

ROOT = Path(__file__).resolve().parents[1] / "catalogue_sources"
FACTS = ("made_by", "how_obtained", "licence", "citation")
FAMILIES = {"ctd", "metagenome", "remote_sensing", "edna_metabarcoding"}


def bilingual(value):
    return value is None or (isinstance(value, dict) and set(value) == {"en", "ja"} and all(value.values()))


def test_every_entry_is_complete_and_unknowns_stay_null():
    register = routes.register()
    ids = [entry["id"] for entry in register["entries"]]
    assert len(ids) == len(set(ids))
    assert {entry["match"]["source_family"] for entry in register["entries"] if entry["match"]} == FAMILIES
    for entry in register["entries"]:
        assert bilingual(entry["title"]) and entry["title"] is not None
        for fact in FACTS:
            assert bilingual(entry[fact]), (entry["id"], fact)
        assert bilingual(entry["original_source"]["name"])
        assert entry["processing"] and entry["limits"]
        assert all(bilingual(item) and item for item in entry["processing"] + entry["limits"])
        assert entry["reviewed"] is None or isinstance(entry["reviewed"], dict)
        assert entry["files"] is None or (entry["files"]["count"] > 0 and entry["files"]["bytes"] > 0)
        assert entry["match"] or entry.get("assistant_source"), entry["id"]
        assert all(other in {e["id"] for e in register["entries"]} for other in entry["same_origin"])
    # Licences and citations are filled in only from a reviewed record, never guessed.
    assert all(entry["licence"] is None for entry in register["entries"])


def test_anemone_projects_match_catalogue_project_ids():
    entries = {entry["id"]: entry for entry in routes.register()["entries"]}
    projects = [e for e in entries.values() if e.get("parent") == "anemone"]
    assert len(projects) == 10
    assert sum(e["files"]["count"] for e in projects) == entries["anemone"]["files"]["count"]
    for entry in projects:
        project = entry["match"]["provider_project_id"]
        assert entry["original_source"]["url"].endswith(f"/ANEMONE/{project}/")


def test_file_lists_match_their_set_checksums():
    for entry in routes.register()["entries"]:
        if entry["files"] is None:
            continue
        text = gzip.decompress((ROOT / "files" / f"{entry['id']}.tsv.gz").read_bytes())
        assert hashlib.sha256(text).hexdigest() == entry["files"]["set_sha256"]
        rows = [line.split("\t") for line in text.decode().splitlines()]
        assert len(rows) == entry["files"]["count"]
        assert sum(int(size) for _, size, _ in rows) == entry["files"]["bytes"]
        assert [path for *_, path in rows] == sorted(path for *_, path in rows)


def client():
    app = FastAPI()
    app.include_router(routes.router)
    return TestClient(app)


def test_routes_serve_register_and_file_lists():
    http = client()
    listing = http.post("/catalogue/sources", json={})
    assert listing.status_code == 200 and listing.json()["schema_version"] == routes.SCHEMA
    files = http.post("/catalogue/sources/files", json={"id": "ctd-onagawa"}).json()
    assert files["tsv"].endswith("\tCTD_Onagawa.tsv\n")
    assert http.post("/catalogue/sources/files", json={"id": "nope-nope"}).status_code == 404
    assert http.post("/catalogue/sources/files", json={"id": "../x"}).status_code == 422
    assert http.post("/catalogue/sources", json={"extra": 1}).status_code == 422


def test_tampered_file_list_is_refused(tmp_path):
    (tmp_path / "files").mkdir()
    register = json.loads((ROOT / "register.json").read_text())
    (tmp_path / "register.json").write_text(json.dumps(register))
    (tmp_path / "files" / "ctd-onagawa.tsv.gz").write_bytes(gzip.compress(b"0\t1\tother.tsv\n"))
    try:
        routes.file_list("ctd-onagawa", tmp_path)
    except ValueError:
        pass
    else:
        raise AssertionError("a changed list must not be served")


def test_paths_are_read_only_catalogue_reads():
    assert routes.PATHS <= READ_POST_PATHS
    assert all(route_permission("POST", path) == "data:read" for path in routes.PATHS)


def test_every_chat_source_points_at_a_register_entry():
    from assistant.tools import SOURCES
    entries = {entry["id"]: entry for entry in routes.register()["entries"]}
    for key, source in SOURCES.items():
        assert entries[source["id"]]["assistant_source"] == key


def test_assistant_data_version_hashes_the_running_data(tmp_path):
    assert routes.assistant_data(None) is None
    for name in routes.ASSISTANT_DATA:
        (tmp_path / name).write_bytes(name.encode())
    version = routes.assistant_data(str(tmp_path))
    assert version["count"] == len(routes.ASSISTANT_DATA) and len(version["set_sha256"]) == 64
    (tmp_path / "summary.json").unlink()
    assert routes.assistant_data(str(tmp_path) + "/") is None
    assert client().post("/catalogue/sources/files", json={"id": "mur-sst-erddap"}).status_code == 404


def test_saved_chat_sources_may_carry_a_register_id():
    from api.chat_store_routes import StoredSource
    assert StoredSource(name="ANEMONE", id="anemone").id == "anemone"
    try:
        StoredSource(name="x", id="../etc")
    except ValueError:
        pass
    else:
        raise AssertionError("ids must be register slugs")
