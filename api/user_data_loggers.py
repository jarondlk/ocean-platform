"""Temperature loggers: sensors left in the sea that record every few minutes or hours. Pure: no storage, network or cached data.

One table with a site, a time and a temperature in every row, for one logger or many. Read as well: what Onset's
HOBOware exports (a title, a row number, "Date Time, GMT+09:00", "Temp, °C (LGR S/N: …)" and columns of events).

What the file doesn't say is asked for: the time zone, the unit and the site. Two things are worked out and always
pointed out: °F stated in the column's name is converted, and the order of dates such as 06/01/24 is the only one
in which the days of the file exist and follow each other. Nothing is removed from the file or filled in; values the
sea can't have are left out, as the check says.
"""
from __future__ import annotations

import csv
from dataclasses import dataclass
from datetime import date, datetime, timedelta
import math
import re
import unicodedata

import numpy as np

from api.user_data_checks import EXAMPLES, FIRST_YEAR, TIME_ZONES, _coordinates, _list_sites, _number, _Report, place, western
from api.user_data_excel import ERRORS as EXCEL_ERRORS
from api.user_data_layouts import (CHOICES, MAX_COLUMNS, MAX_NAME, MAX_ROWS, MAX_TEXT, MEASURED_AS, MEASUREMENTS, NO_READING, NO_VALUE, _MIDNIGHT, _bare, _cell, _chosen, _columns,
                                   _explain, _measured, _offer, _open, _plain, _stopped, _usable)

FILE = "temperatures"
MAX_LOGGERS = 200  # in one dataset; more means that another column was taken for the site or the logger
MAX_DEPTHS = 10  # at one site, up to which depths tell loggers without a name apart; more is a depth that was measured
MAX_DAYS = 4000  # sent for one chart, about 11 years
LOW, HIGH = MEASUREMENTS["temperature"]["°C"][1:]
FAHRENHEIT = {"f", "degf", "fahrenheit", "華氏"}
GAP_STEPS, GAP_LEAST = 3, 6 * 3600  # a gap is longer than both: intervals of the logger, and seconds
EDGE = 3 * 86400  # seconds from the start and the end in which a jump suggests a logger out of the water
JUMP, JUMP_TIMES = 3.0, 5  # °C, and times the largest usual change between two readings: a jump is more than both
NONE = 10**6  # minutes: no time zone stated
DAY = 86400

_ZONE = re.compile(r"\b(?:GMT|UTC)\s*(?:([+\-−])\s*(\d{1,2})(?::?(\d{2}))?)?(?![A-Za-z\d])|\bJST\b|日本時間", re.I)
_WHEN = re.compile(r"(\d{1,4})([-/.])(\d{1,2})\2(\d{1,4})(?:[T ] *(\d{1,2}):(\d{2})(?::(\d{2})(?:[.,]\d+)?)? ?([AP]M)? ?(Z|[+-]\d{2}:?\d{2})?)?", re.I)
_EXCEL_DAY = re.compile(r"^(?:1899-12-3[01]|1900-01-0[01])[T ]\s*(?=\d)")  # before a cell that holds only a time, once saved as text
_SERIAL = re.compile(r"LGR\s*S/N:\s*([^\s,;)]+)", re.I)
_EVENTS = {"couplerattached", "couplerdetached", "hostconnected", "stopped", "started", "endoffile", "buttondown", "buttonup", "badbattery", "goodbattery", "newinterval", "event", "eventtype"}
ORDERS = {"month/day/year": (2, 0, 1), "day/month/year": (2, 1, 0), "year/month/day": (0, 1, 2)}


@dataclass
class Logger:
    """One logger's readings that can be used, in the order of time."""
    site: str
    logger: str
    depths: list  # the shallowest and the deepest, or [] where none is given
    spot: list | None  # [lat, lon]
    times: np.ndarray  # seconds, UTC
    values: np.ndarray  # °C
    rows: np.ndarray

    @property
    def interval(self) -> int | None:
        """The usual time between two readings, in seconds."""
        steps = np.diff(self.times)
        steps = steps[steps > 0]
        return int(np.median(steps)) if len(steps) else None

    def daily(self, minutes: int) -> dict[str, list]:
        """Each day with a reading, counted `minutes` ahead of UTC: how many, their mean, and the lowest and highest."""
        days = (self.times + minutes * 60) // DAY
        found, first = np.unique(days, return_index=True)
        n = np.diff([*first, len(days)])
        return {"date": [_iso_day(d) for d in found], "readings": n.tolist(), "mean": (np.add.reduceat(self.values, first) / n).round(3).tolist(),
                "min": np.minimum.reduceat(self.values, first).round(3).tolist(), "max": np.maximum.reduceat(self.values, first).round(3).tolist()}


def _iso_day(days: int) -> str:
    return (date(1970, 1, 1) + timedelta(days=int(days))).isoformat()


def _iso_time(seconds: int, minutes: int) -> str:
    return (datetime(1970, 1, 1) + timedelta(seconds=int(seconds) + minutes * 60)).strftime("%Y-%m-%d %H:%M")


def zone_name(minutes: int) -> str:
    return "UTC" if not minutes else f"UTC{'-' if minutes < 0 else '+'}{abs(minutes) // 60:02d}:{abs(minutes) % 60:02d}"


def _zone_in(name: str) -> tuple[str, int | None]:
    """A column's name without the time zone it states, and that zone in minutes ahead of UTC."""
    text = unicodedata.normalize("NFKC", name[:MAX_NAME])
    found = _ZONE.search(text)
    if not found:
        return name, None
    minutes = 0
    if found[2]:
        minutes = (int(found[2]) * 60 + int(found[3] or 0)) * (1 if found[1] == "+" else -1)
    elif not re.match("GMT|UTC", found[0], re.I):
        minutes = 540
    return (text[:found.start()].rstrip(" ,;([-"), minutes) if abs(minutes) <= 14 * 60 else (name, None)


def _temperature_in(name: str):
    """(how usual the name is, "°C", "°F", "?" for another unit, or None where the name states none), or None if it is no temperature."""
    if len(name) > MAX_NAME:
        return None
    text = _bare(re.sub(r"\([^()]*S/N[^()]*\)", "", unicodedata.normalize("NFKC", name), flags=re.I))
    for order, usual in enumerate(MEASURED_AS["temperature"]):
        if text == usual:
            return order, None
        if text.startswith(usual):
            unit = text[len(usual):]
            for known, spellings in (("°C", MEASUREMENTS["temperature"]["°C"][0]), ("°F", FAHRENHEIT)):
                if unit in spellings:
                    return order, known
            if unit in ("k", "kelvin"):
                return order, "?"
    return None


def _order(days: list[tuple], report, column, line, text) -> tuple | None:
    """How to read dates such as 06/01/24, from the different ones in the order of the file. None, and reported, when it isn't clear."""
    read = {name: [_ordinal(day, order) for day in days] for name, order in ORDERS.items()}
    most = max(sum(d is not None for d in found) for found in read.values())
    if not most:
        return ORDERS["year/month/day"]  # no order gives a date: each row is pointed out
    able = [name for name, found in read.items() if sum(d is not None for d in found) == most]
    if len(able) > 1:
        # A logger records day after day: read in a wrong order, the days jump by months or years.
        follow = [name for name in able if (steps := [abs(b - a) for a, b in zip(read[name], read[name][1:]) if a is not None and b is not None]) and steps.count(1) * 2 >= len(steps)]
        able = follow if len(follow) == 1 else able
    if len(able) > 1:
        report.add("date_order", FILE, column=column, row=line, value=text)
        return None
    report.add("dates_read_as", FILE, level="note", column=column, to=able[0], count=len(days), row=line, value=text)
    return ORDERS[able[0]]


def _ordinal(day: tuple, order: tuple) -> int | None:
    """Days since 1970, or None when there is no such date."""
    year, month, number = (day[at] for at in order)
    if len(day[order[1]]) > 2 or len(day[order[2]]) > 2 or len(year) not in (2, 4):
        return None
    year = int(year) + (2000 if len(year) == 2 else 0)
    try:
        return (date(year, int(month), int(number)) - date(1970, 1, 1)).days if year >= FIRST_YEAR else None
    except ValueError:
        return None


def _many(report, code, rows, values, **more):
    """Report many rows at once: a few as examples, the rest only counted."""
    for row, value in zip(rows[:EXAMPLES], values):
        report.add(code, FILE, row=int(row), value=value, **more)
    if len(rows) > EXAMPLES:
        report.add(code, FILE, count=len(rows) - EXAMPLES, **more)


def _find_columns(header, report, chosen):
    """({template column: position}, the time zone the name of the time's column states, the temperature's unit)."""
    plain = [_zone_in(name)[0] for name in header]
    columns = _columns(plain, FILE, report, chosen)
    taken = set(columns.values())
    if "temperature" not in chosen:
        found = [(match[1] is None, match[0], at, match[1]) for at, name in enumerate(header) if at not in taken and (match := _temperature_in(name))]
        for *_, at, unit in found:
            if unit == "?":
                report.add("unknown_unit", FILE, level="warning", column=header[at])
        if found := [match for match in found if match[3] != "?"]:
            columns["temperature"] = min(found)[2]
    if "depth_m" not in chosen:
        at = next((at for at, name in enumerate(header) if at not in {*taken, columns.get("temperature")} and (match := _measured(name)) and match[0] == "depth_m" and match[2] == "m"), None)
        if at is not None:
            columns["depth_m"] = at
    zones = [_zone_in(header[columns[name]])[1] for name in ("clock", "time") if name in columns]
    match = _temperature_in(header[columns["temperature"]]) if "temperature" in columns else None
    return columns, next((zone for zone in zones if zone is not None), None), match[1] if match and match[1] != "?" else None


def read(files: dict, zone: str | None, units: dict | None, report=None) -> tuple[list[Logger], dict] | None:
    """(the loggers, what is known of the file), or None. Everything pointed out goes to `report`."""
    report = report or _Report()
    choices = files.get(CHOICES, {}).get(FILE)
    opened = _open(files[FILE], FILE, report, choices)
    if opened is None:
        return None
    header, rows = opened
    columns, stated, unit = _find_columns(header, report, _chosen(header, FILE, report, choices))
    _offer(header, columns, FILE, report)
    written = " ".join(((choices or {}).get("site") or "").removeprefix("=").split()) if ((choices or {}).get("site") or "").startswith("=") else ""
    if FILE in report.columns:
        report.columns[FILE]["made"] = {"field": "site", "value": "=" + written if written else "", "example": None}
        if written:
            report.columns[FILE]["read"]["site"] = "=" + written
    missing = [name for name in ("site", "time", "temperature") if name not in columns and not (name == "site" and written)]
    good = _usable(header, columns, FILE, report)
    for name in missing:
        report.add("missing_column", FILE, column=name)
    events = {at for at, name in enumerate(header) if _bare(re.sub(r"\(.*$", "", name[:MAX_NAME])) in _EVENTS} - set(columns.values())
    if len(header) <= MAX_COLUMNS:
        usual = columns.get("temperature") is not None and _plain(header[columns["temperature"]]) == "temperaturec"  # the template's own name needs no remark
        _explain(header, {name: at for name, at in columns.items() if not usual or name != "temperature"}, FILE, report, used=events | {columns.get("temperature"), columns.get("depth_m")})
    if missing or not good:
        return None
    named, match = {name: header[at] for name, at in columns.items()}, _temperature_in(header[columns["temperature"]])
    if unit is None and (unit := (units or {}).get("temperature")) not in MEASUREMENTS["temperature"]:
        unit = None
        report.add("needs_unit", FILE, column=named["temperature"], to="temperature")
    serial = _SERIAL.search(named["temperature"][:MAX_NAME]) if "logger_id" not in columns else None
    try:
        table = _Table(rows, header, columns, named, events, written, serial[1] if serial else "", unit, report)
    except csv.Error as error:
        return _stopped(error, FILE, report)
    if table.stopped or not table.count:
        return None if table.stopped else report.add("no_rows", FILE)
    if written:
        report.add("site_for_all", FILE, level="note", to=written[:60])
    if serial:
        report.add("logger_from_name", FILE, level="note", to=serial[1][:60])
    if unit == "°F":
        report.add("converted_fahrenheit", FILE, level="note", column=named["temperature"])
    chosen = int(TIME_ZONES[zone].total_seconds() // 60) if zone in TIME_ZONES else None
    found = table.loggers(stated, chosen, report)
    if found is None:
        return None
    loggers, minutes = found
    return loggers, {"spots": table.spots, "minutes": minutes, "unit": unit, "column": named["temperature"], "stated": bool(match and match[1])}


class _Table:
    """The rows of a file as lists, one entry for each usable temperature. Each row is looked at once."""

    def __init__(self, rows, header, columns, named, events, site, serial, unit, report):
        self.named, self.stopped, self.count = named, False, 0
        self.lines, self.texts, self.days, self.seconds, self.offsets, self.values, self.of = [], [], [], [], [], [], []
        self.keys, self.day_ids = {}, {}
        self.spots = {}  # {site: {(lat, lon): the first row with it}}
        places, known, free = {}, {}, [at for at in range(len(header)) if at not in columns.values()]
        at_time, at_clock, at_value = columns["time"], columns.get("clock"), columns["temperature"]
        at_site, at_logger, at_depth, at_lat, at_lon = (columns.get(name) for name in ("site", "logger_id", "depth_m", "lat", "lon"))
        width, usual, measured, impossible, marks = len(header), len(header), 0, 0, 0

        def cell(cells, at):
            return _cell(cells[at]) if at is not None and at < len(cells) else ""
        for line, cells in rows:
            self.count += 1
            if self.count > MAX_ROWS:
                report.add("too_many_rows", FILE)
                self.stopped = True
                return
            if len(cells) > usual and any(c.strip() for c in cells[width:]):
                report.add("extra_cells", FILE, row=line)
            text = cell(cells, at_value)
            if text.casefold() in NO_VALUE:
                # HOBOware writes what happened to the logger as rows of their own, without a temperature.
                if any((at in events or cells[at].strip().casefold() == "logged") and cells[at].strip() for at in free if at < len(cells)):
                    report.add("event_rows", FILE, level="note", row=line)
                else:
                    report.add("no_temperature", FILE, level="warning", column=named["temperature"], row=line)
                continue
            here, logger, when = site or cell(cells, at_site), serial or cell(cells, at_logger), cell(cells, at_time)
            if not self._said(line, report, here, logger, when):
                continue
            value = _number(text)
            if value is None:
                report.add("excel_error" if text.upper() in EXCEL_ERRORS else "bad_number", FILE, column=named["temperature"], row=line, value=text)
                continue
            measured += 1
            if unit == "°F":
                value = (value - 32) * 5 / 9
            if unit is not None and (not LOW <= value <= HIGH or NO_READING.fullmatch(text)):
                impossible += 1
                marks += bool(NO_READING.fullmatch(text))
                report.add("impossible_value", FILE, level="warning", column=named["temperature"], row=line, value=text)
                continue
            if at_clock is not None:
                when = self._with_clock(when, cell(cells, at_clock), line, report)
                if not when:
                    continue
            depth = None
            if at_depth is not None and (written := cell(cells, at_depth)).casefold() not in NO_VALUE:
                depth = _number(written)
                if depth is None:
                    report.add("bad_number", FILE, column=named["depth_m"], row=line, value=written)
                elif depth < 0:
                    report.add("negative_depth", FILE, column=named["depth_m"], row=line, value=written)
            match = _WHEN.fullmatch(when) or _WHEN.fullmatch(western(when))
            if match is None or (clock := _seconds(match)) is None:
                report.add("bad_date", FILE, column=named["time"], row=line, value=when)
                continue
            if at_lat is not None or at_lon is not None:
                pair = cell(cells, at_lat), cell(cells, at_lon)
                spot = places.get(pair)
                if spot is None and (spot := _coordinates(dict(zip(("lat", "lon"), pair)), FILE, line, report)):
                    places[pair] = spot
                if spot and spot not in self.spots.setdefault(here, {}):
                    self.spots[here][spot] = line
            of_one = known.get((here, logger))
            if of_one is None:
                if len(known) == MAX_LOGGERS:
                    report.add("too_many_loggers", FILE, count=MAX_LOGGERS, row=line, value=here)
                    self.stopped = True
                    return
                of_one = known[here, logger] = set()
            # Past the limit a depth no longer tells loggers apart: a file can hold as many depths as rows.
            apart = None if logger else depth
            if apart not in of_one:
                apart = apart if len(of_one) < MAX_DEPTHS else "many"
                of_one.add(apart)
            key = here, logger, apart
            if key not in self.keys:
                self.keys[key] = [len(self.keys), None, None]
            entry = self.keys[key]
            if depth is not None:
                entry[1], entry[2] = depth if entry[1] is None else min(entry[1], depth), depth if entry[2] is None else max(entry[2], depth)
            day = match[1], match[3], match[4]
            self.lines.append(line)
            self.texts.append(when)
            self.days.append(self.day_ids.setdefault(day, len(self.day_ids)))
            self.seconds.append(clock)
            self.offsets.append(_offset(match[9]))
            self.values.append(value)
            self.of.append(entry[0])
        if (impossible - marks) * 2 > measured - marks:
            report.add("unit_does_not_fit", FILE, column=named["temperature"], to=unit, count=impossible)
        if not self.values and self.count:
            report.add("empty_column", FILE, column=named["temperature"])

    def _said(self, line, report, site, logger, when) -> bool:
        good = True
        for name, text in (("site", site), ("time", when), ("logger_id", logger)):
            code = ("empty_value" if not text and name != "logger_id" else "too_long" if len(text) > MAX_TEXT else "excel_error" if text.upper() in EXCEL_ERRORS else None)
            if code:
                report.add(code, FILE, column=self.named.get(name, name), row=line, value=text if code == "excel_error" else None)
                good = False
        return good

    def _with_clock(self, day, clock, line, report) -> str:
        clock = _EXCEL_DAY.sub("", clock)
        day = _MIDNIGHT.sub("", day)
        if ":" in day:
            if clock and clock not in day:
                report.add("two_times", FILE, level="warning", row=line, value=f"{day}, {clock}")
            return day
        if clock.casefold() in NO_VALUE:
            report.add("empty_value", FILE, column=self.named["clock"], row=line)
            return ""
        return f"{day} {clock}"

    def loggers(self, stated, chosen, report):
        """(the loggers, minutes ahead of UTC in which their days are counted), or None when the times can't be read."""
        if not self.values:
            return None
        column, days = self.named["time"], list(self.day_ids)
        open_days = [day for day in days if len(day[0]) < 4]
        order = ORDERS["year/month/day"]
        if open_days:
            first = self.days.index(self.day_ids[open_days[0]])
            order = _order(open_days, report, column, self.lines[first], self.texts[first])
            if order is None:
                return None
        read_days = np.array([-(10**7) if (found := _ordinal(day, ORDERS["year/month/day"] if len(day[0]) == 4 else order)) is None else found for day in days])
        lines, of, values = np.array(self.lines), np.array(self.of), np.array(self.values, dtype=float)
        ordinals, seconds, offsets = read_days[self.days], np.array(self.seconds), np.array(self.offsets)
        bad = np.flatnonzero(ordinals == -(10**7))
        _many(report, "bad_date", lines[bad], [self.texts[i] for i in bad[:EXAMPLES]], column=column)
        alone = seconds < 0
        timed = not alone.all()
        if timed and alone.any():
            # In a file with times, a date alone is midnight: that is how Excel shows it.
            found = np.flatnonzero(alone)
            _many(report, "read_as_midnight", lines[found], [self.texts[i] for i in found[:EXAMPLES]], level="note")
        seconds = np.where(alone, 0 if timed else DAY // 2, seconds)
        own = np.unique(offsets[offsets != NONE])
        unknown = np.flatnonzero((offsets == NONE) & ~alone) if stated is None and chosen is None else []
        if len(unknown):
            _many(report, "needs_time_zone", lines[unknown], [self.texts[i] for i in unknown[:EXAMPLES]], column=column)
        if stated is not None:
            report.add("zone_from_name", FILE, level="note", to=zone_name(stated))
        usual = stated if stated is not None else chosen if chosen is not None else 0
        minutes = chosen if chosen is not None else stated if stated is not None else int(own[0]) if len(own) == 1 else 0
        times = ordinals * DAY + seconds - np.where(offsets == NONE, usual, offsets) * 60
        keep = np.flatnonzero(ordinals != -(10**7))
        keep = keep[np.lexsort((times[keep], of[keep]))]
        middle, result = {site: place(list(spots)) for site, spots in self.spots.items()}, []
        for (site, logger, _), (number, low, high) in self.keys.items():
            mine = keep[np.searchsorted(of[keep], number, "left"):np.searchsorted(of[keep], number, "right")]
            if len(mine):
                result.append(Logger(site, logger, [] if low is None else [low, high], middle.get(site), times[mine], values[mine], lines[mine]))
        return _join_depths(result), minutes


def _join_depths(loggers: list[Logger]) -> list[Logger]:
    """Loggers in the order of their names. Where a site without logger names has too many depths, they are one logger's own measurements."""
    groups: dict[tuple, list[Logger]] = {}
    for one in loggers:
        groups.setdefault((one.site, one.logger), []).append(one)
    result = []
    for (site, logger), parts in groups.items():
        if len(parts) > MAX_DEPTHS:
            times = np.concatenate([p.times for p in parts])
            order, depths = np.argsort(times, kind="stable"), [d for p in parts for d in p.depths]
            parts = [Logger(site, logger, [min(depths), max(depths)] if depths else [], parts[0].spot, times[order],
                            np.concatenate([p.values for p in parts])[order], np.concatenate([p.rows for p in parts])[order])]
        result += parts
    return sorted(result, key=lambda one: (one.site, one.logger, one.depths))


def _seconds(match) -> int | None:
    """The time of day, -1 for a date alone, or None when there is no such time."""
    if match[5] is None:
        return -1
    hour, minute, second, half = int(match[5]), int(match[6]), int(match[7] or 0), match[8]
    if half:
        if not 1 <= hour <= 12:
            return None
        hour = hour % 12 + 12 * (half[0] in "Pp")
    return hour * 3600 + minute * 60 + second if hour < 24 and minute < 60 and second < 60 and _offset(match[9]) is not None else None


def _offset(text: str | None) -> int | None:
    if not text:
        return NONE
    if text in "Zz":
        return 0
    minutes = int(text[1:3]) * 60 + int(text[-2:])
    return None if minutes > 14 * 60 else -minutes if text[0] == "-" else minutes


def _label(one: Logger) -> str:
    return ", ".join(part for part in (one.site, one.logger, "" if one.logger or not one.depths else f"{one.depths[0]:g} m") if part)


def _point_out(one: Logger, minutes: int, unit, report):
    """What may be wrong with one logger's readings. Only pointed out: every reading is kept."""
    steps, interval, name = np.diff(one.times), one.interval, _label(one)
    twice = np.flatnonzero(steps == 0) + 1
    _many(report, "duplicate_time", one.rows[twice], [f"{_iso_time(one.times[i], minutes)}, {name}" for i in twice[:EXAMPLES]], level="warning")
    if interval is None:
        return
    gaps = np.flatnonzero(steps > max(GAP_STEPS * interval, GAP_LEAST)) + 1
    _many(report, "time_gap", one.rows[gaps], [f"{_iso_time(one.times[i - 1], minutes)} – {_iso_time(one.times[i], minutes)}, {name}" for i in gaps[:EXAMPLES]], level="warning")
    if unit is None or len(one.times) < 20:
        return
    change = np.where(steps > GAP_STEPS * interval, 0, np.abs(np.diff(one.values)))
    quarter = len(change) // 4
    head = min(max(int(np.searchsorted(one.times, one.times[0] + EDGE)), 3), quarter)
    tail = min(max(len(one.times) - int(np.searchsorted(one.times, one.times[-1] - EDGE)), 3), quarter)
    limit = max(JUMP, JUMP_TIMES * float(np.quantile(change[head:len(change) - tail], 0.99)))
    start, end = np.flatnonzero(change[:head] > limit), np.flatnonzero(change[len(change) - tail:] > limit) + len(change) - tail
    for at in [*start[-1:], *end[:1]]:
        report.add("out_of_water", FILE, level="warning", row=int(one.rows[at + 1]),
                   value=f"{_iso_time(one.times[at + 1], minutes)}: {one.values[at]:.1f} → {one.values[at + 1]:.1f} °C, {name}")


def check_loggers(files: dict, zone: str | None, units: dict | None, report, now: datetime):
    found = read(files, zone, units, report)
    if found is None:
        return
    loggers, about = found
    minutes, sites = about["minutes"], {}
    late = (now + timedelta(days=1)).timestamp()
    for one in loggers:
        future = np.flatnonzero(one.times > late)
        _many(report, "future_date", one.rows[future], [_iso_time(one.times[i], minutes) for i in future[:EXAMPLES]])
        _point_out(one, minutes, about["unit"], report)
        sites[one.site] = sites.get(one.site, 0) + len(one.times)
    if not loggers:
        return
    values, intervals = np.concatenate([one.values for one in loggers]), [one.interval for one in loggers if one.interval]
    spots = {site: found for site, found in about["spots"].items() if site in sites and found}
    report.summary.update(readings=len(values), sites=len(sites), loggers=len(loggers), with_coordinates=len(spots),
        first=_iso_day(min((one.times[0] + minutes * 60) // DAY for one in loggers)), last=_iso_day(max((one.times[-1] + minutes * 60) // DAY for one in loggers)),
        interval=[min(intervals), max(intervals)] if intervals else None, zone=zone_name(minutes),
        **({"mean": round(float(values.mean()), 2), "min": round(float(values.min()), 2), "max": round(float(values.max()), 2)} if about["unit"] else {}),
        # Listed only where the person has to say it: a stated unit is one of the notes if it matters.
        **({} if about["stated"] else {"measurements": [{"name": "temperature", "column": about["column"][:60], "unit": about["unit"], "values": len(values), "stated": False,
                                                "options": list(MEASUREMENTS["temperature"])}]}))
    _list_sites(sites, {site: list(found) for site, found in spots.items()}, {site: list(found.values()) for site, found in spots.items()}, FILE, report)


def overview(one: Logger, minutes: int) -> dict:
    lat, lon = one.spot or (None, None)
    return {"site": one.site, "logger": one.logger, "depths": one.depths, "lat": lat, "lon": lon, "readings": len(one.times), "interval": one.interval,
            "first": _iso_day((one.times[0] + minutes * 60) // DAY), "last": _iso_day((one.times[-1] + minutes * 60) // DAY),
            "mean": round(float(one.values.mean()), 2), "min": round(float(one.values.min()), 2), "max": round(float(one.values.max()), 2)}


def _same(name: str) -> str:
    return " ".join(unicodedata.normalize("NFKC", name).split()).casefold()


NEAR_KM = 1.0  # a logger this near a sampling site is taken for its water
APART_KM = 10.0  # farther than this, two sites with one name, such as "St1", are two places


def beside(site: str, spot, other: str, place_of) -> dict | None:
    """Whether a logger's site stands for a sampling site: by its name, or by lying within NEAR_KM. The distance is given when both have a place."""
    km = None
    if spot and place_of:
        north, east = place_of[0] - spot[0], ((place_of[1] - spot[1] + 180) % 360 - 180) * math.cos(math.radians(spot[0]))
        km = round(math.hypot(north, east) * 111.2, 2)
    if _same(site) == _same(other) and (km is None or km <= APART_KM):
        return {"by": "name", "km": km}
    return {"by": "distance", "km": km} if km is not None and km <= NEAR_KM else None
