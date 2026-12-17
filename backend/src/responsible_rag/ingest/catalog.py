"""The slice of the ``sources`` table that ingestion needs.

D1's DynamoDB repository implements :class:`SourceCatalog`; tests use
:class:`InMemoryCatalog`. Register the real one with :func:`set_catalog`.
"""

from __future__ import annotations

import threading
from typing import Any, Protocol


class SourceCatalog(Protocol):
    def get(self, source_id: str) -> dict[str, Any] | None: ...

    def create(self, row: dict[str, Any]) -> None: ...

    def find_by_sha256(self, sha256: str) -> dict[str, Any] | None: ...

    def set_status(
        self,
        source_id: str,
        status: str,
        *,
        error_message: str = "",
        chunk_count: int | None = None,
    ) -> None: ...

    def set_reference(self, source_id: str, **fields: Any) -> None: ...

    def delete(self, source_id: str) -> None: ...


class InMemoryCatalog:
    def __init__(self) -> None:
        self.rows: dict[str, dict[str, Any]] = {}
        self._lock = threading.Lock()

    def get(self, source_id: str) -> dict[str, Any] | None:
        row = self.rows.get(source_id)
        return dict(row) if row else None

    def create(self, row: dict[str, Any]) -> None:
        with self._lock:
            self.rows[row["source_id"]] = dict(row)

    def find_by_sha256(self, sha256: str) -> dict[str, Any] | None:
        for row in self.rows.values():
            if row.get("sha256") == sha256 and row.get("status") != "error":
                return dict(row)
        return None

    def set_status(
        self, source_id: str, status: str, *, error_message: str = "", chunk_count: int | None = None
    ) -> None:
        with self._lock:
            row = self.rows[source_id]
            row["status"] = status
            row["error_message"] = error_message
            if chunk_count is not None:
                row["chunk_count"] = chunk_count

    def set_reference(self, source_id: str, **fields: Any) -> None:
        with self._lock:
            self.rows[source_id].update(fields)

    def delete(self, source_id: str) -> None:
        with self._lock:
            self.rows.pop(source_id, None)


_catalog: SourceCatalog | None = None


def set_catalog(catalog: SourceCatalog | None) -> None:
    global _catalog
    _catalog = catalog


def get_catalog() -> SourceCatalog:
    if _catalog is None:
        raise RuntimeError(
            "No SourceCatalog registered: D1's sources repository must call ingest.catalog.set_catalog()"
        )
    return _catalog
