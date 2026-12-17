"""Turn AWS events into alert records (budget and CloudWatch alarms via SNS, DLQ messages)."""

import json
from typing import Any


def _sns_alert(message: str, subject: str | None) -> dict:
    try:
        body = json.loads(message)
    except ValueError:
        body = None
    if isinstance(body, dict) and "AlarmName" in body:  # CloudWatch alarm
        name = body["AlarmName"]
        return {
            "type": "alarm",
            "severity": "critical" if body.get("NewStateValue") == "ALARM" else "info",
            "title": f"Alarm {body.get('NewStateValue', '')}: {name}".strip(),
            "message": str(body.get("NewStateReason") or message)[:1000],
        }
    text = (subject or "") + " " + message
    kind = "budget" if "budget" in text.lower() else "notification"
    return {
        "type": kind,
        "severity": "warning",
        "title": (subject or ("AWS Budgets alert" if kind == "budget" else "AWS notification"))[:200],
        "message": message[:1000],
    }


def alerts_from_event(event: dict[str, Any]) -> list[dict]:
    """``AlertRepository.create`` keyword dicts for an SNS or SQS (dead-letter queue) event."""
    alerts: list[dict] = []
    for record in event.get("Records", []):
        if record.get("EventSource") == "aws:sns":
            sns = record["Sns"]
            alerts.append(_sns_alert(sns.get("Message", ""), sns.get("Subject")))
        elif record.get("eventSource") == "aws:sqs":
            alerts.append(
                {
                    "type": "dlq",
                    "severity": "critical",
                    "title": "Message in dead-letter queue",
                    "message": f"Queue {record.get('eventSourceARN', '').rsplit(':', 1)[-1]}: "
                    f"{str(record.get('body', ''))[:800]}",
                }
            )
    return alerts
