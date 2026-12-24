"""The datasets a person switched on for Ask OCEAN, read for one question.

The owner always comes from the verified sign-in. A dataset takes part only while it is ready and its
owner has switched chat on; both are checked again when its files are read, so switching it off or
deleting it takes effect at once. Files are read only if the assistant looks something up in them.
Sent to the model: the dataset's name, the described method, and the rows a lookup returns. Not sent:
who collected the data, the notes, and file names.
"""
from __future__ import annotations

import json

from sqlalchemy import select
from sqlalchemy.exc import SQLAlchemyError

from api import user_data_routes as datasets
from api.user_data_checks import _number, measured
from api.user_data_sites import _read
from assistant.own_data import Frames, OwnDataset, Unavailable
from db.app_models import UserDataset


def _switched_on(row) -> bool:
    return row.kind == "edna" and row.status == "ready" and json.loads(row.details_json).get("chat") is True


def frames(files: dict[str, bytes], zone: str | None, names) -> Frames:
    """`names`: a dictionary, or a `Lookup`: name as written -> OCEAN's row for it. Negative controls are left out, as on the pages."""
    read = _read(files, zone)
    if read is None:
        raise Unavailable
    water, detections = read
    samples = [{"sample_id": i, "project": record.get("project", ""), "site": site or "", "site_code": "", "collected_utc": time,
                **{k: _number(record.get(k, "")) for k in ("lat", "lon")},
                **{k: measured(record, k) for k in ("water_temp_c", "salinity")},
                "is_control": False, "source_url": None, "sst_c": None, "distance_km": None}
               for i, (site, time, record) in water.items()]
    rows = []
    for record in detections:
        known = names.get(record["taxon"])
        name, rank = (known["name"], known["rank"] or "") if known else (record["taxon"], "")
        rows.append({"sample_id": record["sample_id"], "taxon": name, "written": record["taxon"], "rank": rank,
                     "family": (known["family"] or "") if known else "", "genus": name.split()[0] if rank in ("species", "genus") else "",
                     "species": name if rank == "species" else "", "reads": _number(record["reads"]), "copies_per_ml": None,
                     "not_matched": known is None})
    return Frames(samples, rows)


def switched_on(session_factory, user_id) -> list[OwnDataset]:
    """The person's datasets for this question. Their files are read later, and only when needed."""
    with session_factory() as session:
        rows = session.scalars(select(UserDataset).where(UserDataset.user_id == user_id, UserDataset.status == "ready", UserDataset.kind == "edna")
                               .order_by(UserDataset.name, UserDataset.dataset_id)).all()
        return [OwnDataset(row.dataset_id, row.name, json.loads(row.details_json).get("method", ""),
                           _loader(session_factory, user_id, row.dataset_id)) for row in rows if _switched_on(row)]


def _loader(session_factory, user_id, dataset_id):
    def load() -> Frames:
        try:
            with session_factory() as session:
                row = datasets._one(session, user_id, dataset_id)
                known = datasets.known_names()
                if row is None or not _switched_on(row) or known is None:
                    raise Unavailable
                answers = json.loads(row.report_json).get("answers", {})
                contents, zone = datasets._contents(session, row), json.loads(row.details_json).get("time_zone")
        except SQLAlchemyError:
            # Its text quotes the query and the account's id, and what is raised here can reach the model.
            raise Unavailable from None
        return frames(contents, zone, known.lookup(answers))
    return load
