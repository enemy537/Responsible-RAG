"""JobQueue adapters: an in-process worker thread (local) and SQS (AWS)."""

from __future__ import annotations

import json
import logging
import queue
import threading
import time
from collections.abc import Callable
from typing import Any

from responsible_rag.config import Settings

logger = logging.getLogger(__name__)

MAX_ATTEMPTS = 3
POLL_SECONDS = 5.0


class JobPending(Exception):
    """The job is waiting on an external process (transcription); retry later."""


Handler = Callable[..., None]


class LocalJobQueue:
    """One daemon thread consuming jobs in order. Lost on restart (local dev only)."""

    def __init__(self, settings: Settings | None = None, *, handler: Handler | None = None,
                 poll_seconds: float = POLL_SECONDS) -> None:
        self._handler = handler
        self._poll = poll_seconds
        self._jobs: queue.Queue[tuple[dict[str, Any], int]] = queue.Queue()
        self._thread: threading.Thread | None = None
        self._lock = threading.Lock()

    def enqueue(self, job: dict[str, Any]) -> None:
        self._put(job, 1)
        self._ensure_thread()

    def join(self) -> None:
        """Block until every queued job (including delayed retries) is done. For tests."""
        self._jobs.join()

    def _put(self, job: dict[str, Any], attempt: int) -> None:
        self._jobs.put((job, attempt))

    def _ensure_thread(self) -> None:
        with self._lock:
            if self._thread is None or not self._thread.is_alive():
                self._thread = threading.Thread(target=self._run, name="ingest-worker", daemon=True)
                self._thread.start()

    def _run(self) -> None:
        handler = self._handler
        if handler is None:
            from responsible_rag.ingest.worker import process_job as handler  # lazy: heavy imports
        while True:
            job, attempt = self._jobs.get()
            try:
                handler(job, final_attempt=attempt >= MAX_ATTEMPTS)
            except JobPending:
                time.sleep(self._poll)  # single worker: waiting here is fine for local dev
                self._put(job, attempt)
            except Exception:
                logger.exception("Ingest job failed (attempt %d): %s", attempt, job)
                if attempt < MAX_ATTEMPTS:
                    self._put(job, attempt + 1)
            finally:
                self._jobs.task_done()


class SqsJobQueue:
    def __init__(self, settings: Settings) -> None:
        import boto3

        self._url = settings.queue.queue_url
        self._sqs = boto3.client("sqs", region_name=settings.queue.aws_region)

    def enqueue(self, job: dict[str, Any]) -> None:
        self._sqs.send_message(QueueUrl=self._url, MessageBody=json.dumps(job))
