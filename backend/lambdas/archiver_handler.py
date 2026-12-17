"""DynamoDB stream -> S3 conversation replica (Archiver Lambda, partial batch failures).

Environment: ``ARCHIVE_BUCKET``, ``CONVERSATIONS_TABLE``, ``MESSAGES_TABLE``.

Records come from the conversations stream (keys ``user_id`` + ``conversation_id``) and,
optionally, the messages stream. A message record can only be routed when its image
carries ``user_id``; stored messages do not today, so those records are skipped (every
turn also updates the conversation item, which triggers the rebuild).
Every affected conversation is rebuilt once per batch from the live tables, so replays
and out-of-order delivery are harmless. Ephemeral items (with ``ttl``) are skipped.
"""

from __future__ import annotations

import logging
import os
from typing import Any

logger = logging.getLogger()
logger.setLevel(logging.INFO)

_archiver = None


def _get_archiver():
    global _archiver
    if _archiver is None:
        import boto3

        from responsible_rag.data.archive import ConversationArchiver

        _archiver = ConversationArchiver(
            s3=boto3.client("s3"),
            dynamodb=boto3.client("dynamodb"),
            bucket=os.environ["ARCHIVE_BUCKET"],
            conversations_table=os.environ["CONVERSATIONS_TABLE"],
            messages_table=os.environ["MESSAGES_TABLE"],
        )
    return _archiver


def _target(record: dict[str, Any]) -> tuple[str, str, str] | None:
    """``(user_id, conversation_id, action)`` for a stream record, or None to skip."""
    from responsible_rag.data.archive import unmarshal

    change = record.get("dynamodb", {})
    event = record.get("eventName")
    new_image = unmarshal(change.get("NewImage", {}))
    if event in ("INSERT", "MODIFY") and "ttl" in new_image:
        return None
    image = new_image if event != "REMOVE" else unmarshal(change.get("OldImage", {}))
    keys = unmarshal(change.get("Keys", {}))
    merged = {**image, **keys}
    user_id, conversation_id = merged.get("user_id"), merged.get("conversation_id")
    if not user_id or not conversation_id:
        return None
    is_conversation = "sort_key" not in keys
    if event == "REMOVE":
        # A removed message only changes the snapshot; a removed conversation deletes it.
        return user_id, conversation_id, "delete" if is_conversation else "sync"
    return user_id, conversation_id, "sync"


def handler(event: dict[str, Any], context: Any = None) -> dict[str, Any]:
    archiver = _get_archiver()
    # (user_id, conversation_id) -> [sequence numbers]; a later "delete" wins over "sync".
    work: dict[tuple[str, str], dict[str, Any]] = {}
    for record in event.get("Records", []):
        target = _target(record)
        if target is None:
            continue
        user_id, conversation_id, action = target
        entry = work.setdefault((user_id, conversation_id), {"action": action, "seqs": []})
        entry["seqs"].append(record["dynamodb"]["SequenceNumber"])
        if action == "delete":
            entry["action"] = "delete"

    failures: list[dict[str, str]] = []
    for (user_id, conversation_id), entry in work.items():
        try:
            if entry["action"] == "delete":
                archiver.delete(user_id, conversation_id)
            else:
                archiver.sync(user_id, conversation_id)
        except Exception:
            logger.exception("archive failed for %s/%s", user_id, conversation_id)
            failures.extend({"itemIdentifier": seq} for seq in entry["seqs"])
    return {"batchItemFailures": failures}
