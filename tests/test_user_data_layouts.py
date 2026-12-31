"""The same survey in different layouts is read the same way, and what is unclear is never guessed."""
import json
import lzma
from pathlib import Path
import subprocess
import sys

import pytest

from api.user_data_checks import check
from api.user_data_sites import site_page

MOCK = Path(__file__).parent / "fixtures" / "my_data_mock"
LAYOUTS = sorted(p.name for p in MOCK.iterdir() if p.is_dir() and not p.name.startswith(("8", "10", "11")))  # 10 is a folder tree: test_user_data_anemone.py; 11 is loggers: test_user_data_loggers.py
SAMPLES = b"sample_id,site,collected_at\nA1,Bay,2024-06-01\nA2,Bay,2024-06-02\n"


def files(folder):
    return {f.stem: f.read_bytes() for f in (MOCK / folder).iterdir()}


def run(detections, samples=SAMPLES):
    return check("edna", {"samples": samples, "detections": detections}, "Asia/Tokyo")


def codes(report, level=None):
    return {p["code"] for p in report["problems"] if level in (None, p["level"])}


def test_the_mock_survey_by_hand():
    report = check("edna", files("1-template"), "Asia/Tokyo")
    assert not report["problems"] and report["sites"] == [["Mock Bay", 3], ["Mock Cape", 3]]
    assert report["summary"] == {"samples": 7, "sites": 2, "controls": 1, "with_coordinates": 7, "first": "2024-06-01", "last": "2024-07-01",
                                 "detections": 12, "taxa": 4, "reads": 2847, "samples_without_detections": 1}


@pytest.mark.parametrize("folder", LAYOUTS)
def test_every_layout_gives_the_same_survey(folder):
    reference, report = check("edna", files("1-template"), "Asia/Tokyo"), check("edna", files(folder), "Asia/Tokyo")
    assert report["ok"], report["problems"]
    assert {k: report[k] for k in ("summary", "names", "sites", "places")} == {k: reference[k] for k in ("summary", "names", "sites", "places")}
    for site in ("Mock Bay", "Mock Cape"):
        page, wanted = site_page(files(folder), "Asia/Tokyo", site, {}), site_page(files("1-template"), "Asia/Tokyo", site, {})
        if folder[0] in "4567":  # these layouts carry no water temperature
            assert page["temperature"] == [] and len(wanted.pop("temperature")) == 3
            del page["temperature"]
        assert page == wanted
    # Whatever was read in another way than written is shown.
    assert folder == LAYOUTS[0] or "read_as" in codes(report, "note")


@pytest.mark.parametrize("folder", LAYOUTS)
def test_detections_can_be_added_before_the_samples(folder):
    report = check("edna", {"detections": files(folder)["detections"]}, "Asia/Tokyo")
    assert codes(report, "error") == {"missing_file"} and report["summary"]["reads"] == 2847


@pytest.mark.parametrize("genus, species, name", [
    ("Sebastes", "sp.", "Sebastes"), ("Sebastes", "spp.", "Sebastes"), ("Sebastes", "sp", "Sebastes sp"), ("Sebastes", "sp. 1", "Sebastes sp. 1"), ("Sebastes", "cf. inermis", "Sebastes cf. inermis"),
    ("Sebastes", "S. inermis", "Sebastes inermis"), ("Sebastes", "S. cf. inermis", "Sebastes cf. inermis"), ("Sebastes", "Inermis", "Sebastes inermis"), ("Sebastes", "inermis/ventricosus", "Sebastes inermis/ventricosus"),
    ("Sebastes", "uncultured Sebastes", "Sebastes"), ("g__Sebastes", "s__inermis", "Sebastes inermis"), ("メバル属", "sp.", "メバル属"),
    # These say enough themselves, or don't belong to the genus.
    ("Sebastes", "Sebastes sp. 1", "Sebastes sp. 1"), ("Sebastes", "Sebastes inermis", "Sebastes inermis"), ("Chelon", "Liza haematocheila", "Liza haematocheila"), ("Sebastes", "T. niphobles", "T. niphobles"),
    ("Sebastes", "メバル", "メバル"), ("unidentified Sebastidae", "unidentified Sebastidae", "unidentified Sebastidae"), ("", "sp.", "Fishidae"), ("NA", "Sebastes inermis", "Sebastes inermis"), ("Sebastes", "", "Sebastes")])
def test_a_species_beside_its_genus(genus, species, name):
    assert run(f"sample_id,family,genus,species,reads\nA1,Fishidae,{genus},{species},5\n".encode())["names"] == [[name, 1]]
    assert run(f"family,genus,species,A1,A2\nFishidae,{genus},{species},5,0\n".encode())["names"] == [[name, 1]]


def test_two_genera_without_a_species_stay_apart():
    assert run(b"sample_id,genus,species,reads\nA1,Sebastes,sp.,5\nA1,Takifugu,sp.,6\n")["names"] == [["Sebastes", 1], ["Takifugu", 1]]
    assert run(b"sample_id,genus,taxon,reads\nA1,Mugil,Mugilidae,5\nA1,Mugil,Mullet,5\n")["names"] == [["Mugilidae", 1], ["Mullet", 1]]


@pytest.mark.parametrize("header", ["genus,specificEpithet", "属,種小名"])
def test_an_epithet_in_a_column_of_its_own(header):
    report = run(f"sample_id,{header},reads\nA1,Sebastes,inermis,5\nA2,Sebastes,,6\n".encode())
    assert report["names"] == [["Sebastes", 1], ["Sebastes inermis", 1]] and "ignored_column" not in codes(report)
    named = run(f"sample_id,scientificName,{header},reads\nA1,Mugil cephalus cephalus,Mugil,cephalus,5\nA2,Mugil,Mugil,cephalus,5\n".encode())
    assert named["names"] == [["Mugil cephalus", 1], ["Mugil cephalus cephalus", 1]]


@pytest.mark.parametrize("lineage, name", [
    ("D_0__Eukaryota;D_4__Mugilidae;D_5__Mugil;D_6__Mugil cephalus", "Mugil cephalus"), ("D_0__Eukaryota;D_5__Mugil;D_6__uncultured fish", "Mugil"), ("k__Eukaryota|g__Mugil|s__Mugil_cephalus", "Mugil cephalus"),
    ("k__Eukaryota,g__Mugil,s__cephalus", "Mugil cephalus"), ("Eukaryota,Chordata,Mugilidae,Mugil,Mugil cephalus", "Mugil cephalus"), ("Eukaryota|Chordata|Mugilidae|Mugil|Mugil_cephalus", "Mugil cephalus"),
    ("f__Mugilidae;g__Mugil;s__sp.", "Mugil"), ("f__Mugilidae;g__Mugil;s__", "Mugil"), ("f__Mugilidae;g__;s__", "Mugilidae"), ("f__Mugilidae|g__Mugil|s__", "Mugil"), ("f__Mugilidae;g__;s__sp.", "Mugilidae"),
    # No lineages: an author, and a list of names.
    ("Mugil cephalus Linnaeus, 1758", "Mugil cephalus Linnaeus, 1758"), ("Mugil cephalus|AB123|99.1", "Mugil cephalus|AB123|99.1"), ("Mugil, Chelon, Liza, Sebastes inermis", "Mugil, Chelon, Liza, Sebastes inermis")])
def test_the_ways_a_lineage_is_written(lineage, name):
    assert run(f'sample_id,taxonomy,reads\nA1,"{lineage}",5\n'.encode())["names"] == [[name, 1]]


def test_rows_marked_absent_are_no_detections():
    report = run(b"eventID,scientificName,organismQuantity,occurrenceStatus\nA1,Mugil cephalus,5,present\nA2,Mugil cephalus,9,absent\nA2,Sebastes inermis,,Absent\n")
    assert report["ok"] and report["names"] == [["Mugil cephalus", 1]] and report["summary"]["reads"] == 5
    assert "absent_rows" in codes(report, "note")


def test_names_numbered_because_they_repeat_are_one_species():
    wide = run(b"species,A1,A2\nMugil cephalus,3,0\nMugil cephalus.1,2,4\nSebastes sp,1,0\nSebastes sp.1,1,0\n")
    assert wide["names"] == [["Mugil cephalus", 2], ["Sebastes sp", 1], ["Sebastes sp.1", 1]] and wide["summary"]["reads"] == 11 and "combined_rows" in codes(wide, "note")
    matrix = run(b"sample_id,Mugil.cephalus,Mugil.cephalus.1,Takifugu.1\nA1,3,2,1\nA2,0,4,0\n")
    assert matrix["ok"] and matrix["names"] == [["Mugil cephalus", 2], ["Takifugu.1", 1]] and matrix["summary"]["reads"] == 10


@pytest.mark.parametrize("kind, file", [("ctd", "profiles"), ("logger", "temperatures")])
def test_lines_an_instrument_writes_above_or_below_the_column_names(kind, file):
    block = b"[Head]\n" + b"".join(b"Key%d=1\n" % n for n in range(8)) + b"[Item]\nstation,time,temperature_c\nS1,2024-06-01 10:00,18\n"
    assert "header_block" in codes(check(kind, {file: block}, "UTC"), "error")
    units = b"site,time,temperature_c\n(none),(none),(deg C)\nS1,2024-06-01 10:00,18\n"
    assert ("unit_row" in codes(check(kind, {file: units}, "UTC"), "error")) == (kind == "logger")


def test_mistakes_are_explained_not_guessed():
    report = check("edna", files("8-mistakes"), "Asia/Tokyo")
    found = {p["code"]: p for p in report["problems"]}
    assert codes(report, "error") == {"bad_date", "unknown_sample_column", "bad_reads"}
    assert found["bad_date"]["examples"][0]["value"].startswith("15/06/2024") and found["unknown_sample_column"]["column"] == "MK06"
    assert found["maybe_control"]["examples"][0]["value"] == found["sample_not_covered"]["examples"][0]["value"] == "Blank1"


def test_the_mock_files_are_what_the_script_writes(tmp_path):
    copy = tmp_path / "make.py"
    copy.write_text((MOCK / "make.py").read_text(encoding="utf-8"), encoding="utf-8")
    subprocess.run([sys.executable, str(copy)], check=True)
    for file in MOCK.rglob("*.xz"):  # packed bytes can differ between versions of the library
        assert lzma.decompress((tmp_path / file.relative_to(MOCK)).read_bytes()) == lzma.decompress(file.read_bytes()), file
    for file in MOCK.glob("*/*sv"):
        assert (tmp_path / file.relative_to(MOCK)).read_bytes() == file.read_bytes(), file


@pytest.mark.parametrize("detections, names", [
    (b"taxon,A1,A2\nMugil cephalus,3,\nMugil cephalus,2,1\n", [["Mugil cephalus", 2]]),
    (b"Genus,Species,A1\nMugil,cephalus,3\nTakifugu,NA,1\nTakifugu,Takifugu niphobles,1\n", [["Mugil cephalus", 1], ["Takifugu", 1], ["Takifugu niphobles", 1]]),
    (b"sample,taxonomy,reads\nA1,Eukaryota;Chordata;Mugilidae;Mugil;cephalus,3\nA1,k__A;f__Gobiidae;g__;s__,2\n", [["Gobiidae", 1], ["Mugil cephalus", 1]]),
    # Placeholders name nothing; a rank above does.
    (b"family,species,A1\nGobiidae,Unassigned,3\n,Unassigned,9\n", [["Gobiidae", 1]]),
    # Measurements beside a community matrix are not fish.
    (b"sample_id,site,pH,Mugil cephalus\nA1,Bay,8.1,3\nA2,Bay,8.0,0\n", [["Mugil cephalus", 1]]),
])
def test_names_come_from_the_most_exact_column(detections, names):
    report = run(detections)
    assert report["ok"], report["problems"]
    assert report["names"] == names


@pytest.mark.parametrize("detections, code", [
    (b"taxon,A1,A2,A3\nMugil cephalus,1,1,1\n", "unknown_sample_column"),
    (b"taxon,B1,B2\nMugil cephalus,x,y\n", "no_sample_columns"),
    (b"taxon,A1,A1\nMugil cephalus,1,2\n", "duplicate_column"),
    (b"taxon,A1\nMugil cephalus,0.25\n", "bad_reads"),
    (b"eventID,scientificName,organismQuantity,organismQuantityType\nA1,Mugil cephalus,3,individuals\n", "not_reads"),
    (b"sample_id,fish\nA1,Mugil cephalus\n", "missing_column"),
    (b"sample_id,taxon,reads\nA1,,5\n", "empty_value"),
    (b"sample_id,Mugil cephalus\nA1,4\nA1,4\n", "duplicate_detection"),
    (b"sample_id,Mugil cephalus\nA9,4\n", "unknown_sample"),
    # Repeated rows that nothing tells apart, or that carry the same id.
    (b"sample_id,taxon,reads\nA1,Mugil cephalus,4\nA1,Mugil cephalus,3\n", "duplicate_detection"),
    (b"sample_id,asv_id,taxon,reads\nA1,x1,Mugil cephalus,4\nA1,x2,Mugil cephalus,3\nA1,X1,Mugil cephalus,4\n", "duplicate_detection"),
    (b"sample_id,asv_id,taxon,reads\nA1,x1,Mugil cephalus,4\nA1,,Mugil cephalus,3\n", "duplicate_detection"),
    (b"sample_id,asv_id,taxon,reads\nA1,,Mugil cephalus,4\nA1,x1,Mugil cephalus,3\n", "duplicate_detection"),
    (b"sample_id,replicate,taxon,reads\nA1,1,Mugil cephalus,4\nA1,2,Mugil cephalus,3\n", "duplicate_detection"),
    (b"asv_id,taxon,A1\nx1,Mugil cephalus,4\nx1,Mugil cephalus,4\n", "duplicate_detection"),
    # Adding up never hides an amount that isn't a count.
    (b"sample_id,asv_id,taxon,reads\nA1,x1,Mugil cephalus,4\nA1,x2,Mugil cephalus,0.5\n", "bad_reads"),
])
def test_what_is_unclear_blocks_saving(detections, code):
    assert code in codes(run(detections), "error")


@pytest.mark.parametrize("column", ["asv_id", "#OTU ID", "Feature ID", "DNA_sequence", "塩基配列", "occurrenceID"])
def test_rows_the_file_tells_apart_are_added_up(column):
    report = run(f"sample_id,{column},taxon,reads\nA1,x1,Mugil cephalus,4\nA1,x2,Mugil cephalus,3\nA2,x1,Mugil cephalus,2\nA1,x3,Takifugu,1\n".encode())
    assert report["ok"] and report["summary"]["detections"] == 3 and report["summary"]["reads"] == 10
    assert codes(report, "note") == {"combined_rows"} and "ignored_column" not in codes(report)
    assert next(p for p in report["problems"] if p["code"] == "combined_rows")["count"] == 1


def test_a_variant_id_comes_before_a_record_id():
    """Two records of the same variant in a sample may be one result written twice."""
    report = run(b"occurrenceID,sample_id,asv_id,taxon,reads\no1,A1,x1,Mugil cephalus,4\no2,A1,x1,Mugil cephalus,4\n")
    assert "duplicate_detection" in codes(report, "error")


@pytest.mark.parametrize("header, value, controls", [
    ("sample_type", "Seawater", 0), ("sample_type", "PCR negative control", 1), ("sample_type", "non-control", 0), ("control", "blank", 1), ("is_control", "", 0)])
def test_sample_types_say_which_samples_are_controls(header, value, controls):
    report = run(b"taxon,A1\nMugil cephalus,1\n", f"sample_id,site,collected_at,{header}\nA1,Bay,2024-06-01,{value}\n".encode())
    assert "bad_flag" not in codes(report) and report["summary"]["controls"] == controls
    assert ("read_as_control" in codes(report, "note")) == bool(controls)


def test_an_unclear_control_flag_is_asked_about():
    assert "bad_flag" in codes(run(b"taxon,A1\nMugil cephalus,1\n", b"sample_id,site,collected_at,is_control\nA1,Bay,2024-06-01,maybe\n"))


def test_very_wide_files_stay_bounded():
    header = ",".join(f"extra column {i} " + "x" * 60 for i in range(2500))
    report = run(f"taxon,A1,{header}\nMugil cephalus,1,{','.join(['1'] * 2500)}\n".encode())
    assert len(json.dumps(report)) < 20_000 and sum(p["count"] for p in report["problems"] if p["code"] == "unknown_sample_column") == 2500
    assert "too_many_columns" in codes(run(("taxon," + ",".join(f"S{i}" for i in range(3001)) + "\nX,1\n").encode()))
