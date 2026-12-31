"""Chat tools for the datasets a person switched on for Ask OCEAN.

One `OwnTools` is made per question, for one person, and thrown away afterwards; nothing here is
shared or cached between people. The caller (api/user_data_chat.py) decides which datasets belong
to the person and reads them. Counting is done by the same code as for OCEAN's data, so the rules
are the same, but every result is labelled with the dataset it came from, and datasets are never
added to each other or to OCEAN's numbers. eDNA, CTD and temperature logger datasets have their own lookups, and only
those for the kinds of data the person switched on are offered to the model.
"""
from __future__ import annotations

from collections.abc import Callable
from dataclasses import dataclass
from functools import cached_property
import math

import pandas as pd

from assistant.ctd_pages import UNITS as OCEAN_UNITS
from assistant.edna_pages import site_id
from assistant.tools import CELLS, LIMITS, MAX_ROWS, SEASONS, SIMILAR, SOURCES, Tools, _clean, _listed, _name, _records, _whole, last_day, similar_names

SOURCE_PREFIX = "my-data-"
# The products satellite temperatures can come from, by the names of api/user_data_satellite.py.
SATELLITE_PRODUCTS = {
    "mur": SOURCES["sst"] | {"name": "MUR SST v4.1 (JPL), daily 0.01°, via NOAA CoastWatch ERDDAP or NASA VEDA"},
    "blended": {"name": "NOAA Geo-Polar Blended SST, daily 0.05°, via NOAA OceanWatch and CoastWatch ERDDAP",
                "url": "https://oceanwatch.pifsc.noaa.gov/erddap/griddap/goes-poes-1d-ghrsst-RAN.html"},
    "oisst": {"name": "NOAA OISST v2.1, daily 0.25°, via NOAA ERDDAP servers",
              "url": "https://coastwatch.pfeg.noaa.gov/erddap/griddap/ncdcOisst21Agg_LonPM180.html"},
}
MAX_DATASETS_SHOWN = 5
OWN_LIMITS = [
    "These are the person's own files as uploaded. OCEAN has not reviewed them.",
    *LIMITS["edna"][:4],
    "Names marked not_matched were not found in OCEAN's list of taxa, so OCEAN's data says nothing about them; that is not a zero.",
]
SST_LIMITS = [
    "Satellite temperature is the named product's daily value for the sample's UTC day at the nearest sea cell, not a measurement of the water sampled; the two can differ, especially in bays and rivers.",
    "Samples without a satellite value are left out and counted under samples_without_satellite_value: not looked up yet, no sea cell near enough, or no data for that day.",
]
COMPARE_LIMITS = [
    "The person's samples and OCEAN's may differ in method, sampling effort, season and year, so a difference in detection frequency is not proof of a real difference.",
    CELLS,
]
CONTROLS = ("The dataset has this many samples marked as negative controls. They are left out of every lookup, so you can't see their names or what was found in them: "
            "say so when asked about controls, and never say that there is none, that a control was clean, or that another sample may be one.")
NAME_MISSING = ("No detection in this dataset has this name, in any sample. Say so instead of a bare zero: it wasn't detected, or the file writes it differently "
                "(another spelling, or a common instead of a scientific name).")
COMPARE_COUNTING = ("Counted the same way on both sides, with a taxon and without: a name counts every detection with it or inside it, "
                    "so a genus or family includes the species in it, and one detection can count under several names.")
CTD_LIMITS = [
    "These are the person's own files as uploaded. OCEAN has not reviewed them.",
    "Values are as recorded, in the unit given, and are not converted or corrected. Marks for no value and values the sea can't have are left out and counted under left_out.",
    "A mean covers every depth, station and cast in its group, so groups measured at other depths or stations are not directly comparable.",
    "A difference between these casts and OCEAN's may come from the instrument and its calibration, the depth, the season or the place, so it is not proof of a real difference.",
]
LOGGER_LIMITS = [
    "These are the person's own files as uploaded. OCEAN has not reviewed them.",
    "Values the sea can't have are left out. All others are included, also from days when a logger may have been out of the water, such as when it was set out or taken in.",
    "Each logger is one point at one depth, so it does not show how warm the water is elsewhere at the site.",
]
LOGGER_GROUPS, LOGGERS_SHOWN = 150, 20  # days or months in one answer, shared between the datasets and loggers asked about
# The person's measurements under the names and units of OCEAN's ctd_profiles.
OCEAN_VARIABLES = {"temperature": "temperature_c", "salinity": "salinity", "oxygen": "do_mg_l", "oxygen_saturation": "do_percent", "chlorophyll": "chl_a",
                   "turbidity": "turbidity", "density": "density", "sigma_t": "sigma_t", "ph": "pH"}
CTD_GROUPS = {"month": 120, "cast": 60, "depth": 60}  # the most groups in one result
SAMPLE_COLUMNS = ["sample_id", "project", "site", "site_code", "collected_utc", "lat", "lon", "water_temp_c", "salinity",
                  "is_control", "source_url", "sst_c", "distance_km"]
DETECTION_COLUMNS = ["sample_id", "taxon", "written", "rank", "family", "genus", "species", "reads", "copies_per_ml", "not_matched"]


class Unavailable(Exception):
    """The dataset was removed or switched off while the answer was being written."""


class Frames:
    """One dataset's water samples and detections, in the shape of OCEAN's tables."""

    def __init__(self, samples: list[dict], detections: list[dict], sst_source: str | None = None, controls: int | None = None):
        self.sst_source = sst_source  # one of SATELLITE_PRODUCTS; None: no temperatures were looked up
        self.controls = controls  # negative controls in the file, which are not among the samples; None: not known
        frame = pd.DataFrame(samples, columns=SAMPLE_COLUMNS)
        frame["collected_utc"] = pd.to_datetime(frame.collected_utc, utc=True)
        for column in ("lat", "lon", "water_temp_c", "salinity", "sst_c", "distance_km"):
            frame[column] = pd.to_numeric(frame[column])
        frame["month"], frame["year"] = frame.collected_utc.dt.month, frame.collected_utc.dt.year
        frame["season"] = frame.month.map(SEASONS)
        self.samples = frame.astype({"is_control": bool})
        self.detections = pd.DataFrame(detections, columns=DETECTION_COLUMNS).astype({"not_matched": bool})


class Casts:
    """One CTD dataset. `read` gives one measurement's values in the order of `rows`, and whether each cell was only a mark for no value."""

    def __init__(self, casts: list[dict], rows: list[tuple], units: dict[str, str], read: Callable[[str], tuple[list, list]]):
        frame = pd.DataFrame(casts, columns=["cast", "station", "date", "lat", "lon", "depths", "max_depth"])
        frame["date"] = pd.to_datetime(frame.date)
        self.casts = frame.astype({"lat": float, "lon": float})
        rows = pd.DataFrame(rows, columns=["cast", "depth"])
        known = frame.set_index("cast")
        self.rows = rows.assign(station=rows.cast.map(known.station), date=rows.cast.map(known.date))
        self.units, self._read, self._values = units, read, {}

    def values(self, measurement: str) -> pd.DataFrame:
        """Every row with this measurement's `value` (missing if left out) and `blank` (the cell held no value at all)."""
        if measurement not in self._values:
            value, blank = self._read(measurement)
            self._values[measurement] = self.rows.assign(value=pd.to_numeric(pd.Series(value, index=self.rows.index, dtype=object)), blank=blank)
        return self._values[measurement]

    @property
    def measurements(self) -> list[dict]:
        return [{"variable": name, "unit": unit or "no unit"} for name, unit in self.units.items()]


class Loggers:
    """One temperature logger dataset. `daily` gives the days of one of `loggers`, by its position, counted in the time zone `zone`."""

    def __init__(self, loggers: list[dict], daily: Callable[[int], dict], zone: str):
        self.loggers, self.daily, self.zone = loggers, daily, zone

    @staticmethod
    def about(one: dict) -> dict:
        low, high = one["depths"] or (None, None)
        return {"site": one["site"], "logger": one["logger"] or None, "depth_m": low if low == high else f"{low:g}-{high:g}"}


def _same(text: str) -> str:
    """A site name for comparing: letter case and the kind or number of spaces don't matter."""
    return " ".join(str(text).split()).casefold()


class _Counts(Tools):
    WHOLE = ""
    COUNTRY_NOTE = "read as no filter by place: every sample is included, also any taken outside Japan."

    def _exact_site(self, place):
        # The person's own names as they wrote them: a year in front is part of the name.
        return self.data.samples.site.map(_same) == _same(place)

    def _sites(self, frame):
        return frame

    @staticmethod
    def _named_mask(frame, taxon):
        return Tools._named_mask(frame, taxon) | (frame.written.map(_name) == _name(taxon))

    @staticmethod
    def _taxon_mask(frame, taxon):
        # The name as the person wrote it finds the same rows as OCEAN's name for it.
        return Tools._taxon_mask(frame, taxon) | (frame.written.map(_name) == _name(taxon))

    def _name_known(self, taxon) -> bool:
        return True  # counted as zero, with NAME_MISSING beside it


@dataclass
class OwnDataset:
    id: str
    name: str
    method: str
    load: Callable[[], Frames | Casts | Loggers]
    kind: str = "edna"
    satellite: bool = False  # whether satellite temperatures were found for any of its samples

    @cached_property
    def counts(self) -> _Counts:
        return _Counts(self.load())

    @cached_property
    def ctd(self) -> Casts:
        return self.load()

    @cached_property
    def logger(self) -> Loggers:
        return self.load()

    @property
    def source(self) -> dict:
        return {"name": self.name, "url": None, "id": SOURCE_PREFIX + self.id}


def _product(d: OwnDataset) -> dict | None:
    return SATELLITE_PRODUCTS.get(d.counts.data.sst_source)


def _controls(d: OwnDataset) -> dict:
    """What to tell the model about negative controls, which no lookup of the person's data includes."""
    n = d.counts.data.controls
    if not n:
        return {} if n is None else {"negative_controls": 0}
    return {"negative_controls": n, "negative_controls_note": CONTROLS}


def _km(lat, lon, lats, lons):
    """Great-circle distance from one point to many, in km."""
    def one(a, b):
        h = (math.sin(math.radians(a - lat) / 2) ** 2
             + math.cos(math.radians(lat)) * math.cos(math.radians(a)) * math.sin(math.radians(b - lon) / 2) ** 2)
        return 6371 * 2 * math.asin(math.sqrt(min(1.0, h)))
    return [one(a, b) for a, b in zip(lats, lons)]


def _named(names, wanted: str, word: str) -> tuple[str | None, dict]:
    """The one of the person's stations or sites meant, and what to tell the model: which was used, or why there is none."""
    same = {name: _same(name) for name in names}
    found = [n for n, s in same.items() if s == _same(wanted)] or [n for n, s in same.items() if _same(wanted) in s]
    if len(found) != 1:
        return None, _listed({"error": f"Several of your {word}s match; name one." if found else f"No {word} of yours matches."},
                             f"your_{word}s", sorted(found or same), 30, "the first 30 names by alphabet")
    return found[0], {word: found[0]}


def _at(frame: pd.DataFrame, station: str | None, date_from: str | None, date_to: str | None) -> tuple[pd.DataFrame, dict]:
    """The rows of one station and period, and what to tell the model: which station was used, or why there is none."""
    told = {}
    if station:
        found, told = _named(frame.station.unique(), station, "station")
        if found is None:
            return frame[:0], told
        frame = frame[frame.station == found]
    if date_from:
        frame = frame[frame.date >= pd.Timestamp(date_from)]
    if date_to:
        frame = frame[frame.date <= last_day(date_to)]
    return frame, told


def _day(time) -> str | None:
    return None if pd.isna(time) else str(pd.Timestamp(time).date())


def _ocean_variable(name: str, unit: str) -> dict:
    """What to ask OCEAN's ctd_profiles for beside this measurement, or that there is nothing in the same unit."""
    other = "do_percent" if name == "oxygen" and unit == "%" else OCEAN_VARIABLES.get(name)
    if other is None:
        return {"note": "OCEAN's CTD data does not have this measurement."}
    stated = OCEAN_UNITS[other]
    if stated and stated != unit:
        also = " and as a saturation in %" if name == "oxygen" else ""
        return {"note": f"OCEAN records this in {stated}{also}, not in {unit or 'the same unit'}, so the numbers can't be compared."}
    return {"ctd_profiles_variable": other, "unit": stated or ("no unit" if name == "ph" else "not stated in OCEAN's files, so it may differ")}


def _inside_counts(det: pd.DataFrame) -> dict[str, int]:
    """For every name (lower case) the samples with a detection of it or inside it, as Tools._taxon_mask counts one name."""
    names = pd.concat([pd.DataFrame({"sample_id": det.sample_id, "name": det[column].str.lower()}) for column in ("taxon", "species", "genus", "family")])
    return names.groupby("name").sample_id.nunique().to_dict()


def _by_depth(groups: pd.DataFrame) -> dict:
    """How the means change from the surface down, so that this is not left to the model to judge."""
    means = groups["mean"].tolist()
    steps = [b - a for a, b in zip(means, means[1:])]
    if not steps:
        return {}
    way = ("same in every band" if not any(steps) else "lower or equal in each deeper band" if max(steps) <= 0
           else "higher or equal in each deeper band" if min(steps) >= 0 else "no steady change: it goes both down and up with depth")
    return {"change_with_depth": {"means": way, "highest_mean_at": groups.depth[means.index(max(means))], "lowest_mean_at": groups.depth[means.index(min(means))]}}


class OwnTools:
    def __init__(self, datasets: list[OwnDataset], ocean: Tools):
        self.datasets, self.ocean = datasets, ocean
        self.edna, self.ctd, self.logger = (sum(d.kind == kind for d in datasets) for kind in ("edna", "ctd", "logger"))
        self.satellite = any(d.satellite for d in datasets)
        names = ("my_datasets", *(EDNA_TOOLS if self.edna else ()), *(SST_TOOLS if self.satellite else ()), *(CTD_TOOLS if self.ctd else ()), *(LOGGER_TOOLS if self.logger else ()))
        self.functions = {name: getattr(self, name) for name in names}
        # What the model is told a lookup does, where its docstring speaks of eDNA only.
        self.descriptions = {"my_datasets": "The person's own datasets switched on for this chat, each with its type. eDNA: samples, dates, sites with coordinates, "
                                            "taxa and method. CTD: casts, dates, stations, depths, measurements with their units, and method."
                                            + (" Temperature loggers: sites, loggers, dates, depths, range and average, and method." if self.logger else "")} if self.ctd or self.logger else {}

    # -- helpers ---------------------------------------------------------
    def _picked(self, dataset: str | None, kind: str | None) -> tuple[list[OwnDataset], dict | None]:
        """The datasets of this kind (None: of any) with this name (None: all)."""
        wanted = " ".join((dataset or "").split()).casefold()
        fitting = [d for d in self.datasets if kind in (None, d.kind)]
        if not wanted:
            return fitting, None

        def named(among):
            return [d for d in among if d.name.casefold() == wanted] or [d for d in among if wanted in d.name.casefold()]
        if found := named(fitting):
            return found, None
        holds = {"edna": ("eDNA samples", "my_samples or my_detection_frequency"), "ctd": ("CTD casts", "my_casts or my_ctd_profiles"),
                 "logger": ("temperature logger data", "my_logger_temperature")}
        other = named(self.datasets) if kind else []
        return [], {"error": f"This dataset holds {holds[other[0].kind][0]}, not {holds[kind][0]}. Use {holds[other[0].kind][1]}." if other else "No dataset with this name is switched on for chat.",
                    "datasets_available": [d.name for d in fitting]}

    def _each(self, dataset: str | None, work, limits=OWN_LIMITS, kind: str | None = "edna") -> dict:
        """Run `work` on each dataset asked for. Results stay apart, each under its dataset's name."""
        picked, problem = self._picked(dataset, kind)
        if problem:
            return problem
        results, sources, products = [], [], []
        for d in picked[:MAX_DATASETS_SHOWN]:
            try:
                found = work(d)
            except Unavailable:
                found = {"error": "This dataset can't be read right now. It may have been switched off or deleted."}
            for unused in ("sources", "limits"):
                found.pop(unused, None)
            if product := found.pop("satellite", None):
                found["satellite_product"] = product["name"]
                products += [product] if product not in products else []
            results.append({"dataset": d.name, **found})
            sources.append(d.source)
        left = [d.name for d in picked[MAX_DATASETS_SHOWN:]]
        out = {"data_from": "the person's own datasets, not OCEAN's data", "datasets": results}
        if left:
            out["not_shown"] = {"datasets": left, "note": "Ask for one of these by name."}
        if all(r.get("error") for r in results):  # reported as a failed lookup
            out["error"] = results[0]["error"]
        return {**out, "limits": limits + [x for x in SST_LIMITS if products and x not in limits], "sources": sources + products}

    @staticmethod
    def _notes(result: dict) -> dict:
        result["notes"] = [n.replace("ANEMONE site names", "the dataset's own site names") for n in result.get("notes", [])]
        return result

    @staticmethod
    def _unnamed(d: OwnDataset, taxon: str | None, result: dict) -> dict:
        """The result, with a remark if no detection anywhere in the dataset has the name asked for."""
        det = d.counts.data.detections
        if taxon and not _Counts._taxon_mask(det, taxon).any():
            similar = similar_names(taxon, pd.unique(pd.concat([det.taxon, det.written, det.genus, det.family])))
            result["name_not_in_dataset"] = NAME_MISSING + (" " + SIMILAR.format(", ".join(similar)) if similar else "")
        return result

    # -- tools ------------------------------------------------------------
    def my_datasets(self) -> dict:
        """The person's own datasets switched on for this chat: samples, dates, sites with coordinates, taxa and method."""
        def work(d):
            if d.kind == "ctd":
                return self._ctd_overview(d)
            if d.kind == "logger":
                return self._logger_overview(d)
            data = d.counts.data
            s, det = data.samples, data.detections
            sites = (s.groupby("site").agg(samples=("sample_id", "size"), lat=("lat", "median"), lon=("lon", "median"),
                                           first=("collected_utc", "min"), last=("collected_utc", "max"))
                     .reset_index().sort_values(["samples", "site"], ascending=[False, True]))
            product = _product(d)
            cut = _listed({}, "taxa_not_matched", sorted(det[det.not_matched].taxon.unique().tolist()), 30, "the first 30 names by alphabet")
            _listed(cut, "sites", sites, 30, "the sites with the most samples")
            return {**({"satellite_temperature": {"product": product["name"], "samples_with_value": int(s.sst_c.notna().sum())}} if product else {}),
                    "samples": len(s), **_controls(d), "samples_without_detections": int((~s.sample_id.isin(det.sample_id)).sum()),
                    "first": str(s.collected_utc.min().date()) if len(s) else None,
                    "last": str(s.collected_utc.max().date()) if len(s) else None,
                    "taxa": int(det.taxon.nunique()), **cut,
                    "site_count": len(sites), "method_as_described_by_the_person": d.method or None}
        return self._each(None, work, [*dict.fromkeys([*(OWN_LIMITS if self.edna else ()), *(CTD_LIMITS if self.ctd else ()), *(LOGGER_LIMITS if self.logger else ())])], None)

    @staticmethod
    def _ctd_overview(d: OwnDataset) -> dict:
        casts = d.ctd.casts
        stations = (casts.groupby("station").agg(casts=("cast", "size"), lat=("lat", "median"), lon=("lon", "median"), first=("date", "min"),
                                                 last=("date", "max"), max_depth_m=("max_depth", "max"))
                    .reset_index().sort_values(["casts", "station"], ascending=[False, True]))
        return {"type": "CTD casts", "casts": len(casts), "first": _day(casts.date.min()), "last": _day(casts.date.max()),
                "max_depth_m": _clean(float(casts.max_depth.max())), "measurements": d.ctd.measurements, "station_count": len(stations),
                **_listed({}, "stations", [{**row, "first": _day(row["first"]), "last": _day(row["last"])} for row in _records(stations, len(stations))],
                          30, "the stations with the most casts"),
                "method_as_described_by_the_person": d.method or None}

    @staticmethod
    def _logger_overview(d: OwnDataset) -> dict:
        found = d.logger.loggers
        return {"type": "temperature loggers", "loggers": len(found), "sites": len({one["site"] for one in found}), "first": min(one["first"] for one in found),
                "last": max(one["last"] for one in found), "unit": "°C", "days_counted_in": d.logger.zone,
                **_listed({}, "each_logger", [{**Loggers.about(one), **{k: one[k] for k in ("lat", "lon", "first", "last", "readings", "mean", "min", "max")}} for one in found],
                          30, "the first 30 loggers by site"),
                "method_as_described_by_the_person": d.method or None}

    def my_samples(self, dataset: str | None = None, place: str | None = None, date_from: str | None = None,
                   date_to: str | None = None, months: list[int] | None = None, years: list[int] | None = None,
                   limit: int = 20) -> dict:
        """The person's own water samples matching site (or named area) and time filters, with water temperature and salinity if recorded (and the average of the recorded water temperatures), and satellite temperature if looked up."""
        def work(d):
            result = self._notes(d.counts.list_samples(place, date_from, date_to, months, years, False, limit))
            taxa = d.counts.data.detections.groupby("sample_id").taxon.nunique()  # two spellings of one species count once
            product = _product(d)
            for row in result["samples"]:
                row["taxa_detected"] = int(taxa.get(row["sample_id"], 0))
                sst, km = row.pop("sst_c"), row.pop("distance_km")
                if product:
                    row.update(satellite_sst_c=sst, satellite_cell_km=km)
                for absent in ("is_control", "source_url"):
                    row.pop(absent)
            return {**result, **_controls(d), "days_counted_in": "UTC", "satellite": product}
        return self._each(dataset, work)

    def my_sample_taxa(self, sample_id: str, dataset: str | None = None) -> dict:
        """Taxa detected in one of the person's own samples, with read counts."""
        def work(d):
            data = d.counts.data
            sample = data.samples[data.samples.sample_id == sample_id]
            if sample.empty:
                return {"error": f"No water sample {sample_id}", **_controls(d)}
            taxa = data.detections[data.detections.sample_id == sample_id].sort_values("reads", ascending=False)
            product = _product(d)
            columns = ["sample_id", "site", "collected_utc", "lat", "lon", "water_temp_c", "salinity", *(["sst_c"] if product else [])]
            return {"satellite": product, "sample": _records(sample[columns].rename(columns={"sst_c": "satellite_sst_c"}))[0],
                    "taxa_total": int(taxa.taxon.nunique()),
                    **_listed({}, "taxa", taxa[["taxon", "written", "rank", "family", "reads", "not_matched"]], MAX_ROWS, "the rows with the most reads")}
        return self._each(dataset, work)

    def my_detection_frequency(self, taxon: str | None = None, dataset: str | None = None, place: str | None = None,
                               date_from: str | None = None, date_to: str | None = None,
                               months: list[int] | None = None, years: list[int] | None = None,
                               group_by: str | None = None, top: int = 10, rank: str | None = None) -> dict:
        """How often taxa are detected in the person's own samples: share of samples with each taxon, optionally by year, month, season or site. rank="species" ranks only species, rank="genus" or "family" whole genera or families with everything found in them; names marked not_matched have no rank and are then left out."""
        return self._each(dataset, lambda d: {**self._unnamed(d, taxon, self._notes(d.counts.detection_frequency(
            taxon, place, date_from, date_to, months, years, group_by, top, rank))), "days_counted_in": "UTC"})

    def _by_satellite(self, dataset, place, months, years, work, limits, taxon=None) -> dict:
        def one(d):
            product = _product(d)
            if product is None:
                return {"error": "No satellite temperature has been looked up for this dataset. The person can do that on the dataset's page in My data."}
            frame, _ = d.counts._select(place, months=months, years=years)
            same = product is SATELLITE_PRODUCTS["mur"]
            return {**self._unnamed(d, taxon, self._notes(work(d.counts))), "satellite": product, "samples_without_satellite_value": int(frame.sst_c.isna().sum()),
                    "beside_ocean": "OCEAN's samples have temperatures from the same product." if same else
                    "OCEAN's samples have temperatures from another product, MUR; the two can differ by a degree or so near the coast, so say so when comparing."}
        return self._each(dataset, one, limits)

    def my_sst_summary(self, dataset: str | None = None, place: str | None = None, months: list[int] | None = None,
                       years: list[int] | None = None, group_by: str | None = "year") -> dict:
        """Satellite sea-surface temperature at the person's own eDNA samples: range and average, optionally by year, month, season or site. Not the water temperature their file recorded."""
        return self._by_satellite(dataset, place, months, years, lambda counts: counts.sst_summary(place, months, years, group_by), OWN_LIMITS[:1] + SST_LIMITS)

    def compare_my_samples_by_sst(self, taxon: str, dataset: str | None = None, place: str | None = None, months: list[int] | None = None,
                                  years: list[int] | None = None, threshold_c: float | None = None) -> dict:
        """Detection frequency of a taxon in the warmer versus the cooler of the person's own samples, by satellite temperature. Counted like compare_by_sst."""
        return self._by_satellite(dataset, place, months, years, lambda counts: counts.compare_by_sst(taxon, place, months, years, threshold_c),
                                  OWN_LIMITS + SST_LIMITS + LIMITS["comparison"], taxon)

    def compare_my_site(self, site: str, taxon: str | None = None, dataset: str | None = None, radius_km: float = 25,
                        months: list[int] | None = None, same_months: bool = False) -> dict:
        """One of the person's own sites beside OCEAN's (ANEMONE) sites near it: distances, samples and detection frequency, kept apart. same_months uses only OCEAN's samples from the calendar months the person sampled."""
        radius = min(max(float(radius_km), 1.0), 300.0)
        wanted = _same(site)

        def work(d):
            mine = d.counts.data.samples
            names = mine.site.map(_same).astype(str)
            hit = mine[names == wanted]
            if hit.empty:
                hit = mine[names.str.contains(wanted, regex=False)]
            if months:
                hit = hit[hit.month.isin(months)]
            if hit.site.nunique() != 1:
                return _listed({"error": "No samples of yours match this site." if hit.empty else "Several of your sites match; name one."},
                               "your_sites", sorted((hit if len(hit) else mine).site.unique().tolist()), 30, "the first 30 names by alphabet")
            lat, lon = hit.lat.median(), hit.lon.median()
            result = {"your_site": {"site": hit.site.iloc[0], "lat": _clean(float(lat)), "lon": _clean(float(lon)), "samples": len(hit),
                                    "months_sampled": sorted(int(m) for m in hit.month.unique()),
                                    "years_sampled": sorted(int(y) for y in hit.year.unique())}}
            if pd.isna(lat) or pd.isna(lon):
                return {**result, "error": "This site has no coordinates, so OCEAN's nearby sites can't be found."}
            theirs = self.ocean.data.samples
            theirs = theirs[~theirs.is_control].dropna(subset=["lat", "lon"])
            theirs = theirs.assign(place=theirs.site.map(site_id))
            centre = theirs.groupby("place")[["lat", "lon"]].median()
            centre["km"] = _km(lat, lon, centre.lat, centre.lon)
            near = centre[centre.km <= radius].sort_values("km")
            keep = months or (result["your_site"]["months_sampled"] if same_months else None)
            theirs = theirs[theirs.place.isin(near.index) & (theirs.month.isin(keep) if keep else True)]
            result.update(radius_km=radius, ocean_months_used=keep or "all")
            if near.empty:
                nearest = centre.km.idxmin()
                return {**result, "ocean_sites": [], "ocean_samples": 0,
                        "nearest_ocean_site": {"site": nearest, "km": round(float(centre.km[nearest]), 1)}}
            mine_det = d.counts.data.detections
            mine_det = mine_det[mine_det.sample_id.isin(hit.sample_id)]
            their_det = self.ocean.data.detections
            their_det = their_det[their_det.sample_id.isin(theirs.sample_id)]

            def share(ids, total):
                return {"samples": total, "samples_with_taxon": len(ids), "frequency": round(len(ids) / total, 3) if total else None}
            found = None
            if taxon:
                # The name in the person's file may be another spelling of one they matched to OCEAN's.
                every = d.counts.data.detections
                same = every[~every.not_matched & (every.written.map(_name) == _name(taxon))].taxon
                theirs_name = same.iloc[0] if len(same) else taxon
                found = set(their_det[Tools._taxon_mask(their_det, theirs_name)].sample_id)
                result["taxon"] = taxon
                self._unnamed(d, taxon, result)
                result["yours"] = share(set(mine_det[_Counts._taxon_mask(mine_det, taxon)].sample_id), len(hit))
                result["ocean_nearby"] = share(found, len(theirs))
                whole = self.ocean.data.detections
                if not Tools._taxon_mask(whole, theirs_name).any():
                    result["ocean_nearby"] = {"note": "This name is not in OCEAN's data at all, so there is nothing to compare; this is not a zero."}
                    found = None
            else:
                rows = []
                unknown, their_counts = mine_det.groupby("taxon").not_matched.first(), _inside_counts(their_det)
                counts = _inside_counts(mine_det)
                top = pd.Series({name: counts[name.lower()] for name in unknown.index}, dtype=int).sort_values(ascending=False, kind="stable")
                for name in top.index:
                    unmatched, n = bool(unknown[name]), their_counts.get(name.lower(), 0)
                    rows.append({"taxon": name, "your_samples_with_taxon": int(top[name]), "your_frequency": round(top[name] / len(hit), 3),
                                 **({"ocean": "not in OCEAN's list of taxa; not a zero"} if unmatched else
                                    {"ocean_samples_with_taxon": int(n), "ocean_frequency": round(n / len(theirs), 3) if len(theirs) else None})})
                _listed(result, "your_taxa", rows, 15, "the taxa in the most of your samples")
            result["counting"] = COMPARE_COUNTING
            sites = []
            for place, row in near.iterrows():
                ids = theirs[theirs.place == place].sample_id
                sites.append({"site": place, "km": round(float(row.km), 1), "samples": len(ids),
                              **({"samples_with_taxon": int(ids.isin(found).sum())} if found is not None else {})})
            result.update(ocean_samples=len(theirs), ocean_site_count=len(near))
            return _listed(result, "ocean_sites", sites, 20, "the nearest sites")
        result = self._each(dataset, work, OWN_LIMITS + COMPARE_LIMITS)
        if result.get("datasets") and any("ocean_sites" in r for r in result["datasets"]):
            result["data_from"] = "the person's own datasets, beside OCEAN's data; the two are counted separately"
            result["sources"] = [*result["sources"], SOURCES["edna"]]
        return result

    def my_casts(self, dataset: str | None = None, station: str | None = None, date_from: str | None = None,
                 date_to: str | None = None, limit: int = 20) -> dict:
        """The person's own CTD casts, oldest first: station, date, coordinates if given, number of depths and deepest one, and what was measured in which unit."""
        def work(d):
            found, told = _at(d.ctd.casts, station, date_from, date_to)
            if "error" in told:
                return told
            found = found.rename(columns={"depths": "depths_measured", "max_depth": "max_depth_m"})
            listed = _listed({}, "casts", found, min(max(int(limit), 1), MAX_ROWS), "the oldest casts")
            listed["casts"] = [{**row, "date": _day(row["date"])} for row in listed["casts"]]
            return {**told, "total": len(found), "shown": len(listed["casts"]), "measurements": d.ctd.measurements, **listed}
        return self._each(dataset, work, CTD_LIMITS, "ctd")

    def my_ctd_profiles(self, variable: str = "temperature", dataset: str | None = None, station: str | None = None,
                        date_from: str | None = None, date_to: str | None = None, depth_max_m: float | None = None,
                        group_by: str = "month") -> dict:
        """One measurement of the person's own CTD casts (temperature, salinity, oxygen, oxygen_saturation, chlorophyll, turbidity, density, sigma_t, ph), in the person's unit, summarized by month, cast or depth. Counted like ctd_profiles."""
        wanted = variable.strip().casefold()
        name = next((own for own, ocean in OCEAN_VARIABLES.items() if ocean.casefold() == wanted), wanted)
        by = group_by if group_by in CTD_GROUPS else "month"

        def work(d):
            # OCEAN's own name for oxygen in percent finds a column the person called oxygen, too.
            mine = "oxygen" if name == "oxygen_saturation" and name not in d.ctd.units and d.ctd.units.get("oxygen") == "%" else name
            if mine not in d.ctd.units:
                return {"error": "This dataset has no such measurement.", "measurements": d.ctd.measurements}
            unit = d.ctd.units[mine]
            p, told = _at(d.ctd.values(mine), station, date_from, date_to)
            if "error" in told:
                return told
            if depth_max_m is not None:
                p = p[p.depth <= float(depth_max_m)]
                told["depth_max_m"] = float(depth_max_m)
            left_out = {"no_value": int(p.blank.sum()), "impossible_value": int((p.value.isna() & ~p.blank).sum())}
            p = p.dropna(subset=["value"])
            if p.empty:
                return {"error": "No measurements of yours match.", **told, "left_out": left_out}
            told.update(variable=mine, unit=unit or "no unit", group_by=by)
            if by == "depth":
                # 5 m as for OCEAN's casts; wider only where a deep cast would give too many groups.
                step = next(s for s in (5, 10, 20, 50, 100, 200) if p.depth.max() // s < CTD_GROUPS["depth"])
                told["depth_band_m"], key = step, (p.depth // step * step).astype(int)
            else:
                key = p.date.dt.strftime("%Y-%m") if by == "month" else p.cast
            groups = p.groupby(key.rename(by))["value"].agg(["size", "mean", "min", "max"]).round(6 if unit == "g/cm³" else 3).rename(columns={"size": "observations"}).reset_index()
            if by == "depth":
                groups["depth"] = [f"{top}–{top + step} m" for top in groups.depth]
                told.update(_by_depth(groups))
            if by == "cast":
                groups = groups.merge(d.ctd.casts[["cast", "station", "date"]], on="cast").sort_values(["date", "station", "cast"])
                groups["date"] = groups.date.dt.strftime("%Y-%m-%d")
            if len(groups) > CTD_GROUPS[by]:
                told["not_shown"] = {"groups": len(groups) - CTD_GROUPS[by], "note": "Only the oldest are listed. Ask for one station or a shorter period."}
            return {**told, **_whole(p.value, 6 if unit == "g/cm³" else 3), "observations": len(p), "casts": int(p.cast.nunique()), "stations": int(p.station.nunique()),
                    "dates": [_day(p.date.min()), _day(p.date.max())], "left_out": left_out, "groups": _records(groups, CTD_GROUPS[by]),
                    "beside_ocean": _ocean_variable(mine, unit)}
        return self._each(dataset, work, CTD_LIMITS, "ctd")

    @staticmethod
    def _extreme(days: pd.DataFrame, which: str) -> dict:
        """The day with the lowest or highest daily mean: the first of them, and how many others are as low or high."""
        means = days["mean"].round(2)
        day = days.loc[getattr(means, which)()]
        same = int((means == round(day["mean"], 2)).sum()) - 1
        return {"date": day.date, "daily_mean": round(float(day["mean"]), 2), "readings": int(day.readings), **({"other_days_with_this_mean": same} if same else {})}

    def my_logger_temperature(self, dataset: str | None = None, site: str | None = None, date_from: str | None = None,
                              date_to: str | None = None, group_by: str = "month") -> dict:
        """Water temperature in °C from the person's own temperature loggers, for a site and period, by month or day: mean, lowest and highest reading, and the coldest and warmest day by daily mean. Each logger is listed apart."""
        by = "day" if group_by == "day" else "month"
        since = str(pd.Timestamp(date_from).date()) if date_from else None
        until = str(last_day(date_to).date()) if date_to else None
        asked = min(max(len(self._picked(dataset, "logger")[0]), 1), MAX_DATASETS_SHOWN)

        def work(d):
            data, told = d.logger, {}
            if site:
                name, told = _named(dict.fromkeys(one["site"] for one in data.loggers), site, "site")
                if name is None:
                    return told
            found = []
            for at, one in enumerate(data.loggers):
                if site and one["site"] != name or until and one["first"] > until or since and one["last"] < since:
                    continue
                days = pd.DataFrame(data.daily(at))
                days = days[(days.date >= since if since else True) & (days.date <= until if until else True)] if since or until else days
                if len(days):
                    found.append((one, days))
            if not found:
                return {"error": "No logger readings of yours match.", **told, "first": min(o["first"] for o in data.loggers), "last": max(o["last"] for o in data.loggers)}
            room, result, short = max(LOGGER_GROUPS // asked // min(len(found), LOGGERS_SHOWN), 1), [], 0
            for one, days in found[:LOGGERS_SHOWN]:
                # A month's mean counts every reading once, not every day.
                groups = (days.assign(period=days.date.str[:7] if by == "month" else days.date, total=days["mean"] * days.readings).groupby("period")
                          .agg(days=("date", "size"), readings=("readings", "sum"), total=("total", "sum"), min=("min", "min"), max=("max", "max")).reset_index())
                groups.insert(1, "mean", (groups.total / groups.readings).round(2))
                groups = groups.drop(columns=["total", *(["days"] if by == "day" else [])]).round(2)
                short += max(len(groups) - room, 0)
                result.append({**Loggers.about(one), "mean": round(float((days["mean"] * days.readings).sum() / days.readings.sum()), 2), "min": round(float(days["min"].min()), 2),
                               "max": round(float(days["max"].max()), 2), "first": days.date.min(), "last": days.date.max(), "days_with_readings": len(days),
                               "readings": int(days.readings.sum()), "coldest_day": self._extreme(days, "idxmin"), "warmest_day": self._extreme(days, "idxmax"), "groups": _records(groups, room)})
            left = {**({"groups": short} if short else {}), **({"loggers": len(found) - LOGGERS_SHOWN} if len(found) > LOGGERS_SHOWN else {})}
            return {**told, "unit": "°C", "group_by": by, "days_counted_in": data.zone, "loggers": result,
                    **({"not_shown": {**left, "note": "Only the oldest are listed. Ask for one site, a shorter period, or months."}} if left else {})}
        return self._each(dataset, work, LOGGER_LIMITS, "logger")


EDNA_TOOLS = ("my_samples", "my_sample_taxa", "my_detection_frequency", "compare_my_site")
SST_TOOLS = ("my_sst_summary", "compare_my_samples_by_sst")  # only when a dataset has satellite temperatures
CTD_TOOLS = ("my_casts", "my_ctd_profiles")
LOGGER_TOOLS = ("my_logger_temperature",)
OWN_TOOL_NAMES = ("my_datasets", *EDNA_TOOLS, *SST_TOOLS, *CTD_TOOLS, *LOGGER_TOOLS)
