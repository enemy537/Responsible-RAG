"""Feedback table: message ratings and general feedback (``feedback_id`` = ULID)."""

from datetime import UTC, datetime

from responsible_rag.data import _ddb
from responsible_rag.data.ids import new_ulid


class FeedbackRepository:
    def __init__(self, table) -> None:
        self._table = table

    def add(self, doc: dict) -> str:
        """Store feedback; ``None`` fields are dropped (index keys must be strings)."""
        feedback_id = new_ulid()
        item = {
            "created_at": datetime.now(UTC).isoformat(),
            **doc,
            "feedback_id": feedback_id,
        }
        self._table.put_item(Item=_ddb.to_ddb(item))
        return feedback_id

    def list_recent(self, limit: int = 50, cursor: str | None = None) -> tuple[list[dict], str | None]:
        """One page of feedback, newest first.

        A Scan returns items in hash order, so this reads the whole table and
        sorts it; fine at research-study scale. The cursor is an offset token.
        """
        items = sorted(_ddb.scan_all(self._table), key=lambda i: i["feedback_id"], reverse=True)
        start = int(cursor) if cursor and cursor.isdigit() else 0
        page = items[start : start + limit]
        next_cursor = str(start + limit) if start + limit < len(items) else None
        return page, next_cursor

    def _delete_by_index(self, index: str, key: str, value: str) -> int:
        items = _ddb.query_all(
            self._table,
            IndexName=index,
            include_expired=True,
            KeyConditionExpression=f"{key} = :v",
            ExpressionAttributeValues={":v": value},
            ProjectionExpression="feedback_id",
        )
        return _ddb.batch_delete(self._table, [{"feedback_id": i["feedback_id"]} for i in items])

    def delete_for_conversation(self, conversation_id: str) -> int:
        return self._delete_by_index("conversation_id_index", "conversation_id", conversation_id)

    def delete_for_conversations(self, conversation_ids: list[str]) -> int:
        return sum(self.delete_for_conversation(cid) for cid in conversation_ids)

    def delete_for_user(self, user_id: str) -> int:
        return self._delete_by_index("user_id_index", "user_id", user_id)
