"""My data answers within its limits, and in seconds, for files far from any real one. All data invented."""
import base64
import json
import lzma
import time

import pytest

from api import user_data_anemone as anemone, user_data_excel as excel
from api.user_data_checks import check
from tests.excel_files import workbook

SECONDS = 10  # each takes under 2 on a laptop


@pytest.fixture(autouse=True)
def in_time():
    start = time.process_time()
    yield
    assert time.process_time() - start < SECONDS


def codes(report):
    return {problem["code"] for problem in report["problems"]}


def folder(**files):
    return json.dumps({f"run/{name}.tsv.xz": base64.b64encode(lzma.compress(text.encode())).decode() for name, text in files.items()}).encode()


def refused(bundle):
    with pytest.raises(anemone.Unreadable) as found:
        anemone.convert(bundle)
    return found.value.code


@pytest.mark.parametrize("table", [
    "station,date,depth_m,temperature_c\nS,2024-06-01" + " " * 120_000 + "x,1,5\n",
    "cast_id,date,depth_m,temperature_c\n2024-01-01-" + "a " * 60_000 + "é_,2024-06-01,1,5\n",
])
def test_nothing_is_made_from_a_very_long_cell(table):
    assert "missing_column" in codes(check("ctd", {"profiles": table.encode()}))


def test_a_chosen_cast_is_not_made_from_very_long_cells():
    table = "station,date,depth_m,temperature_c\n" + ("S,2024-06-01" + " " * 100_000 + "x,1,5\n") * 50
    report = check("ctd", {"profiles": table.encode(), "columns": {"profiles": {"cast_id": "=station+date"}}})
    assert not report["ok"] and "nothing_to_make" in codes(report)


def test_the_lines_of_an_anemone_folder_have_a_limit(monkeypatch):
    monkeypatch.setattr(anemone, "MAX_LINES", 5)
    lines, fish = "samplename\tkey\tvalue\ns1\tsamp_name\tA\n", "samplename\tspecies\tnreads\n" + "s1\tMugil cephalus\t1\n" * 2
    assert anemone.convert(folder(sample=lines + "s1\tnote\tx\n" * 2, community_qc3nn_target=fish))[2]["samples"] == 1
    assert refused(folder(sample=lines + "s1\tnote\tx\n" * 3, community_qc3nn_target=fish)) == "anemone_too_large"  # both files count


def test_an_anemone_file_of_many_samples_or_columns_is_refused():
    assert refused(folder(sample="samplename\tkey\tvalue\n" + "".join(f"s{i}\tk\tv\n" for i in range(400_000)))) == "anemone_too_large"
    assert refused(folder(sample="samplename\tkey\tvalue" + "\tx" * 1_000_000 + "\n" + "a\n" * 2_000_000)) == "anemone_too_large"


def test_hidden_columns_listed_many_times_count_once():
    columns = "<cols>" + '<col min="4" max="16384" hidden="1"/>' * 60_000 + "</cols>"
    sheet = excel.open_sheet(workbook({"rows": [["sample_id", "site", "collected_at", "salinity"], ["A1", "Bay", "2024-06-01", 33]], "columns": columns}))
    assert len(list(sheet.rows)) == 2 and len(sheet.hidden_columns) == 1


LOGGED = "site,time,temperature_c,depth_m,lat,lon\n"


@pytest.mark.parametrize("row", [
    lambda i: f"S,2021-{1 + i % 12:02d}-{1 + i % 28:02d} {i % 24:02d}:{i % 60:02d}:{i % 59:02d},{10 + i % 9},{i / 7:.4f},{35 + i * 1e-6:.6f},139",  # another depth and place in every row
    lambda i: f"S{i % 200},2021-01-{1 + i % 28:02d} {i % 24:02d}:{i % 60:02d},{10 + i % 9},{i % 4000},,",  # as many loggers as are allowed, in no order
    lambda i: f"S,{1 + i % 12:02d}/{1 + i // 12 % 28:02d}/{i // 400 % 100:02d} 10:00,x,,,",  # nothing can be read
])
def test_a_long_logger_file_is_checked_in_time(row):
    text = LOGGED + "\n".join(map(row, range(300_000)))
    if len(text) > 25_000_000:
        raise AssertionError("not a file that could be sent")
    report = check("logger", {"temperatures": text.encode()}, "UTC")
    assert len(json.dumps(report)) < 200_000


def test_more_loggers_or_rows_than_allowed_are_refused():
    many = check("logger", {"temperatures": (LOGGED + "".join(f"S{i},2021-01-01 10:00,15,,,\n" for i in range(300_000))).encode()}, "UTC")
    assert "too_many_loggers" in codes(many)
    assert "too_many_rows" in codes(check("logger", {"temperatures": (LOGGED + "S,2021-01-01 10:00,15,,,\n" * 300_001).encode()}, "UTC"))
