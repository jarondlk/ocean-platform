"""Read a person's tables, whatever common layout they are in, into the template's columns.

A table comes as delimited text or as an Excel workbook (user_data_excel); both give rows of text, and
everything after that is the same. Accepted besides the template: other usual column names (English, Japanese, Darwin Core), species as
rows with samples as columns, samples as rows with species as columns, one column per taxonomic rank,
and a whole lineage in one cell. Everything understood this way is reported as a note, so that the
person can see it; what is ambiguous is reported as an error and never guessed.
"""
from __future__ import annotations

import csv
from functools import lru_cache
import io
from itertools import chain, islice
import math
import re
import unicodedata

from api.user_data_excel import OLE, ZIP, Broken as _Broken, letters, open_sheet

MAX_ROWS = 300_000
MAX_COLUMNS = 60
MAX_WIDE = 3_000  # a table with samples (or species) as columns
MAX_TEXT = 300  # characters in a cell that every row needs
MAX_NAME = 200  # characters in the name of a measured column
MAX_CELLS = 20_000  # in one line; Excel itself writes up to 16,384, most of them empty
REQUIRED = {"samples": ("sample_id", "site", "collected_at"), "detections": ("sample_id", "taxon", "reads"),
            "profiles": ("cast_id", "station", "date", "depth_m"), "temperatures": ("site", "time", "temperature")}
# Column names as `_plain` writes them. The first one present is used; the template's own name always comes first.
SAMPLE_ID = ("sampleid", "sample", "samplename", "sampname", "eventid", "materialsampleid",
             "試料番号", "試料id", "試料名", "試料", "サンプル番号", "サンプルid", "サンプル名", "サンプル", "検体番号")
NAMES = {
    "samples": {
        "sample_id": SAMPLE_ID,
        "site": ("site", "sitename", "station", "stationname", "samplingsite", "locality", "location",
                 "地点", "地点名", "調査地点", "調査地点名", "採水地点", "採水地点名", "採集地点"),
        "collected_at": ("collectedat", "eventdate", "collectiondate", "samplingdate", "datecollected", "date",
                         "採水日時", "採水日", "採集日時", "採集日", "調査日", "採取日"),
        "time": ("time", "eventtime", "samplingtime", "collectiontime", "採水時刻", "採水時間", "採集時刻", "時刻"),
        "lat": ("lat", "latitude", "decimallatitude", "緯度"),
        "lon": ("lon", "long", "lng", "longitude", "decimallongitude", "経度"),
        "water_temp_c": ("watertempc", "watertemp", "watertemperature", "水温"),
        "salinity": ("salinity", "塩分"),
        "volume_ml": ("volumeml", "filteredvolumeml", "ろ過量(ml)", "濾過量(ml)", "ろ過量ml"),
        "device": ("device",),
        "is_control": ("iscontrol", "control", "negativecontrol", "sampletype", "試料区分", "試料種別", "陰性対照", "対照"),
        "project": ("project", "projectname", "projectid", "プロジェクト", "調査名"),
    },
    "detections": {
        "sample_id": SAMPLE_ID,
        "taxon": ("taxon", "scientificname", "species", "speciesname", "latinname", "学名", "taxonomy", "consensuslineage",
                  "taxa", "種名", "種", "和名"),
        "reads": ("reads", "readcount", "nreads", "numberofreads", "organismquantity", "リード数"),
        "quantity_type": ("organismquantitytype",),
        "status": ("occurrencestatus",),
        "epithet": ("specificepithet", "speciesepithet", "epithet", "種小名"),
        # What tells two rows of one species in one sample apart: a sequence variant, or else a record's own id.
        "variant": ("asvid", "asv", "otuid", "otu", "zotuid", "zotu", "motuid", "motu", "featureid", "sequenceid", "seqid", "haplotypeid", "haplotype",
                    "dnasequence", "sequence", "配列id", "配列番号", "塩基配列", "配列", "occurrenceid"),
        "genus": ("genus", "属", "属名"), "family": ("family", "科", "科名"), "order": ("order", "目", "目名"), "class": ("class", "綱", "綱名"),
    },
}
RANKS = ("genus", "family", "order", "class")  # most exact first
INTERNAL = {"time", "clock", "quantity_type", "status", "epithet", "variant", *RANKS}
SPECIES = {"species", "speciesname", "種名", "種"}  # names of a column that holds species only, beside the genus
CHOICES = "columns"  # beside a dataset's files: {file: {template column: the person's own column name, or "" for none}}
SHEET = "sheet"  # beside those template columns: the name of the Excel sheet to read, where a file has several
# What a person can choose for a CTD table that lacks one of these columns, in place of a column's name. Offered, never done unasked.
MADE = {"station": "=cast_id", "cast_id": "=station+date"}
DATE_ORDER = "date_order"  # beside them for a logger's file: "=" and one of these, for dates such as 06/01/24 whose order the file doesn't settle
DATE_ORDERS = ("month/day/year", "day/month/year", "year/month/day")
MAX_CHOICE = 200  # characters of a column name that can be chosen
LEFT_OUT = "not:"  # beside them for detections: this and the name of a column the person says is no species, each with ""
MAX_LEFT_OUT = 5_000  # of all those names
MAX_SPECIES_TEXT = 3_000  # of the species columns listed for the person to untick


def is_made(file: str, target: str, name: str) -> bool:
    """Whether a choice is no column of the file: made from others, or for a logger's file "=" and the name of its one site, as the person wrote it, or the order of its dates."""
    return name == MADE.get(target) or file == "temperatures" and (target == "site" and name.startswith("=") or target == DATE_ORDER and name[:1] == "=" and name[1:] in DATE_ORDERS)


MAX_CHOICES_TEXT = 5_000  # of the names offered for one file
# Usual extra columns of these tables, which need no remark.
QUIET = {"", *NAMES["detections"]["variant"], "domain", "kingdom", "superkingdom", "phylum", "和名", "commonname",
         "basisofrecord", "countrycode", "country", "remarks", "備考"}
TOTALS = {"total", "sum", "grandtotal", "subtotal", "totalreads", "合計", "計", "総計", "小計", "総リード数"}
# Numbers a table of samples may carry beside the fish.
MEASURES = {"ph", "depth", "depthm", "turbidity", "conductivity", "do", "dissolvedoxygen", "chlorophyll", "chla", "year", "month", "day",
            "richness", "shannon", "simpson", "evenness", "chao1", "観測種数", "水深", "年", "月", "日",
            "temp", "temperature", "watertemp", "watertemperature", "airtemp", "airtemperature", "気温", "水温", "海水温",
            "replicate", "replicates", "rep", "pcrreplicate", "pcrreplicates", "反復", "反復数", "run", "plate", "lane", "hour", "week", "no", "number", "番号",
            "volume", "volumel", "volumeml", "volumefiltered", "filteredvolume", "filtervolume", "samplevolume", "ろ過量", "濾過量", "採水量",
            "nitrate", "nitrite", "phosphate", "silicate", "ammonium", "secchi", "secchidepth", "transparency", "透明度",
            "concentration", "dnaconcentration", "dnaconc", "distance", "distancekm", "sequencingdepth", "librarysize", "readcount", "reads", "asvs", "otus", "asvcount", "otucount"}
TRUE, FALSE = {"true", "yes", "1", "y", "はい"}, {"", "false", "no", "0", "n", "いいえ"}
CONTROL_NAME = re.compile(r"(?<![a-z])(?:nc|ntc|blank|neg|negative|ctrl|control)(?![a-z])|陰性|ブランク|対照", re.I)
CONTROL_TYPE = re.compile(CONTROL_NAME.pattern + r"|(?<![a-z])(?:fnc|enc|pnc|mock)(?![a-z])", re.I)  # in a column of sample types
TYPE_COLUMNS = {"sampletype", "試料区分", "試料種別"}
UNNAMED = {"", "na", "n/a", "nan", "null", "none", "-", "unassigned", "unclassified", "unidentified", "unknown", "nohit", "不明", "未同定"}
_UNIT = re.compile(r"\((?:°|°?c|degc|n|e|psu|‰|ppt|度|reads?)\)$")
_PREFIX = re.compile(r"^(?:[a-z]{1,2}|D_\d{1,2})__")  # "s__", and "D_6__" of SILVA
_BINOMIAL = re.compile(r"[A-Z][a-z]+ (?!(?:sedis|spp?|group|complex|clade|cluster|fish|fishes|species)$)[a-z-]+")
_DOTTED = re.compile(r"[A-Z][a-z]+(?:\.[a-z]+)+\.?")


def _plain(text: str) -> str:
    """A column name without case, spaces, punctuation or a plain unit. Any other unit stays, so it never matches."""
    text = re.sub(r"[\s_\-.#:]+", "", unicodedata.normalize("NFKC", text).casefold())
    return _UNIT.sub("", text)


def number(text: str):
    if "_" in text:  # Python reads "1_5" as 15
        return None
    try:
        value = float(text)
    except ValueError:
        return None
    return value if math.isfinite(value) else None


def _is_unnamed(text: str) -> bool:
    # Only short texts are remembered: a cell may be as long as a file.
    return _names_nothing(text) if len(text) <= 60 else _names_nothing.__wrapped__(text)


@lru_cache(maxsize=4096)
def _names_nothing(text: str) -> bool:
    return re.sub(r"\s", "", text).casefold() in UNNAMED


def _stopped(error, file, report):
    if isinstance(error, _Broken):
        return report.add(error.code, file, row=error.row, to=error.to)
    return report.add("unreadable", file)


def _japanese(text: str) -> bool:
    """Whether text decoded as Japanese looks like it. Accented letters read this way give single characters inside or after Latin words, or lone half-width kana."""
    yes = no = 0
    for found in re.finditer(r"[^\x00-\x7f]+", text[:200_000]):
        run, beside = found[0], text[max(found.start() - 1, 0):found.start()] + text[found.end():found.end() + 1]
        if len(run) > 1 or not re.search("[A-Za-z\uff61-\uff9f]", run + beside):
            yes += len(run)
        else:
            no += 1
    return yes > no


def _older_encoding(content: bytes) -> tuple[str, ...]:
    """The encodings to try for text that isn't UTF-8, the likeliest first. Shift-JIS accepts nearly any bytes, so it can't be tried blindly."""
    japanese = []
    for encoding in ("euc_jp", "cp932"):  # Shift-JIS text is hardly ever valid EUC-JP, but not the other way round
        try:
            if _japanese(content.decode(encoding)):
                japanese.append(encoding)
        except UnicodeDecodeError:
            pass
    return *japanese, "cp1252", "cp932"


ENCODING_NAMES = {"cp932": "Shift-JIS", "euc_jp": "EUC-JP", "cp1252": "Windows-1252"}


def _decode(content: bytes, file: str, report):
    if content.startswith(OLE):  # an old .xls file, or an .xlsx file with a password
        return report.add("old_excel", file)
    if b"\x00" in content:
        return report.add("unreadable", file)
    try:
        return content.decode("utf-8-sig")
    except UnicodeDecodeError:
        pass
    for encoding in _older_encoding(content):
        try:
            text = content.decode(encoding)
        except UnicodeDecodeError:
            continue
        report.add("read_as_encoding", file, level="note", to=ENCODING_NAMES[encoding])
        return text
    return report.add("unreadable", file)


def _is_prose(line: str, mark: str) -> bool:
    """Whether a line inside a cell can only be words: "wind, rain, no boats". Anything that could be a row of the table is not: a figure, an empty part, or no space after the separators."""
    first, *rest = line.split(mark)
    return not re.search(r"\d", line) and all(re.search(r"[^\W_]{2}", part) for part in (first, *rest)) and all(part[0] == " " for part in rest)


def _grid(text: str, file: str, report):
    """Rows with something in them, as (line in the file, cells).

    A quotation mark that is never closed takes the rows after it into one cell. That is refused: the lost
    samples would make every rate wrong. A remark over several lines is fine, but one with as many commas as
    the table only if every such line is plainly words, in a table that has no space after its own commas. That is still pointed out.
    """
    start = [line for line in text[:200_000].splitlines() if line.strip()][:8]
    tabs = sum(line.count("\t") for line in start) > sum(line.count(",") for line in start)
    # Excel writes these where the comma is the decimal sign. Reading them would mean guessing what "38,3" is.
    # HOBOware's title says nothing about the columns, and its column names hold commas of their own.
    hobo = start[1:] if start and start[0].strip('" ').casefold().startswith("plot title:") else []
    if (len(start) > 1 and all(line.count(";") > 1 for line in start[:2]) and not re.search(r"[,\t]", start[0])
            or len(hobo) > 1 and all(line.count(";") > 1 for line in hobo[:2])):
        raise _Broken("semicolons", None)
    mark, ended, held = "\t" if tabs else ",", False, []  # `held`: the lines of the row being read

    def lines():
        nonlocal ended
        for number, line in enumerate(io.StringIO(text, newline=""), 1):
            if len(line) > MAX_CELLS and line.count(mark) > MAX_CELLS:
                raise _Broken("too_many_columns", number)
            held.append(line)
            yield line
        ended = True

    def closed():
        """Whether the quotation marks of a row over several lines are in pairs: one that ends a cell is followed by a separator."""
        try:
            return len(list(csv.reader(held, delimiter=mark, strict=True))) == 1
        except csv.Error:
            return False

    reader, width, last, spaced = csv.reader(lines(), delimiter=mark), 2, 0, False
    for cells in reader:
        first, last = last + 1, reader.line_num
        spaced = spaced or any(cell[:1] == " " for cell in cells[1:])
        # The reader asks for a line after the last one only when a quotation mark is still open.
        # A line inside a cell with as many separators as the table has is a row, even if a later mark happens to close the cell.
        like_rows = [part for cell in cells for part in cell.splitlines()[1:] if part.count(mark) >= width - 1] if last > first else []
        if ended or last > first and (not closed() or any(spaced or not _is_prose(part, mark) for part in like_rows)):
            raise _Broken("open_quote", first)
        if like_rows:
            report.add("remark_like_row", file, level="warning", row=first)
        width = max(width, len(cells))
        held.clear()
        if any(cell.strip() for cell in cells) and not cells[0].startswith("#q2:"):
            yield reader.line_num, cells


def _seen(rows, sheet, first, width, file, report):
    """The rows of an Excel sheet and then, as only then it is all known, what the person can't see in them or may have meant otherwise."""
    yield from rows
    if sheet.hidden:
        report.add("hidden_sheet", file, level="warning", to=sheet.name[:60])
    for row in sheet.hidden_rows:
        report.add("hidden_rows", file, level="warning", row=row)
    if columns := sorted(sheet.hidden_columns):
        report.add("hidden_columns", file, level="warning", to=", ".join(map(letters, columns[:10])) + (", …" if len(columns) > 10 else ""), count=len(columns))
    for top, bottom, left, area in sheet.merged:
        # Only the first of merged cells holds the value. A title above the table, or cells beside it or below it, do no harm.
        if bottom >= first and top <= sheet.last and left < width:
            report.add("merged_cells", file, row=max(top, first), value=area)


def _offer_sheets(names, read, file, report):
    """What the page needs to let the person choose the sheet. The one read is always among them."""
    offered, size = [], 0
    for name in dict.fromkeys(names):
        size += len(name)
        if name and len(name) <= MAX_CHOICE and (size <= MAX_CHOICES_TEXT or name == read):
            offered.append(name)
    report.sheets[file] = {"names": offered, "read": read}


def _open(content: bytes, file: str, report, choices=None):
    """(column names as written, the rows below them), or None with the reason reported."""
    sheet, titles = None, []
    try:
        if content.startswith(ZIP):
            if (sheet := open_sheet(content, (choices or {}).get(SHEET))) is None:
                return report.add("no_rows", file)
            if sheet.sheets:
                _offer_sheets(sheet.sheets, sheet.name, file, report)
                report.add("read_sheet", file, level="note", to=sheet.name[:60])
            rows = (row for row in sheet.rows if not row[1][0].startswith("#q2:"))
        elif (text := _decode(content, file, report)) is None:
            return None
        else:
            rows = _grid(text, file, report)
        for line, cells in rows:
            # A lone cell above the table is its title or a comment. HOBOware's title can hold commas.
            if (sum(bool(cell.strip()) for cell in cells) == 1 or not titles and cells[0].strip().casefold().startswith("plot title:")) and len(titles) < 5:
                titles.append((line, cells))
                continue
            if titles:
                report.add("title_row", file, level="note", row=titles[0][0])
            if sum(bool(cell.strip()) for cell in cells) == 1:  # after five titles: no table starts here, but one may below
                after = list(islice(rows, 200))
                if any(sum(bool(cell.strip()) for cell in more) > 1 for _, more in after):
                    report.add("header_block", file, row=line)
                rows = chain(after, rows)
            elif file == "temperatures" and (below := next(rows, None)):
                units = [cell.strip() for cell in below[1] if cell.strip()]
                if len(units) > 1 and all(re.fullmatch(r"\([^()]{1,40}\)|\[[^\[\]]{1,40}\]", cell) for cell in units):
                    report.add("unit_row", file, row=below[0])
                rows = chain([below], rows)
            header = [cell.strip() for cell in cells]
            while header and not header[-1]:
                header.pop()
            return header, _seen(rows, sheet, line, len(header), file, report) if sheet else rows
    except csv.Error as error:
        if getattr(error, "sheets", ()):
            _offer_sheets(error.sheets, error.sheet, file, report)
        return _stopped(error, file, report)
    if titles:  # a table with a single column
        header, rows = [cell.strip() for cell in titles[0][1]], iter(titles[1:])
        return header, _seen(rows, sheet, titles[0][0], len(header), file, report) if sheet else rows
    return report.add("no_rows", file)


def choosable(file: str) -> tuple[str, ...]:
    """The template columns a person can choose their own column for."""
    return {"samples": tuple(NAMES["samples"]), "detections": REQUIRED["detections"],
            "profiles": tuple(dict.fromkeys((*NAMES["profiles"], *MEASUREMENTS))),
            "temperatures": ("site", "time", "clock", "temperature", "logger_id", "depth_m", "lat", "lon", DATE_ORDER)}[file]


def _chosen(header, file, report, choices) -> dict[str, int | None]:
    """{template column: position, or None for "not in this file"}, as far as the file still has the columns the person chose."""
    found = {}
    for target, name in (choices or {}).items():
        if target == SHEET or target.startswith(LEFT_OUT):
            continue
        if name and is_made(file, target, name):
            found[target] = None  # made from other columns: see _make
            continue
        if name and name not in header:
            report.add("chosen_column_gone", file, level="warning", column=name, to=target)
        else:
            found[target] = header.index(name) if name else None
    return found


def _offer(header, columns, file, report):
    """What the page needs to let the person choose columns. Not for tables with hundreds of them, whose columns are samples or species."""
    names = [name for name in header if name and len(name) <= MAX_CHOICE]
    if len(header) <= MAX_COLUMNS and sum(map(len, names)) <= MAX_CHOICES_TEXT:
        report.columns[file] = {"names": names, "fields": [name for name in choosable(file) if name != DATE_ORDER], "read": {target: header[at] for target, at in columns.items() if target in choosable(file) and header[at] in names}}


_MIDNIGHT = re.compile(r"(?<=\d)[T ]\s*0?0:00(?::00(?:\.0*)?)?$")
_CLOCK = re.compile(r"(\d{1,2})[:時](\d{1,2})?")
_HALF_DAY = re.compile(r"(?:(?P<ja>午前|午後)\s*)?(?P<hour>\d{1,2})(?:[:時]\s*(?:(?P<minute>\d{1,2})(?:(?::|分\s*)(?:(?P<second>\d{1,2})秒?)?)?)?)?(?:\s*(?P<en>[AP])\.?M\.?)?", re.I)


def _24_hours(time: str) -> str:
    """"5:30 PM" or "午後5時30分" as "17:30:00". Any other text stays as it is."""
    found = _HALF_DAY.fullmatch(time)
    if not found or bool(found["ja"]) == bool(found["en"]) or int(found["hour"]) > 12:
        return time
    late = found["ja"] == "午後" or (found["en"] or "").upper() == "P"
    return f"{int(found['hour']) % 12 + 12 * late:02d}:{int(found['minute'] or 0):02d}:{int(found['second'] or 0):02d}"


def _together(day, time):
    """The date and the time of day as one text, or None when that can't be read."""
    from api.user_data_checks import parse_time  # it imports this module

    # A cell holding only a time gets Excel's first day when it is saved as text; others repeat the date.
    clock = re.sub(r"^(?:1899-12-3[01]|1900-01-0[01]|" + re.escape(day) + r")[T ]\s*(?=\d)", "", time)
    text = f"{day} {clock}"
    return text if parse_time(text, "UTC")[0] and _CLOCK.search(clock) else None


def _add_times(table, field, file, report):
    """Put the time of day from its own column behind the date.

    Excel and pandas write 00:00 behind a date without a time: it gives way to the time beside it, and where every row has it, it says nothing.
    A time that can't be read is pointed out, and the date is used alone. `as_written` keeps a date whose 00:00 was left out, and
    `day_only` one whose time wasn't read before rules 12.
    """
    days = [record[field] for _, record in table if record[field]]
    every, alone, read = all(map(_MIDNIGHT.search, days)), 0, {}
    for line, record in table:
        time, day = unicodedata.normalize("NFKC", record.pop("time", "")).strip(), record[field]
        if time.casefold() in NO_VALUE:
            time = ""
        if _MIDNIGHT.search(day) and (time or every):
            record["as_written"] = day
            day = _MIDNIGHT.sub("", day)
            alone += not time
        if (clock := _24_hours(time)) != time:
            time, record["day_only"] = clock, day
        if time and day:
            other = _CLOCK.search(day)
            if not other and not re.search(r"\d[T ]\s*\d", day):
                if (day, time) not in read:
                    read[day, time] = _together(day, time)
                if read[day, time] is None:
                    report.add("time_unread", file, level="warning", row=line, value=time)
                day = read[day, time] or day
            else:
                clock = _CLOCK.search(time) or re.fullmatch(r"(\d{1,2})(\d{2})", time)
                if not (clock and other) or [int(part or 0) for part in clock.groups()] != [int(part or 0) for part in other.groups()]:
                    report.add("two_times", file, level="warning", row=line, value=f"{day}, {time}")
        record[field] = day
    if alone:
        report.add("midnight_dates", file, level="note", count=alone)


def _columns(header, file, report, chosen=None):
    """{template column: position}, first usual name first. What the person chose comes before any name."""
    plain, found = [_plain(name) for name in header], {}
    for target, names in NAMES[file].items():
        at = next((plain.index(name) for name in names if name in plain), None)
        if at is not None and at not in found.values():
            found[target] = at
    if chosen:
        used = set(chosen.values())
        found = {target: at for target, at in found.items() if target not in chosen and at not in used}
        found |= {target: at for target, at in chosen.items() if at is not None}
    return found


def _repeated(header, file, report) -> bool:
    lower = [name.lower() for name in header]
    repeated = {name for name in lower if name and lower.count(name) > 1} if len(set(lower)) < len(lower) else set()
    for name in repeated:
        report.add("duplicate_column", file, column=name)
    return bool(repeated)


def _explain(header, columns, file, report, used=()):
    """Note the columns read under another name, and warn about those not read at all."""
    by_position = {at: target for target, at in columns.items()}
    for at, name in enumerate(header):
        target = by_position.get(at)
        if target and target not in INTERNAL and _plain(name) != _plain(target):
            report.add("read_as", file, level="note", column=name or "–", to=target)
        elif not target and at not in used and _plain(name) not in QUIET | TOTALS:
            report.add("ignored_column", file, level="warning", column=name)


def _records(rows, header, columns, file, report):
    """One record per row under the template's names; the grid is read here, so its limits are too."""
    for count, (line, cells) in enumerate(rows):
        if count >= MAX_ROWS:
            report.add("too_many_rows", file)
            return
        if any(cell.strip() for cell in cells[len(header):]):
            report.add("extra_cells", file, row=line)
        yield line, {target: _cell(cells[at]) if at < len(cells) else "" for target, at in columns.items()}


def _cell(text: str) -> str:
    text = text.strip()
    return " ".join(part.strip() for part in text.splitlines()) if "\n" in text or "\r" in text else text


def _usable(header, columns, file, report, width=MAX_COLUMNS):
    if len(header) > width:
        report.add("too_many_columns", file)
        return False
    return not _repeated(header, file, report)


def read_samples(content: bytes, report, choices=None):
    """[(line, record)] or None. `choices`: the person's own columns for this file, see CHOICES."""
    opened = _open(content, "samples", report, choices)
    if opened is None:
        return None
    header, rows = opened
    columns = _columns(header, "samples", report, _chosen(header, "samples", report, choices))
    _offer(header, columns, "samples", report)
    missing = [name for name in REQUIRED["samples"] if name not in columns]
    good = _usable(header, columns, "samples", report)
    for name in missing:
        report.add("missing_column", "samples", column=name)
    if len(header) <= MAX_COLUMNS:
        _explain(header, columns, "samples", report)
    try:
        table = list(_records(rows, header, columns, "samples", report))
    except csv.Error as error:
        return _stopped(error, "samples", report)
    if not table:
        return report.add("no_rows", "samples")
    if missing or not good:
        return None
    typed = "is_control" in columns and _plain(header[columns["is_control"]]) in TYPE_COLUMNS
    water = {}  # the sample types read as water samples, for the person to see
    for line, record in table:
        flag = record.get("is_control", "")
        if flag.lower() not in TRUE | FALSE:
            # "Negative control" is a control; in a column of sample types, "Seawater" is not. Both are shown to the person.
            control = bool((CONTROL_TYPE if typed else CONTROL_NAME).search(flag)) and not re.search(r"(?<![a-z])(?:non|not|no)(?![a-z])", flag, re.I)
            if control or typed:
                record["is_control"] = "yes" if control else "no"
                if control:
                    report.add("read_as_control", "samples", level="note", row=line, value=flag)
                else:
                    water[flag[:40]] = water.get(flag[:40], 0) + 1
    if water:
        report.add("read_as_water", "samples", level="note", to=", ".join([*water][:10]) + (", …" if len(water) > 10 else ""), count=sum(water.values()))
    _add_times(table, "collected_at", "samples", report)
    return table


def _starts_with(text: str, genus: str) -> bool:
    return text[:len(genus)].casefold() == genus.casefold() and not text[len(genus):len(genus) + 1].isalnum()


_WORDS = re.compile(r"[A-Za-z][A-Za-z ._-]*")


def _ranks(text: str) -> list[str] | None:
    """The parts of a lineage, or None when the text is none. "|" and "," count only where every part is marked with its rank, or four or more end in a genus and its species."""
    if ";" in text:
        return text.split(";")
    for mark in "|,":
        parts = [part.strip() for part in text.split(mark)]
        if len(parts) > 1 and all(map(_PREFIX.match, parts)):
            return parts
        if len(parts) > 3 and all(_WORDS.fullmatch(part) for part in parts) and not any(" " in part or "_" in part for part in parts[:-1]) and parts[-1] != parts[-2] and _starts_with(parts[-1], parts[-2]):
            return parts
    return [text] if _PREFIX.match(text) else None


def _lineage(parts: list[str]) -> str:
    """The most exact name in "d__Eukaryota; ...; g__Mugil; s__Mugil_cephalus" or the same without prefixes.

    Two species at the end are no lineage but a result that fits both, and stay together.
    """
    named = [(name, bool(re.match(r"(?:s|D_6)__", part.strip()))) for part in parts if not _is_unnamed(name := _PREFIX.sub("", part.strip()).replace("_", " ").strip())]
    if not named:
        return ""
    parts, is_species = [name for name, _ in named], named[-1][1]
    species = []
    while parts and (_BINOMIAL.fullmatch(parts[-1]) or species and parts[-1] == "…"):
        species.append(parts.pop())
    species.reverse()
    if len(set(species)) > 1:
        return _shortened(list(dict.fromkeys(species)))
    parts += species[:1]
    return _beside(parts[-2], parts[-1], is_species) if len(parts) > 1 else parts[-1]


def _shortened(names: list[str]) -> str:
    """The names as one text, with "…" for those in the middle that don't fit."""
    if len(names) <= 2 or sum(map(len, names)) + 2 * (len(names) - 1) <= MAX_TEXT - 20:
        return "; ".join(names)
    # The last one stays, so that two long lists that end differently are not taken for one.
    last, first, room = names[-1], [], MAX_TEXT - 20 - len("; …; ") + 2 - len(names[-1])
    for name in names[:-1]:
        room -= len(name) + 2
        if name == "…" or room < 0:
            break
        first.append(name)
    return "; ".join([*first, "…", last])


def _is_epithet(text: str) -> bool:
    return bool(re.fullmatch(r"[a-z][a-z-]+", text))


_NO_SPECIES = re.compile(r"spp?\.|(?:uncultured|unidentified|unclassified|unknown|environmental)\b.*", re.I)  # the genus is all that is known
_UNSETTLED = re.compile(r"(?i:spp?|n\.? ?sp|ssp|cf|aff|nr)\b.*|[a-z][a-z-]+(?:(?: ?/ ?| [x×] )[a-z][a-z-]+)+")  # "sp. 1", "cf. inermis", "inermis/ventricosus"
_GROUP = re.compile(r".*(?:idae|inae|formes)")


def _beside(genus: str, text: str, is_species: bool) -> str:
    """The name that a species cell gives together with its genus. `is_species`: the cell can hold nothing but a species, so "Japonicus" is one too."""
    if re.search(r"\s", genus):  # "unidentified Sebastidae"
        return f"{genus} {text}" if _is_epithet(text) else text
    if _starts_with(text, genus):
        return text
    if (short := re.fullmatch(r"([A-Z][a-z]{0,2})\.[ _]?([a-z].*)", text)) and genus.casefold().startswith(short[1].casefold()):
        text = short[2]
    if _NO_SPECIES.fullmatch(text):
        return genus
    if _is_epithet(text) or _UNSETTLED.fullmatch(text):
        return f"{genus} {text}"
    if is_species and re.fullmatch(r"[A-Z][a-z-]{2,}", text) and not _GROUP.fullmatch(text):
        return f"{genus} {text.lower()}"
    return text


def taxon_name(record, is_species=False) -> str:
    """The most exact name a row gives, or "" when it names nothing. `is_species`: as for `_beside`."""
    text, ranks = record.get("taxon", ""), [_PREFIX.sub("", record.get(rank, "")) for rank in RANKS]
    if parts := _ranks(text):
        text, is_species = _lineage(parts), False
    genus = "" if _is_unnamed(ranks[0]) else ranks[0]
    highest = next((name for name in ranks if not _is_unnamed(name)), "")
    epithet = _PREFIX.sub("", record.get("epithet", ""))
    if genus and not _is_unnamed(epithet) and (_is_unnamed(text) or text.casefold() == genus.casefold()):
        text, is_species = epithet, True
    if _is_unnamed(text) or highest and not genus and _NO_SPECIES.fullmatch(text):
        return highest
    return _beside(genus, text, is_species) if genus else text


def _holds_species(header, columns) -> bool:
    return "taxon" in columns and _plain(header[columns["taxon"]]) in SPECIES


def _repeat_of(name: str, names) -> str | None:
    """"Mugil cephalus" for the "Mugil cephalus.1" that R and pandas make of a repeated name, where both are there. "sp.1" may be another species."""
    found = re.fullmatch(r"(.+)\.\d{1,3}", name[:MAX_TEXT])
    return found[1] if found and found[1] in names and not re.search(r"(?:^|[ ._])(?:spp?|cf|aff|nr)\.?$", found[1], re.I) else None


def _amounts(cells, positions):
    """The cells that hold something other than zero. `positions` go up, so a short row costs little."""
    for at in positions:
        if at >= len(cells):
            return
        text = cells[at].strip()
        if text not in ("", "0", "-") and text.upper() != "NA" and number(text) != 0:
            yield at, text


def _wide(header, rows, columns, known, report):
    """Species as rows, samples as columns. Rows with the same name (sequence variants) are added up."""
    file, taken = "detections", set(columns.values())
    free = [at for at in range(len(header)) if at not in taken and _plain(header[at]) not in QUIET | TOTALS]
    picked = [at for at in free if known is None or header[at] in known]
    others = [at for at in free if at not in picked]
    numeric, text = set(), set()  # what the columns that match no sample hold
    found, bad, combined, variants, count, seen, is_species = {}, [], set(), set(), 0, set(), _holds_species(header, columns)
    for line, cells in rows:
        count += 1
        if count > MAX_ROWS or len(found) + len(bad) > MAX_ROWS:
            report.add("too_many_rows", file)
            break
        if any(cell.strip() for cell in cells[len(header):]):
            report.add("extra_cells", file, row=line)
        record = {target: cells[at].strip() if at < len(cells) else "" for target, at in columns.items()}
        if any(_plain(value) in TOTALS for value in record.values()):
            report.add("total_row", file, level="note", row=line)
            continue
        for at in others:
            if at >= len(cells):
                break
            if value := cells[at].strip():
                (numeric if number(value) is not None else text).add(at)
        name = taxon_name(record, is_species)
        if not name:
            report.add("unnamed_rows", file, level="warning", row=line)
            continue
        seen.add(name)
        if variant := record.get("variant", "").casefold():
            if (variant, name) in variants:
                report.add("duplicate_detection", file, row=line, value=name)
                continue
            variants.add((variant, name))
        for at, value in _amounts(cells, picked):
            amount = number(value)
            if amount is None or amount < 0 or amount != int(amount):
                bad.append((at, line, name, value))
                continue
            key = (at, name)
            if key in found:
                combined.add(name)
                found[key][1] += int(amount)
            else:
                found[key] = [line, int(amount)]
    for (at, name), (line, amount) in list(found.items()):
        if first := _repeat_of(name, seen):
            del found[at, name]
            found.setdefault((at, first), [line, 0])[1] += amount
            combined.add(first)
    if known is None:
        # Without the samples file, a column of text can't be told from a sample until it is added.
        wordy = {at for at, *_ in bad} - {at for at, _ in found}
        picked, bad = [at for at in picked if at not in wordy], [b for b in bad if b[0] not in wordy]
        text |= wordy
    for at in sorted(numeric - text):
        report.add("unknown_sample_column", file, column=header[at])
    if not count:
        return report.add("no_rows", file)
    if not picked:
        return report.add("no_sample_columns", file) if not numeric - text else None
    _explain(header, columns, file, report, used={*picked, *(numeric - text)})
    report.add("wide_table", file, level="note", count=len(picked))
    if combined:
        report.add("combined_rows", file, level="note", count=len(combined))
    records = [(line, {"sample_id": header[at], "taxon": name, "reads": str(amount)}) for (at, name), (line, amount) in found.items()]
    records += [(line, {"sample_id": header[at], "taxon": name, "reads": value}) for at, line, name, value in bad]
    return records, {header[at] for at in picked}


MEASURE_WORDS = {"temp", "temperature", "depth", "mean", "avg", "average", "max", "min", "conc", "concentration", "rate", "ratio", "count", "volume", "altitude", "time", "date", "level"}


def _like_a_taxon(name: str) -> bool:
    """Whether a column name could be a species or a group. Only for a warning: no list of other columns can be complete."""
    if ";" in name or "__" in name:
        return True
    words = re.split(r"[\s._]+", name.strip()[:MAX_NAME])
    if re.search(r"[ぁ-んァ-ヶー一-龠]", name):
        return not re.search(r"[一-龠]", re.sub(r"[一亜][種属科目]|[種属科目綱門類]", "", name))
    if MEASURE_WORDS & {word.casefold() for word in words}:
        return False
    return bool(re.match(r"[A-Z][a-z]{2}" if len(words) == 1 else r"[A-Za-z][a-z]+$", words[0])) and not re.search(r"[/%°]", name)


def _offer_species(header, species, left, file, report):
    """Let the person untick the columns that are no species. Where they are too many to list, those already unticked and those that don't look like one come first."""
    names, size = {}, 0
    for at in sorted(species, key=lambda at: (at not in left, _like_a_taxon(header[at]))):
        size += len(header[at]) + 3
        if len(header[at]) <= MAX_CHOICE and (size <= MAX_SPECIES_TEXT or at in left):
            names[at] = header[at]
    report.columns.setdefault(file, {"names": [], "fields": [], "read": {}})["species"] = {
        "names": [names[at] for at in sorted(names)], "left_out": [names[at] for at in sorted(names) if at in left], "more": len(species) - len(names)}


def _matrix(header, rows, at_sample, report, choices=None):
    """Samples as rows, species as columns."""
    file, cells_of, holds, count = "detections", [], {}, 0
    known = {name for names in NAMES["samples"].values() for name in names} | QUIET | TOTALS | MEASURES
    species = [at for at in range(len(header)) if at != at_sample and _plain(header[at]) not in known and _measured(header[at]) is None]
    covered = set()
    for line, cells in rows:
        count += 1
        sample = cells[at_sample].strip() if at_sample < len(cells) else ""
        if _plain(sample) in TOTALS:
            report.add("total_row", file, level="note", row=line)
            continue
        covered.add(sample)
        for at in species:
            if at >= len(cells):
                break
            if cells[at].strip() and number(cells[at]) is not None:
                holds[at] = True
        cells_of += [(line, sample, at, value) for at, value in _amounts(cells, species)]
        if len(cells_of) > MAX_ROWS:
            return report.add("too_many_rows", file)
    if not count:
        return report.add("no_rows", file)
    if not holds:
        return None
    left = {at for at in holds if LEFT_OUT + header[at] in (choices or {})}
    _offer_species(header, holds, left, file, report)
    _explain(header, {"sample_id": at_sample}, file, report, used=holds)
    if left:
        report.add("not_species", file, level="note", count=len(left))
        holds = {at: True for at in holds if at not in left}
        cells_of = [cell for cell in cells_of if cell[2] in holds]
    if not holds:
        return report.add("no_species_left", file)
    report.add("matrix_table", file, level="note", count=len(holds))
    for at in holds:
        if not _like_a_taxon(header[at]):
            report.add("maybe_not_species", file, level="warning", column=header[at])
    names = {at: taxon_name({"taxon": header[at].replace(".", " ").strip() if _DOTTED.fullmatch(header[at]) else header[at]}) for at in holds}
    for _ in [at for at in holds if not names[at]]:
        report.add("unnamed_rows", file, level="warning")
    position = {header[at]: at for at in holds}
    again = {at: position[first] for at in holds if (first := _repeat_of(header[at], position))}
    names |= {at: names[first] for at, first in again.items()}
    several = {*again, *again.values()}
    table = [(line, {"sample_id": sample, "taxon": names[at], "reads": value, "variant": header[at] if at in several else ""}) for line, sample, at, value in cells_of if names.get(at)]
    return _add_variants(table, report), covered


def _add_variants(table, report):
    """Add up the rows of one species in one sample that the file itself tells apart.

    Without different ids they may be one row written twice, so they stay apart and the check refuses them.
    """
    if not any(record.get("variant") for _, record in table):
        return [(line, {k: v for k, v in record.items() if k != "variant"}) if "variant" in record else (line, record) for line, record in table]
    found, kept, combined = {}, [], set()
    for line, record in table:
        variant, reads = record.pop("variant", "").casefold(), number(record["reads"])
        key = (record["sample_id"], record["taxon"])
        if not all(key) or reads is None or reads < 0 or reads != int(reads):
            kept.append((line, record))
            continue
        first, variants = found.setdefault(key, (record, set()))
        if first is record:
            kept.append((line, record))
        elif variant and variant not in variants and "" not in variants:
            first["reads"] = str(int(number(first["reads"])) + int(reads))
            combined.add(key[1])
        else:
            kept.append((line, record))
        variants.add(variant)
    if combined:
        report.add("combined_rows", "detections", level="note", count=len(combined))
    return kept


def read_detections(content: bytes, known, report, choices=None):
    """([(line, record)], samples the table covers or None when it can't tell), or None.

    `known`: the sample_ids of the samples file, or None while there is none.
    """
    file = "detections"
    opened = _open(content, file, report, choices)
    if opened is None:
        return None
    header, rows = opened
    columns = _columns(header, file, report, _chosen(header, file, report, choices))
    _offer(header, columns, file, report)
    named = "taxon" in columns or any(rank in columns for rank in RANKS)
    if header and not header[0] and "sample_id" not in columns:
        # R leaves the first name empty: row names, which are samples here unless the samples are the columns.
        if not named and known is not None and known & set(header):
            columns["taxon"], named = 0, True
        elif not named:
            columns["sample_id"] = 0
    is_wide = named and "sample_id" not in columns and ("reads" not in columns or bool(known and known & set(header)))
    is_matrix = "sample_id" in columns and not named and "reads" not in columns
    try:
        if is_wide:
            if "reads" in columns:
                del columns["reads"]
            return _wide(header, rows, columns, known, report) if _usable(header, columns, file, report, MAX_WIDE) else None
        if is_matrix and len(header) > 1:
            if not _usable(header, columns, file, report, MAX_WIDE):
                return None
            table = _matrix(header, rows, columns["sample_id"], report, choices)
            if table is not None or any(p["level"] == "error" for p in report.problems.values() if p["file"] == file):
                return table
        missing = [name for name in REQUIRED[file] if name not in columns and not (name == "taxon" and named)]
        good = _usable(header, columns, file, report)
        for name in missing:
            report.add("missing_column", file, column=name)
        if len(header) <= MAX_COLUMNS:
            _explain(header, columns, file, report)
        table, count, is_species = [], 0, _holds_species(header, columns)
        for line, record in _records(rows, header, columns, file, report):
            count += 1
            if missing or not good:
                continue
            kind = record.get("quantity_type", "")
            if kind and "read" not in kind.casefold():
                report.add("not_reads", file, row=line, value=kind)
            written = record["taxon"] if "taxon" in columns else ""
            record["taxon"] = taxon_name(record, is_species)
            if record.pop("status", "").casefold() == "absent":
                record["reads"] = "0"
                report.add("absent_rows", file, level="note", row=line)
            # An empty cell in the only column that names the fish is a mistake; "Unassigned" is an answer.
            if not record["taxon"] and (written or any(rank in columns for rank in RANKS)):
                report.add("unnamed_rows", file, level="warning", row=line)
                continue
            table.append((line, record))
    except csv.Error as error:
        return _stopped(error, file, report)
    if not count:
        return report.add("no_rows", file)
    return None if missing or not good else (_add_variants(table, report), None)


# ---- CTD profiles: one row per depth ----

# What a cast may hold, with the units OCEAN can show and the spellings that state each in a column name (as `_bare` writes
# them), and the values the sea and the instruments can give: anything outside is a gap marker or a fault. A little below zero is normal noise.
MEASUREMENTS = {
    "depth_m": {"m": (("m", "meter", "meters", "metre", "metres"), 0, 11_000)},
    "temperature": {"°C": (("c", "degc", "celsius", "度"), -3, 45)},
    "salinity": {"PSU": (("psu", "pss", "pss78"), -0.5, 50), "g/kg": (("gkg", "gkg1"), -0.5, 50), "‰": (("‰", "ppt"), -0.5, 50)},
    "oxygen": {"mg/L": (("mgl", "mgl1"), -1, 30), "mL/L": (("mll", "mll1"), -1, 21), "µmol/L": (("umoll", "umoll1", "um"), -30, 950),
               "µmol/kg": (("umolkg", "umolkg1"), -30, 950), "%": ((), -5, 400)},
    "oxygen_saturation": {"%": (("%", "percent", "%sat", "sat%", "%saturation"), -5, 400)},
    "chlorophyll": {"µg/L": (("ugl", "ugl1"), -5, 1000), "mg/m³": (("mgm3",), -5, 1000), "ppb": (("ppb",), -5, 1000), "RFU": (("rfu",), -5, 10_000)},
    "turbidity": {"FTU": (("ftu",), -10, 10_000), "NTU": (("ntu",), -10, 10_000), "FNU": (("fnu",), -10, 10_000), "ppm": (("ppm",), -10, 10_000)},
    "density": {"kg/m³": (("kgm3",), 950, 1100), "g/cm³": (("gcm3",), 0.95, 1.1)},
    "sigma_t": {"kg/m³": (("kgm3",), -10, 80)},
    "ph": {"": ((), 0, 14)},  # has no unit
}
# Usual names, best first. Everything in CTD_ALIAS_MAP (preprocessing/common.py) for these is here too (tested).
_OXYGEN = ("do", "dissolvedoxygen", "oxygen", "o2", "溶存酸素", "溶存酸素量", "溶存酸素濃度")
MEASURED_AS = {
    "depth_m": ("depth", "waterdepth", "水深", "深度"),
    "temperature": ("temperature", "temp", "watertemperature", "watertemp", "水温", "海水温"),
    "salinity": ("salinity", "sal", "practicalsalinity", "塩分", "塩分濃度"),
    "oxygen": _OXYGEN,
    "oxygen_saturation": ("oxygensaturation", "dosaturation", "dosat", "o2saturation", "酸素飽和度", "溶存酸素飽和度"),
    "chlorophyll": ("chla", "chlorophylla", "chl", "chlorophyll", "クロロフィルa", "クロロフィル", "chlflu", "chlorophyllfluorescence", "クロロフィル蛍光"),
    "turbidity": ("turbidity", "turb", "濁度"),
    "density": ("density", "waterdensity", "seawaterdensity", "密度", "海水密度"),
    "sigma_t": ("sigmat", "σt", "シグマt"),
    "ph": ("ph",),
}
NAMES["profiles"] = {
    "cast_id": ("castid", "cast", "castno", "castnumber", "castname", "profileid", "sampleid", "label", "キャスト", "キャスト番号", "キャストid", "観測番号"),
    "station": ("station", "stationname", "stationid", "stationno", "stn", "観測点", "観測点名", "測点", "測点名", "定点") + NAMES["samples"]["site"],
    "date": ("date", "ctddate", "datetime", "castdate", "観測日", "観測日時", "測定日", "測定日時") + NAMES["samples"]["collected_at"],
    "time": ("time", "casttime", "観測時刻", "測定時刻", "時刻"),
    "lat": NAMES["samples"]["lat"], "lon": NAMES["samples"]["lon"],
}
# A temperature logger's file; what holds the temperature and the depth is found by api/user_data_loggers.py. "clock" is the time of day in a column of its own.
NAMES["temperatures"] = {
    "site": NAMES["samples"]["site"] + ("観測点", "観測点名", "測点", "測点名", "place", "sitecode", "stationid", "stationcode", "stn", "st"),
    "time": ("datetime", "timestamp", "datetimelocal", "localtime", "日時", "測定日時", "観測日時", "記録日時", "計測日時",
             "date", "日付", "測定日", "観測日", "年月日", "time"),
    "clock": ("time", "timeofday", "時刻", "測定時刻", "観測時刻", "時間"),
    "logger_id": ("loggerid", "logger", "loggername", "loggerno", "loggernumber", "loggersn", "loggers/n", "serialnumber", "serialno", "s/n", "deviceid", "device",
                  "sensorid", "ロガー", "ロガーid", "ロガー番号", "ロガー名", "機器番号"),
    "lat": NAMES["samples"]["lat"], "lon": NAMES["samples"]["lon"],
}
NO_READING = re.compile(r"[-+]?(?:9{3,}|99)(?:\.[09]*)?|[-+]?9\.990*e-?\d+", re.I)  # usual marks for a missing measurement
NINES = re.compile(r"9{4}(?:\.[09]*)?")
ABOVE_SURFACE = 0.3  # m: what the zero of a pressure sensor and the waves can explain
NO_VALUE = {"", "na", "n/a", "nan", "null", "none", "-", "--"}


def _bare(text: str) -> str:
    """A column name as letters and digits only, so that "DO (mg/L)", "DO_mgL" and "do mg l-1" start alike."""
    return re.sub(r"[\s_\-.#:/()\[\]{}°^*,]+", "", unicodedata.normalize("NFKC", text).casefold()).replace("μ", "u")


def _measured(name: str):
    """(measurement, how usual the name is, the unit the name states or None), or None. "?" stands for a unit OCEAN doesn't know."""
    if len(name) > MAX_NAME:  # the patterns below take far longer for a long text
        return None
    text = _bare(name)
    if text in {name + spelling for name in _OXYGEN for spelling in MEASUREMENTS["oxygen_saturation"]["%"][0]}:
        return "oxygen_saturation", 0, "%"
    without = _bare(re.sub(r"[(\[].*[)\]]\s*$", "", unicodedata.normalize("NFKC", name)))
    unknown = None
    for target, names in MEASURED_AS.items():
        for order, usual in enumerate(names):
            if text == usual:
                return target, order, next(iter(MEASUREMENTS[target])) if target in ("oxygen_saturation", "ph") else None
            for unit, (spellings, _, _) in MEASUREMENTS[target].items():
                if text in {usual + spelling for spelling in spellings}:
                    return target, order, unit
            if without == usual and unknown is None:
                unknown = target, order, "?"
    return unknown


# What Sea-Bird's software calls its columns, in full and in short. Only names that leave no doubt: no second sensor ("Temperature, 2"),
# no sigma-theta, no fluorescence of an unnamed substance, and no pressure in place of a depth.
_SEA_BIRD = re.compile(r"(Temperature|Depth|Salinity, Practical|Oxygen|Turbidity|Density)(, [^\[\],]*[^\W\d][^\[\],]*)? ?\[(?:([^\[\],]*), ?)?([^\[\],]*)\](?:, WS = \d+)?", re.I)
_SEA_BIRD_KINDS = {("temperature", "its-90"): "temperature", ("temperature", "ipts-68"): "temperature", ("temperature", "its-68"): "temperature", ("salinity, practical", ""): "salinity",
                   ("depth", "salt water"): "depth_m", ("depth", "fresh water"): "depth_m", ("depth", "true depth"): "depth_m", ("oxygen", ""): "oxygen", ("turbidity", ""): "turbidity",
                   ("density", "density"): "density", ("density", "sigma-t"): "sigma_t"}
_SEA_BIRD_SHORT = {"depsm": ("depth_m", "m"), "depfm": ("depth_m", "m"), "t090c": ("temperature", "°C"), "tv290c": ("temperature", "°C"), "t068c": ("temperature", "°C"), "sal00": ("salinity", "PSU"),
                   "sbeox0mg/l": ("oxygen", "mg/L"), "sbeox0ml/l": ("oxygen", "mL/L"), "sbeox0mm/kg": ("oxygen", "µmol/kg"), "sbeox0ps": ("oxygen_saturation", "%"),
                   "density00": ("density", "kg/m³"), "sigma-t00": ("sigma_t", "kg/m³")}


def _unit_of(target: str, text: str) -> str | None:
    """The unit of a measurement that a text such as "deg C" or "(m)" stands for."""
    return next((unit for unit, (spellings, _, _) in MEASUREMENTS[target].items() if _bare(text) in spellings or not spellings and text.strip("()[] ") == unit != ""), None)


def _sea_bird(name: str):
    """(measurement, unit) of a column named by Sea-Bird's software, or None."""
    text = unicodedata.normalize("NFKC", name[:MAX_NAME]).strip()
    if short := _SEA_BIRD_SHORT.get(text.casefold()):
        return short
    if not (found := _SEA_BIRD.fullmatch(text)):
        return None
    what, sensor, scale, unit = found[1].casefold(), found[2], (found[3] or "").strip().casefold(), found[4]
    target = _SEA_BIRD_KINDS.get((what, scale))
    if target is None or sensor and target not in ("oxygen", "turbidity"):
        return None
    if target == "oxygen" and _bare(unit) in MEASUREMENTS["oxygen_saturation"]["%"][0]:
        return "oxygen_saturation", "%"
    stated = _unit_of(target, unit)
    return (target, stated) if stated else None


_NO_UNIT = {"", "na", "n", "unit", "units", "単位"}  # as `_bare` writes them
_DEGREES = {"deg", "degree", "degrees", "decimaldegrees", "degn", "dege", "degreesnorth", "degreeseast", "degreesn", "degreese", "e", "度"}
_DATE_FORM = re.compile(r"[ymdhsYMDHS年月日時分秒\-/:. T()]*")


def _is_unit_line(cells, header, columns) -> bool:
    """Whether the line below the column names holds nothing but their units. `columns`: {template column: position}, the measured ones included.

    A row of data always has a cast, a station, a date or a number, so none is ever taken for one."""
    known, target_at = False, {at: target for target, at in columns.items()}
    if any(cell.strip() for cell in cells[len(header):]):
        return False
    for at, cell in enumerate(cells):
        target, cell = target_at.get(at), cell.strip()
        if len(cell) > 40 or re.match(r"[-+.\s]*\d", cell):
            return False
        if target in MEASUREMENTS:
            known = known or _unit_of(target, cell) is not None
        elif target and _bare(cell) not in _NO_UNIT and not (target in ("lat", "lon") and _bare(cell) in _DEGREES) and not (target in ("date", "time") and _DATE_FORM.fullmatch(cell)):
            return False
    return known


def _measured_with(name: str, below: str):
    """As `_measured`, for a column with its unit in the line below its name. Where the two differ, no unit counts as stated."""
    match = _measured(name)
    if not match or _bare(below) in _NO_UNIT:
        return match
    if match[2] is None:
        return _measured(f"{name} ({below.strip('()[] ')})")
    return (*match[:2], None) if match[2] in MEASUREMENTS[match[0]] and _unit_of(match[0], below) not in (None, match[2]) else match


_DAY = r"(?:19|20)\d\d(?:([-_./])(?:0?[1-9]|1[0-2])(?:\1(?:0[1-9]|[12]\d|3[01])(?!\d))?|(?:0[1-9]|1[0-2])(?:0[1-9]|[12]\d|3[01]))"
_AFTER = re.compile(rf"{_DAY}[-_ ./]++(?=[\W_]*+[^\W_])(?P<after>.*)")
_LAST_DAY = re.compile(_DAY)


def station_in(cast: str) -> str:
    """The station in a cast's name, which is the rest of it beside a date at its start or end: "2024-01-O-s1" gives "O-s1". "" if there is none."""
    if found := _AFTER.fullmatch(cast):
        rest = found["after"].strip("-_ ./")
        # After a year and month alone, a lone number may be the day; after a date, "09:30" is a time. Neither is a station.
        day = re.fullmatch(r"\d{4}([-_./]?)\d{1,2}", cast[:found.start("after")].strip("-_ ./"))
    else:
        # A date at the end, after at least one separator.
        starts = (at for at in range(len(cast) - 4, max(len(cast) - 11, 0), -1) if cast[at - 1] in "-_ ./" and _LAST_DAY.fullmatch(cast, at))
        rest = next((name for at in starts if (name := cast[:at].strip("-_ ./")) and "\n" not in name and re.search(r"[^\W_]", name)), "")
        day = None
    return "" if day and re.match(r"\d{1,2}(?:[-_ ./]|$)", rest) or re.match(r"\d{1,2}[:時]", rest) else rest


_COMPACT_TIME = re.compile(r"T?(?:[01]\d|2[0-3])[0-5]\d(?:[0-5]\d)?")


def _made(target: str, record: dict) -> str:
    if any(len(record.get(name, "")) > MAX_TEXT for name in ("cast_id", "station", "date")):
        return ""  # far longer than any name or date
    if target == "station":
        return station_in(record["cast_id"])
    day = re.split(r"[T ]\s*\d", record["date"])[0].strip()
    return f"{record['station']} {day}" if record["station"] and day else ""


def _make(table, columns, wanted, report) -> bool:
    """Fill in the column the person chose to have made from others, or offer it where the file has none. False when that isn't possible for every row."""
    file, good = "profiles", True
    for target, needs in (("station", {"cast_id"}), ("cast_id", {"station", "date"})):
        if target in columns or not needs <= columns.keys():
            continue
        shown, other, clock = None, target != "station", True  # `other`: something else than times of day, such as "0930"; `clock`: the times the rows have
        for line, record in table:
            value = _made(target, record)
            other = other or bool(value) and not _COMPACT_TIME.fullmatch(value)
            clock = clock and not other and f"{value.lstrip('T')[:2]}:{value.lstrip('T')[2:4]}" in record.get("date", "")
            if not value and any(record[name] for name in needs):
                if target not in wanted:
                    shown = None
                    break
                good = False
                report.add("nothing_to_make", file, column=target, row=line, value=" ".join(record[name] for name in sorted(needs, reverse=True)))
            elif value and shown is None:
                shown = [record["cast_id"] if target == "station" else ", ".join((record["station"], record["date"])), value]
            if target in wanted:
                record[target] = value
        if shown and not other:
            if target in wanted:
                report.add("station_like_time", file, level="warning", row=table[0][0], value=table[0][1][target])
            elif clock:
                shown = None
        if target in wanted:
            report.add("made_column", file, level="note", column=target)
        if file in report.columns and (shown or target in wanted):
            report.columns[file]["made"] = {"field": target, "value": MADE[target], "example": shown}
            if target in wanted:
                report.columns[file]["read"][target] = MADE[target]
    return good


def _at_the_surface(table, report):
    """Read a depth a little above the surface as 0 m, in casts that also go down. Only pointed out; anything higher stays, and is refused."""
    down = {record["cast_id"] for _, record in table if (number(record["depth_m"]) or 0) > 0}
    for line, record in table:
        depth = number(record["depth_m"])
        if depth is not None and -ABOVE_SURFACE <= depth < 0 and record["cast_id"] in down:
            report.add("above_surface", "profiles", level="warning", row=line, value=record["depth_m"])
            record["depth_written"], record["depth_m"] = record["depth_m"], "0"


def _leave_out_unclean(table, columns, stated, targets, report):
    """Leave out a column with one of Sea-Bird's names that has text among its numbers, or values its unit can't have.

    Such columns weren't read before rules 11: they must not make a dataset that was fine unusable."""
    for target in targets:
        texts = [(line, record[target]) for line, record in table if record[target].casefold() not in NO_VALUE]
        odd = next(((line, text) for line, text in texts if number(text) is None), None)
        if odd is None:
            impossible = [(line, text) for line, text in texts if reading(text, target, stated[target][1]) is None and not NO_READING.fullmatch(text)]
            odd = impossible[0] if len(impossible) * 2 > sum(not NO_READING.fullmatch(text) for _, text in texts) else None
        if odd:
            report.add("column_left_out", "profiles", level="warning", column=stated[target][0], row=odd[0], value=odd[1])
            del columns[target], stated[target]
            if "profiles" in report.columns:
                report.columns["profiles"]["read"].pop(target, None)
            for _, record in table:
                del record[target]


def read_profiles(content: bytes, report, choices=None):
    """([(line, record)], {measurement: (column as written, unit its name states or None)}), or None."""
    file = "profiles"
    opened = _open(content, file, report, choices)
    if opened is None:
        return None
    header, rows = opened
    if len(header) > MAX_COLUMNS:
        _usable(header, {}, file, report)
        return None
    chosen, stated = _chosen(header, file, report, choices), {}
    columns = _columns(header, file, report, {target: at for target, at in chosen.items() if target not in MEASUREMENTS})
    chosen = {target: at for target, at in chosen.items() if target in MEASUREMENTS}
    columns = {target: at for target, at in columns.items() if at not in chosen.values()}
    taken, found, below = {*columns.values(), *chosen.values()}, {}, []
    try:
        first = next(rows, None)
    except csv.Error as error:
        return _stopped(error, file, report)
    guessed = {match[0]: at for at, name in enumerate(header) if at not in taken and (match := _measured(name) or _sea_bird(name))}
    if first and _is_unit_line(first[1], header, {**guessed, **columns, **{target: at for target, at in chosen.items() if at is not None}}):
        below = first[1]
        report.add("unit_line", file, level="note", row=first[0])
    elif first:
        rows = chain([first], rows)

    def measured(at):
        return _measured_with(header[at], below[at] if at < len(below) else "")
    unknown = []
    for at, name in enumerate(header):
        if at in taken or not (match := measured(at)):
            continue
        target, order, unit = match
        if target in chosen:
            continue
        if unit == "?":
            unknown.append(at)
        else:
            # A name that states its unit comes first; of two that do, the more usual one.
            found.setdefault(target, []).append((unit is None, order, at, unit))
    # A plain "DO" beside "DO_mgL" is what loggers call the saturation; its unit is still asked for.
    if len(found.get("oxygen", ())) > 1 and "oxygen_saturation" not in found:
        plain = [match for match in found["oxygen"] if match[0]]
        if plain and len(plain) < len(found["oxygen"]):
            found["oxygen_saturation"] = plain
            found["oxygen"] = [match for match in found["oxygen"] if match not in plain]
    if len(found.get("depth_m", ())) > 1:
        # Beside another depth, "water depth" is that of the bottom, whichever of the two states its unit.
        own = [match for match in found["depth_m"] if _bare(re.sub(r"[(\[].*$", "", header[match[2]])).removesuffix("m") not in ("waterdepth", "水深")]
        found["depth_m"] = own or found["depth_m"]
        report.add("two_depths", file, level="warning", column=header[min(found["depth_m"])[2]])
    # Sea-Bird's names count only where no usual name gives the measurement.
    seas = []
    for at, name in enumerate(header):
        if at not in taken and (sea := _sea_bird(name)) and sea[0] not in chosen and sea[0] not in found:
            found[sea[0]] = [(False, 0, at, sea[1])]
            seas.append(sea[0])
    for at in unknown:
        if all(at != match[2] for matches in found.values() for match in matches):
            report.add("unknown_unit", file, level="warning", column=header[at])
            taken.add(at)
    for target, matches in found.items():
        _, _, at, unit = min(matches)
        columns[target], stated[target] = at, (header[at], unit)
    for target, at in chosen.items():
        if at is not None:
            match = measured(at)
            # A unit the name states counts only if it is one of this measurement's; otherwise it is asked for.
            unit = match[2] if match and match[2] in MEASUREMENTS[target] else "" if target == "ph" else _unit_of(target, below[at]) if not match and at < len(below) else None
            columns[target], stated[target] = at, (header[at], unit)
    _offer(header, columns, file, report)
    wanted = {target for target, value in MADE.items() if (choices or {}).get(target) == value}
    if len(wanted) == len(MADE):  # neither can be made from the other
        wanted = set()
    missing = [name for name in REQUIRED[file] if name not in columns and name not in wanted]
    good = _usable(header, columns, file, report)
    for name in missing:
        report.add("missing_column", file, column=name)
    if set(stated) <= {"depth_m"} and not missing:
        report.add("no_measurements", file)
        good = False
    if len(header) <= MAX_COLUMNS:
        # The measured columns are listed with their units instead.
        named = {target: at for target, at in columns.items() if target not in stated}
        _explain(header, named, file, report, used=taken | {columns[target] for target in stated})
    try:
        table = list(_records(rows, header, columns, file, report))
    except csv.Error as error:
        return _stopped(error, file, report)
    if not table:
        return report.add("no_rows", file)
    empty = [line for line, record in table if NINES.fullmatch(record.get("depth_m", ""))]
    if 0 < len(empty) < len(table):
        report.add("no_depth", file, level="warning", column="depth_m", row=empty[0], count=len(empty))
        table = [(line, record) for line, record in table if not NINES.fullmatch(record.get("depth_m", ""))]
    _leave_out_unclean(table, columns, stated, [target for target in seas if target != "depth_m"], report)
    if set(stated) <= {"depth_m"} and not missing and good:
        report.add("no_measurements", file)
        good = False
    if not _make(table, columns, wanted, report) or missing or not good:
        return None
    _add_times(table, "date", file, report)
    _at_the_surface(table, report)
    return table, stated


def reading(text: str, measurement: str, unit: str | None):
    """The number in a cell, or None for no value and for one the sea can't have."""
    value = None if text.strip().casefold() in NO_VALUE else number(text)
    if value and abs(value) < 1e-20:  # Sea-Bird's software writes -9.990e-29 for a bad value
        return None
    if value is None or not unit and measurement != "ph":
        return value
    _, low, high = MEASUREMENTS[measurement][unit]
    if NINES.fullmatch(text.strip()) or value == 999 and measurement == "chlorophyll" and unit != "RFU":
        return None  # marks for missing data that these ranges have room for
    return value if low <= value <= high else None
