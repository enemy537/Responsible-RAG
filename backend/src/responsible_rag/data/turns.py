"""Read access to turn traces: assistant messages that carry a ``trace`` map.

``messages`` is keyed by conversation, so listing turns across users is a Scan
(filtered server-side to traced items, the rest in Python). That is fine at
research-study scale and costs nothing while idle.
"""

from responsible_rag.data import _ddb


class TurnRepository:
    def __init__(self, table) -> None:
        self._table = table

    def scan_traced(self) -> list[dict]:
        """Every live assistant message with a trace, newest first."""
        items = _ddb.scan_all(self._table, FilterExpression="attribute_exists(#t)",
                              ExpressionAttributeNames={"#t": "trace"})
        live = [item for item in items if _ddb.live(item) is not None]
        live.sort(key=lambda item: item.get("sort_key", ""), reverse=True)
        return live

    def get_traced(self, message_id: str) -> dict | None:
        items = _ddb.scan_all(
            self._table,
            FilterExpression="message_id = :m AND attribute_exists(#t)",
            ExpressionAttributeNames={"#t": "trace"},
            ExpressionAttributeValues={":m": message_id},
        )
        return next((item for item in items if _ddb.live(item) is not None), None)
