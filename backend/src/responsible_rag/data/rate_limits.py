"""Rate-limits table: per-user turn counters, one item per ``user_id#window``."""

from responsible_rag.data import _ddb


class RateLimitRepository:
    def __init__(self, table) -> None:
        self._table = table

    def hit(self, user_id: str, window: str, window_seconds: int) -> int:
        """Count one request in *window* (e.g. ``"hour:2026-12-16T14"``); returns the new count.

        The item expires (``ttl``) when the window ends, so no cleanup is needed.
        """
        response = self._table.update_item(
            Key={"limit_key": f"{user_id}#{window}"},
            UpdateExpression="ADD #count :one SET #ttl = if_not_exists(#ttl, :ttl)",
            ExpressionAttributeNames={"#count": "count", "#ttl": "ttl"},
            ExpressionAttributeValues={":one": 1, ":ttl": _ddb.now_epoch() + window_seconds},
            ReturnValues="UPDATED_NEW",
        )
        return int(response["Attributes"]["count"])
