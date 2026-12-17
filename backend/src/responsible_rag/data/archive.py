"""S3 replica of conversations: one JSON snapshot per conversation.

Layout: ``conversations/<user_id>/<conversation_id>.json`` holds the conversation item
plus all its messages, oldest first. Every change rewrites the whole object, so the
operation is idempotent. This module needs only boto3 (it runs in the Archiver Lambda).
Items are copied as stored, so new attributes (for example ``trace``) travel along.
"""

from __future__ import annotations

import json
from decimal import Decimal
from typing import Any

from boto3.dynamodb.types import TypeDeserializer

_deserializer = TypeDeserializer()


def archive_key(user_id: str, conversation_id: str) -> str:
    return f"conversations/{user_id}/{conversation_id}.json"


def unmarshal(image: dict[str, Any]) -> dict[str, Any]:
    """Stream or low-level client image (``{"S": ...}`` values) to plain Python."""
    return {name: _deserializer.deserialize(value) for name, value in image.items()}


def _json_default(value: Any) -> Any:
    if isinstance(value, Decimal):
        return int(value) if value == value.to_integral_value() else float(value)
    if isinstance(value, (set, frozenset)):
        return sorted(value)
    raise TypeError(f"not JSON serializable: {type(value).__name__}")


def _query_all(dynamodb, **kwargs) -> list[dict]:
    items: list[dict] = []
    while True:
        page = dynamodb.query(**kwargs)
        items.extend(unmarshal(item) for item in page.get("Items", []))
        if "LastEvaluatedKey" not in page:
            return items
        kwargs["ExclusiveStartKey"] = page["LastEvaluatedKey"]


class ConversationArchiver:
    """Rebuilds or deletes the S3 object of a conversation from the live tables."""

    def __init__(self, *, s3, dynamodb, bucket: str, conversations_table: str, messages_table: str):
        self._s3 = s3
        self._dynamodb = dynamodb
        self._bucket = bucket
        self._conversations = conversations_table
        self._messages = messages_table

    def sync(self, user_id: str, conversation_id: str) -> str:
        """Write the current snapshot, or delete the object when the conversation is
        gone or ephemeral. Returns ``"put"`` or ``"deleted"``."""
        key = archive_key(user_id, conversation_id)
        response = self._dynamodb.get_item(
            TableName=self._conversations,
            Key={"user_id": {"S": user_id}, "conversation_id": {"S": conversation_id}},
            ConsistentRead=True,
        )
        raw = response.get("Item")
        conversation = unmarshal(raw) if raw else None
        if conversation is None or "ttl" in conversation:
            self.delete(user_id, conversation_id)
            return "deleted"

        messages = _query_all(
            self._dynamodb,
            TableName=self._messages,
            KeyConditionExpression="conversation_id = :cid",
            ExpressionAttributeValues={":cid": {"S": conversation_id}},
            ConsistentRead=True,
        )
        messages = [m for m in messages if "ttl" not in m]
        messages.sort(key=lambda m: m.get("sort_key", ""))
        body = json.dumps(
            {"conversation": conversation, "messages": messages},
            default=_json_default,
            ensure_ascii=False,
        )
        self._s3.put_object(
            Bucket=self._bucket,
            Key=key,
            Body=body.encode("utf-8"),
            ContentType="application/json",
        )
        return "put"

    def delete(self, user_id: str, conversation_id: str) -> None:
        self._s3.delete_object(Bucket=self._bucket, Key=archive_key(user_id, conversation_id))
