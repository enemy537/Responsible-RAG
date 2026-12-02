"""Tests for the admin source listing: server-side filter, sort, paging, stats."""

import os
import sys

sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", "backend"))

from unittest.mock import AsyncMock, MagicMock, patch

import pytest
from fastapi.testclient import TestClient

from src.api.services.source_service import SourceService


def source(sid: str, **fields) -> dict:
    return {"source_id": sid, "title": sid.title(), **fields}


class FakeKnowledgeBase:
    def __init__(self, sources: list[dict], chunks: dict[str, int] | None = None) -> None:
        self.sources = sources
        self.chunks = chunks or {}

    def list_sources(self) -> list[dict]:
        return [dict(s) for s in self.sources]

    def chunk_count(self, source_id: str) -> int:
        return self.chunks.get(source_id, 0)


LIBRARY = [
    source("alpha", title="Algorithmic Accountability", source_type="pdf",
           authors=["Ada Lovelace"], publication_date="2021-05-01", status="indexed"),
    source("beta", title="Bias in Facial Recognition", source_type="webpage",
           authors=["Joy Buolamwini"], publication_date="2018-02-01", status="indexed"),
    source("gamma", title="Content Moderation", source_type="pdf",
           authors=["Tarleton Gillespie"], publication_date=None, status="error"),
    source("delta", title="Data Feminism", source_type="youtube",
           authors=["Catherine D'Ignazio", "Lauren Klein"], status="processing"),
]


def service(sources=LIBRARY, chunks=None) -> SourceService:
    return SourceService(knowledge_base=FakeKnowledgeBase(sources, chunks))


def ids(sources: list[dict]) -> list[str]:
    return [s["source_id"] for s in sources]


class TestQuerySources:
    def test_total_counts_every_match_not_just_the_page(self):
        page, total = service().query_sources(sort="title", direction="asc", limit=2)

        assert ids(page) == ["alpha", "beta"]
        assert total == 4

    def test_pages_through_every_source(self):
        svc = service()
        seen = []
        for number in (1, 2, 3):
            page, _ = svc.query_sources(sort="title", direction="asc", page=number, limit=2)
            seen += ids(page)

        assert seen == ["alpha", "beta", "gamma", "delta"]

    def test_search_matches_title_or_any_author_case_insensitively(self):
        by_title, _ = service().query_sources(q="  FACIAL ")
        by_author, _ = service().query_sources(q="klein")

        assert ids(by_title) == ["beta"]
        assert ids(by_author) == ["delta"]

    def test_filters_combine_and_total_reflects_them(self):
        page, total = service().query_sources(source_type="pdf", status="indexed")

        assert ids(page) == ["alpha"]
        assert total == 1

    def test_no_match_is_an_empty_page_with_zero_total(self):
        assert service().query_sources(q="quantum") == ([], 0)

    def test_sorts_by_chunk_count_numerically(self):
        chunks = {"alpha": 9, "beta": 100, "gamma": 0, "delta": 20}
        page, _ = service(chunks=chunks).query_sources(sort="chunk_count", direction="desc")

        assert ids(page) == ["beta", "delta", "alpha", "gamma"]

    def test_missing_dates_sort_last_when_descending(self):
        page, _ = service().query_sources(sort="publication_date", direction="desc")

        assert ids(page)[:2] == ["alpha", "beta"]
        assert set(ids(page)[2:]) == {"gamma", "delta"}

    def test_list_sources_still_returns_everything(self):
        assert len(service().list_sources()) == 4


class TestStats:
    def test_counts_sources_by_type_across_all_statuses(self):
        stats = service().get_stats()

        assert stats["sources_by_type"] == {"pdf": 2, "webpage": 1, "youtube": 1}
        assert stats["total_sources"] == 4

    def test_untyped_sources_count_as_other(self):
        stats = service([source("x")]).get_stats()

        assert stats["sources_by_type"] == {"other": 1}


@pytest.fixture()
def admin_client():
    with patch("src.api.db.database.get_database", return_value=None), \
         patch("src.api.db.database.get_db", new_callable=AsyncMock, return_value=None), \
         patch("src.api.db.database.close_db"):
        from src.api import create_app
        from src.api.deps import get_profile_generator, get_rag_chain, get_source_service
        from src.api.security import get_current_user

        app = create_app()
        app.dependency_overrides[get_rag_chain] = lambda: MagicMock()
        app.dependency_overrides[get_profile_generator] = lambda: MagicMock()
        app.dependency_overrides[get_current_user] = lambda: {
            "sub": "admin-1", "email": "admin@test.com", "role": "admin",
        }
        app.dependency_overrides[get_source_service] = service
        with TestClient(app) as c:
            yield c
        app.dependency_overrides.clear()


class TestListEndpoint:
    def test_passes_filters_and_paging_through(self, admin_client):
        r = admin_client.get(
            "/api/v1/admin/sources",
            params={"q": "a", "source_type": "pdf", "sort": "title", "dir": "asc", "limit": 1},
        )

        assert r.status_code == 200
        body = r.json()
        assert [s["id"] for s in body["sources"]] == ["alpha"]
        assert body["total"] == 2
        assert body["limit"] == 1

    @pytest.mark.parametrize(
        "params",
        [{"sort": "password"}, {"dir": "sideways"}, {"limit": 101}, {"limit": 0}, {"page": 0}],
    )
    def test_rejects_invalid_parameters(self, admin_client, params):
        assert admin_client.get("/api/v1/admin/sources", params=params).status_code == 422

    def test_dashboard_stats_include_the_type_breakdown(self, admin_client):
        r = admin_client.get("/api/v1/admin/dashboard/stats")

        assert r.status_code == 200
        assert r.json()["sources_by_type"] == {"pdf": 2, "webpage": 1, "youtube": 1}
