"""Integration tests against a live dataset.

These exercise the refactored data paths against **real payloads**, which is the
guard for the existing production data: field names, document shapes, and
enumerations must keep working without any migration.

Skipped automatically when the backing services are unreachable, so the normal
`pytest` run stays self-contained.

Safety rule: Qdrant is only **read** from (one test rewrites a field with its own value).

Environment overrides:
  TEST_QDRANT_URL   default http://127.0.0.1:6333
"""

import os
from datetime import UTC, datetime

import pytest

httpx = pytest.importorskip("httpx")
pytest.importorskip("langchain_core")

QDRANT_URL = os.environ.get("TEST_QDRANT_URL", "http://127.0.0.1:6333")



def _qdrant_up() -> bool:
    try:
        return httpx.get(f"{QDRANT_URL}/collections", timeout=3.0).status_code == 200
    except Exception:
        return False


requires_qdrant = pytest.mark.skipif(not _qdrant_up(), reason="Qdrant not reachable")


def now_iso() -> str:
    return datetime.now(UTC).isoformat()


@requires_qdrant
class TestCitationMappingOnRealPayload:
    def test_real_chunks_map_to_citations(self):
        """Feed real Qdrant payloads through the new citation mapper."""
        from langchain_core.documents import Document

        from responsible_rag.api.mappers.chat import build_citations
        from responsible_rag.rag.chain import _clean_excerpt, _extract_source_metadata

        resp = httpx.post(
            f"{QDRANT_URL}/collections/rag_kb_collection/points/scroll",
            json={"limit": 5, "with_payload": True},
            timeout=15.0,
        )
        points = resp.json()["result"]["points"]
        assert points, "expected points in the knowledge base collection"

        documents = [
            Document(
                page_content=(point.get("payload") or {}).get("page_content", ""),
                metadata=(point.get("payload") or {}).get("metadata", {}),
            )
            for point in points
        ]

        citations = build_citations(
            _extract_source_metadata(documents), set(range(1, len(documents) + 1))
        )

        assert citations, "real chunks must produce citations"
        assert [c.number for c in citations] == list(range(1, len(citations) + 1))
        assert citations[0].source_id
        assert citations[0].source_title
        assert citations[0].excerpt == _clean_excerpt(documents[0].page_content)


def test_upload_policy():
    from responsible_rag.ingest.loaders import LoaderRegistry

    registry = LoaderRegistry()

    assert registry.is_supported_file("paper.pdf") is True
    assert registry.is_supported_file("talk.MP3") is True
    assert registry.is_supported_file("notes.markdown") is True
    assert registry.is_supported_file("archive.zip") is False
    assert registry.source_type_for("paper.pdf") == "pdf"
    assert registry.source_type_for("talk.mp3") == "audio"
    assert registry.source_type_for("notes.txt") == "text"
    assert registry.size_limit_for("pdf") == 100 * 1024 * 1024
    assert registry.size_limit_for("webpage") == 50 * 1024 * 1024
