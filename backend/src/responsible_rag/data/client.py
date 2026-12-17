"""boto3 DynamoDB handles, built once per process (Lambda-safe)."""

from functools import cache

import boto3

from responsible_rag.config import Settings, get_settings
from responsible_rag.data.schema import Table, physical_name


@cache
def _session_args(endpoint_url: str, region: str) -> tuple[tuple[str, str], ...]:
    args = [("region_name", region)]
    if endpoint_url:
        # DynamoDB Local accepts any credentials, but boto3 insists on some.
        args += [
            ("endpoint_url", endpoint_url),
            ("aws_access_key_id", "local"),
            ("aws_secret_access_key", "local"),
        ]
    return tuple(args)


def _kwargs(settings: Settings) -> dict:
    cfg = settings.dynamodb
    return dict(_session_args(cfg.endpoint_url, cfg.region))


@cache
def _resource(endpoint_url: str, region: str):
    return boto3.resource("dynamodb", **dict(_session_args(endpoint_url, region)))


def get_client(settings: Settings | None = None):
    """Low-level client (table administration)."""
    return boto3.client("dynamodb", **_kwargs(settings or get_settings()))


def get_table(table: Table, settings: Settings | None = None):
    """The boto3 ``Table`` resource for a table from :mod:`schema`."""
    settings = settings or get_settings()
    cfg = settings.dynamodb
    return _resource(cfg.endpoint_url, cfg.region).Table(physical_name(table, cfg.table_prefix))


def reset_cache() -> None:
    """Drop cached handles (tests that switch endpoints or mock AWS)."""
    _session_args.cache_clear()
    _resource.cache_clear()
