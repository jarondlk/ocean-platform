"""One plain summary of every sealed catalogue collection, for the combined catalogue page.

Each source family is sealed as its own catalogue snapshot. This module reads
them all once through the ordinary catalogue operations (so access rules are
the same as browsing) and keeps what the overview page draws:

- per dataset: source, title, project, record counts, period, review state;
- per dataset: counts by month (CTD days and metagenome months are rolled up);
- eDNA sample sites, rounded to 0.01 degrees and counted (per dataset and per project);
- the sea-temperature summary area.

Nothing is inferred: a date or place the catalogue does not hold stays absent.
Each catalogue call takes seconds, so the summary is built once in the
background per (access revision, snapshot set) and kept for the process life.
"""
from __future__ import annotations

import json
import logging
import threading
from functools import lru_cache
from pathlib import Path
from collections import Counter
from typing import Any, Callable

from orchestration.catalogue_service import CatalogueServiceError
from orchestration.catalogue_tools import invoke_catalogue
from orchestration.failures import kinds

logger = logging.getLogger("ocean.catalogue.summary")

SCHEMA = "ocean-catalogue-summary-v1"
VERSION = "context-catalogue-v1"
PAGE = 100
ROW_PAGE = 500  # the catalogue's largest page
MAX_PAGES = 200
# Pinned by deploy/gcp/beta/data/prepare_sst.py: the provisional Miyagi rectangle.
SST_AREA = {"south": 38.0, "north": 39.0, "west": 141.0, "east": 142.0}
_EMPTY = {"time_from": None, "time_to": None}


def full_scope() -> dict:
    point = {**_EMPTY, "bay": None, "station": None, "sample_id": None}
    box = {**_EMPTY, "lat_min": None, "lat_max": None, "lon_min": None, "lon_max": None}
    edna = {**box, "sample_id": None, "provider": None, "provider_project_id": None, "provider_run_id": None,
            "assignment_method": None, "taxon": None, "sample_kind": None, "is_control": None}
    return {"version": 1, "sources": {
        "ctd": {"enabled": True, "filters": dict(point)},
        "metagenome": {"enabled": True, "filters": dict(point)},
        "remote_sensing": {"enabled": True, "filters": {**box, "dataset_id": None}},
        "edna_metabarcoding": {"enabled": True, "filters": edna, "analysis_id": None},
    }}


STORED = Path(__file__).resolve().parents[1] / "catalogue_sources" / "catalogue_summary.json"


@lru_cache(maxsize=4)
def stored_summary(path: Path = STORED) -> dict | None:
    """The summary saved with the release (scripts/save_catalogue_summary.py), or None."""
    try:
        value = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return None
    if value.get("schema_version") != SCHEMA or not isinstance(value.get("datasets"), list):
        return None
    return value


def from_stored(stored: dict | None, visible: list[dict], revision: str) -> dict | None:
    """The stored summary cut to what this user can see, or None when it does not cover it.

    Every visible collection must be in the stored file with the same snapshot id; stored
    collections the user cannot see are left out, with their datasets and sample sites.
    """
    if not stored:
        return None
    ids = {s["snapshot_id"] for s in visible}
    if not ids <= {s["snapshot_id"] for s in stored["snapshots"]}:
        return None
    datasets = [d for d in stored["datasets"] if d["snapshot_id"] in ids]
    projects = {d.get("project") for d in datasets if d.get("family") == "edna_metabarcoding"}
    return {**stored, "access_revision": revision, "stored": True,
            "snapshots": [s for s in stored["snapshots"] if s["snapshot_id"] in ids],
            "datasets": datasets, "sites": [s for s in stored["sites"] if s[2] in projects]}


class SummaryUnavailable(Exception):
    def __init__(self, status: int, body: dict):
        super().__init__(status)
        self.status, self.body = status, body


def _month(label: Any) -> str | None:
    return label[:7] if isinstance(label, str) and len(label) >= 7 and label[4] == "-" else None


class CatalogueSummary:
    def __init__(self, service, browser, user):
        self.service, self.browser, self.user = service, browser, user
        self.scope = full_scope()

    def call(self, name: str, payload: dict) -> dict:
        status, body = invoke_catalogue(self.service, name, {"schema_version": VERSION, "scope": self.scope, **payload},
                                        lambda: self.user)
        if status != 200:
            raise SummaryUnavailable(status, body)
        return body

    def snapshots(self) -> tuple[list[dict], str]:
        found, cursor = [], None
        for _ in range(MAX_PAGES):
            try:
                page = self.browser.discover({"schema_version": VERSION, "scope": self.scope, "limit": PAGE, "cursor": cursor}, self.user)
            except CatalogueServiceError as failure:
                if failure.status_code >= 500:
                    logger.error("catalogue summary unavailable: %s", kinds(failure))
                raise
            found += page["snapshots"]
            cursor = page.get("next_cursor")
            if not cursor:
                return found, page.get("access_revision", "")
        raise SummaryUnavailable(503, {"error": {"code": "catalogue_unavailable", "message": "Too many snapshots"}})

    def datasets(self, snapshot_id: str) -> list[dict]:
        items, cursor = [], None
        for _ in range(MAX_PAGES):
            page = self.call("catalogue.list", {"snapshot_id": snapshot_id, "parent_id": None, "cursor": cursor, "limit": PAGE,
                "filters": {"roots": ["data"], "source_families": [], "kinds": ["dataset"], "search": None, "authorities": []},
                "ordering": [{"field": "id", "direction": "asc"}]})
            items += page["items"]
            cursor = page.get("next_cursor")
            if not cursor:
                return items
        raise SummaryUnavailable(503, {"error": {"code": "catalogue_unavailable", "message": "Too many datasets"}})

    def rows(self, snapshot_id: str, node_id: str, table: str) -> list[dict]:
        rows, offset = [], 0
        for _ in range(MAX_PAGES):
            page = self.call("catalogue.query", {"snapshot_id": snapshot_id, "operation_id": "c13.operation",
                "operation_version": "c13-v1", "input_ids": [node_id], "parameters": {"operation_id": "c12.table",
                "operation_version": "c12-v1", "parameters": {"table": table, "population": "raw"}, "limit": ROW_PAGE, "offset": offset}})
            rows += page.get("rows", [])
            offset = page.get("next_offset")
            if offset is None:
                return rows
        raise SummaryUnavailable(503, {"error": {"code": "catalogue_unavailable", "message": "Too many rows"}})

    def dataset(self, snapshot: dict, node: dict) -> tuple[dict, list]:
        family = node.get("source_family")
        months: Counter = Counter()
        sites: Counter = Counter()
        period, missing, project, samples, runs = None, None, None, None, None
        if family == "edna_metabarcoding":
            # One table read per dataset: its sample occurrences carry project, date and place.
            rows = self.rows(snapshot["snapshot_id"], node["id"], "occurrences")
            project = next((r["provider_project_id"] for r in rows if r.get("provider_project_id")), None)
            controls = sum(1 for r in rows if r.get("is_control") is True)
            samples = {"total": len(rows), "controls": controls}
            runs = sorted({r["provider_run_id"] for r in rows if isinstance(r.get("provider_run_id"), str) and r["provider_run_id"]})
            tables = {"occurrences": len(rows)}
            for row in rows:
                if row.get("is_control") is True:
                    continue
                if month := _month(row.get("collection_date_utc")):
                    months[month] += 1
                if isinstance(row.get("lat"), (int, float)) and isinstance(row.get("lon"), (int, float)):
                    sites[(round(row["lat"], 2), round(row["lon"], 2))] += 1
        else:
            details = self.call("catalogue.open", {"snapshot_id": snapshot["snapshot_id"], "object_id": node["id"],
                                                   "include_details": True})["details"]
            project = (details.get("overview") or {}).get("provider_project_id")
            tables = {t["name"]: t.get("row_count", t.get("rows")) for t in details.get("tables") or []
                      if isinstance(t, dict) and t.get("name")}
            coverage = details.get("coverage") or {}
            result = coverage.get("result") if isinstance(coverage, dict) else None
            cover_rows = (result or {}).get("rows") or []
            if family == "remote_sensing" and cover_rows:
                first = cover_rows[0]
                # The SST coverage row is a daily calendar: expected days minus the listed missing dates.
                period = {"start": "2020-01-01", "end": "2023-12-31"} if first.get("expected_days") == 1461 else None
                missing = first.get("missing_days")
            else:
                for row in cover_rows:
                    if month := _month(row.get("collection_period")):
                        months[month] += int(row.get("count") or 0)
        if months and period is None:
            ordered = sorted(months)
            period = {"start": ordered[0], "end": ordered[-1]}
        entry = {
            "snapshot_id": snapshot["snapshot_id"], "id": node["id"], "family": family, "title": node["title"],
            "collection": snapshot.get("label"), "project": project,
            "tables": tables, "period": period, "months": sorted(months.items()),
            "review": node.get("lifecycle", {}).get("scientific_approval"),
            "availability": node.get("availability", {}).get("status"),
        }
        if samples is not None:
            entry["samples"] = samples
            entry["runs"] = runs
        if family == "remote_sensing":
            entry["area"] = SST_AREA
            entry["missing_days"] = missing
        points = [[lat, lon, count] for (lat, lon), count in sorted(sites.items())]
        if family == "edna_metabarcoding":
            entry["sites"] = points
        return entry, points

    def build(self, found: tuple[list[dict], str] | None = None) -> dict:
        snapshots, revision = found or self.snapshots()
        datasets, sites = [], Counter()
        for snapshot in snapshots:
            for node in self.datasets(snapshot["snapshot_id"]):
                entry, points = self.dataset(snapshot, node)
                datasets.append(entry)
                for lat, lon, count in points:
                    sites[(lat, lon, entry["project"])] += count
        return {"schema_version": SCHEMA, "access_revision": revision,
                "snapshots": [{"snapshot_id": s["snapshot_id"], "label": s.get("label")} for s in snapshots],
                "datasets": datasets,
                "sites": [[lat, lon, project, count] for (lat, lon, project), count in sorted(sites.items(), key=str)]}


def _failure(exc: Exception) -> tuple[int, dict]:
    if isinstance(exc, SummaryUnavailable):
        return exc.status, exc.body
    if isinstance(exc, CatalogueServiceError):
        return exc.status_code, {"error": {"code": exc.code, "message": exc.message}}
    logger.exception("catalogue summary failed", exc_info=exc)
    return 503, {"error": {"code": "catalogue_unavailable", "message": "Catalogue is unavailable"}}


class SummaryCache:
    """One summary per key, built once in a background thread.

    get() returns ("ready", summary), ("building", None) or ("failed", (status, body)).
    A failure is reported once; the next request starts a fresh build.
    """

    def __init__(self):
        self._lock = threading.Lock()
        self._key: str | None = None
        self._value: dict | None = None
        self._error: tuple[int, dict] | None = None
        self._thread: threading.Thread | None = None

    def get(self, key: str, build: Callable[[], dict]):
        with self._lock:
            if self._key == key:
                if self._value is not None:
                    return "ready", self._value
                if self._error is not None:
                    error, self._key, self._error = self._error, None, None
                    return "failed", error
                return "building", None
            self._key, self._value, self._error = key, None, None
            self._thread = threading.Thread(target=self._run, args=(key, build), name="catalogue-summary", daemon=True)
            self._thread.start()
            return "building", None

    def _run(self, key: str, build: Callable[[], dict]) -> None:
        try:
            value, error = build(), None
        except Exception as exc:  # reported to the next request
            value, error = None, _failure(exc)
        with self._lock:
            if self._key == key:
                self._value, self._error = value, error

    def wait(self, timeout: float | None = None) -> None:
        if self._thread is not None:
            self._thread.join(timeout)
