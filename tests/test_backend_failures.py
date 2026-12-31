"""When something breaks, the answer stays in the usual form and the log says what kind of error it was and where, never its text."""
import logging
from types import SimpleNamespace

from fastapi.testclient import TestClient
import pytest
from sqlalchemy.exc import OperationalError

from api import v1_host
from orchestration.catalogue_service import CatalogueService, CatalogueServiceError
from orchestration.catalogue_summary import CatalogueSummary
from orchestration.catalogue_tools import invoke_catalogue
from orchestration.failures import kinds
from tests.test_catalogue_browser import configured, payload
from tests.test_catalogue_tools import identity, request_payload
from tests.test_user_data_loggers import FILE, problem, run
from tests.test_v1_host import app, headers, independent  # noqa: F401  (fixture)

SECRET = "SELECT secret"


@pytest.fixture(autouse=True)
def enabled(monkeypatch):
    for name in ("ENABLE_V1_CATALOGUE", "ENABLE_V1_CATALOGUE_BROWSER"):
        monkeypatch.setenv(name, "true")


def logged(caplog) -> str:
    found = [r.getMessage() for r in caplog.records if r.levelno >= logging.WARNING]
    assert found and SECRET not in caplog.text and "@" not in caplog.text
    return "\n".join(found)


def test_kinds_names_each_error_behind_a_failure_and_where_it_was():
    def deep():
        raise KeyError(SECRET)
    try:
        try:
            deep()
        except KeyError:
            raise ValueError(SECRET) from None
    except ValueError as failure:
        said = kinds(failure)
    first, second = said.split(" < ")
    assert first.startswith("ValueError at tests/test_backend_failures.py:") and second.startswith("KeyError at tests/test_backend_failures.py:")
    assert SECRET not in said and kinds(OSError(SECRET)) == "OSError"


@pytest.mark.parametrize("failure, kind", [(OperationalError(SECRET, {}, Exception(SECRET)), "OperationalError"), (KeyError(SECRET), "KeyError")])
def test_a_sign_in_check_that_breaks_says_why_in_the_log(independent, monkeypatch, caplog, failure, kind):  # noqa: F811
    _, factory = independent
    with TestClient(app(factory), base_url="http://127.0.0.1:8000") as client:
        def broken(*_):
            raise failure
        monkeypatch.setattr(v1_host, "current_user_from_model", broken)
        assert client.get("/me", headers=headers()).status_code == 503
    assert f"sign-in check failed: {kind} at " in logged(caplog)


def test_an_unexpected_fault_is_answered_in_the_usual_form(independent, caplog):  # noqa: F811
    _, factory = independent
    served = app(factory)

    def broken(**_):
        raise RuntimeError(SECRET)
    next(r for r in served.routes if getattr(r, "path", "") == "/me").dependant.call = broken
    with TestClient(served, base_url="http://127.0.0.1:8000") as client:
        answer = client.get("/me", headers=headers())
    assert answer.status_code == 500 and answer.json() == {"error": {"code": "internal_error", "message": "Something went wrong"}}
    assert answer.headers["cache-control"] == "no-store" and answer.headers["x-content-type-options"] == "nosniff"
    said = logged(caplog)
    assert said.startswith("/me failed: RuntimeError at tests/test_backend_failures.py:") and "<" not in said  # nothing of the server's own workings


def test_a_fault_in_the_catalogue_is_logged_and_a_refusal_is_not(caplog):
    def ask(failure):
        def resolve(*_):
            raise failure
        return invoke_catalogue(CatalogueService(resolver=SimpleNamespace(resolve=resolve)), "catalogue.overview", request_payload(), identity)
    assert ask(CatalogueServiceError("not_found", "x", 404))[0] == 404 and not caplog.records
    assert ask(KeyError(SECRET))[0] == 503
    assert "catalogue.overview unavailable: CatalogueServiceError" in logged(caplog) and "KeyError at tests/test_backend_failures.py:" in logged(caplog)


def test_a_fault_while_listing_the_catalogue_is_logged(tmp_path, caplog):
    def broken(*_):
        raise KeyError(SECRET)
    browser = configured(tmp_path)[2]
    browser._permitted = broken
    with pytest.raises(CatalogueServiceError):
        browser.discover(payload(), identity())
    assert "catalogue list unavailable: KeyError at " in logged(caplog)
    caplog.clear()

    def unavailable(*_):
        raise CatalogueServiceError("catalogue_unavailable", "x", 503)
    with pytest.raises(CatalogueServiceError):
        CatalogueSummary(None, SimpleNamespace(discover=unavailable), identity()).snapshots()
    assert "catalogue summary unavailable: CatalogueServiceError" in logged(caplog)


@pytest.mark.parametrize("zone", ["UTC", "Asia/Tokyo"])
def test_a_logger_date_in_the_last_possible_year_is_pointed_out(zone):
    report = run(FILE.replace("time,", "time (UTC),") + "Bay,9999-12-31 23:59,17\n", zone=zone)
    found = problem(report, "bad_date")
    assert found["examples"] == [{"row": 5, "value": "9999-12-31 23:59"}] and not report["ok"]
