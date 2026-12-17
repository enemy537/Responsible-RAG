"""Sources table: the knowledge-base catalogue (RAG and profiles KBs).

One item per source holds its metadata, processing status and a *reference* to
the original (filename, URL, SHA-256, size, content type). The raw file is not
stored. Vectors carry only ``source_id`` and chunk text.
"""

from datetime import UTC, datetime
from typing import Literal, Protocol
from uuid import uuid4

from responsible_rag.data import _ddb

SourceStatus = Literal["uploading", "processing", "transcribing", "indexed", "error"]

# Two knowledge bases share this catalogue: "rag" answers chat questions,
# "profiles" grounds profile generation. Each maps to its own vector index.
KnowledgeBase = Literal["rag", "profiles"]


def normalize_kb(value: str | None) -> KnowledgeBase:
    """Catalogue value for a source; older rows written ``"kb"`` for the chat KB."""
    return "profiles" if value == "profiles" else "rag"


def vector_index(kb: str | None) -> str:
    """Vector index (``"kb"`` or ``"profiles"``) that holds a knowledge base's chunks."""
    return "profiles" if normalize_kb(kb) == "profiles" else "kb"

# Attributes describing where a source came from (``set_reference``).
REFERENCE_FIELDS = (
    "original_filename",
    "url",
    "sha256",
    "size_bytes",
    "content_type",
    "ingested_at",
)


def _now() -> str:
    return datetime.now(UTC).isoformat()


class SourceCatalog(Protocol):
    """What the ingestion pipeline needs from the catalogue."""

    def create(self, meta: dict) -> dict:
        """Store a new source (``source_id`` generated when absent); returns the item."""

    def get(self, source_id: str) -> dict | None: ...

    def set_status(
        self,
        source_id: str,
        status: SourceStatus,
        *,
        error_message: str = "",
        chunk_count: int | None = None,
    ) -> None: ...

    def set_reference(self, source_id: str, **reference) -> None:
        """Record the original's reference; keys from ``REFERENCE_FIELDS``, ``None`` skipped."""


class SourceRepository:
    """DynamoDB implementation of :class:`SourceCatalog`, plus admin CRUD."""

    def __init__(self, table) -> None:
        self._table = table

    def create(self, meta: dict) -> dict:
        now = _now()
        item = {
            "kb": "rag",
            "status": "processing",
            "chunk_count": 0,
            "created_at": now,
            "updated_at": now,
            **meta,
        }
        item["source_id"] = item.get("source_id") or str(uuid4())
        self._table.put_item(Item=_ddb.to_ddb(item))
        return item

    def get(self, source_id: str) -> dict | None:
        if not source_id:
            return None
        return _ddb.get_item(self._table, {"source_id": source_id})

    def list_all(self, kb: str | None = None) -> list[dict]:
        """Every source (a Scan: the catalogue is small). ``kb`` filters ``rag``/``profiles``."""
        items = _ddb.scan_all(self._table)
        if kb:
            items = [item for item in items if normalize_kb(item.get("kb")) == normalize_kb(kb)]
        return items

    def update(self, source_id: str, fields: dict) -> dict | None:
        """Set metadata fields; ``None`` if the source does not exist."""
        return _ddb.update_item(
            self._table, {"source_id": source_id}, {**fields, "updated_at": _now()}
        )

    def set_status(
        self,
        source_id: str,
        status: SourceStatus,
        *,
        error_message: str = "",
        chunk_count: int | None = None,
    ) -> None:
        fields: dict = {"status": status, "error_message": error_message[:500]}
        if chunk_count is not None:
            fields["chunk_count"] = chunk_count
        if status == "indexed":
            fields["ingested_at"] = _now()
        self.update(source_id, fields)

    def set_reference(self, source_id: str, **reference) -> None:
        unknown = set(reference) - set(REFERENCE_FIELDS)
        if unknown:
            raise ValueError(f"Unknown reference fields: {sorted(unknown)}")
        fields = {key: value for key, value in reference.items() if value is not None}
        if fields:
            self.update(source_id, fields)

    def find_by_sha256(self, sha256: str) -> dict | None:
        """The source already ingested from identical bytes (duplicate-upload check)."""
        items = _ddb.scan_all(
            self._table,
            FilterExpression="sha256 = :sha",
            ExpressionAttributeValues={":sha": sha256},
        )
        return items[0] if items else None

    def delete(self, source_id: str) -> bool:
        deleted = self._table.delete_item(Key={"source_id": source_id}, ReturnValues="ALL_OLD")
        return "Attributes" in deleted
