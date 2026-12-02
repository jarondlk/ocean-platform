"""POST /catalogue/summary {} -> one summary of every catalogue collection (see orchestration/catalogue_summary.py).

200 with the summary once built; 202 {"status": "building"} while the background build runs.
"""
from __future__ import annotations

import logging
import time

from anyio.lowlevel import checkpoint
from fastapi import APIRouter, Request
from fastapi.responses import JSONResponse
from starlette.concurrency import run_in_threadpool

from api.auth import get_current_user
from orchestration.catalogue_service import CatalogueServiceError
from orchestration.catalogue_summary import CatalogueSummary, SummaryCache, SummaryUnavailable, from_stored, stored_summary

logger = logging.getLogger("ocean.catalogue.summary")
router = APIRouter(prefix="/catalogue", tags=["catalogue-summary"])
PATHS = frozenset({"/catalogue/summary"})
_cache = SummaryCache()
RETRY_AFTER = 1
# Cloud Run gives this container CPU only while a request is open, so a poll waits for the
# build (within the frontend proxy's 15 s limit) instead of leaving it idle between polls.
WAIT_BUDGET = 11.0


def _error(status: int, code: str, message: str) -> JSONResponse:
    return JSONResponse(status_code=status, content={"error": {"code": code, "message": message}})


def summary_response(service, browser, user, cache: SummaryCache = _cache, budget: float = WAIT_BUDGET, stored=stored_summary) -> JSONResponse:
    started = time.monotonic()
    if service is None or browser is None:
        return _error(503, "catalogue_unavailable", "Catalogue is unavailable")
    summary = CatalogueSummary(service, browser, user)
    try:
        found = summary.snapshots()
        # The summary saved with the release answers at once when it covers what this user sees.
        saved = from_stored(stored(), found[0], found[1])
        if saved is not None:
            return JSONResponse(saved)
        key = found[1] + ":" + ",".join(sorted(s["snapshot_id"] for s in found[0]))
        state, value = cache.get(key, lambda: summary.build(found))
        remaining = budget - (time.monotonic() - started)
        if state == "building" and remaining > 0:
            cache.wait(remaining)
            state, value = cache.get(key, lambda: summary.build(found))
    except SummaryUnavailable as exc:
        return JSONResponse(status_code=exc.status, content=exc.body)
    except CatalogueServiceError as exc:
        return _error(exc.status_code, exc.code, exc.message)
    except Exception:
        logger.exception("catalogue summary failed")
        return _error(503, "catalogue_unavailable", "Catalogue is unavailable")
    if state == "ready":
        return JSONResponse(value)
    if state == "failed":
        return JSONResponse(status_code=value[0], content=value[1])
    return JSONResponse(status_code=202, content={"status": "building", "retry_after": RETRY_AFTER},
                        headers={"Retry-After": str(RETRY_AFTER)})


@router.post("/summary")
async def catalogue_summary(request: Request):
    if (await request.body()).strip() not in {b"", b"{}"}:
        return _error(422, "invalid_request", "No fields are accepted")
    response = await run_in_threadpool(summary_response, getattr(request.app.state, "catalogue_service", None),
                                       getattr(request.app.state, "catalogue_browser", None), get_current_user(request))
    await checkpoint()
    return response
