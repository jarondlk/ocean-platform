"""Read-only eDNA site and taxon pages, and the data release notes.

- /catalogue/edna/sites     {}         -> {"coverage", "sites": [...], "source"}
- /catalogue/edna/site      {"id"}     -> one site: sampling by month, taxa found, temperature
- /catalogue/edna/taxa      {}         -> {"coverage", "taxa": [...], "source"}
- /catalogue/edna/taxon     {"name"}   -> one taxon: by year, by month, sites where detected
- /catalogue/edna/releases  {}         -> {"schema_version", "releases": [...]} (newest first)

Pages are computed from the data assistant's built tables (OCEAN_ASSISTANT_DATA); no model is
involved. Release notes are a reviewed file in the release (catalogue_sources/data_releases.json),
written by `python -m assistant.releases` when a data release is added.
"""
from __future__ import annotations

from functools import lru_cache
import json
import os
from pathlib import Path
from threading import Lock

from fastapi import APIRouter, Request
from fastapi.concurrency import run_in_threadpool
from fastapi.responses import JSONResponse
from pydantic import BaseModel, ConfigDict, Field

DATA_ENV = "OCEAN_ASSISTANT_DATA"
RELEASES = Path(__file__).resolve().parents[1] / "catalogue_sources" / "data_releases.json"
RELEASES_SCHEMA = "ocean-data-releases-v1"
router = APIRouter(prefix="/catalogue/edna", tags=["catalogue-edna"])
PATHS = frozenset({"/catalogue/edna/sites", "/catalogue/edna/site", "/catalogue/edna/taxa",
                   "/catalogue/edna/taxon", "/catalogue/edna/releases"})


class _Empty(BaseModel):
    model_config = ConfigDict(extra="forbid")


class _SiteRequest(BaseModel):
    model_config = ConfigDict(extra="forbid", strict=True)
    id: str = Field(min_length=1, max_length=120)


class _TaxonRequest(BaseModel):
    model_config = ConfigDict(extra="forbid", strict=True)
    name: str = Field(min_length=1, max_length=160)


def _error(status: int, code: str, message: str) -> JSONResponse:
    return JSONResponse(status_code=status, content={"error": {"code": code, "message": message}})


async def _body(request: Request, model):
    try:
        return model.model_validate_json(await request.body() or b"{}")
    except ValueError:
        return None


_LOADING = Lock()  # so that they are read once


@lru_cache(maxsize=2)
def _pages(folder: str):
    from assistant.edna_pages import EdnaPages
    from assistant.tools import OceanData
    return EdnaPages(OceanData(Path(folder)))


def pages():
    folder = os.environ.get(DATA_ENV)
    if not folder or not (Path(folder) / "edna_samples.parquet").is_file():
        return None
    with _LOADING:
        return _pages(folder)


@lru_cache(maxsize=1)
def releases(path: Path = RELEASES) -> dict:
    value = json.loads(path.read_text(encoding="utf-8"))
    if value.get("schema_version") != RELEASES_SCHEMA or not isinstance(value.get("releases"), list):
        raise ValueError("Unsupported release notes")
    return {**value, "releases": sorted(value["releases"], key=lambda r: r["released"], reverse=True)}


async def _read(request: Request, model, compute):
    body = await _body(request, model)
    if body is None:
        return _error(422, "invalid_request", "Unexpected request fields")
    source = await run_in_threadpool(pages)  # the first time it reads the tables
    if source is None:
        return _error(503, "edna_unavailable", "eDNA pages are unavailable")
    try:
        result = await run_in_threadpool(compute, source, body)
    except (OSError, ValueError, KeyError):
        return _error(503, "edna_unavailable", "eDNA pages are unavailable")
    return result if result is not None else _error(404, "not_found", "Not in the eDNA data")


@router.post("/sites")
async def sites(request: Request):
    return await _read(request, _Empty, lambda p, _: p.sites())


@router.post("/site")
async def site(request: Request):
    return await _read(request, _SiteRequest, lambda p, b: p.site(b.id))


@router.post("/taxa")
async def taxa(request: Request):
    return await _read(request, _Empty, lambda p, _: p.taxa())


@router.post("/taxon")
async def taxon(request: Request):
    return await _read(request, _TaxonRequest, lambda p, b: p.taxon(b.name))


@router.post("/releases")
async def release_notes(request: Request):
    if await _body(request, _Empty) is None:
        return _error(422, "invalid_request", "No fields are accepted")
    try:
        return releases()
    except (OSError, ValueError):
        return _error(503, "releases_unavailable", "Release notes are unavailable")
