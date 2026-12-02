"""The combined catalogue summary reads every sealed collection through ordinary catalogue calls."""
import json

from api import catalogue_summary_routes as routes
from api.auth import route_permission
from api.v1_host import READ_POST_PATHS
from orchestration import catalogue_summary as summary_module
from orchestration.catalogue_summary import CatalogueSummary, SummaryCache

LIFECYCLE = {"scientific_approval": "not_reviewed"}


def node(id_, family, title):
    return {"id": id_, "source_family": family, "title": {"en": title, "ja": title}, "lifecycle": LIFECYCLE,
            "availability": {"status": "available"}}


SNAPSHOTS = [{"snapshot_id": "a" * 64, "label": {"en": "eDNA", "ja": "eDNA"}},
             {"snapshot_id": "b" * 64, "label": {"en": "CTD", "ja": "CTD"}},
             {"snapshot_id": "c" * 64, "label": {"en": "SST", "ja": "SST"}}]
NODES = {"a" * 64: [node("e1", "edna_metabarcoding", "ANEMONE — 2022EarthWatch")],
         "b" * 64: [node("c1", "ctd", "CTD")], "c" * 64: [node("s1", "remote_sensing", "MUR")]}
DETAILS = {
    "c1": {"overview": {}, "tables": [{"name": "casts", "row_count": 6}], "coverage": {"result": {"rows": [
        {"collection_period": "2024-01-18", "count": 3}, {"collection_period": "2024-01-30", "count": 1},
        {"collection_period": "2024-03-02", "count": 2}]}}},
    "s1": {"overview": {}, "tables": [{"name": "observations", "row_count": 1455}], "coverage": {"result": {"rows": [
        {"expected_days": 1461, "missing_days": 6}]}}},
}
P = "2022EarthWatch"
OCCURRENCES = [
    {"collection_date_utc": "2022-07-16T23:00:00+00:00", "lat": 34.958333, "lon": 139.8125, "provider_project_id": P, "is_control": False, "provider_run_id": "R2"},
    {"collection_date_utc": "2022-07-20T01:00:00+00:00", "lat": 34.9612, "lon": 139.8149, "provider_project_id": P, "is_control": None, "provider_run_id": "R1"},
    {"collection_date_utc": None, "lat": None, "lon": None, "provider_project_id": P, "is_control": False},
    {"collection_date_utc": "2022-08-01T00:00:00+00:00", "lat": 35.0, "lon": 139.0, "provider_project_id": P, "is_control": True},
]


class Browser:
    def discover(self, payload, user):
        assert payload["scope"]["sources"]["ctd"]["enabled"]
        return {"snapshots": SNAPSHOTS, "next_cursor": None, "access_revision": "rev1"}


def fake_invoke(calls):
    def invoke(service, name, payload, identity):
        calls.append(name)
        if name == "catalogue.list":
            return 200, {"items": NODES[payload["snapshot_id"]], "next_cursor": None}
        if name == "catalogue.open":
            return 200, {"node": {}, "details": DETAILS[payload["object_id"]]}
        if name == "catalogue.query":
            offset, limit = payload["parameters"]["offset"], payload["parameters"]["limit"]
            end = offset + limit
            return 200, {"rows": OCCURRENCES[offset:end], "next_offset": end if end < len(OCCURRENCES) else None}
        return 422, {"error": {"code": "invalid_request", "message": name}}
    return invoke


def test_summary_combines_every_collection_without_guessing(monkeypatch):
    calls = []
    monkeypatch.setattr(summary_module, "invoke_catalogue", fake_invoke(calls))
    monkeypatch.setattr(summary_module, "ROW_PAGE", 2)
    result = CatalogueSummary(object(), Browser(), object()).build()
    by_id = {d["id"]: d for d in result["datasets"]}
    assert [s["snapshot_id"][0] for s in result["snapshots"]] == ["a", "b", "c"]
    edna = by_id["e1"]
    assert edna["project"] == P and edna["months"] == [("2022-07", 2)]
    assert edna["samples"] == {"total": 4, "controls": 1} and edna["tables"] == {"occurrences": 4}
    assert edna["runs"] == ["R1", "R2"] and edna["sites"] == [[34.96, 139.81, 2]]
    assert edna["period"] == {"start": "2022-07", "end": "2022-07"}
    # Two nearby samples share one rounded site; the undated, unplaced one and the control add nothing.
    assert result["sites"] == [[34.96, 139.81, P, 2]]
    assert by_id["c1"]["months"] == [("2024-01", 4), ("2024-03", 2)]
    sst = by_id["s1"]
    assert sst["period"] == {"start": "2020-01-01", "end": "2023-12-31"} and sst["missing_days"] == 6
    assert sst["area"] == {"south": 38.0, "north": 39.0, "west": 141.0, "east": 142.0}
    # eDNA reads its occurrence table only; the other sources open their details.
    assert calls.count("catalogue.query") == 2 and calls.count("catalogue.open") == 2
    json.dumps(result)


def test_unknown_sst_calendar_leaves_the_period_empty(monkeypatch):
    monkeypatch.setattr(summary_module, "invoke_catalogue", fake_invoke([]))
    monkeypatch.setitem(DETAILS, "s1", {"overview": {}, "tables": [], "coverage": {"result": {"rows": [{"expected_days": 30}]}}})
    result = CatalogueSummary(object(), Browser(), object()).build()
    assert next(d for d in result["datasets"] if d["id"] == "s1")["period"] is None


def test_route_builds_once_in_the_background_and_reports_failures(monkeypatch):
    calls = []
    monkeypatch.setattr(summary_module, "invoke_catalogue", fake_invoke(calls))
    cache = SummaryCache()
    first = routes.summary_response(object(), Browser(), object(), cache, budget=0)
    assert first.status_code == 202 and json.loads(first.body)["status"] == "building"
    cache.wait(5)
    opened = calls.count("catalogue.open")
    ready = routes.summary_response(object(), Browser(), object(), cache)
    again = routes.summary_response(object(), Browser(), object(), cache)
    assert ready.status_code == again.status_code == 200 and calls.count("catalogue.open") == opened
    assert json.loads(ready.body)["schema_version"] == summary_module.SCHEMA

    monkeypatch.setattr(summary_module, "invoke_catalogue", lambda *a: (403, {"error": {"code": "access_denied", "message": "no"}}))
    failing = SummaryCache()
    assert routes.summary_response(object(), Browser(), object(), failing, budget=0).status_code == 202
    failing.wait(5)
    assert routes.summary_response(object(), Browser(), object(), failing).status_code == 403
    # The failure is reported once; the next request starts again.
    assert routes.summary_response(object(), Browser(), object(), failing, budget=0).status_code == 202
    failing.wait(5)
    assert routes.summary_response(None, Browser(), object()).status_code == 503


def test_a_poll_waits_for_a_short_build(monkeypatch):
    monkeypatch.setattr(summary_module, "invoke_catalogue", fake_invoke([]))
    assert routes.summary_response(object(), Browser(), object(), SummaryCache(), budget=5).status_code == 200


def test_unexpected_build_errors_become_unavailable(monkeypatch):
    def broken(*a):
        raise RuntimeError("boom")
    monkeypatch.setattr(summary_module, "invoke_catalogue", broken)
    cache = SummaryCache()
    routes.summary_response(object(), Browser(), object(), cache, budget=0)
    cache.wait(5)
    failed = routes.summary_response(object(), Browser(), object(), cache)
    assert failed.status_code == 503 and b"boom" not in failed.body


def test_summary_is_a_read_only_catalogue_path():
    assert routes.PATHS <= READ_POST_PATHS
    assert route_permission("POST", "/catalogue/summary") == "data:read"
