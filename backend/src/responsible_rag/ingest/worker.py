"""Ingestion worker: one idempotent entry point for the local thread and the SQS Lambda.

Jobs are small dicts, all keyed by ``source_id``:

    {"source_id": ..., "stage": "start"}                          file or URL, first pass
    {"source_id": ..., "stage": "transcript", "handle": ...}      transcription finished (or polled)

Status moves ``uploading -> processing -> (transcribing) -> indexed | error``. The raw file
and the transcript are deleted after success *and* after a permanent failure; the catalogue
keeps only the reference (filename, url, sha256, size, type).
"""

from __future__ import annotations

import asyncio
import hashlib
import logging
import re
import tempfile
import uuid
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

from responsible_rag.adapters.ports import Embedder, TranscriptionError, VectorRecord
from responsible_rag.adapters.queue import JobPending
from responsible_rag.adapters.transcribe import handle_for
from responsible_rag.data.sources import vector_index
from responsible_rag.data.users import refresh_profile_prompts
from responsible_rag.ingest.catalog import SourceCatalog

logger = logging.getLogger(__name__)

_TERMINAL = {"indexed", "error"}
_EMBED_BATCH = 64
_NS = uuid.UUID("6f1d3c52-6f0e-4d57-9b1e-0c8a52b1d001")
_CITATION_FIELDS = (
    "title", "source_type", "authors", "publication_date", "publisher", "url", "doi", "language",
)


class IngestError(Exception):
    """A permanent failure: retrying cannot help. The message is shown to the admin."""


def blob_key(source_id: str, filename: str) -> str:
    safe = re.sub(r"[^A-Za-z0-9._-]+", "_", Path(filename).name) or "file"
    return f"uploads/{source_id}/{safe}"


def sha256_of(stream, chunk: int = 1024 * 1024) -> tuple[str, int]:
    digest, size = hashlib.sha256(), 0
    while data := stream.read(chunk):
        digest.update(data)
        size += len(data)
    return digest.hexdigest(), size


class IngestWorker:
    def __init__(
        self,
        catalog: SourceCatalog,
        blob,
        transcriber,
        embedder: Embedder,
        vectors,
        chunker=None,
        loaders=None,
        queue=None,
        poll_transcripts: bool = False,
    ) -> None:
        self.queue, self.poll_transcripts = queue, poll_transcripts
        self.catalog, self.blob, self.transcriber = catalog, blob, transcriber
        self.embedder, self.vectors = embedder, vectors
        self._chunker, self._loaders = chunker, loaders

    # ── entry point ──────────────────────────────────────────────────────────

    def process(self, job: dict[str, Any], *, final_attempt: bool = True) -> None:
        """Run one job. Transient errors propagate unless ``final_attempt``; ``JobPending`` always."""
        source_id = job["source_id"]
        row = self.catalog.get(source_id)
        if row is None:
            logger.warning("Ingest job for unknown source %s dropped", source_id)
            return
        if row.get("status") in _TERMINAL:
            return  # idempotent: a redelivered message after completion is a no-op
        try:
            if job.get("stage") == "transcript":
                self._finish_transcript(row, job["handle"])
            else:
                self._start(row)
        except JobPending:
            raise
        except IngestError as exc:
            self._fail(row, str(exc))
        except Exception as exc:
            if not final_attempt:
                raise
            logger.exception("Ingest failed for %s", source_id)
            self._fail(row, f"Unexpected error: {exc}")

    # ── stages ───────────────────────────────────────────────────────────────

    def _start(self, row: dict) -> None:
        source_id = row["source_id"]
        self.catalog.set_status(source_id, "processing")
        if row.get("source_type") == "webpage":
            docs = self._load("webpage", row["url"])
            self._index(row, docs)
            return

        key = blob_key(source_id, row["original_filename"])
        self._verify(row, key)
        if row["source_type"] in ("audio", "video"):
            handle = self.transcriber.start(key)
            self.catalog.set_status(source_id, "transcribing")
            try:
                self._finish_transcript(row, handle)
            except JobPending:
                # AWS: the transcript S3 event enqueues stage 2. Local: poll through the queue.
                if self.poll_transcripts:
                    self.queue.enqueue({"source_id": source_id, "stage": "transcript", "handle": handle})
            return
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / Path(key).name
            with self.blob.open(key) as src, path.open("wb") as dst:
                while data := src.read(1024 * 1024):
                    dst.write(data)
            docs = self._load_file(path)
        self._index(row, docs)

    def _finish_transcript(self, row: dict, handle: str) -> None:
        try:
            text = self.transcriber.result(handle)
        except TranscriptionError as exc:
            raise IngestError(f"Transcription failed: {exc}") from exc
        if text is None:
            raise JobPending(handle)
        self.catalog.set_status(row["source_id"], "processing")
        from langchain_core.documents import Document

        docs = (
            [Document(page_content=text, metadata={"source": row.get("original_filename", ""), "type": row["source_type"]})]
            if text.strip()
            else []
        )
        self._index(row, docs, transcript_handle=handle)

    def _verify(self, row: dict, key: str) -> None:
        try:
            with self.blob.open(key) as stream:
                digest, size = sha256_of(stream)
        except (FileNotFoundError, KeyError, OSError) as exc:
            raise IngestError("The uploaded file is missing") from exc
        except Exception as exc:  # botocore NoSuchKey and friends
            if type(exc).__name__ in {"NoSuchKey", "ClientError"}:
                raise IngestError("The uploaded file is missing") from exc
            raise
        if digest != row["sha256"]:
            raise IngestError("The uploaded file does not match its SHA-256 (corrupt upload)")
        existing = self.catalog.find_by_sha256(digest)
        if existing and existing["source_id"] != row["source_id"]:
            raise IngestError(f"Duplicate of an existing source: {existing['source_id']}")
        self.catalog.set_reference(row["source_id"], size_bytes=size)

    def _load(self, source_type: str, target: str):
        from responsible_rag.ingest.loaders import LoaderRegistry

        loader = (self._loaders or LoaderRegistry()).for_source_type(source_type)
        docs = asyncio.run(loader.load(target)) if loader else None
        if not docs:
            raise IngestError("The source produced no text")
        return docs

    def _load_file(self, path: Path):
        from responsible_rag.ingest.loaders import LoaderRegistry

        loader = (self._loaders or LoaderRegistry()).for_file(path.name)
        if loader is None:
            raise IngestError(f"Unsupported file type: {path.suffix}")
        docs = asyncio.run(loader.load(path))
        if not docs:
            raise IngestError("The source produced no text")
        return docs

    def _index(self, row: dict, docs, *, transcript_handle: str | None = None) -> None:
        source_id = row["source_id"]
        if not docs:
            raise IngestError("The source produced no text")
        chunks = [c for c in self._chunk(docs) if c.page_content.strip()]
        if not chunks:
            raise IngestError("The source produced no text")
        index = vector_index(row.get("kb"))
        citation = {k: row[k] for k in _CITATION_FIELDS if row.get(k)}
        texts = [c.page_content for c in chunks]
        vectors: list[list[float]] = []
        for i in range(0, len(texts), _EMBED_BATCH):
            vectors.extend(self.embedder.embed_documents(texts[i : i + _EMBED_BATCH]))
        records = [
            VectorRecord(
                id=str(uuid.uuid5(_NS, f"{source_id}:{i}")),
                vector=vec,
                text=text,
                metadata={**citation, "source_id": source_id, "chunk_index": i},
            )
            for i, (text, vec) in enumerate(zip(texts, vectors, strict=True))
        ]
        self.vectors.delete_by_source(index, source_id)  # re-runs replace, never duplicate
        self.vectors.upsert(index, records)
        self.catalog.set_reference(source_id, ingested_at=datetime.now(UTC).isoformat())
        self.catalog.set_status(source_id, "indexed", chunk_count=len(records))
        self._cleanup(row, transcript_handle)
        logger.info("Indexed source %s (%d chunks)", source_id, len(records))
        if index == "profiles":
            refresh_profile_prompts()

    def _chunk(self, docs):
        if self._chunker is None:
            from responsible_rag.config import get_settings
            from responsible_rag.ingest.chunker import Chunker

            cfg = get_settings()
            self._chunker = Chunker(cfg.fallback_chunk_size, cfg.chunk_overlap)
        return self._chunker.chunk(docs)

    # ── cleanup ──────────────────────────────────────────────────────────────

    def _fail(self, row: dict, message: str) -> None:
        self.catalog.set_status(row["source_id"], "error", error_message=message[:500])
        self._cleanup(row, handle_for(blob_key(row["source_id"], row.get("original_filename", "x"))))

    def _cleanup(self, row: dict, transcript_handle: str | None) -> None:
        if row.get("original_filename"):
            try:
                self.blob.delete(blob_key(row["source_id"], row["original_filename"]))
            except Exception:
                logger.warning("Could not delete raw file of %s", row["source_id"], exc_info=True)
        delete = getattr(self.transcriber, "delete", None)
        if transcript_handle and delete:
            try:
                delete(transcript_handle)
            except Exception:
                logger.warning("Could not delete transcript of %s", row["source_id"], exc_info=True)


def build_worker() -> IngestWorker:
    from responsible_rag.adapters.factory import (
        get_blob_store,
        get_embedder,
        get_job_queue,
        get_transcriber,
        get_vector_store,
    )
    from responsible_rag.config import get_settings
    from responsible_rag.ingest.catalog import get_catalog

    return IngestWorker(
        get_catalog(), get_blob_store(), get_transcriber(), get_embedder(), get_vector_store(),
        queue=get_job_queue(),
        poll_transcripts=get_settings().transcribe.provider != "aws",
    )


def process_job(job: dict[str, Any], *, final_attempt: bool = True) -> None:
    build_worker().process(job, final_attempt=final_attempt)
