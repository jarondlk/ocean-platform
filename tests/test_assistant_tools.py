"""Read-only assistant tools on a tiny synthetic data set (no network, no model)."""
from pathlib import Path

import pandas as pd
import pytest

from assistant.agent import SYSTEM
from assistant.places import match_area
from assistant.tools import TOOL_NAMES, OceanData, Tools


@pytest.fixture
def tools(tmp_path: Path) -> Tools:
    def t(s):
        return pd.Timestamp(s, tz="UTC")

    pd.DataFrame([
        {"sample_id": "s1", "project": "P", "run": "R", "site_code": "AMS", "site": "Asamushi", "collected_utc": t("2021-06-03"),
         "collected_local": "", "lat": 40.9, "lon": 140.86, "water_temp_c": 18.0, "salinity": 33.0, "device": "bucket",
         "volume_ml": 1000.0, "is_control": False, "source_url": "u1"},
        {"sample_id": "s2", "project": "P", "run": "R", "site_code": "AMS", "site": "Asamushi", "collected_utc": t("2021-06-20"),
         "collected_local": "", "lat": 40.9, "lon": 140.86, "water_temp_c": 20.0, "salinity": 33.0, "device": "bucket",
         "volume_ml": 1000.0, "is_control": False, "source_url": "u2"},
        {"sample_id": "s3", "project": "P", "run": "R", "site_code": "UTO", "site": "OtsuchiBay", "collected_utc": t("2021-01-10"),
         "collected_local": "", "lat": 39.35, "lon": 141.93, "water_temp_c": 8.0, "salinity": 33.5, "device": "bucket",
         "volume_ml": 1000.0, "is_control": False, "source_url": "u3"},
        {"sample_id": "nc", "project": "P", "run": "R", "site_code": "AMS", "site": "Asamushi", "collected_utc": t("2021-06-03"),
         "collected_local": "", "lat": None, "lon": None, "water_temp_c": None, "salinity": None, "device": "",
         "volume_ml": None, "is_control": True, "source_url": "u4"},
    ]).to_parquet(tmp_path / "edna_samples.parquet")
    def row(sid, taxon, rank, genus, reads):
        return {"sample_id": sid, "taxon": taxon, "rank": rank, "class": "Actinopteri", "order": "O", "family": "F",
                "genus": genus, "species": taxon if rank == "species" else f"unidentified {genus}",
                "reads": reads, "copies_per_ml": 1.0}
    pd.DataFrame([row("s1", "Engraulis japonicus", "species", "Engraulis", 500), row("s2", "Sebastes", "genus", "Sebastes", 90),
                  row("s3", "Engraulis japonicus", "species", "Engraulis", 40), row("nc", "Engraulis japonicus", "species", "Engraulis", 3)]
                 ).to_parquet(tmp_path / "edna_detections.parquet")
    pd.DataFrame([{"sample_id": "s1", "day": "2021-06-03", "sst_c": 16.0, "sst_lat": 40.9, "sst_lon": 140.86, "distance_km": 0.5},
                  {"sample_id": "s2", "day": "2021-06-20", "sst_c": 19.0, "sst_lat": 40.9, "sst_lon": 140.86, "distance_km": 0.5},
                  {"sample_id": "s3", "day": "2021-01-10", "sst_c": 9.0, "sst_lat": 39.35, "sst_lon": 141.93, "distance_km": 1.0}]
                 ).to_parquet(tmp_path / "edna_sst.parquet")
    pd.DataFrame([{"cast_id": "2024-01-O-s1", "area": "Onagawa", "station": "s1", "date": pd.Timestamp("2024-01-18"),
                   "max_depth_m": 1.0, "observations": 2}]).to_parquet(tmp_path / "ctd_casts.parquet")
    pd.DataFrame([{"cast_id": "2024-01-O-s1", "area": "Onagawa", "station": "s1", "date": pd.Timestamp("2024-01-18"), "depth": d,
                   "temperature_c": 11.9 + d / 10, "salinity": 34.0, "do_percent": 110.0, "do_mg_l": 9.7, "chl_a": 0.7,
                   "turbidity": 0.2, "sigma_t": 25.8, "density": 1025.8, "pH": None} for d in (0.0, 1.0)]
                 ).to_parquet(tmp_path / "ctd_profiles.parquet")
    return Tools(OceanData(tmp_path))


def test_every_listed_tool_exists_and_is_documented(tools):
    for name in TOOL_NAMES:
        assert callable(getattr(tools, name)) and getattr(tools, name).__doc__


def test_places_resolve_japanese_names_and_the_mutsu_bay_failure_from_cop17():
    assert match_area("陸奥湾")[0] == match_area("Mutsu Bay")[0] == "Mutsu Bay"
    assert match_area("西日本")[0] == "Western Japan"
    assert match_area("Nowhere at all") is None


def test_place_search_finds_sites_inside_a_named_area(tools):
    result = tools.find_places("陸奥湾")
    assert result["samples"] == 2 and result["sites"][0]["site"] == "Asamushi"


def test_controls_are_excluded_unless_asked(tools):
    assert tools.overview()["edna"]["samples"] == 3
    assert tools.list_samples(place="Asamushi")["total"] == 2
    assert tools.list_samples(place="Asamushi", include_controls=True)["total"] == 3


def test_samples_say_the_device_they_were_taken_with(tools):
    result = tools.list_samples(limit=1)
    assert result["samples_by_device"] == {"bucket": 3} and result["samples"][0]["device"] == "bucket"
    assert tools.list_samples(include_controls=True)["samples_by_device"] == {"bucket": 3, "not recorded": 1}


def test_what_ocean_holds_but_no_tool_reads_is_told():
    held = SYSTEM[SYSTEM.index("In OCEAN, but not readable"):SYSTEM.index("How to answer")]
    assert "Metagenome" in held and "Context Catalog" in held and "copies per mL" in held
    assert "never that it isn't recorded" in SYSTEM


def test_frequency_always_carries_its_denominator(tools):
    result = tools.detection_frequency(taxon="Engraulis japonicus")
    assert (result["samples_with_taxon"], result["samples_examined"], result["frequency"]) == (2, 3, 0.667)
    june = tools.detection_frequency(taxon="Engraulis", months=[6], group_by="month")
    assert june["groups"] == [{"month": 6, "samples": 2, "detected": 1, "frequency": 0.5}]
    assert any("not a count of fish" in line for line in result["limits"])


def test_sample_taxa_reports_rank(tools):
    result = tools.sample_taxa("s2")
    assert result["taxa"][0]["rank"] == "genus" and result["by_rank"] == {"genus": 1}


def test_sst_comparison_refuses_tiny_groups_and_states_association(tools):
    assert "too few" in tools.compare_by_sst("Engraulis japonicus")["error"]


def test_area_sst_series_lists_missing_days(tools, tmp_path):
    days = pd.to_datetime(["2021-06-01", "2021-06-02", "2021-06-04"])
    pd.DataFrame({"area": "Mutsu Bay", "lat": 40.9, "lon": 140.85, "day": days, "sst_c": [15.0, None, 16.0]}
                 ).to_parquet(tools.data.root / "area_sst.parquet")
    result = tools.area_sst_series("陸奥湾", "2021-06-01", "2021-06-04")
    assert (result["calendar_days"], result["days_with_sst"], result["missing_days"]) == (4, 2, 2)
    assert result["missing_dates"] == ["2021-06-02", "2021-06-03"]
    assert "error" in tools.area_sst_series("Atlantis")


def test_ctd_summary_groups_by_month(tools):
    result = tools.ctd_profiles(area="Onagawa", variable="temperature_c")
    assert result["groups"][0]["month"] == "2024-01" and result["observations"] == 2
    assert "error" in tools.ctd_profiles(variable="not_a_column")
