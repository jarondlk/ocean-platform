"""Temperature loggers: sensors left in the sea that record every few minutes or hours. Pure: no storage, network or cached data.

One table with a site, a time and a temperature in every row, for one logger or many. Read as well: what Onset's
HOBOware exports (a title, a row number, "Date Time, GMT+09:00", "Temp, °C (LGR S/N: …)" and columns of events).

What the file doesn't say is asked for: the time zone, the unit and the site. Two things are worked out and always
pointed out: °F stated in the column's name, or chosen, is converted, and dates such as 06/01/24 are read in the only
order in which a logger's days exist. Where more than one is possible, the person is asked. Nothing is removed from the
file or filled in; values the sea can't have are left out, as the check says.
"""
from __future__ import annotations

import csv
from dataclasses import dataclass
from datetime import date, datetime, timedelta
import math
import re
import unicodedata

import numpy as np

from api.user_data_checks import EXAMPLES, FIRST_YEAR, TIME_ZONES, _coordinates, _list_sites, _number, _Report, place, western, zone_name
from api.user_data_excel import ERRORS as EXCEL_ERRORS
from api.user_data_layouts import (CHOICES, DATE_ORDER, DATE_ORDERS, MAX_COLUMNS, MAX_NAME, MAX_ROWS, MAX_TEXT, MEASURED_AS, MEASUREMENTS, NO_READING, NO_VALUE, _MIDNIGHT, _bare, _cell, _chosen, _columns,
                                   _explain, _measured, _offer, _open, _plain, _stopped, _usable)

FILE = "temperatures"
MAX_LOGGERS = 200  # in one dataset; more means that another column was taken for the site or the logger
MAX_DEPTHS = 10  # at one site, up to which depths can tell loggers without a name apart; more is a depth that was measured
DEPTHS_JOINED = 5  # m: what a tide or a new mooring can explain; readings from depths farther apart are never taken as one logger
MAX_DAYS = 4000  # sent for one chart, about 11 years
LOW, HIGH = MEASUREMENTS["temperature"]["°C"][1:]
FAHRENHEIT = {"f", "degf", "fahrenheit", "華氏"}
GAP_STEPS, GAP_LEAST = 3, 6 * 3600  # a gap is longer than both: intervals of the logger, and seconds
EDGE = 3 * 86400  # seconds from the start and the end in which a jump suggests a logger out of the water
JUMP, JUMP_TIMES = 3.0, 5  # °C, and times the largest usual change between two readings: a jump is more than both
NONE = 10**6  # minutes: no time zone stated
NO_DAY = -(10**7)
FEW_DATES = 5  # up to so many days that settle the order of all the others may themselves be mistyped
UNITS = ("°C", "°F")  # to choose from where the column's name states none
WARMEST, COLDEST = 35, 0  # °C: beyond these for most values the unit is likely another one
DAY = 86400

# "DateTime_UTC", "DateTimeUTC" and "datetimeutc" state it too.
_ZONE = re.compile(r"(?:(?<![A-Za-z])(?i:GMT|UTC|JST)|(?i:(?<=time)|(?<=date)|(?<=stamp))(?i:GMT|UTC|JST)|(?<=[a-z])(?:GMT|UTC|JST))(?:(?![A-Za-z])|(?=(?i:plus|minus|offset)))|日本時間")
# Hours are read only when nothing else could be meant: "+09:00", or "+ 9" and "+9 hours" up to a bracket or the end. "GMT - 5 min mean" has none.
_HOURS = re.compile(r"\s*(?P<sign>[+\-−±])\s*(?P<hours>\d{1,2})(?::?(?P<minutes>[0-5]\d))?(?:\s*(?:h(?:(?:ou)?rs?)?\b|時間))?(?=\s*(?:$|[)(\]\[」】,;/]))"
                    r"|\s*(?P<sign2>[+\-−])(?P<hours2>\d{1,2}):(?P<minutes2>[0-5]\d)(?![\d:.A-Za-z])", re.I)
_MORE = re.compile(r"[\s._:]*\d|\s*\?|[\s._:,;/=()\[\]」】]*(?:[+\-−±‐–—ー]\s*\d|[+±]|plus|minus|offset|ahead|behind|local|converted|corrected|to(?![A-Za-z])|プラス|マイナス|以外|では?な|から|より|に\s*\d|現地)", re.I)  # says more about the zone than can be read
_SPAN = r"\s*(?:h(?:(?:ou)?rs?)?\b|時間)?"
_HOURS_BEFORE = re.compile(r"(?:^|(?<=[\s(\[「【,;_]))(?P<sign>[+\-−])(?P<hours>\d{1,2})(?::?(?P<minutes>[0-5]\d))?" + _SPAN + r"[\s_]*$", re.I)  # "+09:00 UTC"
_MORE_BEFORE = re.compile(r"(?:[+\-−±‐–—ー]\s*\d[\d:.]*" + _SPAN + r"[\s_)\](\[」】「【,;:=]*|(?<![A-Za-z\d])\d[\d:.]*" + _SPAN + r"[\s_]*|(?:[+\-−]?\d[\d:.]*" + _SPAN + r"\s*)?(?:ahead|behind|before|after)(?:\s*of)?[\s_]*)$", re.I)
_ETC = re.compile(r"(?<![A-Za-z])Etc/$", re.I)  # there the signs are turned round: Etc/GMT-9 is 9 hours ahead
_DENIED = re.compile(r"(?:(?<![A-Za-z])(?:not?|non|from|except|instead)(?![A-Za-z])[^,;()]{0,20}|local\s*/\s*|非)$", re.I)
_LOCAL = re.compile(r"(?<![A-Za-z])local|現地", re.I)  # beside "UTC" without hours, it isn't clear which of the two the times are in
_ELSEWHERE = re.compile(r"\s*(?:is\s+)?(?:also\s+)?available", re.I)  # "Local time, UTC available": the times are not in UTC
_AS_JAPAN = re.compile(r"Asia/(?:Tokyo|Seoul)|(?:(?:time|date|stamp)[\s_]*)?KST|Tokyo|Japan|Osaka|Seoul|Korea|東京|韓国|ソウル", re.I)  # nine hours ahead, as JST
# Zones that are named but not read: "EST" can be one of two, and a place says it only in words. The person's choice counts, and that is said.
_OTHER_ZONE = re.compile(r"(?<![A-Za-z])(?:[ECMP][SD]T|AK[SD]T|HST|KST|CES?T|EES?T|WES?T|BST|IST|MSK|SGT|HKT|PHT|ICT|WIB|A[CEW][SD]T|NZ[SD]T)(?![A-Za-z])|(?i:(?:time|date|stamp)[\s_]*(?:kst|est|edt|cst|cdt|mst|mdt|pst|pdt|hst|cet|cest|bst)(?![A-Za-z]))"
                         r"|(?<![A-Za-z])(?i:Asia|Europe|America|Australia|Pacific|Atlantic|Africa|Indian)/[A-Za-z]")
_PLACE_ZONE = re.compile(r"(?<![A-Za-z])(?:Tokyo|Japan(?:ese)?|Osaka|Seoul|Korean?|China|Chinese|Beijing|Taipei|Taiwan|Hawaii(?:an)?|Eastern|Central|Mountain|Pacific)[\s_]*(?:standard|daylight)?[\s_]*time(?![A-Za-z])|(?:東京|韓国|中国|台湾|ソウル|北京|米国|ハワイ)(?:標準)?時(?:間|刻)|協定世界時|世界標準時", re.I)
_SERIAL_NUMBER = re.compile(r"S/N", re.I)
_CHANNEL = re.compile(r"^\s*ch(?:annel)?[\s.:]*\d{1,3}\s*[-:]\s*", re.I)
_UNIT = (r"°\s*{0}(?![A-Za-z])|(?<![A-Za-z])deg(?:rees?)?[\s._]*{0}(?![A-Za-z])|[(\[]\s*{0}\s*[)\]]|(?:temp(?:erature)?|sst|水温)[\s_.,/\-]*{0}(?![A-Za-z])")
_FAHRENHEIT = re.compile(_UNIT.format("F") + "|fahrenheit|華氏", re.I)
# Names that may state °F, such as "T_F", "温度F", "カ氏" or "Temp in F". They don't settle it: the unit is asked for, and °C is pointed out.
_MAYBE_FAHRENHEIT = re.compile(r"(?:^|[\s_.,/\-(\[]|[^\W\da-z_])o?F(?![A-Za-z\d])|カ氏", re.I)
_CELSIUS = re.compile(_UNIT.format("C") + r"|celsius|centigrade|摂氏|(?:水温|[(\[])\s*度", re.I)
_WHEN = re.compile(r"(\d{1,4})([-/.])(\d{1,2})\2(\d{1,4})(?:[T ] *(\d{1,2}):(\d{2})(?::(\d{2})(?:[.,]\d+)?)? ?([AP]M)? ?(Z|[+-]\d{2}:?\d{2})?)?", re.I)
_EXCEL_DAY = re.compile(r"^(?:1899-12-3[01]|1900-01-0[01])[T ]\s*(?=\d)")  # before a cell that holds only a time, once saved as text
_SERIAL = re.compile(r"LGR\s*S/N:\s*([^\s,;)]+)", re.I)
_AIR = re.compile(r"(?<![A-Za-z])air(?![A-Za-z])|airtemp|気温|外気", re.I)
_EVENTS = {"couplerattached", "couplerdetached", "hostconnected", "stopped", "started", "endoffile", "buttondown", "buttonup", "badbattery", "goodbattery", "newinterval", "event", "eventtype"}
ORDERS = dict(zip(DATE_ORDERS, ((2, 0, 1), (2, 1, 0), (0, 1, 2))))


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


def _zone(name: str) -> tuple[str, int | None, bool]:
    """A column's name without the time zone it states, that zone in minutes ahead of UTC, and whether there is a doubt: one that can't be read for certain, or another one beside it."""
    text = unicodedata.normalize("NFKC", name[:MAX_NAME])
    found = list(_ZONE.finditer(text))
    if not found:
        return name, None, bool(_OTHER_ZONE.search(text) or _PLACE_ZONE.search(text))
    zones, end, cut = set(), 0, None
    for one in found:
        after, utc = text[one.end():], one[0].upper() in ("GMT", "UTC")
        minutes, hours = 0 if utc else 540, _HOURS.match(after)
        if hours:
            sign, ahead = hours["sign"] or hours["sign2"], int(hours["hours"] or hours["hours2"]) * 60 + int(hours["minutes"] or hours["minutes2"] or 0)
            stated = ahead if sign in "+±" else -ahead
            if _ETC.search(text[:one.start()]):
                stated = -stated
            minutes = stated if abs(stated) <= 14 * 60 and not (sign == "±" and ahead) and (utc or stated == 540) else None
        elif _MORE.match(after) or utc and _ELSEWHERE.match(after) and any(not _DENIED.search(text[:local.start()]) for local in _LOCAL.finditer(text[:one.start()])):
            minutes = None
        between = text[end:one.start()]  # what stands before it, without the hours of a zone named earlier
        if earlier := _HOURS_BEFORE.search(between):
            ahead = (int(earlier["hours"]) * 60 + int(earlier["minutes"] or 0)) * (1 if earlier["sign"] == "+" else -1)
            fits = abs(ahead) <= 14 * 60 and (minutes == ahead if hours or not utc else minutes == 0)
            minutes = ahead if fits else None
        elif earlier := _MORE_BEFORE.search(between):
            minutes = None
        if cut is None:
            cut = earlier.start() if earlier else one.start()
        zones.add(None if _DENIED.search(text[:one.start()]) else minutes)
        end = one.end() + (hours.end() if hours else 0)
    before = _DENIED.sub("", _ETC.sub("", text[:cut])).rstrip(" ,;([-_.")
    if len(zones) > 1 or None in zones:  # "UTC→JST": no telling which
        return before or name, None, True
    stated = zones.pop()
    return before or text[end:].lstrip(" ,;)]-_"), stated, not any(_HOURS.match(text[one.end():]) for one in found) and _another_zone(text, stated)


def _another_zone(text: str, stated: int) -> bool:
    """Whether a name also speaks of a zone that differs from the one it states. "UTC, not EST" and "JST (Asia/Tokyo)" don't."""
    others = [*_OTHER_ZONE.finditer(text), *_PLACE_ZONE.finditer(text), *(_LOCAL.finditer(text) if stated == 0 else ())]
    return any(not _DENIED.search(text[:one.start()]) and not (stated == 540 and _AS_JAPAN.match(text, one.start())) for one in others)


def _zone_in(name: str) -> tuple[str, int | None]:
    return _zone(name)[:2]


def _words(name: str) -> str:
    """A temperature column's name with one kind of degree sign, and without what HOBOware writes behind it: "(LGR S/N: 1, LBL: Water (deep))"."""
    text = unicodedata.normalize("NFKC", re.sub("[º˚∘\ufffd?]", "°", name))
    kept, start, depth = "", 0, 0
    for at, sign in enumerate(text):
        if sign == "(":
            if not depth:
                kept, start = kept + text[start:at], at
            depth += 1
        elif sign == ")" and depth:
            depth -= 1
            if not depth:
                kept, start = kept + ("" if _SERIAL_NUMBER.search(text[start:at]) else text[start:at + 1]), at + 1
    return kept + ("" if depth and _SERIAL_NUMBER.search(text[start:]) else text[start:])


def _unit_in(words: str) -> str | None:
    """The unit stated anywhere in the name. None where it states none, or both."""
    fahrenheit, celsius = _FAHRENHEIT.search(words), _CELSIUS.search(words)
    return None if bool(fahrenheit) == bool(celsius) else "°F" if fahrenheit else "°C"


def _temperature_in(name: str):
    """(how usual the name is, "°C", "°F", "?" for another unit, or None where the name states none), or None if it is no temperature."""
    if len(name) > MAX_NAME:
        return None
    words = _CHANNEL.sub("", _words(name))
    text = _bare(words)
    for order, usual in enumerate(MEASURED_AS["temperature"]):
        if text.startswith(usual):
            unit = text[len(usual):]
            if unit in ("k", "kelvin"):
                return order, "?"
            if not unit or unit in MEASUREMENTS["temperature"]["°C"][0] or unit in FAHRENHEIT:
                return order, _unit_in(words)
    return None


def _stated_unit(name: str) -> str | None:
    """The unit the name of the column states, whether OCEAN or the person took it for the temperature."""
    return _unit_in(_words(name[:MAX_NAME]))


def _may_be_fahrenheit(name: str) -> bool:
    words = _words(name[:MAX_NAME])
    return not _CELSIUS.search(words) and _MAYBE_FAHRENHEIT.search(words) is not None


def has_site(content: bytes, choices: dict | None) -> bool:
    """Whether a file has a column for the site, so that a name typed for the file before it no longer stands for all of it."""
    opened = _open(content, FILE, _Report(), choices)
    return opened is not None and "site" in _columns([_zone_in(name)[0] for name in opened[0]], FILE, _Report())


class _Dates:
    """The different days of a file, and how dates such as 06/01/24 are read: for each logger by itself, only from its own values.

    Days above 12 settle which number is the day, unless there are so few of them that they may be mistakes. Days that follow
    each other don't settle it: one visit a month looks the same."""

    def __init__(self, days: list[tuple]):
        self.open = np.array([len(day[0]) < 4 for day in days])
        self.read = np.array([[NO_DAY if (found := _ordinal(day, ORDERS["year/month/day"] if len(day[0]) == 4 else order)) is None else found for day in days] for order in ORDERS.values()])
        self.years = (self.read.astype("datetime64[D]").astype("datetime64[Y]")).astype(int)

    def doubt(self, days, order: int) -> int | None:
        """The other of month/day and day/month, where it also gives a date for most of these days: then the few that settled the order may be the mistake."""
        valid = self.read[:, days] != NO_DAY
        other, most = 1 - order, int(valid.any(axis=0).sum())
        if order > 1:
            return None
        fits = int(valid[other].sum())
        follow = valid[order].sum() == most and np.ptp(self.read[order, days]) == most - 1  # one day after the other
        return other if not follow and 2 <= most - fits <= min(FEW_DATES, fits / 2) else None

    def orders(self, days) -> list[int]:
        """The orders possible for a logger's days written without a year of four digits. One: it is settled."""
        valid = self.read[:, days] != NO_DAY
        most, fits = int(valid.any(axis=0).sum()), valid.sum(axis=1)
        if not most:
            return [2]  # no order gives a date: each row is pointed out
        # An order that fails for a day or two, or for a tenth, stays possible: those days may be the mistake.
        able = [at for at in range(3) if fits[at] * 2 > most and most - fits[at] < max(2, most / 10)] or [at for at in range(3) if fits[at]]
        if len(able) > 1:
            # Nobody visits on one date in each of five years or more: that is 13/06/24, 14/06/24 … read as year/month/day.
            years = {at: len(np.unique(self.years[at, days][valid[at]])) for at in able}
            fewest = min(years.values())
            able = [at for at in able if not (years[at] >= max(5, 3 * fewest) and (years[at] * 2 >= most or years[at] >= 20))]
        whole = [at for at in able if fits[at] == most]
        if len(able) > 1 and len(whole) == 1 and most > 2 and np.ptp(self.read[whole[0], days]) == most - 1:
            return whole  # each day from the first to the last, also those above 12: 06/11, 06/12, 06/13
        return able


def _ordinal(day: tuple, order: tuple) -> int | None:
    """Days since 1970, or None when there is no such date."""
    year, month, number = (day[at] for at in order)
    if len(day[order[1]]) > 2 or len(day[order[2]]) > 2 or len(year) not in (2, 4):
        return None
    year = int(year) + (2000 if len(year) == 2 else 0)
    try:
        return (date(year, int(month), int(number)) - date(1970, 1, 1)).days if FIRST_YEAR <= year < 9999 else None  # the last year has no room for time zones
    except ValueError:
        return None


def _many(report, code, rows, values, **more):
    """Report many rows at once: a few as examples, the rest only counted."""
    for row, value in zip(rows[:EXAMPLES], values):
        report.add(code, FILE, row=int(row), value=value, **more)
    if len(rows) > EXAMPLES:
        report.add(code, FILE, count=len(rows) - EXAMPLES, **more)


def _temperatures(header, taken=()) -> list[int]:
    """The columns that may be a temperature: by their usual names, or by a unit of temperature in a name OCEAN doesn't know, such as "Water (°C)"."""
    return [at for at, name in enumerate(header) if at not in taken and (match[1] != "?" if (match := _temperature_in(name)) else _stated_unit(name) is not None)]


def _find_columns(header, report, chosen):
    """({template column: position}, the time zone the name of the time's column states, the temperature's unit)."""
    plain = [_zone_in(name)[0] for name in header]
    columns = _columns(plain, FILE, report, chosen)
    taken = set(columns.values())
    if "temperature" not in chosen:
        found = [(at, match[1]) for at, name in enumerate(header) if at not in taken and (match := _temperature_in(name))]
        for at, unit in found:
            if unit == "?":
                report.add("unknown_unit", FILE, level="warning", column=header[at])
        known = any(unit != "?" for _, unit in found)
        found = _temperatures(header, taken)
        found = found if known or len(found) > 1 else []  # a single name OCEAN doesn't know is left to the person
        if len(found) == 1 and not _AIR.search(header[found[0]][:MAX_NAME]):
            columns["temperature"] = found[0]
        elif len(found) > 1:  # water and air, or two depths
            report.add("which_temperature", FILE, count=len(found), to=", ".join(f"“{header[at][:60]}”" for at in found[:4]))
    if "depth_m" not in chosen:
        at = next((at for at, name in enumerate(header) if at not in {*taken, columns.get("temperature")} and (match := _measured(name)) and match[0] == "depth_m" and match[2] == "m"), None)
        if at is not None:
            columns["depth_m"] = at
    zones = [_zone_in(header[columns[name]])[1] for name in ("clock", "time") if name in columns]
    return columns, next((zone for zone in zones if zone is not None), None), _stated_unit(header[columns["temperature"]]) if "temperature" in columns else None


def read(files: dict, zone: str | None, units: dict | None, report=None) -> tuple[list[Logger], dict] | None:
    """(the loggers, what is known of the file), or None. Everything pointed out goes to `report`."""
    report = report or _Report()
    choices = files.get(CHOICES, {}).get(FILE)
    opened = _open(files[FILE], FILE, report, choices)
    if opened is None:
        return None
    header, rows = opened
    if len(header) > MAX_COLUMNS:
        _usable(header, {}, FILE, report)
        return None
    columns, stated, unit = _find_columns(header, report, _chosen(header, FILE, report, choices))
    _offer(header, columns, FILE, report)
    written = " ".join(((choices or {}).get("site") or "").removeprefix("=").split()) if ((choices or {}).get("site") or "").startswith("=") else ""
    if FILE in report.columns:
        report.columns[FILE]["made"] = {"field": "site", "value": "=" + written if written else "", "example": None}
        if written:
            report.columns[FILE]["read"]["site"] = "=" + written
    missing = [name for name in ("site", "time", "temperature") if name not in columns and not (name == "site" and written)]
    good = _usable(header, columns, FILE, report)
    asked = any(code == "which_temperature" for code, *_ in report.problems)
    for name in missing:
        if name != "temperature" or not asked:
            report.add("missing_column", FILE, column=name)
    events = {at for at, name in enumerate(header) if _bare(re.sub(r"\(.*$", "", name[:MAX_NAME])) in _EVENTS} - set(columns.values())
    if len(header) <= MAX_COLUMNS:
        usual = columns.get("temperature") is not None and _plain(header[columns["temperature"]]) == "temperaturec"  # the template's own name needs no remark
        _explain(header, {name: at for name, at in columns.items() if not usual or name != "temperature"}, FILE, report, used=events | {columns.get("temperature"), columns.get("depth_m")} | (set(_temperatures(header)) if asked else set()))
    if missing or not good:
        return None
    named, unit_stated = {name: header[at] for name, at in columns.items()}, unit is not None
    if unit is None and (unit := (units or {}).get("temperature")) not in UNITS:
        unit = None
        report.add("needs_unit", FILE, column=named["temperature"], to="temperature")
    if unit == "°C" and not unit_stated and _may_be_fahrenheit(named["temperature"]):
        report.add("maybe_fahrenheit", FILE, level="warning", column=named["temperature"])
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
    if stated is None and NONE in table.offsets and any(_zone(header[columns[name]])[2] for name in ("clock", "time") if name in columns):
        report.add("zone_unclear", FILE, level="warning", column=named["time"])
    if stated is not None and NONE in table.offsets and (doubtful := next((named[name] for name in ("clock", "time") if name in columns and _zone(named[name])[1:] == (stated, True)), None)):
        report.add("another_zone", FILE, level="warning", column=doubtful, to=zone_name(stated))
    found = table.loggers(stated, chosen, report, ((choices or {}).get(DATE_ORDER) or "").removeprefix("="))
    if found is None:
        return None
    loggers, minutes = found
    return loggers, {"spots": table.spots, "minutes": minutes, "unit": unit, "column": named["temperature"], "stated": unit_stated}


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
        width, usual, measured, impossible, marks, odd = len(header), len(header), 0, 0, 0, 0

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
            if not NO_READING.fullmatch(text):
                odd += value > WARMEST or unit == "°F" and value < COLDEST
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
        elif unit is not None and odd * 2 > measured - marks:
            report.add("unit_may_be_wrong", FILE, level="warning", column=named["temperature"], to=unit, count=odd)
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

    def loggers(self, stated, chosen, report, order=""):
        """(the loggers, minutes ahead of UTC in which their days are counted), or None when the times can't be read."""
        if not self.values:
            return None
        column, days = self.named["time"], list(self.day_ids)
        lines, of, values = np.array(self.lines), np.array(self.of), np.array(self.values, dtype=float)
        ordinals, seconds, offsets = self._days(days, of, report, column, order), np.array(self.seconds), np.array(self.offsets)
        if ordinals is None:
            return None
        bad = np.flatnonzero(ordinals == NO_DAY)
        _many(report, "bad_date", lines[bad], [self.texts[i] for i in bad[:EXAMPLES]], column=column)
        alone = seconds < 0
        timed = not alone.all()
        if timed and alone.any():
            # In a file with times, a date alone is midnight: that is how Excel shows it.
            found = np.flatnonzero(alone)
            _many(report, "read_as_midnight", lines[found], [self.texts[i] for i in found[:EXAMPLES]], level="note")
        seconds = np.where(alone, 0 if timed else DAY // 2, seconds)
        own = np.unique(offsets[offsets != NONE])
        # Beside times with one offset, a date alone has the same; beside several it can't be known.
        unknown = np.flatnonzero((offsets == NONE) & (~alone | (timed and len(own) > 1))) if stated is None and chosen is None else []
        if len(unknown):
            _many(report, "needs_time_zone", lines[unknown], [self.texts[i] for i in unknown[:EXAMPLES]], column=column)
        if stated is not None:
            report.add("zone_from_name", FILE, level="note", to=zone_name(stated))
        usual = stated if stated is not None else chosen if chosen is not None else int(own[0]) if len(own) == 1 else 0
        minutes = chosen if chosen is not None else stated if stated is not None else int(own[0]) if len(own) == 1 else 0
        times = ordinals * DAY + seconds - np.where(offsets == NONE, usual, offsets) * 60
        keep = np.flatnonzero(ordinals != NO_DAY)
        keep = keep[np.lexsort((times[keep], of[keep]))]
        middle, result = {site: place(list(spots)) for site, spots in self.spots.items()}, []
        for (site, logger, _), (number, low, high) in self.keys.items():
            mine = keep[np.searchsorted(of[keep], number, "left"):np.searchsorted(of[keep], number, "right")]
            if len(mine):
                result.append(Logger(site, logger, [] if low is None else [low, high], middle.get(site), times[mine], values[mine], lines[mine]))
        joined = _join_depths(result, report)
        return None if joined is None else (joined, minutes)

    def _days(self, days, of, report, column, chosen):
        """The day of every reading, NO_DAY where there is no such date. None, and reported, when a logger's dates can be read in more than one way and the person hasn't chosen one of them."""
        dates, day_of, groups = _Dates(days), np.array(self.days), {}
        group = np.array([groups.setdefault(key[:2], len(groups)) for key in self.keys])[of]
        orders = np.full(len(groups), 2)
        if dates.open.any():
            pairs, first = np.unique(group * len(days) + day_of, return_index=True)
            starts, seen, options, unclear = np.searchsorted(pairs, np.arange(len(groups) + 1) * len(days)), {}, set(), False
            for at in range(len(groups)):
                mine = np.arange(starts[at], starts[at + 1])
                mine = mine[dates.open[pairs[mine] % len(days)]]
                if not len(mine):
                    continue
                able, line = dates.orders(pairs[mine] % len(days)), int(first[mine].min())
                if len(able) > 1:
                    options |= set(able)
                    able = [at for at in able if DATE_ORDERS[at] == chosen]
                elif (other := dates.doubt(pairs[mine] % len(days), able[0])) is not None:
                    odd = mine[dates.read[other, pairs[mine] % len(days)] == NO_DAY]
                    report.add("few_dates_settle", FILE, level="warning", column=column, to=DATE_ORDERS[able[0]], count=len(odd), row=self.lines[int(first[odd].min())], value=self.texts[int(first[odd].min())])
                order = able[0] if able else None
                if order is None:
                    unclear = True
                    report.add("date_order", FILE, column=column, row=self.lines[line], value=self.texts[line])
                else:
                    orders[at] = order
                    seen.setdefault(order, []).append((self.lines[line], self.texts[line], len(mine)))
            if options and FILE in report.columns:
                report.columns[FILE]["orders"] = {"options": [DATE_ORDERS[at] for at in sorted(options)], "read": chosen or None}
            if unclear:
                return None
            for order, found in seen.items():
                for row, value, count in found:
                    report.add("dates_read_as", FILE, level="note", column=column, to=", ".join(list(ORDERS)[one] for one in sorted(seen)), count=count, row=row, value=value)
        return dates.read[orders[group], day_of]


def _steady(one: Logger) -> tuple[float, float]:
    """(how much of the steps are the usual one, how much of the time between first and last reading they fill), up to 1."""
    steps = np.diff(one.times)
    usual = max(float(np.median(steps)), 1.0) if len(steps) else 1.0
    return float((np.abs(steps - usual) <= usual / 10).mean()) if len(steps) else 1.0, min(len(one.times) / ((one.times[-1] - one.times[0]) / usual + 1), 1.0)


def _apart(parts: list[Logger]) -> bool:
    """Whether the depths at a site are loggers of their own: most read at the same times, or each has its own regular interval while the others record.
    A depth measured with each reading is neither: the readings of one logger only take turns between its depths."""
    times, label = np.concatenate([p.times for p in parts]), np.repeat(np.arange(len(parts)), [len(p.times) for p in parts])
    order = np.lexsort((label, times))
    times, label = times[order], label[order]
    starts = np.flatnonzero(np.append(True, times[1:] != times[:-1]))
    together = np.repeat(np.minimum.reduceat(label, starts) != np.maximum.reduceat(label, starts), np.diff([*starts, len(times)]))
    sizes, steady = [len(p.times) for p in parts], [_steady(p) for p in parts]
    if together[label != int(np.argmax(sizes))].mean() >= 0.5:
        long = [(n, regular) for n, (regular, _) in zip(sizes, steady) if n > 3]
        return not long or 2 * sum(n for n, regular in long if regular >= 0.5) >= sum(n for n, _ in long)
    if sum(n for n, (regular, full) in zip(sizes, steady) if n > 2 and regular >= 0.8 and full >= 0.8) < 0.8 * len(times):
        return False
    end = None
    for one in sorted(parts, key=lambda p: p.times[0]):
        if end is not None and end - one.times[0] > (one.times[-1] - one.times[0]) / 10:
            return True
        end = one.times[-1] if end is None else max(end, one.times[-1])
    return False


def _depths_apart(parts: list[Logger]) -> bool:
    if len(parts) > MAX_DEPTHS:
        return False
    known = [p for p in parts if p.depths]
    if len(known) > 1:
        return _apart(known)
    # Rows without a depth are the same logger's, unless they were read at the same times.
    return bool(np.isin(*sorted((p.times for p in parts), key=len)).mean() >= 0.5)


def _near(parts: list[Logger]) -> list[list[Logger]]:
    """The depths of a site in groups that lie more than DEPTHS_JOINED from each other. Rows without a depth belong to the only group, or else stay by themselves."""
    known, blank = sorted((p for p in parts if p.depths), key=lambda p: p.depths), [p for p in parts if not p.depths]
    groups, low = [], -math.inf
    for one in known:
        if one.depths[0] - low > DEPTHS_JOINED:
            groups.append([])
        groups[-1].append(one)
        low = max(low, one.depths[1])
    return [groups[0] + blank] if len(groups) == 1 else groups + [blank] * bool(blank)


def _join_depths(loggers: list[Logger], report) -> list[Logger] | None:
    """Loggers in the order of their names. Where a site without logger names has depths that are no loggers of their own, they are one logger's
    measurements, and that is said. None, and reported, where such depths reach over more than DEPTHS_JOINED."""
    sites: dict[tuple, list[Logger]] = {}
    for one in loggers:
        sites.setdefault((one.site, one.logger), []).append(one)
    result, unclear = [], False
    for (site, logger), parts in sites.items():
        if len(parts) == 1 or _depths_apart(parts):
            result += parts
            continue
        for near in _near(parts):
            depths = [d for p in near for d in p.depths]
            low, high = (min(depths), max(depths)) if depths else (0, 0)
            pooled = any(p.depths and p.depths[1] > p.depths[0] for p in near)  # depths past MAX_DEPTHS, already put together
            if low == high if len(near) == 1 else not pooled and _depths_apart(near):
                result += near
                continue
            if high - low > DEPTHS_JOINED:
                unclear = True
                report.add("depths_unclear", FILE, row=int(min(p.rows[0] for p in near)), value=f"{site}, {low:g}–{high:g} m")
            elif high > low:
                report.add("depths_joined", FILE, level="note", row=int(min(p.rows[0] for p in near)), value=f"{site}, {low:g}–{high:g} m")
            times = np.concatenate([p.times for p in near])
            order = np.argsort(times, kind="stable")
            result.append(Logger(site, logger, [low, high] if depths else [], near[0].spot, times[order], np.concatenate([p.values for p in near])[order], np.concatenate([p.rows for p in near])[order]))
    return None if unclear else sorted(result, key=lambda one: (one.site, one.logger, one.depths))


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
                                                "options": list(UNITS)}]}))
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
