"""Administrator view of the latest system evaluation (written by evaluation/system/run.py).

- /admin/evaluation/latest  {}  -> the results document, or {"available": false}

The file ships inside the API image by default. OCEAN_EVALUATION_RESULTS may point at another
local path or at a gs:// object, so a cloud job can publish runs without a new image.
"""
from __future__ import annotations

import json
import logging
import os
from pathlib import Path
import threading
import time

from fastapi import APIRouter
from fastapi.concurrency import run_in_threadpool
from fastapi.responses import JSONResponse

logger = logging.getLogger("ocean.evaluation")
router = APIRouter(prefix="/admin", tags=["admin"])
PATHS = frozenset({"/admin/evaluation/latest"})
SCHEMA = "ocean-system-evaluation-v1"
DEFAULT = Path(__file__).resolve().parents[1] / "evaluation" / "results" / "system_evaluation.json"
REMOTE_SECONDS = 300
_lock = threading.Lock()
_cache: dict = {"key": None, "document": None, "at": 0.0}


def _location() -> str:
    return os.environ.get("OCEAN_EVALUATION_RESULTS") or str(DEFAULT)


def _read(location: str):
    if location.startswith("gs://"):
        with _lock:
            if _cache["key"] == location and time.monotonic() - _cache["at"] < REMOTE_SECONDS:
                return _cache["document"]
        from google.cloud import storage

        bucket, _, name = location[5:].partition("/")
        blob = storage.Client().bucket(bucket).blob(name)
        document = json.loads(blob.download_as_text()) if blob.exists() else None
        key = location
    else:
        path = Path(location)
        if not path.is_file():
            return None
        key = (location, path.stat().st_mtime_ns)
        with _lock:
            if _cache["key"] == key:
                return _cache["document"]
        document = json.loads(path.read_text(encoding="utf-8"))
    if not isinstance(document, dict) or document.get("schema") != SCHEMA:
        document = None
    with _lock:
        _cache.update(key=key, document=document, at=time.monotonic())
    return document


def latest() -> JSONResponse:
    try:
        document = _read(_location())
    except Exception:  # a broken or unreachable results file must not break the page
        logger.exception("evaluation results unreadable")
        return JSONResponse(status_code=503, content={"error": {"code": "evaluation_unavailable",
                                                                "message": "Evaluation results could not be read"}})
    if document is None:
        return JSONResponse({"available": False})
    return JSONResponse({"available": True, **document})


_timing: dict = {"document": None, "table": None}


def timing_table() -> dict | None:
    """The chat's answer-time estimate table from the latest run, or None. Never raises:
    a missing or unreadable results file only means the chat shows no estimate."""
    try:
        document = _read(_location())
    except Exception:
        logger.exception("evaluation results unreadable for timing")
        return None
    if document is None:
        return None
    with _lock:
        if _timing["document"] is document:
            return _timing["table"]
    from assistant import timing

    try:
        table = document.get("timing") or timing.build(document.get("items") or [])
    except Exception:
        logger.exception("timing table could not be built")
        table = None
    with _lock:
        _timing.update(document=document, table=table)
    return table


@router.post("/evaluation/latest", name="/admin/evaluation/latest")
async def latest_route():
    return await run_in_threadpool(latest)
