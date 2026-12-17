"""Alerts table: written by ingest failures and DLQ/budget alarms, read by admins."""

from datetime import UTC, datetime

from responsible_rag.data import _ddb
from responsible_rag.data.ids import new_ulid
from responsible_rag.errors import NotFoundError


class AlertRepository:
    """System alerts. ``resolved`` is the string ``"true"`` or ``"false"`` (API shape)."""

    def __init__(self, table) -> None:
        self._table = table

    def create(self, *, type: str, title: str, message: str, severity: str = "warning") -> dict:
        item = {
            "alert_id": new_ulid(),
            "type": type,
            "severity": severity,
            "title": title,
            "message": message,
            "timestamp": datetime.now(UTC).isoformat(),
            "resolved": "false",
        }
        self._table.put_item(Item=item)
        return item

    def list_recent(self, limit: int = 100) -> list[dict]:
        items = _ddb.scan_all(self._table)
        items.sort(key=lambda alert: alert.get("timestamp", ""), reverse=True)
        return items[:limit]

    def resolve(self, alert_id: str) -> None:
        if not alert_id or _ddb.update_item(self._table, {"alert_id": alert_id}, {"resolved": "true"}) is None:
            raise NotFoundError("Alert not found")

    def count_unresolved(self) -> int:
        return _ddb.count_scan(
            self._table,
            FilterExpression="resolved = :no",
            ExpressionAttributeValues={":no": "false"},
        )
