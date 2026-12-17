"""Admin source management (the catalogue lives in the DynamoDB ``sources`` table).

Endpoints:
    GET    /admin/sources           list sources
    GET    /admin/sources/{id}      source details
    POST   /admin/sources           create metadata-only source
    PUT    /admin/sources/{id}      update metadata, kick off pending ingest
    DELETE /admin/sources/{id}      delete source and its chunks

Multipart uploads and URL sources live in ``uploads.py`` (mounted below).
"""

import logging

from fastapi import APIRouter, Depends, HTTPException, Query

from responsible_rag.api.deps import get_source_service
from responsible_rag.api.routes.admin.uploads import router as uploads_router
from responsible_rag.api.schemas.source import (
    SourceCreateRequest,
    SourceListResponse,
    SourceResponse,
    SourceUpdateRequest,
)
from responsible_rag.api.security import require_admin
from responsible_rag.api.services.source_service import (
    SortDirection,
    SourceService,
    SourceSortField,
)
from responsible_rag.data.sources import KnowledgeBase, normalize_kb

router = APIRouter()
router.include_router(uploads_router)
logger = logging.getLogger(__name__)


def _meta_to_response(meta: dict) -> SourceResponse:
    """Convert a catalogue item into a ``SourceResponse``."""
    return SourceResponse(
        id=meta.get("source_id", ""),
        title=meta.get("title", ""),
        source_type=meta.get("source_type", "pdf"),
        authors=meta.get("authors", []),
        publication_date=meta.get("publication_date") or None,
        publisher=meta.get("publisher") or None,
        url=meta.get("url") or "",
        doi=meta.get("doi") or None,
        language=meta.get("language") or None,
        description=meta.get("description") or None,
        tags=meta.get("tags", []),
        content_sensitivity=meta.get("content_sensitivity", "low"),
        internal_notes=meta.get("internal_notes") or None,
        status=meta.get("status", "indexed"),
        error_message=meta.get("error_message") or None,
        chunk_count=meta.get("chunk_count", 0),
        kb=normalize_kb(meta.get("kb")),
    )


# ── Source CRUD ───────────────────────────────────────────────────────────────


@router.get("", response_model=SourceListResponse)
def list_sources(
    kb: KnowledgeBase = Query("rag", description="rag (chat) or profiles (profile generation)"),
    page: int = Query(1, ge=1),
    limit: int = Query(25, ge=1, le=100),
    status: str | None = Query(None),
    source_type: str | None = Query(None),
    q: str | None = Query(None, max_length=200),
    sort: SourceSortField = Query("title"),
    direction: SortDirection = Query("desc", alias="dir"),
    service: SourceService = Depends(get_source_service),
    admin: dict = Depends(require_admin),
):
    """List knowledge-base sources, filtered, sorted and paged server-side.

    ``q`` searches titles and authors. ``total`` counts every source matching
    the filters, independent of ``limit``, so clients can page through all of
    them. Reads the catalogue only: no embedding or vector-store calls.
    """
    try:
        sources, total = service.query_sources(
            kb=kb,
            q=q,
            status=status,
            source_type=source_type,
            sort=sort,
            direction=direction,
            page=page,
            limit=limit,
        )
    except Exception:
        logger.exception("Unexpected error listing sources")
        raise HTTPException(status_code=500, detail="Failed to list sources") from None

    return SourceListResponse(
        sources=[_meta_to_response(source) for source in sources],
        total=total,
        page=page,
        limit=limit,
    )


@router.get("/{source_id}", response_model=SourceResponse)
def get_source(
    source_id: str,
    service: SourceService = Depends(get_source_service),
    admin: dict = Depends(require_admin),
):
    """Return metadata for a single source."""
    try:
        meta = service.get_source(source_id)
    except Exception:
        logger.exception("Unexpected error getting source")
        raise HTTPException(status_code=500, detail="Failed to get source") from None
    if meta is None:
        raise HTTPException(status_code=404, detail="Source not found")
    return _meta_to_response(meta)


@router.post("", response_model=SourceResponse, status_code=201)
def create_source(
    body: SourceCreateRequest,
    service: SourceService = Depends(get_source_service),
    admin: dict = Depends(require_admin),
):
    """Create an indexed source from metadata alone."""
    return _meta_to_response(service.create_source(body.model_dump()))


@router.put("/{source_id}", response_model=SourceResponse)
def update_source(
    source_id: str,
    body: SourceUpdateRequest,
    service: SourceService = Depends(get_source_service),
    admin: dict = Depends(require_admin),
):
    """Update source metadata."""
    meta = service.update_source(source_id, body.model_dump(exclude_none=True))
    if meta is None:
        raise HTTPException(status_code=404, detail="Source not found")

    return _meta_to_response(meta)


@router.delete("/{source_id}")
def delete_source(
    source_id: str,
    service: SourceService = Depends(get_source_service),
    admin: dict = Depends(require_admin),
):
    """Delete a source and all of its chunks."""
    if not service.delete_source(source_id):
        raise HTTPException(status_code=404, detail="Source not found")
    return {"status": "deleted", "source_id": source_id}
