"""Integration tests: run against the compose stack (``make local-up``).

Services (override with env vars):

* DynamoDB Local  ``INTEGRATION_DYNAMODB_URL``  default http://127.0.0.1:8001
* Qdrant          ``INTEGRATION_QDRANT_URL``    default http://127.0.0.1:6333  (read only)
* Backend HTTP    ``INTEGRATION_BACKEND_URL``   default http://127.0.0.1:8000

A test that needs a service which is not up is skipped with the reason, so
``make test-integration`` never fails just because the stack is down. Tests that
write use their own ``itest-`` DynamoDB table prefix and drop only those tables;
Qdrant collections are never written.
"""

import contextlib
import os
from uuid import uuid4

import httpx
import pytest

from responsible_rag.config import get_settings
from responsible_rag.data import client, schema

DYNAMODB_URL = os.environ.get("INTEGRATION_DYNAMODB_URL", "http://127.0.0.1:8001")
QDRANT_URL = os.environ.get("INTEGRATION_QDRANT_URL", "http://127.0.0.1:6333")
BACKEND_URL = os.environ.get("INTEGRATION_BACKEND_URL", "http://127.0.0.1:8000")


def _require(name: str, url: str, path: str = "") -> None:
    try:
        # Any HTTP answer means the service is listening (DynamoDB Local replies 400 to GET /).
        httpx.get(url + path, timeout=3)
    except httpx.HTTPError as exc:
        pytest.skip(f"{name} is not reachable at {url} ({type(exc).__name__}); run `make local-up`")


@pytest.fixture(scope="session")
def backend_url() -> str:
    _require("backend", BACKEND_URL, "/api/v1/health")
    return BACKEND_URL


@pytest.fixture(scope="session")
def qdrant_url() -> str:
    _require("Qdrant", QDRANT_URL, "/collections")
    return QDRANT_URL


@pytest.fixture()
def itest_ddb(monkeypatch):
    """DynamoDB Local tables under a private ``itest-`` prefix; dropped afterwards."""
    _require("DynamoDB Local", DYNAMODB_URL)
    prefix = f"itest-{uuid4().hex[:8]}-"
    monkeypatch.setenv("DYNAMODB__TABLE_PREFIX", prefix)
    monkeypatch.setenv("DYNAMODB__ENDPOINT_URL", DYNAMODB_URL)
    monkeypatch.setenv("DYNAMODB__REGION", "us-east-2")
    monkeypatch.setenv("AWS_ACCESS_KEY_ID", "local")
    monkeypatch.setenv("AWS_SECRET_ACCESS_KEY", "local")
    get_settings.cache_clear()
    client.reset_cache()
    settings = get_settings()
    try:
        schema.bootstrap_tables(settings)
        yield settings
    finally:
        low = client.get_client(settings)
        for table in schema.TABLES:
            name = schema.physical_name(table, prefix)
            with contextlib.suppress(low.exceptions.ResourceNotFoundException):
                low.delete_table(TableName=name)
        get_settings.cache_clear()
        client.reset_cache()
