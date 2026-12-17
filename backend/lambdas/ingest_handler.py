"""SQS -> ingest worker Lambda (batch size 1, partial batch failures).

Two kinds of records arrive on the queue:
  - ingest jobs sent by the API: ``{"source_id": ..., "stage": "start"}``
  - S3 event notifications for ``transcripts/<handle>.json`` (Transcribe output), turned
    into ``{"source_id": ..., "stage": "transcript", "handle": ...}``.
"""

from __future__ import annotations

import json
import logging
from typing import Any
from urllib.parse import unquote_plus

from responsible_rag.adapters.queue import MAX_ATTEMPTS

logger = logging.getLogger()
logger.setLevel(logging.INFO)

_TRANSCRIPT_PREFIX = "transcripts/"


def jobs_from_body(body: dict[str, Any]) -> list[dict[str, Any]]:
    if "Records" not in body:
        return [body]
    jobs = []
    for rec in body["Records"]:
        key = unquote_plus(rec.get("s3", {}).get("object", {}).get("key", ""))
        if not key.startswith(_TRANSCRIPT_PREFIX) or not key.endswith(".json"):
            continue
        handle = key[len(_TRANSCRIPT_PREFIX) : -len(".json")]
        jobs.append({"source_id": handle.removeprefix("rrag-"), "stage": "transcript", "handle": handle})
    return jobs


def handler(event: dict[str, Any], context: Any = None) -> dict[str, Any]:
    from responsible_rag.ingest.worker import process_job  # lazy: keeps cold start off other paths

    failures = []
    for record in event.get("Records", []):
        try:
            attempt = int(record.get("attributes", {}).get("ApproximateReceiveCount", "1"))
            for job in jobs_from_body(json.loads(record["body"])):
                process_job(job, final_attempt=attempt >= MAX_ATTEMPTS)
        except Exception:
            logger.exception("Ingest record %s failed", record.get("messageId"))
            failures.append({"itemIdentifier": record["messageId"]})
    return {"batchItemFailures": failures}
