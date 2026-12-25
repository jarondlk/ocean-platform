"""Chat tools for the datasets a person switched on for Ask OCEAN.

One `OwnTools` is made per question, for one person, and thrown away afterwards; nothing here is
shared or cached between people. The caller (api/user_data_chat.py) decides which datasets belong
to the person and reads them. Counting is done by the same code as for OCEAN's data, so the rules
are the same, but every result is labelled with the dataset it came from, and datasets are never
added to each other or to OCEAN's numbers.
"""
from __future__ import annotations

from collections.abc import Callable
from dataclasses import dataclass
from functools import cached_property
import math

import pandas as pd

from assistant.edna_pages import site_id
from assistant.tools import LIMITS, MAX_ROWS, SEASONS, SOURCES, Tools, _clean, _records

SOURCE_PREFIX = "my-data-"
MAX_DATASETS_SHOWN = 5
OWN_LIMITS = [
    "These are the person's own files as uploaded. OCEAN has not reviewed them.",
    *LIMITS["edna"][:4],
    "Names marked not_matched were not found in OCEAN's list of taxa, so OCEAN's data says nothing about them; that is not a zero.",
]
COMPARE_LIMITS = [
    "The person's samples and OCEAN's may differ in method, sampling effort, season and year, so a difference in detection frequency is not proof of a real difference.",
]
SAMPLE_COLUMNS = ["sample_id", "project", "site", "site_code", "collected_utc", "lat", "lon", "water_temp_c", "salinity",
                  "is_control", "source_url", "sst_c", "distance_km"]
DETECTION_COLUMNS = ["sample_id", "taxon", "written", "rank", "family", "genus", "species", "reads", "copies_per_ml", "not_matched"]


class Unavailable(Exception):
    """The dataset was removed or switched off while the answer was being written."""


class Frames:
    """One dataset's water samples and detections, in the shape of OCEAN's tables."""

    def __init__(self, samples: list[dict], detections: list[dict]):
        frame = pd.DataFrame(samples, columns=SAMPLE_COLUMNS)
        frame["collected_utc"] = pd.to_datetime(frame.collected_utc, utc=True)
        for column in ("lat", "lon", "water_temp_c", "salinity"):
            frame[column] = pd.to_numeric(frame[column])
        frame["month"], frame["year"] = frame.collected_utc.dt.month, frame.collected_utc.dt.year
        frame["season"] = frame.month.map(SEASONS)
        self.samples = frame.astype({"is_control": bool})
        self.detections = pd.DataFrame(detections, columns=DETECTION_COLUMNS).astype({"not_matched": bool})


def _same(text: str) -> str:
    """A site name for comparing: letter case and the kind or number of spaces don't matter."""
    return " ".join(str(text).split()).casefold()


class _Counts(Tools):
    def _select(self, place=None, *rest, **more):
        # The person's own site of this name comes before one of OCEAN's named areas.
        own = self.data.samples.site.map(_same) == _same(place) if place else None
        if own is None or not own.any():
            return super()._select(place, *rest, **more)
        frame, notes = super()._select(None, *rest, **more)
        return frame[own.loc[frame.index]], [f"'{place}' matched against ANEMONE site names.", *notes]

    @staticmethod
    def _taxon_mask(frame, taxon):
        # The name as the person wrote it finds the same rows as OCEAN's name for it.
        return Tools._taxon_mask(frame, taxon) | (frame.written.str.lower() == taxon.strip().lower())


@dataclass
class OwnDataset:
    id: str
    name: str
    method: str
    load: Callable[[], Frames]

    @cached_property
    def counts(self) -> _Counts:
        return _Counts(self.load())

    @property
    def source(self) -> dict:
        return {"name": self.name, "url": None, "id": SOURCE_PREFIX + self.id}


def _km(lat, lon, lats, lons):
    """Great-circle distance from one point to many, in km."""
    def one(a, b):
        h = (math.sin(math.radians(a - lat) / 2) ** 2
             + math.cos(math.radians(lat)) * math.cos(math.radians(a)) * math.sin(math.radians(b - lon) / 2) ** 2)
        return 6371 * 2 * math.asin(math.sqrt(min(1.0, h)))
    return [one(a, b) for a, b in zip(lats, lons)]


class OwnTools:
    def __init__(self, datasets: list[OwnDataset], ocean: Tools):
        self.datasets, self.ocean = datasets, ocean
        self.functions = {name: getattr(self, name) for name in OWN_TOOL_NAMES}

    # -- helpers ---------------------------------------------------------
    def _picked(self, dataset: str | None) -> tuple[list[OwnDataset], dict | None]:
        wanted = " ".join((dataset or "").split()).casefold()
        if not wanted:
            return self.datasets, None
        found = [d for d in self.datasets if d.name.casefold() == wanted] or [d for d in self.datasets if wanted in d.name.casefold()]
        return (found, None) if found else ([], {"error": "No dataset with this name is switched on for chat.",
                                                 "datasets_available": [d.name for d in self.datasets]})

    def _each(self, dataset: str | None, work, limits=OWN_LIMITS) -> dict:
        """Run `work` on each dataset asked for. Results stay apart, each under its dataset's name."""
        picked, problem = self._picked(dataset)
        if problem:
            return problem
        results, sources = [], []
        for d in picked[:MAX_DATASETS_SHOWN]:
            try:
                found = work(d)
            except Unavailable:
                found = {"error": "This dataset can't be read right now. It may have been switched off or deleted."}
            for unused in ("sources", "limits"):
                found.pop(unused, None)
            results.append({"dataset": d.name, **found})
            sources.append(d.source)
        left = [d.name for d in picked[MAX_DATASETS_SHOWN:]]
        out = {"data_from": "the person's own datasets, not OCEAN's data", "datasets": results}
        if left:
            out["not_shown"] = {"datasets": left, "note": "Ask for one of these by name."}
        if all(r.get("error") for r in results):  # reported as a failed lookup
            out["error"] = results[0]["error"]
        return {**out, "limits": limits, "sources": sources}

    @staticmethod
    def _notes(result: dict) -> dict:
        result["notes"] = [n.replace("ANEMONE site names", "the dataset's own site names") for n in result.get("notes", [])]
        return result

    # -- tools ------------------------------------------------------------
    def my_datasets(self) -> dict:
        """The person's own datasets switched on for this chat: samples, dates, sites with coordinates, taxa and method."""
        def work(d):
            data = d.counts.data
            s, det = data.samples, data.detections
            sites = (s.groupby("site").agg(samples=("sample_id", "size"), lat=("lat", "median"), lon=("lon", "median"),
                                           first=("collected_utc", "min"), last=("collected_utc", "max"))
                     .reset_index().sort_values(["samples", "site"], ascending=[False, True]))
            return {"samples": len(s), "samples_without_detections": int((~s.sample_id.isin(det.sample_id)).sum()),
                    "first": str(s.collected_utc.min().date()) if len(s) else None,
                    "last": str(s.collected_utc.max().date()) if len(s) else None,
                    "taxa": int(det.taxon.nunique()), "taxa_not_matched": sorted(det[det.not_matched].taxon.unique().tolist())[:30],
                    "site_count": len(sites), "sites": _records(sites, 30), "method_as_described_by_the_person": d.method or None}
        return self._each(None, work)

    def my_samples(self, dataset: str | None = None, place: str | None = None, date_from: str | None = None,
                   date_to: str | None = None, months: list[int] | None = None, years: list[int] | None = None,
                   limit: int = 20) -> dict:
        """The person's own water samples matching site (or named area) and time filters, with water temperature and salinity if recorded."""
        def work(d):
            result = self._notes(d.counts.list_samples(place, date_from, date_to, months, years, False, limit))
            taxa = d.counts.data.detections.groupby("sample_id").taxon.nunique()  # two spellings of one species count once
            for row in result["samples"]:
                row["taxa_detected"] = int(taxa.get(row["sample_id"], 0))
                for absent in ("sst_c", "distance_km", "is_control", "source_url"):
                    row.pop(absent)
            return result
        return self._each(dataset, work)

    def my_sample_taxa(self, sample_id: str, dataset: str | None = None) -> dict:
        """Taxa detected in one of the person's own samples, with read counts."""
        def work(d):
            data = d.counts.data
            sample = data.samples[data.samples.sample_id == sample_id]
            if sample.empty:
                return {"error": f"No sample {sample_id}"}
            taxa = data.detections[data.detections.sample_id == sample_id].sort_values("reads", ascending=False)
            return {"sample": _records(sample[["sample_id", "site", "collected_utc", "lat", "lon", "water_temp_c", "salinity"]])[0],
                    "taxa_total": int(taxa.taxon.nunique()), "taxa": _records(taxa[["taxon", "written", "rank", "family", "reads", "not_matched"]], MAX_ROWS)}
        return self._each(dataset, work)

    def my_detection_frequency(self, taxon: str | None = None, dataset: str | None = None, place: str | None = None,
                               date_from: str | None = None, date_to: str | None = None,
                               months: list[int] | None = None, years: list[int] | None = None,
                               group_by: str | None = None, top: int = 10) -> dict:
        """How often taxa are detected in the person's own samples: share of samples with each taxon, optionally by year, month, season or site."""
        return self._each(dataset, lambda d: self._notes(d.counts.detection_frequency(
            taxon, place, date_from, date_to, months, years, group_by, top)))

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
                return {"error": "No samples of yours match this site." if hit.empty else "Several of your sites match; name one.",
                        "your_sites": sorted((hit if len(hit) else mine).site.unique().tolist())[:30]}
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
                same = every[~every.not_matched & (every.written.str.lower() == taxon.strip().lower())].taxon
                theirs_name = same.iloc[0] if len(same) else taxon
                found = set(their_det[Tools._taxon_mask(their_det, theirs_name)].sample_id)
                result["taxon"] = taxon
                result["yours"] = share(set(mine_det[_Counts._taxon_mask(mine_det, taxon)].sample_id), len(hit))
                result["ocean_nearby"] = share(found, len(theirs))
                whole = self.ocean.data.detections
                if not Tools._taxon_mask(whole, theirs_name).any():
                    result["ocean_nearby"] = {"note": "This name is not in OCEAN's data at all, so there is nothing to compare; this is not a zero."}
                    found = None
            else:
                rows = []
                top = mine_det.groupby("taxon").sample_id.nunique().sort_values(ascending=False, kind="stable").head(15)
                for name in top.index:
                    unmatched = bool(mine_det[mine_det.taxon == name].not_matched.iloc[0])
                    n = their_det[their_det.taxon == name].sample_id.nunique()
                    rows.append({"taxon": name, "your_samples_with_taxon": int(top[name]), "your_frequency": round(top[name] / len(hit), 3),
                                 **({"ocean": "not in OCEAN's list of taxa; not a zero"} if unmatched else
                                    {"ocean_samples_with_taxon": int(n), "ocean_frequency": round(n / len(theirs), 3) if len(theirs) else None})})
                result["your_taxa"] = rows
            sites = []
            for place, row in near.head(20).iterrows():
                ids = theirs[theirs.place == place].sample_id
                sites.append({"site": place, "km": round(float(row.km), 1), "samples": len(ids),
                              **({"samples_with_taxon": int(ids.isin(found).sum())} if found is not None else {})})
            result.update(ocean_samples=len(theirs), ocean_site_count=len(near), ocean_sites=sites)
            return result
        result = self._each(dataset, work, OWN_LIMITS + COMPARE_LIMITS)
        if result.get("datasets") and any("ocean_sites" in r for r in result["datasets"]):
            result["data_from"] = "the person's own datasets, beside OCEAN's data; the two are counted separately"
            result["sources"] = [*result["sources"], SOURCES["edna"]]
        return result


OWN_TOOL_NAMES = ("my_datasets", "my_samples", "my_sample_taxa", "my_detection_frequency", "compare_my_site")
