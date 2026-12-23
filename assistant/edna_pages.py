"""Site and taxon pages for the ANEMONE eDNA data: plain summaries computed from the built tables.

Read-only and deterministic: no model is involved. Negative controls are left out everywhere.
A site is a sampling place by name; a leading year ("2020-AjiroOnsenBeach") is dropped so a
place sampled in several years has one page. Surface and bottom samples stay separate sites.
Taxa are named by their scientific name at the rank ANEMONE assigned.
"""
from __future__ import annotations

from functools import cached_property
import math
import re

import pandas as pd

from assistant.tools import LIMITS, SOURCES, OceanData

_YEAR_PREFIX = re.compile(r"^\d{4}-")
MAX_SITE_TAXA = 2000  # above any site today (576), so two sites can be compared without gaps


def site_id(name: str) -> str:
    return _YEAR_PREFIX.sub("", name or "").strip()


def _num(value, digits: int | None = None):
    if value is None:
        return None
    try:
        number = float(value)
    except (TypeError, ValueError):
        return None
    if math.isnan(number) or math.isinf(number):
        return None
    return round(number, digits) if digits is not None else number


def _day(value) -> str | None:
    return None if value is None or pd.isna(value) else pd.Timestamp(value).date().isoformat()


def _rank(value) -> str | None:
    """A higher rank's name, or None where ANEMONE wrote a placeholder such as "unidentified Zoarcales"."""
    if value is None or (isinstance(value, float) and math.isnan(value)) or pd.isna(value):
        return None
    text = str(value).strip()
    return None if not text or text.lower().startswith("unidentified") else text


def _share(hit: int, total: int) -> float | None:
    return round(hit / total, 4) if total else None


class EdnaPages:
    def __init__(self, data: OceanData):
        self.data = data

    @cached_property
    def samples(self) -> pd.DataFrame:
        frame = self.data.samples
        frame = frame[~frame.is_control.astype(bool)].copy()
        frame["site_id"] = frame.site.map(site_id)
        return frame

    @cached_property
    def detections(self) -> pd.DataFrame:
        det = self.data.detections
        return det[det.sample_id.isin(self.samples.sample_id)].merge(
            self.samples[["sample_id", "site_id", "collected_utc", "year", "month"]], on="sample_id")

    @cached_property
    def _site_rows(self) -> dict[str, dict]:
        taxa = self.detections.groupby("site_id").taxon.nunique()
        rows = {}
        for sid, part in self.samples.groupby("site_id"):
            rows[sid] = {
                "id": sid, "name": sid, "codes": sorted(part.site_code.dropna().unique().tolist()),
                "projects": sorted(part.project.dropna().unique().tolist()),
                "lat": _num(part.lat.median(), 5), "lon": _num(part.lon.median(), 5),
                "samples": int(len(part)), "taxa": int(taxa.get(sid, 0)),
                "first": _day(part.collected_utc.min()), "last": _day(part.collected_utc.max()),
            }
        return rows

    @cached_property
    def _taxon_rows(self) -> dict[str, dict]:
        det = self.detections
        rows = {}
        for name, part in det.groupby("taxon"):
            first = part.iloc[0]
            rows[name] = {
                "name": name, "rank": first["rank"],
                **{rank: _rank(first[rank]) for rank in ("class", "order", "family", "genus")},
                "samples_detected": int(part.sample_id.nunique()), "sites": int(part.site_id.nunique()),
                "first": _day(part.collected_utc.min()), "last": _day(part.collected_utc.max()),
            }
        return rows

    def coverage(self) -> dict:
        s = self.samples
        return {"samples": int(len(s)), "sites": len(self._site_rows), "taxa": len(self._taxon_rows),
                "first": _day(s.collected_utc.min()), "last": _day(s.collected_utc.max())}

    # -- lists ------------------------------------------------------------
    def sites(self) -> dict:
        rows = sorted(self._site_rows.values(), key=lambda r: r["name"].lower())
        return {"coverage": self.coverage(), "sites": rows, "source": SOURCES["edna"]}

    def taxa(self) -> dict:
        total = len(self.samples)
        rows = [{**row, "share": _share(row["samples_detected"], total)}
                for row in sorted(self._taxon_rows.values(), key=lambda r: (-r["samples_detected"], r["name"]))]
        return {"coverage": self.coverage(), "taxa": rows, "source": SOURCES["edna"]}

    # -- pages --------------------------------------------------------------
    def site(self, sid: str) -> dict | None:
        info = self._site_rows.get(sid)
        if info is None:
            return None
        s = self.samples[self.samples.site_id == sid]
        det = self.detections[self.detections.site_id == sid]
        total = len(s)
        months = s.collected_utc.dt.strftime("%Y-%m").value_counts().sort_index()
        found = det.groupby("taxon").agg(rank=("rank", "first"), family=("family", "first"),
                                         detected=("sample_id", "nunique"), first=("collected_utc", "min"),
                                         last=("collected_utc", "max")).reset_index()
        found = found.sort_values(["detected", "taxon"], ascending=[False, True]).head(MAX_SITE_TAXA)
        temperature = s.sort_values("collected_utc")[["collected_utc", "water_temp_c", "sst_c"]]
        return {
            **info,
            "samples_by_month": [{"month": m, "samples": int(n)} for m, n in months.items()],
            "taxa_found": [{"name": r.taxon, "rank": r.rank, "family": _rank(r.family),
                            "samples_detected": int(r.detected), "share": _share(int(r.detected), total),
                            "first": _day(r.first), "last": _day(r.last)} for r in found.itertuples()],
            "taxa_listed": int(len(found)),
            "temperature": [{"date": _day(r.collected_utc), "water_temp_c": _num(r.water_temp_c, 2),
                             "sst_c": _num(r.sst_c, 2)} for r in temperature.itertuples()],
            "limits": LIMITS["edna"] + LIMITS["sst"], "sources": [SOURCES["edna"], SOURCES["sst"]],
        }

    def taxon(self, name: str) -> dict | None:
        info = self._taxon_rows.get(name)
        if info is None:
            return None
        s, det = self.samples, self.detections[self.detections.taxon == name]
        hit = set(det.sample_id)
        flagged = s.assign(detected=s.sample_id.isin(hit))

        def grouped(key: str) -> list[dict]:
            g = flagged.groupby(key).agg(samples=("detected", "size"), detected=("detected", "sum")).reset_index()
            return [{key: int(r[key]), "samples": int(r.samples), "detected": int(r.detected),
                     "share": _share(int(r.detected), int(r.samples))} for _, r in g.iterrows()]

        effort = flagged[flagged.site_id.isin(det.site_id.unique())].groupby("site_id").agg(
            samples=("detected", "size"), detected=("detected", "sum"))
        seen = det.groupby("site_id").collected_utc.agg(["min", "max"]).rename(columns={"min": "first", "max": "last"})
        by_site = effort.join(seen).reset_index()
        sites = []
        for r in by_site.sort_values(["detected", "site_id"], ascending=[False, True]).itertuples():
            row = self._site_rows[r.site_id]
            sites.append({"id": r.site_id, "name": row["name"], "lat": row["lat"], "lon": row["lon"],
                          "samples": int(r.samples), "detected": int(r.detected),
                          "share": _share(int(r.detected), int(r.samples)), "first": _day(r.first), "last": _day(r.last)})
        return {
            **info, "samples_total": int(len(s)), "share": _share(len(hit), len(s)),
            "by_year": grouped("year"), "by_month": grouped("month"), "sites_detected": sites,
            "limits": LIMITS["edna"], "sources": [SOURCES["edna"]],
        }
