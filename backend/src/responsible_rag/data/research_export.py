"""Research export: conversations of users with ``research_data_consent``, no emails.

Sources are the S3 archive (``conversations/<user_id>/<conversation_id>.json``,
AWS) or the DynamoDB tables (local). Consent is read from the ``users`` table at
export time, so a withdrawal takes effect on the next export. Output records are
JSON-serialisable and keyed by the pseudonymous ``user_id`` only.
"""

import json
from collections.abc import Iterable, Iterator

from responsible_rag.data import _ddb, schema
from responsible_rag.data.client import get_table

_PROFILE_FIELDS = (
    "age_range", "gender_identity", "pronouns", "primary_language", "disability",
    "immigration_status", "indigenous_identity", "education_level", "literacy_comfort_ai",
)


def consenting_users(users: Iterable[dict], *, with_profile: bool = False) -> dict[str, dict]:
    """``{user_id: {profile?}}`` for users who granted research consent."""
    out: dict[str, dict] = {}
    for user in users:
        if (user.get("consent") or {}).get("research_data_consent") is True:
            entry: dict = {}
            profile = user.get("profile") or {}
            if with_profile and profile.get("profile_mode") != "general":
                entry["profile"] = {k: profile.get(k) for k in _PROFILE_FIELDS if profile.get(k)}
            out[user["user_id"]] = entry
    return out


def _record(user_id: str, extra: dict, conversation: dict, messages: list[dict]) -> dict:
    return {
        "user_id": user_id,
        **extra,
        "conversation_id": conversation.get("conversation_id"),
        "created_at": conversation.get("created_at"),
        "messages": [
            {
                "message_id": m.get("message_id"),
                "role": m.get("role"),
                "content": m.get("content"),
                "created_at": m.get("created_at"),
                "citations": [c.get("source_id") for c in m.get("citations") or []],
                "trace": m.get("trace"),
            }
            for m in messages
        ],
    }


def from_dynamodb(consenting: dict[str, dict]) -> Iterator[dict]:
    conversations = get_table(schema.CONVERSATIONS)
    messages = get_table(schema.MESSAGES)
    for conversation in _ddb.scan_all(conversations):
        user_id = conversation["user_id"]
        if user_id not in consenting or _ddb.live(conversation) is None:
            continue
        rows = _ddb.query_all(
            messages,
            KeyConditionExpression="conversation_id = :c",
            ExpressionAttributeValues={":c": conversation["conversation_id"]},
        )
        yield _record(user_id, consenting[user_id], conversation, rows)


def from_s3_archive(s3, bucket: str, consenting: dict[str, dict]) -> Iterator[dict]:
    for user_id, extra in consenting.items():
        paginator = s3.get_paginator("list_objects_v2")
        for page in paginator.paginate(Bucket=bucket, Prefix=f"conversations/{user_id}/"):
            for obj in page.get("Contents", []):
                body = json.loads(s3.get_object(Bucket=bucket, Key=obj["Key"])["Body"].read())
                yield _record(user_id, extra, body["conversation"], body["messages"])


def all_users() -> list[dict]:
    return _ddb.scan_all(get_table(schema.USERS))
