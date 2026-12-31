"""Satellite sea-surface temperature for the samples of a person's own dataset, once they allow it.

The person chooses one of SOURCES for a dataset. The usual one, MUR, is the product and rule used for
OCEAN's samples (assistant/fetch_sst.py): MUR SST v4.1 from NOAA CoastWatch, on the sample's UTC day, at
the nearest sea cell within about 5 km. The others are read the same way on their own grids. Products
differ, by a degree or so near a coast, so one dataset never holds temperatures from two of them.

What the server asked, NOAA's or NASA's, is sent: the day, and the place rounded to 0.01 degree (about 1 km). The nearest cell
is chosen here, so the exact place, sample ids, species and the account never leave OCEAN.

Lookups are asked for in small batches. Addresses are never logged: they hold the place and day.
"""
from __future__ import annotations

from concurrent.futures import FIRST_EXCEPTION, ThreadPoolExecutor, wait
import csv
from dataclasses import dataclass
from datetime import date, datetime, timedelta, timezone
import io
import json
import logging
import math
import time
from urllib.parse import quote, urlencode

import numpy as np
import requests

from api.user_data_checks import _number, parse_time
from api.user_data_sites import _read

logger = logging.getLogger("ocean.userdata")


@dataclass(frozen=True)
class Server:
    """A public server holding a product: one of NOAA's ERDDAP servers, or NASA's service (`granule`)."""
    url: str
    unit: str = "degree_C"
    east: bool = False  # longitudes run from 0 to 360, not from -180 to 180
    level: str = ""  # for a grid that has a depth too
    first: date = date.min  # the days it holds, where that is only a part
    last: date = date.max
    granule: str = ""  # NASA's name of one day's file
    apart: tuple[tuple[date, date], ...] = ()  # first and last days on which its values differ from the first server's, so it isn't asked


@dataclass(frozen=True)
class Source:
    """A daily sea-surface temperature. Each of `servers` has the same values; the next is asked when one doesn't answer or lacks the day."""
    servers: tuple[Server, ...]
    variable: str
    hour: str  # the time of day its days carry
    first: date
    edge: float  # degrees from the pole and the date line to the outermost cell
    reach: float = 0.055  # degrees, as for OCEAN's samples: a 0.05 box snapped to 0.01 cells
    settled: timedelta = timedelta(days=14)  # a newer day without values may still get them


MUR = "mur"
SOURCES = {
    # The second is NASA's own copy, read through its VEDA service, which needs no account. NASA made two periods anew, by up to
    # 1.3 °C, and NOAA kept the first version; OCEAN's samples have NOAA's.
    MUR: Source((Server("https://coastwatch.pfeg.noaa.gov/erddap/griddap/jplMURSST41.csv"),
                 Server("https://openveda.cloud/api/titiler-cmr/xarray/bbox/", granule="090000-JPL-L4_GHRSST-SSTfnd-MUR-GLOB-v02.0-fv04.1",
                        apart=((date(2020, 7, 1), date(2020, 8, 3)), (date(2023, 2, 24), date(2023, 2, 28))))), "analysed_sst", "09", date(2002, 6, 1), 0.01),
    # On other servers than the two others, so it can be there when they are not. Both hold Geo_Polar_Blended_Night-OSPO-L4-GLOB v2.0.
    "blended": Source((Server("https://oceanwatch.pifsc.noaa.gov/erddap/griddap/goes-poes-1d-ghrsst-RAN.csv", "degree_K", east=True),
                       Server("https://coastwatch.noaa.gov/erddap/griddap/noaacwBLENDEDCsstDaily.csv")), "analysed_sst", "12", date(2002, 9, 1), 0.025),
    # All three hold the final values of version v02r01, which come two to three weeks late. The second is NOAA's archive, the third its Atlantic laboratory.
    "oisst": Source((Server("https://coastwatch.pfeg.noaa.gov/erddap/griddap/ncdcOisst21Agg_LonPM180.csv", level="[(0.0)]"),
                     Server("https://www.ncei.noaa.gov/erddap/griddap/ncdc_oisst_v2_avhrr_by_time_zlev_lat_lon.csv", "Celsius", east=True, level="[(0.0)]",
                            first=date(2020, 2, 28)),
                     Server("https://erddap.aoml.noaa.gov/hdb/erddap/griddap/SST_OI_DAILY_1981_PRESENT_ML.csv", last=date(2024, 11, 27))),
                    "sst", "12", date(1981, 9, 1), 0.125, reach=0.25, settled=timedelta(days=60)),
}
MAX_SAMPLES = 5_000
MAX_LOOKUPS = 1_000  # different places and days in one dataset
BATCH = 24
SECONDS = 20  # to start the lookups of a batch; each may then take TIMEOUT
TIMEOUT = 15
CONNECT = 5  # a server that is down is noticed quickly
REST = 600  # seconds for which a server that didn't answer is asked only after the others
LATER = "later"
_silent: dict[str, float] = {}  # server: when it may be asked first again
# Shared by everyone, so that no server ever gets more than four requests at once from OCEAN.
_pool = ThreadPoolExecutor(max_workers=4, thread_name_prefix="satellite")


class TooMany(Exception):
    pass


def places(files: dict[str, bytes], zone: str | None) -> dict[str, tuple[float, float, date]]:
    """{sample_id: (lat, lon, UTC day)} of the water samples with coordinates."""
    read = _read(files, zone)
    found = {}
    for identifier, (_, when, record) in (read[0] if read else {}).items():
        lat, lon = _number(record.get("lat", "")), _number(record.get("lon", ""))
        if lat is not None and lon is not None:
            found[identifier] = (lat, lon, when.date())
    if len(found) > MAX_SAMPLES or len({_asked(*place) for place in found.values()}) > MAX_LOOKUPS:
        raise TooMany
    return found


def moved(files: dict[str, bytes], zone: str | None, rules: int) -> set[str]:
    """The samples whose day was another one under these older RULES: until 8, 00:00 behind a date was a time of day, and until 11 a time such as "5:30 AM" wasn't read."""
    read = _read(files, zone)
    found = set()
    for identifier, (_, when, record) in (read[0] if read else {}).items():
        written = rules < 9 and record.get("as_written") or record.get("day_only")
        if written and ((before := parse_time(written, zone)[0]) is None or before.date() != when.date()):
            found.add(identifier)
    return found


def _asked(lat: float, lon: float, day: date) -> tuple[float, float, date]:
    return round(lat, 2) + 0.0, round(lon, 2) + 0.0, day


def fetch(lat: float, lon: float, day: date, source: str = MUR) -> list[tuple[float, float, float]]:
    """The sea cells around a rounded place on one day: (lat, lon, °C).

    Raises when no server of the source answers, or when one that doesn't answer may still have a day the others lack.
    """
    of, answered, failed = SOURCES[source], False, None
    # A grid from 0 to 360 can't give both sides of Greenwich in one answer.
    able = [server for server in of.servers if server.first <= day <= server.last and not any(a <= day <= b for a, b in server.apart)
            and (not server.east or abs(lon) > of.reach + 0.005)]
    servers = sorted(able, key=lambda server: _silent.get(server.url, 0) > time.monotonic())
    for server in servers:
        try:
            cells = (_fetch_nasa if server.granule else _fetch)(server, lat, lon, day, source)
        except (requests.RequestException, ValueError, IndexError) as failure:
            _silent[server.url], failed = time.monotonic() + REST, failure
            logger.warning("satellite server %d of %s failed: %s", of.servers.index(server) + 1, source, _kind(failure))
            continue
        if cells is not None:
            return cells
        answered = True
    # Nothing found for a new day is asked again anyway; for an older one it would be kept for good.
    if failed and not (answered and day > datetime.now(timezone.utc).date() - of.settled):
        raise failed
    return []


def _kind(failure: Exception) -> str:
    """Only the kind of failure: the text of most errors holds the address, so the place and day."""
    return str(failure) if type(failure) is requests.HTTPError else type(failure).__name__


def _fetch(server: Server, lat: float, lon: float, day: date, source: str) -> list[tuple[float, float, float]] | None:
    """None when the server lacks that day; no cells when it has the day but no sea there."""
    of = SOURCES[source]
    around, top, side = of.reach + 0.005, 90 - of.edge, 180 - of.edge
    south, north = (min(max(lat + d, -top), top) for d in (-around, around))
    west, east = (min(max(lon + d, -side), side) for d in (-around, around))
    if server.east:
        west, east = west % 360, east % 360
    digits = 2 if source == MUR else 3
    query = f"{of.variable}[({day.isoformat()}T{of.hour}:00:00Z)]{server.level}[({south:.{digits}f}):({north:.{digits}f})][({west:.{digits}f}):({east:.{digits}f})]"
    answer = requests.get(server.url + "?" + quote(query, safe="():,-"), timeout=(CONNECT, TIMEOUT), allow_redirects=False)
    if answer.status_code == 404 and ("no matching results" in answer.text or day > datetime.now(timezone.utc).date() - of.settled):
        return None  # no data for that day; any other 404 is a server that has lost the product for now
    if answer.status_code != 200:
        raise requests.HTTPError("status %d" % answer.status_code)
    rows = list(csv.reader(io.StringIO(answer.text)))
    if not rows or [name for name in rows[0] if name not in ("zlev", "depth")] != ["time", "latitude", "longitude", of.variable] or rows[1][-1] != server.unit:
        raise ValueError("unexpected answer")
    # The server gives the nearest day it has; another day's temperature is not this sample's.
    zero, that_day = 273.15 if server.unit == "degree_K" else 0.0, [r for r in rows[2:] if r[0].startswith(day.isoformat())]
    return None if not that_day else [(float(r[-3]), float(r[-2]) - 360 * (float(r[-2]) > 180), round(float(r[-1]) - zero, 3)) for r in that_day if r[-1] not in ("", "NaN")]


def _fetch_nasa(server: Server, lat: float, lon: float, day: date, source: str) -> list[tuple[float, float, float]] | None:
    """The same cells from NASA's service: a small picture of the grid, one pixel for each cell, in kelvin."""
    around = 6  # cells of 0.01 degree on each side, as many as `_fetch` asks for
    south, north = (min(max(round(lat * 100) + d, -8999), 8999) for d in (-around, around))
    west, east = (min(max(round(lon * 100) + d, -17999), 17999) for d in (-around, around))
    high, wide = north - south + 1, east - west + 1
    box = ",".join(f"{edge / 1000:.3f}" for edge in (west * 10 - 5, south * 10 - 5, east * 10 + 5, north * 10 + 5))
    # Named by its file, so that no other day can come back.
    query = urlencode({"collection_concept_id": "C1996881146-POCLOUD", "granule_ur": f"{day:%Y%m%d}{server.granule}", "variables": SOURCES[source].variable})
    answer = requests.get(f"{server.url}{box}/{wide}x{high}.npy?{query}", timeout=(CONNECT, TIMEOUT), allow_redirects=False)
    if answer.status_code == 204:
        return None  # no file for that day
    if answer.status_code != 200:
        raise requests.HTTPError("status %d" % answer.status_code)
    if not answer.content.startswith(b"\x93NUMPY"):
        raise ValueError("unexpected answer")
    picture = np.load(io.BytesIO(answer.content), allow_pickle=False)
    if picture.shape != (2, high, wide):  # the values, and which of them count
        raise ValueError("unexpected answer")
    sea = np.isfinite(picture[0]) & (picture[1] != 0)
    if not ((picture[0][sea] > 265) & (picture[0][sea] < 315)).all():
        raise ValueError("unexpected unit")
    return [((north - row) / 100, (west + column) / 100, round(float(picture[0][row, column]) - 273.15, 3)) for row, column in np.argwhere(sea).tolist()]


def _km(lat1, lon1, lat2, lon2):
    a = (math.sin(math.radians(lat2 - lat1) / 2) ** 2
         + math.cos(math.radians(lat1)) * math.cos(math.radians(lat2)) * math.sin(math.radians(lon2 - lon1) / 2) ** 2)
    return 6371 * 2 * math.asin(math.sqrt(a))


def nearest(cells, lat: float, lon: float, source: str = MUR) -> list:
    """[°C, km away] of the nearest sea cell, or [None, None]."""
    reach = SOURCES[source].reach
    near = [(_km(lat, lon, a, b), value) for a, b, value in cells if abs(a - lat) <= reach and abs(b - lon) <= reach]
    if not near:
        return [None, None]
    distance, value = min(near)
    return [round(value, 3), round(distance, 2)]


def look_up(wanted: dict[str, tuple[float, float, date]], known: dict, source: str = MUR) -> tuple[dict, bool]:
    """One batch of what `known` doesn't have yet: ({sample_id: [°C, km] or "later"}, whether every lookup was answered).

    Days too new for the satellite product are asked again only once nothing else is left.
    """
    todo = [i for i in wanted if i not in known] or sorted((i for i in wanted if known[i] == LATER), key=lambda i: wanted[i][2])
    groups: dict[tuple, list[str]] = {}
    for identifier in todo:
        groups.setdefault(_asked(*wanted[identifier]), []).append(identifier)
    found, asked, today = {}, {}, datetime.now(timezone.utc).date()
    for place, identifiers in groups.items():
        if place[2] < SOURCES[source].first:
            found |= {i: [None, None] for i in identifiers}
        elif place[2] > today:
            found |= {i: LATER for i in identifiers}
        elif len(asked) < BATCH:
            asked[_pool.submit(fetch, *place, source)] = place
    end = time.monotonic() + SECONDS
    wait(asked, timeout=SECONDS, return_when=FIRST_EXCEPTION)  # after one failure no new lookup is started
    for future in asked:
        future.cancel()  # one not started yet waits for the next batch
    failures = set()
    answered = True
    for future, place in asked.items():
        if future.cancelled():
            continue
        try:
            cells = future.result(timeout=max(0.0, end + TIMEOUT - time.monotonic()))
        except (requests.RequestException, ValueError, IndexError, TimeoutError) as failure:
            answered = False
            failures.add(_kind(failure))
            continue
        for identifier in groups[place]:
            found[identifier] = LATER if not cells and place[2] > today - SOURCES[source].settled else nearest(cells, *wanted[identifier][:2], source)
    if failures:
        logger.warning("satellite lookups failed (%s): %s", source, ", ".join(sorted(failures)))
    return found, answered


def progress(wanted, known, source: str = MUR) -> dict:
    values = [known[i] for i in wanted if i in known]
    return {"source": source, "total": len(wanted), "done": len(values), "later": values.count(LATER),
            "found": sum(value != LATER and value[0] is not None for value in values)}


def dumps(known: dict) -> bytes:
    return json.dumps(known, ensure_ascii=False, separators=(",", ":")).encode()


def found(content: bytes | None) -> dict[str, list]:
    """{sample_id: [°C, km away]} from what is stored, for the samples that have a value."""
    return {i: value for i, value in json.loads(content or b"{}").items() if value != LATER and value[0] is not None}


def temperatures(content: bytes | None) -> dict[str, float]:
    return {i: value[0] for i, value in found(content).items()}
