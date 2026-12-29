"""Station pages for CTD casts: plain summaries computed from the built tables.

Read-only and deterministic: no model is involved. A station is an area and a station name
together ("Onagawa:s1"), because different areas use the same names. Values are shown as
recorded and are not quality-checked, with one exception: 99999, which the files hold where
an instrument gave no reading, counts as missing.

CtdPages takes any pair of tables with these columns, so another set of casts can be shown the
same way with its own units, limits and sources:
- casts:    cast_id, area, station, date
- profiles: cast_id, depth (metres), and one column per measurement
"""
from __future__ import annotations

from functools import cached_property
import re

import pandas as pd

from assistant.edna_pages import _day, _num
from assistant.tools import LIMITS, NO_READING, SOURCES, OceanData

# Measurement columns in the order they are shown, with the unit the source states.
# None: the source files do not say, and the page says so rather than guessing.
UNITS = {"temperature_c": "°C", "salinity": None, "do_percent": "%", "do_mg_l": "mg/L", "chl_a": None,
         "turbidity": None, "sigma_t": None, "density": None, "pH": None}
NEAR_SURFACE_M = 2.0  # deep enough for several readings in every cast, including the shallowest station (1.3 m)


def station_id(area: str, station: str) -> str:
    return f"{area}:{station}"


def _natural(text: str) -> list:
    """Sort key that puts s2 before s11."""
    return [(0, int(part), "") if part.isdigit() else (1, 0, part.lower()) for part in re.split(r"(\d+)", text) if part]


class CtdPages:
    def __init__(self, casts: pd.DataFrame, profiles: pd.DataFrame, units: dict[str, str | None] = UNITS,
                 limits: tuple[str, ...] = (), sources: tuple[dict, ...] = ()):
        self.measures = [m for m in units if m in profiles.columns]
        self.units, self.limits, self.sources = units, list(limits), list(sources)
        self._casts, self._profiles = casts, profiles

    @classmethod
    def ocean(cls, data: OceanData) -> CtdPages:
        return cls(data.casts, data.profiles, limits=tuple(LIMITS["ctd"]), sources=(SOURCES["ctd"],))

    @cached_property
    def profiles(self) -> pd.DataFrame:
        """Readings in recorded order, with "no reading" codes as missing."""
        frame = self._profiles[["cast_id", "depth", *self.measures]].copy()
        frame[self.measures] = frame[self.measures].mask(frame[self.measures] == NO_READING)
        return frame

    @cached_property
    def _by_cast(self) -> dict[str, pd.DataFrame]:
        return dict(tuple(self.profiles.groupby("cast_id", sort=False)))

    @cached_property
    def casts(self) -> pd.DataFrame:
        """One row per cast: station, date, depths and the number of readings of each measurement."""
        grouped = self.profiles.groupby("cast_id")
        depths = grouped.depth.agg(depth_min="min", depth_max="max", readings="size")
        frame = self._casts[["cast_id", "area", "station", "date"]].merge(depths, left_on="cast_id", right_index=True)
        frame = frame.merge(grouped[self.measures].count(), left_on="cast_id", right_index=True)
        frame["station_id"] = [station_id(a, s) for a, s in zip(frame.area, frame.station)]
        return frame.sort_values(["date", "cast_id"], ignore_index=True)

    @cached_property
    def _station_rows(self) -> dict[str, dict]:
        rows = {}
        for sid, part in self.casts.groupby("station_id"):
            rows[sid] = {
                "id": sid, "area": part.area.iloc[0], "station": part.station.iloc[0], "casts": int(len(part)),
                "readings": int(part.readings.sum()), "first": _day(part.date.min()), "last": _day(part.date.max()),
                "depth_min": _num(part.depth_min.min(), 2), "depth_max": _num(part.depth_max.max(), 2),
                "measures": [{"id": m, "unit": self.units[m], "casts": int((part[m] > 0).sum())}
                             for m in self.measures if (part[m] > 0).any()],
            }
        return dict(sorted(rows.items(), key=lambda item: (item[1]["area"], _natural(item[1]["station"]))))

    # -- pages ------------------------------------------------------------
    def stations(self) -> dict:
        c, rows = self.casts, list(self._station_rows.values())
        return {"coverage": {"casts": int(len(c)), "stations": len(rows), "areas": len({r["area"] for r in rows}),
                             "first": _day(c.date.min()), "last": _day(c.date.max())},
                "stations": rows, "limits": self.limits, "sources": self.sources}

    def station(self, sid: str) -> dict | None:
        info = self._station_rows.get(sid)
        if info is None:
            return None
        part = self.casts[self.casts.station_id == sid]
        measures = [m["id"] for m in info["measures"]]
        return {
            **info,
            "cast_list": [{"id": r["cast_id"], "date": _day(r["date"]), "depth_max": _num(r["depth_max"], 2),
                           "readings": int(r["readings"]), "measures": [m for m in measures if r[m] > 0]}
                          for r in part.to_dict("records")],
            "near_surface": {"depth_m": NEAR_SURFACE_M, "series": {m: self._near_surface(part, m) for m in measures}},
            "limits": self.limits, "sources": self.sources,
        }

    def _digits(self, measure: str) -> int:
        return 6 if self.units[measure] == "g/cm³" else 4  # seawater differs only from the third decimal on

    def _near_surface(self, casts: pd.DataFrame, measure: str) -> list[dict]:
        """One point per cast, oldest first. A cast without a reading stays in the list with n = 0.

        The median, because the first reading is often taken partly out of the water.
        """
        digits = self._digits(measure)
        shallow = self._shallow.reindex(casts.cast_id)[measure]
        return [{"cast": cast_id, "date": _day(date), "n": int(n) if n == n else 0, "median": _num(median, digits), "min": _num(low, digits), "max": _num(high, digits)}
                for cast_id, date, n, median, low, high in zip(casts.cast_id, casts.date, shallow["count"], shallow["median"], shallow["min"], shallow["max"])]

    @cached_property
    def _shallow(self) -> pd.DataFrame:
        """For each cast and measurement: the number, median, lowest and highest of the readings near the surface."""
        near = self.profiles[self.profiles.depth <= NEAR_SURFACE_M]
        return near.groupby("cast_id")[self.measures].agg(["count", "median", "min", "max"])

    def cast(self, sid: str, cast_id: str) -> dict | None:
        """Every reading of one cast, in recorded order (a few casts go down and come back up)."""
        found = self.casts[(self.casts.station_id == sid) & (self.casts.cast_id == cast_id)]
        if found.empty:
            return None
        rows, row = self._by_cast[cast_id], found.iloc[0]
        measures = [m for m in self.measures if row[m] > 0]
        return {
            "station": sid, "id": cast_id, "date": _day(row.date), "readings": int(row.readings),
            "one_way": bool(rows.depth.is_monotonic_increasing),
            "depth": [_num(d, 3) for d in rows.depth],
            "measures": [{"id": m, "unit": self.units[m], "readings": int(row[m]),
                          "values": [_num(v, self._digits(m)) for v in rows[m]]} for m in measures],
        }
