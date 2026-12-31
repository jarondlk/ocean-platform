"""A person's own datasets: private to their account, checked before use.

All routes are POST with a JSON body. Rows are keyed by user_id, which always
comes from the verified identity and never from the request, so another person's
dataset id is simply "not found". Nothing here is cached between requests.

- /my-data/list     {}                                  -> {"datasets", "usage", "limits"}
- /my-data/create   {"name", "kind"}                    -> {"dataset"}   (a draft)
- /my-data/upload   {"id", "role", "filename", "content", "replace"?} -> {"dataset"} (content is base64)
- /my-data/replace  {"id", "action", "time_zone"?, "units"?, "columns"?} -> {"dataset"}   (check, use or cancel the files waiting to replace a saved dataset's; what isn't sent stays)
- /my-data/get      {"id"}                              -> {"dataset"}
- /my-data/update   {"id", "name"?, "status"?, "details"?, "names"?, "chat"?, "units"?, "columns"?} -> {"dataset"}
- /my-data/download {"id", "role"}                      -> {"filename", "content"}
- /my-data/delete   {"id"}                              -> {"deleted"}
- /my-data/sites    {}                                  -> {"sites"}   (of datasets that are ready)
- /my-data/site     {"id", "key"}                       -> one site, shaped like /catalogue/edna/site
- /my-data/casts    {"id", "key"?}                    -> a CTD dataset's casts, and the profile of one (the first without a key)
- /my-data/logger   {"id", "key"?}                    -> a temperature logger dataset's loggers, and the daily values of one (the first without a key)
- /my-data/satellite {"id", "on", "source"?}           -> {"dataset"}   (one batch of lookups, or removes them all)
- /my-data/taxon    {"name"}                            -> where one of OCEAN's taxa was found, by dataset that is ready

"names" answers name suggestions: {name as written: OCEAN's name, or null to keep it as written}.
Matches are worked out on each read against the names OCEAN has now, so only the answers are stored
(in the report, as "answers").

"chat": whether Ask OCEAN may use the dataset. Off until the person turns it on, as it sends results to
Google's AI model (api/user_data_chat.py). Kept beside the details, which never change it.

"units": the units of CTD and logger columns whose name states none, {measurement: unit}. Kept beside the details; like the
time zone they change how a file is read, so a saved dataset's change only with its files.

"columns": which of the person's columns holds what, where OCEAN doesn't recognise it or reads it wrongly:
{file: {template column: their column, "" for none, or null for what OCEAN recognises}}. Kept as the units are.
Beside those columns, "sheet" is the name of the sheet to read in an Excel file where several have something in them.
Beside them, "not:" and the name of a column that was read as a species, with "", says that it is none.
For a logger's file without a column for the site, its "site" is "=" and the name the person gave for the whole file.
Another sheet is another table: the columns and units chosen for the one before are dropped.

Species names, sites compared with OCEAN's, and satellite temperature are for eDNA datasets only.

Satellite temperature is looked up only when the person asks for it, as that sends places and days to
NOAA or NASA (api/user_data_satellite.py). The page asks for one batch after another. The values are kept
beside the files, under a role no one can upload or download, and go when the person removes them. All are from
the one source the person chose. With another "source" the old values stay until the new source has answered.

A site of an eDNA dataset also shows, for the days of its samples, the temperatures of the person's own loggers that are in use and at the
same place: with the same site name, or near it (api/user_data_loggers.py). It says which logger and why.

A site is opened by a key made from its name, so that names stay out of page addresses, which are logged.

A saved dataset's files change only by replacing them: with "replace", a file waits beside the dataset as the
next version, checked together with the files that stay, and nothing uses it. "use" puts it in place of the old
file, which is then deleted, if the check has no errors. Until then the dataset carries a "replacement".

A draft can be put to use ("ready") only when its check report has no errors.
Drafts untouched for a week, and files waiting that long, are deleted the next time their owner lists datasets.
Logs never carry names, file names or contents.
"""
from __future__ import annotations

import base64
import binascii
from datetime import datetime, timedelta, timezone
from functools import lru_cache
import gzip
import hashlib
from itertools import zip_longest
import json
import logging
from typing import Literal, Optional
import uuid

from fastapi import APIRouter, Request
from fastapi.concurrency import run_in_threadpool
from fastapi.responses import JSONResponse
from pydantic import BaseModel, ConfigDict, Field, field_validator
from sqlalchemy import and_, delete, func, select, update
from sqlalchemy.exc import SQLAlchemyError

from api import edna_routes
from api import user_data_anemone as anemone
from api import user_data_satellite as satellite
from api.user_data_casts import MAX_CASTS, cast_list, profile
from api.user_data_checks import RULES, KINDS, MAX_NAMES, check
from api.user_data_layouts import CHOICES, DATE_ORDER, LEFT_OUT, MAX_CHOICE, MAX_LEFT_OUT, MEASUREMENTS, REQUIRED, SHEET, choosable, is_made
from api.user_data_loggers import MAX_DAYS, UNITS as LOGGER_UNITS, beside, has_site, overview, read as read_loggers, zone_name
from api.user_data_names import KnownNames
from api.user_data_sites import site_page, taxon_in
from db.app_models import AppUser, UserDataset, UserDatasetFile

logger = logging.getLogger("ocean.userdata")
router = APIRouter(prefix="/my-data", tags=["my-data"])
UPLOAD_PATH = "/my-data/upload"
PATHS = frozenset({"/my-data/" + name for name in ("list", "create", "upload", "get", "update", "download", "delete", "sites", "site", "taxon", "satellite", "replace", "casts", "logger")})
MAX_FILE = 10 * 1024 * 1024
MAX_UPLOAD_BODY = MAX_FILE * 4 // 3 + 4096  # base64 and the fields around it
MAX_DATASETS = 20
MAX_TOTAL = 50 * 1024 * 1024
MAX_BESIDE, MAX_LOGGERS_BESIDE = 3, 10  # logger datasets read for one site, and loggers shown of them
DRAFT_DAYS = 7
MAX_ANSWERS_TEXT = 50_000  # with the names, stays inside the stored report's limit
DATASET_ID = r"^[0-9a-f]{32}$"
SATELLITE = "satellite"  # the stored temperatures: not a file of the person's
WAITING_ZONE = "waiting_zone"  # in the details: the time zone chosen for the files waiting to replace the dataset's
UNITS, WAITING_UNITS = "units", "waiting_units"  # in the details: units chosen for the dataset's files, and for those waiting
WAITING_CHOICES = "waiting_columns"  # as CHOICES, the columns the person chose, for the files waiting
BESIDE = ("chat", SATELLITE, WAITING_ZONE, UNITS, WAITING_UNITS, CHOICES, WAITING_CHOICES)  # kept in the details, but not the person's answers there


class _Strict(BaseModel):
    model_config = ConfigDict(extra="forbid")


def _clean(value: str) -> str:
    value = " ".join(value.split())
    if not value or any(ord(c) < 32 for c in value):
        raise ValueError("Text required")
    return value


class Empty(_Strict):
    pass


class Create(_Strict):
    name: str = Field(max_length=120)
    kind: Literal["edna", "ctd", "logger"]
    _name = field_validator("name")(_clean)


class DatasetId(_Strict):
    id: str = Field(pattern=DATASET_ID)


class FileId(DatasetId):
    role: Literal["samples", "detections", "profiles", "temperatures"]


class SiteOf(DatasetId):
    key: str = Field(pattern=r"^[0-9a-f]{16}$")


class CastOf(DatasetId):
    key: Optional[str] = Field(default=None, pattern=r"^[0-9a-f]{16}$")


class Satellite(DatasetId):
    on: bool
    version: Optional[int] = None  # the one on the person's page: after its files were replaced they are asked again
    source: Optional[Literal[tuple(satellite.SOURCES)]] = None  # none: the one used so far


def _known_units(units):
    if units is not None and any(name not in MEASUREMENTS or unit is not None and unit not in MEASUREMENTS[name] and (name, unit) != ("temperature", "°F") for name, unit in units.items()):
        raise ValueError("Unknown unit")
    return units


def _known_columns(columns):
    for file, every in (columns or {}).items():
        left = [target for target in every if file == "detections" and target.startswith(LEFT_OUT)]
        if any(every[target] or not 0 < len(target) - len(LEFT_OUT) <= MAX_CHOICE for target in left):
            raise ValueError("Unknown column")
        chosen = {target: name for target, name in every.items() if target not in left}
        used = [name for target, name in chosen.items() if name and target != SHEET]
        if (file not in REQUIRED or any(target != SHEET and target not in choosable(file) for target in chosen) or any(len(name or "") > MAX_CHOICE for name in chosen.values())
                or len(set(used)) < len(used) or chosen.get(SHEET) == "" or chosen.get(DATE_ORDER) is not None and not is_made(file, DATE_ORDER, chosen[DATE_ORDER])):
            raise ValueError("Unknown column")
    return columns


Columns = Optional[dict[str, dict[str, Optional[str]]]]  # as CHOICES; None goes back to what OCEAN recognises


class Replace(DatasetId):
    token: Optional[str] = Field(default=None, max_length=16)
    action: Literal["check", "use", "cancel"]
    time_zone: Optional[Literal["Asia/Tokyo", "UTC"]] = None
    units: Optional[dict[str, Optional[str]]] = None
    _units = field_validator("units")(_known_units)
    columns: Columns = None
    _columns = field_validator("columns")(_known_columns)


class Taxon(_Strict):
    name: str = Field(min_length=1, max_length=160)


class Upload(DatasetId):
    role: Literal["samples", "detections", "profiles", "temperatures", "anemone"]  # "anemone": a folder of ANEMONE's, which gives the first two
    filename: str = Field(max_length=255)
    content: str = Field(min_length=1, max_length=MAX_UPLOAD_BODY)
    replace: bool = False
    _filename = field_validator("filename")(_clean)


class Details(_Strict):
    """What only the person can say about their data."""
    time_zone: Optional[Literal["Asia/Tokyo", "UTC"]] = None
    collected_by: str = Field(default="", max_length=300)
    method: str = Field(default="", max_length=1000)
    notes: str = Field(default="", max_length=2000)


class Update(DatasetId):
    token: Optional[str] = Field(default=None, max_length=16)
    name: Optional[str] = Field(default=None, max_length=120)
    status: Optional[Literal["ready", "off"]] = None
    details: Optional[Details] = None
    names: Optional[dict[str, Optional[str]]] = Field(default=None, max_length=MAX_NAMES)
    chat: Optional[bool] = None
    units: Optional[dict[str, Optional[str]]] = None
    _units = field_validator("units")(_known_units)
    columns: Columns = None
    _columns = field_validator("columns")(_known_columns)

    @field_validator("name")
    @classmethod
    def clean_name(cls, value):
        return None if value is None else _clean(value)


def _error(status: int, code: str, message: str) -> JSONResponse:
    return JSONResponse(status_code=status, content={"error": {"code": code, "message": message}})


TOO_MANY_COLUMNS = (422, "too_many_choices", "Too many columns were left out")
FILES_CHANGED = (409, "files_changed", "These files were changed after this check")
NOT_FOUND = (404, "not_found", "This dataset does not exist")


def _iso(value: datetime) -> str:
    return (value if value.tzinfo else value.replace(tzinfo=timezone.utc)).astimezone(timezone.utc).isoformat()


@lru_cache(maxsize=1)
def _names_of(pages):
    return KnownNames(pages.taxa()["taxa"])


def known_names() -> KnownNames | None:
    """The names on OCEAN's species pages, or None when they can't be read: the files are still accepted."""
    try:
        pages = edna_routes.pages()
        return None if pages is None else _names_of(pages)
    except (OSError, ValueError, KeyError) as failure:
        logger.error("species names unavailable: %s", type(failure).__name__)
        return None


def _files(session, user_id, dataset_id=None):
    """File facts without their contents, which are only read to check or download them."""
    query = select(UserDatasetFile.dataset_id, UserDatasetFile.version, UserDatasetFile.role, UserDatasetFile.filename,
                   UserDatasetFile.size_bytes, UserDatasetFile.sha256).where(UserDatasetFile.user_id == user_id, UserDatasetFile.role != SATELLITE)
    if dataset_id is not None:
        query = query.where(UserDatasetFile.dataset_id == dataset_id)
    return session.execute(query.order_by(UserDatasetFile.role.desc())).all()


def _also_in(session, row, files) -> list[dict]:
    """The person's other datasets that hold one of these files, byte for byte: an upload repeated by mistake."""
    current = {f.sha256: f.role for f in files}
    found = session.execute(select(UserDataset.dataset_id, UserDataset.name, UserDatasetFile.sha256).select_from(UserDatasetFile).join(UserDataset, and_(
        UserDataset.user_id == UserDatasetFile.user_id, UserDataset.dataset_id == UserDatasetFile.dataset_id, UserDataset.version == UserDatasetFile.version))
        .where(UserDatasetFile.user_id == row.user_id, UserDatasetFile.dataset_id != row.dataset_id, UserDatasetFile.role != SATELLITE,
               UserDatasetFile.sha256.in_(current)).order_by(UserDataset.created_at)).all() if current else []
    return [{"role": current[sha], "id": dataset, "name": name} for dataset, name, sha in dict.fromkeys(tuple(each) for each in found)]


def _site_key(row: UserDataset, site: str) -> str:
    return hashlib.sha256(f"{row.dataset_id}:{site}".encode()).hexdigest()[:16]


def _sites(sites, places) -> list[dict]:
    """The sites a check found and where each is, as far as its coordinates tell."""
    return [{"site": name, "samples": n, "lat": place and place[0], "lon": place and place[1]} for (name, n), place in zip_longest(sites, places)]


def _token(files, zone, units, choices) -> str:
    """Stands for the files and choices a check was made of. The page sends it back when the person accepts that check."""
    return hashlib.sha256(json.dumps([sorted([f.role, f.sha256] for f in files), zone, units, choices or None], sort_keys=True).encode()).hexdigest()[:16]


def _columns_chosen(choices) -> list[str]:
    return sorted(file for file, chosen in (choices or {}).items() if set(chosen) - {SHEET, DATE_ORDER})


def _view(row: UserDataset, files, *, full=True) -> dict:
    report, details = json.loads(row.report_json), json.loads(row.details_json)
    units, choices = details.get(UNITS), details.get(CHOICES)
    chat, looked_up, *_ = [details.pop(key, None) for key in BESIDE]
    taxa, answers, sites = report.pop("names", []), report.pop("answers", {}), report.pop("sites", [])
    where = _sites(sites, report.pop("places", []))
    known = known_names() if full and taxa else None
    mine = [f for f in files if f.dataset_id == row.dataset_id and f.version == row.version]
    return {"id": row.dataset_id, "name": row.name, "kind": row.kind, "status": row.status, "chat": bool(chat), "satellite": looked_up and {"source": satellite.MUR, **looked_up}, "version": row.version,
            "created": _iso(row.created_at), "updated": _iso(row.updated_at), "summary": report.get("summary", {}),
            "bytes": sum(f.size_bytes for f in mine),
            **({"details": details, "report": report, "token": _token(mine, details.get("time_zone"), units, choices), "columns_chosen": _columns_chosen(choices),
                "sites": [{"key": _site_key(row, site["site"]), **site} for site in where],
                "names": known.match(taxa, answers) if known else None if taxa else [],
                "files": [{"role": f.role, "filename": f.filename, "bytes": f.size_bytes} for f in mine]} if full else {})}


def _one(session, user_id, dataset_id, *, lock=False):
    return session.get(UserDataset, (user_id, dataset_id), with_for_update=lock or None)


def _lock_owner(session, user_id):
    """One change at a time per person, so two uploads at once cannot pass the limits together."""
    session.execute(select(AppUser.id).where(AppUser.id == user_id).with_for_update())


class _Changed(SQLAlchemyError):
    """A saved dataset's files were replaced while it was being read. Trying again works."""


def _contents(session, row, version=None):
    stored = session.execute(select(UserDatasetFile.role, UserDatasetFile.content_gzip).where(
        UserDatasetFile.user_id == row.user_id, UserDatasetFile.dataset_id == row.dataset_id,
        UserDatasetFile.version == (version or row.version))).all()
    if not stored and version is None and row.status != "draft":
        raise _Changed
    # The columns the person chose go with the files, so that everything that reads them reads the same ones.
    return {**{role: gzip.decompress(content) for role, content in stored}, CHOICES: json.loads(row.details_json).get(CHOICES, {})}


def _recheck(session, row, contents):
    answers = json.loads(row.report_json).get("answers", {})
    details = json.loads(row.details_json)
    _store(row, {**check(row.kind, contents, details.get("time_zone"), details.get(UNITS)), "answers": answers})


def _dump(value) -> str:
    return json.dumps(value, ensure_ascii=False, separators=(",", ":"))


def _store(row, report):
    row.report_json = _dump(report)


def _answer_names(row, new) -> bool:
    """Keep the answers for names in the file. False when an answer is not one of OCEAN's names or there is no room."""
    report, known = json.loads(row.report_json), known_names()
    if known is None or any(name is not None and name not in known.rows for name in new.values()):
        return False
    present = {name for name, _ in report.get("names", [])}
    answers = {name: answer for name, answer in {**report.get("answers", {}), **new}.items() if name in present}
    if len(json.dumps(answers, ensure_ascii=False)) > MAX_ANSWERS_TEXT:
        return False
    _store(row, {**report, "answers": answers})
    return True


def _current(session, row):
    """Check again a dataset saved before the files were read as they are now."""
    if json.loads(row.report_json).get("rules") != RULES:
        session.refresh(row, with_for_update=True)  # another tab may be changing it, or have checked it by now
    if (before := json.loads(row.report_json).get("rules", 0)) != RULES:
        contents = _contents(session, row)
        _recheck(session, row, contents)
        if before < 12:
            _forget_moved(session, row, contents, before)


def _forget_moved(session, row, contents, before):
    """Leave out the satellite temperatures of samples that are now read as taken on another day. They can be looked up again."""
    details = json.loads(row.details_json)
    if not (looked_up := details.get(SATELLITE)):
        return
    known, moved = json.loads(contents.get(SATELLITE, b"{}")), satellite.moved(contents, details.get("time_zone"), before)
    kept = {i: value for i, value in known.items() if i not in moved}
    if len(kept) == len(known):
        return
    _keep_satellite(session, row.user_id, row.dataset_id, row.version, kept)
    try:
        _set_satellite(row, satellite.progress(satellite.places(contents, details.get("time_zone")), kept, _source(looked_up)))
    except satellite.TooMany:
        _set_satellite(row, None)


def _replacement(session, row, files) -> dict | None:
    """The files waiting to replace the dataset's, and the check of them together with those that stay."""
    waiting = [f for f in files if f.version == row.version + 1]
    if not waiting:
        return None
    details = json.loads(row.details_json)
    choices = details.get(WAITING_CHOICES, details.get(CHOICES, {}))
    contents = {**_contents(session, row), **_contents(session, row, row.version + 1), CHOICES: choices}
    zone, units = details.get(WAITING_ZONE, details.get("time_zone")), details.get(WAITING_UNITS, details.get(UNITS))
    checked = check(row.kind, contents, zone, units)
    if units and WAITING_UNITS not in details and (kept := _still_read(units, json.loads(row.report_json), checked)) != units:
        units, checked = kept, check(row.kind, contents, zone, kept)
    return {"files": [{"role": f.role, "filename": f.filename, "bytes": f.size_bytes} for f in waiting], "token": _token(waiting, zone, units, choices),
            "time_zone": zone, "units": units, "columns": choices, "checked": checked, "contents": contents}


def _answer(session, row, user_id):
    session.flush()
    files = _files(session, user_id, row.dataset_id)
    waiting = _replacement(session, row, files)
    if waiting:
        checked = waiting.pop("checked")
        waiting = {"files": waiting["files"], "token": waiting["token"], "time_zone": waiting["time_zone"], "report": {k: checked[k] for k in ("ok", "problems", "summary", "columns", "sheets")}, "columns_chosen": _columns_chosen(waiting["columns"]),
                   "sites": _sites(checked["sites"], checked["places"])}
    return {"dataset": {**_view(row, files), "replacement": waiting, "also_in": _also_in(session, row, files)}}


def _units_fit(kind, units) -> bool:
    """°F is only for loggers, whose temperatures are converted. CTD values stay as they are."""
    return kind != "edna" and all(unit is None or unit in MEASUREMENTS[name] or kind == "logger" and unit in LOGGER_UNITS for name, unit in units.items())


def _forget_choices(row, content, replace):
    """What was said of one logger's file and isn't for a new one: the order of its dates, and a site's name if the new file has a column for it."""
    details = json.loads(row.details_json)
    choices = details.get(CHOICES) or {}
    if replace:
        choices = details.get(WAITING_CHOICES, choices)
    chosen = choices.get("temperatures", {})
    old = {name: None for name, gone in (("site", (chosen.get("site") or "").startswith("=") and has_site(content, chosen)), (DATE_ORDER, DATE_ORDER in chosen)) if gone}
    if old:
        row.details_json = _dump({**details, WAITING_CHOICES if replace else CHOICES: _with_columns(choices, {"temperatures": old})})


def _with_units(units, change) -> dict:
    return {name: unit for name, unit in {**(units or {}), **change}.items() if unit is not None}


def _with_columns(choices, change) -> dict:
    """A column chosen now is taken from what it was chosen for before."""
    kept = {file: dict(chosen) for file, chosen in (choices or {}).items()}
    for file, new in change.items():
        old = kept.get(file, {})
        if SHEET in new and new[SHEET] != old.get(SHEET):
            old = {}
        used = {name for target, name in new.items() if name and target != SHEET}
        both = {**{target: name for target, name in old.items() if target == SHEET or name not in used}, **new}
        kept[file] = {target: name for target, name in both.items() if name is not None}
    return {file: chosen for file, chosen in kept.items() if chosen}


def _too_many_left_out(choices) -> bool:
    """Whether the columns said to be no species take more room than the details have for them."""
    return sum(len(target) for target in (choices or {}).get("detections", {}) if target.startswith(LEFT_OUT)) > MAX_LEFT_OUT


def _same_sheets(before, after) -> bool:
    one, other = [{file: chosen[SHEET] for file, chosen in (choices or {}).items() if SHEET in chosen} for choices in (before, after)]
    return one == other


def _still_read(units, before, after) -> dict:
    """The units chosen for columns that are still read as the same measurement: a unit belongs to a column, so another one is asked for."""
    was, now = [{name: column for file in ("profiles", "temperatures") for name, column in report.get("columns", {}).get(file, {}).get("read", {}).items()} for report in (before, after)]
    return {name: unit for name, unit in (units or {}).items() if name in now and was.get(name) == now[name]}


class _Then:
    """Work to go on with after the transaction, so that a slow server never keeps one open."""

    def __init__(self, work):
        self.work = work


async def _handle(request: Request, model, work):
    raw = await request.body() or b"{}"

    def run():
        try:
            body = model.model_validate_json(raw)
        except ValueError:
            return _error(422, "invalid_request", "The request is not valid")
        try:
            with request.app.state.chat_session_factory() as session:
                with session.begin() as transaction:
                    result = work(session, request.state.current_user.id, body)
                    if isinstance(result, JSONResponse) and result.status_code >= 400:
                        transaction.rollback()  # a refused change must not be half saved
            return result.work() if isinstance(result, _Then) else result
        except SQLAlchemyError as failure:
            # The error text could quote stored values; its type is enough to act on.
            logger.error("user datasets unavailable: %s", type(failure).__name__)
            return _error(503, "my_data_unavailable", "Your data is unavailable right now")
    return await run_in_threadpool(run)


@router.post("/list")
async def list_datasets(request: Request):
    def work(session, user_id, _body):
        long_ago = datetime.now(timezone.utc) - timedelta(days=DRAFT_DAYS)
        old = session.scalars(select(UserDataset).where(UserDataset.user_id == user_id, UserDataset.status == "draft",
            UserDataset.updated_at < long_ago).with_for_update(skip_locked=True)).all()  # not one being changed in another tab
        for row in old:
            _remove(session, user_id, row.dataset_id)
        current = select(UserDataset.version).where(UserDataset.user_id == UserDatasetFile.user_id,
                                                    UserDataset.dataset_id == UserDatasetFile.dataset_id).scalar_subquery()
        waiting = (UserDatasetFile.user_id == user_id, UserDatasetFile.version > current)
        # Files that wait together go together, a week after the last of them came.
        left = session.scalars(select(UserDatasetFile.dataset_id).where(*waiting).group_by(UserDatasetFile.dataset_id).having(func.max(UserDatasetFile.uploaded_at) < long_ago)).all()
        if left:
            session.execute(delete(UserDatasetFile).where(*waiting, UserDatasetFile.dataset_id.in_(left), UserDatasetFile.uploaded_at < long_ago).execution_options(synchronize_session=False))
        rows = session.scalars(select(UserDataset).where(UserDataset.user_id == user_id)
                               .order_by(UserDataset.updated_at.desc())).all()
        files = _files(session, user_id)
        return {"datasets": [_view(row, files, full=False) for row in rows],
                "usage": {"datasets": len(rows), "bytes": sum(f.size_bytes for f in files)},
                "limits": {"datasets": MAX_DATASETS, "bytes": MAX_TOTAL, "file_bytes": MAX_FILE, "draft_days": DRAFT_DAYS}}
    return await _handle(request, Empty, work)


@router.post("/create")
async def create_dataset(request: Request):
    def work(session, user_id, body):
        _lock_owner(session, user_id)
        if session.scalar(select(func.count()).select_from(UserDataset).where(UserDataset.user_id == user_id)) >= MAX_DATASETS:
            return _error(409, "too_many_datasets", f"Up to {MAX_DATASETS} datasets can be kept")
        now = datetime.now(timezone.utc)
        row = UserDataset(user_id=user_id, dataset_id=uuid.uuid4().hex, name=body.name, kind=body.kind, status="draft",
            version=1, details_json="{}", report_json=json.dumps(check(body.kind, {})), created_at=now, updated_at=now)
        session.add(row)
        return _answer(session, row, user_id)
    return await _handle(request, Create, work)


@router.post("/upload")
async def upload_file(request: Request):
    def work(session, user_id, body):
        try:
            content = base64.b64decode(body.content, validate=True)
        except (binascii.Error, ValueError):
            return _error(422, "invalid_request", "The file could not be read")
        if not content:
            return _error(422, "empty_file", "The file is empty")
        if len(content) > MAX_FILE:
            return _error(413, "file_too_large", "The file is too large")
        folder = None
        incoming = {body.role: (body.filename, content)}
        if body.role == "anemone":  # before the database is asked for anything, as it can take a while
            try:
                samples, detections, folder = anemone.convert(content)
            except anemone.Unreadable as problem:
                return _error(422, problem.code, "The ANEMONE folder could not be read")
            if max(len(samples), len(detections)) > MAX_FILE:
                return _error(422, "anemone_too_large", "The ANEMONE folder is too large")
            incoming = {"samples": ("anemone-samples.csv", samples), "detections": ("anemone-detections.csv", detections)}
        _lock_owner(session, user_id)
        row = _one(session, user_id, body.id, lock=True)
        if row is None:
            return _error(*NOT_FOUND)
        if body.role not in KINDS[row.kind] and not (body.role == "anemone" and row.kind == "edna"):
            return _error(422, "invalid_request", "This dataset has no such file")
        if body.replace == (row.status == "draft"):
            return _error(409, "not_a_draft", "A saved dataset's files can only be replaced")
        version = row.version + body.replace
        used = session.scalar(select(func.coalesce(func.sum(UserDatasetFile.size_bytes), 0))
                              .where(UserDatasetFile.user_id == user_id, UserDatasetFile.role != SATELLITE))  # as in the space shown
        # The files they take the place of will be gone, so those don't count twice.
        leaving = [session.get(UserDatasetFile, (user_id, body.id, at, role)) for role in incoming for at in {version, row.version}]
        if used - sum(file.size_bytes for file in leaving if file) + sum(len(part) for _, part in incoming.values()) > MAX_TOTAL:
            return _error(409, "storage_full", "There is no space left for this file")
        now, details, before = datetime.now(timezone.utc), json.loads(row.details_json), None
        if body.replace:
            files = _files(session, user_id, body.id)
            if not any(f.version == version for f in files):
                # Nothing waits yet: what was chosen for files that waited before is not for these.
                row.details_json = _dump({k: v for k, v in details.items() if k not in (WAITING_ZONE, WAITING_UNITS, WAITING_CHOICES)})
            elif details.get(WAITING_UNITS):
                before = _replacement(session, row, files)["checked"]
        elif details.get(UNITS):
            before = {"columns": {}, **json.loads(row.report_json)}
        for role, (filename, part) in incoming.items():
            stored = session.get(UserDatasetFile, (user_id, body.id, version, role))
            if stored is None:
                stored = UserDatasetFile(user_id=user_id, dataset_id=body.id, version=version, role=role)
                session.add(stored)
            stored.filename, stored.size_bytes, stored.uploaded_at = filename, len(part), now
            stored.sha256, stored.content_gzip = hashlib.sha256(part).hexdigest(), gzip.compress(part, 6, mtime=0)
        session.flush()
        if body.role == "temperatures":
            _forget_choices(row, content, body.replace)
            details = json.loads(row.details_json)
        if not body.replace:
            row.updated_at = now
            _recheck(session, row, _contents(session, row))
        if before and before["columns"]:  # none: the units were chosen before there was a file
            after = _replacement(session, row, _files(session, user_id, body.id))["checked"] if body.replace else json.loads(row.report_json)
            of = WAITING_UNITS if body.replace else UNITS
            if (kept := _still_read(details[of], before, after)) != details[of]:
                row.details_json = _dump({**details, of: kept})
                if not body.replace:
                    _recheck(session, row, _contents(session, row))
        return {**_answer(session, row, user_id), **({"folder": folder} if folder else {})}
    return await _handle(request, Upload, work)


def _use(session, row, waiting):
    """The waiting files become the dataset's. What the person said about it stays, and so do the satellite
    temperatures of samples whose place and day are the same: the others are looked up only when asked again."""
    old, new = row.version, row.version + 1
    details = json.loads(row.details_json)
    before, after, zone = _contents(session, row), waiting["contents"], waiting["time_zone"]
    looked_up = details.pop(SATELLITE, None)
    kept = {}
    if looked_up:
        try:
            known, was, now = json.loads(before.get(SATELLITE, b"{}")), satellite.places(before, details.get("time_zone")), satellite.places(after, zone)
            kept = {i: value for i, value in known.items() if i in now and was.get(i) == now[i]}
            progress = satellite.progress(now, kept, _source(looked_up))
            if progress["total"]:
                details[SATELLITE] = progress
        except satellite.TooMany:
            pass

    mine = (UserDatasetFile.user_id == row.user_id, UserDatasetFile.dataset_id == row.dataset_id, UserDatasetFile.version == old)
    replaced = [f["role"] for f in waiting["files"]] + [SATELLITE]
    session.execute(delete(UserDatasetFile).where(*mine, UserDatasetFile.role.in_(replaced)).execution_options(synchronize_session=False))
    session.execute(update(UserDatasetFile).where(*mine).values(version=new).execution_options(synchronize_session=False))
    if kept:
        _keep_satellite(session, row.user_id, row.dataset_id, new, kept)
    details.pop(WAITING_ZONE, None)
    details.pop(WAITING_UNITS, None)
    details.pop(WAITING_CHOICES, None)
    details.pop(CHOICES, None)
    # A choice of a sheet or column the new file doesn't have was pointed out in the check, and has no use from here on.
    listed = {file: columns["names"] for file, columns in waiting["checked"]["columns"].items() if columns["names"]}
    sheets = {file: sheets["names"] for file, sheets in waiting["checked"]["sheets"].items()}
    choices = {file: {target: name for target, name in chosen.items() if (name in sheets.get(file, ()) if target == SHEET else file not in listed or target.removeprefix(LEFT_OUT) in listed[file] if target.startswith(LEFT_OUT) else not name or is_made(file, target, name) or file not in listed or name in listed[file])}
               for file, chosen in waiting["columns"].items()}
    if choices := {file: chosen for file, chosen in choices.items() if chosen}:
        details[CHOICES] = choices
    waiting["checked"]["problems"] = [p for p in waiting["checked"]["problems"] if p["code"] != "chosen_column_gone" or p["file"] not in listed]
    details["time_zone"] = zone
    details.pop(UNITS, None)
    if waiting["units"]:
        details[UNITS] = waiting["units"]
    row.version, row.updated_at = new, datetime.now(timezone.utc)
    row.details_json = _dump(details)
    present = {name for name, _ in waiting["checked"]["names"]}
    answers = {name: answer for name, answer in json.loads(row.report_json).get("answers", {}).items() if name in present}
    _store(row, {**waiting["checked"], "answers": answers})


@router.post("/replace")
async def replace_files(request: Request):
    def work(session, user_id, body):
        row = _one(session, user_id, body.id, lock=True)
        if row is None or row.status == "draft":
            return _error(*NOT_FOUND)
        if body.units and not _units_fit(row.kind, body.units):
            return _error(422, "invalid_request", "This type of dataset has no such setting")
        waiting = _replacement(session, row, _files(session, user_id, body.id))
        if waiting is None:  # used or cancelled in another tab: the answer shows how it is now
            return _answer(session, row, user_id)
        if body.action == "use":
            if body.token not in (None, waiting["token"]):
                return _error(*FILES_CHANGED)
            if not waiting["checked"]["ok"]:
                return _error(409, "has_problems", "Fix the problems in the files first")
            _use(session, row, waiting)
            return _answer(session, row, user_id)
        details = json.loads(row.details_json)
        if body.action == "check":
            if "time_zone" in body.model_fields_set:  # a tab that changes a unit or a column says nothing about the zone
                details[WAITING_ZONE] = body.time_zone
            if body.units is not None:
                details[WAITING_UNITS] = _with_units(waiting["units"], body.units)
            if body.columns is not None:
                details[WAITING_CHOICES] = _with_columns(waiting["columns"], body.columns)
                if _too_many_left_out(details[WAITING_CHOICES]):
                    return _error(*TOO_MANY_COLUMNS)
                if waiting["units"]:
                    after = check(row.kind, {**waiting["contents"], CHOICES: details[WAITING_CHOICES]}, details.get(WAITING_ZONE, waiting["time_zone"]), waiting["units"])
                    details[WAITING_UNITS] = _still_read(waiting["units"], waiting["checked"], after) if _same_sheets(waiting["columns"], details[WAITING_CHOICES]) else {}
        else:
            session.execute(delete(UserDatasetFile).where(UserDatasetFile.user_id == user_id, UserDatasetFile.dataset_id == body.id,
                UserDatasetFile.version > row.version).execution_options(synchronize_session=False))
            for name in (WAITING_ZONE, WAITING_UNITS, WAITING_CHOICES):
                details.pop(name, None)
        row.details_json = _dump(details)
        return _answer(session, row, user_id)
    return await _handle(request, Replace, work)


@router.post("/get")
async def get_dataset(request: Request):
    def work(session, user_id, body):
        row = _one(session, user_id, body.id)
        if row is None:
            return _error(*NOT_FOUND)
        _current(session, row)
        return _answer(session, row, user_id)
    return await _handle(request, DatasetId, work)


@router.post("/update")
async def update_dataset(request: Request):
    def work(session, user_id, body):
        row = _one(session, user_id, body.id, lock=True)
        if row is None:
            return _error(*NOT_FOUND)
        if row.kind != "edna" and body.names or body.units and not _units_fit(row.kind, body.units) or body.columns and not set(body.columns) <= set(KINDS[row.kind]):
            return _error(422, "invalid_request", "This type of dataset has no such setting")
        if body.token is not None and row.status == "draft":
            details = json.loads(row.details_json)
            files = [f for f in _files(session, user_id, body.id) if f.version == row.version]
            if body.token != _token(files, details.get("time_zone"), details.get(UNITS), details.get(CHOICES)):
                return _error(*FILES_CHANGED)
        if body.details is not None:
            stored = json.loads(row.details_json)
            before, sent = stored.get("time_zone"), body.details.model_dump(exclude_unset=True)  # what isn't sent stays
            changed = sent.get("time_zone", before) != before
            if row.status != "draft" and changed:
                return _error(409, "not_a_draft", "Only a draft's time zone can be changed")
            row.details_json = _dump({**Details().model_dump(), "chat": False, **stored, **sent})
            if changed:
                _recheck(session, row, _contents(session, row))
        if body.units is not None:
            if row.status != "draft":
                return _error(409, "not_a_draft", "Only a draft's units can be changed")
            details = json.loads(row.details_json)
            row.details_json = _dump({**details, UNITS: _with_units(details.get(UNITS), body.units)})
            _recheck(session, row, _contents(session, row))
        if body.columns is not None:
            if row.status != "draft":
                return _error(409, "not_a_draft", "Only a draft's columns can be changed")
            details, before = json.loads(row.details_json), json.loads(row.report_json)
            chosen_before = details.get(CHOICES)
            details[CHOICES] = _with_columns(chosen_before, body.columns)
            if _too_many_left_out(details[CHOICES]):
                return _error(*TOO_MANY_COLUMNS)
            row.details_json = _dump(details)
            _recheck(session, row, _contents(session, row))
            units = _still_read(details.get(UNITS), before, json.loads(row.report_json)) if _same_sheets(chosen_before, details[CHOICES]) else {}
            if units != details.get(UNITS, {}):
                row.details_json = _dump({**details, UNITS: units})
                _recheck(session, row, _contents(session, row))
        if body.names and not _answer_names(row, body.names):
            return _error(422, "invalid_names", "These names could not be saved")
        if body.name is not None:
            row.name = body.name
        if body.chat is not None:
            if row.status == "draft":
                return _error(409, "still_a_draft", "Finish this dataset first")
            row.details_json = _dump({**json.loads(row.details_json), "chat": body.chat})
        if body.status is not None:
            if row.status == "draft" and body.status == "off":
                return _error(409, "still_a_draft", "Finish this dataset first")
            if row.status == "draft" and not json.loads(row.report_json).get("ok"):
                return _error(409, "has_problems", "Fix the problems in the files first")
            row.status = body.status
        row.updated_at = datetime.now(timezone.utc)
        return _answer(session, row, user_id)
    return await _handle(request, Update, work)


@router.post("/download")
async def download_file(request: Request):
    def work(session, user_id, body):
        row = _one(session, user_id, body.id)
        stored = None if row is None else session.get(UserDatasetFile, (user_id, body.id, row.version, body.role))
        if stored is None:
            return _error(*NOT_FOUND)
        return {"filename": stored.filename, "content": base64.b64encode(gzip.decompress(stored.content_gzip)).decode()}
    return await _handle(request, FileId, work)


def _remove(session, user_id, dataset_id) -> bool:
    session.execute(delete(UserDatasetFile).where(UserDatasetFile.user_id == user_id, UserDatasetFile.dataset_id == dataset_id))
    return session.execute(delete(UserDataset).where(UserDataset.user_id == user_id, UserDataset.dataset_id == dataset_id)).rowcount > 0


@router.post("/delete")
async def delete_dataset(request: Request):
    return await _handle(request, DatasetId, lambda session, user_id, body: {"deleted": _remove(session, user_id, body.id)})


@router.post("/sites")
async def list_sites(request: Request):
    def work(session, user_id, _body):
        rows = session.scalars(select(UserDataset).where(UserDataset.user_id == user_id, UserDataset.status == "ready", UserDataset.kind == "edna")
                               .order_by(UserDataset.name, UserDataset.dataset_id)).all()
        result = []
        for row in rows:
            _current(session, row)
            report = json.loads(row.report_json)
            if not report["ok"]:  # its pages can't be read either
                continue
            result += [{"dataset": row.dataset_id, "dataset_name": row.name, "key": _site_key(row, site), "site": site, "samples": samples,
                        "lat": place and place[0], "lon": place and place[1]}
                       for (site, samples), place in zip(report["sites"], report["places"], strict=True)]
        return {"sites": result}
    return await _handle(request, Empty, work)


@router.post("/site")
async def open_site(request: Request):
    def work(session, user_id, body):
        row = _one(session, user_id, body.id)
        if row is None or row.status != "ready" or row.kind != "edna":
            return _error(*NOT_FOUND)
        _current(session, row)
        report, known = json.loads(row.report_json), known_names()
        site = next((name for name, _ in report.get("sites", []) if _site_key(row, name) == body.key), None)
        if site is None:
            return _error(*NOT_FOUND)
        if known is None:  # without it every name would look unmatched
            return _error(503, "my_data_unavailable", "Species names are unavailable right now")
        names = known.lookup(report.get("answers", {}))
        contents = _contents(session, row)
        page = site_page(contents, json.loads(row.details_json).get("time_zone"), site, names, satellite.temperatures(contents.get(SATELLITE)))
        if page is None:
            return _error(*NOT_FOUND)
        days = page.pop("sample_days")
        return {**page, **_loggers_beside(session, user_id, site, (page["lat"], page["lon"]) if page["lat"] is not None else None, days), "dataset": row.dataset_id, "dataset_name": row.name, "key": body.key, "sst_source": _source(json.loads(row.details_json).get(SATELLITE)), **_origin(row)}
    return await _handle(request, SiteOf, work)


@router.post("/casts")
async def open_casts(request: Request):
    def work(session, user_id, body):
        row = _one(session, user_id, body.id)
        if row is None or row.status != "ready" or row.kind != "ctd":
            return _error(*NOT_FOUND)
        _current(session, row)
        if not json.loads(row.report_json)["ok"]:
            return _error(*NOT_FOUND)
        casts, rows = cast_list(_contents(session, row), json.loads(row.details_json).get("time_zone"))
        casts = [{"key": _site_key(row, cast["cast"]), **cast} for cast in casts]
        chosen = next((cast for cast in casts if body.key in (None, cast["key"])), None)
        if chosen is None:
            return _error(*NOT_FOUND)
        shown = json.loads(row.report_json)["summary"]["measurements"]
        return {"casts": casts[:MAX_CASTS], "total": len(casts), "profile": {**chosen, **profile(rows[chosen["cast"]], shown)}}
    return await _handle(request, CastOf, work)


def _loggers_of(session, row):
    """(the loggers of a dataset in use, minutes ahead of UTC in which its days are counted), or None when its files can't be used as they are read today."""
    if not json.loads(row.report_json)["ok"]:
        return None
    details = json.loads(row.details_json)
    found = read_loggers(_contents(session, row), details.get("time_zone"), details.get(UNITS))
    return found and (found[0], found[1]["minutes"])


@router.post("/logger")
async def open_logger(request: Request):
    def work(session, user_id, body):
        row = _one(session, user_id, body.id)
        if row is None or row.status != "ready" or row.kind != "logger":
            return _error(*NOT_FOUND)
        _current(session, row)
        found = _loggers_of(session, row)
        if not found:
            return _error(*NOT_FOUND)
        loggers, minutes = found
        listed = [{"key": _site_key(row, _dump([one.site, one.logger, one.depths])), **overview(one, minutes)} for one in loggers]
        at = next((at for at, one in enumerate(listed) if body.key in (None, one["key"])), None)
        if at is None:
            return _error(*NOT_FOUND)
        daily = loggers[at].daily(minutes)
        return {"loggers": listed, "zone": zone_name(minutes), "chosen": listed[at]["key"], "days": len(daily["date"]),
                "daily": {name: values[-MAX_DAYS:] for name, values in daily.items()}}
    return await _handle(request, CastOf, work)


def _loggers_beside(session, user_id, site, spot, days) -> dict:
    """The person's own loggers in use at a site of their samples, with the temperatures of the days sampled. Days are UTC here, as for the samples."""
    rows = session.scalars(select(UserDataset).where(UserDataset.user_id == user_id, UserDataset.status == "ready", UserDataset.kind == "logger")
                           .order_by(UserDataset.name, UserDataset.dataset_id)).all()
    near = []
    for row in rows:
        _current(session, row)
        report = json.loads(row.report_json)
        at = {name: found for (name, _), place in zip_longest(report["sites"], report["places"]) if (found := beside(site, spot, name, place))} if report["ok"] else {}
        if at:
            near.append((row, at))
    result, left = [], len(near[MAX_BESIDE:])
    for row, at in near[:MAX_BESIDE]:
        for one in (_loggers_of(session, row) or [()])[0]:
            if one.site in at:
                daily = one.daily(0)
                values = {day: numbers for day, *numbers in zip(*daily.values())}
                result.append({"dataset": row.dataset_id, "dataset_name": row.name, "site": one.site, "logger": one.logger, "depths": one.depths, **at[one.site],
                               "days": [{"date": day, **dict(zip(("readings", "mean", "min", "max"), values[day]))} for day in days if day in values]})
    # With readings on the most days first, so that a limit leaves out the least.
    result.sort(key=lambda one: -len(one["days"]))
    return {"loggers": result[:MAX_LOGGERS_BESIDE], "loggers_not_shown": left + len(result[MAX_LOGGERS_BESIDE:])}


def _origin(row) -> dict:
    """What the person said about how the data came to be, to show beside its results."""
    details = json.loads(row.details_json)
    return {"method": details.get("method", ""), "collected_by": details.get("collected_by", "")}


@router.post("/taxon")
async def find_taxon(request: Request):
    def work(session, user_id, body):
        known = known_names()
        if known is None:
            return _error(503, "my_data_unavailable", "Species names are unavailable right now")
        if body.name not in known.rows:
            return _error(404, "not_found", "This taxon is not in OCEAN's data")
        rows = session.scalars(select(UserDataset).where(UserDataset.user_id == user_id, UserDataset.status == "ready", UserDataset.kind == "edna")
                               .order_by(UserDataset.name, UserDataset.dataset_id)).all()
        result = []
        for row in rows:
            _current(session, row)
            report = json.loads(row.report_json)
            if not report["ok"]:  # what is read today can't be used: no numbers, rather than wrong ones
                continue
            answers, summary = report.get("answers", {}), report["summary"]
            matched, listed = known.matched(report["names"], answers), len(report["names"]) == summary["taxa"]
            # The files are only read when the dataset has the taxon, or may have it because not all its names are in the report.
            found = (taxon_in(_contents(session, row), json.loads(row.details_json).get("time_zone"), known.lookup(answers), body.name)
                     if not listed or body.name in matched.values() else None)
            samples = summary["samples"] - summary["controls"]
            found = found or {"samples": samples, "detected": 0, "share": 0.0 if samples else None, "by_month": [], "sites": []}
            result.append({"dataset": row.dataset_id, "dataset_name": row.name, **_origin(row), **found,
                           "sites": [{"key": _site_key(row, site["site"]), **site} for site in found["sites"]],
                           "unmatched": summary["taxa"] - len(matched) if listed or "unmatched" not in found else found["unmatched"]})
        return {"name": body.name, "datasets": result}
    return await _handle(request, Taxon, work)


def _source(looked_up) -> str | None:
    """Where a dataset's temperatures are from; those kept before there was a choice are MUR's."""
    return (looked_up or {}).get("source", satellite.MUR) if looked_up is not None else None


def _set_satellite(row, progress):
    details = json.loads(row.details_json)
    details.pop(SATELLITE, None)
    row.details_json = _dump({**details, **({SATELLITE: progress} if progress else {})})


def _keep_satellite(session, user_id, dataset_id, version, values):
    stored = session.get(UserDatasetFile, (user_id, dataset_id, version, SATELLITE))
    if stored is None:
        stored = UserDatasetFile(user_id=user_id, dataset_id=dataset_id, version=version, role=SATELLITE)
        session.add(stored)
    content = satellite.dumps(values)
    stored.filename, stored.size_bytes, stored.uploaded_at = "satellite.json", len(content), datetime.now(timezone.utc)
    stored.sha256, stored.content_gzip = hashlib.sha256(content).hexdigest(), gzip.compress(content, 6, mtime=0)


@router.post("/satellite")
async def look_up_satellite(request: Request):
    """Asking for it is the permission, and is needed for every batch: there is no lookup without a request from the person."""
    def work(session, user_id, body):
        row = _one(session, user_id, body.id, lock=True)
        if row is None or row.status != "ready" or row.kind != "edna":
            return _error(*NOT_FOUND)
        if body.on and body.version not in (None, row.version):
            return _answer(session, row, user_id)
        contents = _contents(session, row)
        if not body.on:
            session.execute(delete(UserDatasetFile).where(UserDatasetFile.user_id == user_id, UserDatasetFile.dataset_id == body.id,
                                                          UserDatasetFile.role == SATELLITE))
            _set_satellite(row, None)
            return _answer(session, row, user_id)
        try:
            wanted = satellite.places(contents, json.loads(row.details_json).get("time_zone"))
        except satellite.TooMany:
            return _error(409, "too_many_lookups", "This dataset has too many places and days to look up")
        before = _source(json.loads(row.details_json).get(SATELLITE))
        source = body.source or before or satellite.MUR
        other = before not in (None, source)
        known = {} if other else json.loads(contents.get(SATELLITE, b"{}"))
        if not other:
            _set_satellite(row, satellite.progress(wanted, known, source))
        version = row.version
        return _Then(lambda: batch(user_id, body.id, version, wanted, known, source, before if other else None))

    def batch(user_id, dataset_id, version, wanted, known, source, replaced):
        """`replaced`: the source whose values these take the place of."""
        found, answered = satellite.look_up(wanted, known, source)
        with request.app.state.chat_session_factory() as session:
            with session.begin():
                row = _one(session, user_id, dataset_id, lock=True)
                if row is None or row.status != "ready" or SATELLITE not in json.loads(row.details_json):
                    return _error(*NOT_FOUND)  # deleted, turned off or stopped meanwhile: nothing is kept
                if row.version != version:
                    return _answer(session, row, user_id)  # its files were replaced meanwhile: these values belong to the old ones
                if _source(json.loads(row.details_json)[SATELLITE]) != (replaced or source):
                    return _answer(session, row, user_id)  # another source was chosen in another tab
                if replaced and not answered:
                    return _error(503, "satellite_unavailable", "The satellite servers did not answer")
                stored = None if replaced else session.get(UserDatasetFile, (user_id, dataset_id, version, SATELLITE))
                values = {**(json.loads(gzip.decompress(stored.content_gzip)) if stored else {}), **found}
                if found:
                    _keep_satellite(session, user_id, dataset_id, version, values)
                    _set_satellite(row, satellite.progress(wanted, values, source))
                elif not answered:
                    return _error(503, "satellite_unavailable", "The satellite servers did not answer")
                return _answer(session, row, user_id)
    return await _handle(request, Satellite, work)
