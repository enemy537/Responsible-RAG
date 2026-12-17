"""Transcriber adapters: whisper.cpp server (local) and Amazon Transcribe (AWS).

Both expose ``delete(handle)`` so the worker can drop the transcript once it is chunked.
"""

from __future__ import annotations

import contextlib
import json
import logging

import httpx

from responsible_rag.adapters.ports import TranscriptionError
from responsible_rag.config import Settings

logger = logging.getLogger(__name__)

TRANSCRIPT_PREFIX = "transcripts/"


def handle_for(blob_key: str) -> str:
    """Job handle for ``uploads/<source_id>/<file>``; also the Transcribe job name."""
    return "rrag-" + (blob_key.split("/")[1] if "/" in blob_key else blob_key)


class WhisperCppTranscriber:
    """Synchronous: ``start`` posts the file to ``/inference`` and keeps the text for ``result``.

    The server must run with ``--convert`` so video containers are decoded by ffmpeg.
    """

    def __init__(self, settings: Settings, *, client: httpx.Client | None = None) -> None:
        self._url = settings.transcribe.base_url.rstrip("/") + "/inference"
        self._client = client or httpx.Client(timeout=httpx.Timeout(3600.0, connect=10.0))
        self._results: dict[str, str | Exception] = {}

    def start(self, blob_key: str) -> str:
        from responsible_rag.adapters.factory import get_blob_store

        handle = handle_for(blob_key)
        try:
            with get_blob_store().open(blob_key) as stream:
                resp = self._client.post(
                    self._url,
                    files={"file": (blob_key.rsplit("/", 1)[-1], stream)},
                    data={"response_format": "json", "temperature": "0.0"},
                )
            resp.raise_for_status()
            self._results[handle] = str(resp.json().get("text", "")).strip()
        except Exception as exc:  # reported through result(), like a failed remote job
            logger.warning("whisper.cpp failed for %s: %s", blob_key, exc)
            self._results[handle] = exc
        return handle

    def result(self, handle: str) -> str | None:
        outcome = self._results.get(handle)
        if outcome is None:
            raise TranscriptionError(f"Unknown transcription job {handle}")
        if isinstance(outcome, Exception):
            raise TranscriptionError(str(outcome)) from outcome
        return outcome

    def delete(self, handle: str) -> None:
        self._results.pop(handle, None)


class AwsTranscriber:
    """Amazon Transcribe async job on the uploaded object; output JSON goes to ``transcripts/``."""

    def __init__(self, settings: Settings) -> None:
        import boto3

        self._bucket = settings.blob.bucket
        region = settings.transcribe.aws_region
        self._transcribe = boto3.client("transcribe", region_name=region)
        self._s3 = boto3.client("s3", region_name=settings.blob.aws_region)

    def start(self, blob_key: str) -> str:
        # The handle doubles as the job name and the transcript file stem, so the
        # transcript S3 event can be mapped back to a source without extra state.
        handle = handle_for(blob_key)
        with contextlib.suppress(self._transcribe.exceptions.ConflictException):  # redelivery: job exists
            self._transcribe.start_transcription_job(
                TranscriptionJobName=handle,
                Media={"MediaFileUri": f"s3://{self._bucket}/{blob_key}"},
                IdentifyLanguage=True,
                OutputBucketName=self._bucket,
                OutputKey=f"{TRANSCRIPT_PREFIX}{handle}.json",
            )
        return handle

    def result(self, handle: str) -> str | None:
        job = self._transcribe.get_transcription_job(TranscriptionJobName=handle)["TranscriptionJob"]
        status = job["TranscriptionJobStatus"]
        if status == "FAILED":
            raise TranscriptionError(job.get("FailureReason", "Transcription failed"))
        if status != "COMPLETED":
            return None
        body = self._s3.get_object(Bucket=self._bucket, Key=f"{TRANSCRIPT_PREFIX}{handle}.json")["Body"]
        data = json.loads(body.read())
        return " ".join(t.get("transcript", "") for t in data["results"]["transcripts"]).strip()

    def delete(self, handle: str) -> None:
        self._s3.delete_object(Bucket=self._bucket, Key=f"{TRANSCRIPT_PREFIX}{handle}.json")
        try:
            self._transcribe.delete_transcription_job(TranscriptionJobName=handle)
        except Exception:  # job may already be gone
            logger.debug("Transcribe job %s not deleted", handle)
