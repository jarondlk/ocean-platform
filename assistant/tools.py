"""Read-only tools the chat assistant calls.

Every tool reads the built tables only, returns a small JSON-safe dict and
names its sources. Rates always come with their counts. Nothing here writes,
runs code from the model, or reaches the network.
"""
from __future__ import annotations

from dataclasses import dataclass
from difflib import get_close_matches
from functools import cached_property
import json
import math
from pathlib import Path
import re

import pandas as pd

from assistant.places import AREAS, areas_within, is_country, joined, left_out, match_area, named_within, plain, separate, site_id, whole_area

MAX_ROWS = 50
MAIN_SITES = 10
MAX_GROUPS = 60
GROUPS = ("year", "month", "season", "site")  # what eDNA samples can be grouped by
RANKS = ("species", "genus", "family")  # what taxa can be ranked by
NO_READING = 99999  # what the CTD files hold where an instrument gave no reading
SEASONS = {12: "winter", 1: "winter", 2: "winter", 3: "spring", 4: "spring", 5: "spring",
           6: "summer", 7: "summer", 8: "summer", 9: "autumn", 10: "autumn", 11: "autumn"}
# Checked against the product at NOAA: it holds these values itself, so they are kept.
ODD_SST = {"areas": ("Mutsu Bay", "Aomori"), "until": pd.Timestamp("2017-04-30"),
           "note": "This point's values from January to April 2017 look wrong: often near or below 0 °C and several degrees colder than in the same months of every later year, with a sudden jump around 1 May 2017. "
                   "They are like this in the satellite product itself. Say so with every number that includes them, also the lowest value or mean of 2017 or of the whole series, and never read a rise from 2017 as warming: compare years from 2018 on."}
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
# For the chat's lookups only; the pages say it in their own words.
TWICE = ("177 water samples were sequenced twice, and ANEMONE lists each of these results as a sample of its own, so OCEAN counts them twice: its 3,155 samples are about 2,978 different water samples. "
         "Give counts as the lookups return them. Mention this only when the question is how many samples there are in all, or how samples are counted.")
CELLS = "ANEMONE gives eDNA positions as the centres of grid cells of about 9 × 11 km: the water was taken up to about 7 km from the position shown, so distances from it are rough. Mention this only when positions or distances are asked for."
EDNA_NOTES = [TWICE, CELLS]
# A genus or family can be counted in two ways, which give different numbers.
UNKNOWN_NAME = ("OCEAN's eDNA data has no taxon named '{}'. Its names are scientific ones (species, genus or family); a common name or another spelling isn't recognised. "
                "This is not a zero: look the taxon up under its scientific name before saying anything about it. If that isn't found either, say that OCEAN has no record under this name, not that it was not detected.")
INSIDE = "samples_with_taxon counts every detection inside this group, also those named to a species or genus in it."
NOT_FURTHER = ("samples_where_not_identified_further counts only samples with a detection named exactly this, as the species pages and top_taxa do. "
               "A sample can be in both numbers.")
ONLY_TO_GENUS = "Most detections here are named only to the genus and may be this species too. Give both numbers in the first sentence. samples_with_genus counts the whole genus, this species included: never add the two."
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


def _no_group(group_by: str, known) -> dict:
    return {"error": f"Can't group by '{group_by}'. Use one of: {', '.join(known)}."}


def _whole(values: pd.Series, digits: int = 3) -> dict:
    """Mean, lowest and highest of all values together, which can't be worked out from those of groups."""
    return {"mean": round(float(values.mean()), digits), "min": round(float(values.min()), digits), "max": round(float(values.max()), digits)}


def _key(text: str) -> str:
    """A site name for comparing: letter case, spaces, hyphens and underscores don't matter."""
    return re.sub(r"[\s_-]+", "", plain(text))


def _has_word(site: str, wanted: str) -> bool:
    """Whether a site's name has this part (a `_key`) from the start of a word: "Yacht" in "AsamushiYachtHarbor", but not "Chiba" in "OtsuchiBay".

    Japanese is written without marks between words, so there a part can start anywhere."""
    def starts(at):
        this, before, after = site[at], site[at - 1:at], site[at + 1:at + 2]
        return (not before.isalnum() or this.isdigit() and not before.isdigit() or this.isupper() and (not before.isupper() or after.islower())
                or this.isalpha() and this.lower() == this.upper() or before.isalpha() and before.lower() == before.upper())
    return bool(wanted) and any(this.isalnum() and starts(at) and _key(site[at:]).startswith(wanted) for at, this in enumerate(site))


def last_day(date_to) -> pd.Timestamp:
    """The last day of an end date: "2021-06" and "2021" include all of the month or year."""
    return pd.Period(date_to).end_time.normalize()


def _name(taxon: str) -> str:
    """A taxon's name as it is compared: "Mugil_cephalus" and extra spaces are no other name."""
    return " ".join(taxon.replace("_", " ").split()).lower()


def similar_names(taxon: str, names) -> list[str]:
    """The names written almost like this one, the closest first."""
    known = {_name(name): name for name in names if isinstance(name, str) and name}
    return [known[close] for close in get_close_matches(_name(taxon), known, 3, 0.85)]


SIMILAR = "Names in the data written almost like it: {}. If one of these is what was meant, look it up and say which name was used."


def fitted(result, limit: int):
    """A result short enough for the model, as text. Its longest lists are shortened from the end, and not_shown counts what was taken off."""
    def text(value):
        return json.dumps(value, ensure_ascii=False, default=str)
    if len(text(result)) <= limit or not isinstance(result, dict):
        return text(result)
    result = json.loads(text(result))  # a copy in which no two places share a list

    def lists(value):
        for key, inner in value.items():
            if isinstance(inner, dict):
                yield from lists(inner)
            elif isinstance(inner, list) and key == "datasets":  # each holds lists of its own
                for one in inner:
                    if isinstance(one, dict):
                        yield from lists(one)
            elif isinstance(inner, list) and len(inner) > 1 and key not in ("limits", "sources"):
                yield len(text(inner)), value, key
    while len(text(result)) > limit and (found := list(lists(result))):
        _, holder, key = max(found, key=lambda f: f[0])
        off = max(1, len(holder[key]) // 10)
        del holder[key][-off:]
        cut = holder.setdefault("not_shown", {})
        cut[key] = cut.get(key, 0) + off
        if f"{key}: " not in cut.get("note", "") and "Only the oldest" not in cut.get("note", ""):
            cut["note"] = f"{cut.get('note', '')} {key}: only the first are listed.".strip()
        if holder.get("shown") == len(holder[key]) + off:
            holder["shown"] -= off
    return text(result)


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

    WHOLE = "Japan"  # what all samples are from
    COUNTRY_NOTE = "read as the whole country: no samples left out by place."

    def _where(self, place: str) -> tuple[pd.Series, str | None, str]:
        """Which samples a place name means, the name to show for it (None: everywhere), and how it was read.

        A site's own name comes first, then a whole area name, then part of a site name from the start of a word,
        then a site or area named inside the text, such as "Asamushi, Aomori". Places joined by "and" are taken together,
        and "except" leaves the place after it out."""
        samples = self.data.samples
        against = f"'{place}' matched against ANEMONE site names:"
        if (exact := self._exact_site(place)).any():
            return exact, place.strip(), f"{against} the site of exactly this name."
        if is_country(place):
            return pd.Series(True, index=samples.index), None, f"'{place}' {self.COUNTRY_NOTE}"
        if area := whole_area(place):
            return self._in_area(place, area)
        sites, wanted = self._sites(samples).site.fillna(""), _key(place)
        written = samples.site.fillna("")  # with the year in front, where there is one
        hit = (sites.map(_key) == wanted) | (written.map(_key) == wanted) if wanted else pd.Series(False, index=samples.index)
        if not hit.any():
            hit = written.isin([name for name in written.unique() if _has_word(name, wanted)]) | (samples.site_code.fillna("").str.casefold() == place.strip().casefold())
        if not hit.any() and (parts := left_out(place)):
            return self._except(place, *parts)
        if not hit.any() and len(parts := joined(place)) > 1 and any(whole_area(part) or areas_within(part) or self._exact_site(part).any() for part in parts):
            return self._together(place, parts)
        if hit.any():
            shown = _listed({}, "sites", sites[hit].value_counts().sort_index().sort_values(ascending=False, kind="stable").index.tolist(), 5, "the first")
            left = shown.get("not_shown", {}).get("sites", 0)
            # The name shown is of the sites taken, never of a place that only sounds like them.
            return (hit, shown["sites"][0] + (f" +{left + len(shown['sites']) - 1}" if len(shown["sites"]) > 1 else ""),
                    f"{against} samples of {', '.join(shown['sites'])}{f' and {left} more sites' if left else ''} were taken.")
        inside = named_within(place, ((name, name) for name in sites.unique() if len(name) > 2))
        areas = areas_within(place)
        if len(inside) > 1 or not inside and separate(areas):
            return self._together(place, inside or [name for name, _ in areas])
        if inside:
            unused = [*inside[1:], *(name for name, _ in areas)]
            hit, shown, note = sites == inside[0], inside[0], f"{against} samples of {inside[0]} were taken."
        elif areas:
            unused, (hit, shown, note) = [name for name, _ in areas[1:]], self._in_area(place, areas[0])
        else:
            return hit, None, f"{against} no site or named area has this name, so nothing was found."
        return hit, shown, note + (f" Also named but not used: {', '.join(unused)}." if unused else "")

    def _together(self, place, parts):
        """The samples of several places named in one text."""
        found = [(part, *self._where(part)) for part in dict.fromkeys(parts)]
        used = [(part, hit, shown) for part, hit, shown, _ in found if shown or hit.any()]
        unknown = [part for part, hit, shown, _ in found if not (shown or hit.any())]
        names, hit = [shown or part for part, _, shown in used], pd.concat([hit for _, hit, _ in used], axis=1).any(axis=1)
        if len(used) == 1:
            note = f"'{place}': only samples of {names[0]} were taken."
        else:
            note = f"'{place}' names several places: samples of {' and '.join(names)} were taken together. For numbers of each, look each up alone."
        return hit, " + ".join(names), note + (f" No site or named area is called {' or '.join(repr(part) for part in unknown)}: say that it is not included." if unknown else "")

    def _except(self, place, base, out):
        """The samples of `base` ("": everywhere) that are not from `out`."""
        samples = self.data.samples
        inside, name, _ = self._where(base) if base else (pd.Series(True, index=samples.index), None, "")
        away, without, told = self._where(out)
        if not (without or away.any()) or base and not (name or inside.any()):
            unknown = out if not (without or away.any()) else base
            return pd.Series(False, index=samples.index), None, f"'{place}': no site or named area is called '{unknown}', so nothing was found."
        # Whether a sample without a position is from an area can't be known; one from a site is known by its name.
        unplaced = samples.lat.isna() & ~away if whole_area(out) or areas_within(out) else pd.Series(False, index=samples.index)
        hit, label = inside & ~away & ~unplaced, f"{name or self.WHOLE} − {f'({without})' if ' + ' in (without or '') else without or out}".strip()  # read alike in English and Japanese
        dropped = int((inside & unplaced & ~samples.is_control).sum())
        unknown = told[at:].replace("is not included", "could not be left out") if (at := told.find(" No site or named area")) >= 0 else ""
        return hit, label, (f"'{place}' read as {name or 'all samples'} without those of {without or out}: they were left out.{unknown}"
                            + (f" {dropped} sample(s) without a position were left out too, as they may be from there." if dropped else ""))

    def _in_area(self, place, area):
        (s, n, w, e), samples = area[1], self.data.samples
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
            frame = frame[frame.collected_utc < last_day(date_to).tz_localize("UTC") + pd.Timedelta(days=1)]
        if months:
            frame = frame[frame.month.isin(months)]
        if years:
            frame = frame[frame.year.isin(years)]
        return frame, notes

    @staticmethod
    def _named_mask(frame, taxon):
        """Detections named exactly this."""
        return frame.taxon.str.lower() == _name(taxon)

    @staticmethod
    def _taxon_mask(frame, taxon):
        """Detections named this or inside this genus or family."""
        name = _name(taxon)
        return ((frame.taxon.str.lower() == name) | (frame.species.str.lower() == name)
                | (frame.genus.str.lower() == name) | (frame.family.str.lower() == name))

    def _detected(self, frame, taxon):
        """The samples with whether the taxon was detected in each, and the detections that count for it."""
        det = self.data.detections[self.data.detections.sample_id.isin(frame.sample_id)]
        det = det[self._taxon_mask(det, taxon)]
        return frame.assign(detected=frame.sample_id.isin(det.sample_id)), det

    def _only_to_genus(self, frame, taxon) -> dict:
        """For a species that more samples have only as its genus: the samples of the whole genus."""
        every = self.data.detections
        genus = every.genus[(every["rank"] == "species") & self._named_mask(every, taxon)].fillna("")
        if genus.empty or not genus.iloc[0]:
            return {}
        here = every[every.sample_id.isin(frame.sample_id)]
        if here.sample_id[self._named_mask(here, genus.iloc[0])].nunique() <= frame.detected.sum():
            return {}
        return {"often_named_only_to_genus": {"genus": genus.iloc[0], "samples_with_genus": int(here.sample_id[self._taxon_mask(here, genus.iloc[0])].nunique()), "note": ONLY_TO_GENUS}}

    def _name_known(self, taxon) -> bool:
        """Whether any detection in OCEAN counts for this name, wherever and whenever it was."""
        return bool(self._taxon_mask(self.data.detections, taxon).any())

    def _unknown(self, taxon) -> str:
        """What to tell the model about a name that OCEAN's data doesn't have."""
        det = self.data.detections
        similar = similar_names(taxon, pd.unique(pd.concat([det.taxon, det.species, det.genus, det.family])))
        return UNKNOWN_NAME.format(taxon) + (" " + SIMILAR.format(", ".join(similar)) if similar else "")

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
            "edna": {"samples": len(real), "negative_controls": int(s.is_control.sum()), "samples_and_negative_controls": len(s),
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
            "limits": EDNA_NOTES, "sources": list(SOURCES.values()),
        }

    def find_places(self, name: str) -> dict:
        """Match a place to named areas and ANEMONE sites, with sample counts and coordinates. Here and wherever a lookup takes a place, "Miyagi and Okinawa" counts both together and "Northern Japan except Hokkaido" or "except Hokkaido" leaves one out."""
        frame, notes = self._select(place=name)
        sites = (self._sites(frame).dropna(subset=["lat"]).groupby(["site", "site_code"], as_index=False)
                 .agg(samples=("sample_id", "size"), lat=("lat", "mean"), lon=("lon", "mean"),
                      first=("collected_utc", "min"), last=("collected_utc", "max"))
                 .sort_values("samples", ascending=False))
        result = {"query": name, "notes": notes, "samples": len(frame), "site_count": len(sites), "sites": _records(sites, MAIN_SITES)}
        if len(sites) > MAIN_SITES:  # counted here, so that an answer need not add them up
            rest = sites.iloc[MAIN_SITES:]
            result["other_sites"] = _listed({"site_count": len(rest), "samples": int(rest.samples.sum())}, "sites", rest, MAX_ROWS - MAIN_SITES, "the sites with the most samples")
        return {**result, "limits": LIMITS["places"] + EDNA_NOTES, "sources": [SOURCES["edna"]]}

    def list_samples(self, place: str | None = None, date_from: str | None = None, date_to: str | None = None,
                     months: list[int] | None = None, years: list[int] | None = None,
                     include_controls: bool = False, limit: int = 20) -> dict:
        """eDNA samples matching place and time filters, with SST, in-situ temperature and sampling device (bucket or bottle), the number of samples by site and by device, and the average of the recorded water temperatures."""
        frame, notes = self._select(place, date_from, date_to, months, years, include_controls)
        counts = self.data.detections.groupby("sample_id").taxon.nunique().rename("taxa_detected")
        frame = frame.merge(counts, left_on="sample_id", right_index=True, how="left").sort_values("collected_utc")
        cols = ["sample_id", "site", "collected_utc", "lat", "lon", "water_temp_c", "salinity", "sst_c",
                "distance_km", "is_control", "taxa_detected", "source_url"]
        by_device = {}
        if "device" in frame:  # a person's own samples are given without it
            cols, by_device = [*cols, "device"], {"samples_by_device": frame.device.fillna("").replace("", "not recorded").value_counts().to_dict()}
        limit = min(max(limit, 1), MAX_ROWS)
        result = {"notes": notes, "total": len(frame), "shown": min(len(frame), limit), **by_device}
        if len(water := pd.to_numeric(frame.water_temp_c, errors="coerce").dropna()):
            result["recorded_water_temp_c"] = {"samples": len(water), "mean": round(float(water.mean()), 2), "min": float(water.min()), "max": float(water.max())}
        # A map places a sample by its site: these are the ones it can't show.
        named = self._sites(frame).site
        if away := int((~named.isin(named[frame.lat.notna()])).sum()):
            result["samples_at_sites_without_position"] = away
        by_site = named.value_counts().rename_axis("site").reset_index(name="samples").sort_values(["samples", "site"], ascending=[False, True])
        _listed(result, "samples_by_site", by_site, 20, "the sites with the most samples")
        result["site_count"] = len(by_site)
        return {**_listed(result, "samples", frame[cols], limit, "the oldest samples"), "limits": EDNA_NOTES, "sources": [SOURCES["edna"], SOURCES["sst"]]}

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
        found = _listed({}, "taxa", taxa[["taxon", "rank", "family", "reads", "copies_per_ml"]], min(max(limit, 1), MAX_ROWS), "the taxa with the most reads")
        return {"sample": _records(sample[["sample_id", "site", "collected_utc", "lat", "lon", "water_temp_c",
                                           "sst_c", "is_control", "source_url"]])[0],
                "taxa_total": len(taxa), "by_rank": taxa["rank"].value_counts().to_dict(),
                **found, "limits": LIMITS["edna"][:2] + [LIMITS["edna"][4]], "sources": [SOURCES["edna"]]}

    def detection_frequency(self, taxon: str | None = None, place: str | None = None,
                            date_from: str | None = None, date_to: str | None = None,
                            months: list[int] | None = None, years: list[int] | None = None,
                            group_by: str | None = None, top: int = 10, rank: str | None = None) -> dict:
        """How often taxa are detected: share of samples with each taxon, optionally by year, month, season or site. Without a taxon it ranks the names found most; rank="species" ranks only species: use it when species (種) are asked for. rank="genus" or "family" (科) ranks whole genera or families, with everything found in them."""
        if group_by and group_by not in GROUPS:
            return _no_group(group_by, GROUPS)
        rank = rank.strip().lower() if rank else None
        if rank and rank not in RANKS:
            return {"error": f"Can't rank by '{rank}'. Use one of: {', '.join(RANKS)}."}
        frame, notes = self._select(place, date_from, date_to, months, years)
        if group_by == "site":
            frame = self._sites(frame)
        result = {"notes": notes, "samples_examined": len(frame), "limits": LIMITS["edna"] + EDNA_NOTES,
                  "sources": [SOURCES["edna"]]}
        if frame.empty:
            return {**result, "error": "No samples match these filters."}
        if taxon:
            frame, det = self._detected(frame, taxon)
            result["taxon"] = taxon
            if not self._name_known(taxon):
                return {**result, "error": self._unknown(taxon)}
            self._matched(result, det)
            if group_by:
                g = (frame.groupby(group_by).agg(samples=("detected", "size"), detected=("detected", "sum"))
                     .reset_index())
                g["frequency"] = (g.detected / g.samples).round(3)
                if group_by == "site":
                    g = g.sort_values(["detected", "samples", "site"], ascending=[False, False, True])
                    result.update(site_count=len(g), sites_with_taxon=int((g.detected > 0).sum()))
                    if len(g) > MAX_GROUPS:
                        result["highest_frequency_sites"] = _records(g.sort_values(["frequency", "samples", "site"], ascending=[False, False, True]), MAIN_SITES)
                _listed(result, "groups", g, MAX_GROUPS, "the sites where the most samples had the taxon")
            result.update(samples_with_taxon=int(frame.detected.sum()),
                          frequency=round(float(frame.detected.mean()), 3))
            exact = self._named_mask(det, taxon)
            if not exact.all():
                n = det[exact].sample_id.nunique()
                result.update(samples_where_not_identified_further=int(n), frequency_where_not_identified_further=round(n / len(frame), 3),
                              counting=f"{INSIDE} {NOT_FURTHER}")
            return {**result, **self._only_to_genus(frame, taxon)}
        det = self.data.detections[self.data.detections.sample_id.isin(frame.sample_id)]
        if rank == "species":
            every = det.taxon.nunique()
            det = det[det["rank"] == rank]
            result.update(only_rank=rank, names_of_other_ranks_left_out=every - det.taxon.nunique())
        elif rank:
            names = det[rank].fillna("")
            det = det.assign(taxon=names, rank=rank)[(names != "") & ~names.str.startswith("unidentified")]
        ranking = det.groupby("taxon").sample_id.nunique().sort_values(ascending=False, kind="stable")
        top_taxa = ranking.head(min(top, 30))
        ranks = det.groupby("taxon")["rank"].first()
        rows = [{"taxon": t, "rank": ranks[t], "samples_with_taxon": int(n), "frequency": round(n / len(frame), 3)} for t, n in ranking.items()]
        _listed(result, "top_taxa", rows, len(top_taxa), "the names found in the most samples")
        result["counting"] = f"Each number counts every detection inside the {rank}, also those named to a species in it." if rank in ("genus", "family") else EXACT_NAMES
        if group_by:
            names = list(top_taxa.index)
            series = []
            for key, part in frame.groupby(group_by):
                d = det[det.sample_id.isin(part.sample_id)]
                counts = d[d.taxon.isin(names)].groupby("taxon").sample_id.nunique()
                series.append({group_by: _clean(key), "samples": len(part),
                               **{t: round(counts.get(t, 0) / len(part), 3) for t in names}})
            if group_by == "site":
                series.sort(key=lambda row: -row["samples"])
                result["site_count"] = len(series)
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
        if not self._name_known(taxon):
            return {"notes": notes, "taxon": taxon, "error": self._unknown(taxon), "limits": LIMITS["edna"][:4]}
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
                "groups": groups, "limits": LIMITS["edna"][:4] + [TWICE] + LIMITS["sst"] + LIMITS["comparison"],
                "sources": [SOURCES["edna"], SOURCES["sst"]]}

    def sst_summary(self, place: str | None = None, months: list[int] | None = None,
                    years: list[int] | None = None, group_by: str | None = "year") -> dict:
        """Satellite SST at eDNA sample places and days: range and average, optionally by year, month, season or site (then also the number of sites and the warmest and coolest of all). Some samples have no SST: not for counting samples."""
        if group_by and group_by not in GROUPS:
            return _no_group(group_by, GROUPS)
        frame, notes = self._select(place, months=months, years=years)
        matching, frame = len(frame), frame.dropna(subset=["sst_c"])
        if frame.empty:
            return {"notes": notes, "error": "No samples with SST match."}
        out = {"notes": notes, "samples": matching, "samples_with_sst": len(frame), "samples_without_sst": matching - len(frame), "mean_c": round(float(frame.sst_c.mean()), 2),
               "min_c": round(float(frame.sst_c.min()), 2), "max_c": round(float(frame.sst_c.max()), 2),
               "limits": LIMITS["sst"], "sources": [SOURCES["sst"]]}
        if group_by:
            frame = self._sites(frame) if group_by == "site" else frame
            g = frame.groupby(group_by).sst_c.agg(["size", "mean", "min", "max"]).round(2).reset_index().rename(columns={"size": "samples_with_sst"})
            if group_by == "site":
                out["site_count"] = len(g)
                if len(g) > MAX_GROUPS:
                    for key, coolest in (("warmest_sites", False), ("coolest_sites", True)):  # of all sites, by mean
                        out[key] = _records(g.sort_values(["mean", "samples_with_sst", "site"], ascending=[coolest, False, True]), MAIN_SITES)
                g = g.sort_values(["samples_with_sst", "site"], ascending=[False, True])
            _listed(out, "groups", g, MAX_GROUPS, "the sites with the most samples (for the warmest or coldest, see warmest_sites and coolest_sites)")
        return out

    def area_sst_series(self, place: str, date_from: str | None = None, date_to: str | None = None,
                        group_by: str = "month") -> dict:
        """Daily satellite SST at one representative ocean point of a named area (2017-2023): days available, missing dates, and means by month or year, or by season over all years of the period together."""
        group_by = group_by or "month"
        if group_by not in ("month", "year", "season"):
            return _no_group(group_by, ("month", "year", "season"))
        area, named = match_area(place), [] if whole_area(place) else areas_within(place)
        if len(named) > 1 and (separate(named) or len(joined(place)) > 1):
            return {"error": f"'{place}' names several areas: {', '.join(name for name, _ in named)}. Each has a series of its own; ask for one at a time."}
        if not area:
            return {"error": f"'{place}' is not one of the named search areas: {sorted(AREAS)}"}
        frame = self.data.area_sst[self.data.area_sst.area == area[0]]
        if frame.empty:
            return {"error": f"No daily SST series has been built for {area[0]}."}
        first, last = frame.day.min(), frame.day.max()
        start = pd.Timestamp(date_from) if date_from else first
        end = last_day(date_to) if date_to else last
        kept = {"series": [str(first.date()), str(last.date())]}  # days outside it are not missing from the satellite data
        if start > last or end < first or start > end:
            return {"area": area[0], **kept, "error": f"OCEAN's daily series for {area[0]} runs from {first.date()} to {last.date()}; nothing in it matches this period."}
        start, end = max(start, first), min(end, last)
        frame = frame[frame.day.between(start, end)]
        calendar = pd.date_range(start, end, freq="D")
        valid = frame.dropna(subset=["sst_c"])
        missing = calendar.difference(valid.day)
        key = (valid.day.dt.month.map(SEASONS) if group_by == "season" else valid.day.dt.to_period("M" if group_by == "month" else "Y").astype(str)).rename(group_by)
        g = valid.groupby(key).sst_c.agg(["size", "mean", "min", "max"]).round(2).reset_index().rename(columns={"size": "days"})
        listed = _listed({}, "missing_dates", [str(d.date()) for d in missing], 40, "the oldest dates")
        _listed(listed, "groups", g, 100, "the oldest")
        return {"area": area[0], "point": {"lat": float(frame.lat.iloc[0]), "lon": float(frame.lon.iloc[0])},
                **kept, **({"odd_values": ODD_SST["note"]} if area[0] in ODD_SST["areas"] and start <= ODD_SST["until"] else {}),
                "period": [str(start.date()), str(end.date())], "calendar_days": len(calendar),
                "days_with_sst": len(valid), "missing_days": len(missing),
                **listed,
                "limits": ["Values are daily MUR SST at one ocean grid point chosen near the area's eDNA sites, not an average over the whole area.",
                           "Missing days are days the MUR server returned no value for that point.", *LIMITS["places"]],
                "sources": [SOURCES["sst"]]}

    def ctd_profiles(self, area: str | None = None, station: str | None = None, date_from: str | None = None,
                     date_to: str | None = None, variable: str = "temperature_c",
                     depth_max_m: float | None = None, group_by: str = "month") -> dict:
        """CTD measurements (temperature_c, salinity, do_mg_l, chl_a, turbidity...) summarized by month, year, season, station, cast or depth, with the deepest measurement of each station."""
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
            p = p[p.date <= last_day(date_to)]
        if depth_max_m is not None:
            p = p[p.depth <= depth_max_m]
        p = p.dropna(subset=[variable])
        if p.empty:
            return {"error": "No CTD measurements match.", "limits": LIMITS["ctd"]}
        keys = {"month": p.date.dt.to_period("M").astype(str), "year": p.date.dt.year, "season": p.date.dt.month.map(SEASONS), "station": p.area + " " + p.station,
                "cast": p.cast_id, "depth": (p.depth // 5 * 5).astype(int)}
        group_by = group_by or "month"
        if group_by not in keys:
            return _no_group(group_by, keys)
        g = p.groupby(keys[group_by].rename(group_by))[variable].agg(["size", "mean", "min", "max"]).round(3).reset_index().rename(columns={"size": "observations"})
        if group_by == "depth":
            g["depth"] = [f"{top}–{top + 5} m" for top in g.depth]
        if group_by == "cast":
            days = p.groupby("cast_id").date.min()
            g = g.assign(day=g.cast.map(days)).sort_values(["day", "cast"]).drop(columns="day")
        if group_by == "station":
            g["max_depth_m"] = g[group_by].map(p.groupby(keys[group_by]).depth.max())
        return {"variable": variable, "areas": sorted(p.area.unique()), **({"note": f"Station {station} exists in each of these areas and all are taken together here: for one area, ask again with area."} if station and p.area.nunique() > 1 else {}),
                "observations": len(p), "casts": int(p.cast_id.nunique()), "max_depth_m": float(p.depth.max()), **_whole(p[variable]),
                "dates": [str(p.date.min().date()), str(p.date.max().date())],
                **_listed({}, "groups", g, MAX_GROUPS, {"depth": "the shallowest", "station": "the first by name"}.get(group_by, "the oldest")),
                "limits": LIMITS["ctd"], "sources": [SOURCES["ctd"]]}

    def explain_limits(self, topic: str) -> dict:
        """Plain caveats for a data source or a kind of comparison: edna, sst, ctd, comparison, places."""
        limits = {**LIMITS, "edna": LIMITS["edna"] + EDNA_NOTES}
        return {"topic": topic, "limits": limits.get(topic, sum(limits.values(), []))}


TOOL_NAMES = ("overview", "find_places", "list_samples", "sample_taxa", "detection_frequency",
              "compare_by_sst", "sst_summary", "area_sst_series", "ctd_profiles", "explain_limits")
