"""Excel files in My data: the same report and rows as the same table saved as CSV, and nothing lost, shifted or guessed in silence. All data invented."""
import base64
from datetime import date, datetime
import gzip
import json
from pathlib import Path
import time
import tracemalloc
import uuid

import pytest
from sqlalchemy import text

from api import user_data_excel as excel
from api.user_data_casts import cast_list
from api.user_data_chat import switched_on
from api.user_data_checks import RULES, _Report, check
from api.user_data_layouts import CHOICES, SHEET as PICK, read_detections, read_profiles, read_samples
from api.user_data_sites import _read
from tests.excel_files import DAY, HEAD, MAIN, Shown, Xml, as_excel, workbook, zipped
from tests.test_user_data import DETECTIONS, SAMPLES, client, codes, draft, independent, post, ready, upload, upload_new  # noqa: F401  (fixtures)
from tests.test_user_data_changes import named  # noqa: F401  (fixture)
from tests.test_user_data_ctd import CTD, PSU

MOCK = Path(__file__).parent / "fixtures" / "my_data_mock"
NOW = datetime.fromisoformat("2030-01-01T00:00:00+00:00")
HEADER = ["sample_id", "site", "collected_at"]


def problems(report, code):
    return [p for p in report["problems"] if p["code"] == code]


def samples(*rows, header=HEADER, **options):
    """The check of a samples file alone, so `missing_file` is always there."""
    return check("edna", {"samples": workbook([header, *rows], **options)}, "Asia/Tokyo", now=NOW)


def cells(*values, **options):
    """What one row of cells is read as."""
    return next(excel.open_sheet(workbook([list(values)], **options)).rows)[1]


def broken(content):
    with pytest.raises(excel.Broken) as found:
        list(excel.open_sheet(content).rows)
    return found.value.code


# ---- the same as CSV ----

@pytest.mark.parametrize("folder", sorted(p.name for p in MOCK.iterdir() if p.is_dir() and any(p.glob("*.?sv")) and not p.name.startswith("11")))  # 11 is loggers
def test_every_layout_gives_the_same_report_and_rows_as_its_text_file(folder):
    """Samples; detections as long, wide, one column per rank, lineage, matrix and variants; Japanese; and a file full of mistakes."""
    plain, books = {}, {}
    for path in (MOCK / folder).iterdir():
        role = "samples" if any(word in path.name for word in ("sample", "event", "metadata", "試料")) else "detections"
        content = path.read_bytes()
        words = next(t for t in (_decoded(content, e) for e in ("utf-8-sig", "cp932")) if t)
        delimiter = "\t" if words.splitlines()[1].count("\t") else ","
        plain[role], books[role] = words.encode(), as_excel(words, delimiter)
    assert set(plain) == {"samples", "detections"}
    assert check("edna", books, "Asia/Tokyo", now=NOW) == check("edna", plain, "Asia/Tokyo", now=NOW)
    known = {record["sample_id"] for _, record in read_samples(plain["samples"], _Report())}
    assert read_samples(books["samples"], _Report()) == read_samples(plain["samples"], _Report())
    assert read_detections(books["detections"], known, _Report()) == read_detections(plain["detections"], known, _Report())


def _decoded(content, encoding):
    try:
        return content.decode(encoding)
    except UnicodeDecodeError:
        return None


def test_ctd_casts_are_the_same():
    plain = CTD.replace(b".0", b"")  # as Excel itself saves 16.0
    book = as_excel(CTD)
    assert check("ctd", {"profiles": book}, None, PSU, now=NOW) == check("ctd", {"profiles": plain}, None, PSU, now=NOW)
    assert read_profiles(book, _Report()) == read_profiles(plain, _Report())
    assert cast_list({"profiles": book}, None) == cast_list({"profiles": plain}, None)


def test_the_templates_opened_in_excel_and_saved_pass():
    templates = json.loads((Path(__file__).parents[1] / "frontend-v1/src/my-data-templates.json").read_text())
    for kind, roles in (("edna", ("samples", "detections")), ("ctd", ("profiles",))):
        assert check(kind, {r: as_excel(templates[r]) for r in roles}, "Asia/Tokyo") == check(kind, {r: templates[r].encode() for r in roles}, "Asia/Tokyo")


def test_problems_point_at_the_row_numbers_seen_in_excel():
    rows = [["Survey of the bay"], [], HEADER, ["A1", "Bay", date(2024, 6, 1)], [], [None, None, "  "], ["A2", "Bay", "June"]]
    report = check("edna", {"samples": workbook(rows)}, "UTC")
    assert problems(report, "bad_date")[0]["examples"] == [{"row": 7, "value": "June"}]
    assert problems(report, "title_row")[0]["examples"] == [{"row": 1}]
    assert report["summary"]["samples"] == 2


def test_a_table_that_starts_further_down_and_right():
    book = workbook({"rows": [[None, None, *HEADER], [None, None, "A1", "Bay", date(2024, 6, 1)]], "first": 9})
    assert [line for line, _ in excel.open_sheet(book).rows] == [9, 10]
    assert read_samples(book, _Report()) == [(10, {"sample_id": "A1", "site": "Bay", "collected_at": "2024-06-01"})]


# ---- cells ----

@pytest.mark.parametrize("value, seen", [
    (17.1, "17.1"), (Xml("|<v>17.100000000000001</v>"), "17.1"), (Xml("|<v>0.30000000000000004</v>"), "0.3"), (Xml("|<v>5.0</v>"), "5"), (Xml("|<v>1E3</v>"), "1000"),
    (0, "0"), (-1.5, "-1.5"), (123456789012345, "123456789012345"), (Xml("|<v>1.5E-05</v>"), "1.5e-05"),
    (True, "TRUE"), (False, "FALSE"), ("007", "007"), (" x ", " x "), (Xml('t="e"|<v>#N/A</v>'), "#N/A"), (Xml('t="e"|<v>#SPILL!</v>'), "#VALUE!"),
    (Xml('t="inlineStr"|<is><t>松島</t></is>'), "松島"), (Xml('t="inlineStr"|<is><r><t>Mugil </t></r><r><t>cephalus</t></r></is>'), "Mugil cephalus"),
    (Xml('t="inlineStr"|<is><t>松島</t><rPh sb="0" eb="2"><t>マツシマ</t></rPh></is>'), "松島"),
    (Xml('t="str"|<f>A1&amp;"x"</f><v>A&lt;x</v>'), "A<x"), (Xml("|<f>1+1</f><v>2</v>"), "2"), ("a_x000D_\nb", "a\r\nb"), ("_x0000__xD800_", "_xD800_"),
    (Shown(7, "000"), "007"), (Shown(7, '"St"00'), "St07"), (Shown(17.1, "0"), "17.1"), (Shown(1.25, '0.0" m"'), "1.25"), (Shown(5, "[Red]General"), "5"),
    (Shown(12, "0.00E+00"), "12"), (Shown(0.95, "0.0%"), "95%"), (Shown(0.07, 9), "7%"), (Shown(1234, "#,##0"), "1234"),
])
def test_a_cell_is_read_as_excel_shows_it_without_losing_digits(value, seen):
    assert cells(value) == [seen]


@pytest.mark.parametrize("value, seen", [
    (date(2024, 6, 1), "2024-06-01"), (datetime(2024, 6, 1, 9, 30), "2024-06-01 09:30"), (datetime(2024, 6, 1, 23, 59, 59), "2024-06-01 23:59:59"),
    (datetime(2024, 6, 1), "2024-06-01 00:00"),  # shown with a time
    (Shown(45444.395833333336, DAY), "2024-06-01 09:30"),  # a time the format hides is still what was entered
    (Shown(45444, 14), "2024-06-01"), (Shown(45444, 31), "2024-06-01"), (Shown(45444, '[$-411]ggge"年"m"月"d"日";@'), "2024-06-01"), (Shown(45444, "yyyy/m/d(aaa)"), "2024-06-01"),
    (Shown(45444, "dddd"), "2024-06-01"), (Shown(45444.5, r"yyyy\-mm\-dd\Thh:mm:ss"), "2024-06-01 12:00"),
    # What Excel added by itself is not told as if the person had written it.
    (Shown(45444, 17), "2024-06"), (Shown(45444, 'm"月"d"日"'), "06-01"), (Shown(45444, "yyyy"), "2024"),
    (Shown(0.395833333333333, "h:mm"), "09:30"), (Shown(45444.395833333336, 'h"時"mm"分"'), "09:30"), (Shown(1.5, "[h]:mm"), "36:00"), (Shown(0.5, "h:mm AM/PM"), "12:00"),
    (Shown(1, DAY), "1900-01-01"), (Shown(59, DAY), "1900-02-28"), (Shown(60, DAY), "1900-02-29"), (Shown(61, DAY), "1900-03-01"), (Shown(0, DAY), "1900-01-00"),
    (Shown(-1, DAY), "########"), (Shown(20240601, DAY), "########"),
    (Xml('t="d"|<v>2024-06-01T09:30:00</v>'), "2024-06-01T09:30:00"),
])
def test_dates_become_iso_text(value, seen):
    assert cells(value) == [seen]


def test_workbooks_that_count_from_1904():
    when = [date(2024, 6, 1), datetime(2024, 6, 1, 9, 30), date(1904, 1, 1)]
    assert cells(*when, from_1904=True) == ["2024-06-01", "2024-06-01 09:30", "1904-01-01"]
    assert cells(Shown(45444 - 1462, DAY), from_1904=True) == ["2024-06-01"] and cells(Shown(45444 - 1462, DAY)) == ["2020-05-31"]


def test_a_date_is_never_guessed_from_a_number_and_a_time_zone_is_still_asked_for():
    plain = problems(samples(["A1", "Bay", 45444]), "bad_date")[0]
    assert plain["examples"] == [{"row": 2, "value": "45444"}]
    for value in (Shown(45444, 17), Shown(45444, "m/d"), Shown(0.4, "h:mm"), Shown(60, DAY), Shown(20240601, DAY)):
        assert "bad_date" in codes(samples(["A1", "Bay", value]))
    timed = {"samples": workbook([HEADER, ["A1", "Bay", datetime(2024, 6, 1, 9, 30)]])}
    assert "needs_time_zone" in codes(check("edna", timed)) and check("edna", timed, "Asia/Tokyo")["summary"]["first"] == "2024-06-01"
    assert codes(check("edna", {"samples": workbook([HEADER, ["A1", "Bay", date(2024, 6, 1)]])})) == {"missing_file"}


def test_a_day_and_a_time_in_two_columns_are_joined():
    book = workbook([["sample_id", "site", "date", "time"], ["A1", "Bay", date(2024, 6, 1), Shown(0.395833333333333, 20)]])
    assert read_samples(book, _Report())[0][1]["collected_at"] == "2024-06-01 09:30"


def test_error_cells_and_shares_are_problems():
    assert problems(samples(["A1", Xml('t="e"|<v>#REF!</v>'), "2024-06-01"]), "excel_error")[0]["examples"] == [{"row": 2, "value": "#REF!"}]
    share = samples(["A1", "Bay", "2024-06-01", Shown(0.34, "0%")], header=[*HEADER, "salinity"])
    assert problems(share, "bad_number")[0]["examples"] == [{"row": 2, "value": "34%"}]


def test_a_formula_without_its_result_is_not_an_empty_cell():
    for unsaved in ("|<f>A1</f>", "|<f>A1</f><v></v>", "|<f>A1</f><v/>"):
        report = samples(["A1", "Bay", "2024-06-01"], ["A2", Xml(unsaved), "2024-06-01"])
        assert [(p["level"], p["examples"]) for p in problems(report, "formula_without_result")] == [("error", [{"row": 3}])]
    assert problems(check("edna", {"samples": workbook([[Xml("|<f>A1</f>"), "site"]])}), "formula_without_result")
    assert "empty_value" in codes(samples(["A1", Xml('t="str"|<f>""</f><v></v>'), "2024-06-01"]))  # worked out, and empty


# ---- sheets, hidden and merged cells ----

GOOD = [HEADER, ["A1", "Bay", "2024-06-01"], ["A2", "Bay", "2024-06-02"]]


def test_the_only_sheet_with_something_in_it_is_read():
    empty = {"rows": [[None, "  "], []], "name": "Empty"}
    report = check("edna", {"samples": workbook(empty, {"rows": GOOD, "name": "Data"}, [])})
    assert codes(report) == {"missing_file"} and report["summary"]["samples"] == 2
    assert codes(check("edna", {"samples": workbook([], empty)})) == {"missing_file", "no_rows"}


@pytest.mark.parametrize("state", ["visible", "hidden", "veryHidden"])
def test_with_several_filled_sheets_none_is_picked(state):
    report = check("edna", {"samples": workbook({"rows": GOOD, "name": "試料"}, {"rows": [["A note"]], "name": "Notes", "state": state})})
    found = problems(report, "several_sheets")
    assert [(p["level"], p["to"]) for p in found] == [("error", "試料, Notes")] and not report["ok"]
    unsaved = workbook(GOOD, [[Xml("|<f>Sheet1!A1</f>")]])
    assert "several_sheets" in codes(check("edna", {"samples": unsaved}))


BOOK = {"rows": GOOD, "name": "depth_m"}, {"rows": [["sample_id", "taxon", "reads"], ["A1", "Mugil cephalus", 5]], "name": "Fish"}, {"rows": [["A note"]], "name": "Notes"}


def picked(content, **sheets):
    files = {**dict.fromkeys(sheets, content), CHOICES: {file: {PICK: name} for file, name in sheets.items()}}
    return check("edna", files, "Asia/Tokyo", now=NOW), files


def test_one_workbook_can_hold_both_tables():
    report, files = picked(workbook(*BOOK), samples="depth_m", detections="Fish")
    names = ["depth_m", "Fish", "Notes"]
    assert report["ok"] and report["sheets"] == {"samples": {"names": names, "read": "depth_m"}, "detections": {"names": names, "read": "Fish"}}
    assert [(p["level"], p["to"]) for p in problems(report, "read_sheet")] == [("note", "depth_m"), ("note", "Fish")]
    water, found = _read(files, "Asia/Tokyo")  # what the pages, the chat and the satellite lookup read
    assert set(water) == {"A1", "A2"} and [row["taxon"] for row in found] == ["Mugil cephalus"]


def test_a_sheet_that_is_not_there_is_not_replaced_by_another():
    for name in ("Gone", "Empty", "fish"):
        report, _ = picked(workbook(*BOOK, {"rows": [], "name": "Empty"}), samples=name)
        assert problems(report, "several_sheets") and report["sheets"]["samples"] == {"names": ["depth_m", "Fish", "Notes"], "read": None}
    # With nothing to choose between, an old choice has no say.
    alone, _ = picked(workbook(GOOD), samples="Gone")
    assert alone["summary"]["samples"] == 2 and not alone["sheets"] and codes(alone) == {"missing_file"}
    same = workbook({"rows": GOOD, "name": "A"}, {"rows": GOOD, "name": "A"})  # Excel never writes this
    assert problems(picked(same, samples="A")[0], "several_sheets")


def test_a_formula_without_a_result_matters_only_in_the_sheet_read():
    book = workbook({"rows": GOOD, "name": "Good"}, {"rows": [[Xml("|<f>Good!A1</f>")]], "name": "Unsaved"})
    assert codes(picked(book, samples="Good")[0]) == {"missing_file", "read_sheet"}
    report, _ = picked(book, samples="Unsaved")
    assert problems(report, "formula_without_result") and report["sheets"]["samples"] == {"names": ["Good", "Unsaved"], "read": "Unsaved"}


def test_the_names_offered_have_a_limit():
    sheets = [{"rows": [["x"]], "name": f"{i:03}" + "n" * 60} for i in range(200)]
    offered = picked(workbook(*sheets, {"rows": GOOD, "name": "Last"}), samples="Last")[0]["sheets"]["samples"]
    assert offered["read"] == offered["names"][-1] == "Last" and sum(map(len, offered["names"])) < 5_100


def test_the_sheet_is_kept_with_the_dataset_and_changes_only_with_its_files(named):  # noqa: F811
    client, _ = named  # noqa: F811
    choose = lambda file, name: {file: {PICK: name}}  # noqa: E731
    book = workbook({"rows": [["code", "site", "collected_at"], *GOOD[1:]], "name": "code"}, {"rows": GOOD, "name": "Water"}, BOOK[1])
    dataset = post(client, "create", {"name": "Bay", "kind": "edna"}).json()["dataset"]["id"]
    post(client, "update", {"id": dataset, "details": {"time_zone": "Asia/Tokyo"}})
    upload(client, dataset, "samples", book)
    first = upload(client, dataset, "detections", book).json()["dataset"]
    assert {p["file"] for p in problems(first["report"], "several_sheets")} == {"samples", "detections"}
    change = lambda columns: post(client, "update", {"id": dataset, "columns": columns})  # noqa: E731
    change(choose("detections", "Fish"))
    change(choose("samples", "code"))
    named_alike = change({"samples": {"sample_id": "code"}}).json()["dataset"]  # a column with the sheet's own name
    assert named_alike["report"]["ok"] and named_alike["columns_chosen"] == ["samples"] and named_alike["token"] != first["token"]
    # Another sheet: the column chosen in the one before is forgotten.
    done = change(choose("samples", "Water")).json()["dataset"]
    assert done["report"]["ok"] and done["columns_chosen"] == [] and done["report"]["sheets"]["samples"]["read"] == "Water"
    for wrong in (choose("samples", ""), choose("samples", "a" * 201), choose("profiles", "Water")):
        assert change(wrong).status_code == 422
    assert post(client, "update", {"id": dataset, "status": "ready", "token": done["token"]}).status_code == 200
    assert change(choose("samples", "code")).status_code == 409
    assert [site["site"] for site in post(client, "sites").json()["sites"]] == ["Bay"]
    # A newer copy of the workbook is read from the same sheet; one without it asks again.
    assert upload_new(client, dataset, "samples", book).json()["dataset"]["replacement"]["report"]["sheets"]["samples"]["read"] == "Water"
    waiting = upload_new(client, dataset, "samples", workbook({"rows": GOOD, "name": "2025"}, BOOK[2])).json()["dataset"]["replacement"]
    assert not waiting["report"]["ok"] and waiting["report"]["sheets"]["samples"]["read"] is None
    checked = post(client, "replace", {"id": dataset, "action": "check", "time_zone": "Asia/Tokyo", "columns": choose("samples", "2025")}).json()["dataset"]
    assert checked["replacement"]["report"]["ok"] and checked["report"]["sheets"]["samples"]["read"] == "Water"
    used = post(client, "replace", {"id": dataset, "action": "use", "token": checked["replacement"]["token"]}).json()["dataset"]
    assert {file: one["read"] for file, one in used["report"]["sheets"].items()} == {"samples": "2025", "detections": "Fish"}
    assert post(client, "get", {"id": dataset}).json()["dataset"]["report"]["ok"]


def test_units_are_asked_again_for_another_sheet(client):  # noqa: F811
    client, _ = client
    rows = [["cast_id", "station", "date", "depth_m", "temperature"], ["c1", "Bay", "2024-06-01", 1, 17]]
    dataset = post(client, "create", {"name": "Casts", "kind": "ctd"}).json()["dataset"]["id"]
    upload(client, dataset, "profiles", workbook({"rows": rows, "name": "A"}, {"rows": rows, "name": "B"}))
    unit = lambda answer: {m["name"]: m["unit"] for m in answer.json()["dataset"]["report"]["summary"]["measurements"]}["temperature"]  # noqa: E731
    assert unit(post(client, "update", {"id": dataset, "columns": {"profiles": {PICK: "A"}}})) is None
    assert unit(post(client, "update", {"id": dataset, "units": {"temperature": "°C"}})) == "°C"
    assert unit(post(client, "update", {"id": dataset, "columns": {"profiles": {PICK: "A"}}})) == "°C"
    assert unit(post(client, "update", {"id": dataset, "columns": {"profiles": {PICK: "B"}}})) is None


def test_hidden_cells_are_read_and_pointed_out():
    book = {"rows": [[*HEADER, "salinity"], ["A1", "Bay", "2024-06-01", 33], ["A2", "Bay", "2024-06-02", 34], []], "state": "hidden", "name": "Data",
            "hidden_rows": (3, 4), "columns": '<cols><col min="4" max="16384" hidden="1"/></cols>'}
    report = check("edna", {"samples": workbook(book)})
    assert report["summary"]["samples"] == 2
    assert {p["code"]: (p["level"], p["count"], p.get("to"), p["examples"]) for p in report["problems"] if "hidden" in p["code"]} == {
        "hidden_sheet": ("warning", 1, "Data", []), "hidden_rows": ("warning", 1, None, [{"row": 3}]), "hidden_columns": ("warning", 1, "D", [])}


def test_merged_cells_in_the_table_are_refused_but_a_merged_title_is_not():
    rows = [["Survey"], HEADER, ["A1", "Bay", "2024-06-01"], ["A2", None, "2024-06-02"]]
    merged = '<mergeCells count="2"><mergeCell ref="A1:C1"/><mergeCell ref="{}"/></mergeCells>'
    inside = check("edna", {"samples": workbook({"rows": rows, "after": merged.format("B3:B4")})})
    assert problems(inside, "merged_cells")[0]["examples"] == [{"row": 3, "value": "B3:B4"}] and problems(inside, "merged_cells")[0]["level"] == "error"
    rows[3][1] = "Bay"
    for harmless in ("E3:E4", "A9:C9"):  # beside the table, and below it
        assert codes(check("edna", {"samples": workbook({"rows": rows, "after": merged.format(harmless)})})) == {"missing_file", "title_row"}


# ---- other files ----

@pytest.mark.parametrize("content, code", [
    (b"\xd0\xcf\x11\xe0\xa1\xb1\x1a\xe1" + bytes(600), "old_excel"),  # .xls, and any .xlsx with a password
    (zipped({"mimetype": "application/vnd.oasis.opendocument.spreadsheet", "content.xml": "<a/>"}), "not_a_workbook"),
    (zipped({"_rels/.rels": '<Relationships><Relationship Id="a" Type="x/officeDocument" Target="word/document.xml"/></Relationships>', "word/document.xml": "<document/>"}), "not_a_workbook"),
    (zipped({"_rels/.rels": '<Relationships><Relationship Id="a" Type="x/officeDocument" Target="xl/workbook.bin"/></Relationships>', "xl/workbook.bin": "x"}), "not_a_workbook"),
    (zipped({"a.csv": "a,b"}), "not_a_workbook"), (as_excel(SAMPLES)[:-200], "excel_file"), (b"PK\x03\x04rest", "excel_file"),
    (workbook(GOOD, extra={"xl/worksheets/sheet1.xml": "<worksheet><sheetData>"}), "excel_file"), (workbook(GOOD, extra={"xl/worksheets/sheet1.xml": "<other/>"}), "excel_file"),
])
def test_what_is_not_a_workbook_is_named(content, code):
    report = check("edna", {"samples": content, "detections": content})
    assert {p["file"] for p in problems(report, code)} == {"samples", "detections"} and len(report["problems"]) == 2


def test_a_file_changed_after_it_was_made_is_refused():
    content = bytearray(as_excel(SAMPLES))
    at = content.index(b"xl/worksheets/sheet1.xml") + 60
    content[at] ^= 255
    assert broken(bytes(content)) == "excel_file"


SHEET = "xl/worksheets/sheet1.xml"


def forged(inside, name=SHEET, before=""):
    root = {SHEET: "worksheet", "xl/sharedStrings.xml": "sst", "xl/styles.xml": "styleSheet", "xl/workbook.xml": "workbook"}[name]
    return workbook(GOOD, extra={name: f"{HEAD}{before}<{root} {MAIN}>{inside}</{root}>"})


@pytest.mark.parametrize("name", [SHEET, "xl/sharedStrings.xml", "xl/styles.xml", "xl/workbook.xml"])
def test_entities_are_refused_in_every_part(name):
    laughs = '<!DOCTYPE x [<!ENTITY a "ha"><!ENTITY b "&a;&a;&a;&a;&a;&a;&a;&a;"><!ENTITY c "&b;&b;&b;&b;&b;&b;&b;&b;">]>'
    outside = '<!DOCTYPE x [<!ENTITY a SYSTEM "file:///etc/passwd">]>'
    for before in (laughs, outside, "<!DOCTYPE x>"):
        assert broken(forged("<si><t>&a;</t></si>" if "ENTITY" in before else "", name, before)) == "excel_file"


def seconds_and_memory(content):
    tracemalloc.start()
    start = time.perf_counter()
    code = broken(content)
    peak = tracemalloc.get_traced_memory()[1]
    tracemalloc.stop()
    return code, time.perf_counter() - start, peak


def test_a_zip_bomb_stops_at_the_limit(monkeypatch):
    monkeypatch.setattr(excel, "MAX_UNPACKED", 8 * 1024 * 1024)
    for name in (SHEET, "xl/sharedStrings.xml", "xl/styles.xml"):
        code, _, peak = seconds_and_memory(forged("<x/>" + " " * 40_000_000, name))
        assert code == "excel_too_large" and peak < 25_000_000
    # The size a zip states about itself is not believed.
    content = bytearray(forged(" " * 40_000_000))
    size = len(f"{HEAD}<worksheet {MAIN}></worksheet>") + 40_000_000
    assert content.count(size.to_bytes(4, "little")) >= 1
    assert broken(bytes(content).replace(size.to_bytes(4, "little"), (100).to_bytes(4, "little"))) in ("excel_file", "excel_too_large")


def test_a_file_of_empty_cells_stops_at_the_limit(monkeypatch):
    monkeypatch.setattr(excel, "MAX_TAGS", 100_000)
    assert broken(forged("<sheetData>" + ("<row>" + "<c/>" * 100 + "</row>") * 1200 + "</sheetData>")) == "excel_too_large"


@pytest.mark.parametrize("content, code", [
    (lambda: zipped({f"{i}": "" for i in range(excel.MAX_ENTRIES + 1)}), "excel_too_large"),
    (lambda: workbook(*[[]] * (excel.MAX_SHEETS + 1)), "excel_too_large"),
    (lambda: forged("<a>" * 10_000 + "</a>" * 10_000), "excel_file"), (lambda: forged("<sheetData><row><c>" + "<v>" * 10_000), "excel_file"),
    (lambda: forged("<si>" + "<r>" * 10_000, "xl/sharedStrings.xml"), "excel_file"),
    (lambda: forged(f'<x a="{"y" * 3_000_000}"/>'), "excel_file"),
    (lambda: forged('<sheetData><row r="1"><c r="XFE1"><v>1</v></c></row></sheetData>'), "excel_file"), (lambda: forged('<sheetData><row r="1048577"/></sheetData>'), "excel_file"),
    (lambda: forged("<sheetData><row>" + "<c/>" * 16_385 + "</row></sheetData>"), "excel_file"),
    (lambda: forged('<sheetData><row r="5"/><row r="4"/></sheetData>'), "excel_file"), (lambda: forged('<sheetData><row r="1"><c r="B1"/><c r="A1"/></row></sheetData>'), "excel_file"),
    (lambda: forged('<sheetData><row r="1"><c t="s"><v>999</v></c></row></sheetData>'), "excel_file"), (lambda: forged("<sheetData><row><c><v>nan</v></c></row></sheetData>"), "excel_file"),
    # Few bytes that would become a very large table: a cell far to the right in each row, or one long text used everywhere.
    (lambda: forged("<sheetData>" + "<row><c r='XFD1'><v>1</v></c></row>".replace("'", '"') * 700 + "</sheetData>"), "table_too_large"),
    (lambda: workbook([["x" * 30_000]] * 400), "table_too_large"),
    # Blank cells count towards the size too, and so do all sheets together.
    (lambda: forged('<sheetData>' + '<row><c r="XFD1" t="str"><v> </v></c></row>' * 700 + "</sheetData>"), "table_too_large"),
    (lambda: workbook(*[[[None] * 16_383 + ["x"]] * 500] * 3), "table_too_large"),
])
def test_forged_files_are_refused_within_limits(content, code):
    content = content()
    found, seconds, peak = seconds_and_memory(content)
    assert found == code and seconds < 20 and peak < 100_000_000


def test_rows_are_read_as_they_are_needed():
    content = as_excel(SAMPLES.splitlines()[0] + b"\n" + b"A,Bay,2024-06-01 09:30,38.3,141.5\n" * 15_000)
    tracemalloc.start()
    assert sum(1 for _ in excel.open_sheet(content).rows) == 15_001
    peak = tracemalloc.get_traced_memory()[1]
    tracemalloc.stop()
    assert peak < 5_000_000


def test_too_many_rows_and_columns_are_the_same_problem_as_in_a_csv_file(monkeypatch):
    monkeypatch.setattr("api.user_data_layouts.MAX_ROWS", 1)
    assert "too_many_rows" in codes(samples(*GOOD[1:]))
    assert "too_many_columns" in codes(samples(*GOOD[1:], header=[*HEADER, *(f"x{i}" for i in range(60))]))


def test_other_writers_prefixes_and_missing_parts():
    """Some programs write x:row for row, leave out the numbers of rows and cells, or have no shared strings or styles."""
    inside = "".join("<x:row>" + "".join(f'<x:c t="inlineStr"><x:is><x:t>{value}</x:t></x:is></x:c>' for value in row) + "</x:row>" for row in GOOD)
    parts = {"_rels/.rels": '<Relationships><Relationship Id="a" Type="x/officeDocument" Target="/xl/workbook.xml"/></Relationships>',
             "xl/workbook.xml": '<x:workbook xmlns:x="m" xmlns:q="r"><x:sheets><x:sheet name="S" q:id="b"/></x:sheets></x:workbook>',
             "xl/_rels/workbook.xml.rels": '<Relationships><Relationship Id="b" Type="x/worksheet" Target="s.xml"/></Relationships>',
             "xl/s.xml": f'<x:worksheet xmlns:x="m"><x:sheetData>{inside}</x:sheetData></x:worksheet>'}
    assert list(excel.open_sheet(zipped(parts)).rows) == list(enumerate(GOOD, 1))


# ---- through the service ----

def test_an_excel_dataset_is_used_everywhere_and_downloaded_unchanged(named):  # noqa: F811
    http, engine = named
    dataset = draft(http)
    post(http, "update", {"id": dataset, "details": {"time_zone": "Asia/Tokyo"}})
    book = as_excel(SAMPLES)
    upload(http, dataset, "samples", book)
    upload(http, dataset, "detections", as_excel(DETECTIONS))
    assert post(http, "update", {"id": dataset, "status": "ready"}).json()["dataset"]["report"]["ok"]
    assert base64.b64decode(post(http, "download", {"id": dataset, "role": "samples"}).json()["content"]) == book
    plain = ready(http)
    seen = post(http, "taxon", {"name": "Engraulis japonicus"}).json()["datasets"]
    assert len(seen) == 2 and [d["detected"] for d in seen] == [1, 1] and [d["samples"] for d in seen] == [2, 2]
    by_dataset = {s["dataset"]: s["key"] for s in post(http, "sites").json()["sites"]}
    pages = [post(http, "site", {"id": i, "key": by_dataset[i]}).json() for i in (dataset, plain)]
    for page in pages:
        del page["dataset"], page["key"]
    assert pages[0] == pages[1]
    # One of the files can be replaced by the other kind.
    waiting = upload_new(http, plain, "samples", book).json()["dataset"]["replacement"]
    assert waiting["report"]["ok"]


def test_a_dataset_an_older_version_refused_is_read_again(client):  # noqa: F811
    """After going back to a version that can't read Excel files and forward again. The chat asks before any page does."""
    http, engine = client
    dataset = post(http, "create", {"name": "Casts", "kind": "ctd"}).json()["dataset"]["id"]
    upload(http, dataset, "profiles", as_excel(CTD))
    post(http, "update", {"id": dataset, "units": PSU})
    assert post(http, "update", {"id": dataset, "status": "ready"}).status_code == 200
    assert post(http, "update", {"id": dataset, "chat": True}).status_code == 200
    refused = {**check("ctd", {"profiles": b"PK\x03\x04rest"}), "rules": RULES - 1, "answers": {}}
    with engine.begin() as connection:
        connection.execute(text("UPDATE user_dataset SET report_json = :r"), {"r": json.dumps(refused)})
        owner = connection.execute(text("SELECT user_id FROM user_dataset")).scalar_one()
    own = switched_on(http.app.state.chat_session_factory, uuid.UUID(str(owner)))
    assert set(own[0].load().units) == {"temperature", "salinity"}
    assert post(http, "casts", {"id": dataset}).json()["total"] == 2
    assert post(http, "get", {"id": dataset}).json()["dataset"]["report"]["ok"]
    with engine.connect() as connection:
        assert gzip.decompress(connection.execute(text("SELECT content_gzip FROM user_dataset_file")).scalar_one()) == as_excel(CTD)
