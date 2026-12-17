"""Shared DynamoDB test fixture: moto by default, DynamoDB Local on request.

    pytest                                               # moto (mock_aws), no services
    TEST_DYNAMODB_ENDPOINT=http://127.0.0.1:8000 pytest  # DynamoDB Local

Every test gets its own table prefix, and tables are dropped afterwards.
"""

import os
from uuid import uuid4

import pytest
from moto import mock_aws

from responsible_rag.config import get_settings
from responsible_rag.data import client, schema


@pytest.fixture()
def ddb(monkeypatch):
    """Create the schema's tables in an isolated namespace; yield the settings."""
    endpoint = os.environ.get("TEST_DYNAMODB_ENDPOINT", "")
    monkeypatch.setenv("DYNAMODB__TABLE_PREFIX", f"t{uuid4().hex[:8]}_")
    monkeypatch.setenv("DYNAMODB__ENDPOINT_URL", endpoint)
    monkeypatch.setenv("DYNAMODB__REGION", "us-east-2")
    monkeypatch.setenv("AWS_ACCESS_KEY_ID", "testing")
    monkeypatch.setenv("AWS_SECRET_ACCESS_KEY", "testing")
    get_settings.cache_clear()
    client.reset_cache()

    def tables():
        settings = get_settings()
        schema.bootstrap_tables(settings)
        return settings

    if endpoint:
        settings = tables()
        try:
            yield settings
        finally:
            low = client.get_client(settings)
            for table in schema.TABLES:
                low.delete_table(TableName=schema.physical_name(table, settings.dynamodb.table_prefix))
            get_settings.cache_clear()
            client.reset_cache()
    else:
        with mock_aws():
            yield tables()
        get_settings.cache_clear()
        client.reset_cache()
