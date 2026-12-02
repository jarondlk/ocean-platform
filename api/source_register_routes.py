"""Read-only source register: where each catalogue source came from.

- /catalogue/sources        {}      -> {"schema_version", "built", "entries": [...], "assistant_data"}
- /catalogue/sources/files  {"id"}  -> {"id", "set_sha256", "tsv"}

The register is a reviewed file in the release (catalogue_sources/), built by
scripts/build_source_register.py. Sealed catalogue snapshots are not changed.
A file list is returned only when it still matches its entry's set checksum.
"""
from __future__ import annotations

import gzip
import hashlib
import json
import os
from functools import lru_cache
from pathlib import Path

from fastapi import APIRouter, Request
from fastapi.responses import JSONResponse
from pydantic import BaseModel, ConfigDict, Field

ROOT = Path(__file__).resolve().parents[1] / "catalogue_sources"
SCHEMA = "ocean-source-register-v1"
router = APIRouter(prefix="/catalogue/sources", tags=["catalogue-sources"])
PATHS = frozenset({"/catalogue/sources", "/catalogue/sources/files"})


class _Empty(BaseModel):
    model_config = ConfigDict(extra="forbid")


class _FilesRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")
    id: str = Field(pattern=r"^[a-z0-9][a-z0-9-]{1,63}$")


def _error(status: int, code: str, message: str) -> JSONResponse:
    return JSONResponse(status_code=status, content={"error": {"code": code, "message": message}})


@lru_cache(maxsize=1)
def register(root: Path = ROOT) -> dict:
    value = json.loads((root / "register.json").read_text(encoding="utf-8"))
    if value.get("schema_version") != SCHEMA or not isinstance(value.get("entries"), list):
        raise ValueError("Unsupported source register")
    return value


# The data assistant's built tables; their checksums identify the data version it answers from.
ASSISTANT_DATA = ("edna_samples.parquet", "edna_detections.parquet", "edna_sst.parquet", "area_sst.parquet",
                  "ctd_casts.parquet", "ctd_profiles.parquet", "summary.json")


@lru_cache(maxsize=4)
def assistant_data(folder: str | None) -> dict | None:
    """Version of the data the running assistant reads, hashed from the files themselves."""
    if not folder:
        return None
    rows = []
    for name in ASSISTANT_DATA:
        path = Path(folder) / name
        if not path.is_file():
            return None
        rows.append(f"{hashlib.sha256(path.read_bytes()).hexdigest()}\t{path.stat().st_size}\t{name}\n")
    return {"set_sha256": hashlib.sha256("".join(rows).encode()).hexdigest(), "count": len(rows),
            "bytes": sum(int(row.split("\t")[1]) for row in rows)}


def file_list(entry_id: str, root: Path = ROOT) -> dict | None:
    entry = next((e for e in register(root)["entries"] if e["id"] == entry_id), None)
    if entry is None or entry["files"] is None:
        return None
    text = gzip.decompress((root / "files" / f"{entry_id}.tsv.gz").read_bytes())
    if hashlib.sha256(text).hexdigest() != entry["files"]["set_sha256"]:
        raise ValueError("File list does not match its set checksum")
    return {"id": entry_id, "set_sha256": entry["files"]["set_sha256"], "tsv": text.decode("utf-8")}


async def _body(request: Request, model):
    try:
        return model.model_validate_json(await request.body() or b"{}")
    except ValueError:
        return None


@router.post("")
async def sources(request: Request):
    if await _body(request, _Empty) is None:
        return _error(422, "invalid_request", "No fields are accepted")
    try:
        return {**register(), "assistant_data": assistant_data(os.environ.get("OCEAN_ASSISTANT_DATA"))}
    except (OSError, ValueError):
        return _error(503, "sources_unavailable", "Source records are unavailable")


@router.post("/files")
async def files(request: Request):
    body = await _body(request, _FilesRequest)
    if body is None:
        return _error(422, "invalid_request", "Send the source id")
    try:
        result = file_list(body.id)
    except (OSError, ValueError):
        return _error(503, "sources_unavailable", "This file list is unavailable")
    return result if result is not None else _error(404, "not_found", "No such source")
