"""Small Excel workbooks for tests, written as Excel writes them: shared strings, numbered styles, dates as numbers. Invented data only."""
import csv
from datetime import date, datetime
import io
import re
from xml.sax.saxutils import escape, quoteattr
import zipfile

MAIN = 'xmlns="http://schemas.openxmlformats.org/spreadsheetml/2006/main" xmlns:r="http://schemas.openxmlformats.org/officeDocument/2006/relationships"'
REL = "http://schemas.openxmlformats.org/officeDocument/2006/relationships/"
DAY, DAY_TIME, HEAD = "yyyy/m/d", "yyyy/m/d h:mm", '<?xml version="1.0" encoding="UTF-8" standalone="yes"?>\n'


class Xml(str):
    """The inside of a cell as written in the file: attributes, then a bar, then what it holds."""


class Shown:
    """A number with a number format: a code, or the number of a format built into Excel."""

    def __init__(self, value, code):
        self.value, self.code = value, code


def letters(at):
    return (letters(at // 26 - 1) if at >= 26 else "") + chr(65 + at % 26)


def serial(value, from_1904=False):
    """The number Excel stores for a date."""
    whole = value if isinstance(value, datetime) else datetime(value.year, value.month, value.day)
    past = whole - (datetime(1904, 1, 1) if from_1904 else datetime(1899, 12, 30))
    return past.days + past.seconds / 86400


def sheet(rows, *, hidden_rows=(), columns="", after="", first=1, cell=None):
    body = "".join(f'<row r="{n}"{" hidden=" + chr(34) + "1" + chr(34) if n in hidden_rows else ""}>'
                   + "".join(cell(value, f"{letters(at)}{n}") for at, value in enumerate(row) if value is not None) + "</row>"
                   for n, row in enumerate(rows, first) if row)
    return f"{HEAD}<worksheet {MAIN}>{columns}<sheetData>{body}</sheetData>{after}</worksheet>"


def workbook(*sheets, from_1904=False, extra=None, replace=None):
    """`sheets`: rows, or {"rows", "name", "state", and what `sheet` takes}."""
    strings, formats = {}, {}

    def cell(value, place):
        if isinstance(value, Xml):
            attributes, inside = value.split("|", 1)
            return f'<c r="{place}" {attributes}>{inside}</c>'
        if isinstance(value, bool):
            return f'<c r="{place}" t="b"><v>{value:d}</v></c>'
        if isinstance(value, date):
            value = Shown(serial(value, from_1904), DAY_TIME if isinstance(value, datetime) else DAY)
        if isinstance(value, Shown):
            return f'<c r="{place}" s="{formats.setdefault(value.code, len(formats) + 1)}"><v>{value.value!r}</v></c>'
        if isinstance(value, (int, float)):
            return f'<c r="{place}"><v>{value!r}</v></c>'
        return f'<c r="{place}" t="s"><v>{strings.setdefault(value, len(strings))}</v></c>'

    sheets = [one if isinstance(one, dict) else {"rows": one} for one in sheets]
    parts = {}
    for n, one in enumerate(sheets, 1):
        parts[f"xl/worksheets/sheet{n}.xml"] = sheet(cell=cell, **{k: v for k, v in one.items() if k not in ("name", "state")})
    listed = "".join(f'<sheet name={quoteattr(one.get("name", f"Sheet{n}"))} sheetId="{n}" state="{one.get("state", "visible")}" r:id="rId{n}"/>' for n, one in enumerate(sheets, 1))
    links = "".join(f'<Relationship Id="rId{n}" Type="{REL}worksheet" Target="worksheets/sheet{n}.xml"/>' for n in range(1, len(sheets) + 1))
    own = {code: 164 + n for n, code in enumerate(formats) if isinstance(code, str)}
    package = "http://schemas.openxmlformats.org/package/2006/relationships"
    parts |= {
        "[Content_Types].xml": HEAD + '<Types xmlns="http://schemas.openxmlformats.org/package/2006/content-types"/>',
        "_rels/.rels": f'{HEAD}<Relationships xmlns="{package}"><Relationship Id="rId1" Type="{REL}officeDocument" Target="xl/workbook.xml"/></Relationships>',
        "xl/workbook.xml": f'{HEAD}<workbook {MAIN}><workbookPr{" date1904=" + chr(34) + "1" + chr(34) if from_1904 else ""}/><sheets>{listed}</sheets></workbook>',
        "xl/_rels/workbook.xml.rels": f'{HEAD}<Relationships xmlns="{package}">{links}<Relationship Id="rId998" Type="{REL}styles" Target="styles.xml"/>'
                                      f'<Relationship Id="rId999" Type="{REL}sharedStrings" Target="/xl/sharedStrings.xml"/></Relationships>',
        "xl/styles.xml": f"{HEAD}<styleSheet {MAIN}><numFmts>" + "".join(f'<numFmt numFmtId="{n}" formatCode={quoteattr(code)}/>' for code, n in own.items())
                         + '</numFmts><cellStyleXfs><xf numFmtId="14"/></cellStyleXfs><cellXfs><xf numFmtId="0"/>' + "".join(f'<xf numFmtId="{own.get(code, code)}"/>' for code in formats) + "</cellXfs></styleSheet>",
        "xl/sharedStrings.xml": f"{HEAD}<sst {MAIN}>" + "".join(f'<si><t xml:space="preserve">{escape(text)}</t></si>' for text in strings) + "</sst>",
        **(extra or {})}
    for name, (old, new) in (replace or {}).items():
        assert old in parts[name]
        parts[name] = parts[name].replace(old, new)
    return zipped(parts)


def zipped(parts):
    out = io.BytesIO()
    with zipfile.ZipFile(out, "w", zipfile.ZIP_DEFLATED) as file:
        for name, text in parts.items():
            # A fixed date: with the time of writing, the same table made twice can differ.
            file.writestr(zipfile.ZipInfo(name), text, zipfile.ZIP_DEFLATED)
    return out.getvalue()


def typed(text):
    """A cell of a CSV file as Excel keeps it once typed in: a number, a real date, or text."""
    if not text:
        return None
    if re.fullmatch(r"-?(0|[1-9]\d{0,14})", text):
        return int(text)
    if re.fullmatch(r"-?\d+\.\d+", text):
        return float(text)
    for shape in ("%Y-%m-%d %H:%M", "%Y-%m-%d"):
        try:
            when = datetime.strptime(text, shape)
        except ValueError:
            continue
        return when if "H" in shape else when.date()
    return text


def rows_of(content, delimiter=","):
    text = content.decode("utf-8-sig") if isinstance(content, bytes) else content
    return [[typed(cell) for cell in row] for row in csv.reader(io.StringIO(text), delimiter=delimiter)]


def as_excel(content, delimiter=",", **options):
    """The table of a CSV file as a workbook."""
    return workbook(rows_of(content, delimiter), **options)
