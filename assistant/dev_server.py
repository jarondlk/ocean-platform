"""Local-only chat server for checking the UI: real assistant and data, a fixed test user.

    OCEAN_ASSISTANT_DATA=data/assistant python -m assistant.dev_server

Binds to 127.0.0.1 only. Production uses api/v1_host.py with signed identities.
"""
import os
from types import SimpleNamespace
import uuid

from fastapi import FastAPI
import uvicorn

from api import assistant_routes
from api.rate_limit import InMemoryRateLimiter

app = FastAPI()
app.state.assistant_limiter = InMemoryRateLimiter()
USER = SimpleNamespace(id=uuid.UUID(int=1))


@app.middleware("http")
async def local_user(request, call_next):
    request.state.current_user = USER
    return await call_next(request)


app.include_router(assistant_routes.router)

if __name__ == "__main__":
    os.environ.setdefault(assistant_routes.DATA_ENV, "data/assistant")
    uvicorn.run(app, host="127.0.0.1", port=3111, log_level="warning")
