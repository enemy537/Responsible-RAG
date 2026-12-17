"""Admin multipart uploads and URL sources.

    POST   /admin/sources/uploads                          start; presigned part URLs
    PUT    /admin/sources/uploads/parts/{upload_id}/{n}    local blob store only
    POST   /admin/sources/uploads/{source_id}/complete     finish and enqueue ingestion
    DELETE /admin/sources/uploads/{source_id}              abort
    POST   /admin/sources/url                              web page -> enqueue ingestion
"""

import logging
import math
import uuid
from pathlib import Path

from fastapi import APIRouter, Depends, HTTPException, Request, Response

from responsible_rag.adapters.ports import CompletedPart
from responsible_rag.api.schemas.uploads import (
    CompleteUploadRequest,
    IngestStatusResponse,
    PartInfo,
    StartUploadRequest,
    StartUploadResponse,
    UploadMetadata,
    UrlSourceRequest,
)
from responsible_rag.api.security import require_admin
from responsible_rag.config import Settings, get_settings
from responsible_rag.ingest.catalog import SourceCatalog, get_catalog

router = APIRouter()
logger = logging.getLogger(__name__)


def blob_key(source_id: str, filename: str) -> str:
    from responsible_rag.ingest.worker import blob_key as _blob_key

    return _blob_key(source_id, filename)


def get_blob():
    from responsible_rag.adapters.factory import get_blob_store

    return get_blob_store()


def get_queue():
    from responsible_rag.adapters.factory import get_job_queue

    return get_job_queue()


def _row(source_id: str, meta: UploadMetadata, **fields) -> dict:
    return {
        "source_id": source_id,
        "kb": meta.kb,
        "title": meta.title or fields.get("original_filename") or fields.get("url", ""),
        "authors": meta.authors,
        "publication_date": meta.publication_date or "",
        "publisher": meta.publisher or "",
        "url": meta.url or fields.get("url", ""),
        "doi": meta.doi or "",
        "language": meta.language or "",
        "description": meta.description or "",
        "tags": meta.tags,
        "content_sensitivity": meta.content_sensitivity,
        "internal_notes": meta.internal_notes or "",
        "error_message": "",
        "chunk_count": 0,
        **fields,
    }


@router.post("/uploads", response_model=StartUploadResponse, status_code=201)
def start_upload(
    body: StartUploadRequest,
    catalog: SourceCatalog = Depends(get_catalog),
    blob=Depends(get_blob),
    cfg: Settings = Depends(get_settings),
    admin: dict = Depends(require_admin),
):
    from responsible_rag.ingest.loaders.registry import LoaderRegistry

    registry = LoaderRegistry()
    if not registry.is_supported_file(body.filename):
        raise HTTPException(
            400,
            f"Unsupported file type: {Path(body.filename).suffix}. "
            f"Supported: {registry.supported_suffixes_label()}",
        )
    if body.size > cfg.blob.max_upload_bytes:
        raise HTTPException(
            413, f"File too large. Maximum is {cfg.blob.max_upload_bytes // (1024 * 1024)} MB."
        )
    sha = body.sha256.lower()
    if existing := catalog.find_by_sha256(sha):
        raise HTTPException(409, f"This file was already uploaded as source {existing['source_id']}")

    source_id = str(uuid.uuid4())
    key = blob_key(source_id, body.filename)
    handle = blob.create_upload(key, body.content_type, body.size)
    count = max(1, math.ceil(body.size / handle.part_size))
    parts = blob.presign_parts(key, handle.upload_id, list(range(1, count + 1)))
    catalog.create(
        _row(
            source_id,
            body.metadata,
            status="uploading",
            source_type=registry.source_type_for(body.filename),
            original_filename=body.filename,
            sha256=sha,
            size_bytes=body.size,
            content_type=body.content_type,
            upload_id=handle.upload_id,
        )
    )
    return StartUploadResponse(
        source_id=source_id,
        upload_id=handle.upload_id,
        part_size=handle.part_size,
        parts=[PartInfo(n=p.number, url=p.url) for p in parts],
    )


@router.put("/uploads/parts/{upload_id}/{n}")
async def put_local_part(upload_id: str, n: int, request: Request, blob=Depends(get_blob)):
    """Local dev only. The unguessable ``upload_id`` is the capability, like a presigned URL."""
    if not hasattr(blob, "put_part"):
        raise HTTPException(404, "Not found")
    try:
        etag = blob.put_part(upload_id, n, await request.body())
    except (FileNotFoundError, ValueError):
        raise HTTPException(404, "Unknown upload") from None
    return Response(status_code=200, headers={"ETag": etag, "Access-Control-Expose-Headers": "ETag"})


@router.post("/uploads/{source_id}/complete", response_model=IngestStatusResponse, status_code=202)
def complete_upload(
    source_id: str,
    body: CompleteUploadRequest,
    catalog: SourceCatalog = Depends(get_catalog),
    blob=Depends(get_blob),
    queue=Depends(get_queue),
    admin: dict = Depends(require_admin),
):
    row = catalog.get(source_id)
    if row is None:
        raise HTTPException(404, "Source not found")
    if row.get("status") != "uploading":
        raise HTTPException(409, f"Upload is already {row.get('status')}")
    key = blob_key(source_id, row["original_filename"])
    try:
        blob.complete_upload(key, row["upload_id"], [CompletedPart(p.n, p.etag) for p in body.parts])
    except Exception as exc:
        logger.warning("Completing upload %s failed: %s", source_id, exc)
        raise HTTPException(400, "Could not complete the upload: check the part numbers and ETags") from None
    catalog.set_status(source_id, "processing")
    queue.enqueue({"source_id": source_id, "stage": "start"})
    return IngestStatusResponse(source_id=source_id, status="processing")


@router.delete("/uploads/{source_id}")
def abort_upload(
    source_id: str,
    catalog: SourceCatalog = Depends(get_catalog),
    blob=Depends(get_blob),
    admin: dict = Depends(require_admin),
):
    row = catalog.get(source_id)
    if row is None:
        raise HTTPException(404, "Source not found")
    if row.get("status") != "uploading":
        raise HTTPException(409, "Only an upload in progress can be aborted")
    blob.abort_upload(blob_key(source_id, row["original_filename"]), row["upload_id"])
    catalog.delete(source_id)
    return {"status": "aborted", "source_id": source_id}


@router.post("/url", response_model=IngestStatusResponse, status_code=202)
def add_url_source(
    body: UrlSourceRequest,
    catalog: SourceCatalog = Depends(get_catalog),
    queue=Depends(get_queue),
    admin: dict = Depends(require_admin),
):
    source_id = str(uuid.uuid4())
    catalog.create(_row(source_id, body.metadata, status="processing", source_type="webpage", url=body.url))
    queue.enqueue({"source_id": source_id, "stage": "start"})
    return IngestStatusResponse(source_id=source_id, status="processing")
