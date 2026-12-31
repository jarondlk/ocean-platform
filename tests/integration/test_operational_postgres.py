"""PostgreSQL integration checks for shared operational controls."""
from __future__ import annotations

import base64
from concurrent.futures import ThreadPoolExecutor
import os
import uuid

import pytest
from sqlalchemy import text

from api.rate_limit import PostgresRateLimiter, RateLimitPolicy
from db.connection import get_engine
from tests.integration.test_saved_chats_postgres import account  # noqa: F401  (fixture)
from tests.integration.test_user_data_postgres import service


pytestmark = pytest.mark.skipif(
    os.environ.get("RUN_POSTGRES_INTEGRATION") != "1",
    reason="Set RUN_POSTGRES_INTEGRATION=1 for PostgreSQL integration checks.",
)


def test_rate_limit_counter_is_shared_between_limiter_instances():
    scope = f"pytest_{uuid.uuid4().hex}"
    subject = str(uuid.uuid4())
    policy = RateLimitPolicy(scope=scope, limit=2, window_seconds=60)
    first_process = PostgresRateLimiter()
    second_process = PostgresRateLimiter()
    try:
        assert first_process.retry_after(
            subject=subject,
            policy=policy,
        ) is None
        assert second_process.retry_after(
            subject=subject,
            policy=policy,
        ) is None
        assert first_process.retry_after(
            subject=subject,
            policy=policy,
        ) is not None
    finally:
        with get_engine().begin() as connection:
            connection.execute(
                text("DELETE FROM rate_limit_bucket WHERE scope = :scope"),
                {"scope": scope},
            )


def test_a_request_taken_back_does_not_count():
    scope, subject = f"pytest_{uuid.uuid4().hex}", str(uuid.uuid4())
    policy, limiter = RateLimitPolicy(scope=scope, limit=1, window_seconds=60), PostgresRateLimiter()
    try:
        limiter.give_back(subject=subject, policy=policy)  # nothing counted yet
        for _ in range(3):
            assert limiter.retry_after(subject=subject, policy=policy) is None
            limiter.give_back(subject=subject, policy=policy)
        limiter.give_back(subject=subject, policy=policy)  # never below none
        assert limiter.retry_after(subject=subject, policy=policy) is None
        assert limiter.retry_after(subject=subject, policy=policy) is not None
    finally:
        with get_engine().begin() as connection:
            connection.execute(text("DELETE FROM rate_limit_bucket WHERE scope = :scope"), {"scope": scope})


def test_uploads_of_one_person_wait_for_each_other(account):  # noqa: F811
    _, factory, identity, _ = account
    with service(factory, identity) as client, ThreadPoolExecutor(1) as pool:
        dataset = client.post("/my-data/create", json={"name": "Bay", "kind": "edna"}).json()["dataset"]["id"]
        body = {"id": dataset, "role": "samples", "filename": "f.csv", "content": base64.b64encode(b"sample_id,site,collected_at\nA1,Bay,2024-06-01\n").decode()}
        with factory.begin() as other:
            # The weaker lock: adding a row that belongs to the account doesn't wait for this one by itself.
            other.execute(text("SELECT 1 FROM app_user WHERE id = :id FOR NO KEY UPDATE"), {"id": identity})
            sent = pool.submit(client.post, "/my-data/upload", json=body)
            with pytest.raises(TimeoutError):
                sent.result(timeout=1)
        assert sent.result(timeout=20).status_code == 200
