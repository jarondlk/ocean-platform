"""Read-only CTD station pages.

- /catalogue/ctd/stations  {}                 -> {"coverage", "stations": [...], "limits", "sources"}
- /catalogue/ctd/station   {"id"}             -> one station: its casts, and measurements near the surface over time
- /catalogue/ctd/cast      {"station", "id"}  -> every reading of one cast

Pages are computed from the data assistant's built tables (OCEAN_ASSISTANT_DATA); no model is
involved. They are not the sealed catalogue's CTD dataset, which is a separate copy.
"""
from __future__ import annotations

from functools import lru_cache
import os
from pathlib import Path
from threading import Lock

from fastapi import APIRouter, Request
from fastapi.concurrency import run_in_threadpool
from pydantic import BaseModel, ConfigDict, Field

from api.edna_routes import DATA_ENV, _body, _Empty, _error

router = APIRouter(prefix="/catalogue/ctd", tags=["catalogue-ctd"])
PATHS = frozenset({"/catalogue/ctd/stations", "/catalogue/ctd/station", "/catalogue/ctd/cast"})


class _StationRequest(BaseModel):
    model_config = ConfigDict(extra="forbid", strict=True)
    id: str = Field(min_length=1, max_length=120)


class _CastRequest(BaseModel):
    model_config = ConfigDict(extra="forbid", strict=True)
    station: str = Field(min_length=1, max_length=120)
    id: str = Field(min_length=1, max_length=120)


_LOADING = Lock()  # so that they are read once


@lru_cache(maxsize=2)
def _pages(folder: str):
    from assistant.ctd_pages import CtdPages
    from assistant.tools import OceanData
    return CtdPages.ocean(OceanData(Path(folder)))


def pages():
    folder = os.environ.get(DATA_ENV)
    if not folder or not all((Path(folder) / f"ctd_{name}.parquet").is_file() for name in ("casts", "profiles")):
        return None
    with _LOADING:
        return _pages(folder)


async def _read(request: Request, model, compute):
    body = await _body(request, model)
    if body is None:
        return _error(422, "invalid_request", "Unexpected request fields")
    source = await run_in_threadpool(pages)  # the first time it reads the tables
    if source is None:
        return _error(503, "ctd_unavailable", "CTD pages are unavailable")
    try:
        result = await run_in_threadpool(compute, source, body)
    except (OSError, ValueError, KeyError):
        return _error(503, "ctd_unavailable", "CTD pages are unavailable")
    return result if result is not None else _error(404, "not_found", "Not in the CTD data")


@router.post("/stations")
async def stations(request: Request):
    return await _read(request, _Empty, lambda p, _: p.stations())


@router.post("/station")
async def station(request: Request):
    return await _read(request, _StationRequest, lambda p, b: p.station(b.id))


@router.post("/cast")
async def cast(request: Request):
    return await _read(request, _CastRequest, lambda p, b: p.cast(b.station, b.id))
