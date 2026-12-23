"""Read and check the tables a person uploads. Pure functions: no storage, network or cached data.

A file is only ever read as delimited text. The result is a report of codes and
counts that the page puts into words. Besides a few short example values it lists only
the names detected, for matching to OCEAN's (see user_data_names), and the sites.
"""
from __future__ import annotations

import csv
from datetime import datetime, timedelta, timezone
import io
import json
import math
import re

MAX_ROWS = 300_000
MAX_COLUMNS = 60
MAX_TEXT = 300
EXAMPLES = 5
MAX_NAMES = 2000  # above any fish survey; OCEAN itself has about 1,300
# The stored report has a fixed size limit (ck_user_dataset_json), shared by these lists and the answers.
MAX_NAMES_TEXT = 90_000
MAX_SITES_TEXT = 20_000
KINDS = {"edna": ("samples", "detections")}
REQUIRED = {"samples": ("sample_id", "site", "collected_at"), "detections": ("sample_id", "taxon", "reads")}
KNOWN = {
    "samples": {"sample_id", "site", "collected_at", "lat", "lon", "water_temp_c", "salinity", "volume_ml",
                "device", "is_control", "project"},
    "detections": {"sample_id", "taxon", "reads"},
}
NUMBERS = ("water_temp_c", "salinity", "volume_ml")
TIME_ZONES = {"Asia/Tokyo": timedelta(hours=9), "UTC": timedelta(0)}
TRUE, FALSE = {"true", "yes", "1", "y"}, {"", "false", "no", "0", "n"}
DATE = re.compile(r"(\d{4})([-/])(\d{1,2})\2(\d{1,2})(?:[T ]+(\d{1,2}):(\d{2})(?::(\d{2})(?:\.\d+)?)?\s*(Z|[+-]\d{2}:?\d{2})?)?", re.I)


class _Report:
    def __init__(self):
        self.problems: dict[tuple, dict] = {}
        self.summary: dict = {}
        self.names: list = []
        self.sites: list = []

    def add(self, code, file, *, level="error", column=None, row=None, value=None):
        item = self.problems.setdefault((code, file, column), {"code": code, "level": level, "file": file,
            **({"column": column[:60]} if column else {}), "count": 0, "examples": []})
        item["count"] += 1
        if row is not None and len(item["examples"]) < EXAMPLES:
            item["examples"].append({"row": row, **({"value": value[:60]} if value else {})})

    def result(self):
        problems = sorted(self.problems.values(), key=lambda p: (p["level"] != "error", p["file"] != "samples"))
        return {"ok": not any(p["level"] == "error" for p in problems), "problems": problems, "summary": self.summary,
                "names": self.names, "sites": self.sites}


def _table(content: bytes, file: str, report: _Report):
    """Header and rows as [(row number in the file, {column: text})], or None with the reason reported."""
    if content[:4] == b"PK\x03\x04" or content[:4] == b"\xd0\xcf\x11\xe0":
        return report.add("excel_file", file)
    text = None
    for encoding in ("utf-8-sig", "cp932"):
        try:
            text = content.decode(encoding)
            break
        except UnicodeDecodeError:
            continue
    if text is None or "\x00" in text:
        return report.add("unreadable", file)
    first = text.lstrip("\r\n").split("\n", 1)[0]
    reader = csv.reader(io.StringIO(text, newline=""), delimiter="\t" if "\t" in first else ",")
    header, rows = None, []
    try:
        for cells in reader:
            if not any(cell.strip() for cell in cells):
                continue
            if header is None:
                header = [cell.strip().lower() for cell in cells]
                while header and not header[-1]:
                    header.pop()
                if len(header) > MAX_COLUMNS:
                    return report.add("too_many_columns", file)
                for name in {n for n in header if n and header.count(n) > 1}:
                    report.add("duplicate_column", file, column=name)
                continue
            if len(rows) >= MAX_ROWS:
                return report.add("too_many_rows", file)
            if any(cell.strip() for cell in cells[len(header):]):
                report.add("extra_cells", file, row=reader.line_num)
            rows.append((reader.line_num, {name: cell.strip() for name, cell in zip(header, cells)}))
    except csv.Error:
        return report.add("unreadable", file)
    if not rows:
        return report.add("no_rows", file)
    missing = [name for name in REQUIRED[file] if name not in header]
    for name in missing:
        report.add("missing_column", file, column=name)
    for name in header:
        if name and name not in KNOWN[file]:
            report.add("ignored_column", file, level="warning", column=name)
    return None if missing or len(set(header)) != len(header) else (header, rows)


def _fitting(counts, limit):
    """[[name, count]], most common first, as many as fit in `limit` characters of JSON."""
    kept, size = [], 0
    for item in sorted(([name, count] for name, count in counts), key=lambda n: (-n[1], n[0]))[:MAX_NAMES]:
        size += len(json.dumps(item, ensure_ascii=False)) + 1
        if size > limit:
            break
        kept.append(item)
    return kept


def _number(text):
    try:
        value = float(text)
    except ValueError:
        return None
    return value if math.isfinite(value) else None


def parse_time(text: str, zone: str | None):
    """(UTC time, None), or (None, why). A date without a time is read as midday on that day."""
    match = DATE.fullmatch(text)
    if match is None:
        return None, "bad_date"
    year, _, month, day, hour, minute, second, offset = match.groups()
    try:
        value = datetime(int(year), int(month), int(day), int(hour or 12), int(minute or 0), int(second or 0))
        if offset and offset.upper() != "Z":
            digits = offset[1:].replace(":", "")
            shift = timedelta(hours=int(digits[:2]), minutes=int(digits[2:]))
            shift = -shift if offset[0] == "-" else shift
        elif offset:
            shift = timedelta(0)
        elif zone in TIME_ZONES:
            shift = TIME_ZONES[zone]
        elif hour is None:
            shift = timedelta(0)
        else:
            return None, "needs_time_zone"
        return (value - shift).replace(tzinfo=timezone.utc), None
    except (ValueError, OverflowError):
        return None, "bad_date"


def _required(report, file, row, record):
    good = True
    for name in REQUIRED[file]:
        value = record.get(name, "")
        if not value:
            report.add("empty_value", file, column=name, row=row)
            good = False
        elif len(value) > MAX_TEXT:
            report.add("too_long", file, column=name, row=row)
            good = False
    return good


def _samples(table, zone, report, now):
    known, first, last, sites, controls, placed = {}, None, None, {}, 0, 0
    for row, record in table[1]:
        file, identifier = "samples", record.get("sample_id", "")
        good = _required(report, file, row, record)
        if identifier:
            if identifier in known:
                report.add("duplicate_sample", file, column="sample_id", row=row, value=identifier)
            known[identifier] = False
        when = record.get("collected_at", "")
        if when:
            time, why = parse_time(when, zone)
            if why:
                report.add(why, file, column="collected_at", row=row, value=when)
            elif time > now + timedelta(days=1):
                report.add("future_date", file, column="collected_at", row=row, value=when)
            else:
                first, last = min(first or time, time), max(last or time, time)
        lat, lon = record.get("lat", ""), record.get("lon", "")
        if lat or lon:
            a, b = _number(lat), _number(lon)
            if a is None or b is None or not -90 <= a <= 90 or not -180 <= b <= 180 or (a == 0 and b == 0):
                report.add("bad_coordinates", file, row=row, value=lat + ", " + lon)
            else:
                placed += 1
        for name in NUMBERS:
            if record.get(name) and _number(record[name]) is None:
                report.add("bad_number", file, column=name, row=row, value=record[name])
        flag = record.get("is_control", "").lower()
        if flag not in TRUE | FALSE:
            report.add("bad_flag", file, column="is_control", row=row, value=flag)
        elif flag in TRUE:
            controls += 1
            if identifier:
                known[identifier] = True
        if good:
            sites[record["site"]] = sites.get(record["site"], 0) + (flag not in TRUE)
    report.summary.update(samples=len(known), sites=len(sites), controls=controls, with_coordinates=placed,
        first=first.date().isoformat() if first else None, last=last.date().isoformat() if last else None)
    # A site name with line breaks can't be part of an address; sites with only controls have no rates.
    report.sites = _fitting(((name, n) for name, n in sites.items() if n and not any(ord(c) < 32 for c in name)), MAX_SITES_TEXT)
    return known


def _detections(table, samples, report):
    seen, taxa, with_fish, reads_total = set(), {}, set(), 0
    for row, record in table[1]:
        file = "detections"
        if not _required(report, file, row, record):
            continue
        identifier, taxon, reads = record["sample_id"], record["taxon"], _number(record["reads"])
        if samples is not None and identifier not in samples:
            report.add("unknown_sample", file, column="sample_id", row=row, value=identifier)
        if reads is None or reads < 0 or reads != int(reads):
            report.add("bad_reads", file, column="reads", row=row, value=record["reads"])
            continue
        if (identifier, taxon) in seen:
            report.add("duplicate_detection", file, row=row, value=identifier + ", " + taxon)
        seen.add((identifier, taxon))
        if reads > 0:
            taxa.setdefault(taxon, set()).add(identifier)
            with_fish.add(identifier)
            reads_total += int(reads)
    report.summary.update(detections=len(seen), taxa=len(taxa), reads=reads_total)
    report.names = _fitting(((name, len(found)) for name, found in taxa.items()), MAX_NAMES_TEXT)
    if samples:
        water = {name for name, control in samples.items() if not control}
        empty = len(water - with_fish)
        report.summary["samples_without_detections"] = empty
        if water and not empty:
            # They are the denominator of every rate, and are easy to leave out of an export.
            report.add("no_empty_samples", "samples", level="warning")


def check(kind: str, files: dict[str, bytes], zone: str | None = None, *, now: datetime | None = None) -> dict:
    """Check every file of a dataset together. `ok` is false while anything must be fixed or is missing."""
    if kind not in KINDS:
        raise ValueError("Unknown dataset type")
    report = _Report()
    tables = {}
    for file in KINDS[kind]:
        if file in files:
            tables[file] = _table(files[file], file, report)
        else:
            report.add("missing_file", file)
    samples = None
    if tables.get("samples"):
        samples = _samples(tables["samples"], zone, report, now or datetime.now(timezone.utc))
    if tables.get("detections"):
        _detections(tables["detections"], samples, report)
    return report.result()
