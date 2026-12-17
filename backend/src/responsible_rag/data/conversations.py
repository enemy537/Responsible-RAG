"""Conversations and messages.

``conversations``: PK ``user_id``, SK ``conversation_id`` (ULID), newest-first
listing through the ``updated_at_index`` LSI. ``messages``: PK ``conversation_id``,
SK ``sort_key`` = ``created_at#message_id``. Both carry an optional ``ttl``
(epoch seconds): users without chat-history consent get one, so DynamoDB removes
their conversations an hour later instead of an in-process store.
"""

from datetime import UTC, datetime

from responsible_rag.data import _ddb
from responsible_rag.data.ids import new_ulid
from responsible_rag.errors import NotFoundError


def _now() -> str:
    return datetime.now(UTC).isoformat()


class ConversationRepository:
    """Conversation items, always scoped to their owning user."""

    def __init__(self, table) -> None:
        self._table = table

    def _user_query(self, user_id: str) -> dict:
        return {
            "KeyConditionExpression": "user_id = :uid",
            "ExpressionAttributeValues": {":uid": user_id},
        }

    def list_for_user(
        self, user_id: str, *, limit: int = 20, cursor: str | None = None
    ) -> tuple[list[dict], str | None]:
        """One page of the user's conversations, most recently updated first."""
        return _ddb.query_page(
            self._table,
            limit=limit,
            cursor=cursor,
            partition=("user_id", user_id),
            IndexName="updated_at_index",
            ScanIndexForward=False,
            **self._user_query(user_id),
        )

    def count_for_user(self, user_id: str) -> int:
        return _ddb.count_query(self._table, **self._user_query(user_id))

    def get_owned(self, conversation_id: str, user_id: str) -> dict | None:
        if not conversation_id or not user_id:
            return None
        return _ddb.live(
            _ddb.get_item(self._table, {"user_id": user_id, "conversation_id": conversation_id})
        )

    def require_owned(self, conversation_id: str, user_id: str) -> dict:
        conversation = self.get_owned(conversation_id, user_id)
        if conversation is None:
            raise NotFoundError("Conversation not found")
        return conversation

    def create(self, doc: dict, *, ttl_seconds: int | None = None) -> dict:
        """Store a new conversation; ``ttl_seconds`` makes it expire (no consent)."""
        item = {**doc, "conversation_id": new_ulid()}
        if ttl_seconds is not None:
            item["ttl"] = _ddb.now_epoch() + ttl_seconds
        self._table.put_item(Item=_ddb.to_ddb(item))
        return item

    def rename(self, conversation_id: str, user_id: str, title: str) -> dict:
        if self.get_owned(conversation_id, user_id) is None:
            raise NotFoundError("Conversation not found")
        updated = _ddb.update_item(
            self._table,
            {"user_id": user_id, "conversation_id": conversation_id},
            {"title": title, "updated_at": _now()},
        )
        if updated is None:
            raise NotFoundError("Conversation not found")
        return updated

    def delete(self, conversation_id: str, user_id: str) -> bool:
        if not conversation_id or not user_id:
            return False
        deleted = self._table.delete_item(
            Key={"user_id": user_id, "conversation_id": conversation_id}, ReturnValues="ALL_OLD"
        )
        return "Attributes" in deleted

    def record_turn(
        self, user_id: str, conversation_id: str, *, memory: dict, last_message: str
    ) -> None:
        """Persist memory, preview text and the message-count bump for one turn."""
        now = _now()
        _ddb.update_item(
            self._table,
            {"user_id": user_id, "conversation_id": conversation_id},
            {
                "memory": memory,
                "last_message": last_message,
                "last_message_at": now,
                "updated_at": now,
            },
            add={"message_count": 2},
        )

    def last_for_user(self, user_id: str) -> dict | None:
        items, _ = self.list_for_user(user_id, limit=1)
        return items[0] if items else None

    def ids_for_user(self, user_id: str, *, include_expired: bool = False) -> list[str]:
        items = _ddb.query_all(
            self._table,
            include_expired=include_expired,
            ProjectionExpression="conversation_id",
            **self._user_query(user_id),
        )
        return [item["conversation_id"] for item in items]

    def sum_message_count_for_user(self, user_id: str) -> int:
        items = _ddb.query_all(
            self._table, ProjectionExpression="message_count", **self._user_query(user_id)
        )
        return sum(item.get("message_count", 0) for item in items)

    def delete_for_user(self, user_id: str) -> int:
        """Batch-delete every conversation of a user (ttl-expired ones included)."""
        keys = [
            {"user_id": user_id, "conversation_id": conversation_id}
            for conversation_id in self.ids_for_user(user_id, include_expired=True)
        ]
        return _ddb.batch_delete(self._table, keys)

    def count_all(self) -> int:
        return _ddb.count_scan(self._table)

    def activity_by_user(self) -> dict[str, dict[str, int]]:
        """``{user_id: {conversation_count, message_count}}`` from one projected Scan."""
        totals: dict[str, dict[str, int]] = {}
        for item in _ddb.scan_all(self._table, ProjectionExpression="user_id, message_count"):
            entry = totals.setdefault(item["user_id"], {"conversation_count": 0, "message_count": 0})
            entry["conversation_count"] += 1
            entry["message_count"] += item.get("message_count", 0)
        return totals


class MessageRepository:
    """Messages belonging to conversations."""

    def __init__(self, table) -> None:
        self._table = table

    @staticmethod
    def _conversation_query(conversation_id: str) -> dict:
        return {
            "KeyConditionExpression": "conversation_id = :cid",
            "ExpressionAttributeValues": {":cid": conversation_id},
        }

    def list_for_conversation(
        self, conversation_id: str, *, limit: int = 50, cursor: str | None = None
    ) -> tuple[list[dict], str | None]:
        """One page of messages, oldest first."""
        return _ddb.query_page(
            self._table,
            limit=limit,
            cursor=cursor,
            partition=("conversation_id", conversation_id),
            **self._conversation_query(conversation_id),
        )

    def recent_for_conversation(self, conversation_id: str, limit: int = 8) -> list[dict]:
        """Return the *limit* most recent messages, oldest first."""
        items, _ = _ddb.query_page(
            self._table,
            limit=limit,
            cursor=None,
            partition=("conversation_id", conversation_id),
            ScanIndexForward=False,
            **self._conversation_query(conversation_id),
        )
        return list(reversed(items))

    def count_for_conversation(self, conversation_id: str) -> int:
        return _ddb.count_query(self._table, **self._conversation_query(conversation_id))

    def add(self, doc: dict, *, ttl_seconds: int | None = None) -> str:
        """Insert a message and return its generated id."""
        message_id = new_ulid()
        created_at = doc.get("created_at") or _now()
        item = {
            **doc,
            "message_id": message_id,
            "created_at": created_at,
            "sort_key": f"{created_at}#{message_id}",
        }
        if ttl_seconds is not None:
            item["ttl"] = _ddb.now_epoch() + ttl_seconds
        self._table.put_item(Item=_ddb.to_ddb(item))
        return message_id

    def delete_for_conversation(self, conversation_id: str) -> int:
        items = _ddb.query_all(
            self._table,
            include_expired=True,
            ProjectionExpression="sort_key",
            **self._conversation_query(conversation_id),
        )
        keys = [
            {"conversation_id": conversation_id, "sort_key": item["sort_key"]} for item in items
        ]
        return _ddb.batch_delete(self._table, keys)

    def delete_for_conversations(self, conversation_ids: list[str]) -> int:
        return sum(self.delete_for_conversation(cid) for cid in conversation_ids)

    def last_for_conversation(self, conversation_id: str) -> dict | None:
        items = self.recent_for_conversation(conversation_id, limit=1)
        return items[0] if items else None

    def count_all(self) -> int:
        return _ddb.count_scan(self._table)
