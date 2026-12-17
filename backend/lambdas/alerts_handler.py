"""Alerts Lambda: SNS (AWS Budgets, CloudWatch alarms) and the ingest DLQ -> ``alerts`` table.

Environment: ``APP_ENV=aws`` and ``DYNAMODB__TABLE_PREFIX`` (same as the API).
"""

from typing import Any

from responsible_rag.data import schema
from responsible_rag.data.alert_events import alerts_from_event
from responsible_rag.data.alerts import AlertRepository
from responsible_rag.data.client import get_table


def handler(event: dict[str, Any], context: Any = None) -> dict[str, int]:
    repository = AlertRepository(get_table(schema.ALERTS))  # data layer only: no FastAPI import
    alerts = alerts_from_event(event)
    for alert in alerts:
        repository.create(**alert)
    return {"written": len(alerts)}
