"""Check the tables a person uploads. Pure functions: no storage, network or cached data.

user_data_layouts reads the files: delimited text, or an Excel workbook (.xlsx). The result is a report of codes and
counts that the page puts into words. Besides a few short example values it lists only
the names detected, for matching to OCEAN's (see user_data_names), and the sites.
"""
from __future__ import annotations

from datetime import datetime, timedelta, timezone
import json
import math
import re
from statistics import median
import unicodedata

from api.user_data_excel import ERRORS as EXCEL_ERRORS
from api.user_data_layouts import (CHOICES, CONTROL_NAME, FALSE, MAX_TEXT, MEASUREMENTS, NINES, NO_READING, NO_VALUE, REQUIRED, TRUE, number as _number, read_detections,
                                   read_profiles, read_samples, reading)

RULES = 12  # raise it when the same files would now give another report, so that saved ones are checked again; 4: Excel files are read, 5: people choose columns, 6: and sheets, 7: and a station or cast made from other columns, 8: a time beside a date at 00:00, results that fit two species, and 9999, 9: times that can't be read, long lists of species, rows without a depth, 10: "1_5" is no number, and more names of a logger's site, 11: columns that are no species, Sea-Bird's names, lines of units, depths just above the surface, days in the offset of the times, and clearer remarks on loggers, 12: species beside their genus, more lineages, rows marked absent, repeated names, and AM and PM beside a date
EXAMPLES = 5
MAX_SAME = 20  # different columns listed for one kind of problem; the rest are counted together
LEVELS = ("error", "warning", "note")
MAX_NAMES = 2000  # above any fish survey; OCEAN itself has about 1,300
# The stored report has a fixed size limit (ck_user_dataset_json), shared by these lists and the answers.
MAX_NAMES_TEXT = 90_000
MAX_SITES_TEXT = 20_000
MAX_PLACES_TEXT = 12_000  # over 500 sites; any after that are only listed, not on the map
FAR_KM = 50  # from the middle of its site: a bay can be wide, but a digit typed wrong moves a sample 100 km
KINDS = {"edna": ("samples", "detections"), "ctd": ("profiles",), "logger": ("temperatures",)}
NUMBERS = ("water_temp_c", "salinity", "volume_ml")
# What the sea can have; anything else is a mark for missing data, such as -999, or a fault. As for CTD casts.
POSSIBLE = {"water_temp_c": (-3, 45), "salinity": (-0.5, 50)}
FIRST_YEAR = 1850  # before any water sample worth comparing: a year below it is mistyped
TIME_ZONES = {"Asia/Tokyo": timedelta(hours=9), "UTC": timedelta(0)}
DATE = re.compile(r"(\d{4})([-/])(\d{1,2})\2(\d{1,2})(?:[T ]+(\d{1,2}):(\d{2})(?::(\d{2})(?:\.\d+)?)?\s*(Z|[+-]\d{2}:?\d{2})?)?", re.I)


class _Report:
    def __init__(self):
        self.problems: dict[tuple, dict] = {}
        self.summary: dict = {}
        self.names: list = []
        self.sites: list = []
        self.columns: dict = {}  # {file: its column names, and which are read as what}
        self.sheets: dict = {}  # {file: the sheets to choose from, and the one read}, for Excel files with several
        self.places: list = []  # [lat, lon] or None for each of `sites`, in the same order

    def add(self, code, file, *, level="error", column=None, row=None, value=None, to=None, count=1):
        if column and (code, file, column) not in self.problems and sum(k[:2] == (code, file) for k in self.problems) >= MAX_SAME:
            column = "…"
        item = self.problems.setdefault((code, file, column), {"code": code, "level": level, "file": file,
            **({"column": column[:60]} if column else {}), **({"to": to} if to else {}), "count": 0, "examples": []})
        item["count"] += count
        if row is not None and len(item["examples"]) < EXAMPLES:
            item["examples"].append({"row": row, **({"value": value[:60]} if value else {})})

    def result(self):
        problems = sorted(self.problems.values(), key=lambda p: (LEVELS.index(p["level"]), p["file"] != "samples"))
        return {"rules": RULES, "ok": not any(p["level"] == "error" for p in problems), "problems": problems, "summary": self.summary,
                "names": self.names, "sites": self.sites, "places": self.places, "columns": self.columns, "sheets": self.sheets}


def _fitting(counts, limit):
    """[[name, count]], most common first, as many as fit in `limit` characters of JSON."""
    kept, size = [], 0
    for item in sorted(([name, count] for name, count in counts), key=lambda n: (-n[1], n[0]))[:MAX_NAMES]:
        size += len(json.dumps(item, ensure_ascii=False)) + 1
        if size > limit:
            break
        kept.append(item)
    return kept


def measured(record, name: str) -> float | None:
    """The temperature or salinity in a sample's row, or None when there is none the sea can have."""
    value, (low, high) = _number(record.get(name, "")), POSSIBLE[name]
    return value if value is not None and low <= value <= high else None


def place(points) -> list | None:
    """The middle of the coordinates written for a site, as for OCEAN's sites."""
    if not points:
        return None
    lats, lons = zip(*points)
    across = max(lons) - min(lons) > 180  # on both sides of the date line
    lon = median(lon % 360 for lon in lons) if across else median(lons)
    return [round(median(lats), 5), round(lon - 360 if lon > 180 else lon, 5)]


def _far(point, middle) -> bool:
    """Whether a sample lies far from the middle of its site, which hides one wrong row on the map."""
    north, east = point[0] - middle[0], ((point[1] - middle[1] + 180) % 360 - 180) * math.cos(math.radians(middle[0]))
    return math.hypot(north, east) * 111.2 > FAR_KM


def western(text: str) -> str:
    """A date and time with 年月日 and 時分, or as 20240601, in the usual order with separators."""
    text = unicodedata.normalize("NFKC", text).strip()
    text = re.sub(r"(\d{1,2})時(\d{1,2})分", lambda m: f"{m[1]}:{int(m[2]):02d}", re.sub(r"(\d{4})年(\d{1,2})月(\d{1,2})日", r"\1/\2/\3 ", text)).strip()
    return re.sub(r"^(\d{4})(\d{2})(\d{2})(?=$|[T ])", r"\1-\2-\3", text)


def parse_time(text: str, zone: str | None):
    """(UTC time, None), or (None, why). A date without a time is read as midday on that day."""
    match = DATE.fullmatch(western(text))
    if match is None:
        return None, "bad_date"
    year, _, month, day, hour, minute, second, offset = match.groups()
    if int(year) < FIRST_YEAR:
        return None, "bad_date"
    try:
        value = datetime(int(year), int(month), int(day), int(hour or 12), int(minute or 0), int(second or 0))
        if offset and offset.upper() != "Z":
            digits = offset[1:].replace(":", "")
            shift = timedelta(hours=int(digits[:2]), minutes=int(digits[2:]))
            if shift > timedelta(hours=14):  # "14:30-15:10" is no time zone but from when to when
                return None, "bad_date"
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


def zone_name(minutes: int) -> str:
    return "UTC" if not minutes else f"UTC{'-' if minutes < 0 else '+'}{abs(minutes) // 60:02d}:{abs(minutes) % 60:02d}"


_OFFSET = re.compile(r":\d{2}(?:\.\d+)?\s*(?:Z|([+-])(\d{2}):?(\d{2}))$", re.I)


def own_zone(text: str) -> int | None:
    """The time zone a time states itself, in minutes ahead of UTC."""
    found = _OFFSET.search(text if text.isascii() else western(text))
    return found and (0 if not found[1] else (int(found[2]) * 60 + int(found[3])) * (-1 if found[1] == "-" else 1))


def _say_own_zones(times, zone, file, report):
    """Point out that times stating their own zone were read in it, where the person chose none."""
    stated = set() if zone in TIME_ZONES else {own for when in times if (own := own_zone(when)) is not None}
    if stated:
        report.add("zone_in_times", file, level="note", to=", ".join(map(zone_name, sorted(stated)[:5])) + (", …" if len(stated) > 5 else ""))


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
        elif value.upper() in EXCEL_ERRORS:
            report.add("excel_error", file, column=name, row=row, value=value)
            good = False
    return good


def _coordinates(record, file, row, report):
    """(lat, lon) when a row gives both and they can be true."""
    lat, lon = record.get("lat", ""), record.get("lon", "")
    if lat.casefold() in NO_VALUE and lon.casefold() in NO_VALUE:
        return None
    a, b = _number(lat), _number(lon)
    if a is None or b is None:
        return report.add("coordinates_not_numbers", file, row=row, value=lat + "; " + lon)
    if not -90 <= a <= 90 or not -180 <= b <= 180 or (a == 0 and b == 0):
        return report.add("bad_coordinates", file, row=row, value=lat + ", " + lon)
    return a, b


def _list_sites(sites, points, lines, file, report):
    """Keep the sites and the middle of each. `sites`: {name: how many samples or casts}; `lines`: the row of each of `points`."""
    for name, spots in points.items():
        middle = place(spots)
        for row, spot in zip(lines[name], spots):
            if _far(spot, middle):
                report.add("far_from_site", file, level="warning", row=row, value=f"{spot[0]:g}, {spot[1]:g}, {name}")
    # Sites with only controls have no rates.
    wanted = [(name, n) for name, n in sites.items() if n]
    report.sites = _fitting(((name, n) for name, n in wanted if not any(ord(c) < 32 for c in name)), MAX_SITES_TEXT)
    if left := len(wanted) - len(report.sites):
        report.add("sites_not_listed", file, level="warning", count=left)
    room = MAX_PLACES_TEXT
    for name, _ in report.sites:
        found = place(points.get(name, []))
        room -= len(json.dumps(found)) + 1
        report.places.append(found if room >= 0 else None)


def _samples(table, zone, report, now):
    known, first, last, sites, controls, placed, points, lines = {}, None, None, {}, 0, 0, {}, {}
    timed, untimed, read = False, [], set()
    for row, record in table:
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
                read.add(when)
                if re.search(r"\d[T ]\s*\d|[:：時]", when):
                    timed = True
                else:
                    untimed.append((row, when))
        if spot := _coordinates(record, file, row, report):
            placed += 1
            if record.get("is_control", "").lower() not in TRUE:
                points.setdefault(record.get("site"), []).append(spot)
                lines.setdefault(record.get("site"), []).append(row)
        for name in NUMBERS:
            if (text := record.get(name, "")).casefold() in NO_VALUE:
                continue
            if _number(text) is None:
                report.add("bad_number", file, column=name, row=row, value=text)
            elif name in POSSIBLE and measured(record, name) is None:
                report.add("impossible_value", file, level="warning", column=name, row=row, value=text)
        flag = record.get("is_control", "").lower()
        if flag not in TRUE | FALSE:
            report.add("bad_flag", file, column="is_control", row=row, value=flag)
        elif flag in TRUE:
            controls += 1
            if identifier:
                known[identifier] = True
        elif CONTROL_NAME.search(identifier) or CONTROL_NAME.search(record.get("site", "")):
            # Only a warning: the person knows whether it is a blank.
            report.add("maybe_control", file, level="warning", row=row, value=identifier)
        if good:
            sites[record["site"]] = sites.get(record["site"], 0) + (flag not in TRUE)
    _say_own_zones(read, zone, "samples", report)
    for row, when in untimed if timed else []:
        report.add("read_as_midday", "samples", level="note", row=row, value=when)
    report.summary.update(samples=len(known), sites=len(sites), controls=controls, with_coordinates=placed,
        first=first.date().isoformat() if first else None, last=last.date().isoformat() if last else None)
    _list_sites(sites, points, lines, "samples", report)
    return known


def _detections(table, samples, report):
    seen, taxa, with_fish, reads_total = set(), {}, set(), 0
    for row, record in table:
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
    report.summary.update(detections=sum(map(len, taxa.values())), taxa=len(taxa), reads=reads_total)
    report.names = _fitting(((name, len(found)) for name, found in taxa.items()), MAX_NAMES_TEXT)
    if samples:
        water = {name for name, control in samples.items() if not control}
        empty = len(water - with_fish)
        report.summary["samples_without_detections"] = empty
        if water and not empty:
            # They are the denominator of every rate, and are easy to leave out of an export.
            report.add("no_empty_samples", "samples", level="warning")


def written_day(time: datetime, zone: str | None, when: str) -> str:
    """The day of a cast in the time zone the person chose or else the one its time states, so that a morning cast in Japan keeps its date. `when`: the time as written."""
    return (time + (TIME_ZONES[zone] if zone in TIME_ZONES else timedelta(minutes=own_zone(when) or 0))).date().isoformat()


CLOSE = timedelta(minutes=30)  # between the last reading before midnight and the first after it, of what may be one cast


def _over_midnight(casts, report):
    """Point out casts made from station and day that may be one cast that passed midnight."""
    stations: dict[str, list] = {}
    for name, cast in casts.items():
        if cast["first"]:
            stations.setdefault(cast["station"], []).append((cast["first"], cast["last"], name, cast["row"]))
    for found in stations.values():
        found.sort()
        for (_, end, before, _), (start, _, after, row) in zip(found, found[1:]):
            if timedelta(0) <= start - end <= CLOSE:
                report.add("cast_over_midnight", "profiles", level="warning", row=row, value=f"{before}, {after}")


def _profiles(table, stated, zone, units, report, now):
    file, casts, stations, points, lines, times, days = "profiles", {}, {}, {}, {}, {}, set()
    measured = {name: stated[name][1] if stated[name][1] is not None else units.get(name) for name in MEASUREMENTS if name in stated}
    counts, impossible, marks, deepest = dict.fromkeys(measured, 0), dict.fromkeys(measured, 0), dict.fromkeys(measured, 0), None
    for name, unit in measured.items():
        if unit not in MEASUREMENTS[name]:
            measured[name] = None
            report.add("needs_unit", file, column=stated[name][0], to=name)
    for row, record in table:
        good = _required(report, file, row, record)
        cast, station, when = record["cast_id"], record["station"], record["date"]
        if when and when not in times:
            times[when] = parse_time(when, zone)
            if times[when][0] and times[when][0] <= now + timedelta(days=1):
                days.add(written_day(times[when][0], zone, when))
        time, why = times.get(when, (None, None))
        if why:
            report.add(why, file, column="date", row=row, value=when)
        elif time and time > now + timedelta(days=1):
            report.add("future_date", file, column="date", row=row, value=when)
            time = None
        depth = _number(record["depth_m"]) if record["depth_m"] else None
        if record["depth_m"] and depth is None:
            report.add("bad_number", file, column="depth_m", row=row, value=record["depth_m"])
        elif depth is not None and depth < 0:
            report.add("negative_depth", file, column="depth_m", row=row, value=record["depth_m"])
        elif depth is not None and (depth > MEASUREMENTS["depth_m"]["m"][2] or NINES.fullmatch(record["depth_m"])):
            report.add("too_deep", file, column="depth_m", row=row, value=record["depth_m"])
        elif depth is not None:
            counts["depth_m"] += 1
            deepest = max(deepest or 0, depth)
        for name, unit in measured.items():
            text = record.get(name, "")
            if name == "depth_m" or text.casefold() in NO_VALUE:
                continue
            value = _number(text)
            if value is None:
                report.add("bad_number", file, column=stated[name][0], row=row, value=text)
                continue
            counts[name] += 1
            if value == 999 and (name == "turbidity" or unit == "RFU"):
                report.add("maybe_no_value", file, level="warning", column=stated[name][0], row=row, value=text)
            if unit is not None and reading(text, name, unit) is None:
                impossible[name] += 1
                marks[name] += bool(NO_READING.fullmatch(text))
                report.add("impossible_value", file, level="warning", column=stated[name][0], row=row, value=text)
        spot = _coordinates(record, file, row, report)
        if not cast or not station:
            continue
        known = casts.setdefault(cast, {"station": station, "first": time, "last": time, "depths": set(), "placed": False, "row": row})
        if known["station"] != station:
            report.add("cast_two_stations", file, column="cast_id", row=row, value=f"{cast}: {known['station']}, {station}")
        if time:
            known["first"], known["last"] = min(known["first"] or time, time), max(known["last"] or time, time)
            # A cast may pass midnight, but takes less than a day; a date without a time is midday.
            if known["last"] - known["first"] >= timedelta(days=1):
                report.add("cast_two_dates", file, column="cast_id", row=row, value=f"{cast}: {when}")
        if depth is not None:
            depth = _number(record.get("depth_written", "")) or depth  # two depths read as 0 are not one repeated
            if depth in known["depths"]:
                report.add("duplicate_depth", file, level="warning", row=row, value=f"{cast}: {record['depth_m']}")
            known["depths"].add(depth)
        if spot and (not known["placed"] or known["placed"] != spot):
            known["placed"] = spot
            points.setdefault(station, []).append(spot)
            lines.setdefault(station, []).append(row)
        if good:
            stations.setdefault(station, set()).add(cast)
    for name, count in impossible.items():
        if (count - marks[name]) * 2 > counts[name] - marks[name]:  # not a few faults: the unit, or the column, must be another
            report.add("unit_does_not_fit", file, column=stated[name][0], to=measured[name], count=count)
    for name, count in counts.items():
        if not count and name != "depth_m":
            report.add("empty_column", file, level="warning", column=stated[name][0])
    _say_own_zones([when for when, (time, _) in times.items() if time], zone, file, report)
    if any(code == "made_column" and column == "cast_id" for code, _, column in report.problems):
        _over_midnight(casts, report)
    report.summary.update(casts=len(casts), stations=len({cast["station"] for cast in casts.values()}), depths=len(table), max_depth=deepest,
        with_coordinates=sum(bool(cast["placed"]) for cast in casts.values()), first=min(days, default=None), last=max(days, default=None),
        measurements=[{"name": name, "column": stated[name][0][:60], "unit": unit, "values": counts[name], "stated": stated[name][1] is not None,
                       **({} if stated[name][1] is not None else {"options": list(MEASUREMENTS[name])})}
                      for name, unit in measured.items()])
    _list_sites({station: len(ids) for station, ids in stations.items()}, points, lines, file, report)


def check(kind: str, files: dict[str, bytes], zone: str | None = None, units: dict[str, str] | None = None, *, now: datetime | None = None) -> dict:
    """Check every file of a dataset together. `ok` is false while anything must be fixed or is missing.

    `units`: what the person chose for measured columns whose name states no unit. The columns they chose come with the files, as CHOICES.
    """
    choices = files.get(CHOICES, {})
    if kind not in KINDS:
        raise ValueError("Unknown dataset type")
    report = _Report()
    for file in KINDS[kind]:
        if file not in files:
            report.add("missing_file", file)
    now = now or datetime.now(timezone.utc)
    if kind == "ctd":
        if "profiles" in files and (read := read_profiles(files["profiles"], report, choices.get("profiles"))):
            _profiles(*read, zone, units or {}, report, now)
        return report.result()
    if kind == "logger":
        from api.user_data_loggers import check_loggers  # it imports this module
        if "temperatures" in files:
            check_loggers(files, zone, units, report, now)
        return report.result()
    table = read_samples(files["samples"], report, choices.get("samples")) if "samples" in files else None
    samples = _samples(table, zone, report, now) if table else None
    found = read_detections(files["detections"], set(samples) if samples else None, report, choices.get("detections")) if "detections" in files else None
    if found:
        records, covered = found
        _detections(records, samples, report)
        # A table with a column for each sample says nothing about a sample it has no column for.
        for row, record in table or [] if covered is not None else []:
            identifier = record["sample_id"]
            if samples and identifier and not samples[identifier] and identifier not in covered:
                report.add("sample_not_covered", "samples", level="warning", row=row, value=identifier)
    return report.result()
