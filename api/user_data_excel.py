"""Read the table in an Excel workbook (.xlsx) as rows of text, as the same table saved as CSV would give. Pure: no storage or network.

A workbook is a zip of XML. It comes from a person, so it is treated as hostile: only the few parts needed are
unpacked, in pieces and up to fixed limits; any document type declaration (the only way to define entities) is
refused; macros, links and formulas are never followed. Of a formula only the result Excel saved is used.

Nothing is guessed or dropped in silence. What the caller must tell the person (hidden rows, merged cells) is
kept on the `Sheet`; what can't be read at all is raised as `Broken`, with the code that explains it.
"""
from __future__ import annotations

from contextlib import contextmanager
import csv
from datetime import date, timedelta
import io
from itertools import chain
import math
import posixpath
import re
import zipfile
import zlib
from xml.parsers import expat

ZIP, OLE = b"PK\x03\x04", b"\xd0\xcf\x11\xe0"
MAX_ENTRIES = 5_000  # files in the zip; a workbook with a picture in every row has hundreds
MAX_UNPACKED = 100 * 1024 * 1024  # bytes of XML read in all, which bounds the time: some 2.5 million cells
MAX_TAGS = 11_000_000  # their opening and closing tags; empty ones take as long as full ones
MAX_TEXT = 10 * 1024 * 1024  # characters in the table with a separator for each cell: what a CSV file may hold
MAX_BOOK = MAX_TEXT + 1024 * 1024  # the same for all sheets together: the first rows of each are read to see whether it is empty
MAX_WAITING = 1024 * 1024  # bytes the XML reader may hold back for one name or attribute
MAX_SHEETS = 255
MAX_DEPTH = 50  # of XML elements inside each other, which take memory until they end
MAX_STYLES = 100_000
MAX_MERGED = 10_000
LAST_COLUMN, LAST_ROW, LAST_DAY = 16_384, 1_048_576, 2_958_465  # Excel's own limits; the day is 9999-12-31
PIECE = 64 * 1024
ERRORS = {"#REF!", "#N/A", "#VALUE!", "#NAME?", "#DIV/0!", "#NUM!", "#NULL!"}

# Formats Excel knows by number only, as far as they show a date, a time or a share. 27 to 58 are those of Japanese Excel.
_DAY, _MONTH, _MONTH_DAY, _TIME = "yyyy/m/d", "yyyy/m", "m/d", "h:mm:ss"
FORMATS = {9: "0%", 10: "0.00%", 14: _DAY, 15: _DAY, 16: _MONTH_DAY, 17: _MONTH, 18: _TIME, 19: _TIME, 20: _TIME, 21: _TIME, 22: "yyyy/m/d h:mm",
           **dict.fromkeys((27, 28, 29, 30, 31, 36, 50, 51, 54, 57, 58), _DAY), **dict.fromkeys((34, 52, 55), _MONTH),
           **dict.fromkeys((35, 53, 56), _MONTH_DAY), 32: _TIME, 33: _TIME, 45: _TIME, 46: "[h]:mm:ss", 47: _TIME}


class Broken(csv.Error):
    """A fault that stops the reading, with the code that explains it."""

    def __init__(self, code, row=None, to=None, sheets=()):
        super().__init__(code)
        self.code, self.row, self.to = code, row, to
        self.sheets, self.sheet = sheets, None  # the names to choose from, and the one being read


@contextmanager
def _faults():
    """The faults of a damaged or forged file, as one kind."""
    try:
        yield
    except Broken:
        raise
    except (zipfile.BadZipFile, zlib.error, expat.ExpatError, EOFError, RuntimeError, LookupError, ValueError, ArithmeticError, OSError):
        raise Broken("excel_file") from None


def _column(letters: str) -> int:
    """0 for A. Raises for anything that isn't a column of Excel's."""
    at = 0
    for letter in letters:
        if not "A" <= letter <= "Z":
            raise Broken("excel_file")
        at = at * 26 + ord(letter) - 64
        if at > LAST_COLUMN:
            raise Broken("excel_file")
    if not at:
        raise Broken("excel_file")
    return at - 1


def letters(at: int) -> str:
    text, at = "", at + 1
    while at:
        at, rest = divmod(at - 1, 26)
        text = chr(65 + rest) + text
    return text


def _true(value) -> bool:
    return value in ("1", "true", "on")


def _unescape(text: str) -> str:
    """Excel writes characters XML can't hold as _x000D_. Those no text should have are left out."""
    def character(match):
        code = int(match[1], 16)
        return match[0] if 0xD800 <= code < 0xE000 else chr(code) if code >= 32 or code in (9, 10, 13) else ""
    return re.sub(r"_x([0-9A-Fa-f]{4})_", character, text) if "_x" in text else text


def number_text(value: float) -> str:
    """A number as Excel shows it, with at most 15 digits: 17.1 is stored as 17.100000000000001, and 5 may be stored as 5.0."""
    value = float(f"{value:.15g}")
    return str(int(value)) if value.is_integer() and abs(value) < 1e16 else repr(value)


def _shape(code: str):
    """What a number format shows: ("date", parts, elapsed), ("share",), ("code", prefix, digits), or None for a plain number."""
    if padded := re.fullmatch(r'(?:"([^"]*)")?(0+)', code):
        # Numbers used as names: 7 shown as 007 or A007 is called that in the person's other files.
        return ("code", padded[1] or "", len(padded[2])) if padded[1] or len(padded[2]) > 1 else None
    code = re.sub(r'"[^"]*"|\\.|[_*].', " ", code).split(";")[0].casefold()
    elapsed = bool(re.search(r"\[(?:h+|m+|s+)\]", code))
    code = re.sub(r"\[(h+|m+|s+)\]", r"\1", code)
    code = re.sub(r"\[[^\]]*\]|general|am/pm|a/p|e[+-]", " ", code)
    if "%" in code:
        return ("share",)
    tokens, parts = re.findall(r"y+|e+|m+|d+|h+|s+", code), set()
    for at, token in enumerate(tokens):
        kind = token[0]
        if kind == "m" and (at and tokens[at - 1][0] == "h" or at + 1 < len(tokens) and tokens[at + 1][0] == "s"):
            kind = "h"  # minutes
        if kind != "d" or len(token) < 3:  # "ddd" is the day of the week
            parts.add({"e": "y", "s": "h"}.get(kind, kind))
    return ("date", parts or {"y", "m", "d"}, elapsed) if tokens else None


def _date_text(value: float, parts: set, elapsed: bool, from_1904: bool) -> str:
    """A date or time cell as ISO text with the parts its format shows, and the time of day whenever it has one.

    Parts that are hidden stay out: Excel adds a year to a typed "6/1", and a day to "June 2024", which no one wrote.
    """
    seconds = round(value * 86400)
    days, left = divmod(seconds, 86400)
    if value < 0 or days > LAST_DAY - 1462 * from_1904:
        return "########"  # as Excel shows it
    clock = f"{left // 3600:02d}:{left // 60 % 60:02d}" + (f":{left % 60:02d}" if left % 60 else "")
    if parts == {"h"}:
        return f"{seconds // 3600:02d}{clock[2:]}" if elapsed else clock
    if from_1904:
        year, month, day = (date(1904, 1, 1) + timedelta(days=days)).timetuple()[:3]
    elif days in (0, 60):  # days that never were: Excel's 0 January and 29 February 1900
        year, month, day = (1900, 1, 0) if days == 0 else (1900, 2, 29)
    else:
        year, month, day = (date(1899, 12, 30 if days > 60 else 31) + timedelta(days=days)).timetuple()[:3]
    shown = "-".join(text for part, text in (("y", f"{year:04d}"), ("m", f"{month:02d}"), ("d", f"{day:02d}")) if part in parts)
    return f"{shown} {clock}" if "h" in parts or left and "d" in parts else shown


class _Parts:
    """The parts of the zip, unpacked in pieces under one common limit."""

    def __init__(self, content: bytes):
        # Counted first, as opening a zip lists all its files.
        if content.count(b"PK\x01\x02") > MAX_ENTRIES:
            raise Broken("excel_too_large")
        self.zip = zipfile.ZipFile(io.BytesIO(content))
        self.names = set(self.zip.namelist())
        self.left, self.tags = MAX_UNPACKED, MAX_TAGS

    def pieces(self, name: str):
        info = self.zip.getinfo(name)
        if info.compress_type not in (zipfile.ZIP_STORED, zipfile.ZIP_DEFLATED):
            raise Broken("excel_file")
        with self.zip.open(info) as part:
            while piece := part.read(PIECE):
                self.left -= len(piece)  # what really comes out; the size the zip states may be false
                self.tags -= piece.count(b"<")
                if self.left < 0 or self.tags < 0:
                    raise Broken("excel_too_large")
                yield piece

    def parse(self, name: str, start, end=None, data=None):
        """Parse one part, stopping after each piece so that the caller can take what was found."""
        def refuse(*_):
            raise Broken("excel_file")
        parser = expat.ParserCreate()
        parser.buffer_text = True
        parser.StartDoctypeDeclHandler = parser.EntityDeclHandler = refuse
        parser.StartElementHandler, parser.EndElementHandler, parser.CharacterDataHandler = start, end, data
        fed = 0
        for piece in self.pieces(name):
            parser.Parse(piece, False)
            fed += len(piece)
            if fed - parser.CurrentByteIndex > MAX_WAITING:
                raise Broken("excel_file")
            yield
        parser.Parse(b"", True)
        yield

    def read(self, name: str, start, end=None, data=None):
        depth = 0

        def opened(tag, attributes):
            nonlocal depth
            depth += 1
            if depth > MAX_DEPTH:
                raise Broken("excel_file")
            start(tag, attributes)

        def closed(tag):
            nonlocal depth
            depth -= 1
            if end:
                end(tag)
        for _ in self.parse(name, opened, closed, data):
            pass


def _local(name: str) -> str:
    return name.rpartition(":")[2]


def _links(parts, name: str) -> dict[str, tuple[str, str]]:
    """{id: (kind, part of the zip)} of the parts one part refers to. Links out of the file are left out."""
    folder, base = posixpath.split(name)
    found, listed = {}, f"{folder}/_rels/{base}.rels".lstrip("/")

    def start(tag, attributes):
        if _local(tag) == "Relationship" and attributes.get("TargetMode") != "External":
            target = posixpath.normpath(posixpath.join("/" + folder, attributes.get("Target", ""))).lstrip("/")
            found[attributes.get("Id", "")] = attributes.get("Type", "").rpartition("/")[2], target
    if listed in parts.names:
        parts.read(listed, start)
    return found


def _texts(parts, name: str) -> list[str]:
    """The shared strings. How a Japanese word is read (rPh) is stored beside it, and is not part of the text."""
    found, now, size, inside, beside = [], [], 0, False, False

    def start(tag, _):
        nonlocal inside, beside
        tag = _local(tag)
        if tag == "si":
            now.clear()
        elif tag == "rPh":
            beside = True
        elif tag == "t":
            inside = not beside

    def data(text):
        nonlocal size
        if inside:
            size += len(text)
            now.append(text)

    def end(tag):
        nonlocal size, inside, beside
        tag = _local(tag)
        if tag == "si":
            size += 1
            found.append(_unescape("".join(now)))
        elif tag == "rPh":
            beside = False
        elif tag == "t":
            inside = False
        if size > MAX_TEXT:
            raise Broken("table_too_large")
    parts.read(name, start, end, data)
    return found


def _styles(parts, name: str) -> list:
    """What each cell style shows: see `_shape`."""
    codes, used, inside = {}, [], []

    def start(tag, attributes):
        tag = _local(tag)
        if tag == "numFmt" and inside[-1:] == ["numFmts"]:
            codes[int(attributes["numFmtId"])] = attributes.get("formatCode", "")[:300]
        elif tag == "xf" and inside[-1:] == ["cellXfs"]:
            used.append(int(attributes.get("numFmtId", 0)))
        if len(codes) + len(used) > MAX_STYLES:
            raise Broken("excel_too_large")
        inside.append(tag)
    parts.read(name, start, lambda _: inside.pop())
    shapes = {number: _shape(codes.get(number) or FORMATS.get(number, "")) for number in set(used)}
    return [shapes[number] for number in used]


class Sheet:
    """One sheet. `rows` gives (row number in Excel, cells) for each row with something in it; the rest is complete once they are read."""

    def __init__(self, book, part: str, name: str, hidden: bool):
        self.name, self.hidden = name, hidden
        self.hidden_rows, self.hidden_columns = [], set()  # with something in them
        self.merged = []  # (first row, last row, first column, reference)
        self.sheets = []  # the names to choose from, when more than one has something in it
        self.last = 0  # the last row with something in it
        self.rows = self._read(book, part)

    def _read(self, book, part):
        texts, styles, from_1904 = book.texts, book.styles, book.from_1904
        row_tag = cell_tag = value_tag = text_tag = formula_tag = None
        ready, cells, columns, covered = [], [], {}, set()
        line, at, kind, style, row_hidden, size, counted = 0, -1, None, None, False, 0, 0
        value, formula, leaf, inside, beside, held, depth, reach = [], False, False, False, False, 0, 0, 0
        merged, hidden_columns, hidden_rows = self.merged, self.hidden_columns, self.hidden_rows

        def start(tag, attributes):
            nonlocal row_tag, cell_tag, value_tag, text_tag, formula_tag, line, at, kind, style, row_hidden, formula, leaf, inside, cells, depth
            if leaf:  # these hold text only
                raise Broken("excel_file")
            if tag == cell_tag:
                if reference := attributes.get("r"):
                    name = reference.rstrip("0123456789")
                    now = columns.get(name)
                    if now is None:
                        now = columns[name] = _column(name)
                    if now <= at:
                        raise Broken("excel_file")
                    at = now
                else:
                    at += 1
                    if at >= LAST_COLUMN:
                        raise Broken("excel_file")
                kind, style = attributes.get("t"), attributes.get("s")
                value.clear()
                formula = False
            elif tag == value_tag:
                leaf = inside = True
            elif tag == row_tag:
                now = int(attributes.get("r", line + 1))
                if not line < now <= LAST_ROW:
                    raise Broken("excel_file")
                line, at, cells, row_hidden = now, -1, [], _true(attributes.get("hidden"))
            elif tag == formula_tag:
                leaf = formula = True
            elif tag == text_tag:
                leaf, inside = True, not beside
            elif row_tag is None:
                if _local(tag) != "worksheet":
                    raise Broken("excel_file")
                row_tag, cell_tag, value_tag, text_tag, formula_tag = (tag[:-9] + name for name in ("row", "c", "v", "t", "f"))
            else:
                depth += 1
                if depth > MAX_DEPTH:
                    raise Broken("excel_file")
                other(_local(tag), attributes)

        def other(name, attributes):
            nonlocal beside, reach
            if name == "rPh":
                beside = True
            elif name == "col" and _true(attributes.get("hidden")):
                first, last = int(attributes["min"]) - 1, min(int(attributes["max"]), LAST_COLUMN)
                covered.update(range(max(first, reach), last))  # they come in order, each once
                reach = max(reach, last)
            elif name == "mergeCell":
                if len(merged) >= MAX_MERGED:
                    raise Broken("merged_cells")
                if not (area := re.fullmatch(r"([A-Z]{1,3})(\d{1,7}):[A-Z]{1,3}(\d{1,7})", attributes.get("ref", ""))):
                    raise Broken("excel_file")
                merged.append((int(area[2]), int(area[3]), _column(area[1]), area[0]))

        def data(text):
            nonlocal held
            if inside:
                held += len(text)
                if held > MAX_TEXT:
                    raise Broken("table_too_large")
                value.append(text)

        def end(tag):
            nonlocal leaf, inside, beside, held, size, counted, depth
            if tag == value_tag or tag == text_tag or tag == formula_tag:
                leaf = inside = False
            elif tag == cell_tag:
                held = 0
                raw = value[0] if len(value) == 1 else "".join(value)
                if not raw:
                    if formula and kind != "str":  # a formula may well give an empty text, but this one was never worked out
                        raise Broken("formula_without_result", line)
                    return
                if kind == "s":
                    text = texts[int(raw)]
                elif kind is None or kind == "n":
                    text = _number_cell(raw, styles[int(style)] if style and styles else None, from_1904)
                elif kind == "b":
                    text = "TRUE" if _true(raw.strip()) else "FALSE"
                elif kind == "e":
                    text = raw if raw in ERRORS else "#VALUE!"
                elif kind == "d":  # a date as ISO text; one shown without a time has none
                    shape = styles[int(style)] if style and styles else None
                    text = re.sub(r"T00:00(:00(\.0+)?)?$", "", raw) if shape and shape[0] == "date" and "h" not in shape[1] else raw
                else:  # text of its own
                    text = _unescape(raw)
                if text:
                    if at > len(cells):
                        cells.extend([""] * (at - len(cells)))
                    cells.append(text)
                    size += len(text)
                    if size > MAX_TEXT:
                        raise Broken("table_too_large")
                    if at in covered and text.strip():
                        hidden_columns.add(at)
            elif tag == row_tag:
                size += len(cells)  # blank ones too: they take as long
                book.size += size - counted
                counted = size
                if size > MAX_TEXT or book.size > MAX_BOOK:
                    raise Broken("table_too_large")
                if any(map(str.strip, cells)):
                    if row_hidden:
                        hidden_rows.append(line)
                    self.last = line
                    ready.append((line, cells))
            else:
                depth -= 1
                if _local(tag) == "rPh":
                    beside = False

        with _faults():
            for _ in book.parts.parse(part, start, end, data):
                yield from ready
                ready.clear()


def _number_cell(raw: str, shape, from_1904: bool) -> str:
    if shape is None and raw.isdigit() and len(raw) < 16:
        return raw
    value = float(raw)
    if not math.isfinite(value):
        raise Broken("excel_file")
    if shape is None:
        return number_text(value)
    if shape[0] == "date":
        return _date_text(value, shape[1], shape[2], from_1904)
    if shape[0] == "share":
        return number_text(value * 100) + "%"  # 0.95 shown as 95% must not pass for 0.95 in a column of percentages
    return shape[1] + str(int(value)).zfill(shape[2]) if value >= 0 and value.is_integer() and value < 1e15 else number_text(value)


class _Book:
    def __init__(self, content: bytes):
        self.parts, self.from_1904, self.sheets, self.size = _Parts(content), False, [], 0
        whole = next((part for kind, part in _links(self.parts, "").values() if kind == "officeDocument"), "")
        if not whole.endswith(".xml") or whole not in self.parts.names:
            raise Broken("not_a_workbook")
        links, listed, is_book = _links(self.parts, whole), [], False

        def start(tag, attributes):
            nonlocal is_book
            tag = _local(tag)
            is_book = is_book or tag == "workbook"
            if tag == "workbookPr":
                self.from_1904 = _true(attributes.get("date1904"))
            elif tag == "sheet":
                link = next((value for name, value in attributes.items() if name.endswith(":id")), None)
                listed.append((links.get(link, ("", ""))[0], links.get(link, ("", ""))[1], attributes.get("name", ""), attributes.get("state", "visible") != "visible"))
                if len(listed) > MAX_SHEETS:
                    raise Broken("excel_too_large")
        self.parts.read(whole, start)
        if not is_book:
            raise Broken("not_a_workbook")
        one = {kind: part for kind, part in links.values()}
        self.texts = _texts(self.parts, one["sharedStrings"]) if one.get("sharedStrings") in self.parts.names else []
        self.styles = _styles(self.parts, one["styles"]) if one.get("styles") in self.parts.names else []
        for kind, part, name, hidden in listed:
            if kind == "worksheet":  # a sheet that is only a chart has no cells
                self.sheets.append(Sheet(self, part, name, hidden))


def open_sheet(content: bytes, chosen: str | None = None) -> Sheet | None:
    """The only sheet with something in it, or None when all are empty. With more than one, the one `chosen` by its name:
    none is picked for the person. `sheets`, on the sheet or the fault, then lists the names there are to choose from."""
    found = []
    with _faults():
        for sheet in _Book(content).sheets:
            fault = None
            try:
                first = next(sheet.rows, None)
            except Broken as error:
                if error.code != "formula_without_result":
                    raise
                first, fault = (), error  # something is there: the fault matters only when this sheet is the one read
            if first is not None:
                sheet.rows = chain([first], sheet.rows)
                found.append((sheet, fault))
    if not found:
        return None
    names = [sheet.name for sheet, _ in found] if len(found) > 1 else []
    picked = [one for one in found if one[0].name == chosen] if names else found
    if len(picked) != 1:
        raise Broken("several_sheets", to=", ".join(name[:40] for name in names[:5]) + (", …" if len(names) > 5 else ""), sheets=names)
    (sheet, fault), = picked
    sheet.sheets = names
    if fault:
        fault.sheets, fault.sheet = names, sheet.name
        raise fault
    return sheet
