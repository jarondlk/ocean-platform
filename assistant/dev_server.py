"""Local-only chat server for checking the UI: real assistant and data, a fixed test user.

    OCEAN_ASSISTANT_DATA=data/assistant python -m assistant.dev_server

Saved chats and My data go to a throwaway SQLite file in the system temp folder
(OCEAN_DEV_CHATS_DB to choose another).

Binds to 127.0.0.1 only. Production uses api/v1_host.py with signed identities.
"""
import os
from pathlib import Path
import tempfile
from types import SimpleNamespace
import uuid

from fastapi import FastAPI
import uvicorn

from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker

from api import assistant_routes, chat_store_routes, ctd_routes, edna_routes, source_register_routes, user_data_routes, user_data_station_routes
from api.rate_limit import InMemoryRateLimiter
from db.app_models import AppUser, AssistantChat, UserDataset, UserDatasetFile

app = FastAPI()
app.state.assistant_limiter = InMemoryRateLimiter()
USER = SimpleNamespace(id=uuid.UUID(int=1))
_chats = create_engine("sqlite:///" + os.environ.get("OCEAN_DEV_CHATS_DB", str(Path(tempfile.gettempdir()) / "ocean-dev-chats.sqlite")))
for _model in (AppUser, AssistantChat, UserDataset, UserDatasetFile):
    _model.__table__.create(_chats, checkfirst=True)  # SQLite does not enforce the account key here.
app.state.chat_session_factory = sessionmaker(bind=_chats, expire_on_commit=False)


@app.middleware("http")
async def local_user(request, call_next):
    request.state.current_user = USER
    return await call_next(request)


app.include_router(assistant_routes.router)
app.include_router(chat_store_routes.router)
app.include_router(source_register_routes.router)
app.include_router(edna_routes.router)
app.include_router(ctd_routes.router)
app.include_router(user_data_routes.router)
app.include_router(user_data_station_routes.router)

if __name__ == "__main__":
    os.environ.setdefault(assistant_routes.DATA_ENV, "data/assistant")
    uvicorn.run(app, host="127.0.0.1", port=3111, log_level="warning")
