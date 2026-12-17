"""Request/response models for multipart uploads and URL sources."""

from typing import Literal

from pydantic import BaseModel, Field, field_validator


class UploadMetadata(BaseModel):
    title: str | None = Field(None, max_length=300)
    kb: Literal["rag", "profiles"] = "rag"  # chat knowledge base or profile-generation knowledge base
    authors: list[str] = Field(default_factory=list)
    publication_date: str | None = None
    publisher: str | None = Field(None, max_length=200)
    url: str | None = None  # reference only (for example the YouTube link the file came from)
    doi: str | None = None
    language: str | None = None
    description: str | None = Field(None, max_length=2000)
    tags: list[str] = Field(default_factory=list)
    content_sensitivity: str = "low"
    internal_notes: str | None = Field(None, max_length=2000)

    @field_validator("kb", mode="before")
    @classmethod
    def _legacy_kb(cls, value):
        """Older clients sent ``"kb"`` for the chat knowledge base."""
        return "rag" if value == "kb" else value


class StartUploadRequest(BaseModel):
    filename: str = Field(..., min_length=1, max_length=255)
    size: int = Field(..., gt=0)
    content_type: str = "application/octet-stream"
    sha256: str = Field(..., pattern=r"^[0-9a-fA-F]{64}$")
    metadata: UploadMetadata = Field(default_factory=UploadMetadata)


class PartInfo(BaseModel):
    n: int
    url: str


class StartUploadResponse(BaseModel):
    source_id: str
    upload_id: str
    part_size: int
    parts: list[PartInfo]


class CompletedPartIn(BaseModel):
    n: int = Field(..., ge=1)
    etag: str = Field(..., min_length=1)


class CompleteUploadRequest(BaseModel):
    parts: list[CompletedPartIn] = Field(..., min_length=1)


class UrlSourceRequest(BaseModel):
    url: str = Field(..., pattern=r"^https?://")
    metadata: UploadMetadata = Field(default_factory=UploadMetadata)


class IngestStatusResponse(BaseModel):
    source_id: str
    status: str
