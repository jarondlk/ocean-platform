"""Read-only tools the chat assistant calls.

Every tool reads the built tables only, returns a small JSON-safe dict and
names its sources. Rates always come with their counts. Nothing here writes,
runs code from the model, or reaches the network.
"""
from __future__ import annotations

from dataclasses import dataclass
from functools import cached_property
import math
from pathlib import Path
import re

import pandas as pd

from assistant.places import AREAS, area_within, is_country, match_area, site_id, whole_area

MAX_ROWS = 50
MAX_GROUPS = 60
NO_READING = 99999  # what the CTD files hold where an instrument gave no reading
SEASONS = {12: "winter", 1: "winter", 2: "winter", 3: "spring", 4: "spring", 5: "spring",
           6: "summer", 7: "summer", 8: "summer", 9: "autumn", 10: "autumn", 11: "autumn"}
SOURCES = {
    # "id" is the entry in catalogue_sources/register.json describing where the data came from.
    "edna": {"name": "ANEMONE MiFish eDNA database (3NN QC community tables)", "url": "https://db.anemone.bio/", "id": "anemone"},
    "sst": {"name": "MUR SST v4.1 (JPL), daily 0.01°, via NOAA CoastWatch ERDDAP",
            "url": "https://coastwatch.pfeg.noaa.gov/erddap/griddap/jplMURSST41.html", "id": "mur-sst-erddap"},
    "ctd": {"name": "CTD station profiles: Ishinomaki, Mutsu, Onagawa (project files)", "url": None, "id": "ctd-stations"},
}
LIMITS = {
    "edna": [
        "eDNA detection shows that DNA of a taxon was found in a water sample; it is not a count of fish.",
        "Read counts and copies per mL depend on sampling, filtering and PCR, so they do not measure abundance or biomass.",
        "No detection does not prove absence: DNA may be too dilute, degraded or missed.",
        "Detection frequency = samples with the taxon / samples examined; small sample counts make it unreliable.",
        "Taxa assigned above species ('genus', 'family') could be one of several species.",
        "Negative-control samples are excluded unless asked for.",
        "Sample salinity is shown as ANEMONE recorded it; the unit is not stated (values near 3 suggest percent, not PSU).",
    ],
    "sst": [
        "SST is satellite foundation temperature for the sample's UTC day at the nearest ocean grid cell; it can differ from the water at the sampling spot, especially in bays and rivers.",
    ],
    "comparison": [
        "A difference between warm and cool samples is an association, not proof that temperature causes it; season, place and sampling effort also differ.",
    ],
    "ctd": [
        "CTD casts cover 2024-01 to 2026-11 at Ishinomaki, Mutsu and Onagawa; they do not overlap the eDNA samples (2017-12 to 2023-09).",
    ],
    "places": ["Named areas use approximate rectangles, not official boundaries."],
}
# A genus or family can be counted in two ways, which give different numbers.
INSIDE = "samples_with_taxon counts every detection inside this group, also those named to a species or genus in it."
NOT_FURTHER = ("samples_where_not_identified_further counts only samples with a detection named exactly this, as the species pages and top_taxa do. "
               "A sample can be in both numbers.")
EXACT_NAMES = "Each name counts only detections named exactly this. A genus or family asked for by name also counts the species in it, so its number can be higher."


def _clean(value):
    if isinstance(value, float) and (math.isnan(value) or math.isinf(value)):
        return None
    if isinstance(value, pd.Timestamp):
        return value.isoformat()
    return value


def _records(frame: pd.DataFrame, limit: int = MAX_ROWS) -> list[dict]:
    return [{k: _clean(v) for k, v in row.items()} for row in frame.head(limit).to_dict("records")]


def _listed(result: dict, key: str, rows, limit: int, which: str) -> dict:
    """Put a list in a result. One that has to be cut says so under not_shown: how many are missing, and `which` are listed."""
    result[key] = _records(rows, limit) if isinstance(rows, pd.DataFrame) else list(rows)[:limit]
    if len(rows) > len(result[key]):
        cut = result.setdefault("not_shown", {})
        cut[key] = len(rows) - len(result[key])
        cut["note"] = f"{cut.pop('note', '')} {key}: only {which} are listed.".strip()
    return result


def _key(text: str) -> str:
    """A site name for comparing: letter case, spaces, hyphens and underscores don't matter."""
    return re.sub(r"[\s_-]+", "", str(text)).casefold()


@dataclass
class OceanData:
    root: Path

    @cached_property
    def samples(self) -> pd.DataFrame:
        frame = pd.read_parquet(self.root / "edna_samples.parquet")
        sst = self.root / "edna_sst.parquet"
        if sst.exists():
            frame = frame.merge(pd.read_parquet(sst)[["sample_id", "sst_c", "distance_km"]], on="sample_id", how="left")
        else:
            frame = frame.assign(sst_c=None, distance_km=None)
        frame["month"] = frame.collected_utc.dt.month
        frame["year"] = frame.collected_utc.dt.year
        frame["season"] = frame.month.map(SEASONS)
        return frame

    @cached_property
    def detections(self) -> pd.DataFrame:
        """Detections as built. ANEMONE's files hold no concentration of 0: a stored 0 is one that was never measured."""
        frame = pd.read_parquet(self.root / "edna_detections.parquet")
        return frame.assign(copies_per_ml=frame.copies_per_ml.mask(frame.copies_per_ml == 0))

    @cached_property
    def area_sst(self) -> pd.DataFrame:
        path = self.root / "area_sst.parquet"
        return pd.read_parquet(path) if path.exists() else pd.DataFrame(columns=["area", "lat", "lon", "day", "sst_c"])

    @cached_property
    def casts(self) -> pd.DataFrame:
        return pd.read_parquet(self.root / "ctd_casts.parquet")

    @cached_property
    def profiles(self) -> pd.DataFrame:
        """Readings as recorded, with NO_READING as missing."""
        frame = pd.read_parquet(self.root / "ctd_profiles.parquet")
        values = [c for c in frame.select_dtypes("number").columns if c not in ("cast_id", "depth")]
        return frame.assign(**{c: frame[c].mask(frame[c] == NO_READING) for c in values})


class Tools:
    def __init__(self, data: OceanData):
        self.data = data

    # -- helpers ---------------------------------------------------------
    def _exact_site(self, place: str) -> pd.Series:
        """Which samples are from the site of exactly this name, with or without the year in front."""
        wanted, sites = " ".join(place.split()).casefold(), self.data.samples.site.fillna("")
        return (sites.str.casefold() == wanted) | (sites.map(site_id).str.casefold() == wanted)

    def _where(self, place: str) -> tuple[pd.Series, str | None, str]:
        """Which samples a place name means, the name to show for it (None: everywhere), and how it was read.

        A site's own name comes first, then a whole area name, then part of a site name."""
        samples, everywhere = self.data.samples, pd.Series(True, index=self.data.samples.index)
        if (exact := self._exact_site(place)).any():
            return exact, place.strip(), f"'{place}' matched against ANEMONE site names: the site of exactly this name."
        if is_country(place):
            return everywhere, None, f"'{place}' read as the whole country: no samples left out by place."
        area = whole_area(place)
        if not area:
            wanted, sites = _key(place), samples.site.fillna("").map(_key)
            hit = sites.map(lambda name: bool(wanted) and wanted in name) | (samples.site_code.fillna("").str.casefold() == place.strip().casefold())
            same = samples.site.fillna("").map(site_id).map(_key) == wanted
            if hit.any():
                return same if same.any() else hit, place.strip(), f"'{place}' matched against ANEMONE site names."
            area = area_within(place)
        if not area:
            return ~everywhere, place.strip(), f"'{place}' matched against ANEMONE site names: no site or named area has this name."
        s, n, w, e = area[1]
        return (samples.lat.between(s, n) & samples.lon.between(w, e), area[0],
                f"'{place}' read as named area {area[0]} (approximate box {s}–{n}°N, {w}–{e}°E).")

    def _sites(self, frame):
        """Samples with one name per site, as on the site pages."""
        return frame.assign(site=frame.site.map(site_id))

    def _select(self, place=None, date_from=None, date_to=None, months=None, years=None,
                include_controls=False, sample_ids=None):
        frame, notes = self.data.samples, []
        if not include_controls:
            frame = frame[~frame.is_control]
        if sample_ids:
            frame = frame[frame.sample_id.isin(sample_ids)]
        if place:
            hit, _, note = self._where(place)
            frame = frame[hit.loc[frame.index]]
            notes.append(note)
        if date_from:
            frame = frame[frame.collected_utc >= pd.Timestamp(date_from, tz="UTC")]
        if date_to:
            frame = frame[frame.collected_utc < pd.Timestamp(date_to, tz="UTC") + pd.Timedelta(days=1)]
        if months:
            frame = frame[frame.month.isin(months)]
        if years:
            frame = frame[frame.year.isin(years)]
        return frame, notes

    @staticmethod
    def _named_mask(frame, taxon):
        """Detections named exactly this."""
        return frame.taxon.str.lower() == taxon.strip().lower()

    @staticmethod
    def _taxon_mask(frame, taxon):
        """Detections named this or inside this genus or family."""
        t = taxon.strip()
        return ((frame.taxon.str.lower() == t.lower()) | (frame.species.str.lower() == t.lower())
                | (frame.genus.str.lower() == t.lower()) | (frame.family.str.lower() == t.lower()))

    def _detected(self, frame, taxon):
        """The samples with whether the taxon was detected in each, and the detections that count for it."""
        det = self.data.detections[self.data.detections.sample_id.isin(frame.sample_id)]
        det = det[self._taxon_mask(det, taxon)]
        return frame.assign(detected=frame.sample_id.isin(det.sample_id)), det

    @staticmethod
    def _matched(result, det):
        return _listed(result, "matched_as", sorted(det.taxon.unique().tolist()), 10, "the first 10 names by alphabet")

    def site_counts(self, taxon=None, **filters) -> pd.DataFrame:
        """Every site of the matching samples with its number of samples, position, and samples with the taxon if one is given: the most first."""
        frame = self._sites(self._select(**filters)[0])
        columns = {"samples": ("sample_id", "size"), "lat": ("lat", "median"), "lon": ("lon", "median")}
        if taxon:
            frame, columns = self._detected(frame, taxon)[0], {**columns, "detected": ("detected", "sum")}
        order = ["detected", "samples"] if taxon else ["samples"]
        return frame.groupby("site").agg(**columns).reset_index().sort_values([*order, "site"], ascending=[*(False for _ in order), True])

    # -- tools ------------------------------------------------------------
    def overview(self) -> dict:
        """What data exists: counts, dates and coverage for each source."""
        s, c = self.data.samples, self.data.casts
        real = s[~s.is_control]
        coords = real.dropna(subset=["lat"])
        north, south = coords.loc[coords.lat.idxmax()], coords.loc[coords.lat.idxmin()]
        dlat, dlon = math.radians(south.lat - north.lat), math.radians(south.lon - north.lon)
        h = math.sin(dlat / 2) ** 2 + math.cos(math.radians(north.lat)) * math.cos(math.radians(south.lat)) * math.sin(dlon / 2) ** 2
        return {
            "edna": {"samples": len(real), "negative_controls": int(s.is_control.sum()),
                     "northernmost": {"site": north.site, "lat": float(north.lat), "lon": float(north.lon)},
                     "southernmost": {"site": south.site, "lat": float(south.lat), "lon": float(south.lon)},
                     "north_south_distance_km": round(6371 * 2 * math.asin(math.sqrt(h))),
                     "samples_with_coordinates": len(coords),
                     "distinct_coordinates": int(coords[["lat", "lon"]].drop_duplicates().shape[0]),
                     "site_names": int(real.site.map(site_id).nunique()),
                     "projects": sorted(real.project.unique().tolist()),
                     "first": str(real.collected_utc.min().date()), "last": str(real.collected_utc.max().date()),
                     "taxa": int(self.data.detections[self.data.detections.sample_id.isin(real.sample_id)].taxon.nunique()),
                     "lat_range": [float(coords.lat.min()), float(coords.lat.max())],
                     "lon_range": [float(coords.lon.min()), float(coords.lon.max())]},
            "sst": {"samples_with_sst": int(real.sst_c.notna().sum()), "product": SOURCES["sst"]["name"]},
            "ctd": {"casts": len(c), "observations": len(self.data.profiles), "areas": sorted(c.area.unique().tolist()),
                    "first": str(c.date.min().date()), "last": str(c.date.max().date()),
                    "stations": {a: sorted(g.station.unique().tolist()) for a, g in c.groupby("area")}},
            "search_areas_defined_by_ocean": {"note": "Approximate boxes OCEAN uses to search by place; not part of ANEMONE", "names": sorted(AREAS)},
            "sources": list(SOURCES.values()),
        }

    def find_places(self, name: str) -> dict:
        """Match a place to named areas and ANEMONE sites, with sample counts and coordinates."""
        frame, notes = self._select(place=name)
        sites = (self._sites(frame).dropna(subset=["lat"]).groupby(["site", "site_code"], as_index=False)
                 .agg(samples=("sample_id", "size"), lat=("lat", "mean"), lon=("lon", "mean"),
                      first=("collected_utc", "min"), last=("collected_utc", "max"))
                 .sort_values("samples", ascending=False))
        return {**_listed({"query": name, "notes": notes}, "sites", sites, MAX_ROWS, "the sites with the most samples"), "site_count": len(sites),
                "samples": len(frame), "limits": LIMITS["places"], "sources": [SOURCES["edna"]]}

    def list_samples(self, place: str | None = None, date_from: str | None = None, date_to: str | None = None,
                     months: list[int] | None = None, years: list[int] | None = None,
                     include_controls: bool = False, limit: int = 20) -> dict:
        """eDNA samples matching place and time filters, with SST and in-situ temperature."""
        frame, notes = self._select(place, date_from, date_to, months, years, include_controls)
        counts = self.data.detections.groupby("sample_id").taxon.nunique().rename("taxa_detected")
        frame = frame.merge(counts, left_on="sample_id", right_index=True, how="left").sort_values("collected_utc")
        cols = ["sample_id", "site", "collected_utc", "lat", "lon", "water_temp_c", "salinity", "sst_c",
                "distance_km", "is_control", "taxa_detected", "source_url"]
        result = {"notes": notes, "total": len(frame), "shown": min(len(frame), min(limit, MAX_ROWS))}
        return {**_listed(result, "samples", frame[cols], min(limit, MAX_ROWS), "the oldest samples"), "sources": [SOURCES["edna"], SOURCES["sst"]]}

    def sample_taxa(self, sample_id: str, limit: int = 30) -> dict:
        """Taxa detected in one sample, with the rank each was identified to."""
        sample = self.data.samples[self.data.samples.sample_id == sample_id]
        if sample.empty:
            return {"error": f"No sample {sample_id}"}
        taxa = self.data.detections[self.data.detections.sample_id == sample_id]
        # ANEMONE can list one name twice, with other names for the ranks below it.
        taxa = (taxa.groupby("taxon", as_index=False).agg(rank=("rank", "first"), family=("family", "first"), reads=("reads", "sum"),
                                                          copies_per_ml=("copies_per_ml", lambda values: values.sum(min_count=1)))
                .sort_values("reads", ascending=False, kind="stable"))
        found = _listed({}, "taxa", taxa[["taxon", "rank", "family", "reads", "copies_per_ml"]], min(limit, MAX_ROWS), "the taxa with the most reads")
        return {"sample": _records(sample[["sample_id", "site", "collected_utc", "lat", "lon", "water_temp_c",
                                           "sst_c", "is_control", "source_url"]])[0],
                "taxa_total": len(taxa), "by_rank": taxa["rank"].value_counts().to_dict(),
                **found, "limits": LIMITS["edna"][:2] + [LIMITS["edna"][4]], "sources": [SOURCES["edna"]]}

    def detection_frequency(self, taxon: str | None = None, place: str | None = None,
                            date_from: str | None = None, date_to: str | None = None,
                            months: list[int] | None = None, years: list[int] | None = None,
                            group_by: str | None = None, top: int = 10) -> dict:
        """How often taxa are detected: share of samples with each taxon, optionally by year, month, season or site."""
        frame, notes = self._select(place, date_from, date_to, months, years)
        if group_by == "site":
            frame = self._sites(frame)
        result = {"notes": notes, "samples_examined": len(frame), "limits": LIMITS["edna"],
                  "sources": [SOURCES["edna"]]}
        if frame.empty:
            return {**result, "error": "No samples match these filters."}
        if taxon:
            frame, det = self._detected(frame, taxon)
            result["taxon"] = taxon
            self._matched(result, det)
            if group_by in ("year", "month", "season", "site"):
                g = (frame.groupby(group_by).agg(samples=("detected", "size"), detected=("detected", "sum"))
                     .reset_index())
                g["frequency"] = (g.detected / g.samples).round(3)
                if group_by == "site":
                    g = g.sort_values(["detected", "samples", "site"], ascending=[False, False, True])
                _listed(result, "groups", g, MAX_GROUPS, "the sites where the most samples had the taxon")
            result.update(samples_with_taxon=int(frame.detected.sum()),
                          frequency=round(float(frame.detected.mean()), 3))
            exact = self._named_mask(det, taxon)
            if not exact.all():
                n = det[exact].sample_id.nunique()
                result.update(samples_where_not_identified_further=int(n), frequency_where_not_identified_further=round(n / len(frame), 3),
                              counting=f"{INSIDE} {NOT_FURTHER}")
            return result
        det = self.data.detections[self.data.detections.sample_id.isin(frame.sample_id)]
        ranking = det.groupby("taxon").sample_id.nunique().sort_values(ascending=False, kind="stable")
        top_taxa = ranking.head(min(top, 30))
        ranks = det.groupby("taxon")["rank"].first()
        rows = [{"taxon": t, "rank": ranks[t], "samples_with_taxon": int(n), "frequency": round(n / len(frame), 3)} for t, n in ranking.items()]
        _listed(result, "top_taxa", rows, len(top_taxa), "the names found in the most samples")
        result["counting"] = EXACT_NAMES
        if group_by in ("year", "month", "season", "site"):
            names = list(top_taxa.index)
            series = []
            for key, part in frame.groupby(group_by):
                d = det[det.sample_id.isin(part.sample_id)]
                counts = d[d.taxon.isin(names)].groupby("taxon").sample_id.nunique()
                series.append({group_by: _clean(key), "samples": len(part),
                               **{t: round(counts.get(t, 0) / len(part), 3) for t in names}})
            if group_by == "site":
                series.sort(key=lambda row: -row["samples"])
            _listed(result, "by_" + group_by, series, MAX_GROUPS, "the sites with the most samples")
        return result

    def compare_by_sst(self, taxon: str, place: str | None = None, months: list[int] | None = None,
                       years: list[int] | None = None, threshold_c: float | None = None) -> dict:
        """Detection frequency of a taxon in warmer versus cooler samples (satellite SST at each sample)."""
        frame, notes = self._select(place, months=months, years=years)
        frame = frame.dropna(subset=["sst_c"])
        if len(frame) < 6:
            return {"notes": notes, "error": f"Only {len(frame)} samples with SST match; too few to compare.",
                    "limits": LIMITS["comparison"]}
        frame, det = self._detected(frame, taxon)
        cut = float(threshold_c if threshold_c is not None else frame.sst_c.median())
        groups = []
        for label, part in (("cooler", frame[frame.sst_c < cut]), ("warmer", frame[frame.sst_c >= cut])):
            groups.append({"group": label, "samples": len(part), "samples_with_taxon": int(part.detected.sum()),
                           "frequency": round(float(part.detected.mean()), 3) if len(part) else None,
                           "sst_range_c": [round(float(part.sst_c.min()), 2), round(float(part.sst_c.max()), 2)] if len(part) else None})
        return {**self._matched({"notes": notes, "taxon": taxon}, det), "split_at_c": round(cut, 2),
                "split": "median SST of matching samples" if threshold_c is None else "given threshold",
                **({} if self._named_mask(det, taxon).all() else {"counting": INSIDE}),
                "groups": groups, "limits": LIMITS["edna"][:4] + LIMITS["sst"] + LIMITS["comparison"],
                "sources": [SOURCES["edna"], SOURCES["sst"]]}

    def sst_summary(self, place: str | None = None, months: list[int] | None = None,
                    years: list[int] | None = None, group_by: str | None = "year") -> dict:
        """Satellite SST at eDNA sample places and days: range and average, optionally by year, month or site."""
        frame, notes = self._select(place, months=months, years=years)
        frame = frame.dropna(subset=["sst_c"])
        if frame.empty:
            return {"notes": notes, "error": "No samples with SST match."}
        out = {"notes": notes, "samples": len(frame), "mean_c": round(float(frame.sst_c.mean()), 2),
               "min_c": round(float(frame.sst_c.min()), 2), "max_c": round(float(frame.sst_c.max()), 2),
               "limits": LIMITS["sst"], "sources": [SOURCES["sst"]]}
        if group_by in ("year", "month", "season", "site"):
            frame = self._sites(frame) if group_by == "site" else frame
            g = frame.groupby(group_by).sst_c.agg(["size", "mean", "min", "max"]).round(2).reset_index().rename(columns={"size": "samples"})
            if group_by == "site":
                g = g.sort_values(["samples", "site"], ascending=[False, True])
            _listed(out, "groups", g, MAX_GROUPS, "the sites with the most samples (the warmest or coldest may be missing)")
        return out

    def area_sst_series(self, place: str, date_from: str | None = None, date_to: str | None = None,
                        group_by: str = "month") -> dict:
        """Daily satellite SST at one representative ocean point of a named area (2017-2023): days available, missing dates, and means by month or year."""
        area = match_area(place)
        if not area:
            return {"error": f"'{place}' is not one of the named search areas: {sorted(AREAS)}"}
        frame = self.data.area_sst[self.data.area_sst.area == area[0]]
        if frame.empty:
            return {"error": f"No daily SST series has been built for {area[0]}."}
        start = pd.Timestamp(date_from) if date_from else frame.day.min()
        end = pd.Timestamp(date_to) if date_to else frame.day.max()
        frame = frame[frame.day.between(start, end)]
        calendar = pd.date_range(start, end, freq="D")
        valid = frame.dropna(subset=["sst_c"])
        missing = calendar.difference(valid.day)
        key = valid.day.dt.to_period("M" if group_by == "month" else "Y").astype(str).rename(group_by)
        g = valid.groupby(key).sst_c.agg(["size", "mean", "min", "max"]).round(2).reset_index().rename(columns={"size": "days"})
        listed = _listed({}, "missing_dates", [str(d.date()) for d in missing], 40, "the oldest dates")
        _listed(listed, "groups", g, 100, "the oldest")
        return {"area": area[0], "point": {"lat": float(frame.lat.iloc[0]), "lon": float(frame.lon.iloc[0])},
                "period": [str(start.date()), str(end.date())], "calendar_days": len(calendar),
                "days_with_sst": len(valid), "missing_days": len(missing),
                **listed,
                "limits": ["Values are daily MUR SST at one ocean grid point chosen near the area's eDNA sites, not an average over the whole area.",
                           "Missing days are days the MUR server returned no value for that point.", *LIMITS["places"]],
                "sources": [SOURCES["sst"]]}

    def ctd_profiles(self, area: str | None = None, station: str | None = None, date_from: str | None = None,
                     date_to: str | None = None, variable: str = "temperature_c",
                     depth_max_m: float | None = None, group_by: str = "month") -> dict:
        """CTD measurements (temperature_c, salinity, do_mg_l, chl_a, turbidity...) summarized by month, cast or depth."""
        p = self.data.profiles
        if variable not in p.columns:
            return {"error": f"Unknown variable. Use one of: {[c for c in p.columns if c not in ('cast_id','area','station','date','depth')]}"}
        if area:
            p = p[p.area.str.lower() == area.lower()]
        if station:
            p = p[p.station.str.lower() == station.lower()]
        if date_from:
            p = p[p.date >= pd.Timestamp(date_from)]
        if date_to:
            p = p[p.date <= pd.Timestamp(date_to)]
        if depth_max_m is not None:
            p = p[p.depth <= depth_max_m]
        p = p.dropna(subset=[variable])
        if p.empty:
            return {"error": "No CTD measurements match.", "limits": LIMITS["ctd"]}
        keys = {"month": p.date.dt.to_period("M").astype(str), "cast": p.cast_id,
                "depth": (p.depth // 5 * 5).astype(int)}
        group_by = group_by if group_by in keys else "month"
        g = p.groupby(keys[group_by].rename(group_by))[variable].agg(["size", "mean", "min", "max"]).round(3).reset_index().rename(columns={"size": "observations"})
        if group_by == "depth":
            g["depth"] = [f"{top}–{top + 5} m" for top in g.depth]
        if group_by == "cast":
            days = p.groupby("cast_id").date.min()
            g = g.assign(day=g.cast.map(days)).sort_values(["day", "cast"]).drop(columns="day")
        return {"variable": variable, "observations": len(p), "casts": int(p.cast_id.nunique()),
                "dates": [str(p.date.min().date()), str(p.date.max().date())],
                **_listed({}, "groups", g, MAX_GROUPS, "the oldest" if group_by != "depth" else "the shallowest"),
                "limits": LIMITS["ctd"], "sources": [SOURCES["ctd"]]}

    def explain_limits(self, topic: str) -> dict:
        """Plain caveats for a data source or a kind of comparison: edna, sst, ctd, comparison, places."""
        return {"topic": topic, "limits": LIMITS.get(topic, sum(LIMITS.values(), []))}


TOOL_NAMES = ("overview", "find_places", "list_samples", "sample_taxa", "detection_frequency",
              "compare_by_sst", "sst_summary", "area_sst_series", "ctd_profiles", "explain_limits")
