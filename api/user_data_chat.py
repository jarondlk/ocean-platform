"""The datasets a person switched on for Ask OCEAN, read for one question.

The owner always comes from the verified sign-in. A dataset takes part only while it is ready and its
owner has switched chat on; both are checked again when its files are read, so switching it off or
deleting it takes effect at once. Files are read only if the assistant looks something up in them.
Sent to the model: the dataset's name, the described method, and the rows a lookup returns, with satellite temperatures if they were looked up. Not sent:
who collected the data, the notes, and file names. Of a temperature logger only daily or monthly values are sent (mean, lowest, highest and number of readings); with one reading a day these are the readings. CTD values are sent in the unit the person's file
states or the person chose, never converted; a logger's temperatures are in °C, converted only from a stated or chosen °F.
"""
from __future__ import annotations

import json

from sqlalchemy import select
from sqlalchemy.exc import SQLAlchemyError

from api import user_data_layouts as layouts
from api import user_data_routes as datasets
from api import user_data_satellite as satellite
from api.user_data_casts import cast_list
from api.user_data_checks import _number, measured
from api.user_data_layouts import NO_VALUE, reading
from api.user_data_loggers import overview, zone_name
from api.user_data_sites import _read
from assistant.own_data import Casts, Frames, Loggers, OwnDataset, Unavailable
from db.app_models import UserDataset


def _switched_on(row) -> bool:
    return row.kind in ("edna", "ctd", "logger") and row.status == "ready" and json.loads(row.details_json).get("chat") is True


def frames(files: dict[str, bytes], zone: str | None, names, sst_source: str | None = None, controls: int | None = None) -> Frames:
    """`names`: a dictionary, or a `Lookup`: name as written -> OCEAN's row for it. Negative controls are left out, as on the pages; `controls`: how many there are."""
    read = _read(files, zone)
    if read is None:
        raise Unavailable
    water, detections = read
    # Without a source nothing was looked up, or it was removed.
    warmth = satellite.found(files.get(datasets.SATELLITE)) if sst_source else {}
    samples = [{"sample_id": i, "project": record.get("project", ""), "site": site or "", "site_code": "", "collected_utc": time,
                **{k: _number(record.get(k, "")) for k in ("lat", "lon")},
                **{k: measured(record, k) for k in ("water_temp_c", "salinity")},
                "is_control": False, "source_url": None, **dict(zip(("sst_c", "distance_km"), warmth.get(i, (None, None))))}
               for i, (site, time, record) in water.items()]
    rows = []
    for record in detections:
        known = names.get(record["taxon"])
        name, rank = (known["name"], known["rank"] or "") if known else (record["taxon"], "")
        rows.append({"sample_id": record["sample_id"], "taxon": name, "written": record["taxon"], "rank": rank,
                     "family": (known["family"] or "") if known else "", "genus": name.split()[0] if rank in ("species", "genus") else "",
                     "species": name if rank == "species" else "", "reads": _number(record["reads"]), "copies_per_ml": None,
                     "not_matched": known is None})
    return Frames(samples, rows, sst_source, controls)


def casts(files: dict[str, bytes], zone: str | None, measurements: list[dict]) -> Casts:
    """`measurements`: as the saved check lists them, with the units stated or chosen. Values are read only for a measurement asked about."""
    found, by_cast = cast_list(files, zone) if "profiles" in files else ([], {})
    if not found:
        raise Unavailable
    records = [record for cast in found for record in by_cast[cast["cast"]]]
    units = {m["name"]: m["unit"] for m in measurements if m["name"] != "depth_m" and m["values"]}

    def read(name):
        cells = [record.get(name, "") for record in records]
        values = [reading(cell, name, units[name]) for cell in cells]
        # A left-out 99999 or -999 is a mark for no value, not a number the sea can't have.
        return values, [value is None and (cell.strip().casefold() in NO_VALUE or bool(layouts.NO_READING.fullmatch(cell.strip()))) for value, cell in zip(values, cells)]
    return Casts(found, [(record["cast_id"], _number(record["depth_m"])) for record in records], units, read)


def switched_on(session_factory, user_id) -> list[OwnDataset]:
    """The person's datasets for this question. Their files are read later, and only when needed."""
    with session_factory() as session:
        rows = session.scalars(select(UserDataset).where(UserDataset.user_id == user_id, UserDataset.status == "ready")
                               .order_by(UserDataset.name, UserDataset.dataset_id)).all()
        found = []
        for row in filter(_switched_on, rows):
            details = json.loads(row.details_json)
            found.append(OwnDataset(row.dataset_id, row.name, details.get("method", ""), _loader(session_factory, user_id, row.dataset_id), row.kind,
                                    bool((details.get(datasets.SATELLITE) or {}).get("found"))))
        return found


def _loader(session_factory, user_id, dataset_id):
    def load() -> Frames | Casts | Loggers:
        try:
            with session_factory() as session:
                row = datasets._one(session, user_id, dataset_id)
                if row is None or not _switched_on(row):
                    raise Unavailable
                datasets._current(session, row)  # for this question only: nothing is saved here
                kind, report = row.kind, json.loads(row.report_json)
                known = datasets.known_names() if kind == "edna" else None
                if kind == "edna" and known is None:
                    raise Unavailable
                if kind == "logger":
                    if not (found := datasets._loggers_of(session, row)):
                        raise Unavailable
                    loggers, minutes = found
                    return Loggers([overview(one, minutes) for one in loggers], lambda at: loggers[at].daily(minutes), zone_name(minutes))
                contents, details = datasets._contents(session, row), json.loads(row.details_json)
                zone = details.get("time_zone")
        except SQLAlchemyError:
            # Its text quotes the query and the account's id, and what is raised here can reach the model.
            raise Unavailable from None
        if kind == "ctd":
            return casts(contents, zone, report["summary"].get("measurements", []))
        return frames(contents, zone, known.lookup(report.get("answers", {})), datasets._source(details.get(datasets.SATELLITE)), report["summary"].get("controls"))
    return load
