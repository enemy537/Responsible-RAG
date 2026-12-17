"""The profile-generation knowledge base is managed like the chat one, kept apart by ``kb``."""

import pytest
from fastapi.testclient import TestClient

from responsible_rag.api import create_app
from responsible_rag.api.schemas.uploads import UploadMetadata
from responsible_rag.api.services.auth_service import create_token
from responsible_rag.api.services.source_service import SourceService
from responsible_rag.data import schema
from responsible_rag.data.client import get_table
from responsible_rag.data.sources import SourceRepository, normalize_kb, vector_index

ADMIN = {"Authorization": "Bearer " + create_token({"sub": "admin-id", "role": "admin"})}


class FakeVectors:
    def __init__(self) -> None:
        self.deleted: list[tuple[str, str]] = []

    def delete_by_source(self, index: str, source_id: str) -> None:
        self.deleted.append((index, source_id))


@pytest.fixture()
def catalog(ddb):
    repo = SourceRepository(get_table(schema.SOURCES))
    repo.create({"source_id": "chat-1", "title": "Chat paper", "source_type": "pdf", "kb": "rag",
                 "status": "indexed"})
    repo.create({"source_id": "legacy", "title": "Old upload", "source_type": "pdf", "kb": "kb",
                 "status": "indexed"})
    repo.create({"source_id": "prof-1", "title": "Seniors and AI", "source_type": "pdf",
                 "kb": "profiles", "status": "indexed"})
    return repo


def test_each_kb_maps_to_its_own_vector_index():
    assert [vector_index(kb) for kb in ("rag", "kb", None, "profiles")] == ["kb", "kb", "kb", "profiles"]
    assert normalize_kb("kb") == "rag" and normalize_kb("profiles") == "profiles"


def test_upload_metadata_names_the_kb_and_accepts_the_old_value():
    assert UploadMetadata().kb == "rag"
    assert UploadMetadata(kb="kb").kb == "rag"
    assert UploadMetadata(kb="profiles").kb == "profiles"


def test_catalogue_lists_each_kb_separately(catalog):
    assert sorted(s["source_id"] for s in catalog.list_all("rag")) == ["chat-1", "legacy"]
    assert [s["source_id"] for s in catalog.list_all("profiles")] == ["prof-1"]


def test_service_pages_stats_and_deletes_per_kb(catalog):
    vectors = FakeVectors()
    service = SourceService(catalog=catalog, vectors=vectors)

    page, total = service.query_sources(kb="profiles")
    assert total == 1 and page[0]["source_id"] == "prof-1"

    stats = service.get_stats()
    assert stats["total_sources"] == 2 and stats["profile_sources"] == 1

    assert service.delete_source("prof-1") and service.delete_source("chat-1")
    assert vectors.deleted == [("profiles", "prof-1"), ("kb", "chat-1")]


def test_admin_api_filters_by_kb_and_reports_it(catalog):
    with TestClient(create_app()) as client:
        profiles = client.get("/api/v1/admin/sources", params={"kb": "profiles"}, headers=ADMIN).json()
        chat = client.get("/api/v1/admin/sources", headers=ADMIN).json()
        bad = client.get("/api/v1/admin/sources", params={"kb": "other"}, headers=ADMIN)

    assert [(s["id"], s["kb"]) for s in profiles["sources"]] == [("prof-1", "profiles")]
    assert sorted((s["id"], s["kb"]) for s in chat["sources"]) == [("chat-1", "rag"), ("legacy", "rag")]
    assert bad.status_code == 422
