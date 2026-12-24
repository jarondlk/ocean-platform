"""Satellite sea-surface temperature for the samples of a person's own dataset, once they allow it.

Same product and rule as for OCEAN's samples (assistant/fetch_sst.py): MUR SST v4.1 from NOAA
CoastWatch, on the sample's UTC day, at the nearest sea cell within about 5 km. What NOAA's server
is sent: the day, and the place rounded to 0.01 degree (about 1 km). The nearest cell is chosen
here, so the exact place, sample ids, species and the account never leave OCEAN.

Lookups are asked for in small batches. Addresses are never logged: they hold the place and day.
"""
from __future__ import annotations

from concurrent.futures import FIRST_EXCEPTION, ThreadPoolExecutor, wait
import csv
from datetime import date, datetime, timedelta, timezone
import io
import json
import logging
import math
import time

import requests

from api.user_data_checks import _number
from api.user_data_sites import _read

logger = logging.getLogger("ocean.userdata")
ERDDAP = "https://coastwatch.pfeg.noaa.gov/erddap/griddap/jplMURSST41.csv"
FIRST_DAY = date(2002, 6, 1)
SETTLED = timedelta(days=14)  # a newer day without values may still get them
REACH = 0.055  # degrees, as for OCEAN's samples: a 0.05 box snapped to 0.01 cells
MAX_SAMPLES = 5_000
MAX_LOOKUPS = 1_000  # different places and days in one dataset
BATCH = 24
SECONDS = 20  # to start the lookups of a batch; each may then take TIMEOUT
TIMEOUT = 15
CONNECT = 5  # a server that is down is noticed quickly
LATER = "later"
# Shared by everyone, so that NOAA's server never gets more than four requests at once from OCEAN.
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


def _asked(lat: float, lon: float, day: date) -> tuple[float, float, date]:
    return round(lat, 2) + 0.0, round(lon, 2) + 0.0, day


def fetch(lat: float, lon: float, day: date) -> list[tuple[float, float, float]]:
    """The sea cells around a rounded place on one day: (lat, lon, °C). Raises when the server doesn't answer."""
    south, north = (min(max(lat + d, -89.99), 89.99) for d in (-0.06, 0.06))
    west, east = (min(max(lon + d, -179.99), 180.0) for d in (-0.06, 0.06))
    query = f"analysed_sst[({day.isoformat()}T09:00:00Z)][({south:.2f}):({north:.2f})][({west:.2f}):({east:.2f})]"
    answer = requests.get(ERDDAP + "?" + query, timeout=(CONNECT, TIMEOUT), allow_redirects=False)
    if answer.status_code == 404:  # no data for that day
        return []
    if answer.status_code != 200:
        raise requests.HTTPError("status %d" % answer.status_code)
    rows = list(csv.reader(io.StringIO(answer.text)))
    if not rows or rows[0] != ["time", "latitude", "longitude", "analysed_sst"]:
        raise ValueError("unexpected answer")
    # The server gives the nearest day it has; another day's temperature is not this sample's.
    return [(float(r[1]), float(r[2]), float(r[3])) for r in rows[2:] if r[0].startswith(day.isoformat()) and r[3] not in ("", "NaN")]


def _km(lat1, lon1, lat2, lon2):
    a = (math.sin(math.radians(lat2 - lat1) / 2) ** 2
         + math.cos(math.radians(lat1)) * math.cos(math.radians(lat2)) * math.sin(math.radians(lon2 - lon1) / 2) ** 2)
    return 6371 * 2 * math.asin(math.sqrt(a))


def nearest(cells, lat: float, lon: float) -> list:
    """[°C, km away] of the nearest sea cell, or [None, None]."""
    near = [(_km(lat, lon, a, b), value) for a, b, value in cells if abs(a - lat) <= REACH and abs(b - lon) <= REACH]
    if not near:
        return [None, None]
    distance, value = min(near)
    return [round(value, 3), round(distance, 2)]


def look_up(wanted: dict[str, tuple[float, float, date]], known: dict) -> tuple[dict, bool]:
    """One batch of what `known` doesn't have yet: ({sample_id: [°C, km] or "later"}, whether every lookup was answered).

    Days too new for the satellite product are asked again only once nothing else is left.
    """
    todo = [i for i in wanted if i not in known] or sorted((i for i in wanted if known[i] == LATER), key=lambda i: wanted[i][2])
    groups: dict[tuple, list[str]] = {}
    for identifier in todo:
        groups.setdefault(_asked(*wanted[identifier]), []).append(identifier)
    found, asked, today = {}, {}, datetime.now(timezone.utc).date()
    for place, identifiers in groups.items():
        if place[2] < FIRST_DAY:
            found |= {i: [None, None] for i in identifiers}
        elif place[2] > today:
            found |= {i: LATER for i in identifiers}
        elif len(asked) < BATCH:
            asked[_pool.submit(fetch, *place)] = place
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
            # Only the kind of failure: the text of most errors holds the address, so the place and day.
            failures.add(str(failure) if type(failure) is requests.HTTPError else type(failure).__name__)
            continue
        for identifier in groups[place]:
            found[identifier] = LATER if not cells and place[2] > today - SETTLED else nearest(cells, *wanted[identifier][:2])
    if failures:
        logger.warning("satellite lookups failed: %s", ", ".join(sorted(failures)))
    return found, answered


def progress(wanted, known) -> dict:
    values = [known[i] for i in wanted if i in known]
    return {"total": len(wanted), "done": len(values), "later": values.count(LATER),
            "found": sum(value != LATER and value[0] is not None for value in values)}


def dumps(known: dict) -> bytes:
    return json.dumps(known, ensure_ascii=False, separators=(",", ":")).encode()


def temperatures(content: bytes | None) -> dict[str, float]:
    """{sample_id: °C} from what is stored."""
    return {i: value[0] for i, value in json.loads(content or b"{}").items() if value != LATER and value[0] is not None}
