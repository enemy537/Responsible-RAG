"""Knowledge-base source management.

Source metadata, processing status and the reference to the original live in the
DynamoDB ``sources`` table (:class:`~responsible_rag.data.sources.SourceRepository`);
vectors live in the vector store. Ingestion itself is
:mod:`responsible_rag.ingest.worker`.
"""

from __future__ import annotations

import logging
from typing import Literal
from uuid import uuid4

from responsible_rag.data.sources import KnowledgeBase, SourceRepository, normalize_kb, vector_index
from responsible_rag.data.users import refresh_profile_prompts

SourceSortField = Literal["title", "source_type", "publication_date", "status", "chunk_count"]
SortDirection = Literal["asc", "desc"]

logger = logging.getLogger(__name__)


class SourceService:
    """Source CRUD and failure reporting."""

    def __init__(self, *, catalog: SourceRepository, vectors=None, alerts=None) -> None:
        self._catalog = catalog
        self._alerts = alerts  # AlertRepository: ingest failures raise an admin alert
        self._vectors = vectors

    @property
    def vectors(self):
        """The configured vector store, resolved on first use."""
        if self._vectors is None:
            from responsible_rag.adapters.factory import get_vector_store

            self._vectors = get_vector_store()
        return self._vectors

    # ── CRUD ──────────────────────────────────────────────────────────────────

    def list_sources(self, kb: KnowledgeBase = "rag") -> list[dict]:
        """Return one metadata dict per source in one knowledge base (chat ``rag`` or ``profiles``)."""
        sources = self._catalog.list_all(kb=kb)
        for source in sources:
            source.setdefault("status", "indexed")
        return sources

    def query_sources(
        self,
        *,
        kb: KnowledgeBase = "rag",
        q: str | None = None,
        status: str | None = None,
        source_type: str | None = None,
        sort: SourceSortField = "title",
        direction: SortDirection = "desc",
        page: int = 1,
        limit: int = 25,
    ) -> tuple[list[dict], int]:
        """Return one page of sources matching the filters, and how many match.

        Filtering, sorting and paging happen here so the client only receives
        the page it shows; ``total`` counts every match, not just the page.
        """
        sources = filter_sources(self.list_sources(kb), q=q, status=status, source_type=source_type)
        sort_sources(sources, sort, direction)
        start = (page - 1) * limit
        return sources[start : start + limit], len(sources)

    def get_source(self, source_id: str) -> dict | None:
        meta = self._catalog.get(source_id)
        if meta:
            meta.setdefault("status", "indexed")
        return meta

    def create_source(self, data: dict) -> dict:
        """Create a source that is indexed immediately."""
        meta = self._catalog.create(self._build_meta(data, status="indexed"))
        logger.info("Created source %s (%s)", meta["source_id"], meta["title"])
        return meta

    def update_source(self, source_id: str, data: dict) -> dict | None:
        update = {k: v for k, v in data.items() if v is not None and k != "source_id"}
        if not update:
            return self.get_source(source_id)
        if self._catalog.update(source_id, update) is None:
            return None
        return self.get_source(source_id)

    def delete_source(self, source_id: str) -> bool:
        """Delete a source's vectors, then its catalogue entry."""
        row = self._catalog.get(source_id)
        if row is None:
            return False
        index = vector_index(row.get("kb"))
        self.vectors.delete_by_source(index, source_id)
        deleted = self._catalog.delete(source_id)
        if index == "profiles":
            refresh_profile_prompts()
        return deleted

    def fail_source(self, source_id: str, error: str) -> None:
        """Mark a source as failed, recording a truncated error message."""
        self._catalog.set_status(source_id, "error", error_message=str(error))
        logger.warning("Source %s failed: %s", source_id, error)
        if self._alerts is not None:
            try:
                self._alerts.create(
                    type="ingest",
                    title="Source ingestion failed",
                    message=f"Source {source_id}: {str(error)[:500]}",
                    severity="critical",
                )
            except Exception:  # an alert must never mask the failure it reports
                logger.warning("Could not record ingest alert for %s", source_id, exc_info=True)

    def get_stats(self) -> dict:
        """Aggregate source statistics for the admin dashboard (chat KB, plus the profiles KB size)."""
        sources = self.list_sources()
        by_status = {"indexed": 0, "processing": 0, "error": 0}
        incomplete = 0
        by_type: dict[str, int] = {}
        for source in sources:
            source_type = source.get("source_type") or "other"
            by_type[source_type] = by_type.get(source_type, 0) + 1
            status = source.get("status") or "indexed"
            by_status[status] = by_status.get(status, 0) + 1
            if status == "indexed" and (not source.get("title") or not source.get("description")):
                incomplete += 1

        return {
            # Every source, whatever its status. This previously reported
            # by_status["indexed"], so processing and error sources were
            # invisible in the dashboard total.
            "total_sources": len(sources),
            "indexed_sources": by_status["indexed"],
            "processing_sources": by_status["processing"],
            "error_sources": by_status["error"],
            "incomplete_metadata": incomplete,
            "sources_by_type": by_type,
            "profile_sources": len(self.list_sources("profiles")),
        }

    @staticmethod
    def _build_meta(data: dict, *, status: str) -> dict:
        return {
            "source_id": data.get("source_id") or str(uuid4()),
            "title": data.get("title", "Untitled"),
            "source_type": data.get("source_type", "pdf"),
            "authors": data.get("authors", []),
            "publication_date": data.get("publication_date") or "",
            "publisher": data.get("publisher") or "",
            "url": data.get("url") or "",
            "doi": data.get("doi") or "",
            "language": data.get("language") or "",
            "description": data.get("description") or "",
            "tags": data.get("tags") or [],
            "content_sensitivity": data.get("content_sensitivity", "low"),
            "internal_notes": data.get("internal_notes") or "",
            "kb": normalize_kb(data.get("kb")),
            "status": status,
            "error_message": "",
        }


# ── Listing helpers ───────────────────────────────────────────────────────────


def filter_sources(
    sources: list[dict],
    *,
    q: str | None = None,
    status: str | None = None,
    source_type: str | None = None,
) -> list[dict]:
    """Keep sources matching every given filter; ``q`` searches title and authors."""
    needle = (q or "").strip().lower()

    def matches(source: dict) -> bool:
        if status and source.get("status") != status:
            return False
        if source_type and source.get("source_type") != source_type:
            return False
        if needle:
            title = str(source.get("title") or "").lower()
            authors = (str(author).lower() for author in source.get("authors") or [])
            return needle in title or any(needle in author for author in authors)
        return True

    return [source for source in sources if matches(source)]


def sort_sources(sources: list[dict], field: SourceSortField, direction: SortDirection) -> None:
    """Sort *sources* in place; missing values sort as empty (or 0 for counts)."""

    def key(source: dict) -> int | str:
        if field == "chunk_count":
            return int(source.get("chunk_count") or 0)
        return str(source.get(field) or "").lower()

    sources.sort(key=key, reverse=direction == "desc")
