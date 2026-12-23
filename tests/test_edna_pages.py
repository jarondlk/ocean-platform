"""eDNA site and taxon pages, release notes and their routes, on a tiny synthetic data set."""
import json
from pathlib import Path

from fastapi import FastAPI
from fastapi.testclient import TestClient
import pandas as pd
import pytest

from api import edna_routes
from assistant import releases
from assistant.edna_pages import EdnaPages, site_id
from assistant.tools import OceanData


def t(s):
    return pd.Timestamp(s, tz="UTC")


def sample(sid, site, when, control=False, lat=40.9, lon=140.86, temp=18.0):
    return {"sample_id": sid, "project": "P", "run": "R", "site_code": "AMS", "site": site, "collected_utc": t(when),
            "collected_local": "", "lat": lat, "lon": lon, "water_temp_c": temp, "salinity": 33.0, "device": "bucket",
            "volume_ml": 1000.0, "is_control": control, "source_url": "u"}


def det(sid, taxon, rank="species", genus="Engraulis"):
    return {"sample_id": sid, "taxon": taxon, "rank": rank, "class": "Actinopteri", "order": "O", "family": "F",
            "genus": genus, "species": taxon if rank == "species" else None, "reads": 10, "copies_per_ml": 1.0}


def write(folder: Path, samples, detections):
    folder.mkdir(parents=True, exist_ok=True)
    pd.DataFrame(samples).to_parquet(folder / "edna_samples.parquet")
    pd.DataFrame(detections).to_parquet(folder / "edna_detections.parquet")
    return folder


@pytest.fixture
def data(tmp_path: Path) -> Path:
    return write(tmp_path / "d", [
        sample("s1", "2020-Asamushi", "2020-06-03"), sample("s2", "2021-Asamushi", "2021-06-20", temp=20.0),
        sample("s3", "Otsuchi-Surface", "2021-01-10", lat=39.35, lon=141.93, temp=8.0),
        sample("nc", "2020-Asamushi", "2020-06-03", control=True)], [
        det("s1", "Engraulis japonicus"), det("s2", "Sebastes", "genus", "Sebastes"), det("s3", "Engraulis japonicus"),
        det("nc", "Engraulis japonicus"), det("nc", "Control only fish")])


def test_site_ids_drop_a_leading_year_only():
    assert site_id("2020-AjiroOnsenBeach") == "AjiroOnsenBeach"
    assert site_id("Otomi-Surface") == "Otomi-Surface"


def test_sites_merge_years_and_leave_out_controls(data):
    pages = EdnaPages(OceanData(data))
    listing = pages.sites()
    assert listing["coverage"] == {"samples": 3, "sites": 2, "taxa": 2, "first": "2020-06-03", "last": "2021-06-20"}
    asamushi = next(s for s in listing["sites"] if s["id"] == "Asamushi")
    assert asamushi["samples"] == 2 and asamushi["taxa"] == 2 and asamushi["first"] == "2020-06-03"
    page = pages.site("Asamushi")
    assert [m["month"] for m in page["samples_by_month"]] == ["2020-06", "2021-06"]
    assert {r["name"]: r["share"] for r in page["taxa_found"]} == {"Engraulis japonicus": 0.5, "Sebastes": 0.5}
    assert [r["water_temp_c"] for r in page["temperature"]] == [18.0, 20.0]
    assert pages.site("Nowhere") is None


def test_a_site_page_lists_every_taxon_so_sites_can_be_compared(tmp_path):
    folder = write(tmp_path / "many", [sample("s1", "2020-Bise", "2020-06-03")], [det("s1", f"Fish {i}") for i in range(600)])
    page = EdnaPages(OceanData(folder)).site("Bise")
    assert page["taxa"] == page["taxa_listed"] == len(page["taxa_found"]) == 600


def test_taxon_page_counts_effort_by_year_month_and_site(data):
    page = EdnaPages(OceanData(data)).taxon("Engraulis japonicus")
    assert page["samples_detected"] == 2 and page["samples_total"] == 3 and page["share"] == round(2 / 3, 4)
    assert page["by_year"] == [{"year": 2020, "samples": 1, "detected": 1, "share": 1.0},
                               {"year": 2021, "samples": 2, "detected": 1, "share": 0.5}]
    assert {s["id"]: (s["detected"], s["samples"]) for s in page["sites_detected"]} == {"Asamushi": (1, 2), "Otsuchi-Surface": (1, 1)}
    assert EdnaPages(OceanData(data)).taxon("Control only fish") is None


def test_release_notes_compare_with_the_tables_they_replace(data, tmp_path):
    old = (pd.read_parquet(data / "edna_samples.parquet"), pd.read_parquet(data / "edna_detections.parquet"))
    first = releases.record(*old, "2026-12-02")
    assert first["kind"] == "initial" and first["added"]["samples"] == 3 and first["totals"]["sites"] == 2
    new_samples = pd.concat([old[0], pd.DataFrame([sample("s4", "2024-Kesennuma", "2024-05-01", lat=38.9, lon=141.6)])])
    new_detections = pd.concat([old[1], pd.DataFrame([det("s4", "Sardinops melanostictus", genus="Sardinops")])])
    update = releases.record(new_samples, new_detections, "2027-02-01", old)
    assert update["kind"] == "update" and update["added"]["samples"] == 1
    assert update["added"]["sites"] == ["Kesennuma"] and update["added"]["taxa"] == ["Sardinops melanostictus"]
    assert update["added"]["first"] == "2024-05-01" and update["totals"]["last"] == "2024-05-01"
    notes = tmp_path / "notes.json"
    releases.append(first, notes)
    releases.append(update, notes)
    with pytest.raises(ValueError):
        releases.append(update, notes)
    assert [r["id"] for r in json.loads(notes.read_text())["releases"]] == ["anemone-2026-12-02", "anemone-2027-02-01"]
    with pytest.raises(ValueError):
        releases.record(*old, "not a date")


def test_routes_validate_and_answer(data, monkeypatch):
    monkeypatch.setenv(edna_routes.DATA_ENV, str(data))
    app = FastAPI()
    app.include_router(edna_routes.router)
    http = TestClient(app)
    assert len(http.post("/catalogue/edna/sites", json={}).json()["sites"]) == 2
    assert http.post("/catalogue/edna/site", json={"id": "Asamushi"}).json()["samples"] == 2
    assert http.post("/catalogue/edna/taxon", json={"name": "Sebastes"}).json()["rank"] == "genus"
    assert http.post("/catalogue/edna/site", json={"id": "Nowhere"}).status_code == 404
    assert http.post("/catalogue/edna/site", json={"id": 3}).status_code == 422
    assert http.post("/catalogue/edna/sites", json={"extra": 1}).status_code == 422
    assert http.post("/catalogue/edna/releases", json={}).json()["schema_version"] == "ocean-data-releases-v1"
    monkeypatch.delenv(edna_routes.DATA_ENV)
    assert http.post("/catalogue/edna/sites", json={}).status_code == 503


def test_every_route_is_allowed_through_the_host_auth_and_proxy():
    from api import v1_host
    from api.auth import route_permission
    proxy = (Path(__file__).resolve().parents[1] / "frontend-v1/hosting/lib/proxy.ts").read_text()
    for path in edna_routes.PATHS:
        assert path in v1_host.READ_POST_PATHS and f'"{path}"' in proxy
        assert route_permission("POST", path) == "data:read"


def test_shipped_release_notes_are_valid():
    value = edna_routes.releases()
    assert value["releases"] and all(r["dataset"] == "anemone" for r in value["releases"])
