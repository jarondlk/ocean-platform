"""A person's own CTD stations, in the shape of OCEAN's station pages (assistant/ctd_pages.py), so the pages can show the two side by side.

- /my-data/stations      {}                    -> the stations of the person's CTD datasets in use
- /my-data/station       {"id", "key"}         -> one station: its casts, and measurements near the surface over time
- /my-data/station-cast  {"id", "key", "cast"} -> every reading of one of its casts, in the order of the file

As for every route under /my-data/, the owner is the signed-in person and never comes from the request,
and a dataset of someone else answers exactly like one that doesn't exist. Keys stand for the names of
stations and casts, because names are not to appear in addresses. Nothing here is mixed with OCEAN's data.
"""
from __future__ import annotations

import json

from fastapi import APIRouter, Request
from pydantic import Field
from sqlalchemy import select

from api import user_data_routes as own
from api.user_data_casts import MAX_CASTS, MAX_POINTS, cast_list, in_order
from api.user_data_checks import _number, place
from api.user_data_layouts import reading
from db.app_models import UserDataset

router = APIRouter(prefix="/my-data", tags=["my-data"])
PATHS = frozenset({"/my-data/stations", "/my-data/station", "/my-data/station-cast"})
AREA = "my"  # CtdPages keeps stations apart by area and name; a dataset has no areas


class CastAt(own.SiteOf):
    cast: str = Field(pattern=r"^[0-9a-f]{16}$")


def _open(session, user_id, body):
    """(dataset, the station's id in the pages, its casts, the pages computed from them), or None when it isn't the person's or isn't in use."""
    row = own._one(session, user_id, body.id)
    if row is None or row.status != "ready" or row.kind != "ctd":
        return None
    own._current(session, row)
    if not json.loads(row.report_json)["ok"]:
        return None
    casts, rows = cast_list(own._contents(session, row), json.loads(row.details_json).get("time_zone"))
    keys = {name: own._site_key(row, name) for name in {cast["station"] for cast in casts}}
    casts = [cast for cast in casts if keys[cast["station"]] == body.key]
    if not casts:
        return None
    import pandas as pd  # here, as for OCEAN's pages, so that the service starts without them

    from assistant.ctd_pages import CtdPages, station_id
    units = {m["name"]: m["unit"] for m in json.loads(row.report_json)["summary"]["measurements"] if m["name"] != "depth_m"}
    records = [(cast["cast"], record) for cast in casts for record in in_order(rows[cast["cast"]])]
    columns = {"cast_id": [cast for cast, _ in records], "depth": [_number(record["depth_m"]) for _, record in records]}
    for name, unit in units.items():  # as in the check: marks for missing data and impossible values are left out
        columns[name] = pd.array([reading(record.get(name, ""), name, unit) for _, record in records], dtype=float)
    frame = pd.DataFrame({"cast_id": [c["cast"] for c in casts], "area": AREA, "station": casts[0]["station"], "date": pd.to_datetime([c["date"] for c in casts])})
    return row, station_id(AREA, casts[0]["station"]), casts, CtdPages(frame, pd.DataFrame(columns), {name: unit or None for name, unit in units.items()})


@router.post("/stations")
async def list_stations(request: Request):
    def work(session, user_id, _body):
        rows = session.scalars(select(UserDataset).where(UserDataset.user_id == user_id, UserDataset.status == "ready", UserDataset.kind == "ctd")
                               .order_by(UserDataset.name, UserDataset.dataset_id)).all()
        for row in rows:
            own._current(session, row)
        rows = [row for row in rows if json.loads(row.report_json)["ok"]]
        return {"stations": [{"dataset": row.dataset_id, "dataset_name": row.name, "key": own._site_key(row, name), "station": name, "casts": casts}
                             for row in rows for name, casts in json.loads(row.report_json).get("sites", [])]}
    return await own._handle(request, own.Empty, work)


@router.post("/station")
async def open_station(request: Request):
    def work(session, user_id, body):
        found = _open(session, user_id, body)
        if found is None:
            return own._error(*own.NOT_FOUND)
        row, station, casts, pages = found
        page = pages.station(station)
        places = [(c["lat"], c["lon"]) for c in casts if c["lat"] is not None]
        lat, lon = place(places) or (None, None) if places else (None, None)
        page["cast_list"] = [{**c, "id": own._site_key(row, c["id"]), "label": c["id"]} for c in page["cast_list"][-MAX_CASTS:]]
        for points in page["near_surface"]["series"].values():
            points[:] = [{**p, "cast": own._site_key(row, p["cast"])} for p in points[-MAX_CASTS:]]
        return {**page, "id": body.key, "area": "", "lat": lat, "lon": lon, "dataset": row.dataset_id, "dataset_name": row.name, **own._origin(row)}
    return await own._handle(request, own.SiteOf, work)


@router.post("/station-cast")
async def open_station_cast(request: Request):
    def work(session, user_id, body):
        found = _open(session, user_id, body)
        name = found and next((c["cast"] for c in found[2] if own._site_key(found[0], c["cast"]) == body.cast), None)
        if not name:
            return own._error(*own.NOT_FOUND)
        cast = found[3].cast(found[1], name)
        step = -(-len(cast["depth"]) // MAX_POINTS)

        def thin(values):
            return values if step <= 1 else [*values[:-1:step], values[-1]]
        return {**cast, "station": body.key, "id": body.cast, "label": name, "every": step, "depth": thin(cast["depth"]),
                "measures": [{**m, "values": thin(m["values"])} for m in cast["measures"]]}
    return await own._handle(request, CastAt, work)
