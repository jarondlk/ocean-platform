"""Files as people really make them: Excel, R, other encodings and slips of the hand (all invented). Read right, or refused in words that help."""
import json
from pathlib import Path
import re
import time

import pytest

from api.user_data_checks import check
from tests.test_user_data import DETECTIONS, SAMPLES

ROOT = Path(__file__).parents[1]
TEXT, FISH = SAMPLES.decode(), DETECTIONS.decode()


def run(samples=TEXT, detections=FISH, encoding="utf-8"):
    return check("edna", {role: content if isinstance(content, bytes) else content.encode(encoding) for role, content in (("samples", samples), ("detections", detections))}, "Asia/Tokyo")


def codes(report, level=None):
    return {p["code"] for p in report["problems"] if level in (None, p["level"])}


CLEAN = run()


@pytest.mark.parametrize("samples, detections", [
    ("\ufeff" + TEXT, "\ufeff" + FISH),
    (TEXT.replace("\n", "\r\n"), FISH.replace("\n", "\r")),
    (TEXT.replace("\n", ",,\n"), FISH.replace("\n", ",\n")),  # empty columns Excel leaves behind
    (TEXT + ",,,,\n\n,,,,\n", "\n" + FISH + "\n\n"),
    (TEXT.replace("A1,", " A1\u00a0,"), FISH),
    (TEXT.replace("38.3", "３８.３"), FISH.replace("12", "１２")),
    (TEXT.replace("2024-06-01 09:30", "２０２４/６/１ ９:３０"), FISH),
    (TEXT.replace("2024-06-01 09:30", "2024年6月1日 9時30分"), FISH),
    ("Survey of the bay\n" + TEXT, "# exported\n" + FISH),
    (TEXT.replace(",", "\t"), FISH.replace(",", "\t")),
])
def test_harmless_oddities_change_nothing(samples, detections):
    report = run(samples, detections)
    assert report["ok"] and {k: v for k, v in report.items() if k != "problems"} == {k: v for k, v in CLEAN.items() if k != "problems"}


@pytest.mark.parametrize("samples, detections, code", [
    (TEXT.encode("utf-16"), FISH, "unreadable"),  # Excel's "Unicode text"
    (TEXT.replace(",", ";"), FISH, "semicolons"),
    (TEXT.replace("38.3", '"38,3"'), FISH, "coordinates_not_numbers"),
    (TEXT.replace("38.3", "38.3°N"), FISH, "coordinates_not_numbers"),
    (TEXT.replace("38.3,141.5", "141.5,38.3"), FISH, "bad_coordinates"),
    (TEXT.replace("2024-06-01", "6/1/2024"), FISH, "bad_date"),
    (TEXT.replace("2024-06-01 09:30", "45444.39"), FISH, "bad_date"),
    (TEXT.replace("2024-06-01 09:30", "2024/6/1 9:30 AM"), FISH, "bad_date"),
    (TEXT, FISH.replace("12", '"1,234"'), "bad_reads"),
    (TEXT, FISH.replace("12", "=SUM(B2:B4)"), "bad_reads"),
    (TEXT, FISH.replace("A1", "Ａ１"), "unknown_sample"),
    ("Sample,,,Place,\n" + TEXT, FISH, "missing_column"),  # merged headings above the real ones
    (TEXT.replace("A2,Bay", "A2,"), FISH, "empty_value"),  # merged site cells
    (TEXT.replace("Bay", "B" * 301), FISH, "too_long"),
    (TEXT.replace("lon\n", "lon,Site\n").replace("141.5\n", "141.5,x\n"), FISH, "duplicate_column"),
    (TEXT + "Total,,,,\n", FISH, "empty_value"),
])
def test_what_cannot_be_read_blocks_saving(samples, detections, code):
    report = run(samples, detections)
    assert code in codes(report, "error") and not report["ok"]


def test_every_problem_has_words_in_both_languages():
    raised = set()
    for name in ("checks", "layouts", "excel", "loggers"):
        raised |= set(re.findall(r'(?:report\.add\(|, |Broken\()"([a-z]+(?:_[a-z]+)+)"', (ROOT / f"api/user_data_{name}.py").read_text()))
    words = (ROOT / "frontend-v1/src/my-data.ts").read_text().split("function problemText")[1].split("function examplesText")[0]
    explained = set(re.findall(r"^    ([a-z_]+): ", words, re.M))
    known = {"missing_file", "bad_date", "needs_time_zone", "bad_reads", "unknown_sample", "excel_file", "old_excel", "several_sheets", "formula_without_result", "merged_cells", "combined_rows", "sample_not_covered"}
    assert known <= explained and known - {"bad_date", "needs_time_zone"} <= raised
    assert {code for code in raised if code not in explained} <= {"sample_id", "cast_id", "is_control", "collected_at", "water_temp_c", "volume_ml", "quantity_type", "depth_m", "logger_id", "euc_jp", "left_out"}
    assert len(re.findall(r"[ぁ-んァ-ヶ一-龠]", words)) > 500


@pytest.mark.parametrize("site, encoding", [("Baía Norte", "cp1252"), ("松島湾", "euc-jp")])
def test_names_are_never_garbled_in_silence(site, encoding):
    report = run(TEXT.replace("Bay", site).encode(encoding))
    assert not report["ok"] or report["sites"] == [[site, 2]] or codes(report)


def test_rows_are_never_lost_to_an_open_quotation_mark():
    rows = TEXT.replace("lon\n", "lon,remarks\n").replace("141.5\nA2", '141.5,"5 m net\nA2')
    report = run(rows[:-1] + ",calm\n")
    assert not report["ok"] or report["summary"]["samples"] == 2


@pytest.mark.parametrize("samples, detections", [(TEXT.replace("Bay", "#REF!"), FISH), (TEXT, FISH.replace("Engraulis japonicus", "#N/A"))])
def test_excel_errors_are_not_names(samples, detections):
    report = run(samples, detections)
    assert not report["ok"] or codes(report, "warning") - {"no_empty_samples"}


def test_impossible_measurements_are_pointed_out():
    report = run(TEXT.replace("lon\n", "lon,water_temp_c\n").replace("141.5\n", "141.5,-999\n"))
    assert "water_temp_c" in {p.get("column") for p in report["problems"]}


def test_a_missing_time_is_mentioned():
    report = run("sample_id,site,date,time\nA1,Bay,2024-06-01,9:30\nA2,Bay,2024-06-02,\n")
    assert codes(report) - {"read_as"}


def test_reports_of_messy_files_can_be_stored():
    header = ",".join(["sample_id", "site", "collected_at", *(f"“列”\\{i}\t" + "長" * 80 for i in range(50))])
    rows = "".join(f"{'試' * 200}{i},{'地' * 250}{i},{'日' * 100}{',' * 50}\n" for i in range(3000))
    fish = "".join(f"X{i},{'種' * 280}{i},{'数' * 100}\n" for i in range(3000)) + "".join(f"{'試' * 200}{i},{'魚' * 280}{i},1\n" for i in range(3000))
    report = run(header + "\n" + rows, "sample_id,taxon,reads\n" + fish)
    assert len(json.dumps(report, ensure_ascii=False, separators=(",", ":"))) + 50_000 < 200_000  # with the room for answers


def seconds(work):
    best = 99.0
    for _ in range(2):
        start = time.perf_counter()
        work()
        best = min(best, time.perf_counter() - start)
    return best


def test_the_time_to_check_follows_the_size_of_the_file():
    many = [f"A{i}" for i in range(2900)]
    samples = "sample_id,site,collected_at\n" + "".join(f"{i},Bay,2024-06-01\n" for i in many)
    short, full = "x\n" * 6000, "".join(f"x{',' * 2900}\n" for _ in range(6))  # about the same number of bytes
    wide = "taxon," + ",".join(many) + "\n"
    assert seconds(lambda: run(samples, wide + short)) < 5 * seconds(lambda: run(samples, wide + full))


@pytest.mark.parametrize("site, encoding", [("Conceição", "cp1252"), ("28°C pool", "cp1252"), ("松島湾", "cp932"), ("アイウ", "cp932"), ("松島湾　お台場", "euc-jp"), ("Bay of 松島", "euc-jp")])
def test_older_encodings_are_read_right_and_said(site, encoding):
    report = run(TEXT.replace("Bay", site).encode(encoding))
    assert report["sites"] == [[site, 2]] and "read_as_encoding" in codes(report, "note")


def test_a_remark_over_several_lines_is_not_a_lost_row():
    remarks = TEXT.replace("lon\n", "lon,remarks\n").replace("141.5\nA2", '141.5,"calm, cold\nwindy, rain"\nA2')
    assert run(remarks)["ok"] and run(remarks)["summary"]["samples"] == 2


def test_an_open_quotation_mark_closed_by_a_later_one_is_refused_where_it_starts():
    head, *rows = TEXT.replace("lon\n", "lon,remarks\n").splitlines()
    report = run("\n".join([head, *(row + (',"5 m net' if len(row.split(",")) == 5 else ',,"5 m net') for row in rows * 2)]) + "\n")
    assert [p["examples"] for p in report["problems"] if p["code"] == "open_quote"] == [[{"row": 2}]]


def test_a_marker_for_missing_data_is_no_temperature_and_na_is_nothing():
    from api.user_data_sites import site_page
    samples = TEXT.replace("lon\n", "lon,water_temp_c\n").replace("141.5\n", "141.5,-999\n")
    page = site_page({"samples": samples.encode(), "detections": DETECTIONS}, "Asia/Tokyo", "Bay", {})
    assert not [t for t in page["temperature"] if t["water_temp_c"] == -999]
    assert run(samples.replace("-999", "NA"))["ok"] and "impossible_value" not in codes(run(samples.replace("-999", "NA")))


def test_one_endless_line_is_refused_quickly():
    start = time.perf_counter()
    assert "too_many_columns" in codes(run("a" + "," * 5_000_000 + "\n"), "error")
    assert time.perf_counter() - start < 2
