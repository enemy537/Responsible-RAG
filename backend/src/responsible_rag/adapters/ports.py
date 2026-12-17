"""Ports: the only seams between the application and its infrastructure.

Each port is a ``typing.Protocol`` with just what the spec needs (§4.1).
Local and AWS adapters implement them; ``adapters.factory`` picks one by config.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any, BinaryIO, Literal, Protocol, runtime_checkable

LLMRole = Literal["answer", "router", "memory"]
Message = dict[str, str]  # {"role": "system|user|assistant", "content": "..."}


class TranscriptionError(RuntimeError):
    """Raised by ``Transcriber.result`` when the transcription job failed."""


# ── value objects ────────────────────────────────────────────────────────────


@dataclass(frozen=True)
class VectorRecord:
    id: str
    vector: list[float]
    text: str
    metadata: dict[str, Any] = field(default_factory=dict)  # must include source_id


@dataclass(frozen=True)
class VectorHit:
    id: str
    score: float  # cosine similarity in [0, 1]
    text: str
    metadata: dict[str, Any] = field(default_factory=dict)


@dataclass(frozen=True)
class RerankResult:
    index: int  # position of the document in the input list
    score: float  # relevance in [0, 1]


@dataclass(frozen=True)
class UploadHandle:
    upload_id: str
    part_size: int


@dataclass(frozen=True)
class PresignedPart:
    number: int  # 1-based
    url: str


@dataclass(frozen=True)
class CompletedPart:
    number: int
    etag: str


# ── ports ────────────────────────────────────────────────────────────────────


@runtime_checkable
class LLM(Protocol):
    def complete(
        self,
        messages: list[Message],
        *,
        role: LLMRole = "answer",
        max_tokens: int | None = None,
        timeout: float | None = None,
    ) -> str:
        """Chat completion with the model configured for ``role``.

        Timeouts, retries and the fallback model are the adapter's job.
        Defaults for ``max_tokens`` / ``timeout`` come from config per role.
        """
        ...


@runtime_checkable
class Embedder(Protocol):
    @property
    def dimension(self) -> int: ...

    def embed_documents(self, texts: list[str]) -> list[list[float]]: ...

    def embed_query(self, text: str) -> list[float]: ...


@runtime_checkable
class VectorStore(Protocol):
    """``index`` is a logical name: ``"kb"`` or ``"profiles"``."""

    def search(
        self,
        index: str,
        vector: list[float],
        k: int,
        filter: dict[str, Any] | None = None,
    ) -> list[VectorHit]:
        """Top ``k`` hits, best first. ``filter`` is exact-match on metadata."""
        ...

    def upsert(self, index: str, records: list[VectorRecord]) -> None: ...

    def delete_by_source(self, index: str, source_id: str) -> None: ...


@runtime_checkable
class Reranker(Protocol):
    def rerank(self, query: str, docs: list[str], top_n: int) -> list[RerankResult]:
        """Best ``top_n`` documents, highest score first."""
        ...


@runtime_checkable
class BlobStore(Protocol):
    """Multipart upload for admin files; read and delete for ingestion."""

    def create_upload(self, key: str, content_type: str, size: int) -> UploadHandle: ...

    def presign_parts(
        self, key: str, upload_id: str, part_numbers: list[int]
    ) -> list[PresignedPart]: ...

    def complete_upload(
        self, key: str, upload_id: str, parts: list[CompletedPart]
    ) -> None: ...

    def abort_upload(self, key: str, upload_id: str) -> None: ...

    def open(self, key: str) -> BinaryIO:
        """Stream the stored object. The caller closes it."""
        ...

    def delete(self, key: str) -> None: ...


@runtime_checkable
class JobQueue(Protocol):
    def enqueue(self, job: dict[str, Any]) -> None: ...


@runtime_checkable
class Transcriber(Protocol):
    def start(self, blob_key: str) -> str:
        """Start a job for the audio/video object and return a job handle."""
        ...

    def result(self, handle: str) -> str | None:
        """Transcript text, or ``None`` while running. Raises ``TranscriptionError``."""
        ...


@runtime_checkable
class Mailer(Protocol):
    def send(self, to: str, subject: str, text: str, html: str | None = None) -> None: ...
