"""AWS secrets from SSM Parameter Store, read once per process (spec: no secrets in env/tfstate).

With ``APP_ENV=aws`` and ``SSM_PREFIX`` set (for example ``/responsible-rag``), the
parameters ``jwt_secret``, ``google_client_id``, ``google_client_secret``,
``admin_password`` and ``origin_verify`` are loaded and layered over
``settings.auth``. Locally nothing is read: environment variables stay in charge.
"""

import os
from functools import lru_cache

from responsible_rag.config import AuthSettings, get_settings

#: Terraform seeds parameters with this value until they are set out of band.
PLACEHOLDER = "CHANGE_ME"
_AUTH_PARAMS = ("jwt_secret", "google_client_id", "google_client_secret", "admin_password")


@lru_cache(maxsize=1)
def _load() -> dict[str, str]:
    settings = get_settings()
    prefix = os.environ.get("SSM_PREFIX", "").rstrip("/")
    if settings.app_env != "aws" or not prefix:
        return {}
    import boto3

    client = boto3.client("ssm", region_name=os.environ.get("AWS_REGION", settings.dynamodb.region))
    values: dict[str, str] = {}
    for page in client.get_paginator("get_parameters_by_path").paginate(
        Path=prefix, WithDecryption=True
    ):
        for parameter in page["Parameters"]:
            values[parameter["Name"].rsplit("/", 1)[-1]] = parameter["Value"]
    return values


def reset_cache() -> None:
    _load.cache_clear()


def auth_settings() -> AuthSettings:
    """``settings.auth`` with SSM values applied (AWS only; fails closed on a missing JWT secret)."""
    base = get_settings().auth
    if get_settings().app_env != "aws":
        return base
    secrets = _load()
    update = {
        name: secrets[name] for name in _AUTH_PARAMS if secrets.get(name, PLACEHOLDER) != PLACEHOLDER
    }
    merged = base.model_copy(update=update)
    if "jwt_secret" not in update:
        raise RuntimeError("AWS mode: SSM parameter jwt_secret is missing or still CHANGE_ME")
    return merged


def origin_verify_secret() -> str:
    """The value CloudFront sends in ``x-origin-verify`` ("" when unset)."""
    value = _load().get("origin_verify", "")
    return "" if value == PLACEHOLDER else value
